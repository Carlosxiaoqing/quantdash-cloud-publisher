# 为什么指定了半年日期却只拿到约100根K线？Python区间查询的几个边界

**一句话回答：**日期参数负责圈定请求范围，count仍可能限制实际返回条数；两者需要一起设置。另一个常见问题是结束日期被转成当天零点，未必涵盖当天全部数据。把北京时间边界明确转为Unix毫秒，返回后再按交易日期筛选，并检查截断与缺日，才适合复现一段固定历史。

## 1. “请求成功”与“区间完整”是两回事

假设你要研究2026年上半年，接口返回了非空表，并不代表1月至6月都在表中。历史演示里，只给start_time和end_time、不指定count，曾取到约100根靠近区间后端的记录。只画后100根也能得到一条曲线，问题往往直到回测对不上才暴露。

因此，查询设计应分别回答三个问题：请求圈定了哪段绝对时间、最多允许返回多少条、返回的交易日期是否满足研究需要。默认容量与账号限制可能随版本变化，历史“约100根”是排查线索，不是服务规格承诺。

## 2. 先让日期的时区可见

```bash
python -m pip install quantdash pandas
# 凭证通过安全环境中的 QUANTDASH_API_KEY 提供，不写入分享稿。
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
MARKET_TZ = "Asia/Shanghai"


def shanghai_midnight(date):
    value = pd.Timestamp(date)
    if value.tzinfo is None:
        value = value.tz_localize(MARKET_TZ)
    else:
        value = value.tz_convert(MARKET_TZ)
    return value.normalize()


def milliseconds(instant):
    value = pd.Timestamp(instant)
    value = (value.tz_localize(MARKET_TZ) if value.tzinfo is None
             else value.tz_convert(MARKET_TZ))
    return int(value.timestamp() * 1000)

left = shanghai_midnight("2026-09-01")
right_after = shanghai_midnight("2026-09-30") + pd.Timedelta(days=1)
print(milliseconds(left), milliseconds(right_after))
```

时间戳是一条绝对时间轴上的数字。无时区日期缺少“这个零点在哪个地区”的信息，而秒与毫秒又相差1000倍，两种错误不能混为一谈。对于A股交易日期，显式使用Asia/Shanghai比依靠电脑的默认解释更容易检查。

结束日期9月30日的零点并不是当天收盘。如果先请求到10月1日零点，再把返回的日线按trade_date限制在9月30日以内，就能减少日末边界歧义的影响。服务端到底包含哪一侧边界仍需核对，不能把这种留余量查询说成已经验证了接口的区间约定。

| 控制项 | 它决定什么 | 它不保证什么 |
| --- | --- | --- |
| start_time/end_time | 请求的时间范围，单位毫秒 | 范围内数据必定全部返回 |
| count | 最大返回根数 | 账号具有对应历史范围权限 |
| period=1d | 请求日线观察 | 每个自然日都有一行 |
| adjust=forward | 示例价格调整口径 | 已经模拟真实订单、分红现金或税费 |
| trade_date过滤 | 收紧最终日线样本日期 | 中间没有停牌、缺数或截断 |

## 3. 写一个会留下检查信息的单段查询

```python
def get_daily_period(symbol, first_day, last_day, capacity=1000):
    first = shanghai_midnight(first_day)
    last = shanghai_midnight(last_day)
    if first > last or capacity <= 0:
        raise ValueError("请求边界或容量不正确")
    frame = qd.klines.get(
        symbol, period="1d", start_time=milliseconds(first),
        end_time=milliseconds(last + pd.Timedelta(days=1)),
        count=capacity, adjust="forward", to_dataframe=True)
    if frame is None or frame.empty:
        return pd.DataFrame(), {"rows_raw": 0, "at_capacity": False}
    if "trade_date" not in frame:
        raise ValueError("缺少日线交易日期")
    result = frame.copy()
    day = pd.to_datetime(result["trade_date"], errors="raise")
    if day.isna().any():
        raise ValueError("日期为空")
    if day.dt.tz is not None:
        day = day.dt.tz_convert(MARKET_TZ).dt.tz_localize(None)
    result["trade_date"] = day.dt.normalize()
    if result["trade_date"].duplicated().any():
        raise ValueError("存在同一天重复记录，先确认数据口径")
    result = result.loc[result["trade_date"].between(
        first.tz_localize(None), last.tz_localize(None))]
    result = result.sort_values("trade_date").reset_index(drop=True)
    return result, {"rows_raw": len(frame), "at_capacity": len(frame) >= capacity}

september, info = get_daily_period("600519.SH", "2026-09-01", "2026-09-30")
print("筛选后行数:", len(september), "请求检查:", info)
if not september.empty:
    print(september[["trade_date"]].iloc[[0, -1]].to_string(index=False))
```

到达容量时要警惕只拿到尾段，减少分段长度后重查或对照接口说明。未到容量时也仍要核查上市日期、停牌与实际交易日历；不能用通用工作日频率把中国市场节假日当作漏数，更不能把缺行全部填成未变价。

