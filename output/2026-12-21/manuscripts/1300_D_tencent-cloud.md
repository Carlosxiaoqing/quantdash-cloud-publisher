# 月末再平衡的下一条记录：把信号、委托与可观察日分开

**一句话回答：** 月底目标应记录信号何时可用、委托何时拟定和后续实际观测日；找到下一根日线，只得到模拟候选，不得到真实成交证据。

## 1. 自然日月底不等于可以用当天收盘成交

月度策略可能在最后一个有效观测结束后才算出目标，日历月底又可能落在周末。若代码直接用“月末收盘价”同时生成信号和计算成交，就把先后顺序抹平了。

先保存信号依据的最后日期与可用时间，再记录委托拟定时点，最后才从后续资料找候选观测。即使某天有open，也不能推断自己的订单能在该价成交；日线没有提供排队、流动性与实际委托回报。

## 2. 三列日期之外还要一列状态

信号日是输入标签，可用时间是计算至少何时才能发生；委托拟定日是模拟选择；candidate_day则是资料里实际找到的后续日期。不能把其中任意一列复制给其他列来补齐表格。

| 情况 | 应记录 | 不应推断 |
| --- | --- | --- |
| 期望下一日有bar | 模拟候选 | 一定成交 |
| 下一日缺bar、后来才出现 | 缺口待查 | 一定停牌或可直接延后成交 |
| 尚无后续bar | 未完成 | 复制信号日收盘 |

期望交易日必须来自独立核对的日历，本例只用人工设置。这里按日粒度演示，假设拟定日早于候选日开盘；如果涉及同日盘内时间，必须采用更细的委托与可用时间合同，不能靠日期比较处理。

## 3. 三个状态放在同一人工表里

月底为自然周末的情境中，A出现期望后续bar，B晚一天才有记录，C只有信号日。代码为B保留缺口复核，不把缺行自动解释成停牌，也不把任何候选标为真实成交。

```python
import pandas as pd
import math
# 人工样本：自然月末为周末，A有下一根，B晚一根，C无后续bar。
bars=pd.DataFrame([("SYN_A","2024-06-28",100.),("SYN_A","2024-07-01",101.),
                   ("SYN_B","2024-06-28",20.),("SYN_B","2024-07-02",21.),
                   ("SYN_C","2024-06-28",30.)],columns=["symbol","trade_date","open"])
signals=[{"symbol":s,"signal_day":"2024-06-28","signal_available_at":"2024-06-28T15:10:00+08:00",
          "planned_order_day":"2024-06-30","expected_next_day":"2024-07-01"} for s in ["SYN_A","SYN_B","SYN_C"]]
def next_observation(signal,market):
    if market.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_bar")
    cutoff=pd.Timestamp(signal["signal_day"]).date()
    planned=pd.Timestamp(signal["planned_order_day"]).date()
    if pd.Timestamp(signal["signal_available_at"]).date()>planned:raise ValueError("order_before_signal_available")
    group=market.loc[market["symbol"]==signal["symbol"]].sort_values("trade_date")
    candidates=group.loc[(pd.to_datetime(group["trade_date"]).dt.date>cutoff)&
                         (pd.to_datetime(group["trade_date"]).dt.date>=planned)]
    out={**signal,"candidate_day":None,"candidate_open":None,"status":"no_future_bar","actual_fill":False}
    if candidates.empty:return out
    row=candidates.iloc[0];price=float(row["open"])
    if not math.isfinite(price) or price<=0:raise ValueError("invalid_candidate_open")
    out.update(candidate_day=row["trade_date"],candidate_open=price,
               status="candidate_only" if row["trade_date"]==signal["expected_next_day"] else "gap_review_required")
    return out
result=[next_observation(s,bars) for s in signals]
assert [r["status"] for r in result]==["candidate_only","gap_review_required","no_future_bar"]
assert all(not r["actual_fill"] for r in result)
assert result[0]["candidate_day"]!="2024-06-28"
print(pd.DataFrame(result))
```

## 4. 行情读取不承担委托状态

QuantDash日线DataFrame可提供日期与OHLC，显式none使价格口径明确。Key由QUANTDASH_API_KEY读取，下段未实际联网；返回60根不保证覆盖某个完整月或所有后续日期。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    market=qd.klines.get("600519.SH",period="1d",count=60,adjust="none",to_dataframe=True)
if market.empty or market["trade_date"].duplicated().any():raise ValueError("window_not_verified")
print(market[["symbol","trade_date","open","close"]].sort_values("trade_date").tail())
# 信号可用时间、委托拟定日和外部交易日历须另行提供，日线不证明订单成交。
```

日线timestamp不能未经核对就当作订单成交时间。外部日历、信号计算结束、成交假设和订单回报都应由各自资料负责。若后续资料尚未结束，模拟还应保留等待，而不是偷偷使用未来才会出现的数据。

## 5. 把模拟填价与真实执行分开验收

可以在另一个明确的模拟模型中规定如何使用候选open，以及价差、费用和无法交易时的处理；这些都是模型假设，不能写成服务替你确认了成交。对缺口状态应先决定是否有足够证据继续，而不是自动跳到下一行。

本文仅支持本地候选定位，不执行下单，不提供全市场交易日历或订单成交证明。一次日期顺序检查通过，也不代表再平衡策略没有幸存者偏差、费用遗漏或其他未来信息问题。

## 6. FAQ

**Q：1. 月末是周末，能直接找下一工作日吗？**

**A：** 工作日不一定是交易日，应使用已核对日历并检查实际bar，缺资料就保留未完成。

**Q：2. 下一根有开盘价就能算真实成交吗？**

**A：** 不能，候选价格不是订单回报，成交还受具体委托与市场条件影响。

**Q：3. B晚一天有bar为什么不直接延后？**

**A：** 缺口原因尚未确认，延后是另一项模拟规则，不能由缺一行自动推出。

## 7. 小结

日期定位应保留因果顺序和未完成状态。先知道信号何时可用，再讨论候选价格，实际成交仍要由订单证据回答。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
