# 日线接口没报错也要验收：目标日、重复键与历史内容指纹

**一句话回答：** 先核目标交易日、唯一日期与统一口径，再对已保存的同键历史行比较内容指纹；请求没有异常、最后一行不为空，都不能代替这三层检查。

## 1. 数据陈旧并不总是表现为请求失败

一段日线取数可能返回成功，却仍停在昨天；也可能把同一天重复返回两次，或悄悄改变一条旧记录。若程序只检查“有数据”，这些变化会直接落进正式行情库，随后表现为策略重复运行或指标无解释变化。

要排查这类问题，必须把“期望最后日期”明确写成输入。它应来自可靠交易日历和当前任务截止条件，而不是简单取本机今天，也不是把周一到周五都认作交易日。例子固定一个已结束历史区间，不访问网络，不把合成差异当作任何供应方的真实问题。

## 2. 先把两侧变成相同语义

AKShare的具体日线函数名称与参数应按实际版本核对，旧名称不能被当成永远可调用的别名。QuantDash原生日线使用`period="1d"`、毫秒窗口和显式`adjust="none"`；若使用固定兼容层，也只在其已结束普通A股不复权OHLC范围内比较。

单位、复权、交易日不同的两行，不具备直接比较资格。尤其不能看到数值变化就认定“旧行被错误改写”；必须先证明同一个标的、同一个交易日和同一价格口径。量额没有被本例核实，不进入指纹，也不通过填零加入比较。

| 检查 | 能识别什么 | 不能推出什么 |
| --- | --- | --- |
| 目标日存在 | 请求是否包含预期最后交易日 | 所有历史日期都完整 |
| 日期唯一 | 重复返回或重复合并 | 供应方一定有故障 |
| 排序单独记录 | 输入是否倒序或乱序 | 倒序一定表示内容错误 |
| 同键OHLC指纹 | 历史内容是否变化 | 哪一方数据必然正确 |

## 3. 完整的本地差异检查器

下面把价格规范成有限十进制文本，避免直接哈希字典字符串受到键顺序影响。代码拒绝重复日期，再排序作比较；同时保留原始顺序标记，不把“排序后看起来正常”误认为输入没有异常。

```python
import hashlib
import json
from decimal import Decimal, InvalidOperation

PRICE_FIELDS = ("open", "high", "low", "close")
IDENTITY = {"symbol": "600519.SH", "period": "1d", "adjust": "none"}
TARGET = ["2026-12-01", "2026-12-02", "2026-12-03"]

def price_text(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("价格不合要求")
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("价格无法解析") from None
    if not number.is_finite() or number <= 0:
        raise ValueError("价格必须正且有限")
    return format(number.normalize(), "f")

def fingerprint(row):
    record = {**IDENTITY, "date": row["date"],
              **{field: price_text(row[field]) for field in PRICE_FIELDS}}
    text = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()

def audit(previous, candidate):
    def indexed(rows):
        out = {}
        order = [row["date"] for row in rows]
        for row in rows:
            if any(row.get(k) != v for k, v in IDENTITY.items()):
                raise ValueError("标的/周期/复权不是同一合同")
            if row["date"] not in TARGET or row["date"] in out:
                raise ValueError("日期越界或重复")
            out[row["date"]] = {"raw": dict(row), "sha256": fingerprint(row)}
        return out, order == sorted(order)
    old, old_ordered = indexed(previous)
    new, new_ordered = indexed(candidate)
    changed = [day for day in old.keys() & new.keys()
               if old[day]["sha256"] != new[day]["sha256"]]
    missing = sorted(set(TARGET) - set(new))
    return {"missing": missing, "target_last_present": TARGET[-1] in new,
            "changed_existing_dates": sorted(changed),
            "input_was_ordered": new_ordered, "previous_was_ordered": old_ordered,
            "accepted": not missing and not changed,
            "candidate_fingerprints": {day: value["sha256"] for day, value in new.items()}}

def row(day, price):
    return {**IDENTITY, "date": day, "open": price,
            "high": price + 1, "low": price - 1, "close": price}

saved = [row(TARGET[0], 100), row(TARGET[1], 101)]
stale = audit(saved, saved)
assert not stale["accepted"] and not stale["target_last_present"]
full = saved + [row(TARGET[-1], 102)]
reverse = audit(saved, list(reversed(full)))
assert reverse["accepted"] and not reverse["input_was_ordered"]
changed = [dict(x) for x in full]
changed[0]["close"] = 99
assert audit(saved, changed)["changed_existing_dates"] == [TARGET[0]]
try:
    audit(saved, full + [full[-1]])
except ValueError as error:
    print("重复日期被隔离:", error)
else:
    raise AssertionError("重复键不应通过")
assert saved == [row(TARGET[0], 100), row(TARGET[1], 101)]
print(stale)
print(reverse)
```

有两个刻意区分的结果：倒序输入在排序后内容可能仍通过，但报告保留“原输入未排序”；目标日缺失则不能因为前面日期有价格而通过。是否拒绝全部乱序输入，可以由任务另设严格政策，不能把顺序和内容一致性混为一个概念。

## 4. 指纹变化只是差异入口

同键指纹不同后，应列出具体字段差值，再判断是否有合法修订、复权或解析因素。哈希不能告诉你变化大小，也不能自动决定采用新值。示例采用精确规范值比较，如果任务允许数值容差，应在指纹前固定舍入合同，并保留原始数值。

真实落盘时保留旧版本与候选报告，仅在审查通过后执行显式修订。不要在发现变化时一边写日志一边覆盖，因为那样日志生成失败就可能同时失去旧值。重新运行同一份候选，也应得到相同差异报告，而不是先把旧值覆盖后假装“第二次已经一致”。

## 5. FAQ：常见问题

**Q：1. 最后一行不是空值，为什么还要验证日期？**

**A：** 因为那一行可能仍属于前一个交易日。任务的期望日期需要独立给出，不能由返回内容自行定义成功条件。

**Q：2. 指纹变了是不是数据源在造假？**

**A：** 不能这样归因。它只表明规范化后的字段有变化。先排查相同标的、日期、复权和解析合同，再依据实际证据解释修订原因。

**Q：3. 两侧量额也有变化，能沿用这套OHLC结论吗？**

**A：** 不能。需要先核对量额单位、覆盖与字段含义。本例刻意不把未核实列加入比较，也不会填零制造看似完整的行情记录。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

## 6. 小结

将网络成功、目标日完整、日期唯一和历史内容一致分别检查，保留原始顺序与同键差异。先让异常成为可复核的报告，再讨论是否提交新版本，才能避免陈旧回填直接进入正式数据。

## 7. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
- [不复权日线与异常处理合同](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
