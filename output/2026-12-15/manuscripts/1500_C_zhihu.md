# 拿到历史价格之前，怎样确认复权和时间范围没有理解错？

**一句话回答：** 同一只股票、同一天的“价格”可能是原始成交口径，也可能是某个锚点下的调整值。获取历史数据之前先决定自己在研究什么，再固定周期和时间边界，才能知道后面的收益或图形有什么含义。

## 1. 结构化历史数据与必要参数

从软件导出的表格和API表格都需要来源与参数。真正的问题不是是否用了CSV，而是看不出复权、日期边界与版本；自动查询能留下更明确的过程，却仍要验证返回是否完整。

```python
from quantdash import QuantDash

qd = QuantDash()

# 获取贵州茅台最近 10 根日 K 线
df = qd.klines.get("600519.SH", period="1d", count=10, adjust="forward", to_dataframe=True)
print(df[["trade_date", "open", "high", "low", "close", "volume"]])
```

客户端通过环境变量读取Key，示例不填真实值。代码还需保留市场后缀，否则同一串本地数字可能失去完整证券身份。

| 后缀 | 市场 | 示例 |
| --- | --- | --- |
| .SH | 上海 | 600519.SH |
| .SZ | 深圳 | 000001.SZ |
| .BJ | 北京 | 920047.BJ |
| .US | 美国 | AAPL.US |
| .HK | 香港 | 00700.HK |

## 2. 周期大小写与实际覆盖

| period | 含义 | 材料范围 |
| --- | --- | --- |
| 1d | 日 | A/港/美日频场景 |
| 1w | 周 | 周期切分需核验 |
| 1M | 月 | 大写M不同于分钟m |
| 1Q/1Y | 季/年 | 当前接口与市场覆盖需核对 |
| 1m/5m/15m/30m/60m | 分钟 | 材料主要围绕A股 |

列出周期只是输入范围的一部分，不是数据深度保证。日线和分时的日期字段要分别确认，并区分绝对时间戳与交易所本地日期。

## 3. 复权参数与用途

| adjust | 材料定义 | 使用时需要明确 |
| --- | --- | --- |
| forward | 前复权比例口径 | 较新锚点，历史可能随事件变化 |
| backward | 后复权比例口径 | 不等于实际当日委托价 |
| forward_additive | 前向差值调整 | 绝对差研究，不直接当比例收益 |
| backward_additive | 后向差值调整 | 同样需确认具体定义与范围 |
| none | 不复权 | 历史OHLC观察，不含逐笔顺序 |

```python
# 前复权（默认）——以较新锚点作比例调整
df_fwd = qd.klines.get("600519.SH", period="1d", count=250, adjust="forward", to_dataframe=True)

# 后复权——以较早锚点作比例调整，仍须记录定义与版本
df_bwd = qd.klines.get("600519.SH", period="1d", count=250, adjust="backward", to_dataframe=True)

# 不复权——原样返回真实成交价
df_raw = qd.klines.get("600519.SH", period="1d", count=250, adjust="none", to_dataframe=True)
```

两种比例复权在同一事件体系下可能仅差一个常数，因此同一段收益可相同。差值复权则是另一种数学口径，不能拿它直接替换比例收益；任何结论都要核对锚点、事件和版本。

调平除权跳变，不等于已经模拟了持股、分红再投入和费用。事件或原始数据仍可能更正；想复现旧研究，应保留输入版本与锚点，而不是以为后复权天然永远不变。

历史真实价需要不复权及当时规则配合，但一根OHLC没有内部路径。它不能证明某时刻存在某个委托，更不能保证自己的订单当时能够成交。

## 4. 用带时区的毫秒时间边界

```python
import datetime
from zoneinfo import ZoneInfo

tz = ZoneInfo("Asia/Shanghai")
start = int(datetime.datetime(2024, 1, 1, tzinfo=tz).timestamp() * 1000)
end = int(datetime.datetime(2025, 1, 1, tzinfo=tz).timestamp() * 1000) - 1
df = qd.klines.get("000001.SZ", period="1d", start_time=start, end_time=end,
                    adjust="forward", to_dataframe=True)
print(f"目标2024年范围返回 {len(df)} 根记录")
```

时间范围不是两个没有时区的数字。机器处在另一时区时，naive datetime会转换到不同绝对时刻；示例改成显式上海时区，并明确年末边界，查询后仍要检查第一天和最后一天。

## 5. 截止时间与最近根数

```python
end = int(datetime.datetime(2024, 7, 1, tzinfo=tz).timestamp() * 1000) - 1
df = qd.klines.get("600519.SH", period="1d", count=20, end_time=end, adjust="forward", to_dataframe=True)
```

“最近20根”不等于“最近20个自然日”。周末、假期、停牌、覆盖与服务限制都会改变实际范围，不能把参数写出来就宣布全历史齐备。

## 6. 本地文件与复现信息

```python
# CSV：通用、可读
df.to_csv("600519_daily.csv", index=False)

# Parquet：体积小、读写快，适合大量标的（需先 pip install pyarrow）
df.to_parquet("600519_daily.parquet", index=False)
```

文件落盘只保存了当时的一份表格，不能让它自动解释自己。连同查询参数、数据版本和锚点一起存，后续才能判断差异来自新除权还是输入更正。

Parquet依赖可用引擎，示例不把索引自动写成行情列。存文件前还要确认命名对应实际证券；多证券合表时用显式代码和时间键，而不是靠文件位置猜身份。

## 7. FAQ

**Q：1. 分钟与日线一定有相同日期列吗？**

**A：** 不一定。材料区分trade_date与trade_time，实际返回可能还有毫秒时间戳，使用前先按目标市场和周期核对。

**Q：2. 服务默认前复权就不必显式传参吗？**

**A：** 仍应显式记录。省略值可能交给服务端处理，版本和默认行为变化会影响复现，不能仅凭过去说明推断以后相同。

**Q：3. 传起止时间就等于有任意历史吗？**

**A：** 不是。请求区间与服务拥有的数据是两回事，上市前、停牌或深度限制都需如实标记，不能用填充制造完整历史。

**Q：4. 能否承诺这些示例永远免费可用？**

**A：** 不能。调用仍受实际凭据、权限与额度限制，官方当前说明才是依据，历史套餐不作当前保证。

## 8. 小结

数据之所以可用，在于它与研究问题的时间和价格定义一致。把代码、周期、调整口径和取得版本留下来，才能让未来的自己知道今天算的是哪份历史。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
