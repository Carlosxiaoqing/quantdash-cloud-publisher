# 市场温度计怎么计算：广度、成交额与有效样本的完整报告

**一句话回答：** 市场温度计应分别描述快照有效样本和历史均线样本，报告广度、强弱分布、成交额集中与覆盖缺口；它是观察工具，不是市场预测或自动交易信号。

## 1. 指数涨跌之外，还需要哪些观察

指数可以被少数权重标的显著影响，不能单独代表所有股票的状态。研究者可以同时观察上涨、下跌和平盘数量，涨跌超过3%与5%的分布、成交额前列，以及一部分活跃样本处于20日均线以上的比例。

这些指标回答不同问题，必须保留各自分母。尤其用成交额前300只取得历史后算均线，得到的是这批可见且历史足够的活跃样本，不是全市场均线覆盖。把两种比例混写在同一个“市场强度”数字里，会丢掉最重要的范围信息。

| 可能看到的组合 | 可以描述的现象 | 不应直接推出 |
| --- | --- | --- |
| 指数涨、有效多数也涨 | 本观察范围内同步上涨 | 明天继续上涨 |
| 指数涨、上涨比例低 | 权重与广度可能分化 | 资金真实流向已证明 |
| 指数波动小、强势数量增加 | 横截面分布发生变化 | 某类股票应该买入 |

## 2. 获取快照并规范涨跌幅

准备已有授权、`quantdash`、`pandas`与Markdown表格输出所需`tabulate`。Key通过环境配置，不进入脚本或日志。下面提供一个快照规范函数：涨跌幅用价格与昨收推导为小数，避免未知扩展字段单位与0.03、0.05阈值相混。

缺失、非法或零昨收记录应列入排除名单，不能被当成平盘。可选名称字段没有返回时显示“未提供”，不猜公司名称。



```bash
pip install quantdash pandas tabulate
export QUANTDASH_API_KEY="your-api-key"
```





```python
import math
import pandas as pd

def normalise_quotes(frame):
    required = {"symbol", "last_price", "prev_close", "amount", "timestamp"}
    if frame.empty or not required.issubset(frame.columns):
        raise ValueError("快照为空或缺少必要字段")
    if frame["symbol"].duplicated().any():
        raise ValueError("标的重复")
    out = frame.copy()
    for name in ("last_price", "prev_close", "amount"):
        out[name] = pd.to_numeric(out[name], errors="raise")
    ok = out[["last_price", "prev_close", "amount"]].apply(lambda col: col.map(math.isfinite)).all(axis=1)
    ok &= (out["last_price"] > 0) & (out["prev_close"] > 0) & (out["amount"] >= 0)
    quote_dates = pd.to_datetime(out["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    out["trade_date"] = quote_dates
    ok &= quote_dates == quote_dates.max()
    rejected = out.loc[~ok, "symbol"].tolist()
    out = out.loc[ok].copy()
    if out.empty:
        raise ValueError("无有效观察，不能生成平盘或零温度结论")
    out["change_fraction"] = out["last_price"] / out["prev_close"] - 1
    if "ext.name" not in out:
        out["ext.name"] = "未提供"
    out.attrs["rejected_symbols"] = rejected
    out.attrs["returned_count"] = len(frame)
    return out

def pct_or_na(value):
    return "N/A" if value is None or pd.isna(value) else f"{value:.1%}"

import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

quotes = normalise_quotes(qd.quotes.get(universes=["CN_Stock"], to_dataframe=True))

print(len(quotes))
print(quotes[["symbol", "last_price", "prev_close", "volume", "amount", "ext.name", "change_fraction"]].head())
```



`CN_Stock`、`CN_ETF`、`US_Stock`和`HK_Stock`是接口示例中的标的池标识；实际范围与权限以当前账号及返回为准。调用整池不自动证明所有上市股票都在结果里，报告用“本次返回/有效数量”表达，不先承诺固定全市场总数。

