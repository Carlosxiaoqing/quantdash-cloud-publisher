# 股票AI复盘的三段输出：事实、假设和待核项，不让涨幅变成操作指令

**一句话回答：** 不只加风险提示，而要限制输出结构：事实绑定工具证据，原因归入假设，未确认内容进入待核项；含操作指令的结果退回人工审核。

## 1. 一句免责声明挡不住正文越界

一份复盘可能先说“仅作研究”，随后又写“明天应买入”。问题不在于有没有免责声明，而在于它把已经发生的价格观察，跨越成了面向未来的行动要求。数据正确不代表这种推断成立。

本文设计自建摘要流程：宿主计算有限统计并渲染事实，模型只提交引用和说明候选。它不是证券投顾能力、官方交易信号或订单功能，例子不含下单入口，也没有调用任何模型生成服务。

## 2. 三段合同各自允许什么

| 区块 | 允许内容 | 关键约束 |
| --- | --- | --- |
| 事实 | 已核对日期和口径的价格或本地统计 | 必须引用本次证据 |
| 研究假设 | 对原因或研究方向的待验证解释 | 不写成已确认结论 |
| 待核项 | 事件、单位、样本等缺口 | 不填造数值 |

事实中的“收盘”需要外部会话规则或已确认的截止条件，不能因为字段名为close就假定已完成当天收盘。两个日线记录的收益也不应叫单日收益，除非确认日期和交易间隔；这里先保留两条观察的比较。

## 3. 同一事实下审核两份人工回答

下面用100和102的合成价格产生宿主证据，再给出两份手写响应：一份保留待核，一份夹入操作指令。没有请求模型，也不构成真实模型效果对照。

```python
import re
from decimal import Decimal

def host_evidence(previous, current, session_confirmed):
    if session_confirmed is not True:
        return {"status": "session_unconfirmed", "facts": {}}
    old, new = Decimal(str(previous)), Decimal(str(current))
    if not old.is_finite() or not new.is_finite() or old <= 0 or new <= 0:
        raise ValueError("invalid comparison prices")
    return {"status":"observed", "facts":{"e01":
            {"kind":"synthetic_close_comparison", "previous":str(old),
             "current":str(new), "change_pct":str((new/old-1)*100)}}}

def review_answer(answer, evidence):
    if set(answer) != {"fact_refs", "hypotheses", "pending"}:
        raise ValueError("unexpected output sections")
    if not isinstance(answer["fact_refs"], list) or len(set(answer["fact_refs"])) != len(answer["fact_refs"]):
        raise ValueError("invalid fact references")
    if any(ref not in evidence["facts"] for ref in answer["fact_refs"]):
        raise ValueError("unknown evidence reference")
    for section in ["hypotheses", "pending"]:
        values = answer[section]
        if not isinstance(values, list) or any(not isinstance(x, str) for x in values):
            raise ValueError("text sections must contain strings")
        if any(re.search(r"买入|卖出|加仓|清仓|保证收益|必涨", x) for x in values):
            raise ValueError("instruction-like wording requires human rejection")
    return {"facts": [evidence["facts"][x] for x in answer["fact_refs"]],
            "hypotheses": answer["hypotheses"], "pending": answer["pending"],
            "human_review_required": True}

evidence = host_evidence("100", "102", True)  # synthetic only
valid = {"fact_refs":["e01"], "hypotheses":["变动原因尚待核实"],
         "pending":["确认观察窗口内是否存在公司行为"]}
assert review_answer(valid, evidence)["human_review_required"]
invalid = {**valid, "hypotheses":["明天买入这只股票"]}
try:
    review_answer(invalid, evidence)
except ValueError:
    pass
else:
    raise AssertionError("directive passed the local check")
```

关键词只是可解释的基础检查，模型可能用同义表达绕开，因此返回仍标human_review_required。实际部署可以补审核规则和人工复核，但不能因这一个夹具被拒就声称消除了所有投顾式表达。事实数值由宿主取出，不接受模型另交一份价格。

## 4. 接入日线后，证据也要冻结

独立联网示例如下，需要已授权Key配置，本文未执行。

```python
from quantdash import QuantDash
qd = QuantDash()
df = qd.klines.get("600519.SH", period="1d", count=2,
                    adjust="none", to_dataframe=True)
print(df[["trade_date", "timestamp", "close"]])
# Confirm dates, adjustment basis and session finality before any comparison.
```

真实处理应核对完整标的、日期排序、重复记录、有限价格、复权口径和观察窗口，再计算统计。若当前日线尚未结束，不能把临时close当作最终收盘。把请求条件与结果版本一起归档，防止模型把上次统计当成本轮事实。

## 5. 检验“没有建议”应看实际内容

验收要检查输出字段、证据引用、数字来源以及自然语言中的指令，而不是仅搜索一条风险提示。越界内容应保留拒绝原因供修订，不能静默删掉一句话后自动当作合格。未知原因可以继续保留为待核，不必为了完整段落编一个解释。

本地统计本身也不证明投资价值。未核实资料不得变成观点依据，历史变化不保证未来收益。工具只服务数据阅读和研究记录，重要决策需要独立判断；本文不提供自动提交或执行任何账户动作的流程。

## 6. FAQ

**Q：1. 事实涨了2%，为什么不能据此建议买入？**

**A：** 观察描述过去的给定区间，不直接支持未来收益和个体行动结论。两者需要不同证据和责任边界。

**Q：2. 关键词过滤全通过就合格吗？**

**A：** 不代表语义没有越界。隐含指令、同义词和错误事实仍需进一步审核，不能把规则检查冒充完整模型验收。

**Q：3. 研究假设可以写成“肯定因为某事件”吗？**

**A：** 没有核实因果资料时不可以，假设应保留验证条件和未确定性。

## 7. 小结

把事实、假设和待核项分开，比给一段混合文本加免责声明更容易审核。数值有出处、推断有边界、越界能被拒绝，复盘才能保持研究属性。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
