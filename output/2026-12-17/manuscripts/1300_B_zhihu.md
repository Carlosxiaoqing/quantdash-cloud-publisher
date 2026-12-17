# 三只股票返回三条行情，为什么仍然可能漏掉其中一只？

**一句话回答：** 因为三条记录可能属于两只股票；确认名单覆盖，要逐只按完整股票代码对账，而不是比较列表长度。

## 1. 从一个很容易忽略的错配说起

你的列表有沪、深、京三只股票，程序请求后也收到三条记录，于是认为全部成功。实际上，其中一只出现了两次，另一只没有返回。如果再把两个列表按位置拼起来，一条正确的价格就会被配到错误的股票上。

这种错误往往不会报异常，甚至比网络失败更难被察觉。网络失败让人停下来排查，错配却可能直接进入排行榜。真正需要证明的是“这份名单中的每个成员，都对应一条符合条件的记录”，而不是“接口给了我一些数据”。

QuantDash SDK 0.1.0的显式名单快照接口提供`symbol`字段，足够作为这一层的关联身份。这里使用三个合成标的标签示范结构检查，并不宣称三个市场在本次已实际取数，也不把这份名单叫作全市场。

## 2. 一个结论应当附带两个清单

第一份是没有通过验收的请求成员，包括未返回、重复返回和字段不合格。第二份是意外出现的标的，它们并不因为有价格就应该被加入你的研究池。名单的定义权不能由一次响应悄悄接管。

| 项目 | 应如何处理 | 对最终结论的影响 |
| --- | --- | --- |
| 返回顺序变化 | 按`symbol`重新关联 | 不必判失败 |
| 同股出现两次 | 保留两份原始记录并隔离 | 该股暂不算通过 |
| 请求成员缺失 | 列入缺失名单 | 覆盖分母保持原名单 |
| 多出其他股票 | 单独报告意外成员 | 不能扩大候选池 |
| 时间或价格字段不合要求 | 报字段错误 | 不得补0后继续算 |

对于只看几只自选股的任务，最容易解释的规则是“全部通过才更新观察表”。如果你愿意接受部分覆盖，也要把缺失清单带到最终展示，避免剩下两只股票的排序被读成原来三只的完整结果。

## 3. 把验收写成可解释的数据

下面是可以独立阅读的离线例子。记录中的价格与时间戳全部为手写数据，用来演示身份错位，不代表真实行情。程序不调用网络，也不会把缺失股票改成0价。

```python
from collections import Counter
from math import isfinite

names = ["600519.SH", "000001.SZ", "920002.BJ"]
response = [
    {"symbol": names[1], "last_price": 10.0, "timestamp": 1796112000000},
    {"symbol": names[0], "last_price": 100.0, "timestamp": 1796112000000},
    {"symbol": names[1], "last_price": 10.2, "timestamp": 1796112000001},
]

def evaluate(wanted, records):
    if not wanted or len(set(wanted)) != len(wanted):
        raise ValueError("研究名单为空或重复")
    if any(not isinstance(r, dict) or not isinstance(r.get("symbol"), str)
           for r in records):
        raise ValueError("响应中有无法识别的记录")
    counts = Counter(r["symbol"] for r in records)
    accepted, problems = {}, []
    for symbol in wanted:
        number = counts[symbol]
        if number != 1:
            problems.append((symbol, "missing" if number == 0 else "duplicate"))
            continue
        row = next(r for r in records if r["symbol"] == symbol)
        value, ts = row.get("last_price"), row.get("timestamp")
        valid = (isinstance(value, (int, float)) and not isinstance(value, bool)
                 and isfinite(value) and value > 0
                 and isinstance(ts, int) and not isinstance(ts, bool) and ts > 0)
        if not valid:
            problems.append((symbol, "invalid_fields"))
        else:
            accepted[symbol] = row
    extras = sorted(set(counts) - set(wanted))
    return {"accepted": accepted, "problems": problems, "extras": extras,
            "coverage": len(accepted) / len(wanted)}

out = evaluate(names, response)
assert len(response) == len(names) == 3
assert out["coverage"] == 1 / 3
assert out["problems"] == [(names[1], "duplicate"), (names[2], "missing")]
print("通过的标的:", sorted(out["accepted"]))
print("尚未通过:", out["problems"])
```

一个重要细节是，重复记录没有被“最后一条覆盖前一条”。如果你不知道它们为什么重复，按时间戳挑一条也未必正确。先保留异常，才有机会判断是取数重试、会话混用，还是供应方返回了不同状态。

## 4. 少了一只，并不自动等于它停牌

缺记录是观察，停牌是原因判断。原因还可能涉及请求格式、标的权限、标识映射或上游数据问题。缺少额外证据时，报告“未返回”比给出一个听起来合理的原因更准确。

HTTP错误也应在进入数据验收前单独记录。403不是一张合法的空快照表，401也不等于当天没有交易。若把各种异常统一转成空列表，读者最后看到的都是“没有结果”，排查请求身份与排查数据内容就混在一起。

接入实际SDK时，可以在已有授权的环境中，把`qd.quotes.get(symbols=names)`的返回交给同一套验收函数。调用是否成功、账号是否覆盖研究名单，仍以真实运行结果为准。接口里支持名单参数，不是免费范围或全部标的可访问的证明。

## 5. 记录覆盖率，也要保留失败的分母

假设请求了30只股票，只有28只通过。不要先把缺失的两只从名单删掉，再宣布28/28。应保存原始名单版本、当次返回集合、验收规则和28/30，同时把两只的具体状态展示出来。

若任务继续使用上一份已通过数据，应清楚标注旧观察时间，不把缓存结果混作本次响应。若直接停止更新，也保留失败清单，避免下一次任务把相同问题重新解释成“今天刚发生”。这份记录比一行总数更有维护价值。

## 6. FAQ：常见问题

**Q：1. 只查两只股票，也要这么麻烦吗？**

**A：** 小名单更适合要求逐只通过。代码可以很短，但标的身份、唯一性与缺失状态最好不要省，否则一次错误关联就会影响一半结果。

**Q：2. 能不能自动重试没返回的股票？**

**A：** 先保留原始失败事实，再根据实际错误类别和服务规则决定。不能把无权限、参数错误或合法空结果都当成瞬时网络故障，反复请求也不替代解释。

**Q：3. 覆盖100%之后还有什么需要核查？**

**A：** 这里仍没有证明报价新鲜、单位口径正确或研究名单具备市场代表性。每一层检查应写清自己的边界，避免把一个通过标记当作所有条件成立。

## 7. 小结

用股票身份关联，保留固定请求分母，把遗漏和重复显式交给读者。这样即使接口返回200，观察表也不会在没有提示的情况下漏掉成员。

## 8. 参考

- [QuantDash SDK 0.1.0接口实现](https://pypi.org/project/quantdash/0.1.0/)
