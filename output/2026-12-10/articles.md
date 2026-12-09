# QuantDash 2026-12-10 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-10_1300_A_csdn -->
#### CSDN

来源：Sheet2 第79行｜如何用 Python 算因子 IC（信息系数）？

标题：Python计算因子IC：截面配对、5日未来收益与IC_IR

摘要：完整实现当前池前120只、320根价格面板上的20日动量与5日远期收益rank IC，说明缺失筛选、标签时点、非重叠标签和IC_IR边界。

正文：

**一句话回答：** 在每个日期把多只股票的因子值与同一批股票的未来收益配对，计算Spearman相关得到rank IC，再统计IC均值、IC_IR和正值占比，可以检查样本中的排序关系。IC不是单只股票的时间序列相关，也不能凭均值和比值直接证明因子稳定赚钱。

##### 1. 先分清预测变量、事后标签和交易收益

回测赚钱可能来自仓位、择时或市场整体上涨，不能单独说明选股排序有用。IC关注同一个截面：因子排名高的股票，在之后指定区间的收益排名是否也高。普通IC使用Pearson线性相关，rank IC使用Spearman，即对秩求相关，对数值尺度和极端幅度通常更不敏感，但仍会受异常样本、并列值和样本选择影响。

本文将t日收盘后得到的20日动量作为因子，把t日至t+5日收盘收益作为事后标签。计算标签必然需要未来数据，这是研究评价所需；标签绝不能流入t日因子或实时决策。收盘后才能知道的信号也不能直接假设成交在同一个收盘价，因此这里是排序检验，不是可执行交易收益的回测。

##### 2. 取前120只股票，拼成日期与证券面板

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

##### 3. 对齐20日因子与5日远期标签

```python
LOOKBACK = 20
FWD = 5
mom = px / px.shift(LOOKBACK) - 1
fwd = px.shift(-FWD) / px - 1
```

`mom`仅使用当前及较早的价格；`fwd`将5个面板交易位置之后的价格对齐到今天。负方向shift在标签里是正确的，在信号里则会泄漏未来信息。反过来，把标签写成正方向shift只是把它换成了过去收益，属于检验问题定义错误，不能笼统称为“偷看未来”。

缺失值不前向填充，避免自动把停牌或缺数解释成零收益。即使两个端点都有价格，中间是否跨缺口、5个位置是否对应期望交易区间，仍要核对；本文没有编造日历接口。前复权是这里采用的统一收益口径，其他经过验证的一致口径也可研究，不能混用复权与未复权端点。历史研究还要留意复权序列的时点可得性。

##### 4. 每隔5个位置计算一次rank IC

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

##### 5. 历史数值怎样读，不能怎样外推

一组标记为2026-10-04、记录SDK 0.1.4的历史示例，报告117只股票、59个截面，IC均值 **-0.0521**、IC_IR **-0.298**、正IC占比 **0.407**。这些数值仅对应那组历史样本，本文未重新取数或复现实测，版本号也不是当前安装要求。

在那个样本中，较高的20日动量与较低的后续5日收益排名有关联，呈现负向关系。不能据此推广成“A股短周期动量一直反转”，也不能看到负号就当场反向交易。因子方向若依据这段样本选择，必须在独立区间继续验证，避免事后挑选方向。

常见经验会把`|IC均值| > 0.03`、`|IC_IR| > 0.3`作为观察起点。它们不是通用合格线，会随持有期、股票池、因子结构和样本量变化；IC_IR绝对值大也不能排除数据偏差或反复试验造成的偶然结果。

##### 6. 参数与结果口径

| 项目 | 本文定义 | 必须同时记录 |
| --- | --- | --- |
| LOOKBACK | 20个面板交易位置 | 因子可得时刻与历史覆盖 |
| FWD | 未来5个交易位置 | 标签端点与执行口径差异 |
| 截面步长 | 5 | 不重叠标签仍可能有相关性 |
| rank IC | Spearman截面相关 | 成对样本数、常数列与并列秩 |
| IC均值 | 有效截面相关的算术均值 | 正负方向与区间依赖 |
| IC_IR | 均值/样本标准差 | 非年化，零标准差未定义 |
| 正IC占比 | IC大于0的截面比例 | 不是交易胜率 |

##### 7. 研究中的边界

当前股票池无法自动重建历史退市和成分变化；全区间缺失筛选也会产生时点偏差。应将这些偏差与因子公式分开记录。扩大到全池和更长区间，有助于观察不同市场阶段，但同时增加数据质量、行业结构和多重检验问题，不能只看扩大后哪个数字更漂亮。

IC不计算手续费、冲击成本、换手或容量，正IC也不等于可获得正净收益。分行业、分市值的横截面关系以及样本外检验可以补充判断，不能用一个总体相关代替全部分析。本文未运行行情调用、因子计算或策略回测。

##### 8. FAQ

**Q：1. 普通IC和rank IC应如何选？**

**A：** 如果问题是排序一致性，可以先看Spearman；如果关心线性关系的强弱，再结合Pearson。秩相关通常对极端幅度不那么敏感，但它也会受并列值、样本范围和异常记录影响，不能省略数据检查。

**Q：2. 负IC说明因子完全没用吗？**

**A：** 负值描述的是这组样本中的反向关系，不必立即丢弃。可以把反向关系作为后续独立验证的假设；若符号和大小随区间反复变化，单次负值没有足够使用依据。还要考察交易成本、可执行时点和样本外稳定性。

**Q：3. 批量数据是否需要付费？**

**A：** 访问需要有效API Key，`universes`和`klines.batch`的可用范围、额度与历史长度取决于当前账户权限及官方说明。少量证券可以验证代码流程，但不能把小样本跑通当成截面研究已经有充分统计证据。

##### 9. 小结

IC检验的关键不是相关函数本身，而是截面样本、因子时点和未来标签是否对应。把股票池、缺失筛选、步长及标准差口径写清，再解释IC均值、IC_IR与正值比例，得到的结论才有明确适用范围。它是因子研究的一步，不是盈利证明。

##### 10. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第58行｜如何用 Python 计算抛物线 SAR（Parabolic SAR）指标？

标题：Python实现抛物线SAR：加速因子、翻转顺序与初始化边界

摘要：完整实现0.02/0.20 SAR及初始多头、前两根约束和反转优先顺序，区分内部状态、收盘位置变化和实际停损执行。

正文：

**一句话回答：** SAR用上一期点位、趋势极值EP和加速因子AF递推候选位置，再结合前两根高低价约束及反向穿越条件更新趋势。用前复权日线可减少公司行动造成的机械缺口，但初始化、触发先后和外包日处理必须明确，不能仅凭公式名称就保证与所有软件数值一致。

##### 1. 为什么要把递推细节写出来

抛物线SAR由Wilder提出，常被用于趋势跟踪和移动停损研究。向上趋势的点位通常位于价格下方，向下趋势则通常位于上方；AF会在趋势扩展时逐步增加，使点位向EP靠近。指标给出的是计算规则，不是保证成交的止损单。

只知道`SAR_next = SAR_prev + AF * (EP - SAR_prev)`还不够。AF何时增加、翻转时使用哪个EP、最初假设哪个方向，以及当天同时创新高又跌破候选线时怎样处理，都会影响结果。TA-Lib安装是否方便与算法正确性是两件事；自行实现也不能省略这些约定。

##### 2. 取得250根一致口径的日线

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
df = qd.klines.get(
    '600519.SH', period='1d', count=250,
    adjust='forward', to_dataframe=True,
)
if df is None or df.empty:
    raise ValueError('日线为空')
df = df.copy()
df['trade_date'] = pd.to_datetime(df['trade_date'], errors='raise')
df = df.sort_values('trade_date').reset_index(drop=True)
if df['trade_date'].duplicated().any():
    raise ValueError('交易日期重复')
for column in ['high', 'low', 'close']:
    df[column] = pd.to_numeric(df[column], errors='raise').astype(float)
prices = df[['high', 'low', 'close']]
if not np.isfinite(prices.to_numpy()).all() or prices.le(0).any().any():
    raise ValueError('价格必须为有限正数')
if (df['high'] < df['low']).any():
    raise ValueError('最高价低于最低价')
if ((df['close'] < df['low']) | (df['close'] > df['high'])).any():
    raise ValueError('收盘价不在高低价区间内')
if len(df) < 2:
    raise ValueError('至少需要两根价格')
print('实际根数:', len(df), '末条日期:', df['trade_date'].iloc[-1])
```

SAR依赖高低价，跨除权日直接使用未复权序列可能出现与正常交易波动不同的机械缺口。本文选用`adjust='forward'`统一价格尺度；也可以研究经验证的其他一致调整口径，但不能混合不同口径的高低收。前复权历史值还可能在之后的公司行动后重算，历史回测需要保存当时可见的快照。250是请求数量，不是保证得到完整250根。

##### 3. 实现一个明确初始化和翻转顺序的SAR版本

下面固定初始多头、首根SAR为首根最低价，初始EP为首根最高价。每根先用上一期的状态生成候选线，约束后先判断是否翻转；没有翻转才用当前极值更新EP和AF。这避免在外包日先把当前新高加入EP，再把它误当成“上一段已知极值”用于同一天反转。

```python
def parabolic_sar(high, low, af_step=0.02, af_max=0.20):
    if not 0 < af_step <= af_max <= 1:
        raise ValueError('需要0 < af_step <= af_max <= 1')
    if not high.index.equals(low.index):
        raise ValueError('高低价索引必须一致')
    h = high.to_numpy(dtype=float)
    l = low.to_numpy(dtype=float)
    if len(h) < 2 or not np.isfinite(h).all() or not np.isfinite(l).all():
        raise ValueError('样本不足或包含非有限值')
    if (h <= 0).any() or (l <= 0).any() or (h < l).any():
        raise ValueError('高低价非法')
    sar = np.empty(len(h), dtype=float)
    state_up = np.empty(len(h), dtype=bool)
    up = True
    acceleration = af_step
    extreme = h[0]
    sar[0] = l[0]
    state_up[0] = up
    for i in range(1, len(h)):
        candidate = sar[i - 1] + acceleration * (extreme - sar[i - 1])
        if up:
            candidate = min(candidate, l[i - 1], l[max(i - 2, 0)])
            if l[i] < candidate:
                up = False
                sar[i] = extreme
                extreme = l[i]
                acceleration = af_step
            else:
                sar[i] = candidate
                if h[i] > extreme:
                    extreme = h[i]
                    acceleration = min(acceleration + af_step, af_max)
        else:
            candidate = max(candidate, h[i - 1], h[max(i - 2, 0)])
            if h[i] > candidate:
                up = True
                sar[i] = extreme
                extreme = h[i]
                acceleration = af_step
            else:
                sar[i] = candidate
                if l[i] < extreme:
                    extreme = l[i]
                    acceleration = min(acceleration + af_step, af_max)
        state_up[i] = up
    return pd.DataFrame({'SAR': sar, 'trend_up': state_up}, index=high.index)

computed = parabolic_sar(df['high'], df['low'])
df[['SAR', 'trend_up']] = computed
state = pd.Series('相等', index=df.index, dtype='object')
state.loc[df['close'] > df['SAR']] = '多'
state.loc[df['close'] < df['SAR']] = '空'
df['pos'] = state
print(df[['trade_date', 'close', 'SAR', 'pos', 'trend_up']].tail(8).to_string(index=False))
```

`trend_up`是递推内部状态，`pos`是收盘价相对SAR的描述，两者不要混为同一变量。日内同时跨越多个关键位置的外包日，只有OHLC无法重建先后路径；不同SAR实现对它的处理可能不同，甚至影响当日状态解释。因此这是一个约定清楚的实现版本，不宣称逐点复现所有终端或所有库。

##### 4. 分别识别算法翻转与收盘位置变化

```python
df['flip'] = df['trend_up'].ne(df['trend_up'].shift())
confirmed = df.loc[df['flip'] & df.index.to_series().gt(0)]
print(confirmed[['trade_date', 'close', 'SAR', 'trend_up']].tail(5).to_string(index=False))
close_position_changed = df['pos'].ne(df['pos'].shift()) & df.index.to_series().gt(0)
print('收盘相对位置变化:')
print(df.loc[close_position_changed, ['trade_date', 'close', 'SAR', 'pos']].tail(5).to_string(index=False))
```

内部状态从空转多或多转空，与收盘相对线的位置变化是两个可观察事件。相等单独标记，不把它无条件归到空头。使用当前完整高低价得到的翻转，只能在这些价格已经发生后确认；若用日线研究执行策略，还需要给出收盘确认或日内触发的具体时点，不能事后用全日最高最低价假设早已成交。

##### 5. 参数及移动停损的含义

| 量 | 本文取值或定义 | 作用与边界 |
| --- | --- | --- |
| `af_step` | 0.02 | 趋势出现新极值时增加AF |
| `af_max` | 0.20 | 限制AF上限，不是最大亏损比例 |
| EP | 当前趋势记录的极值 | 向上看高价，向下看低价 |
| 前两根约束 | 上行取较低低价，下行取较高高价 | 不包含当前根进入约束 |
| 初始方向 | 多头 | 会影响初始点位及早期翻转 |
| `SAR` | 递推点位 | 是研究参考位置，不保证实际成交 |

```python
last = df.iloc[-1]
if bool(last['trend_up']):
    print(f"上行状态，SAR参考位置={last['SAR']:.2f}")
else:
    print(f"下行状态，SAR参考位置={last['SAR']:.2f}")
```

把SAR作为移动停损研究时，还必须区分参考价、触发价和实际成交价。跳空可能越过线，涨跌停与流动性也可能阻止成交；“跌破就按SAR价止损”并不是由这个计算函数保证的。A股单纯现货研究里的下行状态，也不等于自动建立空头仓位。

##### 6. 初始化与行情状态的限制

建议至少观察60根可以作为减少开头影响的经验起点，但60根不保证不同初始化已完全收敛。初始多空、EP、等号触发、前两根约束和翻转顺序不同，都可能产生不止“极小误差”，应逐点对照后再比较策略。

增加AF步长或上限会在其他条件相同时使候选线更快向EP移动，但在完整路径上不保证每段都增加相同次数的翻转。横盘时SAR容易反复变向；ADX等趋势过滤可以作为另一套明确规则测试，`ADX < 20`也只是常见经验阈值，不是普遍适用的开关。任何过滤都可能改变样本和执行表现，不能保证减少亏损。

##### 7. FAQ

**Q：1. 0.02和0.20必须固定吗？**

**A：** 可以调整，二者分别控制AF增加步长和上限。先固定默认口径有助于比较实现；之后应在独立区间验证参数，不因某一段曲线更漂亮就确定为更优。

**Q：2. SAR与均线停损哪个更好？**

**A：** SAR随趋势极值和AF递推，均线取决于窗口或平滑系数，响应机制不同。哪个更贴近、触发更早或误触更多，都与参数和价格路径有关，不能把“更快锁定利润”当作固定优势。可以在相同执行条件下比较。

**Q：3. 震荡时频繁翻转怎么办？**

**A：** 先检查行情是否符合趋势跟踪的使用假设，再决定是否引入ADX等过滤。20可以作为待检验的阈值候选，但须同时记录过滤后的样本、机会损失和费用，不能把过滤当成避免亏损的保证。

**Q：4. 单股与批量计算需要什么权限？**

**A：** 行情调用需要有效API Key，历史范围、额度以及`klines.batch`、`universes`的访问能力以当前账户与官方说明为准。本地SAR计算使用pandas和NumPy，不依赖TA-Lib；能算单只不等于已具备全池取数权限。

##### 8. 小结

一个可复核的SAR实现需要同时交代公式、极值约束、翻转顺序和初始化。把递推状态、收盘相对位置和真实执行分开，才能避免“点位算出来就等于已止损”的误解。本文没有运行行情请求、指标计算或回测，也没有承诺与所有软件完全一致。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第79行｜如何用 Python 算因子 IC（信息系数）？

标题：因子IC为负还值得研究吗？用一套截面检验把问题说清

摘要：从负IC是否可用出发，独立解释截面样本、事后标签和方向选择，保留完整面板与IC统计代码及历史117只59截面例子。

正文：

**一句话回答：** IC为负，只能说明指定样本里因子值与未来收益出现反向关系；是否值得继续研究，要同时看数据时点、样本选择、IC分布和独立区间表现。可以用多只股票的前复权收盘价构造20日动量，再与未来5日收益逐截面配对，计算rank IC和IC_IR，但这些统计不能直接代替策略收益。

##### 1. 相关系数究竟在回答什么问题

假设今天把一批股票按某个因子排序，几天后再按收益排序：两个次序有多一致，是rank IC关心的内容。它把选股排序与仓位、择时、手续费等问题暂时分开。回测赚钱可能只是持有市场风险暴露，IC可以补充观察因子与相对收益的关系，却也不是对因子“有用或无用”的最终裁决。

普通IC计算Pearson线性相关，rank IC计算Spearman秩相关。后者较少依赖极端收益幅度，适合研究排序；并列值、数据异常和股票池范围依然会影响结果。每个IC都来自同一天的多只股票，不能把一只股票的历史动量与历史收益相关叫成这里的截面IC。

下面的标签是t日至t+5日收盘收益。t日因子只使用t日及此前数据，未来价格仅在事后评价时出现。如果信号要到收盘后才能形成，交易实现还必须重新定义成交时点；本文不会把这个收盘标签当作已经可执行的策略净收益。

##### 2. 先把证券、日期和缺失记录放进面板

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

##### 3. 用过去收益做因子，用之后收益做评价标签

```python
LOOKBACK, FWD = 20, 5
factor = px / px.shift(LOOKBACK) - 1
future_return = px.shift(-FWD) / px - 1
```

过去20日动量的分子是今天收盘价，分母在较早位置；未来5日标签则把之后的价格移到当前日期上。`shift(-FWD)`用于研究标签没有问题，实时信号中出现这样的未来读取就会泄漏信息。若误写成正方向shift，测到的是与过去收益的关系，问题定义已经变化，并不是一种合法的远期预测验证。

代码不填补缺数，也不把非有限价格保留下来；因子或标签缺少端点就不参与该截面。端点之间仍可能跨停牌或缺口，正式研究需检查实际时间跨度。示例用前复权保持收益口径一致，但不能把它说成唯一可用的收益定义，更不能在一段收益里混用两套复权规则。历史数据还应核对当时可获得的调整信息。

##### 4. 一次截面相关怎样变成一串IC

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

##### 5. 负数示例真正支持的结论

一组历史记录标记为2026-10-04，使用当时SDK 0.1.4，报告117只股票、59个有效截面：平均IC为 **-0.0521**，IC_IR为 **-0.298**，正IC占比为 **0.407**。这些是那组历史条件下的结果，不是本文本轮取数所得，也不能沿用版本号声称当前SDK必须安装0.1.4。

这组数字支持的判断很有限：该样本中，过去20日涨幅排名更靠前，与后续5日收益排名更靠后相关。若将它当作反转假设，应在未参与方向选择的新区间检验。不能把单段结果变成整个A股市场永远适用的经验，更不能看到负号后就把因子乘以-1，再把同一段历史当成独立验证。

有些研究会参考`|IC均值| > 0.03`或`|IC_IR| > 0.3`。可以把它们当作阅读统计的经验起点，不应当作普适门槛。换一个股票池、标签跨度或样本窗口，分布就可能不同；反复测试多个因子再挑最好者，还会引入多重选择偏差。

##### 6. 结果旁边应保留哪些说明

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

##### 7. FAQ

**Q：1. IC为负，是不是说明方向反过来就能用？**

**A：** 负号可以提示一个反向关系假设，但不能直接推出可交易价值。需要把选择方向的样本与验证样本分开，再检查符号稳定性、成本和执行时点。方向不重要并不等于可以事后随意翻转方向。

**Q：2. Pearson与Spearman有什么实际区别？**

**A：** 前者看数值间线性关系，后者更关注排序关系。若目标是比较选股名次，可以先查看rank IC，同时用普通IC观察极端数值是否左右结果。两者都需要有效配对样本，不能靠切换相关方法掩盖数据问题。

**Q：3. 跑这个流程是否涉及付费权限？**

**A：** API Key、历史范围、请求额度及标的池/批量接口权限以当前账户和官方说明为准。小规模运行有助于检查数据结构，却无法代替足够的跨股票样本，也不能据此推断全市场研究一定有相同访问条件。

##### 8. 小结

因子体检最先要核对的是数据关系：今天已知什么，未来标签从哪里来，同一天哪些股票真正成对有效。之后再看IC方向、均值、波动和正值比例，结论才有边界。本文保留了完整计算流程，但未执行行情请求、因子统计或任何收益回测。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-10_1500_A_csdn -->
#### CSDN

来源：Sheet2 第83行｜如何用 Python 筛选创 52 周新低的股票？

标题：Python筛选52周低点：区分贴近低点、盘中新低和收盘破位

摘要：完整区分250观察近低、今日盘中新低、收盘破旧低及今日刷新昨日未刷新，保留260根/300分块全池流程和完整窗口门槛。

正文：

**一句话回答：** 用250个交易观察近似52周时，必须区分“收盘贴近包含今天的窗口最低价”与“今天跌破此前窗口低点”。前者是距离筛选，后者需要把今天从基准窗口排除。先统一复权、目标收盘日和足够历史，再做批量扫描，不能把60根数据或盘中快照直接称作完整52周新低。

##### 1. 三种判断不能用同一个名字

若最低价窗口包含今天，则`last_close >= last_low >= rolling_low`在正常OHLC中成立。此时判断`last_close <= rolling_low * 1.001`，实际是在找收盘距离窗口低点不超过0.1%的股票；它不证明刚刚跌破以前的低点。

真正的刷新可以比较今天最低价与前250根的最低价，收盘破位则比较今天收盘与同一个旧基准。等于旧低点是触及，不等于严格创低。新低后收盘已经回升，仍可能是当天刷新过盘中低点，这又与贴低收盘不同。

##### 2. 取260根日线，检查日期和价格关系

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
WIN = 250

def clean_low_bars(frame):
    if frame is None or frame.empty:
        raise ValueError('K线为空')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date').reset_index(drop=True)
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    for name in ['low', 'close']:
        frame[name] = pd.to_numeric(frame[name], errors='raise').astype(float)
    if not np.isfinite(frame[['low', 'close']].to_numpy()).all():
        raise ValueError('存在缺失或非有限价格')
    if frame[['low', 'close']].le(0).any().any() or frame['close'].lt(frame['low']).any():
        raise ValueError('价格或低收关系错误')
    return frame

bars = qd.klines.get('600519.SH', period='1d', count=260,
                     adjust='forward', to_dataframe=True)
df = clean_low_bars(bars)
```

示例用前复权保持历史价格尺度一致，减少公司行动引起的机械缺口，但它不等于实际成交价，也不是唯一可用的研究口径。不同调整规则不能混用，历史时点还需考虑复权数据何时可得。260是请求根数，实际返回不足应跳过；上市不足一年、停牌和缺数都可能使“250条观察”与一个完整交易年不同。

##### 3. 一次返回低点、距离和严格刷新标记

