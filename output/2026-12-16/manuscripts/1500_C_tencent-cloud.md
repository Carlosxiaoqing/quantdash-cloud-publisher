# 尾盘30分钟量价扫描：先验证分钟标签，再计算放量与价格偏离

**一句话回答：** 把尾盘定义成一个明确且已经完成的交易窗口，先校验时区、分钟标签和缺数，再计算区间收益、量占比、量比及加权价格；这些是行情描述，不能单独证明资金意图或预测次日走势。

## 1. 尾盘观察要回答什么问题

最后30分钟可以作为日内量价研究的一个固定窗口，例如观察成交是否集中、价格相对窗口起点如何变化、是否出现单分钟成交量突增。选择这个窗口的好处是便于跨日期使用相同规则，而不是因为它天然比其他时段更有预测价值。

价格上涨和成交量增加，既可能来自多种交易需求，也可能受指数调整、集合竞价、流动性和消息影响。仅凭分钟K线无法识别具体买方、卖方或所谓主力，更不能从尾盘下跌直接推出次日大概率低开。本文只建立描述性扫描器，不给买卖指令。

首先固定三个合同：研究的股票和交易日；时间戳表示一根K线的开始还是结束；是否包含集合竞价及特殊交易状态。若这些没有确认，即使程序能算出一个百分比，也可能是在比较不同窗口。

| 指标 | 定义 | 本文如何解释 |
| --- | --- | --- |
| 尾盘区间收益 | 尾盘末根收盘/首根开盘−1 | 指定窗口内的价格变化 |
| 尾盘成交量占比 | 尾盘量/全日量 | 本日成交量的时段集中程度 |
| 尾盘量比 | 尾盘分钟均量/前段分钟均量 | 同一标的、同一单位的均量比较 |
| 分钟量突增倍数 | 尾盘最大分钟量/此前基准均量 | 局部量能异常，不能识别交易主体 |
| 加权价格偏离 | 尾盘加权价/全日加权价−1 | 成交重心或近似指标的相对位置 |

## 2. 取得当日分钟线，但不要假定它一定完整

QuantDash原生SDK 0.1.0提供`klines.intraday`与`intraday_batch`，参数`period="1m"`表示1分钟周期；当日分时入口没有任意历史日期参数。历史分钟应另行确认`klines.get`的时间范围和账号覆盖，不能把当日分时方法称为任意年份的历史分钟接口。

```python
from quantdash import QuantDash

with QuantDash(timeout=15.0, max_retries=1) as qd:
    frame = qd.klines.intraday("600519.SH", period="1m", to_dataframe=True)
print("实际返回根数", len(frame))
print(frame[["timestamp", "open", "high", "low", "close", "volume"]].tail(10))
```

程序应依据整数毫秒时间戳转换到`Asia/Shanghai`，不依赖服务器默认时区。SDK转换出的`trade_time`方便阅读，但“显示为14:30”本身并不能说明这一根代表14:29至14:30还是14:30至14:31。标签约定需要从实际接口合同或获权样本确认。

以下算法明确使用**右端标签**：09:31表示09:30至09:31，尾盘30分钟为标签落在`(14:30,15:00]`的30根。这里的240根是普通完整交易日、连续交易分钟和此标签合同下的期望网格，**不是对服务返回完整性的保证**。如果实际接口使用左端标签、包含其他时段或证券停牌，应修改并记录合同，而不是盲目套用网格。

## 3. 完整的分钟校验和窗口切分

下面的函数只适用于上述已确认的A股普通交易日合同。它检查重复、缺失、数值、OHLC关系和同一交易日，遇到不符就拒绝，并不自动补分钟、补量或向前填价。对实时未完成日也会拒绝完整日分析，避免把14:40之前的结果称作整天尾盘统计。

