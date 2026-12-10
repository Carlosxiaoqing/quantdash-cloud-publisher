# 每天收盘后更新行情，为什么去重和定时还不够？Python幂等入库示例

**一句话回答：**先把更新写成“同一交易日用新响应覆盖、日期唯一、原子落盘”的函数，再选APScheduler或cron触发。定时到了、最后日期等于今天、文件没有重复行，都不能单独证明数据已经完整；并发覆盖、漏接窗口与数据就绪还要分别处理。

## 1. 四种看似成功却可能出错的情况

脚本重复跑后没有重复行，只能说明唯一键处理起作用。如果两个进程同时读取旧文件，后写的仍可能丢掉另一个进程刚追加的记录；如果直接写目标文件时中断，还可能破坏整个Parquet。

另两类问题是数据本身：停机很久但只取最近20条，早期缺失可能永远没补上；盘中或延迟数据虽然已经带今天日期，却未必是最终收盘记录。因此，自动化的可靠性不能浓缩成“去重后每天15:30跑一次”。

## 2. 存原始价，明确代码运行条件

```bash
python -m pip install quantdash pandas numpy pyarrow 'APScheduler>=3,<4'
# 使用安全配置的 QUANTDASH_API_KEY；APScheduler代码对应3.x API。
```

这里以Linux、Parquet和POSIX文件锁演示。前复权序列可能随公司行动改变，用`adjust="none"`存原始日线，再在有来源的调整数据基础上另行研究复权，更容易保留取数快照；并不意味着可以忽略提供者对原始价格的后续修订。

```python
from quantdash import QuantDash
from pathlib import Path
import pandas as pd
import numpy as np
import os
import re
import uuid
import fcntl

qd = QuantDash()
STORE = Path("./daily_store")


def validated_bars(raw):
    fields = ["trade_date", "open", "high", "low", "close"]
    if raw is None or raw.empty or not set(fields).issubset(raw.columns):
        raise ValueError("无可用日线或字段不足")
    data = raw.copy()
    data["trade_date"] = pd.to_datetime(data["trade_date"], errors="raise").dt.normalize()
    if data["trade_date"].isna().any() or data["trade_date"].duplicated().any():
        raise ValueError("同一批里日期为空或重复，需先排查")
    prices = ["open", "high", "low", "close"]
    for col in prices:
        data[col] = pd.to_numeric(data[col], errors="coerce")
        if not np.isfinite(data[col]).all() or data[col].le(0).any():
            raise ValueError("价格不合法")
    if ((data["high"] < data["low"]).any()
            or (data[prices[:1] + ["close"]].min(axis=1) < data["low"]).any()
            or (data[prices[:1] + ["close"]].max(axis=1) > data["high"]).any()):
        raise ValueError("开收盘不在高低范围")
    return data.sort_values("trade_date").reset_index(drop=True)
```

## 3. 一次更新要在锁内完成读、合并和替换

```python
def update_symbol(symbol, closed_date, lookback=20):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", symbol) or lookback < 1:
        raise ValueError("请求参数不合格")
    target = pd.Timestamp(closed_date).normalize()
    STORE.mkdir(parents=True, exist_ok=True)
    destination = STORE / (symbol.replace(".", "_") + ".parquet")
    with destination.with_suffix(".lock").open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            recent = qd.klines.get(symbol, period="1d", count=lookback,
                                   adjust="none", to_dataframe=True)
            fresh = validated_bars(recent)
            fresh = fresh.loc[fresh["trade_date"] <= target].reset_index(drop=True)
            if fresh.empty or fresh["trade_date"].iloc[-1] != target:
                raise ValueError("目标日记录尚未取得：检查延迟、停牌与历史范围")
            existing = validated_bars(pd.read_parquet(destination)) if destination.exists() else None
            revised = 0
            if existing is None:
                merged = fresh
                added = len(fresh)
            else:
                if set(existing.columns) != set(fresh.columns):
                    raise ValueError("新旧字段不同，停止自动覆盖")
                if fresh["trade_date"].iloc[0] > existing["trade_date"].iloc[-1]:
                    raise ValueError("近期窗口无法接上本地尾部，先扩大取数回补")
                fresh = fresh[existing.columns]
                a, b = existing.set_index("trade_date"), fresh.set_index("trade_date")
                for day in a.index.intersection(b.index):
                    same = a.loc[day].eq(b.loc[day]) | (a.loc[day].isna() & b.loc[day].isna())
                    revised += int(not same.all())
                merged = pd.concat([existing, fresh], ignore_index=True)
                merged = merged.drop_duplicates("trade_date", keep="last")
                added = len(merged) - len(existing)
            merged = merged.sort_values("trade_date").reset_index(drop=True)
            temporary = destination.with_name(destination.name + "." + uuid.uuid4().hex + ".tmp")
            try:
                merged.to_parquet(temporary, engine="pyarrow", index=False)
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
            return {"symbol": symbol, "added": int(added), "revised": revised,
                    "rows": len(merged), "last_date": str(target.date()),
                    "coverage": "recent_snapshot_only" if existing is None else "incremental_with_overlap_check"}
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
```

