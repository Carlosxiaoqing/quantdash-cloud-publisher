# 委比很高就能判断买盘强吗？把五档盘口的边界讲清楚

**一句话回答：** 盘口看见的是“现在有人挂着多少量”，而不是这些量已经成交。委比可以压缩五档两侧的差异，但解读封板、压力与后续价格时，还要把限价、时间和撤单风险放回去。

## 1. 五档可见信息的范围

五档只是订单簿的一部分，而且是采样时刻的状态。某一侧量大，不等于全部市场都愿意买或卖；尚未成交的订单可以撤销，不能直接记作资金流入。

```python
from quantdash import QuantDash

qd = QuantDash()

depth = qd.depth.get("600519.SH")
print(f"标的: {depth['symbol']}  地区: {depth['region']}")
levels = min(5, len(depth["bid_prices"]), len(depth["bid_volumes"]),
             len(depth["ask_prices"]), len(depth["ask_volumes"]))
for i in range(levels):
    print(f"  买{i+1}: {depth['bid_prices'][i]:>10.2f} x {depth['bid_volumes'][i]:<6}"
          f" | 卖{i+1}: {depth['ask_prices'][i]:>10.2f} x {depth['ask_volumes'][i]}")
```

| 字段 | 内容 | 检查 |
| --- | --- | --- |
| bid_prices/bid_volumes | 可见买方档位价与量 | 同档下标对应 |
| ask_prices/ask_volumes | 可见卖方档位价与量 | 空档和数组长度 |
| symbol/region | 证券与市场 | 不混证券或交易制度 |
| timestamp | 观察时间 | 不与后续快照假定同步 |

客户端使用quantdash，凭据从环境读取。请求名里有“五档”不意味着每个时刻各数组都有5个有效元素；显示前先对齐下标、确认单位和缺失状态。

## 2. 委差与委比的计算

```python
def order_book_strength(depth):
    bid = sum(depth["bid_volumes"])
    ask = sum(depth["ask_volumes"])
    weibi_diff = bid - ask                     # 委差
    weibi = (bid - ask) / (bid + ask) * 100 if (bid + ask) else None  # 无挂单时比例未定义
    return (round(weibi, 2) if weibi is not None else None), weibi_diff

depth = qd.depth.get("000001.SZ")
weibi, diff = order_book_strength(depth)
print(f"委比: {weibi}%  委差: {diff}")
```

先算可见买卖量之差，再对总量归一化，是委比的定义。没有任何有效挂单时比值无定义，保留None比填一个看似“多空平衡”的0更准确。

| 教学分类 | 表示什么 | 不表示什么 |
| --- | --- | --- |
| 高于+50% | 可见五档买量相对较多 | 确定上涨或净买入 |
| -50%至+50% | 相对差异不大 | 未来价格平稳 |
| 低于-50% | 可见卖量相对较多 | 确定下跌 |

这三个区间只是读数分类，未证明收益规律。若把封单与成交金额放在一起，先统一“股”和“元”的单位，再明确一个是此刻存量、一个是时段累计，不能直接当成同一数量比较。

## 3. 加入限价的当前封板检查

```python
def check_limit(symbol):
    depth = qd.depth.get(symbol)
    meta = qd.instruments.get(symbol)
    ext = meta.get("ext") or {}
    tick = ext.get("tick_size")
    if not tick or tick <= 0 or not all(depth.get(k) for k in
            ("bid_prices", "bid_volumes", "ask_prices", "ask_volumes")):
        return "数据不足", None
    lu, ld = ext.get("limit_up"), ext.get("limit_down")
    bp, bv = depth["bid_prices"][0], depth["bid_volumes"][0]
    ap, av = depth["ask_prices"][0], depth["ask_volumes"][0]
    if lu is not None and abs(bp - lu) < tick / 2 and bv > 0 and av == 0:
        return "当前涨停封板候选", bv
    if ld is not None and abs(ap - ld) < tick / 2 and av > 0 and bv == 0:
        return "当前跌停封板候选", av
    return "未确认封板", None

state, seal = check_limit("600519.SH")
print(f"状态: {state}  可见封单量: {seal}")
```

