# Python 自动识别支撑与压力：局部极值、价格聚类和成交量分箱

**一句话回答：** 可以用左右窗口识别摆动高低点，将相近价位按容差聚成候选区域，再用按日收盘价分箱的成交量统计提供辅助视角。它能把手工画线变成可重复的规则，但不能证明某个价位必然守住；左右各看 `k` 根的转折点，还必须等待右侧 `k` 根出现后才能确认。

## 1. 自动画位首先要定义“转折”与“相近”

图上看起来明显的拐点，未必有可重复的数学定义。用程序识别时，需要至少确定三个口径：观察多少根价格、一个高低点要胜过多大邻域、两个候选价格距离多近才属于同一区域。否则只是把主观判断搬进不同参数，无法解释不同运行结果为何变化。

下面依次完成历史日线、摆动点、价位聚类和成交量分箱四步。成交量步骤仅按每日收盘价格给整日成交量分组，并非逐笔成交价量分布，也不能还原当前持有人实际成本。“区域重合”只是两个统计规则碰巧或持续指向附近价格，仍需要样本外检验，不能直接叫作最可靠的买卖位置。

## 2. 取得 250 根一致复权的历史日线

安装和环境变量可按以下方式配置。密钥仅使用占位符，后续客户端从环境读取。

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
    raise ValueError('没有返回日线')
required = {'trade_date', 'high', 'low', 'close', 'volume'}
if not required.issubset(df.columns):
    raise ValueError('缺少日期或OHLCV字段')
df = df.copy()
df['trade_date'] = pd.to_datetime(df['trade_date'], errors='raise')
df = df.sort_values('trade_date').reset_index(drop=True)
if df['trade_date'].duplicated().any():
    raise ValueError('日期重复')
for name in ['high', 'low', 'close', 'volume']:
    df[name] = pd.to_numeric(df[name], errors='raise')
if not np.isfinite(df[['high', 'low', 'close', 'volume']].to_numpy()).all():
    raise ValueError('价格或成交量含缺失/非有限值')
if (df[['high', 'low', 'close']] <= 0).any().any():
    raise ValueError('价格必须为正数')
if (df['high'] < df['low']).any() or (df['volume'] < 0).any():
    raise ValueError('高低价关系或成交量异常')
if ((df['close'] > df['high']) | (df['close'] < df['low'])).any():
    raise ValueError('收盘价不在当日高低区间内')
if len(df) < 120:
    raise ValueError('此示例至少使用120根日线')
print('实际根数:', len(df), '末条日期:', df['trade_date'].iloc[-1])
```

前复权使跨公司行动的历史价位在同一价格尺度下比较，减少除权缺口造成的假转折。前复权序列可能随之后的公司行动重算，回测必须保存当时可见的数据快照或复权口径，不能在历史日期直接使用含未来调整的信息。`count=250` 是请求量，120 根是这里的样本下限策略，不意味着达到门槛一定能找到有效价位。

## 3. 左右各看 k 根，识别摆动高低点

下面保留“中心最高价等于邻域最大值、中心最低价等于邻域最小值”的定义，并额外输出确认日期。`k=5` 时，一个中心点要等后面 5 根数据出现，才知道它是否满足条件。

```python
def swing_points(frame, k=5):
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError('k 必须为正整数')
    highs, lows = [], []
    h = frame['high'].to_numpy(dtype=float)
    l = frame['low'].to_numpy(dtype=float)
    dates = frame['trade_date'].to_numpy()
    for i in range(k, len(frame) - k):
        window = slice(i - k, i + k + 1)
        confirmed = pd.Timestamp(dates[i + k])
        if h[i] == np.max(h[window]):
            highs.append((pd.Timestamp(dates[i]), float(h[i]), confirmed))
        if l[i] == np.min(l[window]):
            lows.append((pd.Timestamp(dates[i]), float(l[i]), confirmed))
    return highs, lows

highs, lows = swing_points(df, k=5)
print('摆动高点数:', len(highs), '摆动低点数:', len(lows))
print('高点示例（日期、价格、确认日期）:', highs[:3])
```

这个等号规则会把平台形态中多个同价点都记入结果。由此产生的计数叫“候选点数”更准确，不能直接当成独立的回踩次数；若想去掉相邻重复平台点，要另定一致的合并规则再做比较。前后各 `k` 根也意味着序列两端没有完整窗口，最近 `k` 根不会成为已确认中心点。

| 参数或对象 | 含义 | 影响 |
| --- | --- | --- |
| `k` | 左右比较根数，示例5 | 日线可从5至10比较，大窗口观察更宽邻域 |
| swing high | 局部最高价候选 | 可用于构造压力区域，不保证反转 |
| swing low | 局部最低价候选 | 可用于构造支撑区域，不保证止跌 |
| 确认日期 | 中心点之后第k根 | 回测信号最早从此时才可见 |
| `count` | 请求250根 | 可比较更长历史，不能用自然日直接替代 |

窗口变大通常得到更少、更粗尺度的转折，但不保证筛出的价位更有预测力。离线画图可以把标记画在中心点上；交易回测却必须按确认日期推进，不能在中心当天就知道未来邻域。

## 4. 用 2% 容差合并邻近价格

为了让聚类结果可解释，下面采用固定簇首价作为比较锚点。排序后每个新价格只与当前簇最初的价格比较，满足相对距离不超过 `tol` 才加入。它不是滚动中心聚类，也不是相邻点链式连接。

```python
def cluster_levels(prices, tol=0.02):
    if not 0 < tol < 1:
        raise ValueError('tol 必须在0和1之间')
    values = np.asarray(prices, dtype=float)
    if values.size == 0:
        return []
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError('候选价必须为有限正数')
    clusters = []
    for value in sorted(values.tolist()):
        if clusters and abs(value - clusters[-1][0]) / clusters[-1][0] <= tol:
            clusters[-1][1].append(value)
        else:
            clusters.append((value, [value]))
    return [(float(np.mean(members)), len(members))
            for _, members in clusters]

