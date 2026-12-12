# Python实现ATR吊灯止损：单调抬线、金叉入场与次日退出回测

**一句话回答：**以持仓期峰值减K倍ATR形成候选止损，再与旧止损取最大值保证只上移；用已知均线交叉入场，日线触及已有止损后在下一可成交开盘退出，并同时评估收益、回撤和执行限制。

## 1. 波动适配不等于回撤保证

固定百分比止损对高波动标的可能太紧，对低波动标的可能太松。ATR用真实波幅度量价格尺度，K倍ATR提供随波动调整的距离。它不是预测指标，也不能确保任何样本的最大回撤变小。震荡行情里频繁触线可能增加费用、错过反弹，收益和回撤都应一并报告。

吊灯止损若只算peak−K×ATR，ATR上升时线仍可能下降；要落实“只上移”，必须保存旧线并取max(old_stop, candidate)。持仓峰值也只能从真实入场之后累积，不能把买入前的高点当成已经获得的利润保护。

## 2. ATR、入场与费用参数

| 参数 | 示例 | 定义和边界 |
| --- | --- | --- |
| atr_n | 14 | TR均值种子后按Wilder系数1/n递推 |
| k | 3.0，常研究2至4 | 越大初始距离通常更宽，但不保证回撤单调变化 |
| fast/slow | 20/60 | 从前一状态到后一状态真实金叉入场，死叉退出 |
| 出场方式 | 下一可成交开盘 | 日线确认触线，非承诺按止损线成交 |
| buy_fee/sell_fee | 各0.0006 | 单边教学比例，不等同真实税费清单 |

TR是高低差与高低对昨收差绝对值的最大者。简单rolling均值ATR与经典Wilder初始化递推不是同一序列，本文明确采用后者，并保留预热不足为缺失。只要快线高于慢线就入场属于多头状态条件，不是每次都发生金叉；这里用连续两日的比较确定交叉。

## 3. 完整实现：止损生命周期与净值

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def atr_wilder(d, n=14):
    if n < 2:
        raise ValueError("ATR period too small")
    prev = d.close.shift()
    tr = pd.concat([d.high-d.low, (d.high-prev).abs(),
                    (d.low-prev).abs()], axis=1).max(axis=1)
    tr.iloc[0] = np.nan
    out = pd.Series(np.nan, index=d.index)
    if len(d) > n:
        out.iloc[n] = tr.iloc[1:n+1].mean()
        for i in range(n+1, len(d)):
            out.iloc[i] = (out.iloc[i-1]*(n-1)+tr.iloc[i])/n
    return out

def backtest_trailing(frame, executable, atr_n=14, k=3.0,
                       fast=20, slow=60, buy_fee=0.0006, sell_fee=0.0006):
    if not 1 < fast < slow or atr_n < 2 or k <= 0:
        raise ValueError("invalid period or multiplier")
    if not 0 <= buy_fee < 1 or not 0 <= sell_fee < 1:
        raise ValueError("invalid fee")
    if frame is None or len(frame) <= max(slow, atr_n)+1:
        raise ValueError("insufficient history")
    d = frame.copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d.trade_date.duplicated().any():
        raise ValueError("duplicate date")
    cols = ["open", "high", "low", "close"]
    d[cols] = d[cols].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(d[cols].to_numpy()).all() or (d[cols] <= 0).any().any():
        raise ValueError("invalid OHLC")
    if ((d.high < d[["open", "close"]].max(axis=1)) |
        (d.low > d[["open", "close"]].min(axis=1))).any():
        raise ValueError("OHLC bounds inconsistent")
    allowed = pd.Series(executable).reindex(d.trade_date)
    if allowed.isna().any() or not allowed.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError("execution mask not verified")
    d["atr"] = atr_wilder(d, atr_n)
    d["ma_f"], d["ma_s"] = d.close.rolling(fast).mean(), d.close.rolling(slow).mean()
    cash, qty, peak, stop = 1.0, 0.0, None, None
    pending_breach = False
    start = max(slow, atr_n)+1
    values, stops, trades = [], [], []
    for i in range(start, len(d)):
        row, prev, before = d.iloc[i], d.iloc[i-1], d.iloc[i-2]
        cross_up = before.ma_f <= before.ma_s and prev.ma_f > prev.ma_s
        cross_down = before.ma_f >= before.ma_s and prev.ma_f < prev.ma_s
        just_exited = False
        # stop是今日开盘前已知的线；前一天触线标记不会因无法成交而丢失。
        if qty > 0 and (pending_breach or cross_down or row.open <= stop):
            if bool(allowed.iloc[i]):
                cash = qty*row.open*(1-sell_fee)
                qty, peak, stop = 0.0, None, None
                pending_breach, just_exited = False, True
                trades.append({"date": str(row.trade_date.date()), "side": "sell"})
            else:
                pending_breach = True
        if qty == 0 and not just_exited and cross_up and bool(allowed.iloc[i]):
            qty = cash/(row.open*(1+buy_fee))
            cash, peak = 0.0, float(row.open)
            stop = peak-k*prev.atr
            pending_breach = False
            trades.append({"date": str(row.trade_date.date()), "side": "buy"})
        if qty > 0:
            # 先检查今日开始时已有的线，不能拿今日最高价抬线后回查今日最低价。
            pending_breach = pending_breach or row.low <= stop
            peak = max(peak, float(row.high))
            stop = max(stop, peak-k*row.atr)  # 收盘后更新，次日生效，只上移
        values.append(cash+qty*row.close)
        stops.append(stop if stop is not None else np.nan)
    out = d.iloc[start:].copy()
    out["nav"], out["next_stop"] = values, stops
    out["bench"] = out.close/(out.open.iloc[0]*(1+buy_fee))
    def drawdown(series):
        v = series.to_numpy()
        peaks = np.maximum.accumulate(np.r_[1.0, v])[1:]
        return float((v/peaks-1).min())
    stats = {"strat_nav": float(out.nav.iloc[-1]), "bench_nav": float(out.bench.iloc[-1]),
             "strat_maxdd": drawdown(out.nav), "bench_maxdd": drawdown(out.bench),
             "trades": trades, "open_position_at_end": qty > 0}
    return out, stats

