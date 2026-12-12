# 分钟线算波动率更准吗？Python实现日内RV并讲清隔夜、窗口和年化

**一句话回答：**分钟收益平方和能补充日收盘价没有展示的路径信息，但结果取决于采样、噪声与区间；按日检查完整数据，分别说明日内、隔夜和年化口径，比简单把240根数据当五天更重要。

## 1. 先区分三个常被混叫的波动率

一只股票盘中大涨大跌后回到昨收，单日收盘收益接近0，却有明显日内风险。日频历史波动率利用一串日收益的标准差；已实现波动率利用更高频率下每段收益的平方和；隐含波动率则是从期权价格结合模型推导。三者观察角度不同，RV不会因为频率高就自动成为未来风险的真值。

尤其在一分钟等较细频率下，微观结构噪声、买卖报价跳动和异常成交可能放大估计。5分钟或15分钟是可以研究的折中，而不是无条件更优的频率。需要在同一日期范围检查采样敏感性，并对隔夜是否计入给出明确说明。

## 2. 用完整日而非条数估算样本长度

日度方差定义为同一交易日内若干对数收益的平方和；对完整日的方差取平均再乘年交易日数，最后开根得到年化。日RV是当日方差开根，不能把这两个单位混称。年化系数252是约定，不是所有年份都恰有252个交易日。

5分钟数据在常规四小时交易中约48根，15分钟约16根，但240根请求未必覆盖恰好五个完整日，起止日可能只有半天。还必须按接口确认trade_date、trade_time和close的含义，核对开盘与收盘标签、集合竞价及午间安排。本文让调用者提供已核验的完整时刻列表；只数行数会漏过同数量的缺失加重复。

## 3. 把计算路径写成可审计函数

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def realized_daily(frame, expected_times, trading_days=252):
    # expected_times: 按供应商5分钟收盘标签定义的完整交易时刻列表。
    if len(expected_times) < 2 or len(set(expected_times)) != len(expected_times):
        raise ValueError("invalid expected time grid")
    if trading_days <= 0:
        raise ValueError("trading_days must be positive")
    if frame is None or frame.empty:
        raise ValueError("no minute bars")
    d = frame.copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise").dt.normalize()
    # 本函数约定 trade_time 是 HH:MM 或 HH:MM:SS 字符串；其他格式先显式转换。
    d["clock"] = pd.to_datetime(d["trade_time"], format="%H:%M:%S", errors="coerce").dt.strftime("%H:%M")
    short = d.clock.isna()
    d.loc[short, "clock"] = pd.to_datetime(d.loc[short, "trade_time"],
                                          format="%H:%M", errors="raise").dt.strftime("%H:%M")
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(d.close).all() or (d.close <= 0).any():
        raise ValueError("non-positive or missing close")
    if d.duplicated(["trade_date", "clock"]).any():
        raise ValueError("duplicate minute bar")
    rows, excluded = [], []
    for date, group in d.groupby("trade_date", sort=True):
        g = group.sort_values("clock")
        if set(g.clock) != set(expected_times):
            excluded.append({"trade_date": str(date.date()), "bars": len(g),
                             "reason": "incomplete or unexpected time grid"})
            continue
        r = np.log(g.close / g.close.shift()).dropna()
        variance = float((r*r).sum())
        rows.append({"trade_date": date, "bars": len(g), "returns": len(r),
                     "rv_variance": variance, "rv": np.sqrt(variance)})
    daily = pd.DataFrame(rows)
    if daily.empty:
        raise ValueError("no complete trading day; do not annualize")
    daily = daily.set_index("trade_date").sort_index()
    daily["annualized_20d"] = np.sqrt(daily.rv_variance.rolling(20, min_periods=20).mean()*trading_days)
    annualized = float(np.sqrt(daily.rv_variance.mean()*trading_days))
    return daily, pd.DataFrame(excluded), annualized

