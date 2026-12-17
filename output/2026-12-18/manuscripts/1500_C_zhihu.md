# 买二比买一低两格，是盘口丢包了吗？

**一句话回答：** 看到10.00后直接出现9.98，不能立刻说接口漏了9.99；盘口是可见挂单价位，价格网格与连续档位是两个概念。

## 1. 先问：你在等什么样的“五档”

如果预期的是五个连续价格格子，就会把空价位误认为缺包。实际可见买卖档位可能跨过没有挂单的价格。即使已确认步长0.01，10.00到9.98只说明跨了两个允许的价格单位，不说明中间一定存在委托，更不说明有人撤单。

真正需要优先排查的结构问题，是价格数组和数量数组不能一一对应。还有一种更容易忽略的情况：目前根本没有可靠的步长资料。把这些都标成“坏盘口”，不仅误报很多，也会失去下一步排查方向。

## 2. 不知道步长时，停止下结论也是正确输出

客户端证券结构中的 `ext.tick_size` 是可选项；某个证券有，不代表全部证券都有，也不代表一个数能解释所有市场价区。需要的是针对当前证券、价格范围和规则时点的明确适用性。在这之前，未知状态比默认0.01更诚实。

| 你实际知道的事实 | 可以做的判断 |
| --- | --- |
| 数组长度不同 | 数据结构需要检查 |
| 同侧价格方向不对 | 保留顺序异常，不静默排序 |
| 已知适用步长且价差整数倍 | 与该网格一致，允许跳过价位 |
| 已知步长但价差非整数倍 | 先核单位与规则，不直接改值 |
| 没有可信步长 | 只报告结构与观测，网格未知 |

## 3. 一个小数问题为什么会引发大量误报

用浮点余数检查0.01网格可能把表示误差当成异常。下面使用Decimal，从文本形式构造十进制数。两组人工对照分别相差0.02和0.005，另外测试缺步长与数组错配；这些价格并非真实盘口。

```python
from decimal import Decimal, InvalidOperation

def check_side(prices, volumes, tick_size, descending, step_applies=False):
    if len(prices) != len(volumes) or not prices:
        return {"status": "array_incomplete"}
    try:
        p = [Decimal(str(x)) for x in prices]
        v = [Decimal(str(x)) for x in volumes]
    except InvalidOperation:
        return {"status": "numeric_invalid"}
    if any(not x.is_finite() or x <= 0 for x in p) or any(not x.is_finite() or x < 0 for x in v):
        return {"status": "value_invalid"}
    gaps = [a-b if descending else b-a for a, b in zip(p, p[1:])]
    if any(x <= 0 for x in gaps):
        return {"status": "side_order_invalid"}
    if tick_size is None or not step_applies:
        return {"status": "step_unknown", "levels": len(p)}
    try:
        tick = Decimal(str(tick_size))
    except InvalidOperation:
        return {"status": "step_unknown"}
    if not tick.is_finite() or tick <= 0:
        return {"status": "step_unknown"}
    aligned = all(gap % tick == 0 for gap in gaps)
    return {"status": "grid_aligned" if aligned else "step_or_unit_review",
            "levels": len(p), "gap_in_ticks": [str(x/tick) for x in gaps]}

# 人工价位，0.01仅是这个场景已知适用的步长。
assert check_side([10.00, 9.98], [100, 200], "0.01", True, True)["status"] == "grid_aligned"
assert check_side([10.00, 9.995], [100, 200], "0.01", True, True)["status"] == "step_or_unit_review"
assert check_side([10.00, 9.98], [100, 200], None, True)["status"] == "step_unknown"
assert check_side([10.00, 9.98], [100], "0.01", True, True)["status"] == "array_incomplete"
print(check_side([10.00, 9.98], [100, 200], "0.01", True, True))
```

`grid_aligned`不是完整有效的同义词。它只说在已声明适用的步长下，相邻可见价格的差满足整数倍关系。时间是否陈旧、卖侧是否合理、是否有足够档位给后续指标使用，都需要另外验收。

## 4. 接口接入时，不要提前打开“已确认”开关

QuantDash可以分别读取单标的盘口和证券资料。下面保留完整证券身份，并把步长适用开关留在False，等实际资料确认后再开启；这一步不能由“字段非空”自动替代。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    book = qd.depth.get("600000.SH")
    instrument = qd.instruments.get("600000.SH")
if book.get("symbol") != instrument.get("symbol"):
    raise ValueError("盘口与元数据证券不一致")
tick = instrument.get("ext", {}).get("tick_size")
# 只有另外核实该标的和当前价区适用固定步长后，才能把step_applies设为True。
result = check_side(book["bid_prices"], book["bid_volumes"], tick,
                    descending=True, step_applies=False)
print({"symbol": book["symbol"], "timestamp": book["timestamp"], "check": result})
```

盘口时间应一并留下，证券规则也应有有效范围。港股不同价区等情形可能需要分段步长规则，单个扩展字段不能被无限外推。不要因为教程使用A股代码，就认为同一判断可以无条件跑遍所有市场。

## 5. 如何处理不通过的报价

保留原数组和错误类别，检查代码映射、价格单位、货币、解析小数及规则资料，再决定是否将该观测排除。不要把9.995四舍五入为一个方便的网格点，也不要在10.00和9.98之间补一条零数量委托；这会把校验器变成造数据程序。

同样不能把价位稀疏当作成交方向预测。五档只描述当时可见的价量，并没有逐笔、完整委托簿和自己的队列位置。若研究需要成交模拟或主力行为判断，必须增加相应资料，不是给网格检查起一个更强的名字。

## 6. FAQ

**Q：1. 为什么网格检查允许跳过一个价格？**

**A：** 规则约束价格可落在哪些点，不要求每个点都有挂单。相邻可见档位可以相差多个tick。

**Q：2. 数量为零和数量缺失是一回事吗？**

**A：** 不是。缺失意味着未知，零是一个明确数值；具体接口如何表达空档需核对，不应让默认填零抹掉差异。

**Q：3. 能不能先把盘口排序后再检查方向？**

**A：** 那会隐藏响应或解析的顺序异常。应先检查并保留原顺序，只有明确的展示步骤才使用派生排序结果。

## 7. 小结

先辨别缺的是挂单、数组元素，还是规则依据。价格步长是帮助解释数据的条件，不是把所有盘口修成连续五格的工具。

## 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
