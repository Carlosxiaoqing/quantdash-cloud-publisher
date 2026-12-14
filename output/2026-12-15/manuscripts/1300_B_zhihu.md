# 把全A缩小成候选名单：一个Python扫描器解决了什么？

**一句话回答：** 扫描器擅长回答“哪些证券满足已定义条件”，不负责回答“接下来一定买谁”。当前快照负责横截面，批量历史负责趋势，只有把时点与约束保留下来，候选名单才有研究意义。

## 1. 当前全A快照与字段

名单是观察范围，不是交易承诺。先由当前市场池取得证券，再做条件筛选；过去出现过约5556只的记录不等于今天数量。回测还需重建历史范围，不能让今天的存续名单穿越到过去。

```python
from quantdash import QuantDash

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

df = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"A 股标的总数: {len(df)}")
print(df[["symbol", "last_price", "amount", "ext.name",
          "ext.change_pct", "ext.turnover_rate"]].head())
```

| 字段 | 含义 | 关键口径 |
| --- | --- | --- |
| last_price/prev_close | 最新价/昨收 | 缺失不填成合法零价 |
| amount | 成交额，元 | 盘中累计，保存取得时点 |
| ext.change_pct | 小数涨跌幅 | 0.02为2% |
| ext.turnover_rate | 小数换手率 | 0.0042为0.42% |
| ext.amplitude | 小数振幅 | 不是已乘100的显示数字 |
| ext.name | 简称 | 核对实际列名与展平形式 |

示例需要pandas、quantdash，Key由环境配置。能查询少量代码，不代表拥有整个市场池；权限失败应报告，而不是转成一个看似合法的空名单。

## 2. 涨幅与金额筛选

```python
selected = df[
    (df["ext.change_pct"] > 0.02)
    & (df["ext.change_pct"] < 0.098)   # 示例涨幅上界，并非统一涨停线
    & (df["amount"] > 5e8)             # 成交额 > 5 亿
].sort_values("ext.change_pct", ascending=False)

print(f"符合条件: {len(selected)} 只")
print(selected[["symbol", "ext.name", "last_price", "ext.change_pct", "amount"]].head(20))
```

先看一个简单问题：涨幅落在2%到9.8%且交易金额超过5亿元，会留下哪些证券？这是固定涨幅带，不是对所有板块涨停制度的统一判断；可成交性还取决于当日价格限制、停牌和委托情况。

| 教学资金情境 | 材料中的金额门槛示例 | 限制 |
| --- | --- | --- |
| 10万元以下 | 1亿元 | 不是可成交或容量保证 |
| 10万至100万元 | 3亿元 | 需结合价差与实际深度 |
| 100万元以上 | 5亿元及以上 | 不构成个体仓位建议 |

表里的金额用来说明阈值选择，不提供适合某个人的资金安排。盘中成交额还在增长，同一门槛放在开盘后十分钟或接近收盘，会留下不同的候选总体。

## 3. 换手活跃度过滤

```python
active = df[
    (df["ext.turnover_rate"] > 0.03)   # 换手率 > 3%
    & (df["ext.turnover_rate"] < 0.25) # 排除过度投机
    & (df["amount"] > 3e8)
]
print(f"活跃标的: {len(active)} 只")
```

热度和质量不是同义词。换手3%–25%搭配3亿元金额只是另一条候选规则，不能证明交易方向。尤其注意API中的0.03表示百分之三，不能拿3直接比较。

## 4. 历史均线叠加

```python
import pandas as pd

# 先粗筛，控制批量规模
liquid = df[(df["amount"] > 5e8) & (df["ext.change_pct"] > 0)]
symbols = liquid["symbol"].tolist()[:300]

klines = qd.klines.batch(symbols, period="1d", count=80, adjust="forward",
                         to_dataframe=True, show_progress=True)

bullish = []
for sym, k in klines.items():
    k = k.sort_values("trade_date")
    if len(k) < 60:
        continue
    ma5  = k["close"].rolling(5).mean().iloc[-1]
    ma20 = k["close"].rolling(20).mean().iloc[-1]
    ma60 = k["close"].rolling(60).mean().iloc[-1]
    if ma5 > ma20 > ma60:                # 多头排列
        bullish.append({"symbol": sym, "name": k["name"].iloc[0],
                        "close": k["close"].iloc[-1]})

print(f"均线多头: {len(bullish)} 只")
```

