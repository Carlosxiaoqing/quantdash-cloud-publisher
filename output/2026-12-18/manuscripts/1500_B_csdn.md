# 五档盘口与行情快照怎样拼表：双时间戳、缺档与阈值验收

**一句话回答：** 盘口和快照需要同时检查证券身份、各自时间与结构，再按业务定义的时间差规则决定是否合并，不能因为相邻请求就称为同一时刻。

## 1. 两个时间戳相差几秒意味着什么

一条快照最新价与另一条五档盘口可能来自不同观测时点。程序把它们放进同一行，不会把旧盘口变成新盘口。差多少秒还可以用，取决于任务：展示面板、流动性筛选与撮合研究要求不同，不存在一个可以仅凭接口名字推出的统一安全阈值。

还要区分服务端行情时间和本地接收时刻。两个服务端时间很接近，但两者都在几十秒前，依然可能不适合当下分析；两次请求耗时很短，也不说明行情刚更新。因此同时保存两个响应时间戳和两个接收时刻，不用单一“本次刷新时间”覆盖原信息。

## 2. 合并合同包含结构检查

QuantDash的快照是列表，单标的盘口返回对象含买卖价格数组、数量数组和毫秒时间戳。先检查symbol一致，再检查买价从高到低、卖价从低到高、价量配对及缺项。本文针对要求完整五档的任务，少档时保留“不合并”状态；这不是断言少档必然是网络丢包。

| 检查维度 | 本例规则 | 保留的解释空间 |
| --- | --- | --- |
| 标的身份 | 完整代码一致 | 不用简称近似匹配 |
| 时间差 | 绝对差不超过3000ms | 演示阈值，不是官方SLA |
| 接收时年龄 | 各自不超过5000ms | 需可信本地时钟和会话背景 |
| 价量结构 | 每侧5组、方向正确 | 缺档不填数量、不推断成交 |
| 交叉盘口 | 买一不得高于卖一 | 异常保留诊断，不自行修价 |

## 3. 完整离线验收错时和缺卖档

以下人工数据验证边界值：刚好3000ms可以进入本例合并条件，3001ms则拒绝；卖档不足也拒绝，原数组长度不被修补。负年龄表示时钟或未来时间问题，先标记排查，而不是把它当成超新报价。

```python
import math
from copy import deepcopy

def combine(quote, depth, quote_received_ms, depth_received_ms, max_gap_ms=3000, max_age_ms=5000):
    reasons = []
    if quote["symbol"] != depth["symbol"]:
        reasons.append("symbol_mismatch")
    tq, td = quote.get("timestamp"), depth.get("timestamp")
    if not all(isinstance(t, int) and not isinstance(t, bool) for t in [tq, td]):
        return {"status": "timestamp_unknown", "reasons": reasons}
    ages = [quote_received_ms - tq, depth_received_ms - td]
    if min(ages) < 0:
        reasons.append("clock_or_future_timestamp")
    if max(ages) > max_age_ms:
        reasons.append("stale_at_receive")
    if abs(tq - td) > max_gap_ms:
        reasons.append("timestamp_gap")
    for side, descending in [("bid", True), ("ask", False)]:
        prices, volumes = depth.get(side+"_prices", []), depth.get(side+"_volumes", [])
        if len(prices) != 5 or len(volumes) != 5:
            reasons.append(side+"_levels_incomplete"); continue
        if any(not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in prices):
            reasons.append(side+"_price_invalid"); continue
        if any(not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in volumes):
            reasons.append(side+"_volume_invalid")
        if any((a <= b if descending else a >= b) for a, b in zip(prices, prices[1:])):
            reasons.append(side+"_order_invalid")
    if not reasons and depth["bid_prices"][0] > depth["ask_prices"][0]:
        reasons.append("crossed_book")
    return {"status": "accepted" if not reasons else "not_joined", "reasons": reasons,
            "quote_timestamp": tq, "depth_timestamp": td, "gap_ms": abs(tq-td),
            "quote_received_ms": quote_received_ms, "depth_received_ms": depth_received_ms,
            "quote": quote.copy(), "depth": deepcopy(depth)}

# 人工响应；3000ms和5000ms是本地演示阈值，不是服务承诺。
q = {"symbol": "600000.SH", "timestamp": 100000, "last_price": 10.0}
d = {"symbol": "600000.SH", "timestamp": 97000,
     "bid_prices": [9.99, 9.98, 9.97, 9.96, 9.95], "bid_volumes": [10]*5,
     "ask_prices": [10.01, 10.02, 10.03, 10.04, 10.05], "ask_volumes": [10]*5}
assert combine(q, d, 100100, 100200)["status"] == "accepted"
old = deepcopy(d); old["timestamp"] = 96999
assert "timestamp_gap" in combine(q, old, 100100, 100200)["reasons"]
missing = deepcopy(d); missing["ask_prices"] = missing["ask_prices"][:4]
assert combine(q, missing, 100100, 100200)["status"] == "not_joined"
assert len(missing["ask_prices"]) == 4
print(combine(q, d, 100100, 100200))
```

