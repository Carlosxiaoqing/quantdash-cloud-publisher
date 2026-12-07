# QuantDash 2026-12-08 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-08_1300_A_csdn -->
#### CSDN

来源：Sheet2 第46行｜5 种复权口径怎么选：含加法复权（additive）全解

标题：五种复权口径怎么选：乘法、加法与前后基准的完整对照

摘要：完整对照五种复权口径、乘法与加法性质和前后基准，保留查询代码与五组历史数值，说明任务选择、因子留档及复现边界。

正文：

**一句话回答：** QuantDash 的 `adjust` 包含 `none`、`forward`、`backward`、`forward_additive`、`backward_additive` 五种取值。选择时先判断任务关注收益比例还是绝对价差，再确定价格锚定在最新端还是历史端；同一计算链路固定口径，同时保存数据快照，才能解释结果与复现差异。

##### 1. 复权不是把价格变成一种唯一正确的数值

除权除息会改变证券价格的比较基础，直接把事件前后的原始价格连起来，可能出现不对应普通市场涨跌的跳空。复权提供的是一种连续化处理方式，但不同调整方法服务于不同问题，并不意味着价格只有一个“正确版本”。

`none` 保留原始价格，适合观察实际价格和除权跳空；乘法调整按比例缩放，加法调整按金额平移。“前”和“后”则描述基准方向，不是另外两种独立算法。把这两个维度分开，比记住五个字符串更重要。

讨论回测时还要区分“价格口径相同”与“历史数据版本相同”。指定后复权，并不能保证数据供应方永不修订历史；要重复某次研究结果，仍应保留本次实际取回的数据。

##### 2. 乘法与加法分别保留什么关系

在同一缩放段里，乘法调整可表示为 `P_adjusted = a × P_raw`。两个价格同时乘以相同系数后，比例关系不变，价差则随系数变化。这与收益率、比例型指标的工作方式相适应。

加法调整可用 `P_adjusted = P_raw + b` 理解。同一平移段里，两点之间的绝对差保持不变，但比例一般会改变。因此，研究绝对价差、点数或固定金额阈值时，可能需要考察加法口径，而不能直接把乘法价格上的金额差解释为真实成交金额。

这里的表达只说明基本变换性质，不是完整的公司行为重建算法。跨越多个除权事件时，各段调整量不同，现金分红、送转和因子定义都会影响结果；不能仅凭两个简单式子，声称已经复原全部复权细节。

“固定 10 元止损”是理解绝对金额问题的例子，不是建议直接用历史调整价格下单。真实执行仍应回到当时可交易价格和公司行为后的持仓定义。

##### 3. 前复权与后复权的基准

前复权把最新一端与当前原始价格对齐，向历史方向调整。所以 `forward` 和 `forward_additive` 在同一份数据的最新端可以一致，历史段却因缩放和平移的差别而不同。

后复权保留历史锚定的价格尺度，向后延伸调整后的序列。这里的“历史锚点”通常不是本次请求窗口的第一行；取最近 250 根数据，不代表服务端会把第 250 根以前的公司行为全部重新归零。

| 取值 | 基本口径 | 基准方向 | 常见研究用途 |
| --- | --- | --- | --- |
| `none` | 不复权 | 原始价格 | 观察真实价格、除权跳空 |
| `forward` | 乘法前复权 | 最新端 | 连续图形、比例指标 |
| `backward` | 乘法后复权 | 历史锚点 | 固定口径的长期研究与回测输入 |
| `forward_additive` | 加法前复权 | 最新端 | 绝对价差、点数关系 |
| `backward_additive` | 加法后复权 | 历史锚点 | 历史尺度上的金额差研究 |

表里的用途并不替代研究定义。若规则对价格绝对水平敏感，即使乘法前后复权在某段只差一个常数比例，也可能改变固定金额阈值；反之，比例型指标未必会因整体缩放产生相同程度的变化。

##### 4. 在同一输入上查询五种口径

准备依赖，通过运行环境提供凭据。以下仅展示代码，密钥是占位值，没有执行联网请求：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

证券、周期和数量保持一致，并显式排序，确保比较的是最早与最新交易日，而不是不明顺序的首末行：

```python
from quantdash import QuantDash

qd = QuantDash()
adjustments = [
    "none", "forward", "backward",
    "forward_additive", "backward_additive",
]
for adjustment in adjustments:
    bars = qd.klines.get(
        "600519.SH", period="1d", count=250,
        adjust=adjustment, to_dataframe=True,
    ).sort_values("trade_date")
    if bars.empty:
        print(adjustment, "没有可比较的数据")
        continue
    print(
        adjustment,
        round(float(bars["close"].iloc[0]), 3),
        round(float(bars["close"].iloc[-1]), 3),
    )
```

还应核对五次返回的日期范围是否完全相同。接口请求之间经过时间、数据更新或覆盖不足，都可能使样本发生变化；只有共同区间，才适合直接做逐行对比。

##### 5. 如何阅读历史示例中的差异

一组历史 250 根日线示例给出以下收盘数据。它们是解释口径的历史样本，不是当前价格或本次新测结果：

| adjust | 最早收盘 | 最新收盘 |
| --- | --- | --- |
| `none` | 1457.930 | 1354.000 |
| `forward` | 1400.383 | 1354.000 |
| `backward` | 10740.311 | 10384.576 |
| `forward_additive` | 1405.949 | 1354.000 |
| `backward_additive` | 8670.609 | 8409.577 |

前复权的两个版本都在最新端得到 `1354.0`，历史端分别为 `1400.383` 与 `1405.949`。这说明“最新价一样”不代表历史序列一样，更不代表任意指标的计算结果一样。

后复权数值显著高于原始价格，表达的是调整后的历史尺度，不应当作当前市场的真实成交报价。不同时间再次请求，窗口和数据版本变化，表中数值也不能作为必须重复出现的验收值。

##### 6. 按任务选择，并保留复现证据

可以先按以下顺序作决定：

1. 需要查看实际价格或除权事件，先保留 `none`。
2. 需要连续图形并与最新价格对齐，可研究 `forward`。
3. 计算收益比例或比例型指标，通常从乘法口径出发，同时核对公司行为处理与收益定义。
4. 关注绝对点数或价差，比较加法口径，并检查它与执行价格的关系。
5. 回测时固定一种口径，记录取数日期、实际窗口和数据版本；后复权可作为研究输入，但不能代替数据留档。

前复权基准随最新端变化，可能让以前保存的价格水平和信号发生差异。但是否构成前视偏差，要结合策略、因子使用时点及指标对缩放的敏感程度判断，不能把所有前复权回测一概判为错误，也不能把后复权视为自动消除全部前视问题。

跨数据源对账也不是没有意义。应先统一日期、证券、原始价格和公司行为定义，再定位因子差异；不能无说明要求 Tushare、同花顺或其他来源的复权值逐分逐厘相同，也不能因为存在差异就放弃核查。

较严格的复现应保存原始价格、对应的 `ex_factors` 等因子数据、请求参数和文件哈希。因子如何重建五种口径，需要依据实际字段与算法说明，不宜猜一个通用乘法公式。

##### 7. FAQ

**Q：1. 什么时候应考虑 additive？**

**A：** 当研究对象是绝对金额差、点数或固定金额阈值，而非比例时，可以比较加法调整。它在同一平移段保留价差，但跨公司行为和真实成交之间仍需另外定义，极端情况下还可能出现负价格。

**Q：2. 回测为什么经常选择 backward？**

**A：** 它提供历史锚定的价格尺度，便于固定口径研究。但数据修订、公司行为定义和策略实现仍会影响复现，应同时保存价格快照，而不是只保存一个 `backward` 参数。

**Q：3. 两种 forward 最新价相同，差别在哪？**

**A：** 它们在最新端对齐原始价，向过去的处理方式却分别是比例缩放和金额平移。历史示例的最早收盘 `1400.383` 与 `1405.949` 就体现了差异，历史指标也需要各自计算。

**Q：4. 五种口径的使用条件如何确认？**

**A：** 需要有效 API Key，并核对当前账号的历史范围、请求数量和接口权限。是否支持某个参数及批量能力，以实际版本和官方说明为准，不由示例推定固定套餐或额度。

##### 8. 小结

先区分比例与金额，再区分最新端与历史锚点，五种复权口径就有了清楚的位置。比较时保持证券、日期和字段一致；研究时固定口径并留档。复权是数据定义的一部分，不能靠换一个参数，自动解决公司行为、执行价格和回测时点的全部问题。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第42行｜AlphaFeed Python SDK 怎么安装和鉴权？

标题：QuantDash Python SDK 安装与鉴权：从环境检查到第一条行情

摘要：按安装、配置、最小请求及错误层次完整说明 Python SDK 接入，展示版本检查、环境变量、dotenv、行情和元数据调用及安全诊断。

正文：

**一句话回答：** 基本路径是安装 `quantdash`，在实际运行 Python 的环境中设置 `QUANTDASH_API_KEY`，再用 `QuantDash()` 发出一个小范围请求。排查时把包安装、凭据鉴权、数据权限和网络连接分开检查，不把所有失败都归结为“SDK 没装好”。

##### 1. 安装成功与请求成功是不同环节

有时终端显示安装完成，Notebook 仍然无法导入；也有时能够导入，却在请求时返回 401。前者可能是解释器或依赖环境不一致，后者才需要重点检查凭据。还有一种情况是小范围查询正常，某个整池或批量能力不可用，那应核对权限范围，而不是反复重装包。

本文围绕四步展开：确认安装环境、配置凭据、发出最小请求、按错误类型排查。所有代码都是示例，没有在这里执行联网调用，也不以代码中出现某个接口就推定账号已经拥有对应权限。

密钥应只进入请求程序的运行环境，不进入源码、聊天、截图或完整异常转储。环境变量可以减少源码中的明文配置，但仍需要配合日志控制和环境访问权限，不能据此宣称绝对安全。

##### 2. 用同一个解释器安装并检查版本

命令行可以采用：

```bash
python -m pip install quantdash
python -m pip install pandas
```

使用 uv 管理项目时，对应依赖声明为：

```bash
uv add quantdash pandas
```

选择与项目一致的一种管理方式即可，不需要为了完成安装把两套命令都执行一次。使用 `python -m pip` 的目的，是减少 pip 与目标解释器不一致的机会；虚拟环境、Notebook 内核和任务执行环境仍需核对。

可以通过标准库读取实际安装的分发版本，而不是照抄某个历史版本号：

```python
import sys
from importlib.metadata import version
import quantdash

print(sys.executable)
print(version("quantdash"))
```

能够导入，只证明当前解释器找到相应模块；版本输出也只是本机安装信息，不证明网络可达或密钥有效。历史文章里的其他包版本号不能直接迁移成 QuantDash 的版本声明。

##### 3. 把凭据送入实际运行环境

Linux 或 macOS 的 shell 中可以设置：

```bash
export QUANTDASH_API_KEY="your-api-key"
```

占位值需要由使用者在自己的运行环境中配置，不要把真实值写入公开命令记录。终端里设置了变量，也不意味着已经运行的 Notebook、容器或后台任务自动继承；需要确认变量进入了最终执行 Python 的进程。

默认构造方式为：

```python
from quantdash import QuantDash

qd = QuantDash()
```

本地项目需要使用 `.env` 时，可以明确加载，且将文件加入版本控制忽略规则：

```bash
python -m pip install python-dotenv
```

```python
from dotenv import load_dotenv
from quantdash import QuantDash

load_dotenv(override=False)
qd = QuantDash()
```

`override=False` 表示 python-dotenv 不覆盖已经存在的环境变量。这是此加载步骤的行为，不应被扩写成未经核实的 SDK 全部配置优先级。

显式传参也可以表达相同来源，但不要把真实值写死：

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"])
```

| 凭据提供方式 | 典型路径 | 应注意什么 |
| --- | --- | --- |
| 环境变量 | 设置变量后调用 `QuantDash()` | 要进入真正运行程序的进程 |
| `.env` | 加载到环境后再构造客户端 | 文件不提交，明确覆盖行为 |
| 显式参数 | `api_key=` 接收运行时配置 | 不将真实密钥变成源码常量 |

开发、测试与生产环境应分别管理自己的凭据。检查变量时可以确认是否存在，不应通过打印完整内容来“证明配置成功”。

##### 4. 用一个小范围请求检查整条链路

先请求 `600519.SH` 的 5 根前复权日线，减少初次排查涉及的数据规模：

```python
bars = qd.klines.get(
    "600519.SH", period="1d", count=5,
    adjust="forward", to_dataframe=True,
)
print(bars[["trade_date", "open", "close"]].to_string(index=False))
```

成功收到符合预期的结果，说明这一请求使用的导入、连接、鉴权和访问路径可以工作；它不能证明其他市场、其他历史范围或整池接口也已获准。返回为空时，还应核对证券代码、覆盖和请求参数，不能只看“没有抛异常”。

如需分别核对快照和证券基本信息，可以使用各自的小请求：

```python
quotes = qd.quotes.get(
    symbols=["600519.SH"], to_dataframe=True,
)
instrument = qd.instruments.get("600519.SH")
print(quotes[["symbol", "last_price"]].to_dict("records"))
print(instrument["name"])
```

这些接口承担不同的数据任务。日线结果、最新快照和证券元数据不是同一张表，也不应以某一项成功来替其他能力作权限保证。

##### 5. 按错误所在层次排查

最小异常检查可以先记录类别，避免未经审查把整个异常字符串连同认证信息输出：

```python
try:
    data = qd.klines.get("600519.SH", count=5, to_dataframe=True)
    print("返回记录数:", len(data))
except Exception as error:
    print("请求失败类型:", type(error).__name__)
```

实际工程中可以在受控日志中保留经过脱敏的错误码、请求标识和必要上下文。这里没有覆盖所有 SDK 异常类型，也不把一个通用 `except` 当成完整容错方案。

| 现象 | 优先核查方向 | 处理重点 |
| --- | --- | --- |
| 未设置 Key、401 | 环境变量未进入进程，或凭据无效 | 检查配置来源与有效性，不打印值 |
| `PermissionError`、权限不足 | 账号的数据范围或能力授权 | 核对具体接口，不直接推断全部能力不可用 |
| 429、限频 | 调用节奏与预算 | 按实际限制退避，避免层层重试放大请求 |
| 连接超时 | 网络、代理、服务响应 | 判断发生位置，再采用有上限的重试 |
| DataFrame 缺依赖 | 当前解释器没有 pandas | 在同一环境按需安装依赖 |

如果当前 SDK 有内置重试，应核对实际版本及配置，再决定业务层是否重试。不能凭历史描述假定所有版本都会自动退避，也不能把权限拒绝当成临时网络错误不断尝试。

##### 6. 调试时保留小输入，运行时隔离环境

配置问题未解决前，先固定证券、数量和接口，不要一边改 Key、一边改市场、一边增加批量范围。一次只核查一个层次，才能知道哪项修改解决了问题。

需要重复分析同一份已取得的数据时，可以使用本地缓存减少重复请求；缓存并不会增加访问权限。凭据或数据授权发生变化时，也不能只因为磁盘上还留着旧文件就认为仍可继续使用。

`.env`、容器配置、任务运行配置和 Notebook 内核各有生命周期。更新一个地方之后，应该确认目标进程重新加载配置，不能依赖另一个终端窗口中的状态。环境隔离同时有助于避免开发请求误用生产凭据。

##### 7. FAQ

**Q：1. 包名、安装命令和导入名称分别是什么？**

**A：** 包名为 `quantdash`，可以用 `python -m pip install quantdash` 或项目中的 `uv add quantdash`。客户端导入方式是 `from quantdash import QuantDash`，版本应读取当前安装信息。

**Q：2. 一定只能通过环境变量提供 Key 吗？**

**A：** 也可以使用 `api_key=` 显式参数，但参数值应来自运行时配置。不要把真实密钥写进源码；`.env` 需要明确加载并排除版本控制。

**Q：3. 怎样判断鉴权链路已经可以工作？**

**A：** 对明确的小范围请求，成功取得与参数相符的数据是一项实际证据。还要检查是否为空以及字段是否合理，不把一次日线成功扩展为所有接口和市场都可用。

**Q：4. `PermissionError` 应如何处理？**

**A：** 先确认具体能力的授权范围和参数。有些小范围接口可用，并不意味着全市场或批量权限相同；依据实际账号与官方说明处理，不用反复重试或猜测套餐。

**Q：5. 数据使用条件是否由安装 SDK 决定？**

**A：** 安装只解决客户端依赖。历史覆盖、数量、批量和实时能力仍取决于有效凭据的当前授权及接口说明，不能由示例承诺免费额度或固定套餐。

##### 8. 小结

让第一条请求成功，需要把解释器、依赖、配置和访问路径串起来。先装到正确环境，再安全提供凭据，用小请求核对结果，最后按错误类别处理。安装、鉴权与权限分开检查，比反复改代码或输出密钥更容易定位问题。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第46行｜5 种复权口径怎么选：含加法复权（additive）全解

标题：前复权、后复权和加法复权，怎样根据计算目标选择？

摘要：从比例还是金额的研究目标解释五种复权参数，完整比较历史样本、价格锚点和数据版本，讨论负价格、跨源对账与回测适用条件。

正文：

**一句话回答：** 先问你要比较的是收益比例，还是“相差多少钱”，再看价格是否需要与最新端对齐。QuantDash 的五种 `adjust` 取值，是原始价格加上前后方向、乘法加法的组合；它们解决不同的数据定义问题，不能混在一条序列里，也不能替代研究数据留档。

##### 1. 同一只证券出现五组价格，是否意味着数据出了错

观察除权前后的价格，会遇到实际价格跳空与连续图形之间的矛盾。不复权保留了当时价格，复权则按某种规则调整事件前后的尺度。因而，“取到了行情”之后，还需要知道行情采用哪一种定义。

这不是给每个价格找到一个唯一的真值。画图、计算收益比例、研究绝对价差，对数据关系的要求不同。同一个 SDK 提供多种口径，正是为了让使用者明确选择，而不是允许在计算中随意交换。

讨论可复现时也有两层：一层是始终使用同一种调整定义，另一层是保留同一版本的实际数据。参数相同却在不同日期重新取数，仍可能遇到历史修订或窗口变化。只记录“我用的是后复权”不够完整。

##### 2. 先理解比例缩放与金额平移

乘法可以理解为价格乘以某个调整系数。若两个观测位于同一缩放段，它们的比例不会因为共同乘上一个常数而改变，但相差的金额会改变。这也是比例类研究通常先考虑乘法口径的原因。

加法则是在同一段价格上加减一个调整量。平移可以保留这一段中两点的绝对差，却不能同时保留原来的百分比关系。关心点数、价差或固定金额阈值时，加法口径可能更贴近所问的问题。

例如固定 10 元这样的条件，表达的是金额而不是比例。但把它用于历史研究之前，仍需解释调整后价格与真实执行价格的关系。公司行为会改变价格、持仓和现金，不能把“金额差连续”误读成已经完整处理了这些变化。

跨越多个除权事件时，系数和调整量可能分段变化。这里解释的是变换性质，不给出未经核实的通用复权重建算法，也不认为乘法或加法中的任何一种能够包办全部研究任务。

##### 3. 再理解前后方向，以及五个参数的位置

“前复权”把最新一端与原始价格对齐，向历史方向调整；“后复权”则保留历史锚定的尺度，向后延伸。历史锚点通常由数据定义决定，并不等于当前请求的第一行。

因此，请求 250 根日线时，不能期待后复权的首行必然等于这 250 根中的原始首价。一个窗口只是所取的样本范围，不是重新确定整条调整序列的起点。

| 参数 | 怎样处理价格 | 应抓住的特点 |
| --- | --- | --- |
| `none` | 保留原始价 | 可以观察实际价格与除权跳空 |
| `forward` | 乘法前复权 | 最新端对齐，历史按比例调整 |
| `backward` | 乘法后复权 | 使用历史锚定的连续尺度 |
| `forward_additive` | 加法前复权 | 最新端对齐，历史按金额平移 |
| `backward_additive` | 加法后复权 | 历史尺度上的加法调整 |

两种前复权可以在最新端得到同一个数字，但它们过去的价格不同；两种后复权也不必处于相同数量级。真正需要保持的是同一次分析的口径一致，而不是让所有列看起来接近。

##### 4. 用同一证券和区间观察差别

可以在运行环境准备凭据和依赖，以下密钥仅为占位值，示例没有在此重新联网执行：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

用同样的 `600519.SH`、日线和 `count=250` 查询，返回后按日期排序：

```python
from quantdash import QuantDash

qd = QuantDash()
for kind in (
    "none", "forward", "backward",
    "forward_additive", "backward_additive",
):
    data = qd.klines.get(
        "600519.SH", period="1d", count=250,
        adjust=kind, to_dataframe=True,
    ).sort_values("trade_date")
    if data.empty:
        print(kind, "无数据")
        continue
    start = float(data["close"].iloc[0])
    end = float(data["close"].iloc[-1])
    print(kind, round(start, 3), round(end, 3))
```

比较前还应检查返回日期是否一致。不能只因为每次都写了 250，就认定每个结果有相同的有效行数和完全相同的时间范围。

一组历史样本给出了下面的值，它们解释参数差异，不代表当前报价，也不是这次文章的新实测：

| 口径 | 较早交易日收盘 | 最新端收盘 |
| --- | --- | --- |
| 原始价 `none` | 1457.930 | 1354.000 |
| 乘法前复权 | 1400.383 | 1354.000 |
| 乘法后复权 | 10740.311 | 10384.576 |
| 加法前复权 | 1405.949 | 1354.000 |
| 加法后复权 | 8670.609 | 8409.577 |

最容易看懂的是两种前复权：末端都是 `1354.0`，历史端却分别为 `1400.383` 和 `1405.949`。这正是缩放和平移的不同，不是只看末价就能发现的区别。

后复权最新端的较大数值，则是调整尺度下的价格。把它直接当成现在可以买卖的真实报价，或者拿它与原始价计算未经定义的金额差，都会混淆两种口径。

##### 5. 选择口径时，先写下研究的问题

如果要看实际价格变化和除权跳空，`none` 提供最直接的起点。若画连续图形并希望末端贴近当前原始价，可以从 `forward` 观察。收益比例与比例型指标通常使用乘法口径；绝对价差或点数问题，则可以比较加法版本。

回测需要更多说明：规则是否关注绝对价格？调整因子在研究时点是否可得？重新获取的数据是否与之前相同？前复权的基准变化，可能影响历史价格水平，但并不是所有比例指标都会以同样方式变化。后复权也不能自动消除所有时点错误。

所以可以把后复权作为固定口径研究的一个选择，同时保存请求参数、时间、价格快照和哈希。更严格的复现还应留存原始价及对应 `ex_factors` 等公司行为因子，按实际字段和算法重建，而不是只留一个参数名。

加法口径还可能出现负价格，尤其涉及较长历史和较大累计调整时。负值不应被静默删除后继续计算收益率，也不能直接放进以正价格为前提的模型。先确认数据定义，再选择适合的方法。

跨来源对账同样需要定义。与 Tushare、同花顺或其他来源比较时，先核对原始价、日期、事件与因子，再解释差异；不能把不同调整规则的数值硬凑相同，也不应把“规则不同”当成永不检查错误的理由。

##### 6. FAQ

**Q：1. 加法复权适合哪些问题？**

**A：** 更适合讨论绝对点数、金额差这类关系，而不是百分比。使用时仍要区分同一平移段、跨公司行为区间和真实交易价格，并检查可能出现的负值。

**Q：2. 后复权能保证每次回测都完全一样吗？**

**A：** 不能单靠参数保证。它提供一种历史锚定尺度，实际结果还与取数窗口、数据修订、策略实现和因子使用方式有关。保存本次价格数据，才能说明复现依据。

**Q：3. 两种前复权末价相同，为什么历史计算还会不同？**

**A：** 因为一个按比例缩放，另一个按金额平移。历史样本中 `1400.383` 与 `1405.949` 的差别不会因为最新价都为 `1354.0` 而消失，各自的历史指标仍应独立计算。

**Q：4. 查询五种口径需要怎样的授权？**

**A：** 需要有效 API Key，并确认当前账号和 SDK 支持相应历史范围及参数。批量、频率与覆盖按当前授权和官方说明核对，不能由示例承诺某个固定额度。

##### 7. 小结

五种复权口径可以沿两条线理解：比例还是金额，最新端还是历史锚点。先把问题定义清楚，再固定数据口径，最后留存实际输入。比起寻找一个适用于所有任务的参数，这样更有助于解释价格为什么不同、结果为什么变化。

##### 8. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-08_1500_A_csdn -->
#### CSDN

来源：Sheet2 第60行｜A 股 Agent 用什么数据源？把 AlphaFeed 封装成 MCP/工具给 AI 用

标题：为行情 Agent 定义三类只读工具：日线摘要、快照与证券元数据

摘要：完整封装日线摘要、快照和证券元数据三类工具，保留60根前复权、MA20及JSON输入约束，说明框架接入、只读分发和缺失值。

正文：

**一句话回答：** 把 QuantDash SDK 包装成粒度清楚的只读函数，再为输入、输出与错误写下契约。日线工具返回区间变化和 MA20，快照工具返回价格与时间，元数据工具返回证券身份；这些函数可以由现有 Agent 或 MCP 适配层调用，但普通 Python 函数和中间 schema 不等于已经运行的 MCP 服务。

##### 1. 数据工具层应该负责什么

让 Agent 自行搜索价格，可能得到时间不明、格式不同或无法复核的内容。固定数据工具层，可以把取数与确定性计算交给代码，让模型主要负责提出查询和解释结果。

关键并非尽量开放更多接口，而是让一个工具有一个明确任务。日线摘要、最新快照和证券信息的数据类型不同，返回也应分别定义。工具失败时，模型应知道暂无可用数据，而不是凭记忆补一个看似合理的价格。

工具化能够改善输入与记录，不保证模型永远不会误解。还需要应用约束调用范围、检查执行结果，并把真实数据的时间和口径传给解释层。

##### 2. 准备客户端和通用输入检查

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

密钥由运行环境提供，不进入模型参数、工具描述或返回对象。下面的辅助函数只检查最小输入条件，不假装覆盖全部证券编码规则：

```python
import json
import math
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def checked_symbol(symbol):
    if not isinstance(symbol, str):
        raise ValueError("symbol 必须为字符串")
    value = symbol.strip().upper()
    if "." not in value:
        raise ValueError("请提供含市场后缀的证券代码")
    return value

