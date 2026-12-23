# AI说“这只股票停牌了”，它依据的会不会只是一次403？

**一句话回答：** 很可能只是把取数失败解释成了市场事件；应先展示此次请求状态，证券是否停牌仍需单独证据。

## 1. 一个听起来合理的原因，可能不在响应里

当助手没拿到行情时，“停牌”是一个很容易编出的解释。它既贴合股票语境，又似乎能说明没有新价格；问题在于，响应实际可能只写着权限不足。用户随后即使等一天，也不会解决Key权限或参数错误。

我们需要的不是一个更会猜的助手，而是一条明确边界：取数原因与证券状态各自引用自己的资料。本文没有核验任何真实标的停牌，也不承诺QuantDash提供这类结论。人工价格和错误样本只用于说明工具如何限制回答。

## 2. 先看系统实际上看到了什么

认证失败只能支持“本次身份校验没有通过”；权限拒绝只能支持“当前访问被拒”；限流说明请求需要按规则调整。三者都不自动描述交易所发生了什么。成功但没有观察，也仍有多种可能，不能强行选一个。

| 证据 | 合理说法 | 需要另查的内容 |
| --- | --- | --- |
| 401 | 认证环节失败 | Key配置原因 |
| 403 | 访问被拒绝 | 具体授权范围 |
| 429 | 此次请求受限 | 可用退避政策 |
| 空列表 | 未收到数据观察 | 覆盖、条件、证券状态 |
| 有时点价格 | 收到一条价格观察 | 是否仍新鲜、能否交易 |

## 3. 一个不会顺手编停牌的返回值

离线分类器将交易状态保留为None，而不是留一段让模型自由填的原因。输入样例覆盖十种情况，代码不含真实Key，也不访问网络。

```python
import math

def outcome(http_status, data=None, transport_error=False):
    # This is an application contract, not an exchange-status classifier.
    errors = {400: "bad_request", 401: "authentication_failed",
              403: "permission_denied", 404: "resource_not_found",
              429: "rate_limited"}
    if transport_error:
        return {"status": "transport_error", "observations": [], "trading_state": None}
    if http_status in errors:
        return {"status": errors[http_status], "observations": [], "trading_state": None}
    if http_status is not None and http_status >= 500:
        return {"status": "upstream_error", "observations": [], "trading_state": None}
    if http_status != 200 or not isinstance(data, list):
        return {"status": "invalid_response", "observations": [], "trading_state": None}
    if not data:
        return {"status": "no_data", "observations": [], "trading_state": None}
    rows = []
    for row in data:
        if not isinstance(row, dict):
            return {"status": "invalid_response", "observations": [], "trading_state": None}
        price, stamp = row.get("last_price"), row.get("timestamp")
        if (not row.get("symbol") or isinstance(price, bool)
            or not isinstance(price, (int, float)) or not math.isfinite(price)
            or isinstance(stamp, bool) or not isinstance(stamp, int) or stamp <= 0):
            return {"status": "invalid_response", "observations": [], "trading_state": None}
        rows.append({k: row[k] for k in ["symbol", "timestamp", "last_price"]})
    return {"status": "observed", "observations": rows, "trading_state": None}

sample = [{"symbol": "DEMO.US", "timestamp": 1767225600000, "last_price": 100}]
fixtures = [(400,None,False,"bad_request"), (401,None,False,"authentication_failed"),
 (403,None,False,"permission_denied"), (404,None,False,"resource_not_found"),
 (429,None,False,"rate_limited"), (500,None,False,"upstream_error"),
 (None,None,True,"transport_error"), (200,[],False,"no_data"),
 (200,[{"symbol":"DEMO.US"}],False,"invalid_response"), (200,sample,False,"observed")]
for status, data, transport, expected in fixtures:
    result = outcome(status, data, transport)
    assert result["status"] == expected
    assert result["trading_state"] is None
```

保留None不等于没有交易状态，而是这个工具尚未证明它。实际应用可以另接经过核实的状态资料，但应新增来源字段，不要把新信息偷偷塞到错误解释里。代码检查数值是为了阻止坏输入继续流转，不能因此称行情质量已获得全面验证。

## 4. 真实调用与回答权限分别处理

SDK查询示例如下；需要自己的合法配置，本文未执行。

```python
from quantdash import QuantDash
qd = QuantDash(max_retries=0)
try:
    raw_quotes = qd.quotes.get(symbols=["600519.SH"], to_dataframe=False)
    result = outcome(200, raw_quotes)  # local success-path classification
except Exception as exc:
    status = getattr(exc, "status_code", None)
    result = outcome(status, transport_error=status is None)
print(result["status"])  # never print a Key or claim a suspension
```

包装层还应保留所查完整代码、批次标识和去敏错误类型。若没有HTTP状态属性，不能一概称上游服务故障，应再分本地错误与传输异常。故障排查日志不得打印环境变量、凭据或完整敏感请求。

## 5. 把“尚未确认”作为正常答案

一个面向用户的报告可以同时写：行情读取失败、失败分类为权限拒绝、停牌状态未核实、建议核对访问范围。四个字段比一句肯定的“停牌了”更有行动价值。对于空返回，同样先解释查询边界，不做替代价格或交易建议。

提示词只是第一道约束，最终展示仍应验证结构和证据引用。即使模型引用了正确状态码，也可能在后半段又猜出市场原因；关键字段直接由工具渲染更稳妥。本文不代表一次线上模型安全验收，所有夹具都只是本地软件合同演示。

## 6. FAQ

**Q：1. 为什么不让AI列一个最可能的停牌原因？**

**A：** 因为现有材料只描述取数过程，缺少能比较证券事件原因的证据，列概率同样可能误导。

**Q：2. 工具把交易状态写成None，读者会不会觉得没用？**

**A：** 它明确告诉读者还有哪项未确认，避免为错误原因付出排查成本，是可操作的信息。

**Q：3. 重试成功后，之前的错误要删掉吗？**

**A：** 不应删。把每次查询和新的观察分开留存，才能说明恢复过程，旧错误不再用作当前市场结论。

## 7. 小结

先让读者看到本次取数发生了什么，再决定能解释哪些市场问题。无法确认停牌时，清楚写未确认，比给出未经支持的原因更负责。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
