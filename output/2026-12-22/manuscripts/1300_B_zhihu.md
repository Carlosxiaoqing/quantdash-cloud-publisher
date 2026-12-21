# 查股票“近20天”，为什么不能直接减去20个自然日？

**一句话回答：** 如果你需要20个有效行情日，就应检查最终留下的日期集合，而不能只看日期跨度或请求里的count。

## 1. 先说清楚想回答什么

想知道最近一个月的大致走势，按自然日截取可以是合理需求；想用固定20个观测日比较波动，要求就不同。连续假期让一个月的实际样本变少，一只股票的缺失又可能让它比另一只少一天。问题来自窗口定义，不一定来自数据源。

另一个容易忽略的区别是“可查询的日子”和“官方应交易的日子”。拿到20条可用记录可以构成观察窗口，但不能据此反推期间没有缺失。要检查交易日覆盖，还需要独立的日历与上市状态信息。

## 2. 逐只股票回答“够不够”

我的处理是让每只股票返回一个小报告：实际通过检查多少天，最早最晚是哪天，有没有被拒绝的日期。缺数的股票仍出现在报告中，指标留空；这样读者不会把消失的行误当成没有该标的。

|情况|报告应怎样写|
|---|---|
|20个合格日期|本地窗口完整|
|只有19个日期|样本不足，不凑满|
|截止之后还有行|排除并记录|
|同日有两行|先处理冲突，不重复计数|

有效价格的定义也要公开。本文只讨论正的有限收盘价；别把这个规则复制到成交量，因为零成交量和缺失是不同状态。

## 3. 保留用户截止，不凭周末补数据

下面的查询框架使用QuantDash日线，截止时刻有明确时区，复权显式设为不复权。五个代码只是参数示例，不表示本次实际查到了它们的历史记录。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

symbols = ["600000.SH", "000001.SZ", "600519.SH", "000002.SZ", "601318.SH"]
cutoff = datetime(2026, 12, 20, 23, 59, 59, tzinfo=ZoneInfo("Asia/Shanghai"))
qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = {s: qd.klines.get(s, period="1d", count=20,
          end_time=int(cutoff.timestamp()*1000), adjust="none",
          to_dataframe=True) for s in symbols}
print({s: len(df) for s, df in frames.items()})
```

周末查询可以返回此前已有记录，实际末尾以响应为准。既不要求周末生成一根日线，也不先假定最近一个工作日就是交易日。若要纳入截止当天，必须另外确认数据完成时间，不能把尚在变化的日线当定稿。

## 4. 用三种输入检查选择规则

```python
from datetime import date
from math import isfinite

def last_valid(rows, cutoff_day, need=20):
    unique, rejected = {}, []
    for r in rows:
        d = date.fromisoformat(r["trade_date"])
        price = r.get("close")
        if d > cutoff_day or not isinstance(price, (int, float)) or not isfinite(price) or price <= 0:
            rejected.append(r)
            continue
        if d in unique:
            raise ValueError("duplicate_trade_date")
        unique[d] = r
    selected = [unique[d] for d in sorted(unique)[-need:]]
    return {"status": "complete" if len(selected) == need else "insufficient",
            "observed_days": len(selected), "rows": selected,
            "last_day": selected[-1]["trade_date"] if selected else None,
            "rejected": rejected}

# 只用于验证筛选合同；这些合成日期不构成官方交易日历。
rows = [{"trade_date": f"2026-12-{i:02}", "close": 10+i/100} for i in range(1, 21)]
a = last_valid(rows, date(2026, 12, 20))
b = last_valid(rows[:-1], date(2026, 12, 20))
c = last_valid(rows + [{"trade_date": "2026-12-21", "close": 11}], date(2026, 12, 20))
assert a["observed_days"] == 20 and a["status"] == "complete"
assert b["status"] == "insufficient" and b["observed_days"] == 19
assert c["last_day"] <= "2026-12-20" and len(c["rejected"]) == 1
print(a["status"], b["status"], c["last_day"])
```

这里不调用任何日历或行情服务，日期只是合成的输入。真正值得检查的是三件事：少一条时状态会变、未来行不会入选、最后日期始终不超过用户截止。重复日期会显式失败，防止一日两条把样本数撑到20。

## 5. 补历史和补未来有本质区别

如果缺的是早期候选，可按预先约定扩大向过去的查询范围，再从合格日期中取最后20个。需要保存扩展范围和原因，并设置请求上限。向未来借一天则改变了研究当时可知的信息，不能为了表格好看这样做。

比较多只股票时还应声明是否取共同日期。各自最近20个有效日能反映各自观察序列；共同日期能控制横截面时间，但可能导致数量不足。两种方案都不支持隐去缺口或把所有“完整”理解成同一时间窗，更不能仅凭窗口齐全声称交易想法有效。

## 6. FAQ

**Q：1. 少一天会不会就是停牌？**

**A：** 仅凭缺行无法判断。权限、查询范围和本地过滤都可能影响数量，应保留未知原因。

**Q：2. 补成和别的股票一样长好吗？**

**A：** 只有明确的缺失处理政策才可决定如何计算，并应改写窗口说明；机械复制旧价格会产生新的统计口径。

**Q：3. 最少要保存什么才方便复查？**

**A：** 代码、复权、请求截止、真实日期集合、剔除原因和最终窗口状态，不能只留下最终指标。

## 7. 小结

需要固定观测数时，真正的验收对象是每只股票的有效日期集合。把不足、截止和缺口显示出来，比一个整齐的“20”更有价值。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
