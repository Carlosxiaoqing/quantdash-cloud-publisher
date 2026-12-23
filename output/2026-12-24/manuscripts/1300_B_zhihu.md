# 只拿到三条K线，AI为什么还敢给20日均线？把回答资格放进工具里

**一句话回答：** 不应让AI补足另外17条；先由工具判断数据是否够，再把不能计算的原因交给模型解释，数值只能来自宿主。

## 1. 不是模型看起来会算，就真的有足够材料

一段流畅答案可能把“我知道均线公式”和“我拿到了这次所需数据”混为一谈。公式再正确，只有3条价格也不能计算这次指定的20根均线。如果工具只回一段混杂文字，读者很难发现分母已被悄悄改成3。

更稳妥的输出是明确列出实际收到多少、有效多少、缺多少，数值位置保留null。这样用户先看到信息缺口，再决定是否补查。这不代表线上模型验证；这里讨论的是自建工具的返回设计，不是任何官方MCP产品的既有承诺，也不涉及真实Key或线上模型调用。

## 2. 少数据与脏数据，不能都叫“再等等”

只有19个干净观察可以补查，但20行中有重复日期或NaN，首先要解决输入质量。两种情况需要不同动作：前者补足窗口，后者排查版本或数据处理过程。把它们都记作0，会让下游排序把“未知”误当“低价”。

| 看到的材料 | 工具能回答的范围 | 应保留的缺口 |
| --- | --- | --- |
| 3个有效日期 | 不足20个观察 | 还缺17个 |
| 19个有效日期 | 仍不能计算指定窗口 | 还缺1个 |
| 20行但日期重复 | 输入存在歧义 | 需要修订政策 |
| 20个有效日期 | 可计算本地均值 | 连续交易日仍需另核 |

## 3. 一个可以拒绝的计算核心

下面例子把不合格输入拦在数值产生之前。它也检查window参数，不允许True被Python当成整数1蒙混过关。

```python
import math
from datetime import date

def sma_gate(rows, window=20):
    if isinstance(window, bool) or not isinstance(window, int) or window < 1:
        raise ValueError("invalid window")
    by_date, bad = {}, []
    for index, row in enumerate(rows):
        try:
            day = date.fromisoformat(row["trade_date"])
            value = row["close"]
            if isinstance(value, bool):
                raise ValueError("boolean price")
            price = float(value)
            if not math.isfinite(price) or price <= 0:
                raise ValueError("invalid close")
            if day in by_date:
                raise ValueError("duplicate market date")
            by_date[day] = price
        except (KeyError, ValueError, TypeError, OverflowError) as exc:
            bad.append({"row": index, "reason": str(exc)})
    base = {"returned_count": len(rows), "valid_count": len(by_date),
            "required_count": window, "invalid_rows": bad, "synthetic": True}
    if bad:
        return {**base, "status": "invalid_input", "value": None}
    if len(by_date) < window:
        return {**base, "status": "insufficient_observations",
                "missing_count": window-len(by_date), "value": None}
    days = sorted(by_date)[-window:]
    return {**base, "status": "computed", "value": sum(by_date[d] for d in days)/window,
            "first_date": days[0].isoformat(), "last_date": days[-1].isoformat()}

# Synthetic dates only; not an exchange session calendar.
from datetime import timedelta
rows = [{"trade_date": (date(2026, 1, 1)+timedelta(days=i)).isoformat(),
         "close": 100+i} for i in range(20)]
cases = [rows[:3], rows[:19], rows, rows+[rows[-1]],
         [*rows[:19], {**rows[-1], "close": float("nan")}], list(reversed(rows))]
expected = ["insufficient_observations", "insufficient_observations", "computed",
            "invalid_input", "invalid_input", "computed"]
for sample, status in zip(cases, expected):
    assert sma_gate(sample)["status"] == status
```

这六种人工样本的意义是让审核者看见每个分支如何处理，而不是证明线上服务已经通过验收。返回值应跟请求的代码、复权和截止日一起保存，不能把某次成功的均线借给另一标的或另一时点。

## 4. 有真实行情以后，仍然要做同一套检查

日线读取可在自己的授权环境中另行接入。

```python
from quantdash import QuantDash
qd = QuantDash()
df = qd.klines.get("600519.SH", period="1d", count=20,
                    adjust="none", to_dataframe=True)
# sma_gate's synthetic marker is for fixtures. A real wrapper must set it False
# and attach request/evidence metadata after validating real query results.
records = df[["trade_date", "close"]].to_dict("records")
print(len(records))
```

安装和Key只是运行前提，不表示一定有足够历史。实际trade_date是按市场时区派生的标签；最后20行不一定覆盖业务口中的最近20个交易日。若最近一天缺失，悄悄往前多取一天会换掉问题，报告必须说明窗口到底落在哪里。

## 5. 怎样阻止答案再次把null填成猜测

显示页面先由代码渲染状态和数值，模型只补说明。输出结构中若status不是computed，校验器要求value保持null；模型若生成别的数值字段就拒绝展示。自由文本里可以继续提到公式，但不能给本次计算结果。

离线测试之外还要观察真实模型是否会在说明中绕过结构字段，不能把一条禁止提示当作验证。本文不调用模型，不声称能够保证所有自然语言都无错。更不能把算出来的均线进一步包装成推荐买入的信号。

## 6. FAQ

**Q：1. 把提示词写得严格一点不够吗？**

**A：** 不够。材料是否齐全、指标是否真的算过，需要在宿主代码中核对，不能交给语言模型自行判定。

**Q：2. 要不要把缺失价格填成前一天？**

**A：** 这会改变统计合同。除非业务明确采用并披露该规则，否则应保留缺口，不静默填值。

**Q：3. 为什么示例没有完整MCP服务代码？**

**A：** 这里验证的是可复用的计算核心；MCP会话、协议版本、权限和宿主接入需按实际环境另做集成，不能把普通函数冒充完整协议服务。

## 7. 小结

三条数据的正确答案可以就是“还不能算”。当这个判断来自宿主而不是模型自觉，读者才有机会分清一个懂公式的回答和一次真正完成的计算。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=average&utm_source=zhihu)
