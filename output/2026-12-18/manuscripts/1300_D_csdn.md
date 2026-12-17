# 5分钟OHLC不能还原止盈止损顺序：两种撮合情景与成本检查

**一句话回答：** 一根5分钟K线同时碰到止盈和止损时，OHLC无法告诉你先后顺序，应保留无法判序标记并报告有利、保守两种假设结果。

## 1. 同一根bar，可能对应两条相反路径

开100、最高106、最低94、收101，既可能先跌到止损95再上涨，也可能先涨到止盈105再下跌。四个价格只说明区间，不说明经过顺序。如果回测总选盈利那条路径，策略可能看上去很好，却没有相应的成交证据。把bar进一步切成5分钟可以减少部分信息损失，但不能消灭单根内的路径歧义。

本文讨论已持有、在该bar允许卖出的仓位。A股当天买入通常受T+1约束，不能看到当日分钟线就假设买入后随时卖出。涨跌停、停牌、挂单量、排队和实际冲击也不会由OHLC自动体现。这里给出的区间是指定理想撮合规则下的敏感性范围，不是真实成交价格的严格上下界。

## 2. 先固定撮合规则与不能卖的状态

需要按顺序判断：持仓是否可卖，开盘是否已越过阈值，然后才判断区间是否触碰止损、止盈。跳空不能假设成交在已经跨过去的止损价；本例按开盘价作演示假设。单触发按阈值成交也忽略队列和流动性，必须明确。若没有触发则继续持有，不能把收盘自动当出场价。

| 情况 | 演示处理 | 仍未知的部分 |
| --- | --- | --- |
| 当日不可卖 | 不出场 | 后续可卖日路径 |
| 开盘越过阈值 | 开盘价假设 | 实际可成交量与冲击 |
| 只触发一侧 | 阈值价假设 | 是否真实排队成交 |
| 两侧都触发 | 保留止损/止盈两情景 | 单根内先后顺序 |
| 均未触发 | 仓位继续 | 后面bar的结果 |

## 3. 用三根人工bar检验路径歧义

完整例子包括同时触发、单独止损和单独止盈，另测不可卖状态。成本使用演示费率和固定出场滑点，不代表真实券商税费。这里没有把不同bar连成完整交易序列，也没有在多个独立事件间共享资金，所以不能把输出直接称为策略回测收益。

```python
import math

def exit_interval(bar, stop, target, can_sell=True):
    o, h, l, c = (float(bar[k]) for k in ("open", "high", "low", "close"))
    if not all(map(math.isfinite, [o, h, l, c, stop, target])):
        raise ValueError("非有限价格")
    if not (0 < l <= min(o, c) <= max(o, c) <= h) or not 0 < stop < target:
        raise ValueError("OHLC或阈值关系无效")
    if not can_sell:
        return {"status": "not_sellable", "low": None, "high": None, "ambiguous": False}
    # 已持有且可卖；跳空按开盘价，仍只是理想化成交假设。
    if o <= stop or o >= target:
        return {"status": "gap_exit", "low": o, "high": o, "ambiguous": False}
    hit_stop, hit_target = l <= stop, h >= target
    if hit_stop and hit_target:
        return {"status": "path_unknown", "low": stop, "high": target, "ambiguous": True}
    if hit_stop or hit_target:
        p = stop if hit_stop else target
        return {"status": "one_trigger", "low": p, "high": p, "ambiguous": False}
    return {"status": "still_holding", "low": None, "high": None, "ambiguous": False}

# 人工bar：同时触发、只止损、只止盈。
bars = [{"open": 100, "high": 106, "low": 94, "close": 101},
        {"open": 100, "high": 102, "low": 94, "close": 99},
        {"open": 100, "high": 106, "low": 98, "close": 104}]
results = [exit_interval(b, stop=95, target=105) for b in bars]
assert results[0]["ambiguous"] and results[0]["low"] == 95 and results[0]["high"] == 105
assert sum(r["ambiguous"] for r in results) == 1
assert exit_interval(bars[0], 95, 105, can_sell=False)["status"] == "not_sellable"
entry, fee_rate, slippage = 100, 0.001, 0.2
for r in results:
    if r["low"] is not None:
        # 固定入场100；出场扣固定滑点，买卖两侧均扣演示费率。
        r["return_low"] = ((r["low"] - slippage) * (1-fee_rate)) / (entry*(1+fee_rate)) - 1
        r["return_high"] = ((r["high"] - slippage) * (1-fee_rate)) / (entry*(1+fee_rate)) - 1
print(results)
```

同时触发时，`return_low` 和 `return_high` 之间的距离，直接显示选择先后顺序对结果的影响。计算完整回测时，要让每个情景独立维护仓位、现金和可卖数量，不能只把每笔最有利收益相加，因为出场时间改变会影响后续是否有资金入场。

## 4. 接入有权限的5分钟历史价

QuantDash客户端的历史K线入口接受 `period="5m"` 和 `adjust="none"`。价格撮合研究通常需要原始价格与当时交易限制一致，不能混用调整后价格去比较真实限价。读者可在有对应历史分钟权限时按固定窗口取样；数量不代表完整年限，分钟覆盖也不能无条件推广到所有市场。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    frame = qd.klines.get("600000.SH", period="5m", adjust="none",
                            count=100, to_dataframe=True)
# 按timestamp排序并检查重复/缺失，另外输入持仓可卖状态和交易限制。
```

真实程序应检查时间戳顺序、OHLC包络、零或缺失字段，保存请求条件与原始返回。没有分钟记录的时段不应补造一根“无波动K线”；它可能是不交易、权限、截断或数据缺失，原因需要单独核实。

## 5. 报告不能只剩一条收益曲线

至少同时披露双触发bar数、涉及的交易数、两种路径规则、不可卖或交易受限的排除数，以及成本参数。若双触发对结论影响很大，下一步需要更细粒度、来源可靠的数据和更准确的成交模型，而不是继续调参数把差距抹平。更细数据也未必有自己的委托队列信息，仍然不能承诺还原真实成交。

## 6. FAQ

**Q：1. 收盘接近最高价，能否说明先止损再止盈？**

**A：** 不能。终点位置无法唯一决定经过路径，任何固定推断都应作为假设而不是事实。

**Q：2. 最不利情景是不是绝对最坏结果？**

**A：** 只是在本例可成交、费用及价格规则下更保守。真实流动性、跳空、拒单和连续跌停可能超出这个范围。

**Q：3. 增加滑点就能替代路径建模吗？**

**A：** 不行。滑点调整成交价格，路径决定先触发哪个退出条件，两个误差来源应分别处理和报告。

## 7. 小结

缺少逐笔路径时，应把不确定性写进输出而非藏在撮合顺序里。先后两种情景、无法判序次数和交易约束，让分钟回测的结论边界可以被检查。

## 8. 参考

- [QuantDash SDK 0.1.0历史K线参数](https://pypi.org/project/quantdash/0.1.0/)
