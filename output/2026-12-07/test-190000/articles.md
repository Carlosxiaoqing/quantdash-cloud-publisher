# QuantDash 2026-12-07 文章合稿

时区：Asia/Shanghai；共11篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · test-190000

<!-- article:2026-12-07_test-190000_A_csdn -->
#### CSDN

来源：Sheet2 第38行｜用 DuckDB 存查 A 股 K 线：零服务、SQL 直接分析

标题：用 DuckDB 存查 A 股 K 线：从 DataFrame 到 SQL 窗口分析

摘要：以完整代码演示后复权 K 线注册、建表、聚合、过滤、MA5 与 Parquet 导出，说明窗口预热、增量写入、成交单位与数据库选型边界。

正文：

**一句话回答：** DuckDB 可以嵌入 Python 进程，把 QuantDash 返回的 K 线 DataFrame 注册成视图，再复制为表，完成聚合、筛选、MA5 窗口计算和 Parquet 导出。它不需要单独部署数据库服务；适合单机研究中的分析查询，但数据是否持久、复权口径是否一致、窗口如何排序，仍要明确处理。

##### 1. 为什么给行情分析加一层 SQL

研究日线数据时，CSV 容易丢失字段类型，Parquet 虽便于压缩归档，却还需要查询工具；为了几条聚合语句就部署 PostgreSQL 或 ClickHouse，又会引入服务维护。DuckDB 提供了另一种组合：Python 负责获取行情，嵌入式数据库负责分析，两者在同一进程里衔接。

这种方式适合检查一段行情的行数、均值、最高价，或者按日期计算窗口指标。DuckDB 使用列式、向量化的分析执行方式，但“适合分析”不等于任何数据量下都更快。只有几十行时，数据转换和启动开销可能比计算本身更显眼，应该依据自己的工作负载选择。

本文把数据获取与存储计算分开：QuantDash 提供行情输入，DuckDB 执行 SQL。数据库是第三方库，其具体接口与支持范围以所用版本的官方说明为准。

##### 2. 获取后复权日线并建立分析表

安装所需依赖，在运行环境中配置自己的凭据。下列值只是占位符，不应写入共享脚本或提交仓库。

```bash
pip install quantdash duckdb pandas
export QUANTDASH_API_KEY="your-api-key"
```

取 `600519.SH` 的 60 根日线，保持 `period="1d"`、`adjust="backward"` 和 DataFrame 返回方式：

```python
import duckdb
from quantdash import QuantDash

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=60,
    adjust="backward", to_dataframe=True,
)
con = duckdb.connect(":memory:")
con.register("k", df)
con.execute("CREATE TABLE klines AS SELECT * FROM k")
```

这里有两个不同动作。`register("k", df)` 让查询能够读取 Python 中的 DataFrame；`CREATE TABLE ... AS SELECT` 则把当时的数据复制成 `klines` 表。后续修改 `df`，不能据此假定已经复制的表也会更新。

`:memory:` 表示内存数据库，并没有产生持久化数据库文件。若希望下次进程还能读取，可把连接改成 `duckdb.connect("quant.duckdb")`。文件库再次运行时，已有同名表会影响 `CREATE TABLE`；示例是首次建表流程，增量写入应另外设计键和去重方式，不能把建表脚本当作通用同步器。

##### 3. 用聚合与子查询核对数据

先确认样本规模，再看统计量。把行数与价格一起输出，能够避免只关注均价却忽略实际返回数量。

```python
stats = con.execute("""
    SELECT count(*) AS n,
           round(avg(close), 2) AS avg_close,
           max(high) AS max_high
    FROM klines
""").fetchone()
print(stats)

above_mean = con.execute("""
    SELECT count(*) FROM klines
    WHERE close > (SELECT avg(close) FROM klines)
""").fetchone()[0]
print(above_mean)
```

在一组历史示例数据下，输出曾为 `(60, 10015.36, 11350.94)`，高于样本收盘均值的交易日数为 `27`。这些数字用于解释返回结果的位置，不是当前价格，也不是承诺再次请求会得到同样结果。滚动的最近 60 根数据、数据修订或获取日期变化，都可能改变统计量。

第二条语句比较的是每个交易日的收盘价与整段样本均价。它是描述统计，不是“当天已知均价”的交易信号：样本后面的数据参与了总均值，不能直接拿它做无前视偏差的历史入场条件。

##### 4. 按交易日期计算 SQL 版 MA5

移动均线需要定义顺序和窗口长度。下面以交易日期为序，取当前行和前面四行的收盘价均值：

```python
rows = con.execute("""
    SELECT trade_date, close,
           round(avg(close) OVER (
               ORDER BY trade_date
               ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
           ), 2) AS ma5
    FROM klines
    ORDER BY trade_date
""").fetchall()
print(rows[-5:])
```

`ROWS BETWEEN 4 PRECEDING AND CURRENT ROW` 指五条观测记录，不是五个自然日。节假日不会自动变成额外行情行。最前面的四行只有不足五个观测，SQL 的 `avg` 会按当时可用记录计算；如果要与 pandas 默认要求满五个样本的 `rolling(5)` 对照，应额外限制窗口有效计数，或在比较时排除这些预热行。

多标的长表还要按 `symbol` 分区，使用 `PARTITION BY symbol ORDER BY trade_date`，否则窗口可能把不同证券混算。单标的示例不需要该分区，但扩展时不能只加一个代码列而忽略窗口定义。

##### 5. 导出 Parquet 与持久化的选择

查询之后，可以把分析表写成 Parquet，供后续工具读取：

```python
con.execute("COPY klines TO 'k600519.parquet' (FORMAT parquet)")
file_count = con.execute(
    "SELECT count(*) FROM 'k600519.parquet'"
).fetchone()[0]
print(file_count)
con.close()
```

DuckDB 也能查询 `SELECT * FROM 'data/*.parquet'` 这样的文件集合。文件名通配符解决的是读入多文件，不能自动保证不同文件没有重复交易日。分区、证券代码、复权口径和日期范围，应在归档时一并记录。

| 方案 | 主要用途 | 需要另外设计的部分 |
| --- | --- | --- |
| DuckDB | 交互式 SQL、聚合与窗口研究 | 文件库或内存库的选择，写入和查询边界 |
| Parquet | 列式文件归档、跨分析工具读取 | 分区规则、去重、数据版本记录 |
| SQLite | 带复合键的本地增量行情库 | 主键、事务和冲突更新策略 |

DuckDB 本身也支持多种写入与约束功能，不能简单理解成“不支持更新”。这里的分工是工程选择：若已有 SQLite 的复合主键与增量同步流程，可以继续保留；分析层再读入 DuckDB，不必为了运行 SQL 重建整条入库链路。

##### 6. 入库前后需要统一的口径

- **复权：** 示例使用后复权 `backward`。不同方向或不同数据版本的价格不能无说明混进同一列；后复权也不意味着供应方永远不会修订历史数据。
- **排序：** 窗口分析必须显式按 `trade_date` 排序，多证券场景还要分区。
- **持久化：** 内存连接结束后数据消失，持久保存要选择文件数据库或导出文件。
- **幂等性：** 再次导入同一证券、同一交易日时，应先确定替换、忽略还是保留版本，不能依靠表名避免重复。
- **成交字段：** 按这里的数据口径，`volume` 单位为手，`amount` 主要针对 A 股；美港股 `amount=0` 时不能据此推断该市场当天没有成交。

数据库能执行合法 SQL，不代表查询已经有业务上正确的时间和单位口径。这些约束应随表一起记录，而不是仅留在调用者记忆中。

##### 7. FAQ

**Q：1. DuckDB 与 SQLite，行情库应该选谁？**

**A：** 主要工作是研究中临时筛选、聚合、窗口计算，DuckDB 很方便；主要工作是按证券和交易日维护幂等增量记录，可优先沿用 SQLite 的复合键与事务方案。二者也能分工，不需要强行只保留一个。

**Q：2. 多个 Parquet 能否直接一起查？**

**A：** 可以通过文件通配符读取，例如 `SELECT * FROM 'data/*.parquet'`。使用前要确认字段类型一致、证券标识明确，并处理文件之间重复或重叠的数据区间。

**Q：3. 多只股票应该建立多张表吗？**

**A：** 可用 `klines.batch` 获取多标的，把每份结果补上 `symbol` 再拼成长表。聚合时 `GROUP BY symbol`，窗口时按 `symbol` 分区，避免混合证券的价格序列；是否分表取决于数据管理需求。

**Q：4. 运行这些示例涉及怎样的权限条件？**

**A：** DuckDB 与行情服务的权限是两件事。行情请求需要有效 API Key，实际可取的历史范围、数量和批量额度以当前账号授权及官方说明为准，不能由代码中的 `count` 值推定已经拥有访问权限。

##### 8. 小结

这条分析路径的关键是明确每一层负责什么：行情接口提供带统一口径的 K 线，DataFrame 作为 Python 与数据库之间的输入，DuckDB 负责 SQL 查询，数据库文件或 Parquet 负责保存结果。把窗口顺序、预热样本、重复写入与成交单位处理清楚后，聚合结果才有可解释性。是否采用更复杂的数据库服务，应由数据规模和并发需求决定。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-07_test-190000_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第38行｜如何用 Python 计算滚动 Beta（时变 Beta）？

标题：用 pandas 计算滚动 Beta：对齐交易日、选择窗口与批量比较

摘要：完整计算 60 日与 120 日滚动 Beta，解释协方差、交易日及收益区间对齐、零方差、静态对照和多标的批量估计的适用边界。

正文：

**一句话回答：** 滚动 Beta 在每个历史窗口里计算“个股收益与基准收益的协方差 ÷ 基准收益方差”，得到随时间变化的敏感度序列。用 QuantDash 取个股与沪深300日线，按交易日期对齐并统一收益计算口径，再用 pandas 的 `rolling().cov()` 和 `rolling().var()` 即可实现；关键在样本、缺失值和基准选择。

##### 1. 为什么一个静态 Beta 不够用

整段区间得到 Beta 为 1.1，并不能说明区间内始终保持同一种风险暴露。若前半段约 0.8、后半段约 1.5，一个全样本数字会把这种变化压在一起。这里的数值是说明统计现象的示意，并不代表某只股票的新测量结果。

静态 Beta 回答的是“整个样本期里相对基准如何联动”，滚动 Beta 回答的是“截至每个观察时点，最近一段数据呈现怎样的联动”。后者可用于风险观察和对冲参数研究，但不是未来涨跌预测，也不是对下一期敏感度的保证。

设个股收益为 `r_s`，基准收益为 `r_m`，窗口为 `w`，则：

`Beta_t = Cov(r_s, r_m，最近 w 个有效样本) / Var(r_m，最近 w 个有效样本)`。

Beta 大于 1 表示对基准收益变动的估计敏感度较高，不能直接等同于“总波动一定比大盘更大”；总风险还包括与基准无关的部分。负 Beta 则表示该样本窗口里估计为反向联动。

##### 2. 先取价格，再对齐共同交易日

准备依赖，以环境变量提供真实凭据。此处不执行联网请求，也不写入任何实际密钥：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

以 `600519.SH` 为个股、`000300.SH` 为沪深300基准，获取 500 根前复权日线：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()

def close_series(symbol, count=500):
    k = qd.klines.get(
        symbol, period="1d", count=count,
        adjust="forward", to_dataframe=True,
    )
    return k.sort_values("trade_date").set_index("trade_date")["close"]

stock = close_series("600519.SH")
index = close_series("000300.SH")
prices = pd.DataFrame({"stock": stock, "index": index}).dropna()
ret = prices.pct_change(fill_method=None).dropna()
```

先按交易日期建立索引，再用 `dropna()` 保留共同可比的价格日期，可以避免简单按行号拼接造成错位。这里先对齐价格再计算收益，若个股中间停牌，形成的可能是跨多个市场交易日的区间收益；它与逐日收益后再筛共同日期并不天然等价。实际使用时应明确停牌处理，并核对两条收益对应的起止日期。

不要为了让表格看起来完整而用未来值填补缺失价格。指数与股票也要采用一致的获取和收益定义；指数没有个股那样的除权事件，统一调用参数并不能替代对数据含义的核查。

##### 3. 计算 60 日和 120 日滚动 Beta

pandas 的协方差与方差应使用相同窗口和有效样本要求。基准方差为零时，比值没有定义，不能让无穷值混进结果：

```python
def rolling_beta(r_stock, r_index, window=60):
    pair = pd.concat(
        [r_stock.rename("stock"), r_index.rename("index")], axis=1
    ).dropna()
    cov = pair["stock"].rolling(window, min_periods=window).cov(pair["index"])
    var = pair["index"].rolling(window, min_periods=window).var()
    return cov.div(var.where(var.ne(0)))

