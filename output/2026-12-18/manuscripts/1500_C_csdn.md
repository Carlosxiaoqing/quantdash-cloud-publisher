# 五档盘口跳价怎样验：Decimal步长检查与三类缺项状态

**一句话回答：** 五档展示的是有挂单的价位，不保证相邻价位连续；先检查数组配对，再在步长确实适用时验证价差是否为tick_size整数倍。

## 1. 跳过一个价位不等于少收到一档

买一10.00、买二9.98，中间9.99可能根本没有可见挂单。假定步长0.01且确实适用于该证券价区，两者相差两个tick，这是正常的价格网格关系，不能仅据此认定丢包。另一个情况是价格数组五个、数量数组四个，这才是结构不配对，需要先检查响应与解析。

还存在第三类：不知道步长或不知道其适用价区。此时不能把价差不等于0.01当成错误，也不能借本地默认值给所有市场盖章。尤其涉及跨市场或随价格区间变化的规则，单个扩展字段不足以替代完整规则说明。

## 2. 三类问题使用不同状态

QuantDash盘口结构保留买卖两侧价格、数量与时间戳；证券元数据的扩展项声明了可选 `tick_size`。可选意味着可能缺失，不应以0.01补上。即使拿到一个正步长，也要确认它对应当前标的及价区后才进行网格判断。

| 观察到的情况 | 本例状态 | 不应得出的结论 |
| --- | --- | --- |
| 价格与数量长度不配对 | array_incomplete | 不能直接定位网络丢包 |
| 步长缺失或适用性未知 | step_unknown | 不能宣判价格坏了 |
| 正常相差多个tick | grid_aligned | 不证明中间有人撤单 |
| 非整数倍或单位疑问 | step_or_unit_review | 不自行修正报价 |
| 买价未递减或卖价未递增 | side_order_invalid | 不靠排序掩盖观测顺序 |

## 3. 十进制比较，避免浮点余数误报

二进制浮点数无法精确表示很多小数价格，直接计算 `(10.00-9.98)%0.01` 容易留下微小余数。下面从字符串构建Decimal，用十进制价差检查整数倍。状态只描述当前规则下的验收，不会替真实规则作保证。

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

人工样例使用两个可见档位，是为了聚焦价差和数组关系，不宣称它就是完整五档。真实任务若要求五档齐全，还要另外核对可见档数。档位少、数组错配和相邻档位跨度大，是三个不同指标，不能都归到“缺档”。

## 4. 分别读取盘口与证券元数据

有相应权限时，读者可以这样接线。盘口中的symbol与元数据必须一致；保留盘口timestamp，防止把过期步长或其他证券的资料误接进来。代码默认 `step_applies=False`，让尚未确认的适用性明确停留在未知状态。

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

拿到元数据不代表它包含完整分档步长表。港股跨价区、特殊证券和规则生效日期都可能需要更细资料；不能把600000.SH的演示步长套到00700.HK。若官方资料确认当前固定步长，可显式开启检查并记录依据与时间，而不是以接口能返回数据为充分条件。

## 5. 保留原报价，诊断不做修价

发现非整数倍时，先核对价格单位、货币、证券身份、有效规则和解析精度。不要将9.995直接四舍五入成10.00让检查通过，也不要把多个tick的跨度补成不存在的挂单。修改会让后续流动性指标失去观测依据。

同一份盘口也不能解释逐笔成交或委托意图。可见挂单可能变化，数量单位和时点仍需核对；仅由稀疏价位推断“主力吸筹”没有足够证据。可靠输出应包括原数组、适用步长、判断状态和未确认原因，便于追溯。

## 6. FAQ

**Q：1. 相差两个tick是不是缺了一档数据？**

**A：** 不一定，中间价位可能没有可见挂单。价格网格允许整数倍跳跃，档位连续性不能靠步长直接推出。

**Q：2. tick_size字段没有返回，能否按市场常识补一个？**

**A：** 不应在通用程序里默认补值。可以在确认具体证券规则后提供带依据的输入，否则保留未知。

**Q：3. 只有买档网格正确，能否称盘口完整有效？**

**A：** 还不能。卖档、价量配对、时间、跨侧关系和所需可见档数都需要各自检查，单侧网格只是一个条件。

## 7. 小结

报价网格检查帮助识别口径疑点，不会凭空重建缺失订单。把价位跳跃、结构缺项和步长未知分开，才能减少误报并保留真实观测。

## 8. 参考

- [QuantDash SDK 0.1.0盘口与证券结构](https://pypi.org/project/quantdash/0.1.0/)
