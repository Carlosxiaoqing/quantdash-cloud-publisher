# QuantDash 2026-12-09 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-09_1300_A_csdn -->
#### CSDN

来源：Sheet2 第68行｜Tushare 积分不够用怎么办？注册即用的替代方案

标题：Tushare 积分不足时怎样迁移行情接口：复权、分钟线与权限核对

摘要：从Tushare具体权限缺口出发迁移复权日线、分钟线、快照和盘口，保留能力对照与完整调用，明确日期窗口和非行情保留边界。

正文：

**一句话回答：** 先查清受限的是哪个接口和账户权限，再决定是否迁移交易型行情；QuantDash可按既定SDK契约提供复权日线、分钟线、快照和盘口，但仍需有效Key及相应数据权限，不能把没有积分参数理解成无限调用或零成本。

##### 1. 把“积分不够”拆成具体的数据需求

同一份研究脚本可能同时需要日线复权、分钟行情、实时快照和财务数据。它们的权限条件不一定相同。某个接口返回权限不足，并不等于所有行情都不能用；达到频次限制，也不是积分不足的同义词。

历史材料曾用约2000积分说明复权权限，并提到5000积分或单独权限一类更高门槛。这些数字不能作为当前Tushare所有接口的统一要求，应按所调用接口、账号条件和当期说明核实。不要仅凭旧教程的数字付费，也不要把一次失败自动解释为积分原因。

如果业务主要依赖价格和交易行情，可以评估另一套SDK；财务三大表、龙虎榜、北向及公告研报等需求，则需要单独保留和验证。本文不提供注册、购买或升级引导，也没有实际访问任一账户。

##### 2. 列出可以迁移的调用与保留项

| 需求 | Tushare侧的常见表达 | QuantDash侧的接口契约 | 迁移时应核对 |
| --- | --- | --- | --- |
| 复权日线 | `ts.pro_bar(adj="qfq"/"hfq")` | `klines.get(adjust="forward"/"backward")` | 日期区间、调整因子及字段单位 |
| 分钟线 | `ts.pro_bar(freq="1min")`等，权限分接口 | `klines.get(period="1m"/"5m")` | 可取周期、历史深度与访问权限 |
| 单只快照 | 以对应实时接口说明为准 | `quotes.get(symbols="600519.SH")` | 更新时间、延迟与返回字段 |
| 全A快照 | 按实际接口组织请求 | `quotes.get(universes="CN_Stock")` | 整池权限、数量和时间一致性 |
| 五档盘口 | 不按工具名称概括全部能力 | `depth.get("600519.SH")` | 盘口范围、授权及价格数量单位 |
| 财务与参考数据 | 按已有接口继续使用 | 本次行情迁移不承诺替代 | 不删除已依赖的非行情链路 |

快照刷新速度和交易所实时性不是同一个概念。历史说明中的“约3秒”不构成当前服务承诺；实际更新时间、网络延迟和账户可用范围，应通过接口文档及获准的实际请求确认。全市场一行调用，也不表示每条记录必定来自完全相同的交易时刻。

##### 3. 从一条前复权日线调用开始迁移

依赖准备只展示运行方式，真实凭证由运行环境提供。

```bash
python -m pip install tushare quantdash pandas
export TUSHARE_TOKEN='your-tushare-token'
export QUANTDASH_API_KEY='your-api-key'
```

```python
import os
import tushare as ts
from quantdash import QuantDash

# 固定历史日期范围的Tushare示例，不代表当前账号已获准调用
pro = ts.pro_api(os.environ["TUSHARE_TOKEN"])
ts_daily = ts.pro_bar(
    ts_code="600519.SH", api=pro, adj="qfq",
    start_date="20240101", end_date="20241231",
)

qd = QuantDash()
qd_daily = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
if qd_daily is None or qd_daily.empty:
    raise ValueError("没有日线记录，需要检查请求条件与覆盖范围")
if not required.issubset(qd_daily.columns):
    raise ValueError("返回字段没有满足下游契约")
qd_daily = qd_daily.sort_values("trade_date").reset_index(drop=True)
print("Tushare记录数", 0 if ts_daily is None else len(ts_daily))
print("QuantDash记录数", len(qd_daily))
print("QuantDash字段", list(qd_daily.columns))
```

两次请求并非等价的时间窗口：前者固定2024年起止日期，后者请求最近250根日线。必须先对齐日期，才能讨论共同区间中的价格差异。不能因为返回数量接近，就逐行相减后声称迁移结果一致。

示例使用 `QuantDash()` 读取环境变量；SDK支持显式Key初始化，但真实值不应硬编码进文章、日志或仓库。`600519.SH`、`000001.SZ`这类市场后缀写法可以沿用，不代表其他接口的参数和输出都无需改造。

##### 4. 补齐分钟、快照和盘口链路

```python
m5 = qd.klines.get(
    "600519.SH", period="5m", count=48,
    adjust="forward", to_dataframe=True,
)
quote = qd.quotes.get(symbols="600519.SH")
market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
depth = qd.depth.get("600519.SH")
print("分钟记录数", 0 if m5 is None else len(m5))
print("全A快照行数", 0 if market is None else len(market))
```

这些是独立能力示例，正式任务只应调用已获授权且确有需要的部分。`quotes.get`需要使用关键字参数，单只或列表用 `symbols=`，标的池用 `universes=`，两者只选一个；不能写成 `quotes.get("600519.SH")`，也不能同时混传来扩大范围。

48根5分钟线对应48个返回观察，不保证恰好是任意指定日期的完整交易日。请求发生在盘中、记录缺失或跨市场会话不同，都需要进一步核查。盘口数据也不能直接当作历史成交或保证可成交数量。

##### 5. 下游验收不能只改函数名

首先检查证券身份、日期与时区，再核对OHLC、成交量和成交额的含义。统一英文列方便适配，却不自动保证单位相同。不同数据源的复权因子、锚点和事件修订可能不同，前复权与前复权也不保证逐值相等。

对回测而言，应保存请求参数、实际数据及获取时间，避免前半段读一种口径、后半段切到另一种而未留记录。缓存键也要包含标的、周期、复权和请求窗口，不能因为代码相同就沿用旧缓存。

迁移工作量还包括异常分支、空结果、权限不足与频次限制。没有积分配置项，只能说明接入方式不同，不能推导出任意频率、任意市场和任意时间范围都可访问。本文代码只供本地验证流程参考，没有执行联网请求或比较价格输出。

##### 6. 常见问题 FAQ

**Q：1. 使用QuantDash是否还需要积累Tushare积分？**

**A：** 两者是独立的数据访问体系，示例SDK调用不传Tushare积分。能否访问所需市场、周期和数量，仍由有效凭证、账户权限与当前额度决定，不能据此承诺所有功能无条件可用。

**Q：2. 证券代码一样，迁移是否接近零改动？**

**A：** 标的写法一致可以减少一部分映射，但日期窗口、字段单位、异常处理、缓存和下游校验都需要检查。先迁移单只日线，再扩大到分钟与全市场，更容易定位差异。

**Q：3. 两家的复权价格必须完全相等吗？**

**A：** 不应预设这个结论。先确认共同日期与复权定义，再解释剩余差别；研究应做到单源自洽、数据版本可追溯，而不是强行把不同来源凑成一致。

**Q：4. 全市场快照是否一定包含在某个免费额度里？**

**A：** 当前权限与计费政策未在此核验。整池查询与单只查询的用量不同，应按实际账户和官方说明确认，不沿用旧套餐名称或免费承诺。

##### 7. 小结

行情迁移的目标是建立可验证的新契约，而不是用一个新包名绕过所有限制。明确受限能力、保留非行情数据分工，再逐项验证接口、时间和价格口径，才能判断迁移是否真正满足业务需要。

##### 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第50行｜如何用 Python 计算 BBI 多空指标？

标题：用 pandas 计算 BBI：四均线合成、预热与真实穿越判断

摘要：完整计算3/6/12/24期BBI，区分预热、相等与上下方，修正首次有效值的伪穿越，并提供五标的批量观察与隐含权重解释。

正文：

**一句话回答：** BBI是3、6、12、24期简单均线的等权平均，用同口径日线即可计算；判断收盘位于BBI上方、下方或相等之前，应先排除尚未预热的NaN，穿越则必须比较连续两根有效观察，不能把首次有效值误记为信号。

##### 1. 四条均线为何要合成一条线

同时观察多条均线，会面临不同周期给出不同描述的情况。BBI（Bull and Bear Index，多空指标）把几条均线合成一个参考值，减少图表上需要比较的线条数量。这里的“多头、空头”只是价格相对指标的位置，不是一个已经验证有效的交易建议。

它的公式很简单：`BBI = (MA3 + MA6 + MA12 + MA24) / 4`。计算不依赖TA-Lib，用pandas的rolling就能完成。价格跨越除权事件时，未复权序列可能出现并非普通市场涨跌造成的断点，因此示例统一使用前复权日线，并保留实际数据版本的概念。

本文展示250根单股日线、默认四周期、穿越提取和五只股票60根日线的批量观察，没有联网运行或提供实测行情结果。

##### 2. 获取并检查日线

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def prepare(frame):
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("日线为空或缺少交易日期、收盘价")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("存在重复交易日期")
    k["close"] = pd.to_numeric(k["close"], errors="coerce")
    bad = ~np.isfinite(k["close"]) | (k["close"] <= 0)
    k.loc[bad, "close"] = np.nan
    return k


qd = QuantDash()
df = prepare(qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
))
```

日期排序要求输入采用统一、可排序的格式；混合格式需先按契约解析。无效价格保留为缺失，不用上一根价格填补虚构观察。前复权也不意味着历史序列不会随着后续事件或修订变化，严谨复现仍需保存数据快照。

##### 3. 计算BBI并保留未知与相等状态

```python
def bbi(close: pd.Series, windows=(3, 6, 12, 24)) -> pd.Series:
    if not windows or any(not isinstance(w, int) or isinstance(w, bool) or w < 1 for w in windows):
        raise ValueError("均线周期必须为正整数")
    averages = [close.rolling(w, min_periods=w).mean() for w in windows]
    return sum(averages) / len(averages)


df["BBI"] = bbi(df["close"])
df["pos"] = "未就绪"
valid = df[["close", "BBI"]].notna().all(axis=1)
difference = df["close"] - df["BBI"]
df.loc[valid & difference.gt(0), "pos"] = "上方"
df.loc[valid & difference.lt(0), "pos"] = "下方"
df.loc[valid & difference.eq(0), "pos"] = "相等"
print(df[["trade_date", "close", "BBI", "pos"]].tail(5).to_string(index=False))
```

直接把 `close > BBI` 的False映射成空头，会把NaN预热期和价格恰好相等都归到空头。四状态写法让这些情况保持清楚，不把“还算不出指标”包装成市场方向。

| 参数或字段 | 本例值/定义 | 使用限制 |
| --- | --- | --- |
| `windows` | `(3,6,12,24)` | 默认四条简单均线 |
| `BBI` | 四条均线等权平均 | 不是四种独立证据的投票 |
| 收盘大于BBI | 价格在参考线上方 | 可描述偏多位置，不保证后续上涨 |
| 收盘小于BBI | 价格在参考线下方 | 可描述偏弱位置，不等同于做空信号 |
| 收盘相等 | 差值为0 | 单独保留，避免混入方向 |
| 预热不足 | NaN | 不参与信号或筛选 |

最长周期为24，在无缺失情况下第24根观察首次有完整BBI；穿越判断还需要前一根有效值，因此最早要25根。请求不少于30根只是留有余量，并不能保证中间缺失之后指标仍然有效。

##### 4. 只比较两根有效值来判断穿越

```python
pair_valid = valid & valid.shift(1, fill_value=False)
previous = difference.shift(1)
df["cross_up"] = pair_valid & previous.le(0) & difference.gt(0)
df["cross_down"] = pair_valid & previous.ge(0) & difference.lt(0)
signals = df.loc[df["cross_up"] | df["cross_down"],
                 ["trade_date", "close", "BBI", "pos", "cross_up", "cross_down"]]
print(signals.tail(5).to_string(index=False))
```

本例把“上一根等于或低于、这一根高于”定义为上穿，下穿对称处理。若研究采用连续两根严格异号的定义，也应显式写出来，不要让相等状态的处理隐藏在字符串比较里。单纯检查 `pos.ne(pos.shift())` 会把未就绪到有效的变化也记录为事件。

收盘才知道的穿越，不能回填到同一天开盘交易。这里仅输出观察信号，没有回测、订单或收益曲线。若要研究交易效果，还要独立处理执行时点、费用和不可成交条件。

##### 5. 批量观察五只股票是否位于线上方

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(
    codes, period="1d", count=60,
    adjust="forward", to_dataframe=True,
)
bull, skipped = [], []
for symbol in codes:
    try:
        k = prepare(data.get(symbol))
        line = bbi(k["close"])
        if len(line) == 0 or pd.isna(line.iloc[-1]) or pd.isna(k["close"].iloc[-1]):
            skipped.append((symbol, "样本或有效窗口不足"))
        elif k["close"].iloc[-1] > line.iloc[-1]:
            bull.append(symbol)
    except (ValueError, TypeError, KeyError):
        skipped.append((symbol, "返回为空或结构异常"))
print("当前位于BBI上方的候选", bull)
print("跳过记录", skipped)
```

五只股票的列表只是批量示例，不是已经完成的全市场扫描。扩展时应确认标的范围、同一观察日期、批量返回结构与权限，并保存缺失标的，不要把部分成功当作整池完整。

##### 6. 参数和权重应怎样理解

四条均线在公式里的权重都是四分之一，但它们的历史窗口相互重叠。最近几根收盘同时进入四条均线，较早的收盘可能只进入24期线，因此每日价格的隐含权重并不相等；不能把这一现象解释为某条均线因为波动更大就获得了更高公式权重。

例如最近3根每根的系数为 `(1/3+1/6+1/12+1/24)/4 = 5/32`，而最早一段只进入24期线的每根系数为 `1/96`。这说明它为什么仍会对近期价格变化敏感，不证明它一定比任意单均线更稳健或噪声更小。

可用 `(3,6,9,18)` 等更短组合研究灵敏度，但这已经不同于默认BBI。跨平台对照须统一周期、均线类型和复权。震荡区间仍可能反复穿越，ADX等过滤也需要单独验证，不能为得到漂亮结果不断叠加规则。

##### 7. 常见问题 FAQ

**Q：1. BBI相对单条均线的主要价值是什么？**

**A：** 它以一个价格尺度汇总几个窗口，方便观察价格与综合参考线的关系。是否改善噪声或交易结果，需要具体样本比较，不能从合成公式直接得出优势保证。

**Q：2. 默认3/6/12/24能改吗？**

**A：** 可以更改，但应记录参数并重新计算全段。更短或更长的组合会改变响应速度，与默认数值不再是同一口径，研究后不要只报告最佳参数。

**Q：3. 开头为什么没有指标数值？**

**A：** 24期均线尚未具备完整观察窗口，前23根自然为NaN；中途缺失也会使相关窗口失效。缺失不是空头，首次有效也不应自动成为穿越。

**Q：4. 这段单只或批量计算是否需要某种套餐？**

**A：** 本地rolling运算不访问服务，取数能否执行取决于实际账户权限与额度。本文没有核实当前免费范围或套餐门槛，不据历史说明作费用承诺。

##### 8. 小结

BBI的难点不在四条均线相加，而在预热、相等、缺失与穿越定义。先让这些状态可区分，再讨论价格相对位置，才能避免把数据边界误读成市场信号。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第68行｜Tushare 积分不够用怎么办？注册即用的替代方案

标题：Tushare积分不够，是继续补权限，还是拆开行情与财务数据？

摘要：把积分问题拆成真实数据需求，比较行情迁移与财务分工，并用日线、分钟、单只和整池快照代码核对时间、口径与权限。

正文：

**一句话回答：** 先把实际需要的数据列出来，再判断权限缺口；价格行情可以评估QuantDash的另一套访问契约，财务和参考数据仍按已验证的来源维护，但任何迁移都要核对日期、复权、单位和实际授权，不能把“没有积分参数”理解成没有限制。

##### 1. 积分提示没有直接回答你的研究需求

假设你只想做一个日线回测，报错却让你开始比较更高权限；另一份脚本可能真正缺的是分钟数据，或实时快照。它们不是同一个问题，也不一定由相同的积分条件控制。首先应该保存接口名和脱敏后的错误类别，分辨权限不足、参数不合适与频次限制。

历史教程里出现过约2000积分的复权门槛，以及5000积分或单独权限等说法。这些可以帮助理解当时遇到的限制，不能替代今天对具体接口的核查。本文没有验证当前积分规则，也不建议根据这些历史数字作购买决定。

更有价值的问题是：你需要的是价格与交易数据，还是财务、龙虎榜、北向、公告研报等其他材料？把两类需求拆开，才能知道换一套行情接口之后，哪些事情变简单，哪些仍需原有工具。

##### 2. 可以换的是行情链路，不是完整业务清单

| 任务 | 接入QuantDash时对应的方法 | 仍要确认的条件 |
| --- | --- | --- |
| 前后复权日线 | `klines.get(adjust="forward"/"backward")` | 时间范围、复权锚点和数据版本 |
| 分钟观察 | `klines.get(period="1m"/"5m")` | 支持周期、记录深度与账户权限 |
| 单只行情快照 | `quotes.get(symbols="600519.SH")` | 字段、更新时间与延迟口径 |
| 全A股票快照 | `quotes.get(universes="CN_Stock")` | 整池访问权限及实际样本数 |
| 五档盘口 | `depth.get("600519.SH")` | 价格/数量单位和盘口覆盖 |
| 财务三表、龙虎榜等 | 不据行情接口推定能够替代 | 保留对应Tushare或其他已验证来源 |

Tushare日线常见写法是 `ts.pro_bar(adj="qfq"/"hfq")`，分钟示例可能使用 `freq="1min"`，具体能力仍按该接口规定核实。不能简单用“实时有限”“盘口没有”概括一套工具的全部当前能力。

快照调用便利，不等于交易所级实时承诺。材料中的“约3秒刷新”应看作有条件的历史描述，不作为所有市场、时段和账号的保证。整池一次返回，也不自动意味着每只证券都有同样的新鲜度。

##### 3. 从同一只股票开始，先看时间窗口

下面保留两个访问方式，但有意把它们的窗口差异写清楚。Tushare示例指定2024年，QuantDash例子请求最近250根；这些结果不能直接按行号比较。

```bash
python -m pip install quantdash tushare pandas
export QUANTDASH_API_KEY='your-api-key'
export TUSHARE_TOKEN='your-tushare-token'
```

```python
import os
import tushare as ts
from quantdash import QuantDash

client = ts.pro_api(os.environ["TUSHARE_TOKEN"])
history = ts.pro_bar(
    ts_code="600519.SH", api=client, adj="qfq",
    start_date="20240101", end_date="20241231",
)
qd = QuantDash()
recent = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
if recent is None or recent.empty:
    raise ValueError("当前请求没有返回日线")
fields = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
if not fields.issubset(recent.columns):
    raise ValueError("缺少日线约定字段")
recent = recent.sort_values("trade_date").reset_index(drop=True)
print("固定历史窗口记录数", 0 if history is None else len(history))
print("最近观察窗口记录数", len(recent))
print("待核对字段", list(recent.columns))
```

`600519.SH`、`000001.SZ`等带市场后缀的形式可以复用；这只是标识层相近，不能推出迁移无需其他改造。两份数据相差多少，首先要在共同交易日、同一单位、同一复权定义下再问。

环境变量中的值是占位示例。真正运行时应由自己的安全配置提供凭证，不把Key发给代码生成器或写入版本库。需要显式初始化时可使用SDK的 `api_key` 参数，但同样应从运行时读取真实值。

##### 4. 分钟、快照与盘口要分别验收

```python
five_minute = qd.klines.get(
    "600519.SH", period="5m", count=48,
    adjust="forward", to_dataframe=True,
)
single_quote = qd.quotes.get(symbols="600519.SH")
all_stock_quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
five_levels = qd.depth.get("600519.SH")
print("5分钟记录数", 0 if five_minute is None else len(five_minute))
print("全A返回行数", 0 if all_stock_quotes is None else len(all_stock_quotes))
```

这些调用是独立示例，实际任务应只启用有权限、确有用途的部分。48根5分钟线并不是“固定某天完整日内数据”的同义词；需要结合请求时刻、交易会话和实际日期检查，不能凭数量代替日期。

快照接口的关键字也应固定：按单只或列表查就用 `symbols=`，按标的池查就用 `universes=`，不可同时提供。将证券代码作为位置参数传给 `quotes.get`，与这里的SDK契约不符。盘口五档展示的是特定时间的报价，不应被解释成历史成交明细或保证能够成交的数量。

##### 5. 真正容易遗漏的迁移成本

第一类是字段与单位。英文 `volume`看起来统一，仍要确认它是手、股还是其他口径；时间字段也需要核对时区和含义。第二类是复权，因子和锚点不一致会使同一只股票的历史价格不同，应该保留数据快照而非强求逐值相同。

第三类是异常和恢复策略。空结果、鉴权失败、访问频率及服务故障需要有明确状态，不能在切换包名之后一律返回空表。第四类是缓存，标的相同而周期、复权或时间范围不同，不能命中同一个旧文件。

所以，“行情走一套接口、财务留在另一套接口”可以是一种职责分工，但应通过最小案例证明它对自己的任务有用。本文没有取回任何实时价格，也没有进行接口成功率或性能比较。

##### 6. 常见问题 FAQ

**Q：1. 不用Tushare积分，是否代表这些行情都可以随意访问？**

**A：** 不能这样推导。SDK调用不使用Tushare积分，但仍需有效Key，以及对应市场、数量、周期和频次权限。这是授权方式不同，不是没有授权要求。

