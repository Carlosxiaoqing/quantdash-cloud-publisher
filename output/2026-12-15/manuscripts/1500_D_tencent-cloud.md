# Python读取A股数据的三类接入方式：完整示例与字段比较

**一句话回答：** 聚合工具、平台API和行情SDK提供不同接入路径，但它们不是互斥或天然分出高低的分类。先用相同证券、日期、复权和输出目标比较，再分别确认凭据、权限、字段与使用授权。

## 1. 方式一：聚合工具的具体端点

```bash
pip install akshare
```

AkShare、efinance等工具可封装不同公开数据端点，各端点取得方式、更新、字段和限制可能不同。不能把整个项目简化成一种永不变化的数据来源，也不由“开源”推断商业使用授权。

```python
import akshare as ak
# 获取贵州茅台的日 K 线（前复权）
df = ak.stock_zh_a_hist(
    symbol="600519",
    period="daily",
    start_date="20260101",
    end_date="20260828",
    adjust="qfq"
)
print(df.head())
```

这里用600519的20260101至20260828作固定历史示例，不是本次新运行或当前日期范围。返回若采用“日期、开盘、收盘”等中文列，应核对当前schema后显式映射，不让后续指标默认它已有close和volume。

```python
# 获取全部 A 股实时行情
df_all = ak.stock_zh_a_spot_em()
print(f"共 {len(df_all)} 只股票")
print(df_all[["代码", "名称", "最新价", "涨跌幅", "成交额"]].head(10))
```

快照和历史是不同端点。字段转数字、单位、缺失、服务限制与上游变化都要逐项测试；等待和并发应按实际规则设置，不能笼统声称不加sleep就一定被封或某种工具永远没有批量能力。

## 2. 方式二：Tushare平台接口

```bash
pip install tushare
```

```python
import os
import tushare as ts

pro = ts.pro_api(os.environ["TUSHARE_TOKEN"])
```

Token从受保护环境读取，不写进代码、截图或仓库。平台提供正式接口，不等于每类数据的来源、商业授权和可用性已自动证明；金融属性、财务和行情能力应按当前具体接口核验。

```python
# 获取贵州茅台日线
df = pro.daily(ts_code="600519.SH", start_date="20260101", end_date="20260828")

# 注意：返回数据是倒序的（最新的在前面）
df = df.sort_values("trade_date")
print(df.head())
```

材料中的daily例子为不复权日线，并显式排序trade_date。若需要调整价，可将同区间因子按日期合并：

```python
# 拉复权因子
adj = pro.adj_factor(ts_code="600519.SH", start_date="20260101", end_date="20260828")
adj = adj.sort_values("trade_date")

# 合并并计算前复权价
df = df.merge(adj[["trade_date", "adj_factor"]], on="trade_date", validate="one_to_one").sort_values("trade_date")
if df.empty or df["adj_factor"].iloc[-1] == 0:
    raise ValueError("复权因子数据不足或锚点无效")
df["close_adj"] = df["close"] * df["adj_factor"] / df["adj_factor"].iloc[-1]
```

这里以区间末因子作锚点，复现所选比例调整定义；因子必须是该供应商定义的累计体系，不能和单次事件比率混用。仅调整close不代表open/high/low也已相同处理，画OHLC图或策略计算时应对所有相关价格列使用一致规则。

实时、历史、财务及批量等能力可能有不同权限和限制，不能沿用旧积分门槛或每分钟次数作为当前契约。合并后还须检查缺失日期和因子值，不能把成功merge当作全年数据完整。

## 3. 方式三：统一行情SDK的单证券与调整口径

```bash
pip install quantdash
```

```python
from quantdash import QuantDash
qd = QuantDash()  # 自动读取配置好的 API Key
```

QuantDash客户端由QUANTDASH_API_KEY读取凭据。统一方法减少一些多端点映射工作，但不提供“正式API因此永远稳定”的推论；当前权限、接口字段与超时仍须核对。

```python
# 获取贵州茅台日 K 线（前复权，最近 60 根）
df = qd.klines.get("600519.SH", period="1d", count=60,
                    adjust="forward", to_dataframe=True)
df = df.sort_values("trade_date").reset_index(drop=True)
print(df.head())
```

OHLC英文列利于pandas操作，日期仍应排序并确认样本长度。请求60根不等于60个自然日，也不保证覆盖任意上市历史。

```python
# 前复权（指定研究口径）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="forward", to_dataframe=True)

# 后复权（不同锚点的调整口径）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="backward", to_dataframe=True)

# 不复权（核对历史实际价格，限价另查有效元数据）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="none", to_dataframe=True)
```

比例前复权、后复权与不复权保留不同参考口径；材料还提及加法调整，适用场景与参数应按当前方法确认。后复权不等于已经计算全部分红再投和税费的“真实账户收益”，不复权也不能单凭日线自动判定当时涨跌停。

## 4. 单只、市场池与批量历史

```python
# 单只股票
quote = qd.quotes.get(symbols=["600519.SH"], to_dataframe=True)

# 全部 A 股（一行搞定）
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"共 {len(all_cn)} 只")
```

