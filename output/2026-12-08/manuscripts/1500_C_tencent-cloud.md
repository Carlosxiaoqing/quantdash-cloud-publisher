# SAR 翻转策略回测：次日开盘、费用与完整持仓账本

**一句话回答：** 用同口径日线计算 SAR，收盘判断是否处于多头状态，下一交易日开盘调整为持有或空仓，再通过现金和持仓数量连续估值；收益、年化、回撤与买入持有必须使用同一交易区间，并明确费用和现实成交限制。

## 1. SAR 信号本身不等于一个完整策略

SAR（Stop And Reverse）常被用作趋势跟踪与移动止损参考。问题在于，指标图上出现翻转，不代表回测可以无条件按同一收盘价成交；已经知道收盘价之后产生的信号，需要安排在之后的可执行时点。A股普通多头研究还应将空头状态解释为空仓，不能直接计入裸卖空收益。

另一个容易忽略的问题是账本连续性。若只把开盘到下一开盘的收益串起来，却在最后一天有交易而没有后续开盘，费用、末期估值和基准就容易错位。这里直接维护现金和数量，每天收盘估值，避免把隔夜段和日内段丢失或重复计算。

下面以600519.SH的500根前复权日线为例，保留SAR步长0.02、上限0.20和单边费用0.0013。没有实际拉取行情或运行回测，文中不展示未经验证的收益。

## 2. 获取数据并校验 OHLC

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def load_daily(client):
    k = client.klines.get(
        "600519.SH", period="1d", count=500,
        adjust="forward", to_dataframe=True,
    )
    columns = {"trade_date", "open", "high", "low", "close"}
    if k is None or k.empty or not columns.issubset(k.columns):
        raise ValueError("日线为空或缺少OHLC字段")
    k = k.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if len(k) < 3 or k.trade_date.duplicated().any():
        raise ValueError("样本过少或日期重复")
    for c in ["open", "high", "low", "close"]:
        k[c] = pd.to_numeric(k[c], errors="coerce")
        if not np.isfinite(k[c]).all() or (k[c] <= 0).any():
            raise ValueError("价格缺失、非有限或非正")
    if ((k.high < k.low) | (k.open > k.high) | (k.open < k.low)
        | (k.close > k.high) | (k.close < k.low)).any():
        raise ValueError("OHLC关系不合法")
    return k
```

日期须采用可排序的统一格式。这里不填补停牌日，不把异常价格替换成上一收盘，因为那样会制造并不存在的可执行交易。前复权能减轻公司行动造成的价格不连续，但数据版本仍应保存，不能认为历史序列永远不变。

## 3. 实现一套明确初始化规则的 SAR

递推核心为 `SAR_next = SAR_prev + AF × (EP - SAR_prev)`。上涨段用此前低点限制SAR，下跌段用此前高点限制SAR；新极值提高加速因子，翻转时复位。下面明确初始为上涨段、首值为第一根最低价，保留这一自定义实现的先更新极值再判断翻转顺序。

```python
def parabolic_sar(high, low, af_step=0.02, af_max=0.20):
    if not 0 < af_step <= af_max <= 1:
        raise ValueError("加速因子不合法")
    if len(high) != len(low) or len(high) == 0:
        raise ValueError("高低价必须等长且非空")
    h, l = high.to_numpy(dtype=float), low.to_numpy(dtype=float)
    if not np.isfinite(h).all() or not np.isfinite(l).all() or (h < l).any():
        raise ValueError("SAR输入价格异常")
    result = np.zeros(len(h), dtype=float)
    trend_up, acceleration = True, af_step
    extreme, result[0] = h[0], l[0]
    for i in range(1, len(h)):
        candidate = result[i - 1] + acceleration * (extreme - result[i - 1])
        if trend_up:
            candidate = min(candidate, l[i - 1], l[max(i - 2, 0)])
            if h[i] > extreme:
                extreme = h[i]
                acceleration = min(acceleration + af_step, af_max)
            if l[i] < candidate:
                trend_up, candidate = False, extreme
                extreme, acceleration = l[i], af_step
        else:
            candidate = max(candidate, h[i - 1], h[max(i - 2, 0)])
            if l[i] < extreme:
                extreme = l[i]
                acceleration = min(acceleration + af_step, af_max)
            if h[i] > candidate:
                trend_up, candidate = True, extreme
                extreme, acceleration = h[i], af_step
        result[i] = candidate
    return pd.Series(result, index=high.index, name="SAR")
```

SAR 不同库可能采用不同初始方向、触碰边界和极值更新顺序，本函数不声称与所有库逐点一致。同一天既出现新高又跌破候选SAR时，日线不能提供盘中先后顺序，这里按给定递推规则计算；不能把这个日线近似当成可直接执行的盘中止损器。

## 4. 收盘生成状态，下一开盘执行

```python
FEE = 0.0013


