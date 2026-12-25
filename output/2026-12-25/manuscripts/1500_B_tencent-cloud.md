# 行情同步多实例抢跑：用递增令牌拦截租约过期的迟到写入

**一句话回答：** 租约只决定当前谁可以工作，实际写入还应校验递增代次令牌；否则暂停后恢复的旧进程可能覆盖新结果。

## 1. 任务标识必须稳定

日线同步任务可能被两台机器同时调度。例如早上的worker A启动后卡住，租约超时，被worker B接管。A重新运行时若不检查它曾取得的锁是否仍有效，就可能把旧批覆盖新批。可以将 market、业务日期、周期、复权口径和标的批次指纹作为逻辑键；不同维度不得使用同一个锁。

| 保存数据 | 含义 |
| --- | --- |
| task_key | 固定研究任务口径 |
| owner/lease_until | 当前持有者及过期时间 |
| fence | 单调增加的租约代次 |
| state | 获取中、待验收、已完成 |
| rows/hash | 已核数据完整性证据 |

租约的正确性需要可信时间源与原子比较更新；不能只靠不同服务器的本地钟。

## 2. 以两个工作人员做纯离线模拟

以下代码将并发简化为顺序事件，用整型时间和内存记录验证状态机，不代表生产可以用普通字典实现分布式锁。

```python
task=dict(fence=0,expires=0,owner=None,complete=None)
def acquire(owner,now,ttl):
    if task["complete"] is not None: return None
    if task["owner"] is not None and now<task["expires"]: return None
    task.update(fence=task["fence"]+1,expires=now+ttl,owner=owner)
    return task["fence"]

def commit(owner,token,now,observed):
    if (task["owner"]!=owner or token!=task["fence"] or
        now>=task["expires"] or task["complete"] is not None):
        return False
    if set(observed)!={"A","B"} or any(len(v)!=30 for v in observed.values()):
        return False
    task["complete"]=(token,tuple(sorted(observed)))
    return True
a=acquire("worker-a",0,10)
assert acquire("worker-b",5,10) is None
b=acquire("worker-b",11,10)
good={"A":[1]*30,"B":[2]*30}
assert not commit("worker-a",a,12,good)
assert not commit("worker-b",b,12,{"A":[1]*30})
assert commit("worker-b",b,13,good)
assert not commit("worker-a",a,14,good)
print(task)
```

真实数据库中关键步骤是同一事务或原子条件写：检查任务键、当前fence与过期条件，写最终数据并记录已完成标记。接口读可以在事务外，但提交前验证真实数据。不让旧进程获取新token后继续提交旧批数据；发生租约失效就丢弃未登记产物或形成隔离审计。

## 3. 拉取真实日线之后才验批

```python
from quantdash import QuantDash
qd=QuantDash()
wanted=["600519.SH","000001.SZ"]
series=qd.klines.batch(wanted,period="1d",count=30,
                       adjust="none",to_dataframe=True)
for code in wanted:
    frame=series.get(code)
    if frame is None or len(frame)!=30 or not frame.timestamp.is_unique:
        print(code,"待补证")
    else:
        print(code,frame.trade_date.min(),frame.trade_date.max())
```

在安装SDK与配置个人授权后执行。实际写入前仍需核所有目标日期、交易所时区、已结束日线、复权与数值。count=30并不证明30个预期交易日连续；读取失败或分块部分返回不能标成完成。历史范围和接口权限以账户为准。本文不执行在线或数据库生产写入。

## 4. FAQ

**Q：1. 租约已设置10秒，能否不加token？**

**A：** 不能防旧进程迟到，租约过期后旧工作者必须失去写入资格。

**Q：2. 实际行情查询重复会写重复行吗？**

**A：** 需以稳定批次及数据键做幂等控制，行情读取重复不代表存储也应重复。

**Q：3. 合成例子能证明多服务器事务安全？**

**A：** 不代表；数据库条件写、隔离级别、时钟和崩溃恢复需要独立并发实测。

## 5. 小结

先验证旧token拒绝、缺数不提交、成功不可覆盖三个分支，再实现真实原子写约束。将取数、验收与提交分层，任务才容易可靠恢复。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
