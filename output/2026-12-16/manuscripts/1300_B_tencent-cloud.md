# 量化脚本长期运行前，数据源需要通过的六项检查

**一句话回答：** 长期运行需要验证可用性、错误语义、频率预算、数据一致性、跨市场合同和维护成本，而不是把某次取数成功或某种SDK架构当作全年稳定的保证。

## 1. 稳定性应当测量什么

手动研究可以发现错误后重跑，服务器上的定时扫描却可能在无人关注时中断。若取数失败被识别成“没有股票符合条件”，后续报告看起来正常，实际上整轮研究已经失效。因此，数据源评估要从系统结果倒推：哪一类错误会让结果不可信，多久需要报警，哪些数据允许延后补齐。

公开网页接口、正式API、SDK只是访问形式，不直接决定可用性高低。网页来源可能受到上游改版和访问限制影响；API同样可能出现鉴权失效、权限变化、限频、网络超时与服务端故障。是否有版本公告、状态页、变更记录、错误码和支持路径，都应纳入验证，不宜用供应商星级表替代实测。

先写一份固定测试合同，例如指定股票、已结束的日期区间、不复权日线、相同必需字段和明确的请求间隔。不同来源若查询的市场、周期或历史范围不同，成功率和耗时不能直接放在一张表中比较。

下面是一个有限次数的探测器，只记录运行事实，不内置任何供应商优劣结论。示例默认不附带真实取数函数；接入后仍须遵守账号限频规则。探测器中的等待也计入整体预算。

```python
import json
import statistics
import time
from datetime import datetime, timezone


def probe(fetch, validate, name, rounds=5, interval=5.0):
    if rounds < 1 or interval < 0:
        raise ValueError("次数或间隔不合法")
    records = []
    for i in range(rounds):
        started = time.perf_counter()
        item = {"source": name, "round": i + 1,
                "observed_at": datetime.now(timezone.utc).isoformat()}
        try:
            frame = fetch()
            validate(frame)
            item.update(status="valid", rows=len(frame))
        except Exception as exc:
            # 不记录完整异常文本，避免URL、令牌或响应体泄露
            item.update(status="failed", error_type=type(exc).__name__)
        item["seconds"] = time.perf_counter() - started
        records.append(item)
        if i + 1 < rounds:
            time.sleep(interval)
    valid_times = [x["seconds"] for x in records if x["status"] == "valid"]
    summary = {"rounds": rounds, "valid": len(valid_times),
               "failed": rounds - len(valid_times),
               "median_valid_seconds": statistics.median(valid_times) if valid_times else None,
               "total_request_seconds": sum(x["seconds"] for x in records)}
    print(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2))
    return summary, records


def validate_prices(frame):
    required = {"timestamp", "open", "high", "low", "close"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("缺少有效日线")
    if frame["timestamp"].isna().any() or frame["timestamp"].duplicated().any():
        raise ValueError("时间戳缺失或重复")
    for c in ("open", "high", "low", "close"):
        values = frame[c].astype(float)
        if values.isna().any() or values.isin([float("inf"), -float("inf")]).any():
            raise ValueError("价格不是有限数值")
```

五轮或一百轮都只是观测样本。平均耗时只来自成功请求时，还需要单列失败耗时、重试次数和超时分布；不能把少量成功请求的中位数称为全年服务水平。也不要为了增加样本，在生产账号上持续高频探测。

## 2. 失败必须与合法空结果分开

空DataFrame可能表示休市、查询范围没有交易、标的没有覆盖，也可能来自上游响应异常。应用层应根据任务合同判断，而不是看到`len(frame)==0`就输出“策略没有机会”。

可以把执行结果分为四类：有效有数据、有效无匹配、输入或权限失败、暂时性取数失败。只有数据通过字段、时间、覆盖检查之后，筛选出零行才属于“有效无匹配”。整轮取数失败时，应保存失败状态并阻止下游生成正常报告。

| 现象 | 先检查 | 处理原则 |
| --- | --- | --- |
| 参数错误或标的格式错误 | 文档、代码及范围 | 修复输入，通常不重复请求 |
| 401/403 | 密钥有效性与接口权限 | 停止此账号请求并记录错误 |
| 429 | 返回的等待规则与频率预算 | 遵守服务端要求，不靠增加并发绕过 |
| 网络超时或部分5xx | 是否允许重试、总时间预算 | 有限退避，仍失败则明确终止 |
| 返回空表 | 交易日、标的、历史覆盖 | 与预期空结果核对后再决定 |

QuantDash 0.1.0客户端提供`timeout`和`max_retries`配置，并将请求失败映射成异常；这可以作为工程工具，不能保证所有业务错误都能自动恢复。客户端源码中的重试判断与实际服务端错误合同还需一起检查。其他库也应按所用具体接口验证，不把一个端点的行为推广到整个项目。

## 3. 并发、批量和重试共享同一个预算

批量入口减少应用代码，不等于没有请求拆分。QuantDash SDK的批量工具会把标的列表分块，用线程池获取多个块；默认实现中可以配置`batch_size`与`max_workers`。若某个future抛异常，调用者仍可能收到异常，不能仅根据说明文字推断“失败块永远不会影响整批”。

下面显式限制并发和重试，便于把实际请求负载纳入验收。`symbols`取少量示例标的，并不代表账户拥有全部历史或市场权限：

