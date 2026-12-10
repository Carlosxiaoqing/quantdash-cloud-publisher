# Python回测唐奇安20/10突破：排除当日通道、下一开盘与历史对照

**一句话回答：**以前N日最高价形成入场上轨、前M日最低价形成退出下轨，收盘高于上轨时观察买入、低于下轨时观察卖出。用`rolling(...).max/min().shift(1)`明确通道不含信号当日，再在下一条日线开盘执行；它只是通道规则的教学模型，不是完整海龟组合系统。

## 1. 为什么“前N日”不能含糊

默认入场20日、退出10日，阈值在当天之前已经由过去高低价确定。如果把当日最高价也放进上轨，合法OHLC下当天收盘不可能严格大于包含自己当日最高的滚动最大值，规则会变成几乎无法触发的另一个定义。

在收盘后知道当日最高本身并不一定是未来信息；问题取决于你声称何时知道阈值、怎样执行。若在盘中下单却先使用全日最高，则存在时间泄露。这里通过排除当日和推迟到下一开盘，把两种时间关系都写清楚，不把所有错误都笼统叫未来函数。

## 2. 价格、参数与历史窗口

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境提供，不打印密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()


def checked_ohlc(raw):
    cols = ["trade_date", "open", "high", "low", "close"]
    if raw is None or raw.empty or not set(cols).issubset(raw.columns):
        raise ValueError("无完整OHLC")
    d = raw[cols].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for col in cols[1:]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
        if not np.isfinite(d[col]).all() or d[col].le(0).any():
            raise ValueError("无效OHLC价格")
    if ((d["high"] < d["low"]).any()
            or (d[["open", "close"]].min(axis=1) < d["low"]).any()
            or (d[["open", "close"]].max(axis=1) > d["high"]).any()):
        raise ValueError("OHLC不满足高低范围")
    return d
```

| 参数或约定 | 示例值 | 含义 |
| --- | --- | --- |
| count | 500根日线 | 实际可用长度需检查 |
| entry_n | 20 | 信号日之前20个最高价的最大值 |
| exit_n | 10 | 信号日之前10个最低价的最小值 |
| shift(1) | 通道后移1条 | 排除信号当日高低价 |
| fee | 0.0013单边 | 约万13简化成本，非真实账户费率 |
| 入场/退出 | close>upper、close<lower | 等于阈值不触发 |
| 执行 | 下一条日线open | 非当日收盘成交 |

前复权减少公司行动机械跳价，但这里仍是调整价格、小数份额和现金的教学模型，不是原始报价下的真实股份、分红和税费记账。停牌或缺行也会让前20条观察不同于完整20个市场交易日。

## 3. 完整回测与共同基准

```python
def donchian_backtest(symbol, count=500, entry_n=20, exit_n=10,
                      fee=0.0013, closed_date=None):
    if (not isinstance(entry_n, int) or not isinstance(exit_n, int)
            or min(entry_n, exit_n) < 1 or not np.isfinite(fee) or not (0 <= fee < 1)):
        raise ValueError("通道窗口或费用不合法")
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    df = checked_ohlc(raw)
    if closed_date is not None:
        last = pd.Timestamp(closed_date)
        df = df.loc[df["trade_date"] <= last].reset_index(drop=True)
        if df.empty or df["trade_date"].iloc[-1].normalize() != last.normalize():
            raise ValueError("指定已收盘日没有记录")
    upper = df["high"].rolling(entry_n, min_periods=entry_n).max().shift(1)
    lower = df["low"].rolling(exit_n, min_periods=exit_n).min().shift(1)
    start = max(entry_n, exit_n) + 1
    if len(df) <= start:
        raise ValueError("预热后无评价区间")
    cash, shares = 1.0, 0.0
    orders, path = [], []
    for i in range(start, len(df)):
        signal_pos = i - 1
        px = float(df["open"].iloc[i])
        buy = df["close"].iloc[signal_pos] > upper.iloc[signal_pos]
        sell = df["close"].iloc[signal_pos] < lower.iloc[signal_pos]
        if shares == 0 and buy:
            shares = cash / (px * (1 + fee))
            cash = 0.0
            orders.append({"side": "buy", "signal_date": df["trade_date"].iloc[signal_pos],
                           "fill_date": df["trade_date"].iloc[i], "price": px})
        elif shares > 0 and sell:
            cash = shares * px * (1 - fee)
            shares = 0.0
            orders.append({"side": "sell", "signal_date": df["trade_date"].iloc[signal_pos],
                           "fill_date": df["trade_date"].iloc[i], "price": px})
        path.append({"date": df["trade_date"].iloc[i],
                     "equity": cash + shares * df["close"].iloc[i]})
    curve = pd.DataFrame(path).set_index("date")["equity"]
    marked = pd.Series([1.0] + curve.tolist())
    benchmark = float(df["close"].iloc[-1]) / (float(df["open"].iloc[start]) * (1 + fee))
    return {"symbol": symbol, "start_date": str(df["trade_date"].iloc[start].date()),
            "end_date": str(df["trade_date"].iloc[-1].date()),
            "strategy_ret_pct": (float(curve.iloc[-1]) - 1) * 100,
            "buyhold_net_marked_ret_pct": (benchmark - 1) * 100,
            "max_drawdown_pct": float((marked / marked.cummax() - 1).min()) * 100,
            "orders": len(orders), "completed_round_trips": sum(x["side"] == "sell" for x in orders),
            "holding_at_end": bool(shares > 0), "equity_curve": curve,
            "order_log": pd.DataFrame(orders)}

