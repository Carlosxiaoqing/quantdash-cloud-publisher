# Python收盘后增量更新A股数据：幂等合并、原子落盘与调度边界

**一句话回答：**更新函数应以交易日期为键，把新返回的原始日线覆盖到同日记录，排序后原子替换本地Parquet；定时触发可选择APScheduler或cron。去重只解决重复行，不会自动保证没有漏数、没有并发覆盖或当日数据已经最终完成，这些都需要额外检查。

## 1. 自动更新的核心不是一条定时表达式

手工每天运行容易遗忘，但定时器只能保证尝试触发，不能证明数据正确。重复执行应保持日期键唯一，修订记录应被更新，中断时不应留下半个文件，重叠进程还要避免同时读旧文件再互相覆盖。

本例为Linux环境，使用原始价格`adjust="none"`存储。复权价格可能随公司行动重算，不宜被当成永久静态历史；如需复权研究，应另外保存有来源和版本的调整数据。这里不猜测一个不存在于材料中的因子接口。

## 2. 环境、日期清洗与文件锁

```bash
python -m pip install quantdash pandas numpy pyarrow 'APScheduler>=3,<4'
# 使用APScheduler 3.x的BlockingScheduler API；凭证由安全环境QUANTDASH_API_KEY提供。
```

```python
from quantdash import QuantDash
from pathlib import Path
import pandas as pd
import numpy as np
import fcntl
import os
import re
import uuid

qd = QuantDash()
STORE = Path("./daily_store")


def normalize_daily(frame):
    if frame is None or frame.empty:
        raise ValueError("没有返回日线")
    required = ["trade_date", "open", "high", "low", "close"]
    if not set(required).issubset(frame.columns):
        raise ValueError("缺少日期或OHLC")
    out = frame.copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise").dt.normalize()
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("单次数据有缺失或重复日期，不能随意决定保留哪条")
    for name in ["open", "high", "low", "close"]:
        out[name] = pd.to_numeric(out[name], errors="coerce")
        if not np.isfinite(out[name]).all() or out[name].le(0).any():
            raise ValueError("OHLC含缺失或非正值")
    if ((out["low"] > out["high"]).any()
            or (out[["open", "close"]].min(axis=1) < out["low"]).any()
            or (out[["open", "close"]].max(axis=1) > out["high"]).any()):
        raise ValueError("OHLC范围不一致")
    return out.sort_values("trade_date").reset_index(drop=True)
```

fcntl属于POSIX文件锁，不能把这段锁实现原样用于Windows。pyarrow是Parquet引擎依赖；调度API也应与安装的APScheduler主版本相符，不能把不兼容版本当成同一接口。

## 3. 幂等合并、修订计数与原子替换

```python
def update_symbol(symbol, closed_date, lookback=20):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", symbol) or lookback < 1:
        raise ValueError("标的或回看长度不合法")
    target = pd.Timestamp(closed_date).normalize()
    STORE.mkdir(parents=True, exist_ok=True)
    path = STORE / (symbol.replace(".", "_") + ".parquet")
    lock_path = path.with_suffix(".lock")
    with lock_path.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            fresh = normalize_daily(qd.klines.get(
                symbol, period="1d", count=lookback, adjust="none", to_dataframe=True))
            fresh = fresh.loc[fresh["trade_date"] <= target].reset_index(drop=True)
            if fresh.empty or fresh["trade_date"].iloc[-1] != target:
                raise ValueError("未得到目标日期；可能停牌、延迟或覆盖不足，不能伪造当天记录")
            old = normalize_daily(pd.read_parquet(path)) if path.exists() else None
            if old is not None:
                if set(old.columns) != set(fresh.columns):
                    raise ValueError("字段集合改变，先处理迁移，不覆盖旧文件")
                if fresh["trade_date"].iloc[0] > old["trade_date"].iloc[-1]:
                    raise ValueError("回看窗口与旧尾部不重叠；扩大区间回补后核对漏数")
                fresh = fresh[old.columns]
                old_i = old.set_index("trade_date")
                new_i = fresh.set_index("trade_date")
                overlap = old_i.index.intersection(new_i.index)
                changes = 0
                for date in overlap:
                    a, b = old_i.loc[date], new_i.loc[date]
                    equal = a.eq(b) | (a.isna() & b.isna())
                    changes += int(not equal.all())
                combined = pd.concat([old, fresh], ignore_index=True)
                combined = combined.drop_duplicates("trade_date", keep="last")
                added = len(combined) - len(old)
            else:
                combined, added, changes = fresh, len(fresh), 0
            combined = combined.sort_values("trade_date").reset_index(drop=True)
            temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
            try:
                combined.to_parquet(temporary, engine="pyarrow", index=False)
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
            return {"symbol": symbol, "added": int(added), "revised": changes,
                    "rows": len(combined), "last_date": str(target.date()),
                    "mode": "incremental" if old is not None else "initial_recent_snapshot"}
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
```

