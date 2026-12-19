# 股票看板上两个价格都是1.23，为什么不能说它们相等？

**一句话回答：** 看板上两个“1.23”可能根本不相等；先保留收到的价格，再决定如何展示，别让显示文本成为计算输入。

## 1. 页面读起来舒服，数字却可能被误读

把所有报价统一成两位小数，会隐藏部分差异。读者可能因此认为价格没变，脚本若同样把格式化文本转回数值，还可能错过阈值或改错排序。问题不是两位显示一定不对，而是它承担了不该承担的计算职责。

本文没有给任何市场制定报价位数。last_price是快照里的价格字段，页面留几位是你自己的展示选择；手续费、最小变动价位与可成交价格不能由这个选择推出。

## 2. 一份价格至少有两种表达

一份用于计算的数值，一份给人阅读的文本，最好同时带上代码和观测时间。若显示相同而内部比较不同，应把差异解释清楚，不要在自然语言里断言“完全一样”。

| 你想回答的问题 | 应读取哪一份 |
| --- | --- |
| 哪笔数值更大 | 校验过的原数值 |
| 是否超过精确阈值 | 数值与同口径阈值 |
| 页面显示几位 | 应用格式化规则 |
| 是否符合市场tick | 独立核实的交易规则 |
| 能否证明同步行情 | 另核身份与时间戳 |

Decimal适合明确的十进制计算，但不代表能找回已经丢掉的小数位。若JSON文本尚未解析，可以指定parse_float；如果先经过浮点解析再转字符串，得到的只是收到的数值表示。

## 3. 不用真实行情也能看见舍入的影响

下面故意给三笔人工报价，其中两笔在屏幕上都变成1.23，却处在阈值两侧。raw_decimal与display同时输出，above_threshold直接来自前者，所以说明文字不会被展示层误导。

```python
import json
from decimal import Decimal, ROUND_HALF_UP
raw = r'{"data":[{"symbol":"SYN_A","last_price":1.2341},{"symbol":"SYN_B","last_price":1.2344},{"symbol":"SYN_C","last_price":1.2500}]}'
rows = json.loads(raw,parse_float=Decimal)["data"]  # 人工响应，不是行情。
def price(value):
    d = value if isinstance(value,Decimal) else Decimal(str(value))
    if not d.is_finite() or d<=0:
        raise ValueError("价格必须为有限正数")
    return d

def display(value):
    return format(price(value).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP),".2f")

def view(row,threshold):
    p = price(row["last_price"])
    return {"symbol":row["symbol"],"raw_decimal":str(p),"display":display(p),
            "above_threshold":p>threshold}
threshold = Decimal("1.2343")
result = [view(r,threshold) for r in sorted(rows,key=lambda x:price(x["last_price"]),reverse=True)]
a,b = rows[:2]
assert display(a["last_price"])==display(b["last_price"])=="1.23"
assert price(a["last_price"])!=price(b["last_price"])
assert not view(a,threshold)["above_threshold"] and view(b,threshold)["above_threshold"]
assert [x["symbol"] for x in result]==["SYN_C","SYN_B","SYN_A"]
print(result)
```

这个样例并非市场精度测量。它只验证应用设计：排序用数值，展示可自行舍入，解释引用真实比较结果。若改动页面小数位，原有比较布尔值不应随之改变。

## 4. 真实快照并不自动保留全部响应字符

QuantDash原始快照返回列表，里面有last_price、prev_close及timestamp。通过环境变量读取Key后，可以查看已收到的字段，但不能因为用了Decimal就声称恢复服务端曾经发送的所有小数。

```python
from decimal import Decimal
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    quotes = qd.quotes.get(symbols=["600519.SH","000001.SZ"])
for q in quotes:
    value = Decimal(str(q["last_price"]))
    print(q["symbol"],"received_value",str(value),"timestamp",q["timestamp"])
# str(float)仅转写收到的数值，不能恢复此前JSON浮点解析已经丢失的位数。
```

若目标是精确响应审计，需要在经过验证的REST路径中保留数值文本并显式解码，同时隐藏密钥。接口权限、数据覆盖和观测新鲜度仍要分别检查，方法存在并不是这些条件已经满足。

## 5. 少显示几位，不等于可以少检查几项

空响应不能显示为0.00，非有限或负值也不应为了排版进入排行榜。跨币种、跨复权或非同一时点的价格，即便精度保留再多，也可能不适合直接比较。

本文仅支持说明数值与显示如何分离，不支持由此判断股票估值或可成交性。真正需要按tick规范化时，应另写有规则依据的处理层，保留处理前后的值，而不是让格式化悄悄修改资料。

## 6. FAQ

**Q：1. 为什么显示没变化，阈值状态却变了？**

**A：** 可能是原值发生了小于显示精度的变化。应展示原值详情并说明阈值使用的精度，而不是强迫内部逻辑跟显示相同。

**Q：2. 用字符串比较价格会更精确吗？**

**A：** 普通字符串排序不是数值排序。应先按明确数值规则解析，再比较；显示字符串只负责阅读。

**Q：3. 保留更多小数位能证明数据更实时吗？**

**A：** 不能。精度与新鲜度属于不同维度，后者需要观测时间和市场状态等证据。

## 7. 小结

先决定数值含义，再决定页面样式。让收到的价格、比较结论和显示文本分别可查，读者才不会把舍入后的表象当成全部事实。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