**Q：2. 迁移时最先应该改什么？**

**A：** 先选一条最小日线链路，明确输入标的、日期范围、复权和下游字段，再替换取数调用。不要同时改策略、窗口和数据源，否则结果变化难以归因。

**Q：3. 换源之后，前复权结果不一样是否就说明失败？**

**A：** 先看比较是否处于同一日期与口径。不同因子处理可能造成差异，目标是解释差异、保持计算自洽和可追溯，而不是不加分析地挑一组数字作为唯一标准。

**Q：4. 全市场快照的费用应该怎样判断？**

**A：** 依据实际账号的现行权限和用量规则核查。整池通常比单只请求涉及更多数据，但本文没有核实当期免费额度或套餐，不能给出固定成本承诺。

##### 7. 小结

遇到权限门槛时，先整理需求比直接换库更重要。明确行情与非行情的分工，再验证每个接口返回的时间、单位、价格和错误，才能让迁移成为一次可控的工程调整。

##### 8. 参考

- QuantDash Python SDK 文档：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

### 第2篇 · 15:00

<!-- article:2026-12-09_1500_A_csdn -->
#### CSDN

来源：Sheet2 第75行｜如何用 Python 做 MACD 金叉全市场选股？

标题：MACD零轴上金叉扫描：300只样本、批量日线与收盘时点校验

摘要：完整实现CN_Stock前300只的12/26/9 MACD零轴上金叉扫描，保留120根与40根门槛，核验目标收盘日并记录缺项和历史候选边界。

正文：

**一句话回答：** 先取得CN_Stock证券清单，再批量读取120根前复权日线，筛选相邻两根DIF/DEA刚发生上穿且当前DIF>0的标的；必须明确已收盘交易日、样本范围和缺项，不能把前300只演示写成已经完成全市场选股。

##### 1. 把筛选条件写成可复核的布尔表达式

本例的条件只有两个：上一根DIF不高于DEA、当前根DIF高于DEA；以及当前DIF大于0。前者表示一次向上交叉，后者表示快EMA高于慢EMA。它们不是“价格一定进入上升趋势”或“信号一定更可靠”的证明。

手动翻看全市场难以稳定复现，所以把清单、取数、指标和筛选分开保存。批量接口可以减少重复调用代码，但相对循环的速度取决于数据规模、并发、缓存和服务条件，本文没有实际测量，不声称快一个量级。

下面保留12/26/9、120根、最低40根、前300只及历史5个候选的示例信息。实际代码未执行，不产生今天的选股结论。

##### 2. 获取清单，显式限定演示范围

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if quotes is None or quotes.empty or "symbol" not in quotes.columns:
    raise ValueError("没有可核查的股票清单")
if quotes.symbol.isna().any() or quotes.symbol.duplicated().any():
    raise ValueError("清单存在缺失或重复证券")
symbols = quotes["symbol"].astype(str).head(300).tolist()
data = qd.klines.batch(symbols, period="1d", count=120,
                       adjust="forward", to_dataframe=True)
print("清单记录数", len(quotes), "本次请求标的数", len(symbols))
```

前300只取决于本次返回顺序，不是随机样本，更不是所有A股。历史“5000多只”的描述不应成为固定清单数量。若用于历史回测，今天的CN_Stock清单也不是历史时点的成分股集合，须另外处理退市与幸存者偏差。

##### 3. 实现DIF与DEA，说明EMA初始化

```python
def macd(close, fast=12, slow=26, signal=9):
    if not 0 < fast < slow or signal < 1:
        raise ValueError("MACD参数不合法")
    fast_line = close.ewm(span=fast, adjust=False, min_periods=fast).mean()
    slow_line = close.ewm(span=slow, adjust=False, min_periods=slow).mean()
    dif = fast_line - slow_line
    dea = dif.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return dif, dea
```

`adjust=False`使用递归形式，不保证与所有行情软件逐点一致；首值、预热和缺失规则仍需统一。120根和40根下限是本例的观察设置，不是EMA已经完全收敛的数学证明。较长历史可能改变窗口起点附近的数值，接近交叉边界时尤其需要关注。

| 项目 | 本例约定 | 应核验什么 |
| --- | --- | --- |
| 证券范围 | CN_Stock返回清单前300只 | 清单日期、顺序与覆盖 |
| 日线 | 120根、forward | 真实日期、复权和缺失 |
| 参数 | fast/slow/signal=12/26/9 | EMA种子与预热一致 |
| 金叉 | DIF前值≤DEA前值，当前> | 两根都有效且已经结束 |
| 零轴过滤 | 当前DIF>0 | 是均值关系，非收益保证 |
| 最低记录 | 40根 | 只是跳过过短样本 |

##### 4. 先确认目标日已收盘，再扫描交叉

示例日期沿用历史演示标签，实际运行必须由调用者确认目标交易日已经收盘。接口没有在这里被赋予一个猜测的交易日历方法。

```python
def screen(mapping, requested, closed_trade_date):
    pd.to_datetime(closed_trade_date, format="%Y-%m-%d", errors="raise")
    hits, skipped = [], []
    for symbol in requested:
        k = mapping.get(symbol)
        required = {"trade_date", "close"}
        if k is None or k.empty or not required.issubset(k.columns):
            skipped.append((symbol, "日线缺失或字段不足"))
            continue
        k = k.copy()
        k["trade_date"] = k["trade_date"].astype(str)
        k = k.sort_values("trade_date").reset_index(drop=True)
        if k.trade_date.duplicated().any():
            skipped.append((symbol, "日期重复"))
            continue
        k = k.loc[k.trade_date <= closed_trade_date].reset_index(drop=True)
        if len(k) < 40 or k.trade_date.iloc[-1] != closed_trade_date:
            skipped.append((symbol, "样本不足或目标日未返回"))
            continue
        close = pd.to_numeric(k["close"], errors="coerce")
        if not np.isfinite(close).all() or (close <= 0).any():
            skipped.append((symbol, "价格无效，不自动填补"))
            continue
        dif, dea = macd(close)
        if pd.concat([dif, dea], axis=1).tail(2).isna().any().any():
            skipped.append((symbol, "有效预热不足"))
            continue
        golden = dif.iloc[-2] <= dea.iloc[-2] and dif.iloc[-1] > dea.iloc[-1]
        above_zero = dif.iloc[-1] > 0
        if golden and above_zero:
            hits.append({"symbol": symbol, "trade_date": closed_trade_date,
                         "DIF": float(dif.iloc[-1]), "DEA": float(dea.iloc[-1])})
    return hits, skipped


TARGET_CLOSED_DATE = "2026-10-09"  # 日期示例，运行前核实并换成实际已收盘交易日
hits, skipped = screen(data, symbols, TARGET_CLOSED_DATE)
print("零轴上金叉候选数", len(hits), "前8条", hits[:8])
print("缺项及跳过原因", skipped)
```

最近120根不保证覆盖目标日前120根。把一个较早目标日从最近窗口里切出来后，可用预热可能不足，应如实跳过，不能把这段代码当作任意历史区间下载器。目标日匹配也不能自动证明收盘完成，收盘确认是调用前提。

若将筛选结果用于交易回测，收盘后的信号应安排在之后的可执行时点，例如下一开盘；不能将它回填到同一天更早的价格。

##### 5. 全市场扩展需要分块与缺项管理

```python
def fetch_in_chunks(client, requested, chunk_size=200):
    if chunk_size < 1:
        raise ValueError("分块大小必须为正")
    collected = {}
    for start in range(0, len(requested), chunk_size):
        block = requested[start:start + chunk_size]
        result = client.klines.batch(block, period="1d", count=120,
                                      adjust="forward", to_dataframe=True)
        if not isinstance(result, dict):
            raise TypeError("批量结果不符合分标的DataFrame契约")
        for symbol in block:
            if symbol in result:
                collected[symbol] = result[symbol]
    return collected
```

扩展时可评估每块200至500个标的，但实际规模应服从权限和频次；上述函数遇到调用异常会停止，不无限重试，也不把失败块当成空股票池。返回后仍用完整请求清单核对缺失，不能只遍历成功字典。

一份标注2026-10-09的历史演示记录，在前300只中得到5个候选：600351.SH、603686.SH、600977.SH、300018.SZ、601018.SH。这是历史案例，不是本文新计算结果，也不能保证目前再次调用仍得到这5只。历史SDK标记0.1.4不作为QuantDash当前安装版本依据。

##### 6. 常见问题 FAQ

**Q：1. 为什么还要要求DIF在零轴上？**

**A：** 它把候选限定为快EMA高于慢EMA时出现的交叉。去掉条件可能增加候选，但不能仅凭数量推断质量；是否改善研究结果，需要相同样本和成本下验证。

**Q：2. 能把300只扩展为整个A股池吗？**

**A：** 可在实际授权允许时使用完整清单并分块取数，同时核对缺项、日期和频率。全市场数量随时间变化，当前股票池也不能直接用于无偏的历史回测。

**Q：3. 整池和批量取数的权限怎样确认？**

**A：** 按当前账户对universes、批量、市场和数量的授权核查。本文未验证免费范围或套餐条件，单只验证与整池规模也不应混为一谈。

##### 7. 小结

MACD扫描需要保留范围、日期、指标定义和缺项记录。把“当前发生上穿”和“DIF为正”写清楚，再说明数据在何时已经可知，才能让候选列表成为可追溯的研究输出。

##### 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第54行｜如何把 A 股行情高效存成 Parquet/Feather？

标题：行情长表怎样存成Parquet和Feather：类型、列裁剪与分区边界

摘要：完整展示五标的250根日线长表、Parquet/Feather读写、列裁剪和分区过滤，保留历史体积对照并明确类型兼容、幂等更新和小文件边界。

正文：

**一句话回答：** 将批量日线整理为带明确字段类型的长表后，可用pyarrow写入Parquet或Feather；它们能保存结构化类型并支持按列读取，但空间与速度取决于数据和引擎，分区目录也不会自动提供幂等增量或事务保证。

##### 1. 先区分格式问题与数据质量问题

CSV便于交换和人工检查，但文件本身不携带完整的pandas类型契约。读回时可能重新推断数字、日期和字符串，前导零、精度或缺失表示都需要明确指定。不能说所有CSV字段都会变成字符串，也不能说Parquet永远原样保存所有Python对象类型。

Parquet采用列式存储并支持压缩，Feather适合Arrow兼容表的交换和中间结果。选择格式之前，仍应验证字段、缺失、证券身份和时间范围；文件格式不会修正错误行情。

本文保留五只股票各250根前复权日线、snappy压缩、单文件读写和分区过滤示例。没有实际取数、写文件或测速。

##### 2. 批量读取并检查每个标的

```bash
python -m pip install quantdash pandas pyarrow
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(codes, period="1d", count=250,
                       adjust="forward", to_dataframe=True)
required = {"trade_date", "timestamp", "open", "high", "low", "close", "volume", "amount"}
parts = []
for symbol in codes:
    frame = data.get(symbol)
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("批量缺项，不写入完整快照：" + symbol)
    frame = frame.copy()
    if "symbol" in frame and not frame.symbol.astype(str).eq(symbol).all():
        raise ValueError("返回证券身份与请求不符")
    frame["symbol"] = symbol
    parts.append(frame)
big = pd.concat(parts, ignore_index=True)
big["symbol"] = big["symbol"].astype("string")
big["trade_date"] = pd.to_datetime(big["trade_date"], errors="raise").dt.strftime("%Y-%m-%d").astype("string")
ts = pd.to_numeric(big["timestamp"], errors="raise")
if ts.isna().any() or ts.mod(1).ne(0).any():
    raise ValueError("时间戳必须是完整毫秒整数")
big["timestamp"] = ts.astype("int64")
for field in ["open", "high", "low", "close", "volume", "amount"]:
    big[field] = pd.to_numeric(big[field], errors="raise")
if big[["symbol", "trade_date"]].duplicated().any():
    raise ValueError("重复证券交易日，需要先确定修订处理规则")
big = big.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
print(big.shape, list(big.columns))
print(big.groupby("symbol").size().to_dict())
```

只有每只都返回250根时才有1250行，不能预先把请求数量当成实际行数。这里遇到缺少标的就停止，不把一部分成功结果冒充完整五标的快照。更细的价格范围、缺失和单位检查仍应在写入前补齐。

##### 3. 单文件写入与按列读取

```python
big.to_parquet("klines.parquet", engine="pyarrow", compression="snappy")
big.to_feather("klines.feather")

parquet_back = pd.read_parquet("klines.parquet", engine="pyarrow")
feather_back = pd.read_feather("klines.feather")
print("Parquet读回类型", parquet_back.dtypes.astype(str).to_dict())
print("Feather读回行数", len(feather_back))

few_columns = pd.read_parquet("klines.parquet", columns=["symbol", "trade_date", "close"])
print(few_columns.head())
```

pyarrow可用于两种格式，fastparquet是Parquet的另一种引擎选择，不是Feather的通用替代。写入前统一object和StringDtype有助于减少歧义，读回仍应核对schema、空值和关键字段。不同pandas/Arrow版本、分区字典类型和不兼容对象列都可能影响具体dtype表现。

按列读取可以减少不需要的列进入内存，但实际磁盘读取、解码开销和行组组织会影响收益。不能仅凭文件更小就宣布一定更快。

##### 4. 怎样理解历史体积对照

一组五只×250日、约1250行的历史记录给出如下近似值；它不是本文在当前机器上的新测量。

| 格式 | 历史体积示例 | 特点与适用条件 |
| --- | --- | --- |
| CSV | 约187 KB | 通用文本，类型需读取方明确约定，便于交换 |
| Parquet | 约71 KB | 列式和压缩，适合按列及分区读取 |
| Feather | 约98 KB | Arrow表交换和中间缓存，性能需具体测量 |

71/187约为38%，可以理解为该样本接近“三分之一”的粗略描述，不能当作所有行情数据固定压缩率。字段数量、字符串重复度、压缩选项和文件规模都会改变结果。

小文件可能因引擎初始化和编解码开销而不比CSV快。Feather也没有在所有负载下都最快的保证；应同时记录数据规模、类型、机器、缓存状态及引擎版本，再比较读写任务。

##### 5. 按标的分区与过滤读取

```python
from pathlib import Path
import json

folder = Path("klines_ds")
if folder.exists():
    raise FileExistsError("示例要求写入新的快照目录，不覆盖已有数据集")
big.to_parquet(folder, engine="pyarrow", partition_cols=["symbol"], compression="snappy")
one = pd.read_parquet(folder, engine="pyarrow",
                       filters=[("symbol", "==", "600519.SH")],
                       columns=["symbol", "trade_date", "close"])
print("单标的实际行数", len(one))
manifest = {"period": "1d", "adjust": "forward", "requested_count": 250,
            "symbols": codes, "rows": len(big),
            "dtypes_before_write": big.dtypes.astype(str).to_dict()}
(folder / "_snapshot_metadata.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
)
```

元数据文件以下划线开头，使用默认Arrow目录发现规则时会被忽略，不被误当作Parquet分片。分区列通常以目录路径编码，具体数据文件中可不再重复保存；读取数据集时由目录还原，类型可能表现为字典或分类形式。不要按毫秒时间戳这种高基数字段切出海量微小目录和文件。

| 组织方式 | 优点 | 需要承担的管理工作 |
| --- | --- | --- |
| 单文件Parquet | 简单，适合较小快照 | 替换、备份与版本留存 |
| 按symbol分区 | 标的范围过滤更方便 | 标的数量与小文件控制 |
| 按trade_date分区 | 按日期读取与分批处理方便 | 每日写入、迟到数据和修订规则 |

##### 6. 分区不是增量入库的自动答案

向同一路径再次调用to_parquet，不等于自动追加、去重或幂等合并。增量逻辑需要自己定义键和覆盖策略，例如在明确的period、adjust数据集中，以symbol和trade_date识别一根日线，并处理服务端历史修订。

还需要考虑同一分区重复写、部分写失败、并发写入和读者看到的版本。示例只演示一次新快照，不宣称实现事务或全市场完整本地库。分钟数据若与日线混存，键还需包含精确时间，不能继续只按日期去重。

格式选择也不影响行情授权。写入本地文件是本地能力，获取历史数据、批量和整池的条件仍按账户核查。不要把压缩后的文件分享范围扩大到数据许可之外。

##### 7. 常见问题 FAQ

**Q：1. Parquet与Feather怎样选择？**

**A：** 需要长期列式数据集、压缩和分区筛选时可评估Parquet；Arrow兼容中间结果可评估Feather。最终应按实际读写规模和生态兼容性选择，不凭格式名保证速度。

**Q：2. Parquet一定比CSV快吗？**

**A：** 不一定。小文件和整表读取可能由初始化开销主导，部分列与大规模数据才更可能体现优势。比较时应同时说明类型、压缩和缓存条件。

**Q：3. 全A数据能存一个文件吗？**

**A：** 技术上可按可承受规模组织，但分区可能更利于按需读取。分区数量、文件大小和更新策略需一并设计，不能仅按标的或日期切开就宣称增量问题已经解决。

**Q：4. 存储和取数是否都涉及数据服务费用？**

**A：** pandas/Arrow的本地文件操作不会发起额外行情调用，取数的权限和额度则依据实际账号。本文没有验证免费范围或当前套餐。

##### 8. 小结

高效本地存储需要明确schema、查询方式和更新边界。列式格式可以提供更合适的读写工具，但数据完整性、类型核对与幂等更新仍是流水线自己的责任。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第75行｜如何用 Python 做 MACD 金叉全市场选股？

标题：MACD金叉为什么不能只输出一个全市场名单？

摘要：围绕名单可复核性重写MACD扫描，逐步保留清单、EMA、交叉和分块代码，区分当前池与历史池、过滤条件与收益保证。

正文：

**一句话回答：** 名单只有连同股票池范围、已收盘日期、EMA定义和缺失情况一起保存才可复核；用QuantDash批量日线可以筛选DIF刚上穿DEA且DIF>0的候选，但前300只只是演示，零轴过滤也不是可靠性或收益保证。

##### 1. 先问名单是怎样得到的

“今天有几只MACD金叉”听起来很明确，实际至少隐藏了四个选择：股票池来自哪个时点，末根K线是否结束，EMA从哪里初始化，以及缺数据的股票去了哪里。只留下命中代码，后续很难解释为什么重跑结果不同。

本例关注的是一次刚发生的交叉，而不是所有DIF长期高于DEA的股票。筛选表达为前一根DIF≤DEA、当前DIF>DEA，并要求当前DIF>0。后一个条件只是快EMA高于慢EMA，不足以证明价格下一步一定上涨。

下面提供完整清单、批量日线、指标和筛选流程，不会实际访问行情，也不把历史演示包装成今天的候选名单。

##### 2. 300只样本与整个市场要分开说

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if market is None or market.empty or "symbol" not in market.columns:
    raise ValueError("没有得到股票清单")
if market.symbol.isna().any() or market.symbol.duplicated().any():
    raise ValueError("股票清单含空标识或重复项")
requested = market.symbol.astype(str).head(300).tolist()
prices = qd.klines.batch(requested, period="1d", count=120,
                         adjust="forward", to_dataframe=True)
print("整池返回条数", len(market), "演示请求数量", len(requested))
```

`.head(300)`依赖这次清单的顺序，不是抽样设计，也没有覆盖所有证券。历史所说的5000多只会随着市场和数据覆盖变化，不应作为脚本必须返回的固定数字。

如果目的是历史回测，还要解决历史股票池。今天仍在清单中的股票不等于过去所有可交易股票，不能把它回填到每个历史日期后宣称没有幸存者偏差。

##### 3. 一样叫MACD，数值仍需要同一定义

```python
def compute_macd(close, fast=12, slow=26, signal=9):
    if fast <= 0 or fast >= slow or signal <= 0:
        raise ValueError("快慢周期或信号周期不合法")
    short_ema = close.ewm(span=fast, adjust=False, min_periods=fast).mean()
    long_ema = close.ewm(span=slow, adjust=False, min_periods=slow).mean()
    difference = short_ema - long_ema
    signal_line = difference.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return difference, signal_line
```

这里的12/26/9和递归EMA是明确约定。`adjust=False`不会自动统一所有软件的起始值和缺失规则，120根也不是绝对收敛证明。最低40根用于排除特别短的样本，接近交叉边界时仍可能受窗口起点影响。

| 需要留下的条件 | 本例怎样设置 |
| --- | --- |
| 股票范围 | CN_Stock当次清单的前300只 |
| 价格输入 | 最近120根前复权日线 |
| 计算规则 | 12/26/9，递归EMA，显式预热 |
| 刚上穿 | 前一根不高于、当前高于DEA |
| 零轴条件 | 当前DIF严格大于0 |
| 数据门槛 | 至少40根，目标收盘日必须返回 |

##### 4. 已收盘日期是调用者必须确认的前提

不能只取末行就称为今天收盘信号。盘中日线可能仍在形成，某只股票也可能没有返回目标日期。以下函数要求传入已确认结束的交易日，拒绝把更早的末根冒充目标日。

