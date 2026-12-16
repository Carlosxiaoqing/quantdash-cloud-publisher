# 日线、周线与月线一起分析：多周期评分和完整性检查的Python实现

**一句话回答：** 多周期分析可以把同一价格序列的短、中、长窗口并列描述，但必须使用已完成K线、足够的均线窗口和统一复权；共振评分是一套研究规则，不会自动提高胜率，也不能把缺数据算成震荡。

## 1. 先说明三个周期分别表达什么

日线更快反映近期变化，周线将多个交易日聚合，月线覆盖更长时间。把它们一起看，可以帮助解释“短期反弹而较长窗口仍下行”等结构差异。但三个周期来自同一标的的价格，并不是三份相互独立的证据；窗口同时指向一个方向，也不能直接推断下一阶段价格一定继续。

| 周期 | 可以描述的变化 | 使用前需要检查 |
| --- | --- | --- |
| 日线`1d` | 较短交易窗口的价格与均线位置 | 当日是否收盘、历史是否满足窗口 |
| 周线`1w` | 跨交易周的聚合走势 | 本周是否完成、周标签和假日处理 |
| 月线`1M` | 较长窗口的价格位置 | 本月是否完成、上市年限与历史覆盖 |

这里的“多头”“空头”“震荡”都是下文规则对数值的分类标签，不是买入、卖出建议。大周期与小周期不一致时，也只表示规则描述不同，不能自动判断哪个一定正确。

最容易被忽略的问题是未完成K线。周二请求的周线可能包含本周截至当前的部分价格，月中请求的月线也可能正在变化。历史回测若直接使用最终周/月收盘，会把未来信息带回当时的日线判断。因此要先明确每个观察时点实际能知道哪根完整K线。

## 2. 三个周期的取数入口相同，完成边界分别配置

QuantDash原生SDK支持`klines.get`和`klines.batch`，周期参数区分大小写：`1M`是月线，不能误写成分钟。示例统一使用`adjust="forward"`，但相同复权参数仍需核对锚点与历史修订规则，尤其是复现某个过去时点时。

安装示意只提供依赖，不包含账号注册或权益承诺：

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

下面使用`COMPLETE_THROUGH`表示依据交易日历和接口标签合同核实的完整周期截止日期。它应由真实观察时点确定：日线、周线、月线可以分别停在不同日期。不能把今天的日期直接复制给三个周期，也不能假设SDK会替应用过滤所有未完成周期。

```python
import os
import json
import pandas as pd
from quantdash import QuantDash

# 环境中提供经过交易日历/标签核对的映射，例如三个周期各自的已完成截止日期
COMPLETE_THROUGH = json.loads(os.environ["COMPLETE_THROUGH_JSON"])
if set(COMPLETE_THROUGH) != {"1d", "1w", "1M"}:
    raise ValueError("需要分别指定日、周、月完整周期边界")


def end_of_day_ms(day):
    end = pd.Timestamp(day, tz="Asia/Shanghai") + pd.Timedelta(days=1)
    return int(end.timestamp() * 1000) - 1


with QuantDash(timeout=15.0, max_retries=1) as qd:
    single = {
        period: qd.klines.get(
            "600519.SH", period=period, count=count, adjust="forward",
            end_time=end_of_day_ms(COMPLETE_THROUGH[period]), to_dataframe=True,
        )
        for period, count in [("1d", 250), ("1w", 100), ("1M", 36)]
    }
print({period: len(frame) for period, frame in single.items()})
```

请求36根月线并不保证存在36根。若上市时间不足或当前权限历史不够，应保留“数据不足”状态。既然规则称MA20，就需要20个有效周期；不能在仅有12根月线时用`rolling(min(20,len(frame)))`计算后仍显示MA20。

## 3. 统一排序、数值和周期边界

这个预处理函数把时间戳转为上海时区日期，拒绝重复、非有限值和非正收盘。它按明确截止日期排除更晚标签，并要求最近返回标签属于该截止日所在的日、周或月。周期标签若由服务使用不同方式表达，应先修改合同与函数，不应仅为让代码继续运行就放松校验。

