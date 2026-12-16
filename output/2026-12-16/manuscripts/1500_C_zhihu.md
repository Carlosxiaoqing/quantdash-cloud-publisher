# 从1分钟换到5分钟，为什么同一个时间点的K线不能直接对上？

**一句话回答：** 时间标签可能代表开始或结束，午休和未完成窗口也会改变分组；迁移分钟数据时要先确定窗口语义，再比较价格，不能只把`1`换成`1m`、把`5`换成`5m`。

## 1. 同一个09:35可能不是同一个区间

有的接口用09:35标记09:30到09:35结束的区间，有的用它标记09:35开始的区间。如果把两列时间直接连接，表格看上去对齐了，实际比较的价格却可能相差五分钟。

时区也会造成同样的问题。毫秒时间戳代表绝对时点，显示为哪一天、哪一分钟取决于转换；服务器处于UTC并不意味着证券交易按UTC钟表执行。比较A股普通交易时段前，应明确转成`Asia/Shanghai`，同时保存原始时间戳。

## 2. 先核对旧接口真正用了哪些参数

本次读取的AKShare`stock_zh_a_hist_min_em`源码把1分钟与其他分钟分成不同路径。1分钟请求近期分时，参数中是`ndays="5"`，起止日期随后只切返回表；这个分支没有使用复权映射。其他周期才把`adjust`映射到K线请求。

这说明签名相同不代表参数对所有分支都产生同样作用。开始日期设到很多年前，不能从近期分时中创造历史；填入前复权字符串，也不一定改变1分钟分支的数据。具体历史深度和服务现状仍需实际核实，源码不能保证所有请求一定成功。

QuantDash原生SDK有`klines.get(period="1m"/"5m")`及毫秒起止时间，也有当天更新的`intraday`。当日分时不是任意历史分钟入口；窄范围日线兼容层更不包含分钟能力。迁移比较应把这几条路径分清楚。

## 3. 用一份窗口合同约束对照

| 需要约定的内容 | 为什么影响结果 |
| --- | --- |
| 证券和交易日 | 不同日期不能仅靠相同时分连接 |
| 价格调整方式 | 相同OHLC含义要在同一口径下比较 |
| 左端或右端标签 | 决定09:35属于哪个五分钟 |
| 是否包含竞价 | 影响首尾分钟、量和价格 |
| 午休与缺失分钟 | 不能补成真实连续交易 |
| 数据是否完成 | 盘中最后一根可能仍变化 |
| 单位与数量上限 | 量额不能照搬，截断也不等于全覆盖 |

只有这些前提明确，比较差值才有意义。没有证据的地方可以先标未验证，而不是挑选看起来相同的几根作为整个迁移的结果。

## 4. 一个本地例子：右端标签如何分组

下面构造十个一分钟区间，右端标签从09:31到09:40。前三列只用于理解时间归属，所有数值都是合成。合成的两个五分钟窗口分别结束于09:35和09:40，不是供应商的真实分钟对照。

```python
import pandas as pd

idx = pd.date_range("2026-12-15 09:31", periods=10, freq="1min", tz="Asia/Shanghai")
sample = pd.DataFrame({"open": [10.0]*10, "high": [10.2]*10,
                       "low": [9.8]*10, "close": [10.1]*10,
                       "volume": list(range(1,11))}, index=idx)
group = sample.resample("5min", closed="right", label="right", origin="start_day")
if not group.size().eq(5).all():
    raise ValueError("样例窗口缺分钟")
result = group.agg({"open":"first", "high":"max", "low":"min",
                    "close":"last", "volume":"sum"})
assert result.index.strftime("%H:%M").tolist() == ["09:35", "09:40"]
print(result)
```

如果输入是左端标签09:30到09:39，可以在已确认合同的前提下将每根标签加一分钟，再采用上述右端规则。不要看到结果差一分钟就盲目平移；也可能是竞价、区间包含规则或时区的问题。

