# 本地A股因子库设计：原始日线长表、幂等写入与版本快照

**一句话回答：**以不复权日线长表作为价格底座，按symbol与trade_date建立唯一键，除权事件和标的元数据分开保存。可复现还要求冻结抓取批次、响应、版本和时点；仅保存当前原始价与复权参数，不能保证未来重取完全一致。

## 1. 把价格底座、事件和时点信息分层

因子研究常按某一日横截面计算，也会按单个代码滚动。长表(symbol,trade_date,OHLCV,amount)易于追加标的和分组，宽表可留给分析输出，而不是作为唯一永久底座。

| 核心表 | 内容 | 键或来源 |
| --- | --- | --- |
| daily_bar | 不复权日线价格、量额 | symbol+trade_date；klines.batch |
| ex_factor | 除权事件原始记录 | 事件日期与标的，保存真实字段定义 |
| instrument | 当前标的元数据 | instruments.batch；symbol |
| fundamental可选 | 财报与基本面 | 专门授权来源，需报告期和实际可知时间 |

按输入材料，QuantDash承担行情、事件和标的元数据，不在这里扩展为财务、龙虎榜、北向或其他另类数据源。财报可另用Tushare、Wind等经授权资料，但只存report_date不足以避免未来信息，还需要公告/发布时间、实际可用时间和修订版本。

## 2. SQLite建表：主键防重复，日期索引支持截面

```bash
python -m pip install quantdash pandas numpy
# 数据凭证使用安全环境变量QUANTDASH_API_KEY。
```

```python
import sqlite3
schema = """
CREATE TABLE IF NOT EXISTS daily_bar (
 symbol TEXT NOT NULL, trade_date TEXT NOT NULL,
 open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
 volume REAL NOT NULL, amount REAL NOT NULL,
 PRIMARY KEY(symbol,trade_date));
CREATE INDEX IF NOT EXISTS idx_bar_date ON daily_bar(trade_date);
CREATE TABLE IF NOT EXISTS ex_factor (
 symbol TEXT NOT NULL, trade_date TEXT NOT NULL,
 payload_json TEXT NOT NULL, PRIMARY KEY(symbol,trade_date));
CREATE TABLE IF NOT EXISTS instrument (
 symbol TEXT PRIMARY KEY, payload_json TEXT NOT NULL);
"""
# 在明确选择的本地数据库里建表；这不是交易或调度代码。
# con = sqlite3.connect("market.sqlite")
# con.executescript(schema)
```

这份可执行建表字符串选用SQLite，日期以ISO日字符串保存；PostgreSQL可采用DATE和相应数值类型，并按规模设计分区。CREATE INDEX不是日期分区，SQLite也不会因有日期列就自动分区。

volume与amount使用REAL以保留接口实际数值，不在未知单位时截断成整数；生产库应依据确认过的字段契约选择精度、单位和约束。ex_factor的事件键是否足以容纳同日多事件也需核对，若真实数据允许多条，应扩展事件ID或版本键，而不是覆盖后称完整。

## 3. 抓取、审计快照与日线upsert的完整示例

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import json, datetime as dt
import importlib.metadata
from pathlib import Path
qd = QuantDash()
symbols = ["600519.SH", "000001.SZ"]
bars = qd.klines.batch(symbols,period="1d",count=250,
                       adjust="none",to_dataframe=True)
ex = qd.klines.ex_factors(symbols,to_dataframe=True)
meta = qd.instruments.batch(symbols)

fields = ["open","high","low","close","volume","amount"]
frames = []
for symbol in symbols:
    raw = bars.get(symbol)
    if raw is None or raw.empty:
        raise ValueError(symbol+"缺失，先核对再提交入库事务")
    if "symbol" in raw and not raw["symbol"].eq(symbol).all():
        raise ValueError("字典代码与行代码冲突")
    d = raw[["trade_date"]+fields].copy()
    dates = pd.to_datetime(d["trade_date"],errors="raise")
    if dates.isna().any() or dates.duplicated().any():
        raise ValueError("缺失或重复交易日期")
    d["trade_date"] = dates.dt.strftime("%Y-%m-%d")
    for name in fields:
        d[name] = pd.to_numeric(d[name],errors="raise")
    if not np.isfinite(d[fields].to_numpy()).all():
        raise ValueError("非有限数值")
    if (d[["open","high","low","close"]] <= 0).any().any() or (d[["volume","amount"]] < 0).any().any():
        raise ValueError("价格或量额范围异常")
    if ((d["high"] < d[["open","close"]].max(axis=1)) | (d["low"] > d[["open","close"]].min(axis=1))).any():
        raise ValueError("OHLC关系错误")
    d.insert(0,"symbol",symbol)
    frames.append(d)