def backtest(k, initial_cash=100000.0, fee=FEE):
    if initial_cash <= 0 or not 0 <= fee < 1:
        raise ValueError("资金或费用参数不合法")
    k = k.copy()
    k["SAR"] = parabolic_sar(k.high, k.low, af_step=0.02, af_max=0.20)
    k["long"] = (k.close > k.SAR).astype(int)
    # 当日开盘可执行的目标，来自上一根已经结束的日线
    k["target"] = k["long"].shift(1).fillna(0).astype(int)
    cash, units = float(initial_cash), 0.0
    marks, orders = [float(initial_cash)], []
    for i in range(1, len(k)):
        px = float(k.iloc[i]["open"])
        desired = int(k.iloc[i]["target"])
        if desired == 1 and units == 0:
            units = cash / (px * (1 + fee))
            cost = units * px * fee
            cash -= units * px + cost
            orders.append((k.iloc[i].trade_date, "buy", px, units, cost))
        elif desired == 0 and units > 0:
            cost = units * px * fee
            cash += units * px - cost
            orders.append((k.iloc[i].trade_date, "sell", px, units, cost))
            units = 0.0
        marks.append(cash + units * float(k.iloc[i]["close"]))
    # 从第二根日线开盘开始比较，使用与策略相同的费用和期末估值
    bench_units = initial_cash / (float(k.iloc[1]["open"]) * (1 + fee))
    bench_marks = [initial_cash] + [
        bench_units * float(px) for px in k["close"].iloc[1:]
    ]
    return (pd.Series(marks), pd.Series(bench_marks),
            pd.DataFrame(orders, columns=["date", "side", "price", "qty", "fee"]),
            units > 0)
```

现金和持仓延续到下一天，因此持有期间的隔夜价格变化不会被遗漏。翻空只卖出已有头寸，不建立负数量。最后一个收盘仍持仓时按收盘计价，没有虚构次日卖出；基准也采用相同的末期估值规则，不额外收取未发生的清仓费。

| 关键参数 | 本例 | 需要理解的限制 |
| --- | --- | --- |
| `af_step / af_max` | 0.02 / 0.20 | 加速因子敏感度，初始化会影响初段 |
| `FEE` | 单边0.0013 | 假设买卖对称的研究成本，并非真实税费表 |
| 成交 | 下一根日线开盘 | 假设有足够流动性且可成交 |
| 方向 | 多头或空仓 | 不模拟融券、裸卖空和杠杆 |
| 数量 | 允许碎股 | 没有整手、最低佣金和现金细节限制 |

## 5. 在同一口径下输出绩效

```python
def stats(equity):
    values = pd.Series(equity, dtype=float)
    sessions = len(values) - 1  # 排除初始资金锚点
    if sessions < 1 or (values <= 0).any() or not np.isfinite(values).all():
        raise ValueError("净值或样本数量不合法")
    normalized = values / values.iloc[0]
    total = normalized.iloc[-1] - 1
    annualized = normalized.iloc[-1] ** (252 / sessions) - 1
    drawdown = (normalized / normalized.cummax() - 1).min()
    return float(total), float(annualized), float(drawdown)


if __name__ == "__main__":
    prices = load_daily(QuantDash())
    strategy, benchmark, orders, still_open = backtest(prices)
    total, annual, dd = stats(strategy)
    b_total, b_annual, b_dd = stats(benchmark)
    closed = int((orders["side"] == "sell").sum())
    print(f"SAR 收益{total:.2%} 年化估计{annual:.2%} 最大回撤{dd:.2%}")
    print(f"持有 收益{b_total:.2%} 年化估计{b_annual:.2%} 最大回撤{b_dd:.2%}")
    print("已平仓轮数", closed, "期末仍持仓", still_open)
    print(orders.to_string(index=False))
```

最大回撤包含初始资金锚点，避免把第一天发生的亏损排除在外。252是年交易日数量的简化假设，短样本年化尤其不稳定。这里“已平仓轮数”直接数卖出次数，不把所有订单数除二后掩盖末尾仍持仓的情况。

## 6. 回测仍未覆盖什么

日线开盘并不总能成交，涨跌停、停牌、流动性、冲击成本和滑点可能改变结果。模型未完整覆盖A股T+1、整手、佣金下限和税费差异，0.13%单边仅为研究参数。真实交易规则应单独建模，不能把教学净值当作实盘承诺。

SAR在横盘区间容易反复翻转，费用可能占据很大影响。ADX等趋势过滤可以另作研究，但不能看到结果不好就不断添加规则，再只报告最优组合。应使用多个标的、多个区间与独立验证样本，并注意幸存者偏差。单只500根日线的表现不证明策略长期有效。

## 7. 常见问题 FAQ

**Q：1. 收盘产生信号，为什么不直接按该收盘价交易？**

**A：** 当最终收盘价是计算信号的必要输入时，事先无法保证已按这个价格成交。本文统一用下一开盘，避免这个时间矛盾；真实收盘竞价策略需要更细的订单和信息时点模型，不能直接套用日线结论。

**Q：2. SAR进入空头状态，为什么只是空仓？**

**A：** 普通A股多头研究不能默认具备裸卖空能力。融券另有准入、标的、成本和可借券限制，本文不建模这些条件，因此只退出已有多头。

**Q：3. 趋势指标是否应当跑赢买入持有？**

**A：** 没有这种保证。趋势期和震荡期的表现可能不同，频繁翻转还会增加成本。必须按同一交易区间、同样费用和估值口径比较，结果才能说明特定样本中的差异。

**Q：4. 获取这些日线是否需要付费？**

**A：** 当前权限与配额未在本文核验。单标的、批量和不同市场的调用范围请以实际账户及官方说明为准，不依据历史套餐描述承诺免费或升级门槛。

## 8. 小结

可靠的SAR回测需要完整时间线和账本：明确递推定义、收盘状态、下一开盘成交、持仓连续性、成本与同区间基准。把这些条件写清楚，才有资格讨论某段行情中的收益与回撤。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
