# 盘口和最新价差几秒还能放一起吗？先定义你的使用条件

**一句话回答：** “多久不能拼”应由你的任务定义，接口不会替你给出统一答案；时间差、报价年龄和五档结构至少要一起看。

## 1. 相隔一秒和同一秒，不是全部问题

即便快照与盘口只差一秒，如果它们都已很旧，就不适合被标为当前市场状态；反过来，一个成交很稀疏的证券时间戳偏旧，也不必然说明接口故障。需要先说清楚这条数据要支持何种决策，才能解释阈值。看板展示可以容忍的差异，不能自动搬到高频成交研究。

同一进程里先后调用两个方法，也没有建立原子快照。它只说明请求安排相邻，不能重建两次响应之间发生了什么。正确输出应该保留两份观测，并附上为什么可以组合或为什么暂不组合的判定。

## 2. 把“时间差小”拆成几个条件

服务端timestamp与本地收到响应的时间有不同职责。前者描述数据中的时点，后者用于记录本次采样，二者差值还依赖机器时钟是否可信。测请求耗时另用单调时钟，不把它与Unix毫秒混算。两个接口都要各自登记接收时间，等最后一个结束再统一写时间会掩盖先到响应的等待。

| 条件 | 不通过时怎样表述 |
| --- | --- |
| 完整证券代码一致 | 标的不同，不连接 |
| 两个行情时点足够接近 | 超过本任务阈值，不当同一组 |
| 每条在接收时仍可用 | 已陈旧或时钟待核 |
| 买卖数组方向和配对成立 | 结构不完整，保留原响应 |
| 买一卖一关系可解释 | 交叉等异常单独诊断 |

## 3. 用反例检验合并条件

以下仅为人工示例，3000ms差和5000ms年龄是为了说明判断边界，不是官方延迟承诺。它既测试阈值边界，也测试少一个卖档，不会为了生成完整一行而填入价格或数量。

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

得到accepted时仍应叫“满足本任务条件的组合”，不应叫“交易所同一瞬间的完整订单簿”。本例严格要求五档，因为该任务的后续指标依赖五档；其他任务可以接受部分档位，但必须单独命名和验收，不能悄悄复用完整五档指标。

## 4. 换成真实响应，哪些字段不能丢

QuantDash快照默认是列表，盘口按单标的返回带价量数组的对象。读者可使用自己的权限环境接入，分别保留证券、原timestamp和本地接收时刻，再调用上节函数。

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

并发调用可能减少等待，却不会消除市场异步。并发后仍要把每个响应的到达时间分开，异常和空返回也要保留。如果本地时钟跳变，年龄指标不可信，应让该轮退出时间资格判断，而不是把负数年龄剪成零。

## 5. 缺档和陈旧不能直接变成市场故事

卖档少，不意味着有人撤单，更不意味着某种主力操作。可能存在可见价位本就较少、字段不完整、解析问题等不同情况；时间戳较旧也可能来自会话结束或不活跃交易。没有逐笔与更完整的证据，应把它们留作观测和排除理由。

报告可以列本轮通过多少、因错时排除多少、因缺档排除多少，并附阈值及会话定义。调整阈值后样本资格会变化，这属于敏感性分析，不是证明供应商延迟改善。五档数据不提供自己的委托排队信息，无法保证按显示价格成交。

两条时间相近不代表完全同步，更不代表本地阈值就是服务端延迟承诺。

## 6. FAQ

**Q：1. 如果把请求改成并行，还要检查时间差吗？**

**A：** 要。并行只是缩短客户端等待，服务端两类观测仍可能不同时更新，必须检查各自timestamp。

**Q：2. 收盘后年龄都很大，应判定服务坏了吗？**

**A：** 不能。先看交易会话和任务目的，最后有效观测可能合法，只是不适合继续作为盘中即时输入。

**Q：3. 只需要前三档，可以忽略后两档吗？**

**A：** 可以设计三档任务，但要有独立指标名称、结构验收和限制，不能把部分深度称为完整五档结果。

## 7. 小结

时间阈值是一种可解释的应用选择。让合并结果带着原观测和排除原因，才不会用表格整齐掩盖市场信息不同步。

## 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