```python
def select_candidates(results, symbols, closed_day):
    pd.to_datetime(closed_day, format="%Y-%m-%d", errors="raise")
    selected, incomplete = [], []
    for symbol in symbols:
        frame = results.get(symbol)
        if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
            incomplete.append((symbol, "没有完整日线字段"))
            continue
        frame = frame.copy()
        frame["trade_date"] = frame["trade_date"].astype(str)
        frame = frame.sort_values("trade_date").reset_index(drop=True)
        if frame.trade_date.duplicated().any():
            incomplete.append((symbol, "重复日期待核查"))
            continue
        frame = frame.loc[frame.trade_date <= closed_day].reset_index(drop=True)
        if len(frame) < 40 or frame.trade_date.iloc[-1] != closed_day:
            incomplete.append((symbol, "预热不足或缺少目标日"))
            continue
        close = pd.to_numeric(frame.close, errors="coerce")
        if not np.isfinite(close).all() or (close <= 0).any():
            incomplete.append((symbol, "价格无效"))
            continue
        dif, dea = compute_macd(close)
        if pd.concat([dif, dea], axis=1).tail(2).isna().any().any():
            incomplete.append((symbol, "指标尚未就绪"))
            continue
        crossed = dif.iloc[-2] <= dea.iloc[-2] and dif.iloc[-1] > dea.iloc[-1]
        if crossed and dif.iloc[-1] > 0:
            selected.append({"symbol": symbol, "trade_date": closed_day,
                             "DIF": float(dif.iloc[-1]), "DEA": float(dea.iloc[-1])})
    return selected, incomplete


CLOSED_DAY = "2026-10-09"  # 历史日期演示，实际使用前确认目标交易日已经收盘
candidates, incomplete = select_candidates(prices, requested, CLOSED_DAY)
print("命中数", len(candidates), "前8项", candidates[:8])
print("需要核对的缺项", incomplete)
```

指定较早日期时，最近120根窗口可能只保留很短的前置历史，因此函数可能返回预热不足。这并不是任意历史区间的下载方案，也不能用它复现一份未提供完整输入快照的历史名单。

交叉在收盘后才确认，交易回测就应使用之后的可执行价格，例如下一开盘。本文没有下单步骤；候选也不等于买点，不会因为过滤条件听起来合理就构成交易建议。

##### 5. 从演示扩大规模，先补齐恢复与完整性

```python
def batched_history(client, symbols, size=200):
    if size <= 0:
        raise ValueError("批次大小应为正")
    combined = {}
    for offset in range(0, len(symbols), size):
        group = symbols[offset:offset + size]
        received = client.klines.batch(group, period="1d", count=120,
                                        adjust="forward", to_dataframe=True)
        if not isinstance(received, dict):
            raise TypeError("批量结果需符合分标的表结构")
        for symbol in group:
            if symbol in received:
                combined[symbol] = received[symbol]
    return combined
```

200至500一组只是可评估的分块大小，仍须遵守实际权限、频率和服务条件。函数遇到接口异常会向上报告，不悄悄跳过整个失败批次；最后以请求清单核对缺项，不把成功字典的长度当成全市场完整性。

批量方式未在本文做速度测试，不能承诺比循环快十倍。一次清单查询和批量请求省的是部分组织代码，返回质量与重试状态仍须管理。

一份标注2026-10-09的历史演示，在前300只样本得到5个候选：600351.SH、603686.SH、600977.SH、300018.SZ、601018.SH。它不代表本文新运行结果，更不代表这些股票现在仍满足条件。历史SDK号0.1.4只属于当时记录，不作为本例安装版本要求。

##### 6. 常见问题 FAQ

**Q：1. 零轴上金叉为什么常被单独筛出来？**

**A：** 它将交叉限定在快EMA高于慢EMA时，便于研究一种明确状态。是否比零轴下更可靠，需要控制样本与成本后验证，不能仅用“上涨中回踩”这一叙述代替检验。

**Q：2. 真正扫完整个A股池，需要改变哪些部分？**

**A：** 将范围换成完整有效清单，并按授权和负载分块；记录每只股票的日期、预热与缺失情况。若做历史研究，还需额外准备当时的股票池，而不是直接使用今天的清单。

**Q：3. 是否能保证整池与批量请求免费？**

**A：** 本文没有核验当前权限或收费范围。应按账户对市场、数量和频率的实际授权处理，不能由单只调用成功推定整池同样可用。

##### 7. 小结

一个可复核的MACD名单，需要连同股票池、收盘日、EMA约定和缺项一起交付。把这些条件保留，比输出更多股票代码更能帮助后续解释和验证。

##### 8. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-09_1300_B_csdn -->
#### CSDN

来源：Sheet2 第69行｜一个接口取 A 股+美股+港股：多市场数据方案对比

标题：一套SDK读取A股、美股和港股：统一接口后仍要处理什么

摘要：比较多源组合与统一三市场行情契约，完整保留三只120日线和快照代码，解释长表合并、amount不可用、权限和交易日时点。

正文：

**一句话回答：** QuantDash可按统一的代码后缀及klines、quotes契约组织三市场行情，减少取数适配；字段同名并不代表单位、交易日、复权和信息时点相同，美港股amount缺失能力与整池权限仍需单独处理。

##### 1. 多市场维护成本来自多个层次

A股接AkShare或baostock，美股接yfinance，港股再用另一套入口，通常意味着分别维护依赖、参数、错误分支和字段映射。某一个接口发生变化，就需要重新检查那条链路。不过，不能据此推断多源方案一定不稳定，或单一SDK能够消除全部故障。

更难的一层是语义：相同的“2026-09-21”可能对应不同交易所的本地交易日，收盘时间也不相同。把列名改成英文，只解决了结构问题，不能自动建立跨市场可交易的同步样本。

本文保留三只证券各120根前复权日线和美港单只快照示例，重点说明统一数据入口的收益与剩余边界，没有实际取数或测量维护成本。

##### 2. 先对照接入层，再看数据层

| 比较维度 | 多源组合 | 统一SDK方案 |
| --- | --- | --- |
| 依赖维护 | 多个包各自更新、验证 | 集中维护一个SDK版本，但仍需回归 |
| 标的形式 | 具体工具有各自规则 | 示例统一为`600519.SH / AAPL.US / 00700.HK` |
| 列结构 | 按接口分别映射 | 以统一英文字段作为检查契约 |
| 复权 | 对照各源的因子和定义 | 使用统一adjust参数，数值语义仍要核对 |
| 鉴权与故障 | 多套访问及恢复规则 | 集中处理Key、错误与重试，不免除服务故障 |
| 维护成本 | 取决于接口和业务复杂度 | 有机会减少接入胶水代码，不保证零维护 |

同一套函数签名可以提高复用程度，但不应以“商业API”推导任何上游实现、可用率或性能保证。选型时仍需看实际市场覆盖、账户条件和数据质量。

##### 3. 三市场日线使用相同参数

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
a = qd.klines.get(
    "600519.SH", period="1d", count=120,
    adjust="forward", to_dataframe=True,
)
us = qd.klines.get(
    "AAPL.US", period="1d", count=120,
    adjust="forward", to_dataframe=True,
)
hk = qd.klines.get(
    "00700.HK", period="1d", count=120,
    adjust="forward", to_dataframe=True,
)
```

预期返回字段为 `symbol/name/timestamp/trade_date/trade_time/open/high/low/close/volume/amount`。应验证所需列和数据类型，不把空结果直接拼入研究面板。

```python
frames = {"CN": a, "US": us, "HK": hk}
required = {"symbol", "timestamp", "trade_date", "trade_time",
            "open", "high", "low", "close", "volume", "amount"}
parts = []
for market, frame in frames.items():
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError(f"{market}缺少所需日线记录或字段")
    k = frame.copy()
    if k[["symbol", "trade_date"]].duplicated().any():
        raise ValueError(f"{market}存在重复证券交易日")
    k["timestamp"] = pd.to_numeric(k["timestamp"], errors="raise")
    k = k.sort_values("timestamp").reset_index(drop=True)
    k["market"] = market
    parts.append(k)
long_table = pd.concat(parts, ignore_index=True)
print(long_table[["market", "symbol", "trade_date", "close", "amount"]].tail(6))
```

`concat(..., ignore_index=True)`得到的是纵向长表，不是已经同步好的宽表。需要宽表时，应先定义索引代表本地日期还是绝对时刻，再检查唯一性后pivot；不能用相同的行号把三地第120根记录强行配成一行。

##### 4. 快照的标的范围与访问权限分开核对

```python
us_spot = qd.quotes.get(symbols="AAPL.US", to_dataframe=True)
hk_spot = qd.quotes.get(symbols="00700.HK", to_dataframe=True)
cn_spot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
```

单只快照用 `symbols=`，整池用 `universes=`，不要混传。本例A股整池标识为 `CN_Stock`；美股、港股的 `US_Stock / HK_Stock`是不同的整池请求范围，不能因为单只访问成功，就推定整池同样获准。

是否能访问特定整池、更新频率和返回数量，应按当前账户及官方说明检查。本文不沿用历史套餐名称，也不保证单只访问对所有账号均无额外限制。接口返回拒绝时，保存真实权限错误，而不是删掉缺失市场后继续宣称三市场完整。

##### 5. amount、volume和价格不能混成同一量纲

提供的三市场契约中，A股日线有成交额，部分美股、港股K线的 `amount`以0.0表示没有相应成交额数据。这种零值不能解释为该证券没有交易，也不能直接用它计算成交均价或资金流。

可以在同一证券、相同单位下使用 `volume`研究量能，但它与成交额是不同指标，不能把列名替换掉便视为等价。更不能跨币种把成交额直接相加，或把各市场的成交量常数换算一概设为A股的100。

复权参数统一也不代表每个市场的公司行动、历史锚点和数据修订完全一致。行情研究须记录实际数据版本，收益与成交价格的使用口径保持自洽。

##### 6. 日历与时区仍由研究逻辑负责

`timestamp`按毫秒Unix时间戳处理，解析时明确 `unit="ms", utc=True`。A股的可读交易时间按北京时间理解，美港字段的本地或交易所时区则按相应市场契约确认。不要把日线的日期标签当成该根收盘时刻。

跨市场比较至少要明确三个问题：哪一个市场的哪根K线在决策时已经结束；休市造成的缺失怎样表示；下一次允许执行的交易会话是什么。把美国当晚才结束的行情回填给当天A股开盘，会引入未来信息，即使两列都写着同一日期。

| 使用情境 | 更合适的判断方式 |
| --- | --- |
| 单一市场、成本约束很强 | 先验证该市场现有工具是否足够 |
| 多市场行情、希望共用适配代码 | 评估统一SDK能减少哪些映射 |
| 跨市场轮动或收益比较 | 另外建立日历、时区和可知时点模型 |
| 需要财务或另类数据 | 对这些需求另配经过验证的数据来源 |

##### 7. 常见问题 FAQ

**Q：1. 换后缀就能完成三市场研究吗？**

**A：** 取数调用可以保持相同结构，但研究层仍需处理单位、amount可用性、交易日和决策时点。统一接口不等于跨市场样本已经同步。

**Q：2. 港股、美股和A股代码怎样区分？**

**A：** 本例依次为 `00700.HK`、`AAPL.US`和 `600519.SH`；A股还涉及 `.SZ/.BJ`等后缀，应核对真实证券身份，不能仅靠补字符串猜测。

**Q：3. 能否顺便统一所有市场的财务数据？**

**A：** 本次讨论只涉及交易型行情、快照、盘口与元数据，不承诺财务或另类数据替代。应保留这些数据各自的接口和质量检查。

##### 8. 小结

统一SDK可以减少入口、字段与错误处理的重复适配，真正的跨市场研究仍依赖清晰的数据语义。保留市场身份、缺失标记和可知时间，才能让结构上的一致变成可解释的研究输入。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第51行｜AlphaFeed K 线的时间字段怎么用？（timestamp / trade_date / trade_time）

标题：K线时间字段怎样解析：毫秒时间戳、交易日与本地时间

摘要：完整解析K线毫秒时间戳、交易日和本地可读标签，给出UTC/北京时间转换、分钟核对、索引与日期切片，并纠正1970年份的错误归因。

正文：

**一句话回答：** timestamp按毫秒Unix时间戳解析并保留UTC时区，trade_date表达交易日标签，trade_time是市场约定的可读时间；先明确字段语义，再做时区转换、排序和日期筛选，不能把三者不加区分地当作同一个时刻。

##### 1. 单位与时区是两个独立问题

时间值能转换成datetime，不代表转换就正确。数值单位写错，可能得到1970年附近、极远未来或超出范围的结果；单位正确而忽略时区，则可能把同一时刻放到错误的本地交易日。

还有一类错误来自日线标签。日线的trade_time显示00:00:00，并不意味着交易所零点产生了当天收盘价。它可能只是这根日线的日期标记，不能直接用来推断收盘后何时可交易。

本文按A股日线3根、5分钟线3根展示字段与转换，再说明日期切片及跨市场边界。代码未进行联网执行，历史时间例子只是用于解释单位和时区。

##### 2. 先查看三个字段及其类型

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

##### 3. 用unit="ms"与utc=True共同解析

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

##### 4. 对A股分钟线核对可读时间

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

##### 5. 排序、索引与日期切片的完整配方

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

##### 6. 常见问题 FAQ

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

##### 7. 小结

可靠的时间处理要分别回答单位是什么、这个字段代表哪个标签或时刻、该时刻属于哪个时区。把三层语义分开，排序、切片和跨市场对齐才不会在看似合理的日期上悄悄出错。

##### 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第69行｜一个接口取 A 股+美股+港股：多市场数据方案对比

标题：A股、美股、港股都想研究，一套行情接口能省掉哪些工作？

摘要：从三市场研究的真实维护成本切入，展示统一日线和快照调用，区分字段统一与单位、市场日历、可知时间仍需单独处理。

正文：

**一句话回答：** 一套QuantDash SDK能让三个市场的取数代码、证券后缀和字段检查更集中，但不能代替对成交量单位、缺失成交额、时区与交易日历的处理；它统一的是接入方式，研究时的信息边界仍要自己定义。

##### 1. 三份行情真正难合在什么地方

三套库意味着三组参数、升级记录和错误处理，这是看得见的成本。还有一些问题不容易在第一次跑通时发现：美股的收盘信息何时能用于A股决策，港股假日怎样进入收益比较，同一个volume字段能否作同一种换算。

所以，使用AkShare、baostock、yfinance等工具组合，不应只因为库多就被否定；换成统一接口，也不能立刻宣布无需清洗。合理的评估是先问：哪些重复代码确实可以减少，哪些市场差异本来就不能消失？

以下沿用A股600519.SH、美股AAPL.US、港股00700.HK，各取120根前复权日线，并展示美港单只快照。没有实际请求行情，也不虚构不同方案的稳定性或耗时比较。

##### 2. 先让三个调用长得一样

准备好相应数据权限，通过安全的运行时配置传入Key。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
cn = qd.klines.get("600519.SH", period="1d", count=120,
                   adjust="forward", to_dataframe=True)
usa = qd.klines.get("AAPL.US", period="1d", count=120,
                    adjust="forward", to_dataframe=True)
hong_kong = qd.klines.get("00700.HK", period="1d", count=120,
                          adjust="forward", to_dataframe=True)
```

可以约定检查的字段包括 `symbol/name/timestamp/trade_date/trade_time/open/high/low/close/volume/amount`。代码后缀规则为三市场提供共同外形，不代表所有证券只需机械加后缀；仍要核实交易所和标的身份。

| 层次 | 多源组合需要维护的内容 | 统一SDK可能带来的变化 |
| --- | --- | --- |
| 依赖 | 多个包的版本和兼容性 | 将行情接入依赖集中管理 |
| 符号 | 各工具不同的标识格式 | 使用带市场后缀的共同契约 |
| 字段 | 多个接口分别映射 | 在统一英文字段上做基础检查 |
| 复权 | 不同调用和定义 | 参数形式统一，事件与数值仍需核对 |
| 鉴权和恢复 | 各源有各源的规则 | 集中处理Key、异常与重试策略 |
| 维护难度 | 取决于业务复杂度及上游变化 | 能减少部分胶水代码，不能保证零故障 |

##### 3. 合表之前，保留证券与市场身份

```python
markets = {"CN": cn, "US": usa, "HK": hong_kong}
required = {"symbol", "timestamp", "trade_date", "trade_time",
            "open", "high", "low", "close", "volume", "amount"}
normalized = []
for market_name, data in markets.items():
    if data is None or data.empty:
        raise ValueError(f"{market_name}没有返回数据")
    if not required.issubset(data.columns):
        raise ValueError(f"{market_name}字段不完整")
    block = data.copy()
    if block[["symbol", "trade_date"]].duplicated().any():
        raise ValueError(f"{market_name}存在重复日线")
    block["timestamp"] = pd.to_numeric(block["timestamp"], errors="raise")
    block = block.sort_values("timestamp")
    block["market"] = market_name
    normalized.append(block)
all_rows = pd.concat(normalized, ignore_index=True)
print(all_rows[["market", "symbol", "trade_date", "close", "volume", "amount"]].head())
```

这段concat生成长表，解决“把数据放在同一容器”的问题，没有生成已经对齐的宽表。要把每只证券变成一列，得先选择时间索引，再验证每个索引下是否只有一条记录。三个返回窗口的第1行或最后一行，不能仅因位置相同就相互比较。

尤其要避免用缺失填充掩盖休市。美国市场今天有交易，而A股是假日，这并非一个需要补出虚构成交的坏点。若业务需要携带最近已知价格，也要明确它的时间和滞后程度，不能让它假装成当日新成交。

##### 4. amount为零，不等于这只股票没成交

按这里提供的数据契约，A股有成交额，部分美股、港股K线的 `amount=0.0`表示该能力未提供。把它当作真实零交易额，会把有量有价的股票误判为停牌，或者在成交均价计算中制造异常。

可以改为研究同一证券的成交量变化，但那是在更换指标，不能把volume直接重命名成amount。不同市场、币种及证券类型的单位也不能混用，A股一手100股的换算不能自动套到全部市场。

前复权同样不是“所有市场所有事件都得到完全相同的处理”。它让调用形态统一，实际公司行动定义、锚点和修订仍应留档。要复现一次研究，保存数据本身通常比只保存一个SDK版本号更可靠。

##### 5. 单只可查，不代表整池可查

```python
apple_quote = qd.quotes.get(symbols="AAPL.US", to_dataframe=True)
tencent_quote = qd.quotes.get(symbols="00700.HK", to_dataframe=True)
cn_market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
```

这里要区分两个维度：用 `symbols=`指定证券，或者用 `universes=`指定范围，二者只取一种。A股整池示例是 `CN_Stock`；`US_Stock`、`HK_Stock`对应其他市场整池，不能由单只成功推导整池权限。

历史材料曾把某些整池请求与更高套餐联系起来。当前应以实际授权和官方现行说明为准，不承诺固定免费范围，也不引导通过更换参数扩大未获准范围。遇到拒绝或部分记录缺失，要让任务明确失败或保留缺项，不能仍然宣称三市场都已经完整。

##### 6. 跨市场研究最容易忽略的是“当时知道什么”

毫秒Unix时间戳可以先按 `unit="ms", utc=True`解析，再转换成目标展示时区。A股可读交易时间按北京时间理解；美港字段应依据各自本地或交易所约定，不把所有字符串都直接当成北京时间。

日线标签尤其容易误导。即使两地记录都写同一个日期，也不代表在同一瞬间结束。策略若在A股开盘前决策，就不能看到那之后才形成的海外收盘数据。时区转换解决表示法，交易日历和信息可知时点才决定回测是否使用了未来信息。

| 你的实际目标 | 需要额外做的工作 |
| --- | --- |
| 只研究一个市场 | 核实现有工具能否满足质量和成本约束 |
| 共用三市场取数模块 | 统一字段检查、异常分流和证券身份 |
| 做跨市场轮动 | 明确各会话结束、决策与执行时间 |
| 同时要财务与另类数据 | 单独选择并验证相应来源 |

##### 7. 常见问题 FAQ

**Q：1. 一套代码覆盖三市场，是否能直接计算可比收益？**

**A：** 还差单位、时间和样本边界。共享取数函数只是起点，比较或轮动需要明确哪根K线在当时已经结束，以及休市和缺失记录怎样处理。

**Q：2. 港股代码为什么保留前导零？**

**A：** 按接口标识使用 `00700.HK`，不要自行转成整数丢掉格式；美股示例为 `AAPL.US`，A股为 `600519.SH`。遇到不同证券类型，应查元数据或文档确认身份。

**Q：3. 统一行情接口能否替代各市场全部财务来源？**

**A：** 本文的范围是交易行情、快照、盘口和元数据，不能据此扩大为财务或另类数据承诺。保留这些需求的独立链路，才不会在迁移时遗漏业务功能。

##### 8. 小结

统一接口最有价值的是减少重复适配，而不是让不同市场变得没有差别。把市场、单位、缺失和时间边界保留下来，才能知道简化的是工程入口，而不是研究必须承担的验证工作。

##### 9. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

### 第2篇 · 15:00

<!-- article:2026-12-09_1500_B_csdn -->
#### CSDN

来源：Sheet2 第76行｜如何用 Python 筛选「缩量企稳」的股票？

标题：用Python筛“缩量企稳”：5/60日均量比、收盘区间与缺项校验

摘要：完整实现5/60均量比与5根收盘区间筛选，保留120根请求、65根门槛、300分块及历史样本，显式处理零量、目标收盘日和缺项。

正文：

**一句话回答：** 可用近5根均量除近60根均量描述相对缩量，再用近5根收盘最高/最低减1筛出窄区间候选；这只是两个可观察的统计条件，不能证明抛压耗尽、筹码清理完成或即将上涨。

##### 1. 为什么绝对成交量不足以定义缩量

同样100万手，对不同股票可能代表完全不同的活跃度。与自身历史均量比较，可以减少规模差异，但仍应确认单位、时间范围和数据质量。近5根均量与近60根均量有重叠，后一个窗口包含前一个，不是“最近5天对更早60天”的独立比较。

所谓“企稳”在本例中也很有限：只检查5根收盘价的最高/最低比值，不使用盘中high/low，不检验是否创新低，更不能直接判断卖方意愿。连续小幅下跌也可能落入窄区间，因此筛选结果只能称作低量、收盘区间较窄的候选。

本文保留5/60、至少65根、120根请求、0.6/0.05、300分块和历史示例数字，不执行取数或输出当前候选。

