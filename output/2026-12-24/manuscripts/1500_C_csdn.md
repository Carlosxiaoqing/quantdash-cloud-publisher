# 股票工具解析“昨天”：显式时区、日期政策和毫秒查询窗

**一句话回答：** 先确认“昨天”按用户日期还是市场日历理解，再生成市场时区的查询窗，并报告实际trade_date；没有该政策时先澄清，不采用服务器默认时区。

## 1. 相对日期要先有锚点和解释规则

北京时间凌晨，纽约还可能是前一天。如果用户说“昨天”，既可能指用户日历上的昨日日期标签，也可能要求纽约市场的昨日。两种意思没有哪个天然正确，不能让模型或服务器操作系统悄悄代选。

本文把政策拆成两个明确选项：按用户日历得到日期标签后，用它作为已确认的市场日期；或直接取市场日历昨日。第一种不是把一个上海自然日的瞬间区间等价映射成纽约日，而是用户确认后的日期标签解释。请求记录必须保留这项区别。

## 2. 将解析结果写成参数证据

| 字段 | 作用 | 禁止混用 |
| --- | --- | --- |
| anchor | 带UTC偏移的解释锚点 | 不用执行当天重新解释旧任务 |
| user_timezone | 用户明确时区 | 不从IP推断 |
| date_policy | 用户标签或市场昨日 | 不由模型临时更换 |
| resolved_timezone | 市场时区 | 不与服务器时区混为一谈 |
| requested_date | 最终目标日期 | 不自动退到周五 |
| start/end | 市场日半开毫秒窗 | 不固定加24小时 |

是否为交易会话是另一件事。周日有明确日期，并不意味着存在日K；解析成功不能把trading_session_confirmed改成True。

## 3. 三类日期边界的完整例子

以下代码只对限定的市场时区生成本地政策窗口。纽约夏令时切换日可能只有23小时，因此通过两个本地午夜分别转换，不能用起点毫秒加固定86400000。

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

这里的断言展示预期日期计算，未在任务中执行，不是交易日历验收。其他时区可能在午夜有特殊转换，当前函数不承诺适用任意市场；实际还需固定时区数据库版本并测试该市场的历史规则。

## 4. 按目标日期过滤实际返回

有权限的环境可以另接SDK读取。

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

SDK接收start_time/end_time毫秒参数，但本文没有核实服务边界是否包含终点，所以再以实际trade_date筛选，避免多取到下一日期时混用。也不能只凭一行timestamp猜日线是否结束；实际收盘与日期标签需按市场规则核对。空结果应记为目标日无观察，不能静默替换成最近可用日。

## 5. 复核报告中的三种日期

报告至少同时显示用户原始相对词、解析出的目标日和实际数据日期。如果用户确实要“最近交易日”，应另设请求类型与明确回溯政策，不把它伪装成“昨天”的实现细节。

任务排队后过夜也不能重新用当前时间解释昨天；保存anchor保证可回溯。本文的日期转换不代表QuantDash提供自然语言理解或官方MCP工具，也不承诺具体账户和目标日期都有行情。

## 6. FAQ

**Q：1. 直接调用date.today减一天为什么不行？**

**A：** 它依赖运行环境本地日期，既没有用户时区，也没有市场解释政策，容易在跨时区凌晨错日。

**Q：2. 夏令时只影响展示吗？**

**A：** 也影响本地一天映射到UTC后的区间长度，所以不能固定用24小时拼接所有市场日。

**Q：3. 周日查不到数据能自动用周五吗？**

**A：** 不能无说明改题。若用户授权最近交易日政策，应单独记录目标日、实际采用日和回溯原因。

## 7. 小结

相对词先转成明确合同，再转成接口参数。把锚点、时区、日期政策和实际返回一起保存，才能知道工具回答的究竟是哪一天。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
