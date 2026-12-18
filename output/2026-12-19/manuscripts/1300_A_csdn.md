# A股与H股收盘价怎样比较：先核身份、汇率方向和观测日期

**一句话回答：** A股和H股的数字不能直接相除；先确认同一发行人的证券映射，再把币种、汇率方向和各自观测时点放进同一张表。

## 1. “哪边更贵”之前，先定义比的是什么

A股35元、H股36港元，直接看到36大于35便说H股更贵，已经混了币种。即便把港元转成人民币，两地收盘时刻和可交易制度也不同。本文比较的是同一本地日期、不复权收盘的静态价格关系，不代表在同一瞬间能完成两边交易，更不是无风险套利空间。

600036.SH与03968.HK只作为待核实映射示例。证券代码存在、名称相似和确属同一发行人是不同检查。股本权利、交易单位及资料生效时间也可能影响解释，不能让模型凭中文简称自动确认配对。

## 2. 股票接口和外部资料各自负责什么

QuantDash的instruments按代码返回证券资料，日线入口接受周期、调整与毫秒窗口。它们不自动提供A/H映射表或外汇行情。汇率需要读者提供可信来源、日期与时点，且写清“每1港元对应多少人民币”。拿到反向报价时，本例直接拒绝，不自行猜方向。

| 字段 | 保存内容 | 不能省略的理由 |
| --- | --- | --- |
| 证券身份 | 完整代码、市场、映射依据 | 名称不能代替发行人核对 |
| 原始价格 | 本币收盘与adjust | 保留比较前观测 |
| 交易日/时点 | 各自日期与价格可得时间 | 同日不等于同时 |
| 汇率 | base、quote、value、date、as_of、source | 防止逆报价与陈旧换算 |
| 结果资格 | 可比较、缺项或日期不符 | 缺资料不能硬算数字 |

## 3. 先用人工价格检查方向与缺项

完整示例用十进制运算，35人民币与36港元、0.9人民币/港元只是人工样本。程序验证正常换算、缺H股价格不出溢价，以及逆汇率被拒绝。它验证本地计算约定，不声称发生过真实市场价差。

```python
from decimal import Decimal, InvalidOperation

def positive(value):
    try:
        x = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("不是十进制价格")
    if not x.is_finite() or x <= 0:
        raise ValueError("数值必须为正有限数")
    return x

def compare_ah(a, h, fx, company_mapping_confirmed=False):
    if not company_mapping_confirmed:
        return {"status": "mapping_unconfirmed"}
    if a is None or h is None or fx is None:
        return {"status": "absent", "premium": None}
    if a["currency"] != "CNY" or h["currency"] != "HKD":
        raise ValueError("证券币种与本例合同不符")
    if (fx["base"], fx["quote"]) != ("HKD", "CNY"):
        raise ValueError("需要每1HKD对应CNY，拒绝猜测或自动翻转汇率")
    if not a["trade_date"] == h["trade_date"] == fx["date"]:
        return {"status": "date_mismatch", "premium": None}
    if a["adjust"] != "none" or h["adjust"] != "none":
        raise ValueError("静态价格比较须统一不复权口径")
    converted = positive(h["close"]) * positive(fx["value"])
    return {"status": "comparable_local_date", "premium": str(positive(a["close"])/converted-1),
            "a_original": a, "h_original": h, "h_cny": str(converted),
            "fx_source": fx["source"], "fx_as_of": fx["as_of"],
            "warning": "共同本地日期不等于同时收盘或可执行套利"}

# 人工价格、人工汇率，不是600036.SH或03968.HK的真实观测。
a = {"symbol": "600036.SH", "trade_date": "2024-01-02", "currency": "CNY", "close": "35", "adjust": "none"}
h = {"symbol": "03968.HK", "trade_date": "2024-01-02", "currency": "HKD", "close": "36", "adjust": "none"}
fx = {"base": "HKD", "quote": "CNY", "value": "0.9", "date": "2024-01-02",
      "source": "synthetic", "as_of": "2024-01-02T16:00:00+08:00"}
r = compare_ah(a, h, fx, True)
assert r["h_cny"] == "32.4"
assert compare_ah(a, None, fx, True)["premium"] is None
try:
    compare_ah(a, h, {**fx, "base": "CNY", "quote": "HKD"}, True)
except ValueError:
    pass
else:
    raise AssertionError("没有拒绝逆方向汇率")
print(r)
```

输出中的premium定义为A价/H价人民币值减1。负值与正值只对应这一定义，不能与其他文章相反分母的“A/H比”混用。结果保留原始两条记录和汇率来源，使以后修订价格或汇率时能重算，不覆盖原币信息。

## 4. 有权限时分别核对证券与日线

安装quantdash后，通过QUANTDASH_API_KEY配置自己的凭据，以下代码由读者在自己的环境运行。批量日线返回代码到DataFrame的字典，元数据批量返回列表。缺证券与缺日线都应显式停止，而不是只遍历已返回部分后给出完整结论。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    metadata = qd.instruments.batch(["600036.SH", "03968.HK"])
    frames = qd.klines.batch(["600036.SH", "03968.HK"], period="1d",
                             adjust="none", count=10, to_dataframe=True)
if {"600036.SH", "03968.HK"} - {x["symbol"] for x in metadata}:
    raise ValueError("证券元数据缺项")
if {"600036.SH", "03968.HK"} - set(frames):
    raise ValueError("日线缺标的")
# 元数据只帮助确认证券身份，不自动证明A/H同发行人映射。
# 实际使用时固定起止毫秒，另提供有来源和时点的同日汇率。
```

取到数据后，先按完整代码和日期检查重键、正有限价格及原始调整标签，只选择两边确实有数据的共同本地日期。不要前向填充H股休市日再称作当日行情。count=10也不表示十个指定交易日已齐，应根据实际返回首尾与目标日期集合确认。

## 5. 同日收盘为什么仍不能当交易机会

A股与港股通常有不同收盘时刻，市场信息在两者之间可能继续变化。外汇的采样时点也可能不同。严格做同时点比较需要另选可得信息切面，日线本身不能补出缺少的分钟价格。

进一步讨论可交易价差，还需交易通道、可买卖范围、费用、税费、资金与结算安排，不能由静态价格比推出。数据接口只提供观测，本地计算也不对冲所有制度风险。没有可信汇率时，可以并列本币价格和日期，明确不计算溢价。

## 6. FAQ

**Q：1. 证券元数据里名称相同，就能自动确认A/H关系吗？**

**A：** 不能。名称是线索，仍需有来源的发行人与证券权利映射；本文的确认开关必须来自实际核查，不能由字符串相似度代替。

**Q：2. 汇率只有最近一条，可以拿来换算所有历史日期吗？**

**A：** 那会把不同时间的信息混合。应提供对应日期和明确时点的汇率，缺项就保留本币，不用最新汇率回填历史。

**Q：3. A价比换算后的H价高，就有套利收益吗？**

**A：** 不成立。静态比值没有包含同时成交、交易资格、费用、结算和资金约束，不能当作可执行收益。

## 7. 小结

先核身份，再核时间与币种，最后按公开定义计算。让缺项保持缺项、让原币观测可追溯，比生成一个没有比较条件的“哪边更贵”数字更有意义。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