##### 2. 定义指标与质量策略

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def dry_up_metrics(frame, closed_trade_date, short=5, long=60):
    if not 0 < short < long:
        raise ValueError("短长窗口不合法")
    if frame is None or frame.empty or not {"trade_date", "close", "volume"}.issubset(frame.columns):
        raise ValueError("日线缺失或字段不足")
    pd.to_datetime(closed_trade_date, format="%Y-%m-%d", errors="raise")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("日期重复")
    k = k.loc[k.trade_date <= closed_trade_date].reset_index(drop=True)
    if len(k) < long + 5 or k.trade_date.iloc[-1] != closed_trade_date:
        raise ValueError("不足65根观察或缺少目标收盘日")
    volume = pd.to_numeric(k["volume"], errors="coerce").tail(long)
    close = pd.to_numeric(k["close"], errors="coerce").tail(short)
    if not np.isfinite(volume).all() or not np.isfinite(close).all():
        raise ValueError("计算窗口含无效量价")
    if (volume <= 0).any() or (close <= 0).any():
        raise ValueError("零量/负量或非正价格待核对，不作为缩量候选")
    ratio = volume.tail(short).mean() / volume.mean()
    close_range = close.max() / close.min() - 1
    return {"trade_date": closed_trade_date,
            "vol_ratio": float(ratio), "amp": float(close_range)}
```

近60根中出现零量就暂停该标的计算，是本例的保守质量策略，不代表所有零量记录都是错误。停牌可能返回零量，也可能不返回记录；仅凭65根观察不能证明没有停牌，更不等于上市65个自然日。

| 参数/字段 | 本例 | 含义与限制 |
| --- | --- | --- |
| short / long | 5 / 60 | 近5均量与包含它的近60均量 |
| 最低长度 | long+5=65 | 保留演示过滤，非上市日期证明 |
| vol_ratio | 均量比 | 与自己比，不直接跨源混单位 |
| vol_ratio阈值 | <0.6 | 示例经验条件，非普遍定律 |
| amp | 近5根收盘max/min-1 | 不是盘中振幅或“未创新低”检验 |
| amp阈值 | <0.05 | 收盘区间小于5%，不证明趋势转向 |
| 请求口径 | 120根、forward | 仍需核对实际覆盖和复权版本 |

##### 3. 单股观察与300一组的批量扫描

```python
def scan(client, closed_trade_date, limit=600, chunk=300):
    quote = client.quotes.get(universes="CN_Stock", to_dataframe=True)
    if quote is None or quote.empty or "symbol" not in quote:
        raise ValueError("没有股票清单")
    if quote.symbol.isna().any() or quote.symbol.duplicated().any():
        raise ValueError("清单标识缺失或重复")
    codes = quote.symbol.astype(str).tolist()
    if limit is not None:
        codes = codes[:limit]
    hits, skipped = [], []
    for start in range(0, len(codes), chunk):
        group = codes[start:start + chunk]
        data = client.klines.batch(group, period="1d", count=120,
                                    adjust="forward", to_dataframe=True)
        if not isinstance(data, dict):
            raise TypeError("批量结果不符合分标的DataFrame约定")
        for symbol in group:
            try:
                metrics = dry_up_metrics(data.get(symbol), closed_trade_date)
                if metrics["vol_ratio"] < 0.6 and metrics["amp"] < 0.05:
                    hits.append((symbol, metrics["trade_date"],
                                 round(metrics["vol_ratio"], 3), round(metrics["amp"], 4)))
            except ValueError as error:
                skipped.append((symbol, str(error)))
    hits.sort(key=lambda row: row[2])
    return hits, skipped, len(codes)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--closed-date", required=True,
                        help="由调用者核实已收盘的交易日，YYYY-MM-DD")
    args = parser.parse_args()
    qd = QuantDash()
    single = qd.klines.get("600519.SH", period="1d", count=120,
                           adjust="forward", to_dataframe=True)
    print("单股量价观察", dry_up_metrics(single, args.closed_date))
    candidates, skipped, requested_count = scan(qd, args.closed_date)
    print("请求数", requested_count, "候选数", len(candidates), candidates[:10])
    print("跳过与缺项", skipped)
```

本例先限定600只，与历史演示规模对应；并不是已完成全市场。设置limit为None可在授权范围允许时使用全部清单，分块规模和频率仍应按实际服务限制管理。批量请求错误会向上报告，不自动无限补拉；仅遍历成功返回的字典会漏掉缺项，因此循环以请求清单为准。

调用者必须先核实目标日已经结束，代码没有猜测交易日历。最近120根不保证包含任意较早目标日前的完整预热，缺少目标日或65根有效历史就停止该标的，不拿更早末根冒充目标日。

##### 4. 历史数字应怎样使用

一份标注2026-10-05的演示记录给出600519.SH均量比0.831、收盘区间1.86%。在本例阈值下，区间条件满足而0.831大于0.6，因此不命中。这是对历史数值的条件解释，不是当前行情；记录标签也不证明该自然日就是实际交易日。

同一材料记录前600只样本得到117个候选，举例920925.BJ比值0.239、301158.SZ为0.250、002828.SZ为0.261且收盘区间1.12%。这些股票和数值不作为今日名单，历史SDK号0.1.4也不作为QuantDash当前版本要求。

##### 5. 为什么这不是抛压或资金身份的证据

成交量下降可能涉及交易兴趣下降、停牌影响或其他市场状态，不能直接看见“浮筹已经洗干净”。窄收盘区间也可能继续缓慢下行。未来即使出现放量突破，也仍需要独立定义与验证，不是自动确认上涨的充分条件。

若用成交额替代成交量，得到的是另一个指标：金额还包含价格变化。两者不能简单视为等价，且某些市场amount不可用。不同板块、市值和样本阶段的比值分布可能不同，阈值应在明确样本与风险约束下检验，不能为命中更多而随意调整。

##### 6. 常见问题 FAQ

**Q：1. 缩量筛选与放量筛选是否互为相反信号？**

**A：** 它们描述量能的不同状态，可以作为不同研究条件，但都不能单凭成交量识别资金进出或卖压耗尽。不要把观察统计直接解释成交易方向。

**Q：2. 应当用volume还是amount？**

**A：** 本例固定volume，与自身历史的同单位数量比较。改用amount会引入价格因素，需另行定义和验证，不能直接沿用结果或认为它消除了价格影响。

**Q：3. 全市场批量扫描需要怎样的权限？**

**A：** 对整池、批量、数量和频率分别按实际账号核查。本地比值计算不访问服务，但本文未核验当前免费额度或套餐条件。

##### 7. 小结

把“缩量企稳”还原成均量比和收盘区间，能让条件可计算、可复核；同时也要承认它没有观测到交易动机或未来方向。保存日期、范围和缺项，才是候选池可靠的基础。

##### 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第55行｜AlphaFeed 支持哪些 K 线周期？period 参数怎么传？

标题：period参数怎样填写：8种K线周期、大小写与未收线处理

摘要：完整解释八种period取值、1m/1M大小写、日周月各5根与5m48/60m8示例，保留错误参数处理并说明未收周期、回溯和权限边界。

正文：

**一句话回答：** 所给QuantDash接口契约使用1m、5m、15m、30m、60m、1d、1w、1M八种周期字符串；分钟m与月线M区分大小写，count表示所请求周期的观察根数，合法周期也不能证明返回完整或最后一根已经结束。

##### 1. 不同工具的周期写法不能直接混用

某个工具接受D、W、day或1min，不代表另一套接口也接受。尤其把月线1M统一转成小写，会得到合法但含义完全不同的1m：这类错误甚至可能没有参数异常，只是在研究中悄悄用了分钟线。

周期还涉及边界。周线、月线可由服务端直接返回，并不意味着盘中请求时最后一根必然已完成。策略若使用未结束周期的最高、最低或收盘，历史重跑时数值变化也不应被误认为接口随机失效。

本文保留日/周/月各5根、5分钟48根、60分钟8根及错误参数示例，没有执行这些请求，也未核查当前账户覆盖。

##### 2. 将八种取值集中保存

| period | 含义 | 常见技术观察用途 |
| --- | --- | --- |
| `1m` | 1分钟 | 分钟级细节，不等于逐笔或毫秒高频 |
| `5m` | 5分钟 | 日内窗口与盘中观察 |
| `15m` | 15分钟 | 更长日内观察 |
| `30m` | 30分钟 | 多周期比较 |
| `60m` | 60分钟 | 小时级窗口，边界依交易会话 |
| `1d` | 日线 | 日频研究、指标与回测 |
| `1w` | 周线 | 周期更长的趋势观察 |
| `1M` | 月线 | 月度窗口与长期研究 |

这是本例材料支持的取值，不把它描述为未来版本永不变化的集合。发生参数错误时，当前SDK与服务端文档、结构化错误信息可共同核对；不能将一次异常当作所有接口状态的唯一权威说明。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash

PERIODS = ("1m", "5m", "15m", "30m", "60m", "1d", "1w", "1M")


def check_period(value):
    if value not in PERIODS:
        raise ValueError("本例支持的period为：" + ", ".join(PERIODS))
    return value  # 保留大小写，不使用lower()


qd = QuantDash()
```

本地白名单方便检查应用参数，但不能冒充服务端新版本的全部支持范围。扩展时应在有依据后调整，不因想取2小时线就自行猜一个SDK没有确认的字符串。

##### 3. 日线、周线和月线直接查询

```python
day = qd.klines.get("600519.SH", period="1d", count=5,
                    adjust="forward", to_dataframe=True)
week = qd.klines.get("600519.SH", period="1w", count=5,
                     adjust="forward", to_dataframe=True)
month = qd.klines.get("600519.SH", period="1M", count=5,
                      adjust="forward", to_dataframe=True)
for label, frame in [("day", day), ("week", week), ("month", month)]:
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError(label + "没有满足展示要求的记录")
    print(label, "实际根数", len(frame))
    print(frame[["trade_date", "close"]].tail(2).to_string(index=False))
```

count=5在这里分别请求5根日、周或月观察，不是相同的时间跨度。服务端已有周/月周期时，可以使用其既定聚合；若自行用日线resample，则必须明确交易日历、周边界、假期和未完成周期，不能默认与服务端逐值一致。

需要自定义锚点或聚合规则时，可以另行定义，但那是另一种数据口径。仅把日期标签改成周五，并不能证明完成了正确的周线合成。

##### 4. 分钟根数与交易会话不是一回事

```python
m5 = qd.klines.get("600519.SH", period="5m", count=48, to_dataframe=True)
m60 = qd.klines.get("600519.SH", period="60m", count=8, to_dataframe=True)
for label, frame in [("5m", m5), ("60m", m60)]:
    if frame is None or frame.empty:
        raise ValueError(label + "没有返回记录")
    print(label, "返回根数", len(frame))
    if "trade_date" in frame:
        print("实际交易日", frame["trade_date"].astype(str).unique().tolist())
```

48根5分钟线在常规A股日内时长下容易让人联想到一天，但请求可能跨日，或者末根仍在形成；8根60分钟线更不能一概称作一天。午休、交易会话和周期锚点也会影响小时窗口边界。

分钟历史深度可能不同于日线，count较大不保证拿满。应记录实际日期、数量和缺失，不要用补零K线填成期望长度。分钟价格跨除权事件时也需要一致口径，不能断言adjust只对日线及以上有意义；具体周期是否支持、如何调整，要按接口能力确认。

##### 5. 错误取值要和其他错误分开处理

```python
from quantdash import BadRequestError

try:
    qd.klines.get("600519.SH", period="1min", count=3, to_dataframe=True)
except BadRequestError as error:
    print("请求不符合周期或参数契约，请核对合法值",
          "code", getattr(error, "code", None),
          "status_code", getattr(error, "status_code", None))
```

这段有意演示错误参数，不应在正式任务中重复发送。`1min`应对照1m，day对照1d，week对照1w，D不等于1d。小写1m若被当成月线，可能请求成功却拿错数据，不能等异常来发现。

SDK或服务端对非法参数可能返回BadRequestError并提示支持值；鉴权、限频、网络故障则不能一律归因于period。示例只输出必要的分类与代码，不打印完整请求、凭证或异常上下文。

##### 6. 未完成周期应由明确规则处理

判断一根日、周或月线是否结束，需要其对应的市场日历、周期边界和数据时点。不能永远删除最后一根，也不能永远把它当成已完成。收盘后最后一根可能已经有效，盘中最后一根则可能仍在变化。

策略应保存自己的“可用截至时点”和剔除规则，再让信号只使用当时已经完成的观察。本文不为SDK发明is_closed字段或交易日历方法，无法确认时应保留缺项，而不是在回测中默认知道最终收盘值。

##### 7. 常见问题 FAQ

**Q：1. 小时线应该传1h还是60m？**

**A：** 本文所给契约使用60m，不自行猜测1h别名。若安装版本另有支持，应以经过核实的当前说明为准。

**Q：2. 周线、月线必须自己合成吗？**

**A：** 此接口分别支持1w和1M，可直接取既定服务端周期。自定义合成仍有用途，但日历和边界应单独验证，不默认与服务端完全相同。

**Q：3. 1m为什么不是月线？**

**A：** 小写m表示分钟，月线使用大写M。不要对用户输入统一lower，也不能只检查“参数是否合法”而不核对实际返回周期。

**Q：4. D报错后应该怎样改？**

**A：** 对照本例应写1d。还需看错误是否确实属于参数问题，凭证或网络失败不能靠更换周期解决；诊断时保留必要结构化信息即可。

**Q：5. 各周期是否都在固定免费额度内？**

**A：** 实际市场、周期、回溯和频次权限需按当前账户核查。本文没有核实免费范围或套餐，不能由一个周期成功推定其他周期均可访问。

##### 8. 小结

period的大小写、根数与周期结束状态是三件不同的事。先使用有依据的取值，再核对真实时间覆盖，最后以明确定义的已完成观察进入研究，才能避免“请求成功却数据含义错误”。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第76行｜如何用 Python 筛选「缩量企稳」的股票？

标题：成交量很低、价格横着走，能否证明“缩量企稳”？

摘要：把缩量企稳还原为可观察的量价统计，提供单股和600只演示批量代码，区分历史示例、停牌影响与不能证明的抛压和方向。

正文：

**一句话回答：** 可以把低量与窄收盘区间定义成明确候选条件，却不能据此证明抛压耗尽；本文用5/60根均量比<0.6和5根收盘max/min-1<5%进行筛选，保留停牌、缺失、收盘日和样本范围检查，不把名单变成买入建议。

##### 1. 先分清观察到的现象和解释

如果一只股票近期成交量降到自己的较低水平，而收盘价格变化不大，我们能够直接观察到的是量和价的统计状态。“想卖的人都卖完了”“马上要变盘”则是另一层推断，不能从这两个数值直接证明。

使用相对均量有其合理性：100万手对不同股票的含义不同。但近5根均量与近60根均量有重叠，长期窗口包含近期窗口，不是用一个完全独立的早期基准。价格条件也仅来自收盘，不包含盘中高低价，更没有保证不再创新低。

下面保留完整单股与批量实现，用明确的数据边界讨论这种候选，而不使用未经验证的当前行情或收益结果。

##### 2. 给“低量”和“区间窄”写下具体定义

| 观察项 | 本文约定 |
| --- | --- |
| 近期窗口 | 5根日线 |
| 参考窗口 | 60根日线，包含最近5根 |
| 比值 | 近期均量/参考均量，要求<0.6 |
| 价格范围 | 5根收盘最高/最低-1，要求<0.05 |
| 历史长度 | 至少65根观察，保留演示过滤设置 |
| 取数 | 120根前复权日线 |
| 观察日期 | 必须是调用者确认已经收盘的目标交易日 |

65根不是65个自然日，也不自动证明没有停牌。下面对近60根零量采用“先核查、暂不入选”的保守策略，不把暂停交易造成的低量算成理想候选。

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np


def measure(frame, closed_day, short=5, long=60):
    if not 0 < short < long:
        raise ValueError("观察窗口设置不合理")
    if frame is None or frame.empty or not {"trade_date", "volume", "close"}.issubset(frame.columns):
        raise ValueError("没有完整量价记录")
    pd.to_datetime(closed_day, format="%Y-%m-%d", errors="raise")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("需要处理重复日期")
    k = k.loc[k.trade_date <= closed_day].reset_index(drop=True)
    if len(k) < long + 5 or k.trade_date.iloc[-1] != closed_day:
        raise ValueError("目标日缺失或观察长度不足65根")
    quantities = pd.to_numeric(k.volume, errors="coerce").tail(long)
    prices = pd.to_numeric(k.close, errors="coerce").tail(short)
    if not np.isfinite(quantities).all() or not np.isfinite(prices).all():
        raise ValueError("近期计算区间存在无效值")
    if (quantities <= 0).any() or (prices <= 0).any():
        raise ValueError("出现零量、负量或非正价格，暂不筛选")
    return {"trade_date": closed_day,
            "vol_ratio": float(quantities.tail(short).mean() / quantities.mean()),
            "amp": float(prices.max() / prices.min() - 1)}
```

这不是交易所标准“日振幅”公式，变量amp在此只表示多根收盘价格区间。若把它改为high/low或加入“未创新低”，就已经改变策略条件，不能继续沿用同一份历史命中数字。

##### 3. 单只观察之后，再扩大到清单

```python
def build_pool(client, closed_day, limit=600, chunk=300):
    snapshot = client.quotes.get(universes="CN_Stock", to_dataframe=True)
    if snapshot is None or snapshot.empty or "symbol" not in snapshot:
        raise ValueError("股票池读取未完成")
    if snapshot.symbol.isna().any() or snapshot.symbol.duplicated().any():
        raise ValueError("证券标识不完整或重复")
    codes = snapshot.symbol.astype(str).tolist()
    if limit is not None:
        codes = codes[:limit]
    pool, unavailable = [], []
    for offset in range(0, len(codes), chunk):
        group = codes[offset:offset + chunk]
        tables = client.klines.batch(group, period="1d", count=120,
                                      adjust="forward", to_dataframe=True)
        if not isinstance(tables, dict):
            raise TypeError("返回结构不是分标的DataFrame字典")
        for symbol in group:
            try:
                values = measure(tables.get(symbol), closed_day)
                if values["vol_ratio"] < 0.6 and values["amp"] < 0.05:
                    pool.append((symbol, values["trade_date"],
                                 round(values["vol_ratio"], 3), round(values["amp"], 4)))
            except ValueError as error:
                unavailable.append((symbol, str(error)))
    pool.sort(key=lambda value: value[2])
    return pool, unavailable, len(codes)


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser()
    cli.add_argument("--closed-date", required=True, help="已确认收盘的交易日YYYY-MM-DD")
    options = cli.parse_args()
    qd = QuantDash()
    daily = qd.klines.get("600519.SH", period="1d", count=120,
                          adjust="forward", to_dataframe=True)
    print("单只观察", measure(daily, options.closed_date))
    pool, unavailable, requested_count = build_pool(qd, options.closed_date)
    print("请求标的", requested_count, "候选数量", len(pool), pool[:10])
    print("不完整记录", unavailable)
