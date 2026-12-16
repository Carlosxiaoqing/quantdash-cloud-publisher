# 从stock_zh_a_hist_min_em迁移分钟K线：1m与5m先统一时区和标签

**一句话回答：** 分钟迁移先确认原接口各周期的真实查询路径，再把毫秒时间戳、上海时区、左右端标签和完整分钟窗口统一；当日分时、历史分钟及日线兼容层是不同能力，不能只替换周期字符串便称完成。

## 1. 原接口的1分钟和5分钟并非完全相同

本次核对的AKShare源码中，`stock_zh_a_hist_min_em`的`period="1"`走分时入口，并请求`ndays="5"`；开始和结束日期随后用于本地切片。把`start_date`写得很早，并不能扩大上游已经返回的历史范围。这个分支也没有把`adjust`送入复权参数。

其他周期分支使用分钟K线入口，`adjust`通过映射变为上游参数。源码表达的是这份版本的请求逻辑，不是对所有时期、证券及实时可用性的保证；没有做真实取数时，更不能给出固定历史深度或完整性结论。

| 迁移前需要记录 | 迁移后如何确认 |
| --- | --- |
| 原周期`1`或`5`及具体源码版本 | 原生SDK周期为`1m`或`5m` |
| 原参数是否实际影响上游请求 | 核实目标入口参数，不按名称猜行为 |
| 当日分时还是历史区间 | 当日用intraday，历史另核get范围 |
| 价格复权、量额单位 | 同口径比较，未知单位不补默认值 |
| 分钟标签和完整状态 | 先定义左右端，剔除未完成K线 |

## 2. 原生SDK调用与时间范围

QuantDash 0.1.0原生`klines.get`声明支持`1m/5m`，`start_time/end_time`是毫秒时间戳。`intraday`用于当天持续更新的分钟数据，不能因为方法返回分钟线就称它覆盖任意历史日期。固定版本日线兼容适配器则完全不支持分钟。

```python
import pandas as pd
from quantdash import QuantDash

start = pd.Timestamp("2026-12-15 09:30:00", tz="Asia/Shanghai")
end = pd.Timestamp("2026-12-15 15:00:00", tz="Asia/Shanghai")
with QuantDash(timeout=15.0, max_retries=1) as qd:
    minute = qd.klines.get(
        "000001.SZ", period="1m", start_time=int(start.timestamp()*1000),
        end_time=int(end.timestamp()*1000), count=300, adjust="none",
        to_dataframe=True,
    )
print("实际返回", len(minute))
```

日期和数量都是请求示例，未证明这个账户拥有该历史范围。`count=300`不表示保证返回300根，更不是账户单次上限。触及返回截断风险时，按服务合同分段、保留重叠窗口并核对去重；不能仅把起止时间写全就宣称历史完整，也不凭空编写分页参数。

## 3. 将分钟统一为明确的右端标签

下面的本地转换示例只处理一个交易日中的已完成分钟。`label_side`必须依据真实接口合同填写：左端标签加一分钟转成右端标签。随后用毫秒时间戳得到上海时间，拒绝重复和错误价格。

```python
import pandas as pd


def canonical_minutes(frame, label_side):
    need = {"timestamp", "open", "high", "low", "close", "volume"}
    if not need.issubset(frame.columns) or label_side not in ("left", "right"):
        raise ValueError("字段或标签合同不完整")
    f = frame.copy()
    stamp = pd.to_numeric(f["timestamp"], errors="raise")
    if stamp.isna().any() or ((stamp % 1) != 0).any():
        raise ValueError("需要整数毫秒时间戳")
    f["time"] = pd.to_datetime(stamp, unit="ms", utc=True).dt.tz_convert("Asia/Shanghai")
    if label_side == "left":
        f["time"] += pd.Timedelta(minutes=1)
    if f["time"].isna().any() or f["time"].duplicated().any():
        raise ValueError("时间缺失或重复")
    if not ((f["time"].dt.second == 0) & (f["time"].dt.microsecond == 0)).all():
        raise ValueError("时间未落在整分钟")
    for c in ("open", "high", "low", "close", "volume"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("价格或量无效")
    if f[["open", "high", "low", "close"]].le(0).any().any() or f["volume"].lt(0).any():
        raise ValueError("数值范围错误")
    if not (f["low"].le(f[["open", "close"]].min(axis=1))
            & f["high"].ge(f[["open", "close"]].max(axis=1))).all():
        raise ValueError("OHLC关系错误")
    return f.sort_values("time").set_index("time")
```