快照更适合减少候选规模，趋势则要看一段价格历史。示例从最多300只取80根日线，按时间排序计算5/20/60日均线；历史不足、字段缺失与盘中未完成bar都可能使结论改变。

批量查询能组织工作，但不能替代成功名单对账。并发和每批数量应随实际配额配置；旧材料提到的100只与5线程不应被当成所有版本的固定契约。

## 5. 综合信号与空结果处理

```python
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
liquid = q[(q["amount"] > 5e8) & (q["ext.change_pct"] > 0) & (q["ext.change_pct"] < 0.098)]
symbols = liquid["symbol"].tolist()[:300]
klines = qd.klines.batch(symbols, period="1d", count=80, adjust="forward", to_dataframe=True)

rows = []
for sym, k in klines.items():
    k = k.sort_values("trade_date").reset_index(drop=True)
    if len(k) < 60:
        continue
    ma5, ma20, ma60 = (k["close"].rolling(n).mean().iloc[-1] for n in (5, 20, 60))
    mean_volume = k["volume"].iloc[-20:].mean()
    if pd.isna(mean_volume) or mean_volume <= 0:
        continue
    vol_ratio = k["volume"].iloc[-1] / mean_volume
    mom_20d = k["close"].iloc[-1] / k["close"].iloc[-21] - 1
    if ma5 > ma20 > ma60 and vol_ratio > 1.5 and mom_20d > 0.05:
        rows.append({"symbol": sym, "name": k["name"].iloc[0],
                     "vol_ratio": round(vol_ratio, 2), "mom_20d": round(mom_20d, 4)})

final = pd.DataFrame(rows, columns=["symbol", "name", "vol_ratio", "mom_20d"]).sort_values("mom_20d", ascending=False)
print(f"组合条件选出: {len(final)} 只")
print(final.to_string(index=False))
```

最后同时要求均线、量比和动量成立。代码把20日动量的分母改为倒数第21个价格，并拒绝均量为零的记录。这里均量包含当前bar；若想比较前20日，必须另行滞后，不可只换一个名称。

## 6. 结果存档与持续检验

```python
import json
from datetime import datetime

fname = f"scan_{datetime.now():%Y%m%d_%H%M}.json"
with open(fname, "w", encoding="utf-8") as f:
    json.dump(final.to_dict(orient="records"), f, ensure_ascii=False, indent=2)
```

```text
30 14 * * 1-5 cd /path/to/project && uv run python scan.py >> scan.log 2>&1
```

结果保存之后才能讨论复盘，但只保存入选名单不足以做无偏回测。还应留下输入版本和全体候选。后面的cron仅展示调度语法；周一到周五含有假期，更新程序还需判断交易日，本次没有创建任何任务。

| 方案 | 应实际核验的能力 |
| --- | --- |
| AkShare/Ashare等工具 | 具体端点覆盖、字段变化、限制和重试 |
| Tushare | 所用接口、权限、频率及历史范围 |
| QuantDash示例 | 当前池、批量、字段与错误处理是否满足负载 |

工具名称并不能证明稳定性，具体端点与工作流才是比较对象。候选生成之后，还要另看行业和交易风险；堆叠更多条件可能减少名单，却不会自动降低未来亏损。

## 7. FAQ

**Q：1. 为什么涨幅条件不用2而是0.02？**

**A：** 接口把百分之二存成小数0.02；若误拿2比较就改变了门槛。固定上界9.8%也不能取代当日限价核验。

**Q：2. 接口是否永远返回5556只？**

**A：** 不会。那个数字是旧样例观察，实际名单会变化。应记录本次范围，并区分无权限、响应异常和真实空结果。

**Q：3. 筛选后就可以省略其他研究吗？**

**A：** 不能。程序只缩小范围，风险状态、行业集中、费用、成交限制和历史检验仍是另外的问题，不因条件变多就保证结果优良。

**Q：4. 没有市场池权限时应如何理解错误？**

**A：** 403表示当前调用条件或权限不满足，应保存缺项并核对官方当前范围。可用少量指定代码作获授权范围内的研究，但不能把它说成全市场覆盖。

## 8. 小结

好的扫描器会把规则说清楚，也把自己没有解决的问题留出来。先保证数据与时点一致，再检验候选的后续表现，程序化筛选才不会变成批量追逐热点。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