```python
import pandas as pd


def expected_right_labels(day):
    start = pd.Timestamp(day, tz="Asia/Shanghai")
    morning = pd.date_range(start + pd.Timedelta(hours=9, minutes=31),
                            start + pd.Timedelta(hours=11, minutes=30), freq="1min")
    afternoon = pd.date_range(start + pd.Timedelta(hours=13, minutes=1),
                              start + pd.Timedelta(hours=15), freq="1min")
    return morning.append(afternoon)


def validate_minutes(frame, day):
    columns = ["timestamp", "open", "high", "low", "close", "volume"]
    if frame is None or frame.empty or not set(columns).issubset(frame.columns):
        raise ValueError("分钟线为空或缺必需字段")
    f = frame.copy()
    stamp = pd.to_numeric(f["timestamp"], errors="raise")
    if stamp.isna().any() or ((stamp % 1) != 0).any():
        raise ValueError("时间戳不是整数毫秒")
    f["time"] = pd.to_datetime(stamp, unit="ms", utc=True).dt.tz_convert("Asia/Shanghai")
    if f["time"].isna().any() or f["time"].duplicated().any():
        raise ValueError("分钟时间戳缺失或重复")
    f = f.sort_values("time").set_index("time")
    expected = expected_right_labels(day)
    missing = expected.difference(f.index)
    extra = f.index.difference(expected)
    if len(missing) or len(extra):
        raise ValueError(f"分钟网格不符：缺{len(missing)}，额外{len(extra)}")
    for c in ["open", "high", "low", "close", "volume"]:
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("分钟价格或量不是有限数")
    if f[["open", "high", "low", "close"]].le(0).any().any() or f["volume"].lt(0).any():
        raise ValueError("分钟价格/成交量范围错误")
    valid_ohlc = f["low"].le(f[["open", "close"]].min(axis=1))
    valid_ohlc &= f["high"].ge(f[["open", "close"]].max(axis=1))
    if not valid_ohlc.all():
        raise ValueError("分钟OHLC关系不成立")
    if f["volume"].sum() <= 0:
        raise ValueError("全日成交量为零，不能计算量比")
    return f


def split_tail(frame, day):
    f = validate_minutes(frame, day)
    edge = pd.Timestamp(day, tz="Asia/Shanghai") + pd.Timedelta(hours=14, minutes=30)
    late, early = f.loc[f.index > edge].copy(), f.loc[f.index <= edge].copy()
    if len(late) != 30 or early.empty:
        raise ValueError("尾盘或对照窗口不完整")
    return f, early, late
```

验证全部分钟网格是一个严格选择，适用于要求完整日比较的研究。它不适用于“只要部分数据也可以”的任务，也不应在停牌标的上悄悄放松为有30根就算完整。需要允许特殊状态时，应显式增加状态字段、样本资格和输出标记。

14:30这一根归入前段，是因为这里采用右端标签；14:31才是尾盘第一根。若采用左端标签，尾盘应为`[14:30,15:00)`。这两个选择可以表达同样的区间，但必须先确认标签含义，不能把31个时间点误当成30分钟。

## 4. 先算指标，再给多个独立标记

下面延续尾盘收益超过0.5%、均量比超过1.5、突增倍数超过5、尾盘量占比超过25%的演示阈值。它们只是待验证的研究参数，不是市场正常值分布，也没有新的收益或预测实测。量突增基准使用尾盘开始前的数据，并排除09:35之前的开盘初段；这样不把待检测的突增分钟放进自己的基准。

