# 股票到价提醒防抖：把冷却时间、重新穿越和滞回拆开

**一句话回答：** 不能只在价格达到条件时发送，要保存上次报价时间、边界穿越状态以及允许再次通知的条件；更稳定的方案是在观察价附近设置人工滞回带。

## 1. 观察线和通知动作分离

例如只关注价格从低于10元走向大于等于10元，这不是买卖指令。报价10.01、9.99、10.02来回变化时，条件每次跨线都会满足；每次都推送会让真正重要的事件被淹没。QuantDash Alerts 现有价格提醒规则具有穿越与 cooldown_seconds 选项，且会拒绝不递增的快照时间。下面的双线滞回是额外本地策略，不把它宣传为工具当前内置的功能。

三个维度不能互相顶替：

| 策略 | 作用 |
| --- | --- |
| 穿越 | 从观察线一侧到另一侧才产生事件 |
| 冷却 | 限制两次允许通知的最短时间 |
| 滞回 | 达到复位线后才允许下一次上穿 |

## 2. 用合成时间线写两个版本

以观察线10.00、复位线9.95、冷却30秒为例。初始价格在观察线下允许触发，若第一次采样已经高于线则仅登记状态。以下代码使用秒为本地演示时间单位，真实 timestamp 需要毫秒转秒。快照间隔需有上限，过久断档不能证明真实穿越。

```python
from decimal import Decimal
def events(samples, reset, cooldown=30):
    armed=None
    last_time=None
    fired=None
    hits=[]
    for time,raw in samples:
        p=Decimal(str(raw))
        if not p.is_finite() or p<=0: continue
        if last_time is not None and time<=last_time: continue
        if last_time is None or time-last_time>60:
            armed=p<Decimal("10")
        elif p<Decimal(reset):
            armed=True
        elif p>=Decimal("10") and armed:
            armed=False
            if fired is None or time-fired>=cooldown:
                hits.append(time); fired=time
        last_time=time
    return hits

samples=list(zip(range(0,81,10),
    ["9.90","10.01","9.99","10.02","9.98","10.03","9.92","10.01","9.99"]))
print(events(samples,"10"),events(samples,"9.95"))
assert events(samples,"10")==[10,50]
assert events(samples,"9.95")==[10,70]
```

第一个版本冷却后会因细小回穿而再次触发，第2版要跌到复位线以下才有资格重触发。若一个有效穿越发生于冷却内，本实现消费该次穿越而非延迟补发；不同业务可以明确选择另一策略。缺数连续多久后重置也应配置。

## 3. 接入真实报价前的检查

```python
from quantdash import QuantDash
qd=QuantDash()
d=qd.quotes.get(symbols=["600519.SH"],to_dataframe=True)
cols=["symbol","last_price","prev_close","timestamp"]
if d.empty or not set(cols).issubset(d.columns): raise ValueError("无法检查快照")
print(d[cols])
```

安装 SDK、配置授权个人 Key。完整守护服务需要对每个 symbol 与规则版本单独保存状态和事件编号，重启后恢复，而不是直接调用上面演示代码的局部变量。核查报价时效、prev_close是否有值、价格口径、交易时间。行情和通知的失败状态分开保存，未知投递结果只查不贸然重发。当前权限、频率及回溯以实际账户为准。

## 4. FAQ

**Q：1. 冷却时间越长是否越好？**

**A：** 不一定，可能压制第二次真实穿越。阈值与重新触发策略取决于观察需求。

**Q：2. 打开工具时已经超过线需要提醒吗？**

**A：** 可以明确配置首次命中通知，但不能把它标作刚刚穿越。

**Q：3. 一次快照经过观察线能否说明实际成交？**

**A：** 不代表成交或订单状态，采样之间发生了什么仍未知。

## 5. 小结

把价格数据时点、触发规则、冷却与消息回执分别保存。用合成序列先确定系统什么时候不应该响，之后再验证真实环境。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
