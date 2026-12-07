# 给 Agent 接行情时，为什么先设计小工具，再谈 MCP 服务？

**一句话回答：** 先明确三类问题需要的数据：一段日线的摘要、最新快照、证券身份，再用 QuantDash SDK 实现只读函数和清晰返回。MCP 或模型工具接口负责把这些能力连接起来，协议接入与数据函数是两层，不能把一个函数加一份 JSON 就说成完整服务已经运行。

## 1. Agent 需要的是可核对的结果，不是任意代码权限

当一个应用需要回答行情问题，最重要的不是开放尽量多的能力，而是让每个结论都能回到一次成功的查询。搜索来的价格可能缺少时间或来源，模型凭记忆补出的数字则没有可验证依据。

固定的工具层可以把查询与计算放在应用里，模型提出需求并解释结果。它有助于限制输入、记录错误和控制返回规模，却不能保证最终自然语言永远准确；解释层仍需依据执行结果，不在失败后自行补数。

这里讨论三个只读工具。日线给摘要，快照给报价与时间，元数据给证券身份。没有订单、资金或任意 Python 执行入口，其他需求需要另行定义。

## 2. 日线摘要为什么要同时返回日期和行数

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

## 3. 把快照与证券信息从历史摘要中分离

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

## 4. 一份清楚的输入描述怎样帮助接入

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

## 5. 执行层用允许名单，而不是动态猜函数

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

## 6. 返回规模、频率与能力边界一起定义

| 问题类型 | 工具与底层入口 | 结果应该说明 |
| --- | --- | --- |
| 最近一段历史如何 | `get_daily` / `klines.get` | 前复权、窗口日期、行数及摘要 |
| 最新快照是什么 | `get_quote` / `quotes.get` | 价格、前收与真实时间字段 |
| 证券身份是什么 | `get_instrument` / `instruments.get` | 名称、市场与类型 |
| 需要市场扫描 | 另行封装 `CN_Stock` | 筛选口径、规模与覆盖 |

这些工具没有财务、龙虎榜或消息面输入，解释相关问题时就应说明未取得资料。只读也不代表没有成本，应设置请求预算、缓存和并发控制，核对当前 SDK 的重试行为，不把某个历史参数名当成所有版本的保证。

## 7. FAQ

**Q：1. 这是否意味着存在某个官方 MCP 封装？**

**A：** 本文不作这样的认定。它给出数据函数、输入约束和执行入口，真正的 MCP 接入需要按项目现有框架及版本完成，是否有官方组件应核对当前资料。

**Q：2. 为什么不一直让模型直接写查询代码？**

**A：** 固定工具更容易控制输入、返回与可执行能力。任意新代码仍需审查，不能因为由 Agent 生成，就自动获得执行权限和全部数据能力。

**Q：3. 大表全部返回是否更方便解释？**

**A：** 大表适合专门的数据分析入口，但不一定适合每次工具回答。已计算的摘要有明确口径，模型不必重新计数；需要明细时应另外约定规模和用途。

**Q：4. 工具层会增加行情权限吗？**

**A：** 不会。历史、快照、跨市场和整池能力都取决于当前有效凭据及服务说明，示例不承诺任何固定额度或套餐。

## 8. 小结

先把数据问题拆成小工具，保证输入、返回和错误可以被检查，再考虑协议接入。函数、schema 和 MCP 服务属于不同层次；把这些边界说明白，Agent 才能围绕真实结果回答，而不是让工具名替代数据证据。

## 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