`accepted` 只表示满足了这套本地合同，不表示两接口具有原子一致性。两个接收时间不同时，仍要保留各自年龄，不能用较晚响应给较早那条记录重新计时。输出携带原始对象，方便复查究竟因时间还是结构被排除。

## 4. 实际调用分别登记接收时点

下面使用相邻调用，便于说明边界，不会把相邻等同于同步。请求需要读者自己具备快照与盘口权限。Key通过环境配置，行情时间不以请求完成时刻替换。

```python
import time
from quantdash import QuantDash
with QuantDash() as qd:
    quotes = qd.quotes.get(symbols=["600000.SH"])
    quote_received_ms = time.time_ns() // 1_000_000
    depth = qd.depth.get("600000.SH")
    depth_received_ms = time.time_ns() // 1_000_000
if len(quotes) != 1:
    raise ValueError("快照数量不符合单标的请求")
# 与上节组合：result = combine(quotes[0], depth, quote_received_ms, depth_received_ms)
# 接收时刻是本地墙钟，需保证时钟可信；请求耗时另用monotonic记录。
```

如果改为并发请求，仍需在各自返回时记录接收时间，不能等两者都结束后统一打点。请求耗时应用单调时钟记录，它适合测时间间隔，不能直接拿来与Unix毫秒行情时间相减。墙钟出现跳变时要标记该轮不可比较。

## 5. 时间阈值怎样解释才可复查

应把阈值、任务用途、会话状态和排除数量一起写进报告。午休或收盘后，简单年龄阈值会把大量合法的最后报价标为旧；这不一定是故障，而是“不能用于此刻盘中任务”的资格判断。成交稀疏的股票也可能长时间不变，年龄大并不证明供应商出错。

五档是某时刻可见挂单，不代表完整委托簿、逐笔成交、队列位置或保证成交。不要把买量大于卖量解释成主力必然进场，也不要用这条合并记录计算声称精确的真实滑点。需要更细研究时，数据粒度和模型假设都要另行增加依据。

## 6. FAQ

**Q：1. 两个时间戳一样就一定同步吗？**

**A：** 只能说明字段值相同。它们的生成机制、精度和刷新过程还需理解，不能由相同毫秒值推出事务级一致性。

**Q：2. 缺了一档能否补成上一档的价格和零数量？**

**A：** 不应凭空制造观测。可以保留原响应并输出缺项状态，是否允许部分档位进入其他任务由独立规则决定。

**Q：3. 阈值3000ms是不是接口延迟上限？**

**A：** 不是，它只是教程的应用参数。官方服务承诺需要真实合同，不能从本地代码配置推导出来。

## 7. 小结

合并是一项带条件的决定。保留身份、行情时点、接收时点和缺档理由，比生成一条看似完整的“当前盘口”更利于后续解释。

## 8. 参考

- [QuantDash SDK 0.1.0快照与盘口结构](https://pypi.org/project/quantdash/0.1.0/)