res_levels = cluster_levels([point[1] for point in highs], tol=0.02)
sup_levels = cluster_levels([point[1] for point in lows], tol=0.02)
price = float(df['close'].iloc[-1])
above = sorted((lv, n) for lv, n in res_levels if lv > price)[:3]
below = sorted(((lv, n) for lv, n in sup_levels if lv < price),
               reverse=True)[:3]
print(f'末条收盘价 {price:.2f}')
print('上方候选压力（代表价、点数）:', [(round(x, 2), n) for x, n in above])
print('下方候选支撑（代表价、点数）:', [(round(x, 2), n) for x, n in below])
```

平均值保留完整精度参与上下方筛选，最后显示时再保留两位，避免先四舍五入改变阈值关系。上方按价格从近到远取 3 档，下方从高到低取 3 档；若没有候选就输出空列表，不用虚构兜底位置。

`tol=0.02` 表示相对簇首价的 2% 容差，不表示“代表价上下各 2% 的置信带”。需要真正的价格带时，可同时保留簇内最小值与最大值。2% 至 3% 可以作为波动较大样本的参数比较起点，而不是对整个 A 股的固定最优值。点数较多说明这个规则命中的历史候选更多，不自动证明支撑更有效；相邻平台点与行情观察窗都会影响次数。

## 5. 按收盘价分箱累计成交量

第二个视角将整个观察窗切成 20 个价格区间，把各日成交量归到该日收盘价所在区间，取量最大的前三个箱：

```python
bins = pd.cut(df['close'], bins=20)
vol_profile = (
    df.groupby(bins, observed=True)['volume']
    .sum()
    .sort_values(ascending=False)
)
positive_profile = vol_profile[vol_profile > 0]
top_zones = [round(float(interval.mid), 2)
             for interval in positive_profile.head(3).index]
print('按日收盘价归类的高成交量箱中点（前3）:', top_zones)
```

这里的 20 是分箱数，改变箱数、价格范围或时间窗口会改变结果。成交量可以在不同价位发生，而代码把整天的量归到单一收盘价，所以它只是粗略统计，不能称为真正的逐价成交量剖面、筹码成本分布或当前筹码集中区。前复权后的价格和成交量仍应核对供应商口径，不宜将箱内累计量解释为精确可比的资金成本。

可以把箱中点与摆动点聚类结果放在一起看，观察是否位于相近区域。两者并非独立的胜率证据，重合也不提供突破或反转概率。若要形成信号，应先固定匹配容差、成交量门槛和确认规则，再用当时可见数据回测。

## 6. 让统计规则保持可复核

首先，支撑压力描述的是区域，价格可能穿越、假突破或快速跳空。所谓“压力突破后变支撑”是一种待检验的行为假设，需要给出突破幅度、持续时间和回踩条件，不能一穿线就自动判定角色转换。

其次，观察窗决定哪些历史结构仍参与计算。可以研究近 1 至 2 年窗口或按时间衰减加权，但一年包含的实际交易根数和数据可用性要单独处理。更老的价位不一定无效，更近的价位也不一定更有效；不要把未经验证的时间权重写成普遍事实。

最后，`k` 和 `tol` 必须一起比较：大邻域配大容差可能把多个结构压成少数宽区，小邻域配小容差则可能得到大量噪声线。选择参数时保存样本日期和缺项，用滚动或样本外区间检查稳定性，而不是只挑最贴合过去图形的一组。以上代码没有运行行情请求，也没有输出某只股票当前可交易的支撑压力结论。

## 7. FAQ

**Q：1. 日线的 k 应该设多大？**

**A：** 可以从5开始，再比较5至10的邻域尺度。更大的 k 使转折确认更晚、观察的形态跨度更大，不代表收益更好。应把右侧确认延迟和数据窗口一起计入回测，并检查平台高低价造成的重复候选。

**Q：2. 为什么还要加入成交量方法？**

**A：** 局部极值描述价格曾在哪些位置转折，按收盘价分箱描述哪些收盘价区间对应较多整日成交量。这提供两个观察角度，但后者并不是逐笔价格分布，二者重合不能保证区域最可靠。要判断其增量价值，需要固定规则后的独立验证。

**Q：3. 这套方法能批量处理全市场吗？**

**A：** 可以用已有的 `qd.klines.batch(codes, period='1d', count=250, adjust='forward', to_dataframe=True)` 取回分标的数据，对每个有效表分别运行相同步骤。名单可以来自有权限的 `universes`；实际全池规模、缺键、空表、缓存和限频都要记录。对某只失败的股票保留错误，不能把部分结果标成完整全市场扫描。

**Q：4. 需要付费数据或画图工具吗？**

**A：** 算法本身使用 pandas 与 NumPy，不依赖专门的收费画线工具。行情调用需要有效 API Key；历史范围、请求额度、批量与标的池能力是否可用，以当前账户权限和官方说明为准，不从单股示例推断全市场访问也可用。

## 8. 小结

程序化支撑压力识别可以分成明确的四步：统一价格尺度、按邻域找转折、按固定容差合并候选、对照收盘价分箱量。可重复的计算定义比画出多少条线更关键。保留确认日期、防止未来数据进入历史信号，并承认日线成交量分箱的分辨率限制，才能让这些候选区域进入后续可审查的研究流程。

## 9. 参考

- [QuantDash Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
