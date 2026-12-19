# 午休与闭市的行情看板怎样切换请求策略？

**一句话回答：** 午休和闭市可以切换本地请求模式，但交易时段必须有独立配置；刷新间隔是应用规则，不是数据平台的更新频率或套餐承诺。

## 1. 界面刷新不必每次都拉新行情

个人看板在午休反复请求相同市场，可能消耗本来留给盘中的预算。页面时钟继续更新、资料没有变化，往往又让读者误以为报价刚刷新。应该分开页面渲染、发出请求和行情实际观测三种时间。

本文只讨论沪深股票的本地示意时段，不把同一规则套到港股、美股或其他资产。休市日与临时安排需要独立核查，QuantDash快照或日线不是这里的交易日历来源。

## 2. 用模式表达请求目的

盘中模式可以按应用选定间隔读少量自选股；午休模式可只刷新界面、停止本市场快照；闭市模式则保留最后观测及日期。收盘日线是另一个历史任务，不拿快照替代最终收盘，也不在每次屏幕刷新时重复运行。

| 模式 | 本例快照策略 | 必须展示什么 |
| --- | --- | --- |
| active | 允许按本地60秒间隔尝试 | 真实观测时戳与失败状态 |
| lunch | 不发新快照请求 | 午休配置及最后观测 |
| closed | 不继续盘中轮询 | 报告日与价格所属日 |
| calendar_unknown | 暂停自动请求 | 日历配置缺失 |

60秒是示例应用参数，不代表官方数据更新、允许调用频率或免费额度。真实间隔应结合任务用途、账户限制和已核实的资料频率选择。

## 3. 四个离线时钟与假日覆盖

以下采用带时区时间，分别检查11:29、12:00、13:01与15:10。人工日历故意把另一天设为休会，用于验证覆盖优先；它不是对现实假日的声明。

```python
from datetime import datetime, time
from zoneinfo import ZoneInfo
CN = ZoneInfo("Asia/Shanghai")
# 示意配置：真实交易日、临时休会由独立核实资料维护。
CALENDAR = {"2024-01-08":True,"2024-01-09":False}

def policy(moment,calendar):
    if moment.tzinfo is None:
        raise ValueError("时钟必须带时区")
    local = moment.astimezone(CN)
    day = local.date().isoformat()
    if day not in calendar:
        return {"date":day,"mode":"calendar_unknown","request_quotes":False,"daily_candidate":False}
    if not calendar[day]:
        return {"date":day,"mode":"closed","request_quotes":False,"daily_candidate":False}
    clock = local.time().replace(tzinfo=None)
    active = time(9,30)<=clock<time(11,30) or time(13)<=clock<time(15)
    lunch = time(11,30)<=clock<time(13)
    return {"date":day,"mode":"active" if active else "lunch" if lunch else "closed",
            "request_quotes":active,"local_interval_seconds":60 if active else None,
            "daily_candidate":clock>=time(15,10)}

fixture = [datetime.fromisoformat("2024-01-08T"+s+"+08:00")
           for s in ["11:29:00","12:00:00","13:01:00","15:10:00"]]
rows = [policy(t,CALENDAR) for t in fixture]
assert [r["mode"] for r in rows]==["active","lunch","active","closed"]
assert sum(r["request_quotes"] for r in rows)==2
assert rows[-1]["daily_candidate"] is True
assert not policy(datetime.fromisoformat("2024-01-09T11:29:00+08:00"),CALENDAR)["request_quotes"]
assert policy(datetime.fromisoformat("2024-01-10T12:00:00+08:00"),CALENDAR)["mode"]=="calendar_unknown"
print(rows)
```

区间按左闭右开处理，11:30与15:00不再算作盘中。特殊会话若不同，应修改已核实配置，不是让程序从旧价格猜测。日历未知时暂停，也比默认为普通工作日更能暴露资料缺口。

## 4. 快照调用受模式控制，日线独立处理

QuantDash快照可以按symbols读取，不需要为了确认休市就查询CN_Stock。下面只示范允许时的一次小请求；Key由QUANTDASH_API_KEY读取，代码没有创建任何真实日程。

```python
from quantdash import QuantDash
# moment由应用传入，calendar独立核查；不是接口返回的交易日历。
# 此段仅示范允许时查询一只，不创建定时器或后台任务。
moment = datetime.fromisoformat("2024-01-08T13:01:00+08:00")
choice = policy(moment,CALENDAR)
with QuantDash(max_retries=0) as qd:
    if choice["request_quotes"]:
        result = qd.quotes.get(symbols=["600519.SH"])
        print("returned",len(result))
# 历史收盘任务另用klines.get(period="1d",adjust=...,end_time=毫秒边界)。
# daily_candidate只是本地调度候选，先确认会话与日线已结束，并由账本防止重复。
```

日线任务可使用明确period、adjust及毫秒截止参数，并记录实际返回交易日。15:10只是本例的候选缓冲时点，不证明服务已经形成最终日线；是否完成需要真实会话和返回状态支持。

## 5. 控制频率还需预算与执行账本

策略切换不等于总请求量已经受控。SDK内部重试、多个进程和健康探针都可能产生额外尝试。应分别记录计划轮次、实际尝试与成功结果；跨进程时还要有共同预算，而不是每个界面各自认为“只请求了一次”。

本文仅支持纯策略选择与一次调用示意，不提供交易日历、快照推送或自动调度服务。缓存展示必须保留原观测时刻，不能用当前时间给旧报价重新盖章。

## 6. FAQ

**Q：1. 午休时看板一定要完全停止更新吗？**

**A：** 不一定。界面可以更新本地状态，但是否重新请求应按数据用途和预算配置，不能把页面刷新等同新行情。

**Q：2. 收盘后再查快照，就是最终日线了吗？**

**A：** 不是。快照与日线字段和时间含义不同，应独立查询并核实已结束的会话。

**Q：3. 周一到周五就能当作交易日吗？**

**A：** 不能替代完整日历，节假日和临时安排需要独立覆盖，未知时应明确显示配置不足。

## 7. 小结

先决定当前要读什么，再决定何时发请求。模式、观测时间与预算分别记录，午休和闭市才不会消耗资源又制造“刚刚更新”的错觉。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=strategy&utm_source=csdn)
