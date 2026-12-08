# KDJ金叉死叉怎样回测：持仓状态、次日开盘与交易胜率

**一句话回答：** 用9/3/3参数计算K、D、J，收盘确认交叉后在下一根日线开盘执行；买入、卖出和“不动作”必须分开表示，再通过现金与数量连续估值、扣费用，才能得到完整收益、回撤和已平仓交易胜率。

## 1. 画出交叉，离可信回测还差一个账本

K上穿D、下穿D是常见随机指标事件，但把图上的交点变成收益，需要明确何时知道信号、何时执行以及持仓怎样延续。若依赖最终收盘价计算信号，就不能再假设提前按同一根开盘成交。

还有一个容易隐藏的程序错误：若把卖出和“不动作”都编码为0，再把所有0替换为空值并前向填充，卖出事件也会消失，仓位可能一直保持为1。正确方法是让事件改变状态，或者用不同的编码明确退出。

下例保留600519.SH的500根前复权日线、9/3/3、可选J<20与单边0.0013费用。没有运行取数和回测，不展示虚构收益或胜率。

## 2. 获取同口径OHLC并校验数据

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def load_prices(client):
    k = client.klines.get("600519.SH", period="1d", count=500,
                          adjust="forward", to_dataframe=True)
    needed = {"trade_date", "open", "high", "low", "close"}
    if k is None or k.empty or not needed.issubset(k.columns):
        raise ValueError("日线为空或OHLC字段缺失")
    k = k.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if len(k) < 12 or k.trade_date.duplicated().any():
        raise ValueError("记录过少或日期重复")
    for c in ["open", "high", "low", "close"]:
        k[c] = pd.to_numeric(k[c], errors="coerce")
        if not np.isfinite(k[c]).all() or (k[c] <= 0).any():
            raise ValueError("价格存在缺失、非有限或非正值")
    if ((k.high < k.low) | (k.open > k.high) | (k.open < k.low)
        | (k.close > k.high) | (k.close < k.low)).any():
        raise ValueError("OHLC关系异常")
    return k
```

这里假设日期形式统一可排序，不填补不存在的可成交日。前复权用于保持价格比较口径，仍需保存所用数据版本；它不能代替现金分红、税费和现实成交规则的完整建模。

## 3. 明确KDJ公式、种子与无效窗口

RSV为 `(close - N期最低) / (N期最高 - N期最低) ×100`。K以RSV作递归平滑，D再平滑K，J为 `3K-2D`。`com=2`对应alpha为1/3，但不同终端的初始值和缺失规则可能不同，参数相同不保证逐点一致。

```python
def kdj(k, n=9, k_smooth=3, d_smooth=3):
    for value in [n, k_smooth, d_smooth]:
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError("周期和平滑参数必须为正整数")
    low_n = k["low"].rolling(n, min_periods=n).min()
    high_n = k["high"].rolling(n, min_periods=n).max()
    span = high_n - low_n
    rsv = ((k["close"] - low_n) / span.where(span > 0) * 100)
    rsv = rsv.replace([np.inf, -np.inf], np.nan)
    valid = rsv.notna()
    # 首个有效观测作种子；无效RSV不更新平滑状态，也不对外输出信号值
    k_internal = rsv.ewm(com=k_smooth - 1, adjust=False, ignore_na=True).mean()
    kval = k_internal.where(valid)
    dval = kval.ewm(com=d_smooth - 1, adjust=False, ignore_na=True).mean().where(valid)
    jval = (3 * kval - 2 * dval).where(valid)
    return kval, dval, jval


def add_signals(k, use_j_filter=True):
    data = k.copy()
    data["K"], data["D"], data["J"] = kdj(data, 9, 3, 3)
    valid = data[["K", "D", "J"]].notna().all(axis=1)
    pair = valid & valid.shift(1, fill_value=False)
    data["golden"] = pair & (data.K > data.D) & (data.K.shift(1) <= data.D.shift(1))
    data["dead"] = pair & (data.K < data.D) & (data.K.shift(1) >= data.D.shift(1))
    data["buy"] = data["golden"] & (data.J < 20) if use_j_filter else data["golden"]
    return data
```

n根窗口高低价相等时，RSV分母为零，这里保留NaN，不擅自给50或0。有效交叉必须有连续两根有效指标值，避免把预热结束或缺口恢复当成真实交叉。本例采用首个有效RSV作为种子，并非所有软件常见的K/D初值50约定。

## 4. 信号后一开盘改变真实状态

```python
FEE = 0.0013
USE_J_FILTER = True


