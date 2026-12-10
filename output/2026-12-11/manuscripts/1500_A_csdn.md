# Python给双均线加MA120过滤：统一预热、次日开盘和成本对照

**一句话回答：**以MA5上穿MA20为买入观察、下穿为退出观察，在入场时额外要求收盘高于MA120，就能构造趋势过滤版。比较基础版与过滤版时，两者应从相同预热结束点开始，用上一收盘信号在下一开盘执行、扣同样成本，并与相同评价区间的买入持有对照；不能预先保证过滤会改善收益或回撤。

## 1. 过滤的规则比“顺大势”口号更重要

双均线在震荡里可能频繁交叉，增加换手和成本。长期均线过滤尝试拒绝部分入场，但“价格高于MA120”只是规则定义，不等于已经证明大趋势将继续。拒绝一次金叉也可能错过反转初期的上涨，筛掉的未必全是假信号。

这里仅过滤进场，不把跌破MA120增加为退出条件。已经持仓时，即使收盘回到MA120下方，只要没有MA5下穿MA20的退出观察，就继续持有。若想加入长期均线止损，应另写一套规则，不能混用本例结果。

## 2. 800根日线与5/20/120均线

```bash
python -m pip install quantdash pandas numpy
# 使用安全环境中的 QUANTDASH_API_KEY，不输出真实凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=800,
                    adjust="forward", to_dataframe=True)


def prepare_bars(frame, fast=5, slow=20, trend=120):
    if not (1 <= fast < slow <= trend):
        raise ValueError("需满足1<=fast<slow<=trend")
    d = frame[["trade_date", "open", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for c in ["open", "close"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
        if not np.isfinite(d[c]).all() or d[c].le(0).any():
            raise ValueError("开收盘价不合格")
    for name, window in [("ma_fast", fast), ("ma_slow", slow), ("ma_trend", trend)]:
        d[name] = d["close"].rolling(window, min_periods=window).mean()
    d["golden"] = (d["ma_fast"] > d["ma_slow"]) & (
        d["ma_fast"].shift(1) <= d["ma_slow"].shift(1))
    d["dead"] = (d["ma_fast"] < d["ma_slow"]) & (
        d["ma_fast"].shift(1) >= d["ma_slow"].shift(1))
    d["trend_up"] = d["close"] > d["ma_trend"]
    return d

FAST, SLOW, TREND = 5, 20, 120
df = prepare_bars(raw, FAST, SLOW, TREND)
```

| 参数或条件 | 本文设置 | 具体含义 |
| --- | --- | --- |
| FAST/SLOW | 5/20 | 简单移动平均交叉，等号在上一观察侧 |
| TREND | 120 | 入场所需长期均线，可另研究200 |
| 过滤条件 | close>ma_trend | 当日收盘已知后才能判断 |
| 退出 | ma_fast下穿ma_slow | 不加长期趋势限制 |
| 成交 | 下一条日线open | 不在信号同一收盘假定成交 |
| fee | 0.0013单边 | 简化成本参数，不是实际账号费率 |

## 3. 两套策略从同一评价起点开始

如果基础版从第20根就开始交易，而过滤版到第120根才具备长期均线，比较会混进不同预热阶段。下面统一在索引TREND的开盘开始评价，第一条可用信号来自TREND−1的收盘，两套策略在评价起点都从现金1开始，不带入更早仓位。

```python
def simulate(d, start, use_filter=False, fee=0.0013):
    if len(d) <= start or start < 1 or not (0 <= fee < 1):
        raise ValueError("评价范围或费用不合格")
    cash, shares = 1.0, 0.0
    logs, values = [], []
    for i in range(start, len(d)):
        signal, bar = d.iloc[i - 1], d.iloc[i]
        entry = bool(signal["golden"]) and (not use_filter or bool(signal["trend_up"]))
        exit_signal = bool(signal["dead"])
        px = float(bar["open"])
        if shares == 0 and entry:
            shares = cash / (px * (1 + fee))
            cash = 0.0
            logs.append({"side": "buy", "signal_date": signal["trade_date"],
                         "fill_date": bar["trade_date"], "price": px})
        elif shares > 0 and exit_signal:
            cash = shares * px * (1 - fee)
            shares = 0.0
            logs.append({"side": "sell", "signal_date": signal["trade_date"],
                         "fill_date": bar["trade_date"], "price": px})
        values.append({"date": bar["trade_date"], "equity": cash + shares * bar["close"]})
    curve = pd.DataFrame(values).set_index("date")["equity"]
    with_initial = pd.Series([1.0] + curve.tolist())
    return {"total_return": float(curve.iloc[-1] - 1),
            "max_drawdown": float((with_initial / with_initial.cummax() - 1).min()),
            "orders": len(logs), "round_trips": sum(x["side"] == "sell" for x in logs),
            "open_position": bool(shares > 0), "curve": curve, "order_log": pd.DataFrame(logs)}

base = simulate(df, TREND, use_filter=False)
filtered = simulate(df, TREND, use_filter=True)
```

