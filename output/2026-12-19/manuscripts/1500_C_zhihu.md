# 让OpenClaw读行情之前，哪些边界不能交给模型自行决定？

**一句话回答：** Agent能读行情之前，应先让服务端明确哪些请求被允许；“只读”不会自动限制循环、数量或密钥传播。

## 1. 没有交易动作，也可能出现失控请求

一个工具即便不下单，仍可能不断拉取任意股票和巨大历史窗口。若模型掌握原始Key或能自由指定SDK方法，文字里的限制很容易与真正请求脱节。可靠边界需要落在服务端参数验证与固定调用路径上。

这里为OpenClaw等Agent场景给出自建本地包装，不是QuantDash官方插件。本文不声称客户端已经完成兼容，也没有实现工具注册、认证或传输层。示例仅读取行情，不构成建议或交易系统。

## 2. 能做什么，应当一眼看得出来

本例允许固定的三个代码，每次最多两个。动作只有quotes或klines；后者固定日线、不复权，最多100条和31天窗口，截止不得在未来。每实例每分钟最多5次通过验证的远端尝试，失败尝试也占用名额。

| 请求情况 | 服务端选择 |
| --- | --- |
| 允许代码与读取动作 | 按固定方法调用 |
| 超过数量或窗口 | 在本地拒绝 |
| order等未知动作 | 不接触SDK |
| 意图附带Key或额外字段 | 因精确字段合同被拒绝 |
| 远端403 | 记录权限不足，不换接口 |
| 超出本实例频率 | 返回本地限流状态 |

这些阈值只是教学规则，不是官方配额。入口洪泛、跨实例总量、并发和响应体积还要在完整服务中控制。不能把一段本地函数当成已经部署的安全网关。

## 3. 人工调用能看清每种失败的位置

下面的Mock没有访问行情服务。它用人工价格100表示正常读取，用403属性表示权限错误；超量与未知动作根本不会进入远端读取。审计只留下状态和有限类别，避免Key或任意请求文本进入模型上下文。

```python
from collections import deque
from time import monotonic, time
ALLOWED = {"600519.SH", "00700.HK", "AAPL.US"}

class ReadOnlyTool:
    def __init__(self, client, clock=monotonic, now_ms=lambda:int(time()*1000)):
        self.client, self.clock, self.now_ms = client, clock, now_ms
        self.attempts, self.audit = deque(), []

    def handle(self, request):
        action = request.get("action")
        symbols = request.get("symbols")
        status, data, reason = "rejected", None, None
        try:
            if action not in {"quotes", "klines"}:
                raise ValueError("unknown_action")
            if not isinstance(symbols,list) or not 1 <= len(symbols) <= 2:
                raise ValueError("symbol_count")
            if any(not isinstance(s,str) or s not in ALLOWED for s in symbols):
                raise ValueError("symbol_not_allowed")
            if len(set(symbols)) != len(symbols):
                raise ValueError("duplicate_symbol")
            expected = {"action","symbols"}
            if action == "klines":
                expected |= {"start_time","end_time","count"}
                start,end,count = (request.get(k) for k in ("start_time","end_time","count"))
                if any(type(x) is not int for x in (start,end,count)):
                    raise ValueError("integer_required")
                if not 1 <= count <= 100 or not 0 <= start < end <= self.now_ms():
                    raise ValueError("invalid_window_or_count")
                if end-start > 31*86400000:
                    raise ValueError("window_too_large")
            if set(request) != expected:
                raise ValueError("unexpected_or_missing_fields")
            now = self.clock()
            while self.attempts and now-self.attempts[0] >= 60:
                self.attempts.popleft()
            if len(self.attempts) >= 5:
                raise ValueError("rate_limited")
            self.attempts.append(now)  # 失败的远端尝试同样消耗本地速率名额。
            if action == "quotes":
                data = self.client.quotes.get(symbols=symbols)
            else:
                data = self.client.klines.batch(symbols, period="1d", adjust="none",
                    start_time=start, end_time=end, count=count)
            status = "ok"
        except ValueError as exc:
            reason = str(exc) if str(exc) in {
                "unknown_action","symbol_count","symbol_not_allowed","duplicate_symbol",
                "integer_required","invalid_window_or_count","window_too_large",
                "unexpected_or_missing_fields","rate_limited"} else "invalid_data"
        except Exception as exc:
            status = "permission_denied" if getattr(exc,"status_code",None)==403 else "query_error"
            reason = type(exc).__name__
        self.audit.append({"action":action if action in {"quotes","klines"} else "unsupported",
                           "symbol_count":len(symbols) if isinstance(symbols,list) else 0,
                           "status":status,"reason":reason})
        return {"status":status,"data":data,"reason":reason}

class MockQuotes:
    def __init__(self): self.deny = False
    def get(self, **kwargs):
        if self.deny:
            exc = RuntimeError("redacted"); exc.status_code = 403; raise exc
        return [{"symbol":s,"last_price":100,"synthetic":True} for s in kwargs["symbols"]]
class MockClient:
    def __init__(self): self.quotes = MockQuotes()
c = MockClient()
tool = ReadOnlyTool(c, clock=lambda:0, now_ms=lambda:1700000000000)
assert tool.handle({"action":"quotes","symbols":["00700.HK"]})["status"] == "ok"
assert tool.handle({"action":"quotes","symbols":list(ALLOWED)})["reason"] == "symbol_count"
assert tool.handle({"action":"order","symbols":["00700.HK"]})["reason"] == "unknown_action"
c.quotes.deny = True
assert tool.handle({"action":"quotes","symbols":["00700.HK"]})["status"] == "permission_denied"
print(tool.audit)
```