```python
import pandas as pd


def normalize_closed(frame, period, cutoff):
    if frame is None or frame.empty or not {"timestamp", "close"}.issubset(frame.columns):
        raise ValueError("K线为空或缺字段")
    if period not in ("1d", "1w", "1M"):
        raise ValueError("未定义的周期")
    f = frame[["timestamp", "close"]].copy()
    f["time"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True).dt.tz_convert(
        "Asia/Shanghai").dt.tz_localize(None).dt.normalize()
    f["close"] = pd.to_numeric(f["close"], errors="raise")
    if f["time"].isna().any() or f["time"].duplicated().any():
        raise ValueError("周期标签缺失或重复")
    if f["close"].isna().any() or f["close"].le(0).any() or f["close"].isin(
        [float("inf"), -float("inf")]).any():
        raise ValueError("收盘价格无效")
    last_allowed = pd.Timestamp(cutoff).normalize()
    f = f.loc[f["time"] <= last_allowed].sort_values("time").reset_index(drop=True)
    if len(f) < 20:
        raise ValueError("不足20个有效周期，不能计算MA20")
    latest = f["time"].iloc[-1]
    if period == "1d":
        fresh = latest == last_allowed
    elif period == "1w":
        fresh = latest.to_period("W-SUN") == last_allowed.to_period("W-SUN")
    else:
        fresh = latest.to_period("M") == last_allowed.to_period("M")
    if not fresh:
        raise ValueError("最后一个周期与指定完整周期不同")
    return f
```

这个函数没有内置证券停牌日历或历史成分。若某只股票在目标周/月没有可用K线，应先说明研究是否允许跳过该周期，再设计相应规则。不能把“其他股票有本周K线”当作它也应该有；同时也不能悄悄把更早一周价格标成当前周。

对边界的核验不仅在本地过滤。请求使用的`end_time`与服务端区间含义、周/月标签方式也要一致。本文把它们作为运行前合同，不声称仅根据一列时间戳就可以完全识别所有未完成周期。

## 4. 单标的先看各窗口的具体数值

用于解释的第一套打分保留价格相对MA5、MA10、MA20的位置，并额外考虑均线排列。三项价格比较各加1分，均线多头排列再加2分，空头排列减2分。这个解释分数范围是−2至5，不能与下一节的五条件−5至5评分混为同一指标。

```python

def explain_trend(frame, label):
    close = frame["close"]
    if len(close) < 20:
        raise ValueError("解释窗口不足")
    price = float(close.iloc[-1])
    ma5, ma10, ma20 = (float(close.tail(n).mean()) for n in (5, 10, 20))
    score, details = 0, []
    for n, ma in [(5, ma5), (10, ma10), (20, ma20)]:
        if price > ma:
            score += 1
            details.append(f"收盘高于MA{n}={ma:.4f}")
        elif price == ma:
            details.append(f"收盘等于MA{n}")
    if ma5 > ma10 > ma20:
        score += 2
        details.append("MA5>MA10>MA20")
    elif ma5 < ma10 < ma20:
        score -= 2
        details.append("MA5<MA10<MA20")
    state = "多头" if score >= 3 else "空头" if score <= -1 else "震荡"
    return {"周期": label, "收盘": price, "MA5": ma5, "MA10": ma10,
            "MA20": ma20, "解释分": score, "状态": state, "细节": "；".join(details)}


closed_single = {period: normalize_closed(frame, period, COMPLETE_THROUGH[period])
                 for period, frame in single.items()}
for period in ("1M", "1w", "1d"):
    print(explain_trend(closed_single[period], period))
```

先看数值和各项条件，有助于定位标签由什么产生。若两个周期状态不同，至少可以看出是价格位于哪条均线之上，以及均线排列是否一致。不要只输出一个绿色或红色标签，让读者误以为标签来自不可解释的预测模型。

## 5. 批量研究采用五项对称评分

批量排序的第二套规则分别比较：收盘对MA5、MA10、MA20，MA5对MA10，MA10对MA20。大于记1、小于记−1、相等记0，合计范围−5至5。缺数据抛错并进入失败清单，不返回0；0仅表示有效数据下五项比较的综合结果。

```python

def compare_sign(a, b):
    return int(a > b) - int(a < b)


def trend_score(frame):
    close = frame["close"]
    if len(close) < 20:
        raise ValueError("五项评分窗口不足")
    price = float(close.iloc[-1])
    ma5, ma10, ma20 = (float(close.tail(n).mean()) for n in (5, 10, 20))
    return (compare_sign(price, ma5) + compare_sign(price, ma10)
            + compare_sign(price, ma20) + compare_sign(ma5, ma10)
            + compare_sign(ma10, ma20))


def classify(score):
    if score >= 3:
        return "多头"
    if score <= -3:
        return "空头"
    return "震荡"


def describe_resonance(day_state, week_state, month_state):
    if day_state == week_state == month_state == "多头":
        return "共振多头"
    if day_state == week_state == month_state == "空头":
        return "共振空头"
    if week_state == month_state == "多头":
        return "大周期多头、日线不同"
    return "方向不一致"
```

