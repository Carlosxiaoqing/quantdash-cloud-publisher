# 日线同步丢失确认后怎样恢复：固定任务口径与原子完成标记

**一句话回答：** 把批次参数固定，并将数据写入与完成标记放进同一数据库事务；重启先查持久状态，不能只靠进程收到的成功消息决定是否重跑。

## 1. 请求成功和任务成功不是同一个时刻

一个同步批次至少经过取数、校验、落库、提交和向调度方返回确认。中途崩溃可能发生在任何两步之间；如果数据库已提交，但确认丢了，调度方再次触发并不说明应该重新向行情服务请求。

本文用SQLite内存数据库模拟逻辑，不声称进行了真实云端崩溃恢复实验。实际系统需要持久磁盘、事务持久性配置和明确的并发控制。这里关注批次确认与数据一致性，不把进程内存当作真正可重启的状态库。

## 2. 先固定任务范围和唯一键

| 项目 | 应保存内容 | 作用 |
| --- | --- | --- |
| 任务标识 | 不复用的宿主ID | 对应一次固定同步需求 |
| 查询合同 | 标的、周期、复权、固定截止/区间 | 防止重跑条件漂移 |
| 数据键 | 任务、代码、市场日期 | 同批幂等写入 |
| 完成状态 | 与数据同事务提交 | 识别确认丢失 |
| 计量 | 取数、重试、写入分别记录 | 不混报成功量 |

不要把未固定截止的“最近30根”当作永远同一任务。重跑时间变化可能换掉数据窗口；若需修订历史数据，应另设版本策略，不能沿用旧完成标记掩盖新需求。

## 3. 第二批提交后丢失确认的完整例子

代码先核批次成员不缺、不空，再把数据与done一起提交。之后故意抛出确认丢失异常，恢复入口会读取已提交状态而跳过fetch。

```python
from decimal import Decimal
from datetime import date
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, spec TEXT NOT NULL, done INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS bars(job TEXT, symbol TEXT, day TEXT, payload TEXT,
 PRIMARY KEY(job,symbol,day));
"""

def run_batch(conn, job, fetch, lose_ack=False):
    spec = json.dumps(job, sort_keys=True, separators=(",", ":"))
    existing = conn.execute("SELECT spec,done FROM jobs WHERE id=?", (job["id"],)).fetchone()
    if existing:
        if existing[0] != spec:
            raise ValueError("job parameters changed")
        if existing[1]:
            return "already_committed"
    result = fetch(job["symbols"], job["query"])
    if set(result) != set(job["symbols"]) or any(not rows for rows in result.values()):
        raise ValueError("missing batch members or empty result")
    prepared, seen = [], set()
    for symbol, rows in result.items():
        for row in rows:
            date.fromisoformat(row["trade_date"])
            if isinstance(row.get("close"),bool):
                raise ValueError("boolean close")
            price = Decimal(str(row["close"]))
            if not price.is_finite() or price <= 0:
                raise ValueError("invalid close")
            key = (symbol, row["trade_date"])
            if key in seen:
                raise ValueError("duplicate date needs reconciliation")
            seen.add(key)
            prepared.append((job["id"], symbol, row["trade_date"], json.dumps(row,sort_keys=True)))
    with conn:
        conn.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,0)", (job["id"],spec))
        for row in prepared:
            conn.execute("INSERT INTO bars VALUES(?,?,?,?) ON CONFLICT(job,symbol,day) "
                         "DO UPDATE SET payload=excluded.payload", row)
        conn.execute("UPDATE jobs SET done=1 WHERE id=?", (job["id"],))
    if lose_ack:
        raise RuntimeError("synthetic lost acknowledgement after commit")
    return "committed"

conn = sqlite3.connect(":memory:")
conn.executescript(SCHEMA)
calls = []
def fixture_fetch(symbols, query):
    calls.append(list(symbols))
    return {s:[{"trade_date":"2026-01-01","close":"100","synthetic":True}] for s in symbols}
jobs = [{"id":"b1","symbols":["S1.SH"],"query":{"period":"1d","count":30,"adjust":"none","end_time":1767225600000}},
        {"id":"b2","symbols":["S2.SZ"],"query":{"period":"1d","count":30,"adjust":"none","end_time":1767225600000}}]
assert run_batch(conn,jobs[0],fixture_fetch) == "committed"
try:
    run_batch(conn,jobs[1],fixture_fetch,lose_ack=True)
except RuntimeError:
    pass
for job in jobs:
    assert run_batch(conn,job,fixture_fetch) == "already_committed"
assert len(calls) == 2 and conn.execute("SELECT count(*) FROM bars").fetchone()[0] == 2
conn.close()
```

这里calls统计的是本地fetch调用，不是实际HTTP请求数量。示例检查正有限收盘与ISO日期，仍未核时区、会话完整性和并发写入；正式系统应先补数据模式校验，并用持久文件数据库测试进程退出与重启。断言未执行，不把内存演示说成生产恢复实测。

## 4. 批量SDK返回要按代码核对

合法环境中的连接方式如下，query应来自已冻结任务。

```python
from quantdash import QuantDash
qd = QuantDash(max_retries=0)

def sdk_fetch(symbols, query):
    frames = qd.klines.batch(symbols, **query, to_dataframe=True,
                             max_workers=1, batch_size=2)
    return {symbol:frame.to_dict("records") for symbol,frame in frames.items()}
```

batch在to_dataframe=True时实际返回代码到DataFrame的映射，不是一个统一DataFrame。部分分块失败可能只留下部分结果，因此必须对照请求名单核缺项，不能只看调用没有抛错。序列化DataFrame记录时还需处理NaN及非JSON类型，示例的合成数据不代表所有实网字段都可直接写入。

## 5. 恢复之前先确认旧写入结果

如果任务状态未知但数据库已有部分行，要按事务边界和版本核对，而不是先删表重跑。单个批次应明确采取全有或全无，或另设计可审计的分片完成合同。并发任务还需领取/租约或数据库锁，避免两个worker同时越过检查。

当前账户可用历史和回溯范围须按现行授权核实，本文不把思路中的一年范围当作已证实产品上限或保证。最近30根只是示例需求。恢复成功也不代表行情一定覆盖全部目标日期，应保存校验结论和未完成项。

## 6. FAQ

**Q：1. 收到成功消息前崩溃，能直接重发请求吗？**

**A：** 先查持久事务状态。若数据与完成标记已提交，应复用结果或补确认，避免重新取数造成条件漂移。

**Q：2. SDK batch没报错就能标完成吗？**

**A：** 不能。需要核返回代码集合、空表和数据质量，部分成功不能冒充整个批次完成。

**Q：3. 为什么不只保存最后一个批次编号？**

**A：** 还必须绑定标的和查询口径，否则任务清单变更后同一编号可能对应不同需求。

## 7. 小结

恢复能力来自明确的事务和任务合同，不来自盲目重试。固定范围、校验成员、原子标记完成，再将确认丢失当作可识别状态处理，才能避免同步结果被重复或漂移。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
