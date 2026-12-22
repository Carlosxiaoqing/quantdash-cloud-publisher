# 港股几块、美股几百，为什么不能按一个价格门槛筛？

**一句话回答：** 价格数字不同不说明哪只更便宜；先说明币种和比较份数，缺少换算证据就保持不可比。

## 1. “价格低”可能只是少写了单位

报表上某只显示5，另一只100，直觉会认为前者更容易买。可这两个数可能分别是港币与美元，还可能想比较不同份数。省掉单位以后，数字之间的大小关系并没有回答真实预算问题。

我会让原币每股价一直留在表里，另开一列写明确股数下的资金币种金额。这样使用者知道换算改变了什么，没有改变什么。预算更小也不是估值更低，更不是一项选股结论。

## 2. 先收集观察，再核对外部合同

下面是QuantDash快照的读取框架，示例代码与市场只说明请求形态，没有实际访问行情或读取真实账户。密钥通过环境提供。返回的事件时间应该保留，不能换成本地生成报告的时间。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["00700.HK", "AAPL.US"])
for r in rows:
    print(r["symbol"], r["region"], r["timestamp"], r["last_price"])
# 报价币种、预算币种、份数和汇率另由已核实的本地合同绑定。
```

接口区域字段能帮助定位市场，但不能替你确定货币、外汇时点或交易份数。用户给定的数量也不等于经纪商允许的每手规则。把这些外部资料单独保存，缺了哪项就指出哪项，别让一个默认值把整行变成“已核实”。

## 3. 可比之前至少回答四个问题

|问题|需要明确的内容|
|---|---|
|比较什么|一股原价还是假设份数预算|
|原币是什么|独立核实的报价币种|
|往哪换|目标币种/源币种的方向|
|何时可用|报价与汇率观察时点及容许差|

如果外汇资料只有一个裸数字，缺from和to，就不应该推断方向。若价格来自昨天收盘，汇率来自今天盘中，也需说明这是混合时点估算，不能装作同步市场比较。这里不统一承诺某种延迟。

## 4. 用人工输入看见拒绝路径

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

例子展示USD换HKD与HKD直接估算，以及没有汇率和方向不符的两种拒绝。金额只属于合成材料，quantity不代表真实交易规则。函数保留时点字段前提，但时效阈值仍需调用方核查；它不是自动资料核验器。

## 5. 不要让未知变成一条“低价”记录

一项换算失败时，预算留空，原币价格和原因继续可见。填0会让缺资料的证券看起来价格最低，直接删除又会隐藏覆盖缺口。报告应分别显示可换算数和不可换算数，并保留所有输入身份。

即便每项都能换算，份数、费用、流动性和账户条件仍不相同。本文不支持把股票行情当外汇或手数服务，也没有运行真实预算或排名。研究表可以解决单位表达问题，却不能仅凭金额大小回答交易与价值判断。

## 6. FAQ

**Q：1. 都换成同币种以后就完全可比了吗？**

**A：** 只统一了货币量纲，还需要份数、观察时间、证券属性及研究目的相容。

**Q：2. 为什么不拿region当币种？**

**A：** 区域标签不是货币合同，具体证券的报价币种需要另核实。

**Q：3. 缺资料也想做图怎么办？**

**A：** 在图上保留未知或单列不可比项，不用0代替，也不把它放入有序排名。

## 7. 小结

一个有单位、有时点、能拒绝缺证的预算列，比跨币种数字组成的漂亮排名更有解释力。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