```

默认前600只、每组300是演示范围，不能称为已经扫完所有A股。若在授权允许下改用完整清单，可设limit为None，同时管理真实频率和分块错误。接口调用失败会中断并报告，不会自动无限重试；某一标的缺失则独立留在unavailable。

已收盘日期需要外部可信的交易日与时间核实，本文没有编造SDK日历方法。仅有目标日期字符串不证明收盘完成；最近120根窗口也不保证覆盖任意早期日期的65根预热。

##### 4. 用历史示例解释阈值，而不是给出今天名单

材料中一份标注2026-10-05的演示，记录600519.SH均量比0.831、收盘区间1.86%。按本例条件，价格区间足够窄，但均量比没有低于0.6，所以不命中。这个标签不能当成已核实的交易日，更不是本文新取得的行情。

同一历史记录的前600只扫描有117个候选，列举920925.BJ为0.239、301158.SZ为0.250，002828.SZ为0.261且区间1.12%。保留这些数值，是为了说明条件如何解释；不能据此声称重新执行会得到同样名单。历史SDK标记0.1.4也不转换成当前QuantDash版本要求。

##### 5. 哪些结论仍然没有被证明

低量不直接证明卖压枯竭，也不识别资金身份。窄收盘区间可能继续下移，甚至在少量交易下形成不稳定价格。后续放量突破可以作为另一个待检验条件，却不能让此前信号自动获得正确性。

换成成交额也不是原样替代：amount包含成交价格变化，用它作比值会得到不同指标，且部分市场可能没有可用成交额。不同板块与市值的分布差异，也可能使统一0.6和5%阈值产生不同筛选效果。

如果研究要使用未来的放量确认，应明确等待确认之后才能作决定，不能将事后知道的突破回填为此前的成功候选。本文没有交易执行或收益计算，不能评价这组条件的实际获利能力。

##### 6. 常见问题 FAQ

**Q：1. 它是不是“放量上涨”的反面买点？**

**A：** 两者可以作为量能状态的不同研究入口，但都没有直接观测资金意图。是否形成买点还需要独立规则、时序和风险检验，不应把词语对称当成逻辑证明。

**Q：2. 成交量与成交额做比值有什么差别？**

**A：** 本例volume在同一单位下与自身历史比较，amount还包含价格影响。更换字段就要重新验证分布、阈值和可用性，不能继续声称结果等价。

**Q：3. 全市场筛选是否有固定免费额度？**

**A：** 需要查看当前账号对股票池、批量、数量和频率的实际权限。本文没有核验收费范围，本地计算与远端取数也应分开判断。

##### 7. 小结

一个有用的候选池应说明自己观察了什么，也说明没有证明什么。把均量比、收盘区间、日期和缺失写清楚，才能避免将量价描述包装成交易动机或未来方向。

##### 8. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-09_1300_C_csdn -->
#### CSDN

来源：Sheet2 第70行｜A 股实时行情 API 哪个好？主流数据源实时能力横向对比

标题：A股实时行情API怎样选：快照、五档盘口与全市场覆盖

摘要：按数据年龄、五档、全市场完整性和错误处理对比实时行情方案，完整展示快照、盘口及整池调用，明确秒级快照与逐笔L2边界。

正文：

**一句话回答：** 选择实时行情接口，应分别验证更新时间、盘口深度、全市场完整性和故障处理；QuantDash的快照、五档和整池接口可用于相应需求，但不能把秒级快照视为逐笔Level-2，也不能把历史刷新描述当作当前延迟保证。

##### 1. 先给“实时”一个可以检验的定义

接口能返回一个价格，只说明取到了一条记录。它可能是最后成交价、某个时刻的快照、分钟K线或更早缓存。对于盯盘应用，数据年龄和更新间隔都重要；对于策略研究，还要知道这条价格在决策时是否已经可知。

历史材料以约3秒刷新描述一类快照服务，这个数字不等于请求延迟，更不等于交易所到应用的最大时延。本文没有测量当前服务，不据此作高频、毫秒级直连或持续可用率承诺。

需求可以先拆成三项：需要什么频率的观测，是否确实需要盘口档位，以及需要单只还是全市场。这比笼统问“哪个API最好”更容易形成验收条件。

##### 2. 保留比较维度，避免按工具名下绝对结论

| 维度 | AkShare | baostock | Tushare | QuantDash示例契约 |
| --- | --- | --- | --- | --- |
| 实时快照 | 核对具体接口、上游与时间字段 | 常用链路偏历史研究，实时需求另行核实 | 按具体接口及授权核对 | `quotes.get` |
| 五档盘口 | 依实际函数与返回字段验证 | 不由历史日线推断盘口能力 | 逐接口确认范围 | `depth.get`提供所述五档结构 |
| 全市场取数 | 核对范围、限频和缺失 | 不把逐股历史查询当实时整池 | 按接口组织及权限处理 | `universes="CN_Stock"` |
| 稳定与错误 | 可能受上游变化影响，需实测 | 稳定性按自己的任务验证 | 权限、频次和服务错误需分开 | 结构化错误与SDK恢复机制仍需处理 |
| 个人接入 | 看公开接口约束 | 看实际访问要求 | 看账户条件 | 有效Key及相应数据权限 |
| 成本 | 不据免费字样推导零维护成本 | 覆盖与维护成本一起评估 | 现行权限和积分规则为准 | 不承诺当前免费额度或套餐 |

公开页面或第三方接口变动确实可能影响抓取型函数，但不能据此声称所有免费工具都不可靠，或所有商业接口永不失败。比较应绑定具体函数、版本、市场时段与负载，而不是只做品牌排序。

##### 3. 一次取出单只快照和五档结构

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
quote = qd.quotes.get(symbols="600519.SH", to_dataframe=True)
if quote is None or quote.empty:
    raise ValueError("没有快照记录，需要核对标的和访问条件")
required = {"symbol", "last_price", "prev_close", "open", "high", "low",
            "volume", "amount", "timestamp"}
if not required.issubset(quote.columns):
    raise ValueError("快照字段不完整")
quote = quote.copy()
quote["dt_utc"] = pd.to_datetime(pd.to_numeric(quote["timestamp"], errors="raise"),
                                  unit="ms", utc=True, errors="raise")
print(quote[["symbol", "last_price", "prev_close", "dt_utc"]].to_string(index=False))

depth = qd.depth.get("600519.SH")
```

快照包含 `last_price/prev_close/open/high/low/volume/amount/timestamp`等字段；扩展字段可包括 `ext.change_pct`、`ext.amplitude`、`ext.turnover_rate`。不能因为SDK提供了这些列，就省略对单位、分母和空值的核对。小数比例与百分数显示也应区分，不能在不同源之间直接复制阈值。

盘口约定有 `bid_prices/bid_volumes/ask_prices/ask_volumes`四组数组，所述能力为五档。具体返回容器应按安装版本使用，不在这里猜测对象属性或字典层级。取得后需要验证数组等长、档位与数量有效，缺档不应被默默填成真实零报价。

##### 4. 整池快照不自动保证整池完整

```python
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if all_cn is None or all_cn.empty or "symbol" not in all_cn.columns:
    raise ValueError("全A快照没有满足基础结构要求")
if all_cn["symbol"].isna().any() or all_cn["symbol"].duplicated().any():
    raise ValueError("证券标识缺失或重复")
print("实际返回证券数", len(all_cn))
```

单只或列表查询使用 `symbols=`，整池查询使用 `universes=`，二者不能同时给出。所述SDK约定中，symbols数量不超过20或universes数量不超过5时使用GET，更多时自动切换POST；这是客户端实现层的规则，接入时应对照版本确认，不意味着可以无限扩大范围或绕过限额。

全A一行调用减少了业务端逐股拼接，但返回数量、覆盖证券、时间分布和缺失仍要核对。不要预先写死某个全市场股票数，也不要把所有返回记录都当成同一瞬间更新。频次受限、网络超时和部分返回，要有各自的任务状态。

##### 5. 快照、盘口与逐笔成交不是同一种数据

快照可以观察价格状态和量额，五档可以观察几个价位的委托情况，但都不是逐笔成交明细。即使连续保存快照，也不能还原两次采样之间所有成交顺序与撤单。

用盘口研究委比、委差或封板相关状态时，先定义档位有效性、停牌、价格精度以及“触及限价”和“持续封板”的区别。五档数据存在不等于这些结论已经由接口保证。

| 目标场景 | 先验证的链路 |
| --- | --- |
| 纯历史日频研究 | 历史覆盖、复权与数据质量，不必为实时入口增加复杂度 |
| 个人盯盘或分钟级观察 | 快照新鲜度、失败处理，必要时再加入盘口 |
| 全市场扫描 | 整池权限、完整性、数据年龄与请求预算 |
| 逐笔Level-2研究 | 专门逐笔数据契约，不能由本文快照示例替代 |

不能因为本文只演示快照，就断言其他工具所有现行产品都没有逐笔能力；应核对需要的那条具体数据服务。毫秒级策略也不应以本文历史秒级刷新描述作为基础。

##### 6. 常见问题 FAQ

**Q：1. 个人能否接入这样的行情接口？**

**A：** 需要根据服务的账户、Key、市场与用量条件确认。本文展示的是技术接入形式，不保证任何账号注册后即可访问全部实时或整池数据，也不提供购买建议。

**Q：2. 这里能保证多少延迟？**

**A：** 没有当前实测。历史约3秒刷新只说明某类快照的描述，不能当作端到端时延上限。应在获准使用的环境中记录行情时间、接收时间与请求耗时后分别评估。

**Q：3. 五档盘口能否替代Level-2逐笔？**

**A：** 不能。它们的观测粒度和信息内容不同。本文的quotes/depth链路不提供完整逐笔成交序列，需要逐笔时应另行验证专门服务。

##### 7. 小结

实时选型应形成可检验的要求，而不是只有“实时”两个字。把快照更新时间、盘口结构、整池完整性和错误恢复分别验证，才能知道接口是否适合自己的应用边界。

##### 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第52行｜如何用 Python 回测 KDJ 金叉死叉策略？

标题：KDJ金叉死叉怎样回测：持仓状态、次日开盘与交易胜率

摘要：完整实现9/3/3 KDJ、可选J<20、收盘信号下一开盘执行和0.0013费用，修正卖出状态丢失，输出连续账本、交易胜率与同区间基准。

正文：

**一句话回答：** 用9/3/3参数计算K、D、J，收盘确认交叉后在下一根日线开盘执行；买入、卖出和“不动作”必须分开表示，再通过现金与数量连续估值、扣费用，才能得到完整收益、回撤和已平仓交易胜率。

##### 1. 画出交叉，离可信回测还差一个账本

K上穿D、下穿D是常见随机指标事件，但把图上的交点变成收益，需要明确何时知道信号、何时执行以及持仓怎样延续。若依赖最终收盘价计算信号，就不能再假设提前按同一根开盘成交。

还有一个容易隐藏的程序错误：若把卖出和“不动作”都编码为0，再把所有0替换为空值并前向填充，卖出事件也会消失，仓位可能一直保持为1。正确方法是让事件改变状态，或者用不同的编码明确退出。

下例保留600519.SH的500根前复权日线、9/3/3、可选J<20与单边0.0013费用。没有运行取数和回测，不展示虚构收益或胜率。

##### 2. 获取同口径OHLC并校验数据

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def load_prices(client):
    k = client.klines.get("600519.SH", period="1d", count=500,
                          adjust="forward", to_dataframe=True)
    needed = {"trade_date", "open", "high", "low", "close"}
    if k is None or k.empty or not needed.issubset(k.columns):
        raise ValueError("日线为空或OHLC字段缺失")
    k = k.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if len(k) < 12 or k.trade_date.duplicated().any():
        raise ValueError("记录过少或日期重复")
    for c in ["open", "high", "low", "close"]:
        k[c] = pd.to_numeric(k[c], errors="coerce")
        if not np.isfinite(k[c]).all() or (k[c] <= 0).any():
            raise ValueError("价格存在缺失、非有限或非正值")
    if ((k.high < k.low) | (k.open > k.high) | (k.open < k.low)
        | (k.close > k.high) | (k.close < k.low)).any():
        raise ValueError("OHLC关系异常")
    return k
```

这里假设日期形式统一可排序，不填补不存在的可成交日。前复权用于保持价格比较口径，仍需保存所用数据版本；它不能代替现金分红、税费和现实成交规则的完整建模。

##### 3. 明确KDJ公式、种子与无效窗口

RSV为 `(close - N期最低) / (N期最高 - N期最低) ×100`。K以RSV作递归平滑，D再平滑K，J为 `3K-2D`。`com=2`对应alpha为1/3，但不同终端的初始值和缺失规则可能不同，参数相同不保证逐点一致。

```python
def kdj(k, n=9, k_smooth=3, d_smooth=3):
    for value in [n, k_smooth, d_smooth]:
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise ValueError("周期和平滑参数必须为正整数")
    low_n = k["low"].rolling(n, min_periods=n).min()
    high_n = k["high"].rolling(n, min_periods=n).max()
    span = high_n - low_n
    rsv = ((k["close"] - low_n) / span.where(span > 0) * 100)
    rsv = rsv.replace([np.inf, -np.inf], np.nan)
    valid = rsv.notna()
    # 首个有效观测作种子；无效RSV不更新平滑状态，也不对外输出信号值
    k_internal = rsv.ewm(com=k_smooth - 1, adjust=False, ignore_na=True).mean()
    kval = k_internal.where(valid)
    dval = kval.ewm(com=d_smooth - 1, adjust=False, ignore_na=True).mean().where(valid)
    jval = (3 * kval - 2 * dval).where(valid)
    return kval, dval, jval


def add_signals(k, use_j_filter=True):
    data = k.copy()
    data["K"], data["D"], data["J"] = kdj(data, 9, 3, 3)
    valid = data[["K", "D", "J"]].notna().all(axis=1)
    pair = valid & valid.shift(1, fill_value=False)
    data["golden"] = pair & (data.K > data.D) & (data.K.shift(1) <= data.D.shift(1))
    data["dead"] = pair & (data.K < data.D) & (data.K.shift(1) >= data.D.shift(1))
    data["buy"] = data["golden"] & (data.J < 20) if use_j_filter else data["golden"]
    return data
```

n根窗口高低价相等时，RSV分母为零，这里保留NaN，不擅自给50或0。有效交叉必须有连续两根有效指标值，避免把预热结束或缺口恢复当成真实交叉。本例采用首个有效RSV作为种子，并非所有软件常见的K/D初值50约定。

##### 4. 信号后一开盘改变真实状态

```python
FEE = 0.0013
USE_J_FILTER = True


def simulate(data, initial=100000.0, fee=FEE):
    if initial <= 0 or not 0 <= fee < 1:
        raise ValueError("资金或费用率不合法")
    start = 10  # 9根预热、相邻指标比较，再等待下一开盘
    cash, qty, entry_outlay = float(initial), 0.0, None
    equity, held, orders, closed_returns = [float(initial)], [], [], []
    for i in range(start, len(data)):
        signal = data.iloc[i - 1]  # 上一收盘已经可知
        px = float(data.iloc[i]["open"])
        if qty == 0 and bool(signal["buy"]):
            entry_outlay = cash
            qty = cash / (px * (1 + fee))
            cost = qty * px * fee
            cash -= qty * px + cost
            orders.append((data.iloc[i].trade_date, "buy", px, qty, cost))
        elif qty > 0 and bool(signal["dead"]):
            cost = qty * px * fee
            proceeds = qty * px - cost
            cash += proceeds
            closed_returns.append(proceeds / entry_outlay - 1)
            orders.append((data.iloc[i].trade_date, "sell", px, qty, cost))
            qty, entry_outlay = 0.0, None
        held.append(qty > 0)
        equity.append(cash + qty * float(data.iloc[i]["close"]))
    benchmark_qty = initial / (float(data.iloc[start]["open"]) * (1 + fee))
    benchmark = [initial] + [benchmark_qty * float(c) for c in data.close.iloc[start:]]
    return {"equity": pd.Series(equity), "benchmark": pd.Series(benchmark),
            "held_at_close": pd.Series(held), "closed_returns": closed_returns,
            "open_position": qty > 0,
            "orders": pd.DataFrame(orders, columns=["date", "side", "price", "qty", "fee"])}
```

没有信号时，现金和数量保持原状态；死叉明确卖出，未把它变成“延续上一状态”。同一笔持仓跨日连续估值，隔夜和日内价格变化都留在账本里。最后仍持仓时按末日收盘估值，不虚构尚不存在的次日卖出。

基准从相同的首个可执行开盘开始，买入费用和期末估值规则也一致。费用0.0013是对称单边研究参数，不代表真实佣金、税费和最低收费结构。代码允许碎股，没有模拟滑点、涨跌停、停牌和完整A股T+1约束。

##### 5. 区分交易胜率、盈利日与账户收益

```python
def performance(equity):
    nav = equity / equity.iloc[0]
    sessions = len(nav) - 1
    if sessions < 1 or not np.isfinite(nav).all() or (nav <= 0).any():
        raise ValueError("净值或样本数量不合法")
    return {"total": float(nav.iloc[-1] - 1),
            "annualized": float(nav.iloc[-1] ** (252 / sessions) - 1),
            "max_drawdown": float((nav / nav.cummax() - 1).min())}


if __name__ == "__main__":
    prices = load_prices(QuantDash())
    signals = add_signals(prices, use_j_filter=USE_J_FILTER)
    result = simulate(signals)
    stats = performance(result["equity"])
    baseline = performance(result["benchmark"])
    closed = result["closed_returns"]
    win_rate = sum(r > 0 for r in closed) / len(closed) if closed else np.nan
    positive_days = int((result["equity"].pct_change(fill_method=None) > 0).sum())
    print("策略绩效", stats)
    print("同区间持有绩效", baseline)
    print("已平仓轮数", len(closed), "已平仓交易胜率", win_rate)
    print("收盘持仓天数", int(result["held_at_close"].sum()), "账户盈利日数", positive_days)
    print("期末仍持仓", result["open_position"])
    print(result["orders"].to_string(index=False))
```

已平仓交易胜率的分母是完成买卖的轮数，不是持仓天数；账户盈利日是逐日净值上升的次数，不能冒充交易胜率。无已平仓交易时胜率为NaN，不报成0%或100%。回撤包含初始资金锚点，252日年化只是交易日数量的简化假设。

| 参数 | 本例 | 意义与边界 |
| --- | --- | --- |
| n / K平滑 / D平滑 | 9 / 3 / 3 | 指标窗口和递归平滑 |
| J过滤 | `USE_J_FILTER=True`，J<20 | 只筛买入，不保证改善胜率 |
| 单边费用 | 0.0013 | 对称成本假设，可与实际模型不同 |
| 成交 | 信号后下一开盘 | 以可成交为前提的教学简化 |

##### 6. 过滤与回测限制

J<20会减少可买入交叉，也可能错过趋势延续。交易更少不等于质量更高或回撤更低，需要在多个标的、多个时期及独立样本中比较。短周期可能更敏感，但“更敏感”不直接等于更有效。

交易规则、费用、复权和样本选择都可能影响结论。单标的500根日线不足以证明策略长期有效，参数调整还要防止过拟合和幸存者偏差。本文没有运行结果，不把可执行代码当作已经验证的策略。

##### 7. 常见问题 FAQ

**Q：1. 收盘形成交叉，为什么不直接按这根收盘成交？**

**A：** 当最终收盘价是计算输入时，事前无法保证已按同一价格成交。本文等下一开盘；真实收盘竞价策略需要更细的信息和订单时点模型，不能仅用日线作保证。

**Q：2. 9/3/3是不是必须使用的参数？**

**A：** 它是这里的默认约定，其他参数会改变灵敏度。比较之前还需统一RSV、初始化和缺失处理，不应看到哪个软件数值不同就直接判错。

**Q：3. 加J<20后交易变少，是否代表更好？**

**A：** 它直接缩小了买入条件，数量下降并不意外。是否更好要看同口径收益、回撤、成本和样本外表现，不能只凭交易次数推断。

**Q：4. 多标的回测需要哪种权限？**

**A：** 本地指标与账本运算不访问服务，历史日线或批量请求的实际权限与额度需按账号核查。本文不沿用历史免费范围和套餐门槛。

##### 8. 小结

KDJ策略的验证应从状态、时点与账本入手。让卖出真正改变持仓，保留成本与未平仓估值，再把交易胜率与盈利日分开，得到的指标才有清晰含义。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第70行｜A 股实时行情 API 哪个好？主流数据源实时能力横向对比

标题：选A股实时行情API之前，先分清快照、五档和逐笔

摘要：从实时一词的不同含义展开选型，逐项核对快照时间、五档结构、整池权限和采样限制，避免把历史刷新描述当作延迟保证。

正文：

**一句话回答：** 没有脱离任务的实时API排名；应先确认需要价格状态、盘口档位还是逐笔成交，再比较数据年龄、范围和故障处理。QuantDash可展示快照、五档与全A整池的接入方式，但本文没有当前延迟测试，也不把这些能力等同于Level-2逐笔。

##### 1. 能看到一个新价格，是否就算满足实时需求

盯盘页面、分钟信号和高频研究对时间的要求不同。最后成交价看起来在变化，仍可能来自延迟快照；请求只花几十毫秒，也不能证明行情本身只晚了几十毫秒。请求耗时、更新间隔和交易所到应用的数据年龄需要分别讨论。

材料曾以约3秒刷新描述快照，这里只把它保留为历史条件说明，不据此保证当前延迟或稳定性。一次成功请求更不能证明交易高峰、长时运行和全市场负载下都能达到同样表现。

因此，先写明任务：是想观察某只股票，扫描整个市场，还是研究每笔成交？明确之后，才有办法比较工具，而不必把所有服务都放在一个“实时有无”的二选一表里。

##### 2. 用哪些维度比较更有意义

| 问题 | 应怎样看待常见工具 |
| --- | --- |
| 有没有所需快照 | AkShare、Tushare看具体接口；baostock常见历史链路不能自动推出实时能力；QuantDash示例入口为quotes |
| 有没有足够盘口 | 核对实际字段、档位与时间，QuantDash所述depth结构为五档，不按品牌名一概判定 |
| 能否覆盖整个A股池 | 看范围、限频和返回缺失，QuantDash例子用CN_Stock，不把一行调用当完整性证明 |
| 故障怎样表达 | 区分上游变化、鉴权、参数、限频与网络故障，不将“免费/商业”当可用率结论 |
| 是否能个人使用 | 看当前账户和服务要求，不等于自动拥有所有权限 |
| 总成本是多少 | 同时考虑数据访问、维护与失败恢复，本文不核实当前价格或免费额度 |

抓取公开页面的函数可能受到页面和访问策略变化影响，但不同函数的情况不同；也不能反过来认定商业SDK没有上游或网络风险。严谨比较应说明版本、接口、负载和测试范围。这里没有执行这种横向测评。

##### 3. 把单只快照的字段和时间放在眼前

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
spot = qd.quotes.get(symbols="600519.SH", to_dataframe=True)
required = {"symbol", "last_price", "prev_close", "open", "high", "low",
            "volume", "amount", "timestamp"}
if spot is None or spot.empty or not required.issubset(spot.columns):
    raise ValueError("快照为空或字段不满足要求")
spot = spot.copy()
spot["observed_time_utc"] = pd.to_datetime(
    pd.to_numeric(spot["timestamp"], errors="raise"), unit="ms", utc=True, errors="raise",
)
print(spot[["symbol", "last_price", "prev_close", "observed_time_utc"]]
      .to_string(index=False))
book = qd.depth.get("600519.SH")
```

这段代码使用占位配置示范访问，不会证明时间戳语义已经自动核实。需对照接口定义判断它表示哪种行情时刻，再与应用接收时间比较；不能把字段名称当成经过测量的端到端延迟。

快照扩展列包括 `ext.change_pct/amplitude/turnover_rate`这类指标。展示百分比之前应核对小数比例、分母和缺失值，避免把0.03误当成0.03%或在其他数据源的百分数上再次乘100。

五档盘口涉及 `bid_prices/bid_volumes/ask_prices/ask_volumes`。它的返回容器以SDK版本契约为准，这里不猜测层级。研究之前还需检查四组档位是否有效，空档与真实零量不能混为一谈。

##### 4. 全市场“拿到了”之后还要检查什么

```python
market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if market is None or market.empty:
    raise ValueError("整池没有返回记录")
if "symbol" not in market.columns:
    raise ValueError("整池缺少证券标识")
if market["symbol"].isna().any() or market["symbol"].duplicated().any():
    raise ValueError("标识缺失或重复，不能直接筛选")
print("本次样本数", len(market))
```

