# 港股每股价与一手金额分开显示：手数规则不能沿用默认值

**一句话回答：** 一手金额等于每股价格乘已核实的每手股数；不同证券的份数不能由市场名称或A股习惯默认填入。

## 1. 价格相同，预算可能完全不同

两个虚构证券都报5，一个每手100股，另一个每手1000股。前者不含费用的观察金额是500，后者是5000。如果报表只显示“价格5”，或把全部证券套同一手数，用户看到的预算含义会变。

一手是交易规则中的单位，每股价格是行情中的单位。规则可能按证券、日期或场景变化，不能用成交量列的单位反推。本文仅制作本地估算表，不涉及下单或判断账户资金是否可交易。真实交易还需要向经纪商确认权限、费用和当前规则。

## 2. 价格接口只承担价格证据

QuantDash快照返回完整symbol、毫秒timestamp与last_price等字段，下面展示两个市场的候选查询。它没有为本文提供已经核实的每手规则字段。安装quantdash、配置环境密钥后，仍要实际确认账户能否读到对应行情。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
quotes = qd.quotes.get(symbols=["00700.HK", "600000.SH"])
for q in quotes:
    print(q["symbol"], q["timestamp"], q["last_price"])
# 每手股数与报价币种另由核实资料绑定，不从region或volume推断。
```

region是区域标签，不等于完整币种或交易规则。报价币种、每手份数、生效日期和资料出处另行核实，按完整symbol绑定。不能因为代码以.HK结束就把所有其他字段也一并填好，更不能从数量数组里的一个数判断一手是多少。

## 3. 一张估算表应显示哪些单位

|列|说明|
|---|---|
|price_per_share|接口价格观察，带原时间|
|shares_per_lot|外部规则的份数|
|currency|经核实的报价币种|
|estimate|两者相乘，不含费用|
|rule_effective_date|规则适用日期|
|status|规则不足时不输出金额|

还应保存资料何时取得，以及实际观察时点是否在规则有效范围内。函数看到一个日期字符串并不等于已经验证适用性；在调用前由资料管理层完成日期与证券身份核对。金额估计不能替代券商委托页面。

## 4. 完整的合成估算例子

```python
from decimal import Decimal

def lot_value(quote, rule):
    if rule is None or rule.get("shares_per_lot") is None:
        return {"symbol":quote["symbol"], "status":"rule_unknown", "estimate":None}
    if rule.get("symbol") != quote["symbol"]:
        raise ValueError("rule_symbol_mismatch")
    if not rule.get("currency") or not rule.get("effective_date"):
        return {"symbol":quote["symbol"], "status":"rule_unknown", "estimate":None}
    n = rule["shares_per_lot"]
    p = Decimal(str(quote["last_price"]))
    if type(n) is not int or n <= 0 or not p.is_finite() or p <= 0:
        raise ValueError("invalid_lot_or_price")
    return {"symbol":quote["symbol"], "status":"illustrative_estimate",
            "price_per_share":str(p), "shares_per_lot":n, "estimate":str(p*n),
            "currency":rule["currency"], "quote_timestamp":quote["timestamp"],
            "rule_effective_date":rule["effective_date"], "fees_included":False}

# 两个虚构证券与份数，仅用于解释单位；不是任何市场通用手数。
qh = dict(symbol="TEST.HK", timestamp=1000, last_price=5)
qc = dict(symbol="TEST.SH", timestamp=1000, last_price=5)
rh = dict(symbol="TEST.HK", shares_per_lot=1000, currency="HKD", effective_date="example")
rc = dict(symbol="TEST.SH", shares_per_lot=100, currency="CNY", effective_date="example")
assert lot_value(qh,rh)["estimate"] == "5000"
assert lot_value(qc,rc)["estimate"] == "500"
assert lot_value(qh,None)["estimate"] is None
print(lot_value(qh,rh), lot_value(qc,rc))
```

两个合成输入相同每股价，份数相差十倍，结果也相差十倍。缺手数时estimate为None，没有悄悄采用100。Decimal用于本地数值计算，不恢复行情解析前精度。例子没有进行真实取价或模拟下单，示范证券不能映射成真实标的规则。

## 5. 拒绝看起来很精确的缺证金额

规则缺失时保留价格观察、资料缺口和未知状态，其他有规则的证券仍可展示。若变更规则，应形成新版本并保留有效日期，不能让今天的一手份数覆盖历史预算表。不同币种的估算不能直接排序或相加，除非另有外汇合同。

这里不支持用股票接口推导每手规则、最小委托单位、碎股安排或交易费用。即使金额已算出，也不代表有相应持仓、账户权限或资金，更不意味着订单可以成交。研究表的职责是清楚表达单位和证据，而不是给出未经核实的交易可行性结论。

## 6. FAQ

**Q：1. 所有港股都能按1000股一手吗？**

**A：** 不能。本例1000只是合成规则，实际需逐证券和日期核实。

**Q：2. 一手估算包含佣金吗？**

**A：** 示例不包含任何费用，输出明确标记；真实费用也不能从行情价格推导。

**Q：3. 规则缺了还能显示每股价吗？**

**A：** 可以，但价格与一手金额分列，后者留空并说明待核实。

## 7. 小结

每股价格、每手份数和报价币种各有来源。缺少其中一项时保留未知，才能防止默认值把跨市场预算表写错。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
