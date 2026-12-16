# 量化脚本没有结果时，先分清取数失败、空数据和零匹配

**一句话回答：** 把数据获取、合同校验、策略筛选和结果保存分成独立阶段，每个阶段都记录真实状态；SDK重试能处理一部分传输故障，但不能替代缺数检测、字段检查或业务告警。

## 1. “今天没有结果”不是一个足够明确的状态

定时脚本没有生成文件，可能因为任务没有启动、网络超时、密钥失效、数据为空、某只股票历史不足，也可能是真的没有标的符合规则。如果日志只写一行“扫描完成”，这些情况会混在一起。对无人值守程序来说，先把执行状态表达清楚，比先更换数据源更重要。

公开数据接口可能受网页或上游接口变化影响，正式API也可能发生权限、频率、服务故障和字段语义变化。不能把访问形式直接写成“必然失败”或“永不被封”的质量结论。一次成功调用证明的是当次路径，不是未来每个交易日都会成功。

建议至少分开记录：任务是否启动、请求是否成功、数据是否通过校验、筛选是否产生匹配、文件是否完整保存。只有前面的阶段都有效，零匹配才是正常业务结果。

| 观察到的现象 | 可能原因 | 推荐保留的信息 |
| --- | --- | --- |
| 请求抛异常 | 网络、权限、参数、服务错误 | 脱敏错误类型、重试和等待时间 |
| 请求返回空表 | 合法空范围或覆盖缺失 | 查询日期、范围与预期样本 |
| 表有数据但缺列 | 接口或版本变化 | 实际列集合、要求的合同版本 |
| 标的返回不齐 | 分块失败、权限或历史不足 | 请求集合与返回集合差异 |
| 有效数据但筛出零行 | 条件未满足 | 策略版本和有效输入数量 |

## 2. 不用静默忽略来“保证程序跑完”

下面这种写法会隐藏错误：循环取数时捕获所有异常，然后什么也不保存。即使200只股票只成功了两只，后续程序也可能输出一份看似完整的报告。等待0.5秒并不能证明符合上游访问规则，更不能把失败后的继续运行等同于数据完整。

可以改成“成功映射＋失败清单”两份输出。对于当前任务，是否允许部分结果需要明确规定；不能等运行结束后再根据结果多少决定是否算成功。

```python
import time


def collect_one_by_one(symbols, fetch, validate, interval=1.0):
    if interval < 0 or len(symbols) != len(set(symbols)):
        raise ValueError("请求间隔或代码列表不合法")
    good, failed = {}, []
    for i, symbol in enumerate(symbols):
        try:
            frame = fetch(symbol)
            validate(frame)
            good[symbol] = frame
        except Exception as exc:
            failed.append({"symbol": symbol, "error_type": type(exc).__name__})
        if i + 1 < len(symbols):
            time.sleep(interval)
    return {"frames": good, "failed": failed,
            "complete": not failed and set(good) == set(symbols)}
```

`fetch`和`validate`是应用注入的函数，并非某家产品自动具备的兜底逻辑。函数中不保存完整异常文本，是为了避免请求地址、密钥和响应内容进入日志。需要更具体的错误分类时，应读取SDK公开的异常类型和错误码，并进行必要脱敏。

## 3. 稳定性问题往往也包含数据合同问题

不同入口可能用`收盘`、`close`或`Close`表达价格；同名字段也可能分别使用股、手、元或千元。更新一个库后，旧代码不应只用“列名看着差不多”继续运行。

AKShare 1.20.46更新记录包含`stock_zh_a_hist`更名为`stock_zh_a_hist_em`。这种`AttributeError`发生在本地方法查找阶段，不是远端网站响应慢，也不能靠重复网络请求解决。部署时记录实际依赖版本，并把接口更名、网络失败和权限失败分开。

QuantDash 0.1.0的日线与快照字段同样需要按真实结构读取。快照的扩展字段展开为`ext.*`，不应假设每张表都有`change_rate`。代码后缀也要按市场核对；港股示例为`0700.HK`，不能从其他来源的位数规则直接推断。

| 合同项目 | 检查办法 | 不应采用的修补 |
| --- | --- | --- |
| 字段与类型 | 比较必需列、数值可解析性 | 按列顺序整体改名 |
| 股票代码 | 字符串、后缀、前导零 | 转整数后猜市场 |
| 时间 | 毫秒时间戳、交易日期、排序 | 把请求时间当行情时间 |
| 空表与缺数 | 对照查询范围与交易日历 | 无条件填零或当作零匹配 |
| 数值单位 | 核对端点合同和样本量纲 | 同名列直接相加 |

## 4. SDK重试有边界，外层也要有总预算

QuantDash原生客户端支持请求超时和最大重试次数，K线支持批量入口。示例显式设置参数，以便说明行为；它没有执行任何线上稳定性测试。

```python
from quantdash import QuantDash

symbols = ["600519.SH", "000001.SZ", "300750.SZ"]
with QuantDash(timeout=12.0, max_retries=2) as qd:
    frames = qd.klines.batch(
        symbols, period="1d", count=250, adjust="forward",
        to_dataframe=True, max_workers=2, batch_size=20,
        show_progress=False,
    )
print("请求", len(symbols), "返回键数", len(frames))
```

客户端可以对特定网络错误和可重试服务响应进行有限尝试，参数和权限问题通常不应照搬同一策略。设定`max_retries=2`表示允许首次请求后再尝试两次，不代表整批任务最多只等待一个超时时间。

