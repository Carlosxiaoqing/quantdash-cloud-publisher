# 最大回撤一样，持有过程为何不同？用溃疡指数看完整路径

**一句话回答：** 最大回撤记录最深的一个位置，溃疡指数UI则对样本中每个时点的百分比回撤求均方根，因而能区分不同回撤路径。它可以搭配收益构造马丁比率，但区间、单位和基准必须一致，不能直接把UI叫成未来风险或把马丁比率叫成必然更严格的卡玛。

## 1. 从同样跌过30%的两条曲线说起

一条曲线迅速回到高点，另一条长时间在高点以下，它们可能有相同的最大回撤。若只报告最深点，就看不到其余观察的水下深度。Peter Martin提出的溃疡指数将这些回撤都纳入统计：深度平方后取平均再开方，而不是只保留最差一天。

水下停留更久会使更多样本贡献回撤项，因此UI能反映一部分持续性影响，但它不是持续天数或累计损失。分母同时有观察数，增加数据并不必然使UI增大；重复相同分布的回撤片段，也不会让均方根按总天数线性增长。波动率包含上涨波动，是对波动的另一种定义，不能因此断言标准差不合理。

本文用整段数据的累计最高价作为基准。常见软件的固定周期UI可能在每个窗口内重新计算基准，两者的起点和数值未必一样。必须先说清算法再比较显示结果。

## 2. 收盘价可以作价格路径，不能默认为总收益净值

下面取得贵州茅台500根前复权日线，使用统一价格口径计算回撤。环境变量只展示占位符，不包含真实密钥。

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def price_path(table):
    if table is None or table.empty:
        raise ValueError('没有价格记录')
    table = table.copy()
    table['trade_date'] = pd.to_datetime(table['trade_date'], errors='raise')
    table = table.sort_values('trade_date')
    if table['trade_date'].duplicated().any():
        raise ValueError('价格日期不唯一')
    values = pd.to_numeric(table.set_index('trade_date')['close'], errors='raise')
    values = values.astype(float)
    if len(values) < 2 or not np.isfinite(values.to_numpy()).all() or values.le(0).any():
        raise ValueError('示例要求至少两个有限正值')
    return values

bars = qd.klines.get('600519.SH', period='1d', count=500,
                     adjust='forward', to_dataframe=True)
close = price_path(bars)
print('观察数与区间:', len(close), close.index.min(), close.index.max())
```

前复权有助于避免把除权造成的机械断层误当成通常的价格回撤。它与是否含分红再投资的总收益定义不是同一问题，不能只改一个变量名就声称得到基金净值。使用其他经验证的收益路径也可以，条件是比较对象采用同一套高点和当前值口径。请求根数也需要与实际返回根数区分。

## 3. UI的四步计算与一个数学自检

先记录截至各日的高点，再计算相对回撤，最后做平方、平均和开方。为了保留排查能力，函数同时返回最大回撤和完整回撤序列。

```python
def path_risk(values):
    values = pd.to_numeric(values, errors='raise').astype(float)
    if len(values) < 2 or not np.isfinite(values.to_numpy()).all() or values.le(0).any():
        raise ValueError('输入路径无效')
    peaks = values.cummax()
    dd_percent = 100.0 * (values / peaks - 1.0)
    ulcer = float(np.sqrt(dd_percent.pow(2).mean()))
    worst = float(dd_percent.min())
    return ulcer, worst, dd_percent