```python
def near_52w_low(frame, win=250, tol=0.001):
    if not isinstance(win, int) or win < 1 or tol < 0:
        raise ValueError('窗口或容差不合法')
    frame = clean_low_bars(frame)
    if len(frame) < win + 2:
        return None  # 同时判断今天和昨天刷新，需要更多历史
    recent_low = float(frame['low'].tail(win).min())
    prior_low = float(frame['low'].iloc[-win - 1:-1].min())
    previous_prior_low = float(frame['low'].iloc[-win - 2:-2].min())
    last_close = float(frame['close'].iloc[-1])
    last_low = float(frame['low'].iloc[-1])
    today_break = last_low < prior_low
    yesterday_break = float(frame['low'].iloc[-2]) < previous_prior_low
    return {
        'date': frame['trade_date'].iloc[-1].date().isoformat(),
        'window': win, 'rolling_low': recent_low, 'prior_low': prior_low,
        'close': last_close, 'dist_pct': (last_close / recent_low - 1.0) * 100.0,
        'near_window_low': last_close <= recent_low * (1.0 + tol),
        'intraday_new_low': today_break,
        'close_below_prior_low': last_close < prior_low,
        'new_low_today_not_yesterday': today_break and not yesterday_break,
    }

result = near_52w_low(df, WIN)
print(result if result is not None else '完整观察不足，未作52周判断')
```

这里保留250根窗口和0.001容差，同时将名称改成真实含义。`dist_pct`是当前收盘相对包含今天的窗口低点高出多少，不是从某个低点买入后的实际收益，也不能仅凭≤1%就证明“今天刚破”。`new_low_today_not_yesterday`有明确的两日条件，仍不表示更早一段从未刷新过。

为了得到两个相邻日的严格刷新标记，至少需要252根；如果只研究当前包含250根的距离，250根即可。60根可以做短历史低点研究，但不能不改名称就当作52周。若想用252作为一年近似，应同步增加所需样本，不能只换显示标签。

##### 4. 字段和口径对照

| 字段 | 基准 | 表达的事件 |
| --- | --- | --- |
| `rolling_low` | 最新250根，含今天 | 当前观察窗内低点 |
| `prior_low` | 今天之前250根 | 严格刷新比较基准 |
| `near_window_low` | 收盘与当前低点、0.1%容差 | 贴近低点，不是严格突破 |
| `intraday_new_low` | 今天low小于prior_low | 当日最低价刷新 |
| `close_below_prior_low` | 今天close小于prior_low | 收盘也跌破旧低点 |
| `dist_pct` | close/rolling_low-1 | 从窗口最低位置算起的距离 |

使用low与使用close会得到不同事件，结果差异不保证很小。可以把函数里的基准改为收盘价序列研究收盘新低，但所有比较与字段名称都要同步改变。

##### 5. 全池扫描前先固定目标收盘日期

```python
def scan_low_candidates(closed_date, win=250, tol=0.001):
    target = pd.Timestamp(closed_date).normalize()
    quotes = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
    if quotes is None or quotes.empty or 'symbol' not in quotes:
        raise ValueError('没有股票池')
    codes = quotes['symbol'].dropna().drop_duplicates().tolist()
    hits, skipped = [], []
    CHUNK = 300
    for start in range(0, len(codes), CHUNK):
        requested = codes[start:start + CHUNK]
        data = qd.klines.batch(requested, period='1d', count=260,
                               adjust='forward', to_dataframe=True)
        for symbol in requested:
            frame = data.get(symbol)
            if frame is None or frame.empty:
                skipped.append((symbol, '缺项'))
                continue
            frame = clean_low_bars(frame)
            frame = frame.loc[frame['trade_date'].dt.normalize() <= target]
            if frame.empty or frame['trade_date'].iloc[-1].normalize() != target:
                skipped.append((symbol, '目标日期不匹配'))
                continue
            info = near_52w_low(frame, win, tol)
            if info is None:
                skipped.append((symbol, '完整窗口不足'))
            elif info['near_window_low']:
                hits.append({'symbol': symbol, **info})
    return pd.DataFrame(hits), skipped

# 日期仅为参数演示，运行前确认其已收盘和数据覆盖范围。
hits, skipped = scan_low_candidates('2026-12-09')
print('贴近窗口低点候选数:', len(hits))
print(hits.head(10).to_string(index=False))
print('跳过数量:', len(skipped))
```

函数筛的是贴近低点候选；若目标改成盘中严格刷新，应明确使用`intraday_new_low`过滤，不能沿用旧输出名称。当前股票池、接口缺项和不足窗口也要保留，部分返回不能被包装成完整全市场统计。300是本地分块示例，不是额度保证；缓存可减少重复取数，但缓存日期和复权版本也需要记录。

##### 6. 边界与使用限制

250个交易观察只是52周的常见近似，252或严格回看52个自然周可能得出不同边界结果。日期缺口、取数区间变化和股票池的当前成分也会改变候选，需要可信日历与时点清单才能开展更严格研究。

新低不是反弹承诺，也不自动是持仓卖出指令。成交量、后续价格或基本面可以构成另外的研究条件，但不能说“等某种放量形态就保证确认”。本文不提供买卖建议，也没有执行行情扫描或输出今日候选名单。

##### 7. FAQ

**Q：1. 为什么常用250，有必要换成252吗？**

**A：** 它们都是交易年近似，不等于严格的52个自然周。选择时应固定窗口定义，并承认边界证券可能发生变化，不能预先保证两个结果差别很小。

**Q：2. 创新高是不是把公式镜像过来？**

**A：** 可以共用数据和批量框架，但需对应区分贴近包含今天的最高价、今天高价严格超过过去窗口、收盘突破过去窗口等事件。镜像时也必须排除今天的旧基准，不能只换一个比较符号。

**Q：3. 距离低点1%以内能说明刚破新低吗？**

**A：** 不能，它只说明当前收盘离观察窗最低位置较近。判断“今天刚刷新”至少要比较此前窗口，若还要求昨天未刷新，应再增加一天历史并显式定义条件。

**Q：4. 全池调用需要哪些权限？**

**A：** 需要有效API Key，历史根数、额度以及`universes`、`klines.batch`的能力以当前账户与官方说明为准。样本不足时保留缺项，不把权限或数据不足解释成没有候选。

##### 8. 小结

先给“低点”与“刷新”取准确名字，再做批量筛选。统一日期、复权和窗口，保留不足样本及缺项，得到的是可复核的观察名单；它本身不证明未来价格会怎样走。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第62行｜如何用 Python 做均线粘合选股？（多头发散前的变盘候选）

标题：Python量化均线粘合：五条均线离散度与同日候选筛选

摘要：完整实现五均线总体离散度、六股90根同日筛选、默认1.5与示例3.0阈值，全池分块和5%分位边界，保留历史三数值。

正文：

**一句话回答：** 可以将5、10、20、30、60期均线的总体标准差除以它们的均值，再乘100，得到均线离散度。数值小表示这些均线彼此接近，不证明资金正在蓄势，也不证明之后更容易变盘；批量比较还要统一收盘日、预热和价格口径。

##### 1. 把图上的“挤在一起”变成一个定义

直接看均线差值会受价格尺度影响，使用标准差与均值的比值可以消除统一正比例缩放的影响。这是针对五条均线取值的变异系数，不是股票收益波动率，也不是市场多空力量的直接测量。

粘合可能伴随横盘，也可能在其他路径中出现；没有后续独立样本，不应断言它已经提高某种突破概率。成交量或后续价格突破可以另行加入规则，但需要单独验证，不能用“放量后再动作”代替研究边界。

##### 2. 六只股票、90根复权日线的示例

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
symbols = ['600519.SH', '000001.SZ', '600036.SH',
           '000858.SZ', '600900.SH', '300750.SZ']
batch = qd.klines.batch(symbols, period='1d', count=90,
                        adjust='forward', to_dataframe=True)
```

90根为最长60期均线留出一些历史余量，但不是保证每只都返回90根。前复权用于统一跨公司行动的价格尺度；其他明确一致的调整口径也可研究，不能将复权后的价格当成实际成交价。当前股票池或单组样本同样不能代表所有历史证券。

##### 3. 明确标准差口径并检查预热

```python
def convergence(close, mas=(5, 10, 20, 30, 60)):
    if not mas or any(not isinstance(m, int) or isinstance(m, bool) or m < 1 for m in mas):
        raise ValueError('均线窗口必须为正整数')
    close = pd.to_numeric(close, errors='raise').astype(float)
    if len(close) < max(mas):
        return None
    if not np.isfinite(close.to_numpy()).all() or close.le(0).any():
        raise ValueError('收盘价必须为有限正数')
    values = np.array([close.rolling(m, min_periods=m).mean().iloc[-1] for m in mas])
    denominator = float(values.mean())
    if not np.isfinite(values).all() or denominator <= 0:
        return None
    return float(values.std(ddof=0) / denominator * 100.0)
```

NumPy默认`ddof=0`，这里显式保留总体标准差定义，避免改用pandas的默认样本标准差后阈值悄悄变化。60根有效收盘已足以计算当前MA60，额外余量是数据管理选择，不能说数学上必须“60加若干根”才有定义。前期NaN也不能直接填零参与离散度。

| 参数 | 示例 | 含义与限制 |
| --- | --- | --- |
| `mas` | 5/10/20/30/60 | 比较五个不同窗口末值 |
| `count` | 90 | 请求量，返回不足要记录 |
| 标准差 | `ddof=0` | 换口径会改变比值 |
| `thr` | 默认1.5%，演示3.0% | 不是通用突破概率阈值 |
| 候选阈值区间 | 1%至3% | 供比较，不是当前最优值 |
| `adjust` | forward | 同一价格尺度，不能混合字段 |

##### 4. 按同一个已收盘日组织候选

```python
def ma_squeeze_screen(codes, closed_date, count=90, thr=1.5):
    if thr < 0:
        raise ValueError('阈值不能为负')
    target = pd.Timestamp(closed_date).normalize()
    data = qd.klines.batch(codes, period='1d', count=count,
                           adjust='forward', to_dataframe=True)
    rows, skipped = [], []
    for code in codes:
        frame = data.get(code)
        if frame is None or frame.empty:
            skipped.append((code, '缺项'))
            continue
        frame = frame.copy()
        frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
        frame = frame.sort_values('trade_date').reset_index(drop=True)
        if frame['trade_date'].duplicated().any():
            raise ValueError(f'{code}: 日期重复')
        frame = frame.loc[frame['trade_date'].dt.normalize() <= target]
        if frame.empty or frame['trade_date'].iloc[-1].normalize() != target:
            skipped.append((code, '目标日期不匹配'))
            continue
        dispersion = convergence(frame['close'])
        if dispersion is None:
            skipped.append((code, '最长均线预热不足'))
            continue
        rows.append({'symbol': code, 'date': target.date().isoformat(),
                     'dispersion_pct': dispersion, 'squeeze': dispersion <= thr})
    result = pd.DataFrame(rows, columns=['symbol', 'date', 'dispersion_pct', 'squeeze'])
    return result.sort_values('dispersion_pct'), skipped

# 仅展示调用形式，运行前核对真实收盘状态和返回窗口。
ranked, skipped = ma_squeeze_screen(symbols, '2026-12-09', thr=3.0)
print(ranked.round({'dispersion_pct': 2}).to_string(index=False))
print('未纳入:', skipped)
```

比较和筛选使用未四舍五入的数值，只在显示时保留两位。结果包含所有有效证券及`squeeze`标记，不能把排序表整张叫成已满足阈值的名单。目标日不匹配的停牌或缺项记录不会与其他股票的今日价格混排；数据日期连续性仍须按研究需求核实。

一组历史示例报告长江电力`600900.SH`约 **0.52%**、贵州茅台`600519.SH`约 **0.90%**，宁德时代`300750.SZ`约 **6.27%**。它们只表示该组历史条件下的离散程度，本文没有重新取数或测量，不把这些数值当成当前排序。

##### 5. 全池分块与相对阈值

```python
pool = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
if pool is None or pool.empty or 'symbol' not in pool:
    raise ValueError('没有可用股票池')
all_codes = pool['symbol'].dropna().drop_duplicates().tolist()
chunks = [all_codes[i:i + 300] for i in range(0, len(all_codes), 300)]
print('池内证券:', len(all_codes), '分块:', len(chunks))
# 对每块调用ma_squeeze_screen，固定同一closed_date，合并完整有效结果和skipped。
```

分块300是本地示例，实际请求范围、并发与缓存要适应账户条件，不能在没有测速记录时承诺批量一定快很多或不超额度。若合并全池有效结果后研究最低5%分位，应记录清单覆盖与跳过项；缺项多时那个分位并不是完整市场分位。

归一化去掉了价格水平的统一比例影响，却不消除波动特征、行业结构或缺失样本差异。使用固定1%至3%阈值或最低5%分位是两种不同规则，都不能根据本期最漂亮的结果反复调整后再称作独立检验。量能萎缩条件也可能减少样本、遗漏机会，不自动提高候选质量。

##### 6. FAQ

**Q：1. 为什么用标准差除以均值？**

**A：** 它将五条均线的绝对差异转成相对尺度，同一组价格统一乘一个正数时比值不变。这样便于跨价格水平比较，但并没有把不同证券的风险和收益分布标准化。

**Q：2. 粘合后是否更可能马上突破？**

**A：** 不能从一个低离散值直接推出概率结论，也可能继续横盘。要研究后续突破，应先固定方向、时间、成交量和执行定义，再进行样本外检验，不能把粘合本身当成确认。

**Q：3. 全池扫描会慢或超额度吗？**

**A：** 取决于证券数、请求规模、网络、缓存和账户条件。可以分块并记录缺项与耗时，但本例未执行全池测速，也不承诺固定批量大小适用于所有权限。

**Q：4. 小批量和全市场的权限相同吗？**

**A：** 调用需要有效API Key，标的池、历史和额度以当前账户及官方说明为准。本地离散度计算依赖pandas和NumPy，数据访问能力需要单独确认。

##### 7. 小结

均线粘合可以被定义为五个均线末值的相对离散度。保留`ddof`、窗口、同日比较和缺项，再讨论固定阈值或分位数，才是一套可复核的筛选流程。本文未运行行情请求、候选筛选或收益回测。

##### 8. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第83行｜如何用 Python 筛选创 52 周新低的股票？

标题：“贴近52周低点”和“今天刚创新低”，其实是两种筛选

摘要：从位置与事件的差别独立展开52周低点研究，给出完整整理、窗口、批量代码，明确容差、时点与短历史限制。

正文：

**一句话回答：** 收盘接近最近250根最低价，只能说明价格贴近观察窗底部；要判断今天刷新旧低点，应把今天排除后建立基准，再比较当日低价或收盘。低位距离不等于突破时间，窗口不足也不能通过把门槛降到60根来冒充完整52周。

##### 1. 先问清自己想找到什么

同一天可能出现三种情况：盘中跌到过去一年新低、收盘又回到较高位置；收盘贴着旧低点但今天没有刷新；或收盘确实跌破此前低点。如果把它们都叫成“刚破新低”，研究名单的含义就不清楚。

正常价格满足收盘不低于当日最低价。当低价窗口包含今天时，收盘也不会低于这个窗口的最低值，除非输入有误。加上0.1%容差后筛到的是“离低点很近”，而不是一个严格的新低事件。下面保留距离筛选，同时单独给出两个突破标记。

##### 2. 先建立可用的价格观察序列

SDK提供日线，pandas和NumPy负责本地整理。这里采用260根请求、250根回看和前复权价格，不执行任何当前行情查询。

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def prepare_prices(table):
    if table is None or table.empty:
        raise ValueError('缺少日线')
    table = table.copy()
    table['trade_date'] = pd.to_datetime(table['trade_date'], errors='raise')
    table = table.sort_values('trade_date').reset_index(drop=True)
    if table['trade_date'].duplicated().any():
        raise ValueError('日期不唯一')
    for field in ['low', 'close']:
        table[field] = pd.to_numeric(table[field], errors='raise').astype(float)
    if not np.isfinite(table[['low', 'close']].to_numpy()).all():
        raise ValueError('价格不是完整有限值')
    if table[['low', 'close']].le(0).any().any() or table['close'].lt(table['low']).any():
        raise ValueError('价格关系不合法')
    return table

raw = qd.klines.get('600519.SH', period='1d', count=260,
                    adjust='forward', to_dataframe=True)
prices = prepare_prices(raw)
```

统一复权口径可以减少公司行动带来的机械跳变，其他经过验证的一致价格尺度也可以研究。复权后的价格不等于实际成交价，历史时点可用的调整信息还需单独确认。请求260根也不保证每只证券都有260根，停牌、次新和数据缺失都可能影响解释。

##### 3. 将低点、距离和刷新放在同一个函数里

```python
def low_profile(table, window=250, tolerance=0.001):
    if not isinstance(window, int) or window <= 0 or tolerance < 0:
        raise ValueError('参数无效')
    table = prepare_prices(table)
    if len(table) < window + 2:
        return None
    current_floor = float(table['low'].iloc[-window:].min())
    older_floor = float(table['low'].iloc[-window - 1:-1].min())
    yesterday_floor = float(table['low'].iloc[-window - 2:-2].min())
    close = float(table['close'].iloc[-1])
    intraday = float(table['low'].iloc[-1])
    broke_today = intraday < older_floor
    broke_yesterday = float(table['low'].iloc[-2]) < yesterday_floor
    return {
        'date': table['trade_date'].iloc[-1].date().isoformat(),
        'window': window, 'window_low': current_floor, 'previous_window_low': older_floor,
        'close': close, 'distance_percent': 100 * (close / current_floor - 1),
        'near_low': close <= current_floor * (1 + tolerance),
        'new_intraday_low': broke_today,
        'close_break': close < older_floor,
        'new_today_not_yesterday': broke_today and not broke_yesterday,
    }

profile = low_profile(prices)
print(profile if profile is not None else '历史不足，未作完整窗口判断')
```

这个函数要求window+2根，是因为还要比较昨天是否刷新；只做当前窗口距离时并不需要这么多历史。最后一项只代表“今天刷新、昨天没有刷新”，并没有声称一生第一次或更早多日从未刷新。严格小于与触及等于也是不同事件，应按研究定义选取。

对250根历史窗口，60根虽然可以用于一个较短低点研究，却没有完整的一年近似样本。如果选择252而不是250，应同步改所需历史和输出说明。缺失日若被直接删掉，250条观察也未必等于250个市场交易日，不能省略日历与交易状态的核对。

##### 4. 如何解释距离，而不把它解释成时间

| 量 | 读法 | 不能直接推出 |
| --- | --- | --- |
| 含今天的窗口low最小值 | 观察窗内最低价格位置 | 低点发生在今天 |
| close相对该低点距离 | 当前收盘高于低点多少 | 从低点买入后已获得的真实收益 |
| 今日low小于此前窗口low | 今天刷新了旧盘中低点 | 收盘一定也破位 |
| 今日close小于此前窗口low | 收盘跌破旧盘中基准 | 明天继续跌或马上反弹 |
| 距离不超过0.1%或1% | 贴近程度筛选 | 今天刚突破 |

如果希望研究收盘新低，可以将历史基准也定义为收盘价序列，不能在解释时一会儿比较low、一会儿比较close。它们的候选集合可能明显不同，并不总是只有一点点数值差异。

##### 5. 扩展到全池时，先约束到同一个收盘日

```python
def scan_near_low(closed_date, window=250, tolerance=0.001):
    date = pd.Timestamp(closed_date).normalize()
    pool = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
    if pool is None or pool.empty or 'symbol' not in pool:
        raise ValueError('股票池不可用')
    symbols = pool['symbol'].dropna().drop_duplicates().tolist()
    found, missing = [], []
    for offset in range(0, len(symbols), 300):
        batch = symbols[offset:offset + 300]
        frames = qd.klines.batch(batch, period='1d', count=260,
                                adjust='forward', to_dataframe=True)
        for symbol in batch:
            table = frames.get(symbol)
            if table is None or table.empty:
                missing.append((symbol, '没有返回数据'))
                continue
            table = prepare_prices(table)
            table = table.loc[table['trade_date'].dt.normalize() <= date]
            if table.empty or table['trade_date'].iloc[-1].normalize() != date:
                missing.append((symbol, '目标日期不符'))
                continue
            result = low_profile(table, window, tolerance)
            if result is None:
                missing.append((symbol, '观察不足'))
            elif result['near_low']:
                found.append({'symbol': symbol, **result})
    return pd.DataFrame(found), missing

# 仅为调用形式示例，运行前核对目标日期、收盘状态和实际历史覆盖。
watchlist, missing = scan_near_low('2026-12-09')
print('贴近低点候选:', len(watchlist))
print(watchlist.head(10).to_string(index=False))
print('未纳入项:', len(missing))
```

它没有将停牌股票的较早末条价格与其他股票的目标日混在一起。300分块与260根是示例规模，实际调用条件取决于权限、额度和数据覆盖；缓存还需保存日期、复权版本和缺项，不能把未返回证券默认为未创新低。

若筛选目标变成当日严格刷新，应明确改用`new_intraday_low`，若研究收盘破位则使用`close_break`。结果可以用于研究观察，但不应称为一份已经给出反弹概率或持仓去留建议的清单。

##### 6. 为什么低点名单仍不是交易结论

52周常被近似为一个交易年，250、252和严格52个自然周各有边界，不能预先断言结果一定接近。当前股票池也未必包含历史退市或当时所有成分，历史研究需要时点证券清单。

创新低之后可能继续下跌，也可能回升；量能、后续价格和基本面可以成为另一套检验条件，但没有哪个简单确认形态自动保证方向。本文只给出可核对的数据规则，未执行行情请求、全市场扫描或任何回测。

##### 7. FAQ

**Q：1. 只想找今天刚破位，距离指标够不够？**

**A：** 不够。距离只描述位置，刷新需要比较之前的窗口；若还要求昨天没有刷新，要增加相邻日条件。函数已经把这些字段分开，避免用一个“新低”标签概括不同事件。

**Q：2. 新高筛选能共用这套代码吗？**

**A：** 数据整理和批量框架可以复用，但高点基准也要明确是否包含今天。贴近高点、盘中突破旧高和收盘突破旧高是不同定义，不能仅把最小值换最大值后就跳过时点分析。

**Q：3. 为什么有的研究用250，有的用252？**

**A：** 两者都是交易年近似，严格自然周回看又是另一口径。应选择并固定一种定义，保留边界差异；一个接近阈值的证券可能因此改变分类，不能简单认为差异始终可以忽略。

**Q：4. 大范围扫描是否有额外调用条件？**

**A：** API Key、历史长度、额度及标的池和批量能力以当前账户和官方说明为准。完整窗口不足时应跳过或改成明确的短历史研究，不能用缺失或空结果证明市场没有候选。

##### 8. 小结

先分清低点位置与刷新事件，才能让筛选结果回答自己的问题。统一日期、窗口和价格口径，保留缺项并避免把近低解释成刚破，观察名单才具备继续研究的基础。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-10_1300_B_csdn -->
#### CSDN

