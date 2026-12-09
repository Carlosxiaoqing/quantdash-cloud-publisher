# 因子IC为负还值得研究吗？用一套截面检验把问题说清

**一句话回答：** IC为负，只能说明指定样本里因子值与未来收益出现反向关系；是否值得继续研究，要同时看数据时点、样本选择、IC分布和独立区间表现。可以用多只股票的前复权收盘价构造20日动量，再与未来5日收益逐截面配对，计算rank IC和IC_IR，但这些统计不能直接代替策略收益。

## 1. 相关系数究竟在回答什么问题

假设今天把一批股票按某个因子排序，几天后再按收益排序：两个次序有多一致，是rank IC关心的内容。它把选股排序与仓位、择时、手续费等问题暂时分开。回测赚钱可能只是持有市场风险暴露，IC可以补充观察因子与相对收益的关系，却也不是对因子“有用或无用”的最终裁决。

普通IC计算Pearson线性相关，rank IC计算Spearman秩相关。后者较少依赖极端收益幅度，适合研究排序；并列值、数据异常和股票池范围依然会影响结果。每个IC都来自同一天的多只股票，不能把一只股票的历史动量与历史收益相关叫成这里的截面IC。

下面的标签是t日至t+5日收盘收益。t日因子只使用t日及此前数据，未来价格仅在事后评价时出现。如果信号要到收盘后才能形成，交易实现还必须重新定义成交时点；本文不会把这个收盘标签当作已经可执行的策略净收益。

## 2. 先把证券、日期和缺失记录放进面板

代码依次执行即可形成研究流程，依赖pandas、NumPy和支持Spearman计算的SciPy。SDK从环境读取API Key，示例中没有真实凭据。

```bash
pip install quantdash pandas numpy scipy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
listing = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
if listing is None or listing.empty or 'symbol' not in listing:
    raise ValueError('候选清单缺失')
codes = listing['symbol'].dropna().drop_duplicates().tolist()[:120]
if len(codes) < 20:
    raise ValueError('候选证券太少')
frames = qd.klines.batch(
    codes, period='1d', count=320,
    adjust='forward', to_dataframe=True,
)
columns = {}
not_returned = []
for code in codes:
    table = frames.get(code)
    if table is None or table.empty:
        not_returned.append(code)
        continue
    table = table.copy()
    table['trade_date'] = pd.to_datetime(table['trade_date'], errors='raise')
    if table['trade_date'].duplicated().any():
        raise ValueError(f'{code}有重复日期')
    price = pd.to_numeric(table.set_index('trade_date')['close'], errors='raise')
    price = price.astype(float).sort_index()
    price = price.where(np.isfinite(price.to_numpy()) & price.gt(0).to_numpy())
    columns[code] = price
px = pd.DataFrame(columns).sort_index()
if px.empty:
    raise ValueError('面板为空')
required_observations = int(np.ceil(0.9 * len(px)))
px = px.dropna(axis=1, thresh=required_observations)
print('缺项:', not_returned)
print('保留证券:', len(px.columns), '日期数:', len(px.index))
print(px.index.min(), px.index.max())
```

前120只只是当前清单的一个子集，清单顺序也不等于随机抽样。`count=320`请求的是价格根数，实际区间、上市长度和可用数据要看返回结果；批量调用也不能保证每个证券都有完整表。这里保留了未返回项，不把部分面板误称为完整全市场。

按90%完整度剔除列，会用到整个研究窗口的信息。它适合展示如何清理一个事后样本，放到历史时点选股中却需要改成当时已知的规则，否则未来才知道的数据完整性就参与了过去筛选。缺失可能来自停牌、次新或取数问题，不能看到空值就统一解释为停牌。

还有一个容易忽略的细节：宽表索引来自现有数据的日期并集，不是独立的交易日历。若全体样本某天都缺数，索引不会替你补出来；因此下面的“5日”严格说是5个面板交易位置，需要与可信日历核对才可作严谨交易日解释。

## 3. 用过去收益做因子，用之后收益做评价标签

```python
LOOKBACK, FWD = 20, 5
factor = px / px.shift(LOOKBACK) - 1
future_return = px.shift(-FWD) / px - 1
```

过去20日动量的分子是今天收盘价，分母在较早位置；未来5日标签则把之后的价格移到当前日期上。`shift(-FWD)`用于研究标签没有问题，实时信号中出现这样的未来读取就会泄漏信息。若误写成正方向shift，测到的是与过去收益的关系，问题定义已经变化，并不是一种合法的远期预测验证。

代码不填补缺数，也不把非有限价格保留下来；因子或标签缺少端点就不参与该截面。端点之间仍可能跨停牌或缺口，正式研究需检查实际时间跨度。示例用前复权保持收益口径一致，但不能把它说成唯一可用的收益定义，更不能在一段收益里混用两套复权规则。历史数据还应核对当时可获得的调整信息。

## 4. 一次截面相关怎样变成一串IC

这里每隔5个位置取一个截面，与5日标签的跨度一致。只有配对后至少20只、两列都不是常数时，才计算Spearman相关。

