# QuantDash 2026-12-06 文章合稿

时区：Asia/Shanghai；共14篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · test-180000

<!-- article:2026-12-06_test-180000_A_csdn -->
#### CSDN

来源：Sheet2 第34行｜AlphaFeed 标的池（universes）全解：CN_Stock / CN_ETF与权限边界

标题：QuantDash 标的池快照实用指南：全市场扫描与自选查询

摘要：用 universes 拉取股票或 ETF 整池快照，理解返回字段、权限限制和扫描频率，并用 symbols 查询少量跨市场标的。

正文：

市场扫描工具首先要决定数据范围。若任务是计算全 A 股当日涨跌幅分布，逐个传入证券代码会让程序承担维护列表和拼接结果的工作。QuantDash 的 `quotes.get` 可接受 `universes`，返回整池快照；若输入本来就是几只自选证券，直接传 `symbols` 更清楚。

##### 1. 获取 A 股和 ETF 快照

```python
from quantdash import QuantDash
qd = QuantDash()

cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 全 A，历史示例 ≈5578 行
etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)    # ETF，历史示例 ≈1632 行
```

| 池名 | 范围 | 历史示例结果 |
| --- | --- | --- |
| CN_Stock | 全 A 股 | 约 5578 行 |
| CN_ETF | 境内 ETF | 约 1632 行 |
| US_Stock | 美股 | 示例账号整池调用触发 PermissionError |
| HK_Stock | 港股 | 示例账号整池调用触发 PermissionError |

设置 `to_dataframe=True` 可以直接获得适合排序、过滤和聚合的表格。快照每行含 `symbol`、`region`、`last_price`、`prev_close`、`open`、`high`、`low`、`volume`、`amount`，以及 `ext.change_pct`、`ext.amplitude` 和 `ext.turnover_rate` 等扩展字段。百分比按小数表示，例如涨幅超过 3% 应用阈值 `0.03`。ETF 有相似的快照结构，但扫描时要将它和个股分开，避免套用相同的涨跌停规则。

##### 2. 按代码获取小范围快照

```python
# 按代码查询与整池查询分别授权
us = qd.quotes.get(symbols="AAPL.US")[0]["last_price"]     # 历史示例可取
hk = qd.quotes.get(symbols="00700.HK")[0]["last_price"]    # 历史示例可取
many = qd.quotes.get(symbols=["AAPL.US", "00700.HK", "600519.SH"])  # 跨市场混取
```

| 任务 | 选择 |
| --- | --- |
| 全 A 股横截面 | `universes="CN_Stock"` |
| 扫描 ETF | `universes="CN_ETF"` |
| 全量美股、港股 | 先核对整池权限 |
| 少量跨市场自选 | `symbols=[...]`，建议每次不超过 20 个 |
| 需要 DataFrame | 增加 `to_dataframe=True` |

整池是一次较大的请求。历史示例观察到约每分钟 10 次的频率边界，生产配置仍应以账号权限和实际限流为准。行数随上市、退市及 ETF 增减浮动，检查批处理健康度时要保存实收行数，避免把示例值硬编码为成功条件。

##### 3. 常见问题

**Q：首次接入该检查哪些池？**

**A：** 分别检查 `CN_Stock` 和 `CN_ETF`，记录真实行数。其他市场的整池权限独立验证。

**Q：为什么美股整池报 PermissionError？**

**A：** 账号可能未开通 universe 模式。若只盯几只证券，可验证相应的 `symbols` 查询权限。

**Q：全 A 股是不是固定 5578 条？**

**A：** 不是固定值。按当次 DataFrame 长度统计，上市和退市都会改变数量。

**Q：可以做 ETF 轮动吗？**

**A：** 快照可作为当期观察输入，轮动计算还需取得相同标的的历史数据。

**Q：全市场查询是否收费？**

**A：** 调用需要 API Key。整池访问和额度依当前账号与官方说明确定。

实现时以查询范围选择参数，再检查权限、实收行数、字段单位和轮询频率。SDK 使用方式见 [Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)。

---

<!-- article:2026-12-06_test-180000_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第34行｜Tushare 前复权回测对不上/不可复现？前复权陷阱与正确做法

标题：Tushare 前复权回测难复现：如何保存可重建的价格序列

摘要：用前后复权的基准差异解释历史价格重算，并给出后复权和原始价加工两条可审计路径。

正文：

同一个策略、同一段回测区间，隔一周重拉 Tushare 前复权数据后，信号和收益可能与存档不同。前复权以最新价格为锚，最新收盘等于原始收盘。其后发生新的除权除息时，历史价格要按新的基准重新换算。若直接从当前数据源回推过去，还可能把当时尚未发生的公司行为带进历史计算。

历史示例中，`600519.SH` 最新收盘在不复权和前复权口径下同为 1335.0，后复权约为 10238.85。这组价格用于说明基准差异，不能当作当前行情。后复权把基准留在早期，新除权事件影响后续序列；供应商若回补历史或修订因子，已有数值仍可能变更。

##### 1. 按用途挑选口径

| 口径 | 基准 | 新除权对已有历史的影响 | 典型用途 |
| --- | --- | --- | --- |
| `none` | 实际成交价 | 无复权重算 | 对账 |
| `forward`（qfq） | 最新价格 | 会重算 | 看当前走势 |
| `backward`（hfq） | 早期价格 | 通常不因新事件重算 | 回测 |
| `forward_additive` | 最新基准的加法口径 | 会重算 | 需要加法价差 |
| `backward_additive` | 早期基准的加法口径 | 通常不因新事件重算 | 需要加法价差 |

##### 2. 使用后复权或保存原始价与因子

```python
from quantdash import QuantDash

qd = QuantDash()
df = qd.klines.get("600519.SH", period="1d", count=1000,
                   adjust="backward", to_dataframe=True)

raw = qd.klines.get("600519.SH", period="1d", count=1000,
                    adjust="none", to_dataframe=True)
factors = qd.klines.ex_factors(["600519.SH"], to_dataframe=True)
```

方案 A 把 `df` 用作回测输入，仍应把实际时间窗和数据版本与输出一起留档；固定 `count=1000` 会随抓取日期滚动。方案 B 存档 `raw` 和因子长表中的 `symbol`、`timestamp`、`trade_date`、`ex_factor`，按同一证券和生效日对齐，并记录采用的方向、基准与算法。乘法口径下，应按该方向及基准归一化因子，再用原始价乘对应因子；加法口径另行处理。示例给出了原始输入和因子获取代码，因子方向和空值处理须按接口数据校验。

跨源比较时，Tushare 和 QuantDash 的因子算法可能不同。应测试同源数据能否复现策略计算，并单独对账成交价。QuantDash 获取的是交易型行情；财务与参考数据要保留其他来源。

##### 3. 常见问题

**Q：回测选前复权还是后复权？**

**A：** 优先用后复权，或留存原始价和因子。看当前走势时仍可使用前复权。

**Q：旧存档为何与重新下载不同？**

