# Python回测RSI超卖反弹：Wilder初值、次日开盘和同区间基准

**一句话回答：**先用明确初值的Wilder RSI生成收盘信号，再在下一根开盘按阈值执行买卖，并将费用、净值与同起止买入持有基准一起记录。RSI低于30不保证反弹；三个历史例子也不足以证明策略在某种行情中必然占优。

## 1. 把超卖标签变成可复核规则

本文研究的是空仓且前一完成日RSI<30时买入，持仓且前一日RSI>55时卖出，其他情况维持仓位。它是低于阈值的状态规则，不额外要求“今天刚跌破30”；若改成交叉事件，那是另一套策略。

| 参数 | 数值 | 解释 |
| --- | --- | --- |
| n | 14 | Wilder平均涨跌幅窗口 |
| buy_th / sell_th | 30 / 55 | 严格小于和大于才触发 |
| count | 500 | 请求观察数，不保证覆盖同一历史区间 |
| fee | 0.0013 | 成交名义金额上的单边综合比例假设 |
| 成交时间 | 下一观察开盘 | 不用当日完整收盘信息成交于同一收盘 |

费用参数是教学假设，不能代表每个市场、券商、标的和日期的真实费率；滑点也不会恒定按固定比例发生。

## 2. Wilder平滑先处理首个种子和极端状态

```bash
python -m pip install quantdash pandas numpy
# 运行环境安全设置QUANTDASH_API_KEY，不打印真实值。
```

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash
qd = QuantDash()

def wilder_rsi(close, n=14):
    if n < 1:
        raise ValueError("n必须为正整数")
    delta = close.diff()
    gain, loss = delta.clip(lower=0.0), (-delta).clip(lower=0.0)
    ag = pd.Series(np.nan, index=close.index)
    al = ag.copy()
    if len(close) <= n:
        return ag
    ag.iloc[n] = gain.iloc[1:n+1].mean()
    al.iloc[n] = loss.iloc[1:n+1].mean()
    for j in range(n+1, len(close)):
        ag.iloc[j] = ((n-1)*ag.iloc[j-1] + gain.iloc[j])/n
        al.iloc[j] = ((n-1)*al.iloc[j-1] + loss.iloc[j])/n
    value = 100 - 100/(1 + ag/al.where(al > 0))
    value.loc[(al == 0) & (ag > 0)] = 100.0
    value.loc[(ag == 0) & (al > 0)] = 0.0
    value.loc[(ag == 0) & (al == 0)] = 50.0
    return value

