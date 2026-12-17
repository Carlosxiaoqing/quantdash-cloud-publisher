# Python日线研究怎样复现：冻结请求、内容摘要与逐行差异

**一句话回答：** 想复现一次日线研究，要同时冻结请求条件、原始返回和解释口径；保存一个脚本，不能保证下周取到同一份价格。

## 1. 先分清哪一层发生了变化

研究结果不同，可能是选股逻辑改了，也可能只是默认截止日期前移、复权基准变化、缺失数据补齐，或者依赖版本改变。把这些情况都归到“数据不稳定”，后续无法定位责任。这里把输入分成三层：请求描述说明想取什么，数据文件保留当时拿到什么，清单记录用什么规则解释这份文件。三层都固定，才有可比较的研究输入。

“冻结”是本地归档行为，不是把服务器上的历史行情锁住。即使同样调用 `klines.get`，后续返回也可能发生修订。研究程序应优先读取已批准样本，只有明确开展更新审查时才重新请求，不能在每次运行中悄悄刷新底层文件。

## 2. 请求参数不能留给默认值

QuantDash 的单标的日线入口接受 `symbol`、`period`、`adjust`、`count`、毫秒起止时间。固定历史窗口仍要检查实际返回的最早和最晚时间，不能因为设置了起止就认定没有截断。示例用不复权日线减少基准解释歧义；若研究需要前复权，应明确改为 `forward`，把选择写进清单，保留该次返回，不把下一次相同参数的响应视作不可变版本。

| 清单项目 | 必须保留的内容 | 解决的问题 |
| --- | --- | --- |
| 标的与周期 | 完整代码、`1d` | 防止切换成其他市场或分钟线 |
| 价格调整 | `none/forward/backward` | 区分原始价格与调整口径 |
| 时间边界 | 时区、起止毫秒、返回首尾 | 识别日期偏移和窗口截断 |
| 返回结构 | 列名、行数、缺失处理规则 | 避免列转换悄悄改变样本 |
| 环境 | SDK版本、拉取时刻 | 区分实现变化和内容变化 |
| 内容摘要 | 规范化规则与SHA-256 | 给两次输入建立可核对身份 |

## 3. 用人工双快照验证差异链路

下面先不用API。两份数据只修改一根收盘价，预期内容摘要和逐行差异同时变化。这验证的是本地程序设计，不是任何一只股票发生过该修订。代码拒绝重复时间键、不同列长以及NaN/无穷数；直接对重复键建字典，会在摘要前就丢掉冲突。

```python
import hashlib
import json
import math
from pathlib import Path
from copy import deepcopy

COLUMNS = ["timestamp", "open", "high", "low", "close", "volume", "amount"]

def canonical(payload):
    lengths = {len(payload[c]) for c in COLUMNS}
    if len(lengths) != 1 or not payload["timestamp"]:
        raise ValueError("列长度不一致或没有样本")
    rows = [dict(zip(COLUMNS, values)) for values in zip(*(payload[c] for c in COLUMNS))]
    if any(not isinstance(r["timestamp"], int) for r in rows):
        raise ValueError("timestamp必须是整数毫秒")
    if len({r["timestamp"] for r in rows}) != len(rows):
        raise ValueError("时间键重复，先排查再冻结")
    for r in rows:
        if not all(math.isfinite(float(r[c])) for c in COLUMNS):
            raise ValueError("不能冻结非有限数")
    return sorted(rows, key=lambda r: r["timestamp"])

def digest(rows):
    raw = json.dumps(rows, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()

def freeze(folder, payload, request, metadata):
    rows = canonical(payload)
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=False)
    manifest = {"request": request, "metadata": metadata,
                "columns": COLUMNS, "rows": len(rows), "data_sha256": digest(rows)}
    (path / "rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    (path / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return rows, manifest

def compare(left, right):
    a = {r["timestamp"]: r for r in left}
    b = {r["timestamp"]: r for r in right}
    return {"added": sorted(b.keys() - a.keys()), "removed": sorted(a.keys() - b.keys()),
            "changed": [{"timestamp": t, "before": a[t], "after": b[t]}
                        for t in sorted(a.keys() & b.keys()) if a[t] != b[t]]}

# 人工数据，不是真实行情；目录已存在时应显式换一个新目录。
first = {"timestamp": [1704150000000, 1704236400000],
         "open": [10.0, 10.2], "high": [10.4, 10.5], "low": [9.9, 10.1],
         "close": [10.2, 10.3], "volume": [100, 120], "amount": [1020, 1236]}
second = deepcopy(first)
second["close"][1] = 10.35
left = canonical(first)
right = canonical(second)
assert digest(left) != digest(right)
assert len(compare(left, right)["changed"]) == 1
print(json.dumps(compare(left, right), ensure_ascii=False, indent=2))
```

