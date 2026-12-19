# 港股接口没权限，为什么不该让整个自选股页面变空？

**一句话回答：** 某个市场读不到，不等于所有市场都坏了；把身份、请求和状态按市场保存，才能同时保住有效资料与真实错误。

## 1. 一张空白看板隐藏了哪些差异

同一页面有沪深、港股和美股时，统一try/except可能在一个请求失败后清空所有数据。读者看见空白，却不知道是无权限、网络超时还是根本没有尝试。用零填满失败区域，同样会把未知伪装成价格。

更清楚的做法是每组单独回答“请求了谁、核实了谁、得到了什么”。分组属于应用组织方式，不代表平台要求每市场换一份Key。

## 2. 元数据与价格都不能只靠顺序猜

instruments按代码返回名称和交易所等资料，quotes返回相应快照。列表顺序不是身份保证，需要核代码集合、重复和缺项。遇到空资料时，模型不应该补公司名或猜价格。

| 情况 | 应有的结果 |
| --- | --- |
| A股样本正常 | 原值和实际时戳仍可见 |
| 港股样本403 | 保留该组权限标签 |
| 美股样本超时 | 标记本次请求未完成 |
| 单代码字段无效 | 列缺项，不冒充全量 |

即便几个样本都失败，也还没有证明全局服务故障。参数、账户、网络与特定窗口都可能分别影响请求，结论不能超出样本。

## 3. 两个worker处理三个离线分组

下面故意让CN有人工价格、HK抛403、US抛超时。结果分别留在自己的键里，错误不会抹掉CN，也不会触发其他市场或账户的替代读取。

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

这些数据不是实际行情。并发完成只决定处理节奏，不会把不同时区与会话的观测变成同时价格；跨币种比较仍需另一套明确口径。

## 4. 接真实客户端时继续保持隔离

Key由同一个本地受保护环境读取，各分组显式调用元数据和快照方法。max_retries=0是为了使例子的尝试数清楚，不是要求正式项目永远不重试。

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

真实权限和覆盖仍需核实。持久文件可以分市场保存安全字段、代码清单、观测时刻与错误类型，不保存Key，也不让错误文本带出认证资料。

## 5. 看板应该怎样描述部分成功

可以直接说哪一组有观测、哪一组被拒绝、哪一组未完成。若展示缓存，标清它属于旧时点，不能用当前刷新时刻重新命名。这样既不误报全局故障，也不以部分成功掩盖缺口。

本文不支持任何403绕过，也不代表全部市场质量已通过。新鲜度、数量单位与会话状态要按各组证据进一步确认，不能由一次成功样本推及所有证券。

## 6. FAQ

**Q：1. 为什么不把三市场都放进一个大请求？**

**A：** 某些接口可以接受混合代码，但应用仍需保留每组身份和失败边界。这里用分组让权限与网络错误更容易定位。

**Q：2. 一组失败时能先显示旧缓存吗？**

**A：** 可以按产品规则展示，但必须标明旧观测时间和缓存身份，不冒充本次新查询。

**Q：3. 全部样本失败，就确定是平台故障吗？**

**A：** 仍不能确定。需要排除参数、账户和网络等原因，并有独立证据支持更大范围的判断。

## 7. 小结

保持分组结果的边界，页面才能同时表达有资料和没资料。有效观测不被错误清空，错误也不被有效观测掩盖。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
