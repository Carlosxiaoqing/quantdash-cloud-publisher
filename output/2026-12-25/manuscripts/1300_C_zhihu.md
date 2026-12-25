# 自选股来回穿过提醒线，怎么让手机少响几次？

**一句话回答：** 与其把手机静音，不如先明确同一条提醒什么时候允许重新触发：跌回足够远的位置、再穿越时才响。

## 1. 一条线为什么不够

想象观察线为100。价格99.99和100.01交替时，严格按价格条件触发可能在一分钟弹出多次消息。若只设置5分钟冷却，5分钟后价格仍在附近，又可能突然提醒。你真正想观察的也许是“曾经回到较低区域，之后再次上行”，而不是每一秒在那里。

把100定义为上穿线，99.5定义为复位线。如果已经在高区触发过，99.9不复位；重新达到99.5才视作新的待观察周期。现有 QuantDash Alerts 的价格提醒支持穿越间隔、冷却与是否首次命中等设置；复位带属于我们下面设计的额外业务逻辑，并非宣称现成配置具备。

## 2. 看一次可以人工核对的时间序列

用简单布尔状态保存是否允许下一次报警。本例以秒和整数分记价格，避免浮点临界值引入误差。全部为合成快照。

```python
def crossings(rows,rearm):
    ready=False
    hits=[]
    last=None
    for t,cents in rows:
        if last is not None and t<=last: continue
        if last is None or t-last>45:
            ready=cents<10000
        elif cents<=rearm:
            ready=True
        elif cents>=10000 and ready:
            ready=False
            hits.append(t)
        last=t
    return hits

points=[(0,9900),(10,10001),(20,9990),(30,10003),
        (40,9940),(50,10005),(60,10005)]
print(crossings(points,9999),crossings(points,9950))
assert crossings(points,9999)==[10,30,50]
assert crossings(points,9950)==[10,50]
```

| 时间/价格 | 普通复位 | 扩大复位带 |
| --- | --- | --- |
| 10秒 100.01 | 提醒 | 提醒 |
| 20到30秒来回上穿 | 再提醒 | 不响 |
| 40秒 99.40，50秒 100.05 | 再提醒 | 再提醒 |

再加入一段冷却可以限制太密的真实穿越。注意本例没有等待后补发，冷却期间的处理策略必须明确。不能“调整阈值直到历史最赚钱”，这是提醒逻辑的稳定性测试，并非交易模型优化。

## 3. 从价格字段到观察事件

安装 Python SDK 后使用个人授权环境变量，首先看实际快照返回。

```python
from quantdash import QuantDash
qd=QuantDash()
quotes=qd.quotes.get(symbols=["600519.SH"])
for q in quotes:
    print(q["symbol"],q.get("last_price"),q.get("timestamp"))
```

真实程序应用之前确认毫秒时间戳、价格单位及有限值；合成的整数分只在确认价格精度和币种后使用。长时间无更新、盘外数据和不完整标的应进入待核实状态。prev_close 可作解释字段，不应由缺失值计算涨跌比例。不同标的各自保存复位状态，避免A股触发后把B股的下一次提醒屏蔽。现行服务的查询频率、历史深度、平台通知能力需另核，本文未实际向手机发送。

## 4. FAQ

**Q：1. 价格在最高点已经超过观察线，为什么没响？**

**A：** 看初始化和历史状态。只在穿越时触发的规则不能将首条已超线报价写成真实穿越。

**Q：2. 冷却与复位线可以同时使用吗？**

**A：** 可以，在重新满足穿越条件后还要检查距离前次通知的时长。

**Q：3. 这可以防止错过所有异动吗？**

**A：** 不代表连续监控或成交确认，快照之间的价格路径不可知。

## 5. 小结

先用七八个价格模拟最烦人的情况，挑选重复提醒不会出现、真正重新跨线会出现的规则。把这两个结果作为后续上线验收条件。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
