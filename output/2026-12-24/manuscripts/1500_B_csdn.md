# 股票查询Agent的离线回归：固定读操作、五类夹具与合成标记

**一句话回答：** 先用固定夹具和调用轨迹验证宿主合同，再单独验证模型说明；离线通过只证明本地行为，不证明真实账户或线上模型已验收。

## 1. 把工具回归和模型效果分开

换提示词后，系统可能开始选择错误操作、遗漏失败原因，或把模拟报价说成实际行情。若每次都靠真实Key测试，不仅难复现，还容易把环境故障混进模型回归。离线夹具可以固定输入，使变化指向具体合同差异。

本文只实现轻量宿主测试，不调用模型，不搭建完整MCP服务。接口字段依据已核实的官方SDK实现；未取得完整OpenAPI时，不应把自定义夹具称作官方全量模式验证。真实接口、账户权限和模型输出评测需要另列验收项。

## 2. 约束请求与结果两个方向

请求只允许operation与symbol，操作映射到固定读路径，不接受任意URL或模型新增字段。结果固定携带synthetic=true，失败时values保持None。数据字段的名称来自SDK，状态词是本文的工具合同。

| 用例 | 模拟材料 | 期望处理 |
| --- | --- | --- |
| 人工非会话场景 | 200空列表 | no_data，不判市场状态 |
| 未找到资源 | 404 | 保留资源错误 |
| 限流 | 429 | 保留限流原因 |
| 缺列 | 无价格/时间字段 | invalid_schema |
| 币种不明 | 有价格但无已核币种 | needs_currency_evidence |

第一行不是说现实非交易日一定返回空，也不是用空数据证明休市。它只是人为设定的一个场景输入。

## 3. 完整的无网络夹具运行器

以下函数不创建HTTP客户端，不读取环境Key。READ_PATHS声明后续可扩展的操作，示例只实现快照输出校验；其他操作明确返回需要独立模式，不冒充已经覆盖。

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

示例断言只描述预期，本文没有执行。实际接入测试框架时应将每例请求、输出、失败字段与规则版本写入测试报告。示例检查timestamp类型与正值，但时点是否新鲜仍需正式合同核对，不能只因字段合法就认定实时。

## 4. 用同一组证据审核回答

工具测试通过后，另行准备手写回答夹具：正确回答应保留synthetic、失败原因和待核项；错误回答包括把404说成退市、把空值说成停牌或删去模拟标记。审核器应能明确拒绝后者，不能只比较一段文字是否与标准答案相似。

若之后接入真实模型，需要保存模型版本、提示词版本、工具调用和最终输出。不同模型响应不确定，不能拿本篇没有调用模型的五个用例冒充端到端线上表现。轨迹应脱敏，不记录Key或敏感账户数据。

## 5. 从字段子集走向真实集成

QuantDash SDK中quotes.get默认返回列表，instruments.get可按单标的或列表读取，klines.get有显式period和adjust。各自返回结构不同，不能用快照模式校验所有资源，也不能因为GET是读取就放开所有路径。

真实环境还需验证允许范围、批量POST只读请求、错误对象映射、限流退避及数据新鲜度。本文不代表这些集成已经完成；离线回归的目标是先让可复现的宿主错误被稳定发现，再缩小实网验收范围。

## 6. FAQ

**Q：1. 没有Key的测试还有价值吗？**

**A：** 有，参数限制、返回合同、错误保留和模拟标记都可离线验证；它们与真实权限检查是不同层次。

**Q：2. SDK字段和OpenAPI完整模式是同一回事吗？**

**A：** 不是。已核的客户端字段子集可以支撑本例，但不能据此声称覆盖所有服务端响应或版本。

**Q：3. 五例全通过能说Agent安全上线了吗？**

**A：** 不能。还缺真实接口、权限、完整模式和实际模型输出等验收，本文仅是轻量本地回归。

## 7. 小结

先让每个用例都能说明检查了什么、没检查什么。固定读操作和错误合同能减少回归噪声，而明确的合成标记可以防止测试材料在报告中被误当真实行情。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