```python
import math
import pandas as pd


def late_metrics(frame, day):
    full, early, late = split_tail(frame, day)
    total_volume = float(full["volume"].sum())
    early_mean = float(early["volume"].mean())
    base_start = pd.Timestamp(day, tz="Asia/Shanghai") + pd.Timedelta(hours=9, minutes=35)
    baseline = early.loc[early.index >= base_start, "volume"]
    if baseline.empty or early_mean <= 0 or baseline.mean() <= 0:
        raise ValueError("对照分钟均量为零或窗口无效")
    ret = float(late["close"].iloc[-1] / late["open"].iloc[0] - 1)
    share = float(late["volume"].sum() / total_volume)
    ratio = float(late["volume"].mean() / early_mean)
    peak_time = late["volume"].idxmax()
    spike = float(late.loc[peak_time, "volume"] / baseline.mean())
    day_open_close = float(full["close"].iloc[-1] / full["open"].iloc[0] - 1)
    values = [ret, share, ratio, spike, day_open_close]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("指标含非有限值")
    return {"late_return": ret, "late_volume_share": share,
            "late_mean_volume_ratio": ratio, "peak_volume_ratio": spike,
            "peak_time": peak_time.isoformat(),
            "peak_close": float(late.loc[peak_time, "close"]),
            "day_open_close_return": day_open_close,
            "late_minutes": len(late), "early_minutes": len(early)}


def describe_flags(metrics):
    flags = []
    if metrics["late_return"] > 0.005 and metrics["late_mean_volume_ratio"] > 1.5:
        flags.append("尾盘价格上行且均量放大")
    if metrics["late_return"] < -0.005 and metrics["late_mean_volume_ratio"] > 1.5:
        flags.append("尾盘价格下行且均量放大")
    if metrics["peak_volume_ratio"] > 5:
        flags.append("尾盘存在分钟量突增")
    if metrics["late_volume_share"] > 0.25:
        flags.append("尾盘成交量集中")
    return flags
```

多个标记可以同时成立，因此不采用只保留一个结果的`elif`链。价格上行同时有量突增时，两者都保留。输出里`day_open_close_return`表示本日开盘到收盘的变化，不是相对昨收的日涨跌幅；字段含义不能只在代码注释里说明。

如果尾盘没有达到阈值，结果是“有效输入下没有这些标记”；如果网格不完整或成交量为零，则是“数据不满足分析条件”。这两种情况需要不同状态，不能都返回`None`后打印“今天没有异动”。

## 5. 三类检测如何使用同一个有效输入

单标的调用可以先读取一次，随后把同一张表交给所有指标，不必为每个检测函数重新请求。它减少了同一观察任务内的时点差异，也避免重复消耗调用预算。对批量扫描，逐个请求标的必须覆盖到结果或失败清单。

```python
from quantdash import QuantDash

# 此日期应为接口实际返回的已完成交易日；当日入口不能用来补任意历史日期
day = "2026-12-16"
with QuantDash(timeout=15.0, max_retries=1) as qd:
    data = qd.klines.intraday("600519.SH", period="1m", to_dataframe=True)
try:
    metrics = late_metrics(data, day)
    print(metrics)
    print(describe_flags(metrics) or ["未满足演示阈值"])
except (ValueError, KeyError, TypeError) as exc:
    print("该标的数据不符合分析合同：", type(exc).__name__)
```

在真实使用时，`day`应来自明确的任务参数及交易日历，不能看到机器日期就认为市场已经收盘。盘中运行完整日函数会因缺失未来分钟被拒绝，这正是它的边界；若做盘中版本，应设计“截至当前已完成分钟”的另一种合同，不能用同一套全天分母。

“尾盘放量下跌”表示价格和量的共同现象，不证明机构离场；“某一分钟量突增”也无法仅凭收盘价判定交易是谁主动发起。输出最好保留原始数值、阈值版本和样本资格，供后续研究检验，而不是将解释词直接写成交易动作。

## 6. VWAP要区分真实成交额口径与收盘价近似

用分钟收盘价乘分钟成交量再求和，得到的是**收盘价加权近似**，不是逐笔成交意义上的精确VWAP。若分钟成交额与量的单位已确认并且完整，才可使用`sum(amount) / sum(volume)`，还要处理“股/手”带来的比例因子。

SDK 0.1.0在转换K线DataFrame时，缺失`amount`会以零填入。因此不能只因看见`amount`列就认定有有效真实成交额。若没有核实原始响应及字段单位，宁可输出近似指标，并在名称中注明，不把零值成交额默默当真。

