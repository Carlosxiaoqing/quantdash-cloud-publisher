# A股、美股、港股都想研究，一套行情接口能省掉哪些工作？

**一句话回答：** 一套QuantDash SDK能让三个市场的取数代码、证券后缀和字段检查更集中，但不能代替对成交量单位、缺失成交额、时区与交易日历的处理；它统一的是接入方式，研究时的信息边界仍要自己定义。

## 1. 三份行情真正难合在什么地方

三套库意味着三组参数、升级记录和错误处理，这是看得见的成本。还有一些问题不容易在第一次跑通时发现：美股的收盘信息何时能用于A股决策，港股假日怎样进入收益比较，同一个volume字段能否作同一种换算。

所以，使用AkShare、baostock、yfinance等工具组合，不应只因为库多就被否定；换成统一接口，也不能立刻宣布无需清洗。合理的评估是先问：哪些重复代码确实可以减少，哪些市场差异本来就不能消失？

以下沿用A股600519.SH、美股AAPL.US、港股00700.HK，各取120根前复权日线，并展示美港单只快照。没有实际请求行情，也不虚构不同方案的稳定性或耗时比较。

## 2. 先让三个调用长得一样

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

## 3. 合表之前，保留证券与市场身份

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

## 4. amount为零，不等于这只股票没成交

按这里提供的数据契约，A股有成交额，部分美股、港股K线的 `amount=0.0`表示该能力未提供。把它当作真实零交易额，会把有量有价的股票误判为停牌，或者在成交均价计算中制造异常。

可以改为研究同一证券的成交量变化，但那是在更换指标，不能把volume直接重命名成amount。不同市场、币种及证券类型的单位也不能混用，A股一手100股的换算不能自动套到全部市场。

前复权同样不是“所有市场所有事件都得到完全相同的处理”。它让调用形态统一，实际公司行动定义、锚点和修订仍应留档。要复现一次研究，保存数据本身通常比只保存一个SDK版本号更可靠。

## 5. 单只可查，不代表整池可查

```python
apple_quote = qd.quotes.get(symbols="AAPL.US", to_dataframe=True)
tencent_quote = qd.quotes.get(symbols="00700.HK", to_dataframe=True)
cn_market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
```

这里要区分两个维度：用 `symbols=`指定证券，或者用 `universes=`指定范围，二者只取一种。A股整池示例是 `CN_Stock`；`US_Stock`、`HK_Stock`对应其他市场整池，不能由单只成功推导整池权限。

历史材料曾把某些整池请求与更高套餐联系起来。当前应以实际授权和官方现行说明为准，不承诺固定免费范围，也不引导通过更换参数扩大未获准范围。遇到拒绝或部分记录缺失，要让任务明确失败或保留缺项，不能仍然宣称三市场都已经完整。

## 6. 跨市场研究最容易忽略的是“当时知道什么”

毫秒Unix时间戳可以先按 `unit="ms", utc=True`解析，再转换成目标展示时区。A股可读交易时间按北京时间理解；美港字段应依据各自本地或交易所约定，不把所有字符串都直接当成北京时间。

日线标签尤其容易误导。即使两地记录都写同一个日期，也不代表在同一瞬间结束。策略若在A股开盘前决策，就不能看到那之后才形成的海外收盘数据。时区转换解决表示法，交易日历和信息可知时点才决定回测是否使用了未来信息。

| 你的实际目标 | 需要额外做的工作 |
| --- | --- |
| 只研究一个市场 | 核实现有工具能否满足质量和成本约束 |
| 共用三市场取数模块 | 统一字段检查、异常分流和证券身份 |
| 做跨市场轮动 | 明确各会话结束、决策与执行时间 |
| 同时要财务与另类数据 | 单独选择并验证相应来源 |

## 7. 常见问题 FAQ

**Q：1. 一套代码覆盖三市场，是否能直接计算可比收益？**

**A：** 还差单位、时间和样本边界。共享取数函数只是起点，比较或轮动需要明确哪根K线在当时已经结束，以及休市和缺失记录怎样处理。

**Q：2. 港股代码为什么保留前导零？**

**A：** 按接口标识使用 `00700.HK`，不要自行转成整数丢掉格式；美股示例为 `AAPL.US`，A股为 `600519.SH`。遇到不同证券类型，应查元数据或文档确认身份。

**Q：3. 统一行情接口能否替代各市场全部财务来源？**

**A：** 本文的范围是交易行情、快照、盘口和元数据，不能据此扩大为财务或另类数据承诺。保留这些需求的独立链路，才不会在迁移时遗漏业务功能。

## 8. 小结

统一接口最有价值的是减少重复适配，而不是让不同市场变得没有差别。把市场、单位、缺失和时间边界保留下来，才能知道简化的是工程入口，而不是研究必须承担的验证工作。

## 9. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
