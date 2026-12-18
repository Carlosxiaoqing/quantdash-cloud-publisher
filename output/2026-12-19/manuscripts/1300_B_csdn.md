# 美股事件怎样对齐日线：纽约时区、实际会话与完整事后窗口

**一句话回答：** 事件后的第一根“完整日线”由事件时点和实际交易会话共同决定，不能直接把北京时间新闻日期拼到美股日线。

## 1. 先区分事件后有价格与整根都在事件后

某公司周五纽约收盘后发布消息，周五日线已经形成，不应算作公告后的波动。若消息发生在交易途中，当日日线又包含公告前的交易。为了研究完整事后一天，本文选择事件之后才开盘的第一场会话，而不是把日期相同的bar直接当结果。

这是一个研究定义，不代表所有事件研究都必须如此。研究盘中反应可以采用更细粒度数据，但普通日K不能重建盘后分钟价格，也不能区分公告与同日其他事件的因果贡献。真实事件、公告发布时间、会话和假日均需独立核实。

## 2. 统一为纽约时区后再找会话

事件必须带时区，先转换为America/New_York。不要全年固定使用UTC-5，夏令时会改变偏移。会话表应含实际开盘与收盘时点，提前收盘日也要反映在表里。日线数据负责价格，日历负责何时开市，两类资料不能互相假扮。

| 输出项 | 定义 | 防止的错误 |
| --- | --- | --- |
| event_local | 纽约时间的事件时点 | 北京日期直接映射 |
| pre_closed_date | 事件前最近已结束会话 | 取到尚未形成的收盘 |
| first_full_after_date | 事件后才开始的第一会话 | 把部分事后日当完整事后日 |
| pre_bar/post_bar | 相应日期实际存在的日线 | 用前值补造缺价格 |
| status | 会话或价格是否齐备 | 日期算出来就假装有观测 |

## 3. 两套人工日历检查周五、周末和假日

完整示例构造A、B两套会话与两份人工日线。B故意把1月8日设为休会，仅用于逻辑测试，不是任何真实交易所日历。三个虚构事件分别在周五盘后、周末和人工假日；第一完整事后会话都落到1月9日，不会误用节前日线。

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

代码对事件恰好等于开盘时刻采用保守的严格大于条件，不把同一瞬间的发布自动视为已经充分传播的信息。若研究采用其他边界，应记录精度和信息可得假设。提前收盘不能硬编码成16:00；这里的session构造器只服务人工样例，真实表应直接输入核实过的开收盘时点。

## 4. 日线请求提供价格，不提供事件解释

QuantDash的klines.get可传AAPL.US、1d、不复权及毫秒窗口。读者需要对应市场权限，不能由方法签名推断当前覆盖。窗口围绕人工事件展开，随后按实际返回的trade_date匹配，不把请求参数当作已经拿齐所有会话的证明。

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

Key通过QUANTDASH_API_KEY配置。对返回空、重交易日、非正或缺失价格应单独检查。即便会话表能算出某个日期，该日线没有返回也要保留缺项，不能拿最近一条收盘代替后续交易日。

## 5. 对齐成功仍不是因果检验

完整事后日可能同时包含行业新闻、宏观变化或其他公司事件，价格变化不能全部归因于一条公告。若要估计异常收益，还需基准、观察窗口和事件样本定义，并控制事后选择偏差。本文只给出可追溯的前后两行对照，不产生买卖建议或事件收益承诺。

盘后行情和次日常规会话也不同。日K无法告诉你公告后第一笔成交价格，更不能模拟实际持仓、跳空与成交成本。选择“完整事后会话”是在明确资料分辨率下收窄问题，不是用日线替代缺失的盘后数据。

## 6. FAQ

**Q：1. 北京时间周六看到新闻，要用美股周五日线吗？**

**A：** 先核实原始发布时间与时区。若确在纽约周五收盘后，周五日线属于事件之前，不能当事后结果；接下来哪天开市由实际会话表决定。

**Q：2. 只按周一到周五推算，能处理假日吗？**

**A：** 不足以处理假日、提前收盘或特殊休会。真实研究应使用经过核实的交易会话，而不是只排除周末。

**Q：3. 当日公告后的上涨能证明公告利好吗？**

**A：** 不能由时间先后直接推出因果。对齐只是样本定义，解释效果还需要独立的事件研究设计。

## 7. 小结

先固定事件时点与边界，再用会话表定位前后日期，最后检查真实价格是否存在。让时间与资料职责分开，事件对照才不会悄悄混入公告前的信息。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
