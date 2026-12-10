# 双均线加一道长期趋势条件，会更好吗？用同区间回测比较5/20/120

**一句话回答：**可以把MA5上穿MA20的入场，再加上“信号日收盘高于MA120”的条件，而死叉退出保持不变。是否更好要在相同预热、同一评价区间、下一开盘执行和相同成本下比较，不能因为条件叫“趋势过滤”就认为被拒绝的交易必定无效。

## 1. 拒绝一次金叉，也可能拒绝一次机会

双均线在来回震荡时可能频繁切换仓位，费用会累积。长期均线条件希望限制逆势入场，但它只能表达当前价格相对过去平均的位置，无法保证未来趋势继续。强反转初期价格尚未站上长期均线时，也可能恰好错过上涨。

本例不额外规定跌破MA120就卖。持仓后仍等待MA5下穿MA20退出，因此只改变入场条件。若把长期均线同时当止损线，就不能把收益变化全归因于“过滤进场”，需要另设实验。

## 2. 准备同一份800根日线

```bash
python -m pip install quantdash pandas numpy
# 在安全环境提供 QUANTDASH_API_KEY，稿件里不填写真实值。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
source = qd.klines.get("600519.SH", period="1d", count=800,
                       adjust="forward", to_dataframe=True)


def indicators(frame, fast=5, slow=20, trend=120):
    if not (1 <= fast < slow <= trend):
        raise ValueError("均线长度顺序不正确")
    k = frame[["trade_date", "open", "close"]].copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("交易日期存在空值或重复")
    for name in ["open", "close"]:
        k[name] = pd.to_numeric(k[name], errors="coerce")
        if not np.isfinite(k[name]).all() or k[name].le(0).any():
            raise ValueError("无法用缺失或非正价格模拟")
    k["fast"] = k["close"].rolling(fast, min_periods=fast).mean()
    k["slow"] = k["close"].rolling(slow, min_periods=slow).mean()
    k["trend"] = k["close"].rolling(trend, min_periods=trend).mean()
    k["buy_cross"] = k["fast"].gt(k["slow"]) & k["fast"].shift().le(k["slow"].shift())
    k["sell_cross"] = k["fast"].lt(k["slow"]) & k["fast"].shift().ge(k["slow"].shift())
    k["above_trend"] = k["close"].gt(k["trend"])
    return k

FAST, SLOW, TREND = 5, 20, 120
bars = indicators(source, FAST, SLOW, TREND)
```

| 决策位置 | 基础版 | 过滤版 |
| --- | --- | --- |
| 空仓入场观察 | MA5上穿MA20 | 同一金叉且close>MA120 |
| 持仓退出观察 | MA5下穿MA20 | 同一死叉，不受MA120限制 |
| 形成信号 | 当天收盘数据已知后 | 趋势条件也只用当天已知数据 |
| 交易执行 | 下一条日线开盘 | 同时刻、同成本假设 |
| 评价开始 | 120条均线已完成预热后的开盘 | 与基础版和基准一致 |

均线相等时不直接触发当前金叉或死叉，上一观察可相等。这个边界与使用大于等于作为当前条件的系统不同，验证软件结果时也要对齐，而不是只比较“5和20”两个数字。

## 3. 订单顺序比单纯shift更容易核查

```python
def run_strategy(bars, first_fill=120, filtered=False, fee=0.0013):
    if first_fill < 1 or len(bars) <= first_fill or not (0 <= fee < 1):
        raise ValueError("评价区间或费率无效")
    balance, units = 1.0, 0.0
    transactions, path = [], []
    for i in range(first_fill, len(bars)):
        known = bars.iloc[i - 1]
        next_bar = bars.iloc[i]
        allow_entry = bool(known["buy_cross"]) and (
            not filtered or bool(known["above_trend"]))
        open_px = float(next_bar["open"])
        if units == 0 and allow_entry:
            units = balance / (open_px * (1 + fee))
            balance = 0.0
            transactions.append({"action": "buy", "signal": known["trade_date"],
                                 "fill": next_bar["trade_date"], "price": open_px})
        elif units > 0 and bool(known["sell_cross"]):
            balance = units * open_px * (1 - fee)
            units = 0.0
            transactions.append({"action": "sell", "signal": known["trade_date"],
                                 "fill": next_bar["trade_date"], "price": open_px})
        path.append({"date": next_bar["trade_date"],
                     "wealth": balance + units * next_bar["close"]})
    equity = pd.DataFrame(path).set_index("date")["wealth"]
    plus_initial = pd.Series([1.0] + equity.tolist())
    return {"return": float(equity.iloc[-1] - 1),
            "mdd": float((plus_initial / plus_initial.cummax() - 1).min()),
            "one_way_orders": len(transactions),
            "closed_trades": sum(t["action"] == "sell" for t in transactions),
            "holding_at_end": bool(units > 0),
            "equity": equity, "orders": pd.DataFrame(transactions)}

base = run_strategy(bars, first_fill=TREND)
with_filter = run_strategy(bars, first_fill=TREND, filtered=True)
```