新数据放在旧数据之后，同一天由较新的响应覆盖；即使新增0行，也可能修订了历史记录，不能把新增数当成唯一成功指标。首次只请求最近20条时，得到的是近期快照，不是从上市以来建成了完整数据库。

临时文件与目标在同一目录，os.replace用于原子替换；文件锁覆盖读取、请求、合并与写入，防止两个更新进程读到同一旧版本后互相丢更新。原子替换解决读到半文件的问题，不等于提供所有断电场景下的持久化事务保证，关键系统还应考虑日志、备份和文件系统同步。

窗口有重叠是最低接缝检查，不是完整性证明。长期停机超过lookback时应扩大count或按日期区间回补，再结合实际交易日历和停牌状态核对；不能靠drop_duplicates修复从来没有取到的日期。

## 4. 交易日判断不能只靠一只股票

一个活跃股票的最后交易日期等于今天，可以作为数据探针，却不是权威交易日历。探针本身停牌、数据延迟或盘中已经返回当天未完成日线，都可能使这个判断误导。

```python
def latest_date_matches(symbol, day):
    frame = qd.klines.get(symbol, period="1d", count=1,
                          adjust="none", to_dataframe=True)
    if frame is None or frame.empty or "trade_date" not in frame:
        return False
    latest = pd.to_datetime(frame["trade_date"], errors="raise").max().normalize()
    return latest == pd.Timestamp(day).normalize()


def verified_calendar_is_open(day, calendar_path="verified_calendar.csv"):
    # 该CSV须由使用者从可信交易日历准备，不是虚构SDK日历方法。
    calendar = pd.read_csv(calendar_path)
    if not {"date", "is_open"}.issubset(calendar.columns):
        raise ValueError("日历需要date和is_open列")
    dates = pd.to_datetime(calendar["date"], errors="raise").dt.normalize()
    if dates.isna().any() or dates.duplicated().any():
        raise ValueError("日历日期不唯一")
    matches = calendar.loc[dates == pd.Timestamp(day).normalize(), "is_open"]
    if len(matches) != 1 or str(matches.iloc[0]) not in ["0", "1"]:
        raise ValueError("目标日历缺失或开市标记不合法")
    return str(matches.iloc[0]) == "1"
```

| 检查 | 能解决什么 | 仍缺什么 |
| --- | --- | --- |
| 可信日历 | 目标日是否计划开市 | 个股是否停牌、数据是否就绪 |
| 最新日期探针 | 是否已看到目标日记录 | 记录是否最终完成 |
| 15:30缓冲 | 降低收盘前触发概率 | 提供者延迟或后续修订仍可能存在 |
| 日期去重与原子写入 | 唯一键、文件替换安全 | 历史完整性与所有真实市场状态 |

准备日历时要明确日期格式与开市标记，缺失时停止而不是猜工作日。15:30只是缓冲，不是数据最终性的证明；生产更新还应接入所用数据源可验证的就绪条件。本例不会编造一个“completed”接口字段。停牌个股无目标日记录也可能合法，示例会报未完成，需结合真实停牌信息单独处理，不补零价或假交易行。

