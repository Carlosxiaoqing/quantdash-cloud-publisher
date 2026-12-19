# 每日历史行情任务漏了哪天：独立运行账本区分未跑与跑空

**一句话回答：** 日线文件不能证明任务哪天跑过；应独立记录计划日、执行时刻、请求窗口与实际返回日期，再用外部核实日历区分未跑、跑空和非交易日。

## 1. 最终合并表看不见任务历史

每天拉一次历史数据，最后只保留一张合并CSV，可能掩盖关机漏跑、空响应与休市。一个月后发现缺日期，单看len或最后一行，很难知道应该补哪一次任务。

运行账本与行情表承担不同职责。前者说明应用是否发出过请求，后者说明得到了哪些观测；QuantDash日线不是这里的交易日历，也不能从空返回断定某只股票不可交易。

## 2. 一个计划日不是一个必有价格的日期

计划日可以对应固定历史窗，实际执行可能晚到或失败，返回交易日又可能不同。至少保存这三类时间，不能给它们共用一个date字段。

| 字段 | 意义 |
| --- | --- |
| planned_day | 原本打算执行任务的日期 |
| executed_at | 真实执行时点 |
| request_window_ms | 查询资料的毫秒范围 |
| actual_trade_dates | 实际获得的日线日期 |
| classification | 结合执行记录与日历的结果 |

如果日历缺失，应标unknown；如果任务没跑，就没有可用的返回日期证据。不要把未跑当成空响应，也不要把计划中的自然日数量当成应有K线数量。

## 3. 两周虚构记录覆盖一次关机和一次空响应

以下人工日历故意把1月8日设为休会，不对应真实市场安排。1月3日没有执行记录，1月4日执行成功但空返回，二者与配置休会日分开列出。

```python
from datetime import date,datetime,timedelta,time
from zoneinfo import ZoneInfo
CN = ZoneInfo("Asia/Shanghai")
def window(day):
    d = date.fromisoformat(day)
    start = datetime.combine(d,time.min,CN)
    end = datetime.combine(d+timedelta(days=1),time.min,CN)
    return [int(start.timestamp()*1000),int(end.timestamp()*1000)-1]

def reconcile(days,calendar,ledger):
    result = []
    for day in days:
        run = ledger.get(day)
        if day not in calendar: label = "calendar_unknown"
        elif not calendar[day]: label = "non_trading_day_config"
        elif run is None: label = "not_run"
        elif run["status"]=="failed": label = "query_failed"
        elif not run["actual_trade_dates"]: label = "ran_empty"
        else: label = "returned_observations"
        result.append({"planned_day":day,"classification":label,"executed":run is not None,
                       "request_window_ms":run["request_window_ms"] if run else None,
                       "actual_trade_dates":run["actual_trade_dates"] if run else None,
                       "executed_at":run["executed_at"] if run else None})
    return result

# 两周人工日历：周一至周五标开市，故意把1月8日设休会，不是真实市场日历。
days = [(date(2024,1,1)+timedelta(days=i)).isoformat() for i in range(14)]
calendar = {d:date.fromisoformat(d).weekday()<5 for d in days}
calendar["2024-01-08"] = False
ledger = {}
for day in days:
    if not calendar[day] or day=="2024-01-03":continue  # 模拟关机漏跑。
    ledger[day] = {"planned_day":day,"executed_at":day+"T16:30:00+08:00",
                   "request_window_ms":window(day),"status":"success",
                   "actual_trade_dates":[] if day=="2024-01-04" else [day]}
rows = reconcile(days,calendar,ledger)
by = {x["planned_day"]:x for x in rows}
assert by["2024-01-03"]["classification"]=="not_run" and not by["2024-01-03"]["executed"]
assert by["2024-01-04"]["classification"]=="ran_empty" and by["2024-01-04"]["executed"]
assert by["2024-01-08"]["classification"]=="non_trading_day_config"
assert len(rows)==14
print(rows)
```

非交易日配置和实际是否执行仍同时保留；若程序误在休会日运行，也不应该从账本抹去那次访问。分类不替代原始运行日志，真实错误类型与次数还应另存。

## 4. 真实日线读取附上运行记录

QuantDash的klines.get接受明确起止毫秒、period和adjust。这个例子读取固定日期窗口，Key从QUANTDASH_API_KEY进入客户端；没有把count=5当成应有5个交易日。

```python
from quantdash import QuantDash
from datetime import timezone
planned_day = "2024-01-04"
start,end = window(planned_day)
record = {"planned_day":planned_day,"request_window_ms":[start,end],
          "executed_at":datetime.now(timezone.utc).isoformat(),"symbol":"600519.SH",
          "period":"1d","adjust":"none"}
try:
    with QuantDash(max_retries=0) as qd:
        frame = qd.klines.get("600519.SH",period="1d",adjust="none",count=5,
            start_time=start,end_time=end,to_dataframe=True)
    record.update(status="success",actual_trade_dates=sorted(set(frame["trade_date"].tolist())) if not frame.empty else [])
except Exception as exc:
    record.update(status="failed",actual_trade_dates=[],error_type=type(exc).__name__)
print(record)
# 将每次尝试作为新记录持久化；不要覆盖同日旧失败。只有成功查询才谈返回日期。
```

成功返回后再保存真实trade_date，空表保留空数组；失败保留错误类型而不是完整敏感正文。正式账本建议追加独立run_id、开始与结束时刻，查询结束前先写started，避免进程被杀后完全没有痕迹。

## 5. 补查范围应由证据决定

未跑可以安排新的独立恢复任务；跑空应先核窗口、权限与数据条件；非交易日按外部日历说明。恢复记录应链接旧任务，但不覆盖旧事实，也不把后来补齐资料说成当时已经拥有。

本文仅支持运行可观测性，不提供官方交易日历或证券状态判断。多个交易日资料一并返回时，不能凭条数逆推出每天都执行成功，依旧需要独立账本。

## 6. FAQ

**Q：1. 合并CSV行数够多，就说明任务没漏跑吗？**

**A：** 不能。一次请求可能覆盖多日，条数不能证明计划日的执行历史。

**Q：2. 跑空和没跑为什么要分开？**

**A：** 前者有真实请求与结果，后者没有这次访问证据，后续诊断和恢复路径不同。

**Q：3. 空日线能证明当天股票不可交易吗？**

**A：** 不能。还需日历、权限、停牌等独立证据，不能由一次空返回直接归因。

## 7. 小结

把任务时间与价格日期拆开记录。没有执行、执行跑空和配置休会三种事实都可见，才知道历史缺口应从哪里核查，而不是凭合并表猜测。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
