# 历史美股价格配当前股本会算错：时点市值需要当时份数

**一句话回答：** 历史市值必须用同一证券、同一价格口径下的当时股本；当前元数据不能直接复制到三年前。

## 1. 数据摆在一起不代表时间相容

历史日K旁边显示一份当前基础信息，界面布局很容易让程序员顺手合并。若当前股本已变化，拿它乘三年前价格，得到的只是一个混合时点数字。即便代码类型正确、结果有小数，也没有形成历史市值。

至少要分开历史价格、当前展示信息、历史时点份数三层。当前信息可以帮助辨认用户正在查看什么，但不自动参与历史计算。股本资料需要证券身份、有效区间和获知时间，不能由价格跳变倒推。

## 2. 接口提供价格，不代替时点资料

下面使用QuantDash日线get取显式不复权价格，真实执行前需配置密钥与相应历史权限。请求参数可表达范围，不保证整个区间或所有历史证券均有数据。

```python
import os
from quantdash import QuantDash

def read_price(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    return qd.klines.get(symbol, period="1d", start_time=start_ms,
        end_time=end_ms, adjust="none", count=1000, to_dataframe=True)
# 历史股本不在这里填入；由独立时点资料按证券身份和有效区间核实。
```

所读Instrument扩展可能含当前total_shares等字段，但没有为这项分析提供完整历史股本时间线。字段存在也不证明每次响应返回，更不能因字段名像股本就按历史日期前向填充。本文只把历史价格接入，股份资料从独立已核实输入取得。

## 3. 生效时间和获知时间同时检查

|证据|需要匹配|
|---|---|
|价格|证券、市场日期、币种、复权|
|份数|对应证券与有效起止|
|known_at|研究时点是否已经可知|
|资料身份|来源、版本和核查记录|
|输出|金额币种及未知状态|

一份资料可能描述早期有效状态，却在更晚才被研究者取得。做事后整理和模拟当时可知是两种用途，后者应限制known_at。日期精度不足时不要装成毫秒精度；需日内判断则增加明确时区和时刻合同。

## 4. 完整的两期合成例子

```python
from decimal import Decimal

def historical_cap(price, shares_records, knowledge_cutoff):
    day = price["day"]
    matches = [r for r in shares_records if r["symbol"] == price["symbol"]
       and r["effective_from"] <= day < r["effective_to"]
       and r["known_at"] <= knowledge_cutoff]
    if not matches:
        return {"day":day, "status":"historical_shares_unknown", "market_cap":None}
    if len(matches) != 1:
        raise ValueError("overlapping_share_records")
    r = matches[0]
    if r["currency"] != price["currency"]:
        raise ValueError("currency_mismatch")
    p, n = Decimal(str(price["close"])), Decimal(str(r["shares"]))
    if not p.is_finite() or not n.is_finite() or p <= 0 or n <= 0:
        raise ValueError("invalid_price_or_shares")
    return {"day":day, "status":"external_contract_matched", "market_cap":str(p*n),
            "currency":price["currency"], "share_evidence":r["evidence_id"]}

# 虚构证券的两期份数；不是实际拆股、股本或市值。
old = dict(symbol="TEST.US",day="2023-12-18",close=100,currency="USD")
new = dict(symbol="TEST.US",day="2026-12-18",close=50,currency="USD")
current = dict(symbol="TEST.US",shares=200,effective_from="2026-12-18",
               effective_to="2027-01-01",known_at="2026-12-18",currency="USD",evidence_id="example-new")
past = dict(symbol="TEST.US",shares=100,effective_from="2023-01-01",
            effective_to="2024-01-01",known_at="2023-12-18",currency="USD",evidence_id="example-old")
assert historical_cap(old,[current],"2023-12-18")["market_cap"] is None
assert historical_cap(old,[past,current],"2023-12-18")["market_cap"] == "10000"
assert historical_cap(new,[past,current],"2026-12-18")["market_cap"] == "10000"
print(historical_cap(old,[current],"2023-12-18"))
```

两期价格与股数全为虚构材料，展示“份数变了但市值可以相同”的计算结构，不代表实际公司行为。只有当前份数时，早期市值为空；补入合适的历史资料才可计算。候选区间重叠直接失败，防止随意选一条。调用方还需核实币种、份数定义和证券沿革，函数不能验证外部资料真伪。

## 5. 不把估值空白修补成确定结论

缺早期份数时，保留历史价格和“历史份数未知”状态。不能将今天股本倒灌，也不能用当前市值除历史价格来制造“当时股本”。不同复权价格与股数混用会改变经济含义，必须一致选择。

本文不支持完整历史估值、退市覆盖或股本服务的承诺，更不是证券估值建议。市值只是价格与对应份数的观察乘积，不能替代价值判断。保留证据区间和缺项，能让后续补资料形成明确修订，而不是让错误数字一直流入分析。

## 6. FAQ

**Q：1. 有total_shares字段为什么还不能算过去？**

**A：** 字段的当前值不是历史时间线，需要当时有效且符合研究知识截止的独立记录。

**Q：2. 复权价格能消除股本变化吗？**

**A：** 不能直接当作历史市值解决方案，调整价格与份数定义必须一起核实。

**Q：3. 缺历史资料时报告怎样写？**

**A：** 价格照常展示，历史市值留空并列出缺少的份数区间，不用当前数据代替。

## 7. 小结

价格有日期，份数也必须有日期。让当前展示信息与历史计算分开，缺证空白才不会被看似精确的数字掩盖。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