先用i−1行决定动作，再用i行开盘成交，与“仓位先shift、开盘收益又shift”的混合写法相比，订单时间更容易核对。当天买入后会计入开盘到当天收盘的估值变化；最后一个收盘的新信号没有下一根开盘，因而不会被执行。

相邻记录可能跨停牌或缺失交易日，“下一条日线开盘”不自动等同下一市场交易日。这里也没有模拟涨跌停排队、开盘不可成交、整数手、价格冲击及完整T+1规则。复权价格与小数份额是连续价格教学模型，不是实盘撮合或公司行动逐项记账。

## 4. 同起止基准、回撤和交易计数

```python
FEE = 0.0013
benchmark_shares = 1.0 / (float(df["open"].iloc[TREND]) * (1 + FEE))
benchmark_return = benchmark_shares * float(df["close"].iloc[-1]) - 1
for name, report in [("基础", base), ("趋势过滤", filtered)]:
    print(name, {k: report[k] for k in ["total_return", "max_drawdown", "orders", "round_trips", "open_position"]})
print("同起止买入持有(扣买入成本、期末估值):", benchmark_return)
print("评价区间:", df["trade_date"].iloc[TREND], df["trade_date"].iloc[-1])
```

单边订单数不等于完整交易轮数，期末仍持仓时不能用订单数整除2来假装已经平仓。基准也在相同起点开盘买入，按相同末日收盘估值，扣同一买入成本；两套策略与基准都没有强制在末日卖出，因此没有额外虚构卖出费用。

最大回撤从初始1及后续收盘估值计算，包含初期费用影响，但不包含盘中更深回撤。还应先确认末根日线已经结束。本文没有运行取数或模拟，不提供新收益、回撤、交易次数，也不声称过滤后已经改善。

## 5. 过滤器的取舍与参数检验

拒绝某些入场通常意味着更少的暴露机会，但留下的交易可能更差，也可能错过强反转初期；总收益和最大回撤都不能事先保证变好。比较时应查看订单、错过区间与现金比例，不能把“不交易”自动命名为“避免了亏损”。

MA120与MA200都可研究，200个交易观察不等于完整一年。改参数时需同步预热与共同评价区间，避免基础版、过滤版和基准起点不同。5/20/120只是固定示例，不应围绕单只股票、单段历史挑出最好参数后宣称稳定有效。

成本0.0013是简化的单边成交金额费率。若把它近似包含手续费和滑点，需要清楚说明，不能同时把滑点又作为成交价惩罚重复计入。真实费用、停牌与涨跌停约束仍需独立建模，多标的、多阶段和样本外检查也不能省略。

## 6. 常见问题（FAQ）

**Q：1. 趋势过滤一定提升表现吗？**

**A：** 不一定。它改变了入场集合与资金暴露，可能减少部分震荡交易，也可能错过获利机会。收益、回撤和风险调整表现都要在一致时间与成本下重新验证。

**Q：2. MA120与MA200怎么选？**

**A：** 周期越长通常越滞后，选取应服从事先定义的研究问题与稳健性检查。120约半年观察，200不精确等于一年；更换窗口后必须重新对齐评价起点。

**Q：3. 为什么退出没有长期均线条件？**

**A：** 因为本例只研究入场过滤，基础死叉退出保持一致，才能解释变化来自哪里。若同时改退出规则，就成为另一组策略比较，应明确区分。

**Q：4. 多标的回测有何数据权限要求？**

**A：** 历史长度、标的池与批量范围以当前QuantDash账号及官方说明为准。本文不承诺套餐门槛、免费数量或批量性能，先核对所需字段和数据范围。

## 7. 小结

长期趋势过滤能否改善双均线策略，应该让统一的实验条件回答。固定入场与退出定义，保留下一开盘订单日志、共同预热和基准，再解释成本、持仓与回撤差异，才能避免用一个“过滤假信号”的名字替代证据。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
