# K线时间字段怎样解析：毫秒时间戳、交易日与本地时间

**一句话回答：** timestamp按毫秒Unix时间戳解析并保留UTC时区，trade_date表达交易日标签，trade_time是市场约定的可读时间；先明确字段语义，再做时区转换、排序和日期筛选，不能把三者不加区分地当作同一个时刻。

## 1. 单位与时区是两个独立问题

时间值能转换成datetime，不代表转换就正确。数值单位写错，可能得到1970年附近、极远未来或超出范围的结果；单位正确而忽略时区，则可能把同一时刻放到错误的本地交易日。

还有一类错误来自日线标签。日线的trade_time显示00:00:00，并不意味着交易所零点产生了当天收盘价。它可能只是这根日线的日期标记，不能直接用来推断收盘后何时可交易。

本文按A股日线3根、5分钟线3根展示字段与转换，再说明日期切片及跨市场边界。代码未进行联网执行，历史时间例子只是用于解释单位和时区。

## 2. 先查看三个字段及其类型

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
df = qd.klines.get("600519.SH", period="1d", count=3, to_dataframe=True)
needed = {"timestamp", "trade_date", "trade_time"}
if df is None or df.empty or not needed.issubset(df.columns):
    raise ValueError("日线为空或时间字段不完整")
df = df.copy()
print(df[["timestamp", "trade_date", "trade_time"]].to_string(index=False))
print({name: str(df[name].dtype) for name in needed})
```

| 字段 | 契约中的类型/形式 | 表达什么 | 常见用途 |
| --- | --- | --- | --- |
| `timestamp` | int64毫秒Unix时间戳 | 从Unix纪元起的绝对时间数值 | 按时刻排序、画图和跨源时间比较 |
| `trade_date` | `YYYY-MM-DD`字符串 | 交易日标签 | 日期筛选及按交易日分组 |
| `trade_time` | 可读时间字符串 | 市场约定的本地时刻/日线标签 | 展示分钟与核对时间语义 |

实际pandas字符串列可能显示object或string等dtype，不能把一种展示名称当作所有版本的保证。timestamp也可能因空值或解析流程改变dtype，因此应验证值，而不只检查列名。

历史例子 `1789920000000`对应UTC的 `2026-09-20 16:00:00`，转换北京时间是 `2026-09-21 00:00:00`。它说明同一个瞬间可以处于不同的自然日期，不能据UTC日期直接覆盖交易日标签。

## 3. 用unit="ms"与utc=True共同解析

```python
timestamps = pd.to_numeric(df["timestamp"], errors="raise")
if timestamps.isna().any():
    raise ValueError("时间戳含缺失值")
df["timestamp"] = timestamps
df["dt_utc"] = pd.to_datetime(timestamps, unit="ms", utc=True, errors="raise")
df["dt_beijing"] = df["dt_utc"].dt.tz_convert("Asia/Shanghai")
print(df[["timestamp", "dt_utc", "dt_beijing"]].tail(2).to_string(index=False))

sample = timestamps.iloc[0]
# 对13位毫秒值按秒解析通常超出pandas范围；用coerce展示失败而不终止脚本
wrong_seconds = pd.to_datetime([sample], unit="s", utc=True, errors="coerce")
# 不指定unit时，普通数值默认按纳秒理解，现代毫秒数值会落到1970年附近
wrong_default = pd.to_datetime([sample], utc=True, errors="coerce")
print("错误按秒解析", wrong_seconds.tolist())
print("错误默认单位解析", wrong_default.tolist())
```

“毫秒当秒一定得到1970年”是错误解释。现代13位毫秒值若被当作秒，会指向非常遥远的时间，常见结果是异常或NaT；接近1970年，更常见于把秒当毫秒，或把毫秒数值按默认纳秒解析。应根据单位与数量级定位，不能仅凭年份机械改参数。

`utc=True`让解析后的时刻带时区，再使用 `tz_convert`改变展示时区。不要先生成一个没有时区的datetime，再误用 `tz_localize("Asia/Shanghai")`把UTC墙上时间冒充北京时间：localize赋予语义，convert才是同一瞬间的时区换算。

## 4. 对A股分钟线核对可读时间

```python
m = qd.klines.get("600519.SH", period="5m", count=3, to_dataframe=True)
if m is None or m.empty or not needed.issubset(m.columns):
    raise ValueError("分钟线缺少时间字段")
m = m.copy()
minute_utc = pd.to_datetime(pd.to_numeric(m["timestamp"], errors="raise"),
                            unit="ms", utc=True, errors="raise")
