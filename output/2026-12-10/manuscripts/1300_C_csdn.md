# pandas计算CMF蔡金资金流：区间位置加权与零量窗口处理

**一句话回答：** CMF先把收盘价在当日高低区间的位置映射为-1至1的乘数，再按成交量加权，计算N根资金流量之和与成交量之和的比值。它是量价代理指标，不能直接证明真实资金净流入、主力吸筹或出货；零价差、零总量和预热期需要分开处理。

## 1. CMF、OBV和MFI衡量的是不同代理量

成交量本身没有买卖资金身份，CMF引入的“方向”来自一个计算约定：收在区间上沿记正、下沿记负。每笔成交本身都有买卖双方，这种加权不等于账户级净资金转移，也不能用它识别谁在买入。

OBV通常按相邻收盘涨跌给当根成交量整体加减，CMF则给同一根内的收盘相对位置连续赋权。MFI用典型价和成交量构造正负流量，再映射到0至100范围；CMF的正常定义范围是-1至1。它们可以提供不同视角，不能按“更细腻”就认定某个指标预测更好。

## 2. 取得120根OHLCV并验证输入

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

## 3. 从MFM到MFV，再到滚动CMF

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

## 4. 用阈值描述统计，不冒充真实资金方向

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

## 5. 参数和数据口径

| 字段或参数 | 用途 | 注意 |
| --- | --- | --- |
| `period='1d'` | 每根使用日内高低收与量 | 改周线或分钟线后统计含义随之变化 |
| `n=20` | 汇总20根MFV与量 | 10、40至60可作待测试候选 |
| H/L/C | 收盘区间乘数 | 必须同根、同口径且C在区间内 |
| volume | 非负权重 | 全窗总量为0时未定义 |
| MFV | 乘数乘成交量 | 不是实际买入金额减卖出金额 |
| CMF | 滚动加权位置 | 非真实账户级资金流 |

成交量统一乘以同一常数时，分子和分母的比例不变，所以“股”与“手”的固定单位换算不会改变CMF。但跨证券、跨时段使用不同单位或不一致复权量，就不能依赖这种抵消。停牌后放量、异常量或单个大成交量日会改变权重，需要结合数据质量理解。

## 6. 使用边界

CMF不比较昨日收盘，因此可能在跳空下跌后出现正值，只要当天收在自身区间较高位置；这不矛盾，说明它测的是另一件事。缺失数据不能与高等于低混为一谈，后者的中性约定不应将前者全部填成0。

窗口变长通常会改变平滑与响应特征，但不同成交量权重下不能保证任何一段都更稳定。短窗10、常用20或长窗40至60应在相同日期和执行假设下比较。CMF不提供主力身份、资金账户或未来价格方向，单指标背离也不能替代风险管理。

## 7. FAQ

**Q：1. CMF、MFI、OBV该怎样选择？**

**A：** 研究收盘在区间中的位置与量的关系，可看CMF；研究典型价方向和成交量映射的0至100摆动，可看MFI；观察按收盘涨跌累计的量能可看OBV。它们口径不同，可以比较信息是否互补，但不能因为多个代理同向就证明真实资金流或胜率。

**Q：2. N取多少合适？**

**A：** 20是常见演示窗口，10和40至60可以用于比较更短或更长观察。参数改变会改变预热和响应，也可能增加过度选择风险，应保留区间外验证，而不是直接把短窗叫作更准确。

**Q：3. 批量或全市场计算需要什么权限？**

**A：** 接口调用需要有效API Key，历史、额度、批量和标的池能力以当前账户与官方说明为准。本地公式不依赖TA-Lib；全池研究仍需处理缺项、日期一致性和证券范围，不能从单股例子推断所有权限已可用。

## 8. 小结

CMF可以用简洁的滚动加权表达式实现，但解释必须克制：它衡量量价代理关系，不能直接识别资金主体。明确零价差约定、零量窗口和预热期，再看阈值与价格是否同步，才能让结果有可审查的边界。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