def number_or_none(value, digits=2):
    if pd.isna(value):
        return None
    value = float(value)
    return round(value, digits) if math.isfinite(value) else None
```

`600519.SH`、`AAPL.US`、`00700.HK` 是输入形态示例，实际可访问市场由账号授权决定。应用如果只允许某些市场或证券，应另外维护范围，而不是仅靠一个点号完成权限控制。

##### 3. 日线工具：60 根输入，返回紧凑摘要

日线摘要保留前复权、默认 60 根、区间变化和 MA20。由于需要 MA20，工具对请求数量增加了至少 20 根的业务约束，这不是 SDK 的通用下限：

```python
def tool_get_daily(symbol: str, count: int = 60) -> dict:
    symbol = checked_symbol(symbol)
    if type(count) is not int or count < 20:
        raise ValueError("本摘要工具需要请求至少20根日线")
    frame = qd.klines.get(
        symbol, period="1d", count=count,
        adjust="forward", to_dataframe=True,
    ).sort_values("trade_date")
    if frame.empty:
        raise ValueError("没有可用日线")
    first = float(frame["close"].iloc[0])
    last = frame.iloc[-1]
    window_change = float(last["close"]) / first - 1 if first != 0 else None
    average = frame["close"].rolling(20, min_periods=20).mean().iloc[-1]
    return {
        "symbol": symbol,
        "last_date": str(last["trade_date"]),
        "close": number_or_none(last["close"]),
        "chg_pct_window": number_or_none(window_change * 100) if window_change is not None else None,
        "ma20": number_or_none(average),
        "rows": int(len(frame)),
    }
```

请求 60 根不代表一定返回 60 根。`rows` 与 `last_date` 一起帮助解释覆盖；若实际有效样本不足 20，`ma20` 保留为 `None`，不能把 NaN 当成合法 JSON 数字交给模型。

`chg_pct_window` 是首尾收盘变化的百分数，窗口中有多少收益区间由实际行数决定。它不是保证实现的投资收益，也没有扣成本；两位小数用于展示，不应自动成为所有后续计算的精度。

##### 4. 快照与元数据分别返回各自事实

```python
def tool_get_quote(symbol: str) -> dict:
    symbol = checked_symbol(symbol)
    rows = qd.quotes.get(symbols=symbol)
    if not rows:
        raise ValueError("没有可用快照")
    quote = rows[0]
    return {
        "symbol": quote["symbol"],
        "last_price": number_or_none(quote["last_price"]),
        "prev_close": number_or_none(quote["prev_close"]),
        "ts": quote["timestamp"],
    }

def tool_get_instrument(symbol: str) -> dict:
    info = qd.instruments.get(checked_symbol(symbol))
    return {
        "symbol": info["symbol"], "name": info["name"],
        "exchange": info["exchange"], "type": info["type"],
    }
```

时间字段要按 SDK 的单位与时区解释，不用应用发起请求的时刻替代。快照在历史使用描述中约有 3 秒时效，不是逐笔或固定延迟保证；日线末端、最新快照与元数据更新时间也不天然一致。

元数据工具只返回证券身份，不能由 `type` 或交易所字段推断财务、新闻或交易权限。必要字段未返回时应保留真实错误，而不是补出虚构名称。

##### 5. schema 应描述清楚，但协议注册仍需适配

可以先维护一个框架中立的输入描述。这里的 `input_schema` 是中间对象的字段名，不把它当成所有协议的原生注册结构：

```json
{
  "name": "get_daily",
  "description": "获取带市场后缀证券的前复权日线摘要，包含收盘、窗口变化和MA20",
  "input_schema": {
    "type": "object",
    "properties": {
      "symbol": {"type": "string", "description": "如600519.SH、AAPL.US、00700.HK"},
      "count": {"type": "integer", "minimum": 20, "default": 60}
    },
    "required": ["symbol"],
    "additionalProperties": false
  }
}
```

MCP 与不同模型的工具调用接口，注册字段、执行消息和结果包装并不完全相同。应使用项目现有适配层按其版本转换，不能把一份中间 JSON 直接称为已经建立 MCP server。

schema 里的默认值也不一定由校验器自动补入，函数的 `count=60` 才是这里实际执行的默认。输入校验和输出契约需要在应用中同时实现，而不是只展示一份说明文件。

##### 6. 用明确分发表执行，保留只读边界

```python
HANDLERS = {
    "get_daily": tool_get_daily,
    "get_quote": tool_get_quote,
    "get_instrument": tool_get_instrument,
}
ALLOWED_ARGUMENTS = {
    "get_daily": {"symbol", "count"},
    "get_quote": {"symbol"},
    "get_instrument": {"symbol"},
}

def dispatch_tool(name, arguments):
    if name not in HANDLERS or not isinstance(arguments, dict):
        raise ValueError("未知工具或参数结构不正确")
    if set(arguments) - ALLOWED_ARGUMENTS[name]:
        raise ValueError("出现未定义参数")
    result = HANDLERS[name](**arguments)
    return json.dumps(result, ensure_ascii=False, allow_nan=False)
```

这个分发表只包含三种查询，没有订单或任意代码执行入口。实际服务还应设置请求预算、并发与频率控制，不因工具只读就允许无上限调用。

| 工具 | SDK 入口 | 返回重点 |
| --- | --- | --- |
| `get_daily` | `klines.get(adjust="forward")` | 日期、收盘、区间变化、MA20、有效行数 |
| `get_quote` | `quotes.get(symbols=...)` | 最新价、前收和数据时间 |
| `get_instrument` | `instruments.get(...)` | 名称、交易所与类型 |
| 可选扫描工具 | `quotes.get(universes="CN_Stock")` | 先本地筛选聚合，再返回小摘要 |

扫描只是扩展方向，没有在上述三函数中实现。财务、龙虎榜和消息面不在这些返回里，解释层应说明数据未提供，不能借着工具名补充不存在的信息。

##### 7. FAQ

**Q：1. 这里实现了官方 MCP server 吗？**

**A：** 没有对官方封装作认定。本文展示 SDK 上的只读函数、中间输入描述和分发表；MCP 服务注册与消息包装需要对接实际框架及版本，不能把这些片段当成完整服务部署。

**Q：2. 为什么不直接让 Agent 随时生成 SDK 代码？**

**A：** 固定工具让允许的输入、输出和能力更容易核查。直接起草代码也需要审查，但不能把模型生成的任意函数自动当成已获准执行的工具。

**Q：3. 为什么只返回摘要，不返回整段 DataFrame？**

**A：** 摘要能明确计算口径和覆盖，避免让模型从大表重新计数。确需明细时可以另设受限接口，但要同时说明规模与时间，不用超长文本替代结构。

**Q：4. 工具可以访问哪些数据？**

**A：** 取决于当前有效 API Key 的市场、历史、数量与频率授权。框架不会增加数据权限，示例也不承诺固定额度或套餐。

##### 8. 小结

工具层的价值在于把输入、计算、返回与权限缩小到可检查的范围。日线、快照和元数据各有契约，再由现有框架接入 Agent；对没有取得的信息与没有实现的协议部分保持清楚，才能让行情回答有可复核的数据依据。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第46行｜如何用 Python 回测动量轮动策略？

标题：回测月度动量轮动：排名、次月开盘执行与同区间基准

摘要：完整实现60日动量、月末前2排名及下一开盘轮动，用连续持仓和近似交易金额费用修正月度拼接，并与同起点等权持有比较。

正文：

**一句话回答：** 用 QuantDash 批量取得候选的前复权日线，计算 60 日动量，在月末收盘选出前 2 只，下一交易日开盘调整权重。回测必须连续携带持仓、保留隔夜收益，并用相同起点的等权买入持有作比较；不能把原始价格的平均值当成等权组合净值。

##### 1. 动量规则之外，还需要一条完整时间轴

动量轮动研究的是候选之间的相对强弱。每期选排名靠前的标的，再定期更新组合，与只对单只证券做择时不同。

但排名公式并不能决定回测是否可信。用月末收盘得到的信息，最早只能安排在后续可成交时点执行；持仓从一个月延续到下个月时，也不能遗漏月末收盘到次月开盘之间的价格变化。

本文使用固定五只 ETF 作为代码示例、60 日回看、每月前 2 只等权和统一单边比例费用 `0.0006`。没有增加“动量必须为正”的门槛，因此即使候选全部下跌，也可能持有相对更强的两只。这是规则定义，不代表对行情方向的预测。

##### 2. 获取数据，明确缺失处理

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

批量取 500 根前复权日线，分别构造开盘与收盘宽表。日期转成明确索引，缺项不静默忽略：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
codes = ["510300.SH", "510500.SH", "159915.SZ", "512880.SH", "518880.SH"]
data = qd.klines.batch(
    codes, period="1d", count=500,
    adjust="forward", to_dataframe=True,
)
if set(codes) - set(data):
    raise ValueError("候选数据缺项，先核对覆盖与请求结果")

prepared = {}
for symbol in codes:
    frame = data[symbol].copy()
    frame["date"] = pd.to_datetime(frame["trade_date"].astype(str))
    frame = frame.sort_values("date").set_index("date")
    if frame.index.has_duplicates:
        raise ValueError(f"{symbol} 存在重复日期")
    prepared[symbol] = frame
closes = pd.DataFrame({s: prepared[s]["close"] for s in codes}).astype(float).sort_index()
opens = pd.DataFrame({s: prepared[s]["open"] for s in codes}).astype(float).reindex(closes.index)
if closes.empty or closes.isna().any().any() or opens.isna().any().any():
    raise ValueError("本示例要求完整可对齐价格，缺失需单独建模")
if (closes <= 0).any().any() or (opens <= 0).any().any():
    raise ValueError("价格必须有效且为正")
print(closes.tail(3))
```

这里选择遇到缺失就停止，而不是前向填充后假装能够成交。正式模型可以处理停牌和不同上市区间，但需要保留不可交易状态；删掉日期也会改变窗口与月末识别，不能随意处理。

##### 3. 月末排名，安排下一交易日执行

```python
LOOKBACK = 60
TOP_N = 2
FEE = 0.0006

momentum = closes.pct_change(LOOKBACK, fill_method=None)
dates = list(closes.index)
targets = {}
decisions = {}
for i in range(len(dates) - 1):
    decision_day, execution_day = dates[i], dates[i + 1]
    if decision_day.to_period("M") == execution_day.to_period("M"):
        continue
    ranked = momentum.loc[decision_day].dropna()
    selected = list(ranked.nlargest(TOP_N).index) if len(ranked) >= TOP_N else []
    weight = pd.Series(0.0, index=codes)
    if selected:
        weight.loc[selected] = 1.0 / TOP_N
    targets[execution_day] = weight
    decisions[execution_day] = decision_day

active_days = [day for day, weight in targets.items() if weight.sum() > 0]
if not active_days:
    raise ValueError("预热后没有有效月度执行日期")
start_day = min(active_days)
```

通过相邻观测跨月识别月末，使用的是日历关系，而不是下一日价格；实际数据日期还应与交易日历核对。样本末尾没有下一交易日时，不会凭空生成一次成交，也不把未完成月份的最后观测当成已经完成的月末交易。

| 参数或时点 | 示例定义 | 需要说明 |
| --- | --- | --- |
| `LOOKBACK` | 60 个交易观测 | 需要至少相应价格历史 |
| `TOP_N` | 2 只 | 所选标的等权 |
| 决策 | 月末收盘之后 | 排名只用当时及更早数据 |
| 执行 | 下一交易日开盘 | 不使用决策日收盘成交 |
| 候选池 | 固定五只 ETF | 不代表历史可投池已经复原 |

##### 4. 连续持仓，而非拼接遗漏隔夜的月度片段

下面用归一化资金 1.0 与可分割份额表达组合。持仓数量跨日保留，开盘调仓后用收盘估值，因此月末到次月开盘的变化仍在组合中。

成本按费前目标权重的交易金额近似估算，再按费后净值建立目标持仓。这是比例成本模型，不是含最低佣金、税费与整手的真实账户账本。

```python
def simulate(weight_targets, start, decision_days=None):
    decision_days = decision_days or {}
    quantities = pd.Series(0.0, index=codes)
    cash = 1.0
    equity_rows, events = [], []
    for day in closes.loc[start:].index:
        opening = opens.loc[day]
        old_values = quantities * opening
        nav_before = cash + float(old_values.sum())
        if day in weight_targets:
            weight = weight_targets[day].reindex(codes).fillna(0.0)
            if (weight < 0).any() or weight.sum() > 1 + 1e-12:
                raise ValueError("本例只允许非负、不超过满仓的目标权重")
            target_before_fee = nav_before * weight
            traded_value = float((target_before_fee - old_values).abs().sum())
            cost = traded_value * FEE
            nav_after = nav_before - cost
            if nav_after <= 0:
                raise ValueError("成本假设导致组合净值无效")
            quantities = nav_after * weight / opening
            cash = nav_after * (1 - float(weight.sum()))
            events.append({
                "决策日": decision_days.get(day),
                "执行日": day,
                "持仓": list(weight[weight > 0].index),
                "双边换手近似": traded_value / nav_before,
                "成本": cost,
            })
        close_nav = cash + float((quantities * closes.loc[day]).sum())
        equity_rows.append({"date": day, "equity": close_nav})
    curve = pd.DataFrame(equity_rows).set_index("date")["equity"]
    return curve, pd.DataFrame(events)

strategy_curve, trades = simulate(targets, start_day, decisions)
print(trades.tail(6).to_string(index=False))
```

与“持仓代码集合变了多少”相比，交易金额能体现权重漂移：即使选中的两只不变，再平衡到等权也可能产生交易。完全换出再换入时也有两侧金额，不能把集合对称差简单解释成精确成本。

这段代码仍使用费前目标估算成本，实际费后数量对应的交易金额会略有差别，属于明确的近似。需要精确账户回放时，应建立逐笔现金、股数、费用和成交约束，而不是把近似换手率包装成真实账单。

##### 5. 构造同起点的等权买入持有

把不同价格水平直接平均，得到的不是初始资金等权组合。等权买入持有应在共同起点按资金分配份额，之后固定份额不再重平衡。

```python
initial_equal_weight = pd.Series(1.0 / len(codes), index=codes)
benchmark_targets = {start_day: initial_equal_weight}
benchmark_curve, _ = simulate(benchmark_targets, start_day)

strategy_return = float(strategy_curve.iloc[-1]) - 1
benchmark_return = float(benchmark_curve.iloc[-1]) - 1
print(
    f"动量轮动累计 {strategy_return:.2%} | "
    f"同区间等权持有累计 {benchmark_return:.2%} | "
    f"执行调仓决策 {len(trades)} 次"
)
```

两条曲线从同一个开盘开始，初始买入采用相同的比例成本假设，期末都按收盘估值而不强制清仓。因此最后未实现盈亏包含在净值里，终点卖出成本没有被计算；如果要比较清仓结果，两边应同时处理。

这里输出由实际运行产生，没有预填收益数字，也没有声称本次已经联网验证策略表现。

##### 6. 价格、候选池和执行约束仍需核查

前复权用于统一价格输入，但复现应留存取数日期和数据快照。候选池也应反映历史当时存在并可交易的证券，不能用现在挑出的赢家替代历史投资范围。

`FEE=0.0006` 是示例单边比例，不是账户实际收费声明。股票与 ETF 的费用结构不同，最低收费、税费、滑点与冲击成本都应按使用场景建模。这里还没有实现整手、停牌、涨跌停无法成交等约束。

动量窗口可研究 60、120、250 日，持有数量与调仓频率也会改变结果。应把参数选择与样本外检验分开，不反复调到某段历史最好，再把它解释成稳定规律。

##### 7. FAQ

**Q：1. 为什么月末排名之后还要等到次月开盘？**

**A：** 月末收盘数据完成后才能得到该次排名，执行时点应在其后。这样定义了信息和交易的先后，但具体能否按开盘价成交，还需交易约束支持。

**Q：2. 回看窗口应该选多长？**

**A：** 60、120、250 日表达不同节奏，短窗口更敏感也更易受噪声影响。应在多个区间检验，而不是把某个窗口当成通用最优值。

**Q：3. 可以换成股票候选池吗？**

**A：** 可以研究相同排名框架，但费用、停牌、涨跌停、整手与历史可投范围都需要重新定义，不能只改代码列表就认为回测已经真实可执行。

**Q：4. 多标的取数的权限怎样确认？**

**A：** 需要有效 API Key，以及实际历史覆盖和批量能力授权；大候选池或整池接口按当前账号及官方说明核对，不由示例保证固定额度。

##### 8. 小结

动量轮动需要同时说明排名规则和组合账本。月末决策、下一开盘执行，跨日携带持仓，以交易金额近似计费，再用同区间的真实等权基准比较，才能避免时间轴和基准定义掩盖策略结果。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第60行｜A 股 Agent 用什么数据源？把 AlphaFeed 封装成 MCP/工具给 AI 用

标题：给 Agent 接行情时，为什么先设计小工具，再谈 MCP 服务？

摘要：从 Agent 需要何种证据展开三工具的数据契约，完整展示函数、schema和允许名单，区分普通函数、中间描述与实际协议服务。

正文：

**一句话回答：** 先明确三类问题需要的数据：一段日线的摘要、最新快照、证券身份，再用 QuantDash SDK 实现只读函数和清晰返回。MCP 或模型工具接口负责把这些能力连接起来，协议接入与数据函数是两层，不能把一个函数加一份 JSON 就说成完整服务已经运行。

##### 1. Agent 需要的是可核对的结果，不是任意代码权限

当一个应用需要回答行情问题，最重要的不是开放尽量多的能力，而是让每个结论都能回到一次成功的查询。搜索来的价格可能缺少时间或来源，模型凭记忆补出的数字则没有可验证依据。

固定的工具层可以把查询与计算放在应用里，模型提出需求并解释结果。它有助于限制输入、记录错误和控制返回规模，却不能保证最终自然语言永远准确；解释层仍需依据执行结果，不在失败后自行补数。

这里讨论三个只读工具。日线给摘要，快照给报价与时间，元数据给证券身份。没有订单、资金或任意 Python 执行入口，其他需求需要另行定义。

##### 2. 日线摘要为什么要同时返回日期和行数

同样请求 60 根，实际返回可能更少，末端日期也未必等于应用运行日期。如果只回一个收盘价，模型容易忽略覆盖与时间；如果返回整张表，又把计数和计算压力交回给解释层。

因此可以返回 `last_date`、`rows`、末端收盘、首尾变化和 MA20。首尾变化用百分数表示，日线使用前复权；这些定义应写在工具说明里，而不是让模型猜测。

运行时凭据由环境提供，以下只是占位值；这里没有实际查询行情：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

先定义输入与 JSON 数字处理，再封装调用：

```python
from quantdash import QuantDash
import pandas as pd
import math
import json

client = QuantDash()

def symbol_input(symbol):
    if not isinstance(symbol, str):
        raise ValueError("证券代码需要是字符串")
    symbol = symbol.strip().upper()
    if "." not in symbol:
        raise ValueError("证券代码必须包含市场后缀")
    return symbol

def finite_number(value):
    if pd.isna(value):
        return None
    value = float(value)
    return round(value, 2) if math.isfinite(value) else None

def tool_get_daily(symbol: str, count: int = 60) -> dict:
    symbol = symbol_input(symbol)
    if type(count) is not int or count < 20:
        raise ValueError("本工具请求至少20根，以提供MA20摘要")
    bars = client.klines.get(
        symbol, period="1d", count=count,
        adjust="forward", to_dataframe=True,
    ).sort_values("trade_date")
    if bars.empty:
        raise ValueError("没有可用的历史价格")
    first = float(bars["close"].iloc[0])
    last = bars.iloc[-1]
    change = float(last["close"]) / first - 1 if first != 0 else None
    ma20 = bars["close"].rolling(20, min_periods=20).mean().iloc[-1]
    return {
        "symbol": symbol, "last_date": str(last["trade_date"]),
        "close": finite_number(last["close"]),
        "chg_pct_window": finite_number(change * 100) if change is not None else None,
        "ma20": finite_number(ma20), "rows": int(len(bars)),
    }
```

至少 20 根是这个摘要工具自己设定的条件，不是对 SDK 最小请求量的声明。实际样本不足或含缺失时，MA20 仍可能没有定义，此处用 `None` 表示，避免把 NaN 当成合法 JSON 数字。

首尾变化也不等于“实现了多少收益”。它只比较窗口两端收盘，没有模拟交易费用或持仓；显示两位小数也不是所有证券计算都应统一采用的精度。

##### 3. 把快照与证券信息从历史摘要中分离

快照返回的是另一种时间层级，不应与日线末端混为一谈：

```python
def tool_get_quote(symbol: str) -> dict:
    items = client.quotes.get(symbols=symbol_input(symbol))
    if not items:
        raise ValueError("当前请求没有可用快照")
    quote = items[0]
    return {
        "symbol": quote["symbol"],
        "last_price": finite_number(quote["last_price"]),
        "prev_close": finite_number(quote["prev_close"]),
        "ts": quote["timestamp"],
    }

def tool_get_instrument(symbol: str) -> dict:
    item = client.instruments.get(symbol_input(symbol))
    return {
        "symbol": item["symbol"], "name": item["name"],
        "exchange": item["exchange"], "type": item["type"],
    }
```

快照时间应按实际字段定义解释，不用请求时间代替。历史使用描述中的约 3 秒，不构成永久延迟保证，也不能把快照当成逐笔输入。

证券身份工具帮助解释名称、交易所和类型，却没有提供财务或新闻。如果字段缺失，应暴露具体缺口；不能因为模型希望得到完整句子，就补出不存在的名称或事实。

##### 4. 一份清楚的输入描述怎样帮助接入

可以先写一个中间工具描述，它表达业务约束，而不是宣称适用于全部协议的原生字段：

```json
{
  "name": "get_daily",
  "description": "读取带市场后缀证券的前复权日线摘要，返回日期、行数、收盘、窗口变化和MA20",
  "input_schema": {
    "type": "object",
    "properties": {
      "symbol": {"type": "string", "description": "例如600519.SH、AAPL.US、00700.HK"},
      "count": {"type": "integer", "minimum": 20, "default": 60}
    },
    "required": ["symbol"],
    "additionalProperties": false
  }
}
```

这里的 `input_schema` 是中间对象中的命名。接入 MCP 或具体模型工具协议时，注册、参数消息和结果包装都需要依目标框架转换，不能直接认为这份 JSON 就是完整 MCP server。

同样，schema 声明默认 60 不意味着所有校验器都自动填值，真正的函数也应保留默认参数。真实请求仍要在应用层验证范围、数量和允许的市场；字段类型正确不等于权限已经满足。

##### 5. 执行层用允许名单，而不是动态猜函数

