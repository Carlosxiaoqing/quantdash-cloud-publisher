# 为行情 Agent 定义三类只读工具：日线摘要、快照与证券元数据

**一句话回答：** 把 QuantDash SDK 包装成粒度清楚的只读函数，再为输入、输出与错误写下契约。日线工具返回区间变化和 MA20，快照工具返回价格与时间，元数据工具返回证券身份；这些函数可以由现有 Agent 或 MCP 适配层调用，但普通 Python 函数和中间 schema 不等于已经运行的 MCP 服务。

## 1. 数据工具层应该负责什么

让 Agent 自行搜索价格，可能得到时间不明、格式不同或无法复核的内容。固定数据工具层，可以把取数与确定性计算交给代码，让模型主要负责提出查询和解释结果。

关键并非尽量开放更多接口，而是让一个工具有一个明确任务。日线摘要、最新快照和证券信息的数据类型不同，返回也应分别定义。工具失败时，模型应知道暂无可用数据，而不是凭记忆补一个看似合理的价格。

工具化能够改善输入与记录，不保证模型永远不会误解。还需要应用约束调用范围、检查执行结果，并把真实数据的时间和口径传给解释层。

## 2. 准备客户端和通用输入检查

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

## 3. 日线工具：60 根输入，返回紧凑摘要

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

## 4. 快照与元数据分别返回各自事实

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

## 5. schema 应描述清楚，但协议注册仍需适配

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

## 6. 用明确分发表执行，保留只读边界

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

## 7. FAQ

**Q：1. 这里实现了官方 MCP server 吗？**

**A：** 没有对官方封装作认定。本文展示 SDK 上的只读函数、中间输入描述和分发表；MCP 服务注册与消息包装需要对接实际框架及版本，不能把这些片段当成完整服务部署。

**Q：2. 为什么不直接让 Agent 随时生成 SDK 代码？**

**A：** 固定工具让允许的输入、输出和能力更容易核查。直接起草代码也需要审查，但不能把模型生成的任意函数自动当成已获准执行的工具。

**Q：3. 为什么只返回摘要，不返回整段 DataFrame？**

**A：** 摘要能明确计算口径和覆盖，避免让模型从大表重新计数。确需明细时可以另设受限接口，但要同时说明规模与时间，不用超长文本替代结构。

**Q：4. 工具可以访问哪些数据？**

**A：** 取决于当前有效 API Key 的市场、历史、数量与频率授权。框架不会增加数据权限，示例也不承诺固定额度或套餐。

## 8. 小结

工具层的价值在于把输入、计算、返回与权限缩小到可检查的范围。日线、快照和元数据各有契约，再由现有框架接入 Agent；对没有取得的信息与没有实现的协议部分保持清楚，才能让行情回答有可复核的数据依据。

## 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
