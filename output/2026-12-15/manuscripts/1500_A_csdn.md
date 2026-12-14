# 五档盘口计算委比委差：限价核验与批量封板观察

**一句话回答：** 五档数据描述尚未成交的报价与挂单量。买卖量差可构造委差和委比；封板判断还要结合当日限价、买卖一档及时间，不能只见卖一量为零就认定涨停。

## 1. 五档可见信息的范围

买一至买五是可见买价层级，卖一至卖五是对应卖价层级。它们是某个时点的挂单存量，不是成交量，更不是全部潜在意愿；撤单和隐藏委托都会使读数改变。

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

示例依赖quantdash并读取QUANTDASH_API_KEY。不能不检查长度就认定所有时点都有5个有效档位，也应确认价格与量的单位，尤其跨市场时。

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

委差用相同挂单单位相减，委比再除以双方总和，乘100后才是百分数。双方都为零时没有可解释的比例，示例修正为返回缺值，不以0误称买卖均衡。

| 教学分类 | 表示什么 | 不表示什么 |
| --- | --- | --- |
| 高于+50% | 可见五档买量相对较多 | 确定上涨或净买入 |
| -50%至+50% | 相对差异不大 | 未来价格平稳 |
| 低于-50% | 可见卖量相对较多 | 确定下跌 |

阈值是描述性分组，不是经过验证的买卖规则。挂单量与成交额单位不同，不能直接相除比较“封单比金额大”；若需金额尺度，要先用对应价格换算并说明时间窗口。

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

买一有量、卖一无量可以是候选状态，仍需验证买一确实位于有效涨停价；跌停则检查相反侧。缺报价、空数组和缺限价应返回数据不足，不能默认正常或封板。

比较采用元数据的tick_size定义容差，缺少它时不猜通用价格精度。有效限价也会因板块、上市阶段和当日制度不同而变化，固定±10%不能覆盖全部证券。代码只是当前观察的候选确认，不模拟买卖排队。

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

批量先按当前快照与限价缩小范围，再查询盘口。最新价初筛和盘口来自不同请求，时间可能不同；结果只能说明这次观察中的状态，不能证明全天封死或之后不会撤单。

批量方法组织拆分不代表无频率或权限限制。先检查返回代码和请求代码是否一致，对缺失数据单列原因；当前市场池与盘口权限也要分别确认。要观察开板或挂单撤回，应连续记录状态变化，单帧无法还原两个采样点之间发生过什么。

## 5. FAQ

**Q：1. 能用这段代码取得十档盘口吗？**

**A：** 不能由五档示例推导十档能力。材料围绕A股买卖各五档，当前深度、市场和权限须按实际接口确认。

**Q：2. 快照多久刷新一次？**

**A：** 材料曾有约3秒刷新描述，不能当作当前固定延迟或逐笔覆盖。应同时观察服务刷新、报价时间和传输延迟。

**Q：3. 为什么委比会突然反转？**

**A：** 挂单新增和撤回会迅速改变可见两侧总量，成交与价格也会变化。需连续观察，不从单次变化推断交易主体或意图。

**Q：4. 多证券盘口怎样组织查询？**

**A：** 可用depth.batch取得以symbol为键的结果，再逐项核对成功、空档和失败。仍需遵守权限和配额，不把自动分批当成全成功保证。

## 6. 小结

委差、委比和封板状态需要明确挂单范围、单位与时间。先区分挂单与成交，再把限价和缺失处理加入检查，才能让盘口读数保持可解释。

## 7. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