if not frames:
    raise ValueError("没有可入库日线")
daily = pd.concat(frames,ignore_index=True)

# 因子与元数据的真实返回形状先审计，不猜测嵌套字段。
print(daily.shape, type(ex).__name__, list(ex.columns) if hasattr(ex,"columns") else None)
print("metadata type:",type(meta).__name__)
run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
snapshot = Path("market-snapshots")/run_id
snapshot.mkdir(parents=True,exist_ok=False)
daily.to_json(snapshot/"daily-none.json",orient="records",force_ascii=False)
if hasattr(ex,"to_json"):
    (snapshot/"ex-factor-response.json").write_text(ex.to_json(orient="records",force_ascii=False))
else:
    (snapshot/"ex-factor-response.json").write_text(json.dumps(ex,ensure_ascii=False,default=str))
(snapshot/"instrument-response.json").write_text(json.dumps(meta,ensure_ascii=False,default=str))
(snapshot/"manifest.json").write_text(json.dumps({"run_id":run_id,"adjust":"none",
    "period":"1d","count":250,"symbols":symbols,
    "sdk_version":importlib.metadata.version("quantdash"),"field_contract":"保留当次接口定义与单位"},ensure_ascii=False))

upsert = """INSERT INTO daily_bar
 (symbol,trade_date,open,high,low,close,volume,amount) VALUES (?,?,?,?,?,?,?,?)
 ON CONFLICT(symbol,trade_date) DO UPDATE SET open=excluded.open,
 high=excluded.high,low=excluded.low,close=excluded.close,
 volume=excluded.volume,amount=excluded.amount"""
with sqlite3.connect("market.sqlite") as con:
    con.executescript(schema)
    con.executemany(upsert,daily[["symbol","trade_date"]+fields].itertuples(index=False,name=None))
# ex_factor/instrument先保留原始响应；字段确认后再映射payload_json并独立事务入表。
```

SDK的batch返回代码到DataFrame的字典，不应假定每个表内一定带symbol；代码从字典键注入，并检查已有列是否冲突。整个批次通过验证后再写daily_bar，重复运行同一键会更新，不新增重复行。

示例为因子与元数据建了容器表并冻结响应，但没有猜测其实际嵌套字段后强行写入。必须查看当次真实形状、确认事件和ext语义，再编写对应映射事务；这一步尚未在本文执行。快照也应有备份、访问控制及校验清单，不能只依赖同一块磁盘上的目录。

## 4. 幂等不等于保留历史，复现需要更多条件

upsert得到的是每个键的最新状态，被修订的旧数值会被覆盖。独立快照用于保存每次观测，正式系统还可增加批次哈希和入库版本表，记录来源、取数时间、SDK版本、复权基准与因子版本。当前元数据中的股本、涨跌停或上市状态不能直接代表历史日当时可知信息。

价格复权可在查询或计算阶段按已冻结口径生成，不把最新前复权价写死成唯一历史真相。但事件因子不是可随手累乘的累计价格调整系数，未经完整算法与字段契约不能用“原始价×因子”重建。

停牌的零量或缺行要与漏数区分，分析前按真实交易日历和状态对齐，不自动向前填价制造可交易样本。个人单机读多写少可从SQLite起步；并发写、多用户和规模需求更高时再评估PostgreSQL，不能只凭工具名保证性能。

## 5. 常见问题（FAQ）

**Q：1. 库里究竟存哪种价格？**

**A：** 优先保留adjust="none"及其抓取批次，分析层另外生成所需复权口径；也可以缓存派生价，但须绑定版本。仅有当前原始价和参数不保证过去结果能完整复现。

**Q：2. SQLite与PostgreSQL怎样选择？**

**A：** 按读写并发、数据量、部署与备份需求选择。SQLite适合单机起步但并发写受约束，PostgreSQL支持更丰富并发和分区；两者都需要明确主键、事务和版本设计。

**Q：3. 能直接由行情SDK得到财务因子吗？**

**A：** 本文材料只支持行情、事件和标的元数据，不将其扩展成财务或另类能力。财务需专门来源与授权，保存公告可知时间及修订，不能仅按报告期回填历史。

## 6. 小结

日线唯一键解决重复，事务解决批次一致性，版本快照解决观测历史，它们互不替代。先明确数据契约，再逐步补事件和元数据映射，才能让本地库从行情存储成长为可审查的因子输入。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
