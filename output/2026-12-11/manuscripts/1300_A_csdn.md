# Python按日期区间取A股K线：毫秒时间戳、count上限与分段校验

**一句话回答：**`klines.get`可以同时接收毫秒级`start_time`、`end_time`与限制返回根数的`count`。按日期取日线时，先将北京时间日期边界转为Unix毫秒，明确给出容量，再排序并用`trade_date`过滤；取回若干行并不等于证明整个区间没有漏数，还要核对交易日历、停牌与接口限制。

## 1. 日期区间解决什么问题

“最近120根”与“2026年上半年”不是同一个请求。前者围绕接口当前可用的最近记录，后者要有固定起止边界，适合复现历史回测或事件窗口。用不断加大的count猜测日期范围容易多取、少取，也不利于审计。

日期参数并不会自动取消条数上限。历史接口演示中，只给区间、不传count时曾只返回约100根，而且是靠近区间末尾的部分。这是必须防范的截断现象，不应当作当前所有版本都固定100根的承诺。显式传count、检查响应范围，比依赖默认值可靠。

## 2. 时间戳必须有单位，也必须有时区

```bash
python -m pip install quantdash pandas
# 在运行环境安全配置 QUANTDASH_API_KEY，不在代码中写入真实值。
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
TZ = "Asia/Shanghai"


def local_day(value):
    t = pd.Timestamp(value)
    t = t.tz_localize(TZ) if t.tzinfo is None else t.tz_convert(TZ)
    return t.normalize()


def to_ms(value):
    t = pd.Timestamp(value)
    t = t.tz_localize(TZ) if t.tzinfo is None else t.tz_convert(TZ)
    return int(t.timestamp() * 1000)

start = to_ms("2026-09-01")
end_after_last_day = to_ms(local_day("2026-09-30") + pd.Timedelta(days=1))
```

Unix时间戳表示绝对时刻，没有“中国时间戳”与“UTC时间戳”两种不同起点；差别在于你把哪个当地日期和时刻映射到这个绝对时刻。不要依赖无时区日期的隐含解释，更不要把秒值直接当毫秒传入。

如果结束日期是9月30日，把它转为当天00:00并不天然代表覆盖当天全部日内数据。这里请求到下一天00:00，再用日线的交易日期收紧到9月30日；这是一种取数留余量的做法，并不擅自宣布服务端边界一定是闭区间或半开区间。

| 参数 | 作用 | 本文约定 |
| --- | --- | --- |
| start_time | 请求开始时刻 | 有时区日期转Unix毫秒 |
| end_time | 请求结束时刻 | 日线查询留到末日次日零点，再按交易日过滤 |
| count | 单次返回根数上限 | 示例1000，实际服务限制另核对 |
| period | K线周期 | 本文核心为1d，分钟线另分小段 |
| adjust | 价格调整口径 | 显式forward，也存在none/backward等选择 |
| trade_date | 最终日线日期筛选依据 | 核对响应定义，排序、查重、不猜完整性 |

## 3. 单段请求与日期过滤

```python
def daily_slice(symbol, start_date, end_date, count=1000):
    first = local_day(start_date)
    last = local_day(end_date)
    if first > last or count < 1:
        raise ValueError("日期顺序或count不合法")
    raw = qd.klines.get(
        symbol, period="1d", start_time=to_ms(first),
        end_time=to_ms(last + pd.Timedelta(days=1)),
        count=count, adjust="forward", to_dataframe=True)
    if raw is None or raw.empty:
        return pd.DataFrame(), {"returned": 0, "possibly_truncated": False}
    if "trade_date" not in raw:
        raise ValueError("响应缺少trade_date")
    out = raw.copy()
    dates = pd.to_datetime(out["trade_date"], errors="raise")
    if dates.isna().any():
        raise ValueError("交易日期缺失")
    # 此处适用于日线日期标签，而不是将分钟线timestamp当作交易日期。
    if dates.dt.tz is not None:
        dates = dates.dt.tz_convert(TZ).dt.tz_localize(None)
    out["trade_date"] = dates.dt.normalize()
    if out["trade_date"].duplicated().any():
        raise ValueError("单段响应出现重复交易日期，需核对数据")
    out = out.loc[out["trade_date"].between(first.tz_localize(None),
                                           last.tz_localize(None))]
    out = out.sort_values("trade_date").reset_index(drop=True)
    return out, {"returned": len(raw), "possibly_truncated": len(raw) >= count}

september, check = daily_slice("600519.SH", "2026-09-01", "2026-09-30")
if september.empty:
    print("区间无返回，请核对权限、单位、日期与标的")
else:
    print(len(september), september["trade_date"].iloc[0],
          september["trade_date"].iloc[-1], check)
```

命中count上限是一项警报，需要继续缩小区间或核对服务限制；没有命中也不能自动证明无缺失，因为账号可读范围、上市时间、停牌、数据缺口都可能限制返回。不能只看“第一行和最后一行都对”就认定中间完整。