```python
from quantdash import QuantDash

symbols = ["600519.SH", "000001.SZ"]
with QuantDash(timeout=15.0, max_retries=2) as qd:
    frames = qd.klines.batch(
        symbols, period="1d", count=100, adjust="none",
        to_dataframe=True, max_workers=2, batch_size=20,
        show_progress=False,
    )
missing = sorted(set(symbols) - set(frames))
if missing:
    raise RuntimeError(f"返回缺少{len(missing)}个请求标的")
for symbol in symbols:
    validate_prices(frames[symbol])  # 使用前一节的校验函数
```

在这个配置下，每个可重试请求最多发生首次尝试加两次重试。若外层又包三次“整批重跑”，潜在负载会再次放大。总耗时还包括线程调度、网络等待和退避，不能简单把`timeout=15`解释为整轮只会运行15秒。

批量结果必须核对请求集合与返回集合，逐标的记录缺失、空表及最后交易日期。一批返回了199个键，而请求有200个，不能只记录“API成功”。并发参数是客户端能力，实际允许的并发和调用量以服务合同为准。

## 4. 一致性检查要固定历史区间和比较对象

盘中快照两次不同通常是正常的，前复权历史随锚点或公司行动变化也可能重新计算。评估一致性时，应固定已结束区间、价格调整方式、字段集合及查询版本。先按主键排序，再计算指纹，否则行顺序变化也会被误认成数值变化。

```python
import hashlib
import time
import pandas as pd


def canonical_digest(frame):
    cols = ["timestamp", "open", "high", "low", "close"]
    if not set(cols).issubset(frame.columns):
        raise ValueError("缺少比较字段")
    f = frame.loc[:, cols].copy()
    f["timestamp"] = pd.to_numeric(f["timestamp"], errors="raise")
    if f["timestamp"].isna().any() or f["timestamp"].duplicated().any():
        raise ValueError("时间戳无效")
    for c in cols[1:]:
        f[c] = pd.to_numeric(f[c], errors="raise")
    if f.isna().any().any() or f[cols].isin([float("inf"), -float("inf")]).any().any():
        raise ValueError("比较对象包含缺失或无穷值")
    content = f.sort_values("timestamp").to_csv(index=False, float_format="%.12g")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def check_repeatability(fetch, rounds=3, interval=10):
    if rounds < 1 or interval < 0:
        raise ValueError("参数不合法")
    fingerprints = []
    for i in range(rounds):
        fingerprints.append(canonical_digest(fetch()))
        if i + 1 < rounds:
            time.sleep(interval)
    return {"runs": rounds, "distinct": len(set(fingerprints)),
            "all_equal": len(set(fingerprints)) == 1}
```

相同指纹只表示所选字段和序列化规则下相同。出现差异后应进一步输出首个不同日期、具体列和绝对差值，而不是仅凭哈希给出“某个来源不可靠”。若服务会修订历史，保存查询时间及修订原因，明确研究流程是冻结快照还是采用最新修订。

## 5. 跨市场统一的是调用形态，不是交易规则

同一个方法可以接收不同市场代码，确实有助于复用取数与字段校验代码。例如SDK示例使用`600519.SH`、`AAPL.US`与`0700.HK`。但统一方法名并不统一交易日历、货币、最小报价单位、是否包含盘前盘后以及时间戳归属。

```python
from quantdash import QuantDash

with QuantDash(timeout=15.0, max_retries=1) as qd:
    frames = {
        symbol: qd.klines.get(symbol, period="1d", count=100,
                              adjust="none", to_dataframe=True)
        for symbol in ["600519.SH", "AAPL.US", "0700.HK"]
    }
for symbol, frame in frames.items():
    print(symbol, len(frame), list(frame.columns))
```

这段代码只展示统一入口，不证明三个市场均在当前账号权限内，也不意味着三张表可以直接按“第几行”相减。做跨市场收益比较前，应转换为各市场交易日期，再明确共同日期或滞后规则，避免用一个市场尚未发生的收盘价解释另一个市场的信号。

## 6. 维护成本用记录衡量

“每周维护零分钟”不是可继承的产品能力。应记录接口升级次数、字段变更、权限处理、缺数补齐、告警误报和恢复耗时，再与任务价值比较。开源库、积分制服务与专门的行情SDK各有适用范围；如果研究需要财务、公告或其他非行情数据，必须单独核对接口覆盖，不能靠行情示例推断已有支持。

| 评估项目 | 需要保存的证据 | 不能直接推导的结论 |
| --- | --- | --- |
| 稳定性 | 分时段成功/失败与延迟日志 | 小样本等于全年可用性 |
| 错误行为 | 错误码、空数据及业务分类 | 有异常类就不会静默业务错误 |
| 并发能力 | 请求分块、重试和限频记录 | SDK批量等于无限吞吐 |
| 一致性 | 固定参数、历史快照与差异 | 指纹相同等于字段都正确 |
| 跨市场 | 时区、代码、日历、币种 | 同名方法等于同样市场规则 |
| 维护成本 | 变更次数、恢复时间、人工介入 | 代码更短一定维护更少 |

先给自己的任务定义通过条件，再用同一套条件验证候选数据源。学习时可以优先让简单样例可运行；长期自动执行则应增加失败告警和恢复记录。不要仅因存在订阅、开源或并发接口，就预设服务质量、费用权益或性能排名。

## 7. 小结

六项检查是从取数成功走向可维护系统的最低工作清单。SDK可以帮助减少重复代码，但应用仍要负责输入合同、请求预算、缺失检测、日志与告警。本文没有提供新的线上稳定性或供应商对比实测；真正的选择应建立在你自己的查询范围、权限和长期观测之上。

## 8. 参考

- [QuantDash Python SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
