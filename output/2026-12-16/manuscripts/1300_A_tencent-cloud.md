# 把Excel选股流程搬进Python：从条件记录到收盘后扫描

**一句话回答：** 先把人工判断写成可检查的条件，再依次完成行情初筛、历史K线校验、结果留档和失败通知；自动化的价值是规则可重复，不能用执行速度代替数据完整性或策略有效性的验证。

## 1. 先整理每天重复做的判断

手工选股常见的流程是看涨幅榜、逐个打开K线、在Excel记下代码，第二天再判断是否继续观察。这里真正需要搬进程序的不是鼠标动作，而是选择理由。如果只保存五个代码，没有记录观察时点、成交额门槛和均线条件，过一周便很难解释当时为何入选。

可以先在表格增加几列：观察日期、股票代码、触发条件、用于计算的数据日期、需要复核的异常。随后把“走势不错”拆为明确表达：成交额超过3亿元、涨幅处于3%至8%之间、收盘价高于5日均线且5日均线高于20日均线、当日成交量至少达到此前10个交易日均量的1.5倍。突破前20个交易日最高价可以单独记录为标签，不必偷偷变成额外筛选条件。

这些都是演示规则，不意味着满足条件的股票值得买入。人工花多久、脚本能快多少，要在相同输入范围、接口权限和机器条件下记录，不能直接套用“几秒扫完市场”的结论。

| 手工环节 | 程序需要的输入 | 应保留的结果 |
| --- | --- | --- |
| 翻榜单 | 股票池快照、行情时间 | 查询范围、成功标的数量 |
| 判断涨幅和成交额 | 昨收、最新价、成交额 | 明确单位后的筛选条件 |
| 看均线与量能 | 已完成且排序正确的日线 | 窗口长度、复权口径、异常原因 |
| 记录Excel | 标准化筛选结果 | CSV、运行时间、参数和错误清单 |

## 2. 从一个明确的数据合同开始

本文使用QuantDash原生SDK的`quotes.get`和`klines.batch`作为取数示例。`symbols`用于指定自选标的，`universes="CN_Stock"`用于按标的池查询；实际权限、返回覆盖与最新时点要由账号和返回内容核对。这里使用的是原生SDK，不是只支持不复权历史日线的兼容层。

安装及密钥通过环境变量处理，不在脚本中写真实值：

```bash
python -m pip install quantdash pandas requests
export QUANTDASH_API_KEY='your-api-key'
```

SDK 0.1.0的快照转换保留`symbol`字段，扩展字段使用`ext.`前缀，例如名称可能为`ext.name`。示例不假定一定存在`change_rate`，而是用`last_price / prev_close - 1`得到小数形式的涨幅：3%对应`0.03`。若昨收缺失、为零或价格非有限，应从筛选输入中剔除并记录。

成交额比较按“元”说明，量能比较要求同一来源、同一单位。只有字段合同确认这一点之后，才能把`3e8`解释为3亿元。不能通过看到一个列名叫`amount`就推断所有数据源的计量单位一样。

## 3. 先做快照初筛，再读取候选股历史

下面的脚本保留初筛、均线、放量、突破标签和CSV输出的完整路径。运行前用`AS_OF_DATE`指定上海时区已经完成的交易日；交易日历、行情覆盖与账户权限应另行确认。脚本不会把“请求失败”和“当日没有符合条件的股票”合并为一个成功结果。

