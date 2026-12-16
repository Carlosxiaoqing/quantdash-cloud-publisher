# 切换日线数据源时，SQLite怎样增量写入、对照和回滚

**一句话回答：** 先备份并在小样本库验证，将来源、标的、周期、时间和复权一起作为主键；新数据经过临时表与重叠区间检查后，在同一事务中写入和推进检查点，失败时两者一起回滚。

## 1. 迁移不是改一个连接地址

旧库已经保存了日期和价格，换数据源后继续往后追加，看似最省事。但新旧字段、复权锚点、时区和历史修订可能不同。如果没有来源与口径标记，写入以后很难判断哪一段来自哪里，也无法解释重新计算的均线为何变化。

本文只处理明确的不复权历史日线OHLC。固定版本QuantDash兼容适配器可以提供日期、六位代码与这些价格列，但它不支持写SQLite，没有自动增量、批量迁移、前复权重建或断点恢复功能；这些都属于下面的应用层示例。

先复制小型样本库，并记录迁移前表结构、行数、最早/最晚时间及校验摘要。不要直接对唯一生产库试改。全文代码使用内存数据库和合成价格，不是已经完成真实数据库迁移的证明。

## 2. 主键保留完整的数据身份

| 维度 | 为什么要保留 |
| --- | --- |
| 来源provider | 同日同标的可能有不同版本或口径 |
| 标的symbol | 使用完整证券身份，保留前导零与市场 |
| 周期period | 日线与分钟不能混在同一个时间键下 |
| 时间ts_ms | 明确毫秒与时区，不能混秒和毫秒 |
| 复权adjust | 不复权、前复权及锚点不能隐式混用 |

日线示例把交易日期转换为上海零点对应的UTC毫秒，作为应用自己的存储约定。这不声称每个上游日线时间戳都标在同一时刻；适配器先完成交易日解释，应用再将日期转为自己的键。

如果已有库使用其他时间约定，应先写显式映射并对照，不直接将旧整数乘1000后覆盖。前复权还可能随公司行动或锚点重算，不能永远只追加最后一天；本文的不复权示例也需要允许有证据的历史修订流程。

## 3. 初始化样本库与严格输入校验

```python
import math
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo


def open_sample_database():
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.execute("""CREATE TABLE bars (
        provider TEXT NOT NULL, symbol TEXT NOT NULL, period TEXT NOT NULL,
        ts_ms INTEGER NOT NULL, adjust TEXT NOT NULL,
        open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
        PRIMARY KEY (provider, symbol, period, ts_ms, adjust)
    )""")
    db.execute("""CREATE TABLE checkpoint (
        provider TEXT NOT NULL, symbol TEXT NOT NULL, period TEXT NOT NULL,
        adjust TEXT NOT NULL, last_ts_ms INTEGER NOT NULL,
        PRIMARY KEY (provider, symbol, period, adjust)
    )""")
    db.execute("""CREATE TEMP TABLE stage (
        ts_ms INTEGER PRIMARY KEY, open REAL, high REAL, low REAL, close REAL
    )""")
    return db


def validated_rows(records):
    result, dates = [], set()
    for item in records:
        day = datetime.strptime(item["date"], "%Y-%m-%d").replace(tzinfo=ZoneInfo("Asia/Shanghai"))
        if day.date() >= datetime.now(ZoneInfo("Asia/Shanghai")).date():
            raise ValueError("本例仅写已结束日期")
        stamp = int(day.timestamp() * 1000)
        if stamp in dates:
            raise ValueError("输入交易日重复")
        dates.add(stamp)
        o, h, l, c = [float(item[k]) for k in ("open", "high", "low", "close")]
        if not all(math.isfinite(x) and x > 0 for x in (o, h, l, c)):
            raise ValueError("OHLC必须为有限正数")
        if not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError("OHLC价格关系错误")
        result.append((stamp, o, h, l, c))
    if not result:
        raise ValueError("没有待写记录，不推进检查点")
    return sorted(result)
```

这些检查不能代替交易所日历与证券停牌判断，但可以阻止重复日、无穷数和明显错误价格直接入库。缺量额不会被添加为零列，因为当前合同根本不提供这些字段。

## 4. 临时表比较与事务写入

下面的函数先将这一批写入临时表，再与同口径参考来源的重叠日期比较。显式提供`reference_provider`时，必须至少有一个重叠点；如果没有，不能声称做过对照。容差是示例参数，实际应按价格精度与研究用途设定。

