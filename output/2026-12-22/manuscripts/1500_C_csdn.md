# Python分钟事件窗口：固定时区、左右端点与实际匹配行

**一句话回答：** 先规定事件时刻与时间标签，再用本地左闭右开区间筛选；没有匹配行就保留缺口，不能偷偷向前后挪事件。

## 1. “十点左右”无法成为可重现输入

复盘笔记只写十点左右，两个人可能分别取09:59或10:01作为中心。再加上接口包含端点方式、时区和bar标签不同，得到的窗口就会变化。事件窗口必须有明确身份：证券、事件时刻、时区、周期、标签语义和左右规则。

还要区分两种需求：墙钟前后两分钟，或按可用交易记录取前后两根。午休时这两者差别很大。本文采用墙钟区间，目标是暴露缺口，不将下午第一条移到上午事件旁边充数。若业务需要交易根窗口，应另建版本并说明跨会话规则。

## 2. 查询稍宽范围，再本地确定端点

下面通过QuantDash的历史一分钟方法获取候选范围。end_time和start_time按带上海时区的时刻转换为毫秒；本地筛选决定最终是否包含边界，避免依赖尚未核实的服务端包含规则。

```python
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
event = datetime(2026, 12, 18, 10, 0, tzinfo=zone)
qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frame = qd.klines.get("600000.SH", period="1m",
    start_time=int((event-timedelta(minutes=10)).timestamp()*1000),
    end_time=int((event+timedelta(minutes=11)).timestamp()*1000),
    adjust="none", to_dataframe=True)
print(frame[["timestamp", "trade_time", "close"]])
```

真实调用前应安装quantdash、配置环境密钥及确认账户分钟权限。这里的代码只是输入路径，没有实际行情输出；当前示例只讨论A股参数，不依据方法存在就推断港美历史分钟可用。时间标签如果尚未确认，复盘可以显示响应，但不能解释成已确定的事件前后区间。

## 3. 窗口结果携带可复查合同

|字段|用途|
|---|---|
|event、timezone|还原用户给定时刻|
|left_inclusive|左端包含|
|right_exclusive|右端不包含|
|exact_match|是否存在事件标签|
|rows|实际选中的记录|
|missing_labels|按本地期望网格未出现的位置|

missing_labels只是墙钟网格差异，不代表这些分钟理应成交，也不构成接口缺陷证据。若事件发生在休市期间，空窗口可能是合理结果。事件时间本身也可能是用户估计，需保留来源与精度，而不是替用户编一个毫秒级真实发生时间。

## 4. 完整的三类边界示例

```python
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

zone = ZoneInfo("Asia/Shanghai")
def at(hm):
    return datetime.fromisoformat("2026-12-18T"+hm).replace(tzinfo=zone)

def window(rows, event, radius=2):
    if event.tzinfo is None:
        raise ValueError("event_timezone_required")
    if len({r["time"] for r in rows}) != len(rows):
        raise ValueError("duplicate_label")
    left, right = event-timedelta(minutes=radius), event+timedelta(minutes=radius)
    selected = sorted([r for r in rows if left <= r["time"] < right], key=lambda r:r["time"])
    expected = [left+timedelta(minutes=i) for i in range(radius*2)]
    actual = {r["time"] for r in selected}
    return {"event": event.isoformat(), "timezone": str(event.tzinfo),
            "left_inclusive": left.isoformat(), "right_exclusive": right.isoformat(),
            "exact_match": event in actual, "rows": selected,
            "missing_labels": [t.isoformat() for t in expected if t not in actual]}

# 合成标签。这里已假定标签合同确认，不代表实际交易时段。
rows = [{"time": at(hm), "close": i+10} for i,hm in enumerate(
        ["09:58:00", "09:59:00", "10:00:00", "10:01:00", "10:02:00"])]
a = window(rows, at("10:00:00"))
b = window([{ "time": at("11:29:00"), "close":10},
            { "time": at("13:00:00"), "close":11}], at("11:30:00"))
c = window([], at("10:00:00"))
assert len(a["rows"]) == 4 and a["exact_match"]
assert not b["exact_match"] and len(b["rows"]) == 1
assert not c["rows"] and len(c["missing_labels"]) == 4
print(a, b, c)
```

合成第一组包含右端10:02，但最终区间排除它；第二组用稀疏标签展示中间没有记录时不跨到下午凑满；第三组全空仍保留四个期望位置。这里的日期及时段不是官方日历。生产接入需要核对所有记录时区、周期和bar标签，再交给这个选择器。

## 5. 两根的含义要在图上保持一致

如果标题写“前后两根”，正文应明确到底是墙钟两分钟还是实际存在的交易bar。本例一分周期以事件标签为中心，取前两分钟和事件起的两个分钟位置，右端不包含；若事件正好落在一根内部，必须先定义如何锚定，不能随手floor后丢掉实际事件时刻。

研究观察可以使用事件之后的数据，在线信号却不能在事件时就消费未来bar。回放结果应带观察版本、真实匹配时间和缺项说明，不支持从窗口截图推断信息因果关系、成交路径或投资建议。

## 6. FAQ

**Q：1. 午休事件为什么没有四根？**

**A：** 本文按墙钟时间取窗口，不跨午休寻找更多交易行。没有记录就显示缺口。

**Q：2. 接口已经传时间范围，为什么本地还过滤？**

**A：** 本地明确左右端点，并核对实际返回行，避免服务端范围语义不明或多返回边界影响复现。

**Q：3. 事件不是整分钟怎么办？**

**A：** 保留实际事件时刻，另行定义标签锚定或窗口政策，并输出实际匹配标签，不能静默改写事件时间。

## 7. 小结

窗口由可保存的合同定义，而不是由“差不多”决定。时区、端点、实际行和缺口一起输出，复盘才可被别人重复。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
