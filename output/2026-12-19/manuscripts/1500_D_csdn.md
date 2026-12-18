# 行情摘要怎样逐句核证：价格字段、证据ID与截止时间绑定

**一句话回答：** 行情摘要应把最新价、昨收与历史日线分别登记成有字段、代码、观测时刻和口径的事实，再核对每句引用的值，而不只检查引用ID是否存在。

## 1. 价格名称相近，含义却不能互换

quotes里的last_price是快照最新价，prev_close是其昨收字段；klines的close属于某根历史K线，另有trade_date和请求的复权口径。多只股票同时进入上下文后，模型可能把甲的最新价写成乙的昨收，即使句尾挂着一个真实ID，也不能保证内容正确。

这里建立的是自写证据层与受限摘要渲染器，不是QuantDash官方AI分析接口。所有例子只用于研究资料整理，不提供投资建议。缺字段就保持缺项，不能用其他价格列补成完整故事。

## 2. 每条事实要绑定哪些维度

证据ID需要能区分symbol、来源类型、字段和观测时刻，日线还应绑定adjust。请求截止是资料可进入报告的上限，不等于行情观测时点；两者必须分列。若快照是在截止后获取，不应倒填进早先的报告。

| 来源 | 事实字段 | 必须保留的标签 |
| --- | --- | --- |
| quotes.get | last_price | symbol、timestamp、快照类型 |
| quotes.get | prev_close | 同一快照身份与时间 |
| klines.get | close | trade_date、timestamp、adjust |
| 应用元数据 | cutoff_timestamp | 这份报告接受资料的截止 |
| 缺项清单 | missing | 哪一字段没有证据 |

返回字段也不能自动证明实时性。日线时间戳不保证该会话已经结束，快照存在不保证满足读者的新鲜度要求。正式报告应在证据层之外验证市场状态、重复代码与重复交易日。

## 3. 双样本完整代码：交换价格仍会失败

下面两个股票代码仅作为标识，价格101、99、98与205都是虚构数字。第二份样本故意缺昨收和日线，missing会明确保留。随后交换两只股票的最新价，ID没有改变，验证器依然会因值与原事实不匹配而拒绝。

```python
from math import isfinite
from copy import deepcopy

def facts_from(symbol, quote, daily, adjust, cutoff):
    facts, missing = {}, []
    def put(kind, field, value, observed, trade_date=None):
        evidence_id = f"{symbol}:{kind}:{field}:{observed}:{adjust if kind=='daily' else 'snapshot'}"
        facts[evidence_id] = {"id":evidence_id,"symbol":symbol,"kind":kind,
            "field":field,"value":float(value),"observed_timestamp":observed,
            "cutoff_timestamp":cutoff,"trade_date":trade_date,
            "adjust":adjust if kind == "daily" else None}
    for field in ("last_price", "prev_close"):
        if (quote and quote.get("symbol")==symbol and type(quote.get("timestamp")) is int
            and quote["timestamp"]<=cutoff and quote.get(field) is not None
            and isfinite(float(quote[field])) and float(quote[field])>0):
            put("snapshot",field,quote[field],quote["timestamp"])
        else:
            missing.append("snapshot."+field)
    if (daily and daily.get("symbol")==symbol and daily.get("trade_date")
        and type(daily.get("timestamp")) is int and daily["timestamp"]<=cutoff
        and daily.get("close") is not None and isfinite(float(daily["close"]))
        and float(daily["close"])>0):
        put("daily","close",daily["close"],daily["timestamp"],daily["trade_date"])
    else:
        missing.append("daily.close")
    return facts, missing

def verify(statements, facts):
    # 自由文本先转成受限结构；只能由下方render生成事实句。
    for item in statements:
        fact = facts.get(item["evidence_id"])
        if fact is None:
            raise ValueError("unknown_evidence_id")
        for key in ("symbol","kind","field","value","observed_timestamp",
                    "cutoff_timestamp","trade_date","adjust"):
            if item.get(key) != fact[key]:
                raise ValueError("fact_mismatch:"+key)
    return True

def statement(fact):
    return {"evidence_id":fact["id"], **{k:v for k,v in fact.items() if k!="id"}}
def render(items, facts):
    verify(items, facts)
    return [f"{x['symbol']} {x['kind']}.{x['field']}={x['value']} "
            f"观测毫秒={x['observed_timestamp']} 日线日期={x['trade_date']} "
            f"复权={x['adjust']} [{x['evidence_id']}]" for x in items]

# 两只股票、两类价格，均为人工输入；B快照缺prev_close，日线为空。
a, ma = facts_from("600519.SH",{"symbol":"600519.SH","timestamp":1000,
    "last_price":101,"prev_close":99}, {"symbol":"600519.SH","timestamp":900,
    "trade_date":"2024-01-05","close":98}, "none", 1100)
b, mb = facts_from("00700.HK",{"symbol":"00700.HK","timestamp":1000,
    "last_price":205}, None, "none", 1100)
facts = {**a,**b}; items = [statement(x) for x in facts.values()]
assert "snapshot.prev_close" in mb and "daily.close" in mb
assert verify(items, facts)
bad = deepcopy(items)
i = next(i for i,x in enumerate(bad) if x["symbol"]=="600519.SH" and x["field"]=="last_price")
j = next(i for i,x in enumerate(bad) if x["symbol"]=="00700.HK")
bad[i]["value"],bad[j]["value"] = bad[j]["value"],bad[i]["value"]
try:
    verify(bad,facts)
    raise AssertionError("交换价格本应被拒绝")
except ValueError as exc:
    assert str(exc)=="fact_mismatch:value"
print(*render(items,facts),sep="\n")
print({"600519.SH":ma,"00700.HK":mb})
```