minute_bj = minute_utc.dt.tz_convert("Asia/Shanghai")
readable = m["trade_time"].astype(str)
# 兼容带完整日期或仅时分秒的可读标签，其他格式应按实际文档调整
has_date = readable.str.match(r"^\d{4}-\d{2}-\d{2} ")
labels = readable.where(has_date, m["trade_date"].astype(str) + " " + readable)
label_bj = pd.to_datetime(labels, format="%Y-%m-%d %H:%M:%S", errors="raise")
label_bj = label_bj.dt.tz_localize("Asia/Shanghai", ambiguous="raise", nonexistent="raise")
check = pd.DataFrame({"timestamp_utc": minute_utc,
                      "timestamp_beijing": minute_bj,
                      "readable_beijing": label_bj})
check["difference_seconds"] = (minute_bj - label_bj).dt.total_seconds()
print(check.to_string(index=False))
```

这里是在检验明确的A股时间契约，不是看到差值就强制把字符串覆盖成时间戳。若供应方对K线采用开端或结束标签，差值需要结合定义解释。只有字段本来描述相同边界，才应要求它们精确相等。

最后一根分钟线是否显示15:00，还取决于查询发生在盘中还是收盘后、周期标签和数据覆盖，不能写成每次调用的固定结果。美股或港股的可读字段应使用相应市场约定，不能复用A股的localize设置。

## 5. 排序、索引与日期切片的完整配方

```python
ordered = df.sort_values("timestamp").reset_index(drop=True)
if ordered["timestamp"].duplicated().any():
    raise ValueError("单标的单周期时间戳重复，需要先核对")
kline = ordered.set_index("dt_utc").sort_index()

trade_dates = ordered["trade_date"].astype(str)
valid_format = trade_dates.str.fullmatch(r"\d{4}-\d{2}-\d{2}")
if not valid_format.all():
    raise ValueError("交易日未采用统一YYYY-MM-DD形式")
# errors=raise进一步排除2026-02-30一类形式正确但日期无效的标签
parsed_dates = pd.to_datetime(trade_dates, format="%Y-%m-%d", errors="raise")
sub = ordered.loc[(trade_dates >= "2026-09-01") & (trade_dates <= "2026-09-30")].copy()
ordered["date"] = parsed_dates.dt.date
print(sub[["timestamp", "trade_date", "trade_time"]].to_string(index=False))
```

三根最近日线不一定落在示例的2026年9月，切片为空可以是正常结果。字符串比较只有在日期有效、统一零补齐且含义一致时，才与日期顺序等价；`2026-9-1`或混合时区文本不能直接套用。

按日聚合时应先使用交易所定义的trade_date分组，再检查原始周期与会话完整性。不能仅把UTC索引resample成自然日就宣称得到了交易日K线。跨市场更应区分同一瞬间、各地自然日期和交易日标签。

## 6. 常见问题 FAQ

**Q：1. timestamp是秒还是毫秒，看位数能确定吗？**

**A：** 本文接口契约为毫秒，现代日期通常呈13位。位数只能辅助诊断，具体单位应看字段定义，解析显式指定ms并核对合理时间范围。

**Q：2. 为什么转换后落到1970年附近？**

**A：** 先检查是否把秒按毫秒、或把毫秒按默认纳秒解释。反方向把13位毫秒当秒通常会越界，不能把所有异常年份都归为同一种错误。

**Q：3. A股分钟时间怎样显示为北京时间？**

**A：** 时间戳先以ms解析到UTC，再tz_convert到Asia/Shanghai。可读标签只有在已确认是无时区的北京时间字符串时，才用对应时区localize，随后核对两者描述的边界。

**Q：4. 用trade_date筛日期必须转换成datetime吗？**

**A：** 有效且统一的YYYY-MM-DD可按字符串比较。转换可以帮助校验非法日期；涉及时刻、时区、重采样或交易会话时，不能仅靠字符串大小关系。

**Q：5. 时间字段解析本身是否涉及数据服务费用？**

**A：** 本地转换不发起额外行情请求，取数权限与额度则依据实际账户和官方现行说明。本文不承诺免费接口范围或套餐条件。

## 7. 小结

可靠的时间处理要分别回答单位是什么、这个字段代表哪个标签或时刻、该时刻属于哪个时区。把三层语义分开，排序、切片和跨市场对齐才不会在看似合理的日期上悄悄出错。

## 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
