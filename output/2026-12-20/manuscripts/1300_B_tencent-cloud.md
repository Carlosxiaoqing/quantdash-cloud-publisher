# 行情请求怎样留可定位编号：逻辑任务、尝试与重试账本

**一句话回答：** 请求编号应由本地把逻辑任务与每次尝试分别关联；同一任务成功或停止只产生一条业务结果，重试日志保留各次状态与等待。

## 1. 一张截图难以说明是哪次尝试

个人脚本失败后，若只留“取不到”，往往无法知道是哪只股票、哪个窗口、是否已经重试或最后有没有成功。相反，把服务器完整错误和请求头发出去，又可能泄露Key。需要的是结构化关联，不是更多未经清洗的文本。

logical_request_id表示一件业务读取，attempt_id表示一次实际尝试。它们都是应用生成，不是QuantDash承诺会返回的Header，也不能拿本地编号冒充供应商工单号。

## 2. 访问记录与业务结果分开

| 记录 | 一条对应什么 | 核查用途 |
| --- | --- | --- |
| 访问 | 一次尝试 | 状态、耗时、范围与返回行数 |
| 业务结果 | 一个逻辑任务结束 | 成功、拒绝、延期或未完成 |
| 等待 | 明确的重试要求 | 是否尊重毫秒提示与自身预算 |

记录可以包含安全股票代码与窗口，但不含认证头、Key或完整异常正文。若日线任务还需period、adjust、start/end，应一起登记，使编号能定位到实际数据口径。

## 3. 429后成功与403停止的合成例子

下面第一个任务先429再200，第二个403立即停止，共3条访问记录、2条业务结果，其中成功完成只有1条。假响应不含真实行情，wait_ms只收集等待值，不执行真实休眠。


```python
from uuid import uuid4
from time import monotonic

def logical_read(symbols,fetch,wait_ms,max_attempts=2,max_wait_ms=30000):
    logical_id = str(uuid4())
    accesses = []
    waited = 0
    outcome = "not_started"
    for index in range(max_attempts):
        attempt_id = str(uuid4())
        started = monotonic()
        try:
            response = fetch(symbols)
        except Exception as exc:
            accesses.append({"logical_request_id":logical_id,"attempt_id":attempt_id,
                             "symbols":list(symbols),"status":"transport_error",
                             "error_type":type(exc).__name__,"elapsed_ms":(monotonic()-started)*1000})
            outcome = "transport_error";break
        status = response["http_status"]
        data = response.get("data",[])
        accesses.append({"logical_request_id":logical_id,"attempt_id":attempt_id,
                         "symbols":list(symbols),"status":status,
                         "rows":len(data) if isinstance(data,list) else None,
                         "elapsed_ms":(monotonic()-started)*1000})
        if status==200:
            outcome = "completed";break
        if status!=429:
            outcome = "permission_denied" if status==403 else "http_failed";break
        delay = response.get("retry_after_ms")
        if type(delay) is not int or delay<0 or waited+delay>max_wait_ms:
            outcome = "deferred_retry_hint_or_budget";break
        if index+1>=max_attempts:
            outcome = "attempt_limit";break
        wait_ms(delay);waited += delay  # 不将服务要求的等待偷偷缩短。
    business = {"logical_request_id":logical_id,"symbols":list(symbols),
                "outcome":outcome,"attempts":len(accesses),"waited_ms":waited}
    return accesses,business

def sequence(rows):
    it = iter(rows)
    return lambda symbols:next(it)
waits = []
a,one = logical_read(["600519.SH"],sequence([
    {"http_status":429,"retry_after_ms":1500},
    {"http_status":200,"data":[{"symbol":"600519.SH","synthetic":True}]}]),waits.append)
b,two = logical_read(["00700.HK"],sequence([{"http_status":403}]),waits.append)
assert len(a+b)==3 and len([one,two])==2 and waits==[1500]
assert one["outcome"]=="completed" and two["outcome"]=="permission_denied"
assert len({x["attempt_id"] for x in a+b})==3
assert len({x["logical_request_id"] for x in a})==1
print({"accesses":a+b,"business_results":[one,two]})
```

retry_after_ms在这里来自结构化响应，并不是随意猜一个秒数。若提示缺失、无效或超过项目可等待预算，示例延期而不是缩短等待后继续。403不自动重试、换Key或扩到其他市场。

## 4. REST调用可以适配同一记录合同

已核实的客户端使用x-api-key与股票端点；下面用httpx构造一次GET，显式把可能的毫秒等待提示交给本地控制器。它不依赖SDK内部重试，因此不会把多次网络尝试藏在一个attempt_id里。


```python
import os,time,httpx
key = os.environ.get("QUANTDASH_API_KEY")
if not key: raise ValueError("Key未设置，不打印环境")
def fetch(symbols):
    response = httpx.get("https://api.quantdash.net/v1/quotes",
        params={"symbols":",".join(symbols)},headers={"X-API-Key":key},timeout=5)
    body = response.json()
    return {"http_status":response.status_code,"data":body.get("data",[]),
            "retry_after_ms":body.get("retry_after_ms")}
# 自定义单次传输没有SDK内部重试；不记录请求头或服务器完整正文。
# accesses,business = logical_read(["600519.SH"],fetch,lambda ms:time.sleep(ms/1000))
```

真实返回的data和字段仍需另做身份、缺项及质量检查。200只表示传输层结果，不能直接解释为全部价格完整；这个日志包装不负责验证行情本身，也没有报告当前账户覆盖。

## 5. 什么信息适合给自己或支持方

可分享本地编号、发生时刻、端点类型、代码范围、状态与耗时，再附脱敏的字段清单。不要为了“编号一致”给Key算公开摘要，也不把所有响应体塞进日志。排查跨平台问题时，先说明本地编号的含义，避免对方误认为它是官方请求头。

本文仅支持个人应用可观测性，不提供官方请求追踪服务。成功后的访问记录仍保留，失败任务也有业务结果，才能区分一度失败后恢复与从未成功。

## 6. FAQ

**Q：1. 重试成功后，还要保留429那条吗？**

**A：** 要。它说明访问次数与等待过程，不能只留最终200而丢失资源消耗和故障历史。

**Q：2. 超过可等待预算，可以把提示时间截短吗？**

**A：** 不应为了继续请求而缩短服务要求。可以延期或停止，并明确没有完成剩余尝试。

**Q：3. logical_request_id能在官方响应里找到吗？**

**A：** 本例编号完全本地生成，不声称官方会回传或支持按它查询。

## 7. 小结

一个任务一个结果，每次尝试各有编号。把等待、状态和安全参数串起来，调试才能还原过程，而不是只剩一张无法定位的截图。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