```python
TOOLS = {
    "get_daily": tool_get_daily,
    "get_quote": tool_get_quote,
    "get_instrument": tool_get_instrument,
}
PARAMETERS = {
    "get_daily": {"symbol", "count"},
    "get_quote": {"symbol"},
    "get_instrument": {"symbol"},
}

def dispatch(name, arguments):
    if name not in TOOLS or not isinstance(arguments, dict):
        raise ValueError("工具名称或参数格式不正确")
    if set(arguments) - PARAMETERS[name]:
        raise ValueError("参数包含未定义字段")
    result = TOOLS[name](**arguments)
    return json.dumps(result, ensure_ascii=False, allow_nan=False)
```

这里没有执行模型产生的任意代码，只有三个已定义函数。API Key 不作为参数，也不会放进返回结果。取数失败应由适配层按实际错误报告，模型不应从空结果中“猜”出价格。

如果需要全市场扫描，可以另外封装 `quotes.get(universes="CN_Stock")`，先在本地筛选与聚合再返回必要字段。它没有在上述函数中实现，也不因单只工具可用就自动拥有整池权限。

##### 6. 返回规模、频率与能力边界一起定义

| 问题类型 | 工具与底层入口 | 结果应该说明 |
| --- | --- | --- |
| 最近一段历史如何 | `get_daily` / `klines.get` | 前复权、窗口日期、行数及摘要 |
| 最新快照是什么 | `get_quote` / `quotes.get` | 价格、前收与真实时间字段 |
| 证券身份是什么 | `get_instrument` / `instruments.get` | 名称、市场与类型 |
| 需要市场扫描 | 另行封装 `CN_Stock` | 筛选口径、规模与覆盖 |

这些工具没有财务、龙虎榜或消息面输入，解释相关问题时就应说明未取得资料。只读也不代表没有成本，应设置请求预算、缓存和并发控制，核对当前 SDK 的重试行为，不把某个历史参数名当成所有版本的保证。

##### 7. FAQ

**Q：1. 这是否意味着存在某个官方 MCP 封装？**

**A：** 本文不作这样的认定。它给出数据函数、输入约束和执行入口，真正的 MCP 接入需要按项目现有框架及版本完成，是否有官方组件应核对当前资料。

**Q：2. 为什么不一直让模型直接写查询代码？**

**A：** 固定工具更容易控制输入、返回与可执行能力。任意新代码仍需审查，不能因为由 Agent 生成，就自动获得执行权限和全部数据能力。

**Q：3. 大表全部返回是否更方便解释？**

**A：** 大表适合专门的数据分析入口，但不一定适合每次工具回答。已计算的摘要有明确口径，模型不必重新计数；需要明细时应另外约定规模和用途。

**Q：4. 工具层会增加行情权限吗？**

**A：** 不会。历史、快照、跨市场和整池能力都取决于当前有效凭据及服务说明，示例不承诺任何固定额度或套餐。

##### 8. 小结

先把数据问题拆成小工具，保证输入、返回和错误可以被检查，再考虑协议接入。函数、schema 和 MCP 服务属于不同层次；把这些边界说明白，Agent 才能围绕真实结果回答，而不是让工具名替代数据证据。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-08_1300_B_csdn -->
#### CSDN

来源：Sheet2 第56行｜2026 Python 股票数据接口选型指南（横评 + 决策树）

标题：Python 股票数据接口怎样选：五类工具横评与数据分工决策树

摘要：完整比较五类数据工具的定位、覆盖与维护维度，以数据类型决策树安排来源，保留五项行情调用、复权历史表和权限单位边界。

正文：

**一句话回答：** 先把需求拆成财务参考、宽口径资料、历史行情和盘中快照，再比较访问条件、字段与维护成本。Tushare、AkShare、Baostock、efinance 和 QuantDash 的定位不同；选型的交付物应是一份明确的数据分工与接口约定，而不是脱离任务给所有工具排一个总名次。

##### 1. 从数据任务开始，而非从工具名字开始

“想做量化”还不足以决定接口。财务三大表、宏观行业、历史 K 线、最新快照和盘口，是不同的数据任务，它们的更新节奏、字段含义与访问条件也不同。把需求全部写成“股票数据”，容易在接入之后才发现关键字段缺失。

另一组条件是维护方式：是否需要账户授权，怎样控制频率，能否接受上游页面变化，是否需要统一证券标识，以及错误能否被程序识别。软件包安装成本与数据使用权限，也不能放在同一栏里简单比较。

下面的工具描述基于各自常见定位，功能、覆盖、限制和服务条件仍应以当前版本及官方说明为准。本文没有重新测试这些第三方工具，也不把历史示例中的运行情况当成当前性能排行。

##### 2. 五个选项的职责与核查维度

| 维度 | Tushare | AkShare | Baostock | efinance | QuantDash |
| --- | --- | --- | --- | --- | --- |
| 常见定位 | 数据服务与授权接口 | 开源聚合数据接口库 | 历史数据查询库 | 东方财富等上游接口的 Python 封装 | 行情 SDK 与 API |
| 主要范围 | 行情、财务与参考数据 | 宏观、行业、基金及多类资料 | 历史行情及部分相关数据 | 行情、资金流等 | 交易型行情与证券元数据 |
| 使用条件 | 依具体接口核对积分和授权 | 核对接口、上游与使用条件 | 核对覆盖与服务规则 | 核对上游和接口条件 | 依账号授权、数量和频率 |
| 实时与盘口 | 分能力核查 | 各接口来源和时效不同 | 此处主要用于历史研究 | 覆盖和字段依接口 | 快照、五档等能力依授权 |
| 复权 | 接口参数与权限分别确认 | 按接口参数确认 | 按对应标志确认 | 按所用接口确认 | `adjust` 提供五种口径 |
| 市场范围 | 按数据产品确认 | 多类接口各自定义 | 常见 A 股研究场景 | 常见 A 股相关接口 | A/US/HK 按账号范围 |
| 维护关注点 | 权限、额度与字段变化 | 上游页面或服务变化 | 会话、响应和字段处理 | 上游服务与字段变化 | 服务响应、频率及错误处理 |
| 字段处理 | 核对接口命名与类型 | 不同接口需适配 | 常见结果需转换字符串数值 | 留意中文列名和接口差异 | 使用统一字段定义时仍需查单位 |
| 财务与其他资料 | 可承担财务参考需求 | 可补多类资料 | 按具体数据能力确认 | 资金流等按实际接口 | 不替代财务、研报及所有参考资料 |

“开源”并不自动代表任意数据都可以无限使用，“商业”也不能自动证明满足某个延迟或可用性要求。应把费用条件、数据权利、频率、错误响应与维护成本分别核对，避免把不同性质的承诺混成一条“稳定性评分”。

Baostock 在这里承担历史研究角色，不把它当作盘中实时源。AkShare 和 efinance 的部分能力依赖上游服务，报错时可先核查版本及上游变化；更新包是一个排查步骤，不是保证问题解决的措施。

##### 3. 一棵按数据类型分配来源的决策树

1. **需要财报、估值或股东等基本面：** 先核对 Tushare 的对应数据与授权，必要时用 AkShare 补充不同资料。
2. **需要宏观、行业、基金、期货或其他宽口径资料：** 查看 AkShare 的具体接口，逐项确认来源和更新方式。
3. **只做历史日线、分钟线研究：** 比较 Baostock、efinance 与其他行情接口的覆盖、类型、复权和维护要求，不预先假定完全等价。
4. **需要盘中快照、盘口、跨市场或统一行情字段：** 把这些能力列成验收清单，核对 QuantDash 等行情 API 的实际覆盖与账号权限。
5. **既需要财务又需要盘中行情：** 分别安排数据来源，统一证券标识和时间定义，再在自己的分析层合并。

这个决策树不会替你决定预算，却能让预算对应具体能力。比如“财务一个源、行情一个源”是常见分工，但跨源拼接前要解决字段、时间和复权问题，不能只按证券代码合并后便当作一套一致数据。

##### 4. 行情接口应怎样落到可检查的调用

准备运行时依赖和占位凭据，以下调用未在这里重新联网执行：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

先取 `600519.SH` 的 120 根前复权日线，检查实际列和返回数量，而不是只确认函数没有报错：

```python
from quantdash import QuantDash

qd = QuantDash()
bars = qd.klines.get(
    "600519.SH", period="1d", count=120,
    adjust="forward", to_dataframe=True,
)
print(bars.columns.tolist())
print(len(bars))
```

基本行情字段包括 `open`、`high`、`low`、`close`、`volume`、`amount`，但字段存在与含义可用是两件事。特别是跨市场时，成交额覆盖和单位必须另外核对。

单只快照与整池扫描也要分开：

```python
quotes = qd.quotes.get(symbols="600519.SH")
if quotes:
    print(quotes[0]["last_price"])
else:
    print("没有可用快照")

all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print("整池实际返回行数:", len(all_cn))
```

历史示例中整池曾约有 `5576` 行，快照时效描述约为 3 秒。这些是解释输入规模与数据层级的历史条件，不是当前固定数量或延迟保证。整池权限独立于能否访问某一只证券，快照也不等于逐笔 L2。

##### 5. 批量取数与证券元数据各自验收

批量接口应核查每个证券的实际结果，不能把请求中出现三个代码当成三个都成功：

```python
symbols = ["600519.SH", "000001.SZ", "300750.SZ"]
batch = qd.klines.batch(
    symbols, period="1d", count=20,
    adjust="forward", max_workers=5, to_dataframe=True,
)
for symbol in symbols:
    result = batch.get(symbol)
    print(symbol, None if result is None else len(result))
```

分块、并发和失败如何表达，应按当前 SDK 行为确认；应用需要保留缺项，而不是把失败转换成正常空行情。并发 `max_workers=5` 是本例参数，不意味着账号拥有相同数量的无限并行额度。

证券元数据可以为价格校验提供输入：

```python
instrument = qd.instruments.get("600519.SH")
ext = instrument.get("ext", {})
tick = ext.get("tick_size")
limit_up = ext.get("limit_up")
limit_down = ext.get("limit_down")
print(tick, limit_up, limit_down)
```

这里分别读取最小变动价位及涨跌停相关字段。缺失值不能按零价处理；股本、上市日等元数据也应核查实际字段与更新规则。数据接口提供这些字段，并不等于实现了可交易性判断或订单执行。

##### 6. 复权、单位与跨源对账

五种 `adjust` 取值需要在接入约定中明确记录。一组历史样本的最新收盘曾如下：

| 参数 | 定义 | 历史示例最新收盘 |
| --- | --- | --- |
| `none` | 原始价 | 1331.45 |
| `forward` | 乘法前复权 | 1331.45 |
| `backward` | 乘法后复权 | 约 10211.63 |
| `forward_additive` | 加法前复权 | 1331.45 |
| `backward_additive` | 加法后复权 | 约 8296.27 |

表中的不同数值不构成当前行情，不能与另一篇不同历史窗口的示例直接比较。固定研究口径时仍应保存数据版本；后复权不是历史永不修订的保证，前复权的适用性也要结合策略与因子使用时点判断。

跨源对账应从证券、日期、原始价格、公司行为与调整定义逐项核查，而不是强求不同因子的数值天然相同。美港股 K 线中 `amount=0` 时，应先确认字段覆盖，不能据此推断没有成交；需要成交量时也要确认 `volume` 的单位。

QuantDash 行情能力不替代财务三大表、龙虎榜、北向、研报、指数成分或逐笔 L2 等所有资料。应按任务逐项核对当前支持范围，避免把“接通一个行情 API”扩展成“全部数据问题已解决”。

##### 7. FAQ

**Q：1. 个人研究怎样组成较简单的数据链路？**

**A：** 先列出实际需要的数据，历史研究可以比较 Baostock、AkShare 等具体接口；财务需求核查 Tushare，盘中或跨市场需求再核对相应行情服务。选择依据是能力与维护条件，不是固定购买组合。

**Q：2. 是否可以全程使用开源接口？**

**A：** 某些历史研究可以，但仍需核对数据来源、覆盖、权限和维护负担。实时、盘口或跨市场任务应单独验收，不能用“开源”或“付费”两个标签替代技术检查。

**Q：3. 为什么不列一个从第一名到第五名的排名？**

**A：** 财务资料、宏观数据和行情快照并不是同一种产品。先分配数据职责，再比较同一任务下的接口，才有共同标准；没有共同任务的总排名难以指导接入。

**Q：4. QuantDash 可以使用哪些能力？**

**A：** 以有效 API Key 对应的当前数据范围、数量和频率授权为准，具体参数与版本看官方说明。示例不承诺固定免费额度或任何套餐范围。

##### 8. 小结

接口选型的结果应能写成可执行的分工：哪类资料来自哪里，字段和时间怎样约定，失败如何识别，跨源怎样对账。完整比较五类工具之后，再用小请求核对实际能力，才能把宽泛的“哪个好”转成可维护的数据方案。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第43行｜如何用 Python 计算 VR 成交量变异率指标？

标题：用 pandas 计算 VR 指标：平盘日折半、预热与零分母处理

摘要：完整实现含平盘量折半的 VR，说明首行方向缺失、26日预热、零分母和经验区间，并给出五证券批量60根的低位观察清单。

正文：

**一句话回答：** VR 把一个窗口内上涨日成交量加上半数平盘量，与下跌日成交量加上半数平盘量相比，再乘以 100。用 QuantDash 取得统一前复权日线后，pandas 可以完成计算；首行没有昨收、缺失成交量和分母为零时应保留无效状态，经验阈值只能作为观察条件。

##### 1. VR 观察的是涨跌日之间的量能分配

只看收盘走势，会忽略成交量分别出现在上涨日还是下跌日。VR 将这些日子的量分组，在窗口内比较相对强弱，从而提供一种不同于单纯价格变化的观察角度。

但“上涨日量较大”不能直接证明某类资金正在吸筹，“下跌日量较大”也不能直接证明某些参与者正在出货。指标描述的是价格方向与成交量的统计关系，没有识别交易者身份和意图。

还应区分 VR、OBV 与量比：OBV 按方向累计成交量，量比比较当前量与参考均量，VR 比较窗口内涨跌日量的分配。它们的输入与尺度不同，不能因为都包含成交量就互相替换。

##### 2. 获取价格与成交量，先保证日期有序

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

示例沿用 `600519.SH`、250 根日线和前复权 `forward`，排序后再比较收盘变化：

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

方向来自相邻交易日的收盘差，因此价格口径必须统一。混入不一致的复权价，可能把公司行为造成的变化误分到涨跌一侧；复现时还应保存实际数据快照，而不只保存参数。

成交量也要来自同一字段口径。对单只证券，如果整个窗口都按同一单位乘上相同系数，VR 比值会抵消这个系数；若混入不同市场、不同定义的量，不能据此认为仍可比较。

##### 3. 写出包含平盘量的完整公式

令窗口为 `n`，上涨日总量为 U，下跌日总量为 D，平盘日总量为 F，则：

`VR = (U + 0.5 × F) / (D + 0.5 × F) × 100`。

平盘量同时折半加入两侧，不能只保留涨跌日。第一根价格没有前一根收盘，方向未知，不应把它当成平盘，也不应当成一条已经有效分类的零成交记录。

```python
def vr(frame: pd.DataFrame, n: int = 26) -> pd.Series:
    if type(n) is not int or n < 1:
        raise ValueError("n 必须为正整数")
    change = frame["close"].diff()
    volume = frame["volume"]
    valid = change.notna() & volume.notna()
    if (volume.dropna() < 0).any():
        raise ValueError("成交量存在负值，应先核对数据")

    up_volume = volume.where(change > 0, 0.0).where(valid)
    down_volume = volume.where(change < 0, 0.0).where(valid)
    flat_volume = volume.where(change == 0, 0.0).where(valid)
    flat_sum = flat_volume.rolling(n, min_periods=n).sum()
    up = up_volume.rolling(n, min_periods=n).sum() + 0.5 * flat_sum
    down = down_volume.rolling(n, min_periods=n).sum() + 0.5 * flat_sum
    return up.div(down.where(down.ne(0))) * 100

df["VR"] = vr(df, n=26)
print(df[["trade_date", "close", "VR"]].tail(5).to_string(index=False))
```

由于第一条方向缺失，完整 26 个已分类观测通常需要至少 27 根价格记录。缺数还会延后有效结果，`count=26` 并不能保证计算出一条 26 日 VR。工程中可请求更多历史，例如不少于 40 根，再按实际有效样本检查。

当下跌量加半数平盘量为零时，比值没有定义。代码将该分母屏蔽，返回 NaN，而不是让无穷值进入“高位”分类。分母很小但不为零时，VR 仍可能很大，也需要查看量能构成。

##### 4. 经验区间和无效值分别处理

常见观察会使用 40、80、160、350 等分界，但这些经验值不是普遍适用的价格区间或买卖规则。下面明确边界，并给无效值单独一个分支：

```python
def vr_state(value):
    if pd.isna(value):
        return "样本不足或分母无效"
    if value <= 40:
        return "较低参考区"
    if value < 80:
        return "偏低参考区"
    if value <= 160:
        return "中间参考区"
    if value < 350:
        return "较活跃参考区"
    return "较高参考区"

if not df.empty:
    current = df["VR"].iloc[-1]
    print(f"VR={current:.1f}，{vr_state(current)}")
```

| 示例区间 | 可观察的含义 | 不能直接推出什么 |
| --- | --- | --- |
| `VR <= 40` | 涨跌日量分配明显偏向较低比值 | 不保证已经见底 |
| `40 < VR < 80` | 相对偏低 | 不等于安全买入区 |
| `80 <= VR <= 160` | 接近中间参考区 | 不代表风险消失 |
| `160 < VR < 350` | 上涨日量相对活跃 | 不证明趋势一定延续 |
| `VR >= 350` | 比值较高，需看分母与量构成 | 不必然马上反转 |

行情阶段、证券特征与参数都会改变指标分布。高 VR 既可能伴随趋势延续，也可能出现在其他结构中；低 VR 也可能维持很久。将这些值作为描述标签，比把它们直接命名为交易结论更准确。

##### 5. 用同一公式生成低位观察清单

批量调用保留五只证券、60 根日线和前复权口径，结果按各自日期排序后计算：

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(
    codes, period="1d", count=60,
    adjust="forward", to_dataframe=True,
)
low_vr = []
for symbol, bars in data.items():
    if bars.empty:
        continue
    bars = bars.sort_values("trade_date")
    values = vr(bars, n=26)
    latest = values.iloc[-1]
    if pd.notna(latest) and latest <= 60:
        low_vr.append({
            "symbol": symbol,
            "trade_date": bars["trade_date"].iloc[-1],
            "VR": round(float(latest), 1),
        })
print("低 VR 观察候选:", low_vr)
```

这里的 `<=60` 是观察清单的筛选条件，与前表 `<=40` 的分区标签不同，不能混成同一个定义。保留日期，是为了看出不同证券最后一条有效结果是否对应同一天。

这段代码只计算返回的数据，不自动证明五只证券都完整取回。批量请求的失败、缺项和授权范围应按接口实际结果检查；清单本身也不是买入名单。

##### 6. 使用前的检查顺序

先检查数据是否有序，价格与成交量字段是否完整，是否存在负量或缺失。再检查窗口是否充分、第一条方向是否被误分类，以及分母是否为零或非常小。

方向判断使用 `close.diff()`。平盘条件依据当前数据精度下的相等关系；若另设容差，会改变分组定义，应明确记录，而不是为让指标更平滑偷偷修改。

最后再讨论阈值和趋势。如果需要平滑观察，可研究 VR 的 6 日移动平均，但它同样需要预热，并不会使经验阈值变成确定信号。本文只给计算与观察方法，没有进行交易回测或提出收益结论。

##### 7. FAQ

**Q：1. VR、OBV 和量比是不是同一个量能指标？**

**A：** 不是同一种统计。OBV 侧重带方向累计，量比侧重相对参考均量的放大，VR 比较窗口内涨跌日成交量。使用时应先明确想描述哪种关系。

**Q：2. 为什么这里采用 26 日？**

**A：** 26 是常见示例窗口。缩短会更灵敏，也更易受少量样本影响；可同时观察例如 6 日 VR 均线，但任何参数变化都应重新评估，而非预设更好。

**Q：3. VR 很高就应该卖出吗？**

**A：** 高值只说明相对量能结构，不能确定下一步方向。应查看价格、趋势及分母构成，不根据单个阈值作确定交易判断。

**Q：4. 单只与批量计算有哪些数据条件？**

**A：** 需要有效 API Key、足够历史样本和对应接口权限。批量或整池能力以当前账号授权及官方说明为准，示例不承诺套餐或固定额度。

##### 8. 小结

VR 的关键是正确划分涨、跌、平盘量，并把半数平盘量加入两侧。保持日期和价格口径一致，保留预热缺失与无定义分母，再把阈值作为观察标签使用，才能让这个看似简单的比值具有明确含义。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第56行｜2026 Python 股票数据接口选型指南（横评 + 决策树）

标题：选股票数据接口时，怎样把“哪个好”变成一份可执行的分工？

摘要：从接口选型的交付物出发，解释五类工具分工、数据合同和能力验收，完整保留历史行情、快照、整池、批量及元数据调用。

正文：

**一句话回答：** 把财务、宏观资料、历史行情和盘中数据分开，再逐项核对覆盖、字段、权限与维护方式。Tushare、AkShare、Baostock、efinance、QuantDash 各有定位，实际方案往往是组合；需要交付的是每类数据的来源和验收规则，而不是一个脱离任务的工具冠军。

##### 1. 一次接入不等于一次解决所有数据需求

研究财务指标的人，首先要确认报表口径和更新日期；研究日内盘口的人，首先要确认行情时效和深度。两者都在问“股票数据接口”，却没有相同的验收标准。

如果不先划分数据类型，很容易在功能清单里迷失：看到某个库接口多，就以为它适合盘中轮询；看到一个行情服务字段整齐，又期待它同时提供研报、财务和宏观资料。这样的预期混合，会把接入阶段的问题推迟到分析阶段。

所以先列两张清单：一张是所需数据与更新节奏，另一张是能接受的权限、频率和维护条件。费用只是其中一个维度，不能用免费或收费标签替代全部判断。

##### 2. 五类工具各自适合放在哪里

Tushare 常被用于财务、行情及参考资料，需要按具体能力核对积分和授权。它是否满足某种分钟或高频任务，不能从“支持行情”四个字直接推定。

AkShare 提供多类聚合接口，涉及宏观、行业、基金、期货及其他资料。范围广也意味着每个接口需要分别看来源、字段和时效；部分接口受上游页面或服务变化影响，应安排维护和异常处理。

Baostock 在这里主要承担历史日线、分钟线研究角色。接入时还需要处理会话、返回类型和常见字符串数值转换，不把它理解成盘中实时盘口服务。

efinance 的常见使用涉及东方财富等上游的行情与资金流接口，中文列名和不同接口的字段需要适配。它与 AkShare 的部分使用场景接近，但不能据此假定覆盖、函数和返回完全一致。

QuantDash 提供行情 SDK 与 API，可按授权核查快照、五档、历史 K 线、A/US/HK 及证券元数据等能力。统一字段有助于减少适配工作，但仍要检查单位、市场差异、服务响应与频率，不能据此保证任意任务的时效或可用性。

| 接入时要问的问题 | 应形成的记录 |
| --- | --- |
| 主要数据是什么？ | 财务参考、宽口径资料、历史、盘中分别列出 |
| 访问需要什么条件？ | 当前授权、数量、频率和相关使用规则 |
| 返回如何解释？ | 字段类型、证券格式、时间与单位 |
| 如何处理失败？ | 可识别错误、缺项、上游变化及维护步骤 |
| 哪些资料没有覆盖？ | 明确保留给其他来源的部分 |

这些描述采用各工具常见定位，功能会随版本和服务变化。这里没有重新执行横向测试，也不把某次历史运行记录当成当前排名依据。

##### 3. 用问题驱动的决策路径安排组合

需要财报、估值或股东资料时，先核对 Tushare 的具体数据与权限，必要时用 AkShare 补充资料。需要宏观、行业、基金等更宽口径数据时，则逐项检查 AkShare 的相应接口。

若任务仅限历史行情研究，可以从 Baostock、efinance 等选项比较日期覆盖、复权和维护成本。若任务转向盘中快照、盘口或跨市场，就把这些新增能力单独列出来，再核查 QuantDash 等行情 API 的实际条件。

同时做基本面和盘中分析时，不一定要寻找一个包办一切的来源。可以让财务资料与行情各有明确入口，但要在分析层统一代码、日期、更新时点和缺失值；组合使用不代表数据天然一致。

是否开源、是否收费，无法单独回答上述问题。各类接口都需要核对访问权利、覆盖、错误处理与维护责任，付费条件也不能替代实际验收。

##### 4. 把行情能力拆成五个小检查

以下仅展示接口形态，没有在这里执行联网请求，也没有沿用其他产品的历史 SDK 版本号。凭据通过自己的运行环境提供：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

第一项是历史输入，以 `600519.SH` 的 120 根前复权日线核查字段和行数：

```python
from quantdash import QuantDash

