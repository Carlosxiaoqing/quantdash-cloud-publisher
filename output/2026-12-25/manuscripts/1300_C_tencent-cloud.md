# 行情HTTP 200后的四组业务契约测试：错包、空表、缺字段与正常记录

**一句话回答：** HTTP 200 只能说明请求在协议层有正常响应，应用还要核验响应形状、所请求的标的、所需字段和业务状态，才能声明拿到了有效报价。

## 1. 链路上有多个成功条件

业务系统通常希望回答“这一批报价能进入计算吗”。如果把是否抛异常作为唯一标准，一个空列表也可能走入后续计算。QuantDash Python SDK 的0.1.0版本中，小批指定代码查询使用 GET /v1/quotes，X-API-Key 鉴权；Quotes.get从响应的 data 读取报价，可按需转DataFrame。SDK的网络响应、HTTP错误处理与业务代码的完整性要求应分层。

| 分类 | 例子 | 应用行为 |
| --- | --- | --- |
| 认证/授权拒绝 | 401/403 | 检查 Key 或权限，不盲重试 |
| 限流/网络不确定 | 429或临时连接错误 | 按实际约束退避 |
| data 缺失或形状错误 | 错误包 | 保留脱敏诊断 |
| 合法 data 空数组 | 没有匹配结果 | 标记空，不填0 |
| 正常结构 | 有期望symbol和有限价 | 检查时点后消费 |

完整服务所有业务错误格式需根据对应契约核验，下例定义自己的字段子集，而非虚构所有服务错误码。

## 2. 四类离线响应

```python
from math import isfinite

def check(payload, symbol):
    if not isinstance(payload,dict) or not isinstance(payload.get("data"),list):
        return "invalid_envelope"
    data=payload["data"]
    if not data: return "empty"
    if any(not isinstance(r,dict) for r in data): return "invalid_record"
    found=[r for r in data if r.get("symbol")==symbol]
    if len(found)!=1: return "missing_or_duplicate"
    row=found[0]
    price,stamp=row.get("last_price"),row.get("timestamp")
    if (type(price) not in (int,float) or not isfinite(price) or price<=0
            or type(stamp)!=int or stamp<=0):
        return "incomplete"
    return "usable_shape"

s="600519.SH"
cases=[{"message":"synthetic error"},{"data":[]},
       {"data":[{"symbol":s}]},
       {"data":[{"symbol":s,"last_price":10,"timestamp":1700000000000}]}]
assert [check(p,s) for p in cases]==[
    "invalid_envelope","empty","incomplete","usable_shape"]
print([check(p,s) for p in cases])
```

该函数故意将返回状态命名为 usable_shape，而不是 realtime_verified：时间戳只做形状检查，是否过期需由窗口和市场交易时段决定。线上的价格单位也应另核。

## 3. 独立的真实请求示例

配置 QUANTDASH_API_KEY 并安装 SDK；下例用标准库发起单只标的GET以便观察HTTP后的原始结构，不附自定义诊断日志的敏感内容。先读实际错误和文档，再决定后续调用。

```python
import json, os
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
url="https://api.quantdash.net/v1/quotes?"+urlencode({"symbols":"600519.SH"})
req=Request(url,headers={"X-API-Key":os.environ["QUANTDASH_API_KEY"]})
try:
    with urlopen(req,timeout=12) as resp:
        payload=json.load(resp)
    print(check(payload,"600519.SH"))
except HTTPError as exc:
    print("HTTP",exc.code)
```

业务层实际还应处理超时、无效 JSON、未知业务错误和过期时间戳，不直接重试所有错误。SDK提供异常和部分自动重试机制，具体版本行为需核对；HTTP 200返回空表也不代表停牌。不通过读取接口推断委托、成交或订单状态；只访问账户有权使用的行情。

## 4. FAQ

**Q：1. DataFrame 非空就能进入计算吗？**

**A：** 不代表字段完整，仍要按标的和已声明的数值合同检查。

**Q：2. 429 是否应该马上重新发请求？**

**A：** 不，依据响应的节流信息和账户限制退避，不能增加错误风暴。

**Q：3. 合成响应里的 message 是官方错误码吗？**

**A：** 不是，四组夹具测试应用层健壮性，非全量API协议认证。

## 5. 小结

分别验证HTTP、响应结构、业务字段和实际行情有效期；分类错误之后再安排退避、停止或人工核验。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
