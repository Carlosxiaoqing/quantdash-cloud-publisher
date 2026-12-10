# Python回测MACD金叉死叉：12/26/9、次日开盘、成本与同区间基准

**一句话回答：**用递推EMA计算DIF与DEA，严格判断上一观察的DIF≤DEA、当前DIF>DEA为金叉，反向为死叉。收盘信号应在下一根开盘执行，记录买卖动作与未平仓状态，并用相同起止、成本和期末估值口径比较买入持有；指标名称不能保证策略收益。

## 1. 为什么不能只看DIF在DEA上方

DIF>DEA描述当前相对位置，不等于当天刚发生上穿。若每天在上方就重复买，会变成另一套仓位规则。本例只在空仓遇到金叉入场、持仓遇到死叉退出，不加仓、不做空。

MACD由过去价格平滑得到，存在滞后；震荡时交叉可能反复出现，也可能错过部分早期上涨。但不能据此预先保证它必然跑输或趋势行情里一定不如持有。费用、执行时点和样本区间都需要真实计算，不能由流行说法替代。

## 2. 价格输入与12/26/9递推约定

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY通过安全环境变量提供，不打印真实值。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()


def clean_open_close(raw):
    if raw is None or raw.empty:
        raise ValueError("没有日线")
    df = raw[["trade_date", "open", "close"]].copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="raise")
    df = df.sort_values("trade_date").reset_index(drop=True)
    if df["trade_date"].isna().any() or df["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for col in ["open", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if not np.isfinite(df[col]).all() or df[col].le(0).any():
            raise ValueError("开收盘价格不合格")
    return df


def macd(close, fast=12, slow=26, signal=9):
    if not (1 <= fast < slow) or signal < 1:
        raise ValueError("EMA周期不合法")
    ef = close.ewm(span=fast, adjust=False).mean()
    es = close.ewm(span=slow, adjust=False).mean()
    dif = ef - es
    dea = dif.ewm(span=signal, adjust=False).mean()
    return dif, dea
```

adjust=False表示从序列起点递推，这里EMA种子取第一条价格，DEA从第一条DIF递推。与用更长前置历史或不同初始均值的软件，有限样本结果可能不同；跳过35根只是固定预热选择，不代表指标已与所有终端完全收敛。

| 参数或条件 | 本文设置 | 解释 |
| --- | --- | --- |
| fast/slow | 12/26 | DIF为两条EMA之差 |
| signal | 9 | DEA为DIF的EMA |
| count | 500根日线 | 以实际返回长度为准 |
| warmup | 至少35根 | 默认约slow+signal，种子影响仍可能存在 |
| fee | 0.0013单边 | 约万13的简化成本参数 |
| 入场/退出 | 严格交叉 | 不是每天根据大小重复下单 |
| 执行 | 下一条日线open | 最后一个收盘信号不凭空成交 |

前复权帮助减少公司行动造成的机械价格跳变，但以复权价格和小数份额交易只是连续价格模型。分红现金、股份变化、整数手和真实撮合没有因此被精确模拟。

## 3. 完整事件回测与订单日志

```python
def macd_backtest(symbol, count=500, fee=0.0013, warmup=35,
                  fast=12, slow=26, signal=9, closed_date=None):
    if not np.isfinite(fee) or not (0 <= fee < 1):
        raise ValueError("费用不合法")
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    df = clean_open_close(raw)
    if closed_date is not None:
        cutoff = pd.Timestamp(closed_date)
        df = df.loc[df["trade_date"] <= cutoff].reset_index(drop=True)
        if df.empty or df["trade_date"].iloc[-1].normalize() != cutoff.normalize():
            raise ValueError("没有指定的已收盘观察日")
    dif, dea = macd(df["close"], fast, slow, signal)
    gold = dif.gt(dea) & dif.shift(1).le(dea.shift(1))
    dead = dif.lt(dea) & dif.shift(1).ge(dea.shift(1))
    start = max(warmup, slow + signal)
    if len(df) <= start or start < 2:
        raise ValueError("预热后没有足够评价观察")
    cash, units = 1.0, 0.0
    orders, path = [], []
    for i in range(start, len(df)):
        px = float(df["open"].iloc[i])
        if units == 0 and bool(gold.iloc[i - 1]):
            units = cash / (px * (1 + fee))
            cash = 0.0
            orders.append({"side": "buy", "signal_date": df["trade_date"].iloc[i - 1],
                           "fill_date": df["trade_date"].iloc[i], "price": px})
        elif units > 0 and bool(dead.iloc[i - 1]):
            cash = units * px * (1 - fee)
            units = 0.0
            orders.append({"side": "sell", "signal_date": df["trade_date"].iloc[i - 1],
                           "fill_date": df["trade_date"].iloc[i], "price": px})
        path.append({"date": df["trade_date"].iloc[i],
                     "equity": cash + units * df["close"].iloc[i]})
    curve = pd.DataFrame(path).set_index("date")["equity"]
    initial_and_close = pd.Series([1.0] + curve.tolist())
    benchmark = float(df["close"].iloc[-1]) / (
        float(df["open"].iloc[start]) * (1 + fee))
    return {"symbol": symbol,
            "start_date": str(df["trade_date"].iloc[start].date()),
            "end_date": str(df["trade_date"].iloc[-1].date()),
            "strategy_ret_pct": (float(curve.iloc[-1]) - 1) * 100,
            "buyhold_net_marked_ret_pct": (benchmark - 1) * 100,
            "max_drawdown_pct": float((initial_and_close / initial_and_close.cummax() - 1).min()) * 100,
            "orders": len(orders), "completed_round_trips": sum(o["side"] == "sell" for o in orders),
            "holding_at_end": bool(units > 0),
            "equity_curve": curve, "order_log": pd.DataFrame(orders)}

for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    report = macd_backtest(symbol, closed_date="2026-12-10")
    print({k: v for k, v in report.items() if k not in {"equity_curve", "order_log"}})
```

日期只是展示显式截止日参数，本文未查询或回测该日。若不指定closed_date，也需先核对最后一根是否已完成，不能把盘中数据当最终收盘。

每次开盘只看上一根已知的交叉，避免用当前收盘信息又假定同一收盘成交。起点是共同预热结束后的开盘，基准在同一开盘买入、同一末日收盘估值，扣相同买入成本；两者都没有强制末日卖出，所以不扣尚未发生的卖出费。

订单日志区分单边动作数与实际完成卖出次数。期末持仓只作估值，不把奇数订单除2就当作全部平仓。回撤从初始1与收盘财富计算，未覆盖盘中更深损失。

## 4. 三股历史对照及其时序限制

以下为旧教学口径的历史记录：约500个价格观察，跳过35根，含简化费用，使用信号同日收盘假定成交。它没有在本文复算，也不是上面次日开盘版本的收益结果。

| 历史标的 | 历史策略收益 | 历史买入持有 | 单边动作数 |
| --- | --- | --- | --- |
| 贵州茅台600519.SH | -16.3% | -13.5% | 19 |
| 平安银行000001.SZ | +4.7% | +7.3% | 17 |
| 招商银行600036.SH | -0.6% | +13.4% | 20 |

这组历史记录都落后于当时基准，但没有完整起止日期与订单路径可在这里复核归因；不能仅凭表格就把差距全归为手续费或假信号。执行时点、成本计提、种子与窗口改变后，必须重新计算，不能沿用这几个数字证明新模型。

信号多会增加换手成本，但毛收益也可能变化，不能据此保证净收益随信号数单调下降。同样，基准对照提供机会成本背景，不等于绝对收益本身没有研究价值。

## 5. 周线、过滤器与现实执行

周线可能减少观察和信号，但会更滞后，是否更稳或更有效仍需验证。先按完整周线形成指标，周结束之后才知道该周交叉，不能把周五收盘计算出的值提前用于周内交易；下一可成交时点也要重新定义。

加入ADX≥25、均线趋势或其他入场过滤后，就是另一套系统。需要明确过滤器的计算、预热、可知时间与退出条件，重新检验成本和样本外结果，不能默认它已经消除震荡误触发。本文没有调用未经资料确认的SDK指标接口。

该教学模型没有完整模拟停牌、涨跌停、开盘无成交、冲击成本、整数手和历史可投资股票池。前后两条日线若跨多天，下一条open不一定是下一市场交易日；实盘需要相应交易日历、执行规则和风控，不能直接复制函数下单。

## 6. 常见问题（FAQ）

**Q：1. 为什么某段MACD策略会比持有差？**

**A：** 平滑滞后、震荡换手、成本与错过上涨都可能影响结果，具体要从订单和价格路径验证。某三股的历史差距不证明所有时期都跑输，也不能保证趋势行情下一定有效。

**Q：2. 改用周线是否更好？**

**A：** 周期变化会同时改变信号频率、滞后和评价样本。必须用完整周结束后的可知信息定义执行时点，再跨标的与区间验证，不能只看信号变少。

**Q：3. 这段代码能直接实盘运行吗？**

**A：** 它是历史教学模型，虽然修正为下一开盘执行，仍缺真实撮合、交易制度、现金与股份变化及完整风控。不能把模拟的复权小数份额当作可直接提交的真实订单。

**Q：4. 读取500根日线有什么权限前提？**

**A：** 按当前QuantDash账号的标的、历史与批量范围确认。500是请求容量，不是固定免费权益或所有标的都具备的历史长度。

## 7. 小结

一套可复核的MACD比较，应先把递推口径、交叉定义、信号和成交日期、费用及同区间基准写清楚。历史跑输表格可以保留，但修正执行假设后需要新计算；没有真实运行就不应把旧数字当新验证。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
