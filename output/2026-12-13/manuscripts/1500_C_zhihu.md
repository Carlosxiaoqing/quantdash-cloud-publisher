# 跌破布林下轨就能抄底吗？用Python把信号、成交和成本分开检验

**一句话回答：**下轨只能定义一种偏离条件，不能保证反弹；把前一日收盘信号放到次日可成交开盘执行，用现金和数量记录费用与持仓，才能观察这套均值回归规则在不同市场阶段的表现。

## 1. 先把“回归”当假设，而不是结论

价格低于布林下轨，既可能是短期偏离，也可能是长期下跌刚开始。中轨和轨道本身会随着新价格变化，所以回到中轨退出不等于一定止盈。若边跌边加仓，风险与单份仓位策略又完全不同，不能混用净值。这里讨论的是空仓时按条件入场、持有时等到退出，不在持仓期间反复补仓。

回测最容易失真的两处，是拿已收盘的价格同时生成信号和假设成交，以及忽略频繁换手带来的成本。下一开盘成交把先后顺序写明，却还需要交易状态、限价和流动性支持，开盘不是一个永远可用的价格按钮。

## 2. 20日、2倍标准差到底规定了什么

本文保留500根前复权日线、20期均线与2.0倍样本标准差，形成中、上、下三条轨道。std的ddof=1需要明确，因为有的软件采用不同约定。

| 规则 | 何时确认 | 何时处理 |
| --- | --- | --- |
| 收盘≤下轨 | 前一交易日收盘后 | 空仓时在下一可成交开盘买入 |
| 收盘≥中轨 | 已持仓且前日数据完整 | 下一可成交开盘卖出 |
| 单边费率0.0006 | 分买入与卖出参数 | 通过数量、现金扣算 |
| 预热 | 满20根才有指标 | 比较从第一个有效信号后的开盘开始 |

2倍标准差不是95%获利概率，也不保证经验价格覆盖。前复权用于连续价格研究，仍需保存数据快照；不能把调整后的开盘值当成可以直接下单的真实报价。

## 3. 完整示例和它没有代替的成交资料

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def bollinger_backtest(frame, executable, win=20, k=2.0,
                       buy_fee=0.0006, sell_fee=0.0006):
    if frame is None or len(frame) <= win:
        raise ValueError("insufficient bars")
    if win < 2 or k <= 0 or not 0 <= buy_fee < 1 or not 0 <= sell_fee < 1:
        raise ValueError("invalid parameters")
    d = frame.copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d.trade_date.duplicated().any():
        raise ValueError("duplicate date")
    for name in ["open", "high", "low", "close"]:
        d[name] = pd.to_numeric(d[name], errors="coerce")
    prices = d[["open", "high", "low", "close"]]
    if not np.isfinite(prices.to_numpy()).all() or (prices <= 0).any().any():
        raise ValueError("invalid OHLC")
    if ((d.high < d[["open", "close"]].max(axis=1)) |
        (d.low > d[["open", "close"]].min(axis=1))).any():
        raise ValueError("inconsistent OHLC")
    # executable是外部已核验的逐日可成交标记，按日期对齐；不凭OHLC猜成交。
    permitted = pd.Series(executable).reindex(d.trade_date)
    if permitted.isna().any() or not permitted.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError("missing or invalid execution mask")
    d["mid"] = d.close.rolling(win, min_periods=win).mean()
    sd = d.close.rolling(win, min_periods=win).std(ddof=1)
    d["lower"], d["upper"] = d.mid-k*sd, d.mid+k*sd
    cash, qty = 1.0, 0.0
    values, trades = [], []
    start = win  # 从首个完整信号之后的开盘开始比较
    for i in range(start, len(d)):
        prev, row = d.iloc[i-1], d.iloc[i]
        can_fill = bool(permitted.iloc[i])
        if qty > 0 and prev.close >= prev.mid and can_fill:
            cash = qty * row.open * (1-sell_fee)
            qty = 0.0
            trades.append({"date": str(row.trade_date.date()), "side": "sell"})
        elif qty == 0 and prev.close <= prev.lower and can_fill:
            qty = cash / (row.open * (1+buy_fee))
            cash = 0.0
            trades.append({"date": str(row.trade_date.date()), "side": "buy"})
        values.append(cash + qty*row.close)
    out = d.iloc[start:].copy()
    out["nav"] = values
    out["bench"] = out.close / (out.open.iloc[0]*(1+buy_fee))
    # 把初始权益1纳入峰值，避免漏掉首日回撤。
    peaks = np.maximum.accumulate(np.r_[1.0, out.nav.to_numpy()])[1:]
    mdd = float((out.nav.to_numpy()/peaks-1).min())
    return out, {"strat_nav": float(out.nav.iloc[-1]),
                 "bench_nav": float(out.bench.iloc[-1]),
                 "strat_maxdd": mdd, "trades": trades,
                 "open_position_at_end": qty > 0}