## 3. 上涨、下跌、平盘与有效分母

先规范数据，再按正、负、零计算数量。因为无效行已被独立排除，`total-up-down`才可以解释为有效平盘；如果直接对含NaN的列比较，缺失值会被误算成平盘。



```python
def calc_basic_breadth(quotes):
    df = quotes.copy()
    change_pct = df["change_fraction"]

    total = len(df)
    up = int((change_pct > 0).sum())
    down = int((change_pct < 0).sum())
    flat = total - up - down

    return {
        "total": total,
        "up": up,
        "down": down,
        "flat": flat,
        "up_ratio": up / total if total else 0,
        "down_ratio": down / total if total else 0,
    }
```





```python
breadth = calc_basic_breadth(quotes)

print(f"全市场标的数: {breadth['total']}")
print(f"上涨家数: {breadth['up']} ({breadth['up_ratio']:.1%})")
print(f"下跌家数: {breadth['down']} ({breadth['down_ratio']:.1%})")
print(f"平盘家数: {breadth['flat']}")
```



指数与上涨比例可以互相补充，但不能由某次指数涨0.5%、上涨比例25%的示意组合反推真实行业资金。这里的数字只是解释指标的数学关系，具体观察值应由程序在明确日期生成。

## 4. 3%和5%的分布阈值

保留正负3%与5%四个阈值，数据一律使用小数。它们用于描述本范围的涨跌幅分布，不代表交易动机、风险偏好或未来“赚钱效应”已经被证明。若改阈值，需要记录变更，否则历史报告不可直接比较。



```python
def calc_strength_distribution(quotes):
    df = quotes.copy()
    change_pct = df["change_fraction"]

    return {
        "rise_gt_3pct": int((change_pct >= 0.03).sum()),
        "rise_gt_5pct": int((change_pct >= 0.05).sum()),
        "fall_gt_3pct": int((change_pct <= -0.03).sum()),
        "fall_gt_5pct": int((change_pct <= -0.05).sum()),
    }
```



## 5. 成交额前列：集中度不是资金净流入

按同一来源的原始成交额排序，保留前20条作进一步观察。成交额体现成交规模，不等于净流入，也不能据此推断买方身份、行业逻辑或某只股票值得交易。若要关联行业，应使用独立核实的数据与生效时点。

跨市场时计价货币、覆盖和字段单位不应混成一个榜单；此处每次只在一个标的池内部排序，不对尚未证实的量额作跨来源换算。



```python
top_amount = quotes.sort_values("amount", ascending=False).head(20)

print(
    top_amount[[
        "symbol",
        "ext.name",
        "last_price",
        "change_fraction",
        "amount",
    ]]
)
```



## 6. 前300活跃样本的20日均线上方比例

保留成交额前300的研究范围、60条日线请求和前复权参数。这个接口返回标的字典，部分失败或历史不足都可能减少实际分母；不能把没有历史的股票算作均线下方，也不能在有效样本为0时输出“0%所以很冷”。

计算均线使用历史序列自己的最后收盘与同口径MA20，不把原始快照价格直接拿来与调整价格均线比较。真实报告还应核对各股日线与快照的目标日一致，不能把盘中未完成日线当收盘结论。



```python
active_symbols = (
    quotes.sort_values("amount", ascending=False)
    .head(300)["symbol"]
    .tolist()
)

dfs = qd.klines.batch(
    active_symbols,
    period="1d",
    count=60,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)
```