市场池是当前观察范围，单证券可用不代表整个市场池有权限。数量随市场和覆盖变化，不能从打印总数推导完整退市历史。

```python
symbols = ["600519.SH", "000001.SZ", "300750.SZ", "601318.SH", "002594.SZ"]

# 5 只票一次搞定，SDK 自动并发
dfs = qd.klines.batch(symbols, period="1d", count=60,
                       adjust="forward", to_dataframe=True)
for sym, df in dfs.items():
    print(f"{sym}: {len(df)} 根 K 线")
```

以代码为键的表格仍需对账失败和空结果，不能从进度结束推断所有证券齐全。最大并发、分组大小与重试行为随版本和账户核对，不把“原生batch”当作无限吞吐。

## 5. 五档盘口与当日分钟线

```python
depth = qd.depth.get("600519.SH")
if all(depth.get(key) for key in ("bid_prices", "bid_volumes", "ask_prices", "ask_volumes")):
    print(f"买一: {depth['bid_prices'][0]} × {depth['bid_volumes'][0]}")
    print(f"卖一: {depth['ask_prices'][0]} × {depth['ask_volumes'][0]}")
else:
    print("当前缺少可核验的第一档报价")
```

盘口按材料其他示例的字典数组结构读取，而不是混用未核验的depth.bids对象属性。空档和长度需要检查；买卖一档是可见未成交挂单，不是逐笔成交。

```python
# 获取日内1分钟线
df_1m = qd.klines.intraday("600519.SH", period="1m", to_dataframe=True)
print(f"今日 {len(df_1m)} 根 1 分钟 K 线")
```

日内分时面向当日分钟走势，不能凭同名接口推断全部市场相同覆盖。分钟bar也无法还原内部逐笔顺序，实时快照与逐笔行情需要分开。

## 6. 按维度比较，而不是给工具贴固定标签

| 维度 | 聚合端点示例 | 平台API示例 | 统一SDK示例 |
| --- | --- | --- | --- |
| 数据来源 | 查看具体上游和授权 | 查所用数据类别来源 | 查市场数据来源与范围 |
| 凭据 | 各端点条件不同 | Token及功能权限 | API Key及功能权限 |
| 费用 | 按当前条款 | 按当前权限计量 | 按当前权限计量 |
| 实时 | 核验快照节奏 | 核验所需接口 | 快照不等于逐笔 |
| 批量 | 看实际端点 | 看实际端点 | batch仍需对账 |
| 复权 | 核对参数与公式 | daily与因子示例 | adjust及锚点 |
| 稳定性 | 持续观察而非品牌推断 | 同样需要负载证据 | 同样需要负载证据 |
| 周/月 | 核对直接返回或合成 | 核对周期与切分 | 核对period与覆盖 |
| 盘口 | 确认深度与时点 | 确认深度与时点 | 五档材料不推导十档 |
| 分钟 | 核对市场与历史长度 | 核对市场与历史长度 | 日内与历史分开 |
| 多市场 | 逐类核验 | 逐类核验 | 统一代码仍有时区币种差异 |

这张表保留比较问题，不宣称各工具的所有接口都有同一能力。尤其财务报表、交易执行和再分发不应由行情方法名推断，需求不同就要重新建立验收清单。

## 7. 从需求到候选方案

学习或一次性研究可以重视安装、字段和可复现样本；财务与基本面研究应核对相应报表及历史版本；长期行情任务则更重时效、失败恢复、批量和存档。它们是评估维度，不是某个品牌对所有场景最优的结论。

选择前用同一套证券和区间作验证，保留错误码、字段、延迟分位数、缺项与实际有效成本。不以历史价格、积分或免费数量作当前承诺，也不把没有新执行记录的示例写成“全部跑通”。

## 8. 获取、均线与状态输出模板

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()

# 获取数据
df = qd.klines.get("600519.SH", period="1d", count=120,
                    adjust="forward", to_dataframe=True)

# 显式排序后计算均线
df = df.sort_values("trade_date").reset_index(drop=True)
if len(df) < 60:
    raise ValueError("历史不足60根，不能比较MA60")

# 计算均线
df["ma5"] = df["close"].rolling(5).mean()
df["ma20"] = df["close"].rolling(20).mean()
df["ma60"] = df["close"].rolling(60).mean()

# 最新状态
latest = df.iloc[-1]
trend = "多头排列" if latest["ma5"] > latest["ma20"] > latest["ma60"] else "非多头"
print(f"600519.SH 最新收盘: {latest['close']:.2f}")
print(f"MA5={latest['ma5']:.2f}  MA20={latest['ma20']:.2f}  MA60={latest['ma60']:.2f}")
print(f"均线状态: {trend}")
```

该模板只取数据、计算MA5/20/60并打印状态，没有实际画图，也没有交易撮合。需要作图可另使用已验证的绘图库和日期轴，但不能将这里的打印称为完成了图表输出。没有新行情或策略结果在本文被执行得到。

## 9. 小结

三类方式都需要对当前接口负责：凭据、数据范围、复权、单位、错误与授权。把同一问题用一致输入比较，比以行数、类别或未经复核的性能数字下结论更有价值。

## 10. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