# 未执行；这是日线收盘确认触线后、下一可成交开盘退出的教学版本：
# bars = qd.klines.get("600519.SH", period="1d", count=500,
#                      adjust="forward", to_dataframe=True)
# executable = ...  # 独立验证逐日可成交条件，不能擅自全部填True
# out, stats = backtest_trailing(bars, executable, k=3.0)
```
代码使用前一日已经结束的数据生成均线信号，在当日开盘处理。止损线于收盘更新后供次日使用，先检查当日开始时已有的旧线，再利用当日最高价和ATR抬高下一日的线。因此没有用同一日尚不知先后的high抬线，再拿当日low倒推已经触发。

## 4. 延迟触线退出与跳空如何理解

这是日线收盘确认、下一可成交开盘退出的策略：盘中跌破旧线，不模拟当时立刻成交，而是保留pending_breach。若第二天开盘仍不能成交，触线状态继续保留；价格即使反弹也不会抹掉尚未执行的退出决定。若开盘直接跳到止损线下，且具备可成交条件，就用该开盘近似，而不是按更有利的止损价填单。

这种延迟模型可能比实时止损承担更大盘中和隔夜风险，不可将“避免日线高低先后歧义”说成真实订单风控已完成。开盘价可得也不保证排队成交，executable需要独立证据，真实买卖方向的可成交、库存及限制还应分开建模。此处没有同日买入再卖出，数量可分、费用比例化，未包含整手、最低佣金或完整税费。前复权高低开收用于相对收益研究，不是报单价格。

## 5. 读历史演示，也承认未运行项

一组旧演示给出策略净值0.820、基准0.976、最大回撤−0.215与−0.279。它表达的尺度是策略收益更低、回撤绝对值较小：21.5%小于27.9%，但数值上−0.215大于−0.279，比较符号不能写反。这些不是本次修订代码的结果，没有当次快照、成交资料与运行证据，不能宣称当前500日表现，也不能据此断言止损普遍有效。

代码将基准与策略比较区间对齐到指标可用之后，基准计示意买入费，末尾都按未强制平仓市值估值。回撤峰值包含初始权益1。需要进一步检查交易明细、参数邻域、样本外和不同市场阶段；ATR周期、K和均线都可能过拟合。把入场换成突破或其他条件可以研究，但应独立验证，不自动继承任何旧绩效。账号数据历史深度与费用须另行确认。

## 6. 常见问题（FAQ）

**Q：1. ATR止损比固定比例好在哪里？**

**A：** 它用波动尺度定义距离，便于对不同波动状态做统一描述，但不保证表现优于固定比例。需比较相同区间、成本和执行约束下的收益与风险。

**Q：2. K设多少合适？**

**A：** 2至4是常见研究范围，3只是示意。更大可能减少触线也可能扩大损失，更小可能更频繁退出，不能保证回撤必然单调改善；要做参数稳健性与样本外检验。

**Q：3. 只使用移动止损，可以换掉均线入场吗？**

**A：** 可以把它作为独立出场模块，接入其他已验证的入场规则。仍需清楚说明峰值从何时开始、旧线何时生效及触线后如何成交。

**Q：4. 运行示例一定要付费吗？**

**A：** 本地ATR与回测计算不等于远端数据权限。历史长度、单只或多只范围、调用量和收费应按实际账户确认，本文未核验现行套餐。

## 7. 小结

ATR吊灯止损是一条带有状态和生效时间的纪律。保存旧线、只用持仓后峰值、承认触线后的成交延迟，再把收益与回撤放在一起看，才能看清它的适用范围和代价。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