验证不仅看ID存在，还逐项比较代码、类型、字段、数值、时间戳、日期与复权。render只从已经通过的结构生成固定事实句。任意自由文本不能绕过这层验证直接发布，否则模型仍可能在合法引用旁添加未被核实的价格或因果解释。

如果要加入涨跌幅，先定义来自哪些事实、公式和分母约束，再建立派生事实ID。不能在这套只验证原始价格的结构上，声称已经校验所有自然语言结论。技术指标、归因与建议各需独立证据规则。

## 4. 真实接口接入时分开读取、分开入账

QuantDash快照原始结果是列表，日线DataFrame含trade_date与close。adjust是请求口径，应作为自己的查询元数据保存，不假定每条返回行都自带该字段。Key通过QUANTDASH_API_KEY读取，不进入证据文本。

```python
from quantdash import QuantDash
from datetime import datetime, timezone
# 截止时间明确；快照与历史日线分别建事实，不把实时快照冒充历史观测。
cutoff = int(datetime.now(timezone.utc).timestamp()*1000)
with QuantDash() as qd:
    quotes = qd.quotes.get(symbols=["600519.SH","00700.HK"])
    frame = qd.klines.get("600519.SH",period="1d",count=10,adjust="none",
        end_time=cutoff,to_dataframe=True)
# 快照发生在cutoff之后会被facts_from拒收；正式报告应在取数完成后固定
# 自己的证据截止，并核对会话是否结束、日线是否最终形成。
quote_by_symbol = {q["symbol"]:q for q in quotes}
daily = frame.sort_values("timestamp").iloc[-1].to_dict() if not frame.empty else None
facts, missing = facts_from("600519.SH",quote_by_symbol.get("600519.SH"),
                            daily,"none",cutoff)
print({"facts":facts,"missing":missing})
```

示例在请求前固定cutoff，所以若之后返回的快照时间戳晚于cutoff，函数会把它列为缺项，这是有意保守处理。实际报告可以在取数完成后固定资料截止，但不能声称这些晚到信息在更早时点已经可知。历史回放与当前快照不能随意混合。

接入前还要核对账户覆盖和字段单位。没有当前市场权限时，不能靠文章里的接口签名生成模拟行情冒充真实响应。所有异常应保留明确类别，且避免把请求头或密钥记录到模型可见的日志中。

## 5. 将回答范围限定在证据能支持的地方

一条报价事实只能支持对应代码、字段和时间的数值句，不足以证明公司变好、资金流入或未来收益。摘要可以指出缺项和观测差异，不能用“因此值得买入”把价格整理扩展成未经检验的结论。

应用应保存事实集版本与摘要使用的ID列表。若后续更正数据，应形成新版本并重验摘要，不直接改掉旧事实的值却保留旧审核结果。这样读者才能区分当时的证据与后来补全的资料。

若需要更自由的措辞，可以先生成结构化陈述，再由确定性模板输出；自由解释则单独审核。本文验证器不支持自动证明任意文本中的所有主张，也不声称已经完成语义理解的全部工作。

## 6. FAQ

**Q：1. 引用ID存在，为什么还要核对数值？**

**A：** 模型可能引用甲股票的ID却写乙股票的价格。ID只证明有这条记录，字段、身份与值的绑定才证明引用正确。

**Q：2. 昨收缺了，可以用日线最后收盘替代吗？**

**A：** 不能无说明替代。日线日期、复权和快照的昨收定义可能不同，缺项应保留，另行核实后才能创建新的派生关系。

**Q：3. 验证器通过就能生成投资建议吗？**

**A：** 不能。此处只验证受限价格事实，不验证因果、预测或交易结论；研究摘要应停在证据支持的范围。

## 7. 小结

让价格摘要可信，靠的是事实与句子之间可以逐项复核的绑定。价格类型、代码、日期与口径都不能省略，缺证据就不补写数值。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