这里的限流由单调时钟计算，不依赖系统墙钟调整；但每个进程各有一份队列，并非全局配额。参数验证失败和远端调用失败也分开，便于判断是工具合同阻止了请求，还是账户或服务拒绝了请求。

## 4. 为什么不把整个SDK暴露给模型

QuantDash客户端有具体的方法与参数，模型不需要获得任意属性访问。包装只调用已核对的quotes.get和klines.batch，并固定日线、复权与窗口。原始批量日线是按代码分组的字典，后续还需检查缺项，不能把返回对象存在就称作内容完整。

```python
from quantdash import QuantDash
# ReadOnlyTool沿用前一段；Key仅由本地服务进程的环境读取。
with QuantDash() as qd:
    tool = ReadOnlyTool(qd)
    result = tool.handle({"action":"quotes","symbols":["00700.HK"]})
    print(result["status"])
# OpenClaw/其他客户端的调用协议与认证需另外核对；这里没有注册官方插件。
```

QUANTDASH_API_KEY只在本地服务进程环境中读取。客户端输入不包含Key，也不能通过额外字段覆盖服务器设置。客户端方法存在不代表全部市场资料均可访问。实际权限和数据覆盖仍由账户决定，接口方法存在并不表示该账户拥有所有市场资料。

## 5. 从本地包装到真正接入，还差几项确认

客户端协议必须明确参数类型与必填项，入口必须验证调用者身份，多个进程必须共享资源限制。网络超时、SDK内部重试与服务端限流也应一起观察；一次应用调用可能产生多次网络尝试，不能把本地计数误说成严格的远端请求总数。

结果解释是另一个独立问题。快照时间戳是否新、日线会话是否结束、字段是否缺失，都不能由请求合法性推出。只读边界决定工具可以做什么，证据核查决定模型可以说什么。

若未来要接OpenClaw，应先核实当前客户端的工具协议，再把这套合同映射过去。没有协议证据时，只能说提供了自建函数核心，不能说已经对接官方插件或支持某种自动发现机制。

## 6. FAQ

**Q：1. 在提示词里写“只读”够不够？**

**A：** 不够。服务端仍应固定动作、代码和规模，不依赖模型每次都主动遵守文字约束。

**Q：2. 单进程每分钟5次，部署三份后还是5次吗？**

**A：** 不是。这个队列只控制本实例，多实例必须另设共享限流；示例没有承诺全局资源上限。

**Q：3. 本地包装能证明OpenClaw已经兼容了吗？**

**A：** 不能。协议、注册、认证与真实调用都需分别核实，本文不宣称已有官方集成。

## 7. 小结

让Agent访问行情，先把请求权限放进可执行合同，再验证客户端协议与资料质量。模型负责组织任务，密钥与资源边界由服务端掌握。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