同一天旧值被新响应替换，可以处理修订；新增0行不等于什么都没变，所以分开报告added和revised。初次取20条只建立近期快照，不能据此宣布全历史库已经初始化完毕。

原子替换使读取者更不容易读到半文件，锁则让并发进程不会在同一个旧版本上各自追加后互相覆盖。这个锁只适用于配合相同锁规则的进程，fcntl也不是Windows通用方案；原子文件替换还不能代替完整的断电耐久、备份与事务日志设计。

接缝有重叠只是一条保守检查。即使有重叠，也可能有中间缺行情；没有重叠则不能擅自认定两段之间没有交易。应按真实交易日历和停牌情况复核，并用更大窗口或日期区间回补，而不是仅追加最近数据后把历史缺口忘掉。

## 4. 谁来判断今天可以更新

单只活跃股票最新日期等于今天，是一个近似数据探针。它可能停牌或延迟，也可能在盘中已经带今天日期，因此不能兼任权威交易日历和收盘完成标记。

```python
def probe_latest_day(symbol, day):
    bars = qd.klines.get(symbol, period="1d", count=1,
                         adjust="none", to_dataframe=True)
    if bars is None or bars.empty or "trade_date" not in bars:
        return False
    last = pd.to_datetime(bars["trade_date"], errors="raise").max().normalize()
    return last == pd.Timestamp(day).normalize()


def calendar_open(day, file="verified_calendar.csv"):
    # 文件由使用者从可信日历准备，列为date和0/1的is_open。
    calendar = pd.read_csv(file)
    if not {"date", "is_open"}.issubset(calendar.columns):
        raise ValueError("日历缺少必要字段")
    dates = pd.to_datetime(calendar["date"], errors="raise").dt.normalize()
    if dates.isna().any() or dates.duplicated().any():
        raise ValueError("日历日期无效或重复")
    row = calendar.loc[dates.eq(pd.Timestamp(day).normalize()), "is_open"]
    if len(row) != 1 or str(row.iloc[0]) not in ["0", "1"]:
        raise ValueError("该日期没有可靠开市标记")
    return str(row.iloc[0]) == "1"
```

| 条件 | 它能提供的证据 | 常见误读 |
| --- | --- | --- |
| 本地可信日历记录 | 计划开市或休市 | 开市就代表所有个股有成交 |
| 最新日线日期 | 已看到该日期数据 | 日期相同就代表已经最终收盘 |
| 北京时间15:30 | 一个收盘后缓冲时点 | 数据提供者此时必定完全就绪 |
| 唯一日期键 | 没有重复行 | 数据没有漏日或修订 |

日历CSV缺失时应停止，不能临时用周一到周五代替所有交易日。源数据的最终就绪条件需要按提供者实际能力接入，这里没有虚构日历或completed字段API。停牌股票合法地没有当天记录时，示例保留未完成错误，生产规则应另行核验停牌，而不是生成一条假当天日线。