ret["beta60"] = rolling_beta(ret["stock"], ret["index"], 60)
ret["beta120"] = rolling_beta(ret["stock"], ret["index"], 120)
print(ret[["beta60", "beta120"]].tail(5).to_string())
```

`min_periods=window` 明确要求完整窗口，头部的 NaN 是预热阶段，不是程序失败。样本请求数量应明显大于窗口长度，且还要考虑收益差分损失的一行及缺失交易日，不能认为取 60 根价格就足以产生一条 60 日收益窗口结果。

| 字段或参数 | 含义 | 阅读方式 |
| --- | --- | --- |
| `window` | 参与估计的有效样本数 | 60 约为三个月交易日，120 约半年，250 约一年 |
| `beta60` | 60 个样本下的收益敏感度估计 | 变化较快，也更容易受短期样本扰动 |
| `beta120` | 120 个样本下的敏感度估计 | 相对平滑，但反映变化通常更滞后 |
| Beta 上升或下降 | 对所选基准的联动估计变化 | 必须结合基准和估计区间解释 |

窗口短不自动意味着更适合交易，窗口长也不意味着“更准确”。应根据风险评估用途比较多个窗口，并观察结果是否稳定。

##### 4. 与静态值放在一起看

滚动序列可以提供最近值、区间极值和均值；全样本 Beta 则作为另一种区间摘要。注意滚动 Beta 的均值一般不等于全样本 Beta，因为两者计算方式与样本权重不同。

```python
b = ret["beta60"].dropna()
if b.empty:
    print("有效样本不足，尚不能计算 Beta60")
else:
    print(
        f"最近Beta60={b.iloc[-1]:.2f} | "
        f"区间[min={b.min():.2f}, max={b.max():.2f}, 均值={b.mean():.2f}]"
    )

market_var = ret["index"].var()
static_beta = (
    ret["stock"].cov(ret["index"]) / market_var
    if pd.notna(market_var) and market_var != 0 else float("nan")
)
print(f"静态全样本Beta={static_beta:.2f}")
```

输出时最好同时保留日期和样本覆盖，而不是只抄最后一个数字。若最后一条行情尚未收盘，其计算结果可能随着行情更新改变，不能与已完成日线的历史估计无说明混用。

##### 5. 批量计算多只股票时，保持相同的收益区间

需要比较多个标的时，可以批量取数，但每个标的仍要与同一基准做日期对齐。为保持与单只计算一致，下面同样先对齐价格再计算收益：

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ"]
data = qd.klines.batch(
    codes, period="1d", count=500,
    adjust="forward", to_dataframe=True,
)
rows = []
for symbol, k in data.items():
    close = k.sort_values("trade_date").set_index("trade_date")["close"]
    aligned = pd.DataFrame({"s": close, "i": index}).dropna()
    returns = aligned.pct_change(fill_method=None).dropna()
    beta = rolling_beta(returns["s"], returns["i"], 60).dropna()
    rows.append({
        "symbol": symbol,
        "trade_date": beta.index[-1] if not beta.empty else None,
        "beta60": round(float(beta.iloc[-1]), 2) if not beta.empty else None,
    })
print(pd.DataFrame(rows).to_string(index=False))
```

保留结果日期尤其重要。某只股票的最近有效日期更早时，它的“最近 Beta”与其他股票可能不是同一天；只有统一截至日期和样本处理，横向比较才有明确含义。请求成功与样本足够也需要分别检查，批量调用不能消除停牌和缺数问题。

##### 6. 实际解释时的几个边界

基准要符合任务。大盘股研究常用沪深300 `000300.SH`，中小盘也可考虑中证500 `000905.SH` 或相应板块基准；换一个指数就改变了所问的风险暴露问题。

复权口径与价格数据版本需要留档。这里沿用前复权收益示例，但要复现历史估计，应保存本次价格快照、获取日期和参数，不能只记住 `forward` 一个字符串。

Beta 不负责解释所有风险。个股事件、行业变化和残差波动都可能影响总风险；一个较低 Beta 并不等于低风险投资。它更适合作为风险描述的一项输入，而不是独立选股或收益承诺。

##### 7. FAQ

**Q：1. 滚动 Beta 相比静态 Beta，多提供了什么？**

**A：** 静态估计把整个样本压成一个数，滚动估计保留每个窗口的变化路径。二者回答的问题不同，可并排观察，但滚动值不会因此变成未来风险的确定预测。

**Q：2. 60、120、250 日如何选择？**

**A：** 短窗口更快反映样本变化，也更不稳定；长窗口较平滑但有滞后。应结合评估周期和可用样本做多窗口对照，不把某个长度当成通用最优值。

**Q：3. 基准指数可以随便替换吗？**

**A：** 可以计算，但解释必须随之改变。沪深300、中证500或行业指数代表不同收益基准，只有匹配研究对象和风险问题，Beta 才有可比较的意义。

**Q：4. 单只与批量请求有哪些权限要求？**

**A：** 都需要有效 API Key。历史数量、指数覆盖和批量能力以当前账号授权及官方说明为准；样例代码不代表任何固定套餐或额度承诺。

##### 8. 小结

滚动 Beta 的公式很短，可信结果却依赖一整条数据定义：同一基准、统一价格口径、相同收益起止日期、明确预热长度，以及零方差和缺失样本的处理。把这些约束保存下来，再比较 60 日和 120 日序列，才能解释估计的变化，而不是只得到一个会移动的数字。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-07_test-190000_A_zhihu -->
#### 知乎

来源：Sheet2 第38行｜用 DuckDB 存查 A 股 K 线：零服务、SQL 直接分析

标题：只想对行情跑几条 SQL，有必要部署数据库服务吗？

摘要：围绕单机行情研究解释 DuckDB 与 SQLite、Parquet 的分工，完整展示 SQL 调用，并讨论时间排序、持久化、缺失与多标的分析。

正文：

**一句话回答：** 不一定。把 QuantDash 取回的行情 DataFrame 交给嵌入式 DuckDB，就能在 Python 进程里完成 SQL 聚合、过滤与移动窗口查询，也能直接读写 Parquet。不过，零服务只省去了服务部署，复权、窗口顺序、文件持久化和重复数据仍需要自己定义。

##### 1. 先分清楚：要管理行情，还是要分析行情

“存行情”常常包含两种工作。一种是每天追加记录，同一天重新同步也不能多出重复行；另一种是研究时读取一批数据，快速问几个统计问题。前者更关心主键、事务和更新规则，后者更关心筛选、聚合和窗口函数。

如果只是对几个月日线计算均价、挑出高于均值的日期、检查 MA5，没有必要为了 SQL 先搭一套数据库服务。DuckDB 可以直接作为 Python 依赖安装，它与程序在同一个进程里运行，查询 DataFrame 或 Parquet，而不是先把数据上传到一台数据库服务器。

这个定位也解释了它与其他工具的关系。Parquet 是文件格式，DuckDB 是可以读取该格式的分析引擎；SQLite 更常用于维护带复合键的本地增量记录。选哪一个，应从工作方式出发，而不是比较谁的名字更像“专业数据库”。

##### 2. 把一份 K 线交给 DuckDB，需要几步

先准备依赖和自己的运行时凭据。API Key 通过环境变量提供，示例值不是真实密钥。

```bash
pip install quantdash duckdb pandas
export QUANTDASH_API_KEY="your-api-key"
```

下面仍使用 `600519.SH`、60 根日线和后复权口径，不通过变更数据条件制造不同结论：

```python
from quantdash import QuantDash
import duckdb

qd = QuantDash()
prices = qd.klines.get(
    "600519.SH", period="1d", count=60,
    adjust="backward", to_dataframe=True,
)
db = duckdb.connect(":memory:")
db.register("incoming", prices)
db.execute("CREATE TABLE klines AS SELECT * FROM incoming")
```

`register` 提供了从 Python 表访问数据的入口，建表语句保存的是当时读到的内容。不能把“视图能读 DataFrame”与“已经把未来的 DataFrame 变化同步到数据库”混为一谈。

连接 `:memory:` 时，表只存在于本次进程。如果下次还想打开同一份数据库，用 `duckdb.connect("quant.duckdb")` 建立文件连接。相应地，需要管理已有表：首次建表脚本不能不加区分地在同一文件上重复运行，也不应每次都删表来假装完成增量更新。

##### 3. 先回答简单问题，避免统计口径跑偏

可以先问三件事：实际有多少根 K 线，平均收盘价是多少，最高价字段的最大值是多少。把这些放在一条 SQL 中，结果容易对照。

```python
summary = db.execute("""
    SELECT count(*) AS n,
           round(avg(close), 2) AS avg_close,
           max(high) AS highest_high
    FROM klines
""").fetchone()
print(summary)

n_above = db.execute("""
    SELECT count(*) FROM klines
    WHERE close > (SELECT avg(close) FROM klines)
""").fetchone()[0]
print(n_above)
```

一组历史示例曾返回 60 行、平均收盘 `10015.36`、最高价 `11350.94`，其中 27 个交易日的收盘高于全样本收盘均值。这些数字解释的是 SQL 的统计含义，不能当成当前行情，也没有在这里重新做联网测试。

“高于均值的天数”还容易被误读成交易机会计数。它使用整段样本求均值，后来的交易日也参与了计算。因此，这是一项事后描述；若要研究逐日交易条件，必须改成当时可获得的信息集，另行处理信号和执行时间。

##### 4. SQL 的五日均线，为什么可能与 pandas 不一样

先写出窗口定义，再讨论结果：

```python
moving = db.execute("""
    SELECT trade_date, close,
           round(avg(close) OVER (
               ORDER BY trade_date
               ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
           ), 2) AS ma5
    FROM klines ORDER BY trade_date
""").fetchall()
print(moving[-5:])
```

这里是“五条观测”的窗口，不是五个自然日。在开头不足五条数据时，`avg` 会用已有记录求均值；pandas 的 `rolling(5)` 默认往往要满五条才给出结果。要比较两个工具，应该统一最小样本数，不能见到前四行不同就判断某个库算错。

排序也有两个层次。窗口内部的 `ORDER BY trade_date` 决定哪些行属于前四条；最外面的 `ORDER BY` 决定输出展示的顺序。若扩展为多证券长表，应在窗口中再加 `PARTITION BY symbol`，让每只证券有各自的历史序列。

##### 5. 数据该放在数据库文件，还是 Parquet

文件数据库适合保留表结构和反复执行 SQL；Parquet 适合归档后交给不同分析工具。二者不冲突：

```python
db.execute("COPY klines TO 'k600519.parquet' (FORMAT parquet)")
print(db.execute(
    "SELECT count(*) FROM 'k600519.parquet'"
).fetchone())
db.close()
```

如果按日期或证券保存了一批文件，可以用 `SELECT * FROM 'data/*.parquet'` 读取。通配符不会自动识别“同一条行情已经存在”，所以分区设计、重复行处理和复权版本信息，仍属于归档流程的一部分。

| 更常见的任务 | 可优先考虑 | 原因 |
| --- | --- | --- |
| 临时 SQL 分析、窗口研究 | DuckDB | 直接接 DataFrame、Parquet，无须部署服务 |
| 跨工具保存列式数据 | Parquet | 文件交换方便，适合压缩归档 |
| 维护幂等增量行情库 | SQLite | 可围绕复合主键、事务设计更新 |

这不是功能上的绝对排他关系。DuckDB 也有更新与冲突处理能力，SQLite 也能做分析；上表强调的是常见工作分工，不是宣称某个工具只能做一件事。

##### 6. 真正需要提前写下来的边界

第一，使用统一价格口径。这里取的是 `adjust="backward"`，不要把前复权、后复权和不复权的价格混在同一分析表中。要复现历史结果，还需记录取数日期和数据版本，后复权不能替代版本留档。

第二，明确字段单位。按该行情口径，`volume` 是手；`amount` 的有效含义还与市场有关，美港股返回 0 时不能直接理解成没有成交。跨市场 SQL 若不区分这一点，会得到看似整齐却失真的统计。

第三，给持久化和重复写入定规则。内存数据库关闭就消失；文件库反复导入则可能遇到同名表或重复记录。研究演示中的 `CREATE TABLE` 负责首次建立分析输入，不能替代生产同步脚本。

