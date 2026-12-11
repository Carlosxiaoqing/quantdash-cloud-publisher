# 本地量化数据库为什么会越用越难复现？从原始价、事件和时间版本说起

**一句话回答：**问题通常不只是选SQLite还是PostgreSQL。若价格、复权基准和当前元数据不断覆盖历史，即使主键正确也无法说明过去看到了什么；需要把原始日线、除权事件、元数据与观测批次分开保存。

## 1. 先问数据库要回答哪一种“历史”

行情日的历史与当时可获取的数据版本不是一回事。一条过去的日线可能后来被修订，前复权历史可能随着新公司行动变化，股本等元数据也可能更新。如果只保留最新一份，下一次回测不一致时很难定位原因。

长表适合增量和按代码分组，分析时可以再pivot成宽表。symbol与trade_date确保一根日线一个键，但并不保存修订前的值；这就是为什么联合主键和版本快照必须同时考虑。

## 2. 三张核心表，以及基本面为什么要另外建

| 层次 | 建议保存 | 不应默默假定 |
| --- | --- | --- |
| daily_bar | 不复权OHLCV与amount | 最新值永远等于当时值 |
| ex_factor | 事件原始记录和含义 | 每个记录就是累计乘法系数 |
| instrument | 标的元数据原始响应 | 当前字段天然适用于所有历史日期 |
| fundamental | 独立来源的财报与可知时间 | report_date就是市场已经知道的日期 |

输入范围中的QuantDash是行情底座，包含原始价、事件和标的资料；本文不将其描述成财务或另类数据服务。基本面可另接经过授权的Tushare、Wind等来源，并明确公告时点、入库可用时间及修订，避免事后数据提前出现在历史横截面。

## 3. 用SQLite把键和日线写入路径写完整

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

这里按字典键恢复symbol，避免以为batch一定返回一个大表或每张小表都含代码列。数据通过日期、数值和OHLC关系检查才进入事务；缺一只时先停止这次示例的日线入库，而不是把不完整批次写成全量完成。

事件与元数据先留原始响应，容器表不代表字段映射已验证。实际解析需核对当次字段、ext层次和同日多事件可能性，本文没有虚构这部分已经运行。SQL位于Python字符串内，示例不会被本次写作执行。

## 4. 为什么有upsert仍然需要快照

ON CONFLICT能让同一键重跑不增加重复，但它仍然会用新值覆盖旧值。独立批次目录留存价格、因子和元数据响应，连同SDK版本和取数范围，才能帮助比较修订；正式系统还需哈希、备份和恢复流程。

索引支持按日查询，却不等于按日分区。SQLite日期可用统一ISO字符串，PostgreSQL可以采用DATE和按需分区设计；实际量额类型、精度和单位应按真实字段契约确定，不能因为示例写了REAL就忽略精度要求。

把最新复权价格当唯一价格底座，会隐藏基准变化。保留不复权输入更便于审计，但“原始价+当前事件+同adjust重取”仍不是复现保证；需要冻结事件版本及派生规则。停牌缺行也不能靠无条件填价解决，是否可交易要有独立状态信息。

## 5. 常见问题（FAQ）

**Q：1. 前复权是不是完全不能入库？**

**A：** 可以作为带版本的派生缓存，但不宜覆盖唯一原始历史。保留不复权观测、事件版本和处理规则，才能解释为何某次前复权结果与另一次不同。

**Q：2. 个人电脑一定只能用SQLite吗？**

**A：** 不一定，应看并发写、运维和数据规模。SQLite适合轻量起步，PostgreSQL更适合有较多并发与服务需求的场景；主键、备份和可追溯性都不会由数据库品牌自动解决。

**Q：3. 行情表能否直接扩展为财务研究？**

**A：** 需要单独的财务数据来源和授权，还要存市场当时可知的发布时间及修订。不能把报告期字段当公告日，也不能由行情SDK的名称推测它提供未说明能力。

## 6. 小结

数据库是否便于研究，取决于能否追踪一个结果用了哪一份输入。长表、主键和upsert解决组织与重复，观测快照和点时信息解决历史解释；先把这些边界划清，再谈更多因子和更大规模。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
