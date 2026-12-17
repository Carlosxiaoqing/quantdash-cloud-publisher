# 行情批量请求返回200后：用逐标的对账找出缺失、重复与错位

**一句话回答：** 批量快照返回200以后，要用`symbol`把请求名单与返回记录逐一对账；记录总数、排列顺序和接口没有报错，都不能证明每一只股票已经覆盖。

## 1. “三条进、三条出”仍然可能漏股票

假设研究名单中有沪、深、京三只股票，响应却包含沪股一条和深股两条。返回长度仍是3，京股已经缺失。如果把响应按位置拼回名单，深股价格还可能被写到京股那一行，随后所有筛选条件都会建立在错配数据上。

因此，对账主键必须是带市场后缀的`symbol`，不能是行号。本文仅演示一个显式研究名单，不使用整池接口，不假定任意账号拥有这些标的的权限；沪深京样本代码也只是标识格式与本地夹具，不构成这三个市场已在本次联网验证的证明。

QuantDash SDK 0.1.0的`quotes.get(symbols=...)`返回字典列表，记录中有`symbol`与毫秒`timestamp`。它也支持DataFrame转换，但转换本身并不完成研究名单覆盖验收。为保留重复和原始结构，下面先处理字典列表，再生成逐标的报告。

## 2. 覆盖率之前先定义有效记录

| 现象 | 应记录的状态 | 不应采取的动作 |
| --- | --- | --- |
| 请求标的未出现在响应 | `missing` | 不补零价，不猜停牌 |
| 同一标的有多条记录 | `duplicate` | 不静默只留最后一条 |
| 响应多出未请求标的 | `unexpected` | 不扩大研究名单 |
| 价格或时间戳不合要求 | `invalid_fields` | 不因字段存在就放行 |
| HTTP403 | `permission_denied` | 不伪装为空行情表 |
| 原始列表顺序改变 | 正常按主键关联 | 不再用`zip`按位置配对 |

覆盖率的分母是去重后的请求标的数。分子应是“唯一出现且通过字段检查”的标的数，而不是响应长度。用户不应因重复请求同一股票而获得更高的覆盖率，也不应把一次失败请求并入成功响应统计。

## 3. 一段完整的离线对账程序

以下数据全部为合成夹具，不是交易价格或账户权限实测。示例保留一个缺标的、一个重复标的和一个意外标的，最后再用乱序但完整的响应验证主键关联与顺序无关。

```python
from collections import defaultdict
from math import isfinite

WATCH = ["600519.SH", "000001.SZ", "920002.BJ"]

def valid_number(value):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and isfinite(value))

def reconcile(requested, rows):
    if not requested or len(requested) != len(set(requested)):
        raise ValueError("研究名单必须非空且无重复")
    if not isinstance(rows, list):
        raise ValueError("快照响应应为字典列表")
    indexed = defaultdict(list)
    malformed = []
    for number, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get("symbol"), str):
            malformed.append(number)
            continue
        indexed[row["symbol"]].append(row)
    report, accepted = [], {}
    for symbol in requested:
        matches = indexed.get(symbol, [])
        if not matches:
            report.append({"symbol": symbol, "state": "missing"})
            continue
        if len(matches) != 1:
            report.append({"symbol": symbol, "state": "duplicate", "rows": len(matches)})
            continue
        row = matches[0]
        ts = row.get("timestamp")
        fields_ok = (valid_number(row.get("last_price"))
                     and row["last_price"] > 0
                     and isinstance(ts, int) and not isinstance(ts, bool) and ts > 0)
        if not fields_ok:
            report.append({"symbol": symbol, "state": "invalid_fields"})
            continue
        accepted[symbol] = row
        report.append({"symbol": symbol, "state": "accepted"})
    unexpected = sorted(set(indexed) - set(requested))
    return {
        "report": report, "accepted": accepted, "unexpected": unexpected,
        "malformed_row_numbers": malformed,
        "coverage": len(accepted) / len(requested),
        "complete": len(accepted) == len(requested) and not unexpected and not malformed,
    }

synthetic = [
    {"symbol": WATCH[0], "last_price": 100.0, "timestamp": 1796112000000},
    {"symbol": WATCH[1], "last_price": 10.0, "timestamp": 1796112000000},
    {"symbol": WATCH[1], "last_price": 10.1, "timestamp": 1796112000001},
    {"symbol": "AAPL.US", "last_price": 200.0, "timestamp": 1796112000000},
]
result = reconcile(WATCH, synthetic)
assert result["coverage"] == 1 / 3
assert [x["state"] for x in result["report"]] == ["accepted", "duplicate", "missing"]
assert result["unexpected"] == ["AAPL.US"]
print(result["report"])

complete = [
    {"symbol": symbol, "last_price": 20.0, "timestamp": 1796112000000}
    for symbol in reversed(WATCH)
]
assert reconcile(WATCH, complete)["complete"]
```

