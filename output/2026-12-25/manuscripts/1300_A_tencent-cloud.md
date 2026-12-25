# 行情告警的多渠道投递：按事件和目标保存独立回执

**一句话回答：** 为同一条价格事件分别保存飞书与企业微信的投递状态；已确认的目标不再发送，只有明确未接收且可重试的目标进入重试队列。

## 1. 先分离行情判断和外部请求

一个价格刷新任务可以同时产生两个消息目标。如果用单个 sent 布尔值代表两边，只要其中一个超时，整个函数重跑就可能把成功的一边也再通知。更麻烦的是，超时不能告诉你消息平台是否已经收到了请求；两种情况要分开建账，而不是按异常统一重发。

QuantDash 快照的 last_price 是报价，prev_close 是参考昨日收盘，timestamp 是行情时间戳（毫秒）。接收端还要保存自己的事件生成时间。下面定义的多渠道状态、重试和幂等键是业务层代码，不代表 SDK 自带跨渠道消息事务。

## 2. 设计持久化记录

| 字段 | 示例用途 |
| --- | --- |
| event_id | 观察规则版本、标的、触发时间生成的稳定标识 |
| channel_id | feishu 或 wecom，实际机器人另以安全配置管理 |
| state | ready/confirmed/retryable/unknown/blocked |
| attempts | 实际提交次数，查询不增加 |
| receipt | 脱敏返回码、平台确认标识 |

真实系统的唯一键为 event_id 与 channel_id 的组合。在发送之前事务式记录提交意图；进程重启发现发送中的状态不能假定还没发送。以下示例只验证选择逻辑，不连接机器人，也不会发通知。

```python
channels = ("feishu", "wecom")
event = "DEMO.SZ:upper:v1:1700000000000"
ledger = {(event, c): {"state":"ready","attempts":0} for c in channels}

def record(c, state):
    row = ledger[(event,c)]
    if row["state"] not in {"ready","retryable"}:
        raise ValueError("该渠道不可提交")
    row["attempts"] += 1
    row["state"] = state

def eligible(limit=2):
    return [c for c in channels
            if ledger[(event,c)]["state"] in {"ready","retryable"}
            and ledger[(event,c)]["attempts"] < limit]

record("feishu","confirmed")
record("wecom","unknown")
assert eligible() == []
# 第二种合成分支：查询获得明确未接收证据。
ledger[(event,"wecom")]["state"] = "retryable"
assert eligible() == ["wecom"]
record("wecom","confirmed")
assert eligible() == []
print(ledger)
```

实际应用不能直接把 unknown 改成 retryable：只有通过平台真实查询或明确可重试的拒绝证据才可推进。保存失败原因与下一次允许时间，限制次数和退避；没有结果查询能力时交人工确认。飞书成功的 HTTP 返回也要匹配该渠道业务结果合同，不能拿企业微信的 JSON 规范去解释。

## 3. 用快照产生合法事件

配置个人 QUANTDASH_API_KEY 后，独立获取数据（需要相应权限）。

```python
from quantdash import QuantDash
qd = QuantDash()
df = qd.quotes.get(symbols=["600519.SH"], to_dataframe=True)
cols = ["symbol","last_price","prev_close","timestamp"]
if df.empty or not set(cols).issubset(df.columns):
    raise ValueError("快照不完整，不生成事件")
print(df[cols])
```

完整系统还要核对标的、价格有限且为正、快照时效与交易会话。具体触发线由用户设置，行情快照不能证明两次采样之间的逐笔路径或委托执行。消息正文只包含用户授权的必要数据，不保存 webhook、密钥或账户细节。配额、历史范围与行情时效以实际权限制约；发送网络与行情接口独立处理。

## 4. FAQ

**Q：1. 两个机器人都失败是否整个事件自动删除？**

**A：** 不应删掉诊断和稳定事件编号；明确拒绝、无权限、超时分别处理。

**Q：2. 更新消息文字是否可以重发同一事件？**

**A：** 应显式形成修订或新通知策略，不用改文字绕过已有目标的成功标记。

**Q：3. 唯一键能否保证平台和接收方恰好一次？**

**A：** 不代表端到端一次送达，平台可能收到请求而本地回执丢失，仍需查证。

## 5. 小结

让每个渠道具有独立状态和失败分类，先存证再调用。测试部分成功、未知、明确拒绝及重启，避免整批重试把一条行情提醒变成多次通知。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
