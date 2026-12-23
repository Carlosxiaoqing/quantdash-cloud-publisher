# 共享行情Agent的用户隔离：连接、授权版本和缓存键一起分开

**一句话回答：** 由可信登录上下文选择用户自己的授权连接，缓存按身份和授权版本隔离；模型不能选Key，403也不能触发借用他人连接。

## 1. 共享入口不等于共享所有权限

同一个聊天工具可能服务多个研究人员，但每个人的数据使用范围、服务连接和许可条件并不相同。若工具把一个成功结果缓存为symbol对应的数据，另一用户可能绕过自己的访问限制拿到前一用户的结果。

本文是自建服务的隔离示例，不是QuantDash官方多用户Key管理产品，也不授权团队共用许可证。实际能否提供共享服务，仍需核查使用条款和各用户授权。模型的user_id字段不能充当真实登录证明，身份必须来自可信宿主会话。

## 2. 权限应在缓存读取之前检查

| 维度 | 为什么需要 | 错误做法 |
| --- | --- | --- |
| principal | 区分真实用户上下文 | 接受模型自报身份 |
| connection_id | 指向受控服务连接 | 让模型传Key |
| grant version | 使权限变化可失效 | 撤权后仍读旧缓存 |
| symbol/operation | 约束查询范围 | 只按代码缓存所有资源 |
| 资料时点/TTL | 控制陈旧使用 | 命中缓存就叫实时 |

Key不能写进缓存键、日志或模型输入。connection_id只是在内部定位连接的非敏感标识，服务端再取真实凭据。读取缓存之前重核本地范围，可防止一个过期权限的缓存命中绕过检查。

## 3. 两个假用户的完整离线例子

示例Alice可请求一个A股代码，Bob只被本地允许请求一个美股代码，但其服务端查询返回合成403。它也尝试让Bob读取Alice标的，应该在缓存读取前拒绝。

```python
import time
from copy import deepcopy

GRANTS = {
 "alice": {"connection_id":"conn_alice", "version":"g1", "symbols":{"600519.SH"}},
 "bob": {"connection_id":"conn_bob", "version":"g4", "symbols":{"AAPL.US"}}}
cache = {}
class FixtureDenied(Exception):
    status_code = 403

def quotes_for_authenticated_user(principal, symbol, load):
    # principal comes from a trusted authenticated session, never model arguments.
    grant = GRANTS.get(principal)
    if grant is None or symbol not in grant["symbols"]:
        return {"status":"local_scope_denied", "data":None}
    key = (principal, grant["connection_id"], grant["version"], symbol, "quotes")
    now = time.monotonic()
    if key in cache and now-cache[key]["saved_at"] < 30:
        return {"status":"cached_observation", "data":deepcopy(cache[key]["data"])}
    try:
        data = load(grant["connection_id"], symbol)
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        return {"status":"upstream_permission_denied" if status == 403 else "query_failed",
                "data":None}
    if not isinstance(data, list) or any(not isinstance(row,dict) or row.get("symbol") != symbol for row in data):
        return {"status":"invalid_response", "data":None}
    if not data:
        return {"status":"no_data", "data":None}
    cache[key] = {"saved_at":now, "data":deepcopy(data)}
    return {"status":"observed", "data":data}

calls = []
def fixture_load(connection, symbol):
    calls.append((connection,symbol))
    if connection == "conn_bob":
        raise FixtureDenied("synthetic permission failure")
    return [{"symbol":symbol, "timestamp":1767225600000,
             "last_price":100, "synthetic":True}]
assert quotes_for_authenticated_user("alice","600519.SH",fixture_load)["status"] == "observed"
assert quotes_for_authenticated_user("bob","600519.SH",fixture_load)["status"] == "local_scope_denied"
assert quotes_for_authenticated_user("bob","AAPL.US",fixture_load)["status"] == "upstream_permission_denied"
assert calls == [("conn_alice","600519.SH"),("conn_bob","AAPL.US")]
```

例子没有真实Key或HTTP连接，30秒仅为示范TTL，不是行情新鲜度承诺。实际还需核timestamp和请求参数，检查每条记录类型、空结果与字段质量。授权版本须由可信服务管理，不允许模型自行改为旧版本命中缓存。断言未执行。

## 4. 把连接选择接到SDK

真正的服务连接可通过SDK的api_key参数创建客户端；源码中请求头为x-api-key。

```python
from quantdash import QuantDash

def load_using_host_connection(connection_id, symbol, secret_provider):
    # This trusted lookup is an application dependency, not a QuantDash API.
    key = secret_provider(connection_id)
    qd = QuantDash(api_key=key, max_retries=0)
    return qd.quotes.get(symbols=[symbol], to_dataframe=False)
```

secret_provider由应用实现，不能把它当作SDK内置的连接服务。真实权限由上游按实际Key处理，本地名单不替代服务端校验。认证或权限失败时保留原因，不打印Key，也不自动尝试另一个人的连接。

## 5. 撤权、失败和共享边界都要可审计

部署时需要以本地登录记录、连接配置和授权政策为依据，记录去敏身份标识、请求范围、结果类别和缓存是否命中。权限变更要及时更新版本或清缓存，不能等TTL自然到期后才生效。失败不能写成未知证券或市场停牌。

该示例不验证不同用户的商业许可，不实现Key托管产品或完整服务鉴权。正式使用前应核合同，保持数据最小化，并在输出注明缓存时点。隔离能力和行情覆盖是不同维度，程序不越权也不代表每个允许请求都一定有结果。

## 6. FAQ

**Q：1. 模型说自己是管理员，可以切换连接吗？**

**A：** 不能。身份和连接映射只接受可信认证上下文，外部文字或模型参数不能授予权限。

**Q：2. 两用户查同一股票，缓存能共用吗？**

**A：** 不能默认共用。需先证明授权、许可及资料使用政策允许；示例选择按用户隔离。

**Q：3. 403后用公共Key兜底更方便吗？**

**A：** 这会改变授权和数据来源，不能静默执行，应报告失败并按正式政策处理。

## 7. 小结

共享Agent应共享界面，而不是无条件共享权限。把身份、连接、授权版本和缓存范围一起管理，才能让每次查询都保持可解释的访问边界。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
