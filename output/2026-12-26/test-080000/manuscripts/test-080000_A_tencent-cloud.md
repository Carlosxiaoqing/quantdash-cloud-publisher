# 行情服务断网演练：让最后一次成功报价有明确的退出时间

**一句话回答：** 把源时间、成功接收时间和失败状态分开存，按使用场景计算报价年龄，超过期限就撤下数值，预警在取数失败时直接暂停。

## 1. 为什么缓存命中率升高，用户却一直看到旧价格

设想网关在超时后返回缓存，每次命中都更新响应里的时间。浏览器的时钟在走，报价的时钟却停了。排查时保留原始快照，另建一条尝试记录。失败只能更新错误类别和尝试时间，不准碰成功记录。多租户缓存键还要带授权范围，不能因为上游离线就扩大可见范围。

| 字段|写入时机|用途 |
| --- | --- | --- |
| timestamp|读取源报价|计算年龄 |
| received_at|校验成功|区分传输延迟 |
| last_error|本轮失败|展示原因 |
| stale|生成视图|提醒读者已降级 |

## 2. 在隔离环境验证处理逻辑

用两个场景和一条模拟报价做演练。两秒时教学页应标旧值，提醒暂停。十九秒时提醒已超时；超过一百二十秒，两个场景都不再返回价格。把现在时间拨回到样本之前也应拒绝展示。阈值只为演示。

```python
def show(cache, now_ms, purpose, failed):
    ttl = {"lesson": 120_000, "alert": 5_000}[purpose]
    if cache is None:
        return {"state": "empty"}
    age = now_ms - cache["timestamp"]
    if not 0 <= age <= ttl:
        return {"state": "expired", "age": age}
    if failed and purpose == "alert":
        return {"state": "paused"}
    return dict(cache, age=age, stale=failed,
                label="上次成功" if failed else "本次读取")

point = dict(symbol="600519.SH", timestamp=1000,
             last_price="19.90", source="demo")
for t in (3000, 20000, 121001):
    for scene in ("lesson", "alert"):
        print(scene, show(point, t, scene, True))
```

## 3. 服务端取数与异常处理

后端使用环境变量提供授权，调用示例函数后把代码和来源名称随结果存下。对 last_price 做有限正值检查，同时检查 timestamp 是否比同代码的已有记录新。即使这次正常收包，旧时间戳也不能让年龄归零。客户端收到降级标识后应取消闪烁和方向箭头。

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

年龄以毫秒计算，依赖两端时钟的可比性。市场休市要显示最近收盘所属日期，不能照搬盘中阈值。示例不支持跨进程一致性，真实读写用带版本条件的更新防止慢请求覆盖。鉴权失败要先撤销不再允许的访问，不能执行普通网络故障回退。

## 5. FAQ

**Q：1. 首次启动就断网会怎样？**

**A：** 没有成功记录时返回 empty，保留错误时间和重试入口，页面不画价格为零的折线。

**Q：2. 服务恢复就解除暂停吗？**

**A：** 先等同一标的新鲜有效点。若提醒判断依赖前后两次采样，还要重建比较基线再开放触发。

## 6. 小结

演练时同时盯住接口返回值和页面最终状态。过期后响应里不再包含价格，前端也要清空旧组件，才能避免静默展示过时数据。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