```python
import pandas as pd


def weighted_price(frame, *, amount_verified=False, shares_per_volume_unit=1.0):
    volume = float(frame["volume"].sum())
    if volume <= 0 or shares_per_volume_unit <= 0:
        raise ValueError("成交量或单位因子无效")
    if amount_verified:
        if "amount" not in frame:
            raise ValueError("缺少已核实的成交额")
        amount = pd.to_numeric(frame["amount"], errors="raise")
        if amount.isna().any() or amount.lt(0).any() or amount.isin([float("inf")]).any():
            raise ValueError("成交额无效")
        if amount.sum() <= 0:
            raise ValueError("有量无有效成交额，不能计算真实口径VWAP")
        return float(amount.sum() / (volume * shares_per_volume_unit)), "成交额口径"
    return float((frame["close"] * frame["volume"]).sum() / volume), "分钟收盘加权近似"


def tail_price_deviation(frame, day, *, amount_verified=False, shares_per_volume_unit=1.0):
    full, _, late = split_tail(frame, day)
    whole, method = weighted_price(full, amount_verified=amount_verified,
                                   shares_per_volume_unit=shares_per_volume_unit)
    tail, _ = weighted_price(late, amount_verified=amount_verified,
                             shares_per_volume_unit=shares_per_volume_unit)
    if whole <= 0:
        raise ValueError("全日加权价必须为正")
    deviation = tail / whole - 1
    label = "尾盘加权价高于全日0.3%以上" if deviation > 0.003 else (
        "尾盘加权价低于全日0.3%以上" if deviation < -0.003 else "位于演示阈值内")
    return {"whole_weighted_price": whole, "late_weighted_price": tail,
            "deviation": deviation, "method": method, "description": label}
```

`shares_per_volume_unit`只在成交额为元、分母要换算为股的合同下使用；它是明确的应用参数，不代表所有市场的量单位。默认近似分支用于避免未经核实的单位承诺，不能将近似值命名为真实市场VWAP。

尾盘加权价高于全日均值，只说明所选权重下的相对价格位置。没有逐笔和交易主体数据，不能继续外推为“高位扫货”“资金净流入”或下一交易日方向。

## 7. 完整批量扫描入口

把前面函数放入`late_scan.py`后，增加下面入口。它一次请求批量当日分钟，名称来自独立标的信息；名称失败可以回退显示代码，但行情校验失败必须进入失败清单。代码中没有自动购买权限或创建平台账号的逻辑。

```python
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
from quantdash import QuantDash

WATCHLIST = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH",
             "000858.SZ", "600036.SH", "000333.SZ", "601012.SH", "600276.SH",
             "600900.SH", "601398.SH", "600030.SH", "000651.SZ", "002415.SZ"]


def scan_tail(day, output="tail-output"):
    symbols = list(dict.fromkeys(WATCHLIST))
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    close_time = pd.Timestamp(day, tz="Asia/Shanghai") + pd.Timedelta(hours=15)
    if pd.Timestamp(now) <= close_time:
        raise RuntimeError("完整尾盘分析需要收盘并等待数据就绪")
    metadata_error = None
    with QuantDash(timeout=15.0, max_retries=1) as qd:
        all_data = qd.klines.intraday_batch(
            symbols, period="1m", to_dataframe=True,
            max_workers=2, show_progress=False,
        )
        try:
            instruments = qd.instruments.batch(symbols, max_workers=2)
            names = {x["symbol"]: x.get("name", x["symbol"]) for x in instruments}
        except Exception as exc:
            metadata_error = type(exc).__name__
            names = {}
    rows, failures = [], []
    for symbol in symbols:
        try:
            frame = all_data.get(symbol)
            values = late_metrics(frame, day)
            weighted = tail_price_deviation(frame, day, amount_verified=False)
            rows.append({"symbol": symbol, "name": names.get(symbol, symbol),
                         "date": day, **values, **weighted,
                         "flags": "；".join(describe_flags(values))})
        except (ValueError, KeyError, TypeError) as exc:
            failures.append({"symbol": symbol, "error_type": type(exc).__name__})
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    result = pd.DataFrame(rows)
    if result.empty:
        result = pd.DataFrame(columns=["symbol", "name", "date", "flags"])
    result.to_csv(folder / f"tail-{day}.csv", index=False, encoding="utf-8-sig")
    report = {"date": day, "observed_at": now.isoformat(),
              "requested": len(symbols), "valid": len(rows), "failures": failures,
              "metadata_error": metadata_error, "complete": not failures,
              "label_contract": "right; ordinary full A-share sessions; verified separately",
              "weighted_price_method": "minute-close approximation"}
    (folder / f"tail-{day}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    if failures:
        raise RuntimeError("存在不完整或无效分钟数据，结果仅为部分样本")
    return result


if __name__ == "__main__":
    report_day = os.environ["AS_OF_DATE"]
    result = scan_tail(report_day)
    print(result.to_string(index=False))
```