历史展示中的“20根、2026-09-02至2026-09-30”并非本文运行结果。它的首日没有落在9月1日，可能有需要进一步核对的边界或交易状态问题；仅凭这条输出无法证明查询没有遗漏。一个时间范围的可靠性，需要日期清单和对应交易条件共同支撑。

## 4. 需要最近根数时，仍用count表达

```python
latest_120 = qd.klines.get("600519.SH", period="1d", count=120,
                           adjust="forward", to_dataframe=True)
first_half, half_info = get_daily_period("600519.SH", "2026-01-01",
                                         "2026-06-30", capacity=1000)
print("固定半年:", len(first_half), half_info)
```

滚动分析习惯使用最近120根，事件研究或固定区间回测则适合日期加count的组合。两种方式解决不同的样本定义问题，不是其中一种普遍更高级。最新一根日线是否完整，也要另核实，不能因为日期等于今天就自动视为收盘数据。

复权选择同样要贴合研究：前复权可以减少送转分红造成的机械跳价，none/backward等口径则有各自用途。需要点时复现时，要保存取数时点与快照，价格曲线连续不能代替完整的公司行动和现金记账。

## 5. 多年数据分段，首末段不能越界

```python
def get_long_daily(symbol, first_day, last_day, period="1d", capacity=1000):
    if period != "1d":
        raise ValueError("按年分段只用于此处日线示例；分钟线须另设更小粒度")
    first, last = shanghai_midnight(first_day), shanghai_midnight(last_day)
    if first > last:
        raise ValueError("日期倒置")
    pieces = []
    checks = []
    for year in range(first.year, last.year + 1):
        begin = max(first, shanghai_midnight(f"{year}-01-01"))
        finish = min(last, shanghai_midnight(f"{year}-12-31"))
        part, info = get_daily_period(symbol, begin, finish, capacity)
        checks.append({"year": year, "first": str(begin.date()),
                       "last": str(finish.date()), **info})
        if info["at_capacity"]:
            raise ValueError(f"{year}段达到容量，需拆小并核查")
        if not part.empty:
            pieces.append(part)
    if not pieces:
        return pd.DataFrame(), pd.DataFrame(checks)
    combined = pd.concat(pieces, ignore_index=True)
    if combined["trade_date"].duplicated().any():
        raise ValueError("合并有同日记录，不能直接删除来掩盖内容冲突")
    combined = combined.sort_values("trade_date").reset_index(drop=True)
    return combined, pd.DataFrame(checks)

long_data, checks = get_long_daily("600519.SH", "2024-01-01", "2026-09-30")
print("合并行数:", len(long_data))
print(checks.to_string(index=False))
```

如果要到2026年9月，末段就应截止9月30日，不能循环到年末后忘记再裁剪。简单去重也有风险：同日两条若价格不同，是数据冲突或快照差异，需要明确解决规则，不宜静默取第一条。

对于5分钟等高密度序列，一整年显然不能按日线的1000根容量假设处理。应按天或周规划小段，使用相应的时间列核对，考虑交易时段、接口回溯范围与速率限制。本文的按年函数主动限制为日线，避免把一种分段规则误套所有周期。

曾有历史示例记录2024年1月至2026年9月一次取到666行，但本文没有重跑这个结果。它不保证当前任意账号都能读取同样范围，也不能代替这次查询的完整性审查。单次请求已经足够时可以不拆段，分段只是容量管理方法。

## 6. 常见问题（FAQ）

**Q：1. 毫秒参数为什么仍可能取不到数据？**

**A：** 除了秒和毫秒的单位，还要核查时区、标的、日期顺序、账号权限及服务端历史覆盖范围。空响应只能说明这次请求没有返回记录，不能单独诊断具体原因。

**Q：2. 区间请求还需要count吗？**

**A：** 建议明确指定。日期限制时间，count限制条数，两者同时影响结果；历史默认约100根的现象提示了截断风险，但具体默认值仍应以当前实际版本为准。

**Q：3. 从某天读到现在怎样指定？**

**A：** 起点用该日期的有时区零点，终点用当前绝对时刻，均转毫秒。示例仍给出1000容量；是否完整和末根是否收盘需另外检查。

```python
until_now = qd.klines.get(
    "600519.SH", period="1d", start_time=milliseconds("2026-09-01"),
    end_time=milliseconds(pd.Timestamp.now(tz=MARKET_TZ)),
    count=1000, adjust="forward", to_dataframe=True)
```

**Q：4. 读取长区间是否有费用门槛？**

**A：** 访问权限、历史深度与调用额度以当前QuantDash账号和官方说明为准。先核对少量授权请求的返回，再设计批量范围，不根据历史套餐描述推断当前权益。

## 7. 小结

固定日期查询最重要的是让样本定义可以被复查：时间戳有时区和单位，容量显式，首尾分段不越界，重复与缺失有记录。这样取到的才是经过检查的研究输入，而不只是一个非空DataFrame。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