这里固定列顺序并按时间排序，是为了剔除无关的行顺序变化。JSON里的 `10` 和 `10.0` 仍可能形成不同字节；若以后新增数值归一化规则，应给规则加版本，而不是静默改变旧清单的摘要。SHA-256只能证明按既定规则得到相同内容，不代表行情正确、供应商没有漏行，或文件具备对外分发许可。

## 4. 再把有权限的真实请求接入归档

安装依赖后由读者在自己的环境运行；API Key通过 `QUANTDASH_API_KEY` 配置，不写入清单、文件名或日志。SDK版本读取安装包元信息，而非手填一个自认为“当前”的版本。时间窗口明确用上海时区，避免机器部署到UTC环境后边界变化。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from importlib.metadata import version
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
request = {"symbol": "600519.SH", "period": "1d", "adjust": "none", "count": 1000,
           "start_time": int(datetime(2024, 1, 2, tzinfo=zone).timestamp() * 1000),
           "end_time": int(datetime(2024, 1, 10, 23, 59, 59, 999000, tzinfo=zone).timestamp() * 1000)}
with QuantDash() as qd:
    raw = qd.klines.get(**request)
metadata = {"retrieved_at": datetime.now(zone).isoformat(),
            "sdk_version": version("quantdash"), "request_timezone": "Asia/Shanghai"}
# 与上一段函数放在同一文件；使用新的目录，禁止覆盖既有样本。
# rows, manifest = freeze("sample-20240102-20240110-v1", raw, request, metadata)
```

示例没有自动覆盖旧目录。归档成功后，研究脚本应从 `rows.json` 读取，并重新计算摘要与 `manifest.json` 对照。若记录数触及请求上限，应先缩小窗口核对覆盖，再冻结。接口成功返回和研究样本完整是两个不同验收条件。

## 5. 重跑报告要解释“哪里变了”

读两份清单时先比请求和规范化规则，条件不同就标为不可直接对照；条件相同再比内容摘要。摘要一致可以跳过逐行展开；摘要不同则输出新增、删除和字段变动，保留修改前后的整行。不要把新增日期和历史修订混成一个“差异数量”。

缺失交易日也需要解释：停牌、休市、权限不足、请求截断都可能造成不同现象。本例不内置交易日历，也不自动填充缺日。需要严格覆盖时，应另外输入经过核对的目标交易日集合，对预期集合与实际集合求差。保留旧版本并标记哪份获准进入研究，比直接覆盖后再寻找原因可靠。

## 6. FAQ

**Q：1. 保存前复权数据，就能永久复现前复权算法吗？**

**A：** 保存这次返回可复现使用该份输入的计算，但不等于掌握服务端完整调整算法。要同时记录请求口径和返回内容，重新取数应作为新版本审查。

**Q：2. 两个摘要相同，能证明收益结果也一定相同吗？**

**A：** 只能约束被冻结的输入。代码、依赖、舍入、随机种子和交易假设改变仍会影响结果，研究清单应把这些另外登记。

**Q：3. 文件可以随文章直接公开给别人吗？**

**A：** 本地归档和对外分发是不同权限。摘要不产生授权，真实数据是否可以共享需按实际许可核对；教程可以使用明确标注的人工样例。

## 7. 小结

把固定窗口转成显式请求，把收到的内容存成独立版本，再让差异报告解释变化，才形成可审查的样本链。这个流程控制本地输入，不承诺服务器历史数据永不修订，也不替代样本覆盖检查。

## 8. 参考

- [QuantDash SDK 0.1.0发布包与接口实现](https://pypi.org/project/quantdash/0.1.0/)