来源：Sheet2 第80行｜如何用 Python 计算溃疡指数（Ulcer Index）？

标题：Python计算溃疡指数UI：回撤路径、马丁比率与同区间比较

摘要：完整计算500根价格路径的UI、最大回撤、零基准马丁/卡玛比率和三股共同日期比较，保留历史数值并修正比率和界限解释。

正文：

**一句话回答：** 溃疡指数把每个观察点相对此前高点的百分比回撤取平方、求平均再开方，描述整个样本的回撤深度分布。它比最大回撤保留更多路径信息，但不是水下天数的简单累计；配合马丁比率时，还应统一收益单位、无风险基准和年化区间。

##### 1. 最大回撤相同，路径仍可能不同

两条曲线都曾回撤30%，一条很快恢复，另一条长期位于高点之下，最大回撤无法描述这种差别。UI将每一天的回撤都纳入计算：深回撤平方后权重大，长期处于水下会使更多观察贡献非零项。标准差则度量整体波动，两者回答的问题不同，不必把向上波动也计入方差称为计算错误。

这里采用整段样本的累计高点`cummax()`定义，而不是另一个固定14日或其他周期的滚动UI版本。起始日期会重置这段样本的高点基准；它不会记得取数区间之前是否还有更高的历史价格。解释和比较时应把窗口定义放在指标旁边。

##### 2. 取500根前复权日线并检查价格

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

##### 3. 计算UI与最大回撤，并保留每日回撤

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

##### 4. 马丁比率要让分子分母使用同一单位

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

##### 5. 三只股票横向比较，先统一观察日期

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

##### 6. 参数与容易误读的关系

| 项目 | 定义 | 说明 |
| --- | --- | --- |
| `count=500` | 请求价格根数 | 不等于保证500个交易日 |
| `adjust='forward'` | 本文选用的复权口径 | 不自动等于总收益净值 |
| `cummax()` | 样本起点以来最高值 | 与固定周期滚动UI不同 |
| UI | 百分比回撤均方根 | 非年化，对正值路径不超过100 |
| Martin | 年化超额收益%/UI | UI为0时不定义 |
| Calmar | 同口径收益%/最大回撤绝对值 | 分母与UI不同 |

同一正分子下，因为UI不大于最大回撤绝对值，马丁比率通常不小于对应的卡玛比率，不能说它的数字必然“更严格、更低”。分子为负时大小比较还会反向。百分比回撤与对数回撤也不能互换：变换非线性，数值和跨标的排序都可能变化。

##### 7. FAQ

**Q：1. UI和卡玛比率的区别是什么？**

**A：** UI本身是路径风险统计，卡玛是收益与最大回撤的比值。若要比较收益风险比，可以比较马丁与卡玛，但须统一分子、区间和单位；不能凭名称断定哪一个比率必然更低或更保守。

**Q：2. UI多大才算高风险？**

**A：** 没有适合所有市场和窗口的统一实务阈值。本文正价格、百分比定义有数学范围，但实际判断更应在相同日期、频率和口径下比较，并结合回撤持续时间、最大回撤及其他风险指标。

**Q：3. 多股票取数是否需要付费？**

**A：** 接口需要有效API Key，实际历史范围、请求额度及批量和标的池能力以当前账户权限与官方说明为准。全市场排名还涉及数据完整性和样本定义，不能因三只示例跑通就推断全池条件相同。

##### 8. 小结

UI把整段回撤路径放进一个均方根统计，补足最大回撤只取最深点的限制。它仍受观察窗、采样日期和复权定义影响，也不预测未来回撤。本文保留了单股、比率和多股比较代码，未执行行情调用、文件取数或实测计算。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第59行｜如何用 Python 计算 ROC 变动率指标做动量分析？

标题：Python计算ROC变动率：零轴、同日排名与背离候选

摘要：完整展示ROC12/25、零轴穿越与6根平滑、五股60根ROC20同日排序和20窗极值候选，并说明全池分块、缺项与执行边界。

正文：

**一句话回答：** ROC是当前收盘价相对N个交易位置之前的简单收益率乘以100，公式为`(close / close.shift(N) - 1) * 100`。它可以描述区间动量、构造同日排序或观察与价格不一致的候选，但不能把绝对值增大直接等同于趋势加速度，也不能用一个候选形态保证反转。

##### 1. 先把单位与价格口径确定下来

ROC不用复杂递推，最容易出错的往往是输入：N日到底指交易记录还是自然日，两个端点是否同一复权口径，排名是否落在同一个收盘日。接口能提供数据，并不会自动解决这些研究定义。

前复权有助于减少公司行动造成的机械断层；也可以研究其他明确一致的调整口径，但不能混合端点。ROC使用比值百分数，MTM使用价格差值，两者量纲不同。对于正价格，ROC下界是-100%而上方没有有限界，不能一概说正负两个方向都无界。

##### 2. 读取250根日线并计算12日、25日ROC

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def clean_bars(frame):
    if frame is None or frame.empty:
        raise ValueError('没有K线')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date').reset_index(drop=True)
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    frame['close'] = pd.to_numeric(frame['close'], errors='raise').astype(float)
    if not np.isfinite(frame['close'].to_numpy()).all() or frame['close'].le(0).any():
        raise ValueError('收盘价必须为有限正数')
    return frame

def roc(close, n=12):
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError('n必须为正整数')
    return (close / close.shift(n) - 1.0) * 100.0

df = clean_bars(qd.klines.get('600519.SH', period='1d', count=250,
                              adjust='forward', to_dataframe=True))
df['ROC12'] = roc(df['close'], 12)
df['ROC25'] = roc(df['close'], 25)
print(df[['trade_date', 'close', 'ROC12', 'ROC25']].tail(5).to_string(index=False))
```

前N行没有可比端点，应保留NaN。首个有效N日ROC需要N+1根价格，不能将“取N根就够”作为条件。若记录跨停牌或缺口，`shift(N)`仍按位置移动，未必等于N个完整市场交易日；要先核对实际日期，不用填零或随意补价掩盖缺口。

##### 3. 零轴穿越与平滑，分别代表什么

| 参数或状态 | 含义 | 限制 |
| --- | --- | --- |
| N=6/12 | 较短回看候选 | 噪声和换手影响需另测 |
| N=25/125 | 较长回看候选 | 不保证总是更优或同等灵敏 |
| ROC大于0 | 当前价高于N期前 | 描述端点关系，不证明未来上涨 |
| ROC小于0 | 当前价低于N期前 | 不是自动做空指令 |
| 零轴上/下穿 | 符号跨过0 | 等号和NaN需要定义 |
| 绝对值变大 | 区间收益幅度变大 | 不等同于严格的价格加速度 |

```python
if len(df) >= 14:
    previous, current = df['ROC12'].iloc[-2], df['ROC12'].iloc[-1]
    if pd.notna(previous) and pd.notna(current):
        if previous <= 0 < current:
            print('ROC12上穿零轴')
        elif previous >= 0 > current:
            print('ROC12下穿零轴')
        else:
            print('没有按本文规则发生零轴穿越')
df['ROC12_ma'] = df['ROC12'].rolling(6, min_periods=6).mean()
```

这个规则把前值等于0、后值进入正区间算上穿，反方向类似；从负值到恰好0还不算上穿。6根均线会平滑ROC，也增加观察延迟：完整的ROC12再取6根平均，至少需要18根价格。平滑不能保证消除错误信号。

##### 4. 五只股票示例与全池扩展路径

同一N下的ROC可以用于比较区间价格涨幅，但横截面必须对齐目标日期。下面用5只股票、60根价格计算20期ROC，要求调用者显式提供已经收盘的目标交易日，避免自动把停牌股票的较早末条与其他股票的今日末条混排。

```python
codes = ['600519.SH', '000001.SZ', '300750.SZ', '601318.SH', '000858.SZ']

def rank_roc20(symbols, closed_date):
    target = pd.Timestamp(closed_date).normalize()
    loaded = qd.klines.batch(symbols, period='1d', count=60,
                             adjust='forward', to_dataframe=True)
    rows, skipped = [], []
    for symbol in symbols:
        frame = loaded.get(symbol)
        if frame is None or frame.empty:
            skipped.append((symbol, '缺项'))
            continue
        frame = clean_bars(frame)
        frame = frame.loc[frame['trade_date'].dt.normalize() <= target]
        if len(frame) < 21 or frame['trade_date'].iloc[-1].normalize() != target:
            skipped.append((symbol, '目标收盘日不匹配或预热不足'))
            continue
        value = float(roc(frame['close'], 20).iloc[-1])
        rows.append({'symbol': symbol, 'date': target.date().isoformat(), 'ROC20': value})
    ranked = pd.DataFrame(rows, columns=['symbol', 'date', 'ROC20'])
    return ranked.sort_values('ROC20', ascending=False), skipped

# 示例日期仅作参数演示，运行前应核对真实交易日与最近返回窗口。
ranked, skipped = rank_roc20(codes, '2026-12-09')
print(ranked.round({'ROC20': 2}).to_string(index=False))
print('跳过:', skipped)
```

这是5只示例，不是全市场。若需要扩展，先读取有权限的股票池，再分批送入相同函数，记录分批缺项和起止日期：

```python
universe = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
if universe is None or universe.empty or 'symbol' not in universe:
    raise ValueError('没有可用全池清单')
all_codes = universe['symbol'].dropna().drop_duplicates().tolist()
chunks = [all_codes[i:i + 200] for i in range(0, len(all_codes), 200)]
print('池内证券数:', len(all_codes), '待处理分块数:', len(chunks))
# 对每个chunk调用rank_roc20并合并结果；保持相同closed_date，保留跳过清单。
```

200只是本地分块示例，不是服务端额度保证；实际请求大小、并发和缓存策略要适应账户条件。若使用历史日期，最近60根未必足够覆盖该日期前20根预热，函数会跳过而不是补造结果。相同N还不等于已做波动率标准化，高波动股票可能更容易出现在涨跌幅两端。

##### 5. 窗口极值不一致只能当作粗筛

下面保留20根观察窗的“价格到达新高、ROC未同步”规则，同时给出对称低位候选。它没有比较两组已确认的摆动高低点，所以不把输出叫成精确顶底背离。

```python
window = 20
if len(df) >= 12 + window:
    price_part = df['close'].tail(window)
    roc_part = df['ROC12'].tail(window)
    if roc_part.notna().all():
        price_high = price_part.iloc[-1] >= price_part.max()
        momentum_high = roc_part.iloc[-1] >= roc_part.max()
        price_low = price_part.iloc[-1] <= price_part.min()
        momentum_low = roc_part.iloc[-1] <= roc_part.min()
        if price_high and not momentum_high:
            print('窗口新高而ROC未新高：待进一步检验的候选')
        if price_low and not momentum_low:
            print('窗口新低而ROC未新低：待进一步检验的候选')
```

相等算触及窗口极值，这与严格创新高又是不同定义。ROC变化还受到旧价格端点滚出窗口的影响，不能只解释为当下买卖力量突然变化。进一步研究摆动点背离需要明确极值确认延迟，并防止右侧数据提前进入历史信号。量、趋势或其他指标可作为独立规则比较，不能因此保证择时准确。

##### 6. FAQ

**Q：1. ROC和MTM的主要区别是什么？**

**A：** MTM是`close-close.shift(N)`，量纲是价格；ROC用端点比值减1再乘100，量纲是百分数。后者便于比较不同价格水平的证券，但不自动解决波动率、行业和交易日期不一致的问题。

**Q：2. ROC与RSI应该选择哪个？**

**A：** RSI通常在0至100之间描述一段时间的涨跌强弱结构，ROC直接描述两个端点的区间收益。可以根据研究问题分别使用；ROC上方无有限界，但正价格情况下下方受-100%限制，不应把它与RSI只概括成“一个有界、一个完全无界”。

**Q：3. 开头的NaN为什么不能填0？**

**A：** 没有N期前的价格时，区间变动率没有定义。填0会把“未知”伪装成“没有变化”，可能影响均值、穿越与排序。单个ROC至少要N+1根价格，连续信号或平滑还需要更多预热。

**Q：4. 数据调用是否需要付费权限？**

**A：** 需要有效API Key，日线历史范围、额度以及批量、标的池能力取决于当前账户权限和官方说明。这里未请求全池行情或验证当前套餐，也没有对调用速度和可用量作承诺。

##### 7. 小结

ROC的公式简单，真正需要约束的是复权、日期、预热和信号定义。保持同一交易日的横截面、保留缺项、区分极值候选与确认背离，可以让动量统计具有可复核的边界。本文未执行行情请求、筛选或任何交易回测。

##### 8. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第80行｜如何用 Python 计算溃疡指数（Ulcer Index）？

标题：最大回撤一样，持有过程为何不同？用溃疡指数看完整路径

摘要：从同最大回撤的不同路径出发，独立讲解UI的深度/持续占比、年化收益口径及多股对齐，保留完整代码与历史比较。

正文：

**一句话回答：** 最大回撤记录最深的一个位置，溃疡指数UI则对样本中每个时点的百分比回撤求均方根，因而能区分不同回撤路径。它可以搭配收益构造马丁比率，但区间、单位和基准必须一致，不能直接把UI叫成未来风险或把马丁比率叫成必然更严格的卡玛。

##### 1. 从同样跌过30%的两条曲线说起

一条曲线迅速回到高点，另一条长时间在高点以下，它们可能有相同的最大回撤。若只报告最深点，就看不到其余观察的水下深度。Peter Martin提出的溃疡指数将这些回撤都纳入统计：深度平方后取平均再开方，而不是只保留最差一天。

水下停留更久会使更多样本贡献回撤项，因此UI能反映一部分持续性影响，但它不是持续天数或累计损失。分母同时有观察数，增加数据并不必然使UI增大；重复相同分布的回撤片段，也不会让均方根按总天数线性增长。波动率包含上涨波动，是对波动的另一种定义，不能因此断言标准差不合理。

本文用整段数据的累计最高价作为基准。常见软件的固定周期UI可能在每个窗口内重新计算基准，两者的起点和数值未必一样。必须先说清算法再比较显示结果。

##### 2. 收盘价可以作价格路径，不能默认为总收益净值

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

##### 3. UI的四步计算与一个数学自检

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

##### 4. 把收益放进来时，先统一年化与基准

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

##### 5. 三只股票的比较，不能只写相同count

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

##### 6. 几个容易反过来理解的地方

| 问题 | 本文采用的解释 |
| --- | --- |
| UI是否年化 | 不是，只是观察集合中回撤百分数的均方根 |
| 起点以前的高点是否记住 | 不记住，累计高点从本段起点开始 |
| 时间越长是否一定UI越大 | 不一定，求平均且新增路径不同 |
| Martin是否必然比Calmar严格 | 不成立，同一正分子下UI更小反而使比率更大 |
| 百分比回撤能否随意换对数 | 不能，非线性变换可能改变数值和排序 |
| UI是否预测未来 | 不预测，描述历史回撤路径 |

基于同一正收益分子时，UI不超过最大回撤绝对值，马丁比率通常不小于卡玛；负分子时数值大小关系会反向。这是单位与定义带来的结果，不适合用“哪个数字更高”直接判断工具优劣。UI为0时也不要将比率写成一个看似极好的无穷大结果。

##### 7. FAQ

**Q：1. UI多大才需要警惕？**

**A：** 先比较同一日期、频率和收益口径下的路径，再结合最大回撤、持续时间和资金使用要求。不同窗口不存在通用实务阈值；数学范围明确，也不代表某个固定数字适用于所有资产。

**Q：2. 它与Calmar究竟怎么比较？**

**A：** UI是风险统计，Calmar是收益风险比。与Calmar结构更接近的是Martin，它用UI作分母。统一收益分子之后再比较，尤其要注意百分数、无风险基准和年化历时，不能说Martin一定比Calmar更严格。

**Q：3. 批量计算UI需要什么数据权限？**

**A：** 接口访问需要API Key。单股、批量及标的池的历史范围、额度以当前账户和官方说明为准。全市场计算还需要一致样本和缺数规则，小规模代码验证不等于全市场数据条件已经具备。

##### 8. 小结

UI有用之处，在于让“最深跌过多少”之外的路径也进入统计。它的解释仍需依赖观察窗和数据定义，马丁比率则进一步引入收益与基准。先把这些口径对齐，再比较数字，才能避免把一个历史描述误当成未来风险结论。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-10_1500_B_csdn -->
#### CSDN

来源：Sheet2 第84行｜如何用 Python 画波动率锥（Volatility Cone）？

标题：Python构造波动率锥：同窗口历史分位、当前值与绘图

摘要：完整实现750根价格的5/10/20/60/120期波动率锥、共同历史基准与半并列经验秩，提供表格及matplotlib绘图并说明推断边界。

正文：

**一句话回答：** 分别计算5、10、20、60、120期的滚动年化波动率，再对每个窗口统计历史最小、25%分位、中位、75%分位和最大值，可以把当前波动放到同口径历史分布中观察。波动率锥描述历史相对位置，不保证均值回归，也不能直接据此认定期权贵或便宜。

##### 1. 一个35%的年化波动率为什么不够

20期年化35%与120期年化35%使用的平滑跨度不同，必须分别与各自窗口的历史分布比较。跨窗口可以同时观察不同尺度的状态，却不能把一个窗口的当前值塞进另一个窗口的历史分位。

波动有时表现出持续性或均值回复特征，但不是所有样本都满足同一稳定过程。财报、停复牌和制度或市场状态变化也可能改变分布。“历史高位”不是预测下一天马上回落的结论。波动率锥的名称也不要求实际分位曲线一定形成规则锥形。

##### 2. 取得750根日线，计算对数收益

```bash
pip install quantdash pandas numpy matplotlib
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
df = qd.klines.get('600519.SH', period='1d', count=750,
                   adjust='forward', to_dataframe=True)
if df is None or df.empty:
    raise ValueError('价格数据为空')
df = df.copy()
df['trade_date'] = pd.to_datetime(df['trade_date'], errors='raise')
df = df.sort_values('trade_date').set_index('trade_date')
if df.index.has_duplicates:
    raise ValueError('日期重复')
close = pd.to_numeric(df['close'], errors='raise').astype(float)
if not np.isfinite(close.to_numpy()).all() or close.le(0).any():
    raise ValueError('对数收益需要有限正价格')
if len(close) < 500:
    raise ValueError('本演示要求至少500根价格，不能用短样本冒充长期分布')
logret = np.log(close / close.shift(1)).dropna()
print('价格区间:', close.index[0], close.index[-1], '收益数:', len(logret))
```

前复权用于维持一致的价格尺度，减少公司行动机械缺口对收益统计的影响，但也要明确分红与复权的具体定义，不能混用端点。500根是这里选择的最低演示条件，不是分位数已经可靠的数学保证；750根请求也可能因权限或历史不足而未完整返回。

对数收益可以跨期相加，波动率并不能无条件相加。若缺失交易日或停牌让相邻记录跨多个市场交易日，应先核对时间跨度；这里没有自动填价，把跨缺口收益冒充普通日收益会影响年化解释。

##### 3. 各窗口采用相同年化口径

```python
TRADING_DAYS = 252
WINDOWS = [5, 10, 20, 60, 120]

def ann_vol(returns, window):
    if window < 2:
        raise ValueError('样本标准差需要至少两个观察')
    return returns.rolling(window, min_periods=window).std(ddof=1) * np.sqrt(TRADING_DAYS)

volatility = pd.DataFrame({w: ann_vol(logret, w) for w in WINDOWS}).dropna()
if len(volatility) < 2:
    raise ValueError('没有足够的共同历史和当前观察')
current = volatility.iloc[-1]
history = volatility.iloc[:-1]
```

标准差使用`ddof=1`。日频乘根号252是常见的波动尺度换算，依赖相应稳定性和跨期相关结构近似；自相关明显时不能将它视为任意分布的精确年化。周频或月频也不能仍直接套用同一个因子。

把多窗口表对齐后再`dropna`，让各窗口历史分布使用相同的结束日期集合，避免120期统计从更晚日期开始却没有说明。当前一行从历史基准中排除，防止它同时参与自己的分位参照。滚动窗口之间仍高度重叠，历史条数不等于独立样本数。

##### 4. 输出锥形表与当前经验位置

```python
cone = pd.DataFrame({
    'min': history.min(),
    'p25': history.quantile(0.25),
    'median': history.median(),
    'p75': history.quantile(0.75),
    'max': history.max(),
    'current': current,
}).reindex(WINDOWS)
print((cone * 100).round(1).to_string())

ranks = {}
for window in WINDOWS:
    past = history[window]
    now = current[window]
    less = int(past.lt(now).sum())
    equal = int(past.eq(now).sum())
    rank = (less + 0.5 * equal) / len(past)
    ranks[window] = rank
    tag = '历史相对高位' if rank >= 0.8 else ('历史相对低位' if rank <= 0.2 else '中间区域')
    print(f'{window:3d}期 当前{now * 100:.1f}% 经验位置{rank * 100:.0f}% {tag}')
```

| 列 | 含义 | 需要避免的误读 |
| --- | --- | --- |
| min/max | 该窗口过去观察的极值 | 不是未来上下界 |
| p25/median/p75 | 历史分布分位 | 不是置信区间或未来预测区间 |
| current | 最新完整输入对应的波动 | 最新原始日线是否收盘要核对 |
| 经验位置 | 小于当前数加一半并列数占比 | 不是未来回落概率 |

使用半数并列值是明确的秩定义；若使用严格小于占比，会在大量并列时得到不同数值。例如全部相同的历史值，半秩法将相同当前值放在50%位置，而严格小于会为0。0.8/0.2是演示标签，不构成交易阈值或收益承诺。

##### 5. 绘图代码与表使用同一批统计

```python
import matplotlib.pyplot as plt

x = np.asarray(WINDOWS, dtype=float)
y = cone * 100.0
fig, ax = plt.subplots(figsize=(8, 5))
ax.fill_between(x, y['p25'].to_numpy(), y['p75'].to_numpy(),
                alpha=0.2, label='Historical 25%-75%')
