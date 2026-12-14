# Python市值截面计算：股本合并、分层与候选过滤

**一句话回答：** 总市值用价格乘总股本，流通市值用价格乘流通股本。先统一单位和时点，再按代码合并当前快照与元数据，才能做可检查的分层和候选筛选。

## 1. 总规模和流通规模的研究问题

市值既随价格变，也会因股本变化而改变。按总规模和按流通规模研究的是不同问题，不能只因两个值名称相近就互换。小规模特征本身不保证收益，还可能伴随流动性、拥挤和退市风险。

## 2. 单证券股本与字段

```python
from quantdash import QuantDash

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

inst = qd.instruments.get("600519.SH")
ext = inst["ext"]
print(ext["total_shares"], ext["float_shares"], ext["listing_date"])
# 1250081601.0  1250081601.0  2001-08-27
```

元数据中的股本单位是股，乘以人民币价格得到元，再除1e8才是亿元。行情与元数据分两次取得，应记录各自时点及覆盖，不能把今天股本直接应用于过去价格来重建历史因子。

| 字段 | 定义 | 使用边界 |
| --- | --- | --- |
| total_shares | 总股本，股 | 总市值口径 |
| float_shares | 流通股本，股 | 流通规模口径 |
| tick_size | 最小价格单位 | 不是市值单位 |
| limit_up/limit_down | 当日适用限价 | 不能当永久不变属性 |
| listing_date | 上市日期 | 次新与历史范围校验 |

示例输出中的股数及2001-08-27是历史字段格式记录，不是本文重新查询的当前股本。依赖quantdash、pandas，凭据由QUANTDASH_API_KEY读取。

## 3. 当前全市场合并计算

```python
import pandas as pd

# 1. 全 A 实时价
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)[["symbol", "last_price", "ext.name"]]

# 2. 批量股本（SDK 自动分批，默认每批 200）
insts = qd.instruments.batch(q["symbol"].tolist(), show_progress=True)
shares = pd.DataFrame([
    {"symbol": i["symbol"],
     "total_shares": i.get("ext", {}).get("total_shares"),
     "float_shares": i.get("ext", {}).get("float_shares")}
    for i in insts
])

# 3. 合并并计算市值（单位：亿元）
m = q.merge(shares, on="symbol", how="inner", validate="one_to_one").dropna(subset=["total_shares"])
m = m[(m["last_price"] > 0) & (m["total_shares"] > 0)].copy()
m["total_mktcap"] = m["last_price"] * m["total_shares"] / 1e8
m["float_mktcap"] = m["last_price"] * m["float_shares"] / 1e8

print(m[["symbol", "ext.name", "last_price", "total_mktcap", "float_mktcap"]].head())
```

内连接只留下双方都有的代码，不证明查询全量成功；被丢弃的对象应有缺项记录。代码检查合并唯一性，对价格与总股本作有效性过滤；流通股本若缺失，不用总股本冒充。

市值为0可能来自错误报价或无效股本，不能让它进入“小市值”排序。盘中last_price也有更新时间与市场状态，缺失、停牌和未开盘记录需要明确处理。不同数据源可比较时，还应核对自由流通与流通股本的具体定义。

## 4. 分层函数与未知值

```python
def tier(cap):
    if pd.isna(cap):
        return "数据不足"
    if cap >= 1000:   # ≥ 1000 亿
        return "大盘"
    if cap >= 100:    # 100~1000 亿
        return "中盘"
    return "小盘"      # < 100 亿

m["tier"] = m["float_mktcap"].apply(tier)
print(m["tier"].value_counts())
```

1000亿、100亿是示例分层边界，不是通用大中小盘标准。缺失值要标成数据不足，不能因比较都为False就默认落入小盘。

## 5. 候选过滤与流动性

```python
# 结合成交额（需在 quotes 里保留 amount 字段）
q2 = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
q2 = q2.merge(shares, on="symbol", how="inner", validate="one_to_one").dropna(subset=["float_shares"])
q2["float_mktcap"] = q2["last_price"] * q2["float_shares"] / 1e8

small = q2[
    (q2["float_mktcap"] >= 20)          # 流通市值 ≥ 20 亿，避免过度微盘
    & (q2["float_mktcap"] <= 50)        # ≤ 50 亿，聚焦小盘
    & (q2["amount"] > 1e8)              # 流动性
    & (~q2["ext.name"].str.contains("ST", na=False))  # 剔除 ST
].sort_values("float_mktcap")

print(f"小市值候选: {len(small)} 只")
print(small[["symbol", "ext.name", "last_price", "float_mktcap", "amount"]].head(20))
```

20亿到50亿元、成交额超过1亿元和名称不含ST，只是一组教学筛选。名称是风险状态的近似，不覆盖所有风险警示；上市时长过滤也没有在这段直接实现，若需要，应把listing_date加入元数据并按当前日期检查。

当前池只覆盖现在仍在市的证券，不能用它直接评价过去的小市值策略；历史股本、历史ST状态、退市缺失和成交限制都可能影响结果。价格前复权也不能补齐这些横截面缺口。

## 6. 等权表示候选

```python
topN = small.head(20).copy()
topN["weight"] = 1 / len(topN) if len(topN) else float("nan")
print(topN[["symbol", "ext.name", "float_mktcap", "weight"]].to_string(index=False))
```

等权只是把候选的形式权重相加为1，并没有考虑波动、容量或实际持仓。若没有候选，不进行1/0除法；实际少于20只时也不能假装已经有20只。

定期扫描与再平衡是另一个有交易含义的流程，需独立定义何时取得信息、何时成交、如何处理买不到与卖不出。这里没有模拟订单、重新平衡账户或给出组合收益。

| 接入方式 | 股本与市值需核对什么 |
| --- | --- |
| 聚合工具 | 每个端点字段、单位与更新日期 |
| Tushare等接口 | 所用基础属性、权限和时点 |
| QuantDash示例 | instruments.ext映射与快照价格时间 |

比较的是具体字段合同与成功覆盖，不以免费或商业标签推断稳定性；批量自动分组也仍受实际配额和返回缺项影响。

## 7. FAQ

**Q：1. 股本字段的单位怎样换成亿元？**

**A：** 材料定义为股，乘以人民币价格得到元，再除1e8得到亿元。跨币种时还需确认汇率与计价，不混淆展示单位。

**Q：2. 总市值和流通市值应怎样选择？**

**A：** 研究公司总体规模用总股本口径，流通规模与交易相关特征可用流通股本。二者回答的问题不同，应在规则中写清。

**Q：3. 多久重新计算当前市值？**

**A：** 按策略实际观察时点用价格和有效股本重算。股本相对价格变化少但也会更新，历史市值不能当成当前值。

**Q：4. 全市场股本与价格查询有何权限前提？**

**A：** 需要API Key及相应市场池、批量元数据和行情权限。当前额度与费用查看官方说明，不承诺固定免费规模。

## 8. 小结

价格、股本、代码和时间共同定义一份市值截面。先排除未知被误归类，再区分筛选、分层和实际交易，候选结果才不会被过度解释。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