```python
observations = {}
for location in range(LOOKBACK, len(px.index) - FWD, FWD):
    samples = pd.concat(
        [factor.iloc[location].rename('x'),
         future_return.iloc[location].rename('y')], axis=1,
    ).replace([np.inf, -np.inf], np.nan).dropna()
    if len(samples) < 20:
        continue
    if samples['x'].nunique() < 2 or samples['y'].nunique() < 2:
        continue
    value = samples['x'].corr(samples['y'], method='spearman')
    if pd.notna(value):
        observations[px.index[location]] = float(value)
ic = pd.Series(observations, dtype=float, name='rank_ic').sort_index()
if len(ic) < 2:
    raise ValueError('有效截面不足')
mean_ic = float(ic.mean())
std_ic = float(ic.std(ddof=1))
ratio = mean_ic / std_ic if std_ic > 0 else np.nan
print('截面数:', len(ic), 'IC均值:', round(mean_ic, 4))
print('IC_IR:', round(ratio, 3), '正IC占比:', round(float(ic.gt(0).mean()), 3))
```

FWD步长减少了标签窗口的重叠，不会自动消除所有时间依赖。因子自身的20日窗口仍重叠，市场状态也会延续。相邻5日标签每天都取会带来相关性，但不能机械地说“IC标准差必然低估、IC_IR必然虚高”；更稳妥的说法是独立证据数量比观察条数少，显著性和稳定性不能直接按独立样本解释。

IC_IR是IC均值除以样本标准差，本例不做年化。它可以为负，绝对值反映同一方向相对于波动的程度；标准差为0时比值不作定义。正IC占比是截面统计的正号比例，不是股票胜率，更不是策略盈利交易比例。

## 5. 负数示例真正支持的结论

一组历史记录标记为2026-10-04，使用当时SDK 0.1.4，报告117只股票、59个有效截面：平均IC为 **-0.0521**，IC_IR为 **-0.298**，正IC占比为 **0.407**。这些是那组历史条件下的结果，不是本文本轮取数所得，也不能沿用版本号声称当前SDK必须安装0.1.4。

这组数字支持的判断很有限：该样本中，过去20日涨幅排名更靠前，与后续5日收益排名更靠后相关。若将它当作反转假设，应在未参与方向选择的新区间检验。不能把单段结果变成整个A股市场永远适用的经验，更不能看到负号后就把因子乘以-1，再把同一段历史当成独立验证。

有些研究会参考`|IC均值| > 0.03`或`|IC_IR| > 0.3`。可以把它们当作阅读统计的经验起点，不应当作普适门槛。换一个股票池、标签跨度或样本窗口，分布就可能不同；反复测试多个因子再挑最好者，还会引入多重选择偏差。

## 6. 结果旁边应保留哪些说明

| 研究环节 | 这里的口径 | 解读时的限制 |
| --- | --- | --- |
| 股票范围 | 当前CN_Stock前120只 | 不代表历史完整成分或退市股票 |
| 回看 | LOOKBACK=20 | 需核对信号形成时刻 |
| 标签 | FWD=5 | 收盘标签不等于实际成交收益 |
| 截面间隔 | 5个位置 | 标签不重叠仍可能存在相关性 |
| 相关方法 | Spearman | 常数、并列值与异常数据要处理 |
| IC_IR | 均值/`std(ddof=1)` | 本文不年化，也不是显著性检验 |
| 正值比例 | IC大于0的占比 | 不可解释成交易胜率 |

正式研究可以继续做更长区间、不同市场阶段和行业/市值分层分析，也要修正当前名单带来的幸存者偏差。扩大样本不是简单把前120改成更多数字：还涉及历史成分、数据权限、缺失规则和交易可行性。IC本身没有计入手续费、冲击、换手和容量，这些仍需在执行策略中分析。

## 7. FAQ

**Q：1. IC为负，是不是说明方向反过来就能用？**

**A：** 负号可以提示一个反向关系假设，但不能直接推出可交易价值。需要把选择方向的样本与验证样本分开，再检查符号稳定性、成本和执行时点。方向不重要并不等于可以事后随意翻转方向。

**Q：2. Pearson与Spearman有什么实际区别？**

**A：** 前者看数值间线性关系，后者更关注排序关系。若目标是比较选股名次，可以先查看rank IC，同时用普通IC观察极端数值是否左右结果。两者都需要有效配对样本，不能靠切换相关方法掩盖数据问题。

**Q：3. 跑这个流程是否涉及付费权限？**

**A：** API Key、历史范围、请求额度及标的池/批量接口权限以当前账户和官方说明为准。小规模运行有助于检查数据结构，却无法代替足够的跨股票样本，也不能据此推断全市场研究一定有相同访问条件。

## 8. 小结

因子体检最先要核对的是数据关系：今天已知什么，未来标签从哪里来，同一天哪些股票真正成对有效。之后再看IC方向、均值、波动和正值比例，结论才有边界。本文保留了完整计算流程，但未执行行情请求、因子统计或任何收益回测。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