ax.plot(x, y['min'].to_numpy(), '--', label='Historical min')
ax.plot(x, y['max'].to_numpy(), '--', label='Historical max')
ax.plot(x, y['median'].to_numpy(), marker='o', label='Historical median')
ax.plot(x, y['current'].to_numpy(), marker='x', label='Current')
ax.set_xticks(WINDOWS)
ax.set_xlabel('Return observations per window')
ax.set_ylabel('Annualized volatility (%)')
ax.legend()
fig.tight_layout()
fig.savefig('volatility_cone.png', dpi=150)
plt.close(fig)
```

这些线都来自同一个`cone`表，不能另填一组看起来像波动率锥的数字。本文没有执行行情、绘图或保存图片，代码只供使用者在具备数据条件时运行。当前点若高于历史最大值，经验位置可以达到100%，这表示超过所选历史观察，不表示模型确认了一个未来上限。

##### 6. 解读前还要核对什么

短窗口通常对新变化更敏感，长窗口包含更多旧收益，但不存在所有情况下都更稳的简单保证。样本窗口是否包含极端行情、当前值是否对应完整收盘、波动是否发生结构变化，都会影响分位解释。

若用于期权研究，历史已实现波动只是参照之一。隐含波动涉及未来期限、风险溢价、供需和定价模型，必须先匹配期限和定义；“隐含波动高于历史中位数”不直接等于期权昂贵。简单收益与对数收益在小幅变化时接近，但大幅波动时差异可能明显，整个历史与当前必须保持一致。

##### 7. FAQ

**Q：1. 波动率锥可以用来判断什么？**

**A：** 它描述当前已实现波动在各自窗口历史中的位置，可辅助识别不同尺度的状态。它不直接提供未来波动概率，也不能单独给期权定价或确定策略仓位。

**Q：2. 为什么不能只画20期？**

**A：** 多窗口可以同时显示短期与长期观察尺度，但每个窗口都应与自身历史比较。窗口间的差异提供额外描述，不代表某条线一定更有预测力。

**Q：3. 简单收益和对数收益能混着用吗？**

**A：** 不应混用。两者在小变动时近似，在大幅变化时可能不同；对数收益可加不等于波动率可加。选定一种定义后，历史、当前和年化解释都应一致。

**Q：4. 数据访问需要哪些条件？**

**A：** 需要有效API Key，日线历史长度、额度及多证券批量能力以当前账户与官方说明为准。不能将历史不足解释为波动很低，也不能用小样本补成声称长期可靠的锥。

##### 8. 小结

波动率锥把一个孤立的数字放回同窗口历史分布。收益定义、共同历史区间、并列秩处理和年化条件都明确之后，图表才便于复核。它仍然是历史描述，本文没有进行行情实测或给出当前市场结论。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第63行｜如何用 Python 检测 MACD 顶背离/底背离？（价格新高而 DIF 不新高）

标题：Python检测MACD背离：收盘摆动点、DIF比较与确认日期

摘要：完整实现MACD12/26/9、唯一收盘摆动高低点及顶底背离，对每个候选记录中心与右侧确认日期，保留两股历史例子。

正文：

**一句话回答：** 可以先计算12/26/9的DIF、DEA和柱，再比较相邻两个已确认的收盘摆动高点：价格更高而对应DIF更低，标为顶背离候选；低点与DIF方向相反则是底背离候选。左右窗口用到了后续数据，因此信号应记录确认日期，不能回写成中心点当天已经可知。

##### 1. 先确定比较哪一种价格、哪一条指标线

本文沿用收盘价找摆动点，并在同一日期读取DIF，不是用日内high/low，也不是分别挑价格和DIF各自最漂亮的两个极值。DIF是快慢EMA之差，柱是DIF与DEA之差再乘2，二者含义不同；选择DIF并不证明它在所有行情里更稳定或噪声更少。

同一个背离名称下，平顶是否允许、窗口多大、两点最小间隔、EMA初始化和复权口径不同，都会改变结果。先固定这些约定，再讨论信号数量，避免事后看图挑点。

##### 2. 取250根前复权日线并计算MACD

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def load_close(symbol, count=250, closed_date=None):
    frame = qd.klines.get(symbol, period='1d', count=count,
                          adjust='forward', to_dataframe=True)
    if frame is None or frame.empty:
        raise ValueError('没有日线')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date').reset_index(drop=True)
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    frame['close'] = pd.to_numeric(frame['close'], errors='raise').astype(float)
    if not np.isfinite(frame['close'].to_numpy()).all() or frame['close'].le(0).any():
        raise ValueError('收盘价必须为有限正数')
    if closed_date is not None:
        target = pd.Timestamp(closed_date).normalize()
        frame = frame.loc[frame['trade_date'].dt.normalize() <= target].reset_index(drop=True)
    return frame

def macd(close, fast=12, slow=26, signal=9):
    if not 0 < fast < slow or signal < 1:
        raise ValueError('MACD参数无效')
    difference = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
    average = difference.ewm(span=signal, adjust=False).mean()
    dif = difference.copy()
    dea = average.copy()
    dif.iloc[:slow - 1] = np.nan
    dea.iloc[:slow + signal - 2] = np.nan
    histogram = (difference - average) * 2.0
    histogram.iloc[:slow + signal - 2] = np.nan
    return dif, dea, histogram

example = load_close('000001.SZ', 250, closed_date='2026-12-09')
dif, dea, hist = macd(example['close'])
```

EMA采用`adjust=False`的递推，并从第一条价格建立内部状态；显示时遮蔽部分预热段。它不保证与采用另一种种子或显示期的软件逐点一致，250根也不是“完全收敛”的证明。前复权维持价格尺度一致，历史回测还需要注意调整数据当时是否可得。

##### 3. 只保留唯一局部极值，并给出右侧确认延迟

```python
def swing_positions(close, left=3, right=3, kind='high'):
    if left < 1 or right < 1 or kind not in {'high', 'low'}:
        raise ValueError('摆动点参数错误')
    positions = []
    for i in range(left, len(close) - right):
        window = close.iloc[i - left:i + right + 1]
        if window.isna().any():
            continue
        center = close.iloc[i]
        extremum = window.max() if kind == 'high' else window.min()
        if center == extremum and window.eq(center).sum() == 1:
            positions.append(i)
    return positions

highs = swing_positions(example['close'], left=3, right=3, kind='high')
lows = swing_positions(example['close'], left=3, right=3, kind='low')
print('收盘摆动高点数:', len(highs), '低点数:', len(lows))
```

右侧3根意味着位于b的中心点，最早到b+3这根收盘后才能确认为局部极值。序列最后3根不会形成完整确认窗口。平台型平顶/平底在这里被排除，若希望保留，应另定一致规则，不能悄悄改变历史样本。

| 参数 | 本文设定 | 必须说明 |
| --- | --- | --- |
| fast/slow/signal | 12/26/9 | EMA递推及预热约定 |
| left/right | 默认3/3，可比较3至5 | right产生真实确认延迟 |
| 价格 | close | 不同于用high/low定位 |
| 指标 | 对应价格点日期的DIF | 不另挑DIF自身峰谷 |
| min_gap | 默认1个记录位置 | 可作间隔过滤，不等于自然日 |

##### 4. 顶底背离使用同一套配对流程

```python
def macd_divergence(symbol, count=250, left=3, right=3, min_gap=1,
                    closed_date=None):
    if min_gap < 1:
        raise ValueError('最小间隔至少为1')
    frame = load_close(symbol, count, closed_date)
    if len(frame) < 26 + 9 + left + right:
        raise ValueError('预热和摆动确认所需数据不足')
    values, _, _ = macd(frame['close'])
    signals = []
    point_counts = {}
    for kind, label in [('high', '顶背离'), ('low', '底背离')]:
        pivots = swing_positions(frame['close'], left, right, kind)
        point_counts[kind] = len(pivots)
        for a, b in zip(pivots, pivots[1:]):
            if b - a < min_gap or pd.isna(values.iloc[a]) or pd.isna(values.iloc[b]):
                continue
            price_a, price_b = frame['close'].iloc[a], frame['close'].iloc[b]
            dif_a, dif_b = values.iloc[a], values.iloc[b]
            matched = (price_b > price_a and dif_b < dif_a) if kind == 'high' else (price_b < price_a and dif_b > dif_a)
            if matched:
                signals.append({
                    'type': label,
                    'previous_pivot_date': frame['trade_date'].iloc[a],
                    'pivot_date': frame['trade_date'].iloc[b],
                    'confirmed_at': frame['trade_date'].iloc[b + right],
                    'price_a': float(price_a), 'price_b': float(price_b),
                    'dif_a': float(dif_a), 'dif_b': float(dif_b),
                })
    signals.sort(key=lambda item: item['confirmed_at'])
    return {'swing_highs': point_counts['high'], 'swing_lows': point_counts['low'],
            'top_divergences': sum(s['type'] == '顶背离' for s in signals),
            'bottom_divergences': sum(s['type'] == '底背离' for s in signals),
            'last': signals[-1] if signals else None, 'signals': signals}

# 日期是参数演示；调用前核对它已收盘及最近返回窗口覆盖。
print(macd_divergence('000001.SZ', closed_date='2026-12-09'))
print(macd_divergence('601899.SH', closed_date='2026-12-09'))
```

相邻高点是按价格极值序列配对，间隔过滤只跳过不满足条件的相邻对，并不会自动改成更远处的另一对。记录中心日期与确认日期可以防止图形回看时出现前视。若进一步做交易研究，执行点应在信号可知之后，不能假定在中心点当天就已经成交。

历史示例曾报告平安银行250根内19个摆动高点、1次顶背离，中心日期为 **2026-08-26**；紫金矿业27个摆动高点、2次顶背离。这些仅是当时条件下的历史输出，本文没有重新复算；增加预热与确认规则后数量也可能变化，不能把8月26日直接叫成当天可交易信号日期。

##### 5. 边界与后续研究

背离是两种统计不一致的候选，不是反转承诺。强趋势中可能多次出现背离，窗口3与5、最小间隔、收盘或高低价口径会改变结果。图形校准可以帮助检查定义，却不能据此挑出对历史最有利的参数。

DIF、DEA和柱各有不同响应结构，柱不是简单的“二次平滑DIF”，也不必然噪声更多。结合量能、趋势或支撑区域需要固定额外规则和时点，不能把多个条件同向当成过审或收益保证。本文没有运行行情、信号检测或收益回测。

##### 6. FAQ

**Q：1. 为什么本文用DIF而不用柱？**

**A：** 这里研究价格摆动点与快慢EMA差之间的关系，选择DIF是定义的一部分。柱比较DIF相对DEA的变化，属于另一种背离口径，不能未经检验就说某个版本永远更稳。

**Q：2. 底背离要改哪些条件？**

**A：** 用唯一局部最低收盘替代最高收盘，比较后一低点价格更低、对应DIF更高。代码已包含该对称分支，仍需等待右侧确认，不是直接把历史最低点标成当日已知信号。

**Q：3. 为什么与别人画出的结果不同？**

**A：** 除left/right和最小间隔外，价格字段、EMA种子、预热、相等值处理、数据日期与复权版本都可能不同。统一这些条件才有比较基础，也不能预先保证不同供应商数据最终完全一致。

**Q：4. 访问行情和批量扫描需要什么权限？**

**A：** 需要有效API Key，历史范围、额度及批量能力以当前账户和官方说明为准。单股示例没有证明全市场访问条件，本文也未实际调用或测量扫描速度。

##### 7. 小结

自动检测背离应先固定价格点、指标线和配对方式，并把信号可知的确认日期单独保存。这样得到的是可复核的候选事件，而不是把未来确认过的图形回写成历史即时决策。

##### 8. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第84行｜如何用 Python 画波动率锥（Volatility Cone）？

标题：当前波动率35%算高吗？用波动率锥比较同一窗口的历史

摘要：从35%是否算高独立解释波动率锥，保留对数收益、多窗口分位、当前秩和绘图代码，区分历史描述、均值回归与期权定价。

正文：

**一句话回答：** 一个波动率数字没有独立的高低标准。可以分别为5、10、20、60、120期已实现波动建立历史分位，再放入当前值，观察它在相同窗口中的位置。这个比较不承诺均值回归，也不能把历史分位直接转换成期权便宜或昂贵的结论。

##### 1. 先为比较对象划定范围

20期的35%与120期的35%未必处在各自历史分布的同一位置。波动率锥将多个尺度的历史最小值、25%分位、中位、75%分位和最大值放在同一张图表中，让当前值有可解释的参照，而不是将不同窗口的数值混成一个统一排行榜。

高波动有时会持续，有时会下降，市场结构变化还会让旧分布失去代表性。名称里的“锥”也只是常用图形叫法，不要求分位曲线一定几何规整。先固定历史范围和计算定义，比先判断该押哪种波动策略更重要。

##### 2. 数据要先满足收益计算前提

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

##### 3. 为每个窗口构造同口径的历史序列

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

##### 4. 分位表与当前经验排名各自怎么定义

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

##### 5. 画图时不要另造一套数值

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

##### 6. 期权与择时用途需要额外条件

历史已实现波动可以作为观察市场状态的一个参照。若与隐含波动比较，必须匹配未来到期跨度、收益定义和市场条件，还要考虑波动风险溢价、供需与模型假设。只看“隐含波动高于锥的中位数”，无法直接判断定价不合理。

多个窗口提供不同平滑尺度，短窗通常响应更快、长窗混入更多过去信息，但不能保证某种窗口在所有市场里更稳定或更能预测。简单收益在小幅变化时与对数收益接近，大幅变化时未必如此；两者都能形成统计，不能在历史和当前之间随意切换。

##### 7. FAQ

**Q：1. 为什么要画多个窗口而不是只报一个波动率？**

**A：** 因为不同窗口代表不同的观察跨度。多尺度可以同时展示短期与长期状态，但每个值仍应放回自身窗口的历史分布，而不是直接把窗口大小当作高低风险排名。

**Q：2. 历史高位是否适合立刻做空波动？**

**A：** 锥只描述历史相对位置，不能据此确定策略方向。波动可能继续维持高位，期权还存在期限、溢价和执行成本；需要额外模型与样本外验证。

**Q：3. 必须使用对数收益吗？**

**A：** 不是唯一选择，但定义要一致。对数收益具有时间可加性，简单收益更直接对应区间涨跌；大幅变化时二者可能有明显差异，年化和历史分位也应采用同一口径。

**Q：4. 需要什么访问权限？**

**A：** 行情调用需要API Key，实际历史深度、额度和多证券批量能力取决于当前账户及官方说明。返回不足时应保留缺额，不能把少量数据包装成充分的长期历史参照。

##### 8. 小结

波动率锥不是一条预测波动回归的轨迹，而是一组明确窗口下的历史分布摘要。统一收益和年化、排除当前自我参照、说明并列秩与样本依赖后，它才能帮助回答“这个数字在自己的历史里处于什么位置”。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-10_1300_C_csdn -->
#### CSDN

来源：Sheet2 第81行｜如何用 Python 计算蔡金资金流 CMF 指标？

标题：pandas计算CMF蔡金资金流：区间位置加权与零量窗口处理

摘要：完整实现120根OHLCV的20期CMF、平价中性与零量NaN，保留历史-.1981及阈值示例，区分代理指标与真实资金流。

正文：

**一句话回答：** CMF先把收盘价在当日高低区间的位置映射为-1至1的乘数，再按成交量加权，计算N根资金流量之和与成交量之和的比值。它是量价代理指标，不能直接证明真实资金净流入、主力吸筹或出货；零价差、零总量和预热期需要分开处理。

##### 1. CMF、OBV和MFI衡量的是不同代理量

成交量本身没有买卖资金身份，CMF引入的“方向”来自一个计算约定：收在区间上沿记正、下沿记负。每笔成交本身都有买卖双方，这种加权不等于账户级净资金转移，也不能用它识别谁在买入。

OBV通常按相邻收盘涨跌给当根成交量整体加减，CMF则给同一根内的收盘相对位置连续赋权。MFI用典型价和成交量构造正负流量，再映射到0至100范围；CMF的正常定义范围是-1至1。它们可以提供不同视角，不能按“更细腻”就认定某个指标预测更好。

##### 2. 取得120根OHLCV并验证输入

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
df = qd.klines.get('600519.SH', period='1d', count=120,
                   adjust='forward', to_dataframe=True)
if df is None or df.empty:
    raise ValueError('没有返回日线')
df = df.copy()
df['trade_date'] = pd.to_datetime(df['trade_date'], errors='raise')
df = df.sort_values('trade_date').reset_index(drop=True)
if df['trade_date'].duplicated().any():
    raise ValueError('日期重复')
for column in ['high', 'low', 'close', 'volume']:
    df[column] = pd.to_numeric(df[column], errors='raise').astype(float)
values = df[['high', 'low', 'close', 'volume']]
if not np.isfinite(values.to_numpy()).all():
    raise ValueError('存在缺失或非有限值')
if df[['high', 'low', 'close']].le(0).any().any() or df['volume'].lt(0).any():
    raise ValueError('价格或成交量非法')
if (df['high'] < df['low']).any() or ((df['close'] < df['low']) | (df['close'] > df['high'])).any():
    raise ValueError('OHLC区间关系异常')
```

示例保持`adjust='forward'`，便于与同口径价格图比较，但CMF没有直接使用昨日收盘价：若当日H/L/C同时经过同一个正比例缩放或平移，收盘区间位置比值不变。因此不能声称未复权的隔日除权缺口必然像收益率那样直接污染该乘数。跨日期成交量权重是否调整，以及价格数据是否来自一致口径，仍要核对；不要把不同调整方式的字段混在一根K线上。

##### 3. 从MFM到MFV，再到滚动CMF

乘数可写为`((C-L)-(H-C))/(H-L)`，也就是`(2C-H-L)/(H-L)`。区间上沿为1，下沿为-1，正中为0。高低价相同无法得到方向，本文明确约定将该根乘数设为0。

```python
def cmf(frame, n=20):
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError('窗口必须为正整数')
    high, low = frame['high'], frame['low']
    close, volume = frame['close'], frame['volume']
    width = high - low
    multiplier = pd.Series(0.0, index=frame.index)
    directional = width.gt(0)
    multiplier.loc[directional] = (
        (close.loc[directional] - low.loc[directional])
        - (high.loc[directional] - close.loc[directional])
    ) / width.loc[directional]
    money_flow_volume = multiplier * volume
    numerator = money_flow_volume.rolling(n, min_periods=n).sum()
    denominator = volume.rolling(n, min_periods=n).sum()
    result = numerator / denominator.where(denominator.gt(0))
    return result

df['cmf20'] = cmf(df, 20)
print(df[['trade_date', 'close', 'cmf20']].tail().to_string(index=False))
valid = df['cmf20'].dropna()
print('有效值在[-1,1]内:', bool(valid.between(-1 - 1e-12, 1 + 1e-12).all()))
```

当成交量非负且窗口总量大于0，CMF是区间乘数的加权平均，因此位于-1至1。全零成交量窗口没有可用权重，应返回NaN；前19根也因20根预热尚未完成而为NaN。不能为了“无NaN”把这些未知值填成0。

高等于低可能出现在一字板，也可能来自零量或其他平价记录，仅凭相等无法认定涨停。一字板乘数设0是中性约定，不是对真实买卖压力作出测量。下面仅提供本地构造检查代码，未在本文执行：

```python
flat = pd.DataFrame({'high': [10.0] * 20, 'low': [10.0] * 20,
                     'close': [10.0] * 20, 'volume': [100.0] * 20})
flat_result = cmf(flat, 20)
print('前19根预热是否缺失:', flat_result.iloc[:19].isna().all())
print('满窗后中性值:', flat_result.iloc[-1])
zero_volume = flat.assign(volume=0.0)
print('全零量窗口是否未定义:', pd.isna(cmf(zero_volume, 20).iloc[-1]))
```

##### 4. 用阈值描述统计，不冒充真实资金方向

```python
last = df['cmf20'].iloc[-1]
if pd.isna(last):
    description = '预热不足或总量为零，暂不可解释'
elif last > 0.10:
    description = '收盘区间位置的成交量加权明显偏正'
elif last < -0.10:
    description = '收盘区间位置的成交量加权明显偏负'
else:
    description = '按±0.10演示阈值未见明显偏向'
print(last, description)
```

0.10和-0.10是演示阈值，不是市场公认的资金分类标准。持续正值且价格上行，可以描述为这两个观察同时存在；价格创新高而CMF走弱，也只是量价不一致的候选。确认背离还需要定义两组高点、确认延迟和样本窗口，不能直接把它解释成上涨必然衰竭。

一组标记为2026-10-04、当时SDK 0.1.4的历史记录，使用贵州茅台近120根日线，报告CMF(20) **-0.1981**。它在定义区间内，但只能表述为该窗口的加权位置偏负，不能因此证明近一个月实际资金温和净流出。本文没有重新运行取数或计算，历史版本不作为当前依赖约束。

##### 5. 参数和数据口径

| 字段或参数 | 用途 | 注意 |
| --- | --- | --- |
| `period='1d'` | 每根使用日内高低收与量 | 改周线或分钟线后统计含义随之变化 |
| `n=20` | 汇总20根MFV与量 | 10、40至60可作待测试候选 |
| H/L/C | 收盘区间乘数 | 必须同根、同口径且C在区间内 |
| volume | 非负权重 | 全窗总量为0时未定义 |
| MFV | 乘数乘成交量 | 不是实际买入金额减卖出金额 |
| CMF | 滚动加权位置 | 非真实账户级资金流 |

成交量统一乘以同一常数时，分子和分母的比例不变，所以“股”与“手”的固定单位换算不会改变CMF。但跨证券、跨时段使用不同单位或不一致复权量，就不能依赖这种抵消。停牌后放量、异常量或单个大成交量日会改变权重，需要结合数据质量理解。

##### 6. 使用边界

CMF不比较昨日收盘，因此可能在跳空下跌后出现正值，只要当天收在自身区间较高位置；这不矛盾，说明它测的是另一件事。缺失数据不能与高等于低混为一谈，后者的中性约定不应将前者全部填成0。

窗口变长通常会改变平滑与响应特征，但不同成交量权重下不能保证任何一段都更稳定。短窗10、常用20或长窗40至60应在相同日期和执行假设下比较。CMF不提供主力身份、资金账户或未来价格方向，单指标背离也不能替代风险管理。

##### 7. FAQ

**Q：1. CMF、MFI、OBV该怎样选择？**

**A：** 研究收盘在区间中的位置与量的关系，可看CMF；研究典型价方向和成交量映射的0至100摆动，可看MFI；观察按收盘涨跌累计的量能可看OBV。它们口径不同，可以比较信息是否互补，但不能因为多个代理同向就证明真实资金流或胜率。

**Q：2. N取多少合适？**

**A：** 20是常见演示窗口，10和40至60可以用于比较更短或更长观察。参数改变会改变预热和响应，也可能增加过度选择风险，应保留区间外验证，而不是直接把短窗叫作更准确。

**Q：3. 批量或全市场计算需要什么权限？**

**A：** 接口调用需要有效API Key，历史、额度、批量和标的池能力以当前账户与官方说明为准。本地公式不依赖TA-Lib；全池研究仍需处理缺项、日期一致性和证券范围，不能从单股例子推断所有权限已可用。

##### 8. 小结

CMF可以用简洁的滚动加权表达式实现，但解释必须克制：它衡量量价代理关系，不能直接识别资金主体。明确零价差约定、零量窗口和预热期，再看阈值与价格是否同步，才能让结果有可审查的边界。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第60行｜如何用 Python 统计 A 股连续涨停（几连板）？

标题：Python统计A股连续涨停：候选阈值、规则日期和区间截断

摘要：将连板拆为近似阈值、逐日官方上限价标记和连续段计数，完整保留250根/15根/前50候选/前10输出及10/20/30/5历史比例，显式处理未知和截断。

正文：

**一句话回答：** 连板计数本身只是连续布尔值统计，难点是每个证券、每个日期的涨停标记是否可靠。百分比阈值只能做近似候选；精确收盘涨停应核对当日实际价格与有效涨停价，并处理上市初期、风险警示和规则变更。本文保留单股与候选扫描流程，不把前复权涨幅达到9.8%自动称作真实封板。

##### 1. 先定义要统计哪一种“板”

收盘到达涨停价、盘中曾触及涨停、一字涨停、触板后打开，是不同事件。单根日线与收盘涨幅不足以还原封单和开板时间；高低价可以提供价格范围线索，精确日内顺序仍需要相应频率的数据，五档快照也不能自动还原整天历史。

这里关注收盘涨停序列和由它得到的当前连续段、样本内最长段及合计次数。若没有可信的当日规则和涨停价，只能输出清楚标注的近似候选。特别是“ST一律5%”“只看300前缀”以及“前复权后就是交易所涨停判定价”，都不能作为通用规则。

##### 2. 取得250根日线，同时区分收益视角与实际价格视角

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def load_bars(symbol, count=250, adjust='forward'):
    frame = qd.klines.get(symbol, period='1d', count=count,
                          adjust=adjust, to_dataframe=True)
    if frame is None or frame.empty:
        raise ValueError(f'{symbol}: 没有日线')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date').reset_index(drop=True)
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    frame['close'] = pd.to_numeric(frame['close'], errors='raise').astype(float)
    if not np.isfinite(frame['close'].to_numpy()).all() or frame['close'].le(0).any():
        raise ValueError('收盘价必须为有限正数')
    frame['ret'] = frame['close'].pct_change(fill_method=None)
    return frame

symbol = '600519.SH'
df = load_bars(symbol, 250, 'forward')
print(df[['trade_date', 'close', 'ret']].tail(3).to_string(index=False))
```

