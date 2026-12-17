# 零成交、缺字段和旧快照：给行情输入加一份可解释的质量报告

**一句话回答：** 先确认标的与时间，再分别解析字段的缺失、空值、非法值和有效零值；质量报告保留原值和原因，不把零成交当停牌，也不对未知单位自动换算。

## 1. 同样显示0，背后可能是四种输入

行情表中的`0`可能是真实返回的零成交，也可能是`None`被填零、字段没返回被补零，或一个无法解析的字符串在清洗时变成0。后面三种情况一旦混进筛选器，程序就无法区分市场观察与数据处理产物。

本文以QuantDash快照字段为输入，使用`volume`、`last_price`、`timestamp`以及可选的`ext.turnover_rate`。SDK 0.1.0的模型把换手率放在可选扩展中；转DataFrame时使用`ext.`前缀，且空的可选扩展值不一定生成列。因此，检查一整列是否存在和检查某一行是否缺值都很必要。

成交量字段的存在并不能证明所有市场计量单位一致。本文只检查有限数值、符号与缺失状态，不把股换成手，也不将原始量额与其他来源直接比较。零成交本身不足以证明停牌，相关状态还需要独立资料。

## 2. 先确定每个字段的角色

| 字段 | 在本例中的规则 | 缺少时如何处理 |
| --- | --- | --- |
| `symbol` | 非空、与预期标的一致 | 整条不能用于该标的 |
| `timestamp` | 正整数毫秒，年龄不过本地阈值 | 时间可信度未通过 |
| `last_price` | 有限且严格大于0 | 不进入价格计算 |
| `volume` | 有限且不小于0 | 不能做成交量判断 |
| `ext.turnover_rate` | 可选有限非负值 | 报可选字段缺失，不编造0 |

字段规则不能一概而论。价格为0与成交量为0在本地合同下有不同含义；换手率缺失也不一定需要拒绝只依赖价格的任务。最好根据任务的必需字段生成通过结论，而不是所有列共用一条`dropna`或`fillna(0)`。

## 3. 完整的离线解析示例

以下程序使用一个唯一哨兵区分“键不存在”与“键存在但为null”，还拒绝Python布尔值，因为`True`虽然可被当成整数1，却不是合法的价格或成交量。示例只处理合成记录，不访问接口。

```python
import math

MISSING = object()

def parse_number(value, allow_zero):
    if value is MISSING:
        return {"state": "missing", "value": None}
    if value is None:
        return {"state": "null", "value": None}
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return {"state": "invalid_type", "value": None}
    if not math.isfinite(value):
        return {"state": "not_finite", "value": None}
    if value < 0 or (value == 0 and not allow_zero):
        return {"state": "outside_local_contract", "value": None}
    return {"state": "valid_zero" if value == 0 else "valid", "value": value}

def inspect(row, expected, observed_ms, max_age_ms=15000):
    issues = []
    if row.get("symbol") != expected:
        issues.append("symbol_mismatch")
    ts = row.get("timestamp")
    if isinstance(ts, bool) or not isinstance(ts, int) or ts <= 0:
        time_state = "invalid_timestamp"
    else:
        age = observed_ms - ts
        time_state = ("future_clock" if age < -1000 else
                      "stale" if age > max_age_ms else "within_age_rule")
    if time_state != "within_age_rule":
        issues.append(time_state)
    ext = row.get("ext", MISSING)
    turnover = ext.get("turnover_rate", MISSING) if isinstance(ext, dict) else MISSING
    fields = {
        "last_price": parse_number(row.get("last_price", MISSING), False),
        "volume": parse_number(row.get("volume", MISSING), True),
        "turnover_rate": parse_number(turnover, True),
    }
    valid_states = {"valid", "valid_zero"}
    for name in ("last_price", "volume"):
        if fields[name]["state"] not in valid_states:
            issues.append(name + ":" + fields[name]["state"])
    return {"raw": dict(row), "fields": fields, "time_state": time_state,
            "required_fields_ok": not issues, "issues": issues}

t = 1796112000000
base = {"symbol": "600519.SH", "timestamp": t, "last_price": 100.0, "volume": 0}
zero = inspect(base, base["symbol"], t + 1000)
missing = inspect({k: v for k, v in base.items() if k != "volume"}, base["symbol"], t + 1000)
stale = inspect(base, base["symbol"], t + 30000)
bad = inspect({**base, "volume": float("nan")}, base["symbol"], t + 1000)
assert zero["required_fields_ok"] and zero["fields"]["volume"]["state"] == "valid_zero"
assert zero["fields"]["turnover_rate"]["state"] == "missing"
assert not missing["required_fields_ok"] and not stale["required_fields_ok"]
assert bad["fields"]["volume"]["state"] == "not_finite"
for result in (zero, missing, stale, bad):
    print(result["time_state"], result["fields"], result["issues"])
```

报告有意保留`raw`，便于复查。展示时可以把“缺字段”显示成短横线，但存储时不能把它写回数值0。对于非有限值，后续导出JSON也应采用合法的空值及独立错误状态，不能将`NaN`当作跨系统通用数字。

## 4. 把质量要求交给具体任务

一个只按价格变化展示的观察表，可以允许换手率为空；一个以换手率筛选的程序则不能。可以从同一份字段报告派生两份任务结论，避免为了方便展示而删除其他任务需要的缺失证据。

类似地，休市时的旧快照与盘中超龄记录应在更上一层区分。本例使用的是明确传入的观察时间与本地阈值，没有声称已接入交易日历。15秒仅为演示规则，不是官方更新保证，也不能从记录超龄直接归因为供应商异常。

连接真实SDK时，建议先保留字典列表的原始`ext`，再决定是否转成表。若直接使用DataFrame，应使用`ext.turnover_rate`这一实际展开列名，并处理整列不存在的情况；不能假设所有市场都提供相同扩展字段。

## 5. FAQ：常见问题

**Q：1. 成交量为0时，这条记录应该删掉吗？**

**A：** 不应仅因0就删除。先验证标的、时间和数值合同，再依据具体任务解释。它不自动说明停牌，也不代表无效字段。

**Q：2. 为什么字符串“0”和数字0不一起接受？**

**A：** 本例采用明确的数值合同，字符串单独报类型问题。若实际来源契约允许数字字符串，可以增加显式转换步骤，但保留转换前原值，并拒绝空串和任意猜测。

**Q：3. 缺少换手率，会不会连价格观察也失败？**

**A：** 取决于任务依赖。可选字段缺失应显示出来，但不能替不依赖它的任务制造假故障；依赖换手率的筛选则必须等待有效值，不能补零通过。

## 6. 小结

数据可信度不是给整张表贴一个分数，而是保留每个字段的原始状态、时间条件及任务依赖。零值可以合法，缺失需要解释；将二者分开，才能避免清洗过程制造行情事实。

## 7. 参考

- [QuantDash SDK 0.1.0字段模型与DataFrame转换](https://pypi.org/project/quantdash/0.1.0/)
