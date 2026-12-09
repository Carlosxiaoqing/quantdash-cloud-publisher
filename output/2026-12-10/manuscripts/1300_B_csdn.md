# Python计算溃疡指数UI：回撤路径、马丁比率与同区间比较

**一句话回答：** 溃疡指数把每个观察点相对此前高点的百分比回撤取平方、求平均再开方，描述整个样本的回撤深度分布。它比最大回撤保留更多路径信息，但不是水下天数的简单累计；配合马丁比率时，还应统一收益单位、无风险基准和年化区间。

## 1. 最大回撤相同，路径仍可能不同

两条曲线都曾回撤30%，一条很快恢复，另一条长期位于高点之下，最大回撤无法描述这种差别。UI将每一天的回撤都纳入计算：深回撤平方后权重大，长期处于水下会使更多观察贡献非零项。标准差则度量整体波动，两者回答的问题不同，不必把向上波动也计入方差称为计算错误。

这里采用整段样本的累计高点`cummax()`定义，而不是另一个固定14日或其他周期的滚动UI版本。起始日期会重置这段样本的高点基准；它不会记得取数区间之前是否还有更高的历史价格。解释和比较时应把窗口定义放在指标旁边。

## 2. 取500根前复权日线并检查价格

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()

def clean_close(frame):
    if frame is None or frame.empty:
        raise ValueError('价格数据为空')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date')
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    close = pd.to_numeric(frame.set_index('trade_date')['close'], errors='raise')
    close = close.astype(float)
    if len(close) < 2 or not np.isfinite(close.to_numpy()).all() or close.le(0).any():
        raise ValueError('需要至少两个有限正收盘价')
    return close

frame = qd.klines.get(
    '600519.SH', period='1d', count=500,
    adjust='forward', to_dataframe=True,
)
close = clean_close(frame)
print('实际价格数:', len(close), '起止:', close.index.min(), close.index.max())
```

前复权价格可以作为一致尺度下的价格路径，减少除权缺口被误计为普通交易回撤的问题，但价格序列不应未经说明就叫作含分红再投资的基金净值。其他验证过的总收益或复权口径也可以使用，关键是高点和当前值来自同一种定义。请求500根不保证返回500根，样本区间与缺失情况要实际检查。

## 3. 计算UI与最大回撤，并保留每日回撤

```python
def ulcer_index(prices):
    if len(prices) < 2:
        raise ValueError('样本不足')
    values = pd.to_numeric(prices, errors='raise').astype(float)
    if not np.isfinite(values.to_numpy()).all() or values.le(0).any():
        raise ValueError('UI示例只处理有限正值路径')
    peak = values.cummax()
    drawdown_pct = (values / peak - 1.0) * 100.0
    ui = float(np.sqrt(drawdown_pct.pow(2).mean()))
    maximum_drawdown_pct = float(drawdown_pct.min())
    return ui, maximum_drawdown_pct, drawdown_pct

ui, max_dd, daily_dd = ulcer_index(close)
print('UI（百分点）:', round(ui, 2), '最大回撤%:', round(max_dd, 2))
print('数学关系自检:', ui <= abs(max_dd) + 1e-10)
```

UI是回撤百分数的均方根，单位与这里的百分比回撤一致，不是年化收益率。对有限正值价格，回撤位于-100%至0之间，因此UI在0至100之间且不达到100；不能说在这个定义下完全无上界。若净值可能为负或使用其他回撤定义，则已超出此函数的输入前提。

因为每个回撤绝对值不超过最大回撤绝对值，必然有`UI <= |maxDD|`。这是均方根不超过最大绝对值的直接结果，可以作为自检，但不能证明数据本身正确。

同样深度的回撤持续更久，在其他观察保持一致时会增加非零项占比，通常会提高UI；不过它有“求平均”这一步，不能声称观察天数变长就必然变大。将整条路径重复一遍也不等于痛苦指数翻倍，新增大量零回撤还可能降低平均值。

一组标记为2026-10-04、记录SDK 0.1.4的历史示例，报告贵州茅台约500根价格的UI **15.36**、最大回撤 **-27.92%**。它符合上述不等式，但本文没有重新取数复算；历史版本也不是当前安装要求。

## 4. 马丁比率要让分子分母使用同一单位

马丁比率通常把收益相对基准的部分除以UI。这里用年化复合收益减去年化无风险假设；若基准设为0，就是常见的简化版`CAGR% / UI`。

```python
total_return = float(close.iloc[-1] / close.iloc[0] - 1)
observed_intervals = len(close) - 1
years = observed_intervals / 252.0
if years <= 0:
    raise ValueError('年化区间无效')