第四，尊重工具层次。DuckDB 是第三方查询引擎，QuantDash 是数据获取端。查询慢、字段缺失、授权失败分别属于不同环节，排查时应先判断问题发生在哪里。

##### 7. FAQ

**Q：1. 我已经用 SQLite，每天入库，还需要换成 DuckDB 吗？**

**A：** 没有必须替换的理由。已有复合键和增量流程可以继续使用。需要更方便的交互式分析时，把数据交给 DuckDB 查询即可，是否迁移应由实际查询和维护成本决定。

**Q：2. 能直接对一批 Parquet 做查询吗？**

**A：** 可以使用文件路径或通配符。要先检查这些文件的字段类型、分区含义和区间重叠，保证拼在一起代表同一个数据口径；读取成功本身不能证明没有重复。

**Q：3. 多标的该怎样组织？**

**A：** 用 `klines.batch` 取回多份数据，合并时保留 `symbol` 列。普通聚合按代码分组，窗口计算按代码分区再按交易日排序，这比把所有收盘价直接连成一列更可靠。

**Q：4. 行情接口的额度由 DuckDB 决定吗？**

**A：** 不由数据库决定。取数需要有效 API Key，历史覆盖和批量权限以当前账号授权为准；数据库只能分析已经成功获取的数据，无法增加行情访问范围。

##### 8. 小结

DuckDB 的价值是让“已经有一份行情表，想用 SQL 看一看”这件事容易落地。先取得明确口径的数据，再注册、建表、查询和保存；同时处理预热窗口、排序、单位和重复写入。这样选工具才是在解决研究问题，而不是为了部署数据库增加额外工作。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · test-190000

<!-- article:2026-12-07_test-190000_B_csdn -->
#### CSDN

来源：Sheet2 第39行｜把 AlphaFeed 封装成 LangChain 工具：让 Agent自己查 A 股行情

标题：把行情接口封装成 LangChain 工具：只读取数、参数校验与结果回传

摘要：用 LangChain 工具封装行情查询，包含完整只读函数、参数校验、直接调用和绑定示意，区分执行循环、结构化结果、请求预算与扩展能力。

正文：

**一句话回答：** 可以用 LangChain 的 `@tool` 把 QuantDash 的 `quotes.get`、`klines.get` 封装成只读工具，通过 `invoke` 检查输入与返回，再交给支持工具调用的模型。模型负责提出查询和解释结果，实际取数、均线或排名等计算由代码完成；API Key 留在环境变量中，工具不获得下单能力。

##### 1. 为什么不把整张行情表放进提示词

把行情手动贴进提示词，容易出现三个问题：资料很快过时，大表占用上下文，模型还可能把不同列或不同日期混在一起。把数据源包装成工具，能够让应用根据当前问题获取所需数据，同时留下参数、时间和执行结果的记录。

工具调用并不保证模型从此不会编造。应用仍需要要求价格结论以工具返回为依据，并在取数失败时明确失败，而不是让模型用记忆补齐。行情来源、工具执行、模型说明应是可分辨的三层。

本文只实现两个小工具：最新价和最近日线收盘。全市场扫描、完整快照与证券元数据作为扩展清单列出，不把“计划封装”说成已经实现的功能。LangChain 是第三方框架，`@tool`、`bind_tools` 与 Agent 执行方式应以实际安装版本为准。

##### 2. 准备运行环境与只读权限

```bash
pip install quantdash langchain-core pandas
export QUANTDASH_API_KEY="your-api-key"
```

应用中用 `QuantDash()` 读取环境变量。真实密钥不要写进工具的 docstring、输入参数、返回字典或异常日志。工具既不打印环境变量，也不负责帮助模型注册账户或获取密钥。

权限要按工具能力划分。以下接口只获取行情，不包含订单、资金操作或写库。即使上层 Agent 提出“买入”，工具集合也没有可执行交易的函数；应用还应拒绝把未知工具名映射为任意 Python 调用。

##### 3. 定义两个带输入检查的工具

工具名称、参数类型和 docstring 会成为模型选择工具的依据，说明中应写清证券后缀、价格口径和数量含义。缺少后缀时直接报错，比在工具里猜测市场更可靠。

```python
from langchain_core.tools import tool
from quantdash import QuantDash

qd = QuantDash()

def check_symbol(symbol):
    value = symbol.strip().upper()
    if "." not in value:
        raise ValueError("symbol 必须包含市场后缀，例如 600519.SH")
    return value

@tool
def get_last_price(symbol: str) -> float:
    """查询最新价。symbol 需含市场后缀，如 600519.SH、AAPL.US、00700.HK。"""
    symbol = check_symbol(symbol)
    rows = qd.quotes.get(symbols=symbol)
    if not rows:
        raise ValueError("该请求未返回行情，不能据此生成价格")
    return float(rows[0]["last_price"])

@tool
def get_daily_closes(symbol: str, count: int = 20) -> list:
    """获取最近 count 根后复权日线收盘价，按交易日升序返回并保留两位小数。"""
    symbol = check_symbol(symbol)
    if isinstance(count, bool) or not isinstance(count, int) or count <= 0:
        raise ValueError("count 必须为正整数")
    df = qd.klines.get(
        symbol, period="1d", count=count,
        adjust="backward", to_dataframe=True,
    ).sort_values("trade_date")
    return [round(float(x), 2) for x in df["close"].tolist()]
```

`count` 默认 20，表示请求的日线根数，不是自然日跨度。返回前显式排序，避免把最新到最旧的序列直接交给趋势计算；两位小数只用于这个小结果的展示，不应无条件用于所有市场的精确价格计算。

最新价工具返回 `float`，收盘工具返回 `list`，都尽量保持短小。若下游需要审计，应另定义包含 `symbol`、行情时间和价格字段的字典工具，而不是悄悄改变现有返回契约。当前两段函数没有包含完整工具循环。

##### 4. 先用 invoke 核查工具，再接模型

无需先启动 Agent，就可以直接调用工具对象检查参数和结果形态：

```python
print(get_last_price.name)
print(get_last_price.invoke({"symbol": "600519.SH"}))
print(get_daily_closes.invoke({"symbol": "600519.SH", "count": 5}))
```

历史示例中，最新价工具曾返回 `1480.0`。这里只把它作为返回类型的说明，不把该值当成当前报价，也不声称本次重新执行过取数。实际调用应查看返回时间，空数据、权限错误和网络超时都必须按真实结果处理。

还应检查工具 schema 是否按当前框架版本生成了预期的参数类型。模型输出的 JSON 参数通过框架验证之后，应用层仍需检查业务范围，例如允许的市场、数量上限和请求预算。类型正确不等于请求一定合规或在权限范围内。

##### 5. 绑定工具与实际执行循环是两件事

下面仅展示如何接收一个已经配置好的模型对象并绑定工具，不创建模型，也不调用任何模型供应商服务：

```python
def bind_quote_tools(llm):
    tools = [get_last_price, get_daily_closes]
    return llm.bind_tools(tools)
```

`bind_tools` 让模型知道可选工具，不代表它已经执行 Python 函数。后续需要由 Agent、AgentExecutor 或应用自己实现的循环读取工具调用，按允许名单执行，再把工具结果与调用标识回传。具体消息类型和接口随 LangChain 及模型适配器版本变化，应分别核查。

应用需要区分三类结果：工具成功返回真实值；工具失败但可报告；工具调用本身未执行。最后一种不能被模型的自然语言解释包装成“查询成功”。如果上层要求回答最新价格，却没有成功的工具结果，应明确暂无可用数据。

##### 6. 扩展工具时，先控制返回规模

| 工具设想 | 数据入口 | 建议返回 | 适合回答的问题 |
| --- | --- | --- | --- |
| `get_last_price(symbol)` | `quotes.get(symbols=...)` | 数字 | 某证券最新价 |
| `get_daily_closes(symbol, count)` | `klines.get(adjust="backward")` | 有序列表 | 近期收盘序列 |
| `get_quote(symbol)` | `quotes.get(symbols=...)` | 小字典 | 价格、涨跌幅等快照字段 |
| `scan_market()` | `quotes.get(universes="CN_Stock")` | 筛选后的摘要 | 指定口径的市场排行 |
| `get_instrument(symbol)` | `instruments.get` | 必要元数据 | 股本、涨跌停或 tick 等字段 |

表中后三项是扩展方向，必须按 SDK 实际字段完成定义、验证后再暴露。全市场结果不要原样塞进提示词：可以在工具内部用 pandas 计算均线、排序或 top10，再返回相关证券和指标，并写清筛选条件。

“工具只取数”的含义是只提供数据访问和确定性计算，不授予交易等动作能力；在工具内部做可复核的计算，正是为了避免让模型口算整张表。计算步骤、空值和单位都应可检查。

##### 7. 频率、数据覆盖与错误边界

Agent 可能反复调用同一个工具，应用需要缓存、限速和去重。历史示例曾讨论约 `10 次/分钟` 的限制，但实际限制以当前接口和账号为准，不能把历史数值写成永久配额。遇到限流应按平台返回等待，不通过换工具名或并发重复请求规避。

docstring 要标注价格口径和单位，返回还需区分最新快照与历史收盘。行情工具不自动提供财务或消息面，这些任务需要另配来源；也不要因为某个工具名叫 `scan_market` 就推断拥有所有市场的整池权限。

密钥和异常信息必须分开处理。只记录排查所需的错误类别、请求参数与脱敏上下文，不向模型回传包含认证头或完整配置的异常转储。只读边界应由应用执行，而不是只写在提示词里。

##### 8. FAQ

**Q：1. 为什么不直接把行情粘贴给模型？**

**A：** 小范围静态解释可以使用已注明日期的数据，但持续查询时，工具更便于按需更新和记录取数过程。它减少手工搬运，不保证每次回答必然正确，仍需核对工具执行结果。

**Q：2. 工具可以彻底防止模型编价格吗？**

**A：** 不能只凭封装作出保证。应要求价格回答引用成功工具结果，计算由代码完成；未返回数据或工具报错时明确失败，不能允许模型补一个“看起来合理”的数值。

**Q：3. 能否把同一个 Agent 接到下单接口？**

**A：** 本文没有交易工具。下单属于另一套交易通道、授权与风控设计，不能通过增加一句指令把只读查询变成自动交易，也不应把行情工具的权限扩展为资金操作。

**Q：4. 这与 MCP 有什么关系？**

**A：** 都涉及把数据能力暴露给应用中的 Agent，但封装层不同：这里用 LangChain 的工具对象，MCP 则有自己的协议和服务交互方式。两者不是同一接口，也不意味着这段装饰器代码已经实现 MCP 服务。

**Q：5. 行情工具涉及哪些使用条件？**

**A：** 需要有效 API Key，并受当前账号的数据范围、批量与频率权限约束。模型和框架的配置也独立存在，代码示例不能证明任何固定套餐、免费额度或服务可用性。

##### 9. 小结

先把最新价与历史收盘封装成输入明确、返回短小的只读工具，直接用 `invoke` 核查，再考虑模型绑定与执行循环。把请求预算、确定性计算、错误处理和调用记录放在应用层，可以让行情结论有可追踪的数据依据；模型只负责提出查询和说明结果，不替代真实取数。

##### 10. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-07_test-190000_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第39行｜如何用 Python 回测布林带突破策略？

标题：回测布林带突破策略：信号移位、开盘收益与费用口径

摘要：完整实现布林带突破、均值回归与买入持有比较，统一下一开盘执行、收益区间和费用口径，解释预热、期末处理与未模拟成交限制。

正文：

**一句话回答：** 布林带突破研究可以用“收盘上穿上轨后做多、收盘跌回中轨下方后离场”的规则，再把收盘信号移到下一交易日开盘执行。用 QuantDash 获取前复权日线，计算 20 日均线与 2 倍标准差的上下轨，在统一开盘收益区间内扣除费用，并与均值回归和买入持有比较，才是一组可解释的回测。

##### 1. 先分清突破与均值回归

跌到下轨下方买入、回到中轨离场，是均值回归假设；向上突破上轨后买入，是趋势延续假设。两者依赖不同的市场行为，不能只看一张上涨图就说某种玩法更有效。

布林带由中轨均线和上下标准差带构成，但带外价格本身不保证继续上涨或马上回归。回测的任务是把规则写清楚，再观察它在给定证券、区间、成本与成交假设下的结果。样本内表现不能代替样本外检验，更不能构成收益承诺。

这里的代码只处理多头或空仓。它没有逐笔撮合，也没有完整模拟 A 股 T+1、涨跌停、停牌与整手成交，因此应定位为规则研究，而不是可以直接复用的交易执行器。

