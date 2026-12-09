# Python回测肯特纳通道突破：EMA、Wilder ATR与下一开盘成交

**一句话回答：**肯特纳通道可定义为`EMA20 ± 2×ATR20`。收盘高于上轨时形成入场条件，持仓后收盘低于中轨时形成离场条件；为了避免用已经确定的收盘信号假定仍能按同一收盘成交，下面把交易放到下一根开盘，并显式计入单边成本、相同评价区间的买入持有基准与期末未平仓估值。

## 1. 先把肯特纳与布林带分开

两者都是价格通道，但本文采用的肯特纳中轨是EMA、宽度来自ATR，常见布林带中轨则是SMA、宽度来自收盘价标准差。ATR显式包含前收与今日高低点之间的跳空，不等于它在所有行情里都比标准差更平滑或更抗噪声；参数数值也不能在两个指标之间直接照搬。

突破系统通常期待趋势延续，震荡区间可能频繁进出并被成本消耗。是否跑赢买入持有必须看具体区间和实现，不能预先把“突破必输”或“抓趋势必赚”写成结论。下面的目标是一个规则明确、可检查时间顺序的教学回测，不是已经验证可实盘执行的交易系统。

| 参数或规则 | 本文设置 | 解释 |
| --- | --- | --- |
| count | 500根日线 | 以实际返回为准 |
| n | 20 | EMA跨度及Wilder ATR周期 |
| mult | 2.0 | ATR通道倍数 |
| 入场观察 | 收盘价高于当日上轨 | 空仓时判断，非强制要求上一日不在上轨上方 |
| 出场观察 | 收盘价低于当日中轨 | 可独立改成下轨后重新评估 |
| 成交时刻 | 下一根有效日线开盘 | 不使用信号当日已知收盘成交 |
| fee | 0.0013 | 单边成交金额的简化成本比例，约万13 |
| burn_in | 至少100根观察 | 额外预热选择，不保证指标绝对收敛 |
| 期末 | 持仓按最后收盘估值 | 不强行平仓，不额外扣未发生的卖出费用 |

## 2. 获取日线并验证OHLC

```bash
python -m pip install quantdash pandas numpy
# 通过安全环境变量 QUANTDASH_API_KEY 提供凭证。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()


def prepare_ohlc(raw):
    columns = ["trade_date", "open", "high", "low", "close"]
    if not set(columns).issubset(raw.columns):
        raise ValueError("缺少日期或OHLC")
    out = raw[columns].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").reset_index(drop=True)
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    prices = columns[1:]
    out[prices] = out[prices].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(out[prices].to_numpy()).all() or (out[prices] <= 0).any().any():
        raise ValueError("OHLC必须为正且有限")
    if ((out["low"] > out["high"]).any()
            or (out[["open", "close"]].min(axis=1) < out["low"]).any()
            or (out[["open", "close"]].max(axis=1) > out["high"]).any()):
        raise ValueError("OHLC区间不一致")
    return out
```

这里用前复权价格构建一个连续价格空间的简化模型。它有助于减少公司行动引起的机械断点，但复权价格不是订单可直接成交的原始报价，股份变化与现金分红也没有被逐项记账。若要做执行级回测，应使用真实可交易价格、公司行动与现金/股份台账，不能把以下复权小数股模型直接交给交易端。

## 3. 明确EMA与ATR的初始化

真实波幅取`high-low`、`abs(high-prev_close)`、`abs(low-prev_close)`三者最大。第一根没有前收时以自身高低差作为TR初值约定。Wilder ATR先用前n根TR的平均做种子，之后递推`(上一ATR×(n-1)+当前TR)/n`。

```python
def channel(frame, n=20, mult=2.0):
    if not isinstance(n, int) or n < 2 or not np.isfinite(mult) or mult <= 0:
        raise ValueError("n至少2，mult为正")
    out = frame.copy()
    previous_close = out["close"].shift(1)
    tr = pd.concat([
        out["high"] - out["low"],
        (out["high"] - previous_close).abs(),
        (out["low"] - previous_close).abs(),
    ], axis=1).max(axis=1)
    atr = pd.Series(np.nan, index=out.index, dtype=float)
    if len(out) >= n:
        atr.iloc[n - 1] = tr.iloc[:n].mean()
        for i in range(n, len(out)):
            atr.iloc[i] = (atr.iloc[i - 1] * (n - 1) + tr.iloc[i]) / n
    out["mid"] = out["close"].ewm(span=n, adjust=False).mean()
    out["atr"] = atr
    out["upper"] = out["mid"] + mult * atr
    out["lower"] = out["mid"] - mult * atr
    return out
```

