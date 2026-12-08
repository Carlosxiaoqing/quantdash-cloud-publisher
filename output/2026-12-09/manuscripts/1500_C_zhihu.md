# 跑赢基准是否稳定，为什么不能只看一个信息比率？

**一句话回答：** IR用主动收益均值与主动收益波动比较相对表现，但前提是股票和基准的每个收益覆盖相同时间区间；年化、停牌处理和基准定义若不一致，一个看似精确的数字也不能证明投资能力或未来表现。

## 1. 涨了20%，仍可能没有达到相对目标

股票涨20%，同一段基准涨25%，按这段累计结果看仍落后于基准。信息比率希望进一步描述：平均主动收益相对于偏离基准的波动有多大。它比只看绝对涨幅多了一层参照，但没有直接把“能力”和“运气”分离出来。

主动收益是同期股票或组合收益减同期基准收益；跟踪误差衡量主动收益的波动。IR把两者联系起来，读数会受到基准、样本期、成本和数据处理影响。历史高值不能自动兑换成未来优势。

以下沿用600519.SH与沪深300 000300.SH各500根日线，使用252与样本标准差，不提供任何当前行情成绩。

## 2. 先确定价格序列代表什么

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
security = qd.klines.get("600519.SH", period="1d", count=500,
                         adjust="forward", to_dataframe=True)
reference = qd.klines.get("000300.SH", period="1d", count=500,
                          adjust="none", to_dataframe=True)
```

股票使用前复权价格，指数在本例取未作股票式复权的价格序列。它们不等同于已经覆盖全部现金分红和费用的总收益。实际评价基金或组合时，应看净值是否扣费、基准是否含分红、币种和投资范围是否一致。

可以研究000905.SH等其他基准，但不应为了让IR更好看而临时挑一个容易跑赢的参照。基准应先与策略目标和可投资范围匹配，再计算结果。

## 3. 终点日期相同，收益起点未必相同

一只股票缺少某几天记录时，直接在它自己的日期索引上算pct_change，复牌日得到的可能是多日变化。基准当天那一格却是单日变化，两者即使日期标签相同也不能直接相减。事后dropna无法修复已经算错的区间。

```python
def prices_by_date(table, symbol):
    if table is None or table.empty or not {"trade_date", "close"}.issubset(table.columns):
        raise ValueError("缺少价格字段：" + symbol)
    if "symbol" in table and not table.symbol.astype(str).eq(symbol).all():
        raise ValueError("返回证券与预期不符")
    dates = pd.to_datetime(table.trade_date, format="%Y-%m-%d", errors="raise")
    if dates.duplicated().any():
        raise ValueError("同一证券日期重复")
    values = pd.to_numeric(table.close, errors="coerce")
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("价格不是有效正数")
    return pd.Series(values.to_numpy(), index=pd.DatetimeIndex(dates), name=symbol).sort_index()


stock_close = prices_by_date(security, "600519.SH")
bench_close = prices_by_date(reference, "000300.SH")
in_range = stock_close.loc[(stock_close.index >= bench_close.index.min())
                            & (stock_close.index <= bench_close.index.max())]
if len(in_range.index.difference(bench_close.index)):
    raise ValueError("基准观察日期与股票日期冲突，先核对日历")
aligned_prices = pd.DataFrame({"benchmark": bench_close}).join(stock_close.rename("stock"))
aligned_returns = aligned_prices.pct_change(fill_method=None)
paired = aligned_returns.dropna(subset=["stock", "benchmark"])
active_returns = paired.stock - paired.benchmark
print("参考价格行数", len(aligned_prices), "有效同区间收益", len(paired))
print("股票缺失价格数", int(aligned_prices.stock.isna().sum()))
```

这套处理先对齐价格，再计算同一参考区间收益，不填补停牌价格。股票缺失日和缺失后的跨缺口变化不会被误用成单日收益。它仍需要可信交易日历帮助确认基准没有漏掉交易日，不能仅因参考序列连续有行号，就断言每格都是完整的一天交易。

记录缺失数量也很重要。如果最终样本只剩少数日期，应先解释样本选择，而不是只留下一个IR。无效值不能因为影响结果不好看就被随意删除。

## 4. 分子与分母必须同频年化

```python
def ir_report(active, annual_periods=252):
    series = pd.Series(active, dtype=float)
    if len(series) < 2 or not np.isfinite(series).all() or annual_periods <= 0:
        raise ValueError("有效主动收益不足")
    annual_mean = float(series.mean() * annual_periods)
    annual_te = float(series.std(ddof=1) * np.sqrt(annual_periods))
    ir = annual_mean / annual_te if annual_te > 0 else np.nan
    return {"annual_arithmetic_active": annual_mean,
            "annual_tracking_error": annual_te,
            "information_ratio": ir, "sample_size": len(series)}


