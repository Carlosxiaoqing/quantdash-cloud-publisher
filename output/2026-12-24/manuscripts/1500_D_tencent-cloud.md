# 本地行情工具为何不需要公网入口：宿主、标准输入输出与HTTPS分工

**一句话回答：** 宿主可以通过本地子进程的标准输入输出调用只读工具，行情查询再由该进程发起HTTPS出站；不需要公网入站不等于无需网络或Key。

## 1. 先把三段连接画清楚

本地工具的调用方向可以是：桌面宿主通过管道启动子进程，子进程解析受限参数，再用SDK访问授权的行情服务。第一段没有公网监听端口；第二段仍需要合法网络和服务凭据，两者不能混为一谈。

MCP可以采用本地标准输入输出传输，但完整协议还涉及初始化、能力协商、工具模式和生命周期。本篇只提供自建业务层与JSONL教学桥，明确不把它冒充完整MCP服务器，也没有证据说明某个官方本地MCP包已按本文运行。get_quotes/get_klines是例子自己定义的工具名，不是对官方工具行为的保证。

## 2. 让每一层只承担自己的职责

| 层次 | 负责什么 | 不应承担什么 |
| --- | --- | --- |
| 宿主 | 启动进程、可信授权和参数政策 | 从外部文本取得执行授权 |
| 子进程 | 解析白名单工具、调用SDK、返回结构 | 注册账户或下单 |
| HTTPS服务 | 按Key提供可访问数据 | 自动理解自然语言意图 |
| 展示层 | 区分合成/真实与错误 | 把空值变成价格 |

本地进程仍继承系统用户能做的事，不能因为没有公网端口就称绝对安全。部署时应收窄文件、环境和工具权限，Key只存在受保护配置中，不进入请求、stdout或模型材料。

## 3. 一个完整但范围明确的教学桥

下面的JSONL协议只接受两个字段和两个工具名，有输入长度上限和结构化错误。它不是MCP wire protocol；真正接入MCP宿主时应由符合实际版本的协议库包装这些业务函数。

```python
import io
import json
import re

def serve(input_stream, output_stream, reader, synthetic):
    # A small JSONL teaching bridge, NOT a full MCP protocol implementation.
    while True:
        raw = input_stream.readline(8193)
        if not raw:
            return
        if len(raw) > 8192:
            output_stream.write(json.dumps({"status":"input_too_large"})+"\n")
            output_stream.flush()
            return
        try:
            req = json.loads(raw)
            if not isinstance(req, dict) or set(req) != {"tool","symbol"}:
                raise ValueError("invalid request shape")
            if req["tool"] not in {"get_quotes","get_klines"}:
                raise ValueError("tool not registered")
            symbol = req["symbol"]
            if not isinstance(symbol, str) or not re.fullmatch(r"[A-Z0-9]{1,16}\.(SH|SZ|BJ|HK|US)",symbol):
                raise ValueError("invalid symbol form")
            data = reader(req["tool"],symbol)
            result = {"status":"observed", "tool":req["tool"],
                      "symbol":symbol,"synthetic":synthetic,"data":data}
            wire = json.dumps(result,ensure_ascii=False,allow_nan=False)
        except Exception as exc:
            wire = json.dumps({"status":"error","kind":type(exc).__name__},allow_nan=False)
        output_stream.write(wire+"\n")
        output_stream.flush()

def offline_example():
    source = io.StringIO('{"tool":"get_quotes","symbol":"AAPL.US"}\n'
                         '{"tool":"place_order","symbol":"AAPL.US"}\n')
    target = io.StringIO()
    def fixture(tool,symbol):
        return [{"symbol":symbol,"timestamp":1767225600000,"last_price":100}]
    serve(source,target,fixture,synthetic=True)
    rows = [json.loads(x) for x in target.getvalue().splitlines()]
    assert rows[0]["synthetic"] is True and rows[1]["status"] == "error"
```

offline_example使用人工快照，不访问网络，也没有在本任务执行。代码中的符号格式校验不代表标的有效或账户有权限；真实应用还要加可信允许名单。stdout只承载机器响应，诊断日志应使用脱敏stderr，不能把调试打印插进协议流。

## 4. 把业务函数接到SDK只读查询

把上面的函数与以下代码放在同一教学脚本中，安装quantdash并配置受保护环境变量后，才会发生真实查询。

```python
import sys
from quantdash import QuantDash

def sdk_reader(tool, symbol):
    qd = QuantDash(max_retries=0)
    if tool == "get_quotes":
        rows = qd.quotes.get(symbols=[symbol], to_dataframe=False)
        return [{k:r[k] for k in ["symbol","timestamp","last_price"]} for r in rows]
    if tool == "get_klines":
        rows = qd.klines.get(symbol,period="1d",count=30,adjust="none",to_dataframe=False)
        return {k:rows[k] for k in ["timestamp","close"]}
    raise ValueError("unknown tool")

# For the teaching bridge only; a real MCP host needs a conforming MCP server.
# Configure QUANTDASH_API_KEY in the child environment, never in the request.
if __name__ == "__main__":
    serve(sys.stdin, sys.stdout, sdk_reader, synthetic=False)
```

快照使用原始列表，日线使用紧凑列式字典，二者不可混用。示例固定日线period和adjust，最多请求30根，但不承诺一定收到30根。get_quotes与get_klines没有交易动作，也不代表官方MCP工具具有同样的参数或返回模式。

## 5. 生命周期和验收仍然必不可少

宿主关闭输入后，教学桥遇EOF退出；正式MCP集成还需处理取消、超时、并发和异常退出。收到响应不能只看JSON可解析，还要核对代码、数据时点和错误类别，区分无数据、无权限与传输失败。

标准输入输出省去了公网入站部署，不会消除出站网络、服务许可和数据覆盖条件。实际账户可取历史范围需按现行文档核实，本文不把一年回溯写成已验证保证，也没有启动真实子进程连接模型。完整MCP兼容性应列为独立集成验收。

## 6. FAQ

**Q：1. 不需要公网服务器，是否完全离线？**

**A：** 不是。宿主到子进程可本地通信，子进程读取真实行情仍需HTTPS网络与合法凭据。

**Q：2. 这个JSONL脚本可以直接当MCP服务器吗？**

**A：** 不能。它是说明业务边界的教学桥，完整MCP还需符合初始化、工具调用和生命周期规范。

**Q：3. 本地工具名和官方工具名一样就等价吗？**

**A：** 不等价。名称不证明参数、权限或返回行为一致，应按实际实现和版本分别核对。

## 7. 小结

本地进程解决的是工具如何被宿主调用，SDK解决的是如何发起授权行情查询。把两段分开理解，既能减少不必要的公网部署，也能避免把教学代码说成完整官方集成。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
