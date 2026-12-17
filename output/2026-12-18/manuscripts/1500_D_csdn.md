# 全市场行情不是原子快照：时间分布、陈旧样本与横截面资格

**一句话回答：** 一次全市场请求返回的是一组观测，不是原子市场快照；应保存每只证券的时间戳与本地接收时刻，再按公开的资格规则构造盘中横截面。

## 1. 同一HTTP响应不代表同一行情时点

市场里有活跃证券，也有成交稀疏、停牌或处于不同状态的证券。一次请求把它们装进同一个响应，不能使各自timestamp变成一样。若直接比较涨跌幅或成交额，可能把较新和较旧的观测混在一起，排名看似精确，实际比较对象却不同步。

“陈旧”首先是相对于本任务要求的资格判断，不自动等于数据源故障。没有成交、会话结束、停牌、字段缺失和网络延迟需要分别解释，不能只给所有被排除股票盖上“接口坏了”的标签。

## 2. 定义资格，而非追求一行统一时间

QuantDash的 `quotes.get(universes="CN_Stock")` 以股票池请求快照，默认返回列表；每条有自己的timestamp。保留本地接收时点，年龄为接收时刻减行情时间，另统计时间分布。时钟未来偏差需要单独处理，不把负年龄剪成0后称为最新。

| 字段或指标 | 作用 | 边界 |
| --- | --- | --- |
| 每只timestamp | 保存观测时间 | 不擅自替换为接收时间 |
| received_ms | 记录采样到达时刻 | 依赖本地墙钟可信 |
| age_ms | 对照本任务的新鲜门槛 | 不是官方延迟SLA |
| 时间跨度 | 看同次返回的异步程度 | 不能单独证明完整覆盖 |
| 未知/陈旧计数 | 明确排除范围 | 不默认为停牌或无成交 |

阈值要和用途、会话、数量覆盖一同记录。全市场名称不代表每个账户都具备整池权限，也不保证实际返回恰好等于某个固定证券数量。

## 3. 人工样例验证阈值如何改变资格

下面三条属于同一人工响应，分别是较新、较旧和没有时间。严格门槛只接纳一条，放宽后接纳两条，未知时间始终不进入新鲜集合。示例保留所有原始条目及排除理由，不会为显示覆盖率更高而删除失败行。

```python
import math
import pandas as pd

def qualify(quotes, received_ms, ttl_ms, future_tolerance_ms=1000):
    if ttl_ms < 0 or len({q["symbol"] for q in quotes}) != len(quotes):
        raise ValueError("阈值无效或证券重复")
    rows = []
    for q in quotes:
        t = q.get("timestamp")
        if not isinstance(t, (int, float)) or isinstance(t, bool) or not math.isfinite(t):
            age, state = None, "timestamp_missing"
        else:
            age = received_ms - t
            state = ("clock_review" if age < -future_tolerance_ms else
                     "fresh" if -future_tolerance_ms <= age <= ttl_ms else "stale")
        rows.append({"symbol": q["symbol"], "timestamp": t,
                     "received_ms": received_ms, "age_ms": age, "state": state})
    df = pd.DataFrame(rows)
    counts = df["state"].value_counts().to_dict() if not df.empty else {}
    valid_times = [q["timestamp"] for q in quotes if isinstance(q.get("timestamp"), (int, float))
                   and not isinstance(q["timestamp"], bool) and math.isfinite(q["timestamp"])]
    spread = max(valid_times)-min(valid_times) if valid_times else None
    return df, {"total_returned": len(quotes), "counts": counts, "timestamp_spread_ms": spread,
                "ttl_ms": ttl_ms, "received_ms": received_ms}

# 同一响应的人工报价：较新、偏旧、未知；不是真实行情。
quotes = [{"symbol": "600000.SH", "timestamp": 99000},
          {"symbol": "000001.SZ", "timestamp": 95000},
          {"symbol": "600519.SH", "timestamp": None}]
strict, s = qualify(quotes, received_ms=100000, ttl_ms=2000)
loose, l = qualify(quotes, received_ms=100000, ttl_ms=6000)
assert s["counts"]["fresh"] == 1 and l["counts"]["fresh"] == 2
assert s["counts"]["timestamp_missing"] == 1
assert len(strict) == 3
print(strict)
print(s, l)
```

代码还拒绝重复symbol，避免某个证券多条记录影响分布。只有时间资格通过仍不够：后续应检查正价格、前收盘、数量或金额单位及缺失情况。年龄合格并不能让无效的价格字段变正确。

## 4. 有池权限时读取真实观测

下面是读者自测接线，Key从环境读取。本任务没有请求真实盘中行情，也没有把离线示例当作接口延迟测量。接收时间应紧接返回记录，测请求耗时可另用单调时钟；两个时间系统不可混减。

```python
import time
from quantdash import QuantDash
with QuantDash() as qd:
    raw = qd.quotes.get(universes="CN_Stock")
    received_ms = time.time_ns() // 1_000_000
# 与上节组合，阈值需由你的会话规则与用途确定。
# detail, report = qualify(raw, received_ms, ttl_ms=6000)
```

如果没有股票池权限，应记录真实拒绝或覆盖缺项，不把自选股列表重新命名成全市场结果。需要完整证券覆盖时，用经过核对的目标代码集合检查请求与响应差异，接口成功不替代集合验收。

## 5. 输出一份可以解释的横截面

报告至少包含原始返回数、新鲜数、陈旧数、时间未知数、时钟待核数、阈值和时间跨度。排名时只使用满足资格且字段有效的子集，并同时显示排除规模。放宽阈值后的排名变化，是样本选择敏感性，不可包装成策略收益改善。

盘中阈值不能无条件用于午休与收盘后。应按实际会话定义调整资格标签，而不是让同一段代码把全市场每晚都报成故障。低成交证券被排除后还可能改变样本代表性，需要在结果中说明，不能声称剩余集合仍无偏覆盖所有股票。

## 6. FAQ

**Q：1. 一次调用返回了全部代码，为什么还不能叫同步快照？**

**A：** 覆盖与时间一致性是两项条件。即使集合完整，各证券观测时点仍可能不同，需保留时间分布。

**Q：2. 把阈值设得很宽，是否更接近真实全市场？**

**A：** 它提高纳入数量，却可能混入更旧信息。应报告这种取舍，不能只比较通过率。

**Q：3. 可以用最新一只股票的时间替换全部时间吗？**

**A：** 不可以，那会制造不存在的同步性。可以另外记录本轮采样标识，原观测timestamp必须保留。

## 7. 小结

可信横截面不是一张没有空格的表，而是一组有明确纳入条件的观测。把异步、未知与排除规模写清楚，后续比较才有可解释的基础。

## 8. 参考

- [QuantDash SDK 0.1.0快照返回与时间字段](https://pypi.org/project/quantdash/0.1.0/)
