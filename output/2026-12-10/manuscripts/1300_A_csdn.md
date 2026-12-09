# Python计算因子IC：截面配对、5日未来收益与IC_IR

**一句话回答：** 在每个日期把多只股票的因子值与同一批股票的未来收益配对，计算Spearman相关得到rank IC，再统计IC均值、IC_IR和正值占比，可以检查样本中的排序关系。IC不是单只股票的时间序列相关，也不能凭均值和比值直接证明因子稳定赚钱。

## 1. 先分清预测变量、事后标签和交易收益

回测赚钱可能来自仓位、择时或市场整体上涨，不能单独说明选股排序有用。IC关注同一个截面：因子排名高的股票，在之后指定区间的收益排名是否也高。普通IC使用Pearson线性相关，rank IC使用Spearman，即对秩求相关，对数值尺度和极端幅度通常更不敏感，但仍会受异常样本、并列值和样本选择影响。

本文将t日收盘后得到的20日动量作为因子，把t日至t+5日收盘收益作为事后标签。计算标签必然需要未来数据，这是研究评价所需；标签绝不能流入t日因子或实时决策。收盘后才能知道的信号也不能直接假设成交在同一个收盘价，因此这里是排序检验，不是可执行交易收益的回测。

## 2. 取前120只股票，拼成日期与证券面板

以下代码块按顺序组成一个研究示例。Spearman计算还需要SciPy；调用数据接口需要有效环境变量和对应权限。

```bash
pip install quantdash pandas numpy scipy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
quotes = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
if quotes is None or quotes.empty or 'symbol' not in quotes:
    raise ValueError('没有可用的股票清单')
symbols = quotes['symbol'].dropna().drop_duplicates().tolist()[:120]
if len(symbols) < 20:
    raise ValueError('示例至少需要20个候选证券')
data = qd.klines.batch(
    symbols, period='1d', count=320,
    adjust='forward', to_dataframe=True,
)
closes = {}
missing = []
for symbol in symbols:
    frame = data.get(symbol)
    if frame is None or frame.empty:
        missing.append(symbol)
        continue
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    if frame['trade_date'].duplicated().any():
        raise ValueError(f'{symbol}: 日期重复')
    series = pd.to_numeric(frame.set_index('trade_date')['close'], errors='raise')
    series = series.sort_index().astype(float)
    valid = np.isfinite(series.to_numpy()) & series.gt(0).to_numpy()
    closes[symbol] = series.where(valid)
px = pd.DataFrame(closes).sort_index()
if px.empty:
    raise ValueError('没有可用的价格面板')
threshold = int(np.ceil(len(px) * 0.9))
px = px.dropna(axis=1, thresh=threshold)
print('未返回数据的证券:', missing)
print('面板形状:', px.shape, '价格起止:', px.index.min(), px.index.max())
```

`klines.batch`返回按证券分开的表，本地再拼成宽表；并发调用的实际速度取决于网络、权限和请求规模，不能在没有计时记录时承诺快多少。这里取的是当前清单顺序中的前120只，不是随机样本，也不是完整全市场。320是请求根数，要以实际返回区间为准。

90%覆盖率筛选只去除面板内缺失较多的列，不能据此断定缺失一定来自停牌。整段区间筛选会使用研究期之后才知道的完整性信息，所以它是事后演示样本定义；正式时点研究需要使用当时已知的上市状态和可用历史，不能让未来完整度决定过去股票池。面板采用日期并集，若整个样本在某个交易日都缺数据，那个日期不会自动出现；严谨研究须另用可信交易日历核对，不能把自然日、行号与交易日混同。

## 3. 对齐20日因子与5日远期标签

```python
LOOKBACK = 20
FWD = 5
mom = px / px.shift(LOOKBACK) - 1
fwd = px.shift(-FWD) / px - 1
```

`mom`仅使用当前及较早的价格；`fwd`将5个面板交易位置之后的价格对齐到今天。负方向shift在标签里是正确的，在信号里则会泄漏未来信息。反过来，把标签写成正方向shift只是把它换成了过去收益，属于检验问题定义错误，不能笼统称为“偷看未来”。

缺失值不前向填充，避免自动把停牌或缺数解释成零收益。即使两个端点都有价格，中间是否跨缺口、5个位置是否对应期望交易区间，仍要核对；本文没有编造日历接口。前复权是这里采用的统一收益口径，其他经过验证的一致口径也可研究，不能混用复权与未复权端点。历史研究还要留意复权序列的时点可得性。

## 4. 每隔5个位置计算一次rank IC

