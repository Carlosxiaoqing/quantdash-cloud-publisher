# pandas重采样K线：OHLCV聚合、3个交易日分组与午休边界

**一句话回答：** 自定义K线要分别聚合开、高、低、收和量额：首值、最大、最小、末值、求和。`3D`表示3个自然日时间箱，按3行分组只保证3条观察；分钟合成还必须说明时间戳含义、午休分段、标签边界和完整性，不能只换一个频率字符串就保证得到正确交易周期。

## 1. 先确定目标周期表达什么

数据接口提供的周期与本地分箱不是同一个概念。给定资料中的原生周期为`1m/5m/15m/30m/60m/1d/1w/1M`；其中`1m`和`1M`大小写不能混用。若需要3日、2小时或半年统计，可以本地聚合，但必须确定是自然时间、交易记录数，还是按交易时段定义的周期。

对所有列统一`mean()`会丢失开收与区间极值，量和额也不再是期间累计值。价格数据的复权口径、原始K线是否完整以及最新目标箱是否已经结束，同样会影响结果。

## 2. 取250根日线，整理为明确的日期索引

下面使用支持`ME`月末别名的pandas版本。SDK安装不固定历史版本，密钥只以环境占位符展示。

```bash
pip install quantdash 'pandas>=2.2' numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
AGG = {'open': 'first', 'high': 'max', 'low': 'min',
       'close': 'last', 'volume': 'sum', 'amount': 'sum'}

def numeric_ohlcv(frame):
    if frame is None or frame.empty:
        raise ValueError('原始K线为空')
    frame = frame.copy()
    if not set(AGG).issubset(frame.columns):
        raise ValueError('缺少OHLC、量或额字段，不能补造0')
    for name in AGG:
        frame[name] = pd.to_numeric(frame[name], errors='raise').astype(float)
    if not np.isfinite(frame[list(AGG)].to_numpy()).all():
        raise ValueError('存在缺失或非有限数值')
    if frame[['open', 'high', 'low', 'close']].le(0).any().any():
        raise ValueError('价格须为正数')
    if frame[['volume', 'amount']].lt(0).any().any():
        raise ValueError('量额不能为负')
    if ((frame['high'] < frame[['open', 'close', 'low']].max(axis=1))
            | (frame['low'] > frame[['open', 'close', 'high']].min(axis=1))).any():
        raise ValueError('OHLC关系异常')
    return frame

raw = qd.klines.get('600519.SH', period='1d', count=250,
                    adjust='forward', to_dataframe=True)
raw = numeric_ohlcv(raw)
raw['dt'] = pd.to_datetime(raw['trade_date'], errors='raise')
k = raw.sort_values('dt').set_index('dt')
if k.index.has_duplicates:
    raise ValueError('重复日期不能直接重采样')
```

日线日期是交易日标签，这里不把它误当成真实午夜成交。示例保持前复权价格以减少跨公司行动的机械尺度变化，但复权价并非实际成交价；如果研究实际未复权K线，也应明确输出定义。量额的调整和单位需另外确认，不能声称前复权会自动让所有字段成为同一种可加总口径。

## 3. 逐列聚合，显式指定时间箱

| 字段 | 聚合 | 代表的内容 |
| --- | --- | --- |
| open | first | 箱内第一条K线的开盘 |
| high | max | 箱内出现过的最高价 |
| low | min | 箱内出现过的最低价 |
| close | last | 箱内最后一条K线的收盘 |
| volume、amount | sum | 同单位、同口径下的期间累计量额 |

```python
anchor = pd.Timestamp('2000-01-01')
three_day_bins = k.resample('3D', origin=anchor, label='left', closed='left')
k3d = three_day_bins.agg(AGG).dropna(subset=['open', 'high', 'low', 'close'])
kw = k.resample('W-FRI', label='right', closed='right').agg(AGG)
kw = kw.dropna(subset=['open', 'high', 'low', 'close'])
km = k.resample('ME', label='right', closed='right').agg(AGG)
km = km.dropna(subset=['open', 'high', 'low', 'close'])
print(k3d.tail(3)[['open', 'high', 'low', 'close', 'volume']].to_string())
```

固定锚点有助于让不同取数起点下的3日箱保持相同边界。空箱可能出现量额之和0，但OHLC为空，以上按价格列剔除空箱，不把它当成零价格K线。`W-FRI`将周箱标在周五，默认`W`通常标到周日；标签是时间箱约定，不证明本周最后一次真实交易发生在周五，节假日可能使最后一条来源更早。

半年线也应定义清楚。若需求是自然年上半年与下半年，直接按年和半年编号聚合更透明，不依赖从哪一个月开始滚动：

```python
half_key = pd.MultiIndex.from_arrays(
    [k.index.year, (k.index.month - 1) // 6 + 1], names=['year', 'half'],
)
half_year = k.groupby(half_key).agg(AGG)
print(half_year.tail())
```

只有250根数据可能覆盖一个不完整的半年或跨两个自然年，不应把每个输出组都叫成已完成半年线。

## 4. 每3条记录与每3个交易日仍需区分

```python
group_number = np.arange(len(k)) // 3
three_observations = k.groupby(group_number).agg(AGG)
three_observations['source_count'] = k.groupby(group_number).size()
three_observations['last_source_date'] = k.index.to_series().groupby(group_number).last()
three_observations['full_three_observations'] = three_observations['source_count'].eq(3)
print(three_observations.tail())
```