metrics = ir_report(active_returns, 252)
print("算术年化主动收益%", round(metrics["annual_arithmetic_active"] * 100, 2))
print("跟踪误差年化%", round(metrics["annual_tracking_error"] * 100, 2))
print("IR", round(metrics["information_ratio"], 3))
print("有效样本", metrics["sample_size"])
```

这里使用日主动收益均值乘252和样本标准差乘√252，不把分子叫作复合年化超额收益。若输入是周或月，年期数需要相应调整；若序列具有明显自相关，简单平方根年化也可能不足以准确表达风险。

TE=0时返回NaN，不应把它包装成无限好的IR。相同基准的复制组合可能同时均值和波动接近零，比率本身没有可稳定解释的意义。

| 计算对象 | 本文定义 | 避免混入的其他口径 |
| --- | --- | --- |
| 主动收益 | 同期股票收益减基准收益 | 不同起点的多日/单日差 |
| 年化主动均值 | mean×252 | 区间累计收益或CAGR |
| 跟踪误差 | std(ddof=1)×√252 | 自身收益波动或不同频率std |
| IR | 主动均值年化/TE年化 | 不经验证的能力评分 |

## 5. 历史读数可以说明什么

一份标注2026-10-05的历史演示给出499个配对收益观察，算术年化主动收益约−15.65%、TE约23.66%、IR约−0.662。这些数字并非本文新计算，记录里的SDK号0.1.4也不是当前安装要求。展示值有舍入，不能再据显示的两个百分数要求第三项逐位重现。

| 经验范围 | 更谨慎的读法 |
| --- | --- |
| IR>0.5 | 某些框架会视作较高的样本相对均值/波动，但仍需看样本与误差 |
| 0至0.5 | 在TE为正时，主动算术均值非负，比率不高 |
| IR<0 | 此定义下的主动算术均值为负，不构成未来方向判断 |

负主动算术均值与区间复合累计收益不是同一个数学量，不能永远互相替代。更不能由一次负IR直接推出该股票以后不该持有，或由一次高IR认定不是运气。

## 6. IR和夏普，分母为什么不同

夏普比率通常比较收益相对无风险收益的均值，并除以自身收益波动；IR用的是相对某个市场或策略基准的主动收益。无风险收益也要与日、周等输入频率一致，不能拿全年利率直接减每天收益。

对被动跟踪目标，小TE可能符合“贴近基准”的要求；对主动目标，需要同时看超额与跟踪风险预算。任何一种目标，都不能用低TE推导绝对风险低，也不能只靠提高一个比值代替样本外验证。

## 7. 常见问题 FAQ

**Q：1. 信息比率是不是夏普换一个名字？**

**A：** 不是。参照对象和波动定义都不同：IR看相对指定基准，夏普通常看相对无风险收益。先明确评价任务，再统一频率和计算口径。

**Q：2. 是不是跟踪误差越低就越优秀？**

**A：** 低偏离适合某些跟踪目标，但不保证高收益或低绝对风险；主动策略还要评价主动均值与约束。分母退化时，IR甚至可能无法解释。

**Q：3. 批量给股票排名是否与单股计算权限相同？**

**A：** 本地公式相同，取数规模与访问条件未必相同。需按当前账户核对指数、批量、整池和频率，本文不保证免费范围或套餐。

## 8. 小结

IR先是一个有严格输入口径的统计量，之后才可能成为评价工具。让价格与收益区间一致、清楚说明年化和基准，再保留样本限制，才能避免被一个漂亮的数字误导。

## 9. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