对比中如果把相等视为−1，横盘标的会被无条件推向负分。这里明确采用相等记0，并在复现时保持同样规则。价格的浮点近似若需要容差，也要先定义价格单位和容差阈值，不能在得到结果后随意改动。

综合分按照月线3、周线2、日线1的演示权重计算，范围−30至30。它只是人为选择的排序分数，不能称为预期收益或胜率。月线权重大也不代表较长周期天然更准确，验证时应比较不同权重和观察窗口。

## 6. 批量取三个周期，并保留每个失败标的

股票池先去重，再分别请求日、周、月。保留示例中的日线60根、周线30根；月线请求36根以容纳MA20，不能再以12根月线替代完整均线。每个标的都要有结果或失败原因，不仅遍历返回字典中已有的键。

```python
import pandas as pd
from quantdash import QuantDash

STOCK_POOL = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH",
              "000858.SZ", "600036.SH", "000333.SZ", "601012.SH", "600276.SH",
              "600900.SH", "601398.SH", "600030.SH", "000651.SZ", "002415.SZ",
              "600887.SH", "601166.SH", "000568.SZ", "600809.SH", "002304.SZ",
              "601888.SH", "600809.SH", "300059.SZ", "002475.SZ", "000725.SZ",
              "601899.SH", "600031.SH", "002714.SZ", "600585.SH", "000002.SZ"]


def fetch_periods(symbols, cutoffs):
    symbols = list(dict.fromkeys(symbols))
    if not symbols:
        raise ValueError("股票池为空")
    data = {}
    with QuantDash(timeout=15.0, max_retries=1) as qd:
        for period, count in [("1d", 60), ("1w", 30), ("1M", 36)]:
            data[period] = qd.klines.batch(
                symbols, period=period, count=count, adjust="forward",
                end_time=end_of_day_ms(cutoffs[period]), to_dataframe=True,
                max_workers=2, show_progress=True,
            )
    return symbols, data


def score_pool(symbols, data, cutoffs):
    results, failed, valid_frames = [], [], {}
    for symbol in symbols:
        try:
            frames = {period: normalize_closed(data[period].get(symbol), period, cutoffs[period])
                      for period in ("1d", "1w", "1M")}
            ds, ws, ms = (trend_score(frames[period]) for period in ("1d", "1w", "1M"))
            dt, wt, mt = classify(ds), classify(ws), classify(ms)
            results.append({"代码": symbol, "月线": mt, "周线": wt, "日线": dt,
                            "月得分": ms, "周得分": ws, "日得分": ds,
                            "共振": describe_resonance(dt, wt, mt),
                            "综合分": ms * 3 + ws * 2 + ds})
            valid_frames[symbol] = frames
        except (ValueError, KeyError, TypeError) as exc:
            failed.append({"symbol": symbol, "error_type": type(exc).__name__})
    columns = ["代码", "月线", "周线", "日线", "月得分", "周得分", "日得分", "共振", "综合分"]
    result = pd.DataFrame(results, columns=columns).sort_values("综合分", ascending=False)
    return result, failed, valid_frames


symbols, period_data = fetch_periods(STOCK_POOL, COMPLETE_THROUGH)
ranking, failed, normalized = score_pool(symbols, period_data, COMPLETE_THROUGH)
print("请求标的", len(symbols), "有效标的", len(ranking), "失败标的", len(failed))
print(ranking.to_string(index=False))
```

示例列表包含一次重复代码，去重后不能继续把它称为30只独立标的。三次批量方法调用也不等于“30×3=90次HTTP请求”；实际请求由分块、并发、元数据访问及重试共同决定，时间需要真实记录。

运行中若整个批量请求失败，应保留请求错误并终止正常报告，而不是返回全零评分。账户是否可取到所需周/月历史，也必须在正式使用前确认；请求参数存在不代表所有证券都有相同历史深度。

## 7. 分开查看共振、较长周期一致和反向状态

结果分组应使用统一的五项评分标签，不能把上一节解释分数混入。三周期多头、月周多头但日线不同、三周期空头是三个描述类别，而非自动执行动作。

```python
bull = ranking.loc[
    ranking["月线"].eq("多头") & ranking["周线"].eq("多头") & ranking["日线"].eq("多头")]
large_bull = ranking.loc[
    ranking["月线"].eq("多头") & ranking["周线"].eq("多头") & ranking["日线"].ne("多头")]
bear = ranking.loc[
    ranking["月线"].eq("空头") & ranking["周线"].eq("空头") & ranking["日线"].eq("空头")]
for name, group in [("三周期多头", bull), ("月周多头、日线不同", large_bull), ("三周期空头", bear)]:
    print(name, len(group))
    print(group[["代码", "月线", "周线", "日线", "综合分"]].to_string(index=False))
```

