# 行情页面每秒轮询一次，如何测出慢请求造成的并发堆积

**一句话回答：** 同时记录每次开始、结束和仍在途的请求数，用固定间隔和完成后调度做对照，并以选择代次阻止过期结果回写。

## 1. 一秒刷新到底约束了哪个时刻

如果一个请求需要 2.4 秒，下一次定时器仍在第一秒触发，第三次就会与前两次重叠。请求耗时固定时数量会稳定在一个峰值；若挂起永不结束，情况才会随时间恶化。区分“有并发”和“积压持续增长”可以避免误诊。

| 指标|怎么记录|异常信号 |
| --- | --- | --- |
| 在途数|开始加一结束减一|长期只增不减 |
| 最大年龄|当前时间减最早开始|超过超时约定 |
| 弃用结果|代次不匹配|切换频繁或请求慢 |

## 2. 在隔离环境验证处理逻辑

用最小堆保存模拟结束时间，八秒窗口内固定调度峰值为三，串行调度为一。最后一行模拟从 A 切到 B 又切回 A，仅比代码会误收旧值。浏览器中把下一次计时放在请求完成的清理分支，切换时取消旧计时器并请求中止旧读取。

```python
from heapq import heappush, heappop

def simulate(fixed, duration=2.4):
    queue, start, peak = [], 0.0, 0
    while start < 8:
        while queue and queue[0] <= start:
            heappop(queue)
        heappush(queue, start + duration)
        peak = max(peak, len(queue))
        start += 1 if fixed else duration + 1
    return peak

def accept(reply, selected):
    return (reply["symbol"], reply["generation"]) == selected

print(simulate(True), simulate(False))
print(accept(dict(symbol="A", generation=1), ("A", 3)))
```

## 3. 服务端取数与异常处理

受控后端读取含毫秒时间戳的最新价与昨收，前端只访问自己的授权接口。为每次请求同时传回请求号和选择代次，渲染前核对 symbol 与时间顺序。服务端日志也要独立统计在途数，因为取消浏览器等待不一定取消上游工作。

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

这里的固定耗时不代表线上延迟。把测试替身改为慢速、超时、失败交替，检查异常路径是否也会释放计数。设置并发上限与超时预算，限流时延长间隔。页面隐藏后暂停轮询，恢复可见时只安排一轮，不回放错过的全部节拍。

## 5. FAQ

**Q：1. 完成后再等一秒还能每秒得到一次结果吗？**

**A：** 不能，间隔还包含取数耗时。若要求保持节拍，可在忙时跳过新一轮并单独统计跳过次数。

**Q：2. 在途数回到零就安全了吗？**

**A：** 还要看最后显示的源时间和标的。慢响应可能在结束之前把更早的数值写到了最新页面。

## 6. 小结

用峰值、最老请求年龄和过期回写次数一起验收。这样既能查出占用资源的请求，也能发现资源已经释放但页面显示错误的情形。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
