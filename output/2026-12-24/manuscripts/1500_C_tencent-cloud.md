# 云函数行情任务何时拆队列：分阶段计时、余量判断与未知写入对账

**一句话回答：** 当剩余执行时间难以覆盖取数、校验、写入及安全余量时，交接尚未开始的固定任务；已经进入不确定写入的任务先对账，不能直接当失败重跑。

## 1. 先找出真正占时间的阶段

云函数跑行情下载，不只是一次HTTP请求。还有环境启动、认证、批量分块、返回校验、序列化和存储提交；即使行情很快，写入或冷启动也可能吃掉执行时限。只统计总时长，很难知道应该减小批次还是更换执行方式。

应分别记录启动、取数、校验、写入和总用时，建立适用工作负载下的保守估计。本文不提供某个云函数产品的超时上限、队列容量或性能数据，时间数字全部是人工预算，不是实测。

## 2. 把执行预算与数据合同一起保存

| 维度 | 记录内容 | 判断作用 |
| --- | --- | --- |
| 固定任务 | 标的、周期、复权、截止范围 | 交接不改题 |
| 阶段预算 | 取数、校验、写入、余量 | 判断是否开始 |
| 存储状态 | 未开始、写入中、完成 | 区分可交接与待对账 |
| 队列回执 | 是否确认入队、幂等标识 | 防消息丢失或重复 |
| 真实计时 | 各阶段实际耗时 | 更新后续预算 |

估计不能当硬保证，长尾请求可能超出。真实环境还需给网络与存储设置超时，并在不可中断的操作前检查剩余预算，不能只检查函数入口一次。

## 3. 安全交接与未知结果的完整分支

下面是队列交接决策的离线核心，不接真实队列。phase变化在正式部署必须持久化，示例内存字典只是便于看见控制流程。

```python
import time

def decide(state, remaining_s, estimates):
    if state["phase"] == "completed":
        return "reuse_result"
    if state["phase"] in {"writing", "queuing"}:
        return "reconcile_persistent_result"
    if state["phase"] == "queued":
        return "already_queued"
    if state["phase"] != "pending":
        raise ValueError("unknown state")
    if remaining_s < sum(estimates.values()):
        return "handoff_unstarted"
    return "start_work"

def measured(metrics, stage, function):
    started = time.monotonic()
    try:
        return function()
    finally:
        metrics.append({"stage":stage, "elapsed_s":time.monotonic()-started})

def perform(job, state, remaining_s, estimates, fetch, validate, save, enqueue):
    decision = decide(state,remaining_s,estimates)
    metrics = []
    if decision == "handoff_unstarted":
        state["phase"] = "queuing"  # persist before an uncertain external action
        receipt = enqueue(job)
        if not receipt:
            return {"status":"reconcile_queue", "metrics":metrics}
        state.update(phase="queued",queue_receipt=receipt)
        return {"status":"queued", "metrics":metrics}
    if decision != "start_work":
        return {"status":decision, "metrics":metrics}
    data = measured(metrics,"fetch",lambda:fetch(job))
    measured(metrics,"validate",lambda:validate(job,data))
    state["phase"] = "writing"  # real deployment must persist atomically
    receipt = measured(metrics,"write",lambda:save(job,data))
    if not receipt:
        return {"status":"reconcile_storage", "metrics":metrics}
    state.update(phase="completed",storage_receipt=receipt)
    return {"status":"completed", "metrics":metrics}

job = {"id":"synthetic_batch_01", "symbols":["S1.SH"],
       "period":"1d","adjust":"none","cutoff_ms":1767225600000}
estimates = {"fetch_s":3,"validate_s":1,"write_s":2,"margin_s":2}
queued, fetched = [], []
def enqueue(job):
    queued.append(dict(job))
    return "synthetic_receipt"
state = {"phase":"pending"}
result = perform(job,state,3,estimates,
                 lambda j:fetched.append(j),lambda j,d:None,
                 lambda j,d:"saved",enqueue)
assert result["status"] == "queued" and not fetched and len(queued) == 1
assert decide({"phase":"writing"},100,estimates) == "reconcile_persistent_result"
assert decide({"phase":"completed"},3,estimates) == "reuse_result"
```

人工例子只剩3秒而预算需8秒，尚未取数就交接；写入中则要求查存储，不重复开始。measured函数可以记录实际阶段耗时，但本文没有执行。state写入与队列发送之间的可靠性，需要事务发件箱、幂等消费或真实服务提供的合同，不能靠一行字典赋值解决。

## 4. SDK批量读取不等于一次请求全部成功

独立接入示例如下，需要真实授权配置。

```python
from quantdash import QuantDash
qd = QuantDash(max_retries=0)
frames = qd.klines.batch(["600519.SH", "000001.SZ"], period="1d", count=30,
                          adjust="none", to_dataframe=True,
                          max_workers=1, batch_size=2)
print({symbol:len(frame) for symbol,frame in frames.items()})
```

返回为代码到DataFrame的映射，必须核对缺失代码和空结果；内部可能分块并部分成功。max_workers与batch_size是客户端控制项，不代表云平台会按某个固定时长完成。还要把SDK重试、业务重试与队列重投分别计量，不把本地调用次数当全部HTTP次数。

## 5. 拆队列之前先定义恢复规则

消费端应领取一个固定任务版本，校验后写入唯一键，并把完成状态与数据一致地提交。若写入成功但确认丢失，恢复时先查结果；若入队确认丢失，也应核对消息或幂等标识，不能在另一个worker里重新生成范围。

当前账户历史范围、市场覆盖和具体云服务执行限制都要另核。本文不代表固定一年回溯保证，也不是完整队列平台实现。它解决的是“还有没有足够预算安全开始”和“未知结果该去哪里对账”两个可明确的问题。

## 6. FAQ

**Q：1. 行情接口快，为什么仍需要队列？**

**A：** 冷启动、校验、存储和重试可能占主要时间，需看完整阶段预算及任务规模，不能只看接口平均延迟。

**Q：2. 快超时就把所有任务重新入队可以吗？**

**A：** 不能。尚未开始的任务可按合同交接，已进入未知写入的任务应先查询持久结果。

**Q：3. 把margin设大一点能保证不超时吗？**

**A：** 不代表保证。预算是估计，仍需实际计时、操作超时与可靠恢复机制。

## 7. 小结

队列不是对超时的自动解药。先固定任务与恢复合同，再用阶段预算决定是否开始，才能让交接保持可追溯，并避免把未知写入变成重复处理。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
