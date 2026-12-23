# 股票查询工具的20根均线门禁：计数、去歧义和缺数返回合同

**一句话回答：** 让宿主先验证20个唯一、有效的日线观察并计算数值，工具不足时只返回缺数状态；提示词不能替代这个计算门禁。

## 1. 把均线计算从自由文本回答里拿出来

用户问20日均线，工具只返回3条，模型仍可能把最后价或它记住的数值塞进答案。解决办法不是要求它“认真一些”，而是让工具响应里根本不出现未经计算的指标值。调用成功、返回行数够、有效观察够，是三个不同条件。

本文演示自建MCP工具内部的纯Python计算层，不实现完整MCP传输，也不声称QuantDash内置该均线工具。为了明确证据边界，代码只用合成输入；真实请求由后文独立示例接入，不能把两路结果混成一次实测。

## 2. 约定缺数和坏数两种失败

| 字段 | 含义 | 注意 |
| --- | --- | --- |
| returned_count | 实际收到的行数 | 不等于请求count |
| valid_count | 校验后唯一日期数 | 不自动代表连续交易日 |
| status | 可计算、缺数或坏输入 | 模型必须保留 |
| value | 宿主计算的值或null | null不能被补成0 |
| first/last_date | 实际所用窗口 | 不用请求日期冒充 |

遇到重复日期，示例选择整批拒绝，不擅自保留最后一条。因为同日可能有修订冲突，简单去重会悄悄决定价格版本。NaN、无穷大和非正收盘同样先拒绝；策略若允许特殊值，应另行定义合同。

## 3. 六种夹具覆盖门槛与顺序

以下函数检查参数、日期、数值和重复，再按日期选择最后20个观察。测试日期是连续日历日构造，特意不称真实交易日。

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

预期上，3与19条只能返回还差多少；20条才给计算值；重复与NaN都失败；逆序输入经排序后仍可计算。代码中的synthetic标记只用于夹具，实际工具应由宿主控制来源标志，不能接受模型要求它把模拟标志删除。本文未运行断言。

## 4. SDK接入时重新审核实际窗口

配置QUANTDASH_API_KEY并安装quantdash后，可以单独取日线。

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

SDK 0.1.0实际DataFrame含trade_date与close，count由客户端传给服务端，不保证每次实得20根。这里显式不复权，不把不同复权口径的价格拼在同一窗口。真实包装器还需确认标的、最后交易日与请求的市场截止日一致；若业务要求连续20个交易日，需外部日历核对，不能仅看len==20。

## 5. 限制模型只能解释宿主结论

给模型的合同可以写为：status不为computed时，只解释缺项及请求条件，禁止生成均线数值、涨跌方向或买卖动作；为computed时只能引用同一evidence_id下的value和窗口。再用确定性代码检查返回结构，拒绝模型自行添加指标。

这不是对模型行为的绝对保证。自由文本审核仍有局限，应将实际数值展示与模型说明分离，表格里的数值直接由宿主渲染。通过门槛也只证明算术输入满足本地规则，不代表指标有预测能力或适用于真实交易。

## 6. FAQ

**Q：1. 请求count=20为何还要检查返回数？**

**A：** 请求只是上限或条件，空返回、权限、数据范围和异常都可能让实际观察不足，必须看真实结果。

**Q：2. 重复日期保留一条不就够了吗？**

**A：** 只有先定义版本选择和修订政策才可以；示例宁可拒绝，也不把冲突藏进均线。

**Q：3. 有效20根能直接叫20个连续交易日吗？**

**A：** 不能。还需核对独立市场日历和最后一个应有日期；本文函数只保证20个有效日期观察。

## 7. 小结

让工具决定“能否算”，让模型解释已经决定的状态。把null、缺数和窗口证据保留为结构化字段，能明显减少把想象中的均线当成真实行情的机会。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=average&utm_source=csdn)
