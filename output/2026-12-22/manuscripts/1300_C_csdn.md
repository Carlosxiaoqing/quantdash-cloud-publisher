# Python回撤报告保留峰点来源：展示窗与高点回看窗分开

**一句话回答：** 计算回撤的高点窗口应独立于图表展示窗；每个时点都输出当时已知峰值及其日期，避免重开程序后悄悄重置。

## 1. 问题出在看见了什么，不在公式

程序昨天读了一年的价格，今天只加载近20天，图上的价格完全一样，回撤却变了。常见原因是高点被截断，新的最高价只是短窗口内最高价。两个结果可以各自算对，但它们回答的不是同一个问题。

给报告明确两组范围：峰值回看从哪天开始，图表从哪天展示。回撤的峰值在回看范围内按时间累积，只有展示过滤在最后进行。若先过滤再cummax，窗口外的峰值就永久丢失。即便保存了峰值状态，也要说明它从哪个范围、哪种价格口径得来。

## 2. 取两份数据前先固定共同条件

以下查询框架用于同一标的不复权日线，时间按上海时区转换为毫秒。start_time不同，symbol、period、end_time和adjust应一致。示例不声称返回范围完整，也不保证较长查询覆盖全部上市历史。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
z = ZoneInfo("Asia/Shanghai")
def ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=z).timestamp()*1000)
common = dict(period="1d", end_time=ms("2026-12-19"), adjust="none", to_dataframe=True)
anchor = qd.klines.get("600000.SH", start_time=ms("2026-09-01"), **common)
view = qd.klines.get("600000.SH", start_time=ms("2026-12-01"), **common)
print({"anchor_rows": len(anchor), "view_rows": len(view)})
```

两个独立查询有不同观察时点，可能遇到数据修订。严谨报告应核对重叠区价格是否一致；不一致时保存两个版本并停止混合。更便于复查的做法是保留同一份长范围输入，再在本地派生展示窗，独立短窗查询只用于一致性核对。

## 3. 输出列让峰值可以解释

|字段|含义|
|---|---|
|drawdown|当日价格相对截至当日峰值的比例减一|
|peak_day|峰值首次出现的日期|
|peak_price|所用价格口径下的峰值|
|peak_inside_view|峰点是否在当前可见窗内|
|anchor_start|回看起点，不能省略|

当价格重新创出新高，峰点会进入视窗；同价是否更新日期需固定政策，本文保留最早日期。若要展示比例百分数，应再乘100并标注单位。不要将0.05这种比例直接加上百分号。

## 4. 完整的因果峰值示例

```python
from datetime import date
from math import isfinite

def report(history, view_start, view_end):
    rows = sorted(history, key=lambda r: r["day"])
    if len({r["day"] for r in rows}) != len(rows):
        raise ValueError("duplicate_day")
    peak = None
    output = []
    for r in rows:
        d, p = date.fromisoformat(r["day"]), r["close"]
        if not isinstance(p, (int, float)) or not isfinite(p) or p <= 0:
            raise ValueError("invalid_close")
        if d > view_end:
            continue
        if peak is None or p > peak[1]:
            peak = (d, p)  # 同价峰值保留最早日期。
        if view_start <= d:
            output.append({"day": d.isoformat(), "close": p,
                           "drawdown": p/peak[1]-1,
                           "peak_day": peak[0].isoformat(), "peak_price": peak[1],
                           "peak_inside_view": view_start <= peak[0] <= view_end})
    return output

# 两条合成曲线拥有相同可见片段，但窗口外的峰值不同。
visible = [{"day": "2026-12-17", "close": 90}, {"day": "2026-12-18", "close": 95}]
a = report([{"day": "2026-11-30", "close": 100}]+visible,
           date(2026,12,17), date(2026,12,18))
b = report([{"day": "2026-11-30", "close": 120}]+visible,
           date(2026,12,17), date(2026,12,18))
assert a[-1]["drawdown"] != b[-1]["drawdown"]
assert not a[-1]["peak_inside_view"] and not b[-1]["peak_inside_view"]
print(a, b)
```

两个例子的可见价格都是90和95，差别只有视窗之前的峰点。结果自然不同，报告也同时保留100或120的峰价。算法按日期推进，不用后一天的高点计算前一天回撤；未来行被排除，重复日期和非法价格显式拒绝。这里检查的是窗口定义，不是再讨论一个全区间最大回撤统计。

## 5. 缓存与展示范围变更的验收

缓存对象应绑定symbol、period、adjust、回看起点、截止和观察版本，避免复用同名变量时继承旧峰值。若缩短展示窗，可以复用已确认的长范围；若改变复权或回看起点，必须重算并生成新的报告身份。

不足历史只能称“已取得回看范围内的高点”，不能写“历史最高”。缺失日期不自动补价，已取得价格的峰值不代表缺失区间没有更高价格。不支持凭此判断买卖时机或还原持仓收益；持仓成本、现金流、分红和费用是另外的账本。

## 6. FAQ

**Q：1. 图表只显示20日为什么还要更早价格？**

**A：** 如果定义是相对更长回看范围的峰值，显示窗之前的数据就是计算依赖，不能因图表隐藏就删除。

**Q：2. 峰值持久化之后就不用重算了吗？**

**A：** 需确认输入范围和复权未变，且价格没有修订。否则旧状态可能不再对应当前报告。

**Q：3. 两个报告不同哪个错了？**

**A：** 先比较峰值范围、价格口径和数据版本。范围不同可能都算对，但不能用相同标题当成可直接比较的指标。

## 7. 小结

让峰点日期、峰价、回看起点和视窗内外标记一起出现。这样回撤变化有据可查，展示范围不会悄悄改写计算范围。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=drawdown&utm_source=csdn)
