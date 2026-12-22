# 跨市场价格筛选先定单位：原价、假设份数与预算币种分开

**一句话回答：** 先定义比较一股价格还是指定份数预算，再确认币种、汇率方向和时点；跨币种原价不能直接使用同一数值阈值。

## 1. 一个小于10的条件没有完整含义

5港币与100美元都是合法的价格观察，但直接筛“价格小于10”只比较数字，没有解释经济单位。若目的是预算，还要加上份数；如果用一手，又需要独立规则。不同目标应产生不同列，不该共用一个名为price的计算结果。

本文将原币每股价保留，另外计算明确份数下的预算币种金额。即便转换后可并排，也不把金额低称为估值便宜，更不据此输出股票选择建议。定义和证据先于排序，避免程序把单位错误包装成名单。

## 2. 价格观察不携带全部预算资料

QuantDash快照提供symbol、region、timestamp和last_price等字段。下面获取两个市场的候选输入，不在本任务执行真实查询；需配置quantdash、环境密钥与权限。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["00700.HK", "AAPL.US"])
for r in rows:
    print(r["symbol"], r["region"], r["timestamp"], r["last_price"])
# 报价币种、预算币种、份数和汇率另由已核实的本地合同绑定。
```

region不是货币代码，不能根据区域自行填报价币种、外汇或每手份数。它们应来自分别核实的证券资料与研究配置。报价时间也要保留，不能用今天的汇率给很早的价格换算后称为同一时点预算。

## 3. 给每一步写上单位

|步骤|单位|依赖|
|---|---|---|
|原价|源币种/股|价格观察与币种证据|
|份数金额|源币种|明确股数|
|换算率|目标币种/源币种|方向、来源与时点|
|预算观察量|目标币种|前述条件全部相容|

研究份数不是官方手数，不能把quantity=1000解释为该证券可交易一手。汇率记录应保存from、to、rate及观察时刻，发现方向不符直接拒绝，不自动求逆数来掩盖输入问题。业务若允许逆向换算，应有单独规则和价差处理。

## 4. 完整的预算门禁例子

```python
from decimal import Decimal

def budget_estimate(price, quantity, source_currency, target_currency, fx):
    if type(quantity) is not int or quantity <= 0 or not source_currency or not target_currency:
        return {"status":"input_unknown", "amount":None}
    p = Decimal(str(price))
    if not p.is_finite() or p <= 0:
        raise ValueError("invalid_price")
    rate = Decimal("1")
    if source_currency != target_currency:
        if fx is None:
            return {"status":"fx_missing", "amount":None}
        if (fx.get("from"),fx.get("to")) != (source_currency,target_currency):
            return {"status":"fx_direction_mismatch", "amount":None}
        if not fx.get("observed_at"):
            return {"status":"fx_time_unknown", "amount":None}
        rate = Decimal(str(fx["rate"]))
        if not rate.is_finite() or rate <= 0:
            raise ValueError("invalid_fx")
    return {"status":"illustrative_budget", "amount":str(p*quantity*rate),
            "currency":target_currency, "quantity":quantity,
            "fx_unit":target_currency+"/"+source_currency, "fees_included":False}

# 合成人工汇率，不代表现价；份数是研究配置，不是每手规则。
fx = {"from":"USD","to":"HKD","rate":7.8,"observed_at":"example"}
a = budget_estimate(100,1,"USD","HKD",fx)
b = budget_estimate(5,1000,"HKD","HKD",None)
c = budget_estimate(100,1,"USD","HKD",None)
d = budget_estimate(100,1,"USD","HKD",{**fx,"from":"HKD","to":"USD"})
assert a["amount"] == "780.0" and b["amount"] == "5000"
assert c["status"] == "fx_missing" and d["status"] == "fx_direction_mismatch"
print(a,b,c,d)
```

人工USD/HKD汇率和两组份数用于展示单位传播。缺汇率不输出金额，方向反写也不计算；同币种只需数量与价格合同。示例记录了汇率时点，但没有自动验证其与报价的最大允许时差，这一政策应在调用前核查并版本化。没有费用或真实可交易金额。

## 5. 并排展示比伪造排名更合适

报表保留原币价、证券代码、价格时间、份数、预算币种、汇率资料与计算状态。无法换算的项仍可列出原价，预算栏留空，不用0让它排到最便宜一端。不同份数的预算也不能直接解释成单股相对价格。

本地算法不支持声称股票端点提供外汇、每手规则或交易费用。市场时段、价格陈旧程度和证券类型仍需独立核实。这里没有真实筛股结果、费用测试或买卖建议，只有一个不让单位缺失继续流入分析的结构。

## 6. FAQ

**Q：1. 把所有价格转成人民币就能选出便宜股票吗？**

**A：** 不能。货币换算只统一计量，不能证明估值便宜、风险相同或值得投资。

**Q：2. 方向反了为什么不自动取倒数？**

**A：** 会掩盖资料合同错误，还可能涉及报价侧与价差；本文要求显式修正规则后再算。

**Q：3. 缺汇率的记录该删吗？**

**A：** 可以保留原币观察及缺项状态，依赖可比预算的统计单独排除它。

## 7. 小结

先确定比较对象，再让币种、份数和时点随数值同行。缺证不排名，换算也不承担投资结论。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