cagr = (1.0 + total_return) ** (1.0 / years) - 1.0
risk_free_annual = 0.0  # 演示假设，不是当前无风险利率
excess_annual_pct = (cagr - risk_free_annual) * 100.0
martin = excess_annual_pct / ui if ui > 0 else np.nan
calmar = excess_annual_pct / abs(max_dd) if max_dd < 0 else np.nan
print('CAGR%:', round(cagr * 100.0, 2))
print('Martin（零基准示例）:', round(martin, 3))
print('同分子Calmar对照:', round(calmar, 3))
```

n个收盘价覆盖n-1个相邻区间，不能不加区分地把`len(close)`当成收益间隔数量。252只是交易年近似，若日期有缺口、跨停牌或需要精确日历年化，应重新确定实际历时与收益口径。该分子也可以采用其他明确的收益定义，比较时不要混用。

历史示例报告CAGR **-1.49%**、马丁比率 **-0.097**，按其当时的样本和近似年化定义保留，不作为上述修正后代码的新输出。负比值表达该收益口径低于基准，不足以替任何投资者作“持有是否划算”的个人判断。

## 5. 三只股票横向比较，先统一观察日期

```python
symbols = ['600519.SH', '000001.SZ', '601318.SH']
data = qd.klines.batch(
    symbols, period='1d', count=500,
    adjust='forward', to_dataframe=True,
)
series = {}
for symbol in symbols:
    if symbol not in data:
        raise ValueError(f'{symbol}: 批量结果缺项')
    series[symbol] = clean_close(data[symbol])
panel = pd.concat(series, axis=1, join='inner').dropna().sort_index()
if len(panel) < 2:
    raise ValueError('共同日期不足')
print('共同观察数:', len(panel), '起止:', panel.index[0], panel.index[-1])
for symbol in symbols:
    value, worst, _ = ulcer_index(panel[symbol])
    print(symbol, 'UI=', round(value, 2), 'maxDD%=', round(worst, 2))
```

共同日期对齐让各列使用相同的观察集合，但如果剔除了某些交易日，也可能漏掉那些日子的高点或回撤。应核对共同集合是否覆盖所需交易日历，再把结果解释为日频UI；这不是自动补齐缺数的方法。不建议为了凑齐500根而给不同股票使用不同起止区间，然后直接比较排名。

同一组历史记录还给出`000001.SZ`的UI **10.70**、最大回撤 **-19.57%**，以及`601318.SH`的UI **15.98**、最大回撤 **-34.32%**。这些只描述那组历史价格路径的差异，没有代表任何当前风险排名。

## 6. 参数与容易误读的关系

| 项目 | 定义 | 说明 |
| --- | --- | --- |
| `count=500` | 请求价格根数 | 不等于保证500个交易日 |
| `adjust='forward'` | 本文选用的复权口径 | 不自动等于总收益净值 |
| `cummax()` | 样本起点以来最高值 | 与固定周期滚动UI不同 |
| UI | 百分比回撤均方根 | 非年化，对正值路径不超过100 |
| Martin | 年化超额收益%/UI | UI为0时不定义 |
| Calmar | 同口径收益%/最大回撤绝对值 | 分母与UI不同 |

同一正分子下，因为UI不大于最大回撤绝对值，马丁比率通常不小于对应的卡玛比率，不能说它的数字必然“更严格、更低”。分子为负时大小比较还会反向。百分比回撤与对数回撤也不能互换：变换非线性，数值和跨标的排序都可能变化。

## 7. FAQ

**Q：1. UI和卡玛比率的区别是什么？**

**A：** UI本身是路径风险统计，卡玛是收益与最大回撤的比值。若要比较收益风险比，可以比较马丁与卡玛，但须统一分子、区间和单位；不能凭名称断定哪一个比率必然更低或更保守。

**Q：2. UI多大才算高风险？**

**A：** 没有适合所有市场和窗口的统一实务阈值。本文正价格、百分比定义有数学范围，但实际判断更应在相同日期、频率和口径下比较，并结合回撤持续时间、最大回撤及其他风险指标。

**Q：3. 多股票取数是否需要付费？**

**A：** 接口需要有效API Key，实际历史范围、请求额度及批量和标的池能力以当前账户权限与官方说明为准。全市场排名还涉及数据完整性和样本定义，不能因三只示例跑通就推断全池条件相同。

## 8. 小结

UI把整段回撤路径放进一个均方根统计，补足最大回撤只取最深点的限制。它仍受观察窗、采样日期和复权定义影响，也不预测未来回撤。本文保留了单股、比率和多股比较代码，未执行行情调用、文件取数或实测计算。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
