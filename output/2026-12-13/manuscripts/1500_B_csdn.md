# Python计算已实现波动率：按交易日累加分钟收益，分离隔夜与缺失

**一句话回答：**对每个完整交易日的分钟对数收益求平方和，先得到日度已实现方差，再对有效日取均值并按交易日数年化；先分日、校验时刻表，避免用总收益条数推算天数，把隔夜和缺失混在一起。

## 1. RV、历史波动率与信息频率

日收盘收益标准差只利用每日一个结束价格，盘中来回震荡可能在收盘时互相抵消。已实现方差把更细粒度的收益平方累加，反映给定采样下的价格路径；平方根才是已实现波动率。日收益接近0不等于没有日内风险，但也不能说分钟频率在任何情况下都更准确，买卖价跳动等微观结构噪声会影响高频估计。

日频历史波动率通常是样本日收益标准差乘√252；隐含波动率则是结合期权价格与模型反推的量。RV属于事后观测，不是未来波动保证。比较时必须讲清是否包含隔夜、使用何种窗口及年化系数。

## 2. 数据字段、采样与完整日

| 字段或参数 | 用途 | 本文检查 |
| --- | --- | --- |
| trade_date | 按交易日分组 | 按明确格式转为日期，不能用自然日凑数 |
| trade_time | 分钟标签 | 按供应商约定解析，再对照完整交易时刻表 |
| close | 对数收益输入 | 有限且正；重复时间拒绝 |
| period | 5m，也可15m/30m/60m | 频率变化需换时刻表和解释口径 |
| count | 示例240根 | 请求数量，未保证约5日全部完整 |

常规四小时交易下5分钟约48根，15分钟约16根，这只是理解数量级的示意。接口对开盘、集合竞价、午间、收盘及端点标签的约定必须实际确认。不能因为有48行就认定没有缺一根、多一根或重复标签。下面要求传入经核对的expected_times，而非擅自构造一个交易日历。

## 3. 完整实现：日RV、20日序列与日频对照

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
函数按每一日内部close-to-close计算，48根收盘标签通常形成47个收益，排除了前一日最后价格到当日第一根的跨夜跨开盘段。因此它是指定收盘网格内的日内RV，不覆盖开盘至第一根收盘的首段；若要覆盖首段，可在确认第一根open口径后另加log(first_close/first_open)平方。午间相邻两个收盘价之间的变化仍在序列中，需在报告里声明。

## 4. 年化不能靠len(r)/48猜天数

记一天的平方和为Vd，本文样本年化为sqrt(mean(Vd)×T)，T默认252，实际应按研究市场约定；日度RV则是sqrt(Vd)，20日序列使用20个有效观测日的方差均值后开根。若中间有不完整日被排除，20个有效日可能跨越更多交易日，应单独报告排除表，不能称为连续20个交易日窗口。

跨日直接shift会把隔夜跳空并入第一条收益，总条数除以48也无法辨别首尾残日。若研究目标是全天风险，应以同口径的前收盘到开盘收益单独记录隔夜方差，再明确组合方式；不能把隔夜排除说成全天风险变小。数据缺口、停牌和异常成交也可能使RV偏大或偏小，不应只归因于采样频率。

## 5. 对比与解释，不制造当次结果

例如annualized_vol=0.1423，只能解释为14.23%的年化量级，不是贵州茅台当前波动率或本次代码结果。这里没有运行240根分钟线查询，也没有核验该数值。几天样本的年化量不稳定，应报告样本日期、有效日和被排除日，并研究更长滚动区间。

日频例子保留60根日线，默认可用于演示标准差公式，但与约五天分钟窗口并非同窗口可比。正式比较应先对齐日期与隔夜定义，使用相同可用范围，再讨论差异。前复权减少除权机械缺口，仍要保留快照，核对服务是否对所选分钟历史提供一致调整。分钟频率、历史深度与费用以账号权限为准。

## 6. 常见问题（FAQ）

**Q：1. RV、历史波动率和隐含波动率分别是什么？**

**A：** RV来自细粒度收益平方和，历史波动率常指日收益标准差，隐含波动率来自期权定价模型。它们的时间尺度、隔夜覆盖与统计定义可能不同，不能只比较一个百分数。

**Q：2. 为什么算出的RV异常大？**

**A：** 先查价格单位、异常值、复权、重复或缺失标签，再核对是否混入隔夜跳变以及高频噪声。5m或15m可作敏感性比较，但降低频率不保证自动正确。

**Q：3. 能生成滚动日度序列吗？**

**A：** 可以，每日先输出方差和平方根，再对日方差做20个有效日滚动均值与年化。要同时保存剔除日期，否则不能声称是无间断20日估计。

**Q：4. 分钟数据是否要付费？**

**A：** 取决于当前账号开放的周期、历史长度和请求量。本文未验证现行套餐，只有本地公式与静态语法检查，不保证免费权限。

## 7. 小结

RV的关键是定义清楚采样区间，而不只是写出平方和。按日核验网格、说明首段与隔夜是否覆盖、使用实际有效日数，才能把分钟RV与日频指标放到可比较的框架里。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