如果有效样本本身只有一小部分，分组数量也只代表这部分。报告应同时输出失败标的数量及原因，不用“没有共振标的”掩盖月线权限不足或价格数据未通过检查。

## 8. 动量确认要数清楚间隔

N个周期的价格变化需要N+1个价格点。20日动量比较最后一个收盘与20个间隔之前的收盘，应使用`iloc[-21]`，而不是`iloc[-20]`；8周同理需要9根周线。缺失不能返回0，因为0有明确的“价格未变化”含义。

```python

def momentum(frame, intervals):
    if intervals < 1 or len(frame) < intervals + 1:
        raise ValueError("动量窗口不足")
    close = frame["close"]
    return float(close.iloc[-1] / close.iloc[-(intervals + 1)] - 1)


momentum_rows = []
for symbol in bull["代码"]:
    frames = normalized[symbol]
    momentum_rows.append({"代码": symbol,
        "20日动量": momentum(frames["1d"], 20),
        "8周动量": momentum(frames["1w"], 8)})
momentum_table = pd.DataFrame(momentum_rows, columns=["代码", "20日动量", "8周动量"])
if not momentum_table.empty:
    momentum_table = momentum_table.sort_values("20日动量", ascending=False)
print(momentum_table.to_string(index=False))
```

“按动量排序”需要真正调用排序，而不是只计算列后就把显示顺序称为排序。这里默认按20日动量降序，不把日动量和周动量未经说明相加。如果要设计新的综合排序，应单独定义权重和评估条件。

## 9. 将流程保存为可复查的研究任务

把前面通用函数放入脚本，调用时将完整周期边界、样本池和库版本一同归档。下面封装取数、评分、CSV和失败报告。它不是在运行环境里实际创建计划任务，也不会触发交易。

```python
import json
from pathlib import Path


def resonance_scan(symbols, cutoffs, output="resonance-output"):
    requested, data = fetch_periods(symbols, cutoffs)
    ranking, failures, valid_frames = score_pool(requested, data, cutoffs)
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    ranking.to_csv(folder / "ranking.csv", index=False, encoding="utf-8-sig")
    report = {"requested": len(requested), "valid": len(ranking),
              "failures": failures, "complete_through": cutoffs,
              "score_contract": "five comparisons; ties=0; month/week/day weights=3/2/1",
              "adjust": "forward", "complete": not failures}
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    if failures:
        raise RuntimeError("存在缺数或无效标的，结果只能作为部分样本")
    return ranking, valid_frames
```

使用原生周/月入口可以减少自己聚合日线的代码，但并不免除周期含义验证。如果改用日线合成，则还需要逐组确定开高低收、成交量和成交额聚合、节假日、不完整首尾周期以及标签。两条路径都应检查，不存在只换一个参数就消除全部时间问题的结论。

## 10. 怎样评估这套规则

这套方法可以帮助把窗口冲突显式表达出来，例如日线偏强、周线偏弱时，不把短窗口结论直接推广到较长窗口。但“过滤掉一些信号”并不等于收益更高，也可能减少样本、延迟识别或引入选择偏差。

| 研究状态 | 能描述什么 | 不能直接推出什么 |
| --- | --- | --- |
| 日线多头、周线空头 | 短长窗口分类不同 | 日线信号必然是假的 |
| 月周多头、日线空头 | 较长窗口与近期表现不同 | 应继续持有或立即买入 |
| 三周期多头 | 三组规则同时满足 | 未来必然延续、可靠性已提高 |
| 月线历史不足 | 无法完成既定MA20规则 | 标的属于震荡或中性 |

正式验证应冻结每个观察时点可获得的数据，逐步向前计算，加入真实交易约束、成本和样本外评估。周/月最终值如果在当时尚未形成，不能用于解释此前日线的决策。复权历史可能修订，也应记录快照和锚点，而不是只保留最终评分表。

本文没有执行新的市场扫描、回测或策略胜率测试，代码的静态可读性也不能替代数值复现。接口能力与当前账号可获得的数据范围分别核对；方法名相同并不证明所有市场或日期都具有相同覆盖。

## 11. 小结

多周期研究需要先解决完整周期、窗口数量、缺失状态和时间顺序，再谈共振标签。保留单标的解释、五项评分、三类分组、动量排序与整批归档，可以让结果被逐项核对。所有标签和权重都属于明确的演示规则，适合研究比较，不应写成“趋势一目了然”或交易效果保证。

## 12. 参考

- [QuantDash Python SDK](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
