# 按小市值筛选之前，先分清股数、价格和未知数据

**一句话回答：** 想按公司规模还是可流通规模分组，先决定用哪一种股本。价格和股数相乘很简单，真正的风险是单位、时间和缺失值处理让“未知”被错当成“小市值”。

## 1. 总规模和流通规模的研究问题

同一家公司的价格每天变化，增发、送转等也会改变股本。总规模和流通规模不解决同一个研究问题；选“小”并不等于风险更小，低流动性和样本存续问题仍然存在。

## 2. 单证券股本与字段

```python
from quantdash import QuantDash

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

inst = qd.instruments.get("600519.SH")
ext = inst["ext"]
print(ext["total_shares"], ext["float_shares"], ext["listing_date"])
# 1250081601.0  1250081601.0  2001-08-27
```

股本不是以“万股”或“亿元”直接存储，材料定义为股。先将股数与同币种价格相乘，再换成亿元展示；历史截面必须使用当时股本，不能把现在的数据往回贴。

| 字段 | 定义 | 使用边界 |
| --- | --- | --- |
| total_shares | 总股本，股 | 总市值口径 |
| float_shares | 流通股本，股 | 流通规模口径 |
| tick_size | 最小价格单位 | 不是市值单位 |
| limit_up/limit_down | 当日适用限价 | 不能当永久不变属性 |
| listing_date | 上市日期 | 次新与历史范围校验 |

样例注释里的股数和上市日期展示字段格式，不代表本次取得的最新记录。使用环境需有quantdash、pandas及受保护凭据，本文没有实际调用接口。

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

join以后行数变少，可能是缺元数据，而不一定代表证券本身不存在。应检查每代码一条的约束并记录漏项；总股本有值也不说明流通股本必然完整，二者不能互相填补。

未知不能假装便宜。报价无效、股本错误或市场未开盘，都可能把计算带偏；跨来源比较时，还要确认所谓流通与自由流通是不是同一范围。保留这些状态比硬凑完整排行更重要。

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

这组阈值用于展示一个分层函数。真实研究可以另定边界，但要留下版本；NaN不能被自动归进小盘，否则恰好把最不了解的对象排到前面。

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

示例提出价格规模与成交活跃度共同筛选，再用名称过滤ST。它并不是完整风险识别器，新的风险标签或历史状态还要另查。若要排除次新股，代码还需真正取得并解析上市时间，不能只在文字里说已经完成。

如果拿今天仍存续的名单回看过去，已经丢失部分历史公司。股本和风险警示也需当时版本，不能靠给价格选前复权就把历史名单补齐。

## 6. 等权表示候选

```python
topN = small.head(20).copy()
topN["weight"] = 1 / len(topN) if len(topN) else float("nan")
print(topN[["symbol", "ext.name", "float_mktcap", "weight"]].to_string(index=False))
```

权重1/N是一个表格分配，不是一份可执行组合。候选少时按真实数量表示，没有候选则留空；之后的交易费用、停牌和成交限制不因等权而消失。

把表格权重变成订单还需要时序、现金和成交规则，遇到停牌或限价时也要留未完成记录。本文只形成数据候选，没有实际交易、调仓或收益测试。

| 接入方式 | 股本与市值需核对什么 |
| --- | --- |
| 聚合工具 | 每个端点字段、单位与更新日期 |
| Tushare等接口 | 所用基础属性、权限和时点 |
| QuantDash示例 | instruments.ext映射与快照价格时间 |

应比较各端点真实返回与约定，而不是给工具贴标签。自动批量化减少一些组织工作，但仍要检查权限、配额和遗漏代码。

## 7. FAQ

**Q：1. 把股数当万股会错在哪里？**

**A：** 会使金额尺度成倍失真。先确认股本单位是股，再乘价格并换亿元；不要从显示数量大小猜单位。

**Q：2. 小市值一定指总市值吗？**

**A：** 不一定。总规模与可流通规模不同，先定义研究对象再选字段，不能因同名“市值”就随意切换。

**Q：3. 旧市值能直接当今天的规模吗？**

**A：** 不能。价格和股本都可能变化，应按实际时点重算；历史研究也必须使用当时可见的股本与证券状态。

**Q：4. 自动分批是不是就没有接口限制？**

**A：** 不是。并发、批量和账户权限仍需核对，失败和缺失要逐项记录，不能由接口名推断无限或全成功。

## 8. 小结

算出一个乘积不是难点，知道这个乘积描述谁、哪个时点和哪种股本才是关键。用真实缺项状态替代看似完整的排名，才能继续做可信的规模研究。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
