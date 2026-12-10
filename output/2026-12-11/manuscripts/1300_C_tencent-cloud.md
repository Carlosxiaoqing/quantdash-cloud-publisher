# Python研究星期效应与月份效应：分组收益、样本数和数据挖掘边界

**一句话回答：**取复权日线计算收盘到收盘的日简单收益，再按收益结束日期的星期或月份分组，输出均值、样本数和离散程度。它得到的是描述性日收益统计，不是月度复合收益，更不能只凭均值正负宣布发现可交易的日历规律。

## 1. 分组容易，辨别规律困难

“周一容易跌”“一月效应”或“五穷六绝”都可以被改写为可检验的假设，但不能先筛遍股票、年份、星期与月份，再把最显眼的一格当成事先预测。分组越多、选择越多，随机波动也越容易看起来像规律。

本例用一只股票的1000根日线展示流程，重点是保存分组口径与覆盖信息。没有运行记录就不宣称某个星期当前偏强，也不把历史个股现象扩展为整个市场的固定结论。

## 2. 获取数据并定义收益归属日期

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY通过安全配置提供，不打印凭证。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=1000,
                    adjust="forward", to_dataframe=True)


def calendar_frame(frame):
    d = frame[["trade_date", "close"]].copy()
    d["dt"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("dt").reset_index(drop=True)
    if d["dt"].isna().any() or d["dt"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(d["close"]).all() or d["close"].le(0).any():
        raise ValueError("价格包含缺失或非正值")
    d["ret"] = d["close"].pct_change(fill_method=None)
    d["weekday"] = d["dt"].dt.dayofweek
    d["month"] = d["dt"].dt.month
    d["year"] = d["dt"].dt.year
    if d["weekday"].gt(4).any():
        raise ValueError("A股日线出现周末日期，请核对交易日期定义")
    return d

df = calendar_frame(raw)
```

收益归到结束日期：周一的收盘到收盘收益通常含周五收盘到周一收盘的隔夜及周末信息，不是只持有周一盘中的收益。节后第一个交易日可能跨更长间隔，停牌也会改变相邻记录收益的跨度，需要另核对日历和交易状态。

前复权减少公司行动的机械价格断点，但不能保证任何形式的日历统计都已经排除数据问题。最新日线若没收盘，不能与完整收盘观察混用；不同标的或时期也需要统一价格调整与观察区间。

## 3. 星期、月份都输出样本量

```python
def group_summary(frame, dimension, categories):
    valid = frame.dropna(subset=["ret"])
    out = valid.groupby(dimension)["ret"].agg(
        count="count", mean="mean", median="median", std="std")
    out = out.reindex(categories)
    out["count"] = out["count"].fillna(0).astype(int)
    for c in ["mean", "median", "std"]:
        out[c + "_pct"] = out[c] * 100
    return out[["count", "mean_pct", "median_pct", "std_pct"]]

weekday = group_summary(df, "weekday", range(5))
month = group_summary(df, "month", range(1, 13))
print("按星期的日收益(%):")
print(weekday.round(3).to_string())
print("按月份归组的日收益(%):")
print(month.round(3).to_string())
```

| 分组维度 | 取值 | 输出含义 |
| --- | --- | --- |
| weekday | 0周一至4周五 | 结束在这些星期的平均日收益 |
| month | 1至12 | 结束在该月份的所有日收益的均值 |
| count | 每组有效收益观察数 | 首行无收益、停牌和缺数会影响样本 |
| median/std | 中位数与样本标准差 | 辅助看异常值与分散程度，不是显著性证明 |

月份分组并不等于每个月买入持有的收益。月收益需要在明确完整月份覆盖和起始前收的前提下，对该月日收益按`∏(1+r)-1`复合；本表只是“所有十月日收益的平均”，不能把0.1%的均值当成该月总涨幅。

缺少观察的类别保留count0和均值NaN，不拿0收益填补。某个分组的平均正值也可能由极少数大涨日驱动，所以样本数、中位数和标准差一起看比只看均值更有帮助。

## 4. 用分年度表看方向是否稳定

```python
valid = df.dropna(subset=["ret"])
by_year_weekday = valid.pivot_table(index="year", columns="weekday",
                                    values="ret", aggfunc="mean") * 100
by_year_month = valid.pivot_table(index="year", columns="month",
                                  values="ret", aggfunc="mean") * 100
print(by_year_weekday.round(3).to_string())
print(by_year_month.round(3).to_string())
```

年度拆分是描述性稳定性检查，不是一次新的显著性验证。还要留意样本首尾年份可能不完整、各月份观察天数不同；若一边只含某年部分月份，一边是完整年度，不能直接说效应发生了结构变化。

历史演示曾对600519.SH约1000个观察描述：周二、周四均值偏正，周一、周三偏负，幅度约±0.1%；样本中十月偏负、十一月偏正。这里完整保留为历史例子，没有复算，不是当前分组表，也没有给出足以重现实验的完整日期与样本清单。

## 5. 描述性均值之后还缺什么

若要主张统计效应，需要先指定假设和评价办法，再考虑重尾、异方差与时序依赖。简单把每组均值做普通t检验可能不符合独立同分布条件；应根据数据结构选择稳健误差或重抽样方法，并把多重比较带来的误发现纳入控制。

统计上显著也不保证经济上可交易。平均差异与真实策略回报之间，还隔着持有区间、换仓规则、手续费、滑点、涨跌停和成交约束。历史例子中的约0.1%只是某段样本描述，不能据此普遍宣称所有效应扣费后必然亏损，也不能反过来忽略成本。

应将训练、验证和样本外时间顺序固定。可以用早期数据提出预先限定的星期或月份假设，再用没有参与选择的后续数据检验；看过样本外后反复改规则，会把样本外又变成训练集。更长样本、更多标的有帮助，但也可能引入不同制度和更多筛选机会，不是自动消除偏差的办法。

本文只实现描述统计，没有执行显著性检验、策略回测或行情请求，也没有输出p值、胜率或最新日历规律。

## 6. 常见问题（FAQ）

**Q：1. 日历效应究竟有没有？**

**A：** 是否存在、在哪些市场和时期出现，需要具体数据与检验支持。某个样本的正负均值不能直接回答普遍性，更不能仅凭一个个股短窗口推断长期稳定规律。

**Q：2. 怎样减少把噪声看成规律？**

**A：** 先确定假设，再记录全部尝试；检查多年份、多标的、数据口径和样本量，并使用合适检验、多重比较控制与真正未参与选择的样本外数据。不能只保留最好看的结果。

**Q：3. 可以据此直接做交易吗？**

**A：** 分组表本身不能。需要把信号可知时间、持有期和执行规则明确下来，检验成本与约束后的效果；弱小的平均差异可能被成本吞掉，但结论仍应来自具体模型。

**Q：4. 读取长历史要付费吗？**

**A：** 当前QuantDash账号能访问的历史长度、标的和批量范围，应以官方说明及实际权限为准。1000根是请求参数，不是固定免费权益或可用深度保证。

## 7. 小结

groupby可以很快得到星期和月份表，难的是让每一格的含义、样本和选择过程透明。把结束日期日收益与月复合收益分开，保存失败和空组，再讨论稳定性、统计证据和成本，才能避免让一张均值表承载过多结论。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
