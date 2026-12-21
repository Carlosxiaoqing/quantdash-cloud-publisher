# 当日分时交接历史五分钟线：先核口径，再按唯一键归档

**一句话回答：** 两份数据只有在标的、周期、时间标签和复权口径均确认相容时才能交接；相同时间戳去重不能替代这些确认。

## 1. 交接问题不是简单去重

盘中缓存记录观察过程，收盘后历史查询承担归档补全。最后一个时间戳在两边出现很常见，但相同时间戳不一定对应相同区间，也不保证价格没有修订。若直接 concat 后 keep="last"，看起来只剩一行，实际上可能把不同口径混进了一条曲线。

先把交接拆成两个问题：两端记录能否被比较，以及比较后选用哪个版本。前一个由接口合同和样本核验决定，后一个由归档政策决定。未经核实的响应应保留在待审区，不能靠重命名字段使它们看起来相同。

## 2. 两种调用的参数并不对称

当前核对的SDK 0.1.0中，klines.intraday 接受 symbol、period、count 和 to_dataframe，指向当日分时；它不支持传入日期、start_time 或 adjust。历史 klines.get 则能显式传起止毫秒和 adjust。以下两个调用展示差异，历史日期是示例，不能将当日响应误记成这个历史日期。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
tz = ZoneInfo("Asia/Shanghai")
start = int(datetime(2026, 12, 18, tzinfo=tz).timestamp() * 1000)
end = int(datetime(2026, 12, 19, tzinfo=tz).timestamp() * 1000)
# intraday 只读调用当日；SDK 0.1.0 没有日期或 adjust 参数。
observed = qd.klines.intraday("600000.SH", period="5m", to_dataframe=True)
historical = qd.klines.get("600000.SH", period="5m", start_time=start,
                           end_time=end, adjust="none", to_dataframe=True)
print(observed[["timestamp", "close"]].tail())
print(historical[["timestamp", "close"]].tail())
```

把历史查询设为 adjust="none" 只能确定这一侧的请求参数，不能证明分时也是同一复权。应额外核实两端标签和价格口径；无法确认时停止自动合并。分钟权限和可查日期也以实际账户响应为准，这里不推导港美历史分钟覆盖。

## 3. 唯一归档键和观察记录

|信息|归档用途|
|---|---|
|symbol、period|区分标的与粒度|
|adjust、标签方向、时区|确认同一根的含义|
|timestamp|定位该合同下的记录|
|expected_date|拒绝隔日混入|
|来源及观察版本|解释交接覆盖与价格变更|

键不能只用日期，否则整天只剩一根；也不能只用股票代码和时间戳，否则不同复权可能相互覆盖。若使用结束标签，还要确认午休、收盘边界如何编号。若使用开始标签，需另外判断该区间是否结束。归档前不凭固定五分钟加法跨越会话边界。

## 4. 把重复、修订和跨日分开处理

```python
from copy import deepcopy

# 下列合同值只描述离线示例，不能替代接口口径核实。
contract = ("600000.SH", "5m", "none", "end", "Asia/Shanghai")
a = {"timestamp": 1000, "trade_date": "2026-12-18", "close": 10.0}
b = {"timestamp": 1000, "trade_date": "2026-12-18", "close": 10.1}
c = {"timestamp": 2000, "trade_date": "2026-12-19", "close": 10.2}

def handover(live, history, expected_date, live_contract, history_contract):
    archive, review = {}, []
    if live_contract is None or live_contract != history_contract:
        return [], [{"reason": "unverified_contract", "live": deepcopy(live),
                     "history": deepcopy(history)}]
    for source, rows in (("intraday", live), ("historical", history)):
        for row in rows:
            if row["trade_date"] != expected_date:
                review.append({"reason": "date_mismatch", "source": source,
                               "row": deepcopy(row)})
                continue
            key = (live_contract, row["timestamp"])
            if key in archive:
                archive[key]["observations"].append((source, deepcopy(row)))
                archive[key]["conflict"] |= archive[key]["chosen"] != row
            else:
                archive[key] = {"chosen": deepcopy(row),
                                "observations": [(source, deepcopy(row))],
                                "conflict": False}
            if source == "historical":
                archive[key]["chosen"] = deepcopy(row)
    return list(archive.values()), review

rows, review = handover([a, c], [b], "2026-12-18", contract, contract)
assert len(rows) == 1 and rows[0]["conflict"]
assert review[0]["reason"] == "date_mismatch"
assert not handover([a], [b], "2026-12-18", None, contract)[0]
print(rows, review)
```

合成例子中同一根有两次不同价格，归档只保留一个 chosen，同时 observations 保存两个观察版本并标记 conflict。历史优先是示例政策，不意味着历史响应永远正确。生产实现可将冲突送人工核查而不自动选用；至少不能悄悄丢掉冲突证据。跨日分时则单独进入 review，绝不改日期后塞回目标日。

## 5. 收盘归档验收清单

先报告两端实际最早最晚时间、日期集合、重复键数、价格冲突数、拒绝数和口径核查状态，再报告成功写入根数。任务中断后重放应使用相同键，并保留此前版本；不能每次生成一个新的归档ID导致重复。

归档查询成功不证明最后一根已最终定稿，延迟修订仍须按版本政策处理。完整响应在授权允许范围内本地保存，派生展示只读取通过合同门禁的部分。此流程只解决交接一致性，不恢复逐笔成交，也不承诺历史完整或自动闭合判断。

## 6. FAQ

**Q：1. 分时方法能补昨天吗？**

**A：** 所核对版本的 intraday 方法是当日接口且无日期参数。历史日期应使用具备相应权限的历史查询，不能给分时方法添加不存在的参数。

**Q：2. 历史返回更多行就直接覆盖吗？**

**A：** 先确认口径，再按键核对。更多行不等于更可靠，冲突行和跨日行都需要单独记录。

**Q：3. 怎样判断交接完成？**

**A：** 合同已确认、目标日期匹配、重复和冲突有去向、缺口已披露，并保存所选版本；单看程序没有异常不足以确认完成。

## 7. 小结

先确认两端描述的是同一种五分钟记录，再建立包含口径的唯一键。重复写入、版本修订和跨日污染分别有记录，交接过程才可追溯。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