## 5. 批量结果要能追踪每只失败

```python
import json

CODES = ["600519.SH", "000001.SZ", "601318.SH"]


def update_many(symbols, closed_date, lookback=20):
    outcomes = []
    for symbol in symbols:
        try:
            outcomes.append({"status": "updated", **update_symbol(symbol, closed_date, lookback)})
        except Exception as error:
            outcomes.append({"symbol": symbol, "status": "failed",
                             "error_type": type(error).__name__, "error": str(error)})
    folder = STORE / "update_logs"
    folder.mkdir(parents=True, exist_ok=True)
    name = pd.Timestamp.now(tz="Asia/Shanghai").strftime("%Y%m%dT%H%M%S") + ".json"
    (folder / name).write_text(json.dumps(outcomes, ensure_ascii=False, indent=2))
    return outcomes
```

捕获单只失败是为了继续其余标的，不是为了把整批写成全部成功。还要避免在日志里输出密钥或完整认证响应。SDK是否自动重试、如何处理429与超时，需要核对实际版本；不能把所有失败都假设为会自动修复。

## 6. APScheduler与cron各自只是触发器

假设上述代码保存在update_daily.py中。入口使用北京时间和可信日历做最低检查；是否已获得最终版本仍需接入真实数据就绪依据，15:30并不替代这一条件。

```python
def job():
    now = pd.Timestamp.now(tz="Asia/Shanghai")
    if (now.hour, now.minute) < (15, 30):
        return
    day = now.date().isoformat()
    if calendar_open(day):
        print(update_many(CODES, day, lookback=20))
```

如果有常驻Python服务，可用APScheduler 3.x：

```python
from apscheduler.schedulers.blocking import BlockingScheduler

scheduler = BlockingScheduler(timezone="Asia/Shanghai")
scheduler.add_job(job, "cron", day_of_week="mon-fri", hour=15, minute=30,
                  max_instances=1, coalesce=True, misfire_grace_time=3600)
# 选择常驻进程方案后，入口调用scheduler.start()以持续运行。
```

如果用独立脚本配系统cron，则在脚本末尾使用直接入口，再设置一条系统配置。以下cron行作为配置文本展示：

```python
if __name__ == "__main__":
    job()
```

```text
30 15 * * 1-5 cd /path/to/proj && /usr/bin/python update_daily.py >> update.log 2>&1
```

要确认cron实现支持的时区配置，或将主机调度时区设为并验证Asia/Shanghai；脚本内部用中国时间不会让外部cron自动改时区。星期表达式不认识所有节假日，内部仍需要日历检查。两种入口不要同时启用，APScheduler方案用scheduler.start作为常驻入口，cron方案直接执行job。

## 7. 常见问题（FAQ）

**Q：1. 常驻调度和系统cron选哪个？**

**A：** 看现有运行方式：常驻服务可在进程内管理，独立脚本可交给系统触发。两者都必须处理时区、重复触发、数据状态和失败恢复，换工具不会自动解决入库问题。

**Q：2. 怎样才算幂等而且没有丢数据？**

**A：** 日期键唯一只是幂等的一部分；还要让新响应覆盖修订、阻止并发覆盖、用原子替换保护文件，并核对取数窗口没有漏接。没有取回的日期无法靠去重补出来。

**Q：3. 盘中先跑一次有没有风险？**

**A：** 可能保存尚未完成的当天值。之后覆盖只有在确实取得可靠的新记录时才有意义，不能把“又跑了一次”当完成证明；示例按收盘后条件运行，但仍要接入数据就绪检查。

**Q：4. 少量与全市场更新的权限一样吗？**

**A：** 标的范围、历史条数和批量额度以当前QuantDash账号及官方说明为准。先验证实际返回，不引用固定免费数量或旧套餐门槛作为承诺。

## 8. 小结

自动更新应先保证每一步留下可检查的结果：拿到了哪个日期、修订了几行、是否接上旧历史、失败在哪个标的。把调度、数据就绪和存储安全分开解决，才不会把一次定时触发误当成可靠数据库已经完成更新。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
