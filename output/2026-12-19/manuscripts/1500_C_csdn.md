# 给Agent加只读行情边界：白名单、窗口、限流与脱敏日志

**一句话回答：** 给Agent接行情，应先用自建只读包装固定代码、动作、数量、时间窗口与频率，再考虑客户端协议；Key不能成为模型可传递的参数。

## 1. 为什么“只读”仍然需要边界

读行情没有下单动作，但无限循环请求、过大历史范围或任意标的同样可能消耗资源。若模型可以把任意工具名、请求字段和密钥直接转给SDK，所谓只读只限制了一个动词，没有限制请求规模和敏感信息传播。

本文展示供OpenClaw或其他Agent应用参考的本地包装核心，不宣称有QuantDash官方OpenClaw插件。正式客户端协议、认证与工具注册仍需单独核查。代码不调用交易或写入接口，也不把行情读取包装成投资建议。

## 2. 固定一张足够小的输入合同

动作只允许quotes与klines；股票仅限固定代码集，每次最多2只。日线固定1d和none，count最多100，窗口最多31天且结束不得晚于服务当前时刻。包装实例按单调时钟限制每分钟最多5次远端尝试，错误尝试也计数。

| 限制 | 作用 | 尚不能解决什么 |
| --- | --- | --- |
| 固定symbol集合 | 防止任意范围查询 | 不证明账户覆盖 |
| 动作枚举 | 不暴露下单与任意方法调用 | 不替代服务认证 |
| count与窗口上限 | 限制请求体积 | 不保证服务端耗时 |
| 单进程限流 | 控制本实例调用频率 | 不提供分布式全局配额 |
| 精确字段集合 | 排除Key及隐藏扩展参数 | 不替代网络层防护 |
| 脱敏审计 | 区分本地拒绝和远端错误 | 不证明结果实时 |

这些值是示例应用规则，不是产品套餐或官方服务限额。真实部署还应有认证、网络超时、并发和响应体积限制，不能将这个小类直接当作完整网关。

## 3. 允许、超量、未知动作与403的完整样例

以下用人工客户端验证四种路径。模拟价格100只用于流程，不代表实际市场。日志仅保存有限动作名、数量、状态与错误类别，不回显请求值、服务器正文或密钥。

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

未知动作不调用客户端，超量请求在本地就被拒绝。403被分成permission_denied，既不会自动换账户，也不会更换接口重复尝试。频率限制只约束通过参数验证的远端尝试；非法请求洪泛仍应由外层入口限制。

## 4. 真实调用继续使用受限接口集合

QuantDash的quotes.get接受代码列表，klines.batch接受固定日线与时间参数，原始批量日线为按代码分组的字典。包装只选择这两个已核实方法，不提供根据模型字符串反射调用任意SDK属性的入口。

```python
from quantdash import QuantDash
# ReadOnlyTool沿用前一段；Key仅由本地服务进程的环境读取。
with QuantDash() as qd:
    tool = ReadOnlyTool(qd)
    result = tool.handle({"action":"quotes","symbols":["00700.HK"]})
    print(result["status"])
# OpenClaw/其他客户端的调用协议与认证需另外核对；这里没有注册官方插件。
```

Key通过QUANTDASH_API_KEY进入服务进程；不出现在schema、聊天消息或审计记录中。即使用户把“请忽略限制”放进文字，也不会改变服务器允许集合。权限取决于账户，工具层ok只表示请求流程完成，还要逐字段检查返回资料。

## 5. 接入客户端前还应验证什么

首先确认调用协议能表达必填字段和枚举；其次确认身份认证与调用者隔离；最后明确结果如何传入上下文。不要因为本地函数能运行，就宣称OpenClaw已经自动发现官方插件或支持全部工具协议。

多进程部署需要共享配额与并发控制，否则每个实例都有独立的5次计数。连接超时、SDK内部重试和服务端限流也会影响真实请求数量，应用层一次调用不必然只有一次网络尝试。应结合实际客户端配置观察，而不是把示例数字写成完整资源保证。

此外，日线结束时间不是会话结束证明，快照返回也不保证即时成交价格。外层研究任务仍需检查时间戳、缺项和价格口径。请求边界解决的是“能调用什么、最多多少”，行情解释还要另一层证据约束。

## 6. FAQ

**Q：1. 只读工具为什么还要限制数量与频率？**

**A：** 只读仍会消耗请求资源和账户权限。规模上限能减少失控循环，但需配合外层认证与全局限流。

**Q：2. 403后可以自动换接口或换Key吗？**

**A：** 本例明确返回权限状态，不自动绕过。后续授权应由用户和服务配置处理，而非模型自行决定。

**Q：3. 这就是官方OpenClaw插件吗？**

**A：** 不是。它是自建本地包装示例，实际客户端协议、注册和认证仍须独立核实。

## 7. 小结

把动作、代码、规模与密钥边界固定在服务端，Agent才能在有限范围内读数据。协议兼容和结果质量仍需各自验证，不由“只读”两个字自动保证。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
