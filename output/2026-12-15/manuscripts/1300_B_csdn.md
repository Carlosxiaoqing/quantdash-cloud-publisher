# Python全市场扫描：涨幅、金额、换手与均线组合筛选

**一句话回答：** 先用全市场快照做粗筛，再对候选批量取复权历史，可把涨幅、金额、换手、均线和量比连成扫描流程。筛出的只是候选；数据时点、价格限制和历史回测必须另外校验。

## 1. 当前全A快照与字段

市场池先确定今天能观察哪些证券，pandas再按预先写好的规则缩小范围。接口返回的数量随上市与退市变化，历史例子约5556只不是当前固定规模；也不能把今日池直接用作过去的股票池。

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

安装依赖quantdash和pandas，凭据从QUANTDASH_API_KEY读取。市场池权限与少量symbols指定查询分开核对，不能把403当成“今日没有股票”。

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

涨幅上下界2%与9.8%、成交额5亿元是教学阈值，不能把9.8%当成沪深京统一涨停线。不同板块、风险警示和上市阶段适用制度不同，判断当日能否交易需另查有效限价与实际状态。

| 教学资金情境 | 材料中的金额门槛示例 | 限制 |
| --- | --- | --- |
| 10万元以下 | 1亿元 | 不是可成交或容量保证 |
| 10万至100万元 | 3亿元 | 需结合价差与实际深度 |
| 100万元以上 | 5亿元及以上 | 不构成个体仓位建议 |

这些数字只说明可以改变过滤参数，不是按账户规模给出的通用交易规则。金额还随盘中时点累积，早盘与收盘直接用同阈值，样本定义也会不同。

## 3. 换手活跃度过滤

```python
active = df[
    (df["ext.turnover_rate"] > 0.03)   # 换手率 > 3%
    & (df["ext.turnover_rate"] < 0.25) # 排除过度投机
    & (df["amount"] > 3e8)
]
print(f"活跃标的: {len(active)} 只")
```

换手率用小数表达，0.03才是3%。示例要求3%到25%，并配成交额3亿元；它描述相对活跃度，不证明有特定资金流入，更不能自动排除投机或流动性风险。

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

先按快照缩小到最多300只，再取80根复权日线，计算5、20、60日均线。至少60根是均线窗口的基本要求；日期排序、缺失、证券名称字段与未完成日线都要检查。

批量方法组织分批和并发，实际max_workers、batch_size与频率应按版本和配额核对，不把历史默认100只、5线程写成永久保证。请求名单与返回名单不一致时，要保留缺项。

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

综合条件增加成交量倍数与20区间收益。20个收益区间要21个收盘，因此将起点修正为iloc[-21]；均量为最后20根、含当根，不能称为“此前20日均量”。分母为零的证券单独跳过，空结果也保留固定列结构。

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

保存名单与取得时间，才方便以后核对同一批候选。历史评价还需要当时完整的输入、成交假设和未被选证券，不能只追踪成功个例。以下cron只作文本说明，没有在本次任务安装或运行；工作日也不等于交易日。

| 方案 | 应实际核验的能力 |
| --- | --- |
| AkShare/Ashare等工具 | 具体端点覆盖、字段变化、限制和重试 |
| Tushare | 所用接口、权限、频率及历史范围 |
| QuantDash示例 | 当前池、批量、字段与错误处理是否满足负载 |

不能由“免费”或“商业”标签直接给稳定性排名。扫描是策略输入，还需评估行业集中、风险警示、交易成本与样本外表现，不能将条件数量更多等同更安全。

## 7. FAQ

**Q：1. 涨跌幅字段的0.02是什么意思？**

**A：** 它表示2%的小数形式，显示时才乘100。9.8%只是示例上限，不是适用于所有证券的涨停判定。

**Q：2. 全A证券数是固定的吗？**

**A：** 不固定。上市、退市、覆盖和取样时点都可能改变返回范围，记录当前实际值并保留异常缺项，不沿用历史数量。

**Q：3. 组合条件能自动避免高风险证券吗？**

**A：** 不能。流动性、ST等状态、行业暴露、基本面和可成交约束仍要独立评价，候选名单不构成买卖结论。

**Q：4. 市场池与少量证券查询权限一样吗？**

**A：** 不一定。用API Key核对相应功能权限、额度及当前说明；不承诺固定免费规模，也不以换参数绕过403。

## 8. 小结

把快照粗筛、批量历史、综合条件与存档连成流程，再明确单位、时点与交易限制，候选才可复查。不要用一条9.8%条件代替沪深京全部涨停规则，也不要把扫描结果直接当策略收益。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