# 此处不发起请求，也不把所有交易日擅自标为可成交：
# bars = qd.klines.get("600519.SH", period="1d", count=500,
#                      adjust="forward", to_dataframe=True)
# executable = ...  # 由独立资料核验停牌、涨跌停及成交假设
# out, stats = bollinger_backtest(bars, executable)
```
executable要求提供日期对应的布尔值；不给资料就阻断，不能默认全为True。它只是教学用的一层执行门槛，真实买入和卖出可能有不同限制，还需区分涨跌停排队、可卖库存、停牌及竞价可得量。未成交的头寸按规则继续持有或保留现金，不能虚构一次交易。

## 4. 用净值而非单日扣费猜收益

归一化现金从1开始，买入通过open和买入费计算数量，卖出把数量按开盘变现并扣卖出费；每天收盘按剩余持仓估值。这样持仓时跨日跳空不会遗漏，退出日也不会把卖出后的收盘涨跌算进去。代码不进行同日买卖往返，末尾未平仓只标记市值，不自动扣一次并未发生的卖出费用。

基准在相同可比较起点的开盘买入并计入同样的示意买入费。最大回撤包含最初净值1，防止漏掉开始阶段的损失。比例费用仍是近似，不包括整手数量、最低佣金、税费制度与滑点，不能称为真实账户的精确收益。

## 5. 看待历史数字与实盘扩展

可用一组旧演示1.242、0.974和−0.048来说明策略净值、持有净值和回撤的读法，但没有当次可复算输入，就不能把它们写成本次结果，也不能声称该证券当前500日表现如此。当前实现改了记账和执行门槛，历史数字尤其不能冒充新版输出。

进一步应按不同市场阶段检验，加入成本敏感性、参数邻域和样本外区间。趋势过滤或止损可能减少某些风险，也可能错失反弹，需要一起评估。A股反向做空涉及融券制度和借券成本，不是对称改一个比较符号即可；数据历史、批量范围与费用也需要实际确认。

## 6. 常见问题（FAQ）

**Q：1. 收盘买卖不是更简单吗？**

**A：** 代码简单不等于时间顺序合理。此处用完整收盘计算的信号应在之后处理，若要研究收盘竞价成交，则需另有提前可得信号和真实执行依据。

**Q：2. 这段代码可以直接作为交易系统吗？**

**A：** 它是帮助检验逻辑的教学模拟。账户、订单、整手、可成交、税费、风控和监控都没有因此完成，也没有真实回测验证。

**Q：3. 上轨能否用来做空？**

**A：** 可作为研究条件，但必须补上借券资格、券源数量、期限、费用与实际成交规则。否则只是不可落地的空头假设，不能与多头收益直接比较。

**Q：4. 测试这类策略的数据要付费吗？**

**A：** 看账号当前开放的历史长度、标的规模及请求额度。本文不承诺某一套餐，且没有调用接口核实收费。

## 7. 小结

均值回归值不值得采用，要看有明确边界的证据。先把数据时点、成交假设、资金变化和未覆盖成本讲清楚，再讨论收益与回撤，才能避免从一组演示数直接跳到买卖建议。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