EMA从第一根收盘起递推；ATR采用上述均值种子，两者不是同一种平滑参数。直接写`tr.ewm(alpha=1/n, adjust=False).mean()`会以第一根TR启动，有限历史下可能和均值种子不同。额外预热能减弱种子影响，但100根不是与所有终端完全一致的保证，验证时仍应逐项对齐周期、日期和种子。

## 4. 完整回测：昨日信号，今日开盘执行

下面只做单标的、全仓多头/空仓切换。价格高于上轨时，只要当前空仓即可形成买入条件；这与“必须刚从上轨下方穿到上方”的严格交叉规则不同。如果要使用严格交叉，必须另加前一根相对上轨条件，并作为另一套策略重新测试。

```python
def keltner_backtest(symbol, count=500, n=20, mult=2.0,
                     fee=0.0013, burn_in=100, exit_band="mid"):
    if not np.isfinite(fee) or not (0 <= fee < 1):
        raise ValueError("fee须在[0,1)内")
    if not isinstance(burn_in, int) or burn_in < n:
        raise ValueError("burn_in须为至少n的整数")
    if exit_band not in {"mid", "lower"}:
        raise ValueError("出场线只能为mid或lower")
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    bars = channel(prepare_ohlc(raw), n, mult)
    start = burn_in  # 第start-1行收盘形成首个可使用信号。
    if len(bars) <= start:
        raise ValueError("有效日线不足，无法开始评价")
    cash, shares = 1.0, 0.0
    orders, curve = [], []
    for i in range(start, len(bars)):
        signal = bars.iloc[i - 1]
        today = bars.iloc[i]
        if pd.isna(signal["upper"]) or pd.isna(signal[exit_band]):
            raise ValueError("信号尚未完成指标预热")
        px = float(today["open"])
        if shares == 0 and signal["close"] > signal["upper"]:
            # 成本按成交金额计提，成交金额+成本刚好等于可用现金。
            shares = cash / (px * (1 + fee))
            cash = 0.0
            orders.append({"side": "buy", "signal_date": signal["trade_date"],
                           "fill_date": today["trade_date"], "fill_price": px})
        elif shares > 0 and signal["close"] < signal[exit_band]:
            cash = shares * px * (1 - fee)
            shares = 0.0
            orders.append({"side": "sell", "signal_date": signal["trade_date"],
                           "fill_date": today["trade_date"], "fill_price": px})
        curve.append({"date": today["trade_date"],
                      "equity": cash + shares * today["close"]})
    equity = pd.DataFrame(curve).set_index("date")["equity"]
    first_open = float(bars["open"].iloc[start])
    final_close = float(bars["close"].iloc[-1])
    benchmark_gross = final_close / first_open
    benchmark_net_marked = benchmark_gross / (1 + fee)
    path_with_initial = pd.Series([1.0] + equity.tolist())
    drawdown = path_with_initial / path_with_initial.cummax() - 1
    sells = sum(item["side"] == "sell" for item in orders)
    return {
        "symbol": symbol,
        "evaluation_start": str(bars["trade_date"].iloc[start].date()),
        "evaluation_end": str(bars["trade_date"].iloc[-1].date()),
        "strategy_ret_pct": (float(equity.iloc[-1]) - 1) * 100,
        "buyhold_gross_ret_pct": (benchmark_gross - 1) * 100,
        "buyhold_net_marked_ret_pct": (benchmark_net_marked - 1) * 100,
        "max_drawdown_pct": float(drawdown.min()) * 100,
        "orders": len(orders), "completed_round_trips": sells,
        "open_position_at_end": bool(shares > 0),
        "equity_curve": equity, "order_log": pd.DataFrame(orders),
    }
```

信号只依赖前一根收盘及当时指标，`fill_date`明确落在下一根。最后一根收盘产生的条件没有下一根开盘，所以不会凭空成交。持仓在期末按收盘估值，不把未实现收益当成已平仓收益；基准也采用同一评价起点开盘到终点收盘，并单列不含成本与只扣买入成本的估值回报。

