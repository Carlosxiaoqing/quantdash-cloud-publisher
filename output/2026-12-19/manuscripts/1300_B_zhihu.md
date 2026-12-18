# 美股盘后公告之后，究竟该看哪一天的日线？

**一句话回答：** 不是“新闻写着哪天，就取哪天日线”；应先问事件何时可知，以及那根日线里是否已经包含了事件前的交易。

## 1. 同一个日期标签可能包含两种信息状态

一条公告在纽约下午发布，整根当日日线的大部分交易可能发生在消息之前。若在收盘后发布，当日收盘更已完全形成。直接按日期连接，会把已发生的变化错误包装成事件反应。北京时间跨日后，这种错误更不容易被肉眼看出来。

本文把研究目标限定为“第一完整事后会话”：该会话必须在事件时点之后才开盘。另保留事件前最近的已收盘会话作参照。这不代表已经测出公告效果，只是让样本前后关系有明确含义。

## 2. 哪些资料不能让股票接口代劳

公告原始时间、时区、假日和实际开收盘都应有各自依据。QuantDash日线提供价格观测，不会因为传入AAPL.US就自动知道你正在研究哪条公告，也不是本例交易日历来源。把所有时刻转换为America/New_York能处理时区偏移，但不能替代缺少的假日资料。

| 判断 | 所需依据 |
| --- | --- |
| 事件是否在收盘后 | 公告带时区时刻与当日真实收盘 |
| 下一次何时开市 | 实际会话表，含特殊和提前收盘 |
| 哪根完整在事件后 | 开盘晚于事件的第一会话 |
| 是否拿到了价格 | 对应日期日线确有返回 |
| 能否谈因果 | 另有基准与事件研究设计 |

## 3. 不用真实公告，也能验证边界处理

下面故意使用人工日历和人工价格。两套会话只在是否把1月8日设为休会这一点不同，便于观察定位变化。周五盘后、周末和人工假日事件都不会跳回去拿节前日线当成事后结果。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")

def session(date):
    return {"date": date, "open": datetime.fromisoformat(date+"T09:30:00").replace(tzinfo=NY),
            "close": datetime.fromisoformat(date+"T16:00:00").replace(tzinfo=NY)}

def locate(event, sessions, daily):
    if event.tzinfo is None:
        raise ValueError("事件时间必须带时区")
    t = event.astimezone(NY)
    seq = sorted(sessions, key=lambda x: x["open"])
    if any(s["open"] >= s["close"] for s in seq):
        raise ValueError("会话区间无效")
    before = [s for s in seq if s["close"] <= t]
    after = [s for s in seq if s["open"] > t]
    pre = before[-1]["date"] if before else None
    post = after[0]["date"] if after else None
    return {"event_local": t.isoformat(), "pre_closed_date": pre,
            "first_full_after_date": post, "pre_bar": daily.get(pre), "post_bar": daily.get(post),
            "status": "ready" if pre in daily and post in daily else "price_or_session_missing"}

# 人工会话A与B：B故意把1月8日设为休会，绝非真实美股假日日历。
a = [session(d) for d in ["2024-01-05", "2024-01-08", "2024-01-09"]]
b = [session(d) for d in ["2024-01-05", "2024-01-09"]]
prices_a = {s["date"]: {"close": 100+i, "synthetic": True} for i,s in enumerate(a)}
prices_b = {s["date"]: {"close": 200+i, "synthetic": True} for i,s in enumerate(b)}
events = [datetime(2024,1,5,16,30,tzinfo=NY),
          datetime(2024,1,6,12,tzinfo=NY), datetime(2024,1,8,12,tzinfo=NY)]
for event in events:
    x = locate(event, b, prices_b)
    assert x["pre_closed_date"] == "2024-01-05"
    assert x["first_full_after_date"] == "2024-01-09"
assert locate(events[0], a, prices_a)["first_full_after_date"] == "2024-01-08"
assert locate(events[0], b, {})["status"] == "price_or_session_missing"
print(locate(events[0], b, prices_b))
```

这不是对真实美股假日的声明。session函数把人工会话写成09:30到16:00，只为让测试输入完整；实际资料可能有提前收盘，应输入原本的开收盘时点。事件与开盘同刻时，示例选择更保守的下一场会话，以免把信息传播和撮合时点当成没有延迟。

## 4. 真实日线怎么放进这张对照表

有相应市场权限时，用明确窗口取日线，再把trade_date与已核实会话匹配。默认不复权有助于保留观测价格含义，但跨公司行为时仍需独立说明；改用调整价格也必须登记口径，不能混用。

```python
from datetime import timedelta
from quantdash import QuantDash
# event、NY来自上一段；窗口是取价范围，不代替实际交易会话。
start = int((events[0]-timedelta(days=7)).timestamp()*1000)
end = int((events[0]+timedelta(days=7)).timestamp()*1000)
with QuantDash() as qd:
    frame = qd.klines.get("AAPL.US", period="1d", adjust="none", count=100,
                            start_time=start, end_time=end, to_dataframe=True)
if frame["trade_date"].duplicated().any():
    raise ValueError("日线重复交易日")
# 将实际frame按trade_date映射后传入locate；交易会话必须由独立核查资料提供。

```

当返回缺日线时，状态应保持price_or_session_missing。一个确定的日期不等于一条已获得的价格；把前一个收盘填进去会隐藏资料缺口。固定count也不证明窗口完整，实际首尾、重复和字段质量都需核对。

## 5. “之后发生”与“因为它发生”相距很远

即使正确找到了第一完整事后日，市场当天仍可能受多项信息影响。要讨论公告效果，需要其他比较对象和研究窗口，还要防止只挑选事后走势显著的样本。本文不输出任何公司真实收益，也不从事件对照给出交易建议。

如果问题真正关心盘后第一笔成交或公告后五分钟反应，日线就不具备所需分辨率。不能通过给列起更精细的名字来创造盘后分钟数据。明确资料边界，比生成看似精确的“事件后第一根”更重要。

## 6. FAQ

**Q：1. 为什么不把盘中公告的当日日线算作完整事后日？**

**A：** 因为当日bar包含公告前交易。可以研究部分事后区间，但那需要相应细粒度数据和另一套明确的窗口定义。

**Q：2. 使用纽约时区就自动知道美股假日了吗？**

**A：** 不会。时区负责转换时间偏移，交易日历负责市场是否开市及会话长度，两者职责不同。

**Q：3. 找不到后续价格时，能用最新价补上吗？**

**A：** 不应补成同一观测。最新价有不同日期与可得时点，缺项必须明确保留，不能冒充所需日线。

## 7. 小结

先决定要观察哪段信息状态，再找符合它的会话与价格。可靠事件对齐输出的是可核查的日期、时点和缺项，不是未经研究设计的因果结论。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