##### 2. 取日线并定义布林带

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

示例沿用 `600519.SH`、500 根前复权日线。排序完成后，再计算所有滚动指标：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=500,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)
N, K = 20, 2
df["mid"] = df["close"].rolling(N).mean()
df["std"] = df["close"].rolling(N).std(ddof=0)
df["upper"] = df["mid"] + K * df["std"]
df["lower"] = df["mid"] - K * df["std"]
```

| 参数或规则 | 定义 | 示例取值 |
| --- | --- | --- |
| `N` | 中轨与标准差窗口 | 20 根日线 |
| `K` | 标准差倍数 | 2 |
| 入场 | 收盘由不高于上轨变为高于上轨 | 趋势突破 |
| 离场 | 收盘跌到中轨下方 | 次日开盘转为空仓 |
| `ddof` | 标准差自由度参数 | 0 |

不同软件可能采用不同标准差定义，应核对 `ddof=0` 或 `1`，不要假定所有软件默认一致。头部不足 20 个样本的指标是预热缺失值，不能用未来的数据填满。

##### 3. 产生收盘信号，下一天才形成仓位

先识别向上穿越上轨：今天收盘大于今天上轨，同时昨天收盘不高于昨天上轨。离场条件是收盘回落到中轨下方。

```python
df["cross_up"] = (
    (df["close"] > df["upper"])
    & (df["close"].shift(1) <= df["upper"].shift(1))
)
df["exit_sig"] = df["close"] < df["mid"]

state = 0
signal = []
for i in range(len(df)):
    if state == 0 and df["cross_up"].iloc[i]:
        state = 1
    elif state == 1 and df["exit_sig"].iloc[i]:
        state = 0
    signal.append(state)
df["signal"] = signal
df["position"] = df["signal"].shift(1).fillna(0)
```

`signal[t]` 是第 t 日收盘后决定的目标状态，`position[t+1]` 才是次日开盘执行后的仓位。信号移位是必要条件，但并非只写一个 `shift(1)` 就自动排除了所有时间问题：收益区间、基准、费用与样本末尾也必须对应。

此示例假设下一日开盘能够按开盘价买卖。涨停无法买入、跌停无法卖出、T+1 卖出限制和成交滑点没有在这一步解决，需要更细的成交模型。

##### 4. 让仓位、收益与手续费落在同一条时间轴上

若 `position[t]` 是 t 日开盘执行后的状态，它对应的是 `open[t]` 到 `open[t+1]` 的收益。最后一行没有下一次开盘，不能用最后一个收盘信号假造一次持有期。

下面把无下一开盘的行排除，并在观察区间终点按最后一次可用开盘清仓。成本采用每次单边仓位变化 `FEE=0.0013` 的简化近似，买入和卖出都计费。

```python
FEE = 0.0013
open_ret = df["open"].shift(-1).div(df["open"]).sub(1)
valid = open_ret.notna() & df["mid"].notna()
returns = open_ret.loc[valid]
if returns.empty:
    raise ValueError("没有足够的有效回测区间")

def evaluate(position):
    pos = position.loc[returns.index].astype(float)
    trades = pos.diff().abs()
    trades.iloc[0] = abs(pos.iloc[0])
    net = pos * returns - trades * FEE
    # 最后一个有效区间结束时清仓，费用计入末期。
    net.iloc[-1] -= abs(pos.iloc[-1]) * FEE
    equity = (1 + net).cumprod()
    starts = pos.diff().fillna(pos.iloc[0]).gt(0)
    return equity, int(starts.sum()), float(trades.sum() + abs(pos.iloc[-1]))

breakout_eq, entries, turnover = evaluate(df["position"])
df.loc[breakout_eq.index, "equity"] = breakout_eq
```

这仍是按权重收益扣费的简化模型，不是包含现金、股数与佣金最低收费的账户账本。实际费率应由使用者的成本条件确定，这里的 `0.0013` 是示例参数，不是任何券商费率声明。

##### 5. 加入均值回归和相同区间的买入持有

均值回归规则保留为“收盘低于下轨时进入，收盘回到中轨及以上时退出”，同样移到次日开盘：

```python
state = 0
reversal_signal = []
for i in range(len(df)):
    below = df["close"].iloc[i] < df["lower"].iloc[i]
    back = df["close"].iloc[i] >= df["mid"].iloc[i]
    if state == 0 and below:
        state = 1
    elif state == 1 and back:
        state = 0
    reversal_signal.append(state)
reversal_pos = pd.Series(reversal_signal, index=df.index).shift(1).fillna(0)
reversal_eq, reversal_entries, _ = evaluate(reversal_pos)
buy_hold_pos = pd.Series(1.0, index=df.index)
buy_hold_eq, _, _ = evaluate(buy_hold_pos)
```

三条净值使用同一组开盘到开盘收益、同一观察起点和同一费用函数，避免把策略开盘收益与基准收盘收益直接比较。它们各自的实际入场天数仍不同，这正是策略规则产生的差异。

再用一致的统计方式输出结果，不预先填写任何收益数字：

```python
def metrics(name, equity, n_entries):
    ending = float(equity.iloc[-1])
    annual = ending ** (252 / len(equity)) - 1
    # 初始净值 1 也应进入历史峰值，避免漏掉开头的亏损。
    peak = equity.cummax().clip(lower=1.0)
    drawdown = (equity / peak - 1).min()
    print(
        f"{name}: 收益{ending - 1:.2%}, 年化{annual:.2%}, "
        f"最大回撤{drawdown:.2%}, 入场{n_entries}次"
    )

metrics("突破", breakout_eq, entries)
metrics("回归", reversal_eq, reversal_entries)
metrics("买入持有", buy_hold_eq, 1)
```

以 252 作为年化尺度只是交易日近似，短样本年化会放大偶然结果。这里统计的是入场次数，没有用仓位变化总数直接除二来伪装完整往返交易；观察期末清仓也已经明确处理。

##### 6. 参数和执行假设如何影响结论

`K` 越大，上下轨通常越宽，满足突破的机会可能减少；这不保证剩余突破更可靠。可以研究突破幅度或量能过滤，但增加条件也会增加参数选择与过拟合风险，应保留样本外检验。

中轨离场是一种动能衰减假设，不是通用最优退出点。也可以研究跌回上轨或 ATR 止损，但要在同一数据和成本框架下比较，不能为某个历史区间反复调参后把最好结果当成稳定规律。

前复权有助于减少除权造成的价格跳变影响，复现时还需记录取数日期和数据版本。测试也应扩展到不同证券和不同区间，处理幸存者偏差、停牌、涨跌停、T+1 与滑点等实际约束。

##### 7. FAQ

**Q：1. 突破和均值回归应该选哪个？**

**A：** 两者是不同假设。趋势与震荡阶段可能表现不同，具体要用统一样本和成本比较，并做样本外检查，不能预先保证某一种更赚钱。

**Q：2. 为什么退出条件选中轨？**

**A：** 中轨是滚动均线，跌回其下方可作为趋势减弱的研究条件。这只是规则之一，其他退出方式也需要独立回测，不能把它视为天然稳健的止损。

**Q：3. 调整 K 会改变什么？**

**A：** 会改变带宽和触发频率，`K=2` 是这里的示例。更宽不等于必然更可靠，更窄也不一定更差，结论要结合交易成本与样本外结果。

**Q：4. 运行单只或多只回测需要什么数据条件？**

**A：** 有效 API Key、足够历史数据和对应接口权限。批量请求 `klines.batch` 的范围与数量以当前账号授权为准，代码不代表任何固定免费额度或套餐承诺。

##### 8. 小结

布林带突破回测的核心不是画出三条带，而是把观察、信号、执行和收益区间对齐。明确收盘出信号、次日开盘执行，在相同区间扣费比较三种规则，再报告未建模的交易限制，才能让回测结果具备可检查的含义。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-07_test-190000_B_zhihu -->
#### 知乎

来源：Sheet2 第39行｜把 AlphaFeed 封装成 LangChain 工具：让 Agent自己查 A 股行情

标题：让 Agent 查行情，工具返回了真数据就足够了吗？

摘要：从真实数据能否保证正确回答出发，展示行情工具、参数及权限边界，说明工具执行证据、模型解释、限速和 MCP 的关系。

正文：

**一句话回答：** 还不够。LangChain 的 `@tool` 能把 QuantDash 行情接口交给 Agent 按需调用，但应用还得校验参数、限制只读能力、执行工具循环并记录结果。真实取数与正确解释是两个环节；计算留给代码，模型没有拿到成功结果时就应报告缺数。

##### 1. 工具解决的是数据入口，不是全部可信度问题

让模型凭记忆回答最新价格，问题很明显；把一整页行情贴给模型，也不代表就解决了。数据会过时，大表会消耗上下文，日期、列名与单位还可能被误读。工具化的价值，是把“需要什么数据”与“如何取到数据”分开，并让每次执行有明确输入和返回。

一个适度的起点是三个方向：单只最新价、最近 N 根收盘、经过筛选的市场快照。无需第一天就开放所有接口，更不应让“可以解释行情”变成“可以执行任意代码或交易动作”。本文具体实现前两项，其他能力要经过独立定义与检查后再加入。

这里的职责是：QuantDash 提供行情；LangChain 描述工具并衔接调用；应用校验和执行；模型提出问题、解释结果。框架属于第三方工具，使用时应对照当前安装版本，不能把一段示意绑定代码理解成完整 Agent。

##### 2. 一份工具说明书应写清哪些内容

模型看到的不只是函数名，还会看到参数和 docstring。名字叫 `get_daily_closes`，就应该说明是日线、数量是根数、复权方向是什么、返回按什么顺序排列。缺证券后缀或数量不合法，应该在执行前报错，不根据自然语言猜测。

同样，返回必须有稳定契约。最新价可以是数字，收盘序列可以是列表；若要价格、日期与代码一起返回，应另定义结构化字典接口。不要某次返回数字、另一次返回一大段说明，迫使上层靠文本猜测成功或失败。

先在运行环境准备依赖和凭据，以下密钥只是占位值：

```bash
pip install quantdash langchain-core pandas
export QUANTDASH_API_KEY="your-api-key"
```

密钥只供本地执行代码访问接口，不进入工具参数，也不交给模型。环境变量不是允许打印配置的理由，异常处理同样需要脱敏。

##### 3. 从两个可以独立检查的只读工具开始

下面的工具不下单、不写库，计算也不交给模型口算。取历史收盘时沿用后复权、默认 20 根和两位小数展示，并明确日期顺序。

```python
from quantdash import QuantDash
from langchain_core.tools import tool

client = QuantDash()

def normalized_symbol(value):
    value = value.strip().upper()
    if "." not in value:
        raise ValueError("请提供含市场后缀的证券代码")
    return value

@tool
def get_last_price(symbol: str) -> float:
    """读取最新价；代码示例为 600519.SH、AAPL.US、00700.HK，必须带市场后缀。"""
    symbol = normalized_symbol(symbol)
    quotes = client.quotes.get(symbols=symbol)
    if not quotes:
        raise ValueError("没有可用行情")
    return float(quotes[0]["last_price"])

@tool
def get_daily_closes(symbol: str, count: int = 20) -> list:
    """返回最近 count 根后复权日线的收盘价列表，日期升序，展示到两位小数。"""
    symbol = normalized_symbol(symbol)
    if type(count) is not int or count < 1:
        raise ValueError("count 需要是正整数")
    bars = client.klines.get(
        symbol, period="1d", count=count,
        adjust="backward", to_dataframe=True,
    )
    bars = bars.sort_values("trade_date")
    return [round(float(price), 2) for price in bars["close"].tolist()]
```

代码中的后缀检查只是防止没有市场信息的输入，不是覆盖所有证券格式的完整校验器。应用若只允许特定市场或标的，还应在执行层维护允许名单。框架类型校验也不等于业务权限校验。

`count=20` 表示请求 20 根日线，遇到数据覆盖或授权限制，实际能拿到什么应按返回处理。若把两位小数结果再用于精细计算，也需要重新评估舍入影响；展示规则不能自动成为所有市场的价格精度。

##### 4. 不接模型，也能先验证工具这层

先直接调用工具对象，检查名称、参数映射与返回形态：

```python
print(get_last_price.name)
print(get_last_price.invoke({"symbol": "600519.SH"}))
print(get_daily_closes.invoke({"symbol": "600519.SH", "count": 5}))
```

一个历史示例中，`get_last_price("600519.SH")` 的工具调用曾得到 `1480.0`。它只能说明当时的返回值，不能作为现在的报价；本文没有重新执行联网查询，也不以历史值证明当前账号会话或接口一定可用。

实际检查还应覆盖失败情况：无数据、证券格式错误、数量超出权限、网络失败或限流。工具出错后要保留必要错误信息，应用不能把空值转换成零报价，再让模型解释成暴跌或停牌。

##### 5. 绑定之后，还需要谁来执行

可以把已有模型对象传给下面的函数。此段只说明绑定关系，不创建模型，不发起模型请求：

```python
def quote_tool_model(llm):
    return llm.bind_tools([get_last_price, get_daily_closes])