```python
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from quantdash import QuantDash

SH = ZoneInfo("Asia/Shanghai")
AS_OF = os.environ["AS_OF_DATE"]  # 例如已结束的交易日 YYYY-MM-DD
pd.Timestamp(AS_OF)  # 先校验日期可解析
AMOUNT_FLOOR = 3e8  # 仅在已确认 amount 单位为元时使用
OUT = Path("scan-output")
OUT.mkdir(exist_ok=True)


def ordered_bars(frame):
    needed = {"timestamp", "close", "high", "volume"}
    if frame is None or not needed.issubset(frame.columns):
        raise ValueError("日线缺少必需字段")
    f = frame.copy()
    f["time"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True).dt.tz_convert(SH)
    if f["time"].isna().any() or f["time"].duplicated().any():
        raise ValueError("日线时间缺失或重复")
    f = f.sort_values("time")
    f = f[f["time"].dt.strftime("%Y-%m-%d") <= AS_OF].copy()
    if len(f) < 21:
        raise ValueError("历史不足21根，无法比较此前20日高点")
    if f["time"].iloc[-1].strftime("%Y-%m-%d") != AS_OF:
        raise ValueError("最后交易日与扫描日期不同")
    for c in ("close", "high", "volume"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("价格或成交量非有限")
    if (f["close"] <= 0).any() or (f["volume"] < 0).any():
        raise ValueError("价格或成交量范围错误")
    return f


started = datetime.now(SH).isoformat()
errors = []
with QuantDash(timeout=15.0, max_retries=2) as qd:
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    required = {"symbol", "timestamp", "last_price", "prev_close", "amount"}
    if snapshot.empty or not required.issubset(snapshot.columns):
        raise RuntimeError("快照为空或缺列，停止本轮")
    snapshot = snapshot.copy()
    if snapshot["symbol"].isna().any() or snapshot["symbol"].duplicated().any():
        raise RuntimeError("快照代码缺失或重复，停止本轮")
    for c in ("last_price", "prev_close", "amount"):
        snapshot[c] = pd.to_numeric(snapshot[c], errors="coerce")
    snapshot["trade_day"] = pd.to_datetime(
        snapshot["timestamp"], unit="ms", utc=True
    ).dt.tz_convert(SH).dt.strftime("%Y-%m-%d")
    finite = ~snapshot[["last_price", "prev_close", "amount"]].isin(
        [float("inf"), -float("inf")]
    ).any(axis=1)
    valid = snapshot[["last_price", "prev_close", "amount"]].notna().all(axis=1)
    valid &= finite & snapshot["prev_close"].gt(0) & snapshot["last_price"].gt(0)
    valid &= snapshot["amount"].ge(0) & snapshot["trade_day"].eq(AS_OF)
    rejected_snapshot_rows = int((~valid).sum())
    snapshot = snapshot.loc[valid].copy()
    snapshot["change_fraction"] = snapshot["last_price"] / snapshot["prev_close"] - 1
    candidates = snapshot.loc[
        snapshot["amount"].gt(AMOUNT_FLOOR)
        & snapshot["change_fraction"].gt(0.03)
        & snapshot["change_fraction"].lt(0.08)
    ].copy()
    symbols = candidates["symbol"].tolist()
    histories = qd.klines.batch(
        symbols, period="1d", count=30, adjust="forward",
        to_dataframe=True, max_workers=2, show_progress=True,
    ) if symbols else {}

records = []
for symbol in symbols:
    try:
        frame = ordered_bars(histories.get(symbol))
        close = frame["close"]
        ma5, ma20 = close.tail(5).mean(), close.tail(20).mean()
        if not close.iloc[-1] > ma5 > ma20:
            continue
        previous_volume = frame["volume"].iloc[-11:-1].mean()
        if previous_volume <= 0:
            raise ValueError("此前10日均量为零，无法计算放量条件")
        if frame["volume"].iloc[-1] < previous_volume * 1.5:
            continue
        previous_high = frame["high"].iloc[-21:-1].max()
        quote = candidates.loc[candidates["symbol"].eq(symbol)].iloc[0]
        records.append({
            "代码": symbol,
            "名称": quote.get("ext.name", ""),
            "涨幅": quote["change_fraction"],
            "日线收盘": close.iloc[-1],
            "MA5": ma5,
            "MA20": ma20,
            "突破前20日高点": bool(close.iloc[-1] > previous_high),
            "数据日期": AS_OF,
        })
    except (ValueError, TypeError, KeyError) as exc:
        errors.append({"symbol": symbol, "error_type": type(exc).__name__})

columns = ["代码", "名称", "涨幅", "日线收盘", "MA5", "MA20", "突破前20日高点", "数据日期"]
result = pd.DataFrame(records, columns=columns)
result.to_csv(OUT / f"selected-{AS_OF}.csv", index=False, encoding="utf-8-sig")
report = {
    "started_at": started, "as_of": AS_OF, "snapshot_rejected": rejected_snapshot_rows,
    "candidates": len(symbols), "selected": len(result), "errors": errors,
    "complete": not errors, "adjust": "forward", "amount_floor": AMOUNT_FLOOR,
}
(OUT / f"report-{AS_OF}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(result.to_string(index=False))
print("存在取数或字段异常，结果不完整" if errors else "本轮处理完成")
```

