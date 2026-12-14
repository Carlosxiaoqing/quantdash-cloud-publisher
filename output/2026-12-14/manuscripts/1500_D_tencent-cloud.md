# Python本地行情库：批量灌数、Parquet与SQLite及增量补漏

**一句话回答：** 先取得当前代码池并分批下载不复权历史，再存为Parquet或SQLite；日常更新通过重叠窗口合并去重。但“每天取最近5根”只是一个补尾模板，离线超过窗口就会漏数，不能当成完整增量算法。

## 1. 本地库解决重复取数，不替代数据质量检查

研究经常重复读取同一历史，落地可以减少网络请求、保存输入并支持离线分析。首次灌数、更新游标、返回对账与数据版本应一起设计，否则一个下载完成提示不证明本地历史连续。

示例依赖quantdash和pandas，Parquet还需pyarrow，SQLite由Python标准库提供。代码中的目录和数据库只是文章示例，本文未运行取数、写入行情库或创建任何外部定时任务。

## 2. 获取代码，再按200只分块下载

```python
from quantdash import QuantDash
qd = QuantDash()

quotes = qd.quotes.get(universes=["CN_Stock"], to_dataframe=True)
symbols = quotes["symbol"].tolist()
print(f"全 A 标的数: {len(symbols)}")
```

当前CN_Stock不是完整历史上市退市清单。需要历史股票池时应另外处理成分与退市缺失。初始化从QUANTDASH_API_KEY读取凭据，当前股票池权限以实际账户为准。

```python
# 每批取 200 只，避免单次请求过大
def chunk(lst, size):
    for i in range(0, len(lst), size):
        yield lst[i:i + size]

all_klines = {}
for batch in chunk(symbols, 200):
    dfs = qd.klines.batch(batch, period="1d", count=500,
                          adjust="none", to_dataframe=True, show_progress=True)
    all_klines.update(dfs)

print(f"已下载 {len(all_klines)} 只标的的历史数据")
```

`count=500`是每证券取数根数，不等于从上市至今全历史。应比较请求名单与实际返回，并记录空表、失败项和最早最晚日期。示例把数据全部放在all_klines字典，样本很大时内存会增长，可逐批持久化并记录检查点，避免失败后全盘重来。

保存adjust="none"使价格口径不与某个复权锚点绑定，但原始数据也可能因供应商纠错而改变。留存取数时点与修正版本，比声称“原始价永不变”更符合审计要求。

## 3. Parquet：按证券文件或合并横截面

```python
import os
import pandas as pd

os.makedirs("data/daily", exist_ok=True)
for sym, df in all_klines.items():
    df.to_parquet(f"data/daily/{sym}.parquet", index=False)
```

```python
big = pd.concat(all_klines.values(), ignore_index=True)
big.to_parquet("data/all_daily.parquet", index=False)
```

按证券存储便于读单股，合并大表便于截面筛选。合并前要检查每张表有正确symbol列，不依赖字典键自动出现在数据中。无成功返回时不直接concat空列表。生产写入可以先写临时文件再原子替换，保留旧版本，避免中断留下半文件。

## 4. SQLite：建索引不等于主键去重

```python
import sqlite3
import pandas as pd

conn = sqlite3.connect("market.db")
big = pd.concat(all_klines.values(), ignore_index=True)
big.to_sql("daily_kline", conn, if_exists="replace", index=False)
conn.execute("CREATE INDEX IF NOT EXISTS idx_sym_date ON daily_kline(symbol, trade_date)")
conn.commit()
conn.close()
```

这段是首次全量重建示例，`if_exists="replace"`会重建表，不能每次增量都照用。普通索引只加速查询，不阻止重复记录；正式增量应为symbol、trade_date（以及周期、版本等需要的键）定义唯一约束，并在事务中按规则更新或保留修正版本。

## 5. 最近5根合并只是补尾模板