午休必须分段处理。整天重采样可能生成空的午休窗口，填充它们会制造没有发生的价格或量。即便把空组删除，也还要检查每个实际输出组是否拥有五个有效且不重复的一分钟区间。

## 5. 真实数据的资格检查比“最后价一样”更重要

以下函数不请求网络，只检查一个已切分连续交易段的时间网格。它显式接受已经确认的标签方向，并只保留观察时点之前结束的分钟。观察时点需要有时区，不能从机器默认值推断。

```python
import pandas as pd


def completed_minute_index(timestamps_ms, observed_at, label_side):
    if label_side not in ("left", "right"):
        raise ValueError("必须先核实标签方向")
    raw = pd.Series(timestamps_ms)
    numeric = pd.to_numeric(raw, errors="raise")
    if numeric.isna().any() or ((numeric % 1) != 0).any():
        raise ValueError("需要整数毫秒")
    times = pd.DatetimeIndex(pd.to_datetime(numeric, unit="ms", utc=True)).tz_convert("Asia/Shanghai")
    if label_side == "left":
        times = times + pd.Timedelta(minutes=1)
    if times.hasnans or times.has_duplicates:
        raise ValueError("分钟缺失或重复")
    if not ((times.second == 0) & (times.microsecond == 0)).all():
        raise ValueError("时间未落在整分钟")
    observed = pd.Timestamp(observed_at)
    if observed.tzinfo is None:
        raise ValueError("观察时间必须有时区")
    observed = observed.tz_convert("Asia/Shanghai")
    return times[times <= observed].sort_values()


stamp = idx.as_unit("ms").asi8
completed = completed_minute_index(stamp,
    pd.Timestamp("2026-12-15 09:40", tz="Asia/Shanghai"), "right")
print("合成已完成分钟", len(completed))
```

这还不等于完整交易日验收。实际应按上午、下午分别建立期望网格，记录缺失、额外标签和停牌状态，再比较OHLC及量额。当前返回不足，不能根据最后一根存在就认定中间没有洞。

## 6. 历史范围和账户限制要怎样写

向原生入口传`count`只是请求数量，不是承诺返回根数。也不应在没有具体服务依据时写固定分页参数、最大历史天数或套餐额度。需要分段时，保留参数与重叠区间，按真实主键去重并报告缺口；触及返回上限时明确无法证明覆盖完整。

验证可以从同一交易日的上午首段、午后首段和收盘尾段开始，分别检查标签、区间包含方式与未完成数据处理。样本通过以后再扩大日期和标的范围，仍不能把几段相同的结果外推成全部分钟覆盖一致。

## 7. FAQ

**Q：1. 为什么1分钟和5分钟不能只比较同名时间？**

**A：** 同一标签可能代表不同窗口。先确认左右端与时区，再按区间比较；否则一边的结束时点可能被连接到另一边的开始时点。

**Q：2. 午休补齐为零量分钟会更方便吗？**

**A：** 方便不等于符合策略合同。补出的价格和量会改变均值、窗口数量及聚合边界。若策略明确需要日历网格，要把人工填充与真实观测分开标记。

**Q：3. 接口接受很早的start_date，就一定有相应历史吗？**

**A：** 接受参数不代表覆盖。旧实现可能先获取有限近期数据再切片，目标服务也可能受历史深度、权限与数量限制影响；应核实际返回与缺口。

## 8. 小结

分钟数据首先描述时间区间，其次才是这一段的价格和量。迁移时把来源版本、标签、时区、交易时段、复权和完成状态一同验证，才不会让“同一列时间”制造虚假的对齐。本文仅提供静态核查与合成程序，没有新的历史覆盖或真实行情一致性结论。

## 9. 参考

- [QuantDash原生SDK](https://pypi.org/project/quantdash/0.1.0/)
- [所核AKShare分钟分支](https://github.com/akfamily/akshare/blob/59d6666ce4c271f904b84667b2c8905f239b6e56/akshare/stock/quote/stock_hist_em.py)
