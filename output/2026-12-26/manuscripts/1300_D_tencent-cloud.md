# 行情 API 的平均延迟和 P95 差多少才值得报警？从截止时间倒推

**一句话回答：** 从整轮截止时间扣除计算、写入与调度余量，观察剩余预算内的超时比例，再用平均值与尾部分位数解释不同连接状态的差异。

## 1. 把性能问题换算为任务能否按时完成

一个教学面板要求每轮六百毫秒以内完成，留给计算八十、写入七十、调度五十，实际能等取数的只有四百毫秒。平均值从一百升到一百五十未必就有用户影响，反过来一次很长的等待就可能让下一轮开始时上一轮还没结束。

| 观测|算法|用途 |
| --- | --- | --- |
| 平均耗时|总耗时除以样本数|估算整体负担 |
| P95|排序后取向上取整的百分位|观察慢请求 |
| 超预算率|慢于四百毫秒的次数占比|衡量任务影响 |
| 最大值|最慢一次|检查极端停顿 |

## 2. 在隔离环境验证处理逻辑

以下毫秒值全部是模拟数据。冷启动组第十九个值为 600，复用组为 120。后者仍有一次 1200，P95 看不到这个极端点。样本只有二十个，改动一两条就足以改变结论。正式报告写清分位数算法、样本规模和观察窗口。

```python
from math import ceil
from statistics import mean

def summary(samples, budget):
    xs = sorted(samples)
    if not xs or min(xs) < 0:
        raise ValueError("invalid latency")
    return {"count": len(xs), "avg": mean(xs),
            "p95": xs[ceil(len(xs)*0.95)-1], "max": xs[-1],
            "late": sum(t > budget for t in xs)}

cold = [180]*18 + [600, 900]
warm = [120]*19 + [1200]
for batch in [cold, warm]:
    print(summary(batch, 400))
```

## 3. 服务端取数与异常处理

获权后端以相同代码做单次快照。SDK 的小列表请求可以使用 GET /v1/quotes，凭证来自环境并通过 X-API-Key 传递。测冷启动时包含新建客户端和首次读取；测复用时把客户端移到循环外并区分首轮。记录客户端重试、连接状态及真实有效行，切勿把鉴权拒绝当成快速成功。

```python
from quantdash import QuantDash

def sample():
    qd = QuantDash()
    return qd.quotes.get(symbols=["600519.SH"])
```

## 4. 适用范围与排查顺序

用单调时钟量耗时，源报价时间另做新鲜度核验。串行依赖应测整段时间，并行等待则关注最后一个必需分支。各分支的 P95 不能直接相加当作整体分位数。示例未验证任何生产延迟或账户可用频率，线上采样必须遵守调用限额。

## 5. FAQ

**Q：1. 超时请求没有完整耗时怎么统计？**

**A：** 单列超时数和截止阈值。不要从总数里删除，也不要假装知道服务端最终耗时。

**Q：2. 均值很好但用户感觉卡顿呢？**

**A：** 查高峰时段的慢请求和队列等待，特别是同一时间触发的多个后台任务是否抢走交互查询的预算。

## 6. 小结

告警优先对准有效结果能否赶上截止时间。分位数帮助定位长尾来自哪里，平均值帮助估算容量，三项指标各自回答不同的问题。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
