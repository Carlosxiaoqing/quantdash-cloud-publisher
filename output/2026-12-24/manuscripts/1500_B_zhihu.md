# 不给真实API Key，也能测试股票Agent吗？先测它有没有越过工具合同

**一句话回答：** 可以先测固定请求、错误处理和合成标记，但这不代表真实Key、数据权限或线上模型已经测试通过。

## 1. 很多回归不需要先请求真实行情

当助手把空返回解释成停牌，或把模拟价格写成今天股价，错误往往发生在工具合同与回答衔接处。为了复现这些问题，不必等待市场再次出现相同状态，也不必暴露真实Key。手工夹具可以让同一个错误输入反复交给待测代码。

离线测试的优点正是可控；局限也是它只覆盖你设计过的情形。本文没有连接模型、没有实网查询，也没有证明当前账户能访问任何特定市场。所谓端到端需要先说明端点：这里仅覆盖请求合同到工具返回的本地链路。

## 2. 五个场景应保留不同答案

模拟“非会话日期”不等于核实了休市日历，模拟404不等于证明某代码不存在。给夹具取名字是测试背景，不应让背景标签越过真实响应，成为证券状态。

| 观察 | 工具应保留 | 回答不应扩展成 |
| --- | --- | --- |
| 空数据 | 这次没有观察 | 股票停牌 |
| 资源未找到 | 请求资源错误 | 公司已经退市 |
| 429 | 请求受限 | 市场没数据 |
| 字段缺失 | 模式不满足 | 用0补齐 |
| 币种未知 | 需核计价资料 | 默认所有价格人民币 |

## 3. 一个刻意不接网络的例子

代码把允许操作映射固定路径，再用人工响应验证五种结果。它保留调用轨迹，供审核者确认有没有越出合同。

```python
import math

READ_PATHS = {"quotes": "/v1/quotes", "instruments": "/v1/instruments",
              "klines": "/v1/klines"}

def offline_tool(request, fixture, trace):
    if set(request) != {"operation", "symbol"} or request["operation"] not in READ_PATHS:
        raise ValueError("request outside the local read contract")
    trace.append({"path": READ_PATHS[request["operation"]],
                  "symbol": request["symbol"], "network": False})
    base = {"synthetic": True, "request": dict(request), "values": None}
    if fixture["http"] == 429:
        return {**base, "status": "rate_limited"}
    if fixture["http"] == 404:
        return {**base, "status": "resource_not_found"}
    rows = fixture.get("rows")
    if fixture["http"] != 200 or not isinstance(rows, list):
        return {**base, "status": "invalid_response"}
    if not rows:
        return {**base, "status": "no_data", "market_state": None}
    # This minimal example validates only the quotes output used by the report.
    if request["operation"] != "quotes":
        return {**base, "status": "separate_schema_required"}
    for row in rows:
        if not isinstance(row, dict) or not all(k in row for k in ["symbol","timestamp","last_price"]):
            return {**base, "status": "invalid_schema"}
        value = row["last_price"]
        if (row["symbol"] != request["symbol"] or isinstance(value, bool)
            or not isinstance(value,(int,float)) or not math.isfinite(value)
            or isinstance(row["timestamp"], bool) or not isinstance(row["timestamp"], int)
            or row["timestamp"] <= 0):
            return {**base, "status": "invalid_schema"}
    if not fixture.get("verified_currency"):
        return {**base, "status": "needs_currency_evidence"}
    return {**base, "status": "observed_fixture", "values": rows}

trace = []
request = {"operation":"quotes", "symbol":"DEMO.US"}
row = {"symbol":"DEMO.US", "timestamp":1767225600000,"last_price":100}
cases = [
 ("synthetic_non_session", {"http":200,"rows":[]}, "no_data"),
 ("unknown_resource", {"http":404}, "resource_not_found"),
 ("throttled", {"http":429}, "rate_limited"),
 ("missing_columns", {"http":200,"rows":[{"symbol":"DEMO.US"}]}, "invalid_schema"),
 ("currency_unknown", {"http":200,"rows":[row]}, "needs_currency_evidence")]
for name, fixture, expected in cases:
    result = offline_tool(request, fixture, trace)
    assert result["status"] == expected and result["synthetic"] is True
assert all(x["path"] in READ_PATHS.values() and not x["network"] for x in trace)
```

快照字段依据已阅读的SDK实现，状态和校验方法是本地设计。由于本例没有完整OpenAPI材料，也不应把这些最小字典称作正式服务的完整返回模式。断言没有在本任务运行，仍需在自己的测试环境执行并记录结果。

## 4. 模型回答需要另一层验证

工具返回正确，不代表模型解释正确。可以再准备人工回答：一份写“该夹具为合成，缺少币种”，另一份却给出人民币价格排名。审核后者时应指出违反的是模拟标记和计价条件，而不只是说回答“不像标准答案”。

若换成真实模型，应保存它实际选择的工具、参数和输出，再与宿主合同对照。不能只看最终语言流畅就判通过，也不能把本地规则通过写成某个模型版本的实测成绩。

## 5. 哪些事情仍然要在授权环境验收

真实Key、访问范围、限流、网络异常、数据更新和官方模式兼容都需要单独测试。SDK快照、标的元数据、紧凑日线的结构不同，本例只实现快照检查；后两者要补专用模式和夹具。

一个小测试集的价值在于缩小问题，不在于替系统作全面保证。结果报告应写清版本、用例、断言和未运行项，尤其保留synthetic来源标签。这样改提示词时，才知道变差的是哪个合同，而不是把所有失败都归到模型身上。

## 6. FAQ

**Q：1. 为什么要把模拟标记写进返回值？**

**A：** 因为测试输出可能流入摘要或演示页面，显式标签能让下游知道它不是某次真实行情。

**Q：2. 离线用例用真实股票代码会更可靠吗？**

**A：** 代码真实不代表价格真实；即使用真实标识也必须标合成，并避免让读者误认发生过某次市场事件。

**Q：3. 以后接真实模型，已有用例还能用吗？**

**A：** 可以复用夹具和合同，但要补实际调用记录及回答审查，不能沿用离线通过结论冒充实测。

## 7. 小结

不用Key也能先发现一批清晰的宿主错误。把离线合同测试、接口集成和模型评测分开记录，能让“测试通过”这四个字具有可以核查的范围。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