**A：** 先核对期间是否有新的公司行为，最新基准变动会重算前复权历史。

**Q：复权后应和 Tushare 逐值一致吗？**

**A：** 各数据源因子口径可能不同，应核对时间和方向，并以同源复现为目标。

**Q：除权因子表包含什么？**

**A：** 包含 `symbol`、`timestamp`、`trade_date`、`ex_factor`。与原始行情一同留存后可审计换算。

前复权适合展示当前基准下的历史，回测归档优先保存不会随新事件被换锚的序列或可重建的原始输入。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_A_zhihu -->
#### 知乎

来源：Sheet2 第34行｜AlphaFeed 标的池（universes）全解：CN_Stock / CN_ETF与权限边界

标题：为什么 QuantDash 能查单只美股，却不一定能查全市场？

摘要：从跨市场自选与整池快照的权限差别出发，解释标的池的用途、字段和查询边界。

正文：

有两个看似相近的请求：给出苹果一家公司的最新价，以及列出整个美股市场的快照。它们可以调用同一个 `quotes.get`，但前者使用 `symbols`，后者使用 `universes`，服务端可以分别授权。历史示例中 `AAPL.US` 与 `00700.HK` 都能按代码取到最新价，美股和港股整池请求却收到 `PermissionError`。

##### 1. 先弄清楚手里的输入

若只关心当日自选的现价，只需提交证券代码。自选列表允许跨市场组合，例如把 A 股代码 `600519.SH` 与两只美港股放在一组。列表适合小规模请求，建议不超过 20 只。全市场筛选则不同：输入应该是由服务维护的池名，不必预先维护上千条代码。先初始化客户端并尝试整池，再对自选发起单独查询。

```python
from quantdash import QuantDash
qd = QuantDash()

cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 全 A，历史示例 ≈5578 行
etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)    # ETF，历史示例 ≈1632 行
```

```python
# 按代码查询与整池查询分别授权
us = qd.quotes.get(symbols="AAPL.US")[0]["last_price"]     # 历史示例可取
hk = qd.quotes.get(symbols="00700.HK")[0]["last_price"]    # 历史示例可取
many = qd.quotes.get(symbols=["AAPL.US", "00700.HK", "600519.SH"])  # 跨市场混取
```

| 想回答的问题 | 查询入口 | 历史示例 |
| --- | --- | --- |
| 哪些 A 股当日涨幅较大 | `universes="CN_Stock"` | 约 5578 行 |
| 哪些境内 ETF 处于强势 | `universes="CN_ETF"` | 约 1632 行 |
| 能否遍历美股或港股 | `US_Stock` 或 `HK_Stock` | 整池请求权限不足 |
| 我的自选品种最新价是多少 | `symbols` | 示例支持少量跨市场混查 |

##### 2. 读返回结果时要注意什么

用 `to_dataframe=True` 可以取得表格。基础字段包括 `symbol`、`region`、`last_price`、`prev_close`、`open`、`high`、`low`、`volume` 和 `amount`。扩展字段 `ext.change_pct`、`ext.amplitude`、`ext.turnover_rate` 是小数，用 `0.03` 表示 3%。股票和 ETF 的字段结构相近，交易规则仍应分别处理。

股票上市、退出和 ETF 数量变化会改变返回行数。做定时扫描时，可以记录请求模式、实际行数和是否遭遇限流。历史示例约每分钟 10 次触及频率边界，这个数量只能用于理解调用成本，实际频率按账号确认。

##### 3. 常见追问

**Q：买了某个账号权限就一定可以扫全部市场吗？**

**A：** 整池覆盖与额度按当前权限配置判断，调用需 API Key。先查账号实际能访问的池。

**Q：收到 `US_Stock` 的权限异常，有必要换代码格式吗？**

**A：** 池名与证券代码是两种入口。若任务只需苹果的价格，改用 `symbols="AAPL.US"` 并核对该项权限。

**Q：为何两次扫描的全 A 行数不同？**

**A：** 标的集合本身会变。约 5578 行只是样本，不适合当作长期固定规模。

**Q：ETF 轮动可以只靠这一张表吗？**

**A：** 快照适合当期筛选；若轮动规则依赖历史收益，还需要历史数据。

**Q：常用的国内池怎么选？**

**A：** A 股用 `CN_Stock`，ETF 用 `CN_ETF`，两个池分别统计。其他市场先核实整池授权。

查询入口选对后，权限错误就容易解释，指标计算也能建立在明确的证券范围内。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_A_juejin -->
#### 稀土掘金

来源：Sheet2 第34行｜AlphaFeed 标的池（universes）全解：CN_Stock / CN_ETF与权限边界

标题：实现行情扫描器：用 QuantDash 区分整池和自选快照

摘要：以扫描器的数据接入为例，对比整池和自选查询，说明字段、阈值、权限与运行边界。

正文：

一个行情扫描器通常有两种输入：一个由业务选定的市场池，或者一个明确的证券列表。可以把查询模式做成配置，让全市场排行走 `universes`，自选卡片走 `symbols`。后续再按相同字段建立处理逻辑，权限和请求规模则各自记录。

##### 1. 初始化并拉取整池结果

```python
from quantdash import QuantDash
qd = QuantDash()

cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 全 A，历史示例 ≈5578 行
etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)    # ETF，历史示例 ≈1632 行
```

| 输入配置 | 得到的数据 | 历史观察 |
| --- | --- | --- |
| `CN_Stock` | A 股整池快照 | 约 5578 行 |
| `CN_ETF` | ETF 整池快照 | 约 1632 行 |
| `US_Stock` | 美股整池快照 | 示例账号出现 PermissionError |
| `HK_Stock` | 港股整池快照 | 示例账号出现 PermissionError |

整池用于计算盘面统计或排序。表格中的行数只说明样本规模，不应用于分配固定长度的数组。以当次返回结果为准，记录行数和请求时间，能帮助排查证券范围或数据量的变化。

##### 2. 让自选入口共用解析逻辑

```python
# 按代码查询与整池查询分别授权
us = qd.quotes.get(symbols="AAPL.US")[0]["last_price"]     # 历史示例可取
hk = qd.quotes.get(symbols="00700.HK")[0]["last_price"]    # 历史示例可取
many = qd.quotes.get(symbols=["AAPL.US", "00700.HK", "600519.SH"])  # 跨市场混取
```

| 输入条件 | 请求形式 | 结果使用方式 |
| --- | --- | --- |
| 已知几只证券 | `symbols=[...]` | 可混用不同市场代码，建议每批至多 20 只 |
| 扫描全部 A 股或 ETF | `universes=...` | 一次处理整个池 |
| 准备做列运算 | `to_dataframe=True` | 直接获取表格和扩展列 |
| 扫描完整美股或港股 | 对应池名 | 将权限检查作为接入步骤 |