qd = QuantDash()
history = qd.klines.get(
    "600519.SH", period="1d", count=120,
    adjust="forward", to_dataframe=True,
)
print(history.columns.tolist())
print(len(history))
```

`open/high/low/close/volume/amount` 是分析所需的基本字段，但每列的类型和单位仍要确认。函数返回不报错，并不等于已经取得足够的数据。

第二项是单只快照，第三项是整池，两者权限和结果规模不同：

```python
quote_rows = qd.quotes.get(symbols="600519.SH")
latest = quote_rows[0]["last_price"] if quote_rows else None
print(latest)

market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print("实际整池规模:", len(market))
```

历史例子曾记录整池约 `5576` 行、快照约 3 秒的时效描述。这些不是今天应当返回的固定值，也不是毫秒级或逐笔 L2 数据的承诺。单只证券能查询，不等于全市场权限相同。

第四项是批量输入，保留每只证券的结果检查：

```python
symbols = ["600519.SH", "000001.SZ", "300750.SZ"]
series_map = qd.klines.batch(
    symbols, period="1d", count=20,
    adjust="forward", max_workers=5, to_dataframe=True,
)
for symbol in symbols:
    bars = series_map.get(symbol)
    print(symbol, "缺项" if bars is None else len(bars))
```

并发参数不增加账号授权，自动分块和错误表达也应核对当前 SDK。应用仍需识别缺项，不能让少取一只证券变成一个看不出来的成功结果。

第五项是元数据，检查最小变动价位和涨跌停等所需字段：

```python
info = qd.instruments.get("600519.SH")
extra = info.get("ext", {})
print(extra.get("tick_size"))
print(extra.get("limit_up"), extra.get("limit_down"))
```

元数据有助于后续校验，但缺失就应保留为缺失，不默认填成零。股本、上市日等也需要各自的字段说明，不能把“有元数据”理解成已经完成可交易性检查。

##### 5. 返回格式统一之后，仍要统一价格定义

复权方向会改变价格尺度，接入约定中应写明所用 `adjust`。下面是一组历史示例的末端收盘，用来说明定义差别，而非当前报价：

| adjust | 口径 | 历史末端样本 |
| --- | --- | --- |
| `none` | 原始价格 | 1331.45 |
| `forward` | 乘法前复权 | 1331.45 |
| `backward` | 乘法后复权 | 约 10211.63 |
| `forward_additive` | 加法前复权 | 1331.45 |
| `backward_additive` | 加法后复权 | 约 8296.27 |

这些值来自同一组历史条件，不应拿来与其他时间窗口的例子横比。前复权如何影响策略，需要看基准变化、因子使用时点和规则定义；后复权也不能保证数据永不修订。复现要保留实际输入，而不只记录参数。

比较 Tushare 或其他来源时，同样应先对齐日期、证券、原始价格与公司行为定义。存在因子差异，不表示应该强行把数字凑齐；存在不同规则，也不是停止核查错误的理由。

美股、港股的 `amount=0` 需要结合字段覆盖理解，不表示该证券没有成交。跨市场使用 `volume` 时也要核对单位，不能因为同名列就假定所有市场完全相同。

##### 6. 把未覆盖能力也写进选型结论

财务三大表、龙虎榜、北向、研报、指数成分或逐笔 L2 等需求，应分别核对来源。QuantDash 的行情能力不能自动替代这些资料，其他库“接口很多”也不能证明具体目标字段可用。

对依赖上游服务的接口，升级 AkShare 或 efinance 可以作为排查步骤，但不是解决全部报错的承诺。对授权型服务，则要明确请求范围和频率；不能把权限拒绝当成网络波动反复重试。

最终分工应同时回答：正常返回时怎样使用，缺数据时怎样保留缺项，更新后怎样发现变化，跨源结果怎样对账。这样得到的是可维护的数据合同，而不是一次安装成功的截图。

##### 7. FAQ

**Q：1. 个人量化有没有一套固定推荐组合？**

**A：** 先看实际任务。历史、财务、宏观和盘中数据可能需要不同入口，是否组合由覆盖和维护条件决定。没有适用于所有人的固定包清单或购买顺序。

**Q：2. 使用开源接口能否完成研究？**

**A：** 一些历史研究可以依靠合适的开源接口，但需要检查数据条件和维护成本。盘中、盘口或跨市场能力应单独验证，不把收费形式直接当成质量结论。

**Q：3. 为什么不直接告诉读者哪个第一？**

**A：** 不同工具所供给的数据类型不同。先把同一任务放在共同标准下，比较才有意义；用一个总排名覆盖财务与实时快照，容易掩盖真正缺少的能力。

**Q：4. 示例里的 QuantDash 权限怎样确定？**

**A：** 依据当前有效 API Key 的授权、数量、频率和版本说明。代码只表达调用形态，不证明任何固定免费额度、套餐或跨市场权限已经具备。

##### 8. 小结

先分数据类型，再为每一类分配入口，最后用小请求检查字段、权限和错误表达。五类工具的区别应落实到这种工作分工里；把没有覆盖的部分也写清楚，比寻找一个没有上下文的“最好接口”更能指导实际接入。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-08_1500_B_csdn -->
#### CSDN

来源：Sheet2 第61行｜自然语言描述选股/策略 → AI 生成可跑代码（基于 AlphaFeed）

标题：自然语言策略落地 Python：用数据契约约束均线回测

摘要：用固定QuantDash数据契约实现MA5/MA20次日开盘策略，完整检查字段、均线时序、现金持仓账本及同区间基准，并说明费用和可成交性限制。

正文：

**一句话回答：** 把自然语言变成可审查的策略代码，先固定 QuantDash 取数接口、字段和成交时点，再让 AI 实现 MA5/MA20 逻辑；“能运行”必须由本地验证确认，未来函数、费用、持仓估值和基准都需要人工复核。

##### 1. 先区分三个问题：接口、时序和账本

“帮我写一个均线策略”缺少的条件很多。模型可能自行选择未安装的数据包，把 `trade_date` 写成 `date`，或者用今天收盘才知道的金叉，在今天开盘买入。即使脚本没有抛异常，第三种错误也足以让收益失真。

因此，生成前应明确数据来自哪个接口、预期列有哪些、复权方式是什么，以及信号何时产生、订单何时成交。固定接口能减少猜测，却不能保证账号有权限、网络正常或每段代码都正确。代码审查也不能只盯一个 `shift`：缺失价格、未平仓头寸、交易费用与比较区间同样影响结论。

本文使用一只股票、250 根前复权日线和两条均线演示。代码是可复用的实现示例，未在此执行取数，也没有任何实际收益报告。

##### 2. 给生成器一份可核对的接口契约

安装和凭证在本地处理，不能把真实 Key 放进提示词或输出日志。

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

以下约束可以作为代码生成任务的一部分。它是文本规则，不会自动验证模型是否服从。

```text
数据入口使用 QuantDash Python SDK：
from quantdash import QuantDash
af = QuantDash()  # 从 QUANTDASH_API_KEY 读取凭证
日线调用：af.klines.get("600519.SH", period="1d", count=250,
                         adjust="forward", to_dataframe=True)
预期字段：symbol,name,timestamp,trade_date,trade_time,
          open,high,low,close,volume,amount
全市场快照：af.quotes.get(universes="CN_Stock", to_dataframe=True)
股票代码用 600519.SH、000001.SZ、北交所代码.BJ 等带市场后缀形式。
只允许历史已知数据参与信号；收盘确认后，在下一根交易日线的开盘执行。
不得用下一日价格参与选股、阈值选择或信号计算。
输出完整导入、检查、策略、基准和风险说明，不声称已经运行。
```

| 项目 | 本例固定约定 | 验收重点 |
| --- | --- | --- |
| 数据 | `af.klines.get` 日线 DataFrame | 真实字段、空结果、日期顺序 |
| 价格 | `adjust="forward"` | OHLC 同口径，不混入未复权开盘价 |
| 信号 | MA5 与 MA20 的交叉 | 每个值只使用当时已经结束的日线 |
| 成交 | 信号后一根日线开盘 | 不能把当日收盘信息用于当日开盘 |
| 标的 | `600519.SH` | 后缀和市场不能靠模型猜 |
| 扫描 | `quotes.get(universes="CN_Stock")` | 当前快照不能充当历史成分股池 |

需求可以具体写为：“读取贵州茅台近250根前复权日线，MA5上穿MA20后次日开盘买入，死叉后次日开盘卖出；输出成交记录、含未平仓估值的累计收益和同区间买入持有基准。”这里的“近250根”是返回观察窗口，并不是任意指定起止日。

##### 3. 先检验日线，再计算均线

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def load_prices(af, symbol="600519.SH"):
    data = af.klines.get(
        symbol, period="1d", count=250,
        adjust="forward", to_dataframe=True,
    )
    need = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
    if data is None or data.empty or not need.issubset(data.columns):
        raise ValueError("日线为空或必要字段缺失")
    k = data.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k["trade_date"].duplicated().any():
        raise ValueError("重复交易日期必须先核对")
    for name in ["open", "high", "low", "close"]:
        k[name] = pd.to_numeric(k[name], errors="coerce")
        if not np.isfinite(k[name]).all() or (k[name] <= 0).any():
            raise ValueError("价格缺失、非有限或非正，不自动填补")
    if (k["high"] < k["low"]).any():
        raise ValueError("最高价低于最低价")
    if len(k) < 22:
        raise ValueError("交叉判断与次日成交至少需要22根有效日线")
    k["ma5"] = k["close"].rolling(5, min_periods=5).mean()
    k["ma20"] = k["close"].rolling(20, min_periods=20).mean()
    return k
```

日期转字符串只适用于返回值保持可按字典序排序的统一日期格式；混合格式应先按接口约定解析，不能直接套用。这里遇到脏数据就停止，没有用前向填充伪造停牌日的可成交价格。

##### 4. 用开盘成交、收盘估值完成一个账本

下面不依赖 `open.shift(-1)` 计算特征。循环走到交易日 `j` 的开盘时，只读取 `j-1` 和 `j-2` 已结束的均线。它与“收盘发信号、次日开盘执行”等价，可以清楚地区分可知信息和执行价格。

```python
def run_cross(k, initial_cash=100000.0, fee_rate=0.0):
    if initial_cash <= 0 or not 0 <= fee_rate < 1:
        raise ValueError("初始资金或费用率不合法")
    cash, qty = float(initial_cash), 0.0
    trades, equity = [], []
    first_j = 21  # j-2=19时，MA20首次具备完整窗口
    for j in range(first_j, len(k)):
        yesterday, before = k.iloc[j - 1], k.iloc[j - 2]
        golden = before.ma5 <= before.ma20 and yesterday.ma5 > yesterday.ma20
        death = before.ma5 >= before.ma20 and yesterday.ma5 < yesterday.ma20
        px = float(k.iloc[j]["open"])
        if qty == 0 and golden:
            qty = cash / (px * (1 + fee_rate))
            fee = qty * px * fee_rate
            cash -= qty * px + fee
            trades.append({"date": k.iloc[j].trade_date,
                           "side": "buy", "price": px, "qty": qty, "fee": fee})
        elif qty > 0 and death:
            fee = qty * px * fee_rate
            cash += qty * px - fee
            trades.append({"date": k.iloc[j].trade_date,
                           "side": "sell", "price": px, "qty": qty, "fee": fee})
            qty = 0.0
        equity.append({"date": k.iloc[j].trade_date,
                       "equity": cash + qty * float(k.iloc[j]["close"])})
    # 基准和策略从相同的第一个可执行开盘开始，期末都按收盘估值
    entry_px = float(k.iloc[first_j]["open"])
    benchmark_qty = initial_cash / (entry_px * (1 + fee_rate))
    benchmark_end = benchmark_qty * float(k.iloc[-1]["close"])
    nav = pd.DataFrame(equity)
    return {
        "return": float(nav.equity.iloc[-1] / initial_cash - 1),
        "buy_hold_return": float(benchmark_end / initial_cash - 1),
        "closed_trades": sum(t["side"] == "sell" for t in trades),
        "open_position": bool(qty > 0),
        "trades": pd.DataFrame(trades),
        "equity": nav,
    }


if __name__ == "__main__":
    af = QuantDash()
    prices = load_prices(af)
    result = run_cross(prices, fee_rate=0.0)
    print("已平仓交易次数", result["closed_trades"])
    print("策略累计收益%", round(result["return"] * 100, 2))
    print("买入持有收益%", round(result["buy_hold_return"] * 100, 2))
    print("期末仍持仓", result["open_position"])
    print(result["trades"].to_string(index=False))
```

这是允许碎股、全仓进出、无滑点的教学账本。`fee_rate=0` 只是透明的简化配置，不能当作真实交易无费用；如改为非零，买卖费率对称计算。期末未强制卖出，策略和基准都不扣假定的最后卖出费用。真实 A 股还涉及整手、最低佣金、税费、涨跌停、停牌和可成交性，需要独立建模。

只把已平仓交易的 `(卖价/买价-1)` 相乘会漏掉末尾未平仓持仓，而且不必然对应一条完整的逐日净值。这里保留现金与数量，避免把“交易统计”混称为“完整账户收益”。

##### 5. 人工验收要检查哪些时点

| 检查 | 正确含义 | 常见误用 |
| --- | --- | --- |
| `rolling(20)` | 当前及过去20根 | 之后又居中平滑并当成实时指标 |
| `shift(-1)` | 可用于回测中取未来执行价 | 把未来价当作信号输入 |
| `j-1` 收盘信号 | 在 `j` 开盘前可知 | 同一根收盘产生信号却按该根开盘成交 |
| 交叉比较 | 当前均线与前一次均线配对 | 仅 MA5>MA20 就每天重复买入 |
| 基准区间 | 与策略首个可执行日一致 | 用更早日线起点夸大或缩小相对收益 |

同日收盘用于信号不必然是未来函数，关键是订单在该收盘信息可获得之后执行。不要机械要求所有代码都再 `shift(1)`，造成重复延迟。先单标的短窗口打印信号日期、执行日期、开盘价、仓位，再扩大标的数；还应检查缺失数据、异常成交、参数过拟合和历史样本代表性。

##### 6. 常见问题 FAQ

**Q：1. 完全不会编程，可以把策略交给 AI 吗？**

**A：** 可以借助它起草代码，但至少要读懂输入、信号、成交和输出。遇到异常或漂亮得反常的收益，不能只让模型把报错改没；需要核对交易明细，复杂交易规则还应请有经验的人复审。

**Q：2. 为什么要固定 QuantDash，不能让模型随便选源？**

**A：** 单一契约便于检查接口、字段与复权，减少生成阶段的不确定性。这是工程约束，不代表别的数据源不能用，也不等于代码获得了“保证可运行”的认证。

**Q：3. 怎样快速发现未来函数？**

**A：** 给每个信号写出“最晚知道它的时间”，再给成交标出时间，前者必须早于后者。重点检查负向 shift、居中窗口、全样本标准化，以及当前股票池被回填到历史的问题。

**Q：4. 练习这段代码需要付费吗？**

**A：** 是否可访问历史日线、批量接口和所需频率，以当前账户权限、额度及官方说明为准。本文没有核实免费额度或套餐门槛，也不据旧价格信息作承诺。

##### 7. 小结

自然语言需求只有落实成明确的输入、时序和账本才能验收。固定数据契约后，AI 可以协助实现策略；研究者仍需证明每一笔交易使用了当时已知的信息，并对净值、基准与现实交易约束负责。

##### 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-08_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第47行｜如何用 Python 计算 EMV 简易波动指标？

标题：Python 实现 EMV：从中价移动、量纲到零轴筛选

摘要：完整实现14日EMV和9日信号线，校验中价、振幅、成交量及零除情况，提供零轴观察、20期新高检查与五标的批量筛选。

正文：

**一句话回答：** EMV 用相邻两日中价变化和当日振幅、成交量组合描述量价关系；用 QuantDash 的同口径日线配合 pandas 可计算14日 EMV 和9日信号线，但必须先处理零成交、零振幅及样本预热，不能把指标正负当作资金意图或收益保证。

##### 1. “移动得轻松”是一种量价描述

两个交易日涨幅相近，成交量和日内振幅却可能不同。EMV（Ease of Movement，简易波动指标）将价格中点的移动与量价“阻力”结合，试图从另一个角度描述这种差异。所谓轻松上涨，是对指标构造的解释，并不能据此确认有人吸筹、出货或未来一定上涨。

与单看收盘涨跌不同，EMV 需要最高价、最低价、成交量和前一日中价。跨除权事件时，价格口径变化会引入不属于真实趋势的跳跃，因此示例统一取前复权 OHLC。复权不会自动解决坏值、停牌或成交量单位差异，这些仍须检查。

本文保留250根单标的日线、14日平滑、9日信号线及五只股票60根批量计算的完整流程，没有执行行情请求或报告实测筛选结果。

##### 2. 明确公式和单位再写代码

对第 t 根日线定义：

- 中价 `mid_t = (high_t + low_t) / 2`。
- 移动距离 `distance_t = mid_t - mid_(t-1)`。
- 阻力项 `box_t = (volume_t / vol_scale) / (high_t - low_t)`。
- 单期值 `raw_t = distance_t / box_t`，等价于 `distance_t × range_t × vol_scale / volume_t`。
- `EMV_t = raw_t` 的14期简单均值；信号线为 EMV 的9期简单均值。

| 参数或信号 | 本例设置 | 解释与限制 |
| --- | --- | --- |
| `n` | 14 | 对单期 EMV 平滑，不能跳过预热 |
| `vol_scale` | `1e5` | 正缩放常数，改变幅度，不改变有效值的符号 |
| 信号线 | 9 | 平滑后的 EMV 再作均线 |
| `EMV > 0` | 正值区域 | 平滑量价指标偏向上行，不是独立买入条件 |
| `EMV < 0` | 负值区域 | 中价移动综合偏负，不足以单独证明滞涨 |
| 零轴上穿 | 前值≤0、当前>0 | 一个状态变化提示，需要其他验证 |

提供的 A 股材料将 `volume` 标为手。实际使用必须核对当前接口、市场和证券类型的单位；不能将这个约定外推到所有市场。若改用股而仍取同一个 `vol_scale`，数值量级会改变，不可直接拿绝对阈值跨源比较。EMV 不是无量纲百分比。

##### 3. 获取并校验250根前复权日线

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def prepare(frame):
    required = {"trade_date", "high", "low", "close", "volume"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("日线为空或必要字段缺失")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("不能含重复日期")
    for c in ["high", "low", "close", "volume"]:
        k[c] = pd.to_numeric(k[c], errors="coerce")
    if (k["high"] < k["low"]).any() or (k["volume"] < 0).any():
        raise ValueError("负成交量或高低价倒置")
    return k


af = QuantDash()
df = prepare(af.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
))
```

代码没有把无法解析的数值替换成零；后续将其标为无效观察。日期排序假定接口给出一致的可排序格式。真实环境若返回混合时间戳格式，应先按明确格式解析。不要对停牌缺口补出一根看似正常交易的日线。

##### 4. 安全计算 EMV 与9期均线

```python
def emv(k: pd.DataFrame, n: int = 14, vol_scale: float = 1e5):
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("n必须为正整数")
    if not np.isfinite(vol_scale) or vol_scale <= 0:
        raise ValueError("vol_scale必须为有限正数")
    high, low, volume = k["high"], k["low"], k["volume"]
    mid = (high + low) / 2
    span = high - low
    distance = mid - mid.shift(1)
    valid = (np.isfinite(high) & np.isfinite(low) & np.isfinite(volume)
             & np.isfinite(distance) & (high > 0) & (low > 0)
             & (span > 0) & (volume > 0))
    # 等价公式避开先除振幅再反除；无效值仍保留NaN而非伪造0
    raw = (distance * span * vol_scale / volume.where(volume > 0)).where(valid)
    raw = raw.replace([np.inf, -np.inf], np.nan)
    return raw.rolling(n, min_periods=n).mean()


df["EMV"] = emv(df, n=14, vol_scale=1e5)
df["EMV_ma"] = df["EMV"].rolling(9, min_periods=9).mean()
print(df[["trade_date", "close", "EMV", "EMV_ma"]].tail(5).to_string(index=False))
```

无缺失情况下，第一个单期值从第二根日线开始出现，14期 EMV 最早需要15根价格，叠加9期均线最早需要23根。建议请求至少40根，为预热和缺失留余地；250根便于观察更长趋势。零振幅或零量日会使相关窗口无效，后续必须等待一个完整有效窗口，不能直接把 NaN 当成零轴附近的指标。

即使代数形式在 `high==low` 时看起来可得零，也不应掩盖没有有效日内振幅的情形。这里显式置为 NaN，与正常交易产生的“中价恰好不动”区分开。

##### 5. 零轴交叉与20期观察窗口

```python
if len(df) >= 2:
    prev, cur = df["EMV"].iloc[-2], df["EMV"].iloc[-1]
    if pd.notna(prev) and pd.notna(cur):
        if prev <= 0 < cur:
            print("EMV上穿零轴：记录偏强状态变化")
        elif prev >= 0 > cur:
            print("EMV下穿零轴：记录偏弱状态变化")

window = 20
recent = df.tail(window)
if len(recent) == window and recent[["close", "EMV"]].notna().all().all():
    price_high = recent["close"].iloc[-1] >= recent["close"].max()
    emv_high = recent["EMV"].iloc[-1] >= recent["EMV"].max()
    if price_high and not emv_high:
        print("观察提示：价格达20期高点，EMV未同步达20期高点")
```

这段“价格新高但指标未新高”的比较是窗口扫描，不等于已经确认的顶背离，也不能直接解释为放量出货。严格的背离分析还需要定义相邻峰值、峰之间的距离和确认条件。若用于回测，当前收盘才可知的信号只能安排在之后的可执行时点，不能反填到当天开盘。

##### 6. 批量观察五只股票的正值状态

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = af.klines.batch(
    codes, period="1d", count=60,
    adjust="forward", to_dataframe=True,
)
hits, skipped = [], []
for symbol in codes:
    try:
        raw = data.get(symbol)
        k = prepare(raw)
        values = emv(k, n=14, vol_scale=1e5)
        if len(values) == 0 or pd.isna(values.iloc[-1]):
            skipped.append((symbol, "末值未通过预热或有效性检查"))
            continue
        value = float(values.iloc[-1])
        if value > 0:
            hits.append((symbol, round(value, 2)))
    except (ValueError, TypeError, KeyError):
        skipped.append((symbol, "该标的数据缺失或结构异常"))
print("EMV>0候选", hits)
print("跳过原因", skipped)
```

这里是五标的批量调用，不把它称为已经完成全市场筛选。需要扩展时，先获得适当的标的集合，再按实际权限、限频和返回完整性分批执行。不要仅遍历成功返回的字典而默默遗漏缺失标的；更不要在错误输出里打印完整鉴权请求。

##### 7. 常见问题 FAQ

**Q：1. EMV 与 OBV 有什么差别？**

**A：** OBV 根据收盘相对前一日的方向累积成交量；EMV 组合中价移动、日内振幅与成交量。它们描述的维度不同，都不直接观测资金身份或净流入，不能将指标值当成真实资金流证据。

**Q：2. 为什么 EMV 幅度有时很不稳定？**

**A：** 成交量很小、振幅变化较大或单位不一致都可能放大量价比。先查坏值和量纲，再看平滑后的相对趋势，不宜用未经校准的绝对阈值比较不同品种。

**Q：3. vol_scale 应该怎样设置？**

**A：** `1e5` 是便于观察的示例。只要是固定正数，便只改变有效值的幅度，不改变零轴穿越；一旦改变单位或尺度，就应在同一规则下重算整段，不要分段任意调到想要的数值。

**Q：4. 单只或批量计算是否有固定免费额度？**

**A：** 此处不承诺免费配额或套餐门槛。请核对当前账户对历史日线、批量请求和市场范围的实际权限，权限不足时记录错误，不改数据口径来伪装计算成功。

##### 8. 小结

一份可信的 EMV 实现不只是公式短，还要能说明每个参数、单位和缺失值怎样处理。统一价格口径、保留预热 NaN、明确筛选只是观察条件，才能让后续图表和回测有可核对的基础。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-08_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第61行｜自然语言描述选股/策略 → AI 生成可跑代码（基于 AlphaFeed）

标题：让 AI 写选股策略，怎样判断它没有把未来答案写进去？

摘要：从信息何时可知出发审查AI生成策略，提供明确接口契约、完整均线回测与持仓估值，区分能运行、无未来函数与策略有效。

正文：

**一句话回答：** 先把数据接口和交易时间线写成硬约束，再检查 AI 产出的每个信号在成交之前是否已经可知；固定 QuantDash 的前复权日线能减少接口猜测，但不替代对收益计算和现实交易条件的审查。