```python
def calc_above_ma20_ratio(dfs, expected_date=None):
    total, above, skipped = 0, 0, []
    for symbol, frame in dfs.items():
        if frame is None or len(frame) < 20:
            skipped.append(symbol); continue
        one = frame.sort_values("trade_date").copy()
        if one["trade_date"].duplicated().any():
            raise ValueError("历史日线重复日期")
        if expected_date is not None and str(one["trade_date"].iloc[-1])[:10] != str(expected_date)[:10]:
            skipped.append(symbol); continue
        close = pd.to_numeric(one["close"], errors="raise")
        if close.isna().any() or (close <= 0).any():
            skipped.append(symbol); continue
        ma20 = close.rolling(20).mean().iloc[-1]
        if pd.isna(ma20):
            skipped.append(symbol); continue
        total += 1
        above += int(close.iloc[-1] > ma20)
    return {"ratio": above / total if total else None,
            "valid": total, "above": above, "skipped": skipped}
```





```python
ma_report = calc_above_ma20_ratio(dfs, expected_date=quotes["trade_date"].max())
above_ma20_ratio = ma_report["ratio"]
print(f"活跃股票中站上20日线比例: {pct_or_na(above_ma20_ratio)}")
```



| 历史有效样本MA20上方比例 | 本地演示标签 |
| --- | --- |
| 70%以上 | 较高 |
| 50%–70% | 中高 |
| 30%–50% | 中低 |
| 30%以下 | 较低 |
| 无有效历史 | 数据不足，不生成强弱结论 |

这些区间是待校准的本地描述规则，不是通用市场定律。60个请求观察不等于所有股票都有60个有效交易日；MA20上方比例的有效数、被跳过数量和具体名单要进入报告。

## 7. 完整的Markdown温度报告

下面整合规范快照、广度分布、活跃样本历史、MA20和成交额前10展示。标签条件保留为原研究情景：上涨比例65%、MA比例60%为一组较高条件，50%与45%为另一组，低上涨比例35%或弱股超过500为偏冷情景。这些绝对阈值没有跨市场校准，所以非A股范围只展示指标，不沿用状态标签。

单次报告必须保存生成时间、观察范围和各层分母。接口失败不要输出一个空报告并写“今日平盘”，数据不足也不要生成可操作的强弱判断。



