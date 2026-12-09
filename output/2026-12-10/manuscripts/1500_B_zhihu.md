# 当前波动率35%算高吗？用波动率锥比较同一窗口的历史

**一句话回答：** 一个波动率数字没有独立的高低标准。可以分别为5、10、20、60、120期已实现波动建立历史分位，再放入当前值，观察它在相同窗口中的位置。这个比较不承诺均值回归，也不能把历史分位直接转换成期权便宜或昂贵的结论。

## 1. 先为比较对象划定范围

20期的35%与120期的35%未必处在各自历史分布的同一位置。波动率锥将多个尺度的历史最小值、25%分位、中位、75%分位和最大值放在同一张图表中，让当前值有可解释的参照，而不是将不同窗口的数值混成一个统一排行榜。

高波动有时会持续，有时会下降，市场结构变化还会让旧分布失去代表性。名称里的“锥”也只是常用图形叫法，不要求分位曲线一定几何规整。先固定历史范围和计算定义，比先判断该押哪种波动策略更重要。

## 2. 数据要先满足收益计算前提

这里请求贵州茅台750根前复权日线，使用对数收益。示例至少要求500根有效价格，只是为了避免过短历史，不意味着500根已经足以保证统计精度。

```bash
pip install quantdash pandas numpy matplotlib
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
table = qd.klines.get('600519.SH', period='1d', count=750,
                      adjust='forward', to_dataframe=True)
if table is None or table.empty:
    raise ValueError('没有价格数据')
table = table.copy()
table['trade_date'] = pd.to_datetime(table['trade_date'], errors='raise')
table = table.sort_values('trade_date').set_index('trade_date')
if table.index.has_duplicates:
    raise ValueError('日期有重复')
prices = pd.to_numeric(table['close'], errors='raise').astype(float)
if len(prices) < 500:
    raise ValueError('本例至少需要500根有效价格')
if not np.isfinite(prices.to_numpy()).all() or prices.le(0).any():
    raise ValueError('对数收益的价格必须为有限正数')
returns = np.log(prices / prices.shift(1)).dropna()
print('取样范围:', prices.index[0], prices.index[-1], '收益条数:', len(returns))
```

复权处理用于减少公司行动的机械尺度变化，仍需核对具体收益定义和时点可得性。相邻价格如果跨停牌或缺失交易日，得到的区间收益并非普通一日收益；程序没有自动补价，研究者需要结合交易日历确认。把多日跨度当成单日，会影响后面根号252的解释。

## 3. 为每个窗口构造同口径的历史序列

```python
WINDOWS = [5, 10, 20, 60, 120]
ANNUAL_FACTOR = 252

def annual_volatility(series, window):
    if window < 2:
        raise ValueError('标准差窗口至少为2')
    return series.rolling(window, min_periods=window).std(ddof=1) * np.sqrt(ANNUAL_FACTOR)

panel = pd.DataFrame({w: annual_volatility(returns, w) for w in WINDOWS}).dropna()
if len(panel) < 2:
    raise ValueError('无法同时建立历史基准和当前观察')
latest = panel.iloc[-1]
past = panel.iloc[:-1]
```

这里将所有窗口对齐到共同可用的结束日期集合，排除最长窗口尚未预热的早期观察。这样比较时就知道历史跨度相同，而不是5期统计看了更早一段行情、120期统计没有，却没有任何说明。

根号252是日频波动年化的常见近似，需要适当的跨期相关与稳定性条件，不能对任意非平稳收益都视作精确结论。对数收益跨期可加，也不等于波动率可直接相加。滚动观察彼此大量重叠，其数量不能当成同样多的独立样本。

## 4. 分位表与当前经验排名各自怎么定义

```python
cone = pd.DataFrame(index=WINDOWS)
cone['min'] = past.min()
cone['p25'] = past.quantile(0.25)
cone['median'] = past.median()
cone['p75'] = past.quantile(0.75)
cone['max'] = past.max()
cone['current'] = latest
print((cone * 100).round(1).to_string())

for window in WINDOWS:
    reference = past[window]
    current = float(latest[window])
    percentile = (reference.lt(current).sum() + 0.5 * reference.eq(current).sum()) / len(reference)
    state = '相对高位' if percentile >= 0.8 else ('相对低位' if percentile <= 0.2 else '中间范围')
    print(f'{window}期：{current * 100:.1f}% / 经验位置{percentile * 100:.0f}% / {state}')
```

