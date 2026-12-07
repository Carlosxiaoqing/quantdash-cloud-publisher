# K线 OHLCV 的字段与单位：成交均价和复权怎样正确核对

**一句话回答：** 在本文的A股日线约定中，OHLC是价格，`volume`以手计、每手100股，`amount`以元计；成交均价用 `amount/(volume×100)` 计算，但应与同日未复权价格比较，不能把原始量额直接拿去验证复权OHLC，也不能将收盘价乘成交量当作精确成交额。

## 1. 字段看懂了，量纲仍可能错一百倍

`open/high/low/close/volume` 是常见OHLCV字段，加入 `amount` 后可以检查量额关系。如果把手误当成股，成交额与价格相乘的结果会差一个百倍系数。若再把原始成交量、成交额算出的均价与复权价格直接比较，还会得到另一类看似矛盾的结果。

以下采用所给A股股票接口的“手、元”约定，不将它外推到港股、美股、基金或所有数据供应商。实际接入必须对照当前文档确认市场与品种的字段单位。文章只解释计算方法，没有进行当前行情请求，也没有声称已验证某一天的数值。

## 2. 读取字段并确认返回结构

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def checked(frame):
    required = {"symbol", "trade_date", "open", "high", "low", "close", "volume", "amount"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("无记录或必要行情字段缺失")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k[["symbol", "trade_date"]].duplicated().any():
        raise ValueError("标的与交易日重复")
    for field in ["open", "high", "low", "close", "volume", "amount"]:
        k[field] = pd.to_numeric(k[field], errors="coerce")
    if (k["volume"] < 0).any() or (k["amount"] < 0).any():
        raise ValueError("成交量额不能为负")
    return k


af = QuantDash()
df = checked(af.klines.get(
    "600519.SH", period="1d", count=3,
    adjust="forward", to_dataframe=True,
))
print(list(df.columns))
print(df[["open", "high", "low", "close", "volume", "amount"]]
      .tail(2).to_string(index=False))
```

预期字段包括 `symbol/name/timestamp/trade_date/trade_time/open/high/low/close/volume/amount`，代码检查的是本次计算需要的子集；缺少可选展示字段不应被误认为价格已通过全部质量检查。时间字段的格式、时区和含义也需要按接口约定解释，不能把所有时间列都当成同一个时刻。

| 字段 | 含义 | 本文A股示例单位与说明 |
| --- | --- | --- |
| `open` | 当根开盘价 | 元/股，是否复权由adjust决定 |
| `high` | 当根最高价 | 与同根其他价格保持相同复权口径 |
| `low` | 当根最低价 | 不应高于high |
| `close` | 当根收盘价 | 不是整根成交的平均价格 |
| `volume` | 当根成交量 | 手，乘100换算股数 |
| `amount` | 当根成交额 | 元；除1e4为万元，除1e8为亿元 |

## 3. 用未复权日线核对成交均价

假设量额覆盖相同交易范围且单位正确，`amount/(volume×100)` 是该根的量加权成交均价估计。量额本身未必有无限精度，因此仍需考虑舍入；零成交或缺失值不能进行除法。

```python
raw = checked(af.klines.get(
    "600519.SH", period="1d", count=3,
    adjust="none", to_dataframe=True,
))
volume = raw["volume"]
amount = raw["amount"]
valid = (np.isfinite(volume) & np.isfinite(amount)
         & (volume > 0) & (amount > 0))
raw["avg_price"] = (amount / (volume.where(volume > 0) * 100)).where(valid)
valid_range = (np.isfinite(raw["low"]) & np.isfinite(raw["high"])
               & (raw["low"] > 0) & (raw["high"] >= raw["low"]))
raw["avg_in_raw_range"] = pd.Series(pd.NA, index=raw.index, dtype="boolean")
can_check = valid & valid_range & np.isfinite(raw["avg_price"])
# 0.01仅为本例价格舍入容差，不是适用于所有市场的固定规则
raw.loc[can_check, "avg_in_raw_range"] = (
    (raw.loc[can_check, "avg_price"] >= raw.loc[can_check, "low"] - 0.01)
    & (raw.loc[can_check, "avg_price"] <= raw.loc[can_check, "high"] + 0.01)
)
print(raw[["trade_date", "avg_price", "low", "high", "avg_in_raw_range"]]
      .to_string(index=False))
```

均价落在未复权高低价区间是合理性检查，不是单独证明单位正确的充分条件。不通过时，应排查单位、范围、价格口径、缺失或错位；通过也不表示无需做其他质量检查。

`close×volume×100` 只是用最后成交价给全部成交量估值，一般不等于实际成交额。成交分布集中于收盘附近时两者可能接近，不能把“近似”当作每天必须满足的恒等式。更不能把这里的成交量当作总股本去计算市值；换手率还需要同一时点、同一口径的流通股本等分母。

## 4. adjust 改的是哪一部分

```python
raw_one = checked(af.klines.get(
    "600519.SH", period="1d", count=1, adjust="none", to_dataframe=True,
))
fwd_one = checked(af.klines.get(
    "600519.SH", period="1d", count=1, adjust="forward", to_dataframe=True,
))
comparison = raw_one[["symbol", "trade_date", "close"]].merge(
    fwd_one[["symbol", "trade_date", "close"]],
    on=["symbol", "trade_date"], suffixes=("_raw", "_forward"), validate="one_to_one",
)
if comparison.empty:
    raise ValueError("两次请求日期不一致，不能直接比较末值")
print(comparison.to_string(index=False))
```

即使一只股票有分红送转历史，最新一根未复权与前复权收盘也可能相同；前复权往往以最近锚点回溯调整，不应写成“有公司行动就保证末值不同”。需要研究调整差异时，应对齐较长历史区间，并保存数据版本和请求参数。

| adjust | 价格口径 | OHLC | 本文量额契约 |
| --- | --- | --- | --- |
| `none` | 不复权 | 原始价格 | 原始volume/amount |
| `forward` | 前复权 | 向最近锚点对齐历史序列 | volume/amount不随价格复权改变 |
| `backward` | 后复权 | 按该序列的历史锚点向后调整 | volume/amount不随价格复权改变 |

这张表说明本例使用的三种方式，不代表全部可用复权选项。前后复权的锚点、基准和事件数据要按实际数据契约理解，后复权也不能被当作永远不修订的历史序列。

由于量额未跟随复权，`amount/(volume×100)` 仍是原始交易价格意义下的均价。跨除权区间时，拿它与复权high/low比较可能不在区间内，这不能直接证明量额错误。若需要复权均价，必须先取得并正确应用一致的调整关系，不能任意乘一个系数。

## 5. 计算涨跌幅、振幅与亿元成交额

```python
previous = df["close"].shift(1)
price_ok = (np.isfinite(previous) & (previous > 0)
            & np.isfinite(df["close"]) & (df["close"] > 0)
            & np.isfinite(df["high"]) & np.isfinite(df["low"])
            & (df["high"] >= df["low"]) & (df["low"] > 0))
df["range_pct"] = ((df["high"] - df["low"]) / previous * 100).where(price_ok)
df["chg_pct"] = ((df["close"] / previous - 1) * 100).where(price_ok)
df["turnover_yi"] = (df["amount"] / 1e8).where(np.isfinite(df["amount"]))
print(df[["trade_date", "chg_pct", "range_pct", "turnover_yi"]]
      .tail(3).to_string(index=False))
```

第一根没有前收盘，涨跌幅与振幅保留NaN，不能补零伪装成真实数值。表里的 `turnover_yi` 是成交额，不是换手率。统一前复权序列上的收益便于避免简单未复权价格在除权日产生假跳跃，但不等同于含分红现金、税费和所有实际交易规则的完整投资收益。

## 6. 停牌、分钟线和跨市场的额外边界

停牌或无交易时可能出现零量额，也可能根本不返回那根K线。指标计算需显式处理这两种情形，不能统一补成正常交易。分钟线的volume/amount在本文接口约定中属于该分钟段，不是截至当时累计；同一交易日聚合时，应先按标的、交易日与时区分组，检查重复、缺段、午休及交易会话，再求和量额。

分钟聚合的开高低收应分别用首个开盘、最高、最低、最后收盘，不能把价格求和。只有覆盖范围一致时，才适合与日线量额核对。跨品种、币种或其他市场时，100股换算和元单位需要重新确认，不能沿用A股示例的常数。

## 7. 常见问题 FAQ

**Q：1. volume到底是手还是股？**

**A：** 本文A股材料中的单位是手，按每手100股换算。接入其他市场或数据源必须再核对，不应仅凭字段同名推定单位一致。

**Q：2. amount怎样换算成万元、亿元？**

**A：** 在以元计的前提下，分别除以1e4和1e8。请先确认单位，不要把已经是万元的数据再当元处理。

**Q：3. close是否已经复权？**

**A：** 由请求的adjust决定，`none`为未复权，`forward/backward`为相应复权序列。OHLC必须保持同一口径，量额在本例中不随之复权。

**Q：4. 怎样计算这一根的成交均价？**

**A：** 有效且非零成交量下用 `amount/(volume×100)`。这是当根聚合量额的均价估计，不是任意时刻的日内累计VWAP；核对高低价时要使用对应未复权区间。

**Q：5. 解析字段本身是否涉及收费？**

**A：** DataFrame运算在本地完成，不会自行发起收费请求；获取数据能否使用所需接口及额度，取决于当前账户授权。本文没有核实免费额度或套餐条件。

## 8. 小结

正确理解OHLCV需要同时知道单位、覆盖区间和复权方式。手与股要换算，成交额不等于收盘价乘全部成交量，原始均价应与原始价格比较。把这些条件写入检查流程，才能让后续指标、聚合和研究结果可解释。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