原生批量工具会拆块和并发，减少的是应用代码重复，不是免除服务端限频。源码中的`future.result()`可能将失败传播到调用者；不要写成“用了batch就无需处理异常”。若外层再次重跑整批，应考虑已经成功的标的是否会被重复请求，并给总请求数与截止时间设限。

兼容层则是另一条路径：固定版本日线兼容适配器明确不自动重试、不切备用源，也不支持快照或分钟。不要把原生SDK的可配置能力套到所有包装层上。

## 5. 做一次有限探测，而不是直接宣布可靠

下面的探测器把有数据、空结果、合同失败和异常分别统计，并限制轮数及等待间隔。这里的空结果是否允许，必须由测试合同决定。函数本身不自动调用市场接口。

```python
import json
import time
from datetime import datetime, timezone


def stability_probe(fetch, validate, name, rounds=5, interval=10.0):
    if rounds < 1 or interval < 0:
        raise ValueError("探测参数不合法")
    observations = []
    for number in range(1, rounds + 1):
        record = {"name": name, "round": number,
                  "at": datetime.now(timezone.utc).isoformat()}
        start = time.perf_counter()
        try:
            value = fetch()
            if value is None or len(value) == 0:
                record["status"] = "empty"
            else:
                try:
                    validate(value)
                    record.update(status="valid", rows=len(value))
                except (ValueError, TypeError, KeyError) as exc:
                    record.update(status="contract_error", error_type=type(exc).__name__)
        except Exception as exc:
            record.update(status="request_error", error_type=type(exc).__name__)
        record["seconds"] = time.perf_counter() - start
        observations.append(record)
        if number < rounds:
            time.sleep(interval)
    counts = {label: sum(x["status"] == label for x in observations)
              for label in ("valid", "empty", "contract_error", "request_error")}
    report = {"counts": counts,
              "valid_fraction": counts["valid"] / rounds,
              "mean_all_seconds": sum(x["seconds"] for x in observations) / rounds,
              "max_all_seconds": max(x["seconds"] for x in observations),
              "observations": observations}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report
```

接入真实取数时可以选择已结束日期区间，固定股票、周期、复权和字段。否则盘中值持续变化会被误当作不一致；返回少量数据也不一定是故障。运行次数和间隔以账号允许的频率为边界，不为了追求“100次样本”连续冲击服务。

探测报告只能描述当次条件。没有请求日志、测试区间和样本范围，不应写供应商成功率排名，更不应把短时间全成功解释为全年不出错。维护时还要统计不同时间段、数据修订、权限变化和计划任务是否实际启动。

## 6. 一个更明确的批量日线保存边界

以下应用层函数把每个请求标的都纳入检查，要求非空、基本字段完整、历史数量不低于研究阈值、时间戳不重复、价格有效。它把“低于100根”作为这项任务的失败条件，不主张所有策略都必须使用100根。

```python
import json
import logging
from pathlib import Path
import pandas as pd
from quantdash import QuantDash

logger = logging.getLogger("history-job")


def safe_fetch_klines(symbols, folder="daily-data"):
    symbols = list(dict.fromkeys(symbols))
    if not symbols:
        raise ValueError("没有请求标的")
    try:
        with QuantDash(timeout=12.0, max_retries=2) as qd:
            frames = qd.klines.batch(
                symbols, period="1d", count=250, adjust="forward",
                to_dataframe=True, max_workers=2,
            )
    except Exception as exc:
        logger.error("batch request failed: %s", type(exc).__name__)
        raise RuntimeError("批量取数失败，未生成正常业务结果") from None
    failures = []
    for symbol in symbols:
        frame = frames.get(symbol)
        if frame is None or len(frame) < 100:
            failures.append({"symbol": symbol, "reason": "insufficient_history"})
            continue
        required = {"timestamp", "open", "high", "low", "close"}
        if not required.issubset(frame.columns):
            failures.append({"symbol": symbol, "reason": "missing_columns"})
            continue
        if frame["timestamp"].isna().any() or frame["timestamp"].duplicated().any():
            failures.append({"symbol": symbol, "reason": "invalid_timestamp"})
            continue
        prices = frame[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce")
        if prices.isna().any().any() or prices.le(0).any().any() or prices.isin(
            [float("inf"), -float("inf")]).any().any():
            failures.append({"symbol": symbol, "reason": "invalid_price"})
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=True)
    (target / "validation.json").write_text(json.dumps(
        {"requested": len(symbols), "returned": len(frames), "failures": failures},
        ensure_ascii=False, indent=2))
    if failures:
        raise RuntimeError("数据未通过完整性检查，失败清单已保存")
    for number, symbol in enumerate(symbols):
        # 文件序号与索引映射，避免直接用外部标识构造任意路径
        frames[symbol].sort_values("timestamp").to_csv(target / f"{number:04d}.csv", index=False)
    (target / "index.json").write_text(json.dumps(dict(enumerate(symbols)), ensure_ascii=False))
    logger.info("validated and saved %d symbols", len(symbols))
    return frames
```

正式部署还应加入目标交易日、OHLC关系、磁盘写入失败与整批原子归档检查。上例是可扩展的边界示范，不是对“生产级”能力的认证。若中途写文件失败，调度系统应收到非零退出码；旧结果也需要带日期，不能让消费者误读为新结果。

## 7. 小结

稳定运行依赖清楚的失败边界：取数失败就停止正常报告，部分数据就报告部分，不把缺列、旧数据和空表当作筛选结论。选择数据源时同时考虑覆盖、接口语义、可观测性与维护成本；没有统一适用于所有人的固定排名。SDK与服务可以减少一些工程工作，应用仍要承担数据合同和告警责任。

## 8. 参考

- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [AKShare更新日志](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)
