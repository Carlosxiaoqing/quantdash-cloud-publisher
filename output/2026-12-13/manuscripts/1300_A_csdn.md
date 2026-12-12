# Python做收盘排行：全A成交额Top10与涨跌停候选核对

**一句话回答：**收盘统计可以复用一份CN_Stock快照：按amount排序得到成交额榜，按涨跌幅得到粗略候选，再用同交易日的limit_up/limit_down核对。统一9.8%门槛只适合近似筛查，不能代替全市场精确涨跌停名单。

## 1. 先确定快照日期与单位

收盘后发送请求，不自动说明返回数据已经完成当日结算。缓存、非交易日或数据更新延迟都可能让最后价格仍属于其他时点。先核对trade_date、trade_time等实际字段含义，再确认它是否对应完整收盘，不把电脑接收时间当行情时间。

| 字段 | 本文使用方式 |
| --- | --- |
| amount | 元；除1e8显示亿元 |
| ext.change_pct | 比例；乘100得到百分数 |
| last_price | 最新价格，不未经确认直接叫正式收盘价 |
| symbol | 唯一代码，简称ext.name只展示 |

历史演示曾有约5500多只返回，不是固定覆盖数量，也没有本次几秒完成的实测。标的池范围、账号权限和可读数量应单独核验。

## 2. 一份快照同时生成排行与近似候选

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

成交额榜先按原始金额排序，显示时再舍入；缺失成交额或不合法价格进入audit，不能混入排名。涨跌幅缺失的标的不会进入阈值候选，仍应单独审计，不能把它等同为没有涨跌。代码只确认日期一致，尚不负责交易日历和供应方完成时点判断。

## 3. 精确价格核对与抽查范围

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

±9.8%不是普适涨跌停线。常见规则中主板、风险警示、创业板科创板等比例不同，上市初期和其他特殊状态还可能不适用通常限制；具体以该交易日规则和元数据为准，不把历史10%/5%/20%直接写成永久规则。

只核对上涨候选前5只、下跌候选前5只，是帮助检查口径的抽样。要得到完整精确名单，不能先用9.8过滤掉低比例限制股票，应覆盖整个目标股票集合，再结合已验证的同日限制价与交易状态。缺失或0限制价记未知，不直接解释为没有涨跌幅限制。

## 4. 相等、触及和封板不是同一件事

示例用绝对容差1e-6比较价格，关闭相对容差，避免价格越高允许误差越大。实际系统更适合依据确认的报价精度或最小价位转为整数比较，不能随意扩大容差制造命中。

last_price等于限制价，只能说明该观察价格处在限制价，不能证明存在买一封单、全天未开板或下一笔可成交。若研究封板，需要盘口与时间路径，不仅是一个收盘后快照。金额排名与限制价名单也不构成买卖建议。

## 5. 常见问题（FAQ）

**Q：1. 一次应该返回多少股票？**

**A：** CN_Stock按服务契约返回账号当前可读范围，约5500只是历史规模示例。是否全覆盖、是否需要分页或分批，以真实接口约定与同日权威清单核对；ETF使用独立CN_ETF范围。

**Q：2. 怎样精确区分涨停、跌停和风险警示规则？**

**A：** 核对同交易日标的状态、limit_up/limit_down及最新价，必要时确认最小价位与无通常限制的情形。不能把统一涨幅阈值当规则识别，也不能凭限制价猜股票所有分类。

**Q：3. 全市场接口有固定套餐门槛吗？**

**A：** 标的池、快照与元数据访问能力及额度以当前账号授权和官方说明为准。本文不沿用历史套餐名、固定免费数量或升级建议。

## 6. 小结

一份经核对的快照可以支持多个收盘统计，但每个输出都应标明范围与精度。把金额单位、日期、近似候选和精确抽查分开，才能避免用少量验证给整张全市场名单盖章。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