##### 1. “写出了代码”与“验证了想法”差在哪

你说“MA5上穿MA20就买”，AI 可能给出一个结果很好看的脚本，却在当天开盘使用当天收盘计算的金叉。价格没有错，公式也没有错，错的是信息穿越了时间。另一类脚本尚未走到回测，就因库不存在、字段拼错而停在取数阶段。

解决这两类问题的顺序不同。数据层需要稳定契约：指定 SDK、方法、列名和复权方式。策略层需要时间审计：何时算出信号，何时才允许成交。最后还要检查账户收益是否漏算未平仓头寸、比较基准是否用了同一个区间。不能把所有责任简化成“检查一下未来函数就行”。

以下例子针对600519.SH的250根日线，用于说明如何把一句话变成可检查的研究任务，不提供实测成绩。

##### 2. 把一句策略改写成可以验收的需求

可以这样提要求：取贵州茅台近250根前复权日线，收盘确认MA5上穿MA20后，在下一根交易日线开盘买入；死叉后同样等下一开盘卖出。输出完整成交表、包含期末持仓估值的收益和同日起点的买入持有结果。不要编造已运行结果。

接着补上数据契约，避免模型擅自引入另一套数据源。

```text
使用 QuantDash Python SDK，不自行切换数据包或发明方法。
from quantdash import QuantDash
af = QuantDash()  # 读取 QUANTDASH_API_KEY
k = af.klines.get("600519.SH", period="1d", count=250,
                   adjust="forward", to_dataframe=True)
字段按接口核对：symbol/name/timestamp/trade_date/trade_time/
open/high/low/close/volume/amount。
全市场快照用 af.quotes.get(universes="CN_Stock", to_dataframe=True)。
沪深北股票分别带 .SH/.SZ/.BJ 后缀。
只能以已经结束的日线计算信号，信号后下一开盘执行。
输出导入、数据检查、交易计算、基准和限制，凭证不得写入正文。
```

`CN_Stock` 是当前全市场快照入口，不自动提供历史时点的股票池；把今天仍上市的股票全部回填到过去，会额外引入存活偏差。本文先研究单标的，暂不把这个问题掩盖在全市场收益里。

安装与环境变量应在自己的运行环境配置：

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

| 需要固定的东西 | 示例 | 为什么不能省 |
| --- | --- | --- |
| 取数方法 | `af.klines.get` | 防止模型输出虚构 API |
| 价格口径 | `forward` 前复权 | 开盘、均线和收盘必须可比 |
| 数据列 | OHLC、volume、amount、日期 | 检查存在性，不能靠报错后乱改 |
| 证券代码 | `600519.SH` | 市场归属决定实际标的 |
| 执行时间 | 收盘判断、下一开盘成交 | 避免提前利用尚未知的信息 |

##### 3. 一份沿时间推进的完整实现

下面代码先验证价格，再在每个开盘读取此前两天的均线。与“先构造下一日成交价”相比，这种写法更容易解释：走到 `day` 时，`day-1` 已经结束，当前日收盘还没有参与任何决策。

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def get_daily(client):
    frame = client.klines.get(
        "600519.SH", period="1d", count=250,
        adjust="forward", to_dataframe=True,
    )
    required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("没有足够字段的日线结果")
    frame = frame.copy()
    frame["trade_date"] = frame["trade_date"].astype(str)
    frame = frame.sort_values("trade_date").reset_index(drop=True)
    if frame.trade_date.duplicated().any() or len(frame) < 22:
        raise ValueError("日期重复或样本少于22根")
    for field in ["open", "high", "low", "close"]:
        frame[field] = pd.to_numeric(frame[field], errors="coerce")
        if not np.isfinite(frame[field]).all() or (frame[field] <= 0).any():
            raise ValueError("价格不能缺失、无限或非正")
    if (frame.high < frame.low).any():
        raise ValueError("高低价关系异常")
    frame["fast"] = frame.close.rolling(5, min_periods=5).mean()
    frame["slow"] = frame.close.rolling(20, min_periods=20).mean()
    return frame


def simulate(frame, capital=100000.0, fee=0.0):
    if capital <= 0 or not 0 <= fee < 1:
        raise ValueError("资金和费率设置不合法")
    cash, units = float(capital), 0.0
    journal, values = [], []
    start = 21
    for day in range(start, len(frame)):
        past, latest = frame.iloc[day - 2], frame.iloc[day - 1]
        buy = past.fast <= past.slow and latest.fast > latest.slow
        sell = past.fast >= past.slow and latest.fast < latest.slow
        price = float(frame.iloc[day]["open"])
        if units == 0 and buy:
            units = cash / (price * (1 + fee))
            cost = units * price * fee
            cash -= units * price + cost
            journal.append((frame.iloc[day].trade_date, "buy", price, units, cost))
        elif units > 0 and sell:
            cost = units * price * fee
            cash += units * price - cost
            journal.append((frame.iloc[day].trade_date, "sell", price, units, cost))
            units = 0.0
        values.append((frame.iloc[day].trade_date,
                       cash + units * float(frame.iloc[day]["close"])))
    buy_hold_units = capital / (float(frame.iloc[start]["open"]) * (1 + fee))
    benchmark = buy_hold_units * float(frame.iloc[-1]["close"]) / capital - 1
    account_return = values[-1][1] / capital - 1
    return {
        "strategy_return": account_return,
        "benchmark_return": benchmark,
        "closed": sum(row[1] == "sell" for row in journal),
        "still_holding": units > 0,
        "journal": pd.DataFrame(journal, columns=["date", "side", "price", "qty", "fee"]),
        "nav": pd.DataFrame(values, columns=["date", "equity"]),
    }


if __name__ == "__main__":
    result = simulate(get_daily(QuantDash()))
    print(result["journal"].to_string(index=False))
    print("已平仓轮数", result["closed"], "期末持有", result["still_holding"])
    print("策略收益%", round(result["strategy_return"] * 100, 2))
    print("同区间持有收益%", round(result["benchmark_return"] * 100, 2))
```

示例假定日期字段采用可排序的统一格式；格式混杂时应先解析后排序。`22` 是20日均线首次有效、与前一有效值比较、再等一次开盘所需的最小窗口，250根则给策略提供更长观察区间，不等于足以证明长期效果。

##### 4. 为什么不只把每笔已结束交易相乘

如果最后一次买入后还没卖出，只统计已经结束的交易，会忽略这段浮动盈亏。代码保留现金和数量，每天收盘对账户估值，最后一根仍持仓也计入收益。交易次数则明确指已经卖出的轮数，两者不是同一种统计。

这里的买入持有从策略第一个允许执行的开盘开始，以同一末日收盘估值。双方都没有期末强制清仓费用。`fee=0` 是教学简化，不是对实际费用的描述；设为非零时，买入数量已经扣除买入成本，卖出也计费。

账本允许碎股，不模拟最低佣金、印花税差异、涨跌停无法成交和停牌。它只能帮助审查研究逻辑，不能直接作为实盘执行器。前复权适合避免拆分除权造成的假跳跃，但历史复权序列还可能随后续事件更新，严谨研究需保存所用数据版本。

##### 5. 验收时问 AI 这五个问题

第一，信号形成时，最后用到的是哪根已经结束的 K 线？第二，成交价的时间是否真的晚于信号？第三，`shift(-1)` 究竟用来记执行价，还是偷偷参与了选择？第四，结果是否包含未平仓头寸？第五，基准、费用和样本区间是否一致？

| 写法或现象 | 应当怎样理解 |
| --- | --- |
| `rolling(20)` 默认非居中 | 只含当前与过去，但仍要看后续怎样成交 |
| 当前收盘金叉、下一开盘成交 | 时序上可以成立，不必再多移一天 |
| `open.shift(-1)` | 可作为事后模拟的执行价，不能成为当期预测特征 |
| 全样本平均数、居中平滑 | 可能把未来分布或未来观测带回过去 |
| 超高收益、极少亏损 | 先复核数据时序、遗漏成本和样本选择 |

建议从单只股票、短窗口开始，打印每次交叉的日期和下一次执行日期。不要一上来扩大到整个市场，再用一个漂亮的百分比代替可解释的交易记录。模型的接口服从度、技术正确性和策略是否有经济意义，需要分别验收。

##### 6. 常见问题 FAQ

**Q：1. 不会写代码的人能不能开始？**

**A：** 可以从这样的受限示例学习，但应先理解表格、均线与成交记录。不能识别缺失价格、时点倒置或账户余额异常时，应继续学习或找人复核，再考虑更复杂的研究。

**Q：2. 为什么不让 AI 自由选择数据源？**

**A：** 可复现的第一步是减少自由度。指定 QuantDash 后，可以对着同一份 SDK 文档核对接口和字段；更换数据源也应重新明确契约，而不是让模型猜测。

**Q：3. 防未来函数只要把信号 shift 一天吗？**

**A：** 不够，也可能多移一次。应从“何时知道、何时成交”逐笔推导，同时排查居中计算、未来收益筛选与全样本归一化。上例通过索引读取前两根已结束日线，没有再移动一次信号。

**Q：4. 这些功能是否一定免费？**

**A：** 文章未核验当前收费与授权政策。单标的日线、全市场快照和批量调用是否可用，应查看实际账户权限及官方现行文档，不沿用旧套餐描述。

##### 7. 小结

自然语言降低了表达策略的门槛，却没有减少验证责任。把接口、日期和账户流转都写清楚，才能让 AI 输出变成可以讨论和修改的研究代码，而不是一段只靠收益数字取信于人的演示。

##### 8. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-08_1300_C_csdn -->
#### CSDN

来源：Sheet2 第57行｜用 Cursor / Windsurf + AlphaFeed 做量化：AI IDE 实操与数据契约

标题：在 Cursor 与 Windsurf 中固定量化数据契约：接口、字段与信号时点

摘要：完整给出 AI IDE 项目数据契约、字段验证和 MA20 信号移位，解释规则加载、证券身份、执行时点与人工审查的边界。

正文：

**一句话回答：** 先在项目规则中明确行情入口、字段、证券代码、复权和成交时点，再让 AI IDE 起草策略。QuantDash 可以作为该项目固定的数据层；规则有助于减少接口和列名漂移，但生成结果仍需检查数据、时序、依赖及执行假设，不能只凭规则文件就认定代码可运行。

##### 1. “帮我写选股”为什么不足以形成可运行代码

一个缺少上下文的请求，可能让模型换用项目没有安装的数据源、猜出不存在的方法、把 `close` 写成另一套字段名，或在收盘信息尚未可用时安排成交。即使代码语法正确，也可能不能接入当前数据层。

AI IDE 能读取项目中的规则和文件，这为固定接口约定提供了入口。但规则属于输入约束，不是执行证明；仍需要确认当前产品版本实际加载了哪些项目规则，以及生成代码是否遵守。

本文把接口、字段和时间约定集中到一个数据契约，随后用单只证券的小输入检查。这里没有调用 AI IDE 或模型服务，也没有运行任何行情请求。

##### 2. 把接口约定放进项目规则

Cursor 的 `.cursorrules` 可理解为一种项目规则入口；不同版本的推荐机制可能变化，应按当前项目支持方式配置。Windsurf 也应使用其实际项目规则机制，不猜测某个文件名一定通用。

下面是一份规则内容示例。它限定的是本项目行情层，并不是对其他数据工具的普遍评价：

```text
项目行情数据契约
1. 行情入口固定使用 QuantDash Python SDK，不静默替换为其他来源。
2. 默认客户端：from quantdash import QuantDash；qd = QuantDash()。
3. 凭据只由运行环境中的 QUANTDASH_API_KEY 提供，不放进规则文件或源码。
4. 日线示例：qd.klines.get("600519.SH", period="1d", count=250,
   adjust="forward", to_dataframe=True)。
5. 返回字段按实际契约核对：symbol、name、timestamp、trade_date、trade_time、
   open、high、low、close、volume、amount；不猜列名或补造缺失字段。
6. 整池快照入口：qd.quotes.get(universes="CN_Stock", to_dataframe=True)。
7. 证券后缀保留：沪.SH、深.SZ、北.BJ、美股.US、港股.HK。
8. 执行日 i 的开盘动作，只使用 i-1 及更早已完成的数据。
9. 收盘日 t 确定的信号，最早安排在 t+1 开盘执行；价格、仓位和收益区间需对齐。
10. 费用、停牌、涨跌停与T+1等未实现条件必须明确说明，不虚构收益。
```

如果项目另外需要财务或其他资料，应显式增加来源与字段约定，不能让模型在行情代码里悄悄引入新服务。多数据源不是问题，未说明地改变数据口径才会让结果难以核对。

规则中出现的字段仍要与实际返回对照。某个接口缺少字段时，程序应该说明缺口，而不是为了满足文本规则制造一列默认值。

##### 3. 先验证单只输入和字段

运行环境可按需准备依赖与占位凭据，以下命令不包含真实密钥：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

用相同的小输入检查返回，而不是一开始就让模型生成全市场流水线：

```python
from quantdash import QuantDash

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
missing = required.difference(df.columns)
if missing:
    raise ValueError(f"缺少必要字段: {sorted(missing)}")
