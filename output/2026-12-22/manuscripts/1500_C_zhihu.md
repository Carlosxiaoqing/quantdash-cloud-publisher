# 同一条日内信号，为什么别人截出来的K线和你不一样？

**一句话回答：** 先把事件时间和截取规则写成数据，再看K线；没有记录的边界应如实为空，而不是把中心移动到最近一根。

## 1. 复盘截图缺的通常是规则

一句“信号出现在十点附近”对交流很方便，对程序却不够。十点是上海时区还是机器时区，标签代表区间开始还是结束，截取时是否包含十点后的第二分钟，这些细节都会改变图上内容。截图本身无法补回这些信息。

我会先写清事件由谁提供、精度到哪一级，保留事件原始时刻，再定义匹配政策。整分钟事件可以精确找标签，非整分钟则需要明确锚定；两者不要共享一个看似精确的时间字段却隐藏了转换。

## 2. 你需要的是两分钟，还是两条记录

这是最关键的选择。午休附近，墙钟两分钟可能只有一条甚至没有记录；前后两条交易记录却可能跨到下午。它们都能被程序实现，但研究含义不一样。本文坚持墙钟窗口，只显示真实落在范围内的记录。

|约定|本文选择|
|---|---|
|事件时区|显式Asia/Shanghai|
|窗口区间|左端包含、右端排除|
|缺少标签|记录缺失，不凑数|
|找不到中心|exact_match为False|
|跨会话|不自动改为交易根窗口|

期望分钟网格不是交易日历。空位可能来自会话安排、数据权限或其他因素，只能提示需要核对，不能一律叫缺失成交。

## 3. 接口只负责候选数据，窗口由本地裁定

下面用QuantDash查询一段明确的一分钟候选范围。代码没有执行联网查询，日期与代码为演示参数，权限和真实可用范围仍要实际确认。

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

返回后检查timestamp、市场日期和标签合同。即使查询范围已经传给接口，也要在本地执行最终端点规则，并保存实际最早最晚时间。这里不支持把历史查询能力扩展解释为所有市场分钟覆盖，或把接口数据当成事件发生时间的证明。

## 4. 把实际匹配直接放进结果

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

示例用合成时间验证三件事：右端确实被排除，稀疏区间不会向下午找替代，空输入仍有完整的窗口说明。若落地数据含重复标签，应先处理版本冲突，不能让字典覆盖后看上去只有一条。代码未运行，断言是供读者检查合同的示范。

## 5. 复盘可以看未来，在线预测不可以

事后观察信号之后的两分钟是正常研究需求，但不能在同一报告中冒充信号发出时已经知道的特征。应区分决策时点输入与事件后观察，训练标签也需要单独管理。

最后保存输入版本、事件来源精度、窗口政策、实际行和未匹配位置。别人拿到这些资料，才能判断差异来自数据版本还是截取规则。研究窗口不支持证明事件导致了价格变化，更不能据此还原一根内的成交先后或给出交易结论。

## 6. FAQ

**Q：1. 直接找最近时间戳不就行了吗？**

**A：** 那是另一项匹配政策，可能移动事件中心，必须输出偏移和容许范围，不能当精确匹配。

**Q：2. 图上的空白需要补齐吗？**

**A：** 按本文墙钟定义保留空白，先查会话和数据条件；补旧值会改变观察对象。

**Q：3. 没有公开事件来源能写吗？**

**A：** 可以研究用户自定信号，但要注明事件来自本地记录，不能伪称公告或新闻的真实发生时刻。

## 7. 小结

让复盘先回答“怎样截取”，再回答“看到了什么”。真实空白和未匹配状态也是结果的一部分。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
