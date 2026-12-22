# ADR与港股每股价格比较：先核份额比例、币种和资料时点

**一句话回答：** 先核实一份ADR代表多少本地股，再按有方向和日期的汇率转换；两个市场的一股价格不能直接相除。

## 1. 同一经济主体不意味着一份对一股

ADR是一种证券表示，一份所对应的本地股数需要独立资料确认。若1份对应多股，直接拿美元报价与港币报价比较，会同时混入份额和币种差异。价格看起来便宜或昂贵，可能只是计量单位不同。

本文只建立经济敞口的观察口径，不讨论两地可否转换、交收安排或执行交易。双市场清单、比例、生效日期和外汇资料都属于外部输入，不能从股票代码名称相似推断，更不能用同名公司当前资料补过去。

## 2. 数据读取与证券关系证明分开

QuantDash日线可作为已授权证券的历史价格候选。先在外部确认两份证券的对应关系，再将两个完整代码送入查询；不由接口响应自动建立双上市映射。下面函数展示参数路径，安装quantdash并配置环境密钥后才具备调用条件。

```python
import os
from quantdash import QuantDash

def fetch_pair(verified_pair, start_ms, end_ms):
    if not verified_pair.get("identity_verified"):
        raise ValueError("external_pair_identity_required")
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    return {role: qd.klines.get(verified_pair[role], period="1d",
            start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True)
            for role in ["adr_symbol", "local_symbol"]}
# verified_pair须来自独立核实资料；本文不提供真实双上市对应关系。
```

period、起止毫秒与adjust="none"显式设置，分别核对真实返回日期。纽约与香港的同一日期字符串也不等于同一观察瞬间，报告应保留各自市场日期和数据时间，不能把时差造成的价格变化解释成份额价差。

## 3. 公式先写单位再写数字

|量|单位|角色|
|---|---|---|
|ADR价格P|USD/ADR|海外报价|
|换算率F|HKD/USD|资金币种转换|
|份额比例N|本地股/ADR|证券单位转换|
|P×F÷N|HKD/本地股|可与本地股价比较的观察量|

汇率方向反过来就要使用相反运算，不能仅把变量命名为rate。比例若有变更，按实际有效日期选择；还应保存何时获知该资料，防止历史研究读取未来才知道的安排。资料日期没有覆盖价格观察时点时，本地门禁应拒绝自动计算。

## 4. 完整的合成换算例子

```python
from decimal import Decimal

def equivalent(adr_price, local_price, contract):
    if contract is None or any(contract.get(k) is None for k in
       ["local_shares_per_adr", "hkd_per_usd", "evidence_date"]):
        return {"status":"unknown", "hkd_per_local_share":None}
    if contract.get("adr_currency") != "USD" or contract.get("local_currency") != "HKD":
        raise ValueError("currency_contract_mismatch")
    p, q, n, fx = [Decimal(str(v)) for v in
        [adr_price, local_price, contract["local_shares_per_adr"], contract["hkd_per_usd"]]]
    if any(not x.is_finite() or x <= 0 for x in [p,q,n,fx]):
        raise ValueError("nonpositive_or_invalid_input")
    converted = p*fx/n
    return {"status":"illustrative_comparison", "hkd_per_local_share":str(converted),
            "local_hkd_per_share":str(q), "relative_difference":str(converted/q-1),
            "ratio_unit":"local_shares/ADR", "fx_unit":"HKD/USD",
            "evidence_date":contract["evidence_date"]}

# 虚构的1份ADR对应8股、汇率8HKD/USD；不是任何真实证券的安排。
c = dict(local_shares_per_adr=8, hkd_per_usd=8, evidence_date="example-only",
         adr_currency="USD", local_currency="HKD")
r = equivalent(200, 100, c)
assert r["hkd_per_local_share"] == "200"
assert equivalent(200,100,{**c,"local_shares_per_adr":None})["status"] == "unknown"
print(r)
```

代码示范1:8如何进入分母，并用缺比例输入验证未知状态。evidence_date保留资料身份，但函数并没有替你核实资料真假或有效范围；调用前应验证两份报价时点和外部合同适用性。结果relative_difference是观察差异，不是可获得的交易收益。

## 5. 输出差异之前列出未覆盖条件

这里不支持从QuantDash股票端点取得ADR比例、外汇或可转换安排的结论，示例也没有执行真实查询。所读客户端没有为这篇分析提供完整双上市身份、外汇或转换权利证明。存储时将价格、比例资料、汇率资料和计算版本分别关联，未知字段保持为空。

即使比例和币种确认，交易时段、税费、托管费用、流动性、限制和信息时点仍可能不同。不能把两条日线计算出的差值称为套利机会，也不能把价格敞口比较当成买卖建议。

## 6. FAQ

**Q：1. 名字相同就能建立ADR对应吗？**

**A：** 不能。需要证券层面的独立身份、份额比例及有效日期证据，简称不是稳定关系键。

**Q：2. 为什么要用不复权价？**

**A：** 它便于说明当前证券单位的价格观察，但仍需与比例和时点一致；不同复权表示不能直接混入同一个换算。

**Q：3. 没有比例时能假设1:1吗？**

**A：** 不能。缺比例就输出未知，避免把单位假设伪装成计算结果。

## 7. 小结

价格比较先通过证券单位和币种两道门。关系、比例、汇率和观察时点都有证据后，才计算有限范围内的敞口差异。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