前复权收益有助于研究跨公司行动的价格变化，却不是实际交易价格。交易所涨停判定使用当日有效参考价、规则和最小价位等条件，除权日参考价不一定等于未经调整的昨日收盘。精确比较时，应使用`adjust='none'`的实际价格与可信的当日涨停价，不把复权后的两端收益直接代替官方价格限制。

##### 3. 板块阈值是历史规则示例，不是完整规则引擎

| 场景 | 常见历史比例示例 | 仍需核对 |
| --- | --- | --- |
| 沪深主板普通交易日 | 10% | 证券状态、适用日期、特殊交易日 |
| 创业板300/301等 | 20% | 改革前后规则不同，不能用于所有历史 |
| 科创板688等 | 20% | 上市初期等例外 |
| 北交所`.BJ` | 30% | 首日等特殊安排 |
| 部分主板ST/*ST历史规则 | 5% | 不是所有板块、所有日期统一5% |

创业板2020年8月改革前后不能用一个固定20%规则覆盖，当前名称也不能反推过去每一天的风险警示状态。证券前缀可辅助分类，但完整判定还需要当日板块、状态、参考价和规则版本。以下函数只演示在**已经核实为常规交易日**的前提下，如何表达比例，不声称自动核实了当前所有制度。

```python
def illustrative_ratio(symbol, *, is_st=False, ordinary_rule_verified=False,
                       mainboard_st_5pct_verified=False):
    if not ordinary_rule_verified:
        return None
    code, separator, exchange = symbol.partition('.')
    if not separator:
        return None
    if exchange == 'SZ' and code.startswith(('300', '301')):
        return 0.20
    if exchange == 'SH' and code.startswith('688'):
        return 0.20
    if exchange == 'BJ':
        return 0.30
    mainboard = (exchange == 'SH' and code.startswith(('600', '601', '603', '605'))
                 or exchange == 'SZ' and code.startswith(('000', '001', '002')))
    if not mainboard:
        return None
    if is_st:
        return 0.05 if mainboard_st_5pct_verified else None
    return 0.10

def approximate_flags(frame, ratios, tol=0.002):
    if not 0 <= tol < 0.01:
        raise ValueError('tol应显式限定')
    ratios = pd.Series(ratios, index=frame.index, dtype=float)
    valid = frame['ret'].notna() & ratios.notna() & ratios.gt(tol)
    flags = pd.Series(pd.NA, index=frame.index, dtype='boolean')
    flags.loc[valid] = frame.loc[valid, 'ret'].ge(ratios.loc[valid] - tol)
    return flags

# 仅演示“所有这些日子已核实适用普通10%”这一假设的代码路径。
# 真实研究须把每个日期的比例、特殊日和未知规则传入，不能照抄为已验证结论。
assumed_ratios = pd.Series(0.10, index=df.index)
flags = approximate_flags(df, assumed_ratios, tol=0.002)
```

`tol=0.002`是0.2个百分点，所以10%规则下会将9.8%以上标成候选，其中可能包括未真正到达涨停价的记录。它不能替代价格精度和四舍五入规则。第一根没有上一价格，规则未知或特殊日未核实也保留未知，不用False伪装成确定未涨停。

##### 4. 精确标记的输入应该长什么样

如果已经从可信资料取得逐日官方上限价，可将其作为明确输入，与实际收盘价比较。下面的列是本地输入约定，不是虚构的SDK字段或端点。

```python
def close_at_official_limit(raw_frame, official_upper, tick=0.01):
    upper = pd.Series(official_upper, index=raw_frame.index, dtype=float)
    if tick <= 0:
        raise ValueError('最小价位必须为正')
    valid = upper.notna() & np.isfinite(upper) & upper.gt(0)
    result = pd.Series(pd.NA, index=raw_frame.index, dtype='boolean')
    result.loc[valid] = (raw_frame.loc[valid, 'close'] - upper.loc[valid]).abs().le(tick / 2)
    return result

# raw_frame = load_bars(symbol, 250, 'none')
# official_upper必须先按相同trade_date核对并对齐；无价格限制日保持未知。
```

同一交易日没有价格限制，不是“比例设成很大就能继续算”。IPO初期、重新上市、退市整理等场景各有适用规则，不能把某个名称全部套入一个例外结论。历史ST状态与当前`ext.name`也不是同一份信息；名称可提示进一步核对，不能自动成为跨历史的规则真值。

##### 5. 统计当前段、最长确认段和样本截断

```python
def current_streak(series):
    length = 0
    for value in reversed(series.tolist()):
        if pd.isna(value):
            return {'count': length, 'lower_bound_only': True}
        if not bool(value):
            return {'count': length, 'lower_bound_only': False}
        length += 1
    return {'count': length, 'lower_bound_only': True}

def max_confirmed_streak(series):
    best = running = 0
    for value in series.tolist():
        if pd.isna(value) or not bool(value):
            running = 0
        else:
            running += 1
            best = max(best, running)
    return best

print('当前候选连续段:', current_streak(flags))
print('样本内最长已确认候选段:', max_confirmed_streak(flags))
print('候选总数:', int(flags.fillna(False).sum()), '未知日数:', int(flags.isna().sum()))
```

遇到未知值，当前段只能说明已经看到多少个连续候选，不能宣称此前一定断板。整个回看窗口都为真时也只是下界，因为窗口之前可能继续；250根不等于全历史。样本内最长确认段同样不能越过缺数推断，填False仅用于合计已知True，不是给未知交易日定性。

“交易日连续”还要求日历完整。停牌时是按证券实际交易序列还是按市场交易日定义断板，需要研究者事先说明，不能由`dropna`无意决定。精确标记和近似标记都可送入上述计数函数，但结果名称必须反映输入质量。

##### 6. 从快照缩小候选，再回看15根

快照`ext.change_pct`按给定接口约定是小数，0.098表示9.8%。不能统一筛9.8%以上后声称覆盖所有风险警示股票；应使用已核实的当日规则映射。下面函数只接收该映射，没有规则的证券明确跳过。

```python
def snapshot_candidates(snapshot, verified_ratios, tol=0.002):
    rows = snapshot.copy()
    rows['fractional_change'] = pd.to_numeric(rows['ext.change_pct'], errors='coerce')
    rows['verified_ratio'] = rows['symbol'].map(verified_ratios)
    valid = rows['fractional_change'].notna() & rows['verified_ratio'].notna()
    return rows.loc[valid & rows['fractional_change'].ge(rows['verified_ratio'] - tol), 'symbol'].tolist()

def scan_candidates(closed_date, today_rules, history_rules):
    target = pd.Timestamp(closed_date).normalize()
    quotes = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
    candidates = snapshot_candidates(quotes, today_rules)
    board_rows, skipped = [], []
    for code in candidates[:50]:
        bars = load_bars(code, 15, 'forward')
        bars = bars.loc[bars['trade_date'].dt.normalize() <= target].reset_index(drop=True)
        if bars.empty or bars['trade_date'].iloc[-1].normalize() != target:
            skipped.append((code, '末条日期不匹配'))
            continue
        rules_by_date = history_rules.get(code, {})
        ratios = bars['trade_date'].dt.strftime('%Y-%m-%d').map(rules_by_date)
        marked = approximate_flags(bars, ratios)
        segment = current_streak(marked)
        board_rows.append({'symbol': code, **segment})
    result = pd.DataFrame(board_rows, columns=['symbol', 'count', 'lower_bound_only'])
    return result.sort_values('count', ascending=False).head(10), skipped
```

这里保留前50只演示限制、15根回看和前10名输出，但需要真实的当日及逐日规则输入才运行；没有这些规则，不能用空映射后的空表冒充“今天没有连板股”。快照还必须与目标收盘日对应，盘中快照与收盘连板不同。15根价格只有14个可计算收益位置，长期连续段容易被截断。只对候选回看可减少请求，但仍要记录覆盖范围、缓存和缺项，不能把演示列表叫成完整梯队。

##### 7. FAQ

**Q：1. 名称含ST就统一按5%吗？**

**A：** 名称可作为风险警示线索，不能跨板块和日期直接统一成5%。应核对当日规则与历史状态，双创、北交所或规则变更后的处理不应由一个当前名称覆盖。代码前缀也只能辅助识别。

**Q：2. 日线能精确分辨一字板和炸板吗？**

**A：** 合法日线的高低开收相等可以提供一字价格形态线索，但成交、实际涨停价和规则仍需核对。盘中封单、开板次数及先后顺序需要更细数据；某一刻五档快照不等于全日历史。

**Q：3. 连板从什么时候开始数？**

**A：** 从目标已收盘日向前检查符合定义的连续涨停日，遇到确定未涨停才确认结束；遇到未知或样本边界则报告下界。样本内最长段不能叫作全历史纪录，停牌和缺数的处理也要提前说明。

**Q：4. 全池扫描有什么权限前提？**

**A：** 需要有效API Key，标的池、历史与调用额度以账户和官方当前说明为准。精确规则及上限价还必须有可信来源，不能把能访问OHLCV等同于所有证券的历史涨停制度已经齐备。

##### 8. 小结

连续计数容易实现，可靠的涨停标记才是统计前提。保留阈值候选、官方价格比较和规则未知三种情况，明确日期与回看截断，才能避免把一个百分比筛选包装成精确连板。本文未执行行情扫描、规则取证或任何当前连板统计。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第81行｜如何用 Python 计算蔡金资金流 CMF 指标？

标题：CMF变负就代表资金流出吗？先看它实际计算了什么

摘要：从CMF负值能否证明资金流出展开，独立讲解区间加权、零量/预热和跳空场景，保留完整计算与三项FAQ。

正文：

**一句话回答：** CMF的正负来自收盘价在每根高低区间中的位置，再由成交量加权，并不是资金账户真实流入或流出的直接测量。用120根日线计算20期CMF很容易，难点是解释零价差、零成交量、预热以及跳空场景，避免把量价代理当成主力行为证据。

##### 1. “方向”来自规则，不来自成交者身份

CMF的乘数将最高价附近的收盘映射为接近1，最低价附近映射为接近-1，区间中点则为0。然后让成交量更大的观察贡献更大权重。这个方法回答的是“较大的量是否伴随较高或较低的区间收盘位置”，没有识别买家、卖家或资金归属。

OBV用相邻收盘涨跌决定一根量加还是减，CMF用本根区间位置连续赋权；MFI又采用典型价和量的正负流量结构，并映射到0至100。把它们放在一起比较有助于理解差别，却不能说CMF更细腻就必然更有预测力。每笔成交都有买卖双方，“资金净流入”作为指标术语不等于账户级事实。

##### 2. 先准备一致、有效的OHLCV

本例保持日线、120根、前复权口径。依次执行下面代码块可形成示例；调用权限和API Key由环境提供。

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
bars = qd.klines.get('600519.SH', period='1d', count=120,
                     adjust='forward', to_dataframe=True)
if bars is None or bars.empty:
    raise ValueError('没有OHLCV记录')
bars = bars.copy()
bars['trade_date'] = pd.to_datetime(bars['trade_date'], errors='raise')
bars = bars.sort_values('trade_date').reset_index(drop=True)
if bars['trade_date'].duplicated().any():
    raise ValueError('交易日期重复')
fields = ['high', 'low', 'close', 'volume']
for field in fields:
    bars[field] = pd.to_numeric(bars[field], errors='raise').astype(float)
if not np.isfinite(bars[fields].to_numpy()).all():
    raise ValueError('OHLCV存在缺失或非有限值')
if bars[['high', 'low', 'close']].le(0).any().any() or bars['volume'].lt(0).any():
    raise ValueError('价格和量不满足输入前提')
if (bars['high'] < bars['low']).any():
    raise ValueError('最高价与最低价矛盾')
if ((bars['close'] < bars['low']) | (bars['close'] > bars['high'])).any():
    raise ValueError('收盘超出区间')
```

与收益率指标不同，CMF没有直接比较前一天的收盘。若同一根H/L/C使用同一个正比例缩放或平移，区间位置比值不变，所以不能照搬“隔日除权缺口必然制造假资金流”的解释。前复权仍便于与一致口径价格图配合，但不同字段、不同日期的量权重怎样调整，必须核对，不能混搭。

##### 3. 三个量的完整计算

资金流乘数MFM是`(2C-H-L)/(H-L)`；MFV是MFM乘以量；CMF是窗口内MFV之和除以量之和。高等于低时本文令乘数为0，不凭一个平价区间判定买卖方向。

```python
def calculate_cmf(table, n=20):
    if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
        raise ValueError('n必须为正整数')
    h, l, c, v = (table[key] for key in ['high', 'low', 'close', 'volume'])
    span = h - l
    weights = pd.Series(0.0, index=table.index)
    usable = span.gt(0)
    weights.loc[usable] = (2 * c.loc[usable] - h.loc[usable] - l.loc[usable]) / span.loc[usable]
    signed_volume = weights * v
    window_flow = signed_volume.rolling(n, min_periods=n).sum()
    window_volume = v.rolling(n, min_periods=n).sum()
    return window_flow / window_volume.where(window_volume.gt(0))

bars['cmf20'] = calculate_cmf(bars, 20)
print(bars[['trade_date', 'close', 'cmf20']].tail().to_string(index=False))
observed = bars['cmf20'].dropna()
print('定义区间检查:', observed.between(-1 - 1e-12, 1 + 1e-12).all())
```

只要H/L/C合法、量非负且窗口总量大于0，这个结果是-1至1乘数的加权平均，因此不会超出该范围。20期计算的前19根没有完整窗口，保留NaN；全窗口成交量为0时分母无意义，也应NaN。不能为了让程序显示“正常”就把所有缺失当中性。

对于平价且有量的20根构造数据，中性约定会使满窗口后得到0；开头仍有预热缺失。以下是可用于本地验证的代码，不是本文已经执行的测试记录：

```python
constant = pd.DataFrame({
    'high': [10.0] * 20, 'low': [10.0] * 20,
    'close': [10.0] * 20, 'volume': [100.0] * 20,
})
neutral = calculate_cmf(constant, 20)
print('预热:', neutral.iloc[:19].isna().all(), '末值:', neutral.iloc[-1])
without_volume = constant.assign(volume=0.0)
print('零量窗口:', calculate_cmf(without_volume, 20).iloc[-1])
```

高低价相等可能是某类一字走势，也可能有其他原因，单凭这两个字段不能证明涨停或某种资金意图。用0处理是计算约定，不是把没有区间信息的记录补成真实的买卖平衡。

##### 4. 阈值只能给观察命名

```python
latest = bars['cmf20'].iloc[-1]
if pd.isna(latest):
    label = '暂无可解释的满窗口结果'
elif latest > 0.10:
    label = '量权重下的收盘位置偏正'
elif latest < -0.10:
    label = '量权重下的收盘位置偏负'
else:
    label = '处于演示阈值之间'
print(latest, label)
```

±0.10只是说明如何设置规则。持续正CMF与价格上行可以同时观察，价格到达高位而CMF下降也可以作为待检验的不一致情形，但它们没有给出反转概率。严格背离需要指定可配对的高低点及确认时刻，不能用一句“动能衰竭”跳过这些定义。

历史记录曾在标记为2026-10-04的条件下，用当时SDK 0.1.4取得贵州茅台约120根日线，报告CMF(20)为 **-0.1981**。它说明那组数据中加权收盘位置偏负，不足以证明真实资金流出。本文没有重复取数或计算，也未将那个版本号变成当前依赖要求。

##### 5. 什么时候最容易读错这个指标

CMF只看本根内部位置，跳空下跌当天若收在本根高位，也可能贡献正值；这与隔日价格走弱并不矛盾。若把它误认为相邻收盘涨跌量，就与OBV的口径混在一起了。

成交量单位若在整个窗口里统一乘同一个常数，分子分母会抵消；若不同日期使用了不同缩放，则权重结构可能改变。停牌后的放量、大宗异常记录或数据质量问题，也可能使某天占据很大权重，应核对原因再解释。

| 选择 | 本文条件 | 研究时要交代 |
| --- | --- | --- |
| 频率 | 日线 | 周线/分钟线不能沿用同一时间含义 |
| 窗口 | 20根 | 10、40至60只是可比较候选 |
| 价格 | 同口径H/L/C | 不能混合复权方式 |
| 量 | 非负且窗口总量有效 | 全零量保持未定义 |
| 输出 | -1至1的代理量 | 不直接代表真实账户资金 |

长窗通常改变平滑与反应速度，但量的权重并非固定，不能把每次参数调整都描述为必然更稳。短窗也不自动更准确。选择参数、判断背离和制定实际交易规则是后续研究，本文没有执行筛选或收益回测。

##### 6. FAQ

**Q：1. 20期是不是唯一正确的窗口？**

**A：** 不是。可以对比10或40至60等不同跨度，前提是统一日期和观察方法，保留独立验证。缩短窗口往往更敏感，却不能仅凭信号更多判断准确性。

**Q：2. 与MFI和OBV组合是不是更可靠？**

**A：** 先弄清它们各自的输入：CMF看本根收盘位置，OBV看相邻收盘方向，MFI看典型价的正负流量结构。组合是否提供新增信息要单独检验，多个相关代理同时出现不等于真实资金方向已经证实。

**Q：3. 单股和全市场计算的调用条件一样吗？**

**A：** 需要有效API Key，实际历史、额度和批量/标的池能力以账户及官方当前说明为准。全池研究还有缺项和日期一致性问题，不能将单股代码可运行当成全池数据条件已经满足。

##### 7. 小结

CMF可以清楚地写成“收盘区间位置的量加权平均”。保留这个定义，比给它贴上吸筹或出货标签更有用。零量、零价差和预热处理明确后，再观察它与价格是否同步，结论才不会越过数据实际提供的信息。

##### 8. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-10_1500_C_csdn -->
#### CSDN

来源：Sheet2 第85行｜如何用 Python 筛选今日跳空高开/低开的股票？

标题：Python扫描跳空高开与低开：快照清洗、百分比筛选和开盘后走势对照

摘要：完整实现开盘相对前收的高开低开扫描、异常价格隔离、3%阈值和现价位置对照，说明交易日、除权口径与回补统计边界。

正文：

**一句话回答：**用同一行情快照中的开盘价 `open` 与前收参考价 `prev_close` 计算 `(open / prev_close - 1) × 100`，再按正负阈值分别筛选。代码应先排除未形成有效开盘价、前收非正和非有限数值，核实快照所属交易日；当前价相对开盘价的高低只是价格位置，不能直接解释为资金流入或可成交信号。

##### 1. 先定义我们要扫描的“跳空”

这里研究今日开盘相对前收的偏离，不要求今天整个价格区间与昨天完全不重叠。因此，高开3%并不自动等于技术图形上“最低价高于昨日最高价”的完整向上缺口。后者需要昨天最高价、今天最低价以及一致的价格口径，不能只靠开盘快照确认。

高开可能与隔夜消息、情绪变化有关，低开也可能伴随风险事件，但价格本身不能证明消息原因。本文先提供可复核的筛选表，再讨论使用边界，不把一个百分比改写成行情预测。示例阈值3%，更大的5%也可以研究，不同涨跌幅制度下的可比性需要另外处理。

##### 2. 准备环境并取得全市场快照

```bash
python -m pip install quantdash pandas numpy
# 在运行环境安全设置 QUANTDASH_API_KEY，代码不打印密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print([x for x in ("symbol", "open", "prev_close", "last_price")
       if x in q.columns])
```

开始处理之前，必须从实际响应或行情端核对数据日期、时区、交易状态和字段定义。开盘前返回的数据可能仍对应上一交易日；停牌股票也可能保留旧开盘。示例没有假设一个未经确认的时间戳或交易状态字段，因此不会声称下列价格清洗已经解决了日期有效性。应在已确认是目标交易日有效快照后运行下一步。

| 字段 | 本文用途 | 处理约定 |
| --- | --- | --- |
| symbol | 标的标识 | 必须存在，重复标的先报错 |
| open | 该快照交易日开盘价 | 有限且大于0 |
| prev_close | 行情提供的前收参考价 | 有限且大于0，核对除权日口径 |
| last_price | 当前价或收盘后的最新价 | 只有有效时才做开盘后对照 |
| ext.name | 展示名称 | 可选，不参与计算 |
| ext.change_pct | 相对参考价涨跌幅 | 若使用，先确认是小数还是百分数 |

##### 3. 一次清洗后计算跳空百分比

```python
def gap_table(snapshot):
    required = {"symbol", "open", "prev_close"}
    if not required.issubset(snapshot.columns):
        raise ValueError(f"缺少字段: {sorted(required - set(snapshot.columns))}")
    out = snapshot.copy()
    if out["symbol"].isna().any() or out["symbol"].duplicated().any():
        raise ValueError("symbol缺失或重复，需先确认快照范围")
    if "ext.name" not in out:
        out["ext.name"] = ""
    for col in ("open", "prev_close"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    valid = (np.isfinite(out["open"]) & (out["open"] > 0)
             & np.isfinite(out["prev_close"]) & (out["prev_close"] > 0))
    rejected = out.loc[~valid, ["symbol", "open", "prev_close"]].copy()
    out = out.loc[valid].copy()
    out["gap_pct"] = (out["open"] / out["prev_close"] - 1) * 100
    return out, rejected

gaps, rejected = gap_table(q)
cols = ["symbol", "ext.name", "open", "prev_close", "gap_pct"]
print(gaps[cols].head(3).to_string(index=False))
print("价格不合格条数:", len(rejected))
```

除了去掉零或负前收，还要去掉零开盘和非数值数据，否则尚未开盘的记录可能被误判为低开100%。被过滤的记录应留下，而不是悄悄当成没有跳空。新股首日没有可比前收时不能套用公式；复牌日也需要结合实际报价定义判断。

若行情在除权除息日使用调整后的前收参考价，它不一定等于前一根未复权日线的收盘价。不要把前复权历史收盘与未复权实时开盘直接拼起来，也不要为了“修正”而任意替换已定义的参考价。要先确定研究的是交易所参考价变化还是持有人总回报口径。

##### 4. 分别筛高开、低开并排序

```python
GAP = 3.0  # 单位为百分数；3.0表示3%，不是0.03。
if not np.isfinite(GAP) or GAP <= 0:
    raise ValueError("阈值必须为正数")
gap_up = gaps.loc[gaps["gap_pct"] >= GAP].sort_values(
    "gap_pct", ascending=False).copy()
gap_down = gaps.loc[gaps["gap_pct"] <= -GAP].sort_values("gap_pct").copy()
print(f"高开至少{GAP}%: {len(gap_up)}只")
print(gap_up[cols].head(5).to_string(index=False))
print(f"低开至少{GAP}%: {len(gap_down)}只")
print(gap_down[cols].head(5).to_string(index=False))
```

这里包含恰好等于阈值的股票。排序和判断使用未四舍五入的数值，展示时才决定小数位。若研究不同板块，应保留对应市场、交易规则和风险警示信息；3%或5%只是统一的绝对涨幅筛选，不能据此断言不同板块处在相同的情绪或涨停进度。

##### 5. 看高开以后位于开盘上方还是下方

用当前价与开盘直接比较最直观。也可以把当前价相对同一个 `prev_close` 的涨跌幅，与 `gap_pct` 比较；分母相同且为正时，两种判断等价。

```python
if "last_price" in gap_up:
    gap_up["last_price"] = pd.to_numeric(gap_up["last_price"], errors="coerce")
    ok = np.isfinite(gap_up["last_price"]) & (gap_up["last_price"] > 0)
    observed = gap_up.loc[ok].copy()
    observed["chg_pct"] = (observed["last_price"] / observed["prev_close"] - 1) * 100
    above_open = observed.loc[observed["last_price"] > observed["open"]]
    below_open = observed.loc[observed["last_price"] < observed["open"]]
    at_open = observed.loc[observed["last_price"] == observed["open"]]
    print("高于开盘/低于开盘/等于开盘:", len(above_open), len(below_open), len(at_open))
    print("缺少有效当前价:", int((~ok).sum()))
else:
    print("缺少last_price，跳过开盘后位置判断")

# 仅在确认ext.change_pct为小数、参考价与prev_close一致时，才可这样换算：
if "ext.change_pct" in gaps:
    reported_pct = pd.to_numeric(gaps["ext.change_pct"], errors="coerce") * 100
    print(reported_pct.head(3))
```

“当前高于开盘”没有告诉我们盘中曾经冲到多高，也无法证明资金继续抢筹；“低于开盘”也不是已经确认整天走弱。要描述冲高回落轨迹，需要分时序列或高低价。实时截图会随行情更新，盘后对照又是收盘位置，二者不能混称为同一时刻的结论。

##### 6. 可交易性与解释边界

- 一字涨停可能难以成交；五档盘口和成交量只能提供观察，不能保证排队成交。本文没有加入未经核实的盘口接口。
- 缺口是否回补取决于缺口定义、观察期限、市场和样本，不能无条件声称“多数一定回补”。实时扫描不包含回补统计。
- 使用范围受实际账号权限、额度和接口响应约束；全市场返回不完整时不能把筛选条数称为全市场总数。
- 示例只读取行情并本地筛选，不发送交易指令，也没有在本文写作时运行实时扫描或输出今日命中数。

##### 7. 常见问题（FAQ）

**Q：1. 跳空幅度怎么算？**

**A：** 开盘除以前收参考价再减1，最后乘100得到百分数。前提是两者有效、对应同一标的和一致参考口径；前收为0时必须排除。

**Q：2. 这和历史跳空缺口研究有什么不同？**

**A：** 这里回答当前快照里哪些股票高开或低开。历史研究还要定义缺口形成、回补价格、最长观察期和样本终止规则，才能计算回补概率，不能从今天的筛选直接推出。

**Q：3. 怎样只检查自选股或某个范围？**

**A：** 用明确的标的列表替代全市场参数，之后沿用同一清洗和筛选函数。比如：

```python
watch = qd.quotes.get(symbols=["600519.SH", "000001.SZ"], to_dataframe=True)
watch_gaps, watch_bad = gap_table(watch)
print(watch_gaps[cols].to_string(index=False))
```

**Q：4. 这个功能需要付费吗？**

**A：** 单标的与全市场访问范围以当前QuantDash账号实际权限和官方说明为准。先验证少量标的能否返回所需字段，再确认扫描范围；本文不承诺固定免费额度、套餐门槛或调用速度。

##### 8. 小结

可靠的跳空表从交易日与参考价核对开始，其次是开盘和前收的有效性清洗，最后才是3%之类的阈值筛选。保留异常记录、区别开盘偏离与完整价格缺口、把当前价格位置与盘中轨迹分开，结果才具有可解释性。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第64行｜如何用 Python 计算 MFI 资金流量指标？（带成交量的 RSI）

标题：Python计算MFI资金流量指标：14日窗口、零分母与成交量口径

摘要：完整计算14日MFI正负流量、首行预热、平盘与零分母边界，提供状态函数和构造样本，保留两股历史例子及四项FAQ。

正文：

**一句话回答：**MFI先用典型价`(high + low + close) / 3`乘成交量，再按典型价相对前一天的方向分为正、负流量。14个有效方向观察的正负流量汇总后，计算`100 × 正流量 / (正流量 + 负流量)`；只有正流量时为100，只有负流量时为0，两者都为0则保留不可定义，而不是强行填成中性。

##### 1. 为什么说它像“带成交量的RSI”

RSI主要根据价格变化构造强弱比，MFI则让成交量参与典型价涨跌的权重。它可以作为量价动能观察，但“资金流量”是指标名称，`典型价×成交量`并不等于真实净买入资金，也不能识别主力账户或订单的买卖归属。

当典型价上涨时，这一天的全部名义流量被记入正侧；下跌时记入负侧；与前一天相同则两侧都不计入。它比较的是典型价方向，不是直接用今日收盘减昨日收盘，也不是按涨跌金额加权，因此与RSI出现差异很正常，不能仅凭背离就断言“上涨没有量”。

经典窗口是14日，也可研究9日或21日。短窗口通常变化更快，长窗口较平滑；这只是参数响应特性，不保证预测效果。80和20是常见观察阈值，不是自动买卖条件。

##### 2. 准备环境并获取带成交量的日线

```bash
python -m pip install quantdash pandas numpy
# 通过环境安全提供 QUANTDASH_API_KEY，不在输出中打印。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
df = qd.klines.get("600519.SH", period="1d", count=120,
                   adjust="forward", to_dataframe=True)
```

下面使用前复权HLC以减少公司行动导致的机械价格断点，但不能把“前复权价×成交量”直接称为真实成交金额。复权价格和成交量的调整定义需要核实，不同市场或数据版本可能不同；MFI本身也不要求`amount`字段。港股、美股是否有成交额，应检查实际返回，不能一概宣称恒为0。

| 字段或参数 | 含义 | 本文约定 |
| --- | --- | --- |
| high、low、close | 同一口径最高、最低、收盘价 | 正且有限，收盘位于高低区间 |
| volume | 成交量 | 非负且有限，明确单位与调整方式 |
| trade_date | 观察日期 | 排序、去歧义，重复日期报错 |
| tp | 典型价 | `(high+low+close)/3` |
| raw_flow | 方向分类前的名义流量 | `tp*volume`，并非真实净流入 |
| n | 有效方向窗口 | 默认14，可对照9/21 |
| MFI | 正流量占正负合计的百分比 | 可定义时范围0至100 |

##### 3. 完整实现：预热、平盘和边界都显式处理

```python
def prepare_hlcv(data):
    fields = ["trade_date", "high", "low", "close", "volume"]
    missing = [c for c in fields if c not in data]
    if missing:
        raise ValueError(f"缺字段: {missing}")
    out = data[fields].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").reset_index(drop=True)
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for c in fields[1:]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    if not np.isfinite(out[fields[1:]].to_numpy()).all():
        raise ValueError("价格/成交量包含缺失或非有限值")
    if ((out[["high", "low", "close"]] <= 0).any().any()
            or (out["volume"] < 0).any()
            or (out["high"] < out["low"]).any()
            or (out["close"] < out["low"]).any()
            or (out["close"] > out["high"]).any()):
        raise ValueError("HLC范围或成交量不合法")
    return out


def mfi(data, n=14):
    if not isinstance(n, int) or n < 1:
        raise ValueError("n须为正整数")
    clean = prepare_hlcv(data)
    tp = (clean["high"] + clean["low"] + clean["close"]) / 3.0
    flow = tp * clean["volume"]
    if not np.isfinite(flow).all():
        raise ValueError("名义流量计算溢出")
    direction = tp.diff()
    positive = flow.where(direction > 0, 0.0).where(direction.notna())
    negative = flow.where(direction < 0, 0.0).where(direction.notna())
    pos_sum = positive.rolling(n, min_periods=n).sum()
    neg_sum = negative.rolling(n, min_periods=n).sum()
    total = pos_sum + neg_sum
    # 代数上等价于100-100/(1+正/负)，但无需先对负流量做除法。
    clean["mfi"] = 100 * pos_sum / total.where(total > 0)
    clean["positive_flow_sum"] = pos_sum
    clean["negative_flow_sum"] = neg_sum
    return clean

result = mfi(df, 14)
print(result[["trade_date", "close", "mfi"]].tail(3).to_string(index=False))
```

第一行没有前一天典型价，方向未知，不能把它当作已知的“零流量日”参与完整窗口。默认14日需要至少15根有效日线才出现第一个完整方向窗口；120根是示例取数长度，不是任何标的都能返回120个有效交易观察的保证。缺日与停牌还可能让“14条观察”不同于预期的14个市场交易日。

平盘日的方向已知且为零，所以正负流量都记0；第一天的方向未知，所以保持NaN。这两种情况不能混为一谈。对于缺失数据，代码选择报错，避免把缺行情误当作平盘或零成交；是否补全交易日要由研究者另行定义。

| 完整窗口的正流量 | 负流量 | 输出 |
| --- | --- | --- |
| 大于0 | 大于0 | 正常计算0至100之间的占比 |
| 大于0 | 等于0 | 100 |
| 等于0 | 大于0 | 0 |
| 等于0 | 等于0 | NaN，不可定义 |
| 观察不足 | 观察不足 | NaN，尚未预热 |

将负流量0直接替换成NaN再算正负比，会把“只有正流量”的窗口也错误抹成NaN。用正侧除以两侧总和能保留这个合法边界，但不应把双方都为0的停滞窗口填50，除非明确采用另一种指标约定。

##### 4. 输出状态时保留不可判断分支

```python
def mfi_state(symbol, count=120, n=14):
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    values = mfi(raw, n)
    if values.empty:
        return {"symbol": symbol, "mfi": None, "zone": "无数据"}
    last = values.iloc[-1]
    value = last["mfi"]
    if pd.isna(value):
        zone = "不可判断：预热不足或正负流量均为0"
        number = None
    else:
        zone = "超买观察区(>80)" if value > 80 else (
            "超卖观察区(<20)" if value < 20 else "中性区")
        number = round(float(value), 1)
    return {"symbol": symbol, "trade_date": str(last["trade_date"].date()),
            "mfi": number, "zone": zone}

for symbol in ["600519.SH", "000001.SZ"]:
    print(mfi_state(symbol))
```

边界80、20按此定义归中性区，若改为包含边界，需要在说明和代码中同时调整。盘中日线可能尚未结束，MFI会跟着价格、成交量变化；研究收盘信号时应先核实最后一根是否已完成，不能只看本地时间。

历史演示曾记录600519.SH约38.0、000001.SZ约57.7，都在中性区。这两个数字仅保留为历史阅读例子，没有对应本轮重新查询的日期和数据，不是当前MFI，也不作为此版本代码的验收输出。本文未运行联网计算。

##### 5. 本地边界检查示例与使用限制

下面是读者可自行执行的构造样本：单调上涨且成交量非零，完整窗口应为100；单调下跌为0；典型价完全不变且两侧没有流量则不可定义。它们检查公式约定，不验证真实行情、预测力或客户端安装情况。

```python
def synthetic(prices):
    p = np.asarray(prices, dtype=float)
    return pd.DataFrame({"trade_date": pd.date_range("2020-01-01", periods=len(p)),
                         "high": p + 0.1, "low": p - 0.1,
                         "close": p, "volume": np.ones(len(p)) * 100})

assert mfi(synthetic(np.arange(10, 30)), 14)["mfi"].iloc[-1] == 100
assert mfi(synthetic(np.arange(30, 10, -1)), 14)["mfi"].iloc[-1] == 0
assert pd.isna(mfi(synthetic(np.ones(20) * 10), 14)["mfi"].iloc[-1])
```

成交量权重大的一天会更明显影响窗口汇总，但不能简单说“放量时所有情况下都反应更剧烈”。如果近期流量极少，少量新成交也可能大幅改变正负占比，应结合成交量、可用成交额、交易活跃度和价格趋势观察。成交量单位若整段统一乘常数，比例会抵消；价格复权因子随时间变化则可能改变方向及流量权重。

强趋势里MFI可以持续在80以上，低于20也不保证马上反弹。指标没有资金账户归因，更不包含费用、滑点、可成交性和交易规则，不应被单独当成策略回测或买卖指令。

##### 6. 常见问题（FAQ）

**Q：1. MFI与RSI应该选哪一个？**

**A：** 关注纯价格动能可以先看RSI；需要成交量参与权重时可同时观察MFI。两者的价格输入和计算形式不同，差异本身不构成交易结论，应回到具体量价路径解释。

**Q：2. MFI常用多长窗口？**

**A：** 14日是常见选择，9日或21日可以做灵敏度对照。要有足够有效方向观察并明确平盘约定，不宜在少量样本中挑出一个表现最好的参数就当成稳定规律。

**Q：3. 为什么与行情软件相差一点？**

**A：** 检查HLC与成交量口径、复权方式、窗口边界、第一行方向处理、平盘归类，以及正负都为0时的约定。统一这些条件后再逐行比较；仅说双方用了前复权还不足以保证一致。

**Q：4. 运行需要付费吗？**

**A：** QuantDash当前账号能读取哪些标的、历史长度和调用范围，应按官方说明及实际响应确认。先小范围核对字段与权限，本文不保证固定免费额度或某个套餐可以完成任意批量任务。

##### 7. 小结

MFI的核心是典型价方向下的成交量加权比例。完整实现不仅要有14日公式，还要把第一条未知方向、平盘、单边流量和双方零流量分别处理。保留日期和不可定义状态，再结合价格与流动性解释，比只输出一个“超买/超卖”标签更可靠。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第85行｜如何用 Python 筛选今日跳空高开/低开的股票？

标题：高开3%以后还在涨吗？用Python把跳空、现价和缺口回补分开看

摘要：完整实现开盘相对前收的高开低开扫描、异常价格隔离、3%阈值和现价位置对照，说明交易日、除权口径与回补统计边界。

正文：

**一句话回答：**今日高开或低开可以用“开盘价÷前收参考价−1”筛出，再对照现价是否超过开盘。这个结果说明价格位置，并不证明资金方向、缺口一定回补或可以买到；最容易出错的地方其实是快照日期、价格口径和开盘前的无效报价。

##### 1. 为什么只看高开榜还不够

设某股票前收参考价10元、开盘10.4元，它高开4%。如果之后现价10.2元，仍比前收高2%，却比开盘低：它可以同时是“今天上涨”和“高开后回落到开盘以下”。把这两个参照点分开，才不会看到正涨幅就误称开盘后继续走强。

这只是便于理解的算术例子，不是真实个股的当天结果。另一个需要区分的概念是图表上的完整缺口：今天最低价仍高于昨天最高价，才符合一种常用的向上缺口定义；开盘高于前收并不意味着这两个价格区间没有重叠。

| 要回答的问题 | 所需数据 | 今天的快照能否独立回答 |
| --- | --- | --- |
| 开盘偏离前收多少 | open、prev_close | 确认交易日和口径后可以 |
| 此刻高于还是低于开盘 | last_price、open | 当前价有效时可以 |
| 盘中是否曾冲高再回落 | 分时轨迹或额外高低价 | 仅开盘与现价不足 |
| 未来多久回补缺口 | 后续历史与回补定义 | 不可以 |

##### 2. 用同一个快照建立可比价格表

```bash
python -m pip install quantdash pandas numpy
# 使用安全配置的 QUANTDASH_API_KEY，勿写入分享文件。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print([name for name in ["symbol", "open", "prev_close", "last_price"]
       if name in snapshot.columns])
```

拿到表还要先核实它对应哪一天、是否已经开盘、股票是否有有效交易。开盘前读到的可能是上一交易日行情，停牌记录也可能沿用旧值。下列程序不臆造时间戳字段，所以目标交易日和交易状态需要结合实际返回说明确认，不能用代码运行的电脑日期代替行情日期。

`prev_close`是报价体系给出的前收参考价，除权除息日可能有调整含义。自己拿未复权历史收盘，或把前复权日线价格和实时开盘相拼，反而可能改变分母口径。先理解这个字段，再决定是否需要历史校验；不能笼统说所有场景都不需要核对前收。

##### 3. 把异常数据单独列出来

```python
def opening_gaps(raw):
    needed = ["symbol", "open", "prev_close"]
    missing = [field for field in needed if field not in raw]
    if missing:
        raise ValueError(f"快照缺字段: {missing}")
    frame = raw.copy()
    if frame["symbol"].isna().any() or frame["symbol"].duplicated().any():
        raise ValueError("标的缺失或重复，不能直接合并成扫描结果")
    for field in ["open", "prev_close"]:
        frame[field] = pd.to_numeric(frame[field], errors="coerce")
    good = (np.isfinite(frame["open"]) & np.isfinite(frame["prev_close"])
            & frame["open"].gt(0) & frame["prev_close"].gt(0))
    invalid = frame.loc[~good, needed].copy()
    valid = frame.loc[good].copy()
    valid["opening_pct"] = (valid["open"] - valid["prev_close"]) / valid["prev_close"] * 100
    if "ext.name" not in valid:
        valid["ext.name"] = ""
    return valid, invalid

prices, invalid_prices = opening_gaps(snapshot)
print("有效价格:", len(prices), "无效价格:", len(invalid_prices))
print(invalid_prices.head(5).to_string(index=False))
```

如果只排除前收为0，却保留开盘0元，就会制造出大量“低开100%”。新股首日、停牌和复牌情况需要分别判断，不能把错误价格当成极端事件研究。名称只是展示信息，缺名称可以留空；缺标的或缺关键价格则不能继续假装数据齐全。

##### 4. 先做3%双向筛选，再观察高开股票

```python
threshold = 3.0
if not np.isfinite(threshold) or threshold <= 0:
    raise ValueError("threshold需要为正的百分数")
up = prices.loc[prices["opening_pct"] >= threshold].copy()
down = prices.loc[prices["opening_pct"] <= -threshold].copy()
up = up.sort_values("opening_pct", ascending=False)
down = down.sort_values("opening_pct")
view = ["symbol", "ext.name", "open", "prev_close", "opening_pct"]
print("高开数量:", len(up))
print(up[view].head(5).to_string(index=False))
print("低开数量:", len(down))
print(down[view].head(5).to_string(index=False))
```

这里的3.0是3%，不能填0.03。若要检查至少5%的开盘偏离，可以改阈值，但不同板块的涨跌幅制度与风险状态不同，绝对5%并不总是同等强度。条件使用大于等于与小于等于，恰好落在边界的记录也会计入，展示舍入不应影响筛选。

下面将高开股票分成现价高于、低于、等于开盘三类，缺现价则保留“不可判断”。

```python
if "last_price" not in up:
    print("无当前价字段，不能判断开盘后的价格位置")
else:
    up["last_price"] = pd.to_numeric(up["last_price"], errors="coerce")
    valid_last = np.isfinite(up["last_price"]) & up["last_price"].gt(0)
    up["position"] = "不可判断"
    up.loc[valid_last & up["last_price"].gt(up["open"]), "position"] = "高于开盘"
    up.loc[valid_last & up["last_price"].lt(up["open"]), "position"] = "低于开盘"
    up.loc[valid_last & up["last_price"].eq(up["open"]), "position"] = "等于开盘"
    up["current_pct"] = np.nan
    up.loc[valid_last, "current_pct"] = (
        up.loc[valid_last, "last_price"] / up.loc[valid_last, "prev_close"] - 1) * 100
    print(up["position"].value_counts().to_string())
    print(up[view + ["last_price", "current_pct", "position"]].head(5).to_string(index=False))
```

当分母都用相同的正前收时，`current_pct > opening_pct`等价于现价高于开盘。如果实际响应提供小数形式的`ext.change_pct`，可乘100转换后比较；先确认单位与参考价一致，避免把0.04和4直接比较。直接用现价和开盘比较能减少这一步单位混淆。

```python
if "ext.change_pct" in prices:
    percent_from_snapshot = pd.to_numeric(prices["ext.change_pct"], errors="coerce") * 100
    print(percent_from_snapshot.head(3))
```

##### 5. 这张表适合盯盘，不适合替代证据

高开可能伴随隔夜利好或情绪变化，也可能来自除权口径、流动性和其他机制。仅凭当前价格位置无法断言“资金继续抢”或识别真实净流入。盘后最新价通常对应收盘附近的观察，而盘中结果会继续变化，保存观察时点和原始快照很有必要。

一字涨停尤其需要谨慎：即使榜单排名第一，也可能没有可获得的卖盘。盘口和量能分析不能保证成交。缺口是否回补同样需要定义统计样本、回补基准和观察期限，不能把没有限定的“常回补”当成交易胜率。

全市场接口的权限、覆盖范围与额度取决于实际账号。如果返回部分市场，就只能报告已返回范围内的结果。本教程没有运行当天行情扫描，没有给出今日真实命中数，也没有任何下单步骤。

##### 6. 常见问题（FAQ）

**Q：1. 开盘跳空的百分比如何计算？**

**A：** 用开盘减前收参考价，再除以前收参考价、乘100。价格必须有效且参照口径一致；没有可比前收的标的不应计算出一个看似精确的结果。

**Q：2. 为什么还需要另外做历史缺口分析？**

**A：** 实时扫描关注“此时有哪些开盘偏离”。历史分析关注“形成后发生了什么”，涉及回补定义、等待天数、尚未回补的样本以及退市和缺失数据，是另一组统计问题。

**Q：3. 只关注某板块或自选股怎么办？**

**A：** 先准备明确的标的清单，通过`symbols`查询这个清单，不再同时使用全市场参数。例如：

```python
selected = qd.quotes.get(symbols=["600519.SH", "000001.SZ"], to_dataframe=True)
selected_prices, selected_invalid = opening_gaps(selected)
print(selected_prices[view].to_string(index=False))
```

**Q：4. 是否必须购买套餐才能使用？**

**A：** 应查看当前QuantDash账号的接口授权、标的范围与额度。少量测试是否可用、全市场是否允许，都以实际服务说明和响应为准，不能靠教程中的历史套餐名称判断。

##### 7. 小结

先问快照是不是目标交易日，再问开盘和前收是否可比，最后才用阈值找高开、低开。多加一列现价相对开盘的位置，就能避免把“仍然上涨”误当成“开盘后继续涨”；至于真实缺口、回补概率和交易可行性，需要另外的证据。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-10_1300_D_csdn -->
#### CSDN

来源：Sheet2 第82行｜如何用 Python 把 K 线重采样成任意周期？

标题：pandas重采样K线：OHLCV聚合、3个交易日分组与午休边界

摘要：完整展示250根日线的OHLCV重采样、固定锚点3D/周五月末/半年、3条观察分组、分时段5m到30m及同箱校验。

正文：

**一句话回答：** 自定义K线要分别聚合开、高、低、收和量额：首值、最大、最小、末值、求和。`3D`表示3个自然日时间箱，按3行分组只保证3条观察；分钟合成还必须说明时间戳含义、午休分段、标签边界和完整性，不能只换一个频率字符串就保证得到正确交易周期。

##### 1. 先确定目标周期表达什么

数据接口提供的周期与本地分箱不是同一个概念。给定资料中的原生周期为`1m/5m/15m/30m/60m/1d/1w/1M`；其中`1m`和`1M`大小写不能混用。若需要3日、2小时或半年统计，可以本地聚合，但必须确定是自然时间、交易记录数，还是按交易时段定义的周期。

对所有列统一`mean()`会丢失开收与区间极值，量和额也不再是期间累计值。价格数据的复权口径、原始K线是否完整以及最新目标箱是否已经结束，同样会影响结果。

##### 2. 取250根日线，整理为明确的日期索引

下面使用支持`ME`月末别名的pandas版本。SDK安装不固定历史版本，密钥只以环境占位符展示。

```bash
pip install quantdash 'pandas>=2.2' numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
AGG = {'open': 'first', 'high': 'max', 'low': 'min',
       'close': 'last', 'volume': 'sum', 'amount': 'sum'}

def numeric_ohlcv(frame):
    if frame is None or frame.empty:
        raise ValueError('原始K线为空')
    frame = frame.copy()
    if not set(AGG).issubset(frame.columns):
        raise ValueError('缺少OHLC、量或额字段，不能补造0')
    for name in AGG:
        frame[name] = pd.to_numeric(frame[name], errors='raise').astype(float)
    if not np.isfinite(frame[list(AGG)].to_numpy()).all():
        raise ValueError('存在缺失或非有限数值')
    if frame[['open', 'high', 'low', 'close']].le(0).any().any():
        raise ValueError('价格须为正数')
    if frame[['volume', 'amount']].lt(0).any().any():
        raise ValueError('量额不能为负')
    if ((frame['high'] < frame[['open', 'close', 'low']].max(axis=1))
            | (frame['low'] > frame[['open', 'close', 'high']].min(axis=1))).any():
        raise ValueError('OHLC关系异常')
    return frame

raw = qd.klines.get('600519.SH', period='1d', count=250,
                    adjust='forward', to_dataframe=True)
raw = numeric_ohlcv(raw)
raw['dt'] = pd.to_datetime(raw['trade_date'], errors='raise')
k = raw.sort_values('dt').set_index('dt')
if k.index.has_duplicates:
    raise ValueError('重复日期不能直接重采样')
```

日线日期是交易日标签，这里不把它误当成真实午夜成交。示例保持前复权价格以减少跨公司行动的机械尺度变化，但复权价并非实际成交价；如果研究实际未复权K线，也应明确输出定义。量额的调整和单位需另外确认，不能声称前复权会自动让所有字段成为同一种可加总口径。

##### 3. 逐列聚合，显式指定时间箱

| 字段 | 聚合 | 代表的内容 |
| --- | --- | --- |
| open | first | 箱内第一条K线的开盘 |
| high | max | 箱内出现过的最高价 |
| low | min | 箱内出现过的最低价 |
| close | last | 箱内最后一条K线的收盘 |
| volume、amount | sum | 同单位、同口径下的期间累计量额 |

```python
anchor = pd.Timestamp('2000-01-01')
three_day_bins = k.resample('3D', origin=anchor, label='left', closed='left')
k3d = three_day_bins.agg(AGG).dropna(subset=['open', 'high', 'low', 'close'])
kw = k.resample('W-FRI', label='right', closed='right').agg(AGG)
kw = kw.dropna(subset=['open', 'high', 'low', 'close'])
km = k.resample('ME', label='right', closed='right').agg(AGG)
km = km.dropna(subset=['open', 'high', 'low', 'close'])
print(k3d.tail(3)[['open', 'high', 'low', 'close', 'volume']].to_string())
```

固定锚点有助于让不同取数起点下的3日箱保持相同边界。空箱可能出现量额之和0，但OHLC为空，以上按价格列剔除空箱，不把它当成零价格K线。`W-FRI`将周箱标在周五，默认`W`通常标到周日；标签是时间箱约定，不证明本周最后一次真实交易发生在周五，节假日可能使最后一条来源更早。

半年线也应定义清楚。若需求是自然年上半年与下半年，直接按年和半年编号聚合更透明，不依赖从哪一个月开始滚动：

```python
half_key = pd.MultiIndex.from_arrays(
    [k.index.year, (k.index.month - 1) // 6 + 1], names=['year', 'half'],
)
half_year = k.groupby(half_key).agg(AGG)
print(half_year.tail())
```

只有250根数据可能覆盖一个不完整的半年或跨两个自然年，不应把每个输出组都叫成已完成半年线。

##### 4. 每3条记录与每3个交易日仍需区分

```python
group_number = np.arange(len(k)) // 3
three_observations = k.groupby(group_number).agg(AGG)
three_observations['source_count'] = k.groupby(group_number).size()
three_observations['last_source_date'] = k.index.to_series().groupby(group_number).last()
three_observations['full_three_observations'] = three_observations['source_count'].eq(3)
print(three_observations.tail())
```

它严格每3条原始记录一组，忽略周末对自然时间箱的影响；只有在日线记录覆盖所需交易日、没有停牌或缺数等歧义时，才可按约定解释为3个交易日。分组从当前数据第一行开始，改变取数起点可能改变分组，长期任务应保存固定起点或累计分组状态。最后不足3条的组明确标为不完整，不默默视为完整K线。

##### 5. 5分钟合成30分钟，先统一真实时间与交易时段

分钟数据优先用明确的毫秒时间戳，先按UTC解释再转上海时区，避免只解析`trade_time`里的时分而丢掉交易日期。下面假定已核对数据采用区间结束时间标记，且只处理普通A股上午和下午连续交易时段；不同标记方式、集合竞价或特殊时段需另定规则。

```python
minute = qd.klines.get('600519.SH', period='5m', count=240,
                       adjust='forward', to_dataframe=True)
minute = numeric_ohlcv(minute)
timestamp = pd.to_numeric(minute['timestamp'], errors='raise')
if timestamp.isna().any() or timestamp.mod(1).ne(0).any():
    raise ValueError('timestamp应为完整毫秒整数')
minute['dt'] = pd.to_datetime(timestamp.astype('int64'), unit='ms', utc=True).dt.tz_convert('Asia/Shanghai')
minute = minute.sort_values('dt').set_index('dt')
if minute.index.has_duplicates:
    raise ValueError('分钟时间戳重复')
parts = []
for date, group in minute.groupby(minute.index.normalize()):
    for start_hour, start_minute, end_hour, end_minute in [(9, 30, 11, 30), (13, 0, 15, 0)]:
        start = date + pd.Timedelta(hours=start_hour, minutes=start_minute)
        end = date + pd.Timedelta(hours=end_hour, minutes=end_minute)
        session = group.loc[(group.index > start) & (group.index <= end)]
        if session.empty:
            continue
        offsets = (session.index - start).total_seconds() / 60
        if np.any(np.mod(offsets, 5) != 0):
            raise ValueError('5分钟结束标签未按假设对齐')
        bins = session.resample('30min', origin=start, closed='right', label='right')
        combined = bins.agg(AGG).dropna(subset=['open', 'high', 'low', 'close'])
        combined['source_count'] = bins.size().reindex(combined.index)
        combined['complete_under_assumption'] = combined['source_count'].eq(6)
        parts.append(combined)
k30 = pd.concat(parts).sort_index() if parts else pd.DataFrame()
print(k30.tail())
```

这样不会把午休两侧的记录塞进同一个连续时间箱。若改合成2小时，仍应按已定义的交易时段分别处理，而不是默认跨午休凑120分钟。6条5分钟记录的数量检查在无重复且标签满足网格时有助于判断30分钟箱完整性；它不替代对原始分钟K线自身是否收完的确认。若时间戳表示开始时间，左右闭合和筛选边界应一起修改，不能只把标签平移后继续沿用这些断言。

##### 6. 校验必须使用同一个时间箱的原始成员

```python
for label, members in three_day_bins:
    if members.empty:
        continue
    row = k3d.loc[label]
    assert np.isclose(row['open'], members['open'].iloc[0])
    assert np.isclose(row['close'], members['close'].iloc[-1])
    assert np.isclose(row['high'], members['high'].max())
    assert np.isclose(row['low'], members['low'].min())
    assert np.isclose(row['volume'], members['volume'].sum())
    assert np.isclose(row['amount'], members['amount'].sum())
print('所检查时间箱满足指定聚合规则')
```

不能拿最后3条日线去校验最后一个`3D`自然时间箱，因为周末、节假日及锚点会让成员数和边界不同。这里用同一个resampler给出的成员集合逐箱检查。代码只是提供检查方法，本文没有实际执行这些断言或取数。

##### 7. 最新一根什么时候算完成

自然时间箱的右端尚未到达、预期来源条数不足或原始K线未收盘，都会造成不完整输出；最后一根也可能已经完成，不能不加判断一律删除。周线遇节假日、月线跨停牌时还需要交易日历和证券交易状态。应保存最后来源日期、源条数及明确的完整性判定，不用“drop掉最后一行”替代定义。

##### 8. FAQ

**Q：1. 为什么不能对OHLC统一求平均？**

**A：** 开盘和收盘是区间两端的价格，高低是区间极值，量额是累计值。平均会改变这些定义；均价是另一种统计，不应仍叫成同一根OHLCV K线。

**Q：2. 每3个交易日应该用什么方法？**

**A：** 若原始记录确实覆盖约定的交易日，可按行号每3条分组，并标记不足3条的末组。存在停牌或缺数时，它只能保证3条观察，还需要交易日历定义。分组起点也应固定，不能随每次下载长度变化。

**Q：3. W-FRI是否表示每周五一定有收盘交易？**

**A：** 不表示，它规定周箱的结束标签。正常A股周五通常是最后交易日，但节假日会改变实际末条来源日期。应把时间箱标签与最后一根来源的时间分别保留。

**Q：4. 本地重采样是否需要付费？**

**A：** pandas聚合是本地计算，行情访问仍需要API Key，并受当前账户的历史、周期、批量和额度权限约束。本文没有验证当前套餐，也没有承诺取数规模。

##### 9. 小结

可靠的自定义K线，必须同时固定聚合函数、时间箱锚点、时间戳含义和交易时段。区分自然日、观察行数与完整交易日，再用同箱原始成员校验，才能避免得到看似规则、实际口径不一致的K线。

##### 10. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第61行｜A 股代码后缀 .SH/.SZ/.BJ 怎么区分？Python 怎么统一处理沪深京港美股代码？

标题：统一沪深京港美证券代码：格式转换与标的身份验证分开做

摘要：完整实现沪深京港美元数据核对、六标的列表查询和显式市场转换，保留代码前导0、品种及池数量历史示例，拒绝裸代码猜市场。

正文：

**一句话回答：** 可以把`600519.SH`、`000001.SZ`、`920819.BJ`、`00700.HK`和`AAPL.US`作为统一符号形式，再用证券元数据验证代码、市场和品种。文本转换只整理已知后缀或明确来源，不能靠六位数字前缀保证标的存在，也不能把没有交易所信息的`000001`直接判成唯一证券。

##### 1. 字符串看起来一样，不代表标的身份一样

不同数据源可能用`sh600519`、`600519.SS`、`600519.XSHG`或`600519.SH`表达相近目标。转换时应保留来源中已经明确给出的交易所，而不是先把所有非数字内容删掉，再重新猜市场。单独的六位代码还可能在股票、指数或其他品种中产生歧义。

在给定SDK约定中，后缀可用SH、SZ、BJ、HK、US表示市场。这里US是统一的美国市场标识，并不等于实际挂牌交易所只有一个；NYSE、Nasdaq等概念不能被这个后缀替代。`region`也是数据源的市场归属字段，不应自动解释为发行人注册地或法律国籍。

##### 2. 先看元数据字段，再验证单只证券

下面代码采用带`symbols`参数并可返回DataFrame的调用形式，与批量场景共用一种结构；实际安装版本若有其他返回方式，应依对应文档处理，不能把dict、list和表格混用。

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()

def instrument_table(symbols):
    result = qd.instruments.get(symbols=symbols, to_dataframe=True)
    if not isinstance(result, pd.DataFrame):
        raise TypeError('本例需要DataFrame返回形式')
    columns = ['symbol', 'code', 'exchange', 'region', 'type', 'name']
    if not set(columns).issubset(result.columns):
        raise ValueError('证券元数据字段不齐全')
    if result['symbol'].duplicated().any():
        raise ValueError('返回symbol不唯一，需核对数据契约')
    return result[columns].copy()

single = instrument_table(['600519.SH'])
if len(single) != 1 or single.iloc[0]['symbol'] != '600519.SH':
    raise ValueError('没有找到唯一的目标记录')
print(single.to_string(index=False))
```

| 字段 | 本文用途 | 示例或边界 |
| --- | --- | --- |
| `symbol` | 数据源标准标识 | `600519.SH`，唯一性限于该数据集约定 |
| `code` | 不带市场后缀的部分 | 必须保留为字符串，不能丢前导0 |
| `exchange` | 数据源市场代码 | SH/SZ/BJ/HK/US，不全等同物理交易所 |
| `region` | 数据源市场归类 | CN/HK/US，非自动等于注册地 |
| `type` | 品种分类 | 如stock、etf，不能只靠前缀猜 |
| `name` | 当前返回简称 | 名称变化与历史映射需另外保存 |

元数据存在也不保证任何日期、任何接口都有行情。历史、退市或更名证券可能缺失，当前记录也不能直接代表历史时点的挂牌状态。

##### 3. 批量检查六个沪深京港美示例

```python
codes = ['600519.SH', '000001.SZ', '920819.BJ',
         '510300.SH', '00700.HK', 'AAPL.US']
metadata = instrument_table(codes)
by_symbol = metadata.set_index('symbol')
missing = [code for code in codes if code not in by_symbol.index]
for code in codes:
    if code not in by_symbol.index:
        continue
    row = by_symbol.loc[code]
    print(code, row['exchange'], row['region'], row['type'], row['name'])
print('未返回:', missing)
```

这一步实现一次请求多个标的的识别，输出按请求清单组织，不假设服务端返回顺序一定一致。某些接口形式会另提供批量方法，但不能因为名称相似就假设本机必然存在`instruments.batch`；本例始终使用同一个已明确的带列表参数调用约定。

示例中的`600519.SH`、`000001.SZ`是股票形式，`510300.SH`用于展示ETF与股票共享市场后缀但品种不同，`00700.HK`保留五位前导0，`AAPL.US`展示美国市场。代码出现并不意味着本轮已查询、验证其当前元数据或可用权限，实际以运行返回记录为准。

##### 4. 规范格式时只使用明确的市场信息

以下转换器支持显式前缀/后缀的已知别名，也允许由外部已核实映射补全裸代码。它不再把所有60、68、00、30等前缀当成完整证券分类器。

```python
import re

ALIASES = {'SH': 'SH', 'SS': 'SH', 'XSHG': 'SH',
           'SZ': 'SZ', 'XSHE': 'SZ', 'BJ': 'BJ', 'HK': 'HK', 'US': 'US'}

def split_symbol(symbol):
    value = str(symbol).strip().upper()
    if '.' not in value:
        raise ValueError('需要显式市场后缀')
    code, suffix = value.rsplit('.', 1)
    exchange = ALIASES.get(suffix)
    if exchange is None:
        raise ValueError('不支持的市场别名')
    if exchange in {'SH', 'SZ', 'BJ'} and not re.fullmatch(r'\d{6}', code):
        raise ValueError('此例的内地证券代码应为六位字符串')
    if exchange == 'HK' and not re.fullmatch(r'\d{5}', code):
        raise ValueError('此例的港股代码应为五位字符串')
    if exchange == 'US' and not re.fullmatch(r'[A-Z][A-Z0-9.-]*', code):
        raise ValueError('美股代码格式不符合此例约定')
    return code, exchange

def to_symbol(value, exchange=None, known_mapping=None):
    value = str(value).strip().upper()
    explicit = re.fullmatch(r'(SH|SZ|BJ)(\d{6})', value)
    if explicit:
        value = explicit.group(2) + '.' + explicit.group(1)
    if '.' not in value:
        if exchange is not None:
            suffix = ALIASES.get(str(exchange).upper())
            if suffix is None:
                raise ValueError('未知市场')
            value = value + '.' + suffix
        elif known_mapping is not None and value in known_mapping:
            value = known_mapping[value]
        else:
            raise ValueError('裸代码有歧义，请提供市场或已核实映射')
    code, market = split_symbol(value)
    if exchange is not None and ALIASES.get(str(exchange).upper()) != market:
        raise ValueError('显式市场信息互相冲突')
    return code + '.' + market

print(to_symbol('sh600519'))
print(to_symbol('600519.SS'))
print(to_symbol('600519.XSHG'))
print(to_symbol('000001', exchange='SZ'))
print(split_symbol('000001.SZ'))
```

`rsplit('.', 1)`只拆最后一个点，避免将含点的代码部分提前截断；它仅保留结构，不保证任意美股类别股的写法均被当前供应商接受。港股少于五位时是否补0，也应根据输入来源明确决定，不能在不知道市场时把任何数字都补成港股。

如果本地表已把`000001`读成整数1，信息已经丢失，应在读取CSV/Excel时就指定代码字符串类型；不能对所有市场一律`zfill(6)`。上述函数的成功输出只是格式检查通过，仍要用元数据核对存在性和品种。

##### 5. 转换后检查返回身份，而非只检查有没有数据

```python
candidate = to_symbol('000001', exchange='SZ')
verified = instrument_table([candidate])
if len(verified) != 1:
    raise ValueError('没有唯一元数据')
record = verified.iloc[0]
code, market = split_symbol(candidate)
if str(record['symbol']).upper() != candidate or str(record['exchange']).upper() != market:
    raise ValueError('标准代码或市场不一致')
if str(record['code']) != code:
    raise ValueError('代码部分不一致，检查前导0或返回契约')
print('格式和当前返回身份相符:', candidate, record['type'])
```

常见前缀有助于理解，但不应变成无条件补全依据：

| 市场后缀 | 常见示例段 | 使用限制 |
| --- | --- | --- |
| `.SH` | 600/601/603/605、688、部分5开头ETF | 不是所有品种完整枚举 |
| `.SZ` | 000/001/002、300/301、部分1开头基金 | 1开头不自动都属于同一品种 |
| `.BJ` | 历史43/83/87及92等 | 代码改革、迁移与历史映射要核对 |
| `.HK` | 如00700 | 保留五位形式，验证数据源约定 |
| `.US` | 如AAPL | 代表市场，不标明NYSE或Nasdaq |

异常处理也应保留缺项：若某些标的解析失败，记录证券与异常类型，不要换一个猜测后缀重试直到“有结果”。`000001`在股票、指数等语境下的歧义，更需要明确品种，而不是只验证某个请求恰好返回了一个对象。

##### 6. 用全A股票池作归类统计

```python
quotes = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
if quotes is None or quotes.empty or 'symbol' not in quotes:
    raise ValueError('没有可用全A清单')
standard = quotes['symbol'].dropna().drop_duplicates().astype(str)
markets = standard.map(lambda value: split_symbol(value)[1])
print(markets.value_counts())
```

这是按数据源返回股票池的标准后缀统计当前清单，不自动等于交易所上市总数。池定义、更新时间、权限、停牌/退市收录和去重规则都会影响数量。某一组历史输出曾列出SZ **2901**、SH **2320**、BJ **344**，本文仅保留为历史示例，没有重新统计，也不称北交所当前一定有344只。

若要按实际挂牌场所或资产类型分组，应读取相应元数据，而不是将US后缀当成一个物理交易所。历史回测还需要时点证券主表；仅凭当前代码转换不能恢复更名前、换市场前或退市后的身份。

##### 7. FAQ

**Q：1. 600开头能直接认定为沪市吗？**

**A：** 600等是常见沪市股票段，但规则转换应使用已明确的市场信息，并核对元数据和品种。一个前缀列表不等于完整、跨历史有效的证券主表。

**Q：2. 北交所后缀是什么，数量是多少？**

**A：** 本文标准形式使用`.BJ`，如`920819.BJ`。344仅是历史示例的池内计数，不能作为当前上市数量；当前统计应说明股票池定义和实际返回时间。

**Q：3. SS、XSHG、sh前缀形式如何转换？**

**A：** 保留来源明确给出的市场，用受控别名映射成SH等后缀，再核对证券元数据。不要先提取任意六位数字就丢掉市场信息，也不要把这些写法全部归为某一个第三方工具的统一格式。

**Q：4. 元数据和全池访问需要付费吗？**

**A：** 需要有效API Key，单标的、列表参数和股票池的访问范围及额度以当前账户和官方说明为准。本文没有实际调用、验证当前套餐或承诺历史退市证券都可解析。

##### 8. 小结

跨市场统一代码包含两层工作：将已知格式规范化，再用元数据确认标的身份。明确市场、保留前导0、记录缺项和品种，比扩大一个猜前缀列表更可靠。本文没有运行取数或当前证券数量统计。

##### 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-10_1500_D_csdn -->
#### CSDN

来源：Sheet2 第86行｜如何用 Python 计算滚动夏普比率？

标题：Python计算60日与120日滚动夏普：无风险利率、年化和多股票对比

摘要：从750根前复权日线完整实现60/120日滚动夏普、日无风险收益、静态对照及四股400根批量检查，解释年化与零波动边界。

正文：

**一句话回答：**先从口径一致的收盘价计算日简单收益，减去对应的日无风险收益，再在固定窗口内计算`均值÷样本标准差×√252`。滚动序列可以暴露近期风险调整收益与全样本不同的阶段；窗口不足或标准差为0时应保留NaN，而不是输出无穷大或拿过去最后一个有效值冒充当前值。

##### 1. 为什么一个全样本夏普不够

假设某策略全样本夏普为1.2，这个示意数字无法说明最近半年是否已经恶化。把观察窗向前滑动，就能看到相同长度样本下的局部表现：60日较敏感，120日约半年，250日约一年。窗口越长往往越平滑，但也更慢地反映变化；短窗口的极端值则可能主要来自估计噪声。

滚动夏普不是胜率，也没有把回撤持续时间、尾部亏损或可成交性直接纳入。用单只股票收益演示时，它描述的是这个价格序列的风险调整收益，不能自动代表一套包含持仓、现金、费用和杠杆的真实交易策略。

##### 2. 取得日线，先把收益口径固定下来

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY在安全环境中配置，文章代码不输出它。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=750,
                    adjust="forward", to_dataframe=True)


def daily_returns(data):
    if not {"trade_date", "close"}.issubset(data.columns):
        raise ValueError("缺少日期或收盘价")
    frame = data[["trade_date", "close"]].copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
    frame = frame.sort_values("trade_date").set_index("trade_date")
    if frame.index.hasnans or frame.index.has_duplicates:
        raise ValueError("日期缺失或重复")
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    if not np.isfinite(frame["close"]).all() or (frame["close"] <= 0).any():
        raise ValueError("收盘价必须为正且有限，不能填充后假装有效")
    return frame["close"].pct_change(fill_method=None).rename("return")

ret = daily_returns(raw)
```

前复权用于减少分红送转等公司行动造成的机械价格跳变，但具体复权算法和收益含义仍以数据定义为准，不能不经核对就称其为含税费的总回报。第一条价格没有前一个观察，收益自然是NaN。

代码检查了价格和日期，却没有从未提供的接口构造完整市场交易日历。停牌和缺日可能让相邻两条价格的间隔超过一天；此时`pct_change`得到的是跨间隔收益，不能不加判断地当成一个标准交易日收益来年化。应核对日历与持有期定义，不随意把缺失填成0。

##### 3. 正确处理无风险利率和零波动窗口

```python
TRADING_DAYS = 252


def excess_daily(returns, rf=0.0):
    r = pd.to_numeric(returns, errors="raise").astype(float)
    if np.isinf(r.to_numpy()).any():
        raise ValueError("收益含无穷大")
    if isinstance(rf, pd.Series):
        if not rf.index.equals(r.index):
            raise ValueError("无风险日收益必须与收益日期完全对齐")
        risk_free = pd.to_numeric(rf, errors="raise").astype(float)
        if not np.isfinite(risk_free).all():
            raise ValueError("无风险序列存在缺失或非有限值")
    else:
        risk_free = float(rf)
        if not np.isfinite(risk_free):
            raise ValueError("无风险日收益必须为有限值")
    return r - risk_free


def rolling_sharpe(returns, window=120, rf=0.0, annual_days=252):
    if not isinstance(window, int) or window < 2 or annual_days <= 0:
        raise ValueError("window至少2，annual_days为正")
    excess = excess_daily(returns, rf)
    mean = excess.rolling(window, min_periods=window).mean()
    std = excess.rolling(window, min_periods=window).std(ddof=1)
    return np.sqrt(annual_days) * mean / std.where(std > 0)


RF_DAILY = 0.0  # 教学简化，不表示真实无风险收益为0。
series = pd.DataFrame({
    "sharpe_60": rolling_sharpe(ret, 60, RF_DAILY),
    "sharpe_120": rolling_sharpe(ret, 120, RF_DAILY),
})
print(series.tail(5).to_string())
```

120个日收益至少需要121个有效价格；请求750根可以提供历史对照，但返回长度取决于实际可用数据，不能保证每个标的都满足。窗口里有未知收益时不会悄悄缩短窗口，标准差为0时也不会把夏普称为无限好。

| 参数与定义 | 本文选择 | 注意事项 |
| --- | --- | --- |
| 日收益 | 简单收益`P_t/P_(t-1)-1` | 不与对数收益混算 |
| window | 60、120，可另看250 | 对应有效日收益观察，不是自然日 |
| rf | 日无风险简单收益 | 不能直接填年利率0.02 |
| 标准差 | `ddof=1`样本标准差 | 与使用总体标准差的软件会有差别 |
| 年化因子 | 日频`√252` | 只是约定，需满足近似统计条件 |
| 0波动或不满窗 | NaN | 输出不可定义，不伪造排名 |

如果给定年有效无风险收益2%，可以先按一致的252期几何复利约定换算为日收益；这不是对所有利率产品的通用计息法，实际国债、货基或存款的日计息和可投资性要另行确认。

```python
annual_rf = 0.02  # 假设值，不是当前利率报价。
rf_from_annual = (1 + annual_rf) ** (1 / TRADING_DAYS) - 1
sharpe_120_with_rf = rolling_sharpe(ret, 120, rf_from_annual)
print(sharpe_120_with_rf.tail(3).to_string())
```

当无风险收益固定时，减常数不改变窗口标准差，但会改变分子，尤其在低波动或低收益阶段影响可能明显。不能笼统说对横向比较影响很小。若无风险收益逐日变化，本文对超额收益本身计算标准差，必须先按日期严格对齐。

##### 4. 把当前滚动值与静态值并列，而不是混为一谈

```python
def static_sharpe(returns, rf=0.0, annual_days=252):
    e = excess_daily(returns, rf).dropna()
    if len(e) < 2:
        return np.nan
    sd = e.std(ddof=1)
    return np.sqrt(annual_days) * e.mean() / sd if sd > 0 else np.nan

valid_120 = series["sharpe_120"].dropna()
current_120 = series["sharpe_120"].iloc[-1] if not series.empty else np.nan
print("最新日期:", ret.index[-1].date() if len(ret) else None)
print("当前滚动120:", current_120)
if not valid_120.empty:
    print("滚动区间最小/最大/均值:",
          valid_120.min(), valid_120.max(), valid_120.mean())
print("全部已取样本的静态夏普:", static_sharpe(ret, RF_DAILY))
```

静态值与当前120日的样本范围不同，差距可以提示阶段变化，却不能仅凭差距判定未来回报。全部滚动值的平均也不等于静态夏普，因为比例计算是非线性的，且相邻120日窗口共享119个日收益，不能把这些点当独立样本做显著性分析。

要判断“当前”必须读最后一行，不是`dropna().iloc[-1]`：如果最新窗口不可定义，后者会返回更早的有效值，制造当前仍有数值的错觉。上面只在计算历史区间摘要时去掉NaN。

##### 5. 批量比较四只股票，保留失败和观察日期

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ"]
data = qd.klines.batch(codes, period="1d", count=400,
                       adjust="forward", to_dataframe=True)


def compare_latest(batch, symbols, target_date):
    cutoff = pd.Timestamp(target_date)
    rows = []
    for symbol in symbols:
        try:
            k = batch.get(symbol)
            if k is None or k.empty:
                raise ValueError("没有返回日线")
            r = daily_returns(k)
            r = r.loc[r.index <= cutoff]
            if r.empty or r.index[-1].normalize() != cutoff.normalize():
                raise ValueError("目标收盘日没有观察，不能用陈旧值排名")
            value = rolling_sharpe(r, 120).iloc[-1]
            rows.append({"symbol": symbol, "date": str(r.index[-1].date()),
                         "sharpe_120": float(value) if pd.notna(value) else None,
                         "status": "可计算" if pd.notna(value) else "窗口不足或零波动"})
        except (ValueError, TypeError, KeyError) as exc:
            rows.append({"symbol": symbol, "date": None,
                         "sharpe_120": None, "status": str(exc)})
    return pd.DataFrame(rows)

# 仅示范如何显式指定已收盘日，不代表已经查询该日行情。
comparison = compare_latest(data, codes, "2026-12-09")
print(comparison.to_string(index=False))
```

即使每只都取400根，还要确认相同截止日、频率、价格和利率口径。这里不把个股各自最后可用日混排，也不把缺记录的股票静默删除。若目标日不在最近400根范围，应调整取数方案；本段没有执行联网请求或产生真实排名。

##### 6. 年化、风险和样本限制

年化的直观推导是：在日收益独立同分布、均值与方差稳定等近似条件下，T期超额收益均值按T放大，标准差按`√T`放大，所以比值乘`√T`。不是“均值和标准差都按平方根放大”。收益自相关、波动聚集和非等间隔观察会破坏这一简化。

日频常用252，周频常用52，月频常用12；换频率时收益序列、无风险收益和窗口长度都要同步改，不能只替换根号里的数。年化夏普还是估计量，短窗口的高值尤其不能等同长期可持续表现。

夏普惩罚上下两个方向的波动。若问题只关心下行，可以另外看滚动索提诺；若关注路径与最大回撤，可看回撤及卡玛比率，它们不能与夏普互相替代。真实策略还应计入成本、仓位限制和样本外表现，避免围绕过去某段高夏普反复调参。

##### 7. 常见问题（FAQ）

**Q：1. 滚动夏普与静态夏普会差很多吗？**

**A：** 可能明显不同，也可能接近，要由实际样本判断。静态看整体，滚动看固定窗口的局部；它们覆盖的区间不同，不能预设一定出现近期恶化。

**Q：2. 选60日还是120日窗口？**

**A：** 60日适合较快观察但噪声更多，120日或250日可提供较长期参照。建议并列看多个窗口及收益和回撤，不因为一条曲线高就认定策略有效。

**Q：3. 为什么公式里出现平方根252？**

**A：** 它来自均值随期数线性放大、标准差随期数平方根放大的近似年化关系。只有等频且依赖结构等假设大致成立时才适用，252本身也是交易年长度约定。

**Q：4. 批量计算需要什么套餐？**

**A：** 查询长度、标的数和批量权限以当前QuantDash账号及服务说明为准。先核对单标的数据与字段，再确认批量范围；本文不承诺免费额度或固定付费门槛。

##### 8. 小结

滚动夏普提供的是一个随窗口变化的风险调整收益估计。先统一收益、无风险利率和日期，再正确处理预热、零标准差和年化假设，最后把它同收益、回撤及其他风险指标结合，才适合用于观察阶段变化，而不是只保留一个漂亮数字。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-10_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第65行｜如何用 Python 回测肯特纳通道（Keltner Channel）突破策略？（EMA+ATR 通道）

标题：Python回测肯特纳通道突破：EMA、Wilder ATR与下一开盘成交

摘要：完整实现EMA20、均值种子Wilder ATR、2倍通道与下一开盘成交回测，含万13成本、基准、订单/净值和中轨或下轨退出对照。

正文：

**一句话回答：**肯特纳通道可定义为`EMA20 ± 2×ATR20`。收盘高于上轨时形成入场条件，持仓后收盘低于中轨时形成离场条件；为了避免用已经确定的收盘信号假定仍能按同一收盘成交，下面把交易放到下一根开盘，并显式计入单边成本、相同评价区间的买入持有基准与期末未平仓估值。

##### 1. 先把肯特纳与布林带分开

两者都是价格通道，但本文采用的肯特纳中轨是EMA、宽度来自ATR，常见布林带中轨则是SMA、宽度来自收盘价标准差。ATR显式包含前收与今日高低点之间的跳空，不等于它在所有行情里都比标准差更平滑或更抗噪声；参数数值也不能在两个指标之间直接照搬。

突破系统通常期待趋势延续，震荡区间可能频繁进出并被成本消耗。是否跑赢买入持有必须看具体区间和实现，不能预先把“突破必输”或“抓趋势必赚”写成结论。下面的目标是一个规则明确、可检查时间顺序的教学回测，不是已经验证可实盘执行的交易系统。

| 参数或规则 | 本文设置 | 解释 |
| --- | --- | --- |
| count | 500根日线 | 以实际返回为准 |
| n | 20 | EMA跨度及Wilder ATR周期 |
| mult | 2.0 | ATR通道倍数 |
| 入场观察 | 收盘价高于当日上轨 | 空仓时判断，非强制要求上一日不在上轨上方 |
| 出场观察 | 收盘价低于当日中轨 | 可独立改成下轨后重新评估 |
| 成交时刻 | 下一根有效日线开盘 | 不使用信号当日已知收盘成交 |
| fee | 0.0013 | 单边成交金额的简化成本比例，约万13 |
| burn_in | 至少100根观察 | 额外预热选择，不保证指标绝对收敛 |
| 期末 | 持仓按最后收盘估值 | 不强行平仓，不额外扣未发生的卖出费用 |

##### 2. 获取日线并验证OHLC

```bash
python -m pip install quantdash pandas numpy
# 通过安全环境变量 QUANTDASH_API_KEY 提供凭证。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()


def prepare_ohlc(raw):
    columns = ["trade_date", "open", "high", "low", "close"]
    if not set(columns).issubset(raw.columns):
        raise ValueError("缺少日期或OHLC")
    out = raw[columns].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").reset_index(drop=True)
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    prices = columns[1:]
    out[prices] = out[prices].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(out[prices].to_numpy()).all() or (out[prices] <= 0).any().any():
        raise ValueError("OHLC必须为正且有限")
    if ((out["low"] > out["high"]).any()
            or (out[["open", "close"]].min(axis=1) < out["low"]).any()
            or (out[["open", "close"]].max(axis=1) > out["high"]).any()):
        raise ValueError("OHLC区间不一致")
    return out
```

这里用前复权价格构建一个连续价格空间的简化模型。它有助于减少公司行动引起的机械断点，但复权价格不是订单可直接成交的原始报价，股份变化与现金分红也没有被逐项记账。若要做执行级回测，应使用真实可交易价格、公司行动与现金/股份台账，不能把以下复权小数股模型直接交给交易端。

##### 3. 明确EMA与ATR的初始化

真实波幅取`high-low`、`abs(high-prev_close)`、`abs(low-prev_close)`三者最大。第一根没有前收时以自身高低差作为TR初值约定。Wilder ATR先用前n根TR的平均做种子，之后递推`(上一ATR×(n-1)+当前TR)/n`。

```python
def channel(frame, n=20, mult=2.0):
    if not isinstance(n, int) or n < 2 or not np.isfinite(mult) or mult <= 0:
        raise ValueError("n至少2，mult为正")
    out = frame.copy()
    previous_close = out["close"].shift(1)
    tr = pd.concat([
        out["high"] - out["low"],
        (out["high"] - previous_close).abs(),
        (out["low"] - previous_close).abs(),
    ], axis=1).max(axis=1)
    atr = pd.Series(np.nan, index=out.index, dtype=float)
    if len(out) >= n:
        atr.iloc[n - 1] = tr.iloc[:n].mean()
        for i in range(n, len(out)):
            atr.iloc[i] = (atr.iloc[i - 1] * (n - 1) + tr.iloc[i]) / n
    out["mid"] = out["close"].ewm(span=n, adjust=False).mean()
    out["atr"] = atr
    out["upper"] = out["mid"] + mult * atr
    out["lower"] = out["mid"] - mult * atr
    return out
```

EMA从第一根收盘起递推；ATR采用上述均值种子，两者不是同一种平滑参数。直接写`tr.ewm(alpha=1/n, adjust=False).mean()`会以第一根TR启动，有限历史下可能和均值种子不同。额外预热能减弱种子影响，但100根不是与所有终端完全一致的保证，验证时仍应逐项对齐周期、日期和种子。

##### 4. 完整回测：昨日信号，今日开盘执行

下面只做单标的、全仓多头/空仓切换。价格高于上轨时，只要当前空仓即可形成买入条件；这与“必须刚从上轨下方穿到上方”的严格交叉规则不同。如果要使用严格交叉，必须另加前一根相对上轨条件，并作为另一套策略重新测试。

```python
def keltner_backtest(symbol, count=500, n=20, mult=2.0,
                     fee=0.0013, burn_in=100, exit_band="mid"):
    if not np.isfinite(fee) or not (0 <= fee < 1):
        raise ValueError("fee须在[0,1)内")
    if not isinstance(burn_in, int) or burn_in < n:
        raise ValueError("burn_in须为至少n的整数")
    if exit_band not in {"mid", "lower"}:
        raise ValueError("出场线只能为mid或lower")
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    bars = channel(prepare_ohlc(raw), n, mult)
    start = burn_in  # 第start-1行收盘形成首个可使用信号。
    if len(bars) <= start:
        raise ValueError("有效日线不足，无法开始评价")
    cash, shares = 1.0, 0.0
    orders, curve = [], []
    for i in range(start, len(bars)):
        signal = bars.iloc[i - 1]
        today = bars.iloc[i]
        if pd.isna(signal["upper"]) or pd.isna(signal[exit_band]):
            raise ValueError("信号尚未完成指标预热")
        px = float(today["open"])
        if shares == 0 and signal["close"] > signal["upper"]:
            # 成本按成交金额计提，成交金额+成本刚好等于可用现金。
            shares = cash / (px * (1 + fee))
            cash = 0.0
            orders.append({"side": "buy", "signal_date": signal["trade_date"],
                           "fill_date": today["trade_date"], "fill_price": px})
        elif shares > 0 and signal["close"] < signal[exit_band]:
            cash = shares * px * (1 - fee)
            shares = 0.0
            orders.append({"side": "sell", "signal_date": signal["trade_date"],
                           "fill_date": today["trade_date"], "fill_price": px})
        curve.append({"date": today["trade_date"],
                      "equity": cash + shares * today["close"]})
    equity = pd.DataFrame(curve).set_index("date")["equity"]
    first_open = float(bars["open"].iloc[start])
    final_close = float(bars["close"].iloc[-1])
    benchmark_gross = final_close / first_open
    benchmark_net_marked = benchmark_gross / (1 + fee)
    path_with_initial = pd.Series([1.0] + equity.tolist())
    drawdown = path_with_initial / path_with_initial.cummax() - 1
    sells = sum(item["side"] == "sell" for item in orders)
    return {
        "symbol": symbol,
        "evaluation_start": str(bars["trade_date"].iloc[start].date()),
        "evaluation_end": str(bars["trade_date"].iloc[-1].date()),
        "strategy_ret_pct": (float(equity.iloc[-1]) - 1) * 100,
        "buyhold_gross_ret_pct": (benchmark_gross - 1) * 100,
        "buyhold_net_marked_ret_pct": (benchmark_net_marked - 1) * 100,
        "max_drawdown_pct": float(drawdown.min()) * 100,
        "orders": len(orders), "completed_round_trips": sells,
        "open_position_at_end": bool(shares > 0),
        "equity_curve": equity, "order_log": pd.DataFrame(orders),
    }
```

信号只依赖前一根收盘及当时指标，`fill_date`明确落在下一根。最后一根收盘产生的条件没有下一根开盘，所以不会凭空成交。持仓在期末按收盘估值，不把未实现收益当成已平仓收益；基准也采用同一评价起点开盘到终点收盘，并单列不含成本与只扣买入成本的估值回报。

`orders`是买与卖的单边订单数，`completed_round_trips`是已完成卖出次数，两者不能混称为交易轮数。这里是现金与小数股份模型，没有100股整数手、涨跌停、停牌、开盘无成交、冲击成本和税费分段规则；“下一根有效记录”也未必就是下一市场交易日。必须补足日历与成交状态才能进一步讨论执行真实性。

`fee=0.0013`是一种简化单边成本因子，可用于成本敏感性研究，并不代表某个账号的真实费率。若将它近似吸收滑点，也只是折算，不是基于盘口重放的成交价格模型，不能重复扣减后仍称口径一致。

##### 5. 三只股票对照与历史数字的边界

```python
for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    try:
        report = keltner_backtest(symbol)
        compact = {k: v for k, v in report.items()
                   if k not in {"equity_curve", "order_log"}}
        print(compact)
    except (ValueError, TypeError, KeyError) as exc:
        print({"symbol": symbol, "error": str(exc)})
```

运行前还需要确认取回最后一根是已完成日线，否则应明确按已收盘截止日筛选。最近500根是滚动区间，跨运行日会变化；跨股票比较也应固定评价日期并记录缺日。上面的示例没有被本文执行，因此没有本轮收益结果。

下面保留一组历史演示记录，用来说明突破系统可能跑输基准。它们来自约500个观察、同日收盘假定成交、较短预热与当时ATR实现的旧口径；没有完整时间范围可用于精确复现，不是本节修正后模型的输出，也不能拿来宣称新模型实测结论。

| 历史标的 | 历史策略收益 | 历史买入持有收益 | 历史单边动作数 |
| --- | --- | --- | --- |
| 贵州茅台600519.SH | -30.9% | -22.5% | 9 |
| 平安银行000001.SZ | -6.8% | +6.5% | 6 |
| 招商银行600036.SH | -7.4% | +18.7% | 8 |

这组记录里策略都落后，但不足以证明任何区间都会落后，也不能仅凭收益表就确认每笔亏损都是假突破。要归因于震荡，需要订单、价格路径和区间定义；要比较改进方案，需要统一成本与日期重新计算。

##### 6. 换出场规则、成本和样本都要重新测试

```python
# 读者可自行运行的替代规则；本文未运行，不提供虚构的新收益。
comparison_lower = keltner_backtest("600519.SH", exit_band="lower")
print({k: v for k, v in comparison_lower.items()
       if k not in {"equity_curve", "order_log"}})
```

把出场线由中轨改为下轨，单次持仓通常更容忍回撤，但总收益、最大回撤或交易次数并不保证沿一个方向变化。新的持仓路径会改变后续入场时机，必须完整重跑，不能凭“更能扛”直接认定表现更好或一定回撤更大。

参数n、mult、成本、预热、评价窗口都应做稳健性检查并留出样本外区间。不要只在三只仍然存在的股票上找最优组合；当前标的池遗漏退市和历史不可投资股票会产生幸存者偏差。多品种、仓位控制和风险预算也需独立验证，不能被一句“分散后就有效”替代。

##### 7. 常见问题（FAQ）

**Q：1. 肯特纳通道比布林带更好吗？**

**A：** 两者采用不同的波动度量和中轨，信号会不同，没有通用优劣。ATR显式考虑跳空，但不保证在所有样本中更平滑、更稳健或收益更高，应统一执行条件后比较。

**Q：2. 为什么突破系统在某些区间还是亏损？**

**A：** 震荡中的反复触发、没有持续趋势、费用与成交时机都可能造成损失。突破规则期待趋势延续，不代表每次都能抓住趋势；具体原因应从订单和净值路径验证。

**Q：3. 能改成突破上轨买、跌破下轨卖吗？**

**A：** 可以通过`exit_band="lower"`运行另一套规则。它改变整个后续交易路径，需要重新计算成本、持仓时间、回撤和基准对照，不能沿用中轨退出版本的收益数字。

**Q：4. 获取500根日线要付费吗？**

**A：** 以当前QuantDash账号的数据权限、历史长度和官方额度说明为准。先核实实际能否返回所需完整OHLC，再决定批量范围，本文不保证固定免费长度或套餐门槛。

##### 8. 小结

通道公式只是开始。可解释的肯特纳回测还要固定ATR种子、预热和交易条件，明确上一收盘信号、下一开盘执行的顺序，并把成本、评价区间与期末持仓口径写清楚。历史跑输的例子值得保留，但修正规则后必须重新计算，不能把旧数字当新模型的验证。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
