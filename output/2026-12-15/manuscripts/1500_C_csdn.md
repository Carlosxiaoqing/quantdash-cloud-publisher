# Python历史K线查询：周期、复权与带时区的范围

**一句话回答：** 历史K线查询要同时固定证券、周期、时间范围和复权口径。前后复权是派生价格，不复权更接近历史交易价；它们适合不同问题，不能只拿到OHLCV就开始计算。

## 1. 结构化历史数据与必要参数

手工导出CSV并不天然错误，但如果没有记录周期、时区、复权和取得时间，数据就很难复查。程序化查询可以明确参数并重复取数，仍需检查返回字段、日期完整性和历史覆盖。

```python
from quantdash import QuantDash

qd = QuantDash()

# 获取贵州茅台最近 10 根日 K 线
df = qd.klines.get("600519.SH", period="1d", count=10, adjust="forward", to_dataframe=True)
print(df[["trade_date", "open", "high", "low", "close", "volume"]])
```

示例环境配置quantdash，客户端读取QUANTDASH_API_KEY，不在代码保存真实凭据。标准证券代码保留交易所后缀，避免同名或跨市场冲突。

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

支持某周期不等于历史深度无限。日内trade_time与日线trade_date也不是可随意互换的列，时间戳和本地交易日应根据实际schema检查。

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

前复权与后复权通常选择不同锚点进行比例调整，比较相同事件范围时可能只相差常数尺度，因此区间收益可一致；这不等于任何供应商、任何版本和任何现金流模型都自动相同。

分红送转会造成机械价格变化，但调整价格本身不等于完整含税费、持股数量与分红再投入的账户总回报。新的除权或历史纠错也可能改变派生序列。长期复现应保存原始价、事件数据、锚点和版本，不能说仅换成backward就永久不会变。

核对历史挂单、限价时优先使用不复权口径及当时有效元数据；日线只有开高低收，不能从一根bar还原具体时刻的委托与逐笔成交。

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

用不带时区的datetime调用timestamp会依赖机器本地设置。这里明确Asia/Shanghai，并用次年起点前一毫秒表示目标年份末端；实际接口区间端点是否包含，仍应按当前说明核验。

## 5. 截止时间与最近根数

```python
end = int(datetime.datetime(2024, 7, 1, tzinfo=tz).timestamp() * 1000) - 1
df = qd.klines.get("600519.SH", period="1d", count=20, end_time=end, adjust="forward", to_dataframe=True)
```

count表示根数而不是自然日长度。end_time配count可取某截止时点以前的最近记录，但不能由请求范围推断一定存在完整上市史，也要确认返回排序与截断规则。

## 6. 本地文件与复现信息

```python
# CSV：通用、可读
df.to_csv("600519_daily.csv", index=False)

# Parquet：体积小、读写快，适合大量标的（需先 pip install pyarrow）
df.to_parquet("600519_daily.parquet", index=False)
```

保存原始响应或表格时，把证券代码、周期、复权、时区、取得时间和覆盖范围一并记录。Parquet需要合适引擎，CSV更通用；文件格式不会自动解决复权历史变化。

安装pyarrow或其他已支持引擎后才能写Parquet，示例index=False避免把DataFrame索引误作行情字段。文件命名应与实际symbol一致，混合证券表还要有明确的symbol列与唯一键。

## 7. FAQ

**Q：1. 历史表通常需要检查哪些列？**

**A：** 除OHLC与volume，还核对symbol、名称、原始时间戳和实际日期/时间列。可用字段依周期和市场，不能按一张表的schema推断全部。

**Q：2. 不写adjust是否能依赖默认值？**

**A：** 材料描述服务默认前复权，但研究代码更适合显式传参并记录版本。客户端省略参数不意味着本地固定了永不变化的默认值。

**Q：3. count和时间区间能保证全部历史吗？**

**A：** 不能。它们定义请求目标，实际覆盖还受证券存续、可用深度、上限和权限影响；应检查返回边界与缺口。

**Q：4. 历史与批量接口的权限怎样确认？**

**A：** 需要有效API Key及对应历史、市场和批量功能范围；当前额度与费用以官方说明为准，不承诺固定免费规模。

## 8. 小结

按同一时间与价格口径取得可验证的历史，比只拿到一张表更重要。显式参数、边界检查和版本归档组成复现链，任何一种复权都不能替代完整交易与现金流定义。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
