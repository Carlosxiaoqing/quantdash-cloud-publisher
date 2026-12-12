# Python日线合成周线：OHLCV聚合、完整周过滤与日周均线共振

**一句话回答：**使用同一复权口径的日线，按W-FRI将开盘取首个、最高取最大、最低取最小、收盘取最后、量额求和；仅在确认周已收官后参与20周均线，再与已收盘日线判断同向条件。

## 1. 不只是换一个resample参数

日线可以合成周线和月线，优势是聚合过程透明；但是否与某款行情软件一致，还取决于价格调整、交易日历、锚点、缺失记录和未完成周期的处理。不能简单保证用W-FRI就完全对齐。

先用统一前复权日线避免一周内部混入机械除权跳空，再聚合；若先把不同口径日线混在一起，重采样不会修复它们。count=500是请求条数，不固定对应107周，跨越的周数会受节假日、停牌和起止位置影响。接口日线可能包含symbol、name、timestamp、trade_date、trade_time及OHLC、volume、amount；实际字段需按版本确认。

## 2. OHLCV规则及交易周标签

| 字段 | 聚合 | 解释 |
| --- | --- | --- |
| open | first | 周内第一笔有效日线的开盘，不保证是周一 |
| high | max | 该周日线最高价的最大值 |
| low | min | 该周日线最低价的最小值 |
| close | last | 周内最后有效交易日收盘，不保证是周五 |
| volume | sum | 同一单位下日成交量相加 |
| amount | sum | 同一币种口径下日成交额相加 |

W-FRI给一个周五标签，不说明周五一定开市。遇假期时最后交易日可能更早，整周无数据则不应凭空生成价格。跨市场还需要当地时区和交易日历。月线可在适配pandas版本时用ME锚点，季线同样须明确周期边界；不能把所有价格列一律取平均。

## 3. 完整实现：合成已收官周与共振

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
AGG = {"open": "first", "high": "max", "low": "min",
       "close": "last", "volume": "sum", "amount": "sum"}

def resample_weekly(frame, finished_week_ends):
    # finished_week_ends由交易日历/时点证据给出，必须是已经收官周的周五标签。
    if frame is None or frame.empty:
        raise ValueError("daily data unavailable")
    d = frame.copy()
    d["dt"] = pd.to_datetime(d["trade_date"], errors="raise").dt.normalize()
    if d.dt.duplicated().any():
        raise ValueError("duplicate trade date")
    for name in AGG:
        d[name] = pd.to_numeric(d[name], errors="coerce")
    values = d[list(AGG)]
    if not np.isfinite(values.to_numpy()).all():
        raise ValueError("invalid OHLCV")
    if (d[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("invalid price")
    if (d[["volume", "amount"]] < 0).any().any():
        raise ValueError("negative activity")
    d = d.set_index("dt").sort_index()
    weekly = d.resample("W-FRI", closed="right", label="right").agg(AGG)
    weekly = weekly.dropna(subset=["close"])
    ends = pd.DatetimeIndex(pd.to_datetime(finished_week_ends)).normalize()
    if (ends.dayofweek != 4).any():
        raise ValueError("finished_week_ends must use Friday labels")
    weekly = weekly.loc[weekly.index.isin(ends)].copy()
    return d, weekly

def multi_tf_resonance(frame, finished_week_ends, win=20):
    if win < 2:
        raise ValueError("invalid moving average window")
    d, weekly = resample_weekly(frame, finished_week_ends)
    if len(d) < win or len(weekly) < win:
        raise ValueError("insufficient completed daily/weekly history")
    daily_ma = d.close.rolling(win).mean()
    weekly_ma = weekly.close.rolling(win).mean()
    daily_up = bool(d.close.iloc[-1] > daily_ma.iloc[-1])
    weekly_up = bool(weekly.close.iloc[-1] > weekly_ma.iloc[-1])
    return {"daily_date": str(d.index[-1].date()),
            "completed_week_label": str(weekly.index[-1].date()),
            "daily_above_ma": daily_up, "weekly_above_ma": weekly_up,
            "resonance_long": daily_up and weekly_up}

# 未执行取数与信号计算：
# bars = qd.klines.get("600519.SH", period="1d", count=500,
#                      adjust="forward", to_dataframe=True)
# 已核验日线均已收盘、每周实际交易日覆盖完整，再提供 finished_week_ends。
# result = multi_tf_resonance(bars, finished_week_ends)
# 同样的聚合字典可用于月线：daily.resample("ME").agg(AGG)
# ME别名需适配所用pandas版本，月度收官也要另行确认。
```
finished_week_ends需要外部日历与观察时点确认，不能单纯用“标签<=今天”推断。周五盘中仍未收官，若周五是假期、周四已是末个交易日，则可能提前完成；函数本身不查询交易日历，也不验证各周缺失哪一天，调用前需核对。输入日线也应全为观察时点已经结束的交易日。

## 4. 信号时点决定有没有前视

日线收盘高于20日均线、最近已完成周收盘高于20周均线，就返回两个布尔值及其合取。20周均线至少需要20个有效完整周，约100日只是数量级，不是精确条数保证。若历史第一周从中途开始，也须从finished_week_ends中剔除，不把半周用于均线。

当前周未结束时，用已完成上一周的状态；做历史回测必须为每个观察日重新构造当时可见的周线，用as-of时序映射，不能把周末最终值回填到周一。周五标签也只是分组标签，不是数据对外可用的真实时间戳。

## 5. 怎样解释共振结果

例如daily_above_ma=False、weekly_above_ma=True时，合取结果为False，只说明日与周条件没有同时成立。这里没有运行代码，也没有当前证券的实际信号。周线看中期、日线看较短期只是分析框架，不能保证过滤掉多少假突破，更不能直接推导收益提升。

若要作为策略一环，还需明确入场、退出、止损、可成交与费用。数据不足应返回错误而不是把NaN比较得到的False写成真实空头判断。直接周线/月线接口是否支持可查SDK版本和实际账户；自行聚合是一条可控路径，并不意味着必须重新购买周期数据。历史长度、批量和费用仍应按账号确认。

## 6. 常见问题（FAQ）

**Q：1. 可以直接请求周线或月线吗？**

**A：** 是否支持相应period和历史范围要查当前SDK及权限。自行用日线聚合能明确规则，也方便检查月线和季线，不把某种路径描述成唯一选择。

**Q：2. 为什么与行情软件周线不同？**

**A：** 按顺序核对证券、复权、时区、交易日覆盖、周标签、未完成周期及标准差或均线定义。锚点与复权一致仍不能保证所有处理完全相同。

**Q：3. 日周共振能直接买卖吗？**

**A：** 它只是一组过滤条件，不包含成交、仓位、退出和风控。应使用当时已完成周数据做无前视检验，不能用完整周末数值回填周初。

**Q：4. 这些日线与合成周线需要付费吗？**

**A：** 本地聚合与远端取数权限不同，需核实账号的日线历史长度、数量及调用限额。本文未运行接口验证现行套餐。

## 7. 小结

合成周线先要聚合正确，更要知道这根周线何时完整。把交易日覆盖、周标签与观察时点锁定，再谈日周均线是否同向，分析结果才不会偷偷使用未来信息。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
