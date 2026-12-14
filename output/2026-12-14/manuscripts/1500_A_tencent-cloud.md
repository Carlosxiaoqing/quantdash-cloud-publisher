# Python涨跌停监控：当日限价、盘口封单与连续状态记录

**一句话回答：** 先取得每只证券当日的limit_up与limit_down，再比较最新价，最后用盘口及连续时间记录判断封板状态变化。固定±10%不足以覆盖不同制度；单次快照也不足以证明发生过炸板或封单将一直存在。

## 1. 先用当日字段，而不是手算一个统一比例

板块、风险警示、上市阶段及临时制度都会影响价格限制。本文不把ST、次新或北交所概括成永久不变的单一比例，使用元数据给出的当日适用值，并保留时间和缺失标记。该字段仍需核对数据更新时间，不能把陈旧元数据视为当日交易所真值。

## 2. 快照与限价按symbol映射

依赖quantdash和pandas，客户端从QUANTDASH_API_KEY读取凭据：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
codes = q["symbol"].tolist()

# 涨跌停价来自 instruments 的 ext（交易所口径，已含 ST/次新差异）
insts = qd.instruments.batch(codes)
lu = {i["symbol"]: i["ext"].get("limit_up")   for i in insts}
ld = {i["symbol"]: i["ext"].get("limit_down") for i in insts}
q["limit_up"]   = q["symbol"].map(lu)
q["limit_down"] = q["symbol"].map(ld)
```

quotes与instruments是两个请求，可能并非同一时刻。应检查代码匹配、字段有效性与日期，limit值为空或不适用时单列待核验，不能拿零或旧值参与比较。停牌、未开盘、无有效最新价也应先过滤；volume为零是线索，不能单靠它识别所有停牌。

## 3. 容差分类只能先叫“接近限价”

```python
q["is_limit_up"]= q["last_price"] >= q["limit_up"]   * 0.999
q["is_limit_down"] = q["last_price"] <= q["limit_down"] * 1.001

up   = q[q["is_limit_up"]]
down = q[q["is_limit_down"]]
print(f"涨停家数: {len(up)}   跌停家数: {len(down)}")
print(up[["symbol", "ext.name", "last_price", "limit_up", "ext.change_pct"]]
      .head(10).to_string(index=False))
```

0.999和1.001给出约0.1%的宽容差，在部分价位上会包含尚未真正触及涨跌停的证券。因此这里得到的是教学近板候选，不应把打印的“涨停家数”当成严格交易所封板统计。严谨判断应依据tick_size进行价格量化、确认当日有效限价，并把近板与真正触板分开。

| 字段 | 来源 | 含义/限制 |
| --- | --- | --- |
| last_price | quotes | 最新快照价格，需核对时间 |
| limit_up/limit_down | instruments.ext | 当日适用限价，缺失不强行估算 |
| ext.change_pct | quotes.ext | 小数形式涨跌幅，0.03为3% |
| ext.turnover_rate | quotes.ext | 小数形式换手率，字段依实际返回 |
| tick_size | instruments.ext | 价格最小变动单位，用于量化比较 |

## 4. 盘口封单只描述此刻的挂单

```python
def seal_strength(symbol):
    d = qd.depth.get(symbol)   # dict: bid_prices/bid_volumes/ask_prices/ask_volumes
    lu_px = insts_map[symbol]["ext"].get("limit_up")
    bid1_px, bid1_vol = d["bid_prices"][0], d["bid_volumes"][0]
    sealed = abs(bid1_px - lu_px) < 1e-6 and bid1_vol > 0   # 买一在涨停价且有封单
    return {"symbol": symbol, "bid1_px": bid1_px, "seal_vol": bid1_vol, "sealed": sealed}

insts_map = {i["symbol"]: i for i in insts}
for s in up["symbol"].head(5):
    print(seal_strength(s))
```

函数读取买一价和量，观察买一是否在涨停价且仍有挂单。正式处理要检查数组非空、limit_up有效与盘口时间戳；1e-6是示例浮点容差，不代替不同证券的tick规则。卖档是否存在、报价是否同步也应记录，而非只看一个布尔值。

`bid_prices/bid_volumes`与`ask_prices/ask_volumes`按档位对应，symbol、region、timestamp用于识别证券、市场和观察时间。单帧封单很大也可能撤销，不能推断封得必牢。若与当日成交额比较，应先把挂单股数乘对应价格变成挂单金额，不能用“股”直接除以“元”下结论。

## 5. 封装快照与记录状态迁移

```python
def limit_board_snapshot():
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    insts = qd.instruments.batch(q["symbol"].tolist())
    lu = {i["symbol"]: i["ext"].get("limit_up") for i in insts}
    ld = {i["symbol"]: i["ext"].get("limit_down") for i in insts}
    q["limit_up"] = q["symbol"].map(lu); q["limit_down"] = q["symbol"].map(ld)
    up = q[q["last_price"] >= q["limit_up"] * 0.999]
    down = q[q["last_price"] <= q["limit_down"] * 1.001]
    return {"涨停": len(up), "跌停": len(down),
            "涨停清单": up[["symbol", "ext.name"]].values.tolist()}

print(limit_board_snapshot()["涨停"], "只涨停")
```

封装仅返回快照分类，并未自动识别历史炸板。动态观察需保存连续时间的价格、限价、买一挂单和成交信息，定义从“已确认封板”到“价格离开涨停/挂单变化”的转换。轮询会漏掉两个采样点之间的短暂开板，不能称为逐笔事件全捕获。

一字板与盘中封板也应结合当日价格路径和成交活动判断；当下振幅或单帧状态不足以断言全天封死。quotes/depth为快照能力，真实时延需测量，不提供固定秒级延迟或可交易性保证。停牌、异常价格和不同市场规则应在汇总前剔除或单独列示。

## 6. FAQ

**Q：1. 为什么不直接用昨收乘1.1？**

**A：** 证券适用规则、上市阶段和舍入单位不同，且有无涨跌幅限制的日期。取得当日有效限价并核验时间，比统一比例更可靠，但元数据本身也要检查。

**Q：2. 怎样理解封单大小？**

**A：** 它是某时点的挂单存量，需结合价位、流动性、已成交量和后续撤单变化观察。跨单位比较应换算成金额，不能由绝对股数保证封板稳固。

**Q：3. 单次调用能识别炸板吗？**

**A：** 不能完整识别。需要有先前封板状态和后续离板记录，说明采样间隔与漏检风险；单帧最多证明当前看到的状态。

**Q：4. 全市场与盘口调用需要哪些权限？**

**A：** 有效API Key及对应股票池、盘口、元数据权限是前提，额度和费用按官方当前说明确认，不引用历史套餐或固定免费规模。

## 7. 小结

监控应分成近板候选、当下盘口确认和连续状态变化三个层次。保留每个层次的时间、口径和缺失，比把所有结果统称“涨停与炸板识别”更便于复核，也避免将挂单误认为确定成交。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
