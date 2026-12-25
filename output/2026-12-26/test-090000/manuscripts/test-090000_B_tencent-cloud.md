# 行情扫描进程一直在线，如何发现它从没跑完过一轮？

**一句话回答：** 分别记录进程心跳、成功取数和完成计算的时刻，再把轮次编号带到产物中，才能发现只更新心跳却一直交不出结果的任务。

## 1. 把监控点放到真正完成的位置

一个服务的定时线程每五秒更新存活时间，计算线程却可能在第一次读取后就等锁。若两个线程共用一个 last_ok，运维看到的一直是绿色。给每个任务分配单调递增的轮次，在取数通过业务校验后记一次，在计算结果可靠写入后再记一次。失败路径只更新失败计数。

| 信号|更新时间|可能遗漏的故障 |
| --- | --- | --- |
| beat|进程报告存活|工作线程卡死 |
| received|数据通过检查|后续计算异常 |
| computed|整轮输出完成|产物尚未被消费 |

## 2. 在隔离环境验证处理逻辑

这里用进程内单调秒模拟四个时刻组合。第一行心跳过旧，第二行从未收到有效输入，第三行输入新鲜但结果已超期，最后一行三者都在允许范围。刻意用 None 表示从未成功，避免服务刚启动就把当前时间当成成功时刻。

```python
def diagnose(now, beat, received, computed):
    def old(stamp, threshold):
        return stamp is None or stamp > now or now - stamp > threshold
    if old(beat, 15):
        return "worker"
    if old(received, 45):
        return "feed"
    if old(computed, 90):
        return "calculate"
    return "healthy"

for stamps in [(70, 80, 80), (99, None, None),
               (99, 96, 5), (98, 95, 94)]:
    print(stamps, diagnose(100, *stamps))
```

## 3. 服务端取数与异常处理

后端示例尝试读取一个授权标的。对 last_price、prev_close 及毫秒 timestamp 完成有效性检查后才能登记本次接收。多标的任务应校验本轮预期集合，单条成功不能替代整轮完成。源时间另存，避免不断读到同一份旧报价却仍然显示新鲜。

```python
from quantdash import QuantDash

def snapshot(symbol="600519.SH"):
    qd = QuantDash()
    df = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if df.empty:
        raise LookupError(symbol)
    part = df.loc[df["symbol"] == symbol, ["timestamp", "last_price", "prev_close"]]
    if len(part) != 1 or part.isna().any().any():
        raise ValueError("ambiguous or incomplete quote")
    return part.to_dict("records")[0]
```

## 4. 适用范围与排查顺序

演示阈值仅适用于这个模拟节奏。按空闲期、正常扫描的高分位耗时和可接受延迟设上线门槛，启动宽限要有截止时间。跨主机不能直接比较进程单调时钟，改由监控端记录接收时刻并核对轮次。停市时将行情新鲜度与进程健康分开。

## 5. FAQ

**Q：1. 如果没有股票触发提醒，这轮算完成吗？**

**A：** 有效名单全部计算完且写出零命中记录就算完成。命中数量和任务是否成功必须分成两列。

**Q：2. 为什么先报取数，再报计算？**

**A：** 下游可能因上游故障而一起过期。先标出最早的断点，保留其他信号，便于恢复后确认积压是否消退。

## 6. 小结

让值班人员能直接回答最后完成的轮次、卡住的阶段和距今时长。再用暂停工作线程、模拟超时和阻塞写入分别验证告警是否落在对的位置。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
