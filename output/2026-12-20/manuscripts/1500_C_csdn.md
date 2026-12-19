# 三市场股票API看板：按组保留观测、403与超时状态

**一句话回答：** 三市场看板应按市场分别验证代码和读取快照，保留每组状态；港股403或美股超时，不该让有效A股资料被清空，也不能据此断言全服务故障。

## 1. 一个大异常不该覆盖所有分组

混合自选页把三个市场放在同一逻辑里，任意一处异常就返回空表，读者会以为所有资料都不可用。另一种错误是为了保持完整，把失败市场填成零或借用其他价格。两者都隐藏了实际证据。

应让每一组拥有自己的请求清单、身份核验、数据和错误标签。分组并不代表必须使用不同Key，而是把同一授权下的资源结果分开保存。

## 2. 身份与快照各有一次检查

QuantDash的instruments按代码读取元数据，quotes按symbols读取快照。先核symbol、name和exchange，再对每组确认返回代码不越界、不重复，缺项不能靠模型补齐。

| 分组结果 | 页面可以展示 | 不应做的处理 |
| --- | --- | --- |
| CN有有效观测 | 保留该组数值和时戳 | 因HK失败而清空 |
| HK返回403 | 明确权限不足 | 换Key或猜价格 |
| US超时 | 明确请求未完成 | 当成休市或零价格 |
| 部分代码无有效字段 | 缺项列表 | 默默当全量成功 |

三个小样本都失败，也不能单凭它们证明官方全局故障。需要更广的独立证据，尤其权限、参数和网络路径本就可能分别出问题。

## 3. 有界并发的三组人工响应

下面每组只有一个示例代码，名称、交易所、价格和时间戳都为人工夹具。CN正常、HK403、US超时分别保留；并发最多2组，不出现无限范围重试。

```python
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
GROUPS = {"CN":["600519.SH"],"HK":["00700.HK"],"US":["AAPL.US"]}

def group_read(market,symbols,metadata,quotes):
    try:
        instruments = metadata(symbols)
        by = {x["symbol"]:x for x in instruments}
        if len(by)!=len(instruments) or set(by)!=set(symbols):
            raise ValueError("元数据缺项重复或越界")
        if any(not by[s].get("name") or not by[s].get("exchange") for s in symbols):
            raise ValueError("身份字段不足")
        data = quotes(symbols)
        received = [x.get("symbol") for x in data]
        if len(set(received))!=len(received) or set(received)-set(symbols):
            raise ValueError("快照代码重复或越界")
        valid = []
        for x in data:
            if (x.get("last_price") is not None and isfinite(float(x["last_price"]))
                and float(x["last_price"])>0 and type(x.get("timestamp")) is int):
                valid.append({k:x[k] for k in ["symbol","last_price","timestamp"]})
        missing = sorted(set(symbols)-{x["symbol"] for x in valid})
        return {"market":market,"status":"observed" if not missing else "partial_or_invalid",
                "data":valid,"missing":missing}
    except Exception as exc:
        return {"market":market,"status":"permission_denied" if getattr(exc,"status_code",None)==403
                else "query_error","data":[],"error_type":type(exc).__name__}

class Forbidden(Exception): status_code = 403
calls = []
def meta(symbols):
    return [{"symbol":s,"name":"synthetic","exchange":"synthetic"} for s in symbols]
def price(symbols):
    calls.append(tuple(symbols))
    if symbols==GROUPS["HK"]: raise Forbidden()
    if symbols==GROUPS["US"]: raise TimeoutError()
    return [{"symbol":symbols[0],"last_price":100,"timestamp":1000}]
def one(item):
    market,symbols = item
    return group_read(market,symbols,meta,price)
with ThreadPoolExecutor(max_workers=2) as pool:
    results = dict(zip(GROUPS,pool.map(one,GROUPS.items())))
assert results["CN"]["status"]=="observed" and results["CN"]["data"]
assert results["HK"]["status"]=="permission_denied" and not results["HK"]["data"]
assert results["US"]["status"]=="query_error" and not results["US"]["data"]
assert len(calls)==3
print(results)
```

future的结果按原分组键保存，但价格字段仍需依自己的观测时点解释。并发完成时间接近不意味着市场价格同步，跨币种绝对值也不应直接排序成估值结论。

## 4. 真实调用沿用同一个授权环境

每组独立客户端只读取QUANTDASH_API_KEY，不生成新Key，不尝试其他账户。元数据列表与快照列表分别核验，关闭内部重试使此例的尝试次数更清晰。

```python
from quantdash import QuantDash
# GROUPS和group_read沿用前段。每个分组只用同一受保护环境Key，不换Key绕过拒绝。
def real_one(item):
    market,symbols = item
    with QuantDash(timeout=5,max_retries=0) as qd:
        return group_read(market,symbols,
            lambda values:qd.instruments.get(values),
            lambda values:qd.quotes.get(symbols=values))
with ThreadPoolExecutor(max_workers=2) as pool:
    actual = dict(zip(GROUPS,pool.map(real_one,GROUPS.items())))
# 每个分组独立保留状态与原观测时戳，不将成功价格补入失败分组。
print(actual)
```

当前市场覆盖和账户权限没有在本文实测。将来持久保存时，可为CN、HK、US分别写响应文件与安全诊断，保持请求清单、字段和状态，不把Key或认证头写入文件。

## 5. 汇总页应保留“不完整”的含义

如果只有CN成功，页面可以显示“CN有观测，HK权限不足，US请求未完成”，而不是“全球行情正常”或“全部服务故障”。旧缓存若要展示，也要保留旧日期与缓存标志，不能成为本轮新资料。

本例仅支持分组隔离与有限字段检查，不代表官方跨市场SLA，也不提供403绕过方案。时间戳、新鲜度、价格单位和最终会话状态仍需按市场各自核查。

## 6. FAQ

**Q：1. 分市场查询意味着每组都要另一个Key吗？**

**A：** 不意味着。可以沿用同一受保护凭证，只是每组授权和返回状态要独立处理。

**Q：2. HK403之后多查几个港股能证明什么？**

**A：** 不能自动解决授权问题。应先记录资源拒绝并按账户权限核查，不扩大范围或切换凭证绕过。

**Q：3. 还有一组成功，能说系统完全正常吗？**

**A：** 不能。只能说该组样本有有效观测，其他组仍保留各自失败或缺项状态。

## 7. 小结

分组不是把错误藏起来，而是让正确资料与失败原因同时可见。每个市场独立保留身份、时点和状态，整页才不会被一个异常错误清空。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