ui, mdd, drawdowns = path_risk(close)
print('UI:', round(ui, 2), '最大回撤%:', round(mdd, 2))
print('UI不超过最深回撤绝对值:', ui <= abs(mdd) + 1e-10)
```

每个回撤的绝对值都不超过全段最深回撤，所以均方根也不会超过它，即`UI <= |maxDD|`。这是输入有效时的数学关系，检查通过不能代替日期、复权或价格质量核验。

对本文的有限正值价格，百分比回撤大于-100%且不高于0，UI也位于0至100之间。实际使用没有统一的“高低风险分界线”，与数学上没有上界是两回事。允许负净值或换成对数回撤，会改变问题定义和适用范围。

历史记录中，一组标记为2026-10-04、使用当时SDK 0.1.4的贵州茅台数据，报告约500个价格观察，UI **15.36**、最大回撤 **-27.92%**。本文只保留这组历史数字用于说明，没有重新运行SDK或复现实测，也不把0.1.4作为当前依赖版本。

## 4. 把收益放进来时，先统一年化与基准

马丁比率通常使用相对基准的收益除以UI。这里把无风险年化假设设为0，得到简化版本；设为其他数值时要说明依据，不能把演示变量当作当前市场利率。

```python
holding_return = float(close.iloc[-1] / close.iloc[0] - 1.0)
interval_count = len(close) - 1
years = interval_count / 252.0
annual_growth = (1.0 + holding_return) ** (1.0 / years) - 1.0
benchmark_annual = 0.0
annual_excess_percent = 100.0 * (annual_growth - benchmark_annual)
martin_ratio = annual_excess_percent / ui if ui > 0 else np.nan
calmar_ratio = annual_excess_percent / abs(mdd) if mdd < 0 else np.nan
print('CAGR%:', round(annual_growth * 100, 2))
print('Martin:', round(martin_ratio, 3), 'Calmar:', round(calmar_ratio, 3))
```

500个收盘观察通常只有499个相邻收益间隔。用交易年252换算历时是一种近似，停牌、缺数或特殊采样情况下还应按实际日期重新定义年化。只比较比率名称，却给分子使用不同历时，可能比指标选择本身带来更大误差。

同一历史例子报告CAGR **-1.49%**、马丁比率 **-0.097**。它按当时样本及近似年化约定记录，不能冒充上述代码使用当前窗口算出的结果。负值表示该收益定义低于给定基准，不是对所有投资者适用的价值判断。

## 5. 三只股票的比较，不能只写相同count

相同请求根数不保证相同日期区间。这里批量读取三只股票，再明确取共同观察集合，并输出保留的区间。

```python
codes = ['600519.SH', '000001.SZ', '601318.SH']
loaded = qd.klines.batch(codes, period='1d', count=500,
                         adjust='forward', to_dataframe=True)
paths = {}
for code in codes:
    if code not in loaded:
        raise ValueError(f'{code}缺少返回数据')
    paths[code] = price_path(loaded[code])
common = pd.concat(paths, axis=1, join='inner').dropna().sort_index()
if len(common) < 2:
    raise ValueError('共有观察不足')
print('共同区间:', common.index[0], common.index[-1], '观察数:', len(common))
for code in codes:
    measure, deepest, _ = path_risk(common[code])
    print(code, 'UI=', round(measure, 2), '最大回撤%=', round(deepest, 2))
```

日期交集只是对齐，不会补回缺失的交易日。若交集中遗漏了实际高点或深回撤日，指标也会变化，应结合所需交易日历和缺数原因检查。完整研究还要统一频率和样本起点，不能一只股票用一年前高点，另一只用三年前高点，却把差别全归因于“持有体验”。

这组历史材料另记录`000001.SZ`的UI **10.70**与最大回撤 **-19.57%**，`601318.SH`的UI **15.98**与最大回撤 **-34.32%**。它们仅说明那一观察窗的路径差异，没有提供当前股票的风险排名或未来预测。

## 6. 几个容易反过来理解的地方

| 问题 | 本文采用的解释 |
| --- | --- |
| UI是否年化 | 不是，只是观察集合中回撤百分数的均方根 |
| 起点以前的高点是否记住 | 不记住，累计高点从本段起点开始 |
| 时间越长是否一定UI越大 | 不一定，求平均且新增路径不同 |
| Martin是否必然比Calmar严格 | 不成立，同一正分子下UI更小反而使比率更大 |
| 百分比回撤能否随意换对数 | 不能，非线性变换可能改变数值和排序 |
| UI是否预测未来 | 不预测，描述历史回撤路径 |

基于同一正收益分子时，UI不超过最大回撤绝对值，马丁比率通常不小于卡玛；负分子时数值大小关系会反向。这是单位与定义带来的结果，不适合用“哪个数字更高”直接判断工具优劣。UI为0时也不要将比率写成一个看似极好的无穷大结果。

## 7. FAQ

**Q：1. UI多大才需要警惕？**

**A：** 先比较同一日期、频率和收益口径下的路径，再结合最大回撤、持续时间和资金使用要求。不同窗口不存在通用实务阈值；数学范围明确，也不代表某个固定数字适用于所有资产。

**Q：2. 它与Calmar究竟怎么比较？**

**A：** UI是风险统计，Calmar是收益风险比。与Calmar结构更接近的是Martin，它用UI作分母。统一收益分子之后再比较，尤其要注意百分数、无风险基准和年化历时，不能说Martin一定比Calmar更严格。

**Q：3. 批量计算UI需要什么数据权限？**

**A：** 接口访问需要API Key。单股、批量及标的池的历史范围、额度以当前账户和官方说明为准。全市场计算还需要一致样本和缺数规则，小规模代码验证不等于全市场数据条件已经具备。

## 8. 小结

UI有用之处，在于让“最深跌过多少”之外的路径也进入统计。它的解释仍需依赖观察窗和数据定义，马丁比率则进一步引入收益与基准。先把这些口径对齐，再比较数字，才能避免把一个历史描述误当成未来风险结论。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