样本数应来自真实返回，而不是用历史全市场数量写死。之后还要看覆盖边界、更新时间分布、无效价格和缺失记录。不同股票最近一次成交时间可能不同，不能只看请求在同一秒返回就认定完全同步。

`symbols=`表示指定证券，`universes=`表示标的池，二者不能一起传。所给SDK路由约定中，symbols不超过20或universes不超过5时走GET，超过后自动使用POST。接入时应核对所用版本，业务无需自行拼REST请求；HTTP方法变化也没有增加数据授权或调用预算。

##### 5. 为什么五档和连续快照仍然不是逐笔

快照之间发生了多少笔成交、按什么顺序发生，并不能由两次状态差可靠还原。盘口展示某个时点的几个委托档位，也不能保证那些数量在下单时仍存在。它们适合不同的观察任务，不应被描述成完整的逐笔事件流。

即使要做委比、委差或封板识别，也需要先定义有效档位、停牌和价格精度，以及“曾触及限价”与“持续封板”的差别。不能因为接口有五档，就把这些业务结论写成已经验证。

| 若你主要做这件事 | 优先补齐哪种验证 |
| --- | --- |
| 日频历史研究 | 覆盖、复权、清洗与复现，不必先引入实时复杂度 |
| 单只盯盘、分钟观察 | 数据年龄、会话状态与失败处理 |
| 全市场扫描 | 整池权限、样本完整性与频率预算 |
| 高频或逐笔研究 | 专门低延迟、逐笔事件与时间精度契约 |

“本文示例不提供逐笔”也不等于所有第三方工具永远没有相关产品。选型应回到具体服务，而不是用一张简化表替代当前文档核查。

##### 6. 常见问题 FAQ

**Q：1. 个人是否一定可以直接使用全部实时数据？**

**A：** 需要按实际账户、Key、市场和用量授权确认。技术调用形式简单不等于没有权限边界，本文也没有核验当前计费政策。

**Q：2. 约3秒刷新能作为策略的延迟假设吗？**

**A：** 不宜直接使用。它是材料里的历史快照描述，不是当前时延上限；策略应结合实际数据时间、接收时间和执行时点，评估自己的可知信息。

**Q：3. 多保存一些快照，能否拼出Level-2逐笔成交？**

**A：** 采样会漏掉中间事件，不能可靠恢复全部成交顺序。若研究依赖逐笔或盘口事件流，应验证专门的数据契约，而不是把快照近似包装成逐笔。

##### 7. 小结

实时API是否适合你，要由任务边界和验证结果决定。先区分状态数据与事件数据，再检查时间、档位、范围和故障，才有可能做出可解释的选择。

##### 8. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

### 第2篇 · 15:00

<!-- article:2026-12-09_1500_C_csdn -->
#### CSDN

来源：Sheet2 第77行｜如何用 Python 计算信息比率（IR）和跟踪误差？

标题：信息比率与跟踪误差怎样算：先对齐收益区间，再谈年化

摘要：完整计算股票相对沪深300的主动收益、252年化跟踪误差与IR，先对齐价格区间处理停牌，保留历史数值和基准/样本解释。

正文：

**一句话回答：** 在相同交易区间上计算个股减基准的日主动收益，以均值乘252得到算术年化主动收益、样本标准差乘√252得到跟踪误差，再相除为IR；停牌缺口不能只靠事后dropna解决，高IR也不证明不是运气。

##### 1. 绝对收益与相对收益回答不同问题

一段时间股票涨20%、基准涨25%，按区间累计收益比较仍然落后。评价相对表现时，需要同时看偏离基准的收益和波动，而不只是股票本身的涨跌。

主动收益是同一期个股或组合收益减基准收益；跟踪误差是这组主动收益的波动；IR则把主动均值与这份波动联系起来。它不是直接识别投资能力的检验，也不能由一个历史数值推断未来是否值得持仓。

本例保留600519.SH与000300.SH各500根日线、252年化与ddof=1设置，没有实际取数或计算当前表现。

##### 2. 获取证券和基准价格

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
stock = qd.klines.get("600519.SH", period="1d", count=500,
                      adjust="forward", to_dataframe=True)
bench = qd.klines.get("000300.SH", period="1d", count=500,
                      adjust="none", to_dataframe=True)
```

000300.SH作为沪深300示例，000905.SH可作为另一种基准选择示例，但不能只按“大盘/小盘”标签机械决定基准。应依据策略目标、可投资范围、币种、费用和收益定义选择。

本例使用股票前复权价格和指数价格序列，不将它们声称为包含全部现金分红、税费的总收益数据。价格指数与全收益指数的区别，会影响相对评价；使用真实组合净值时，也应统一这些口径。

##### 3. 先把价格放到同一参考日历

```python
def close_series(frame, expected_symbol):
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("没有完整价格记录：" + expected_symbol)
    k = frame.copy()
    if "symbol" in k and not k.symbol.astype(str).eq(expected_symbol).all():
        raise ValueError("证券身份不符")
    dates = pd.to_datetime(k.trade_date, format="%Y-%m-%d", errors="raise")
    if dates.duplicated().any():
        raise ValueError("价格日期重复")
    values = pd.to_numeric(k.close, errors="coerce")
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("价格存在缺失、非有限或非正值")
    return pd.Series(values.to_numpy(), index=pd.DatetimeIndex(dates),
                     name=expected_symbol).sort_index()


s = close_series(stock, "600519.SH")
b = close_series(bench, "000300.SH")
# 参考窗口以内，股票若有基准缺少的交易日，应先核查日历完整性
inside = s.loc[(s.index >= b.index.min()) & (s.index <= b.index.max())]
if len(inside.index.difference(b.index)):
    raise ValueError("基准日期有缺口或日历冲突，不能静默配对")
prices = pd.DataFrame({"benchmark": b}).join(s.rename("stock"), how="left")
# 不前向填充停牌或缺失价格，再在同一参考区间内计算收益
returns = prices.pct_change(fill_method=None)
pair = returns.dropna(subset=["stock", "benchmark"])
active = pair["stock"] - pair["benchmark"]
print("基准价格观察数", len(prices), "有效配对收益数", len(pair))
print("股票价格缺失日期数", int(prices.stock.isna().sum()))
```

如果先在股票自己的稀疏日期上pct_change，复牌日可能得到跨多个交易日收益，而基准却是单日收益。之后concat再dropna，只能对齐终点标签，不能修复起点不同的问题。

这里先按基准观察日期放置价格，禁用填充，因此股票缺失日及缺失后的首个跨缺口区间不会进入单期配对。没有凭空给停牌日生成价格或零收益。基准序列自身是否覆盖连续交易日，还需对照可信交易日历确认；本文未发明SDK日历接口。

##### 4. 在同一频率下年化

```python
TRADING_DAYS = 252


def information_ratio(active_returns, annual_periods=252):
    x = pd.Series(active_returns, dtype=float)
    if len(x) < 2 or not np.isfinite(x).all() or annual_periods <= 0:
        raise ValueError("主动收益样本不足或无效")
    mean_annual = float(x.mean() * annual_periods)
    tracking_error = float(x.std(ddof=1) * np.sqrt(annual_periods))
    ratio = mean_annual / tracking_error if tracking_error > 0 else np.nan
    return {"arithmetic_annual_active": mean_annual,
            "annual_tracking_error": tracking_error, "IR": ratio,
            "observations": len(x)}


result = information_ratio(active, TRADING_DAYS)
print("算术年化主动收益%", round(result["arithmetic_annual_active"] * 100, 2))
print("年化跟踪误差%", round(result["annual_tracking_error"] * 100, 2))
print("IR", round(result["IR"], 3), "样本数", result["observations"])
```

分子是日主动收益算术均值乘252，不是区间累计超额收益的CAGR。分母使用样本标准差ddof=1，不要与总体标准差或另一种频率混用。若换成周收益，应更换相应年期数并重新定义配对区间，不能继续乘252。

跟踪误差为零时，IR不应被当作无限优异；即使主动均值不为零，这种分母退化也需要单独解释，所以返回NaN。平方根年化也依赖对序列性质的假设，明显自相关和非平稳性下不宜无条件外推。

##### 5. 经验区间与历史示例的边界

| IR范围 | 有限的样本描述 | 不能直接推导 |
| --- | --- | --- |
| >0.5 | 某些经验框架认为相对均值/波动比较高 | 必定优秀、不是运气或未来继续有效 |
| 0至0.5 | 在TE>0时主动算术均值非负、比值较低 | 已证明稳定跑赢或风险可忽略 |
| <0 | 所定义样本的主动算术均值为负 | 必须减仓、未来一定落后 |

一份标注2026-10-05的历史演示记录，在499个配对收益观察上给出算术年化主动收益约−15.65%、年化跟踪误差约23.66%、IR约−0.662。数值属于历史输入，不是当前结果；显示值已四舍五入，不应再以两项显示数硬求逐位一致。

负IR表达该口径下的平均主动收益偏负，不自动等同于区间复合累计收益必然落后，更不能推出某只股票“不该重仓”。历史SDK号0.1.4只说明当时记录，不作为当前QuantDash版本要求。

##### 6. 指标解释与样本选择

夏普比率常用同频收益减无风险收益，再除以自身收益波动；IR则使用相对基准的主动收益及其波动。两者的分子、分母和评价目标不同，不应把自身波动塞进IR或把年无风险利率直接减日收益。

追踪指数的任务可能希望偏离较小，但零TE不代表没有投资风险。主动策略则需要结合超额目标和风险预算，不能只追求一个最大比率。基准选择、样本期、费用与数据修订都可能显著改变结果。

##### 7. 常见问题 FAQ

**Q：1. IR与夏普究竟差在哪里？**

**A：** 前者以基准为参照，波动也是主动收益的波动；后者通常以无风险收益为参照，分母是自身收益波动。先统一收益频率，再按评价目标选择，二者不可直接混算。

**Q：2. 跟踪误差越小是否总是越好？**

**A：** 贴近指数和主动获取超额是不同目标。小TE表示偏离波动小，不保证收益高、绝对风险小或样本外稳定，分母为零时比率也不可正常解释。

**Q：3. 单股与指数、批量比较的访问条件相同吗？**

**A：** 需要按实际账户核对市场、指数、批量与数量权限。本地统计不访问服务，本文未核实免费额度或套餐，不能由一次单只成功推导全部可用。

##### 8. 小结

信息比率的可靠性从收益区间开始，而不是从除法开始。先证明两边收益覆盖相同区间，再说明年化、基准和样本限制，才能让IR成为有含义的历史相对表现描述。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第56行｜批量取数比循环单取快多少？用 AlphaFeed klines.batch 给多股票取数提速

标题：klines.batch怎样评估提速：同等工作量、完整性与并发预算

摘要：完整展示分标的字典、五只250根循环与batch同等结果计时、50/8并发参数及全A200分块60根流程，保留缺项、重试与混合市场边界。

正文：

**一句话回答：** batch可集中组织分块与并发，减少串行网络等待，但提速倍数必须在参数、数据范围和返回完整性相同的条件下测量；缺键、空表、重试与限频都应进入记录，不能把一次批量调用当成单个HTTP请求或保证整批成功。

##### 1. 串行等待与请求频率不是同一个问题

循环逐只请求时，网络往返和序列化等待会累加。并发可能压缩这些等待，也可能更快触及单位时间的访问限制。串行不天然更容易429，并发也不天然更安全，两者都需要服从相同授权和请求预算。

SDK提供批量入口，通常会在内部组织请求和分批；一次函数调用不代表只发一个网络请求。能减少多少时间，取决于标的数、返回量、网络、缓存、服务限额和恢复过程，本文没有实际测量，不报告新的提速倍数。

下面保留五只股票各250根前复权日线、batch_size=50/max_workers=8示例，以及全市场200一组、每只60根的独立流程。

##### 2. 先拿到分标的字典并核对缺项

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]


def inspect_result(result, requested):
    if not isinstance(result, dict):
        raise TypeError("预期dict{symbol: DataFrame}")
    valid, missing = {}, []
    for symbol in requested:
        frame = result.get(symbol)
        if (frame is None or frame.empty
                or not {"trade_date", "close"}.issubset(frame.columns)):
            missing.append(symbol)
            continue
        k = frame.copy().sort_values("trade_date").reset_index(drop=True)
        if k.trade_date.duplicated().any():
            raise ValueError("重复交易日期：" + symbol)
        k["close"] = pd.to_numeric(k.close, errors="raise")
        if k.close.isna().any() or (k.close <= 0).any():
            raise ValueError("收盘价缺失或非正：" + symbol)
        valid[symbol] = k
    return valid, missing


data = qd.klines.batch(codes, period="1d", count=250,
                       adjust="forward", to_dataframe=True)
accepted, missing = inspect_result(data, codes)
print(type(data), list(data.keys()))
if "600519.SH" in accepted:
    print(accepted["600519.SH"][["trade_date", "close"]].tail(2).to_string(index=False))
for symbol in codes:
    if symbol not in accepted:
        continue
    k = accepted[symbol]
    interval_return = k.close.iloc[-1] / k.close.iloc[0] - 1
    print(symbol, "记录数", len(k), "价格区间变化", f"{interval_return:+.2%}")
print("缺失标的", missing)
```

按请求codes遍历可以保留需要的顺序，不能把字典的返回顺序当成证券映射依据。区间变化只描述实际返回的首末价格，不保证每只都250根或处于相同日期范围，更不是含费用的策略收益。

##### 3. 计时必须比较同等返回结果

```python
import time


def timed(function):
    start = time.perf_counter()
    output = function()
    return output, time.perf_counter() - start


loop_data, loop_seconds = timed(lambda: {
    symbol: qd.klines.get(symbol, period="1d", count=250,
                           adjust="forward", to_dataframe=True)
    for symbol in codes
})
batch_data, batch_seconds = timed(lambda: qd.klines.batch(
    codes, period="1d", count=250, adjust="forward", to_dataframe=True,
))
loop_valid, loop_missing = inspect_result(loop_data, codes)
batch_valid, batch_missing = inspect_result(batch_data, codes)
equivalent = not loop_missing and not batch_missing
if equivalent:
    equivalent = all(
        loop_valid[symbol][["trade_date", "close"]].equals(
            batch_valid[symbol][["trade_date", "close"]])
        for symbol in codes
    )
print("循环耗时秒", loop_seconds, "批量耗时秒", batch_seconds)
if equivalent and batch_seconds > 0:
    print("同等日期/收盘结果下的本次比值", loop_seconds / batch_seconds)
else:
    print("返回工作量或价格未对齐，不将耗时比称为等效提速")
```

这只是计时方法示例，不是本次测量输出。严格基准测试还需比较完整字段和数值、记录缓存与重试次数，最好在已收盘稳定数据上进行。请求顺序本身可能让后一组受益于缓存，盘中末根变化也可能使两组价格不同。

不能因少返回一些股票而宣布更快。批量内部重试会计入总耗时，异常中断也必须报告；不要只保留最快的一次结果或忽略失败样本。

##### 4. 并发参数需要和账号预算一起看

```python
tuned = qd.klines.batch(codes, period="1d", count=250,
                        adjust="forward", to_dataframe=True,
                        batch_size=50, max_workers=8)
tuned_valid, tuned_missing = inspect_result(tuned, codes)
print("调参后有效标的", len(tuned_valid), "缺项", tuned_missing)
```

| 参数 | 本例 | 核对重点 |
| --- | --- | --- |
| batch_size | 50 | 每块标的数，影响请求体与响应规模 |
| max_workers | 8 | 并发上限，不是每秒请求数 |
| adjust | forward | 研究口径固定，跨事件与版本留档 |
| to_dataframe | True | 分标的表结构，仍需空值与类型检查 |

历史讨论中的8至16并发只是可调范围示例，不是所有账号的推荐值。应从实际许可负载和保守规模开始，观察总请求数、429和耗时；提高并发不一定提高有效吞吐量。

SDK内置对部分429/5xx的有限退避重试可以减少样板代码，但不保证最终成功。外层再次循环重试会放大请求预算，鉴权、参数和权限问题也不应当作暂时故障反复发送。

##### 5. 全A分块与混合市场的边界

```python
quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if quotes is None or quotes.empty or "symbol" not in quotes:
    raise ValueError("股票池未读取完成")
if quotes.symbol.isna().any() or quotes.symbol.duplicated().any():
    raise ValueError("清单含缺失或重复代码")
all_codes = quotes.symbol.astype(str).tolist()
all_data, all_missing = {}, []
CHUNK = 200
for offset in range(0, len(all_codes), CHUNK):
    requested = all_codes[offset:offset + CHUNK]
    part = qd.klines.batch(requested, period="1d", count=60,
                           adjust="forward", to_dataframe=True)
    valid, missing = inspect_result(part, requested)
    all_data.update(valid)
    all_missing.extend(missing)
    print("已返回有效表", len(all_data), "目标总数", len(all_codes))
print("最终缺项", all_missing)
```

这个独立任务用60根，而前面的计时用250根，不能将两段耗时直接比较。几千只全部保存在内存只是演示形态，实际大规模任务可每块落盘或流式处理；200至500一块也需要结合数据量和配额评估。

所给SDK支持在codes里混合 `.SH/.SZ/.HK/.US`等标准标识，但跨市场可能有不同日历、字段单位与amount可用性。混合调用成功不等于可以直接比较各自的量额或同一日期标签。

部分标的可能缺键或空表，需要单独记录；也可能发生整次调用的鉴权、网络或服务异常，不能保证任何失败都被隔离成一只股票的空结果。代码没有吞掉整批异常后宣称完成。

##### 6. 常见问题 FAQ

**Q：1. 返回顺序必须和codes一致吗？**

**A：** 用标准代码作为键访问更可靠。需要展示顺序时，按自己的codes遍历，再检查该键与DataFrame是否存在，不根据字典位置猜标的。

**Q：2. 能把A股、港股、美股放进同一批吗？**

**A：** 在所给标准代码契约与实际权限允许时可以组织混合请求。之后仍需按市场核对时间、单位、价格口径和缺失，不能将接入统一误当成数据语义统一。

**Q：3. 一只失败是否保证不影响整批？**

**A：** 部分结果可能通过缺键或空表表达，其他成功表仍可处理，但整次异常同样可能发生。必须同时记录缺项与调用错误，不能把任何失败都假定为已隔离。

**Q：4. 小批量或全市场是否一定免费？**

**A：** 取数权限、数量和频率由实际账户及官方当前说明决定。本文没有核验免费范围，计时和DataFrame运算本身也不代表远端调用没有用量。

##### 7. 小结

批量提速应以有效、完整的工作量衡量。保留计时条件、返回缺项和重试成本，再控制并发与分块，才能知道减少的是等待时间，而不是悄悄减少了数据或验证。

##### 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第77行｜如何用 Python 计算信息比率（IR）和跟踪误差？

标题：跑赢基准是否稳定，为什么不能只看一个信息比率？

摘要：从相对收益评价出发说明IR输入边界，完整展示价格日历配对、年化统计与历史例子，区分样本比率、累计收益和投资能力。

正文：

**一句话回答：** IR用主动收益均值与主动收益波动比较相对表现，但前提是股票和基准的每个收益覆盖相同时间区间；年化、停牌处理和基准定义若不一致，一个看似精确的数字也不能证明投资能力或未来表现。

##### 1. 涨了20%，仍可能没有达到相对目标

股票涨20%，同一段基准涨25%，按这段累计结果看仍落后于基准。信息比率希望进一步描述：平均主动收益相对于偏离基准的波动有多大。它比只看绝对涨幅多了一层参照，但没有直接把“能力”和“运气”分离出来。

主动收益是同期股票或组合收益减同期基准收益；跟踪误差衡量主动收益的波动。IR把两者联系起来，读数会受到基准、样本期、成本和数据处理影响。历史高值不能自动兑换成未来优势。

以下沿用600519.SH与沪深300 000300.SH各500根日线，使用252与样本标准差，不提供任何当前行情成绩。

##### 2. 先确定价格序列代表什么

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
security = qd.klines.get("600519.SH", period="1d", count=500,
                         adjust="forward", to_dataframe=True)
reference = qd.klines.get("000300.SH", period="1d", count=500,
                          adjust="none", to_dataframe=True)
```

股票使用前复权价格，指数在本例取未作股票式复权的价格序列。它们不等同于已经覆盖全部现金分红和费用的总收益。实际评价基金或组合时，应看净值是否扣费、基准是否含分红、币种和投资范围是否一致。

可以研究000905.SH等其他基准，但不应为了让IR更好看而临时挑一个容易跑赢的参照。基准应先与策略目标和可投资范围匹配，再计算结果。

##### 3. 终点日期相同，收益起点未必相同

一只股票缺少某几天记录时，直接在它自己的日期索引上算pct_change，复牌日得到的可能是多日变化。基准当天那一格却是单日变化，两者即使日期标签相同也不能直接相减。事后dropna无法修复已经算错的区间。

```python
def prices_by_date(table, symbol):
    if table is None or table.empty or not {"trade_date", "close"}.issubset(table.columns):
        raise ValueError("缺少价格字段：" + symbol)
    if "symbol" in table and not table.symbol.astype(str).eq(symbol).all():
        raise ValueError("返回证券与预期不符")
    dates = pd.to_datetime(table.trade_date, format="%Y-%m-%d", errors="raise")
    if dates.duplicated().any():
        raise ValueError("同一证券日期重复")
    values = pd.to_numeric(table.close, errors="coerce")
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("价格不是有效正数")
    return pd.Series(values.to_numpy(), index=pd.DatetimeIndex(dates), name=symbol).sort_index()


stock_close = prices_by_date(security, "600519.SH")
bench_close = prices_by_date(reference, "000300.SH")
in_range = stock_close.loc[(stock_close.index >= bench_close.index.min())
                            & (stock_close.index <= bench_close.index.max())]
if len(in_range.index.difference(bench_close.index)):
    raise ValueError("基准观察日期与股票日期冲突，先核对日历")
