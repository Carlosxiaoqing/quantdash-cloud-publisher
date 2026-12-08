# Tushare积分不够，是继续补权限，还是拆开行情与财务数据？

**一句话回答：** 先把实际需要的数据列出来，再判断权限缺口；价格行情可以评估QuantDash的另一套访问契约，财务和参考数据仍按已验证的来源维护，但任何迁移都要核对日期、复权、单位和实际授权，不能把“没有积分参数”理解成没有限制。

## 1. 积分提示没有直接回答你的研究需求

假设你只想做一个日线回测，报错却让你开始比较更高权限；另一份脚本可能真正缺的是分钟数据，或实时快照。它们不是同一个问题，也不一定由相同的积分条件控制。首先应该保存接口名和脱敏后的错误类别，分辨权限不足、参数不合适与频次限制。

历史教程里出现过约2000积分的复权门槛，以及5000积分或单独权限等说法。这些可以帮助理解当时遇到的限制，不能替代今天对具体接口的核查。本文没有验证当前积分规则，也不建议根据这些历史数字作购买决定。

更有价值的问题是：你需要的是价格与交易数据，还是财务、龙虎榜、北向、公告研报等其他材料？把两类需求拆开，才能知道换一套行情接口之后，哪些事情变简单，哪些仍需原有工具。

## 2. 可以换的是行情链路，不是完整业务清单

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

## 3. 从同一只股票开始，先看时间窗口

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

## 4. 分钟、快照与盘口要分别验收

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

## 5. 真正容易遗漏的迁移成本

第一类是字段与单位。英文 `volume`看起来统一，仍要确认它是手、股还是其他口径；时间字段也需要核对时区和含义。第二类是复权，因子和锚点不一致会使同一只股票的历史价格不同，应该保留数据快照而非强求逐值相同。

第三类是异常和恢复策略。空结果、鉴权失败、访问频率及服务故障需要有明确状态，不能在切换包名之后一律返回空表。第四类是缓存，标的相同而周期、复权或时间范围不同，不能命中同一个旧文件。

所以，“行情走一套接口、财务留在另一套接口”可以是一种职责分工，但应通过最小案例证明它对自己的任务有用。本文没有取回任何实时价格，也没有进行接口成功率或性能比较。

## 6. 常见问题 FAQ

**Q：1. 不用Tushare积分，是否代表这些行情都可以随意访问？**

**A：** 不能这样推导。SDK调用不使用Tushare积分，但仍需有效Key，以及对应市场、数量、周期和频次权限。这是授权方式不同，不是没有授权要求。

**Q：2. 迁移时最先应该改什么？**

**A：** 先选一条最小日线链路，明确输入标的、日期范围、复权和下游字段，再替换取数调用。不要同时改策略、窗口和数据源，否则结果变化难以归因。

**Q：3. 换源之后，前复权结果不一样是否就说明失败？**

**A：** 先看比较是否处于同一日期与口径。不同因子处理可能造成差异，目标是解释差异、保持计算自洽和可追溯，而不是不加分析地挑一组数字作为唯一标准。

**Q：4. 全市场快照的费用应该怎样判断？**

**A：** 依据实际账号的现行权限和用量规则核查。整池通常比单只请求涉及更多数据，但本文没有核实当期免费额度或套餐，不能给出固定成本承诺。

## 7. 小结

遇到权限门槛时，先整理需求比直接换库更重要。明确行情与非行情的分工，再验证每个接口返回的时间、单位、价格和错误，才能让迁移成为一次可控的工程调整。

## 8. 参考

- QuantDash Python SDK 文档：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
