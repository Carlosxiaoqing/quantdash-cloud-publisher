# 同一份日线研究为什么下周变了？先证明你用的是同一份样本

**一句话回答：** 两次跑同一个Python文件，不等于做了同一项研究；先证明输入样本没变，再比较结果才有意义。

## 1. 为什么“脚本没改”仍然不够

设想一个研究笔记写着“取最近一千根日线”。下周打开笔记，最近的截止日期已经改变；即使一行策略代码也没动，实际研究对象也不同。另一个容易混淆的情况是历史窗口固定，但前复权基准、缺失记录或某个价格被更新了。我们需要的是能回答“当时究竟使用了什么”的证据，而不是一次接口调用看起来正常。

可复现性至少包含三个问题：窗口和口径是不是同一套，拿到的每一行是不是同一份，运行这些行的程序环境是否相同。本文只解决前两项并登记环境版本；不会用一个内容摘要替代完整的实验管理。这里说的冻结是保留本地文件，服务端并没有因此获得一个可查询的不可变历史版本号。

## 2. 在重新请求之前，先定义比较对象

对于 `600519.SH` 的一个固定历史区间，记录完整代码、日线周期、调整方式以及上海时区转换出的起止毫秒。还要登记 `count`，因为数量约束可能让看似宽阔的区间只返回其中一部分。不能从“响应非空”跳到“区间完整”。真实覆盖需依据返回首尾及经过核实的交易日集合检查，缺失不自动按上一日价格补平。

下面这张表说明两次结果不同时应先查哪一层，而不是立即把差异归因于策略。

| 观察到的变化 | 优先核对 | 处理方式 |
| --- | --- | --- |
| 只多了最近日期 | 是否用了相对窗口 | 新样本版本，不能直接称同窗重跑 |
| 历史某一日变价 | 调整标签与历史修订 | 输出前后字段，保留两版 |
| 股票或日期变少 | 覆盖、权限、截断 | 列出缺项，暂缓研究结论 |
| 摘要没变但结果不同 | 研究代码和环境 | 样本之外继续定位 |

## 3. 一根收盘价改变，应留下什么痕迹

先构造两份只有一处不同的人工日线，完全不需要调用行情。规范化流程只接受同长度列、整数时间键和有限数，重复键立即报错。按时间排序后计算内容摘要，再以时间键展开字段差异。输出应该能让人定位是哪一行变了，而不是只显示“文件不一致”。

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

这段示例没有声称发生过真实价格修订。两个断言表达了程序验收条件，读者可以在离线环境自行验证。排序会排除行顺序噪声，却没有自动消除数字表示差异；一旦把 `10.0` 改为字符串或改变舍入规则，摘要也可能变化。因此清单还需记录规范化规则版本，规则升级不要覆盖以前的身份。

## 4. 有账户权限时，怎样保存一次真实输入

QuantDash的客户端接受明确的周期、调整类型和毫秒边界，能够把请求写成可审查对象。默认返回是列式字典，正好可以在DataFrame转换前保留。下面仅展示读者自行取数的接线方式，Key从环境读取，采样时间和SDK安装版本另存元信息。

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

将它与上节函数放在一个文件后，可取消最后一行注释写入新目录。目录已存在就停止，避免把昨日样本替换掉。写好以后，下次研究读本地 `rows.json` 并核对摘要，刷新行情只能走另一个显式步骤。这样研究重复运行与数据更新就有了清楚边界。

## 5. 冻结之后仍要保留哪些疑问

冻结文件只是把观测固定，不会让错误内容自动变正确。漏掉一日、误选复权、数量单位解释错误，都能被完好地保存下来。所以内容身份检查之后还要做样本质量检查。若拿到的行数恰好等于请求上限，优先检查是否截断，不能直接当作完整窗口。

同理，SHA-256不授予分享行情的权利，也不说明来源许可。需要给他人复现时，可以交付人工样例、参数和处理代码；真实文件能否传播需另行确认。跨机器复算还应登记Python、相关依赖、策略版本及随机因素，这些信息不在行情接口的职责之内。

输入摘要不代表数据正确或拥有分发许可；它只能约束采用同一规范化规则的本地样本。

## 6. FAQ

**Q：1. 固定开始和结束日期，为什么还需要保存数据？**

**A：** 同一窗口仍可能收到更新后的内容，也可能因权限或数量设置得到不同覆盖。保存当时实际收到的行，才能检查差异发生在哪一层。

**Q：2. 要不要为了摘要一致，把所有价格先四舍五入？**

**A：** 不宜为了掩盖差异而改值。确有业务精度规则时应明确版本，保留转换前输入，并把“按该精度相同”与“原始内容相同”区分开。

**Q：3. 本地冻结是否等价于供应商保证历史不变？**

**A：** 没有这种等价关系。本地版本使自己的计算输入可核对，服务端历史修订政策和版本查询能力需要独立依据。

## 7. 小结

先固定比较对象，再给内容建立身份，最后解释新增、缺失和改值。研究复现的关键是能追溯输入与选择；接口调用成功，只是这条链路的起点。

## 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