```python
import math
import pandas as pd

def normalise_quotes(frame):
    required = {"symbol", "last_price", "prev_close", "amount", "timestamp"}
    if frame.empty or not required.issubset(frame.columns):
        raise ValueError("快照为空或缺少必要字段")
    if frame["symbol"].duplicated().any():
        raise ValueError("标的重复")
    out = frame.copy()
    for name in ("last_price", "prev_close", "amount"):
        out[name] = pd.to_numeric(out[name], errors="raise")
    ok = out[["last_price", "prev_close", "amount"]].apply(lambda col: col.map(math.isfinite)).all(axis=1)
    ok &= (out["last_price"] > 0) & (out["prev_close"] > 0) & (out["amount"] >= 0)
    quote_dates = pd.to_datetime(out["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    out["trade_date"] = quote_dates
    ok &= quote_dates == quote_dates.max()
    rejected = out.loc[~ok, "symbol"].tolist()
    out = out.loc[ok].copy()
    if out.empty:
        raise ValueError("无有效观察，不能生成平盘或零温度结论")
    out["change_fraction"] = out["last_price"] / out["prev_close"] - 1
    if "ext.name" not in out:
        out["ext.name"] = "未提供"
    out.attrs["rejected_symbols"] = rejected
    out.attrs["returned_count"] = len(frame)
    return out

def pct_or_na(value):
    return "N/A" if value is None or pd.isna(value) else f"{value:.1%}"

import pandas as pd
from datetime import datetime
from quantdash import QuantDash


def calc_basic_breadth(quotes):
    change_pct = quotes["change_fraction"]
    total = len(quotes)
    up = int((change_pct > 0).sum())
    down = int((change_pct < 0).sum())
    flat = total - up - down
    return total, up, down, flat


def calc_strength_distribution(quotes):
    change_pct = quotes["change_fraction"]
    return {
        "rise_gt_3pct": int((change_pct >= 0.03).sum()),
        "rise_gt_5pct": int((change_pct >= 0.05).sum()),
        "fall_gt_3pct": int((change_pct <= -0.03).sum()),
        "fall_gt_5pct": int((change_pct <= -0.05).sum()),
    }


def calc_above_ma20_ratio(dfs, expected_date=None):
    total, above, skipped = 0, 0, []
    for symbol, frame in dfs.items():
        if frame is None or len(frame) < 20:
            skipped.append(symbol); continue
        one = frame.sort_values("trade_date").copy()
        if one["trade_date"].duplicated().any():
            raise ValueError("历史日线重复日期")
        if expected_date is not None and str(one["trade_date"].iloc[-1])[:10] != str(expected_date)[:10]:
            skipped.append(symbol); continue
        close = pd.to_numeric(one["close"], errors="raise")
        if close.isna().any() or (close <= 0).any():
            skipped.append(symbol); continue
        ma20 = close.rolling(20).mean().iloc[-1]
        if pd.isna(ma20):
            skipped.append(symbol); continue
        total += 1
        above += int(close.iloc[-1] > ma20)
    return {"ratio": above / total if total else None,
            "valid": total, "above": above, "skipped": skipped}


def market_temperature_label(up_ratio, above_ma20_ratio, weak_count):
    if above_ma20_ratio is None:
        return "历史数据不足"
    if up_ratio >= 0.65 and above_ma20_ratio >= 0.6:
        return "偏热"
    if up_ratio >= 0.5 and above_ma20_ratio >= 0.45:
        return "偏强"
    if up_ratio <= 0.35 or weak_count > 500:
        return "偏冷"
    return "震荡"


def build_market_report(universe="CN_Stock"):
    qd = QuantDash()

    quotes = normalise_quotes(qd.quotes.get(universes=[universe], to_dataframe=True))
    quotes = quotes.dropna(subset=["change_fraction", "amount"])

    total, up, down, flat = calc_basic_breadth(quotes)
    dist = calc_strength_distribution(quotes)

    active_symbols = (
        quotes.sort_values("amount", ascending=False)
        .head(300)["symbol"]
        .tolist()
    )
    dfs = qd.klines.batch(
        active_symbols,
        period="1d",
        count=60,
        adjust="forward",
        to_dataframe=True,
        show_progress=True,
    )
    ma_report = calc_above_ma20_ratio(dfs, expected_date=quotes["trade_date"].max())
    above_ma20_ratio = ma_report["ratio"]

    up_ratio = up / total if total else 0
    label = market_temperature_label(
        up_ratio,
        above_ma20_ratio,
        dist["fall_gt_3pct"],
    )

    if universe != "CN_Stock":
        label = "其他市场阈值未校准，仅展示观察值"
    missing_history = sorted(set(active_symbols) - set(dfs))
    top_amount = quotes.sort_values("amount", ascending=False).head(10)

    lines = []
    lines.append(f"# 市场温度计 {datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")
    lines.append(f"- 标的池：{universe}")
    lines.append(f"- 快照返回/有效：{quotes.attrs.get('returned_count')} / {len(quotes)}")
    lines.append(f"- MA请求/返回/有效：{len(active_symbols)} / {len(dfs)} / {ma_report['valid']}")
    lines.append(f"- 缺历史标的：{missing_history}")
    lines.append(f"- 历史不足或无效：{ma_report['skipped']}")
    lines.append(f"- 市场状态：{label}")
    lines.append(f"- 上涨家数：{up} / {total} ({up_ratio:.1%})")
    lines.append(f"- 下跌家数：{down} / {total} ({down / total:.1%})")
    lines.append(f"- 平盘家数：{flat}")
    lines.append(f"- 涨幅超过 3%：{dist['rise_gt_3pct']}")
    lines.append(f"- 涨幅超过 5%：{dist['rise_gt_5pct']}")
    lines.append(f"- 跌幅超过 3%：{dist['fall_gt_3pct']}")
    lines.append(f"- 跌幅超过 5%：{dist['fall_gt_5pct']}")
    lines.append(f"- 活跃股票站上 20 日线比例：{pct_or_na(above_ma20_ratio)}")
    lines.append("")
    lines.append("## 成交额 Top 10")
    lines.append("")
    lines.append(top_amount[["symbol", "ext.name", "last_price", "change_fraction", "amount"]].to_markdown(index=False))
    lines.append("")
    lines.append("数据来源：QuantDash (https://quantdash.net/)")

    return "\n".join(lines)


if __name__ == "__main__":
    report = build_market_report("CN_Stock")
    print(report)

    with open("market-temperature.md", "w", encoding="utf-8") as f:
        f.write(report)
```



