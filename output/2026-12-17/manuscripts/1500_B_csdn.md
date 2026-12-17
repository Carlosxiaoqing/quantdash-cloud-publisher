# 只替换日线数据层：把财务因子、行业和行情按生效时间分开连接

**一句话回答：** 只替换普通日线的取数入口，保留原财务与行业渠道，并按标的、交易日和当时可得时间连接；不能因为行情函数换了，就把其他数据依赖一并删掉。

## 1. 先拆出三个独立的数据合同

一个选股程序可能同时需要收盘价、财务因子和行业归属。它们在代码中被写在同一个函数里，不代表来自同一个接口，也不代表可以用一份行情表替代。迁移前先列出每个筛选条件依赖的字段、来源及可得时间，才能确定真正需要改动的部分。

本文把普通日OHLC改由QuantDash原生`klines`入口取得，财务与行业继续使用已有渠道导出的表。示例不调用财务服务，也不宣称QuantDash提供与Tushare财务、行业相同的API；更没有绕过原渠道的认证、积分或使用条件。

| 数据分支 | 需要保留的信息 | 替换日线后是否应改变 |
| --- | --- | --- |
| 日线OHLC | 标的、交易日、周期、复权、来源 | 允许改取数层，仍需验收 |
| 财务因子 | 报告期、公告可得时间、因子值 | 不因行情迁移自动更改 |
| 行业归属 | 生效时间、来源、缺失状态 | 保留既有历史归属逻辑 |
| 筛选计算 | 字段依赖、空值与截止时刻 | 只改输入适配，不猜测新值 |

## 2. 日期相同不等于当时已经知道

财报的报告期通常早于公布时间。若按报告期直接连接到日线，可能把尚未公布的值提前放入历史筛选；行业归属也可能变化，今天的行业名称不能不加说明地回填过去。

因此，连接条件至少要包含“截至观察时刻已经可得”。这里使用合成表中的`available_at`和`effective_at`展示原则。真实任务应核对原渠道字段语义及时间精度；如果只有日期而没有时刻，需要制定保守的可得规则，不能默认当天开盘前已经知道。

## 3. 一个完整的离线连接例子

下面只有两只股票、一个历史观察日和手写输入。财务表中特意放入一条观察时刻之后才可得的记录；行业表也没有替第二只股票编造行业。合成数据仅用于检查连接逻辑。

```python
import pandas as pd

cutoff = pd.Timestamp("2026-12-01T15:05:00+08:00")
quotes = pd.DataFrame([
    {"symbol": "600519.SH", "trade_date": "2026-12-01", "close": 100.0,
     "price_source": "candidate-daily", "adjust": "none"},
    {"symbol": "000001.SZ", "trade_date": "2026-12-01", "close": 10.0,
     "price_source": "candidate-daily", "adjust": "none"},
])
factors = pd.DataFrame([
    {"symbol": "600519.SH", "available_at": "2026-11-01T09:00:00+08:00", "factor": 0.12},
    {"symbol": "600519.SH", "available_at": "2026-12-02T09:00:00+08:00", "factor": 0.30},
    {"symbol": "000001.SZ", "available_at": "2026-11-15T09:00:00+08:00", "factor": 0.08},
])
industries = pd.DataFrame([
    {"symbol": "600519.SH", "effective_at": "2026-01-01T00:00:00+08:00", "industry": "合成行业甲"},
])

def latest_known(frame, time_column, value_columns, at):
    rows = frame.copy()
    rows[time_column] = pd.to_datetime(rows[time_column], utc=True)
    eligible = rows[rows[time_column] <= at.tz_convert("UTC")].copy()
    if eligible.duplicated(["symbol", time_column]).any():
        raise ValueError("同股同生效时刻多条，不能静默选择")
    return (eligible.sort_values(time_column).drop_duplicates("symbol", keep="last")
            [["symbol", time_column] + value_columns])

def attach(daily):
    if daily.duplicated(["symbol", "trade_date"]).any():
        raise ValueError("行情主键重复")
    known_factors = latest_known(factors, "available_at", ["factor"], cutoff)
    known_industry = latest_known(industries, "effective_at", ["industry"], cutoff)
    joined = daily.merge(known_factors, on="symbol", how="left", validate="one_to_one")
    joined = joined.merge(known_industry, on="symbol", how="left", validate="one_to_one")
    joined["industry_state"] = joined["industry"].notna().map({True: "known", False: "missing"})
    return joined

out = attach(quotes)
assert out.loc[out["symbol"] == "600519.SH", "factor"].iloc[0] == 0.12
assert out.loc[out["symbol"] == "000001.SZ", "industry_state"].iloc[0] == "missing"
changed = quotes.copy()
changed["close"] *= 1.01
changed["price_source"] = "another-validated-daily"
other = attach(changed)
for field in ("factor", "industry", "available_at", "effective_at"):
    assert out[field].equals(other[field])
print(out.to_string(index=False))
```

最后一组检查只替换价格及价格来源，财务因子、行业和可得时刻不应变化。它不是证明新旧价格相同，而是证明迁移没有越过预定的数据边界。原渠道缺少行业时，程序保留缺失，不会根据股票名称或常识猜一项填回去。

## 4. 如何接入实际日线

已有授权的环境可以通过`qd.klines.get(symbol, period="1d", adjust="none", start_time=..., end_time=..., to_dataframe=True)`取普通日线，再生成经过日期和字段验收的`daily`表。请求窗口是Unix毫秒，观察日按上海时区解释；不能把快照的最新价冒充某个历史交易日的收盘价。

如果使用固定兼容层，必须遵守它只支持已结束不复权日线和有限OHLC字段的范围。换手率、市值、成交量单位以及财务字段都不能因为有了`close`就自动具备；不在合同内的字段应继续来自经过核实的原分支。

对多日历史回放，不能一次按最终截止时刻选一条财务记录后广播给所有日期。应为每个观察日分别采用当时已知版本，或构建严格的时点连接。本文只有一个观察时刻，范围特意限定在此。

## 5. FAQ：常见问题

**Q：1. 财务筛选函数和行情取数写在一起，迁移前必须重写策略吗？**

**A：** 先拆输入适配层，保持纯计算函数的字段合同。只要依赖和边界明确，可以局部替换日线；没有必要把所有数据渠道一起改动。

**Q：2. 行业为空，可以直接按今天的行业补吗？**

**A：** 不能默默回填。今天的归属不一定代表观察日归属。保留缺失及其来源，按任务规则排除或单独展示，避免引入未来信息。

**Q：3. 使用另一个行情入口，会免除原财务服务的权限要求吗？**

**A：** 不会。保留原渠道就仍需遵守其权限与使用规则，行情替换不构成全库兼容或财务数据授权。

## 6. 小结

真正可控的局部迁移，是价格来源可以改变，其他数据分支的意义和当时可得时间仍然可解释。先拆依赖，再按时点连接，最后验证“只改变了应该改变的字段”。

## 7. 参考

- [QuantDash SDK 0.1.0日线参数](https://pypi.org/project/quantdash/0.1.0/)
- [日线适配器有限字段范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