```python

def write_daily(db, provider, symbol, records, *, reference_provider=None, tolerance=1e-8):
    if not provider or not symbol or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("身份或容差不合法")
    rows = validated_rows(records)
    period, adjust = "1d", "none"
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("DELETE FROM stage")
        db.executemany("INSERT INTO stage VALUES (?, ?, ?, ?, ?)", rows)
        # 初始装载可无外部参考；目标自身和外部基线分别检查
        references = list(dict.fromkeys([provider] + ([reference_provider] if reference_provider else [])))
        checked_overlap = {}
        for reference in references:
            overlap = db.execute("""SELECT COUNT(*) FROM bars b JOIN stage s ON b.ts_ms=s.ts_ms
                WHERE b.provider=? AND b.symbol=? AND b.period=? AND b.adjust=?""",
                (reference, symbol, period, adjust)).fetchone()[0]
            checked_overlap[reference] = overlap
            if reference_provider == reference and overlap == 0:
                raise ValueError("缺少重叠区间，不能验证切换")
            differences = db.execute("""SELECT COUNT(*) FROM bars b JOIN stage s ON b.ts_ms=s.ts_ms
                WHERE b.provider=? AND b.symbol=? AND b.period=? AND b.adjust=?
                  AND (abs(b.open-s.open)>? OR abs(b.high-s.high)>?
                    OR abs(b.low-s.low)>? OR abs(b.close-s.close)>?)""",
                (reference, symbol, period, adjust, tolerance, tolerance, tolerance, tolerance)
            ).fetchone()[0]
            if differences:
                raise ValueError("重叠价格有差异，保留原库并人工复核")
        db.executemany("""INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(provider, symbol, period, ts_ms, adjust) DO UPDATE SET
              open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close""",
            [(provider, symbol, period, stamp, adjust, o, h, l, c) for stamp,o,h,l,c in rows])
        last = rows[-1][0]
        db.execute("""INSERT INTO checkpoint VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(provider, symbol, period, adjust) DO UPDATE SET
              last_ts_ms=max(checkpoint.last_ts_ms, excluded.last_ts_ms)""",
            (provider, symbol, period, adjust, last))
        db.execute("COMMIT")
        return {"written_input_rows": len(rows), "checked_overlap": checked_overlap,
                "checkpoint_ms": last}
    except Exception:
        db.execute("ROLLBACK")
        raise
```

这个示例把不一致作为停止条件，没有实现自动接受历史修订。如果服务有合理修订，应另存差异、版本和审批依据，再走明确的修订流程；不能在一次增量任务中悄悄覆盖后继续称“新旧完全相同”。

上例分别检查目标来源已有数据与外部参考：前者防止同来源历史被静默改写，后者核对迁移基线。两者都通过才进入写入。若确实需要接受修订，应走独立、留痕的修订流程，不通过关闭其中一层校验让批次继续。

## 5. 重复执行、备份和回滚的合成演示

```python
import sqlite3

db = open_sample_database()
old = [
    {"date":"2026-07-01", "open":10.0, "high":10.5, "low":9.8, "close":10.2},
    {"date":"2026-07-02", "open":10.2, "high":10.8, "low":10.0, "close":10.5},
]
new = old[1:] + [
    {"date":"2026-07-03", "open":10.5, "high":11.0, "low":10.3, "close":10.7}]
write_daily(db, "synthetic-old", "000001.SZ", old)
backup = sqlite3.connect(":memory:")
db.backup(backup)  # 内存备份；真实库先按自己的备份/恢复流程验证

write_daily(db, "synthetic-new", "000001.SZ", new, reference_provider="synthetic-old")
count_once = db.execute("SELECT COUNT(*) FROM bars").fetchone()[0]
write_daily(db, "synthetic-new", "000001.SZ", new, reference_provider="synthetic-old")
assert db.execute("SELECT COUNT(*) FROM bars").fetchone()[0] == count_once

before = db.execute("SELECT * FROM checkpoint ORDER BY provider").fetchall()
bad = [dict(old[1], close=10.6)]  # 仍在高低价内，但与参考价格不同
try:
    write_daily(db, "synthetic-new", "000001.SZ", bad, reference_provider="synthetic-old")
except ValueError:
    pass
else:
    raise AssertionError("差异应该阻断写入")
assert db.execute("SELECT * FROM checkpoint ORDER BY provider").fetchall() == before
assert db.execute("SELECT COUNT(*) FROM bars").fetchone()[0] == count_once
print("合成库重复写未增加主键记录，差异批次未推进检查点")
backup.close()
db.close()
```

主键避免了同一来源、标的、周期、时间与复权的重复记录。检查点与数据处于同一个事务，差异抛错时都会回滚。这个本地构造展示控制流，不说明任何真实供应商价格一致，也不代表现有生产库已经备份或迁移。

## 6. 增量不能永远从最后一天之后开始

每次只请求最后时间之后的数据，会失去检查重叠和发现历史修订的机会。可以明确设置回看窗口，读取末尾若干已结束交易日，对照已有数据再写入。窗口应依据修订规则、任务频率和历史范围，而不是随意固定为某个保证安全的天数。

若旧库前复权历史使用可变锚点，新增公司行动可能使更早价格变化；只比较最近几天无法证明全库仍在同一口径。更稳妥的设计是保存原始价、因子或不可变快照，并按清楚的重算规则管理版本。本例固定`adjust="none"`，没有提供前复权重建能力。

断点续传以最后一次**已提交**检查点为准。读取到文件、取到响应或写完临时表都不是进度完成；如果数据与检查点分开提交，崩溃可能留下“进度已前移但价格未写完”的缺口。

## 7. FAQ

**Q：1. SQLite有主键，就能保证迁移无误吗？**

**A：** 主键只能约束身份重复，不能核实价格口径、日期语义与覆盖。来源或复权没有入键时，甚至可能把本来不同的数据互相覆盖。

**Q：2. 重叠价格不同，是否说明某个来源错误？**

**A：** 需要检查复权、时间、修订、精度和合同，再判断原因。示例选择停止并保留原库，不自动决定哪边正确，也不为让写入通过而放宽容差。

**Q：3. 日线适配器会替我维护SQLite检查点吗？**

**A：** 不会。固定版本仅负责有限范围日线合同，写库、增量窗口、事务、备份和恢复均属于应用层工作，需要单独实现和验收。

## 8. 小结

可靠的增量迁移需要清楚主键、真实备份、临时表核查、重叠对照和原子检查点。把来源与口径保留下来，差异时停住，比无条件继续追加更容易恢复。合成库可以验证控制逻辑，真实历史完整性与复权修订仍须按自己的库和获权数据另行核查。

## 9. 参考

- [固定日线适配器的数据边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
