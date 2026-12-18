# 同一家公司的A股和H股，直接看价格就能判断哪边贵吗？

**一句话回答：** 同一家公司的两地股价也可能是两个不可直接相除的观测；币种、收盘时刻和交易条件没写清，所谓“溢价”就缺少定义。

## 1. 一个看起来简单的比较，藏了三次选择

看到A股35、H股36，第一步不是挑便宜的一边，而是问35和36分别是什么币种。换算之后还要问：这两个价格在哪个时点形成，映射是否确属同一发行人和可比较的证券权利？最后才轮到选择哪个作分母。只展示百分比，读者无法知道这些选择是否一致。

本文以600036.SH、03968.HK作为需要自行验证的示例代码，不声称完成了真实映射。比较范围仅是同一本地日期的不复权收盘对照，不代表同时可得报价，也没有证明实际交易渠道、成本或套利收益。

## 2. 让“不能比较”成为正常结果

接口可以按代码查证券和日线，但股票数据入口不是外汇服务，也不是发行人关系数据库。缺汇率、缺一边价格、日期不一致或映射未确认时，应返回资格状态。把旧价补齐或让AI猜一个汇率，会使表格整齐，却让比较含义消失。

| 当前缺什么 | 应输出什么 |
| --- | --- |
| 发行人映射依据 | 映射待确认，不产生溢价 |
| 某市场当日价格 | 缺观测，不以旧收盘替代 |
| 同日汇率 | 保留两边本币价格 |
| 汇率方向明确性 | 拒绝计算，不偷偷取倒数 |
| 同时点信息 | 仅作静态日期对照，说明收盘不同步 |

## 3. 用合成数字说明计算合同

下面的35人民币、36港元与0.9换算率都是人工值。它们不对应真实历史记录。函数要求显式确认映射、明确报价方向，结果附带原始观测与换算依据；缺项不生成一个貌似精确的百分比。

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

将H价换为32.4人民币后，才有资格按A/H人民币值减1解释结果。反向定义会得到不同符号和幅度，所以报告还应保留公式。测试断言表达的是读者可在离线环境验证的预期行为，不是接口或真实价差实测。

## 4. 接入真实资料时仍要分层核对

QuantDash的批量证券资料与日线返回容器不同，不能把它们当成同一张已对齐表。代码检查请求集合有没有缺项；账户是否有相应市场范围，则以真实响应和合同为准。Key放在自己的环境变量，不进入比较记录。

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

证券资料可以帮助验证完整代码、市场和名称，但仍需另外核查A/H同发行人关系。取日线时固定周期、adjust和窗口；共同日期要由两边实际返回确定，不能把某个市场的休市填为另一边的交易日。

## 5. 为什么价格差不等于可以买到的收益

A股收盘之后港股可能仍在交易，同一个日历标签并没有创造同步行情。汇率也有自己的观测时刻。如果研究问题要求“当时能够知道什么”，应先固定信息截止时间，日线无法替缺少的分钟观测提供答案。

此外，交易资格、结算、税费和资金路径都可能阻止静态差异转化成收益。本文只提供一张可复核的价格比较表，不替读者决定买哪边。资料不够时并列原币价格和来源日，本身就是完整且诚实的输出。

## 6. FAQ

**Q：1. 两个价格用同一天日期，为什么还不算同步？**

**A：** 日期是市场本地标签，收盘和信息更新时间仍可能不同。需要同时点对照时，应使用与截止时点相符的观测，不能只按日期合并。

**Q：2. 为什么程序不自动把反向汇率取倒数？**

**A：** 先拒绝可以暴露输入合同错误。确需换向时应作为明确转换步骤保留原报价、公式与来源，而不是悄悄纠正标签。

**Q：3. 没有汇率，报告是否就毫无价值？**

**A：** 仍可以展示本币价格、币种、日期和缺项状态，只是不应继续输出统一币种溢价或投资判断。

## 7. 小结

先让每个数字带上身份和时间，再讨论价格关系。比较结果最重要的不是小数点后几位，而是别人能否检查它成立的全部前提。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