def daily_historical_vol(frame, trading_days=252):
    if frame is None or frame.empty:
        raise ValueError("daily bars unavailable")
    d = frame.copy().sort_values("trade_date")
    if d.trade_date.duplicated().any():
        raise ValueError("duplicate daily date")
    close = pd.to_numeric(d.close, errors="coerce")
    if not np.isfinite(close).all() or (close <= 0).any():
        raise ValueError("invalid daily close")
    r = np.log(close / close.shift()).dropna()
    if len(r) < 2:
        raise ValueError("too few daily returns")
    return float(r.std(ddof=1)*np.sqrt(trading_days))

# 取数示例未执行。240是请求根数，不能保证恰好5个完整日。
# minute = qd.klines.get("600519.SH", period="5m", count=240,
#                        adjust="forward", to_dataframe=True)
# daily_bars = qd.klines.get("600519.SH", period="1d", count=60,
#                            adjust="forward", to_dataframe=True)
# 完成交易时刻表和样本日期核对后，调用 realized_daily(minute, expected_times)。
```
主流程保留了5m、count=240的取数和1d、count=60的日频比较示意，均没有在本次运行。若日期或时间标签不是例中的字符串格式，应按服务约定显式转换。所有价格须为正且有限，不要用0填充缺失后再取对数。

## 4. 被排除的区间也要说明

这份实现只计算同日收盘网格之间的变化，首根没有同日上一根，因此不会把前一天最后收盘到当日第一根收盘混入。48根通常只产生47条收益，开盘至第一根收盘的部分同样没有覆盖；需要完整日内段时，先核验第一根open，再单独补入该段对数收益平方。午休前后相邻收盘仍相连，描述口径时也应写明。

隔夜风险不能通过删除一条跨日收益就视为不存在。如果目标是从前收盘到当日收盘的全天风险，应独立取同口径前收盘和开盘，区分隔夜与日内两部分。除权造成的机械跳空、停牌恢复和市场事件也应分别调查。异常大数不一定全由隔夜导致，小数也不代表数据正确。

## 5. 怎样读输出并与日频比较

输出daily保留每个有效日的根数、收益数、方差与RV，excluded保留不完整网格日期，annualized来自有效日方差均值。20日滚动列需要20个有效观测；若中间剔除了交易日，时间跨度就会变长，所以不能宣称连续20个交易日。

若示意结果为0.1423，显示时可写14.23%，但这里没有对应真实运行，也没有当前证券的波动率结论。仅数天数据可能受单次事件显著影响，建议记录样本范围并比较更长窗口。60根日频与约五天分钟频率窗口不同，正式对照前应限定相同日期，统一隔夜和复权定义，而不是看到两个数不同就下结论。

前复权能减弱除权对收益的污染，仍需确认历史分钟调整规则与快照；所需历史深度、周期和调用次数由实际账号决定。示例不承诺任何免费分钟额度或估计精度。

## 6. 常见问题（FAQ）

**Q：1. 已实现、历史和隐含波动率怎么区分？**

**A：** 可以从数据来源理解：高频价格路径、日收盘收益序列、期权价格和定价模型。比较数值时先统一区间与单位，RV属于事后估计，并非隐含波动率。

**Q：2. RV很大应该先改什么？**

**A：** 不要先改年化系数让数字变小。先排查缺口、单位、重复标签、价格异常和复权，再检查隔夜定义与微观噪声，最后比较不同采样频率。

**Q：3. 能把每天的RV连成序列吗？**

**A：** 能。函数按交易日交付方差及平方根，并提供20个有效观测日的滚动年化。排除的日期应同时交付，避免掩盖数据覆盖问题。

**Q：4. 获取这些分钟线需要什么套餐？**

**A：** 应向实际账户权限和服务条款核实周期、标的、历史范围与请求量；本文没有调用接口验证费用，也不把本地计算可运行等同于数据免费。

## 7. 小结

分钟线增加了可观察的路径，也增加了数据与定义的检查工作。先说明每个收益覆盖哪一段，再校验日期、网格、隔夜和窗口，算出的RV才有清楚含义。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
