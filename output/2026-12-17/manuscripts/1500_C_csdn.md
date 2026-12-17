# 把逐股日线还原成同日截面：30只研究名单的目标日验收

**一句话回答：** 固定30只研究股票的名单，用相同日线、复权与目标日窗口请求，再逐股验收该交易日是否恰好一条；缺日和缺标的不前填，失败清单与有效截面一起输出。

## 1. 按标的取历史，不等于按日期取完整市场

从按日期取多股数据的工作方式迁移时，最容易遗漏的是目标交易日。某只股票只返回前一日数据，如果直接取最后一行，就会把不同日期的价格混成看似完整的截面。

这里的分母是一份用户自有、固定版本的30只股票研究名单。它不代表当时指数成分，也不是全部上市股票；用今天的`CN_Stock`快照不能得到历史点时股票池，更不能把最新价当成历史收盘价。

QuantDash SDK 0.1.0的`klines.batch`支持周期、数量、起止毫秒与复权参数。本文采用原始列式字典返回，直接核对`timestamp`和`close`数组，避免把DataFrame转换中的显示便利误作日期验收。

## 2. 把目标日变成明确的毫秒窗口

以已结束的`2026-12-01`为例，上海时区当天00:00到次日00:00减1毫秒构成请求窗口。这个窗口不是“保证交易”的声明；目标日是否交易，应来自可靠日历，某股是否有数据还要实际核对。

请求显式设`period="1d"`、`adjust="none"`，避免客户端默认复权进入比较。`count`只能约束请求数量，不能让缺失日期自动出现；返回数量少于预期时要保留真实状态。

| 问题 | 状态 | 处理 |
| --- | --- | --- |
| 字典没有请求标的 | `missing_symbol` | 进入失败清单 |
| 标的存在但没有目标日 | `missing_target_date` | 不取上一日代替 |
| 目标日出现两条 | `duplicate_target_date` | 不静默保留最后一条 |
| 数组长度或价格非法 | `invalid_contract` | 不进入截面计算 |
| 其他日期也被返回 | 独立记录范围问题 | 不靠切最后一行掩盖 |

## 3. 完整验收器与合成样例

以下程序只使用手写响应演示沪、深、京三个标识；它不会发请求，也不证明账户覆盖这三个市场。真实30只名单沿用同一个函数，不扩大成历史全市场接口。

```python
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from math import isfinite

TZ = ZoneInfo("Asia/Shanghai")

def bounds(target):
    day = date.fromisoformat(target)
    start = datetime.combine(day, time.min, tzinfo=TZ)
    return int(start.timestamp() * 1000), int((start + timedelta(days=1)).timestamp() * 1000) - 1

def validate_snapshot(symbols, raw, target):
    if len(set(symbols)) != len(symbols) or not symbols:
        raise ValueError("研究名单为空或重复")
    accepted, failed = [], []
    start, stop = bounds(target)
    for symbol in symbols:
        if symbol not in raw:
            failed.append({"symbol": symbol, "state": "missing_symbol"})
            continue
        data = raw[symbol]
        ts, close = data.get("timestamp"), data.get("close")
        if not isinstance(ts, list) or not isinstance(close, list) or len(ts) != len(close):
            failed.append({"symbol": symbol, "state": "invalid_contract"})
            continue
        if any(isinstance(x, bool) or not isinstance(x, int) or x <= 0 for x in ts):
            failed.append({"symbol": symbol, "state": "invalid_timestamp"})
            continue
        positions = [i for i, stamp in enumerate(ts)
                     if datetime.fromtimestamp(stamp / 1000, TZ).date().isoformat() == target]
        if len(positions) != 1:
            failed.append({"symbol": symbol, "state": "missing_target_date" if not positions
                           else "duplicate_target_date"})
            continue
        if any(not start <= stamp <= stop for stamp in ts):
            failed.append({"symbol": symbol, "state": "outside_requested_window"})
            continue
        value = close[positions[0]]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not isfinite(value) or value <= 0):
            failed.append({"symbol": symbol, "state": "invalid_close"})
            continue
        accepted.append({"symbol": symbol, "trade_date": target, "close": value,
                         "period": "1d", "adjust": "none"})
    return accepted, failed

target = "2026-12-01"
start, stop = bounds(target)
watch = ["600519.SH", "000001.SZ", "920002.BJ"]
fixture = {
    watch[0]: {"timestamp": [start + 3600000], "close": [100.0]},
    watch[1]: {"timestamp": [start - 86400000], "close": [10.0]},
}
good, bad = validate_snapshot(watch, fixture, target)
assert len(good) == 1 and len(bad) == 2
assert {x["state"] for x in bad} == {"missing_target_date", "missing_symbol"}
duplicated = {watch[0]: {"timestamp": [start, start + 1], "close": [100.0, 100.0]}}
assert validate_snapshot([watch[0]], duplicated, target)[1][0]["state"] == "duplicate_target_date"
print(good, bad)
```

如果返回其他日期，这个版本采用严格拒绝整股的策略。业务也可以在保留完整范围异常报告后只提取目标日，但必须是明确规则，不能把切片之后的干净表当成服务器没有返回过异常日期。

## 4. 接到30只名单的查询层

准备一个UTF-8文件，每行一个完整股票标识，来源与版本由研究者自己维护。下面是独立入口函数；它不内置一个虚构的30只历史成分名单，调用前必须具备相应账户权限。

```python
from pathlib import Path
import json
from quantdash import QuantDash

def fetch_research_day(path, target):
    symbols = [s.strip() for s in Path(path).read_text(encoding="utf-8").splitlines() if s.strip()]
    if len(symbols) != 30 or len(set(symbols)) != 30:
        raise ValueError("需提供30个不同的明确研究标的")
    start, stop = bounds(target)
    with QuantDash(max_retries=0) as qd:
        raw = qd.klines.batch(symbols, period="1d", count=2,
                             start_time=start, end_time=stop, adjust="none",
                             to_dataframe=False, max_workers=1, batch_size=30)
    accepted, failed = validate_snapshot(symbols, raw, target)
    result = {"target": target, "requested": len(symbols), "accepted": accepted,
              "failed": failed, "scope": "fixed_research_list"}
    Path("research-day-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    return result
# 在已有授权且已提供研究名单的环境中，再显式调用fetch_research_day。
```

批量调用整体失败时，保留真实请求错误，不把它改成30只都“没交易”。本例关闭自动重试以保持请求归因清楚；真正调度应遵守服务端规则，并对已保存失败作单独处理，不能扩大并发碰碰运气。

## 5. FAQ：常见问题

**Q：1. 返回上一交易日价格，为什么不前值填充？**

**A：** 因为问题是目标日真实收盘截面，前填会把缺数据改写成当天价格不变。若业务需要估值延用，应输出另一种有明确标签的数据产品。

**Q：2. 30只全部通过，能证明历史全市场可查吗？**

**A：** 不能。结论只绑定这份固定研究名单、日期和参数，名单的历史代表性及账户其他范围都没有被证明。

**Q：3. 为什么请求2条而不是默认100条？**

**A：** 这里目标是明确单日，仍额外核对实际日期与唯一性。数量不是日期保证，任何返回多日或重复的情况都按合同处理，而不是靠最后一行掩盖。

## 6. 小结

同日截面的核心不是批量返回了多少行，而是原名单中的每只股票是否恰好提供目标交易日的数据。明确窗口、不填缺日、保存失败清单，才能安全替换按日期筛选的输入。

## 7. 参考

- [QuantDash SDK 0.1.0批量日线与毫秒窗口](https://pypi.org/project/quantdash/0.1.0/)
