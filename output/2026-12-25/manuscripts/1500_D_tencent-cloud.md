# 盘中告警风暴治理：按规则和时间窗聚合可追溯事件摘要

**一句话回答：** 把告警产生与消息展示分开，在固定窗口按规则合并普通事件，同时保存全部原事件编号；高优先级条件单独处理，而不是吞掉重要事件。

## 1. 先定义可追溯的事件

多个标的同时跨过观察线时，用户可能收到几十条推送。把整分钟的价格简单求平均无法表达“多少只股票实际触发了什么规则”。合理的摘要应说明分组依据、首尾事件时间、事件与唯一标的数量，以及可以返回原事件的编号。高优先级的判定由已审核的规则设置，不由模型随意判断。

QuantDash 提供标的快照及报价时间字段；关于事件聚合、队列与消息发送规则均为业务代码，并非数据服务自动提供消息风暴治理。以事件时间计算窗口，接收时间用于诊断乱序和延迟。

## 2. 设计一分钟窗口的离线示例

| 字段 | 描述 |
| --- | --- |
| event_id | 唯一事件标识 |
| ts | 已验证行情秒时间戳 |
| rule | 用户定义规则编号 |
| symbol | 完整代码 |
| priority | normal 或 high |

构造30条普通事件，另加一条高优先事件，目标是合并为一条摘要和一条单独提醒。示例只有内存处理，不发送网络消息。

```python
from collections import defaultdict
def summarize(events,window=60):
    if window<=0: raise ValueError("bad window")
    groups=defaultdict(list); urgent=[]; seen=set()
    for e in sorted(events,key=lambda r:(r["ts"],r["id"])):
        if e["id"] in seen: continue
        seen.add(e["id"])
        if e["priority"]=="high":
            urgent.append(e); continue
        groups[(e["rule"],e["ts"]//window)].append(e)
    out=[]
    for (rule,bucket),items in sorted(groups.items()):
        out.append(dict(rule=rule,bucket=bucket,count=len(items),
                        symbols=len({i["symbol"] for i in items}),
                        earliest=items[0]["ts"],latest=items[-1]["ts"],
                        representative=items[0]["id"],
                        ids=[i["id"] for i in items]))
    return out,urgent
demo=[dict(id=f"e{i}",ts=120+i,symbol=f"DEMO{i%5}.SZ",
           rule="r1",priority="normal") for i in range(30)]
demo.append(dict(id="urgent-1",ts=145,symbol="DEMO9.SZ",rule="r2",priority="high"))
summary,urgent=summarize(demo)
assert len(summary)==1 and summary[0]["count"]==30
assert summary[0]["symbols"]==5 and len(summary[0]["ids"])==30
assert len(urgent)==1 and urgent[0]["id"]=="urgent-1"
print(summary,urgent)
```

如果改成跨两个窗口，应出现两组而非强行合并。实际存储前检查id冲突的内容是否一致，重复id且不同内容应报告；持久化和限流不能用内存set代替。实时聚合需要明确关闭窗口时间及迟到事件的修订方式；已发送窗口变更不悄悄重复发送。

## 3. 行情接口只提供必要输入

```python
from quantdash import QuantDash
qd=QuantDash()
df=qd.quotes.get(symbols=["600519.SH","000001.SZ"],to_dataframe=True)
needed=["symbol","last_price","prev_close","timestamp"]
if df.empty or not set(needed)<=set(df.columns):
    raise ValueError("无可用快照")
print(df[needed])
```

安装SDK并配置个人Key，在获权环境中运行。按symbol校验重复值、时效、prev_close为非零有效数、报价单位；timestamp毫秒转换为完整事件时间，不能使用任务启动时间替代。阈值逻辑还应考虑未结束交易时段和采样断档。接口权限和历史覆盖以实际账户为准，快照不代表成交。消息层需对每个目标保存真实回执、未知状态不得盲重试，正文不给出任何密钥或机器人地址。

## 4. FAQ

**Q：1. 普通事件摘要可以只保存代表编号吗？**

**A：** 不可丢弃明细，摘要链接与原事件编号必须能够追溯全部记录。

**Q：2. 高优先级绕过摘要是否不需限流？**

**A：** 仍需保留独立的诊断、回执与已授权的发送约束，避免高优先级本身成为噪声。

**Q：3. 合并30条消息后能说明平台更快吗？**

**A：** 不代表端到端性能，合成测试仅检验计数、分组与优先绕过行为。

## 5. 小结

普通事件按窗口与规则压缩展示，急迫事件有明确独立路径，原始记录和投递状态持续保存。先固定合成夹具后才接入真实行情。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
