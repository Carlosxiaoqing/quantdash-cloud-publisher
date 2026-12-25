# 股票 API 的价格怎样选类型：用 Decimal、浮点和整数价位做对照

**一句话回答：** 阈值和价位合法性按明确的十进制规则或整数档位判断，向量研究可用浮点，展示舍入单独处理并保留原始输入。

## 1. 先想清楚程序要回答哪类问题

仪表盘显示 10.01 元，原始计算值却是 10.005。用户设了一条严格大于 10.005 的线。如果用已经格式化过的价格做触发，规则就被悄悄改了。建议把源值、判断值和展示值分开，日志里记下最小变动单位与采用的舍入模式。

| 场景|候选表示|注意事项 |
| --- | --- | --- |
| 研究矩阵|float|指定误差容限 |
| 价格档位|整数|先核对最小单位 |
| 十进制边界|Decimal|用可靠的十进制字符串构造 |
| 展示|格式化字符串|不要回流参与判断 |

## 2. 在隔离环境验证处理逻辑

以下模拟同时演示累计、严格大于、价格档位和四舍五入。不同 Python 版本对浮点求和做过优化，不能把某个 sum 输出写死。单独看 0.1 加 0.2 的比较更能说明边界风险。档位假定为 0.05，10.05 对应 201 档，换成 10.03 就应报错。

```python
from decimal import Decimal as D, ROUND_HALF_UP, localcontext
from math import fsum

def ticks(price, step):
    if not price.is_finite() or step <= 0 or price % step != 0:
        raise ValueError("invalid tick")
    return int(price / step)

with localcontext() as ctx:
    ctx.prec = 28
    samples = ["0.10"] * 10
    values = [float(x) for x in samples]
    print(sum(values), fsum(values), sum(map(D, samples)))
    print(0.1 + 0.2 > 0.3, D("0.1") + D("0.2") > D("0.3"))
    print(ticks(D("10.05"), D("0.05")))
    print(D("10.005").quantize(D("0.01"), rounding=ROUND_HALF_UP))
```

## 3. 服务端取数与异常处理

获权后端可从快照读取 last_price、prev_close 和 timestamp。SDK 0.1.0 的报价模型使用浮点价格。若源数据已经解析成 float，再用 Decimal(str(value)) 只能保留当前可见的十进制表示。严格核算场景需确认上游精度及数据合同，不能凭空补回原始尾数。

```python
from quantdash import QuantDash

def snapshot(symbol="600519.SH"):
    qd = QuantDash()
    df = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if df.empty:
        raise LookupError(symbol)
    part = df.loc[df["symbol"] == symbol, ["timestamp", "last_price", "prev_close"]]
    if len(part) != 1 or part.isna().any().any():
        raise ValueError("ambiguous or incomplete quote")
    return part.to_dict("records")[0]
```

## 4. 适用范围与排查顺序

模拟步长不代表所有市场的最小价格单位。按品种、价格区间和生效日期核实，输入过大时还要调整上下文精度。quantize 到两位小数只能控制位数，不能证明五分一档合法，必须另做整除校验。

## 5. FAQ

**Q：1. 为什么不统一用 Decimal？**

**A：** 大量向量计算需要考虑支持程度和性能。先界定容许误差，在必须严格判断的边界处做明确转换，避免整表隐式变为对象类型。

**Q：2. 容差能解决所有触发问题吗？**

**A：** 容差会改变规则的有效范围。先确认业务要求是严格越线、触线还是允许若干档误差，再实现相应比较。

## 6. 小结

把恰好等于、上下各一档和非法半档写入回归用例。数值类型只是手段，值得长期保存的是输入精度与决策规则。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