解析时可以使用 `symbol`、`region`、`last_price`、`prev_close`、`open`、`high`、`low`、`volume` 和 `amount` 等字段；涨跌幅、振幅、换手率来自 `ext.change_pct`、`ext.amplitude`、`ext.turnover_rate`。阈值比较用小数，例如 `ext.change_pct > 0.03`。将 ETF 与股票分开计算，尤其是依赖交易限制的筛选条件。整池抓取数据量大，历史示例中观察到约 10 次/分钟的限制，实际执行要依据账号额度设置轮询。

##### 3. 接入时的常见问题

**Q：完整的国内扫描最少要区分哪些池？**

**A：** 股票和 ETF 各有一个入口，分别传 `CN_Stock` 和 `CN_ETF`。

**Q：整池报权限错误，还能给用户看单个港股吗？**

**A：** 可以单独验证按代码模式，例如请求 `00700.HK`。示例中单只和整池分别受控。

**Q：怎样写全 A 数量监控？**

**A：** 用结果长度建立时序观察。约 5578 是历史示例规模，不能当成固定基线。

**Q：ETF 快照可以接入轮动模块吗？**

**A：** 可以作为当前切面，历史指标由 ETF 历史序列计算。

**Q：调用条件和费用去哪核对？**

**A：** 使用有效 API Key；整池权限、额度及费用均以账号和现行官方说明为准。

先确定查询范围，再分别控制请求频率和指标解释，能让同一个扫描器处理全市场和自选场景。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · test-180000

<!-- article:2026-12-06_test-180000_B_csdn -->
#### CSDN

来源：Sheet2 第35行｜efinance 和 Baostock 哪个好？两个免费 A 股数据库对比

标题：搭建 A 股取数脚本：Baostock、efinance 如何分工

摘要：从历史回测到实时快照对照两套免费工具，示例展示如何接入统一字段的交易型行情。

正文：

一套 A 股取数脚本往往要解决三件事：下载历史线、取东方财富口径的资金流、为盘中面板更新现价。把这三项拆开，选库就有具体标准。Baostock 是免注册的历史服务，提供日、周、月和分钟线、除权除息及部分财务。efinance 是东方财富接口的开源封装，能取股票、基金、债券行情与资金流。代码可以同时接入两者。

##### 1. 按接口能力分配任务

| 维度 | Baostock | efinance |
| --- | --- | --- |
| 数据来源 | 开源历史数据服务 | 封装东方财富接口 |
| 接入 | 无需注册，调用空 `bs.login()` | 无需注册 |
| 历史 K 线 | 日、周、月及 5～60 分钟 | 支持历史行情 |
| 实时 | 不提供 | 部分东方财富口径行情 |
| 资金流 | 不提供 | 可按东方财富口径查询 |
| 复权 | 参数控制 | 参数控制 |
| 字段及类型 | 多为字符串 | 常见中文列名 |
| 变化来源 | 历史接口较稳定，取数偏慢 | 上游改版、限流可能导致失败 |
| 五档及多市场 | 不覆盖这一组合 | 能力有限，以 A 股为主 |

回测先检查日历与字段，Baostock 的 `open`、`high`、`low`、`close` 常需要 `astype(float)` 才能做数值运算。轻量监控可从 efinance 取得行情与资金流，若调用突然失效，可检查版本并用 `pip install -U efinance` 更新，再核对上游响应。两边的复权因子未必同口径，回测应固定来源、复权方向和快照日期。

##### 2. 补足快照、盘口和跨市场数据

```python
from quantdash import QuantDash
qd = QuantDash()

# 后复权日线，统一英文列、带类型（不用再 astype）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="backward", to_dataframe=True)

# 实时快照（Baostock 无、efinance 有限）
q = qd.quotes.get(symbols="600519.SH")[0]

# 多市场一套代码（两者都弱）
us = qd.klines.get("AAPL.US", period="1d", count=5, to_dataframe=True)
```

第一段使用 `600519.SH` 的 60 根后复权日线，返回统一英文列和数值类型。第二段按相同证券代码取快照，第三段用 `AAPL.US` 取 5 根日线，适合展示统一接口如何覆盖多个市场。若策略要五档盘口，先检查交易型数据服务与账号是否覆盖所需市场。财务和宏观应保留 Baostock、efinance 或其他合适来源。

##### 3. 常见问题

**Q：做日频回测能只装 Baostock 吗？**

**A：** 历史线通常够用，先转数值类型并核对复权口径。若需要盘中信息，另接数据源。

**Q：东方财富口径资金流从哪个库取？**

**A：** 用 efinance。Baostock 的历史行情接口没有这项资金流。

**Q：同时使用两个库会冲突吗？**

**A：** 可以分别维护历史与资金流的数据入口，注意表内标识来源。

**Q：已有免费数据为何还需要其他 API？**

**A：** 只有业务确实依赖多市场、实时快照、五档或一致字段时，才需要补上这些能力。

**Q：示例调用涉及费用吗？**

**A：** 两个社区工具可免费使用。QuantDash 调用需要 API Key，权限和额度查官方当前说明。