aligned_prices = pd.DataFrame({"benchmark": bench_close}).join(stock_close.rename("stock"))
aligned_returns = aligned_prices.pct_change(fill_method=None)
paired = aligned_returns.dropna(subset=["stock", "benchmark"])
active_returns = paired.stock - paired.benchmark
print("参考价格行数", len(aligned_prices), "有效同区间收益", len(paired))
print("股票缺失价格数", int(aligned_prices.stock.isna().sum()))
```

这套处理先对齐价格，再计算同一参考区间收益，不填补停牌价格。股票缺失日和缺失后的跨缺口变化不会被误用成单日收益。它仍需要可信交易日历帮助确认基准没有漏掉交易日，不能仅因参考序列连续有行号，就断言每格都是完整的一天交易。

记录缺失数量也很重要。如果最终样本只剩少数日期，应先解释样本选择，而不是只留下一个IR。无效值不能因为影响结果不好看就被随意删除。

##### 4. 分子与分母必须同频年化

```python
def ir_report(active, annual_periods=252):
    series = pd.Series(active, dtype=float)
    if len(series) < 2 or not np.isfinite(series).all() or annual_periods <= 0:
        raise ValueError("有效主动收益不足")
    annual_mean = float(series.mean() * annual_periods)
    annual_te = float(series.std(ddof=1) * np.sqrt(annual_periods))
    ir = annual_mean / annual_te if annual_te > 0 else np.nan
    return {"annual_arithmetic_active": annual_mean,
            "annual_tracking_error": annual_te,
            "information_ratio": ir, "sample_size": len(series)}


metrics = ir_report(active_returns, 252)
print("算术年化主动收益%", round(metrics["annual_arithmetic_active"] * 100, 2))
print("跟踪误差年化%", round(metrics["annual_tracking_error"] * 100, 2))
print("IR", round(metrics["information_ratio"], 3))
print("有效样本", metrics["sample_size"])
```

这里使用日主动收益均值乘252和样本标准差乘√252，不把分子叫作复合年化超额收益。若输入是周或月，年期数需要相应调整；若序列具有明显自相关，简单平方根年化也可能不足以准确表达风险。

TE=0时返回NaN，不应把它包装成无限好的IR。相同基准的复制组合可能同时均值和波动接近零，比率本身没有可稳定解释的意义。

| 计算对象 | 本文定义 | 避免混入的其他口径 |
| --- | --- | --- |
| 主动收益 | 同期股票收益减基准收益 | 不同起点的多日/单日差 |
| 年化主动均值 | mean×252 | 区间累计收益或CAGR |
| 跟踪误差 | std(ddof=1)×√252 | 自身收益波动或不同频率std |
| IR | 主动均值年化/TE年化 | 不经验证的能力评分 |

##### 5. 历史读数可以说明什么

一份标注2026-10-05的历史演示给出499个配对收益观察，算术年化主动收益约−15.65%、TE约23.66%、IR约−0.662。这些数字并非本文新计算，记录里的SDK号0.1.4也不是当前安装要求。展示值有舍入，不能再据显示的两个百分数要求第三项逐位重现。

| 经验范围 | 更谨慎的读法 |
| --- | --- |
| IR>0.5 | 某些框架会视作较高的样本相对均值/波动，但仍需看样本与误差 |
| 0至0.5 | 在TE为正时，主动算术均值非负，比率不高 |
| IR<0 | 此定义下的主动算术均值为负，不构成未来方向判断 |

负主动算术均值与区间复合累计收益不是同一个数学量，不能永远互相替代。更不能由一次负IR直接推出该股票以后不该持有，或由一次高IR认定不是运气。

##### 6. IR和夏普，分母为什么不同

夏普比率通常比较收益相对无风险收益的均值，并除以自身收益波动；IR用的是相对某个市场或策略基准的主动收益。无风险收益也要与日、周等输入频率一致，不能拿全年利率直接减每天收益。

对被动跟踪目标，小TE可能符合“贴近基准”的要求；对主动目标，需要同时看超额与跟踪风险预算。任何一种目标，都不能用低TE推导绝对风险低，也不能只靠提高一个比值代替样本外验证。

##### 7. 常见问题 FAQ

**Q：1. 信息比率是不是夏普换一个名字？**

**A：** 不是。参照对象和波动定义都不同：IR看相对指定基准，夏普通常看相对无风险收益。先明确评价任务，再统一频率和计算口径。

**Q：2. 是不是跟踪误差越低就越优秀？**

**A：** 低偏离适合某些跟踪目标，但不保证高收益或低绝对风险；主动策略还要评价主动均值与约束。分母退化时，IR甚至可能无法解释。

**Q：3. 批量给股票排名是否与单股计算权限相同？**

**A：** 本地公式相同，取数规模与访问条件未必相同。需按当前账户核对指数、批量、整池和频率，本文不保证免费范围或套餐。

##### 8. 小结

IR先是一个有严格输入口径的统计量，之后才可能成为评价工具。让价格与收益区间一致、清楚说明年化和基准，再保留样本限制，才能避免被一个漂亮的数字误导。

##### 9. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-09_1300_D_csdn -->
#### CSDN

来源：Sheet2 第71行｜从 baostock 迁移到 AlphaFeed：接口对照与代码迁移指南

标题：从baostock迁移行情代码：会话、证券代码、复权和类型逐项对照

摘要：逐项迁移baostock会话、证券前缀、周期、复权与类型，保留完整历史查询/退出及QuantDash日线、快照、盘口、整池和多市场示例。

正文：

**一句话回答：** 可将baostock的历史K线链路映射到QuantDash的klines.get，减少逐行读取和部分字段适配；迁移仍需处理sh./sz.前缀、日期窗口、数值单位和复权差异，快照、五档及多市场应作为单独能力验收，而不是改完包名就算完成。

##### 1. 先明确为什么需要迁移

如果现有任务只是A股历史日线研究，且数据质量和使用条件满足要求，没有必要仅为换工具而迁移。baostock的登录、历史查询和复权因子链路有自己的使用场景，不应被简单描述为过时或不可靠。

需要增加行情快照、盘口、整池访问或其他市场时，可以评估另一套契约。这里讨论QuantDash的K线、快照、盘口与元数据接口，不据此承诺完整财务和另类数据覆盖，也不把调用简短等同于没有访问权限要求。

本文保留2024年baostock前复权日线与250根QuantDash前复权示例，并列出分钟线和复权参数映射；所有代码均未实际运行。

##### 2. 迁移清单先于代码替换

| 需求 | baostock常用写法 | QuantDash示例 | 需额外核验 |
| --- | --- | --- | --- |
| 会话 | `bs.login()/bs.logout()` | `QuantDash()` | 无需这组会话函数，但仍需Key和授权 |
| 历史K线 | `query_history_k_data_plus` | `klines.get` | 日期窗口和字段语义 |
| 前后复权 | `adjustflag` | `adjust` | 因子、锚点与数据版本 |
| 分钟线 | `frequency="5"/"15"/"30"/"60"` | `period="5m"/"15m"/"30m"/"60m"` | 支持范围与回溯深度 |
| 实时快照 | 不从历史查询推定实时能力 | `quotes.get` | 数据年龄及实际访问条件 |
| 五档盘口 | 按当前接口范围确认 | `depth.get` | 档位、数量和时间含义 |
| 全A快照 | 不把逐股历史遍历当实时整池 | `universes="CN_Stock"` | 整池授权和完整性 |
| 美股/港股 | 对具体工具现行覆盖核实 | `AAPL.US / 00700.HK` | 市场字段、单位和日历 |

将常见历史定位写清楚，比对第三方所有现行功能作绝对否定更稳妥。迁移的价值应由真实需求与验收结果决定。

##### 3. 完整保留baostock查询与退出流程

```bash
python -m pip install baostock quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
import baostock as bs
import pandas as pd

login_result = bs.login()
if login_result.error_code != "0":
    raise RuntimeError("baostock登录未成功，停止查询")
try:
    response = bs.query_history_k_data_plus(
        "sh.600519", "date,code,open,high,low,close,volume,amount",
        start_date="2024-01-01", end_date="2024-12-31",
        frequency="d", adjustflag="2",
    )
    if response.error_code != "0":
        raise RuntimeError("历史查询未成功，请记录脱敏错误并核对条件")
    rows = []
    while response.error_code == "0" and response.next():
        rows.append(response.get_row_data())
    if response.error_code != "0":
        raise RuntimeError("逐行读取时发生错误，不把部分结果当完整历史")
    old = pd.DataFrame(rows, columns=response.fields)
    if old.empty:
        raise ValueError("指定历史范围无记录")
    for field in ["open", "high", "low", "close", "volume", "amount"]:
        old[field] = pd.to_numeric(old[field], errors="raise")
    print(old[["date", "code", "close"]].tail().to_string(index=False))
finally:
    bs.logout()
```

返回字段需要按实际字符串内容转换，空白或异常值不能直接当作0。先检查查询错误，再进入next循环；使用短路 `and`，避免在错误条件下仍然求值读取操作。finally保证查询或类型转换失败后也结束这次登录会话。

##### 4. 替换为明确的日线契约

```python
from quantdash import QuantDash

qd = QuantDash()
new = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
fields = {"symbol", "trade_date", "open", "high", "low", "close", "volume", "amount"}
if new is None or new.empty or not fields.issubset(new.columns):
    raise ValueError("新的行情结果未满足字段契约")
new = new.sort_values("trade_date").reset_index(drop=True)
for field in ["open", "high", "low", "close", "volume", "amount"]:
    if not pd.api.types.is_numeric_dtype(new[field]):
        raise TypeError("字段类型与数值契约不符：" + field)
print(new[["symbol", "trade_date", "close"]].tail().to_string(index=False))
```

这段取数没有调用baostock式login/logout，但凭证、权限与错误处理仍存在。带类型DataFrame可以减少重复转换，不应取消空值、单位和范围检查。

前一段指定2024-01-01至2024-12-31，后一段请求最近250根，两段不是相同时间区间。比较时必须先对齐证券与共同交易日，再解释复权或字段差异，不能直接比较最后一行或同一行号。

##### 5. 前缀、周期与复权分别映射

```python
import re


def convert_code(code):
    match = re.fullmatch(r"(sh|sz)\.(\d{6})", code.lower())
    if match is None:
        raise ValueError("仅演示已确认的sh./sz.六位A股代码，不猜其他市场")
    exchange, number = match.groups()
    return number + "." + exchange.upper()


print(convert_code("sh.600519"))
print(convert_code("sz.000001"))
metadata = qd.instruments.get(symbols=["600519.SH", "000001.SZ"], to_dataframe=True)
```

转换规则只处理明确的格式，不能验证证券确实存在。需要结合元数据确认身份与交易所；北交所、指数或其他证券类型不能无条件套用这段映射。统一后缀减少一部分转换，却没有让跨市场日历与单位自动相同。

| baostock adjustflag | 含义 | QuantDash adjust |
| --- | --- | --- |
| `"3"` | 不复权 | `"none"` |
| `"2"` | 前复权 | `"forward"` |
| `"1"` | 后复权 | `"backward"` |

此外，所述SDK还有 `forward_additive/backward_additive`加法调整，与三种基本取值构成五种方式。价格差与收益比例研究可能需要不同口径，不能仅因名称相近就强行逐值相等。

分钟周期的对应形式为5→5m、15→15m、30→30m、60→60m。频率和复权参数是两个独立维度，实际覆盖与历史深度仍需核验；不能把日线窗口的能力直接外推到分钟线。

##### 6. 新增快照、盘口和整池时分步验证

```python
single = qd.quotes.get(symbols="600519.SH", to_dataframe=True)
book = qd.depth.get("600519.SH")
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
us_daily = qd.klines.get("AAPL.US", period="1d", count=120,
                         adjust="forward", to_dataframe=True)
hk_daily = qd.klines.get("00700.HK", period="1d", count=120,
                         adjust="forward", to_dataframe=True)
```

这些调用是按需独立示例，不应一次开启所有未获准能力。quotes使用关键字参数，symbols与universes互斥；盘口的五档结构不等于逐笔。历史约3秒刷新不作为当前承诺，整池一行调用也不保证样本完整或更新时间一致。

跨源迁移还应核对成交量、成交额单位，保留复权因子或相关数据快照。SDK提供调整方式或除权因子能力，并不意味着只凭一个因子列就能自行重建全部公司行为处理；具体因子接口不在这里猜测。

##### 7. 常见问题 FAQ

**Q：1. 历史日线已经够用，还有必要迁吗？**

**A：** 应看新增需求。现有工具满足A股历史研究时可以保留；需要快照、盘口或多市场时，再对相应接口作最小验证，而不是先整体替换再发现缺项。

**Q：2. sh./sz.怎样转换最可靠？**

**A：** 明确的sh.600519、sz.000001可变为600519.SH、000001.SZ，但字符串转换不证明标的身份。对超出映射范围的代码应停止并查元数据，不通过猜前缀批量扩张。

**Q：3. 两边复权为什么可能对不上？**

**A：** 日期窗口、因子定义、锚点或修订都可能不同。先对齐输入再检查差异，最终保持下游使用同一口径、同一版本，并留存可复现数据。

##### 8. 小结

迁移不是删除login/logout后就结束。把证券、周期、日期窗口、复权和数值契约逐一映射，再对新增能力独立验收，才能知道哪些维护工作确实减少了，哪些仍然必须保留。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

<!-- article:2026-12-09_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第53行｜如何用 Python 计算 DMA 平行线差指标？

标题：DMA平行线差怎样计算：10/50/10参数、零轴和交叉分开判断

摘要：完整实现10/50/10 DMA和AMA，分开识别信号线交叉、零轴与均值位置，处理59根AMA预热、60根交叉及五标的批量缺项。

正文：

**一句话回答：** DMA是短期简单均线减长期简单均线，AMA是该差值的m期简单均线；用10/50/10示例计算时，应区分DMA/AMA交叉与DMA零轴交叉，等待完整预热并检查两根有效值，不能把差值直接称为价格加速度或交易收益。

##### 1. 均线差描述的是位置关系

一条均线很难同时表达短期价格相对长期平均的位置。DMA把两条简单均线相减，差值为正表示短期均值高于长期均值，负值则相反；AMA再把这个差值平滑，作为另一种比较基准。

公式为 `DMA = SMA(close, short) - SMA(close, long)`，`AMA = SMA(DMA, m)`。它是均线差和信号线，不是物理意义上的速度或加速度。差值扩大也要结合正负方向理解，不能笼统写成趋势一定增强。

本文用250根前复权日线展示指标，五只股票各120根用于批量交叉观察，没有进行取数或实际筛选，也没有计算策略收益。

##### 2. 取回数据并显式处理缺失价格

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def prepare(frame):
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("日线为空或必要字段缺失")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("交易日重复")
    close = pd.to_numeric(k["close"], errors="coerce")
    k["close"] = close.where(np.isfinite(close) & (close > 0))
    return k


qd = QuantDash()
df = prepare(qd.klines.get("600519.SH", period="1d", count=250,
                            adjust="forward", to_dataframe=True))
```

无效价格保留NaN，不自动复制上一根来制造交易。日期应使用统一的可排序格式；若输入格式混杂，先按文档解析。复权可以减轻除权事件造成的价格断点，但仍需保存实际数据版本，不能忽略后续修订。

##### 3. 完整实现两级简单均线

```python
def dma(close: pd.Series, short: int = 10, long: int = 50, m: int = 10):
    values = [short, long, m]
    if any(not isinstance(v, int) or isinstance(v, bool) or v < 1 for v in values):
        raise ValueError("窗口必须为正整数")
    if short >= long:
        raise ValueError("本例要求短周期小于长周期")
    difference = (close.rolling(short, min_periods=short).mean()
                  - close.rolling(long, min_periods=long).mean())
    average = difference.rolling(m, min_periods=m).mean()
    return difference, average


df["DMA"], df["AMA"] = dma(df["close"], short=10, long=50, m=10)
print(df[["trade_date", "close", "DMA", "AMA"]].tail(5).to_string(index=False))
```

| 参数/字段 | 本例值或定义 | 需要统一的条件 |
| --- | --- | --- |
| short | 10 | 短期SMA窗口 |
| long | 50 | 长期SMA窗口 |
| m | 10 | DMA再平滑的窗口 |
| DMA | 短均值减长均值 | 与价格有相同量纲 |
| AMA | DMA的m期简单均值 | 此处不是KAMA等自适应均线 |

10/50/10是这里的常见示例，不声称所有软件的所有版本都采用这一默认。跨软件比较，还需一致的均线类型、初始窗口、缺失处理和复权方式。改为5/20/5会改变响应速度，不是仅换一个显示名称。

无缺失时，DMA在第50根首次有效，AMA在第 `50+10-1=59`根首次有效；比较连续两根DMA/AMA交叉最早需要60根。请求120或250根有利于留下观察空间，但中途缺失会重新使窗口无效，不能只检查总行数。

##### 4. 将信号线交叉和零轴交叉分别记录

```python
def signal_flags(k):
    d, a = k["DMA"], k["AMA"]
    both = d.notna() & a.notna()
    pair = both & both.shift(1, fill_value=False)
    golden = pair & d.shift(1).le(a.shift(1)) & d.gt(a)
    dead = pair & d.shift(1).ge(a.shift(1)) & d.lt(a)
    d_pair = d.notna() & d.shift(1).notna()
    zero_up = d_pair & d.shift(1).le(0) & d.gt(0)
    zero_down = d_pair & d.shift(1).ge(0) & d.lt(0)
    return golden, dead, zero_up, zero_down


df["golden"], df["dead"], df["zero_up"], df["zero_down"] = signal_flags(df)
if len(df) >= 2:
    latest = df.iloc[-1]
    print("DMA/AMA交叉", bool(latest.golden), bool(latest.dead))
    print("DMA零轴交叉", bool(latest.zero_up), bool(latest.zero_down))
    if pd.isna(latest.DMA):
        position = "未就绪"
    elif latest.DMA > 0:
        position = "短均值高于长均值"
    elif latest.DMA < 0:
        position = "短均值低于长均值"
    else:
        position = "两均值相等"
    print("均值位置", position)
```

DMA在零轴之下也可能上穿AMA，表示差值相对它自己的平滑值发生变化，不等于已经位于零轴之上。反过来，DMA为正也可能下穿AMA。因此，两类条件可以组合研究，但不能在解释中互相替代。

这里把相等纳入前一根边界，当前根必须严格超过另一侧。NaN不被映射为空头，DMA恰好为零也单列。收盘才形成的信号若用于交易，应安排在之后的可执行时点，本文不创建订单。

##### 5. 五标的120根日线批量观察

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(codes, period="1d", count=120,
                       adjust="forward", to_dataframe=True)
hits, missing = [], []
for symbol in codes:
    try:
        k = prepare(data.get(symbol))
        k["DMA"], k["AMA"] = dma(k["close"])
        if len(k) < 2 or k[["DMA", "AMA"]].tail(2).isna().any().any():
            missing.append((symbol, "有效预热窗口不足"))
            continue
        golden, _, _, _ = signal_flags(k)
        if golden.iloc[-1]:
            hits.append((symbol, k["trade_date"].iloc[-1]))
    except (ValueError, TypeError, KeyError):
        missing.append((symbol, "返回缺失或结构异常"))
print("各标的末根DMA金叉", hits)
print("未完成观察", missing)
```

返回末根不保证属于今天，也不保证不同股票末根日期一致，输出保留日期以便检查。这里仅演示五只股票，不宣称已经跑过全市场。扩大规模时还要核查整池范围、批量完整性与访问频率。

##### 6. 解释与参数的限制

DMA是价格差，同样的数值在不同价格尺度的股票上不必有相同意义。若要做跨证券排序，应先明确是否需要归一化，并重新验证定义，不能将绝对差值直接称为可比强度。

SMA带来滞后，横盘中仍可能反复交叉。ADX等趋势过滤只是可研究的附加条件，不保证消除假信号；参数越多，也越需要防止样本内挑选。均线差变化不是对未来收益的确定预测。

##### 7. 常见问题 FAQ

**Q：1. DMA与MACD的主要区别是什么？**

**A：** 本文DMA使用简单均线差及其简单均线AMA，MACD常用EMA差和DEA。灵敏度与具体参数、初始化有关，不能仅凭指标名称断言哪一个必然更快或更好。

**Q：2. 怎样看待10/50/10和5/20/5？**

**A：** 它们是不同窗口组合，短组合通常响应更快，也可能增加波动与交叉。先固定定义和样本，比较成本及样本外表现，不应只选择历史最好看的参数。

**Q：3. 为什么开头会有很多NaN？**

**A：** 两级滚动窗口需要预热，默认情况下59根才首次产生AMA，60根才可比较一次完整交叉。缺失数据也会使窗口失效，不要补成零后继续发信号。

**Q：4. 单只和批量取数是否有固定免费权限？**

**A：** 本地rolling计算不请求服务，实际取数的市场、数量和频次依据账号权限及官方当前说明。这里没有核验套餐，不作免费范围承诺。

##### 8. 小结

DMA应拆成均值位置、相对信号线变化和零轴变化三个层次理解。明确预热、相等与缺失的处理，再讨论参数和趋势，才能让一段很短的公式变成可核对的指标实现。

##### 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart

---

### 第2篇 · 15:00

<!-- article:2026-12-09_1500_D_csdn -->
#### CSDN

来源：Sheet2 第78行｜如何用 Python 计算 VaR 和 CVaR（在险价值）？

标题：Python 计算 VaR 与 CVaR：历史分位、正态对照和持仓金额换算

摘要：完整计算500根日线的历史VaR与尾均值CVaR、正态对照及100万持仓/10日换算，保留历史示例并说明离散估计、日历和模型限制。

正文：

**一句话回答：** 用一致复权口径的日收盘价计算收益后，历史模拟 VaR 可以取收益下侧 5% 分位数的相反数，CVaR 则估计落入这条尾部后的平均损失。95% VaR 是损失分布的分位阈值，不是一天绝不会超过的最大亏损；两者都依赖样本和模型，不能保证下一天仍满足历史比例。

##### 1. 风险问题要先说清持有期和符号

标准差把向上和向下波动都计入，最大回撤描述某段路径从高点到低点的累计跌幅。VaR 回答的是另一类问题：在指定持有期、置信水平和损失定义下，损失的某个分位数是多少。这里固定为一天、95% 置信水平，用简单收益的相反数作为损失。若收益为 -2%，损失就是 +2%；若收益为 +1%，损失就是 -1%。

VaR 没有说明越过阈值后会有多严重。CVaR 常与 Expected Shortfall（ES，预期损失）联系使用，关注最差尾部的平均水平，因此需要与 VaR 一起看。金融危机暴露过只看分位线、忽略线外损失的问题，但不能把任何一次危机简化成由单个指标造成。估计值再精细，也不能凭空补出样本中没有出现的新风险。

##### 2. 取 500 根日线，得到可核对的日收益

下面依次执行代码块。需要 pandas、NumPy，以及用于取得行情的 SDK。环境变量仅展示占位符，不把真实凭据写入脚本。

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
df = qd.klines.get(
    '600519.SH', period='1d', count=500,
    adjust='forward', to_dataframe=True,
)
if df is None or df.empty:
    raise ValueError('没有返回日线')
required = {'trade_date', 'close'}
if not required.issubset(df.columns):
    raise ValueError('缺少日期或收盘价')
df = df.copy()
df['trade_date'] = pd.to_datetime(df['trade_date'], errors='raise')
df = df.sort_values('trade_date').reset_index(drop=True)
if df['trade_date'].duplicated().any():
    raise ValueError('交易日期重复，需要先核对数据')
close = pd.to_numeric(df['close'], errors='raise').astype(float)
if not np.isfinite(close.to_numpy()).all() or close.le(0).any():
    raise ValueError('收盘价必须为有限正数')
ret = close.pct_change(fill_method=None).dropna()
if len(ret) < 2:
    raise ValueError('收益样本不足')
print('价格根数:', len(df), '收益数:', len(ret))
print('价格起止:', df['trade_date'].iloc[0], df['trade_date'].iloc[-1])
```