这里把最后一个均线窗口与前20日最高价窗口分开。`tail(20)`包含当前收盘，而`iloc[-21:-1]`恰好排除当前日；若把今天的最高价也加入“此前最高”，突破判断的含义就变了。涨幅仍来自快照，均线则由同口径日线计算，不用快照最后价冒充前复权收盘价。

## 4. 输出给Excel，同时留下可追溯记录

CSV可直接用Excel打开，`utf-8-sig`方便中文列名显示。涨幅列保存小数，展示成百分数应由表格格式处理，避免后续又乘100。没有入选项时仍输出有表头的空表，日志里同时区分初筛数量、异常数量和最终数量。

CSV不是完整审计记录。还应保留规则版本、依赖版本、查询参数和当次使用的标的池快照。上例报告保存部分关键信息，但`complete=true`只表示处理过程没有捕获到异常，不代表已经验证全市场覆盖，更不代表选股策略能盈利。用于真实研究前，需要另核停牌、上市时间、返回代码数量与交易日历。

## 5. 定时和通知是最后增加的两层

先连续手动检查几轮，再考虑调度。下面仅为部署示意，不会因为文章里写了配置就自动创建任务。工作日不是交易日；服务器时区也必须明确，不能以机器默认时区推断15:05一定是上海时间。

```text
# crontab示意：服务器时区已确认是Asia/Shanghai
5 15 * * 1-5 cd /your/path && AS_OF_DATE=$(date +\%F) python daily_scan.py
```

如果使用通知服务，密钥从本机环境读取，不写进正文或日志。通知失败不应抹去已经保存的CSV，也不能把本轮数据不完整的信息改为成功。发送函数可以单独存为`notify.py`：

```python
import os
from datetime import date
import requests


def push_result(results_df, incomplete=False):
    sendkey = os.environ["NOTIFY_SENDKEY"]
    lines = ["状态：" + ("数据不完整，须复核" if incomplete else "扫描处理完成")]
    for _, row in results_df.head(15).iterrows():
        lines.append(f"- {row['代码']} 涨幅{row['涨幅']:.1%} 突破标签{row['突破前20日高点']}")
    response = requests.post(
        f"https://sctapi.ftqq.com/{sendkey}.send",
        data={"title": f"扫描结果 {date.today()}", "desp": "\n".join(lines)},
        timeout=10,
    )
    response.raise_for_status()
```

HTTP成功只证明通知请求被接受到相应层级；实际投递状态须遵循通知服务的响应合同。若不需要外部通知，先保留本地结果即可，无需为自动化额外增加依赖。

## 6. 数据接口如何比较

AKShare提供多种公开数据接口，Tushare的`daily`适用于指定交易日的日行情，QuantDash提供标的池快照及批量K线入口。它们不应只按代码行数排名。对照时首先统一查询日期、价格调整、金额单位、失败处理和覆盖范围；日行情与盘中快照也不是同一个任务。

SDK里的批量调用减少应用层循环代码，不意味着服务器只收到一次请求，更不意味着可以忽略限频。客户端可配置并发和重试，但权限拒绝、错误参数或上游故障仍需停止并报告。不存在“配置一次就保证跑一年”的推论。

## 7. 小结

从Excel到脚本可以分四步推进：先固定条件和时点，再让程序生成候选清单，随后保存结果与异常，最后才接入调度和通知。每一步都应能独立核对。自动扫描增加了可复现性，但股票池、行情单位、历史窗口及失败标记依然需要维护；这些检查完成以后，才有讨论策略表现的基础。

## 8. 参考

- [QuantDash Python SDK](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