```python
import pandas as pd
from datetime import datetime
def incremental_update(symbols, data_dir="data/daily"):
    qd = QuantDash()
    for batch in chunk(symbols, 200):
        # 只取最近 5 根，足够覆盖节假日/停牌造成的空档
        dfs = qd.klines.batch(batch, period="1d", count=5,
                              adjust="none", to_dataframe=True)
        for sym, new in dfs.items():
            path = f"{data_dir}/{sym}.parquet"
            try:
                old = pd.read_parquet(path)
                merged = pd.concat([old, new], ignore_index=True)
                merged = merged.drop_duplicates(subset=["trade_date"], keep="last")
                merged = merged.sort_values("trade_date")
            except FileNotFoundError:
                merged = new
            merged.to_parquet(path, index=False)
    print(f"增量更新完成 @ {datetime.now():%Y-%m-%d %H:%M}")
```

按trade_date去重仅在每个文件固定一个symbol和周期的前提下合适。keep="last"让同日期新返回覆盖旧行，适用于选定版本策略，但不自动保留审计历史；更正值还应写变更日志。缺少目录要先创建，文件不存在时直接存最近5根也不等于已完成该证券首次灌库。

更关键的是窗口覆盖：停牌期间没有新K线，不代表长时间未运行后5根就能补齐所有空档。应读每证券最后成功日期，使用已核验的时间边界或分段请求向后补齐，并验证中间区间与预期交易日是否完整。失败证券不能推进全局游标，也不能把“部分返回”当作全批成功。

权限与限频错误需要分别处理。SDK的429退避和分批能力不能代替配额规划，max_workers/batch_size应按实际限制设置；某次历史消息中的10/min不是所有账户的统一当前额度。记录重试次数、失败清单和下次可继续的检查点。

## 6. 调度、除权事件与本地读取

以下只展示传统cron表达式的含义，不在本次操作中安装或执行。周一到周五不等于交易日，节假日、半日交易和收盘数据延迟都需在更新器中确认；还应明确服务器时区。

```text
0 16 * * 1-5 cd /path/to/project && uv run python update.py >> update.log 2>&1
```

价格之外另存事件比率和数据版本：

```python
factors = qd.klines.ex_factors(symbols[:200], to_dataframe=True)
factors.to_parquet("data/ex_factors.parquet", index=False)
```

这段只下载前200只的事件，不可误称全市场因子齐备。单次事件因子与累计因子不同；以前复权到锚点T为例，对日期t的原始价除以满足t<事件日<=T的单次比率连乘积，不能笼统写成“直接乘某个因子”适用所有口径。

```python
import pandas as pd

df = pd.read_parquet("data/daily/600519.SH.parquet")
df = df.sort_values("trade_date")
```

本地读取前可核对文件版本、更新时间及覆盖范围，历史重算使用固定输入版本。volume和amount保留各自语义，不按价格公式随意复权。

## 7. FAQ

**Q：1. 下载一次全A需要多久？**

**A：** 取决于证券数、历史长度、返回规模、网络与配额；进度只能显示运行情况，不保证固定耗时。用分批检查点和失败对账，比承诺“很快完成”更可靠。

**Q：2. 为什么选择存不复权价？**

**A：** 可以避免把数据绑定到某一当前前复权锚点，再由事件因子重建所需口径。但原始数据与事件仍须版本化，不能保证永远不更正。

**Q：3. 停牌证券用最近5根就够了吗？**

**A：** 停牌没有新观测时可不追加，但长期离线后的缺口可能远超5根。应按最后成功日期分段补齐并核查完整性，不能把短窗口去重当成通用补漏保证。

**Q：4. 应该选Parquet还是SQLite？**

**A：** 按证券读取与批量列式分析适合Parquet，灵活SQL查询适合SQLite。可以并存，但主键、事务、更新游标及版本策略必须一致，不能让两份库静默分叉。

## 8. 小结

本地库的可靠性来自首次覆盖、增量边界、幂等键、失败重试和版本审计。批量接口解决请求组织，Parquet或SQLite解决存取，完整性仍需由更新流程逐项证明。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