`orders`是买与卖的单边订单数，`completed_round_trips`是已完成卖出次数，两者不能混称为交易轮数。这里是现金与小数股份模型，没有100股整数手、涨跌停、停牌、开盘无成交、冲击成本和税费分段规则；“下一根有效记录”也未必就是下一市场交易日。必须补足日历与成交状态才能进一步讨论执行真实性。

`fee=0.0013`是一种简化单边成本因子，可用于成本敏感性研究，并不代表某个账号的真实费率。若将它近似吸收滑点，也只是折算，不是基于盘口重放的成交价格模型，不能重复扣减后仍称口径一致。

## 5. 三只股票对照与历史数字的边界

```python
for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    try:
        report = keltner_backtest(symbol)
        compact = {k: v for k, v in report.items()
                   if k not in {"equity_curve", "order_log"}}
        print(compact)
    except (ValueError, TypeError, KeyError) as exc:
        print({"symbol": symbol, "error": str(exc)})
```

运行前还需要确认取回最后一根是已完成日线，否则应明确按已收盘截止日筛选。最近500根是滚动区间，跨运行日会变化；跨股票比较也应固定评价日期并记录缺日。上面的示例没有被本文执行，因此没有本轮收益结果。

下面保留一组历史演示记录，用来说明突破系统可能跑输基准。它们来自约500个观察、同日收盘假定成交、较短预热与当时ATR实现的旧口径；没有完整时间范围可用于精确复现，不是本节修正后模型的输出，也不能拿来宣称新模型实测结论。

| 历史标的 | 历史策略收益 | 历史买入持有收益 | 历史单边动作数 |
| --- | --- | --- | --- |
| 贵州茅台600519.SH | -30.9% | -22.5% | 9 |
| 平安银行000001.SZ | -6.8% | +6.5% | 6 |
| 招商银行600036.SH | -7.4% | +18.7% | 8 |

这组记录里策略都落后，但不足以证明任何区间都会落后，也不能仅凭收益表就确认每笔亏损都是假突破。要归因于震荡，需要订单、价格路径和区间定义；要比较改进方案，需要统一成本与日期重新计算。

## 6. 换出场规则、成本和样本都要重新测试

```python
# 读者可自行运行的替代规则；本文未运行，不提供虚构的新收益。
comparison_lower = keltner_backtest("600519.SH", exit_band="lower")
print({k: v for k, v in comparison_lower.items()
       if k not in {"equity_curve", "order_log"}})
```

把出场线由中轨改为下轨，单次持仓通常更容忍回撤，但总收益、最大回撤或交易次数并不保证沿一个方向变化。新的持仓路径会改变后续入场时机，必须完整重跑，不能凭“更能扛”直接认定表现更好或一定回撤更大。

参数n、mult、成本、预热、评价窗口都应做稳健性检查并留出样本外区间。不要只在三只仍然存在的股票上找最优组合；当前标的池遗漏退市和历史不可投资股票会产生幸存者偏差。多品种、仓位控制和风险预算也需独立验证，不能被一句“分散后就有效”替代。

## 7. 常见问题（FAQ）

**Q：1. 肯特纳通道比布林带更好吗？**

**A：** 两者采用不同的波动度量和中轨，信号会不同，没有通用优劣。ATR显式考虑跳空，但不保证在所有样本中更平滑、更稳健或收益更高，应统一执行条件后比较。

**Q：2. 为什么突破系统在某些区间还是亏损？**

**A：** 震荡中的反复触发、没有持续趋势、费用与成交时机都可能造成损失。突破规则期待趋势延续，不代表每次都能抓住趋势；具体原因应从订单和净值路径验证。

**Q：3. 能改成突破上轨买、跌破下轨卖吗？**

**A：** 可以通过`exit_band="lower"`运行另一套规则。它改变整个后续交易路径，需要重新计算成本、持仓时间、回撤和基准对照，不能沿用中轨退出版本的收益数字。

**Q：4. 获取500根日线要付费吗？**

**A：** 以当前QuantDash账号的数据权限、历史长度和官方额度说明为准。先核实实际能否返回所需完整OHLC，再决定批量范围，本文不保证固定免费长度或套餐门槛。

## 8. 小结

通道公式只是开始。可解释的肯特纳回测还要固定ATR种子、预热和交易条件，明确上一收盘信号、下一开盘执行的顺序，并把成本、评价区间与期末持仓口径写清楚。历史跑输的例子值得保留，但修正规则后必须重新计算，不能把旧数字当新模型的验证。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