历史演示曾出现“20根，2026-09-02至2026-09-30”的记录。这个记录没有在本次写作中复算，而且第一天不是请求的9月1日，不能据此证明9月区间完整。需要结合标的实际交易状态、边界定义和交易日历核对，不把这个数字写成当前输出。

## 4. 最近根数和固定历史区间分别写清楚

```python
recent = qd.klines.get("600519.SH", period="1d", count=120,
                       adjust="forward", to_dataframe=True)
h1, h1_check = daily_slice("600519.SH", "2026-01-01", "2026-06-30",
                           count=1000)
print("上半年返回:", len(h1), h1_check)
```

| 分析任务 | 请求方式 | 额外核对 |
| --- | --- | --- |
| 滚动指标要最近若干观察 | count | 最新一根是否已经完成、是否有停牌缺日 |
| 重现固定历史阶段 | 日期区间加显式count | 端点、截断、日历和复权口径 |
| 跨多年日线 | 分段区间后合并 | 分段交界重复或冲突 |
| 分钟级长历史 | 小时间段与容量设计 | 保留深度、交易时段及更高记录密度 |

前复权有助于降低公司行动造成的机械价格断点，但并不等于任何回测都必须使用它。研究成交价格、现金分红或点时可复现数据时，还要明确原始报价与公司行动处理。这里保留forward作为日线连续价格研究的示例口径。

## 5. 按年切日线，严格裁剪首尾

```python
def fetch_range(symbol, start_date, end_date, period="1d", count=1000):
    if period != "1d":
        raise ValueError("此函数按年切日线；分钟线应改用更小的分段和时间列")
    first, last = local_day(start_date), local_day(end_date)
    if first > last:
        raise ValueError("开始日期晚于结束日期")
    parts = []
    audits = []
    for year in range(first.year, last.year + 1):
        left = max(first, local_day(f"{year}-01-01"))
        right = min(last, local_day(f"{year}-12-31"))
        part, audit = daily_slice(symbol, left, right, count=count)
        audits.append({"year": year, "start": str(left.date()),
                       "end": str(right.date()), **audit})
        if audit["possibly_truncated"]:
            raise ValueError(f"{year}段触及count，请缩小区间后核对")
        if not part.empty:
            parts.append(part)
    if not parts:
        return pd.DataFrame(), pd.DataFrame(audits)
    joined = pd.concat(parts, ignore_index=True)
    # 分段后的同日多条若值不同，不可随意保留最后一条掩盖冲突。
    if joined["trade_date"].duplicated().any():
        raise ValueError("分段交界出现重复日期，须检查边界和记录一致性")
    return joined.sort_values("trade_date").reset_index(drop=True), pd.DataFrame(audits)

history, audit = fetch_range("600519.SH", "2024-01-01", "2026-09-30")
print("合计行数:", len(history))
print(audit.to_string(index=False))
```

首年和末年必须裁剪到用户起止日，不能查询整年后把末年10月至12月的额外数据一并返回。分钟线不能沿用“每年1000根够用”的容量假设；例如5分钟观察密度远高于日线，应按天或周划分、按实际时间字段过滤，并核对可回溯深度。

另一组历史演示曾用一次请求读取2024年1月至2026年9月，记录666行。它只说明当时那次调用有这样的输出，不是当前权限或完整性保证。单段能返回全部数据时不必强行分段；分段用于容量与审计，不是突破历史范围或额度限制的方法。

## 6. 常见问题（FAQ）

**Q：1. start_time传入后为什么没有预期结果？**

**A：** 先核对毫秒单位、明确时区、起止顺序和标的，再检查接口权限及时间范围。秒值直接当毫秒通常会落到完全不同的历史时刻；不能只凭空表就断言一定是单位问题。

**Q：2. count能与日期区间同时传吗？**

**A：** 可以把区间用于限制范围、count用于限制最大记录数。显式给出容量，并对触及上限的分段继续核对；当前默认值与服务上限应看实际版本，不靠历史约100根的经验假设。

**Q：3. 从某一天取到当前时刻如何写？**

**A：** 可用起始日期的毫秒与有时区的当前时刻作为边界，仍显式传count。若当前交易日未收盘，末根可能不完整，不能混入收盘回测。

```python
from_day = to_ms("2026-09-01")
now_ms = to_ms(pd.Timestamp.now(tz=TZ))
since = qd.klines.get("600519.SH", period="1d", start_time=from_day,
                      end_time=now_ms, count=1000, adjust="forward",
                      to_dataframe=True)
```

**Q：4. 区间取数是否需要付费？**

**A：** 取数标的、历史深度、条数和批量权限，以当前QuantDash账号及服务说明为准。先在授权范围核对字段和边界，不承诺固定免费额度、套餐门槛或任意区间可读。

## 7. 小结

按日期取K线要同时管理时区、毫秒单位、返回容量与最终筛选。对长日线按年裁剪再拼接，对分钟线重新设计小段；最后借助实际交易状态和日历核查完整性，不能把一条成功请求等同于一段完整历史。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
