# 行情提醒重启后怎样继续冷却？用 SQLite 保存规则版本与到期时刻

**一句话回答：** 把最后一次触发和到期时刻持久化，用标的、方向、订阅者与规则版本组成键，进程恢复后先查状态再决定是否生成提醒。

## 1. 先检查现有工具把状态存在哪里

进程启动时创建一个字典，触发后写入当前时间，关停时没有落盘，下一次启动就会忘掉刚发过的提醒。先在测试配置中检查状态目录、启动读回逻辑和重启前后的记录。若所用版本已经有持久化，先核实它的过期语义，避免同时维护两个互相冲突的计时器。

| 字段|存储形式|设计理由 |
| --- | --- | --- |
| k|带命名空间的规则键|隔离不同订阅 |
| at|UTC 秒|检查时钟回退 |
| until_s|绝对到期秒|跨重启比较 |
| version|键中的规则版本|参数变化可显式切换 |

## 2. 在隔离环境验证处理逻辑

模拟时钟从一天末尾开始，每次调用重新打开数据库。第二次已经跨日但只过三十秒，仍应拒绝。切换到 v2 可独立触发，最后一次旧版本也已过期。例子用临时目录便于隔离，实际重启要把数据库放在持久卷；每次判断都在同一写事务内完成。

```python
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

def claim(path, key, now, seconds):
    if seconds <= 0:
        raise ValueError("invalid cooldown")
    db = sqlite3.connect(path, timeout=3)
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS state (k TEXT PRIMARY KEY, at INTEGER, until_s INTEGER)")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT at, until_s FROM state WHERE k=?", (key,)).fetchone()
            if row and (now < row[0] or now < row[1]):
                return False
            db.execute("INSERT OR REPLACE INTO state VALUES (?,?,?)",
                       (key, now, now + seconds))
            return True
    finally:
        db.close()

with TemporaryDirectory() as folder:
    file = Path(folder) / "cooldown.db"
    for key, now in [("A:v1", 86380), ("A:v1", 86410),
                     ("A:v2", 86410), ("A:v1", 86445)]:
        print(key, claim(file, key, now, 60))
```

## 3. 服务端取数与异常处理

获权后端拿到最新报价，先根据毫秒时间戳和价格判断是否形成有效信号。再用服务端统一的 UTC 秒执行 claim，避免把行情毫秒与冷却秒混用。示例中的 A 是简化键，生产中加入订阅、规则与市场信息，保留可追溯的版本变更。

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

此处实现的是本地扩展，未验证某个开源版本是否默认支持它。占用冷却窗口后通知仍可能发送失败，必须另记投递状态。若要可靠送达，可同事务写待发事件并用事件编号去重。多节点不能各自使用独立数据库来保证同一份冷却状态。

## 5. FAQ

**Q：1. 过了午夜要不要清空？**

**A：** 按规则决定。持续六十秒与每个交易日一次有不同的过期语义，后者需要交易日历和市场时区。

**Q：2. 系统时间突然向后跳怎么办？**

**A：** 保留原记录并告警，不要把负时间差当成已过期。时间恢复后再按绝对到期时刻重新核对。

## 6. 小结

把信号出现、允许投递和已经送达分别记录。重启测试也要覆盖跨日和规则升级，否则只测正常触发很难看出状态丢失。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