## 8. 读报告时看变化，也看覆盖变化

| 报告项目 | 正确的观察重点 |
| --- | --- |
| 上下平数量 | 本次有效快照中的分布与被排除数量 |
| 正负3%/5% | 阈值固定前提下的横截面变化 |
| MA20比例 | 该活跃名单的有效历史分母 |
| 成交额前10/20 | 排序范围与来源单位，非净流入 |
| 温度标签 | 本地摘要规则，非预测与买卖信号 |

如果今天有效覆盖少了一半，比例变化可能来自样本改变，而不只是市场变化。长期记录应同时保存原始总数、有效总数、被排除名单和历史覆盖，不要只留下一个“偏热/偏冷”的词。

## 9. 扩展到ETF、美股和港股

入口可以替换池标识，具体账号是否可访问需另行验证。不同市场时区、交易日、涨幅分布、价格规则和成交结构不同，不能把A股阈值直接复制过去。本模板对这些范围停用未校准状态标签，保留原始指标和范围说明。



```python
report = build_market_report("CN_ETF")
```





```python
report = build_market_report("US_Stock")
```





```python
report = build_market_report("HK_Stock")
```



## 10. 看板扩展与持续记录

后续可以使用Streamlit显示数量和状态，Plotly画分布，把每日快照摘要保存CSV，并为已定义的异常状态做展示提醒。5分钟刷新只是一个本地调度示例，仍需遵守真实账户规则和时段，不构成官方时效或服务保证。

如果把需求交给编程工具，应让它保留有效分母、失败清单和数据不足状态，而不是只美化状态颜色。下面是需求文字示例，不会在本任务中调用任何模型或创建新日程。



```text
将现有市场观察脚本整理成看板：
1. 展示快照返回数、有效数与被排除名单。
2. 展示上涨、下跌、平盘和正负3%/5%数量。
3. 展示成交额Top20，明确原始单位与标的池。
4. 单列MA请求数、返回数、有效数及不足原因。
5. 非校准市场只展示指标；数据不足时不生成强弱标签。
6. 保留观察时刻、原始记录和错误，不改变取数授权。
```



## 11. 补充排查

**1. 为什么不直接使用ext.change_pct？**

字段名不能替代单位合同。本例直接从价格与昨收推导小数，保证3%写成0.03；若采用扩展字段，先核实实际单位与缺失规则。

**2. 活跃300只均线上方比例可以叫全市场趋势比例吗？**

不可以。它仅代表该活跃名单里有足够历史的有效样本，应把请求、返回和有效数量一起报告。分母改变时不能只比较百分比。

**3. 温度偏冷是否意味着应该减仓？**

本文不作这类决定。标签只是本地观察摘要，不证明未来收益；数据、阈值、策略风险和执行约束属于不同层次，不能被一个颜色替代。

## 12. 小结

市场温度计的价值是把观察条件和分布记录下来，而不是替代判断。规范字段、守住有效分母、展示覆盖缺口，再长期积累同口径报告，才能解释市场内部结构的变化。

## 13. 参考

- [QuantDash SDK 0.1.0快照及批量日线](https://pypi.org/project/quantdash/0.1.0/)
