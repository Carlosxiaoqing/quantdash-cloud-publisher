# MCP stdio 首条消息解析失败：先检查标准输出是否被日志污染

**一句话回答：** stdio 服务的标准输出用于协议消息，启动横幅或调试 print 可能使客户端第一帧不是合法消息；先分离协议流与脱敏日志，再检查初始化与工具注册。

## 1. 终端启动成功为何客户端仍失败

在终端看到“服务已启动”便认为运行正常，对网络服务器可能只是状态提示，对 stdio 工具却有可能破坏协议。真实 QuantDash 本地 MCP 入口 qd_server.py 使用 FastMCP，main 选择 stdio 传输，注册 get_quotes 与 get_klines 等只读工具。工具内部通过 QuantDash SDK 查询获权资源；这并不意味着可用自写字符串接管SDK官方协议。

| 标准流 | 用途 |
| --- | --- |
| stdin | 客户端传入协议消息 |
| stdout | 服务输出协议定义消息 |
| stderr | 启动日志、去敏诊断 |

客户端可能需要初始化握手、版本协商及工具列表。单凭 json.loads 能解析一行也不能说明协议所有要求满足。

## 2. 用一组人工消息说明故障

```python
import json
from io import StringIO
def inspect_lines(text):
    for line in text.splitlines():
        message=json.loads(line)
        if not isinstance(message,dict) or message.get("jsonrpc")!="2.0":
            raise ValueError("not jsonrpc shape")
        yield message

protocol=StringIO()
log=StringIO()
print("ready",file=log)
print(json.dumps({"jsonrpc":"2.0","id":1,"result":{"tools":[]}}),file=protocol)
try:
    list(inspect_lines(log.getvalue()+protocol.getvalue()))
except (ValueError,TypeError):
    print("mixed stream detected")
else:
    raise AssertionError("diagnostic line escaped")
assert list(inspect_lines(protocol.getvalue()))[0]["id"]==1
```

这是检查 JSON 行污染的教学片段，不执行真正的 MCP 初始化，也不是协议认证工具。生产日志可用 logging 设置 stderr，不直接 print 到stdout。错误内容只保留状态和技术分类，Key及请求头不输出；异常追踪也要注意第三方库可能包含秘密。

## 3. 真实客户端的核验顺序

从官方源码或可信安装渠道部署 quantdash-mcp 后，根据实际宿主使用 stdio 的配置方式管理子进程，注入个人 QUANTDASH_API_KEY。客户端首次握手后检查实际工具列表，确认 get_quotes 的参数是 symbols；get_klines支持symbol、period、count与adjust（具体版本限制以工具声明为准）。

若怀疑原生 SDK 无法取数，可在独立授权 Python 环境验证最小查询，而不会混入 MCP stdout：

```python
from quantdash import QuantDash
qd=QuantDash()
rows=qd.quotes.get(symbols=["600519.SH"])
for q in rows:
    print(q["symbol"],q.get("timestamp"),q.get("last_price"))
```

在单独的终端调试输出允许使用 print，不要把这个输出拼入 MCP 服务器的标准流。若SDK无网络权限、401/403或限流，就处理接口问题；若 SDK 成功、客户端初始化仍失败，检查可执行路径、运行版本、启动标准流、工具注册。客户端能显示工具列表仍不代表实盘查询成功，真实历史范围和标的市场权限以账户核实。本文未连接任何客户端，也未运行真实查询。

## 4. FAQ

**Q：1. 日志行也是JSON对象就能放stdout吗？**

**A：** 不一定，它必须符合协议和当前请求上下文，普通结构化日志不是协议响应。

**Q：2. 客户端没有工具列表是否应该放开网络权限？**

**A：** 先核握手和进程配置，不能未经授权提升权限，以免暴露凭据。

**Q：3. 标准流检查通过是否已经完整接通MCP？**

**A：** 不代表已接通，真实客户端的初始化、工具发现和调用结果需依次验证。

## 5. 小结

建立三道验收：干净协议流、实际工具列表、获权行情结果。故障先定位是哪一层，而不是把模型能否回答视为连通证据。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
