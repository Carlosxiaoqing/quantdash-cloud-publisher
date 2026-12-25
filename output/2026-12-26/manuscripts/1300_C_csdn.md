# 给 AI 查两只股票收盘价：Markdown、Skill 与 MCP 的实现边界

**一句话回答：** 先把目标交易日、完整代码和价格口径写成验收条件，再按是否需要重复执行、是否允许联网，选择说明文件、可复用技能或受控工具。

## 1. 三个入口共用一份结果合同

任务指定某个已结束交易日的两只 A 股收盘价。Markdown 可以给出字段解释与随附样本；Skill 可以组织检查步骤、脚本和使用说明；MCP 服务可向获准客户端暴露可调用的查询工具。三者都应返回代码、实际日期、价格口径、来源和缺项。安装文件本身没有授予行情权限。

| 形式|在哪里执行|先配置什么 |
| --- | --- | --- |
| Markdown|阅读端分析现有表|文件和字段说明 |
| Skill|支持的宿主及运行环境|依赖与执行许可 |
| MCP|受控工具服务|协议连接与查询权限 |

## 2. 用 Python 复现关键步骤

下面用两行模拟收盘记录验收输出。第二只只有前一天的数据，不能把它填到目标日。多条冲突时也暂留空，实际程序应另记冲突原因。将这个用例放在三条路径的最后，可以发现某个入口是否偷偷选了最新可用日期。

```python
from datetime import date

def report(names, rows, target, mode):
    if mode not in ("demo", "authorized"):
        raise ValueError("unknown source")
    date.fromisoformat(target)
    result = []
    for name in names:
        matches = [r for r in rows if r["symbol"] == name and r["day"] == target]
        close = matches[0]["close"] if len(matches) == 1 else None
        result.append((name, target, close, mode))
    return result

demo = [{"symbol":"600519.SH", "day":"2026-12-23", "close":"100"},
        {"symbol":"000001.SZ", "day":"2026-12-22", "close":"12"}]
print(report(["600519.SH", "000001.SZ"], demo, "2026-12-23", "demo"))
```

## 3. 接到获权数据源

真实获权服务中，可将自定义 get_klines 的数据读取交给 bars，分别传入两只完整代码，把 timestamp 按上海时区转成交易日，再按目标日核对。若要查盘中报价，可为 get_quotes 另接 qd.quotes.get(symbols=[代码])。快照的最新价不替代指定日收盘。

```python
from quantdash import QuantDash

def bars(symbol="600519.SH"):
    qd = QuantDash()
    data = qd.klines.get(symbol, period="1d", count=30,
                         adjust="none", to_dataframe=True)
    if data.empty or data["timestamp"].duplicated().any():
        raise ValueError("check timestamps")
    fields = ["timestamp", "open", "high", "low", "close", "volume", "amount"]
    return data[fields].sort_values("timestamp").copy()
```

## 4. 适用范围与排查顺序

示例不代表已经实现 MCP 握手、工具注册或现有安装包。部署要另核对宿主版本、工具清单、参数约束、日志脱敏与调用预算。只读资料的场景无需赋予工具执行权。历史查不到时返回缺项，不能靠模型推断价格。

## 5. FAQ

**Q：1. 同一套脚本能被 Skill 和 MCP 复用吗？**

**A：** 可以把取数与整理做成纯函数，外侧分别负责技能入口和协议消息。调用方仍需单独做权限验证。

**Q：2. 文件中能放 API Key 吗？**

**A：** 不要随文档或技能分发。把凭证放在获准执行端的机密配置里，给模型的返回值只留必要行情字段。

## 6. 小结

先验收相同的两行输出，再决定是否值得增加运行环境。这样从离线文件迁移到在线工具时，日期与价格定义不必一起重写。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