历史、资金流、交易型行情分别归位后，升级上游库只影响对应的接口。 [Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第35行｜AkShare 和 Tushare 哪个好？区别、场景与选型

标题：AkShare 与 Tushare 如何选：覆盖、积分与交易型行情

摘要：比较 AkShare、Tushare 与 QuantDash 的数据定位，并给出基本面、宏观和实时行情的组合方式。

正文：

选择量化数据源之前，先列出所需数据。财务三大表和结构化基础数据适合从 Tushare 入手；宏观、行业、基金、期货和另类数据可以用 AkShare；需要快照、五档盘口或跨市场行情时，评估专门的交易型接口。一个项目可以按数据类别混用这些工具。

##### 1. 三类数据源的接口边界

Tushare Pro 由服务端按积分和权限提供数据，财务、参考数据丰富，部分复权或分钟接口需要额外权限。AkShare 是开源聚合库，覆盖新浪、东方财富等多种上游页面与接口，上游改版或限流会传导到取数脚本。QuantDash 主要提供行情快照、盘口、K 线和除权因子，覆盖 A 股、美股、港股。

| 维度 | Tushare | AkShare | QuantDash |
| --- | --- | --- | --- |
| 来源 | 社区服务端 | 公开页面及第三方接口 | 行情 API |
| 覆盖 | 行情、财务、参考 | 宏观、行业、基金、期货等 | 交易型行情 |
| 接入 | 积分及权限 | 开源免费 | API Key 与账号权限 |
| 复权 | qfq/hfq，受权限约束 | 视接口参数 | adjust 五种口径 |
| 实时与盘口 | 能力有限 | 取决于上游接口 | 快照、五档，历史示例约 3 秒刷新 |
| 市场 | A 股为主 | 较广，按各接口 | A/US/HK |
| 字段和异常 | 依接口变化 | 依上游变化 | 统一英文列、类型化异常 |
| 财务、另类 | 财务与参考丰富 | 另类覆盖广 | 财务、龙虎榜、北向、研报不覆盖 |

##### 2. 交易型行情接入示例

```python
from quantdash import QuantDash

qd = QuantDash()
df = qd.klines.get("600519.SH", period="1d", count=250,
                   adjust="forward", to_dataframe=True)
q = qd.quotes.get(symbols="600519.SH")
allcn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
```

日线返回包括 `open`、`high`、`low`、`close`、`volume`、`amount`。最后两条请求分别按单个代码与整池取实时快照，刷新间隔和池权限以当前接口和账号为准。复权数据要固定来源和因子口径，跨源数值允许差异。遇到 AkShare 接口报错可先核对上游与库版本，必要时运行 `pip install -U akshare`。Tushare 的分钟线、复权及高频需求要逐项检查权限。

##### 3. 常见问题

**Q：只能在 AkShare 和 Tushare 中二选一吗？**

**A：** 可让 Tushare 处理财务数据、AkShare 补足宽口径资料，再按需求接交易型行情。

**Q：日线入门怎么开始？**

**A：** 先用所需权限能覆盖的历史日线工具。等到确实需要盘中快照或跨市场再扩展。

**Q：QuantDash 免费额度能覆盖什么？**

**A：** 调用需要 API Key，可用接口和额度以最新账号及官方说明为准。

**Q：为何财务数据要留在其他接口？**

**A：** QuantDash 聚焦交易型行情。财务、另类材料继续由 Tushare 或 AkShare 提供。

选型可以落实到每张表和每个刷新任务，财务、宏观和行情分别检查覆盖与维护成本。 [Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_B_zhihu -->
#### 知乎

来源：Sheet2 第35行｜efinance 和 Baostock 哪个好？两个免费 A 股数据库对比

标题：efinance 和 Baostock 哪个适合你？先看要回答的行情问题

摘要：以历史回测、东财资金流和盘中监控三类需求解释选库原则，以及两种免费工具的边界。

正文：

如果问题是「这只股票过去五年的周线怎么走」，优先看 Baostock；如果问题是「东方财富显示的资金流如何」，优先看 efinance。两者免费，但数据来源和接口边界不同。Baostock 走开源历史数据服务，可查询除权除息和部分财务，代码里有一个无需注册的登录步骤。efinance 包装东方财富的接口，覆盖股票、基金、债券等行情，数据跟随上游网站。

##### 1. 把选型拆成几个实际问题

| 维度 | Baostock | efinance |
| --- | --- | --- |
| 数据来源 | 开源历史数据服务 | 封装东方财富接口 |
| 接入 | 无需注册，调用空 `bs.login()` | 无需注册 |
| 历史 K 线 | 日、周、月及 5～60 分钟 | 支持历史行情 |
| 实时 | 不提供 | 部分东方财富口径行情 |
| 资金流 | 不提供 | 可按东方财富口径查询 |
| 复权 | 参数控制 | 参数控制 |
| 字段及类型 | 多为字符串 | 常见中文列名 |
| 变化来源 | 历史接口较稳定，取数偏慢 | 上游改版、限流可能导致失败 |
| 五档及多市场 | 不覆盖这一组合 | 能力有限，以 A 股为主 |

历史研究最常见的坑是类型：把字符串直接排序或做涨跌计算会偏离预期。下载 Baostock 数据后应先确认日期与复权字段，再将 OHLC 等字段转换成数值。efinance 获取资金流方便，但如果上游改版、列发生变化或被限流，需要先确认库版本，必要时升级，再对字段做检查。跨源数据即使都标成后复权，也可能因为因子不同而有数值差别。

##### 2. 当任务需要跨市场和盘口

```python
from quantdash import QuantDash
qd = QuantDash()

# 后复权日线，统一英文列、带类型（不用再 astype）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="backward", to_dataframe=True)

# 实时快照（Baostock 无、efinance 有限）
q = qd.quotes.get(symbols="600519.SH")[0]

# 多市场一套代码（两者都弱）
us = qd.klines.get("AAPL.US", period="1d", count=5, to_dataframe=True)
```

上面的市场例子分别保留 A 股后复权历史、A 股快照和美股最近 5 根日线。对实时扫描与盘口有要求时，可以单独评估 QuantDash 之类的行情 API，把历史实验或财务数据仍交给适合的来源。统一的英文列和类型可以减少计算前的字段适配；财务和宏观需要根据研究范围另选来源。

##### 3. 常见追问

**Q：把 Baostock 和 efinance 都装上会不会多余？**

**A：** 若同一研究既要长历史又要东财资金流，两者各自负责一类数据，使用价值明确。

**Q：哪一个支持查资金流？**

**A：** efinance 有东方财富口径的资金流，Baostock 没有对应入口。

**Q：只回放过去的日线策略，需要实时接口吗？**

**A：** 不需要。Baostock 的历史覆盖通常可以完成该任务，先处理字符串字段和复权。

**Q：免费库什么时候会碰到边界？**

**A：** 跨 A 股、美股、港股并需要统一字段，或对盘口、实时快照有要求时，需要另行验证交易型数据源。

**Q：补充行情 API 有费用吗？**

**A：** 调用需要 API Key，覆盖、额度和费用按当前官方说明核对。

历史和资金流在同一项目中完全可以并存。将行情源写进数据记录，遇到差异时就能判断是上游变化还是计算问题。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_B_juejin -->
#### 稀土掘金

来源：Sheet2 第35行｜efinance 和 Baostock 哪个好？两个免费 A 股数据库对比

标题：为 A 股数据管道接入 Baostock 与 efinance：从字段到数据分层

摘要：从管道设计角度比较两库，检查类型、依赖和复权，并示范补入交易型数据。

正文：

做行情数据的输入层时，可以为历史 K 线、资金流和实时快照保留不同入口。这样，东方财富字段调整不会直接影响长期回测表。Baostock 提供日周月及分钟历史、除权除息和部分财务，适合批量训练前准备。efinance 可从东方财富取股票、基金、债券行情及资金流，适合按该口径补充观察数据。

##### 1. 确定每个入口应承诺什么

| 维度 | Baostock | efinance |
| --- | --- | --- |
| 数据来源 | 开源历史数据服务 | 封装东方财富接口 |
| 接入 | 无需注册，调用空 `bs.login()` | 无需注册 |
| 历史 K 线 | 日、周、月及 5～60 分钟 | 支持历史行情 |
| 实时 | 不提供 | 部分东方财富口径行情 |
| 资金流 | 不提供 | 可按东方财富口径查询 |
| 复权 | 参数控制 | 参数控制 |
| 字段及类型 | 多为字符串 | 常见中文列名 |
| 变化来源 | 历史接口较稳定，取数偏慢 | 上游改版、限流可能导致失败 |
| 五档及多市场 | 不覆盖这一组合 | 能力有限，以 A 股为主 |

清洗层可以先把 Baostock 的日期、字符串 OHLC 和复权方式转换成内部一致类型，再交给指标层。对于 efinance，应在入口验证中文列是否仍匹配预期；调用异常时检查限流、上游页面和库版本，必要时 `pip install -U efinance`。两类数据分开存储，再以证券、日期建立关联。尤其不要把不同供应商的复权价格直接拼成一个连续序列。

##### 2. 为实时和跨市场保留行情接口

```python
from quantdash import QuantDash
qd = QuantDash()

# 后复权日线，统一英文列、带类型（不用再 astype）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="backward", to_dataframe=True)

# 实时快照（Baostock 无、efinance 有限）
q = qd.quotes.get(symbols="600519.SH")[0]

# 多市场一套代码（两者都弱）
us = qd.klines.get("AAPL.US", period="1d", count=5, to_dataframe=True)
```

这段代码用后复权口径请求 60 条 A 股日线，按代码取得 A 股快照，再复用 K 线入口查询 5 条美股日线。若应用要求实时、五档及跨市场统一字段，可验证这类接口覆盖。QuantDash 的功能范围是交易型行情，财务和宏观字段仍由单独的数据源提供。适配时保留数据来源和复权方式，便于复跑时核对。

##### 3. 接入检查问答

**Q：Baostock 能直接供回测模块用吗？**

**A：** 先转换字符串字段并验证日期与复权口径，再把历史表交给回测；盘中快照另接。

**Q：要给界面加东财资金流模块，应该调什么？**

**A：** 使用 efinance。Baostock 的接口集中在历史、参考与部分财务数据。

**Q：怎么同时用两套库？**

**A：** 建立独立的历史和资金流入口，在存储层明确来源，再按实际需要联表。

**Q：还有必要接专门的行情服务吗？**

**A：** 当产品需要实时刷新、五档盘口或 A 股以外统一字段时，再按这些需求评估服务。

**Q：使用行情接口前需要什么？**

**A：** 准备有效 API Key，确认账户权限和额度，费用以官方现行说明为准。

把上游差异留在输入层，指标层就可以用明确的字段和计算口径。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## C组

### 第1篇 · test-180000

<!-- article:2026-12-06_test-180000_C_csdn -->
#### CSDN

来源：Sheet2 第36行｜用 Polars 快速分析 A 股 K 线：比 pandas 更快的列式处理

标题：用 Polars 分析 A 股 K 线：从 Pandas 表到分组指标

摘要：以 120 根后复权日线为例完成 Polars 转换、聚合、MA5 和多标的统计。

正文：

做单只证券的日线分析时，pandas 已经够用。需要对几千只证券反复做滚动计算和聚合时，可以测量 Polars 在目标任务上的耗时和内存。它以 Rust 为基础，使用列式 Arrow 内存结构，可以并行计算；用 LazyFrame 还能把执行计划交给优化器。

##### 1. 取后复权数据并转换

先准备 `quantdash`、`polars` 和 `pyarrow`。SDK 的 `to_dataframe=True` 返回 pandas，传入 `pl.from_pandas()` 后才进入 Polars 表达式计算。存在字符串日期等对象列时尤其要安装 PyArrow。

```python
import polars as pl
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get("600519.SH", period="1d", count=120,
                   adjust="backward", to_dataframe=True)   # 分析用后复权
pf = pl.from_pandas(df)   # 需要 pyarrow：pip install polars pyarrow
```

##### 2. 检查聚合口径

```python
agg = pf.select([
    pl.col("close").mean().round(2).alias("avg"),
    pl.col("high").max().alias("mx"),
    pl.len().alias("n"),
]).to_dicts()[0]
# 历史示例 {'avg': 9827.46, 'mx': 11355.54, 'n': 120}
```

`avg` 取收盘均值并保留两位小数，`mx` 取最高价列最大值，`n` 是行数。在 120 行的历史示例中三者分别为 9827.46、11355.54 和 120。不同下载时点的近 120 根日线可能不同。

##### 3. 按交易日期计算滚动窗口

```python
pf = pf.sort("trade_date").with_columns(pl.col("close").rolling_mean(5).alias("ma5"))
print(pf.select(["trade_date", "close", "ma5"]).tail(1).to_dicts())
# 末行 ma5 历史示例 ≈ 10908.54
```

滚动计算按行序进行，先保证 `trade_date` 升序。最初不足五行的位置没有完整 MA5，历史示例末行约 10908.54。不要把各证券混在同一未分组窗口里。

##### 4. 批量取数，再按证券聚合

```python
syms = ["600519.SH", "000001.SZ", "300750.SZ"]
batch = qd.klines.batch(syms, period="1d", count=120, adjust="backward",
                        max_workers=5, to_dataframe=True)
# 拼长表（含 symbol 列）后用 Polars 分组算指标
long = pl.concat([pl.from_pandas(d.assign(symbol=s)) for s, d in batch.items()])
per_symbol = long.group_by("symbol").agg([
    pl.col("close").mean().round(2).alias("avg_close"),
    pl.col("volume").sum().alias("vol_sum"),
])
# 每组一行，几千只标的时相对 pandas 更快
```

批量调用使用 3 个代码、日频、120 根、后复权和 5 个并发 worker。把每只证券写入 `symbol` 后拼成长表，再按证券计算平均收盘与成交量合计。成交量口径为手，成交额 `amount` 仅 A 股有对应量，示例口径下美港股为 0，跨市场使用时应先核对定义。

| 负载 | pandas | Polars |
| --- | --- | --- |
| 小样本 | 易上手、生态广 | 性能差距可能很小 |
| 大批量聚合及窗口 | 可用，耗时与内存要测 | 列式与并行可发挥作用 |
| 惰性执行 | 常规 DataFrame 即时执行 | LazyFrame 可优化执行计划 |
| SDK 数据接入 | 直接接收 | 用 from_pandas 转换 |

##### 5. 常见问题

**Q：必须通过 pandas 吗？**

**A：** SDK 表格走 pandas 后可用 `pl.from_pandas`，也可拿原始列表构建 Polars 表。

**Q：切换后能提速多少？**

**A：** 行数、分组、排序及窗口决定收益。小表收益有限，采用自己的大批量样本测量。

**Q：怎样延迟计算？**

**A：** 用 `.lazy()` 组织筛选与聚合，到 `collect()` 时执行。

**Q：行情取数是否需要付费？**

**A：** 调用需 API Key，权限、额度和费用以最新官方说明为准。

回放时固定后复权口径及样本范围，保留聚合结果供查验，再决定列式处理是否值得引入。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第36行｜从 AkShare 迁移到 AlphaFeed：接口对照与代码迁移指南

标题：从 AkShare 迁移交易型行情：代码、复权和字段对照

摘要：保留 AkShare 的宏观和基本面能力，逐项迁移日线、分钟线、快照、盘口和标的元数据。

正文：

把股票历史行情从 AkShare 接口迁走，首先会遇到证券代码和字段命名的变化。AkShare 通常传 `600519`，日线表返回中文列；QuantDash 使用 `600519.SH`，表格返回统一英文列。迁移可以按数据种类逐步完成，宏观、另类与基本面继续使用 AkShare。

##### 1. 建立接口对照

| 用途 | AkShare | QuantDash | 迁移点 |
| --- | --- | --- | --- |
| 历史日线 | `ak.stock_zh_a_hist(symbol="600519", adjust="qfq")` | `qd.klines.get("600519.SH", adjust="forward")` | 补交易所后缀 |
| 分钟线 | `ak.stock_zh_a_hist_min_em(...)` | `qd.klines.get(..., period="1m")` | 统一用 period，如 1m、5m |
| 全 A 快照 | `ak.stock_zh_a_spot_em()` | `qd.quotes.get(universes="CN_Stock")` | 核对整池权限 |
| 单只快照 | 单标的行情接口，如 `ak.stock_bid_ask_em(...)` | `qd.quotes.get(symbols="600519.SH")` | symbols 为关键字参数，示例刷新约 3 秒 |
| 五档 | 视上游行情接口而定 | `qd.depth.get("600519.SH")` | 保留盘口结构 |
| 标的元数据 | `ak.stock_info_a_code_name()` | `qd.instruments.get(...)` | 扩展字段可含股本、涨跌停价 |
| 宏观、另类、基本面 | 继续使用 | 不覆盖 | 保持原入口 |

##### 2. 对照前复权日线和全量快照

```python
import akshare as ak
from quantdash import QuantDash

ak_daily = ak.stock_zh_a_hist(symbol="600519", period="daily",
                             start_date="20240101", end_date="20241231",
                             adjust="qfq")
qd = QuantDash()
qd_daily = qd.klines.get("600519.SH", period="1d", count=250,
                         adjust="forward", to_dataframe=True)
spot = ak.stock_zh_a_spot_em()
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
```

第一个例子限定 2024 全年，第二个例子取近 250 根日线，做逐日对账时应先对齐区间。日线字段包括 `symbol`、`name`、`timestamp`、`trade_date`、`trade_time`、OHLC、`volume` 和 `amount`；全市场快照的扩展字段可用于涨跌幅、振幅和换手率。

##### 3. 切换时验证代码与错误处理

| 检查项 | AkShare | QuantDash |
| --- | --- | --- |
| 证券代码 | 常用无后缀 | .SH、.SZ、.BJ |
| 字段 | 中文且视接口而定 | 统一英文列和数据类型 |
| 复权 | qfq/hfq | forward/backward，另外有 none 和两种加法口径 |
| 故障 | 上游改版、限流或访问受限 | 鉴权、权限或限流响应，如 401/403/429；按 SDK 重试规则处理 |
| 覆盖 | 宏观及另类较广 | 交易型行情 |

沪市 6 开头、深市 0 或 3 开头、北交所部分 8 或 4 开头代码可作为初筛，可靠做法是用标的元数据核对交易所，不写死号段规则。把替换集中在代码解析和列映射，避免影响下游指标。

##### 4. 常见问题

**Q：日频研究有必要更换免费接口吗？**

**A：** 能接受上游变动时可继续用 AkShare。业务需要实时、批量和统一字段时，再评估对应 API 权限与成本。

**Q：怎样统一中文行情列？**

**A：** 建立日期、开盘、最高、最低、收盘、成交量、成交额到标准英文列的映射。

**Q：宏观和另类数据要一起迁吗？**

**A：** 保留 AkShare。新接口只承接已核对的交易型行情。

迁移验收重点是窗口、复权和字段对齐，再检查整池权限及盘口需求。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_C_zhihu -->
#### 知乎

来源：Sheet2 第36行｜用 Polars 快速分析 A 股 K 线：比 pandas 更快的列式处理

标题：A 股 K 线用 Polars 还是 pandas？从四步日线分析判断

摘要：用同一份后复权日线演示均值、滚动均线和多股票分组，说明何时值得换用 Polars。

正文：

当工作只是画一只股票最近 120 根日线时，pandas 的生态通常更方便。要是任务变成每日批量扫描数千只证券，列式处理、多线程与惰性执行可能带来收益。Polars 的 Rust 内核和 Arrow 内存结构适合把时间消耗集中在实际需要的列和分组上。可以先拿同一套日线验证计算口径，再比较速度。

##### 1. 两种工具各适合哪类工作

| 观察点 | pandas | Polars |
| --- | --- | --- |
| 学习和生态 | 示例及第三方支持多 | 生态在扩展 |
| 数十、数百行 | 一般足够 | 转换成本可能抵消收益 |
| 全市场扫描 | 批量窗口开销需要测量 | 列式与并行适合聚合窗口 |
| 查询优化 | 常用接口直接执行 | LazyFrame 可在 collect 时优化 |
| 数据入口 | SDK 直接返回 | 用 from_pandas 接收，准备 PyArrow |

##### 2. 用同一只股票核对取数与聚合

先以 `600519.SH`、后复权、120 根日线作为示例输入。安装 `polars`、`pyarrow` 和 `quantdash`，然后转换表格，字符串日期等对象列需要 Arrow 转换支持。

```python
import polars as pl
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get("600519.SH", period="1d", count=120,
                   adjust="backward", to_dataframe=True)   # 分析用后复权
pf = pl.from_pandas(df)   # 需要 pyarrow：pip install polars pyarrow
```

```python
agg = pf.select([
    pl.col("close").mean().round(2).alias("avg"),
    pl.col("high").max().alias("mx"),
    pl.len().alias("n"),
]).to_dicts()[0]
# 历史示例 {'avg': 9827.46, 'mx': 11355.54, 'n': 120}
```

该表达式分别计算收盘均值、最高价最大值和样本条数。历史示例给出 9827.46、11355.54、120。这些数值用于示范核对，取数日期和窗口变化时要用当次结果。

##### 3. 区分窗口计算和批量汇总

```python
pf = pf.sort("trade_date").with_columns(pl.col("close").rolling_mean(5).alias("ma5"))
print(pf.select(["trade_date", "close", "ma5"]).tail(1).to_dicts())
# 末行 ma5 历史示例 ≈ 10908.54
```

MA5 要求同一证券按交易日升序，示例末值约 10908.54。若输入没有排序，先按 `trade_date` 排，再计算 `rolling_mean(5)`。同一横截面里，不同证券的价格不能直接混入一个滚动窗口。

```python
syms = ["600519.SH", "000001.SZ", "300750.SZ"]
batch = qd.klines.batch(syms, period="1d", count=120, adjust="backward",
                        max_workers=5, to_dataframe=True)
# 拼长表（含 symbol 列）后用 Polars 分组算指标
long = pl.concat([pl.from_pandas(d.assign(symbol=s)) for s, d in batch.items()])
per_symbol = long.group_by("symbol").agg([
    pl.col("close").mean().round(2).alias("avg_close"),
    pl.col("volume").sum().alias("vol_sum"),
])
# 每组一行，几千只标的时相对 pandas 更快
```

批量步骤取 `600519.SH`、`000001.SZ`、`300750.SZ` 各 120 根后复权日线，`max_workers=5`，拼成长表后每只证券返回一行平均收盘和成交量总和。成交量按手，境外市场的 `amount` 在示例口径为 0，不能把它与 A 股金额直接比较。

##### 4. 常见追问

**Q：有统一的提速倍数吗？**

**A：** 小数据差距有限，规模、表达式和机器会影响结果。用目标数据量测试同一计算。

**Q：可少做一次 pandas 转换吗？**

**A：** 可读取原始列表并自行创建 Polars DataFrame；用 SDK 的 pandas 表就调用 `pl.from_pandas()`。

**Q：惰性表怎么用？**

**A：** 调用 `.lazy()`，串联同一套表达式，最后 `collect()` 获得结果。

**Q：行情 API 要什么权限？**

**A：** 需要有效 API Key，历史行情与批量读取的额度、费用由当前账号说明确定。

选择依据是处理负载。单只低频可以保留 pandas；批量分组与滚动值得单独用 Polars 比较。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## D组

### 第1篇 · test-180000

<!-- article:2026-12-06_test-180000_D_csdn -->
#### CSDN

来源：Sheet2 第37行｜用 OpenAI function calling 让模型查 A 股行情

标题：用 OpenAI function calling 查询 A 股：工具定义与本地分发

摘要：声明只读工具，校验模型传来的参数，在应用端获取最新价和后复权日线。

正文：

给模型接入 A 股行情，可以把工具定义和真实取数分成两层。模型读到函数名、参数与用途后发出调用请求；应用验证请求，再调用 QuantDash 并把结果回传。这样，最新价来自行情响应，涨跌幅、均线和排名也可以在应用端确定性计算。

##### 1. 声明两个只读工具

```python
tools = [
  {"type": "function", "function": {
     "name": "get_last_price",
     "description": "查询某只股票最新价。symbol 形如 600519.SH / AAPL.US / 00700.HK",
     "parameters": {"type": "object",
       "properties": {"symbol": {"type": "string"}},
       "required": ["symbol"]}}},
  {"type": "function", "function": {
     "name": "get_daily_closes",
     "description": "取某只股票最近 count 根后复权日线收盘价",
     "parameters": {"type": "object",
       "properties": {"symbol": {"type": "string"},
                      "count": {"type": "integer"}},
       "required": ["symbol"]}}},
]
```

这段定义采用 Chat Completions 的嵌套工具格式。若使用 Responses API，工具外形及消息往返按其接口约定调整。第一个工具返回最新价；第二个请求最近 `count` 根后复权日线，`count` 省略时由应用使用 20。

##### 2. 校验参数，再调行情 SDK

```python
from quantdash import QuantDash
qd = QuantDash()   # 读环境变量 QUANTDASH_API_KEY，别硬编码

def dispatch(name, args):
    if name == "get_last_price":
        return qd.quotes.get(symbols=args["symbol"])[0]["last_price"]
    if name == "get_daily_closes":
        df = qd.klines.get(args["symbol"], period="1d",
                           count=args.get("count", 20), adjust="backward",
                           to_dataframe=True)
        return [round(float(x), 2) for x in df["close"].tolist()]
    raise ValueError(f"unknown tool {name}")

# 历史示例：dispatch("get_last_price", {"symbol":"600519.SH"}) -> 1446.44
```

调用层应先把 `function.arguments` 的 JSON 字符串解码为对象，确认函数名在白名单内，并验证 `symbol` 的证券代码与交易所后缀。可以要求输入 `600519.SH`、`AAPL.US` 或 `00700.HK` 这种明确格式，缺后缀时返回可理解的错误或通过可靠元数据补齐。生产环境还应验证 `count` 为正整数并限制上限，处理无返回行、权限异常和限流。历史示例中最新价为 1446.44，并验证过查询 5 条收盘；数值随查询时点和复权口径变化。

##### 3. 将结果按调用返回给模型

```python
# 1. 把 tools 传给 chat.completions / responses 接口
# 2. 若返回 tool_calls：对每个 call 解析 name+arguments(JSON) -> dispatch()
# 3. 把工具结果作为 role=tool 消息回传 -> 模型二次生成最终回答
```

| 工具 | 取数方式 | 适合返回 |
| --- | --- | --- |
| `get_last_price(symbol)` | quotes.get，按 symbols | 一个价格 |
| `get_daily_closes(symbol,count)` | klines.get，后复权 | 收盘列表 |
| `get_quote(symbol)`（可扩展） | quotes.get，按 symbols | 价、涨跌幅、换手率 |
| `scan_market()`（可扩展） | quotes.get，CN_Stock | 先在应用端聚合的排名摘要 |

接口消息字段按使用的 API 定义。这套工具只读，无需提供下单或数据库写入能力。只回传应用需要的最小信息，例如排行前 10 条；避免把整张市场表或任何 Key 放进工具结果和日志。

##### 4. 常见问题

**Q：这和 LangChain 的 @tool 有什么区别？**

**A：** 两者均可暴露工具；这里使用 OpenAI 的 schema 与应用自己的分发器，不依赖 LangChain。

**Q：怎样减少模型编造报价？**

**A：** 取数与数值计算在应用完成，固定工具响应结构，要求最终回答引用返回值并处理错误。

**Q：这些工具会下单吗？**

**A：** 它们只读行情。下单需要独立券商或 QMT 链路及人工复核。

**Q：行情接口要付费吗？**

**A：** 调用要有 API Key，权限、费用和频率按当前官方说明确认。

这套分工能把模型的自然语言理解与取数、计算、权限控制分开。 [Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第37行｜从 Tushare 迁移到 AlphaFeed：接口对照与代码迁移指南

标题：从 Tushare 迁移交易型行情：日线、快照与盘口接口对照

摘要：逐项对齐 Tushare 与 QuantDash，核对复权、毫秒参数和返回列，并保留财务与参考数据。

正文：

Tushare 和 QuantDash 都能接受 `600519.SH` 这类带交易所后缀的代码。迁移主要涉及请求参数、窗口和返回字段。Tushare Pro 依积分与权限开放复权、周月线和分钟行情；QuantDash 使用 API Key 与账号权限，提供交易型行情及元数据。财务三大表、龙虎榜、北向、公告和研报仍需保留 Tushare 等适合的来源。

##### 1. 按数据用途替换接口

| 用途 | Tushare | QuantDash | 检查点 |
| --- | --- | --- | --- |
| 不复权日线 | `pro.daily(ts_code=...)` | `qd.klines.get(symbol, period="1d", adjust="none")` | 确认真实成交价口径 |
| 前后复权 | `ts.pro_bar(ts_code=..., adj="qfq")` 或 hfq | `adjust="forward"` 或 `"backward"` | 因子口径可能不同 |
| 分钟线 | `ts.pro_bar(freq="1min")` | `period="1m"` 等 | 1m/5m/15m/30m/60m |
| 单标的快照 | 按可用实时接口 | `qd.quotes.get(symbols="600519.SH")` | 历史示例约 3 秒刷新 |
| 全市场快照 | 视接口按日或分批 | `qd.quotes.get(universes="CN_Stock")` | 核对整池访问权限 |
| 标的及元数据 | `pro.stock_basic()` | `qd.instruments.get(...)` | 扩展字段可含总及流通股本、涨跌停价 |
| 五档盘口 | 视权限与接口 | `qd.depth.get(symbol)` | 盘口与快照分开核对 |
| 财务、龙虎榜 | 可提供相应数据 | 不覆盖 | 保留现有入口 |

##### 2. 对照前复权日线和全市场快照

```python
import tushare as ts
from quantdash import QuantDash

pro = ts.pro_api("your-tushare-token")
ts_daily = ts.pro_bar(ts_code="600519.SH", adj="qfq",
                      start_date="20240101", end_date="20241231")

qd = QuantDash()
qd_daily = qd.klines.get("600519.SH", period="1d", count=250,
                         adjust="forward", to_dataframe=True)
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
```

两个日线调用展示的窗口不同：一个固定 2024 年起止日，一个取最近 250 根。比较时先取相同交易日，再统一复权方向。全市场表中扩展字段包含涨跌幅、振幅、换手率，可直接用于统计。

##### 3. 迁移时需要校验哪些字段

| 项目 | Tushare | QuantDash |
| --- | --- | --- |
| 证券代码 | 600519.SH | 同格式 |
| 复权 | qfq/hfq | none、forward、backward、forward_additive、backward_additive |
| 返回列 | 视接口而异 | open、high、low、close、volume、amount 等 |
| 请求大小与时间 | 积分、权限及接口参数 | 示例接口 count 默认 100，上限 10000；start_time 和 end_time 为毫秒 |
| 财务与参考 | 覆盖较广 | 留给其他数据源 |

不同供应商对除权因子的处理不同，复权价格对不上时先以不复权行情核对交易日和成交价，再分别检查因子。回测应固定同源数据与复权口径，使过程可重现。

##### 4. 常见问题

**Q：需要重新转换证券代码吗？**

**A：** 常见的 `600519.SH`、`000001.SZ` 可沿用，针对实际市场验证标的。

**Q：财务也可以一起迁吗？**

**A：** 继续使用 Tushare 等财务来源；QuantDash 的这组接口服务于交易型行情。

**Q：迁完复权价应与原有结果逐值相同吗？**

**A：** 因子口径可能不一致。固定数据源和复权策略，对齐样本后做可复现检查。

迁移可以从一个日线窗口开始，接着验证实时权限、盘口和元数据，再扩大覆盖范围。 [Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-06_test-180000_D_juejin -->
#### 稀土掘金

来源：Sheet2 第37行｜用 OpenAI function calling 让模型查 A 股行情

标题：把 A 股行情接进模型工具链：从 JSON Schema 到结果回传

摘要：以最新价和后复权收盘为例设计只读工具，用应用端路由、校验与聚合控制取数。

正文：

可以从一次请求倒推工具设计。用户问「贵州茅台最近五个交易日的收盘价」，模型只需选择 `get_daily_closes` 并提交 `symbol` 和 `count`；由应用解析请求、调用行情 SDK 和返回结果。这个边界便于单测应用分发器，也避免把实时价格交给模型凭记忆回答。

##### 1. 为模型提供明确的输入契约

```python
tools = [
  {"type": "function", "function": {
     "name": "get_last_price",
     "description": "查询某只股票最新价。symbol 形如 600519.SH / AAPL.US / 00700.HK",
     "parameters": {"type": "object",
       "properties": {"symbol": {"type": "string"}},
       "required": ["symbol"]}}},
  {"type": "function", "function": {
     "name": "get_daily_closes",
     "description": "取某只股票最近 count 根后复权日线收盘价",
     "parameters": {"type": "object",
       "properties": {"symbol": {"type": "string"},
                      "count": {"type": "integer"}},
       "required": ["symbol"]}}},
]
```

定义里先区分最新价和后复权日线收盘。第二个名称的 `count` 是可选整型参数，应用会用 20 作默认值。其中工具声明为 Chat Completions 格式；如果改用 Responses，按实际接口调整声明与结果消息。模型生成的参数仍是外部输入，必须校验函数名、JSON 结构、代码格式及条数。代码缺少交易所后缀时，可以明确报错，也可由可信标的映射补全。

##### 2. 在应用进程执行只读行情查询

```python
from quantdash import QuantDash
qd = QuantDash()   # 读环境变量 QUANTDASH_API_KEY，别硬编码

def dispatch(name, args):
    if name == "get_last_price":
        return qd.quotes.get(symbols=args["symbol"])[0]["last_price"]
    if name == "get_daily_closes":
        df = qd.klines.get(args["symbol"], period="1d",
                           count=args.get("count", 20), adjust="backward",
                           to_dataframe=True)
        return [round(float(x), 2) for x in df["close"].tolist()]
    raise ValueError(f"unknown tool {name}")

# 历史示例：dispatch("get_last_price", {"symbol":"600519.SH"}) -> 1446.44
```

分发器使用环境变量 `QUANTDASH_API_KEY`，最新价映射到 `quotes.get(symbols=...)` 的 `last_price`，收盘列表读取 `period="1d"`、`adjust="backward"` 的结果并保留两位小数。历史例子的 `600519.SH` 报价是 1446.44，示例还取过五条收盘，实际返回取决于调用时间。部署时建议将空结果、权限拒绝和上游异常转换成明确错误对象，不把凭证混入错误消息。

##### 3. 把小而明确的响应送回对话

```python
# 1. 把 tools 传给 chat.completions / responses 接口
# 2. 若返回 tool_calls：对每个 call 解析 name+arguments(JSON) -> dispatch()
# 3. 把工具结果作为 role=tool 消息回传 -> 模型二次生成最终回答
```

| 工具 | 行情入口 | 返回给模型 |
| --- | --- | --- |
| `get_last_price` | 单只 quotes | float |
| `get_daily_closes` | 后复权日线 | list |
| `get_quote`（可增补） | 单只 quotes | 含换手及涨跌幅的 dict |
| `scan_market`（可增补） | CN_Stock 快照 | 聚合后的榜单，如前十 |

对涨跌幅、均线和排名，先在应用完成计算再返回；对全市场扫描，先排序和截断。工具使用最小只读权限，不允许把原始行情大表、API Key 或完整进程环境回传。用调用标识将结果和对应工具请求关联，模型按同一轮响应生成自然语言结果。

##### 4. 常见问题

**Q：接了工具之后，模型还可能说错数字吗？**

**A：** 工具从行情接口获取数据，应用端统一计算和字段格式。最终文本仍应基于明确返回值并提示取数错误。

**Q：什么时候用 LangChain？**

**A：** 若项目已有该框架，可以用其工具封装；这里的 schema 和路由器足以展示原生调用链。

**Q：行情工具能否直接扩展为下单？**

**A：** 当前接口保持只读。交易需要独立券商或 QMT 连接和人工复核。

**Q：接入需要购买什么套餐？**

**A：** 先核对有效 API Key、可用市场、额度与当前官方费用说明。

从两个最小工具开始，就能分别验证参数契约、真实取数和对话回传。[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
