# 新行情到了，旧对话价格如何失效：用批次引用约束AI事实输出

**一句话回答：** 旧记录保留在归档中，但当前回答只接受宿主指定的本轮批次；模型只提交证据引用，价格由宿主查表渲染，不能自行填值。

## 1. 失效的是当前引用资格，不是历史记录

聊天上下文会同时保留旧价格、新价格和此前的结论。若只在末尾加一句“以最新为准”，模型仍可能沿用前一轮数字，或者把新时点与旧价格组合起来。删除所有历史也不合适，因为复盘常需要解释前后变化。

可把每次取数封装成一个不可变本地批次。宿主决定当前批次，旧批次仍能以明确历史问题被引用。这里的批次标识不是QuantDash事件序号，也不代表推送序列或交易所版本；它仅负责区分本工具保存的请求结果。

## 2. 先规定谁能产生事实值

| 对象 | 由谁提供 | 作用 |
| --- | --- | --- |
| batch_id | 宿主 | 区分本地查询记录 |
| symbol | 允许名单及实际返回 | 防止跨标的引用 |
| timestamp | 行情结果 | 保留观察毫秒时点 |
| field | 工具白名单 | 限定可解释字段 |
| 数值 | 宿主从归档取出 | 不接受模型自填 |

新一次请求不保证行情事件时间更晚，可能返回同一条或更旧观察。因此本轮与最新市场事件不能画等号；还应检查新鲜度和同时间冲突。本文只处理引用归属，不声称解决所有行情时效或价格冲突。

## 3. 两轮合成快照的完整门禁

下面把101和99放在不同批次里。旧批次引用默认被拒；只有可信宿主针对明确历史问题设置requested_history才可访问，不能把这个参数暴露给模型自行扩大范围。

```python
from copy import deepcopy
from decimal import Decimal

def freeze(batch_id, records, archive):
    if batch_id in archive:
        raise ValueError("batch id already exists")
    items = {}
    for row in records:
        symbol = row["symbol"]
        if symbol in items:
            raise ValueError("duplicate symbol needs reconciliation")
        value = Decimal(str(row["last_price"]))
        if not value.is_finite():
            raise ValueError("nonfinite price")
        stamp = row["timestamp"]
        if isinstance(stamp, bool) or not isinstance(stamp, int) or stamp <= 0:
            raise ValueError("invalid millisecond timestamp")
        items[symbol] = {"symbol": symbol, "timestamp": stamp,
                         "last_price": str(value)}
    archive[batch_id] = deepcopy(items)

def render_fact(claim, active_batch, archive, requested_history=None):
    if set(claim) != {"batch_id", "symbol", "field"}:
        raise ValueError("only evidence references are accepted")
    allowed_batch = requested_history if requested_history is not None else active_batch
    if claim["batch_id"] != allowed_batch:
        raise ValueError("stale or unapproved evidence reference")
    if claim["field"] != "last_price":
        raise ValueError("field outside this tool contract")
    row = archive[allowed_batch][claim["symbol"]]
    return {"batch_id": allowed_batch, "symbol": row["symbol"],
            "timestamp": row["timestamp"], "last_price": row["last_price"],
            "historical": requested_history is not None}

archive = {}
freeze("local_001", [{"symbol":"DEMO.US", "timestamp":1767225600000,
                       "last_price":101}], archive)
freeze("local_002", [{"symbol":"DEMO.US", "timestamp":1767225660000,
                       "last_price":99}], archive)
claim = {"batch_id":"local_001", "symbol":"DEMO.US", "field":"last_price"}
try:
    render_fact(claim, "local_002", archive)
except ValueError:
    pass
else:
    raise AssertionError("stale quote was accepted as current")
assert render_fact(claim, "local_002", archive, requested_history="local_001")["historical"]
```

输出价格完全来自存档，模型的输入结构不含价格字段，从而避免它边引用一条记录边编另一个数值。字典只是演示存储，实际应使用持久化、只追加记录和受控读接口，保证其他调用方不能绕过函数修改内部archive。断言未执行，也没有真实行情请求。

## 4. SDK连接与本地版本机制分离

联网示例需要合法Key环境和安装SDK。

```python
from quantdash import QuantDash
qd = QuantDash()
observations = qd.quotes.get(symbols=["600519.SH"], to_dataframe=False)
# The host assigns a never-reused local batch id; the SDK does not provide it.
# freeze("host_assigned_id", observations, archive)
print([q["timestamp"] for q in observations])
```

quotes.get返回原始记录列表，timestamp保留毫秒值。要记录宿主接收时间，另加received_at字段，不用它覆盖行情timestamp。也不要用字符串大小来比较本地batch_id的新旧，当前批次应由控制流程明确指向，跨进程需要持久化并发规则。

## 5. 回答审核不能只检查一句免责声明

报告的事实表由render_fact结果直接生成，模型说明中也需引用相同batch_id。若它又写出旧价格，结构校验可拒绝，但自由文本仍需额外审核；没有有限字段渲染就不能保证完全阻止复述。

连续两轮涨跌不同也不表示模型应预测第三轮。本文没有提供投资信号或实时保证。未知标的、空结果、批次写入失败应停止当前回答，不回退到“上次成功价格”却不告知用户；确有降级政策时应明确标陈旧来源与事件时点。

## 6. FAQ

**Q：1. 新批次一定代表更实时吗？**

**A：** 不一定。它只是新的本地取数记录，事件timestamp与资料新鲜度仍要单独核对。

**Q：2. 需要对比上一轮时，旧引用是否都禁止？**

**A：** 不禁止历史比较，但要由宿主明确授权历史批次并标注，不能让旧值混入当前事实。

**Q：3. 存了batch_id就能阻止幻觉吗？**

**A：** 不能自动保证。必须同时限制输入结构、由宿主渲染价格，并审核自由说明中的额外数字与推断。

## 7. 小结

保留历史、撤销旧记录作为当前证据的资格，比简单清空聊天更适合复盘。事实值由归档提供，当前与历史各有明确入口，才能解释同一标的在不同查询中的变化。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