最新值不进入自己的历史基准。经验位置使用一半并列值的秩约定；全部历史和当前相同时，位置为50%，不会因严格小于计数为0而将其误叫成极低位。如果需要使用严格小于比例，可以采用那个定义，但报告时须说明并列值怎样处理。

| 内容 | 能读出的信息 | 不能推出的含义 |
| --- | --- | --- |
| 历史min/max | 所选样本出现过的范围 | 未来一定不会越界 |
| p25、median、p75 | 历史分布位置 | 未来置信区间 |
| current | 最新输入对应的已实现波动 | 尚未发生的未来波动 |
| 80%或20%标签 | 预先定义的相对位置分类 | 回落或抬升的真实概率 |

一个值超过历史最大值可以排到100%附近，但样本外还可能出现更高波动。大事件、财报、停复牌及极端行情会使短窗快速变化，应结合事件和数据质量理解，而不是把超界当成数据一定出错。

## 5. 画图时不要另造一套数值

```python
import matplotlib.pyplot as plt

x = np.asarray(WINDOWS, dtype=float)
values = cone * 100.0
fig, ax = plt.subplots(figsize=(8, 5))
ax.fill_between(x, values['p25'].to_numpy(), values['p75'].to_numpy(),
                alpha=0.2, label='Historical quartile band')
for column, style in [('min', '--'), ('max', '--'), ('median', '-o'), ('current', '-x')]:
    ax.plot(x, values[column].to_numpy(), style, label=column)
ax.set_xticks(WINDOWS)
ax.set_xlabel('Window observations')
ax.set_ylabel('Annualized volatility (%)')
ax.legend()
fig.tight_layout()
fig.savefig('volatility_cone.png', dpi=150)
plt.close(fig)
```

图和表来自同一个统计对象，避免视觉演示与数字不一致。这里没有实际运行取数或绘图，也没有生成一张冒充当前贵州茅台历史分布的图片。使用者运行时还需要确认最后一根日线已收盘，不能只因为它位于序列末尾就假定完整。

## 6. 期权与择时用途需要额外条件

历史已实现波动可以作为观察市场状态的一个参照。若与隐含波动比较，必须匹配未来到期跨度、收益定义和市场条件，还要考虑波动风险溢价、供需与模型假设。只看“隐含波动高于锥的中位数”，无法直接判断定价不合理。

多个窗口提供不同平滑尺度，短窗通常响应更快、长窗混入更多过去信息，但不能保证某种窗口在所有市场里更稳定或更能预测。简单收益在小幅变化时与对数收益接近，大幅变化时未必如此；两者都能形成统计，不能在历史和当前之间随意切换。

## 7. FAQ

**Q：1. 为什么要画多个窗口而不是只报一个波动率？**

**A：** 因为不同窗口代表不同的观察跨度。多尺度可以同时展示短期与长期状态，但每个值仍应放回自身窗口的历史分布，而不是直接把窗口大小当作高低风险排名。

**Q：2. 历史高位是否适合立刻做空波动？**

**A：** 锥只描述历史相对位置，不能据此确定策略方向。波动可能继续维持高位，期权还存在期限、溢价和执行成本；需要额外模型与样本外验证。

**Q：3. 必须使用对数收益吗？**

**A：** 不是唯一选择，但定义要一致。对数收益具有时间可加性，简单收益更直接对应区间涨跌；大幅变化时二者可能有明显差异，年化和历史分位也应采用同一口径。

**Q：4. 需要什么访问权限？**

**A：** 行情调用需要API Key，实际历史深度、额度和多证券批量能力取决于当前账户及官方说明。返回不足时应保留缺额，不能把少量数据包装成充分的长期历史参照。

## 8. 小结

波动率锥不是一条预测波动回归的轨迹，而是一组明确窗口下的历史分布摘要。统一收益和年化、排除当前自我参照、说明并列秩与样本依赖后，它才能帮助回答“这个数字在自己的历史里处于什么位置”。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
