# 报价价格没变，数据也没变吗：分开记录RTT、行情龄与时间戳推进

**一句话回答：** 请求快不等于报价新，价格没变也不等于快照停止更新；应把请求RTT、报价时间戳及其相对观察时刻的年龄分开记录。

## 1. 三个时钟问题，不能合成一个“延迟”

一次请求30毫秒返回，里面的报价可能已经停留数分钟。反过来，两次价格相同，但第二次的行情时间戳向前推进，可能只是这段时间价格没有变化。只看价格或只测网络耗时，都不能完整描述观察状态。

QuantDash SDK 0.1.0的快照记录含`timestamp`，源码转换时按毫秒解释。它是接口提供的记录时间标签，不应被自动解释成逐笔交易所事件时刻或完整链路耗时。客户端可以检查标签是否推进，却不能仅凭它承诺更细的数据来源延迟。

| 指标 | 取值方法 | 可以回答的问题 |
| --- | --- | --- |
| 请求RTT | 请求前后`perf_counter`差值 | 这次客户端调用用了多久 |
| 记录年龄 | 观察墙钟毫秒减报价`timestamp` | 按这两个时钟看，记录距观察有多久 |
| 时间戳推进 | 当前标签与同股上一标签比较 | 记录标签前进、重复还是回退 |
| 价格变化 | 当前价格与上一价格比较 | 价格数值是否改变 |

墙钟可能被校时，单调时钟不能与Unix行情时间直接相减。RTT使用单调时钟；行情龄使用同一时标的Unix毫秒。服务端和本地机器若存在钟差，所谓“年龄”也只能是带钟差的不确定估计。

## 2. 明确本地验收阈值

下面把`max_age_ms`设为10秒、未来容差设为1秒，二者都是演示用本地规则，不是产品SLA，也不表示服务一定以某个周期刷新。正式任务应结合所需时效、交易时段和机器校时情况，自行定义阈值并记录版本。

交易日和交易时段应来自你已有的可靠日历。工作日不一定交易，午休和收盘后也不适合一直用盘中推进规则判断故障。例子把`in_session`作为明确输入，拒绝用一个简单“周一到周五”判断替代交易日历。

## 3. 完整的离线状态检查

程序对每只股票保留独立上次时间戳，不会将A股票的记录拿来比较B股票。以下价格、时间和时段全部为合成输入；它演示判定规则，不表示真实接口性能。

```python
from math import isfinite
from time import perf_counter

class QuoteClock:
    def __init__(self, max_age_ms=10_000, future_tolerance_ms=1_000):
        self.max_age_ms = max_age_ms
        self.future_tolerance_ms = future_tolerance_ms
        self.previous = {}

    def inspect(self, row, observed_ms, rtt_ms, in_session):
        symbol, ts = row.get("symbol"), row.get("timestamp")
        price = row.get("last_price")
        if not isinstance(symbol, str) or not symbol:
            raise ValueError("缺少标的身份")
        if isinstance(ts, bool) or not isinstance(ts, int) or ts <= 0:
            return {"symbol": symbol, "state": "bad_timestamp"}
        if (isinstance(price, bool) or not isinstance(price, (int, float))
                or not isfinite(price) or price <= 0):
            return {"symbol": symbol, "state": "bad_price"}
        age = observed_ms - ts
        old = self.previous.get(symbol)
        motion = "first" if old is None else (
            "advanced" if ts > old[0] else "unchanged" if ts == old[0] else "regressed")
        same_price = old is not None and price == old[1]
        if age < -self.future_tolerance_ms:
            state = "future_clock_or_contract"
        elif motion == "regressed":
            state = "timestamp_regressed"
        elif not in_session:
            state = "outside_session_review"
        elif age > self.max_age_ms:
            state = "stale_by_local_rule"
        else:
            state = "within_local_age_rule"
        # 回退和未来记录不推进可信基准；原始响应应另行留档。
        if state not in ("future_clock_or_contract", "timestamp_regressed"):
            self.previous[symbol] = (ts, price)
        return {"symbol": symbol, "state": state, "age_ms": age,
                "rtt_ms": rtt_ms, "motion": motion, "same_price": same_price}

def timed_call(fetch):
    start = perf_counter()
    rows = fetch()
    return rows, (perf_counter() - start) * 1000

monitor = QuoteClock()
t0 = 1796112000000
symbol = "600519.SH"
first = {"symbol": symbol, "last_price": 100.0, "timestamp": t0}
second = {**first, "timestamp": t0 + 3000}
r1 = monitor.inspect(first, t0 + 500, 20.0, True)
r2 = monitor.inspect(second, t0 + 3500, 18.0, True)
r3 = monitor.inspect(second, t0 + 20_000, 15.0, True)
r4 = monitor.inspect(second, t0 + 20_000, 15.0, False)
assert r2["same_price"] and r2["motion"] == "advanced"
assert r3["state"] == "stale_by_local_rule" and r3["rtt_ms"] == 15.0
assert r4["state"] == "outside_session_review"
for result in (r1, r2, r3, r4):
    print(result)
```

这里第二条记录价格未变，但时间戳推进；第三次请求设定为更快，却仍因报价年龄超阈值被标记。第四次把同样记录放到休市情境，得到的是“时段外待解释”，而不是自动宣布行情服务故障。

## 4. 连接真实调用时该记录什么

已有授权环境可以把`qd.quotes.get(symbols=[symbol])`包装成`timed_call`的函数参数。若SDK开启重试，测到的RTT还包含重试等待；要分析单次网络尝试，应单独设计采样，不能把应用调用RTT偷换成纯网络往返。

记录请求开始和结束墙钟、单调耗时、服务返回的原始毫秒值、交易时段判断来源及本地阈值。展示时可以转换为上海时间，但原始整数仍应保留，避免字符串转时区时丢失精度或误用服务器默认时区。

遇到明显异常的年龄，先检查时间单位、机器校时和数据契约，再看标签是否反复回退。不能把10位秒值静默乘1000“修正”，因为那是在猜另一份契约；应把单位异常明确列入排查记录。

## 5. 刷新频率与观察结果怎么解释

刷新频率描述、接口快照标签的推进、客户端轮询间隔和端到端时效是不同量。即使资料给出某个近似刷新周期，也不代表每次轮询必有新值，更不能把它转写为所有市场和时段的服务保证。

一次合成夹具也不证明真实服务达到15毫秒。本例的`rtt_ms`是手动给定，目的只是验证程序不会把“快”误当“新”。实际统计应保留采样分布、成功与失败次数和时段，不能只挑一个最小值发布。

## 6. FAQ：常见问题

**Q：1. 两次价格一样，是不是取到了缓存？**

**A：** 仅凭价格无法判断。应检查同股时间戳是否推进，并结合记录年龄、时段和客户端缓存设置；同价可以是正常市场状态。

**Q：2. 报价时间比本机时间还晚，直接把年龄设0可以吗？**

**A：** 不建议。先保留负年龄及其幅度，核对钟差、单位和来源。强行改0会把时钟异常伪装成非常新鲜的数据。

**Q：3. 收盘后的记录为什么不继续要求每几秒更新？**

**A：** 盘中变化规则不适合直接应用于休市。是否应更新及更新到什么时间，需要独立时段契约；工作日判断也不能替代交易日历。

## 7. 小结

用单调时钟测调用耗时，用Unix毫秒检查记录年龄，再按同一标的判断标签推进。保留时段与钟差边界，才能对“快”“新”和“同价”作出有限而准确的解释。

## 8. 参考

- [QuantDash SDK 0.1.0快照与时间字段](https://pypi.org/project/quantdash/0.1.0/)
