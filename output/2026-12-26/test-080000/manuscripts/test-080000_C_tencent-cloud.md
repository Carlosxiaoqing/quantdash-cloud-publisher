# 股票快照轮询要不要复用连接？用 Python 拆开建连、读取与关闭

**一句话回答：** 在相同标的、频率和请求预算下比较连接建立次数及端到端耗时，同时记录连接被回收的情况，才能判断客户端复用带来了多少节省。

## 1. 先约定一次请求从哪里开始计时

服务每隔十秒查一次行情，容器里却常出现短连接。只看客户端对象的数量容易误判：同一个对象也可能在代理超时后重新握手。把计时点放在建立连接前、完成 TLS 后和读完整个响应体后。关闭时间单独记录，避免把公共清理成本算进读取阶段。

| 观测值|包含内容|需要留意 |
| --- | --- | --- |
| setup|解析与 TCP 及 TLS|不能拆成纯握手时间 |
| read|发送起到完整读回|包含服务端排队 |
| new|连接建立事实|对象复用不等于连接复用 |
| close|主动释放耗时|远端关闭另记 |

## 2. 在隔离环境验证处理逻辑

先用模拟数据检查汇总。第二组第一次同样支付建连成本，后两次为零，读取本身并没有明显缩短。把最后一行改成重新连接，可以观察短样本对单次故障有多敏感。下面所有数字均为构造，不能用来评价供应商。

```python
from statistics import median
# 模拟采样，单位为毫秒。第三列为是否真正发生新连接
records = {"fresh": [(75, 28, True), (81, 29, True), (74, 31, True)],
           "reuse": [(73, 30, True), (0, 33, False), (0, 29, False)]}
for name, values in records.items():
    total = [setup + read for setup, read, new in values]
    print(name, sum(new for _, _, new in values),
          median(total), median(t[1] for t in values))
```

## 3. 服务端取数与异常处理

这个获权后端实验直接请求 GET /v1/quotes，symbols 只给一个完整代码。用同一密钥、同一台机器、相同次数分别调用 trial(False) 和 trial(True)，耗尽预算前停止。标准库客户端便于看到连接生命周期，未套用 SDK 的分批和重试。先确认账户允许测试频率，勿打印请求头。

```python
import http.client as http
import os
import time

def trial(reuse, interval=10):
    client = http.HTTPSConnection("api.quantdash.net", timeout=5)
    key = os.environ["QUANTDASH_API_KEY"]
    clock = time.perf_counter
    try:
        for n in range(3):
            if n:
                time.sleep(interval)
            if not reuse:
                client.close()
                client = http.HTTPSConnection("api.quantdash.net", timeout=5)
            start = clock()
            new = client.sock is None
            if new:
                client.connect()
            ready = clock()
            client.request("GET", "/v1/quotes?symbols=600519.SH",
                           headers={"X-API-Key": key})
            response = client.getresponse()
            response.read()
            done = clock()
            if not reuse:
                client.close()
            print(new, response.status, response.will_close,
                  ready-start, done-ready, clock()-done)  # 秒
            if response.status != 200:
                break
    finally:
        client.close()
```

## 4. 适用范围与排查顺序

这个对照仅适用于直连或路径一致的环境。两组交替安排并留足冷却间隔，不并发压测。响应指示关闭时下一轮需重新建连，读超时或状态异常直接结束并另记失败，不能悄悄重试凑满成功样本。状态码通过后仍应在业务层验证返回代码与时间戳。

## 5. FAQ

**Q：1. 零建连时间说明完全没有网络成本吗？**

**A：** 只是沿用已有连接。发送、排队和传输仍然存在，连接空闲过久也可能在下一次读写时报错。

**Q：2. 怎样避免看起来更快却拿到旧数据？**

**A：** 另存源时间与本地收包时间，比较新鲜度分布。读取少量过时缓存不能作为同等结果的性能优势。

## 6. 小结

先看实际新建连接的次数，再看同等有效响应的延迟分布。若两组都频繁重新握手，排查空闲回收设置通常比增加连接池容量更有价值。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