def clean_prices(raw):
    if raw is None or raw.empty:
        raise ValueError("没有行情")
    d = raw[["trade_date", "open", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for name in ["open", "close"]:
        d[name] = pd.to_numeric(d[name], errors="raise")
    x = d[["open", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("报价必须为有限正数")
    return d
```

首个平均涨跌幅由前n个价格变化的算术均值初始化，随后递推((n-1)×上一平均+当前变化)/n。直接从第一项ewm(alpha=1/n,adjust=False)开始，是另一种种子约定；有限样本下不能说两者必然与所有软件一致。

只有上涨而无下跌时RSI取100，只有下跌取0；两者都为0的恒价情况本文约定50，并明确这不是所有终端的统一约定。前n个变化未满时保持NaN，不用0填充让它触发超卖。

## 3. 次日开盘执行，同时返回净值和订单

```python
def rsi_backtest(symbol, count=500, n=14, buy_th=30, sell_th=55, fee=0.0013):
    if not 0 <= fee < 1 or not 0 <= buy_th < sell_th <= 100:
        raise ValueError("阈值或费用不合法")
    d = clean_prices(qd.klines.get(symbol, period="1d", count=count,
                                 adjust="forward", to_dataframe=True))
    d["rsi"] = wilder_rsi(d["close"], n)
    start = n+1
    if len(d) <= start:
        raise ValueError("没有预热后的评价区间")
    cash, shares, entries, exits = 1.0, 0.0, 0, 0
    equity, orders = [], []
    for i in range(start, len(d)):
        signal_rsi = d["rsi"].iloc[i-1]
        price = d["open"].iloc[i]
        if np.isfinite(signal_rsi):
            if shares == 0 and signal_rsi < buy_th:
                shares = cash/(price*(1+fee))
                cash = 0.0
                entries += 1
                orders.append({"date":str(d["trade_date"].iloc[i]), "side":"buy", "price":float(price)})
            elif shares > 0 and signal_rsi > sell_th:
                cash = shares*price*(1-fee)
                shares = 0.0
                exits += 1
                orders.append({"date":str(d["trade_date"].iloc[i]), "side":"sell", "price":float(price)})
        equity.append(cash + shares*d["close"].iloc[i])
    nav = pd.Series(equity, index=d["trade_date"].iloc[start:])
    peaks = np.maximum.accumulate(np.r_[1.0, nav.to_numpy()])
    maxdd = float(np.min(np.r_[1.0, nav.to_numpy()]/peaks - 1))
    bh = d["close"].iloc[-1]/(d["open"].iloc[start]*(1+fee))
    summary = {"strategy_ret_%":100*(nav.iloc[-1]-1),
        "buyhold_ret_%":100*(bh-1), "max_drawdown_%":100*maxdd,
        "entries":entries, "exits":exits, "orders":entries+exits,
        "ending_position":bool(shares > 0),
        "start":str(d["trade_date"].iloc[start]), "end":str(d["trade_date"].iloc[-1])}
    return summary, nav, pd.DataFrame(orders)

for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    summary, nav, orders = rsi_backtest(symbol)
    print(symbol, summary)
    # 如需审计每笔假设成交，可查看orders，不应仅比较最终收益。
```

每次循环只读取i-1的RSI，使用i的开盘价；不会用i日收盘才知道的指标提前在i开盘交易。基准同样从评价起点开盘买入，计入一次买入费，末日按收盘估值。策略和基准均不强制期末卖出；若要清仓，两边都应按同样规则计算卖出费。

这里允许小数股、全部资金建仓，使用复权开盘和收盘进行抽象比较，没有手数、现金分红、停复牌、涨跌停排队或真实冲击模型。缺失观察还可能把下一观察误当下一交易日，必须在严肃研究中加入日历和可交易性检查。

## 4. 保留历史表，但不当成新实现的结果

下面是约500根日线的一组历史演示，采用过同收盘信号成交等简化口径。本次没有运行；由于种子、成交时间、费用与基准已明确调整，不能期待上方代码复现这些数字。

| 标的 | 历史策略收益 | 历史买入持有 | 历史记录的入场次数 |
| --- | --- | --- | --- |
| 600519.SH | +9.4% | +3.2% | 4 |
| 000001.SZ | +14.8% | +35.2% | 4 |
| 600036.SH | +5.1% | +52.1% | 3 |

这组记录只能说明三个特定例子里一只领先、两只落后。不能由此推出“只在震荡或弱势有效”，也不能确认每次落后都由提前卖出造成。需要进一步检查持仓轨迹、交易记录、多区间与样本外数据。

现存股票列表用于历史研究会产生幸存者偏差，退市样本和历史可见范围要另行纳入。阈值70可能延长持仓，也可能增加回撤；在单段历史反复调参会造成过拟合，含费也不等于真实可成交。

## 5. 常见问题（FAQ）

**Q：1. 为何RSI反弹策略可能落后买入持有？**

**A：** 一种机制是趋势持续时阈值卖出使策略空仓，错过后续上涨，但这不是对每个样本的已证实归因。还需看持仓时间、买入成本、费用和行情区间，历史表不能证明普遍规律。

**Q：2. 把55改成70是否一定改善？**

**A：** 没有保证。提高阈值会改变离场时点和风险路径，应提前设计多参数、多区间和样本外检验，不能只在一只股票的旧数据上选择最好值。

**Q：3. 这个实现能直接执行实盘交易吗？**

**A：** 不能。它只是含比例费用、允许小数股的教学模拟；没有真实撮合、涨跌停与停牌、手数、冲击成本或完整现金流模型。次日开盘修正也不自动解决这些问题。

**Q：4. 500根日线是否有固定免费保证？**

**A：** 没有在本文作这类承诺。标的范围、历史长度和调用额度取决于当前账号权限与官方说明，计算逻辑不依赖历史套餐名称。

## 6. 小结

回测的首要价值是让假设可检查：RSI种子、阈值状态、下一观察成交、费用、基准和期末估值需要一一对应。保留历史结果的限制，再检查多时段与可交易性，才能避免将一个超卖标签误读成稳定收益公式。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