```python
ics = {}
for position in range(LOOKBACK, len(px.index) - FWD, FWD):
    pair = pd.concat(
        [mom.iloc[position].rename('factor'),
         fwd.iloc[position].rename('future_return')], axis=1,
    ).replace([np.inf, -np.inf], np.nan).dropna()
    if len(pair) < 20:
        continue
    if pair['factor'].nunique() < 2 or pair['future_return'].nunique() < 2:
        continue
    coefficient = pair['factor'].corr(pair['future_return'], method='spearman')
    if pd.notna(coefficient):
        ics[px.index[position]] = float(coefficient)
ics = pd.Series(ics, dtype=float, name='rank_ic').sort_index()
if len(ics) < 2:
    raise ValueError('可用IC截面不足，不能解释IC_IR')
ic_mean = float(ics.mean())
ic_std = float(ics.std(ddof=1))
ic_ir = ic_mean / ic_std if ic_std > 0 else np.nan
positive_share = float(ics.gt(0).mean())
print('截面数:', len(ics))
print('IC均值:', round(ic_mean, 4), 'IC_IR:', round(ic_ir, 3))
print('正IC占比:', round(positive_share, 3))
```

每个截面只保留因子和标签都有效的股票，且至少20只；这只是示例的最低筛选条件，不代表统计显著性保证。因子或收益全相同时相关系数没有定义，需要跳过，而不是填成0。IC_IR采用样本标准差`ddof=1`，这里没有年化，也没有把标准差为0的比值硬写为无穷大。

截面步长等于FWD，使这组5日标签区间不重叠。但过去20日动量窗口仍可能重叠，IC也可能受市场状态影响而存在自相关。每天取5日标签会增加相邻观察的依赖性，不意味着样本IC标准差一定降低或IC_IR一定变大；主要问题是不能把相关观察当成同样多的独立证据。

## 5. 历史数值怎样读，不能怎样外推

一组标记为2026-10-04、记录SDK 0.1.4的历史示例，报告117只股票、59个截面，IC均值 **-0.0521**、IC_IR **-0.298**、正IC占比 **0.407**。这些数值仅对应那组历史样本，本文未重新取数或复现实测，版本号也不是当前安装要求。

在那个样本中，较高的20日动量与较低的后续5日收益排名有关联，呈现负向关系。不能据此推广成“A股短周期动量一直反转”，也不能看到负号就当场反向交易。因子方向若依据这段样本选择，必须在独立区间继续验证，避免事后挑选方向。

常见经验会把`|IC均值| > 0.03`、`|IC_IR| > 0.3`作为观察起点。它们不是通用合格线，会随持有期、股票池、因子结构和样本量变化；IC_IR绝对值大也不能排除数据偏差或反复试验造成的偶然结果。

## 6. 参数与结果口径

| 项目 | 本文定义 | 必须同时记录 |
| --- | --- | --- |
| LOOKBACK | 20个面板交易位置 | 因子可得时刻与历史覆盖 |
| FWD | 未来5个交易位置 | 标签端点与执行口径差异 |
| 截面步长 | 5 | 不重叠标签仍可能有相关性 |
| rank IC | Spearman截面相关 | 成对样本数、常数列与并列秩 |
| IC均值 | 有效截面相关的算术均值 | 正负方向与区间依赖 |
| IC_IR | 均值/样本标准差 | 非年化，零标准差未定义 |
| 正IC占比 | IC大于0的截面比例 | 不是交易胜率 |

## 7. 研究中的边界

当前股票池无法自动重建历史退市和成分变化；全区间缺失筛选也会产生时点偏差。应将这些偏差与因子公式分开记录。扩大到全池和更长区间，有助于观察不同市场阶段，但同时增加数据质量、行业结构和多重检验问题，不能只看扩大后哪个数字更漂亮。

IC不计算手续费、冲击成本、换手或容量，正IC也不等于可获得正净收益。分行业、分市值的横截面关系以及样本外检验可以补充判断，不能用一个总体相关代替全部分析。本文未运行行情调用、因子计算或策略回测。

## 8. FAQ

**Q：1. 普通IC和rank IC应如何选？**

**A：** 如果问题是排序一致性，可以先看Spearman；如果关心线性关系的强弱，再结合Pearson。秩相关通常对极端幅度不那么敏感，但它也会受并列值、样本范围和异常记录影响，不能省略数据检查。

**Q：2. 负IC说明因子完全没用吗？**

**A：** 负值描述的是这组样本中的反向关系，不必立即丢弃。可以把反向关系作为后续独立验证的假设；若符号和大小随区间反复变化，单次负值没有足够使用依据。还要考察交易成本、可执行时点和样本外稳定性。

**Q：3. 批量数据是否需要付费？**

**A：** 访问需要有效API Key，`universes`和`klines.batch`的可用范围、额度与历史长度取决于当前账户权限及官方说明。少量证券可以验证代码流程，但不能把小样本跑通当成截面研究已经有充分统计证据。

## 9. 小结

IC检验的关键不是相关函数本身，而是截面样本、因子时点和未来标签是否对应。把股票池、缺失筛选、步长及标准差口径写清，再解释IC均值、IC_IR与正值比例，得到的结论才有明确适用范围。它是因子研究的一步，不是盈利证明。

## 10. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
