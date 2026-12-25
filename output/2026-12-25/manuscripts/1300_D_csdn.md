# 股票 Skill 安装后不能查行情：三种宿主能力与只读验证

**一句话回答：** Skill 通常告诉助手如何做任务，能否真的取行情由宿主是否执行工具、配置网络与凭据决定；先验工具列表，再验读操作。

## 1. 把说明文档、工具进程和模型区分开来

有些客户端只承载自然语言和附件，读取 Skill 的 Markdown 文档不意味着能运行 Python。另一些客户端能在本机执行脚本，但没有网络权限或 Key。可调用标准输入输出 MCP 的客户端还需完成服务注册、初始化、工具发现及授权。一个模型回答“我可以查”不能作为真实能力证明。

QuantDash 官方本地 MCP 源码包含 get_quotes(symbols) 与 get_klines(symbol,period,count,adjust)，实际调用 SDK 的报价与K线资源；服务在 stdio 启动。安装后要核对列表是否实际包含这些工具。源码可读不代表本次已经接通客户端或真实行情。

## 2. 为三种宿主写清能力决策

| 宿主已观察能力 | 可以交付什么 |
| --- | --- |
| 只读 Skill 文档 | 解释流程及给用户可执行代码 |
| 本地 Python 但无授权网络 | 运行离线夹具；不报实时价 |
| 授权读行情能力与安全凭据 | 只读最小查询并核返回 |

如下仅用人工设定的布尔状态模拟入口选择，真正宿主标记来自实际工具注册检查，不能由模型创作。

```python
def route(can_python, can_http, key_configured, tools):
    if key_configured and {"get_quotes","get_klines"} <= set(tools):
        return "verify_registered_mcp"
    if can_python:
        if can_http and key_configured:
            return "verify_sdk_read"
        return "offline_only"
    if can_http and key_configured:
        return "verify_authorized_http"
    return "instructions_only"

assert route(False,False,False,[])=="instructions_only"
assert route(True,False,False,[])=="offline_only"
assert route(True,True,True,[])=="verify_sdk_read"
print(route(False,False,True,["get_quotes","get_klines"]))
```

最后一种返回的是待验证注册，而非已经取到行情。工具的存在也不保证 API Key 有对应接口授权。在客户端配置里传递凭据，避免聊天正文、日志、截图和导出文件泄露。

## 3. 做一个最小可验收查询

在实际支持 MCP 的客户端按其私密凭据配置方式设置 QUANTDASH_API_KEY；官方工具入口为 quantdash-mcp。应查看 tools/list 的真实结果，发现 get_quotes 后仅查询600519.SH，核对返回 source、queried_utc、data 与底层行情 timestamp。查询时间是服务处理时间，不是报价时间。若注册受限但本地可执行且获权，可用 SDK 验证。

```python
from quantdash import QuantDash
qd=QuantDash()
rows=qd.quotes.get(symbols=["600519.SH"])
for row in rows:
    if row.get("symbol")=="600519.SH":
        print(row.get("last_price"),row.get("timestamp"))
```

未安装客户端组件、无授权网络、接口401/403/429、缺价格或时间戳，应报告各自原因。单只示例未实际联网；get_klines支持设定 period 与 count，真实市场数据范围以账户为准。仅仅有协议客户端不能开通数据权限；MCP是读工具，不发交易指令。若查询失败应返回“当前未取到报价”及需要用户执行的步骤。

## 4. FAQ

**Q：1. 为什么安装 Skill 后 AI 照样编行情？**

**A：** 如果没有真实工具结果门禁，模型可能依据历史信息或推测，必须把数据来源和时点作为输出条件。

**Q：2. Key 能不能直接粘贴在普通聊天？**

**A：** 不应。使用宿主的安全凭据传递方式，结果只包括所需行情。

**Q：3. 注册 MCP 能否访问任何股票或分钟线？**

**A：** 不代表扩展市场权限与历史窗口，应小范围按账户实测。

## 5. 小结

从真实能力清单出发，逐步验证工具注册和单只行情，再扩展查询范围。故障时不要自动切换未授权的数据途径。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
