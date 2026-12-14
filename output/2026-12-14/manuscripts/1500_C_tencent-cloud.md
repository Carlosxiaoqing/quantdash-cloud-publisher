# 原始行情与除权因子分开存：前复权重建和按日期对账

**一句话回答：** 保存不复权OHLC与单次除权事件因子，再按指定锚点计算派生复权价，有助于重建研究输入。关键不仅是一个连乘公式，还包括因子有效范围、数据版本与按日期对账；不能保证任何供应商、任何时间都零误差，也不能假定原始价永不更正。

## 1. 为什么前复权历史会变化

前复权把较早价格调整到选定较新锚点的口径。新增分红送转事件后，如果锚点随取数时点更新，以前某日的前复权值也可能改变。这不等于历史成交被改写，而是派生价格的参考基础变化。

仅保存一列未注明锚点的复权close，日后很难解释差异；每次覆盖重拉又会丢掉之前研究所见的数据。将原始行情、事件因子、取得时间和修正版本分开保存，才能追踪是锚点变化、事件补录还是行情纠错。

## 2. 获取原始价与事件因子

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

symbol = "600519.SH"
raw = qd.klines.get(symbol, period="1d", count=400, adjust="none",
                    to_dataframe=True).sort_values("trade_date").reset_index(drop=True)
ef = qd.klines.ex_factors([symbol], to_dataframe=True).sort_values("trade_date")

print(ef[["trade_date", "ex_factor"]].tail(3).to_string(index=False))
```

示例依赖quantdash和pandas，凭据通过QUANTDASH_API_KEY提供。这里使用adjust="none"，事件接口返回单次比率；不能把它与累计复权因子混作一种东西。每次事件的定义、有效日和数据覆盖都须按接口实际口径确认。

| 字段 | 用途 | 核对事项 |
| --- | --- | --- |
| symbol | 证券身份 | 与行情代码完全对应 |
| trade_date | 事件生效日 | 统一日期类型与本地市场日 |
| timestamp | 毫秒时间戳 | 不凭示例数值猜生效日 |
| ex_factor | 单次事件调整比率 | 需为正、有限，不能当累计值 |

例如1.023663可作为事件比率的历史格式例，不代表当前某次分红。缺事件、重复事件或单位理解错误，都会让整个连乘结果失真。

## 3. 指定锚点后重建前复权

```python
raw["td"]= pd.to_datetime(raw["trade_date"])
ex = ef.assign(td=pd.to_datetime(ef["trade_date"]))[["td", "ex_factor"]]

def forward_divisor(t):
    later = ex.loc[ex["td"] > t, "ex_factor"]   # 晚于当日的所有除权事件
    return later.prod() if len(later) else 1.0

raw["divisor"] = raw["td"].apply(forward_divisor)
raw["qfq_close"] = raw["close"] / raw["divisor"]
```

该公式为`P_forward(t)=P_raw(t)/Π factor(e)`，连乘范围满足`e>t`，也就是说事件生效当天不把该事件再除一次。最新事件之后的日期除数为1。这里按返回全部事件到最新锚点演示；若重现历史锚点T，还必须限制`e<=T`，不能把T以后新发生的事件带入当时所见序列。

对OHLC价格列应使用同一除数，volume和amount不按价格公式机械复权。正式处理先校验每个symbol、每个事件日期唯一，因子大于零，行情日期有序；事件很多时逐日apply不是最高效实现，可以在确认公式后再做累计乘积和日期映射优化。

## 4. 比较结果时按键连接，不按行号相减

```python
fwd = qd.klines.get(symbol, period="1d", count=400, adjust="forward",
                      to_dataframe=True)
check = raw[["trade_date", "qfq_close"]].merge(
    fwd[["trade_date", "close"]], on="trade_date", how="outer",
    validate="one_to_one", indicator=True,
)
if not check["_merge"].eq("both").all():
    raise ValueError("原始价与复权价日期不一致，不能按行比较")
diff = (check["close"] - check["qfq_close"]).abs()
relative = diff / check["close"].abs().replace(0, float("nan"))
print("最大绝对误差:", diff.max())
print("最大相对误差(%):", relative.max() * 100)

```

独立请求即使count相同，也可能因时间、缺失或更正返回不同日期。外连接加one_to_one先检查范围和唯一性，再比较同日数值；实际验收还应按报价精度定义绝对与相对容差，不能单纯先round到六位再宣布无损。

历史教学记录在600519.SH的400日样本上曾显示舍入后最大绝对差0.0。它只说明当时样本与口径匹配，不是本次执行记录，也不证明所有数据精确逐位相同。出现差异时应检查锚点、事件覆盖、舍入、数据版本及查询边界，而非立刻认定SDK错误。

## 5. 两类表加上版本和审计信息

| 表 | 核心列 | 建议补充 |
| --- | --- | --- |
| bars_raw | symbol,trade_date,open,high,low,close,volume,amount | 数据源、取数时点、修正版本 |
| ex_factors | symbol,trade_date,ex_factor | 事件版本、有效日、取得时间 |
| adjustment_runs | symbol,anchor_date,规则版本 | 输入版本与输出校验摘要 |

新增交易日可追加，供应商修正历史记录时则需留旧版本再更新，不能把“原始价”误称为永不改变的常量。除权事件也可能补录或更正，不只是在新除权日简单追加。审计依赖保留变更轨迹，而不是永不接受修正。

后复权采用不同锚点与累积方向，可由同一事件体系推导，但仍需确认供应商具体定义，不随意将单次因子乘到所有历史。港美amount缺失或0时，不能用价格式因子生成不存在的成交额，volume也须保留真实单位。

## 6. FAQ

**Q：1. 为什么以前保存的前复权价后来对不上？**

**A：** 可能是新增除权事件使锚点改变，也可能是行情或事件被更正。保存原始价、事件版本和当时锚点，才能分别定位，而不是只反复覆盖结果。

**Q：2. 这里的ex_factor是累计因子吗？**

**A：** 示例使用单次事件比率。重建t到T的前复权价时，对满足t<事件日<=T的单次因子连乘作除数；若拿到累计因子，公式需要依其定义调整。

**Q：3. 行情和事件接口是否受权限限制？**

**A：** 需要API Key及对应历史、事件与批量范围权限。可用额度和费用以官方当前说明为准，不承诺固定免费数量或套餐。

## 7. 小结

可复现性来自原始行情、事件定义、锚点和版本都被保存。公式决定派生价格，对账决定是否匹配，而保留修正历史决定未来能否还原过去的研究输入。零误差是一次测量结果，不能先写成产品承诺。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
