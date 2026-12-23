# 我说的“昨天”为什么查成了另一天？股票AI工具需要先确认日期的意思

**一句话回答：** 因为“昨天”缺少一个共同日期基准；用户日历与市场日历可能不同，工具必须先确认解释，再说明最终查到的日期。

## 1. 同一句话，可以指向两个不同日期

如果用户在上海凌晨提问，而服务器或目标股票市场在美国，用各自的“今天减一天”可能得到不同结果。即使没有代码错误，两种结果也都不等于用户真正想问的那一天。

解决方式是把歧义放到工具入口，而不是让模型自信地猜。本文示范两个需要用户或可信配置预先选定的日期政策，不把“用户的昨天”自动等同于“最近有行情的日期”。价格取到了，也仍可能答错时间。

## 2. 先把三个问题问清楚

用户在哪个明确时区，以哪个带偏移的时刻为锚点，期望按用户日期标签还是市场昨日解释？这三项应写进请求，而不只在聊天中一闪而过。

| 用户表达 | 需要额外明确 | 工具应返回 |
| --- | --- | --- |
| 昨天价格 | 时区与解释政策 | requested_date |
| 纽约昨天 | 纽约日历锚点 | 市场日期窗口 |
| 最近一个交易日 | 日历与回溯政策 | 实际采用日期 |
| 上次任务里的昨天 | 当时保存的锚点 | 不随重跑漂移 |

用户日期标签拿来查市场日，是一种明确约定，不是两个自然日区间在物理时间上完全相同。

## 3. 用离线例子看见差异

这段程序在上海凌晨例子里算出两种不同目标日，另列纽约23小时日和周日的处理。所有输入都是人工场景，未发起行情或模型请求。

```python
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo

POLICIES = {"user_label_as_market_date", "market_calendar_yesterday"}
MARKET_ZONES = {"Asia/Shanghai", "Asia/Hong_Kong", "America/New_York"}

def resolve_yesterday(anchor, user_zone, market_zone, policy):
    if policy not in POLICIES or market_zone not in MARKET_ZONES:
        raise ValueError("explicit supported date policy required")
    now = datetime.fromisoformat(anchor)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("anchor must carry an offset")
    user_tz, market_tz = ZoneInfo(user_zone), ZoneInfo(market_zone)
    user_day = now.astimezone(user_tz).date()
    market_day = now.astimezone(market_tz).date()
    basis_day = user_day if policy == "user_label_as_market_date" else market_day
    requested = basis_day - timedelta(days=1)
    start = datetime.combine(requested, time.min, tzinfo=market_tz)
    stop = datetime.combine(requested+timedelta(days=1), time.min, tzinfo=market_tz)
    return {"relative_text":"yesterday", "anchor":anchor, "user_timezone":user_zone,
            "resolved_timezone":market_zone, "date_policy":policy,
            "requested_date":requested.isoformat(),
            "start_ms":int(start.timestamp()*1000),
            "end_exclusive_ms":int(stop.timestamp()*1000),
            "trading_session_confirmed":False}

anchor = "2026-01-06T00:30:00+08:00"
a = resolve_yesterday(anchor, "Asia/Shanghai", "America/New_York", "user_label_as_market_date")
b = resolve_yesterday(anchor, "Asia/Shanghai", "America/New_York", "market_calendar_yesterday")
assert a["requested_date"] == "2026-01-05" and b["requested_date"] == "2026-01-04"
dst = resolve_yesterday("2026-03-09T12:00:00-04:00", "America/New_York",
                        "America/New_York", "market_calendar_yesterday")
assert dst["end_exclusive_ms"]-dst["start_ms"] == 23*60*60*1000
weekend = resolve_yesterday("2026-01-05T12:00:00-05:00", "America/New_York",
                            "America/New_York", "market_calendar_yesterday")
assert weekend["requested_date"] == "2026-01-04"
assert weekend["trading_session_confirmed"] is False
```

不要把trading_session_confirmed=False理解成一定休市；它表示当前工具根本没核交易会话。代码限制市场时区是为了避免将示例推广成全球日期引擎。真实部署还需日历资料和时区版本，而不只是一次程序能运行。

## 4. 日线实际返回也要留给用户看

真实查询可以按已确认政策接入。

```python
from quantdash import QuantDash
qd = QuantDash()
# a is the explicitly confirmed policy result, not a server-local default.
df = qd.klines.get("AAPL.US", period="1d", count=100, adjust="none",
                    start_time=a["start_ms"], end_time=a["end_exclusive_ms"],
                    to_dataframe=True)
selected = df.loc[df["trade_date"] == a["requested_date"]]
print(selected[["trade_date", "timestamp", "close"]])
```

服务器边界包含性在本文没有证据，示例用返回的市场trade_date再次筛选。若结果为空，报告应解释目标日未得到观察，保留原因待查。它不代表证券停牌，也不能自动把别的日期价格贴到用户问题里。

## 5. 把日期澄清做成正常交互

有歧义时先请用户选择政策，通常比得到一段日期错误的长分析节省时间。若团队已经有固定规则，也应在结果中显示，而不是让所有使用者默认接受服务器日期。

工具只解析条件和查询范围，不能承诺目标日必有数据。队列延迟、周末、权限和历史覆盖都要分开处理；已保存的解释锚点尤其不能随任务重试而变化。这里不代表官方自然语言日期服务，也没有用一次SDK调用验证全部市场规则。

## 6. FAQ

**Q：1. 能不能让模型根据语言猜用户时区？**

**A：** 不宜把猜测当确定参数。时区和日期政策应由用户明确或可信配置提供，必要时先澄清。

**Q：2. 查到最近一条数据不就解决了吗？**

**A：** 那回答的是最近可用观察，可能与用户目标日不同；必须明确说明采用了另一个问题和政策。

**Q：3. 同一任务明天重跑，“昨天”应该跟着变吗？**

**A：** 若是在恢复原任务，不应改变保存的锚点；若用户发起新任务，再建立新的日期解释记录。

## 7. 小结

日期正确不只是格式正确。先让用户、市场和工具共享同一解释，再把实际数据日期展示出来，才能减少跨时区场景里最容易被忽略的答非所问。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
