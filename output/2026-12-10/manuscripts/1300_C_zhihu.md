# CMF变负就代表资金流出吗？先看它实际计算了什么

**一句话回答：** CMF的正负来自收盘价在每根高低区间中的位置，再由成交量加权，并不是资金账户真实流入或流出的直接测量。用120根日线计算20期CMF很容易，难点是解释零价差、零成交量、预热以及跳空场景，避免把量价代理当成主力行为证据。

## 1. “方向”来自规则，不来自成交者身份

CMF的乘数将最高价附近的收盘映射为接近1，最低价附近映射为接近-1，区间中点则为0。然后让成交量更大的观察贡献更大权重。这个方法回答的是“较大的量是否伴随较高或较低的区间收盘位置”，没有识别买家、卖家或资金归属。

OBV用相邻收盘涨跌决定一根量加还是减，CMF用本根区间位置连续赋权；MFI又采用典型价和量的正负流量结构，并映射到0至100。把它们放在一起比较有助于理解差别，却不能说CMF更细腻就必然更有预测力。每笔成交都有买卖双方，“资金净流入”作为指标术语不等于账户级事实。

## 2. 先准备一致、有效的OHLCV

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

## 3. 三个量的完整计算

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

## 4. 阈值只能给观察命名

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

## 5. 什么时候最容易读错这个指标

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

## 6. FAQ

**Q：1. 20期是不是唯一正确的窗口？**

**A：** 不是。可以对比10或40至60等不同跨度，前提是统一日期和观察方法，保留独立验证。缩短窗口往往更敏感，却不能仅凭信号更多判断准确性。

**Q：2. 与MFI和OBV组合是不是更可靠？**

**A：** 先弄清它们各自的输入：CMF看本根收盘位置，OBV看相邻收盘方向，MFI看典型价的正负流量结构。组合是否提供新增信息要单独检验，多个相关代理同时出现不等于真实资金方向已经证实。

**Q：3. 单股和全市场计算的调用条件一样吗？**

**A：** 需要有效API Key，实际历史、额度和批量/标的池能力以账户及官方当前说明为准。全池研究还有缺项和日期一致性问题，不能将单股代码可运行当成全池数据条件已经满足。

## 7. 小结

CMF可以清楚地写成“收盘区间位置的量加权平均”。保留这个定义，比给它贴上吸筹或出货标签更有用。零量、零价差和预热处理明确后，再观察它与价格是否同步，结论才不会越过数据实际提供的信息。

## 8. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
