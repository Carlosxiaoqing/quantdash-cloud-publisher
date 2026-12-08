# 一套SDK读取A股、美股和港股：统一接口后仍要处理什么

**一句话回答：** QuantDash可按统一的代码后缀及klines、quotes契约组织三市场行情，减少取数适配；字段同名并不代表单位、交易日、复权和信息时点相同，美港股amount缺失能力与整池权限仍需单独处理。

## 1. 多市场维护成本来自多个层次

A股接AkShare或baostock，美股接yfinance，港股再用另一套入口，通常意味着分别维护依赖、参数、错误分支和字段映射。某一个接口发生变化，就需要重新检查那条链路。不过，不能据此推断多源方案一定不稳定，或单一SDK能够消除全部故障。

更难的一层是语义：相同的“2026-09-21”可能对应不同交易所的本地交易日，收盘时间也不相同。把列名改成英文，只解决了结构问题，不能自动建立跨市场可交易的同步样本。

本文保留三只证券各120根前复权日线和美港单只快照示例，重点说明统一数据入口的收益与剩余边界，没有实际取数或测量维护成本。

## 2. 先对照接入层，再看数据层

| 比较维度 | 多源组合 | 统一SDK方案 |
| --- | --- | --- |
| 依赖维护 | 多个包各自更新、验证 | 集中维护一个SDK版本，但仍需回归 |
| 标的形式 | 具体工具有各自规则 | 示例统一为`600519.SH / AAPL.US / 00700.HK` |
| 列结构 | 按接口分别映射 | 以统一英文字段作为检查契约 |
| 复权 | 对照各源的因子和定义 | 使用统一adjust参数，数值语义仍要核对 |
| 鉴权与故障 | 多套访问及恢复规则 | 集中处理Key、错误与重试，不免除服务故障 |
| 维护成本 | 取决于接口和业务复杂度 | 有机会减少接入胶水代码，不保证零维护 |

同一套函数签名可以提高复用程度，但不应以“商业API”推导任何上游实现、可用率或性能保证。选型时仍需看实际市场覆盖、账户条件和数据质量。

## 3. 三市场日线使用相同参数

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
a = qd.klines.get(
    "600519.SH", period="1d", count=120,
    adjust="forward", to_dataframe=True,
)
us = qd.klines.get(
    "AAPL.US", period="1d", count=120,
    adjust="forward", to_dataframe=True,
)
hk = qd.klines.get(
    "00700.HK", period="1d", count=120,
    adjust="forward", to_dataframe=True,
)
```

预期返回字段为 `symbol/name/timestamp/trade_date/trade_time/open/high/low/close/volume/amount`。应验证所需列和数据类型，不把空结果直接拼入研究面板。

```python
frames = {"CN": a, "US": us, "HK": hk}
required = {"symbol", "timestamp", "trade_date", "trade_time",
            "open", "high", "low", "close", "volume", "amount"}
parts = []
for market, frame in frames.items():
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError(f"{market}缺少所需日线记录或字段")
    k = frame.copy()
    if k[["symbol", "trade_date"]].duplicated().any():
        raise ValueError(f"{market}存在重复证券交易日")
    k["timestamp"] = pd.to_numeric(k["timestamp"], errors="raise")
    k = k.sort_values("timestamp").reset_index(drop=True)
    k["market"] = market
    parts.append(k)
long_table = pd.concat(parts, ignore_index=True)
print(long_table[["market", "symbol", "trade_date", "close", "amount"]].tail(6))
```

`concat(..., ignore_index=True)`得到的是纵向长表，不是已经同步好的宽表。需要宽表时，应先定义索引代表本地日期还是绝对时刻，再检查唯一性后pivot；不能用相同的行号把三地第120根记录强行配成一行。

## 4. 快照的标的范围与访问权限分开核对

```python
us_spot = qd.quotes.get(symbols="AAPL.US", to_dataframe=True)
hk_spot = qd.quotes.get(symbols="00700.HK", to_dataframe=True)
cn_spot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
```

单只快照用 `symbols=`，整池用 `universes=`，不要混传。本例A股整池标识为 `CN_Stock`；美股、港股的 `US_Stock / HK_Stock`是不同的整池请求范围，不能因为单只访问成功，就推定整池同样获准。

是否能访问特定整池、更新频率和返回数量，应按当前账户及官方说明检查。本文不沿用历史套餐名称，也不保证单只访问对所有账号均无额外限制。接口返回拒绝时，保存真实权限错误，而不是删掉缺失市场后继续宣称三市场完整。

## 5. amount、volume和价格不能混成同一量纲

提供的三市场契约中，A股日线有成交额，部分美股、港股K线的 `amount`以0.0表示没有相应成交额数据。这种零值不能解释为该证券没有交易，也不能直接用它计算成交均价或资金流。

可以在同一证券、相同单位下使用 `volume`研究量能，但它与成交额是不同指标，不能把列名替换掉便视为等价。更不能跨币种把成交额直接相加，或把各市场的成交量常数换算一概设为A股的100。

复权参数统一也不代表每个市场的公司行动、历史锚点和数据修订完全一致。行情研究须记录实际数据版本，收益与成交价格的使用口径保持自洽。

## 6. 日历与时区仍由研究逻辑负责

`timestamp`按毫秒Unix时间戳处理，解析时明确 `unit="ms", utc=True`。A股的可读交易时间按北京时间理解，美港字段的本地或交易所时区则按相应市场契约确认。不要把日线的日期标签当成该根收盘时刻。

跨市场比较至少要明确三个问题：哪一个市场的哪根K线在决策时已经结束；休市造成的缺失怎样表示；下一次允许执行的交易会话是什么。把美国当晚才结束的行情回填给当天A股开盘，会引入未来信息，即使两列都写着同一日期。

| 使用情境 | 更合适的判断方式 |
| --- | --- |
| 单一市场、成本约束很强 | 先验证该市场现有工具是否足够 |
| 多市场行情、希望共用适配代码 | 评估统一SDK能减少哪些映射 |
| 跨市场轮动或收益比较 | 另外建立日历、时区和可知时点模型 |
| 需要财务或另类数据 | 对这些需求另配经过验证的数据来源 |

## 7. 常见问题 FAQ

**Q：1. 换后缀就能完成三市场研究吗？**

**A：** 取数调用可以保持相同结构，但研究层仍需处理单位、amount可用性、交易日和决策时点。统一接口不等于跨市场样本已经同步。

**Q：2. 港股、美股和A股代码怎样区分？**

**A：** 本例依次为 `00700.HK`、`AAPL.US`和 `600519.SH`；A股还涉及 `.SZ/.BJ`等后缀，应核对真实证券身份，不能仅靠补字符串猜测。

**Q：3. 能否顺便统一所有市场的财务数据？**

**A：** 本次讨论只涉及交易型行情、快照、盘口与元数据，不承诺财务或另类数据替代。应保留这些数据各自的接口和质量检查。

## 8. 小结

统一SDK可以减少入口、字段与错误处理的重复适配，真正的跨市场研究仍依赖清晰的数据语义。保留市场身份、缺失标记和可知时间，才能让结构上的一致变成可解释的研究输入。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