调用批量接口之前应验证账户权限和请求频率。服务端数据尚未就绪时，记录未就绪状态，不能反复高速调用。批量拆分、网络等待、元数据访问和重试都会影响时间，不使用“15只票几秒完成”这种没有本次证据的描述。

`intraday`仍是当日数据入口。若在次日要求重算昨日，应读取已保存的当日数据或获权的历史分钟接口，不能仅修改`AS_OF_DATE`后继续调用当日入口。上述校验会拒绝返回日期不匹配的情况，而不是把不同日期的分钟拼进报告。

## 8. 调度只是文章中的部署示意

先人工确认若干交易日的标签与网格，再考虑定时执行。北京时间15:05只是一个可配置的检查时点，不保证所有标的数据已经齐备；工作日也不等于交易日。应在入口增加交易日历与服务就绪判断。

```text
# 示例：服务器时区已核实为Asia/Shanghai，不是本文实际创建的任务
5 15 * * 1-5 cd /path/to/project && AS_OF_DATE=$(date +\%F) python late_scan.py >> late_scan.log 2>&1
```

调度系统需要接收程序非零退出码，保留当前失败与此前成功结果的日期，避免拿昨天的CSV当成今天的新结果。不要把“任务触发了”“取数成功”“指标算完”和“数据验收通过”混成一个成功标志。

## 9. 如何解释这些描述性标记

| 标记 | 能支持的说明 | 仍需额外证据的问题 |
| --- | --- | --- |
| 尾盘上行且均量放大 | 指定区间价格和均量同时变化 | 谁在交易、次日是否延续 |
| 尾盘下行且均量放大 | 同一窗口内价格下降、量增加 | 是否属于信息交易或被动调整 |
| 分钟量突增 | 相对既定基准出现高量分钟 | 大单买卖方向、逐笔分布 |
| 成交量集中 | 本日较大比例的量出现在尾盘 | 与同标的历史基线相比是否异常 |
| 加权价偏离 | 尾盘与全日的加权价格不同 | 是否具有预测价值或可交易性 |

演示中的0.5%、1.5倍、5倍、25%与0.3%都应进入参数版本。研究阈值有效性需要独立样本、费用与可交易约束，不能通过更换文案把它们变为收益承诺。一般化的“尾盘量通常占15%至20%”也需要足够的标的和日期样本才能使用，本文不作这一分布结论。

## 10. 小结

尾盘分析的起点是数据合同，而不是先给市场行为起名字。确认时区和左右标签，拒绝缺数，保留独立量价标记，区分真实VWAP与分钟收盘近似，再把成功与部分结果分别落盘，才有可复查的研究输入。本文保留了单标的、批量、价格偏离及每日扫描完整流程，没有执行新的行情取数、调度部署或策略实测。

## 11. 参考

- [QuantDash Python SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