卖一消失并不自动证明涨停，可能是无效或不完整盘口。需要拿到当日有效价格限制并比对买一或卖一；无法核验时，应明确数据不足，而不是给出确定交易状态。

价格核验依赖有效限价和最小变动单位，缺少就不下结论。交易制度随证券和日期不同，不能统一按上下10%猜算；即使确认此刻在限价，也仍不知道自己的订单是否能成交。

## 4. 批量初筛与盘口复核

```python
import pandas as pd

# 1. 全 A 行情
quotes = qd.quotes.get(universes=["CN_Stock"], to_dataframe=True)

# 2. 标的元数据里的涨停价（SDK 自动分批）
insts = qd.instruments.batch(quotes["symbol"].tolist())
limit_up = {x["symbol"]: x["ext"]["limit_up"]
            for x in insts if x.get("ext", {}).get("limit_up") is not None}

# 3. 价格初筛：最新价 ≈ 涨停价
def near_limit(row):
    lu = limit_up.get(row["symbol"])
    return lu is not None and abs(row["last_price"] - lu) < 1e-3

candidates = quotes[quotes.apply(near_limit, axis=1)]

# 4. 盘口确认：结合限价、买一量与空卖一检查当前候选（SDK 自动分批）
depths = qd.depth.batch(candidates["symbol"].tolist())
meta_by_symbol = {x["symbol"]: x for x in insts}
def sealed_now(symbol, d):
    ext = meta_by_symbol.get(symbol, {}).get("ext") or {}
    tick, lu = ext.get("tick_size"), limit_up.get(symbol)
    if not tick or tick <= 0 or lu is None:
        return False
    if not all(d.get(k) for k in ("bid_prices", "bid_volumes", "ask_volumes")):
        return False
    return (abs(d["bid_prices"][0] - lu) < tick / 2
            and d["bid_volumes"][0] > 0 and d["ask_volumes"][0] == 0)
sealed = [s for s, d in depths.items() if sealed_now(s, d)]

print(f"涨停封板: {len(sealed)} 只")
print(candidates[candidates["symbol"].isin(sealed)][["symbol", "ext.name", "last_price"]])
```

扫描是两阶段观察：快照初筛，盘口确认。它们未必在同一毫秒取得，挂单变化可能发生在中间；即使结果显示封板，也不意味着能按该价格成交或封单不会马上撤销。

对账是批量调用之后必做的一步：没有返回的代码、空盘口和无权限不是同一种结果。若要识别撤单或开板，需要有带时间的连续记录，且仍可能错过采样之间的事件，自动分批不能补上这些信息。

## 5. FAQ

**Q：1. 五档能代表完整订单簿吗？**

**A：** 不能。已展示的层级只是可见部分，更深委托、隐藏意愿和未来撤单不在同一个快照结论里；也不能据此断言有十档支持。

**Q：2. 材料说约3秒就代表当前延迟吗？**

**A：** 不代表。历史刷新说明和当前端到端延迟是不同证据，应核对实际版本、采样时点与服务语义，不能称为逐笔实时。

**Q：3. 买方挂单多为什么还会下降？**

**A：** 因为挂单未成交，可以撤回，也只覆盖部分深度。价格受实际成交和新订单影响，委比不是预测下一笔价格的充分条件。

**Q：4. batch返回是否等于所有代码都成功？**

**A：** 不等于。字典返回还需要按请求名单检查缺项、字段和时间，不完整时应报告原因，而不是只统计已有项。

## 6. 小结

订单簿是随时会变化的观察，不是已经发生的交易承诺。把比值定义、无数据状态和当日价格限制说清楚，比把一个大封单直接解释成强弱结论更可靠。

## 7. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
