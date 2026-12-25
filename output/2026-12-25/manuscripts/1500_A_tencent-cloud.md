# 行情批量接口的请求预算：区分调用次数、网络重试和写入次数

**一句话回答：** 批量业务调用可能拆成多个网络请求并包含重试，数据库写入也有独立次数；估算成本应分层计量而不是只数 Python 函数执行次数。

## 1. 观察点应该放在哪里

一次批量拉取包含标的列表、周期、复权、时间窗以及SDK分块参数。QuantDash Python SDK 的0.1.0版本中，Klines.batch按 batch_size 切分，并以 max_workers 控制并发；输出可为代码到DataFrame的映射。真实运行还可能查询标的名称等辅助信息或在客户端重试。不能把批处理数直接等同于服务账单单位。

| 计量项 | 数据来源 |
| --- | --- |
| 运行任务数 | 调度日志 |
| SDK函数次数 | 应用包装层 |
| HTTP实际尝试 | 客户端脱敏计数 |
| 接收有效标的 / 行数 | 数据完整性门禁 |
| 数据存储写入 | 独立数据库事务 |
| 服务端计量与费用 | 当前账户账单及合同 |

不要保存鉴权请求头。只记录方法、分组规模、返回状态、是否重试和耗时。总数应包含明确失败、超时等实际请求尝试，但它们是否计费需询问服务端。

## 2. 模拟一次批次部分成功

合成传输层将五个代码按2个分组，第二组第一次超时，重试一次。请求计数应为4，不是1（业务调用）也不是5（标的数）。最后一组只返回空结果，独立记缺项。

```python
def simulate(symbols,max_batch):
    transport=[]
    valid={}
    for i in range(0,len(symbols),max_batch):
        chunk=symbols[i:i+max_batch]
        tries=2 if i==2 else 1
        for attempt in range(tries):
            status="timeout" if tries==2 and attempt==0 else "ok"
            transport.append((tuple(chunk),attempt+1,status))
        for s in chunk:
            if s!="E": valid[s]=30
    missing=set(symbols)-set(valid)
    return transport,valid,missing

trace, rows, missing=simulate(list("ABCDE"),2)
assert len(trace)==4 and missing=={"E"}
print(trace,rows,missing)
```

生产流程应设最大请求预算和持久化任务编号；如果上游已处理但本地确认丢失，读请求是否可再发由授权和成本约束决定，写数据库时仍要幂等。不能在请求超时后对整批无差别重复拉取。

## 3. 使用SDK并按标的核查结果

```python
from quantdash import QuantDash
wanted=["600519.SH","000001.SZ"]
qd=QuantDash(max_retries=0)
result=qd.klines.batch(wanted,period="1d",count=30,adjust="none",
                       to_dataframe=True)
for s in wanted:
    d=result.get(s)
    if d is None or d.empty:
        print(s,"missing"); continue
    print(s,len(d),d["timestamp"].is_unique)
```

环境需自行安装 quantdash、配置获权 API Key。本例显式限制SDK重试，但并不保证整个程序只有一次HTTP请求：分块、名称解析、内部实现均可能访问额外资源。实际测量应采用客户端可观察的传输层指标和服务端账单核对，不安装未经审计的代理。未执行上述真实网络示例，历史覆盖与批量权限仍须在账户核验。输出片段的长度不代表定价计费单位。

## 4. FAQ

**Q：1. 把5个代码合并成一批并发就能控制费用吗？**

**A：** 只能调整请求组织，不代表服务端按批次单价计量；需查实际计量合同。

**Q：2. 取消SDK自动重试后还可能重复请求吗？**

**A：** 业务调度重跑、人为补数、资源查名仍可能增加调用，应统一追踪。

**Q：3. 成功返回四只、缺一只，可以记成全部完成吗？**

**A：** 不可以，要保留缺失标的、已被确认的日期窗口和实际落库结果。

## 5. 小结

建立任务、逻辑调用、网络尝试、有效数据、落库、服务计量六层统计，先用可预测夹具校核，再按真实账户用量决定预算。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