def simulate(data, initial=100000.0, fee=FEE):
    if initial <= 0 or not 0 <= fee < 1:
        raise ValueError("资金或费用率不合法")
    start = 10  # 9根预热、相邻指标比较，再等待下一开盘
    cash, qty, entry_outlay = float(initial), 0.0, None
    equity, held, orders, closed_returns = [float(initial)], [], [], []
    for i in range(start, len(data)):
        signal = data.iloc[i - 1]  # 上一收盘已经可知
        px = float(data.iloc[i]["open"])
        if qty == 0 and bool(signal["buy"]):
            entry_outlay = cash
            qty = cash / (px * (1 + fee))
            cost = qty * px * fee
            cash -= qty * px + cost
            orders.append((data.iloc[i].trade_date, "buy", px, qty, cost))
        elif qty > 0 and bool(signal["dead"]):
            cost = qty * px * fee
            proceeds = qty * px - cost
            cash += proceeds
            closed_returns.append(proceeds / entry_outlay - 1)
            orders.append((data.iloc[i].trade_date, "sell", px, qty, cost))
            qty, entry_outlay = 0.0, None
        held.append(qty > 0)
        equity.append(cash + qty * float(data.iloc[i]["close"]))
    benchmark_qty = initial / (float(data.iloc[start]["open"]) * (1 + fee))
    benchmark = [initial] + [benchmark_qty * float(c) for c in data.close.iloc[start:]]
    return {"equity": pd.Series(equity), "benchmark": pd.Series(benchmark),
            "held_at_close": pd.Series(held), "closed_returns": closed_returns,
            "open_position": qty > 0,
            "orders": pd.DataFrame(orders, columns=["date", "side", "price", "qty", "fee"])}
```

没有信号时，现金和数量保持原状态；死叉明确卖出，未把它变成“延续上一状态”。同一笔持仓跨日连续估值，隔夜和日内价格变化都留在账本里。最后仍持仓时按末日收盘估值，不虚构尚不存在的次日卖出。

基准从相同的首个可执行开盘开始，买入费用和期末估值规则也一致。费用0.0013是对称单边研究参数，不代表真实佣金、税费和最低收费结构。代码允许碎股，没有模拟滑点、涨跌停、停牌和完整A股T+1约束。

## 5. 区分交易胜率、盈利日与账户收益

```python
def performance(equity):
    nav = equity / equity.iloc[0]
    sessions = len(nav) - 1
    if sessions < 1 or not np.isfinite(nav).all() or (nav <= 0).any():
        raise ValueError("净值或样本数量不合法")
    return {"total": float(nav.iloc[-1] - 1),
            "annualized": float(nav.iloc[-1] ** (252 / sessions) - 1),
            "max_drawdown": float((nav / nav.cummax() - 1).min())}


if __name__ == "__main__":
    prices = load_prices(QuantDash())
    signals = add_signals(prices, use_j_filter=USE_J_FILTER)
    result = simulate(signals)
    stats = performance(result["equity"])
    baseline = performance(result["benchmark"])
    closed = result["closed_returns"]
    win_rate = sum(r > 0 for r in closed) / len(closed) if closed else np.nan
    positive_days = int((result["equity"].pct_change(fill_method=None) > 0).sum())
    print("策略绩效", stats)
    print("同区间持有绩效", baseline)
    print("已平仓轮数", len(closed), "已平仓交易胜率", win_rate)
    print("收盘持仓天数", int(result["held_at_close"].sum()), "账户盈利日数", positive_days)
    print("期末仍持仓", result["open_position"])
    print(result["orders"].to_string(index=False))
```

已平仓交易胜率的分母是完成买卖的轮数，不是持仓天数；账户盈利日是逐日净值上升的次数，不能冒充交易胜率。无已平仓交易时胜率为NaN，不报成0%或100%。回撤包含初始资金锚点，252日年化只是交易日数量的简化假设。

| 参数 | 本例 | 意义与边界 |
| --- | --- | --- |
| n / K平滑 / D平滑 | 9 / 3 / 3 | 指标窗口和递归平滑 |
| J过滤 | `USE_J_FILTER=True`，J<20 | 只筛买入，不保证改善胜率 |
| 单边费用 | 0.0013 | 对称成本假设，可与实际模型不同 |
| 成交 | 信号后下一开盘 | 以可成交为前提的教学简化 |

## 6. 过滤与回测限制

J<20会减少可买入交叉，也可能错过趋势延续。交易更少不等于质量更高或回撤更低，需要在多个标的、多个时期及独立样本中比较。短周期可能更敏感，但“更敏感”不直接等于更有效。

交易规则、费用、复权和样本选择都可能影响结论。单标的500根日线不足以证明策略长期有效，参数调整还要防止过拟合和幸存者偏差。本文没有运行结果，不把可执行代码当作已经验证的策略。

## 7. 常见问题 FAQ

**Q：1. 收盘形成交叉，为什么不直接按这根收盘成交？**

**A：** 当最终收盘价是计算输入时，事前无法保证已按同一价格成交。本文等下一开盘；真实收盘竞价策略需要更细的信息和订单时点模型，不能仅用日线作保证。

**Q：2. 9/3/3是不是必须使用的参数？**

**A：** 它是这里的默认约定，其他参数会改变灵敏度。比较之前还需统一RSV、初始化和缺失处理，不应看到哪个软件数值不同就直接判错。

**Q：3. 加J<20后交易变少，是否代表更好？**

**A：** 它直接缩小了买入条件，数量下降并不意外。是否更好要看同口径收益、回撤、成本和样本外表现，不能只凭交易次数推断。

**Q：4. 多标的回测需要哪种权限？**

**A：** 本地指标与账本运算不访问服务，历史日线或批量请求的实际权限与额度需按账号核查。本文不沿用历史免费范围和套餐门槛。

## 8. 小结

KDJ策略的验证应从状态、时点与账本入手。让卖出真正改变持仓，保留成本与未平仓估值，再把交易胜率与盈利日分开，得到的指标才有清晰含义。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
