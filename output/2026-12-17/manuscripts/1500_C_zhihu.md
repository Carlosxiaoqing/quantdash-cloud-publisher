# 把30只股票的最后一行拼起来，为什么不一定是同一天的收盘价？

**一句话回答：** 每只股票“最后一行”的日期可能不同；同日截面需要逐只证明目标交易日存在且唯一，不能靠取尾行或前值填充拼出表面完整的名单。

## 1. 表格齐了，观察时点却没有齐

原来的脚本按某一天得到一批股票数据，换成逐股历史后，很容易对每只股票调用`tail(1)`。其中一只没有目标日记录，便会带着前一天的收盘价进入同一张表。最终30行都在，日期混合的问题却被藏了起来。

这个错误会让排序、横向比较和行业汇总失去共同观察时点。若再前填，缺记录还会变成“当天价格没有变化”。因此，应先承认一个事实：批量查询是请求组织方式，不是历史截面正确性的保证。

这里讨论的是你明确定义的30只股票研究名单，不把当前`CN_Stock`快照叫作历史全市场，也不声称它等于某个指数在当时的成分。名单来源和版本应该保留在最终报告中。

## 2. 三个条件比“返回30条”更重要

第一，标的身份与原名单一一对应，缺成员不能从分母中消失。第二，每只股票在目标交易日恰好一条有效记录。第三，周期、复权和日期解释必须统一，而不是让默认参数替你决定。

QuantDash SDK 0.1.0的`klines.batch`有`period`、`start_time`、`end_time`、`adjust`与原始字典返回选项。请求可以显式设置`1d`和`none`，时间使用毫秒；真正是否返回了目标日，仍要检查实际内容。

| 看见的情况 | 本例给出的结论 |
| --- | --- |
| 没有请求股票的条目 | 缺标的 |
| 有该股，但日期是前一天 | 缺目标日 |
| 同一天出现两条 | 日期不唯一 |
| 只有一条目标日，但价格非法 | 字段不合格 |
| 一条正确目标日记录 | 该股在本地规则下通过 |

## 3. 一个读者可以核对的离线小实验

示例中的三只股票、价格和日期是合成数据，重点是复核日期规则。完整30只名单使用同一方法，不需要改变验收定义。这里故意不访问网络，也不会生成虚构的接口执行结果。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from math import isfinite

SH = ZoneInfo("Asia/Shanghai")
DAY = "2026-12-01"

def local_date(stamp):
    if isinstance(stamp, bool) or not isinstance(stamp, int) or stamp <= 0:
        raise ValueError("毫秒时间戳不合要求")
    return datetime.fromtimestamp(stamp / 1000, SH).date().isoformat()

def extract_one(symbol, payload, target):
    if payload is None:
        return None, "missing_symbol"
    times, prices = payload.get("timestamp"), payload.get("close")
    if not isinstance(times, list) or not isinstance(prices, list) or len(times) != len(prices):
        return None, "invalid_arrays"
    dates = [local_date(value) for value in times]
    matches = [i for i, value in enumerate(dates) if value == target]
    if len(matches) != 1:
        return None, "missing_target" if not matches else "duplicate_target"
    if any(value != target for value in dates):
        return None, "outside_single_day_query"
    price = prices[matches[0]]
    if (not isinstance(price, (int, float)) or isinstance(price, bool)
            or not isfinite(price) or price <= 0):
        return None, "invalid_price"
    return {"symbol": symbol, "date": target, "close": price}, None

stamp = int(datetime(2026, 12, 1, 15, tzinfo=SH).timestamp() * 1000)
watch = ["600519.SH", "000001.SZ", "920002.BJ"]
raw = {watch[0]: {"timestamp": [stamp], "close": [100]},
       watch[1]: {"timestamp": [stamp - 86400000], "close": [10]}}
rows, failures = [], []
for symbol in watch:
    row, reason = extract_one(symbol, raw.get(symbol), DAY)
    if reason:
        failures.append({"symbol": symbol, "reason": reason})
    else:
        rows.append(row)
assert len(rows) == 1 and len(failures) == 2
bad = {"timestamp": [stamp, stamp], "close": [100, 101]}
assert extract_one(watch[0], bad, DAY)[1] == "duplicate_target"
print("原始名单数:", len(watch), "通过:", rows, "未通过:", failures)
```

这里不会因为第二只股票有旧价格，就把旧价格拿来充数；第三只完全没有返回，也仍在失败名单里。不同失败保留不同原因，下一次排查才知道应该找请求范围、字段还是目标日期。

## 4. 真正取30只时怎样保持同一观察日

先保存一份去重后的完整代码文件，精确到市场后缀，并记录它只是研究名单。目标日应来自可靠交易日历，且是已经结束的日期。按上海时区构造当天00:00到次日00:00减1毫秒窗口，再对同一组参数调用`klines.batch`。

拿到数据后，不论返回数量看起来多齐全，都使用逐股验收器。批量请求失败应保留实际错误，不能改成“这些股票当天都没有行情”。若部分股票通过而你仍选择继续研究，应将实际覆盖数和失败清单同时展示。

SDK能组织批量请求，不代表账号一定能查这些股票或这个区间，也不代表历史名单天然正确。不要把当前股票池当过去的点时范围，尤其不要在研究退市、成分变化时忽略这一层偏差。

## 5. FAQ：常见问题

**Q：1. 缺一天但前一天价格可用，为什么不能先补上？**

**A：** 可以另做明确标注的估值延用表，但那不是目标日真实收盘截面。两种数据产品要分开，不能让前填结果保留原来的名称。

**Q：2. 多传一个count就能保证目标日吗？**

**A：** 不能。数量参数不能替代窗口和日期验收，最后一条也不保证属于目标日。原始时间戳和唯一性仍应保留检查。

**Q：3. 30只全通过后，能直接当历史市场样本吗？**

**A：** 只能当这份名单的有效截面。它是否具备代表性、是否使用未来成分以及是否漏掉退市股票，需要另一个研究范围证明。

## 6. 小结

名单有30个成员，不代表表里30个尾行属于同一天。把日期验收放在拼表之前，明确什么缺失、什么重复，才不会让“完整表格”掩盖不一致的观察时点。

## 7. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
