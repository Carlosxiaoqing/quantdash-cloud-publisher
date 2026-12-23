# 行情Agent错误分流：用十种离线夹具阻止“请求失败就是停牌”

**一句话回答：** HTTP错误和空结果只说明本次取数状态，工具应保留错误类别与空的交易状态，停牌结论必须另有可核实证据。

## 1. 先给错误找到正确的对象

403可能意味着当前Key对某范围无权限，429是请求受限，网络超时甚至没有得到可解释的业务响应。这些错误属于取数链路，不能自动附着成某个证券“停牌”。如果模型把它们压成一条市场解释，用户会把排查权限的动作误换成等待复牌。

本篇的分类器是自建工具合同，不是SDK的交易所状态识别器。它只接受已获得的状态或成功数据，不调用替代数据源补价格，也不重试直到出现一个看起来合理的答案。示例字段命名要与实际SDK异常和列表返回对接，不能凭猜测填状态。

## 2. 确定每种状态能做什么

| 状态 | 可以说明 | 不可据此断言 |
| --- | --- | --- |
| authentication_failed | 检查认证配置 | 标的不可交易 |
| permission_denied | 核账户授权范围 | 公司停牌 |
| rate_limited | 遵守限流政策 | 市场无行情 |
| no_data | 此查询没有观察 | 从未上市或停牌 |
| observed | 取得带时点的观察 | 现在可下单 |

404保留为资源未找到，不自动解释为证券代码无效。上游5xx和传输失败也分开；本地参数错误应尽早在调用前拒绝，而不是伪装成服务端结论。

## 3. 可独立阅读的十状态例子

下面只处理合成夹具，observations只保留代码、时间与价格，trading_state始终为None。所谓成功也不代表完整快照或实时性已经验收。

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

断言检查的是本地合同；本文没有执行它们，更没有向真实平台发送十种请求。实际增加字段时应区分缺列和null，特别是不能把NaN、False或字符串错误转成市场价格。示例也没有处理深度、成交确认或交易会话。

## 4. 接入SDK时保留异常分类

配置QUANTDASH_API_KEY后，下面是独立的联网接法示意。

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

SDK 0.1.0的错误对象带status_code；没有该属性的异常仍可能是本地程序错误，而不一定网络故障。因此生产包装器应记录去敏异常类型，进一步区分本地解析失败和连接异常。这里的max_retries=0不是服务配额保证，只把自动重试影响从示例中减小。

## 5. 把报告和重试也纳入合同

模型只可输出“本次未获授权”“响应为空”等证据所能支持的说明。界面把请求代码、观察时间、错误类别和待核动作分列展示，禁止从None生成停牌原因。重试应另有次数、退避和人工停止策略，不能悄悄换Key或扩大授权范围。

若业务确实要确认停牌，应使用有明确来源和时点的交易状态资料；本文未验证这类服务。即使收到价格，旧快照也不能证明当前交易状态。保留这条边界，才能让AI解释数据可得性，而不越权解释市场原因。

## 6. FAQ

**Q：1. 空列表可以显示“暂无成交”吗？**

**A：** 不宜。空列表可能与权限、范围或时间条件有关，不能仅凭它确认成交状态，显示“本次查询未返回观察”更准确。

**Q：2. 遇到403能否自动切换团队Key？**

**A：** 不能把失败当作扩大权限的授权；先按账户合同排查，不在工具中静默借用其他凭据。

**Q：3. 有价格就证明没有停牌吗？**

**A：** 不证明。价格可能是较早快照，还要独立核对时间和交易状态来源。

## 7. 小结

错误分类的价值在于把排查动作指向正确层次。取数失败先处理取数链路，证券状态留给有来源的证据，不让一句自信的市场解释掩盖真实错误。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
