# 多个行情任务抢配额时，怎样给交互查询保留容量？

**一句话回答：** 把交互与补数分成两个队列，共用一个总预算，每个调度周期先保障少量交互容量，再让补数借用空闲部分。

## 1. 先确定一个预算单位指什么

后台一次补数可能涉及上百只代码，用户打开详情页只要一只。若两个动作各记为一次，就会低估自动分块的开销。真实系统按服务方的计量规则把工作换算为成本，在出站位置核销。队列任务数、网络请求次数和数据库写入次数应分别观察。

| 计数|发生位置|用途 |
| --- | --- | --- |
| 入队数|接收任务|测需求 |
| 预算消耗|实际出站|控制峰值 |
| 重试量|异常处理|追踪放大 |
| 写入行数|存储端|检查有效产出 |

## 2. 在隔离环境验证处理逻辑

合成调度器每轮四个单位，启动时有十六个补数项，随后三轮各来一个交互项。关闭保留时，交互项在编号为 4 的第五轮才一起获得服务；开启后它们能各自在到达轮执行。返回的第二项保存双队列积压，便于比较最后一项补数被推迟了多久。

```python
from collections import deque

def schedule(reserve):
    queues = {"ui": deque(), "backfill": deque([0]*16)}
    waits, backlog = [], []
    for tick in range(6):
        if tick in (1, 2, 3):
            queues["ui"].append(tick)
        budget = 4
        if reserve and queues["ui"]:
            waits.append(tick - queues["ui"].popleft())
            budget -= 1
        while queues["backfill"] and budget:
            queues["backfill"].popleft()
            budget -= 1
        while queues["ui"] and budget:
            waits.append(tick - queues["ui"].popleft())
            budget -= 1
        backlog.append((len(queues["ui"]), len(queues["backfill"])))
    return waits, backlog

print(schedule(False))
print(schedule(True))
```

## 3. 服务端取数与异常处理

获权后端要对照实际分块核算。下例向两只标的请求三十根日线，取回后检查缺失或空表。扩展到更大清单时，SDK 可能并发发送多批请求；若只能控制调用入口，应限制每次清单长度和并行数，预留重试成本，并核对出站计数。

```python
from quantdash import QuantDash

def history():
    names = ["600519.SH", "000001.SZ"]
    frames = QuantDash().klines.batch(names, period="1d", count=30,
                                      adjust="none", to_dataframe=True)
    missing = [s for s in names if s not in frames or frames[s].empty]
    return frames, missing
```

## 4. 适用范围与排查顺序

模拟每项等价不代表真实计费。分布式部署需要共享预算或事先分配节点份额，避免每个进程都拿到完整上限。保留容量只调整优先级，不增加授权；遇到服务端限流应按要求等待并收缩任务量，不使用多个密钥绕行。

## 5. FAQ

**Q：1. 交互请求持续很多会不会饿死补数？**

**A：** 给两边都设最小服务份额和最长等待告警。当合计需求超过长期容量时，必须削峰或减少非必要工作。

**Q：2. 失败重试放回队首吗？**

**A：** 先判断错误能否恢复，再按截止时间和退避规则重新排队。反复失败的任务进入单独的排查清单。

## 6. 小结

对比策略时同时看交互等待和补数清空时间。前者改善而后者长期积压，就需要重新估算每轮真实可用的预算。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