```

模型发出的工具调用是结构化请求，不是已经完成的 Python 执行。Agent、AgentExecutor 或应用自建循环还需读取工具名与参数，核对允许名单，执行相应函数，再把结果连同调用标识交回去。消息格式与适配器行为应以当前 LangChain 和 ChatModel 版本为准。

因此，可信的记录至少要区分“模型想调用”“工具实际执行”“执行返回什么”。即使最后的自然语言回答语气肯定，没有第二、第三项也不能写成已查询。应用可以要求价格说明仅引用成功结果，并给行情时间；工具暂不可用时就报告暂不可用。

##### 6. 什么时候需要扩展第三个工具

需求从“这只最新价多少”变成“全市场哪些涨幅靠前”时，才需要整池查询。可以把 `quotes.get(universes="CN_Stock")` 放进一个受限扫描工具，在代码里筛选、排序、取 top10，再返回简短的结构化摘要，不把几千行直接塞给模型。

另一个方向是 `get_quote(symbol)`，返回价格、涨跌幅、换手等必要字段；再往下可定义 `get_instrument(symbol)`，通过 `instruments.get` 获取实际支持的证券元数据。这里列出的都是扩展设计，不能假定已在上面两段函数中实现。

返回规模之外，还有数据覆盖：行情工具不能自动回答财务、新闻或公告内容，那需要另配有证据的来源。MCP 也属于能力暴露的一种方式，但它是协议层封装，不是把 `@tool` 改个名字就已经搭好了 MCP 服务。

##### 7. 将频率和安全边界放在应用里

可以按下面的执行顺序理解边界，而不是只写一句“请安全使用”：

1. 在执行前限制工具名、市场、数量与请求预算，未知函数不能动态执行。
2. 取数后先在代码中计算均线、涨跌幅或排行，明确日期、单位和空值处理。
3. 向模型返回必要的数字、列表或小字典，避免原始大表与敏感配置进入上下文。
4. 对重复请求做缓存和限速；限流时尊重实际返回，不用并发轰炸接口。
5. 给查询与解释分别留记录，取数失败不允许模型用记忆补价格。

历史示例提到过约 `10 次/分钟` 的频率条件，实际应以当前账号和接口说明为准。只读工具也会耗用额度和计算资源，不能因为不会下单就不设预算。

##### 8. FAQ

**Q：1. 数据量很小，还需要工具化吗？**

**A：** 一次性的静态解释可以使用注明日期的小数据；需要持续刷新或多次按需查询时，工具便于自动取数并保留执行证据。是否引入框架，要看实际复杂度，而非为了使用 Agent。

**Q：2. 怎样降低模型虚构行情的机会？**

**A：** 用代码获取并计算，要求回答以成功工具结果为依据，同时保留时间和来源。失败时明确缺数；工具不能单独保证模型永不出错，应用还需核对最终表达。

**Q：3. 只读工具可以顺便开放自动下单吗？**

**A：** 不应顺便扩展。交易需要独立通道、授权、风控和复核；本文函数没有订单能力，不能把数据查询的授权解释成交易授权。

**Q：4. LangChain 工具和 MCP 是同一个东西吗？**

**A：** 思路上都把能力交给应用调用，但工具对象与协议交互的层次不同。这里用的是 LangChain `@tool`，没有实现 MCP 服务，也没有覆盖它的连接与权限配置。

**Q：5. 这些示例意味着拥有全市场或高频权限吗？**

**A：** 不意味着。行情范围、频率和批量访问取决于有效 API Key 对应的当前授权，框架不会增加权限。需要哪些能力，应按账号和官方说明逐项确认。

##### 9. 小结

让 Agent 查行情，起点是两个输入清晰的只读工具，后面则是执行、预算、数据时间和解释依据。把行情与计算交给代码，把工具调用与最终说明分开记录，模型才有机会围绕真实结果作答；不能把“定义了工具”当成已经建立一条可信的数据链路。

##### 10. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## C组

### 第1篇 · test-190000

<!-- article:2026-12-07_test-190000_C_csdn -->
#### CSDN

来源：Sheet2 第40行｜一次取多只实时行情：quotes.get(symbols=[...]) 批量快照

标题：一次获取多只行情快照：symbols 列表、symbol 对齐与跨市场字段

摘要：说明批量快照列表及 DataFrame 的用法，完整展示证券代码对齐、缺失检查与分块，并对照整池查询、跨市场字段和比例单位。

正文：

**一句话回答：** 自选证券不必逐只请求。`qd.quotes.get(symbols=[...])` 可以一次获取多只快照，默认返回由行情字典组成的列表，也可用 `to_dataframe=True` 转成表。关键是按返回的 `symbol` 对齐，而不是按下标匹配；自选列表与 `universes="CN_Stock"` 整池查询承担不同任务，单位、权限和时间口径也要分别核对。

##### 1. 为什么批量调用比逐只循环更合适

监控 20 只自选证券时，如果每只调用一次接口，就会产生 20 次请求。除了网络往返增加，还容易更快触及频率限制。让接口一次接收整个代码列表，可以减少调用次数，也更便于统一处理这一批结果。

这不代表所有行情都发生在完全相同的时刻。不同市场交易时间、行情更新时间和字段覆盖可能不同；一个列表里收到多只证券，只说明它们属于同次查询结果，不等于跨市场同步成交记录。

历史示例曾提到约 `10 次/分钟` 的请求条件，当前限制应以账号和接口实际说明为准。即使使用批量，也应记录请求预算，不能把减少请求数理解成可以无限轮询。

##### 2. 传入证券列表，读取必要字段

先准备 SDK 与安全的运行时凭据，示例密钥只是占位符：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

证券代码保留市场后缀。以下列表包括 A 股、美股与港股，实际能否获取以账号对应的数据范围为准：

```python
from quantdash import QuantDash

qd = QuantDash()
syms = ["600519.SH", "000001.SZ", "300750.SZ", "AAPL.US", "00700.HK"]
rows = qd.quotes.get(symbols=syms)
print(len(rows))
for quote in rows:
    print(
        quote["symbol"], quote["last_price"],
        quote.get("ext", {}).get("change_pct"),
    )
```

默认返回是 `list`，每只证券对应一个 `dict`。历史示例在这组输入下返回过 5 条，但程序不能据此把“请求了五只”与“这次必然收到五条完整行情”画等号。权限、覆盖和异常结果都需要实际核对。

这里用 `.get()` 读取扩展字段，目的是让缺失值保持可识别，不是把缺失字段当成零。若某个指标是业务必需字段，应在使用前显式验证，缺失时报告，而不是继续参与排序或计算。

##### 3. 按 symbol 对齐，并检查缺失结果

请求列表的顺序不构成返回顺序保证。不要写 `rows[0]` 就认定它是输入列表的第一只证券，应该使用代码字段建立索引：

```python
by_symbol = {quote["symbol"]: quote for quote in rows}
missing = [symbol for symbol in syms if symbol not in by_symbol]
if missing:
    print("未返回的证券:", missing)

maotai = by_symbol.get("600519.SH")
if maotai is not None:
    print(maotai["last_price"])

ordered_rows = [by_symbol[symbol] for symbol in syms if symbol in by_symbol]
```

`ordered_rows` 按输入顺序组织已返回结果，但不会为了凑齐长度而制造行情。如果发现同一 `symbol` 出现多个结果，字典会保留后来的值；业务需要时应在建索引前检查重复，并结合行情时间判断处理规则。

跨市场也必须保留后缀。不同市场可能存在相似数字代码，去掉 `.SH`、`.SZ`、`.US` 或 `.HK` 后再对齐，会失去证券身份的一部分信息。

##### 4. DataFrame 与整池查询如何选择

需要表格运算时，可以直接请求 DataFrame：

```python
df = qd.quotes.get(
    symbols=["600519.SH", "000001.SZ"],
    to_dataframe=True,
)
print(df.head())
print(df.columns.tolist())
```

历史示例的结果形状曾为 `(2, 18)`，列中包含 `symbol`、`last_price` 和扁平化的 `ext.change_pct`、`ext.turnover_rate`。实际字段数量要以返回为准，不应把 18 列写成永远不变的契约。字典里的 `ext` 与 DataFrame 的 `ext.*` 列名也不是同一种访问写法。

| 任务 | 查询方式 | 使用重点 |
| --- | --- | --- |
| 少量自选证券 | `quotes.get(symbols=[...])` | 批量取回，再按证券代码对齐 |
| 跨市场自选组合 | 列表保留各自市场后缀 | 核对权限、字段与交易时间 |
| 全 A 股扫描 | `quotes.get(universes="CN_Stock")` | 使用整池入口，不枚举几千个代码 |
| DataFrame 分析 | 追加 `to_dataframe=True` | 核对列名与空值，再计算 |

整池入口在历史示例中约有 `5577` 行，这是当时的覆盖数量，不是固定上限或今天应返回的准确行数。全市场访问权限也独立于能否查询某一只证券，单只请求成功不能证明整池查询一定获准。

##### 5. 批量大小与分块请求

小型自选列表可以参考每组不超过 20 只的保守方式。更长列表可能涉及当前 SDK 的 GET/POST 处理或服务限制，不能未经验证就假定任何版本都会自动切换请求方式。显式分块更容易审计每次输入：

```python
def fetch_chunks(client, symbols, size=20):
    if not 1 <= size <= 20:
        raise ValueError("示例分块大小应在 1 到 20 之间")
    result = {}
    for start in range(0, len(symbols), size):
        chunk = symbols[start:start + size]
        part = client.quotes.get(symbols=chunk)
        result.update({row["symbol"]: row for row in part})
    return result
```

这段代码演示分块和合并，不自动处理限流等待、重试或部分失败。实际程序应按接口响应实现限速，并记录哪一批成功、哪一批缺数，避免异常后重新请求整个列表。若需求本来是整池扫描，应考虑 `universes`，而不是把几千只证券塞进列表或高频循环。

##### 6. 字段单位与快照边界

| 字段 | 含义 | 必须注意的口径 |
| --- | --- | --- |
| `symbol` | 证券标识 | 保留后缀，用于对齐 |
| `last_price`、`prev_close`、`open`、`high`、`low` | 价格字段 | 结合市场币种解释，不将所有市场统一写成人民币 |
| `volume` | 成交量 | 按此接口口径为手，跨市场应核对说明 |
| `amount` | 成交额字段 | A 股与美港股覆盖不同，后者为 0 时不能推断无成交 |
| `ext.change_pct` | 涨跌幅 | 小数，`0.03` 表示 `+3%` |
| `ext.amplitude` | 振幅 | 小数比例 |
| `ext.turnover_rate` | 换手率 | 小数比例 |

若筛选涨幅超过 3%，应使用 `> 0.03`，不能写成 `> 3`。展示为百分比与内部计算使用小数是两回事，格式化后也不能再重复乘以 100。

快照在历史描述中约有 3 秒延迟，属于轮询观察数据，不是逐笔、毫秒级撮合输入。实际更新时间应读返回字段并结合市场状态判断。美股与港股 `amount=0` 时，可用支持的成交量字段做相应分析，但不得用零成交额强行比较跨市场活跃度。

##### 7. FAQ

**Q：1. 一次可以传多少证券？**

**A：** 这里采用每批不超过 20 只的保守组织方式。更长请求的支持方式取决于 SDK 版本和接口限制，可显式分块并按响应限速，不把历史建议当成永久服务上限。

**Q：2. 返回次序与输入列表一致吗？**

**A：** 不保证。用 `symbol` 建立索引，再按自己的显示顺序取出结果；同时检查缺失和重复，不用列表下标绑定证券身份。

**Q：3. 可以混合 A 股、美股和港股吗？**

**A：** 有对应覆盖和授权时可按带后缀的代码列表请求。混合返回之后仍要分别解释价格币种、交易时段与字段差异，不能把它们当成同一市场的同步数据。

**Q：4. 全 A 股该怎样查询？**

**A：** 使用 `universes="CN_Stock"` 的整池入口，并确认整池权限。数量随覆盖变化，不应要求它必须等于某个历史行数，也不需要手工枚举几千个代码。

**Q：5. 少量查询成功就意味着可以高频轮询或整池访问吗？**

**A：** 不能这样推定。每项能力受有效 API Key 对应的当前权限和频率限制约束，以账号授权及官方说明为准，不由样例代码决定。

##### 8. 小结

批量快照的正确使用方式是：按任务选择自选列表或整池入口，保留市场后缀，以 `symbol` 对齐，再检查缺失、单位和更新时间。减少调用次数只是第一步，明确返回数据真正代表什么，才不会把一批看似整齐的行情用错。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-07_test-190000_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第40行｜如何用 Python 计算 BRAR 情绪指标（AR/BR）？

标题：用 pandas 计算 BRAR：AR、BR 公式、预热样本与异常值处理

摘要：完整演示 AR、BR 公式、负值截断、滚动预热与零分母处理，保留经验区间和低 AR 候选筛选，说明价格口径与指标解释边界。

正文：

**一句话回答：** BRAR 从日线开高低收的相对位置构造两条强弱比值：AR 以当日开盘价为基准，BR 以昨日收盘价为基准，按窗口求和后乘以 100。用 QuantDash 获取统一前复权口径的日线，再用 pandas 实现即可，不依赖 TA-Lib；BR 的负值截断、零分母和预热期必须显式处理。

##### 1. 它衡量的是 K 线结构，不是直接读取情绪

AR 常被称为人气指标，BR 常被称为意愿指标。名称可以帮助记忆，但两者都是从价格结构计算出来的统计量，没有直接观察交易者心理，更不能据此认定某个阈值就对应确定的上涨或下跌。

AR 比较高价相对开盘的上方空间与开盘相对低价的下方空间。BR 把基准改成昨收，并只累计高于昨收或低于昨收的非负部分。两条线的差异，反映的是不同价格基准下的强弱关系。

在趋势、震荡和跳空阶段，它们可能表现不同。实际观察既要看单条线的高低，也要看二者相对位置与变化，避免把“情绪过热”直接转写成卖出指令。

##### 2. 获取日线，保持价格和日期口径一致

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

示例请求 `600519.SH` 的 250 根日线，按交易日期排序后再计算昨收与滚动和：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)
```