它严格每3条原始记录一组，忽略周末对自然时间箱的影响；只有在日线记录覆盖所需交易日、没有停牌或缺数等歧义时，才可按约定解释为3个交易日。分组从当前数据第一行开始，改变取数起点可能改变分组，长期任务应保存固定起点或累计分组状态。最后不足3条的组明确标为不完整，不默默视为完整K线。

## 5. 5分钟合成30分钟，先统一真实时间与交易时段

分钟数据优先用明确的毫秒时间戳，先按UTC解释再转上海时区，避免只解析`trade_time`里的时分而丢掉交易日期。下面假定已核对数据采用区间结束时间标记，且只处理普通A股上午和下午连续交易时段；不同标记方式、集合竞价或特殊时段需另定规则。

```python
minute = qd.klines.get('600519.SH', period='5m', count=240,
                       adjust='forward', to_dataframe=True)
minute = numeric_ohlcv(minute)
timestamp = pd.to_numeric(minute['timestamp'], errors='raise')
if timestamp.isna().any() or timestamp.mod(1).ne(0).any():
    raise ValueError('timestamp应为完整毫秒整数')
minute['dt'] = pd.to_datetime(timestamp.astype('int64'), unit='ms', utc=True).dt.tz_convert('Asia/Shanghai')
minute = minute.sort_values('dt').set_index('dt')
if minute.index.has_duplicates:
    raise ValueError('分钟时间戳重复')
parts = []
for date, group in minute.groupby(minute.index.normalize()):
    for start_hour, start_minute, end_hour, end_minute in [(9, 30, 11, 30), (13, 0, 15, 0)]:
        start = date + pd.Timedelta(hours=start_hour, minutes=start_minute)
        end = date + pd.Timedelta(hours=end_hour, minutes=end_minute)
        session = group.loc[(group.index > start) & (group.index <= end)]
        if session.empty:
            continue
        offsets = (session.index - start).total_seconds() / 60
        if np.any(np.mod(offsets, 5) != 0):
            raise ValueError('5分钟结束标签未按假设对齐')
        bins = session.resample('30min', origin=start, closed='right', label='right')
        combined = bins.agg(AGG).dropna(subset=['open', 'high', 'low', 'close'])
        combined['source_count'] = bins.size().reindex(combined.index)
        combined['complete_under_assumption'] = combined['source_count'].eq(6)
        parts.append(combined)
k30 = pd.concat(parts).sort_index() if parts else pd.DataFrame()
print(k30.tail())
```

这样不会把午休两侧的记录塞进同一个连续时间箱。若改合成2小时，仍应按已定义的交易时段分别处理，而不是默认跨午休凑120分钟。6条5分钟记录的数量检查在无重复且标签满足网格时有助于判断30分钟箱完整性；它不替代对原始分钟K线自身是否收完的确认。若时间戳表示开始时间，左右闭合和筛选边界应一起修改，不能只把标签平移后继续沿用这些断言。

## 6. 校验必须使用同一个时间箱的原始成员

```python
for label, members in three_day_bins:
    if members.empty:
        continue
    row = k3d.loc[label]
    assert np.isclose(row['open'], members['open'].iloc[0])
    assert np.isclose(row['close'], members['close'].iloc[-1])
    assert np.isclose(row['high'], members['high'].max())
    assert np.isclose(row['low'], members['low'].min())
    assert np.isclose(row['volume'], members['volume'].sum())
    assert np.isclose(row['amount'], members['amount'].sum())
print('所检查时间箱满足指定聚合规则')
```

不能拿最后3条日线去校验最后一个`3D`自然时间箱，因为周末、节假日及锚点会让成员数和边界不同。这里用同一个resampler给出的成员集合逐箱检查。代码只是提供检查方法，本文没有实际执行这些断言或取数。

## 7. 最新一根什么时候算完成

自然时间箱的右端尚未到达、预期来源条数不足或原始K线未收盘，都会造成不完整输出；最后一根也可能已经完成，不能不加判断一律删除。周线遇节假日、月线跨停牌时还需要交易日历和证券交易状态。应保存最后来源日期、源条数及明确的完整性判定，不用“drop掉最后一行”替代定义。

## 8. FAQ

**Q：1. 为什么不能对OHLC统一求平均？**

**A：** 开盘和收盘是区间两端的价格，高低是区间极值，量额是累计值。平均会改变这些定义；均价是另一种统计，不应仍叫成同一根OHLCV K线。

**Q：2. 每3个交易日应该用什么方法？**

**A：** 若原始记录确实覆盖约定的交易日，可按行号每3条分组，并标记不足3条的末组。存在停牌或缺数时，它只能保证3条观察，还需要交易日历定义。分组起点也应固定，不能随每次下载长度变化。

**Q：3. W-FRI是否表示每周五一定有收盘交易？**

**A：** 不表示，它规定周箱的结束标签。正常A股周五通常是最后交易日，但节假日会改变实际末条来源日期。应把时间箱标签与最后一根来源的时间分别保留。

**Q：4. 本地重采样是否需要付费？**

**A：** pandas聚合是本地计算，行情访问仍需要API Key，并受当前账户的历史、周期、批量和额度权限约束。本文没有验证当前套餐，也没有承诺取数规模。

## 9. 小结

可靠的自定义K线，必须同时固定聚合函数、时间箱锚点、时间戳含义和交易时段。区分自然日、观察行数与完整交易日，再用同箱原始成员校验，才能避免得到看似规则、实际口径不一致的K线。

## 10. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