右端标签09:35在此表示09:30至09:35结束的5分钟区间。若不先说明这一点，同名时间可能对应不同的5分钟窗口。未完成分钟的结束时点晚于实际可用观察时间时，应排除或等待；下文合成样本都是事先声明已完成的数据，不用当前机器时间冒充服务状态。

## 4. 按上午、下午分别合成5分钟

不能把午休补成连续分钟，也不能直接跨午休聚合。下面仅保留普通连续交易区间，逐段重采样；每个参与输出的5分钟组必须有五个不同、已验证的分钟，缺一根就拒绝该次合成。

```python
import pandas as pd


def to_five_minutes(right_labeled):
    f = right_labeled
    if len({x.date() for x in f.index}) != 1:
        raise ValueError("先按交易日拆分")
    pieces = []
    for start, end in [("09:31", "11:30"), ("13:01", "15:00")]:
        section = f.between_time(start, end)
        if section.empty:
            continue
        groups = section.resample("5min", origin="start_day", closed="right", label="right")
        sizes = groups.size()
        nonempty = sizes[sizes > 0]
        if not nonempty.eq(5).all():
            raise ValueError("发现不完整5分钟窗口")
        bars = groups.agg(open=("open", "first"), high=("high", "max"),
                          low=("low", "min"), close=("close", "last"), volume=("volume", "sum"))
        pieces.append(bars.loc[nonempty.index])
    if not pieces:
        raise ValueError("没有可比较的连续交易分钟")
    return pd.concat(pieces).sort_index()
```

前面的转换已检查整分钟、重复和OHLC关系，真实数据还应核对交易日历和证券交易状态，不能仅凭每组有五行就认定整个交易日都正确。完整普通交易日若适用右端合同，上午与下午各120分钟，理论上形成48个5分钟组；这只是期望网格，不能写成接口必定返回48根。

## 5. 用首段、午后和尾段合成样例核对

下例构造三个完整5分钟块，分别覆盖上午首段、午后首段和收盘前最后一段。它不代表完整交易日或真实行情，只用来检查不会跨午休以及首尾标签是否正确。

```python
import pandas as pd

blocks = [pd.date_range("2026-12-15 09:31", periods=5, freq="1min", tz="Asia/Shanghai"),
          pd.date_range("2026-12-15 13:01", periods=5, freq="1min", tz="Asia/Shanghai"),
          pd.date_range("2026-12-15 14:56", periods=5, freq="1min", tz="Asia/Shanghai")]
time_index = blocks[0].append(blocks[1:])
sample = pd.DataFrame({"timestamp": time_index.as_unit("ms").asi8,
    "open": [10.0]*15, "high": [10.2]*15, "low": [9.9]*15,
    "close": [10.1]*15, "volume": list(range(1,16))})
converted = canonical_minutes(sample, "right")
five = to_five_minutes(converted)
assert len(five) == 3
assert five.index.strftime("%H:%M").tolist() == ["09:35", "13:05", "15:00"]
print(five)
```

将SDK真实5分钟与本地合成结果比较时，先确认同样复权、同样量单位和窗口，再按标签连接并输出OHLC差异。没有这些前提，不能把数值不一致都归为服务错误。日线对照通过的旧报告也不能用作分钟已验证证据。

## 6. FAQ

**Q：1. start_date写得很早，为什么1分钟仍只有近期数据？**

**A：** 所核源码1分钟分支先请求有限的近期分时，再按日期切片。客户端筛选只能减少已有数据，不能扩大上游范围；真实深度还需按版本和服务返回核实。

**Q：2. 原参数adjust可以填qfq，是否表示1分钟一定已复权？**

**A：** 不能仅看签名。该版本1分钟分支未把adjust送入请求，其他分钟分支才走复权映射。迁移时需要核对实际执行路径，而非直接将字符串替换成forward。

**Q：3. 两个5分钟收盘一样，就可以宣布迁移完成吗？**

**A：** 还要比较时间标签、首尾区间、午休、缺分钟、OHLC和量额合同。单个收盘相同既不能证明完整性，也不能推广到全部历史和账号权限。

## 7. 小结

分钟迁移的关键是把窗口语义带过去：实际历史范围、毫秒时间、时区、标签、复权和完成状态缺一不可。合成首午尾样本只验证聚合逻辑；真实分钟覆盖、请求上限及数值一致性仍应在自己的获权范围内单独验收。

## 8. 参考

- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [所核版本AKShare分钟实现](https://github.com/akfamily/akshare/blob/59d6666ce4c271f904b84667b2c8905f239b6e56/akshare/stock/quote/stock_hist_em.py)