这里使用前复权 `forward`，目的是让同一价格序列中的除权变化获得一致处理。不能混用不复权的昨收与复权后的开高低，也不能把不同版本的数据拼接后直接计算。复现时应记录获取日期和价格数据快照。

排序后 `shift(1)` 才能表示上一条交易日观测。若数据中缺少交易日，它并不神奇地恢复缺失部分，因此取数成功之后仍需检查日期、字段完整性与异常价格。

##### 3. 分别写出 AR 和 BR 的计算

窗口 `n=26` 时，公式为：

- `AR = Σ(high-open) / Σ(open-low) × 100`。
- `BR = Σmax(high-prev_close, 0) / Σmax(prev_close-low, 0) × 100`。

BR 的非负截断是公式的一部分，不能先把正负值互相抵消，再在汇总结果上补一个截断。分母为零时比值没有定义，应保留缺失，而不是让无穷值进入筛选。

```python
def brar(frame: pd.DataFrame, n: int = 26):
    if type(n) is not int or n < 1:
        raise ValueError("n 必须为正整数")
    high = frame["high"]
    low = frame["low"]
    open_ = frame["open"]
    close = frame["close"]
    prev_close = close.shift(1)

    ar_num = (high - open_).rolling(n, min_periods=n).sum()
    ar_den = (open_ - low).rolling(n, min_periods=n).sum()
    ar = ar_num.div(ar_den.where(ar_den.ne(0))) * 100

    up = (high - prev_close).clip(lower=0)
    dn = (prev_close - low).clip(lower=0)
    br_num = up.rolling(n, min_periods=n).sum()
    br_den = dn.rolling(n, min_periods=n).sum()
    br = br_num.div(br_den.where(br_den.ne(0))) * 100
    return ar, br

df["AR"], df["BR"] = brar(df, n=26)
print(df[["trade_date", "close", "AR", "BR"]].tail(5).to_string(index=False))
```

AR 只需窗口内的开高低，BR 还需要昨收，因此最初一条 `prev_close` 是 NaN，BR 的首个完整窗口通常会比 AR 晚一行。这是预热要求的差别，不应该靠填造第一天昨收来让两条线同时出现。

| 项目 | 计算基准 | 结果含义 |
| --- | --- | --- |
| `n` | 有效观测窗口 | 示例 26，不是 26 个自然日 |
| AR | 当日开盘 | 上下空间的窗口强弱比 |
| BR | 昨日收盘 | 相对昨收的正向与反向空间之比 |
| NaN | 预热不足或分母无定义 | 需要检查，不能按零指标处理 |

##### 4. 经验区间要作为参考，而非交易规则

一些常见观察会把 AR 低于 50 视为偏低、80–150 视为较常见区间、180 附近及以上视为偏高；BR 也有低于 50、70–150 和 300 附近及以上的参考。它们不是覆盖所有数值的严格分类，更不是所有证券都适用的统计定律。

| 指标 | 偏低参考 | 常见参考区间 | 偏高参考 |
| --- | --- | --- | --- |
| AR | 低于 50 | 80–150 | 180 附近及以上 |
| BR | 低于 50 | 70–150 | 300 附近及以上 |

下面把无效值单独列出来，其他未落在两端的数值只称“中间区域”，避免把区间空档误写成正常保证：

```python
def ar_state(value):
    if pd.isna(value):
        return "样本不足或分母无效"
    if value >= 180:
        return "AR 偏高参考区"
    if value <= 50:
        return "AR 偏低参考区"
    return "AR 中间区域"

if not df.empty:
    latest_ar, latest_br = df["AR"].iloc[-1], df["BR"].iloc[-1]
    print(f"AR={latest_ar:.0f}，{ar_state(latest_ar)}；BR={latest_br:.0f}")
```

BR 高于 AR 且快速上冲，可以作为研究追涨行为的一个观察；BR 低于 100 且低于 AR，则可以结合其他资料观察弱势结构。这些都是解释线索，不应直接变成确定的反转判断。

##### 5. 批量筛选低 AR 候选

用多只证券做指标观察时，仍然先排序，再调用同一个公式。示例保留 60 根价格和 `AR <= 70` 的候选条件：

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(
    codes, period="1d", count=60,
    adjust="forward", to_dataframe=True,
)
low_ar = []
for symbol, bars in data.items():
    if bars.empty:
        continue
    bars = bars.sort_values("trade_date")
    ar, br = brar(bars, n=26)
    last_ar, last_br = ar.iloc[-1], br.iloc[-1]
    if pd.notna(last_ar) and last_ar <= 70:
        low_ar.append({
            "symbol": symbol,
            "trade_date": bars["trade_date"].iloc[-1],
            "AR": round(float(last_ar), 0),
            "BR": round(float(last_br), 0) if pd.notna(last_br) else None,
        })
print("低 AR 观察候选:", low_ar)
```

70 是这里为了形成观察清单使用的筛选阈值，与上面的 50 偏低参考并不相同，不能把两者混成一条定义。保留 BR 和日期，是为了继续成对观察并检查样本截至时间，而不是把候选名单写成买入名单。

`n=26` 时，取数建议明显多于窗口，例如不少于 40 根；这里用 60 根仍需检查实际有效记录。`count` 是请求目标，不是保证满足窗口的数据证明。

##### 6. 检查顺序比增加更多阈值更重要

如果指标异常，先检查输入是否按交易日排列，价格是否来自相同复权口径，开高低收是否完整，再看分母是否接近零。一字板或极窄波动区间可能让比值很大，这时不能只根据高值宣称情绪极端。

BR 必须逐条截断负值再滚动求和，不能遗漏 `clip(lower=0)`。AR、BR 的预热期也要分别保留，不用前向或后向填充掩盖无定义值。

最后才考虑经验阈值与市场阶段。不同品种、区间和参数可能产生不同分布，单个阈值无法替代验证。本文只展示指标计算与观察清单，不提供交易方向或收益保证。

##### 7. FAQ

**Q：1. AR 与 BR 的核心差别是什么？**

**A：** AR 用当日开盘作为价格结构的基准，BR 用昨收作为基准。两者刻画的是不同的相对空间，应结合变化和相对位置观察，而不是把其中一条当成情绪真值。

**Q：2. 为什么 BR 要先把负数截断？**

**A：** 它分别累计高于昨收和低于昨收的非负部分。若直接保留负值，正负抵消后就不再是这套公式定义的强弱比。

**Q：3. 周期一定要用 26 吗？**

**A：** 26 是常用示例，可作为观察起点。短窗口更敏感也更易受噪声影响，改变周期应重新评估分布和样本外表现，不能只追求某段历史最好看。

**Q：4. 单只和全市场计算的数据权限相同吗？**

**A：** 不应默认相同。需要有效 API Key、足够历史数据和相应批量或整池权限，以当前账号及官方说明为准；样例不代表固定套餐或额度。

##### 8. 小结

BRAR 用价格结构构造两个窗口比值，pandas 足以实现。可靠计算依赖排序、统一价格口径、BR 非负截断和零分母处理；可靠解释还需要保留预热缺失、成对观察以及承认阈值只是经验参考。先把这些边界写清楚，再讨论指标的研究用途。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-07_test-190000_C_zhihu -->
#### 知乎

来源：Sheet2 第40行｜一次取多只实时行情：quotes.get(symbols=[...]) 批量快照

标题：自选股行情批量取回后，为什么不能直接按列表顺序使用？

摘要：从批量行情错配风险解释证券身份、数据时间和单位，完整演示列表调用、索引、分块及 DataFrame，区分自选与整池访问。

正文：

**一句话回答：** 批量请求中的证券顺序，不是结果顺序的保证。用 QuantDash 的 `quotes.get(symbols=[...])` 可以减少逐只请求，但应把返回数据按 `symbol` 建索引，再处理缺失、跨市场字段与更新时间。若目标是全市场扫描，则应选择 `universes`，而非把几千个代码拼成一个自选列表。

##### 1. 一次请求多只行情，省下的是什么

监控一批自选证券时，逐只循环的直观代价是请求次数。20 只证券分别查询，会产生 20 次接口调用，也会增加网络往返和触及频率限制的机会。传入完整的小列表，可以把这部分工作合并处理。

省下请求次数，不等于消除了所有数据问题。跨市场的交易时段不同，返回的报价时间也可能不一致；同一批结果不是逐笔同步快照。若应用只显示一张“当前行情表”，尤其需要说明更新时间和缺失，而不是用统一页面刷新时间掩盖差异。

历史使用条件曾讨论约 `10 次/分钟` 的频率和约 3 秒的快照延迟，这些都不能当成当前永久保证。实际限制、更新时间和数据范围应以本次返回及账号说明为准。

##### 2. 自选列表的最小调用方式

依赖与凭据在程序运行环境中准备，不要把真实 API Key 贴进脚本或提示词：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

这组代码一次提交五只证券，市场后缀保留在代码里：

```python
from quantdash import QuantDash

qd = QuantDash()
symbols = ["600519.SH", "000001.SZ", "300750.SZ", "AAPL.US", "00700.HK"]
quotes = qd.quotes.get(symbols=symbols)
print("实际返回条数:", len(quotes))
for item in quotes:
    change = item.get("ext", {}).get("change_pct")
    print(item["symbol"], item["last_price"], change)
```

默认结果是列表，其中每个元素是一只证券的字典。历史示例在这一输入下曾返回五条，说明了调用形态，但不是今天也一定完整返回的证据。这里没有重新执行联网查询，更不能把旧输出写成当前行情。

小结果也要有检查规则。扩展字段没有出现时，`.get()` 会保留缺失状态；不能顺手替换成零涨幅。价格本身或必要指标缺失时，应向上层报告数据不足，而不是让界面显示一个貌似合理的默认数字。

##### 3. 真正要建立的是“代码到行情”的对应关系

设想输入的第一只证券没有返回，第二只先返回了。如果仍然把第一行数据挂在第一只证券名下，程序不会因为类型错误自动报错，却会产生最危险的错配结果。

因此应根据结果里的代码建索引：

```python
lookup = {item["symbol"]: item for item in quotes}
for symbol in symbols:
    row = lookup.get(symbol)
    if row is None:
        print(symbol, "未返回可用结果")
    else:
        print(symbol, row["last_price"])
