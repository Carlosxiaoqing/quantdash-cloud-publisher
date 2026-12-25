# 用 asyncio 合并相同股票快照请求：二十个等待者只共享一次读取

**一句话回答：** 在单个事件循环中按有效授权范围与完整查询参数登记进行中的任务，其他请求等待同一结果，读取结束后立即撤销登记。

## 1. 先弄清哪些查询可以共用

二十个页面都打开同一行股票，但不同用户的市场授权、延迟级别和字段可能不同。服务器先校验每个请求，再根据服务端确认的租户与授权版本构造键。不能接受浏览器自报的权限标签，也不要把原始密钥拼入日志或缓存键。

| 维度|处理|漏掉的风险 |
| --- | --- | --- |
| 租户与权限版本|服务端确定|跨用户泄露 |
| 标的与查询种类|规范化后入键|回错数据 |
| 未完成任务|共享引用|上游并发过高 |
| 完成后的结果|移出字典|意外变成长缓存 |

## 2. 在隔离环境验证处理逻辑

示例的第一次模拟读取故意超时，二十个同时等待的调用应共享这一次失败。随后两个不同租户各读一次，总调用数应到三。回调先检查任务身份，避免旧任务结束时删掉同键的新任务。shield 让一个用户取消等待时不连带取消其他人。

```python
import asyncio

class Flights:
    def __init__(self):
        self.active = {}

    async def read(self, tenant, scope, symbol, loader):
        key = (tenant, scope, symbol, "quote")
        task = self.active.get(key)
        if task is None or task.done():
            task = asyncio.create_task(loader(symbol))
            self.active[key] = task
            def cleanup(done):
                if self.active.get(key) is done:
                    self.active.pop(key)
                if not done.cancelled():
                    done.exception()
            task.add_done_callback(cleanup)
        return await asyncio.shield(task)

async def test():
    calls = []
    async def fake(name):
        calls.append(name)
        await asyncio.sleep(0.01)
        if len(calls) == 1:
            raise TimeoutError()
        return name
    f = Flights()
    results = await asyncio.gather(
        *(f.read("A", "read", "X", fake) for _ in range(20)),
        return_exceptions=True)
    print(len(calls), sum(isinstance(x, TimeoutError) for x in results))
    await asyncio.gather(*(f.read(t, "read", "X", fake) for t in ["A", "B"]))
    print(len(calls))

if __name__ == "__main__":
    asyncio.run(test())
```

## 3. 服务端取数与异常处理

实际后端可给同步 snapshot 包一层异步 loader，在其中 await asyncio.to_thread(snapshot, symbol)，并为上游本身设置可控的超时。例子传回一个字典，调用者若要修改字段应先复制。不同报价时点或访问范围的用户即便看同一代码也不应强行合并。

```python
from quantdash import QuantDash

def snapshot(symbol="600519.SH"):
    qd = QuantDash()
    df = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if df.empty:
        raise LookupError(symbol)
    part = df.loc[df["symbol"] == symbol, ["timestamp", "last_price", "prev_close"]]
    if len(part) != 1 or part.isna().any().any():
        raise ValueError("ambiguous or incomplete quote")
    return part.to_dict("records")[0]
```

## 4. 适用范围与排查顺序

该实现只支持单进程、单事件循环。字典查找与登记之间没有 await，跨线程使用时这个前提就变了。上游请求完成后新请求会再次取数，同一秒先后到达不一定只读一次。如果确需短期复用，另外规定授权范围、过期时长和旧值标识。

## 5. FAQ

**Q：1. 所有等待者都断开怎么办？**

**A：** 这里允许上游在自己的超时范围内结束并取走异常。若要主动取消，可维护等待者计数，并确认底层 I/O 确实支持取消。

**Q：2. 首个请求失败会不会引发集体重试？**

**A：** 可能。让同键的重试也通过同一个入口，并由统一预算控制退避，避免每个网页各发一轮。

## 6. 小结

先用失败和跨租户两个用例检查共享边界，再统计上游调用数。只降低请求量却把权限不同的结果混在一起，不能算合格。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