for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    report = donchian_backtest(symbol, closed_date="2026-12-10")
    print({k: v for k, v in report.items() if k not in {"equity_curve", "order_log"}})
```

这里的突破是当前收盘超过前期阈值，空仓时满足即可，不另加“昨天尚未超过上轨”的严格交叉条件。通道在信号日排除当天，执行时又只读取上一日信号，不能把这两次时间安排误看成重复shift同一个收益。

基准从相同评价起点开盘买入，扣相同买入成本，期末按相同收盘估值；策略和基准都不强制末日卖出。订单数是买与卖的单边动作数，完整交易以实际卖出计数，末尾仓位单列。最后收盘的新信号没有下一条开盘，所以不会执行。

## 4. 历史表格与修正后的结果不能混用

以下保留约500条观察、含简化费用的历史演示，采用信号当日收盘的旧教学假设，缺少完整起止日期与订单清单。本次没有复算，不能作为上面下一开盘模型的输出。

| 历史标的 | 历史策略收益 | 历史买入持有 | 单边动作数 |
| --- | --- | --- | --- |
| 贵州茅台600519.SH | -2.5% | -1.9% | 7 |
| 平安银行000001.SZ | +1.9% | +25.1% | 9 |
| 招商银行600036.SH | +2.0% | +32.3% | 10 |

这组历史记录中策略落后，可能需要检查趋势暴露、退出时点、交易费用与区间选择，但不能从表格独立证明每次退出都是假突破止损。跌破10日下轨也可能是在已有盈利之后退出，不是所有卖出都等于亏损。

价量样本、执行时点、费率计提和基准起点改变后，应重新生成对照。本文没有执行取数、回测或输出新的收益，不把旧数字包装成当前真实表现。

## 5. 它与完整海龟系统还差什么

完整的相关系统还涉及多品种、波动调整仓位、风险上限、分批加仓及不同市场执行规则。本例只是单标的全仓/空仓的通道条件，不因为用了20/10就拥有那些风险管理特征。分散和仓位管理也不能保证策略稳定盈利。

参数55/20可以作为另一个事先定义的系统研究，不应在一个样本里反复挑到最优后宣称可推广。换窗口时预热与评价起点会改变，跨参数比较应统一实际评价区间并留出样本外数据，否则结果可能混入不同的市场阶段。

震荡区间可能反复触发条件，持续趋势也可能给持仓带来收益，但具体策略表现取决于路径、成本和规则。当前股票池遗漏退市标的会带来幸存者偏差；停牌、涨跌停、开盘无成交、整数手和价格冲击也未在此模拟，不能直接转成实盘指令。

## 6. 常见问题（FAQ）

**Q：1. 为什么某段通道回测会落后买入持有？**

**A：** 错过上涨、反复进出、退出时点与费用都可能影响结果，需要从订单和价格路径检验。某几只股票的历史表不能证明所有区间都会落后，也不能把每次卖出都叫止损。

**Q：2. 改成55日入场、20日退出会更好吗？**

**A：** 可能不同，但没有先验保证。应事先定义参数、统一预热后的评价日期，跨样本检查，而不是只挑某个标的过去最好看的组合。

**Q：3. 这段模型能直接实盘吗？**

**A：** 不能。虽然明确了下一开盘时序，仍是复权价格、小数份额和简化费用模型，没有完整交易制度、仓位控制、公司行动或真实撮合，需另建执行和风险系统。

**Q：4. 500根日线与批量历史有什么权限要求？**

**A：** 以当前QuantDash账号的标的、历史深度和调用范围为准。本文不承诺免费条数、套餐门槛或任意股票都返回相同历史长度。

## 7. 小结

唐奇安回测先要明确阈值来自哪几天、信号何时知道、何时成交。把20/10、成本、共同基准、未平仓与旧历史表的限制写清楚，才适合进一步讨论策略表现；“海龟”名称本身不是收益验证。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