这段程序把重复标的整个隔离，而不是猜测哪一条更可信。若业务确实允许同一响应中出现不同会话或时点的记录，应先形成明确的选择规则并增加身份字段，而不是在这段快照验收里临时按最大时间戳去重。

`accepted`仅表示本段代码的结构与基本字段通过，不表示实时报价新鲜、单位一致或可交易。数据时效与交易状态需要下一层独立条件，避免一个单词吞掉所有验证范围。

## 4. 接到真实入口时保留错误边界

在用户已有权限的运行环境中，可以将`qd.quotes.get(symbols=WATCH)`返回值交给`reconcile`。SDK 0.1.0的显式名单不超过20个时使用GET，更多标的使用POST，这是客户端行为，不是账号额度说明；也不要根据POST路径推导服务端一定接受任意大名单。

真实调用层应保留HTTP状态和脱敏错误类别。401、403、429分别记录，网络异常也应与合法空列表分开。不要写一个宽泛的`except: return []`：它会让“请求根本失败”变成“名单里没有股票”。

如果某次成功响应仍缺股票，只报告缺失事实及请求条件。停牌、退市、权限过滤或上游异常都可能需要额外证据，不能仅凭缺一行就替用户选一个原因。名单也不应自动缩小，否则下一次覆盖率的分母悄悄变化，看起来总能达到100%。

## 5. 存什么，下一次才能复查

建议保存请求名单版本、请求时间、返回标的集合、重复清单、缺失清单、意外标的和校验规则版本。价格原始记录与验收结果分别保留；有问题的响应不覆盖上一份已通过的研究输入，但展示时必须注明旧数据的观察时间。

小名单可以要求全部通过再计算指标；较大的研究池若允许部分运行，应把实际覆盖数和未覆盖标的显式带到最终结果。不能一边跳过缺失，一边把输出标题写成“全市场排名”。

## 6. FAQ：常见问题

**Q：1. 响应顺序与名单不同，是接口错误吗？**

**A：** 顺序变化本身不构成遗漏证据。按完整`symbol`关联后检查唯一性与字段，不能让列表位置承担身份含义。

**Q：2. 为什么不把缺记录的股票价格填0？**

**A：** 零价会制造不存在的跌幅、估值或排序结果。缺记录应保留为未验收状态，后续筛选明确排除，并输出失败清单。

**Q：3. 有100%覆盖率就能证明全市场无遗漏吗？**

**A：** 只能证明这份显式名单在当前验收规则下被覆盖。研究名单本身的完整性、上市范围以及整池权限不在这个结论内。

该报告只验收明确研究名单中的身份与字段，不代表全市场完整覆盖或报价时效已经通过核验。

## 7. 小结

让请求名单成为稳定分母，以完整标的身份逐行对账，再分别处理重复、缺失、异常结构与HTTP错误。这样得到的覆盖率才可以解释，也不会因为“200成功”而掩盖漏票。

## 8. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
