# 收盘后的全A涨跌停名单，为什么不能只筛涨幅9.8%？

**一句话回答：**因为涨幅限制因交易日规则和标的状态而异，统一9.8%会漏掉或混入不同类型股票。成交额排行可先用同一份快照完成，限制价名单则要结合完整股票范围、同日元数据与时点核验。

## 1. 先区分两张表要回答的问题

成交额排行只问目标时点哪些股票成交额更高；涨跌停名单还问价格是否符合该股票当日的限制规则。前者排序即可，后者不能用所有股票共享一个百分比来替代规则。

常见历史口径包括主板约10%、部分风险警示股票约5%、创业板科创板约20%，但规则会调整，也有上市初期等特殊情形。今天的判断应回到当日元数据，而不是把这些经验数写成永远有效的分类器。

## 2. 用同一份输入，避免比较不同时间的快照

```bash
python -m pip install quantdash pandas numpy
# 安全环境提供QUANTDASH_API_KEY，不显示真实凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import math
qd = QuantDash()

def date_label(value):
    text = str(value)
    if len(text) == 8 and text.isdigit():
        return pd.to_datetime(text, format="%Y%m%d").normalize()
    return pd.Timestamp(text).normalize()

def close_snapshot(target_day):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    required = ["symbol","ext.name","last_price","amount","ext.change_pct","trade_date"]
    if q is None or q.empty or not set(required).issubset(q.columns):
        raise ValueError("快照为空或缺少必要字段，需核对账号与接口契约")
    q = q.copy()
    if q["symbol"].isna().any() or q["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    q["trade_date"] = q["trade_date"].map(date_label)
    target = date_label(target_day)
    if not q["trade_date"].eq(target).all():
        raise ValueError("快照交易日与目标不一致，不当成当日收盘数据")
    for name in ["last_price","amount","ext.change_pct"]:
        q[name] = pd.to_numeric(q[name], errors="coerce")
    valid = np.isfinite(q["last_price"]) & (q["last_price"] > 0) & np.isfinite(q["amount"]) & (q["amount"] >= 0)
    audit = q.loc[~valid].copy()
    q = q.loc[valid].copy()
    q["chg_pct"] = q["ext.change_pct"]*100
    top = q.sort_values(["amount","symbol"], ascending=[False,True]).head(10).copy()
    top["成交额亿"] = top["amount"]/1e8
    up = q.loc[q["chg_pct"] >= 9.8].copy()
    down = q.loc[q["chg_pct"] <= -9.8].copy()
    return q, top, up, down, audit

# 目标日须已收盘并完成供应方更新；日期匹配本身不能证明时点已结算。
# q, top, up, down, audit = close_snapshot("2026-12-11")
# print(top[["symbol","ext.name","成交额亿","last_price"]].round(2))
# print("近似上涨候选",len(up),"近似下跌候选",len(down))
```

amount按元读取，亿元只是显示单位；ext.change_pct按输入契约是比例，因此0.098对应9.8%。若数据接口改过单位，必须先核对契约，不能靠数值大小猜。Top10使用未舍入金额，避免显示精度改变排序。

快照刚刚返回，也可能是陈旧数据。日期一致只是第一项检查，还需要确认trade_time与供应方收盘更新规则。假日或盘后未完成更新时，不应直接把last_price命名为当天正式收盘。

## 3. 用限制价做小样本对照，别扩大成全量结论

```python
def limit_check(symbol, last_price):
    ins = qd.instruments.get(symbol)
    ext = ins.get("ext", {})
    out = {"symbol":symbol,"name":ins.get("name"),"last_price":last_price}
    for field in ["limit_up","limit_down"]:
        value = ext.get(field)
        try:
            limit = float(value)
            valid = math.isfinite(limit) and limit > 0 and math.isfinite(float(last_price))
        except (TypeError,ValueError):
            valid = False
        out[field] = limit if valid else None
        out[field+"_matched"] = math.isclose(float(last_price),limit,rel_tol=0,abs_tol=1e-6) if valid else None
    return out

# 小范围核对，不把这10只以内的抽查称为全市场精确名单。
# candidates = pd.concat([up.head(5),down.head(5)]).drop_duplicates("symbol")
# checks = [limit_check(row["symbol"],row["last_price"]) for _,row in candidates.iterrows()]
# print(pd.DataFrame(checks))
```

抽查从两个近似候选集合各取前5，只验证这些股票的限制价格关系。它无法找回第一轮已被漏掉的低比例限制股票，所以不能据此宣布全A精确名单已经完成。完整版本应对目标集合全覆盖读取并匹配元数据，同时记录失败与未知。

| 看见的结果 | 可得出的有限含义 |
| --- | --- |
| 涨幅≥9.8% | 进入本例近似上涨候选 |
| last等于有效limit_up | 当前观察在涨停价 |
| 限制价缺失或为0 | 需核对契约/状态，暂不分类 |
| 价格日期与元数据时点不同 | 不能直接作精确对照 |
| 当前价在限制价 | 不证明全天封住或可立即成交 |

## 4. “全市场一次返回”仍有数据范围边界

CN_Stock减少逐只行情轮询，但一次调用不等于覆盖和完整性已经验证。历史约5500多只是规模记录，账号、市场定义和上市变化都可能影响返回。缺代码、重复代码、金额异常或涨跌幅缺失，都应保留审计记录。

这里的容差是显式的1e-6，实际应用需要与报价精度匹配。若要检查封单，得增加盘口与连续观察；若要分析未来收益，则需要另一套持有、成本与风险研究。不要让一张复盘名单承担它没有回答的问题。

## 5. 常见问题（FAQ）

**Q：1. 所谓全A应该有多少条？**

**A：** 取决于日期、板块范围、账号与服务覆盖。约5500是历史量级，不能据此验收当前全覆盖；先同权威名单比较代码集合，再谈完整率，ETF也应另取CN_ETF。

**Q：2. 风险警示和不同板块要自己写死百分比吗？**

**A：** 优先用同日有效限制价和标的状态，规则解释按当时交易所规定核对。固定百分比只能做可见局限的粗筛，不能作为未来所有日期的精确标准。

**Q：3. 是不是拿到Key就能无限拉全市场？**

**A：** 不是。可用范围、频率与额度以当前账号授权和官方说明为准，不在这里承诺免费数量、特定套餐或无限调用能力。

## 6. 小结

先让统计对象、时点和误差范围可见，再讨论结果。金额榜与限制价核对可以共享输入，却不能共享一个“已经准确”的标签；保留未确认项，往往比一张看起来齐全的名单更便于复盘。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