```

这样显示顺序由自己决定，证券身份则由返回字段绑定。如果一个代码重复出现，字典覆盖也需要额外检测；若查询接口使用规范化代码，应依据明确规范处理，不能擅自去掉后缀或把相似字符串合并。

完整的代码包含市场身份。A 股、美股与港股混合请求时，`.SH`、`.SZ`、`.US`、`.HK` 不只是装饰，去掉后缀再映射可能把不同市场的数据放在一起。

##### 4. 什么时候用 DataFrame，什么时候用整池入口

需要 pandas 计算时，可以请求表格形式，不必手工逐行转表：

```python
table = qd.quotes.get(
    symbols=["600519.SH", "000001.SZ"], to_dataframe=True,
)
print(table.columns.tolist())
print(table.head())
```

历史示例曾给出 `(2, 18)` 的形状，其中有 `ext.change_pct`、`ext.turnover_rate` 这样的列。列数不是固定承诺；使用前应该查看本次字段。默认字典中的嵌套 `ext` 与表格中的扁平列名，也需要采用各自的访问方式。

选入口可以按需求判断：少量自选证券用 `symbols`；需要 A 股整池扫描，改用 `quotes.get(universes="CN_Stock")`；只想要表格输出，再加 `to_dataframe=True`。跨市场自选可以混传带后缀代码，但不意味着每个市场都有整池访问权限。

全 A 股历史示例曾约有 `5577` 行，覆盖数量会变化。不能把历史行数当作验收硬值，也不必在 `symbols` 中手工列举五千多个证券来模拟整池接口。

##### 5. 列表变长后，先考虑请求组织

小型自选列表可以先采用每块不超过 20 只的保守方式。更长列表的 GET/POST 支持取决于当前 SDK 和接口，应用不应未经核对就宣称一定自动切换。

```python
def chunks(values, size=20):
    if not 1 <= size <= 20:
        raise ValueError("示例块大小应为 1 到 20")
    for offset in range(0, len(values), size):
        yield values[offset:offset + size]

all_quotes = {}
for group in chunks(symbols):
    returned = qd.quotes.get(symbols=group)
    for quote in returned:
        all_quotes[quote["symbol"]] = quote
```

分块只是请求组织，没有自动实现可靠重试或限流等待。一次失败时要知道失败的是哪组，部分成功也应保留，避免把整个列表重新轰炸一遍。若真正需要的是市场扫描，优先考虑已有整池能力，而不是无限增大分块循环。

##### 6. 跨市场混合后，哪些字段不能直接比较

先看比例：`ext.change_pct`、`ext.amplitude` 和 `ext.turnover_rate` 都按小数理解，`0.03` 对应 `3%`。筛选超过 3% 用 `> 0.03`；页面显示成百分比以后，不应再把格式化文本当成原始数值计算。

再看价格：`last_price`、`prev_close`、`open`、`high`、`low` 都需要结合证券市场和币种解释。跨市场比较价格绝对值时，不能默认它们都用人民币，也不能因为放在一列就直接相减。

最后看成交字段。按这里的接口口径，`volume` 为手，具体跨市场单位仍应核对数据说明；`amount` 的覆盖在 A 股与美港股间不同，美港股为 0 时并不等于完全没有交易。若任务是跨市场活跃度排序，必须先找可比较的字段与单位，不能把缺失口径当成真零。

| 看起来方便的做法 | 可能的问题 | 更合适的处理 |
| --- | --- | --- |
| 用返回下标对应输入证券 | 缺失或顺序变化导致错配 | 以 `symbol` 对齐 |
| 直接比较所有市场 `amount` | 把字段覆盖差异当成成交差异 | 按市场核对字段与单位 |
| 用数字 3 筛选涨幅 3% | 小数比例与百分数混淆 | 对原始比例比较 `0.03` |
| 把页面刷新时间当行情时间 | 忽略不同市场数据新旧 | 查看数据时间与交易状态 |

快照适合轮询观察，不应当成毫秒级逐笔或撮合输入。批量请求改善获取方式，没有改变数据本身的层级。

##### 7. FAQ

**Q：1. 是否存在一个永久固定的批量上限？**

**A：** 不能从历史示例得出永久结论。本文用每块不超过 20 只作为保守组织方式，长列表的支持与频率应核对当前接口和 SDK；更大请求可按实际规则分批。

**Q：2. 只有几只证券，还需要按 symbol 对齐吗？**

**A：** 需要。问题不取决于列表长短，只要不保证返回顺序或可能缺失，就应按证券身份匹配。使用代码索引也便于检查部分成功。

**Q：3. A 股、美股、港股能放在同一个列表里吗？**

**A：** 对应覆盖与权限允许时可以，但需保留市场后缀。取回后分别看币种、成交字段和交易时间，混合请求不能抹平这些差异。

**Q：4. 我想扫描全 A 股，是否先下载所有代码再逐只查？**

**A：** 有整池权限时可直接使用 `universes="CN_Stock"`。返回数量随覆盖变化，不需要为了匹配某个旧行数而补齐或重复请求。

**Q：5. 自选快照可用，就能无限频率查询吗？**

**A：** 不能。有效 API Key 的数据范围、批量和频率限制都应分别确认，按实际响应限速。样例不构成固定额度或套餐说明。

##### 8. 小结

批量行情最容易被忽略的，不是如何传入一个列表，而是如何解释返回。证券代码负责身份，字段说明负责单位，行情时间负责新旧；把这三件事处理好，再选择列表或整池入口，才能让一张自选表可靠地支持后续观察和计算。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## D组

### 第1篇 · test-190000

<!-- article:2026-12-07_test-190000_D_csdn -->
#### CSDN

来源：Sheet2 第41行｜给 vectorbt 接 A 股数据：用 AlphaFeed 跑向量化回测

标题：给 vectorbt 接入 A 股日线：时间索引、均线交叉与成交假设

摘要：完整衔接后复权日线、时间索引、MA10/30 与 vectorbt 回测，区分接口演示与下一开盘执行，说明宽表、费用和 A 股约束。

正文：

**一句话回答：** vectorbt 可以读取价格 Series 或宽表做向量化回测，行情需要另行获取。用 QuantDash 取后复权日线，排序并建立 datetime 索引，再计算 MA10/30 交叉信号，交给 `Portfolio.from_signals` 即可研究规则；但收盘信号何时成交、费用怎样计入，以及 A 股成交限制，必须另外明确。

##### 1. 数据层与回测层各自负责什么

vectorbt 的主要工作是向量化计算和回测，不会因为导入这个库就自动得到 A 股行情。接入时最常见的障碍，是没有把价格变成按日期排列、字段清楚的 Series，或者多证券表里存在缺失和错位。

相比为每个参数组合逐个写循环，向量化框架便于同时研究多个窗口与标的。不过，计算更快并不等于策略验证更充分。参数扫描越多，越需要记录选择过程并安排样本外检验，不能从大量组合中挑出一个最好看的历史结果就宣称有效。

这里让 QuantDash 提供价格输入，pandas 整理时间索引，vectorbt 计算信号与组合。vectorbt 是第三方库，方法和参数行为以实际安装版本为准；数据接口并不负责解释回测收益或执行交易。

##### 2. 取后复权价格并整理 datetime 索引

```bash
pip install quantdash pandas vectorbt
export QUANTDASH_API_KEY="your-api-key"
```

示例保留 `600519.SH`、120 根日线、后复权 `backward`，随后检查日期重复并排序：

```python
import pandas as pd
import vectorbt as vbt
from quantdash import QuantDash

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=120,
    adjust="backward", to_dataframe=True,
)
df["dt"] = pd.to_datetime(df["trade_date"])
df = df.sort_values("dt").set_index("dt")
if df.index.has_duplicates:
    raise ValueError("交易日期重复，需先核对数据")
close = df["close"].astype(float)
```

datetime 索引让日期对齐与展示有依据，但不能仅凭索引类型推断正确的年化尺度。A 股交易日中间有周末和假期，显式 `freq="1D"` 只是框架的一种时间尺度设置；年化指标仍要确认是按自然日还是交易日计算。

后复权是本文选定的数据口径，不是对历史永不修订的保证。复现研究应保存取数日期、价格快照、参数和版本。也不能简单把所有前复权数据都判定为未来函数，是否有前视偏差需要看调整因子的使用方式与研究问题。

##### 3. 生成 MA10/30 交叉信号

```python
fast = vbt.MA.run(close, 10)
slow = vbt.MA.run(close, 30)
entries = fast.ma_crossed_above(slow)
exits = fast.ma_crossed_below(slow)
```

快线由下向上穿越慢线产生入场信号，反向穿越产生退出信号。10 与 30 是这里的研究参数，不代表对 A 股或某只证券存在普遍有效的周期。

前 30 根附近属于指标预热阶段，要按框架实际行为检查信号。价格缺失、日期重复或倒序，都会影响交叉识别；排查时先看输入，再看指标，不要把异常信号全部归为策略问题。

##### 4. 接口演示与次日开盘执行要分开

先看最小接口形态：把收盘价和同日交叉信号直接传入回测器，并指定初始资金与比例费用。

```python
same_close_demo = vbt.Portfolio.from_signals(
    close, entries, exits,
    init_cash=100000, fees=0.0003,
)
print(round(float(same_close_demo.total_return()), 4))
```

这段适合理解接口，但它采用同一收盘信息与同日价格的简化假设，不能当成严格的可成交研究结果。历史示例在 120 根后复权日线、MA10/30 和 `fees=0.0003` 的条件下曾给出约 `0.1293` 的总收益；那是特定历史区间的旧结果，没有在这里重新执行，也不能外推到未来。

若策略在收盘后才能确定信号，更明确的研究方式是把信号移到下一交易日，并指定下一日开盘作为执行价：

```python
next_entries = entries.shift(1, fill_value=False)
next_exits = exits.shift(1, fill_value=False)
pf = vbt.Portfolio.from_signals(
    close,
    entries=next_entries,
    exits=next_exits,
    price=df["open"].astype(float),
    init_cash=100000,
    fees=0.0003,
    slippage=0.0,
    freq="1D",
)
print(float(pf.total_return()))
```

`close` 在这里仍用于估值，`price` 指定订单价格。应核对当前 vectorbt 版本的参数支持与交易记录，确认成交时点符合预期；不能只看净值曲线。`slippage=0.0` 明确表示此示例尚未加入滑点，不代表真实成交没有滑点。

信号移位处理了这部分观察与执行先后关系，但没有自动处理 T+1、停牌、涨跌停或成交量约束。下一开盘无法成交时，仍需要更完整的撮合或订单逻辑。

##### 5. 多只证券拼成宽表

多标的输入通常采用“行是日期、列是证券代码”的价格宽表。获取每只证券后保留日期索引，再按索引拼接，不按返回顺序拼行：

```python
symbols = ["600519.SH", "000001.SZ", "300750.SZ"]
batch = qd.klines.batch(
    symbols, period="1d", count=120,
    adjust="backward", max_workers=5, to_dataframe=True,
)
series = {}
for symbol, bars in batch.items():
    bars = bars.assign(dt=pd.to_datetime(bars["trade_date"]))
    bars = bars.sort_values("dt").set_index("dt")
    if bars.index.has_duplicates:
        raise ValueError(f"{symbol} 存在重复交易日期")
    series[symbol] = bars["close"].astype(float)