这个循环在第i天开盘只看第i−1天已经结束的收盘信号。开盘完成买入后，持有资产按当天收盘估值；样本末日收盘新出现的信号没有下一根开盘，不能凭空执行。

两套策略都从共同起点现金1开始，而不是让基础版在预热期先赚一段、过滤版还没开始。起点之前的数据只用于计算指标。若研究带入历史仓位的另一种实验，也应让双方都遵守明确的相同规则。

## 4. 用同起止、同估值的基准比较

```python
FEE = 0.0013
benchmark_units = 1 / (float(bars["open"].iloc[TREND]) * (1 + FEE))
buy_hold = benchmark_units * float(bars["close"].iloc[-1]) - 1
for name, result in [("双均线", base), ("增加趋势条件", with_filter)]:
    print(name, {k: result[k] for k in ["return", "mdd", "one_way_orders", "closed_trades", "holding_at_end"]})
print("同一段买入持有，扣初始买入费后估值:", buy_hold)
print("起止日期:", bars["trade_date"].iloc[TREND], bars["trade_date"].iloc[-1])
```

订单数包含买与卖，完整交易数以实际卖出次数统计。期末未卖的仓位仍是未平仓估值，不把订单数除2就称为全部交易已完成。基准也不在末日强行卖出，所以没有额外卖出费；这样的对照与用不同日期的收盘涨幅拼在一起不同。

最大回撤包含初始1和各日收盘财富，能反映买入成本后的初期损失，但不会捕捉盘中最低点。需要先核实最后一根是否已收盘。本文没有执行行情请求或回测，没有新收益、回撤或交易数可以展示。

## 5. 这个模型还没有覆盖哪些现实条件

它允许小数份额，以复权开盘价模拟执行，没有逐项处理现金分红与股份变化、整数手、开盘无成交、涨跌停排队、价格冲击和完整交易制度。相邻记录若跨停牌或缺日，“下一条开盘”也不等于一个标准交易日后的可成交开盘。

0.0013作为简化单边成本，是教学参数，不是任何账户的真实费率。若它被用来近似吸收滑点，就需要说明，避免又在价格里扣同一部分成本。实际订单回放还需要不同的执行数据与规则。

MA120或MA200都应在多区间、多标的及样本外检查。长窗口一般更滞后，但不保证更安全；200条观察也不是严格一年。过滤可能留下更差的交易、丢掉早期上涨，所以收益和回撤能否改善必须由统一模型下的结果回答，不能先验保证“通常一定更好”。

## 6. 常见问题（FAQ）

**Q：1. 加过滤就会少亏或多赚吗？**

**A：** 规则只改变了允许入场的条件，无法保证剩余交易更优。应同时看收益、回撤、现金时间与错过的交易，并纳入执行和成本约束。

**Q：2. 长期均线为什么用120，也有人用200？**

**A：** 这是不同观察长度的选择，不是统一最优值。可以事先指定若干窗口做稳健性比较，修改后同步预热与评价起点，不要只保留历史表现最好的一组。

**Q：3. 为什么退出不也看长期趋势？**

**A：** 为了隔离“入场多一道条件”的影响，退出保持同一死叉规则。把退出条件也更改后，就应当作另一个策略版本重新比较。

**Q：4. 获取多只股票历史有什么要求？**

**A：** 以当前QuantDash账号的标的、历史与批量权限为准。先检查实际字段和覆盖，再设计研究规模，不承诺固定免费额度或套餐门槛。

## 7. 小结

趋势条件有没有价值，不能由它的名字决定。把双方放在同一条时间轴、同一预热和成本下，明确收盘知道信号、下一开盘执行，再保留订单与未平仓状态，才能得到可复核的策略差异。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