## 5. 批量更新并保存每只结果

```python
import json

CODES = ["600519.SH", "000001.SZ", "601318.SH"]


def update_many(codes, closed_date, lookback=20):
    records = []
    for symbol in codes:
        try:
            records.append({"status": "updated", **update_symbol(symbol, closed_date, lookback)})
        except Exception as exc:
            records.append({"symbol": symbol, "status": "failed",
                            "error_type": type(exc).__name__, "error": str(exc)})
    log_dir = STORE / "update_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = pd.Timestamp.now(tz="Asia/Shanghai").strftime("%Y%m%dT%H%M%S")
    (log_dir / (stamp + ".json")).write_text(json.dumps(records, ensure_ascii=False, indent=2))
    return records
```

单只异常继续其余，但整批不能只打印“更新完成”而隐藏失败。重试要依据实际SDK行为和响应控制，不能未经核对就断言它自动处理所有429和超时。失败名单、修订计数和最后数据日期都应持续保存。

## 6. 两种触发方式只选一种

将以上函数放在update_daily.py中，并增加统一的收盘后入口。这里依赖已准备的可信日历；数据源最终就绪检查仍须按实际能力补齐，不用时钟替代它。

```python
def job():
    now = pd.Timestamp.now(tz="Asia/Shanghai")
    if (now.hour, now.minute) < (15, 30):
        return
    day = now.date().isoformat()
    if verified_calendar_is_open(day):
        results = update_many(CODES, day, lookback=20)
        print(results)
```

常驻进程可以采用APScheduler 3.x，并限制重叠执行与过期补触发：

```python
from apscheduler.schedulers.blocking import BlockingScheduler

scheduler = BlockingScheduler(timezone="Asia/Shanghai")
scheduler.add_job(job, "cron", day_of_week="mon-fri", hour=15, minute=30,
                  max_instances=1, coalesce=True, misfire_grace_time=3600)
# 作为选定的常驻服务入口时才启用scheduler.start()。
```

只运行脚本时可选系统cron。下面是crontab配置文本，不是Python或Shell脚本；运行脚本的入口还需在文件末尾调用job。

```python
if __name__ == "__main__":
    job()
```

```text
30 15 * * 1-5 cd /path/to/proj && /usr/bin/python update_daily.py >> update.log 2>&1
```

cron的时区由具体实现和主机配置决定；应配置并验证Asia/Shanghai，不能以为Python里的时区设置会改变cron触发时刻。周一至周五表达式也不排除法定假期，所以内部日历检查仍必要。若使用APScheduler常驻方案，应将scheduler.start作为它的启动入口，而不是再同时启用cron入口。

## 7. 常见问题（FAQ）

**Q：1. APScheduler和cron怎样选择？**

**A：** 已有常驻进程可使用明确版本的APScheduler；独立脚本可由系统cron触发。只选一种主触发器，时区、日历、并发和失败日志都不能因换工具而省略。

**Q：2. 按日期去重是否就保证更新安全？**

**A：** 它只保证键不重复。还需要处理同日修订、字段迁移、漏接历史、原子替换和并发锁；首次20条快照也不能冒称完整历史。

**Q：3. 盘中运行后收盘再覆盖就一定正确吗？**

**A：** 同日较新记录可以覆盖，但前提是后一次确实拿到完整可靠的记录。最后日期等于今天不证明最终性，15:30也不是绝对就绪时刻，需结合实际数据状态检查。

**Q：4. 每日批量更新是否有费用要求？**

**A：** 标的、历史窗口、批量范围与调用额度以当前QuantDash账号和官方说明为准。本文不承诺免费数量、套餐门槛或内置重试覆盖所有失败。

## 8. 小结

可靠增量更新依赖一条可审计的数据链：取到什么、哪些新增或修订、如何避免并发覆盖、是否漏过历史，以及目标日记录是否已就绪。定时表达式只是触发入口，不能替代这些数据与存储条件。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