wide = pd.DataFrame(series).sort_index()
print(wide.tail())
```

这与把长表 `pivot` 成宽表的目的相同：每列代表一只证券，时间索引负责对齐。批量请求的实际返回范围仍应核对，不能因为输入三只就默认三列完整可用。

遇到缺失价格，要先判断是停牌、覆盖不足还是请求失败。不能随意前向填充，再让策略以虚构的可成交价格交易。是否仅保留共同日期、如何处理无法交易的证券，属于回测假设，应在比较之前确定。

| 输入或参数 | 来源与含义 | 检查重点 |
| --- | --- | --- |
| `close` | 行情表收盘列 | 数值类型、后复权口径、时间索引 |
| 多证券宽表 | `klines.batch` 后按日期拼接 | 列身份、缺失、重复日期 |
| `fees` | 自行设置的比例成本 | 不是完整 A 股费用账本 |
| `slippage` | 执行价滑点假设 | 取零需明确尚未模拟 |
| `freq` | 框架时间尺度配置 | 年化口径不能只靠日期索引猜测 |

##### 6. A 股约束不能靠一个 fees 参数概括

`fees=0.0003` 表示示例中的 0.03% 比例费用，不是对所有账户的实际收费说明。卖出方向税费、佣金最低收费和费用调整都需要按具体条件建模。若账户条件存在每笔最低 5 元等门槛，单个比例项无法准确表达这种非线性成本。

仓位与交易还受到整手、可用现金、T+1、停牌和涨跌停等限制。`from_signals` 的简化输入不会自动补齐所有规则。严谨研究应检查订单明细，必要时使用更细的自定义订单或外部成本与成交模型，而不是只改一个收益展示数值。

单标的、单区间的回报也不构成策略证据。需要扩展市场阶段和证券范围，处理幸存者偏差，并将参数选择与样本外评价分开。快的计算框架能帮助检查更多情景，不能替代这些研究步骤。

##### 7. FAQ

**Q：1. vectorbt 与 backtrader 的主要区别是什么？**

**A：** vectorbt 侧重向量化运算和批量研究，backtrader 常用事件驱动方式表达策略流程。两者都需要明确的数据输入和执行假设，选哪种取决于策略复杂度与研究工作方式。

**Q：2. 多标的输入要怎样组织？**

**A：** 用 `klines.batch` 取数，整理成日期索引、证券为列的宽表，或先长表再 pivot。对齐后仍需处理缺失与可交易性，不能只因宽表形状正确就认为回测条件完整。

**Q：3. 印花税和最低佣金能用一个比例表示吗？**

**A：** 通常不能。单边费用与每笔最低收费需要按实际账户条件独立建模。示例 `fees` 只是比例近似，完整评价应保留费用假设和交易明细。

**Q：4. 数据调用有哪些使用条件？**

**A：** 需要有效 API Key，以及对应历史数量、证券范围和批量权限，以当前账号及官方说明为准。回测库本身不会增加行情访问额度，也不能由样例推断固定套餐。

##### 8. 小结

接入 vectorbt 的核心是准备可对齐的价格输入，随后把指标、信号和成交假设分开。保留统一复权与 datetime 索引，用明确的下一开盘规则检查订单，再逐步加入费用与 A 股限制，得到的才是能解释、能复核的研究结果，而不只是一条快速生成的净值曲线。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-07_test-190000_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第41行｜如何用 Python 回测海龟交易法则？

标题：用 Python 回测简化海龟系统：唐奇安突破、ATR 头寸与分批加仓

摘要：以完整事件循环实现简化海龟多头模型，包含滞后通道、ATR 风险数量、现金限制、优先退出、分批加仓及同区间绩效比较。

正文：

**一句话回答：** 海龟趋势跟踪研究不能只写一个突破条件，还应定义波动头寸、加仓、止损与退出。下面用 QuantDash 日线实现一个明确简化的多头版本：前 20 日高点突破、前 10 日低点离场、以 20 日平均 TR 为 N、2N 止损、每上涨 0.5N 最多加到 4 个单位，并按前一日信息在次日开盘执行。

##### 1. 为什么“突破买入”只覆盖了一部分规则

相同突破信号放在低波动证券和高波动证券上，承担的价格风险并不相同。用波动尺度决定数量，是海龟方法的重要组成部分；趋势延续时如何加仓、何时退出，也同样影响结果。

但“海龟”并不只有一套代码定义。经典体系还包含不同系统、波动平滑方式、过滤与组合约束。本文使用 20/10 通道、简单滚动 ATR 和以 2N 止损距离估算风险的教学模型，不把它称为经典规则的逐条复刻。

A 股个股场景只演示多头与空仓，不假设可以裸卖空。代码是规则研究，不包含真实下单通道，也不构成策略有效性或收益承诺。

##### 2. 获取日线与计算滞后通道

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY="your-api-key"
```

示例获取 `600519.SH` 的 800 根前复权日线。真实波幅 TR 取三项最大值：当日高低差、高价与昨收的绝对差、低价与昨收的绝对差。

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=800,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)
prev_close = df["close"].shift(1)
tr = pd.concat([
    df["high"] - df["low"],
    (df["high"] - prev_close).abs(),
    (df["low"] - prev_close).abs(),
], axis=1).max(axis=1)
df["N"] = tr.rolling(20, min_periods=20).mean()
df["hi20"] = df["high"].rolling(20).max().shift(1)
df["lo10"] = df["low"].rolling(10).min().shift(1)
```

通道 `.shift(1)` 排除了信号日自身。若拿“包含今天最高价的 20 日最高”判断今天收盘突破，条件定义就变了；进入次日开盘执行前，还应再读取前一日已经完成的信号。

这里的 N 是 20 日 TR 简单均值，不等同于所有实现的 Wilder 平滑 ATR。比较其他软件时要先统一定义，而不是只看指标都叫 ATR20。

| 项目 | 示例规则 | 解释 |
| --- | --- | --- |
| 入场 | 收盘高于此前 20 日最高 | 信号在收盘后确定 |
| 通道离场 | 收盘低于此前 10 日最低 | 下一交易日开盘处理 |
| 波动尺度 | 20 日平均 TR | 用于数量、止损和加仓距离 |
| 止损 | 初始成交价减 2N | 简化的整体仓位阈值 |
| 加仓 | 距上次成交价上涨 0.5N | 最多 4 个单位，每天至多加一次 |

##### 3. 用风险预算估算数量，同时限制可用现金

初始资金设为 `1_000_000`，每个新单位的名义风险预算为初始资金的 `1%`。在 2N 止损距离下，数量近似为预算除以 `2*N`，再按 100 股取整；这与某些以 1N 定义 unit 的实现不同。

```python
ACCOUNT = 1_000_000
RISK_PCT = 0.01
FEE = 0.0013

def unit_size(price, n_value, available_cash):
    if not np.isfinite(n_value) or n_value <= 0 or price <= 0:
        return 0
    risk_shares = ACCOUNT * RISK_PCT / (2 * n_value)
    affordable = available_cash / (price * (1 + FEE))
    shares = min(risk_shares, affordable)
    return max(int(shares // 100) * 100, 0)
```

现金限制很重要。只算风险数量却不检查资金，可能让现金变成负数，悄悄引入未说明的融资。这里固定使用初始资金预算，没有随权益变化动态调整，也没有组合层面的相关性或总风险限制。

100 股取整是教学近似，并非覆盖所有证券板块、所有买卖方向的完整申报规则。复权价格用于研究也会带来现金与真实股数的解释差异；若做精确账户账本，应处理不复权成交价、分红送转和持仓变化。

##### 4. 用前一日信息驱动次日开盘事件

循环中先处理退出，退出当天不再加仓，避免同一开盘先买后卖。止损和加仓距离采用上一交易日已完成的 N，是一种动态波动阈值；没有实现逐个单位独立止损。

```python
cash = float(ACCOUNT)
shares = 0
entry_price = 0.0
last_add_price = 0.0
units = 0
records = []
orders = []

for i in range(21, len(df)):
    o = float(df["open"].iloc[i])
    c = float(df["close"].iloc[i])
    n_value = float(df["N"].iloc[i - 1])
    sig_hi = df["hi20"].iloc[i - 1]
    sig_lo = df["lo10"].iloc[i - 1]
    previous_close = df["close"].iloc[i - 1]
    date = df["trade_date"].iloc[i]

    if shares > 0:
        stop = np.isfinite(n_value) and o <= entry_price - 2 * n_value
        channel_exit = pd.notna(sig_lo) and previous_close < sig_lo
        if stop or channel_exit:
            cash += shares * o * (1 - FEE)
            orders.append((date, "sell", shares, o))
            shares, units = 0, 0
            entry_price, last_add_price = 0.0, 0.0
        elif np.isfinite(n_value) and n_value > 0 and units < 4 and o >= last_add_price + 0.5 * n_value:
            quantity = unit_size(o, n_value, cash)
            if quantity > 0:
                shares += quantity
                cash -= quantity * o * (1 + FEE)
                last_add_price = o
                units += 1
                orders.append((date, "add", quantity, o))
    elif pd.notna(sig_hi) and previous_close > sig_hi:
        quantity = unit_size(o, n_value, cash)
        if quantity > 0:
            shares = quantity
            cash -= quantity * o * (1 + FEE)
            entry_price = last_add_price = o
            units = 1
            orders.append((date, "buy", quantity, o))

    records.append({"trade_date": date, "equity": cash + shares * c})
```

这段逻辑明确了 `i-1` 日收盘判断和 `i` 日开盘执行的先后顺序。但止损这里只在开盘检查，没有模拟盘中触及止损；加仓同样只在开盘最多执行一个单位，跳空跨过多个 0.5N 不会补齐全部档位。

因此，“设置了 2N”并不等于实际亏损必然限制在预算内。跳空、无法成交和滑点都可能扩大损失；模型里省略的约束，必须在解释结果时继续保留。

##### 5. 在相同观察区间报告绩效

权益用现金加收盘持仓市值计算。观察期末没有强制清仓，因此最后的未实现盈亏包含在权益中，终点卖出费用尚未扣除。

```python
result = pd.DataFrame(records)
if result.empty:
    raise ValueError("样本不足，无法形成回测记录")
eq = result["equity"].astype(float)
ratio = eq.iloc[-1] / ACCOUNT
total = ratio - 1
years = len(eq) / 252
cagr = ratio ** (1 / years) - 1 if ratio > 0 else float("nan")
peak = eq.cummax().clip(lower=ACCOUNT)
mdd = (eq / peak - 1).min()

start_open = float(df["open"].iloc[21])
bench_shares = int((ACCOUNT / (start_open * (1 + FEE))) // 100) * 100
bench_cash = ACCOUNT - bench_shares * start_open * (1 + FEE)
bench_equity = bench_cash + bench_shares * float(df["close"].iloc[-1])
bench_return = bench_equity / ACCOUNT - 1
print(
    f"简化海龟 收益{total:.2%} 年化{cagr:.2%} 回撤{mdd:.2%} | "
    f"同区间买入持有{bench_return:.2%} | 成交记录{len(orders)}条"
)
```

基准从与策略观察相同的第 21 行开盘开始，使用相同的买入费用和整手近似，终点同样按收盘估值而不清仓。这样比“策略从一个日期开始、基准从另一个收盘开始”更容易解释；仍未覆盖真实税费或全部公司行为。

年化采用 252 个交易日的近似尺度，不能忽略短样本带来的不稳定性。还应保存订单明细，检查加仓、现金和退出条件，而不是只看最后的年化与回撤。

##### 6. 距离真实交易还缺哪些条件

前复权数据有助于统一价格连续性，复现仍需留档价格快照和参数。精确成交模拟还要处理 A 股 T+1、停牌、涨跌停、整手规则、滑点、冲击成本及实际费用。本文的 `FEE=0.0013` 只是比例假设，不是任何账户费率声明。

20/10、2N、0.5N 和 4 单位是本模型的明确参数。其他海龟实现还可能采用 55/20、不同 N 平滑、盈利交易过滤或不同停止规则。改参数应做多证券、多区间及样本外验证，而不是不断调整直到一段历史表现满意。

只做多与空仓，也不同于可以双向交易的原始趋势系统。证券范围、存续状态和组合风险限制会改变回测结论，不能把单只行情上的演示当成一套完整实盘系统。

##### 7. FAQ

**Q：1. N 是什么，如何决定头寸？**

**A：** 这里是 20 日 TR 的简单均值。以 2N 作为止损距离时，用风险预算除以 2N 估算数量，再受现金和取整限制；这是明确简化的风险定义，不等于所有海龟实现的 unit 公式。

**Q：2. 为什么趋势上涨后还要加仓？**

**A：** 加仓让持仓随趋势发展，但也会增加总暴露。示例每上涨 0.5N 最多加一个单位、总计不超过 4 个，退出优先；它不保证回撤受控，仍要检查组合风险和跳空影响。

**Q：3. 一定要 20 日突破、10 日退出吗？**

**A：** 这是所选模型的一组参数，另有 55/20 等系统。参数、过滤、ATR 平滑和止损实现必须一起说明，比较时应做稳健性检验，不能只比较最优历史收益。

**Q：4. 多标的研究需要什么行情条件？**

**A：** 需要有效 API Key、足够历史覆盖和相应批量或整池权限，当前账号授权及官方说明为准。`klines.batch`、`universes` 的调用示例不代表已拥有固定额度或套餐能力。

##### 8. 小结

简化海龟研究至少要把通道、波动数量、加仓、退出、费用与时间顺序放在同一套账本里。用前一日信息决定次日开盘动作，限制现金并优先退出，再按同区间报告净值和基准。对未实现的盘中止损与 A 股成交规则保持明确，才能知道回测结论适用到哪里。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