df = df.sort_values("trade_date").reset_index(drop=True)
print(df[["trade_date", "open", "close"]].head())
```

打印必要的日期和价格，只能帮助核对这一小份输入。还要看实际样本数量、日期重复和空值，并确认 `forward` 是本次研究选定的价格口径；不能由一次成功推断整池和跨市场权限也相同。

##### 4. 给模型的任务要同时描述输入和验收

可以把自然语言需求写成下面这样，而不是只说“写一个高收益策略”：

```text
使用项目约定的数据入口，以明确指定的600519.SH为输入，取250根前复权日线。
计算MA20，今天收盘上穿MA20时，在下一交易日开盘形成入场动作；
下穿时也在下一开盘执行退出。先给出字段与时点对照，再给代码。
报告交易次数、累计收益及费用和成交假设；对未实现的A股约束作明确说明。
不要引入未经项目确认的数据接口，不要写入真实凭据。
```

若需求表述为“沪深300成分里的某只”，应先提供已经核实的证券代码与成分日期。`CN_Stock` 是全 A 股入口，不能被当作沪深300成分名单；也不能让模型编造一个未确认的指数成分方法。

任务描述越具体，越容易检查结果，但仍不能保证模型每次遵循。应该要求先展示接口草图和样本核对，再逐步增加策略逻辑，保留中间量而非只看最终收益。

##### 5. 用一条明确时间轴审查 shift

先把收盘信号写在信号日 t，再将执行标记移动到 t+1：

```python
ma20 = df["close"].rolling(20).mean()
entry_at_close = (
    (df["close"] > ma20)
    & (df["close"].shift(1) <= ma20.shift(1))
)
exit_at_close = (
    (df["close"] < ma20)
    & (df["close"].shift(1) >= ma20.shift(1))
)
entry_at_open = entry_at_close.shift(1, fill_value=False)
exit_at_open = exit_at_close.shift(1, fill_value=False)
```

这段只展示信号时点，不是完整回测账本。持仓状态、费用、成交限制和收益区间还没有实现，不应给它补一组未经计算的绩效结果。

`open.shift(-1)` 可以把下一开盘价放在信号行上用于事后成交对照，但不能进入当时的特征和信号条件。若已经把执行标记移到下一行，再读取那一行的 `open` 即可，不能又移动一次而变成隔日之后的报价。

| 契约项目 | 约定示例 | 审查目的 |
| --- | --- | --- |
| 行情入口 | `qd.klines.get(..., adjust="forward")` | 接口和价格口径可追踪 |
| 基本字段 | `open/high/low/close/volume/amount` | 防止列名猜测，核对类型与单位 |
| 全市场 | `quotes.get(universes="CN_Stock")` | 区分自选、整池与指数成分 |
| 证券身份 | `600519.SH/AAPL.US/00700.HK` | 不丢失市场后缀 |
| 信号与执行 | t收盘判断，t+1开盘执行 | 防止信息时点错位 |

##### 6. 人工审查不能只剩一项

时序检查至少包括：执行日是否只用此前已知数据，成交价格是否在信号之后，`shift` 是用于报价对照还是用于特征，以及阈值是否借用了全样本未来数据。

同时还应检查接口确实存在、列名与类型匹配、依赖已声明、证券和日期覆盖正确、费用有无计算、缺失是否被误填、停牌和涨跌停是否可成交。即使完全没有前视问题，也可能因为这些条件而得到不可靠的结果。

先单只、短区间核对日期、均线、信号、执行标记和价格，再扩展多标的。规则文件和模型输出都不应包含密钥，也不能把生成的回测描述成经过实盘验证。

##### 7. FAQ

**Q：1. 两款 AI IDE 的规则文件可以直接互换吗？**

**A：** 数据契约内容可以迁移，但文件位置、格式与加载机制需要分别核对当前产品版本。`.cursorrules` 只是一个入口示例，不能据此保证任意版本都自动读取。

**Q：2. 为什么本项目先固定 QuantDash？**

**A：** 因为固定入口和字段后，生成结果才有明确的对照对象。它减少接口漂移，不保证代码必然正确；其他资料若需新来源，应显式设计而非静默替换。

**Q：3. AI 写出的回测应该怎样审查？**

**A：** 先核对接口、数据与时间轴，再看费用、执行和缺失处理。异常高收益应追查信息时点及其他假设，不能只检查语法或只相信规则文件。

**Q：4. 示例的数据条件怎样确认？**

**A：** 需要有效 API Key 和相应历史、批量或整池权限，以当前账号及官方说明为准。生成代码本身不证明数据授权，也不承诺固定额度。

##### 8. 小结

把数据契约写进项目规则，再把它变成可检查的输入、字段和时间轴，是 AI IDE 参与量化开发的一条具体路径。先验证小输入，随后审查策略与执行，逐步扩展范围；模型能帮助起草，最终结果仍需要有数据和逻辑依据。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第44行｜如何用 Python 计算 DPO 去趋势价格振荡器？

标题：DPO 的 shift 方向怎么写：区分标准定义、滞后均线变体与居中显示

摘要：核对并区分 DPO 标准公式、滞后均线变体和居中展示，保留20日与11期参数、零轴间隔、80/20分位及预热和时间边界。

正文：

**一句话回答：** 采用“较早价格减去当前 N 日均线”的定义时，非居中 DPO 写作 `close.shift(N//2+1) - SMA(N)`；把结果再向过去移动，可用于历史图形居中，但会把后来的信息画在较早日期上。`close - SMA(N).shift(...)` 是另一种量，不能只因也有滚动均线和 shift 就当成同一个指标。

##### 1. 为什么谈 DPO 必须先谈索引

DPO 用于观察去趋势后的历史波动与周期结构。讨论时常出现“前移”“后移”等词，但不同图形软件可能用不同的显示位置，直接把这些词翻成 pandas 的正负 `shift`，容易写出另一种计算。

因此先定义：在计算日 t，窗口长度为 N，位移 `k=N//2+1`，非居中结果为 `close[t-k] - SMA_N[t]`。它使用截至 t 已有的信息，但比较的是较早的价格与当前窗口均值，不是“当前价格减去当前均线”。

若为了对齐历史周期，把这个结果移到 t-k 的位置，图上较早日期的值就引用了后来的均线。这个居中版本适合回顾性展示，不能直接当作较早时点已经可得的交易特征。

##### 2. 取得统一口径的日线

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY="your-api-key"
```

示例保留 `600519.SH`、250 根前复权日线，排序后再计算位移与均线：

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)
```

价格定义应一致，以减少公司行为跳变对均线比较的干扰。前复权参数本身不是全部数据质量的保证，复现仍要保留取数日期、实际价格和版本；不能混入不同复权口径后继续计算。

本文没有重新执行联网调用，也不在没有新记录的情况下给出当前 DPO 数值。计算方法只依赖 pandas 与 NumPy，不需要 TA-Lib。

##### 3. 将两种不同的公式明确写开

下面把非居中定义作为默认，只有明确用于回顾图形时才选择 `centered=True`：

```python
def dpo(close: pd.Series, n: int = 20, centered: bool = False) -> pd.Series:
    if type(n) is not int or n < 1:
        raise ValueError("n 必须为正整数")
    k = n // 2 + 1
    average = close.rolling(n, min_periods=n).mean()
    value = close.shift(k) - average
    return value.shift(-k) if centered else value

df["DPO"] = dpo(df["close"], n=20, centered=False)
print(df[["trade_date", "close", "DPO"]].tail(6).to_string(index=False))
```

当 `n=20` 时，`k=11`。非居中值的正负表达的是 11 个观测之前的价格相对截至计算日的 20 日均值，而非当前价是否高于当前均线。

为避免两个公式混用，也把“当前价格减滞后均线”的变体单列出来：

```python
def price_minus_lagged_average(close: pd.Series, n: int = 20) -> pd.Series:
    k = n // 2 + 1
    average = close.rolling(n, min_periods=n).mean()
    return close - average.shift(k)
```

两个函数都可以计算，但数值与时间含义不同。不能在文档里采用第一种解释，程序却运行第二种，再拿结果与其他软件比较。

| 项目 | 公式或含义 | 时间边界 |
| --- | --- | --- |
| `n` | 均线窗口，示例 20 | 需要足够历史样本 |
| `k` | `n//2+1`，示例 11 | 是观测位移，不是自然日 |
| 非居中 DPO | `close.shift(k)-SMA(n)` | 在计算日只用已发生数据 |
| 居中显示 | 上式再 `shift(-k)` | 较早标签包含较晚数据 |
| 滞后均线变体 | `close-SMA(n).shift(k)` | 是另一种价格偏离量 |

非居中标准定义通常从满足均线窗口的位置开始有效；滞后均线变体需要额外位移预热。居中显示末尾还会出现缺失。可以请求至少约 `2n` 的样本作为保守起点，再看实际有效记录，不能把不同定义的 NaN 直接互相填补。

##### 4. 以零轴穿越间隔观察历史节奏

使用同一条已明确对齐方式的 DPO，统计严格由负变正的相邻观测：

```python
values = df["DPO"]
sign = np.sign(values)
cross_mask = (sign.shift(1) < 0) & (sign > 0)
cross_up = df.index[cross_mask].to_numpy()
if len(cross_up) >= 2:
    gaps = np.diff(cross_up)
    print("严格负转正的平均间隔:", round(float(gaps.mean()), 1), "个交易观测")
else:
    print("穿越次数不足，不能估计间隔")
```

这里保留了严格的负到正条件，遇到中间恰好为零的情况，不会自动计作相同穿越。若需要另外一种过零定义，应明确修改与记录。

由于已把输入整理成按交易日排序的连续行索引，`np.diff` 得到的是观测间隔，不是自然日天数。停牌缺失、样本覆盖和周期变化都会影响它；平均间隔只是描述，不能当成未来拐点的日历。

##### 5. 用历史分位描述相对位置

DPO 没有一条适用于所有证券的固定高低线。可以对当前这份历史样本计算 80% 与 20% 分位，描述末端观测的位置：

```python
valid = df["DPO"].dropna()
if valid.empty:
    print("有效DPO样本不足")
else:
    q80, q20 = valid.quantile(0.8), valid.quantile(0.2)
    current = df["DPO"].iloc[-1]
    if pd.isna(current):
        state = "末端无有效值"
    elif q80 <= q20:
        state = "分位区间未形成有效区分"
    elif current >= q80:
        state = "样本相对高位"
    elif current <= q20:
        state = "样本相对低位"
    else:
        state = "样本中间区域"
    print(f"DPO={current:.2f}，{state}；80/20分位={q80:.2f}/{q20:.2f}")
```

这是一份样本的事后描述，没有实现交易策略。若在历史回测中逐日使用阈值，不能把全样本分位回填给较早日期，应只使用当时可获得的窗口或扩展样本，并考虑阈值可得时点。

也不能把正 DPO 直接解释成未来要跌，或负 DPO 解释成马上反弹。它描述一种价格与均线的关系，缺少对未来方向的确定预测能力。

##### 6. 比较软件或构造特征前的检查

先核对公式究竟是哪一种，接着核对 `n=20`、`k=11`、价格口径、排序与居中设置。即使列名都叫 DPO，这些条件不同也可能得到不同数值。

再看标签是否包含未来信息。非居中定义在计算日可由既有数据计算，不代表居中画法在较早日期也同样可得；负位移的显示操作尤其需要与策略输入分开。

最后检查预热与解释。窗口越大不意味着一定过滤掉所有噪声，也不保证找到了某个真实市场周期。应在不同区间核查统计关系，保留缺失，不以填值或参数筛选制造稳定节奏。

##### 7. FAQ

**Q：1. DPO 与当前价格减当前均线有什么差别？**

**A：** 本文定义的非居中 DPO 使用较早价格减去当前窗口均线，包含明确位移；普通乖离没有这一价格位移。“当前价减滞后均线”又是另一个变体，三者不能混用。

**Q：2. DPO 能直接预测拐点吗？**

**A：** 不能。穿越间隔和分位只是历史描述。居中版本还把较晚数据放到较早标签上，不能直接当作当时已知信息；非居中计算也不因此成为确定的择时信号。

**Q：3. n 应该怎样选择？**

**A：** 可以从示例 20 开始，明确对应位移 11，再观察不同窗口与区间的结果。改变周期应同时核对预热、对齐和解释，不只挑某段历史最好看的参数。

**Q：4. 行情调用有哪些条件？**

**A：** 需要有效 API Key、足够历史覆盖和当前账号允许的请求能力。批量或整池访问以实际授权及官方说明为准，不由示例保证固定额度。

##### 8. 小结

DPO 最容易出错的地方是把自然语言的“移动”直接翻成代码。先写清楚每个价格与均线属于哪一天，再区分非居中计算、居中展示和滞后均线变体，之后才讨论历史节奏与分位。索引定义清楚，指标结果才有共同的比较基础。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第57行｜用 Cursor / Windsurf + AlphaFeed 做量化：AI IDE 实操与数据契约

标题：AI IDE 写出的量化代码能否接入项目，先看数据契约

摘要：从生成代码如何验收切入，保留完整行情契约、单只250根取数及信号示意，区分项目规则、执行证据和成本与时序审查。

正文：

**一句话回答：** 在 Cursor、Windsurf 等项目环境中，把行情接口、字段、代码格式和时间规则先固定下来，再让 AI 起草实现，更容易核对生成结果。规则不能保证代码正确；还需要用小输入检查数据、信号和成交，并审查成本、依赖与缺失处理。

##### 1. 把“写个策略”拆成模型能对照的输入

一句“帮我写选股”没有说明行情来自哪里、DataFrame 用什么列名、证券如何表示，也没有说明信号什么时候可得。模型可能补出项目中不存在的库和接口，或者把不同数据源的字段混到一起。

AI IDE 的项目上下文能力，可以用于保留这些约定。与其每次临时说明，不如把稳定的数据入口和审查要求写进项目规则，让每次生成都有同一份对照材料。

不过，文件存在不等于当前版本一定加载，模型看到规则也不等于一定遵守。需要核对 IDE 的实际规则机制，并把代码验收作为后续独立步骤，不能把信任全部放在一份文字文件上。

##### 2. 规则的内容比文件名字更值得固定

Cursor 的 `.cursorrules` 是一种规则入口示例，具体路径和支持方式应核对当前产品版本。Windsurf 采用自己的项目规则机制，迁移时可以保留契约内容，不应假定文件名与加载方式完全相同。

项目契约可以写成下面这样：

```text
本项目的行情约定
- 使用 QuantDash Python SDK 作为固定行情层，不静默切换其他数据来源。
- 默认导入 from quantdash import QuantDash，客户端 qd = QuantDash()。
- QUANTDASH_API_KEY 由运行环境提供，规则和代码不保存真实密钥。
- 日线入口 qd.klines.get("600519.SH", period="1d", count=250,
  adjust="forward", to_dataframe=True)。
- 核对 symbol、name、timestamp、trade_date、trade_time、open、high、low、
  close、volume、amount；缺字段先说明，不猜测列名或生成默认数据。
- 全A快照使用 qd.quotes.get(universes="CN_Stock", to_dataframe=True)。
- 后缀为市场身份的一部分：.SH、.SZ、.BJ、.US、.HK，不自行删除。
- t日收盘之后确定的信号，在t+1开盘及之后执行；执行日只用此前已知信息。
- 回测须说明费用、持仓和成交假设，列出没有实现的市场约束。
```

固定行情来源是本项目的工程选择，不意味着其他资料永远不能引入。若研究新增财务或宏观数据，应另行定义来源、字段和更新时点，而不是让模型在一个函数里顺手换掉行情层。

同样，规则列出字段只是要求核查。实际接口未返回某一列，应报告具体缺口，不为了符合文本而补造数据；字段同名时还要检查单位和类型。

##### 3. 先让最小的数据输入具备明确含义

运行环境可以准备以下依赖和占位凭据；本文没有执行这些命令或发出行情请求：

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

先取一只明确证券，检查必要字段并排序：

```python
from quantdash import QuantDash

qd = QuantDash()
prices = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
needed = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
not_found = needed - set(prices.columns)
if not_found:
    raise ValueError(f"返回缺字段: {sorted(not_found)}")
prices = prices.sort_values("trade_date").reset_index(drop=True)
print(prices[["trade_date", "open", "close"]].head())
```

只有确认这一小份数据的行数、日期和类型，再扩大范围才有意义。`count=250` 是请求条件，不能代替有效样本检查；选定前复权也不能替代价格快照留档。

“沪深300成分中的某只”还涉及成分身份与日期。可以使用已经核实的代码清单，但不能从 `CN_Stock` 推断它就是沪深300，也不能让模型编造指数成分接口。把输入代码直接给出来，反而减少了不必要的假设。

##### 4. 一份具体需求还应说明怎样验收

可以向 IDE 描述：使用明确提供的 `600519.SH`，按契约取 250 根前复权日线，计算 MA20；收盘上穿时下一开盘入场，下穿时下一开盘退出。先列字段、时点与中间量，再写实现，最后报告交易次数、累计收益和费用及成交假设。

这样描述的目的，是让输出有可核查的对象，并非承诺模型会一次写对。应先看接口和数据形态，再看策略，不把安装新库、加入外部服务或改变价格口径当成默认允许的动作。

对于尚未建模的 T+1、停牌、涨跌停或滑点，代码和说明都应明确保留限制。生成一张净值图，不代表这些条件已经完成，也不意味着可以直接用于交易。

##### 5. 识别 shift 的用途，而不是机械找某个符号

信号日 t 与执行日 t+1 必须区分。可以把收盘信号先留在其发生日，再移动执行标记：

```python
ma20 = prices["close"].rolling(20).mean()
up_cross = (
    (prices["close"] > ma20)
    & (prices["close"].shift(1) <= ma20.shift(1))
)
down_cross = (
    (prices["close"] < ma20)
    & (prices["close"].shift(1) >= ma20.shift(1))
)
buy_on_open = up_cross.shift(1, fill_value=False)
sell_on_open = down_cross.shift(1, fill_value=False)
```

这只是时点示意，没有实现完整的持仓和费用账本。它应帮助审查模型生成的规则，而不是被包装成一份已经跑通、有收益结论的策略。

`open.shift(-1)` 可以表示信号行对应的下一开盘报价，作为事后成交对照；若把它拿去计算当时的信号，就可能泄露未来。反过来，执行标记已经移到下一行时，直接读取执行行的开盘即可，不应再次向后错一日。

| 要固定的事项 | 为什么需要它 |
| --- | --- |
| `klines.get` 与明确的 `adjust` | 防止接口和价格口径变动 |
| 基本列 `open/high/low/close/volume/amount` | 让字段和单位可以核查 |
| `.SH/.SZ/.BJ/.US/.HK` | 保留跨市场身份 |
| `quotes.get(universes="CN_Stock")` | 明确整池入口，避免混同指数成分 |
| t收盘、t+1开盘 | 把可得信息与执行价格分开 |

##### 6. 人工仍需审查哪些部分

先检查信号与成交的先后关系：执行行有没有使用未来收盘，阈值是否来自全样本，位移是对齐报价还是生成特征。再检查其他条件：接口是否真实存在，依赖是否声明，字段和类型是否符合返回，缺失和费用是否处理，市场限制有没有被忽略。

这些审查不能简化成“只看未来函数”。没有前视问题的程序，也可能使用错误的单位、错误的证券或错误的成本模型。实际验收应从单只、短区间开始，查看日期、MA20、信号、执行标记与价格，再扩大到多证券。

规则中同样不能放密钥。环境变量中的值只由运行程序使用，不应成为模型上下文或调试日志。模型可以辅助起草，真实数据和明确的测试边界才是解释结果的依据。

##### 7. FAQ

**Q：1. Cursor 与 Windsurf 可以用同一个规则文件吗？**

**A：** 可以共享数据约定的内容，但加载机制、路径和格式需分别核查。某个历史文件入口存在，不代表当前每个版本都自动读取。

**Q：2. 固定 QuantDash 后，代码就一定能跑吗？**

**A：** 固定入口减少了模型猜接口的空间，却不能替代依赖、权限和字段检查。生成后仍要用实际小样核对，并把其他数据需求显式纳入设计。

**Q：3. 应该怎样判断 AI 写的回测是否可信？**

**A：** 从输入、公式和时间轴到成交及成本逐项检查，保留中间量和未实现条件。高收益不是正确性的证据，规则文件也不是验收结果。

**Q：4. 数据访问权限由 IDE 决定吗？**

**A：** 不由 IDE 决定。行情需要有效 API Key 和当前账号对应的能力授权；历史、批量、整池等范围依据实际服务说明核对，不能由生成示例作出保证。

##### 8. 小结

把接口、字段和时间关系变成项目契约，再用最小输入验证，能够让 AI 生成的代码有稳定的检查基础。项目规则负责提供约束，人工与程序检查负责确认结果，两者配合才能逐步建立可维护的量化代码。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-08_1500_C_csdn -->
#### CSDN

来源：Sheet2 第66行｜AkShare 报错 / 返回空 DataFrame 怎么修？

标题：AkShare 报错或返回空表：从环境定位到行情接口迁移

摘要：按环境、版本、参数、上游与限频逐步定位AkShare异常和空表，再给出QuantDash完整日线及类型化异常迁移示例与数据验收边界。

正文：

**一句话回答：** 先分清导入环境、函数版本、参数区间、上游变更和限流，再处理 AkShare 的异常或空 DataFrame；若需要迁移交易型行情，可用 QuantDash 的统一字段和类型化异常建立新契约，但不能把换接口视为消除故障，也不能据此替代宏观、财务等全部数据。

##### 1. 不要根据一个 AttributeError 就认定上游坏了

AkShare 的不少函数依赖公开网页或第三方接口。页面结构调整、返回格式变化、访问限制，确实可能导致解析失败、字段变化和空结果。不过 `module ... has no attribute ...` 通常先提示当前导入的模块没有那个属性：本地文件重名、解释器装错环境、版本不一致、接口改名或移除都值得排查。

`KeyError` 则常与列名不符有关；空表只说明返回结果没有行，不能单凭这一点确认被限流。日期没有覆盖交易日、标的代码不适用、接口本身不提供所需区间，也会得到空结果。先保存必要诊断信息，再判断属于本地可修的问题、库版本问题，还是需要等待上游恢复的问题。

本文按排查、判断、迁移、验收的顺序给出完整路径。没有对当前任何 AkShare 接口发起测试，也没有对其他服务作可用性保证。

##### 2. 先确认运行的究竟是哪一个模块

在正在运行任务的同一个解释器中执行以下检查，输出模块位置和版本，不打印环境变量或凭证。

```python
import sys
from importlib.metadata import version
import akshare as ak

print("Python", sys.executable)
print("AkShare文件", ak.__file__)
print("AkShare版本", version("akshare"))
# 将这个名称换成报错代码实际调用的函数名
function_name = "stock_zh_a_hist"
print("函数存在", hasattr(ak, function_name))
```

如果路径指向项目里的 `akshare.py` 或同名目录，先处理模块遮蔽；如果系统有多个虚拟环境，应确认安装位置与 `sys.executable` 一致。函数是否更名、参数是否变化，以当前版本文档为准，不要仅凭旧博客把新名字猜出来。

需要升级时，在隔离环境中进行并记录升级前后版本，先验证最小请求，再更新正式任务的依赖锁定。

```bash
python -m pip show akshare
python -m pip install -U akshare
```

升级可能修复已知解析问题，也可能引入兼容变化。没有证据时，不应把“升级一下”写成必定成功的结论。

##### 3. 空 DataFrame 要连同请求条件一起核对

```python
import pandas as pd


def inspect_frame(df):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("预期DataFrame，请先检查接口返回类型")
    print("shape", df.shape)
    print("columns", list(df.columns))
    if df.empty:
        print("没有记录：核对标的、日期范围、交易日和接口约束")
    else:
        print("先检查列名、类型、日期顺序与单位，不直接进入回测")
```

先用一只确认存在的标的和一个包含交易日的短区间复现，再与文档中的参数要求比较。只记录脱敏后的参数与异常类别，不把完整请求头、Cookie 或含密钥的 URL 粘贴进日志。

如果确认是临时网络问题或上游限频，应降低并发，遵守服务允许的频率和明确返回的等待时间，采取有上限的退避。不要把所有空表都立刻重试，也不要循环升级、重复请求同一非法参数。User-Agent 只能在函数公开支持的参数或合法配置中设置，不能向不支持的函数随意添加一个参数，更不能将其当作绕过访问控制的办法。

##### 4. 哪些部分可以迁移，哪些应保留

| 维度 | AkShare 使用时的关注点 | QuantDash 接入时的关注点 |
| --- | --- | --- |
| 数据入口 | 不同函数依赖不同公开页面或接口 | 按 SDK 文档使用提供的行情接口 |
| 变更影响 | 上游变化可能传递到解析和字段 | 仍须处理服务、网络、版本和接口变更 |
| 返回字段 | 具体函数的中文或其他列名需核对 | 行情契约使用 `open/high/low/close/volume/amount` 等英文列 |
| 异常处理 | 根据实际异常和返回结果诊断 | 可按鉴权、参数、限频等类型分别处理 |
| 标的格式 | 部分函数用无后缀代码，不能一概而论 | 示例用 `600519.SH`，沪深北分别 `.SH/.SZ/.BJ` |
| 非行情数据 | 宏观、另类、行业、财务等按相应接口使用 | 本文迁移范围不包含这些数据的替代承诺 |

更换数据契约能让业务代码更集中地适配字段与错误，不等于服务从此没有空结果。也不能仅根据本文断言某个服务所有数据的上游实现、覆盖范围或可用率。应以当前文档和实际权限验证需要的接口。

宏观、行业、资金流、财务三大表、龙虎榜等依赖，不能因为行情迁移就删掉。合理做法是保留它们已有的取数路径，给日线、快照、盘口、元数据等交易型需求单独评估迁移成本。

##### 5. QuantDash 日线与类型化异常处理

以下示例保留250根前复权日线、代码后缀和空结果分支。凭证从环境读取；也可以通过 SDK 支持的 `api_key="your-api-key"` 参数传入占位值对应的运行时配置，但真实值不能硬编码进仓库。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import (
    QuantDash, AuthenticationError, BadRequestError, RateLimitError,
)


def report_error(kind, exc):
    # 仅记录分类与结构化代码，不输出整个异常或请求上下文
    print(kind, "code", getattr(exc, "code", None),
          "status_code", getattr(exc, "status_code", None))


def load_daily(client, symbol="600519.SH"):
    try:
        df = client.klines.get(
            symbol, period="1d", count=250,
            adjust="forward", to_dataframe=True,
        )
        if df is None or df.empty:
            print("该标的或返回范围内没有日线记录，需要核对请求条件")
            return None
        required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
        missing = required.difference(df.columns)
        if missing:
            raise ValueError("行情字段缺失：" + ",".join(sorted(missing)))
        print("shape", df.shape, "columns", list(df.columns))
        return df
    except AuthenticationError as exc:
        report_error("鉴权失败：检查凭证配置，不自动重试", exc)
    except BadRequestError as exc:
        report_error("参数不合法：核对标的、周期与请求范围", exc)
    except RateLimitError as exc:
        report_error("达到请求限制：暂停并按服务规则退避", exc)
    return None


if __name__ == "__main__":
    load_daily(QuantDash())
```

鉴权常关联401，限频常关联429；应依据实际异常类型和结构化字段判断，而不是依赖一段报错字符串。示例只覆盖所列异常，网络故障、服务端异常和未知错误仍需在任务边界记录并停止或按明确策略处理，不能被统一吞掉后返回“成功”。空结果也没有被伪装成全零价格。

##### 6. 迁移验收比改列名更重要

逐项核对证券身份、日期覆盖、时区、缺失记录、OHLC单位、成交量与成交额单位，以及复权口径。股票后缀应通过可靠的标的映射或元数据确认，不能只看一位数字批量猜市场。不同源前复权锚点和事件处理可能导致数值不同，迁移目标是同源自洽和可追溯，不是强制逐值相等。

建议保留一小段脱敏样本与请求参数，记录所用 SDK 版本及获取时间。下游回测、缓存和报表必须明确切换日，避免前半段用一种口径、后半段混入另一种。字段通过检查后，还应验证数值范围及交易时序，不能把统一英文列等同于研究结果正确。

##### 7. 常见问题 FAQ

**Q：1. `has no attribute` 一定是我写错了吗？**

**A：** 不一定。先看模块导入路径、解释器与版本，再查函数是否更名或移除；上游变更也可能引起相关适配调整。完成定位后才决定改代码、升级还是等待修复。

**Q：2. 为什么会反复得到空表？**

**A：** 有效但无记录的区间、参数不适用、上游异常和访问限制都可能造成空结果。保留请求条件与 shape，按最小案例验证。换成其他 API 后仍需检查 `.empty`，不能把服务形式当作有数据的保证。

**Q：3. 能否把 AkShare 整体替换掉？**

**A：** 不应这样迁移。先划出行情需求，宏观、另类、财务等功能继续按各自的数据契约维护，除非另有经过验证的等价数据源。

**Q：4. 改成另一套行情接口的工作量大吗？**

**A：** 调用代码可能很短，但完整成本包括代码映射、英文列、异常分支、单位和复权、缓存以及下游验收。先迁移一条最小日线链路，通过后逐步扩大范围更可靠。

##### 8. 小结

处理报错的关键是形成证据：当前环境导入了什么、请求了什么、实际返回了什么。需要迁移时，再把接口、字段和错误写成明确契约，保留不属于迁移范围的数据，而不是用“商业 API”四个字代替故障分析。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-08_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第48行｜如何用 Python 回测抛物线 SAR 翻转策略？

标题：SAR 翻转策略回测：次日开盘、费用与完整持仓账本

摘要：实现500日SAR多头/空仓回测，明确自定义SAR递推、0.02/0.20参数、次日开盘和0.0013费用，以完整现金持仓账本对比同区间基准。

正文：

**一句话回答：** 用同口径日线计算 SAR，收盘判断是否处于多头状态，下一交易日开盘调整为持有或空仓，再通过现金和持仓数量连续估值；收益、年化、回撤与买入持有必须使用同一交易区间，并明确费用和现实成交限制。

##### 1. SAR 信号本身不等于一个完整策略

SAR（Stop And Reverse）常被用作趋势跟踪与移动止损参考。问题在于，指标图上出现翻转，不代表回测可以无条件按同一收盘价成交；已经知道收盘价之后产生的信号，需要安排在之后的可执行时点。A股普通多头研究还应将空头状态解释为空仓，不能直接计入裸卖空收益。

另一个容易忽略的问题是账本连续性。若只把开盘到下一开盘的收益串起来，却在最后一天有交易而没有后续开盘，费用、末期估值和基准就容易错位。这里直接维护现金和数量，每天收盘估值，避免把隔夜段和日内段丢失或重复计算。

下面以600519.SH的500根前复权日线为例，保留SAR步长0.02、上限0.20和单边费用0.0013。没有实际拉取行情或运行回测，文中不展示未经验证的收益。

##### 2. 获取数据并校验 OHLC

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def load_daily(client):
    k = client.klines.get(
        "600519.SH", period="1d", count=500,
        adjust="forward", to_dataframe=True,
    )
    columns = {"trade_date", "open", "high", "low", "close"}
    if k is None or k.empty or not columns.issubset(k.columns):
        raise ValueError("日线为空或缺少OHLC字段")
    k = k.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if len(k) < 3 or k.trade_date.duplicated().any():
        raise ValueError("样本过少或日期重复")
    for c in ["open", "high", "low", "close"]:
        k[c] = pd.to_numeric(k[c], errors="coerce")
        if not np.isfinite(k[c]).all() or (k[c] <= 0).any():
            raise ValueError("价格缺失、非有限或非正")
    if ((k.high < k.low) | (k.open > k.high) | (k.open < k.low)
        | (k.close > k.high) | (k.close < k.low)).any():
        raise ValueError("OHLC关系不合法")
    return k
```

日期须采用可排序的统一格式。这里不填补停牌日，不把异常价格替换成上一收盘，因为那样会制造并不存在的可执行交易。前复权能减轻公司行动造成的价格不连续，但数据版本仍应保存，不能认为历史序列永远不变。

##### 3. 实现一套明确初始化规则的 SAR

递推核心为 `SAR_next = SAR_prev + AF × (EP - SAR_prev)`。上涨段用此前低点限制SAR，下跌段用此前高点限制SAR；新极值提高加速因子，翻转时复位。下面明确初始为上涨段、首值为第一根最低价，保留这一自定义实现的先更新极值再判断翻转顺序。

```python
def parabolic_sar(high, low, af_step=0.02, af_max=0.20):
    if not 0 < af_step <= af_max <= 1:
        raise ValueError("加速因子不合法")
    if len(high) != len(low) or len(high) == 0:
        raise ValueError("高低价必须等长且非空")
    h, l = high.to_numpy(dtype=float), low.to_numpy(dtype=float)
    if not np.isfinite(h).all() or not np.isfinite(l).all() or (h < l).any():
        raise ValueError("SAR输入价格异常")
    result = np.zeros(len(h), dtype=float)
    trend_up, acceleration = True, af_step
    extreme, result[0] = h[0], l[0]
    for i in range(1, len(h)):
        candidate = result[i - 1] + acceleration * (extreme - result[i - 1])
        if trend_up:
            candidate = min(candidate, l[i - 1], l[max(i - 2, 0)])
            if h[i] > extreme:
                extreme = h[i]
                acceleration = min(acceleration + af_step, af_max)
            if l[i] < candidate:
                trend_up, candidate = False, extreme
                extreme, acceleration = l[i], af_step
        else:
            candidate = max(candidate, h[i - 1], h[max(i - 2, 0)])
            if l[i] < extreme:
                extreme = l[i]
                acceleration = min(acceleration + af_step, af_max)
            if h[i] > candidate:
                trend_up, candidate = True, extreme
                extreme, acceleration = h[i], af_step
        result[i] = candidate
    return pd.Series(result, index=high.index, name="SAR")
```

SAR 不同库可能采用不同初始方向、触碰边界和极值更新顺序，本函数不声称与所有库逐点一致。同一天既出现新高又跌破候选SAR时，日线不能提供盘中先后顺序，这里按给定递推规则计算；不能把这个日线近似当成可直接执行的盘中止损器。

##### 4. 收盘生成状态，下一开盘执行

```python
FEE = 0.0013


def backtest(k, initial_cash=100000.0, fee=FEE):
    if initial_cash <= 0 or not 0 <= fee < 1:
        raise ValueError("资金或费用参数不合法")
    k = k.copy()
    k["SAR"] = parabolic_sar(k.high, k.low, af_step=0.02, af_max=0.20)
    k["long"] = (k.close > k.SAR).astype(int)
    # 当日开盘可执行的目标，来自上一根已经结束的日线
    k["target"] = k["long"].shift(1).fillna(0).astype(int)
    cash, units = float(initial_cash), 0.0
    marks, orders = [float(initial_cash)], []
    for i in range(1, len(k)):
        px = float(k.iloc[i]["open"])
        desired = int(k.iloc[i]["target"])
        if desired == 1 and units == 0:
            units = cash / (px * (1 + fee))
            cost = units * px * fee
            cash -= units * px + cost
            orders.append((k.iloc[i].trade_date, "buy", px, units, cost))
        elif desired == 0 and units > 0:
            cost = units * px * fee
            cash += units * px - cost
            orders.append((k.iloc[i].trade_date, "sell", px, units, cost))
            units = 0.0
        marks.append(cash + units * float(k.iloc[i]["close"]))
    # 从第二根日线开盘开始比较，使用与策略相同的费用和期末估值
    bench_units = initial_cash / (float(k.iloc[1]["open"]) * (1 + fee))
    bench_marks = [initial_cash] + [
        bench_units * float(px) for px in k["close"].iloc[1:]
    ]
    return (pd.Series(marks), pd.Series(bench_marks),
            pd.DataFrame(orders, columns=["date", "side", "price", "qty", "fee"]),
            units > 0)
```

现金和持仓延续到下一天，因此持有期间的隔夜价格变化不会被遗漏。翻空只卖出已有头寸，不建立负数量。最后一个收盘仍持仓时按收盘计价，没有虚构次日卖出；基准也采用相同的末期估值规则，不额外收取未发生的清仓费。

| 关键参数 | 本例 | 需要理解的限制 |
| --- | --- | --- |
| `af_step / af_max` | 0.02 / 0.20 | 加速因子敏感度，初始化会影响初段 |
| `FEE` | 单边0.0013 | 假设买卖对称的研究成本，并非真实税费表 |
| 成交 | 下一根日线开盘 | 假设有足够流动性且可成交 |
| 方向 | 多头或空仓 | 不模拟融券、裸卖空和杠杆 |
| 数量 | 允许碎股 | 没有整手、最低佣金和现金细节限制 |

##### 5. 在同一口径下输出绩效

```python
def stats(equity):
    values = pd.Series(equity, dtype=float)
    sessions = len(values) - 1  # 排除初始资金锚点
    if sessions < 1 or (values <= 0).any() or not np.isfinite(values).all():
        raise ValueError("净值或样本数量不合法")
    normalized = values / values.iloc[0]
    total = normalized.iloc[-1] - 1
    annualized = normalized.iloc[-1] ** (252 / sessions) - 1
    drawdown = (normalized / normalized.cummax() - 1).min()
    return float(total), float(annualized), float(drawdown)


if __name__ == "__main__":
    prices = load_daily(QuantDash())
    strategy, benchmark, orders, still_open = backtest(prices)
    total, annual, dd = stats(strategy)
    b_total, b_annual, b_dd = stats(benchmark)
    closed = int((orders["side"] == "sell").sum())
    print(f"SAR 收益{total:.2%} 年化估计{annual:.2%} 最大回撤{dd:.2%}")
    print(f"持有 收益{b_total:.2%} 年化估计{b_annual:.2%} 最大回撤{b_dd:.2%}")
    print("已平仓轮数", closed, "期末仍持仓", still_open)
    print(orders.to_string(index=False))
```

最大回撤包含初始资金锚点，避免把第一天发生的亏损排除在外。252是年交易日数量的简化假设，短样本年化尤其不稳定。这里“已平仓轮数”直接数卖出次数，不把所有订单数除二后掩盖末尾仍持仓的情况。

##### 6. 回测仍未覆盖什么

日线开盘并不总能成交，涨跌停、停牌、流动性、冲击成本和滑点可能改变结果。模型未完整覆盖A股T+1、整手、佣金下限和税费差异，0.13%单边仅为研究参数。真实交易规则应单独建模，不能把教学净值当作实盘承诺。

SAR在横盘区间容易反复翻转，费用可能占据很大影响。ADX等趋势过滤可以另作研究，但不能看到结果不好就不断添加规则，再只报告最优组合。应使用多个标的、多个区间与独立验证样本，并注意幸存者偏差。单只500根日线的表现不证明策略长期有效。

##### 7. 常见问题 FAQ

**Q：1. 收盘产生信号，为什么不直接按该收盘价交易？**

**A：** 当最终收盘价是计算信号的必要输入时，事先无法保证已按这个价格成交。本文统一用下一开盘，避免这个时间矛盾；真实收盘竞价策略需要更细的订单和信息时点模型，不能直接套用日线结论。

**Q：2. SAR进入空头状态，为什么只是空仓？**

**A：** 普通A股多头研究不能默认具备裸卖空能力。融券另有准入、标的、成本和可借券限制，本文不建模这些条件，因此只退出已有多头。

**Q：3. 趋势指标是否应当跑赢买入持有？**

**A：** 没有这种保证。趋势期和震荡期的表现可能不同，频繁翻转还会增加成本。必须按同一交易区间、同样费用和估值口径比较，结果才能说明特定样本中的差异。

**Q：4. 获取这些日线是否需要付费？**

**A：** 当前权限与配额未在本文核验。单标的、批量和不同市场的调用范围请以实际账户及官方说明为准，不依据历史套餐描述承诺免费或升级门槛。

##### 8. 小结

可靠的SAR回测需要完整时间线和账本：明确递推定义、收盘状态、下一开盘成交、持仓连续性、成本与同区间基准。把这些条件写清楚，才有资格讨论某段行情中的收益与回撤。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-08_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第66行｜AkShare 报错 / 返回空 DataFrame 怎么修？

标题：AkShare 总是空表，要不要直接换数据源？

摘要：围绕是否换源建立故障证据链，解释AkShare空表的多种原因、行情迁移分工及完整接口示例，避免将商业服务等同于可用性保证。

正文：

**一句话回答：** 先确认空表是否真的来自故障，再决定是否换源；AkShare 的环境、版本、参数和上游访问都可能影响结果，QuantDash 可以作为交易型行情的另一种接口契约，但迁移前必须验证字段、单位与异常处理，宏观和财务等需求需要单独保留。

##### 1. 先问一句：你看见的“失败”是哪一种

“没有这个属性”“找不到这列”和“返回零行”不是同一种错误。第一种可能是本地导错模块或版本不含该函数，第二种可能来自字段变化，第三种甚至可能是有效请求在那段时间确实没有记录。

AkShare 的一些功能依赖公开页面和第三方接口，上游调整或访问限制会传递到使用者，这种维护成本确实需要考虑。但把所有故障都归为“爬虫坏了，本地无能为力”，会错过解释器、同名文件和请求条件这些可以修复的原因。换成服务型 API 也不会消除网络故障、鉴权失败或配额限制。

判断是否迁移之前，最好先形成一个能复现的最小问题。下面按证据链展开，不假设当前某个接口正在故障，也不保证更换后永不空表。

##### 2. 用几行信息判断是否需要升级

运行脚本的 Python 未必是终端默认的那个，项目中若恰好有 `akshare.py`，还可能导入自己的文件。检查信息应来自同一个运行环境：

```python
import sys
import akshare as ak
from importlib.metadata import version

print("解释器路径", sys.executable)
print("实际导入文件", ak.__file__)
print("安装版本", version("akshare"))
name_to_check = "stock_zh_a_hist"  # 替换为你实际报错的函数
print("目标函数可见", hasattr(ak, name_to_check))
```

如果模块路径不对，先消除命名冲突。如果函数不存在，再比较该版本的文档，确认是否改名、移除或迁移，而不是随意给函数名加一个后缀。确有新版修复时，可以在独立环境升级并重跑最小案例：

```bash
python -m pip show akshare
python -m pip install -U akshare
```

升级前后的版本应记录下来，成功后再固化到任务环境。否则，本地交互窗口能跑、定时任务仍报错的情况很难追踪。升级属于依赖变更，不是一个不需要复核的通用修复按钮。

##### 3. 空表需要请求上下文，不能只截图零行

```python
import pandas as pd


def describe_result(result):
    if not isinstance(result, pd.DataFrame):
        raise TypeError("先核对返回类型，不能按DataFrame盲目处理")
    print("结果维度", result.shape)
    print("实际列名", list(result.columns))
    if result.empty:
        print("请核对代码、接口支持范围、日期和交易日")
    else:
        print("还需核验字段含义、数值单位及日期顺序")
```

代码和日期必须符合该函数约定，不能把其他接口的格式直接搬过来。先挑一个确定有交易的短区间测试；若它正常而目标区间为空，再研究覆盖范围。若已明确上游限频，应减少请求并按照允许的等待时间退避，设置最大次数，避免自动重试变成持续施压。

User-Agent 也应通过函数公开支持的设置处理。给不接收它的函数硬塞参数，只会制造另一个错误。这里讨论的是遵守服务规则的诊断，不是规避访问控制。保存证据时，只需版本、脱敏参数、异常类别、列名和 shape，不应复制完整凭证或请求头。

##### 4. 决定换源时，先画清业务边界

| 你需要检查的维度 | AkShare 这边要做什么 | 接入 QuantDash 时要做什么 |
| --- | --- | --- |
| 接口变动 | 对照具体函数及其上游维护情况 | 对照 SDK 契约、版本和服务状态 |
| 字段 | 逐函数确认实际列和含义 | 校验英文行情字段是否齐全 |
| 空结果 | 分辨无记录与异常 | 同样保留空结果分支与诊断信息 |
| 错误 | 查看实际异常，不统一猜原因 | 按鉴权、参数、限频等类型分流 |
| 证券代码 | 某些接口不用市场后缀 | 本例需 `600519.SH` 一类带后缀代码 |
| 非行情需求 | 宏观、行业、财务等继续维护 | 不因引入行情 SDK 就假定全部覆盖 |

日线、快照、盘口和元数据属于本次讨论的交易型数据。宏观指标、另类数据、行业、资金流、财务三大表或龙虎榜等依赖，应留在经过验证的原有链路，或另做替代方案验收。不能仅为了把工具数量从两个变成一个，就删掉真实需求。

统一字段与异常类型的价值在于让业务逻辑更容易维护。它并不证明任何服务完全不受外部依赖、版本和网络影响；没有实际证据，也不能断言其上游实现或服务可用率。

##### 5. 迁移一条日线链路，验证成本到底在哪里

先从一只股票开始，固定250根前复权日线，不同时改变标的、复权与计算逻辑。环境中的 Key 由运行时读取，示例不会打印凭证。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash, AuthenticationError, BadRequestError, RateLimitError


def safe_error(category, error):
    print(category,
          "code", getattr(error, "code", None),
          "status_code", getattr(error, "status_code", None))


def one_symbol(client):
    try:
        prices = client.klines.get(
            "600519.SH", period="1d", count=250,
            adjust="forward", to_dataframe=True,
        )
        if prices is None or prices.empty:
            print("无日线记录：继续核对标的和覆盖区间")
            return None
        required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
        if not required.issubset(prices.columns):
            raise ValueError("返回结果没有满足日线字段契约")
        print("返回行列", prices.shape)
        print("返回字段", list(prices.columns))
        return prices
    except AuthenticationError as error:
        safe_error("凭证校验失败，应停止并检查配置", error)
    except BadRequestError as error:
        safe_error("请求参数不符合要求，不盲目重试", error)
    except RateLimitError as error:
        safe_error("调用受限，应等待并降低频率", error)
    return None


if __name__ == "__main__":
    one_symbol(QuantDash())
```

如需显式初始化，SDK 也支持 `QuantDash(api_key="your-api-key")` 这样的参数形式；占位符不是实际凭证，真实配置应避免写入代码和版本库。代码中的异常类别及 `code/status_code` 比解析一整段错误字符串更适合分流。401通常指向鉴权、429通常指向限频，具体仍按实际返回判断。

这不是覆盖所有故障的统一包装器。网络中断或未列出的服务异常会继续向上报告，需要任务入口单独处理，不能捕获后悄悄宣告成功。完整异常文本可能含请求上下文，因此示例只输出必要结构化信息。

##### 6. 字段对齐之后，还要对齐价格的含义

`600519` 到 `600519.SH` 不能代表所有证券代码都能机械加 `.SH`；沪、深、北分别使用 `.SH/.SZ/.BJ`，映射时应验证证券身份，不能只凭字符串前缀猜测。列名换成英文之后，成交量是股还是手、成交额是什么货币单位、时间属于哪个时区，仍需要逐项核对。

不同源的复权锚点和公司行动处理可能不同，逐值不一致不一定代表哪一方出错。研究中更重要的是保留请求参数、数据获取时间、SDK版本和价格口径，在同一段计算里保持自洽。切换数据源后，应重新跑一小段已知样本与下游检查，防止缓存把两种口径混到一起。

这里的代码没有在当前环境取数，不能据此宣布迁移已成功。实际验收至少包括空结果、鉴权失败、参数失败、限频和正常结果五条路径，然后才适合扩大标的与请求规模。

##### 7. 常见问题 FAQ

**Q：1. 报 `has no attribute` 是否只能等库更新？**

**A：** 先确认导入模块、版本和函数名称。有些问题来自自己的文件命名或环境，有些确实需要依赖更新或适配上游；没有定位之前，不宜直接归因。

**Q：2. 空 DataFrame 是不是被限流了？**

**A：** 只是候选原因之一。检查有效交易日、代码形式、接口覆盖与字段，必要时做受控重试。别的数据接口也可能返回空表，应把“无记录”和“调用错误”分别表达。

**Q：3. 能不能完全不用 AkShare？**

**A：** 是否能替代取决于完整需求清单。本文只讨论交易行情契约，不能覆盖你可能依赖的宏观、财务和其他特色数据；保留分工比遗漏需求更稳妥。

**Q：4. 迁移主要就是改一个包名吗？**

**A：** 包名和调用只是开头，还包括证券映射、错误分流、价格复权、单位、时间和下游结果验证。先把一只股票的链路迁好，比一次改完所有脚本更容易找出问题。

##### 8. 小结

是否换源应由故障证据和业务需要决定。先定位现有问题，再用清楚的数据契约评估替代方案，才能知道维护成本真正下降在哪里，以及哪些风险仍然需要自己处理。

##### 9. 参考

- QuantDash Python SDK 文档：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-08_1300_D_csdn -->
#### CSDN

来源：Sheet2 第58行｜让 AI Agent 自动收盘复盘：定时取全市场数据 + 生成复盘

标题：让 Agent 生成收盘复盘：全市场快照、本地统计与受约束叙述

摘要：完整拆分复盘触发、行情统计、受约束文字和存档，保留全A快照、涨跌平与前5榜单，明确交易日、样本缺失和近似涨跌停边界。

正文：

**一句话回答：** 将取数、统计和文字组织拆开：QuantDash 提供全 A 股快照，pandas 计算涨跌家数和榜单，叙述模块只解释已经得到的结构化结果。正式运行还要核实交易日、数据日期和涨跌停口径；定时触发本身不能证明数据已经适合写成当天复盘。

##### 1. 自动复盘最需要固定的是事实链路

让模型“自己看全市场”，并没有提供真实行情；把几千行交给模型数涨跌家数，也难以建立可复核的统计过程。更清晰的职责是由代码完成取数和计算，再把小规模、带定义的结果交给叙述层。

这种拆分不要求模型承担数据访问与口算。每个结论都可以指向保存的样本和统计字段，文字即使需要调整，也不改变涨跌数量、排序结果和时间范围。

还要明确数据范围：快照中的价量和涨跌幅不能解释所有新闻、资金流或板块原因。只拿到行情时，报告应描述行情，不编造消息、机构动向或未来方向。

##### 2. 先约定报告日，再安排触发

以北京时间收盘后约 15:10 为触发示例。cron 或 APScheduler 可以负责唤醒，但应用仍应使用经过核实的交易日历，并确认所用数据属于目标报告日。

星期一到星期五只能做粗筛，不能覆盖节假日。下面的纯检查函数要求调用者提供真实交易日集合与已经核实的数据日期，不把当前系统日期冒充行情日期：

```python
from datetime import datetime
from zoneinfo import ZoneInfo

def validate_report_day(now, trading_dates, verified_snapshot_date):
    if now.tzinfo is None:
        raise ValueError("需要带时区的运行时刻")
    local = now.astimezone(ZoneInfo("Asia/Shanghai"))
    report_day = local.date()
    if report_day not in trading_dates:
        return None
    if (local.hour, local.minute) < (15, 10):
        return None
    if verified_snapshot_date != report_day:
        raise ValueError("行情日期未与报告日核实一致，不生成当天复盘")
    return report_day
```

`trading_dates` 应来自实际可信的交易日历，`verified_snapshot_date` 应依据数据的真实时间定义核查。最后成交时间、数据生成时间和接口请求时间可能不是同一概念，不能随便取其中一个字段就完成验证。

这里没有为 SDK 编造日历方法，也没有建立任何定时器。检查通过后再取数、统计和保存；未通过就保留具体原因，避免假日或旧数据被写成今天的市场情况。

##### 3. 获取全市场快照并处理无效涨跌幅

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

全市场入口与单只证券入口不同，需要相应授权：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
change_column = "ext.change_pct"
if q is None or q.empty:
    raise ValueError("快照为空，不能直接统计")
required = {"symbol", change_column}
if not required.issubset(q.columns):
    raise ValueError("快照缺少证券或涨跌幅字段")
if q["symbol"].isna().any() or q["symbol"].duplicated().any():
    raise ValueError("证券代码缺失或重复，不能直接统计")

change = pd.to_numeric(q[change_column], errors="coerce").replace(
    [float("inf"), float("-inf")], float("nan")
)
valid = change.notna()
up = int((change > 0).sum())
down = int((change < 0).sum())
flat = int((change == 0).sum())
missing_change = int((~valid).sum())
if up + down + flat != int(valid.sum()):
    raise ValueError("涨跌平统计与有效样本数不一致")
```

`ext.change_pct` 是小数，`0.03` 表示 `3%`。缺失或无法转换的涨跌幅单列为无效样本，不当成平盘。报告的涨跌比例应说明分母是有效样本，而不是悄悄用所有返回行。

历史示例曾有约 `5577` 行全 A 股快照；实际数量随覆盖与市场状态变化，不能把这个值当成今天的固定证券数。成功查询也不自动证明每行都属于同一更新时间，需要按数据约定核查。

##### 4. 本地计算榜单与近似阈值统计

先在程序中排序，只向叙述层提供必要结果：

```python
ranked = q.loc[valid, ["symbol"]].copy()
ranked["change_pct"] = change.loc[valid]
top = ranked.sort_values("change_pct", ascending=False).head(5)

near_up_10 = int((change >= 0.0995).sum())
near_down_10 = int((change <= -0.0995).sum())
recap_stats = {
    "快照样本数": int(len(q)),
    "涨跌幅有效样本数": int(valid.sum()),
    "缺失涨跌幅数": missing_change,
    "上涨": up,
    "下跌": down,
    "平盘": flat,
    "达到约10%上侧阈值": near_up_10,
    "达到约10%下侧阈值": near_down_10,
    "涨幅前5": [
        {"symbol": row["symbol"], "涨跌幅百分数": round(float(row["change_pct"]) * 100, 2)}
        for _, row in top.iterrows()
    ],
}
```

`±0.0995` 只是接近 10% 的筛查阈值，不能把结果直接命名为精确涨跌停数。常见板块和特殊状态可能涉及 20%、5% 等不同规则，实际制度还应按证券与日期核查。

需要更准确时，可以结合 `instruments` 的当日 `limit_up`、`limit_down` 等元数据和价格精度，逐证券比较。但最后价触及限价，也不等于全天封板或具有特定成交状态；报告必须写清“触价”“封板”等词的定义。

不应仅按证券代码字符串硬编码全部规则，也不能在缺失限价元数据时以 10% 阈值冒充精确统计。示例保留近似字段名，就是为了把这一边界带进后续叙述。

##### 5. 将已计算结果交给叙述层

提示文本应保留数值、范围和限制，模型不负责重新计数：

```python
import json

prompt = (
    "请只依据下面的结构化行情统计写中文收盘复盘。"
    "引用上涨、下跌、平盘的实际数量，并说明有效样本基数。"
    "约10%字段是阈值近似，不要改写成精确涨跌停数。"
    "可以客观描述分布与榜单，不得编造消息、指数点位、资金流或原因。"
    "数据不含消息面与资金流，不预测、不荐股。\n"
    + json.dumps(recap_stats, ensure_ascii=False)
)
```

可以把这段文本交给已经明确配置的叙述方式，但此处没有创建模型客户端或调用模型 API。即使使用自然语言模型，应用也应核对最终文字是否修改数字、遗漏近似限定或加入没有数据支持的解释。

“涨多跌少”可以直接由数量得到；“某消息带动资金进入”则需要额外证据。不能让文字听起来更像复盘，就补入行情表没有提供的事实。

##### 6. 保存统计与文字，明确数据来源

验证报告日后，可以把目标日期、统计字段和最终文字一起存档。下面只说明保存形态，不包含发送渠道：

```python
from pathlib import Path

def save_recap(report_day, stats, narrative, output_dir):
    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    record = {
        "report_date": report_day.isoformat(),
        "scope": "CN_Stock 快照样本，范围以实际返回与核查为准",
        "stats": stats,
        "narrative": narrative,
    }
    path = target / f"{report_day.isoformat()}-recap.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
```

在实际流水线中，触发、交易日验证、数据日期核查、统计、叙述审核和保存应有各自状态。生成 JSON、生成文字与已经发送，是不同结果，不能合并成一个“成功”。

| 环节 | 输入或来源 | 保留的边界 |
| --- | --- | --- |
| 全市场数据 | `quotes.get(universes="CN_Stock")` | 覆盖与授权按实际结果 |
| 涨跌幅 | `ext.change_pct` | 小数比例，缺失单列 |
| 涨跌家数 | 本地比较与求和 | 说明有效样本基数 |
| 涨跌停相关统计 | 近似阈值或限价元数据 | 区分近似、触价和封板 |
| 定时触发 | cron 或 APScheduler 等 | 仍需真实交易日和数据日期验证 |

##### 7. FAQ

**Q：1. 可以把复盘接到自动推送流程吗？**

**A：** 可以在保存和核对之后接入已经配置的渠道，但触发、取数、生成与发送应分别记录结果。本文只展示事实链路和存档结构，没有实现邮件或 IM 发送。

**Q：2. 示例中的涨跌停数是否精确？**

**A：** `±9.95%` 只是近似筛查。精确统计需要证券当日限价、价格精度和明确的状态定义，不能用同一阈值覆盖全部板块与特殊情况。

**Q：3. 为什么先计算再让模型写文字？**

**A：** 数量和排序由确定性代码完成，才容易保存与核对。叙述层拿到的是已经定义的小结果，仍需检查它没有改数或编造额外事实。

**Q：4. 全市场数据的使用条件怎样核查？**

**A：** 需要有效 API Key 和对应整池、数量及频率授权，以当前账号和官方说明为准。示例规模不构成额度或套餐承诺。

##### 8. 小结

自动复盘应先有可核查的事实链路，再有通顺的文字。交易日与数据日期核实、本地统计、明确的近似口径以及独立的保存状态，能让每一项描述找到依据；模型只参与组织语言，不能补出没有取得的数据。

##### 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-08_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第45行｜如何给 AlphaFeed 取数加本地缓存？（省额度、提速、离线复用）

标题：为行情取数增加本地 Parquet 缓存：键、有效期与批量一致性

摘要：完整实现参数及请求日缓存键、12小时有效期、单只和批量读穿透、原子Parquet写入，说明强刷、缺项、复权修订与离线快照边界。

正文：

**一句话回答：** 用完整请求参数生成缓存键，命中且未过期时读 Parquet，未命中时才请求 QuantDash 并原子保存。单只和批量必须采用相同的有效期规则；“最近 N 根”会随日期推进，复权和历史修订也会改变结果，因此缓存不是永久不变的真实行情。

##### 1. 缓存解决重复请求，不改变数据定义

调试时多次使用同一证券、周期和复权参数，重复联网会增加等待与请求量。读穿透缓存把已经取得的数据保留在本地，后续满足同一键与有效期的请求可以复用文件。

但历史日线也可能修订，前复权基准还可能随公司行为变化。当日未收线的 K 线更不能视为固定历史。缓存必须明确“在什么条件下可以复用”，不能把文件存在直接等同于当前数据有效。

还应区分缓存与研究快照：缓存服务于重复访问和刷新；研究快照服务于记录一次确定版本。长期复现可以保留带参数、时间和哈希的快照，不应完全依赖会过期或被清理的缓存目录。

##### 2. 定义完整缓存键和存储格式

示例需要 Parquet 引擎，先声明依赖和运行时凭据：

```bash
pip install quantdash pandas pyarrow
export QUANTDASH_API_KEY="your-api-key"
```

缓存键保留接口、证券、周期、复权、数量与请求日。请求日仅用于隔离“最近 N 根”缓存，不是传给行情接口的历史截至日期。

```python
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import time
import uuid
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
CACHE_DIR = Path("./quantdash_cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def cache_path(symbol, period, adjust, count, request_day=None):
    if request_day is None:
        request_day = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    key = {
        "method": "klines.get", "symbol": symbol,
        "period": period, "adjust": adjust,
        "count": count, "request_day": request_day,
    }
    encoded = json.dumps(key, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.parquet"
```

| 键的组成 | 为什么需要 |
| --- | --- |
| `symbol` | 不同证券的数据不能互换 |
| `period` | 日线与分钟线范围不同 |
| `adjust` | 不同复权口径改变价格定义 |
| `count` | 最近记录数量影响结果 |
| `request_day` | 避免跨日把旧的最近窗口冒充新窗口 |
| 方法名 | 区分不同数据能力的结果 |

本例固定 `to_dataframe=True`，因此没有再把输出形式做成可变参数。若增加起止时间、字段过滤或其他影响结果的参数，也应纳入键。不同授权或数据范围的账户应隔离目录，不把真实 API Key 写入文件名。

##### 3. 共用有效期检查和原子落盘

先把“文件有效”和“读取文件”分开。零或负有效期表示强制刷新，系统时间倒退造成的负年龄不视为正常命中：

```python
def read_fresh(path, max_age_hours):
    if max_age_hours <= 0 or not path.exists():
        return None
    age_seconds = time.time() - path.stat().st_mtime
    if not 0 <= age_seconds <= max_age_hours * 3600:
        return None
    return pd.read_parquet(path)

def write_cache(frame, path):
    if frame.empty:
        raise ValueError("未返回K线，不把空结果写成正常缓存")
    clean = frame.reset_index(drop=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        clean.to_parquet(temp, engine="pyarrow", index=False)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return clean
```

临时文件与目标位于同一目录，写完再替换，减少读到半个文件的机会。它没有实现跨进程请求去重：两个进程同时未命中时，仍可能各自联网。需要并发控制时应另加锁，并区分文件写入完整性和请求合并。

这里保留行情日期列，重置普通行索引。如果业务依赖自定义索引，应把索引写入格式作为额外契约。缓存损坏、Parquet 引擎缺失等读取错误也不应被伪装成正常命中；本例让异常显式暴露，便于定位。

##### 4. 单只请求的读穿透流程

```python
def get_klines_cached(
    symbol, period="1d", adjust="forward", count=250,
    max_age_hours=12,
):
    path = cache_path(symbol, period, adjust, count)
    cached = read_fresh(path, max_age_hours)
    if cached is not None:
        return cached
    fresh = qd.klines.get(
        symbol, period=period, adjust=adjust,
        count=count, to_dataframe=True,
    )
    return write_cache(fresh, path)
```

`max_age_hours=12` 是示例，不是适用于所有行情的默认最佳值。盘后历史研究可以考虑 12 或 24 小时等策略，但盘中和未收线数据需要更严格的刷新定义；快照与盘口不宜沿用这套长缓存。

这层包装不会自动识别或过滤当日未收线记录，调用者仍需先核对结束时点和数据范围。一次失效后的请求若失败，本例不会暗中返回过期文件冒充新数据。是否允许离线读取旧快照，应由另一个明确模式表达，并标明日期与参数。

##### 5. 用实际记录验证命中，而不是预填性能数字

```python
start = time.perf_counter()
a = get_klines_cached("600519.SH")
first_done = time.perf_counter()
b = get_klines_cached("600519.SH")
second_done = time.perf_counter()
print(
    f"第一次调用 {first_done - start:.3f}s；"
    f"第二次调用 {second_done - first_done:.3f}s"
)
print("数据一致:", a.equals(b))
```

第一次调用也可能已经命中旧文件，不能不看状态就把它称为“请求加落盘耗时”。需要比较冷、热路径时，应明确清理或隔离测试目录，并记录是否真实发起请求。

本地读取通常减少网络往返，但速度受文件规模、磁盘、压缩和网络条件影响。没有新的执行记录，不应写成固定提升一个数量级或绝对零请求；只有成功命中且不执行其他联网步骤时，这次访问才避免了相应请求。

##### 6. 批量请求也必须检查过期时间

只判断文件存在，会让批量接口读取已经过期的数据，与单只行为不一致。下面共用 `read_fresh`，把不存在和过期的证券一起列入待取集合：

```python
def get_many_cached(
    codes, period="1d", adjust="forward", count=250,
    max_age_hours=12,
):
    out, missing = {}, []
    request_day = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for symbol in dict.fromkeys(codes):
        path = cache_path(symbol, period, adjust, count, request_day)
        cached = read_fresh(path, max_age_hours)
        if cached is None:
            missing.append(symbol)
        else:
            out[symbol] = cached
    if missing:
        fetched = qd.klines.batch(
            missing, period=period, adjust=adjust,
            count=count, to_dataframe=True,
        )
        for symbol in missing:
            frame = fetched.get(symbol)
            if frame is None or frame.empty:
                continue
            path = cache_path(symbol, period, adjust, count, request_day)
            out[symbol] = write_cache(frame, path)
    return out

codes = ["600519.SH", "000001.SZ", "601318.SH"]
data = get_many_cached(codes)
print("得到:", list(data))
print("仍缺失:", [symbol for symbol in codes if symbol not in data])
```

这段只返回实际命中或取得的结果，不把缺项补成空行情。并发请求、接口重试和部分失败的具体表达，以当前 SDK 为准；缓存层没有增加访问权限，也不应把每次缺项无上限地反复请求。

##### 7. 过期、复权与离线读取的边界

请求日变化后会进入新的键空间，但日期不是交易日历。跨市场、假日和不同更新节奏，需要自己的刷新策略，不能把北京时间的自然日隔离理解成所有市场都已更新。

前复权基准变化和历史修订，都可能使磁盘里的数据与今天重新请求的结果不同。需要当前版本就失效重取，需要复现旧研究就保留旧快照，两者不应混成一个“永远正确”的文件。

Parquet 适合保留列类型并压缩，pickle 则涉及兼容性和来源可信度等问题。目录会不断增长，应按保留策略清理；清理访问缓存时，不要误删有独立留档要求的研究快照。离线读取时明确指出所用文件的日期与口径，不标成最新行情。

##### 8. FAQ

**Q：1. 缓存格式选 Parquet 还是 pickle？**

**A：** 表格行情通常可以优先考虑 Parquet，便于列类型与跨工具使用；读取需要相应引擎。pickle 有不同的兼容性和来源信任要求，不宜把任何下载文件都直接加载。

**Q：2. 怎样强制重新取数？**

**A：** 本例将 `max_age_hours<=0` 明确定义为不命中，也可以删除对应缓存文件。更改参数或请求日会使用不同键，但不能冒充指定历史截至日期的行情请求。

**Q：3. 业务缓存与 SDK 重试有什么区别？**

**A：** 缓存复用已有数据，重试处理失败请求，它们解决不同问题。是否存在 SDK 内置缓存或退避，应按实际版本确认，不由这段包装代码推定。

**Q：4. 会读到旧的当日数据吗？**

**A：** 如果有效期与数据变化不匹配，就可能发生。因此未收线和实时数据不能照搬长缓存；单只与批量也必须使用同一有效性规则。

**Q：5. 缓存是否改变数据授权或费用条件？**

**A：** 本地复用不增加接口权限。首次请求、刷新和批量范围仍受当前账号授权及官方说明约束；旧文件能读取，也不能替代数据使用条件的核查。

##### 9. 小结

完整的本地缓存应包含完整键、有效期、明确刷新和可靠写入，批量流程同样适用。把“最近窗口”“研究快照”和“离线旧文件”分别定义，才能在减少重复请求的同时，不把旧数据悄悄当成新行情。

##### 10. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-08_1500_D_csdn -->
#### CSDN

来源：Sheet2 第67行｜Tushare 限频 / 每分钟调用超限（429）怎么办？

标题：Tushare 每分钟调用超限怎么办：限速、退避和批量完整性检查

摘要：完整说明Tushare限频定位与QuantDash429/5xx有限退避，保留重试次数、30秒超时、五标的250日批量请求及返回完整性检查。

正文：

**一句话回答：** 先确认 Tushare 当前接口的权限与频次规则，按配额限制请求并对临时故障作有上限的退避；若采用 QuantDash 行情 SDK，可利用已有的429/5xx重试与批量并发接口减少重复代码，但仍要控制总速率、检查缺失标的，不能把重试当成无限调用权限。

##### 1. 超限不是增加重试次数就能解决的

循环请求几百只股票时，Tushare 可能提示“每分钟最多访问N次”等限制。不同接口的频次和数据权限与账户条件有关，应查看当前官方规则及实际响应。文本限频提示不必然以标准HTTP 429形式出现，不能仅凭一个状态码判断所有请求。

手工循环通常还要承担三件事：限制单位时间请求数、为临时错误安排退避、保存未完成标的以便之后补齐。如果循环里只有固定 `sleep`，多个任务一起跑仍可能超额；如果所有错误都重试，非法参数和无权限也会被反复发送。

SDK 内置重试有助于减少样板代码，但它只处理已定义的瞬时故障。持续超配额时，正确措施是降低负载、等待配额窗口或核对实际授权，而不是用更高并发和更多重试硬撑。

##### 2. 先明确一套有限的请求策略

处理原有任务时，先记录触发限制的接口、调用规模、账户适用的频次及其他并行任务。凭证和请求头不进入日志。明确鉴权失败和参数错误应停止，限频按服务规则等待，网络或服务端暂时错误才进入有限重试。

| 维度 | Tushare 任务中应核对 | QuantDash SDK 的对应机制 |
| --- | --- | --- |
| 限额 | 具体接口与账户条件下的频次 | 账户实际速率及数据权限，仍有上限 |
| 暂时故障 | 按当前客户端能力安排有界重试 | 提供429/5xx指数退避与jitter机制 |
| 次数 | 在调用层明确总预算 | `max_retries`，给定SDK契约默认3，可配置 |
| 多标的 | 循环、调度与缺失记录需要管理 | `klines.batch` 分块并发，`max_workers`可调 |
| 限频识别 | 根据实际错误结构判断 | `RateLimitError` 及 `code/status_code` |

指数退避意味着连续失败时逐步延长间隔；jitter 是给等待时间加入随机扰动，减少多个请求同时醒来再次拥堵。它们不保证成功，也不增加账户额度。SDK行为仍应对照安装版本验证，不能只凭一张表推定所有客户端完全一致。

##### 3. 用明确参数发起五标的批量请求

下例保留250根前复权日线、五个股票代码、`max_workers=5`、`max_retries=5` 和30秒超时。真实Key从环境读取；显式 `api_key="your-api-key"` 是可用的参数形式，但不要在仓库里填入真实值。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash, RateLimitError, AuthenticationError, BadRequestError
import pandas as pd


def normalize_batch(result):
    # 返回契约应按所安装SDK核对；适配显式支持的两种数据容器
    if isinstance(result, dict):
        return result
    if isinstance(result, pd.DataFrame):
        if "symbol" not in result.columns:
            raise ValueError("合并表缺少symbol，不能推定标的身份")
        return {str(symbol): part.copy()
                for symbol, part in result.groupby("symbol", sort=False)}
    raise TypeError("不支持的批量返回结构，停止处理")


def safe_status(label, error):
    print(label, "code", getattr(error, "code", None),
          "status_code", getattr(error, "status_code", None))


def fetch_batch(client, symbols):
    try:
        result = client.klines.batch(
            symbols, period="1d", count=250,
            adjust="forward", to_dataframe=True, max_workers=5,
        )
    except RateLimitError as error:
        safe_status("重试后仍限频：保留任务，停止本轮请求", error)
        return {}, list(symbols)
    except AuthenticationError as error:
        safe_status("鉴权不通过：修复凭证后再处理", error)
        return {}, list(symbols)
    except BadRequestError as error:
        safe_status("参数不合法：核对请求后再处理", error)
        return {}, list(symbols)
    mapping = normalize_batch(result)
    accepted, missing = {}, []
    required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
    for symbol in symbols:
        frame = mapping.get(symbol)
        if (not isinstance(frame, pd.DataFrame) or frame.empty
                or not required.issubset(frame.columns)):
            missing.append(symbol)
            continue
        if "symbol" in frame.columns and not frame["symbol"].astype(str).eq(symbol).all():
            missing.append(symbol)
            continue
        accepted[symbol] = frame.copy()
    return accepted, missing


if __name__ == "__main__":
    af = QuantDash(max_retries=5, timeout=30.0)
    symbols = ["600519.SH", "000001.SZ", "601318.SH", "000333.SZ", "600036.SH"]
    data, pending = fetch_batch(af, symbols)
    print("收到记录的标的", sorted(data))
    print("仍需核对或补取", pending)
    print("每个标的返回行数", {s: len(k) for s, k in data.items()})
```

代码兼容字典分标的表与带 `symbol` 的合并表，不将两者混称为同一种返回类型；实际客户端约定应在接入时确认。非预期返回结构会显式失败，不试图猜测。成功返回的行数也需要检查，250是请求窗口，不保证所有股票都有250根历史。

分块隔离的意义是部分失败时可能保留其他成功分块，不是整个批次天然完整。上例将没有有效结果的标的单独放入 `pending`，后续在符合限频策略的时间补取；不能把重跑整个批次当作唯一恢复方式。

##### 4. 单次快照也要有失败出口

```python
af = QuantDash(max_retries=5, timeout=30.0)
try:
    quote = af.quotes.get(symbols="600519.SH")
    print("快照请求完成，仍需按返回契约检查记录")
except RateLimitError as error:
    print("限频未恢复，应按规则等待",
          "code", getattr(error, "code", None),
          "status_code", getattr(error, "status_code", None))
```

默认3次重试、`max_retries=0` 关闭、示例调为5次，都是该SDK接口契约中的配置方式。这里的次数是重试预算，不应不加区分地当作总请求数或端到端时长。每次请求的超时与多次退避叠加后，总耗时可能超过30秒，任务还需要独立的总时间预算。

若调用外层再套一个重试循环，实际请求次数会被放大；多个任务共用一个Key，也应共享速率预算。不要一边调高 `max_workers`，一边无限增大 `max_retries`，然后把持续超限称为短时抖动。

##### 5. 上线前还需要核对哪些边界

并发上限不等于请求速率，单次分块大小、响应时间和其他调用都会影响单位时间负载。`max_workers=5` 是明确展示的参数，不是所有账号都适用的最优值。应从保守规模开始，根据真实错误和服务规则调整。

保存请求参数、标的清单、成功与缺失状态，有助于只补取缺口。历史缓存也应记录复权方式、日期和数据版本，不能为了减小请求量混用不同口径。本文只检查基础结构，没有把返回有效等同于每个价格都已完成质量审计。

行情迁移不覆盖财务三大表、龙虎榜及其他参考数据需求，这些仍应通过原有经过验证的接口维护。没有理由因为日线改用另一套SDK就删除这些依赖。本文未实际调用任一服务，也不承诺当前免费额度、套餐速率或性能。

##### 6. 常见问题 FAQ

**Q：1. 换成 QuantDash 就没有频次限制了吗？**

**A：** 仍有限额。内置退避只让临时429或服务端错误的处理更集中，持续超额必须减少负载并遵守账户权限，不能把自动重试当作不限量调用。

**Q：2. 默认重试几次，可以关闭吗？**

**A：** 该SDK约定默认为3次，`QuantDash(max_retries=0)` 可关闭，示例用5次。具体重试状态、等待细节与版本行为应按安装版本核验，不能依赖无限重试实现任务完成。

**Q：3. 批量取数还要自己写线程池吗？**

**A：** `klines.batch` 已提供分块并发，通常用 `max_workers` 控制即可。你仍要管理总任务频率、缺失清单和恢复时间，不必再叠加另一层高并发。

**Q：4. 如何区分限频、鉴权和参数错误？**

**A：** 用对应的 `RateLimitError`、`AuthenticationError` 和 `BadRequestError` 分支，再记录必要的 `code/status_code`。常见429对应限频、401对应鉴权，但不要解析完整异常字符串替代类型判断，也不要盲目重试后两类错误。

##### 7. 小结

限频治理需要限速、有限退避、部分结果记录和明确的失败出口。SDK可以减轻实现负担，研究任务仍必须对负载、返回完整性和数据质量负责，才能避免“请求结束”被误记为“全部取数成功”。

##### 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-08_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第49行｜AlphaFeed K 线的 OHLCV 字段怎么理解？（含单位）

标题：K线 OHLCV 的字段与单位：成交均价和复权怎样正确核对

摘要：逐项解释A股K线OHLCV与amount的单位，提供字段检查、原始量额均价、复权对照、涨跌振幅及分钟聚合边界的完整代码与FAQ。

正文：

**一句话回答：** 在本文的A股日线约定中，OHLC是价格，`volume`以手计、每手100股，`amount`以元计；成交均价用 `amount/(volume×100)` 计算，但应与同日未复权价格比较，不能把原始量额直接拿去验证复权OHLC，也不能将收盘价乘成交量当作精确成交额。

##### 1. 字段看懂了，量纲仍可能错一百倍

`open/high/low/close/volume` 是常见OHLCV字段，加入 `amount` 后可以检查量额关系。如果把手误当成股，成交额与价格相乘的结果会差一个百倍系数。若再把原始成交量、成交额算出的均价与复权价格直接比较，还会得到另一类看似矛盾的结果。

以下采用所给A股股票接口的“手、元”约定，不将它外推到港股、美股、基金或所有数据供应商。实际接入必须对照当前文档确认市场与品种的字段单位。文章只解释计算方法，没有进行当前行情请求，也没有声称已验证某一天的数值。

##### 2. 读取字段并确认返回结构

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def checked(frame):
    required = {"symbol", "trade_date", "open", "high", "low", "close", "volume", "amount"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("无记录或必要行情字段缺失")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k[["symbol", "trade_date"]].duplicated().any():
        raise ValueError("标的与交易日重复")
    for field in ["open", "high", "low", "close", "volume", "amount"]:
        k[field] = pd.to_numeric(k[field], errors="coerce")
    if (k["volume"] < 0).any() or (k["amount"] < 0).any():
        raise ValueError("成交量额不能为负")
    return k


af = QuantDash()
df = checked(af.klines.get(
    "600519.SH", period="1d", count=3,
    adjust="forward", to_dataframe=True,
))
print(list(df.columns))
print(df[["open", "high", "low", "close", "volume", "amount"]]
      .tail(2).to_string(index=False))
```

预期字段包括 `symbol/name/timestamp/trade_date/trade_time/open/high/low/close/volume/amount`，代码检查的是本次计算需要的子集；缺少可选展示字段不应被误认为价格已通过全部质量检查。时间字段的格式、时区和含义也需要按接口约定解释，不能把所有时间列都当成同一个时刻。

| 字段 | 含义 | 本文A股示例单位与说明 |
| --- | --- | --- |
| `open` | 当根开盘价 | 元/股，是否复权由adjust决定 |
| `high` | 当根最高价 | 与同根其他价格保持相同复权口径 |
| `low` | 当根最低价 | 不应高于high |
| `close` | 当根收盘价 | 不是整根成交的平均价格 |
| `volume` | 当根成交量 | 手，乘100换算股数 |
| `amount` | 当根成交额 | 元；除1e4为万元，除1e8为亿元 |

##### 3. 用未复权日线核对成交均价

假设量额覆盖相同交易范围且单位正确，`amount/(volume×100)` 是该根的量加权成交均价估计。量额本身未必有无限精度，因此仍需考虑舍入；零成交或缺失值不能进行除法。

```python
raw = checked(af.klines.get(
    "600519.SH", period="1d", count=3,
    adjust="none", to_dataframe=True,
))
volume = raw["volume"]
amount = raw["amount"]
valid = (np.isfinite(volume) & np.isfinite(amount)
         & (volume > 0) & (amount > 0))
raw["avg_price"] = (amount / (volume.where(volume > 0) * 100)).where(valid)
valid_range = (np.isfinite(raw["low"]) & np.isfinite(raw["high"])
               & (raw["low"] > 0) & (raw["high"] >= raw["low"]))
raw["avg_in_raw_range"] = pd.Series(pd.NA, index=raw.index, dtype="boolean")
can_check = valid & valid_range & np.isfinite(raw["avg_price"])
# 0.01仅为本例价格舍入容差，不是适用于所有市场的固定规则
raw.loc[can_check, "avg_in_raw_range"] = (
    (raw.loc[can_check, "avg_price"] >= raw.loc[can_check, "low"] - 0.01)
    & (raw.loc[can_check, "avg_price"] <= raw.loc[can_check, "high"] + 0.01)
)
print(raw[["trade_date", "avg_price", "low", "high", "avg_in_raw_range"]]
      .to_string(index=False))
```

均价落在未复权高低价区间是合理性检查，不是单独证明单位正确的充分条件。不通过时，应排查单位、范围、价格口径、缺失或错位；通过也不表示无需做其他质量检查。

`close×volume×100` 只是用最后成交价给全部成交量估值，一般不等于实际成交额。成交分布集中于收盘附近时两者可能接近，不能把“近似”当作每天必须满足的恒等式。更不能把这里的成交量当作总股本去计算市值；换手率还需要同一时点、同一口径的流通股本等分母。

##### 4. adjust 改的是哪一部分

```python
raw_one = checked(af.klines.get(
    "600519.SH", period="1d", count=1, adjust="none", to_dataframe=True,
))
fwd_one = checked(af.klines.get(
    "600519.SH", period="1d", count=1, adjust="forward", to_dataframe=True,
))
comparison = raw_one[["symbol", "trade_date", "close"]].merge(
    fwd_one[["symbol", "trade_date", "close"]],
    on=["symbol", "trade_date"], suffixes=("_raw", "_forward"), validate="one_to_one",
)
if comparison.empty:
    raise ValueError("两次请求日期不一致，不能直接比较末值")
print(comparison.to_string(index=False))
```

即使一只股票有分红送转历史，最新一根未复权与前复权收盘也可能相同；前复权往往以最近锚点回溯调整，不应写成“有公司行动就保证末值不同”。需要研究调整差异时，应对齐较长历史区间，并保存数据版本和请求参数。

| adjust | 价格口径 | OHLC | 本文量额契约 |
| --- | --- | --- | --- |
| `none` | 不复权 | 原始价格 | 原始volume/amount |
| `forward` | 前复权 | 向最近锚点对齐历史序列 | volume/amount不随价格复权改变 |
| `backward` | 后复权 | 按该序列的历史锚点向后调整 | volume/amount不随价格复权改变 |

这张表说明本例使用的三种方式，不代表全部可用复权选项。前后复权的锚点、基准和事件数据要按实际数据契约理解，后复权也不能被当作永远不修订的历史序列。

由于量额未跟随复权，`amount/(volume×100)` 仍是原始交易价格意义下的均价。跨除权区间时，拿它与复权high/low比较可能不在区间内，这不能直接证明量额错误。若需要复权均价，必须先取得并正确应用一致的调整关系，不能任意乘一个系数。

##### 5. 计算涨跌幅、振幅与亿元成交额

```python
previous = df["close"].shift(1)
price_ok = (np.isfinite(previous) & (previous > 0)
            & np.isfinite(df["close"]) & (df["close"] > 0)
            & np.isfinite(df["high"]) & np.isfinite(df["low"])
            & (df["high"] >= df["low"]) & (df["low"] > 0))
df["range_pct"] = ((df["high"] - df["low"]) / previous * 100).where(price_ok)
df["chg_pct"] = ((df["close"] / previous - 1) * 100).where(price_ok)
df["turnover_yi"] = (df["amount"] / 1e8).where(np.isfinite(df["amount"]))
print(df[["trade_date", "chg_pct", "range_pct", "turnover_yi"]]
      .tail(3).to_string(index=False))
```

第一根没有前收盘，涨跌幅与振幅保留NaN，不能补零伪装成真实数值。表里的 `turnover_yi` 是成交额，不是换手率。统一前复权序列上的收益便于避免简单未复权价格在除权日产生假跳跃，但不等同于含分红现金、税费和所有实际交易规则的完整投资收益。

##### 6. 停牌、分钟线和跨市场的额外边界

停牌或无交易时可能出现零量额，也可能根本不返回那根K线。指标计算需显式处理这两种情形，不能统一补成正常交易。分钟线的volume/amount在本文接口约定中属于该分钟段，不是截至当时累计；同一交易日聚合时，应先按标的、交易日与时区分组，检查重复、缺段、午休及交易会话，再求和量额。

分钟聚合的开高低收应分别用首个开盘、最高、最低、最后收盘，不能把价格求和。只有覆盖范围一致时，才适合与日线量额核对。跨品种、币种或其他市场时，100股换算和元单位需要重新确认，不能沿用A股示例的常数。

##### 7. 常见问题 FAQ

**Q：1. volume到底是手还是股？**

**A：** 本文A股材料中的单位是手，按每手100股换算。接入其他市场或数据源必须再核对，不应仅凭字段同名推定单位一致。

**Q：2. amount怎样换算成万元、亿元？**

**A：** 在以元计的前提下，分别除以1e4和1e8。请先确认单位，不要把已经是万元的数据再当元处理。

**Q：3. close是否已经复权？**

**A：** 由请求的adjust决定，`none`为未复权，`forward/backward`为相应复权序列。OHLC必须保持同一口径，量额在本例中不随之复权。

**Q：4. 怎样计算这一根的成交均价？**

**A：** 有效且非零成交量下用 `amount/(volume×100)`。这是当根聚合量额的均价估计，不是任意时刻的日内累计VWAP；核对高低价时要使用对应未复权区间。

**Q：5. 解析字段本身是否涉及收费？**

**A：** DataFrame运算在本地完成，不会自行发起收费请求；获取数据能否使用所需接口及额度，取决于当前账户授权。本文没有核实免费额度或套餐条件。

##### 8. 小结

正确理解OHLCV需要同时知道单位、覆盖区间和复权方式。手与股要换算，成交额不等于收盘价乘全部成交量，原始均价应与原始价格比较。把这些条件写入检查流程，才能让后续指标、聚合和研究结果可解释。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---
