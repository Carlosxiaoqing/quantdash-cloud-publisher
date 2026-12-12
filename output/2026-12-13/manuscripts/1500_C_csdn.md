# Python布林带均值回归回测：前日信号、次日开盘与现金持仓记账

**一句话回答：**用20日均线和2倍标准差构造布林带，前收盘低于下轨时考虑次日开盘买入，回到中轨后考虑次日开盘退出；明确费用、可成交条件和持仓记账，才能检验均值回归假设而不是制造漂亮曲线。

## 1. 交易假设与未来信息边界

均值回归依赖偏离之后可能回到中枢的假设，在持续下跌中却可能长时间失效。完整收盘价和当日布林轨道只能在收盘之后确定，直接用它们判断再假设按同一收盘无条件成交，缺少真实执行依据。把信号延至下一交易时点能处理这类前视问题，但仍不代表开盘一定成交。

同样，价格到中轨叫退出条件，不一定能称止盈：中轨会变化，持仓也可能在下跌后亏损退出。本文只做单份仓位，不会每次触下轨持续补仓；趋势风险仍然存在，可以另行研究长期均线、ADX或止损过滤，但需重新做样本外验证。

## 2. 参数和数据口径

| 参数 | 本文示例 | 解释 |
| --- | --- | --- |
| win | 20 | 滚动均线与标准差窗口 |
| k | 2.0 | 带宽倍数，不保证价格95%落在带内 |
| 买入 | 前收盘≤前下轨 | 次日可成交开盘才入场，持仓中不加仓 |
| 卖出 | 前收盘≥前中轨 | 次日可成交开盘退出，不保证盈利 |
| buy_fee/sell_fee | 分别0.0006 | 每边示意，非全市场税费报价 |

取500根前复权日线，分别构造中轨、下轨和上轨；示例std使用ddof=1，换成总体标准差会改变轨道。价格分布并不保证正态且独立，所以“2倍标准差约95%”不能直接解释成交易胜率或覆盖承诺。高低开收需要在同一调整体系内，前复权价只用于简化相对收益模拟，不是实际报单价。

## 3. 完整回测：费用通过资金数量体现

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
代码使用归一化资金1和可分数量，买入时数量=cash/(open×(1+buy_fee))，卖出时现金=qty×open×(1−sell_fee)。这比从每日收益里简单减同一费率更明确。实盘还要考虑整数股、整手、最低佣金、卖出税费差异和滑点；此实现没有宣称覆盖这些细节。

## 4. 收益、基准与最大回撤怎样验收

每日持仓净值由现金加数量乘收盘价得到，已经持仓时自然包含前收盘到当日开盘的跳空，卖出日只保留卖到开盘前的价格变化。首次买入当天不会因为收盘退出条件而同日再卖；下一次卖出最早是下一交易日，但精确A股可卖数量、结算与停牌处理仍需更完整模拟。

基准从策略第一个可使用完整指标的交易日开盘买入，同样计示意买入费，样本末尾都按市值标记，不强制平仓，因此未结头寸没有计入卖出费。最大回撤把初始净值1纳入峰值，避免忽略首日亏损。外部executable掩码必须先按独立资料核验，代码不会凭日线推断开盘排队一定能成交；单一标记只是教学简化，真实买卖可成交限制需分别建模。

## 5. 保留历史示例，但不把它写成新回测

一组历史演示数字为策略净值1.242、持有净值0.974、最大回撤−0.048，可分别理解为约24.2%、−2.6%与−4.8%的尺度说明。这组数没有可复算的当次数据快照，也不是当前修订实现的输出，不能据此宣称贵州茅台近500日获利或本策略跑赢。这里没有执行任何数据请求或回测。

费用敏感性、多标的、多市场阶段、样本外区间和参数邻域都应共同考察。只挑win/k最佳组合容易过拟合，震荡中较顺手的规则在单边下跌可能持续亏损。反向上轨做空还受融券、券源、费用和制度限制，不能简单把多头收益取负就当可实现收益。日线深度和收费以实际权限为准。

## 6. 常见问题（FAQ）

**Q：1. 为什么不直接按当天收盘成交？**

**A：** 收盘确定后才能完整知道此处的信号，无成交依据却使用同一收盘会引入不合理假设。下一开盘只是更清晰的时间顺序，仍须检查停牌、限价和流动性。

**Q：2. 能直接据此实盘吗？**

**A：** 不能把教学模拟当作完成实盘验证。需补全可成交、整手、费用、风险控制与样本外检验，并确认数据在信号时点可得。

**Q：3. 触上轨可以对称做空吗？**

**A：** 可以写研究逻辑，但A股个股做空要确认融券资格、券源、借券费及成交约束。缺少这些条件时，不能把空头曲线算作可兑现收益。

**Q：4. 获取历史数据一定免费吗？**

**A：** 要以当前账号的日线深度、标的数量和调用额度为准。本文没有核验现行价格或套餐，不由500根示例推导费用。

## 7. 小结

均值回归回测的核心是时间顺序和资金记账。前一日确认信号，下一可成交开盘处理头寸，再明确成本、末尾未平仓与基准区间，结果才能用于研究假设的边界。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