完整的 500 根价格通常给出 499 个相邻价格区间收益；请求根数不等于服务端保证返回根数，必须检查实际结果。若日期中存在停牌或行情缺口，相邻两条记录之间可能跨多个交易日。上面的代码不会制造缺失日，也不会把停牌日补成零；用于严格“一日风险”时，应先用可信交易日历核对区间，把跨缺口收益单独处理，不能悄悄算成普通一天。

`adjust='forward'` 用于避免直接把公司行动引起的机械价格缺口当成价格暴跌。它不等于任何供应商都完全相同的含息总收益定义；是否包含分红再投资、复权算法如何处理异常，需要与所用数据口径一致。也可以使用其他经明确验证的一致收益口径，关键是不要混用复权价和未复权价。

##### 3. 历史模拟：先找分位，再看阈值外的平均损失

令下尾概率 `alpha=0.05`，置信水平是 `1-alpha=95%`。不需要拟合正态分布，直接使用观察到的收益样本：

```python
alpha = 0.05
if not 0 < alpha < 1:
    raise ValueError('alpha 必须在 0 和 1 之间')
r = ret.to_numpy(dtype=float)
q_alpha = float(np.percentile(r, alpha * 100, method='linear'))
var_hist = -q_alpha
tail = r[r <= q_alpha]
if tail.size == 0:
    raise ValueError('尾部没有样本')
cvar_hist = -float(tail.mean())
print(f'日 VaR95% = {var_hist * 100:.2f}%')
print(f'日 CVaR95%（阈值尾均值估计）= {cvar_hist * 100:.2f}%')
print('尾部观察数:', tail.size, '全部观察数:', r.size)
```

这里 `method='linear'` 明确了样本分位的插值方式。CVaR 代码对所有不高于该收益分位的观测取平均，因此在同一口径下得到的损失尾均值不小于 VaR。有限样本和并列值会使尾部占比不严格等于 5%；这种阈值条件均值估计，与按概率精确积分、在分位点分配部分权重的 ES 估计可能不同。正式风控报表要写清采用哪一种估计器，不能在不同算法间只比较名称。

一组标记为 2026-10-05、记录 SDK 0.1.4 的历史示例，使用贵州茅台约 500 根价格得到 499 个收益，报告日 VaR95% 为 **2.08%**、CVaR95% 为 **2.90%**。这表示在该历史分布与估计口径下，损失分位阈值和尾均值分别为这两个数；它不是当前行情结果，也不是“未来 95% 的日子一定不超过 2.08%”。历史版本号不构成当前安装要求，运行上述代码得到的样本日期及数值应独立记录。

##### 4. 正态参数法：同一收益序列下的模型对照

若把日收益近似为均值 `mu`、标准差 `sigma` 的正态分布，95% 单尾系数为 `1.6448536269514722`。损失分位可写为 `z*sigma-mu`：

```python
z = 1.6448536269514722
mu = float(ret.mean())
sigma = float(ret.std(ddof=1))
var_norm = z * sigma - mu
print(f'日 VaR95%（正态）= {var_norm * 100:.2f}%')
print(f'日均值 = {mu:.6f}, 样本标准差 = {sigma:.6f}')
```

同一历史示例的正态 VaR 为 **2.54%**，高于历史分位法的 **2.08%**。这个次序不是恒定规律，也不能只凭两个估计值断言这只股票的分布中段究竟如何。样本偏度、厚尾、观察窗和分位估计方式都可能造成差异。正态假设对极端尾部可能过于乐观，但不意味着在每个样本、每个置信水平下计算出的 VaR 都必然更小。

##### 5. 持仓金额与多日近似，分别标清假设

100 万元单一多头持仓的比例风险可以按当前持仓金额线性换算。输出标签应写“分位损失估计”，不要写成绝对最大亏损：

```python
position = 1_000_000
print('一日95%分位损失估计（元）:', round(var_hist * position))
print('一日尾部平均损失估计（元）:', round(cvar_hist * position))
T = 10
print('忽略漂移的10日VaR近似（%）:',
      round(var_hist * np.sqrt(T) * 100, 2))
var_norm_T = z * sigma * np.sqrt(T) - mu * T
print('正态独立、加总收益近似的10日VaR（%）:',
      round(var_norm_T * 100, 2))
```

若代入历史示例的 2.08% 和 2.90%，100 万元对应约 20,800 元与 29,000 元；这些金额仍属于同一历史说明，不是新的实测。

`单日 VaR × sqrt(T)` 是常见粗略尺度换算，通常隐含波动稳定、跨期独立、均值可忽略和收益可加总等假设。仅有独立同分布，并不能让任意分布的分位数都严格按平方根缩放。即使采用正态加总模型，均值项也应随 `T` 增长，而非随 `sqrt(T)` 增长；简单收益的精确多期复利又是另一口径。波动聚集、自相关和跳跃明显时，应直接构造多日样本或采用有依据的情景模型。

##### 6. 参数和定义对照

| 参数或量 | 本文取值或定义 | 核对重点 |
| --- | --- | --- |
| `symbol` | `600519.SH` | 单只股票示例，不是组合 |
| `period` / `count` | `1d` / `500` | 返回量和日期范围要检查 |
| `adjust` | `forward` | 防机械缺口，须明确收益口径 |
| `alpha` | `0.05` | 对应95%；99%时为0.01 |
| 历史 VaR | `-q_alpha` | 样本窗口和分位算法影响结果 |
| 正态 VaR | `z*sigma-mu` | `ddof=1`，模型假设需成立 |
| CVaR估计 | `-mean(r <= q_alpha)` | 并列值与精确ES估计器有区别 |
| `sqrt(T)` | 多日粗略缩放 | 不对任意收益分布自动成立 |

##### 7. 哪些情况最容易让风险数字失真

回看 250 日与 500 日得到不同结果并不奇怪，窗口是否包含大跌会改变尾部；比较标的或模型时，应统一区间、复权和持有期。99% 下 499 个样本只有约 5 个尾部观察，精度不能靠小数位数弥补。历史模拟不预设分布形状，却仍有抽样误差、非平稳性和观察窗选择偏差，不能称为天然无偏或完整覆盖未来。

把 VaR 当成最大损失、把 CVaR 当成损失上限，都会误读指标。若样本几乎全为正收益，估计的损失分位甚至可能为负，不应不加说明地强行截成零。组合风险也不是把每只股票 VaR 相加：需要同步收益、权重、相关结构和再平衡规则；分散效果与极端相关性都必须在组合层面处理。

##### 8. FAQ

**Q：1. VaR 和 CVaR 应该选哪个？**

**A：** 可以同时报告：前者便于描述给定置信水平的损失阈值，后者补充越过阈值后尾部有多深。市场风险监管框架中也有采用 ES 的制度背景，但具体机构适用范围、置信水平和实施规则不能简化成“所有场景都已统一替代 VaR”。实际报告还应提供样本、压力情景和回测检验。

**Q：2. 历史模拟和蒙特卡洛有什么区别？**

**A：** 历史模拟从已观察收益分布估计风险，不需要额外假设正态形状，但不是没有偏差。蒙特卡洛按指定过程生成大量路径，例如带波动动态的模型，再从路径损失估计分位和尾均值。后者能构造更多情景，却同时引入参数、相关性和分布假设；模拟次数增加不能修复错误模型。

**Q：3. 取数据和批量计算需要付费吗？**

**A：** 调用需要有效 API Key，实际可用历史范围、额度以及 `klines.batch`、`universes` 权限以当前账户和官方说明为准。单股代码可先用于验证口径；组合或全市场计算还需要相应数据访问能力、本地资源和完整的组合定义，不能把具备批量接口等同于已经得到组合风险。

##### 9. 小结

这套实现从日收盘收益出发，把历史分位、阈值尾均值和正态参数估计放到同一个损失符号下，再换算持仓金额。最需要保留在结果旁边的，是价格日期、复权方式、尾部概率、估计器和多日假设。VaR 给出阈值，CVaR 补充尾部；它们帮助量化风险，不会把未来损失限制在某个历史数字以内。

##### 10. 参考

- [QuantDash Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-09_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第57行｜如何用 Python 自动识别股票的支撑位与压力位？

标题：Python 自动识别支撑与压力：局部极值、价格聚类和成交量分箱

摘要：完整展示250根前复权日线、k5摆动点及确认日期、tol2%簇首聚类和20箱收盘价归量，解释未来数据、重复候选与非逐价成交量限制。

正文：

**一句话回答：** 可以用左右窗口识别摆动高低点，将相近价位按容差聚成候选区域，再用按日收盘价分箱的成交量统计提供辅助视角。它能把手工画线变成可重复的规则，但不能证明某个价位必然守住；左右各看 `k` 根的转折点，还必须等待右侧 `k` 根出现后才能确认。

##### 1. 自动画位首先要定义“转折”与“相近”

图上看起来明显的拐点，未必有可重复的数学定义。用程序识别时，需要至少确定三个口径：观察多少根价格、一个高低点要胜过多大邻域、两个候选价格距离多近才属于同一区域。否则只是把主观判断搬进不同参数，无法解释不同运行结果为何变化。

下面依次完成历史日线、摆动点、价位聚类和成交量分箱四步。成交量步骤仅按每日收盘价格给整日成交量分组，并非逐笔成交价量分布，也不能还原当前持有人实际成本。“区域重合”只是两个统计规则碰巧或持续指向附近价格，仍需要样本外检验，不能直接叫作最可靠的买卖位置。

##### 2. 取得 250 根一致复权的历史日线

安装和环境变量可按以下方式配置。密钥仅使用占位符，后续客户端从环境读取。

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
df = qd.klines.get(
    '600519.SH', period='1d', count=250,
    adjust='forward', to_dataframe=True,
)
if df is None or df.empty:
    raise ValueError('没有返回日线')
required = {'trade_date', 'high', 'low', 'close', 'volume'}
if not required.issubset(df.columns):
    raise ValueError('缺少日期或OHLCV字段')
df = df.copy()
df['trade_date'] = pd.to_datetime(df['trade_date'], errors='raise')
df = df.sort_values('trade_date').reset_index(drop=True)
if df['trade_date'].duplicated().any():
    raise ValueError('日期重复')
for name in ['high', 'low', 'close', 'volume']:
    df[name] = pd.to_numeric(df[name], errors='raise')
if not np.isfinite(df[['high', 'low', 'close', 'volume']].to_numpy()).all():
    raise ValueError('价格或成交量含缺失/非有限值')
if (df[['high', 'low', 'close']] <= 0).any().any():
    raise ValueError('价格必须为正数')
if (df['high'] < df['low']).any() or (df['volume'] < 0).any():
    raise ValueError('高低价关系或成交量异常')
if ((df['close'] > df['high']) | (df['close'] < df['low'])).any():
    raise ValueError('收盘价不在当日高低区间内')
if len(df) < 120:
    raise ValueError('此示例至少使用120根日线')
print('实际根数:', len(df), '末条日期:', df['trade_date'].iloc[-1])
```

前复权使跨公司行动的历史价位在同一价格尺度下比较，减少除权缺口造成的假转折。前复权序列可能随之后的公司行动重算，回测必须保存当时可见的数据快照或复权口径，不能在历史日期直接使用含未来调整的信息。`count=250` 是请求量，120 根是这里的样本下限策略，不意味着达到门槛一定能找到有效价位。

##### 3. 左右各看 k 根，识别摆动高低点

下面保留“中心最高价等于邻域最大值、中心最低价等于邻域最小值”的定义，并额外输出确认日期。`k=5` 时，一个中心点要等后面 5 根数据出现，才知道它是否满足条件。

```python
def swing_points(frame, k=5):
    if not isinstance(k, int) or isinstance(k, bool) or k < 1:
        raise ValueError('k 必须为正整数')
    highs, lows = [], []
    h = frame['high'].to_numpy(dtype=float)
    l = frame['low'].to_numpy(dtype=float)
    dates = frame['trade_date'].to_numpy()
    for i in range(k, len(frame) - k):
        window = slice(i - k, i + k + 1)
        confirmed = pd.Timestamp(dates[i + k])
        if h[i] == np.max(h[window]):
            highs.append((pd.Timestamp(dates[i]), float(h[i]), confirmed))
        if l[i] == np.min(l[window]):
            lows.append((pd.Timestamp(dates[i]), float(l[i]), confirmed))
    return highs, lows

highs, lows = swing_points(df, k=5)
print('摆动高点数:', len(highs), '摆动低点数:', len(lows))
print('高点示例（日期、价格、确认日期）:', highs[:3])
```

这个等号规则会把平台形态中多个同价点都记入结果。由此产生的计数叫“候选点数”更准确，不能直接当成独立的回踩次数；若想去掉相邻重复平台点，要另定一致的合并规则再做比较。前后各 `k` 根也意味着序列两端没有完整窗口，最近 `k` 根不会成为已确认中心点。

| 参数或对象 | 含义 | 影响 |
| --- | --- | --- |
| `k` | 左右比较根数，示例5 | 日线可从5至10比较，大窗口观察更宽邻域 |
| swing high | 局部最高价候选 | 可用于构造压力区域，不保证反转 |
| swing low | 局部最低价候选 | 可用于构造支撑区域，不保证止跌 |
| 确认日期 | 中心点之后第k根 | 回测信号最早从此时才可见 |
| `count` | 请求250根 | 可比较更长历史，不能用自然日直接替代 |

窗口变大通常得到更少、更粗尺度的转折，但不保证筛出的价位更有预测力。离线画图可以把标记画在中心点上；交易回测却必须按确认日期推进，不能在中心当天就知道未来邻域。

##### 4. 用 2% 容差合并邻近价格

为了让聚类结果可解释，下面采用固定簇首价作为比较锚点。排序后每个新价格只与当前簇最初的价格比较，满足相对距离不超过 `tol` 才加入。它不是滚动中心聚类，也不是相邻点链式连接。

```python
def cluster_levels(prices, tol=0.02):
    if not 0 < tol < 1:
        raise ValueError('tol 必须在0和1之间')
    values = np.asarray(prices, dtype=float)
    if values.size == 0:
        return []
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError('候选价必须为有限正数')
    clusters = []
    for value in sorted(values.tolist()):
        if clusters and abs(value - clusters[-1][0]) / clusters[-1][0] <= tol:
            clusters[-1][1].append(value)
        else:
            clusters.append((value, [value]))
    return [(float(np.mean(members)), len(members))
            for _, members in clusters]

res_levels = cluster_levels([point[1] for point in highs], tol=0.02)
sup_levels = cluster_levels([point[1] for point in lows], tol=0.02)
price = float(df['close'].iloc[-1])
above = sorted((lv, n) for lv, n in res_levels if lv > price)[:3]
below = sorted(((lv, n) for lv, n in sup_levels if lv < price),
               reverse=True)[:3]
print(f'末条收盘价 {price:.2f}')
print('上方候选压力（代表价、点数）:', [(round(x, 2), n) for x, n in above])
print('下方候选支撑（代表价、点数）:', [(round(x, 2), n) for x, n in below])
```

平均值保留完整精度参与上下方筛选，最后显示时再保留两位，避免先四舍五入改变阈值关系。上方按价格从近到远取 3 档，下方从高到低取 3 档；若没有候选就输出空列表，不用虚构兜底位置。

`tol=0.02` 表示相对簇首价的 2% 容差，不表示“代表价上下各 2% 的置信带”。需要真正的价格带时，可同时保留簇内最小值与最大值。2% 至 3% 可以作为波动较大样本的参数比较起点，而不是对整个 A 股的固定最优值。点数较多说明这个规则命中的历史候选更多，不自动证明支撑更有效；相邻平台点与行情观察窗都会影响次数。

##### 5. 按收盘价分箱累计成交量

第二个视角将整个观察窗切成 20 个价格区间，把各日成交量归到该日收盘价所在区间，取量最大的前三个箱：

```python
bins = pd.cut(df['close'], bins=20)
vol_profile = (
    df.groupby(bins, observed=True)['volume']
    .sum()
    .sort_values(ascending=False)
)
positive_profile = vol_profile[vol_profile > 0]
top_zones = [round(float(interval.mid), 2)
             for interval in positive_profile.head(3).index]
print('按日收盘价归类的高成交量箱中点（前3）:', top_zones)
```

这里的 20 是分箱数，改变箱数、价格范围或时间窗口会改变结果。成交量可以在不同价位发生，而代码把整天的量归到单一收盘价，所以它只是粗略统计，不能称为真正的逐价成交量剖面、筹码成本分布或当前筹码集中区。前复权后的价格和成交量仍应核对供应商口径，不宜将箱内累计量解释为精确可比的资金成本。

可以把箱中点与摆动点聚类结果放在一起看，观察是否位于相近区域。两者并非独立的胜率证据，重合也不提供突破或反转概率。若要形成信号，应先固定匹配容差、成交量门槛和确认规则，再用当时可见数据回测。

##### 6. 让统计规则保持可复核

首先，支撑压力描述的是区域，价格可能穿越、假突破或快速跳空。所谓“压力突破后变支撑”是一种待检验的行为假设，需要给出突破幅度、持续时间和回踩条件，不能一穿线就自动判定角色转换。

其次，观察窗决定哪些历史结构仍参与计算。可以研究近 1 至 2 年窗口或按时间衰减加权，但一年包含的实际交易根数和数据可用性要单独处理。更老的价位不一定无效，更近的价位也不一定更有效；不要把未经验证的时间权重写成普遍事实。

最后，`k` 和 `tol` 必须一起比较：大邻域配大容差可能把多个结构压成少数宽区，小邻域配小容差则可能得到大量噪声线。选择参数时保存样本日期和缺项，用滚动或样本外区间检查稳定性，而不是只挑最贴合过去图形的一组。以上代码没有运行行情请求，也没有输出某只股票当前可交易的支撑压力结论。

##### 7. FAQ

**Q：1. 日线的 k 应该设多大？**

**A：** 可以从5开始，再比较5至10的邻域尺度。更大的 k 使转折确认更晚、观察的形态跨度更大，不代表收益更好。应把右侧确认延迟和数据窗口一起计入回测，并检查平台高低价造成的重复候选。

**Q：2. 为什么还要加入成交量方法？**

**A：** 局部极值描述价格曾在哪些位置转折，按收盘价分箱描述哪些收盘价区间对应较多整日成交量。这提供两个观察角度，但后者并不是逐笔价格分布，二者重合不能保证区域最可靠。要判断其增量价值，需要固定规则后的独立验证。

**Q：3. 这套方法能批量处理全市场吗？**

**A：** 可以用已有的 `qd.klines.batch(codes, period='1d', count=250, adjust='forward', to_dataframe=True)` 取回分标的数据，对每个有效表分别运行相同步骤。名单可以来自有权限的 `universes`；实际全池规模、缺键、空表、缓存和限频都要记录。对某只失败的股票保留错误，不能把部分结果标成完整全市场扫描。

**Q：4. 需要付费数据或画图工具吗？**

**A：** 算法本身使用 pandas 与 NumPy，不依赖专门的收费画线工具。行情调用需要有效 API Key；历史范围、请求额度、批量与标的池能力是否可用，以当前账户权限和官方说明为准，不从单股示例推断全市场访问也可用。

##### 8. 小结

程序化支撑压力识别可以分成明确的四步：统一价格尺度、按邻域找转折、按固定容差合并候选、对照收盘价分箱量。可重复的计算定义比画出多少条线更关键。保留确认日期、防止未来数据进入历史信号，并承认日线成交量分箱的分辨率限制，才能让这些候选区域进入后续可审查的研究流程。

##### 9. 参考

- [QuantDash Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
