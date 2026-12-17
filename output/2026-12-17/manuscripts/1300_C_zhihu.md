# 报价没动，是市场没动，还是你看到的那条记录已经旧了？

**一句话回答：** 价格相同不能证明记录没更新，接口很快返回也不能证明价格足够新；你需要同时看标的身份、记录时间、观察时刻与交易时段。

## 1. 屏幕上的同一个数字，可能对应不同情况

第一种情况是价格仍然相同，但报价标签已经前进；第二种情况是价格和标签都没动；第三种情况是你请求得很快，收到的却是较早那条记录。这三种现象在只展示“最新价”的小工具里，看上去完全一样。

因此，不妨让观察表多显示三个信息：这次调用等待多久、记录标注什么时间、同股标签是否比上一轮更新。这样即使暂时不知道原因，也能准确说清自己观察到了什么，不必立刻猜测缓存或服务中断。

QuantDash SDK 0.1.0把快照的`timestamp`按毫秒处理。这里使用这个已核实的字段契约，讨论客户端如何解释记录；它不证明所有市场有同样的刷新节奏，也不把标签定义成逐笔成交的交易所事件时间。

## 2. 为什么“响应30毫秒”不是“行情只晚30毫秒”

客户端调用耗时包含传输、处理以及可能的重试等待。行情本身还带有取数和更新时间。你用秒表测的是一次应用调用，用报价标签计算的是相对本机墙钟的记录年龄，二者没有理由必须相等。

而且本机墙钟可能有误差。若服务标签比本机时间晚，得到负年龄，不能把它改成0并展示“零延迟”；应把钟差和时间单位列为待查。计算调用耗时应使用单调时钟，它不适合直接拿来减Unix时间戳。

| 观察组合 | 能说什么 | 不能直接断定什么 |
| --- | --- | --- |
| 同价、标签推进 | 记录标签已更新 | 这段期间没有任何交易 |
| 同价、标签不动 | 两次观察标签相同 | 服务故障或一定命中缓存 |
| 响应很快、记录很旧 | 调用快而数据年龄大 | 满足实时任务要求 |
| 休市后标签不动 | 需要按时段解释 | 盘中更新承诺被违反 |

## 3. 用四个离线观察练习判断

下面的时间和价格是合成值，不是接口性能结果。程序不取行情，只把同一个股票的连续观察转换为可解释标签。15秒阈值是示例的本地规则，不是服务标准。

```python
from datetime import datetime
from zoneinfo import ZoneInfo

class Observer:
    def __init__(self):
        self.last = {}

    def add(self, symbol, timestamp_ms, price, now_ms, session, rtt_ms):
        if (not isinstance(timestamp_ms, int) or isinstance(timestamp_ms, bool)
                or timestamp_ms <= 0):
            raise ValueError("时间标签必须为毫秒整数")
        previous = self.last.get(symbol)
        age = now_ms - timestamp_ms
        if previous is None:
            progress = "首条"
        elif timestamp_ms > previous[0]:
            progress = "前进"
        elif timestamp_ms == previous[0]:
            progress = "相同"
        else:
            progress = "回退"
        if age < -1000:
            verdict = "核对钟差或契约"
        elif progress == "回退":
            verdict = "时间标签回退"
        elif not session:
            verdict = "时段外单独解释"
        elif age > 15000:
            verdict = "超过本地年龄阈值"
        else:
            verdict = "在本地年龄阈值内"
        if age >= -1000 and progress != "回退":
            self.last[symbol] = (timestamp_ms, price)
        return {"symbol": symbol, "price": price, "tag_progress": progress,
                "same_price": previous is not None and previous[1] == price,
                "age_ms": age, "call_rtt_ms": rtt_ms, "verdict": verdict,
                "tag_time": datetime.fromtimestamp(timestamp_ms / 1000,
                    ZoneInfo("Asia/Shanghai")).isoformat()}

observer = Observer()
t = 1796112000000
cases = [(t, t + 1000, True, 80), (t + 3000, t + 4000, True, 60),
         (t + 3000, t + 30000, True, 20), (t + 3000, t + 30000, False, 20)]
results = [observer.add("600519.SH", tag, 100.0, now, session, rtt)
           for tag, now, session, rtt in cases]
assert results[1]["same_price"] and results[1]["tag_progress"] == "前进"
assert results[2]["verdict"] == "超过本地年龄阈值"
assert results[3]["verdict"] == "时段外单独解释"
for result in results:
    print(result)
```

第三行设定的调用比前两行快，但记录更旧。这个反例恰好说明，展示一个请求耗时数字无法替代数据验收。第二行同价却推进了标签，也说明价格不动本身不是缓存故障的证据。

## 4. 轮询间隔不是供应方刷新间隔

你的程序每秒请求一次，只能说明客户端的采样安排。资料中的近似刷新描述即使存在，也不自动成为端到端时效承诺；并且更新节奏、账号权限、市场时段与响应内容仍需分别核实。

如果希望观察真实运行，应保存一段连续记录，同时记录失败和没有推进的次数，而不是只截取最快的一次。别忘了SDK可能有重试，应用测到的耗时会包含这些等待；也别让本地缓存返回被误标成新的网络请求。

正式的盘中规则还需要可靠交易日历和开闭市判断。午休或节假日不应机械套用“几秒不动即故障”。示例故意把时段作为输入，表示它必须由调用者提供可信依据，不能靠电脑上的星期数字猜测。

## 5. FAQ：常见问题

**Q：1. 时间戳推进，是否证明价格来自刚发生的一笔交易？**

**A：** 不足以证明。它首先是接口提供的时间标签，是否对应交易所事件、取数批次或其他时点，需要另查字段定义；不要自行升级其含义。

**Q：2. 本地时间不准时，还能计算行情年龄吗？**

**A：** 可以得到一个带钟差的观察值，但结论要保留这一限制。出现明显负年龄或跳变时，先排查时钟与单位，不强行裁成漂亮的0。

**Q：3. 文章里的15秒可以直接当报警阈值吗？**

**A：** 它只是合成示例的选择。实际阈值取决于任务需要、时段、时钟可信度和数据说明，不构成产品保证，也不是一次性能实测。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

## 6. 小结

观察表应该允许你说“调用很快，但这条记录按本地时钟看比较旧”，也应该允许“价格没变，但标签更新了”。把这两句话说清，比直接给数据贴“实时”标签更有用。

## 7. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
