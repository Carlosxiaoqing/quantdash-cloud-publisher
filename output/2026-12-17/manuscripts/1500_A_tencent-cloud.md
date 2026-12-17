# 跨市场相关性怎么对齐：收益、交易日、隔夜可得时刻与完整报告

**一句话回答：** 先在各市场自己的交易序列上计算收益，再明确日期、时区与数据可得时刻的匹配规则；相关、滞后和条件统计只能描述样本，不能直接证明谁导致谁。

## 1. 把跨市场直觉变成明确问题

“隔夜美股涨，A股就会涨”缺少可检验条件：哪一个标的、哪个样本期、多大变化、目标市场哪个收益区间？“港股科技与A股科技相关”也要回答关系是否持续、在什么时段失效，以及代表标的是否真的匹配研究对象。

这篇保留相关矩阵、前后移位、60观察滚动相关、涨跌超过1%的条件统计和Markdown报告。没有执行新的行情实验，也不引用一张看似精确的相关矩阵当实际结果。所有结果由读者在明确授权与数据版本下独立计算。

| 常见说法 | 必须补充的研究条件 |
| --- | --- |
| 美股上涨有利于A股 | 来源/目标标的、信息可得时刻、收益区间 |
| 港股可以预判A股 | 是否样本外成立、是否只是共同因素 |
| 跨市场关系越来越强 | 样本区间、滚动窗口和缺失日处理 |
| 一个相关系数足够 | 有效配对数量、波动阶段和稳健性 |

## 2. 研究名单与统一接口的边界

名单保留沪深300ETF、中证500ETF、创业板ETF、两个美股ETF及一只港股标识。ETF或单股只是研究代理，不等于整个市场，也不能不加说明地将港股单家公司与美股宽基视作同类指数。具体可访问范围需要账户实际授权确认。



```python
SYMBOLS = {
    "hs300": "510300.SH",   # 沪深300 ETF 示例
    "zz500": "510500.SH",   # 中证500 ETF 示例
    "cyb": "159915.SZ",     # 创业板 ETF 示例
    "nasdaq": "QQQ.US",     # 纳斯达克100 ETF 示例
    "sp500": "SPY.US",      # 标普500 ETF 示例
    "tencent": "00700.HK",  # 腾讯控股示例
}
```





```bash
pip install quantdash pandas tabulate
```





```bash
export QUANTDASH_API_KEY="your-api-key"
```



SDK统一了请求入口与基础字段，但没有消除市场交易日、时区、复权和信息可得时刻的差别。下面保留800条、日线、前复权批量查询；请求数量不等于严格三年，必须保存每个标的实际首尾日期与缺失情况。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

SYMBOLS = {
    "hs300": "510300.SH",
    "zz500": "510500.SH",
    "cyb": "159915.SZ",
    "nasdaq": "QQQ.US",
    "sp500": "SPY.US",
    "tencent": "00700.HK",
}

dfs = qd.klines.batch(
    list(SYMBOLS.values()),
    period="1d",
    count=800,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)
```



## 3. 价格矩阵用于展示，收益矩阵另行构建

先按各市场交易日整理价格，可以直接看到休市造成的空白。它有助于观察数据范围，但不能先把价格裁成日期交集再计算收益，否则某些行对应跨多日累计，另一些仍是单交易日收益，比较窗口已被混合。



```python
def build_close_matrix(dfs: dict[str, pd.DataFrame], name_map: dict[str, str]) -> pd.DataFrame:
    reverse_map = {symbol: name for name, symbol in name_map.items()}
    series = []

    for symbol, df in dfs.items():
        if symbol not in reverse_map or df is None or df.empty:
            raise ValueError("缺少请求标的数据或返回意外标的")
        name = reverse_map[symbol]
        one = df.sort_values("trade_date").copy()
        one["trade_date"] = pd.to_datetime(one["trade_date"])
        if one["trade_date"].duplicated().any():
            raise ValueError("单市场交易日期重复")
        s = one.set_index("trade_date")["close"]
        s.name = name
        series.append(s)

    close = pd.concat(series, axis=1).sort_index()
    return close


close = build_close_matrix(dfs, SYMBOLS)
print(close.tail())
```



正确的第一步是在每个市场自己的完整交易序列上计算相邻交易观察收益，再按研究规则对齐。下面将共同有效日期作为描述性比较样本，并保留未对齐矩阵用于之后按可得时刻匹配。即使这样，不同市场同一日期的收盘也并非同一时刻，不能据此立即作预测。



```python
def build_return_matrix(mapping, names):
    series = []
    for name, symbol in names.items():
        if symbol not in mapping or mapping[symbol] is None:
            raise ValueError("缺少请求标的:" + symbol)
        one = mapping[symbol].copy().sort_values("trade_date")
        if one.empty or one["trade_date"].duplicated().any():
            raise ValueError("空序列或重复交易日")
        one["trade_date"] = pd.to_datetime(one["trade_date"])
        close = pd.to_numeric(one.set_index("trade_date")["close"], errors="raise")
        if close.isna().any() or (close <= 0).any():
            raise ValueError("价格不合要求")
        # 先在每个市场自己的原始交易序列上计算，不先裁成交集价格。
        series.append(close.pct_change(fill_method=None).rename(name))
    return pd.concat(series, axis=1).sort_index()

ret_unaligned = build_return_matrix(dfs, SYMBOLS)
ret = ret_unaligned.dropna()
if ret.empty:
    raise ValueError("没有共同有效收益观察")
```



前填可以用于展示连续净值，但会将某市场休市日变成零收益。若将前填版本作为敏感性分析，应与主统计分开并说明性质，不能在报告里悄悄替代真实收益序列。下面只展示这种差别，不把它作为主相关输入。



```python
close_ffill = close.ffill().dropna()
ret_ffill = close_ffill.pct_change(fill_method=None).dropna()
```



## 4. 收益率相关矩阵与有效样本

相关系数是样本内线性关系度量，不证明因果、预测可用或未来稳定。常数序列、短样本和缺失配对可能得到空值；报告应保留，而不是把无法计算的值填成0。也要输出参与相关计算的观察数，避免把20个样本与500个样本视作同样可靠。



```python
corr = ret.corr()
print(corr.round(3))
```





```python
pair_counts = ret.notna().astype(int).T.dot(ret.notna().astype(int))
print(pair_counts)
```



例如某个合成演示系数为0.25，只能说明这个示意数值所表达的线性关系大小，不代表本次纳斯达克与创业板的真实相关性。文章不公布未执行的实际矩阵，也不把同市场相关通常较高写成每个样本都成立的事实。

## 5. 前后移位只是探索，不自动等于隔夜

保留前后5个共同样本行的移位相关函数。这里的`lag=1`表示来源列移动一行，不是一个固定自然日，更不是已经核实的隔夜可得信息。节假日、夏令时和不同交易日历会让这几个概念分开。

负移位还可能将未来信息放到当前观察旁边，只能用于描述性探索，不能直接送入策略。结果表必须写清正负方向和观察单位。



```python
lead_lag = pd.DataFrame({
    "nasdaq_prev_shared_row_vs_hs300": ret["nasdaq"].shift(1).corr(ret["hs300"]),
    "nasdaq_prev_shared_row_vs_cyb": ret["nasdaq"].shift(1).corr(ret["cyb"]),
    "sp500_prev_shared_row_vs_hs300": ret["sp500"].shift(1).corr(ret["hs300"]),
    "sp500_prev_shared_row_vs_zz500": ret["sp500"].shift(1).corr(ret["zz500"]),
}, index=["corr"])

print(lead_lag.T.round(3))
```





```python
def lag_corr(source: pd.Series, target: pd.Series, max_lag=5) -> pd.DataFrame:
    rows = []
    for lag in range(-max_lag, max_lag + 1):
        rows.append({
            "lag": lag,
            "corr": source.shift(lag).corr(target),
        })
    return pd.DataFrame(rows)


lag_table = lag_corr(ret["nasdaq"], ret["cyb"], max_lag=5)
print(lag_table)
```



## 6. 用明确可得时刻研究隔夜配对

若问题是“目标市场决策时刻以前最新已知的美国收益”，需要来源可得时刻与目标决策时刻。日K的时间标签不能自动当成真实收盘或公布时刻；下例要求独立核实的会话文件，缺资料时不作这个条件统计。

`us-source-availability.csv`需含`trade_date,available_at`，`cn-target-sessions.csv`需含`trade_date,decision_at`，时刻都包含时区。向后匹配且不允许同刻，保证来源严格早于目标决策。配对还保留距可得时间的小时数，便于审查假期陈旧信息；是否排除过旧信息应有事先规则。



```python
from pathlib import Path

def align_available_returns(source_returns, target_returns, source_events, target_sessions):
    # events: trade_date,available_at；sessions: trade_date,decision_at。
    # 时刻来自独立核实的交易日历及数据可得合同，不能用日K标签猜收盘时刻。
    events = source_events.copy()
    sessions = target_sessions.copy()
    for frame in (events, sessions):
        frame["trade_date"] = pd.to_datetime(frame["trade_date"]).dt.strftime("%Y-%m-%d")
        if frame["trade_date"].duplicated().any():
            raise ValueError("会话日期重复")
    events["available_at"] = pd.to_datetime(events["available_at"], utc=True)
    sessions["decision_at"] = pd.to_datetime(sessions["decision_at"], utc=True)
    source = source_returns.dropna().copy()
    source.index = pd.to_datetime(source.index).strftime("%Y-%m-%d")
    target = target_returns.dropna().copy()
    target.index = pd.to_datetime(target.index).strftime("%Y-%m-%d")
    events["source_return"] = events["trade_date"].map(source)
    sessions["target_return"] = sessions["trade_date"].map(target)
    events = events.dropna(subset=["source_return", "available_at"]).sort_values("available_at")
    sessions = sessions.dropna(subset=["target_return", "decision_at"]).sort_values("decision_at")
    joined = pd.merge_asof(sessions, events, left_on="decision_at", right_on="available_at",
                           direction="backward", allow_exact_matches=False,
                           suffixes=("_target", "_source"))
    joined["availability_age_hours"] = (joined["decision_at"] - joined["available_at"]).dt.total_seconds() / 3600
    return joined

source_events = pd.read_csv(Path("us-source-availability.csv"))
target_sessions = pd.read_csv(Path("cn-target-sessions.csv"))
pairs = align_available_returns(ret_unaligned["nasdaq"], ret_unaligned["cyb"],
                                 source_events, target_sessions)
pairs = pairs.dropna(subset=["source_return", "target_return"])
if pairs.empty:
    raise ValueError("没有可得时刻合格的配对")
```



## 7. 60个共同有效观察的滚动相关

保留60观察滚动窗口，并明确它不是固定60个自然日。样本不足时输出不足提示，不能对空序列调用最后一项。比较平均、最高和最低时，也应保留有效窗口数；极值只是探索，不宜据此挑选表现最好的一个阶段作为结论。



```python
rolling_corr = ret["nasdaq"].rolling(60).corr(ret["cyb"])

print(rolling_corr.dropna().tail())
valid_rolling = rolling_corr.dropna()
print("最近60个共同有效观察相关性:", valid_rolling.iloc[-1] if len(valid_rolling) else "不足60个观察")
print("历史平均相关性:", rolling_corr.mean())
print("历史最高相关性:", rolling_corr.max())
print("历史最低相关性:", rolling_corr.min())
```





```python
rolling_corr.to_csv("nasdaq_cyb_rolling_corr.csv", encoding="utf-8-sig")
```



## 8. 上涨超过1%的条件统计与同范围基准

条件样本使用第6节的可得时刻配对，而不是再用机械`shift(1)`冒充隔夜。计算样本数、上涨比例、均值和中位数，并与完全相同的已配对范围作基准比较。条件样本很少时，均值容易被少数极端观察改变，不能只展示一个胜率。

这里的目标收益仍为目标市场相邻收盘收益，含决策时刻以前已反映的跳空部分；它只是关联描述。若研究可交易收益，需要另定义决策后入场和退出价格，不能从这份统计直接下单。



```python
condition = pairs["source_return"] > 0.01
sample = pairs.loc[condition, "target_return"]
stats = {"sample_size": len(sample), "win_rate": (sample > 0).mean(),
         "avg_return": sample.mean(), "median_return": sample.median()}
print(stats)
```





```python
base_sample = pairs["target_return"]
baseline = {"sample_size": len(base_sample), "win_rate": (base_sample > 0).mean(),
            "avg_return": base_sample.mean(), "median_return": base_sample.median()}
print("条件样本:", stats)
print("相同配对范围基准:", baseline)
```



## 9. 下跌条件与非对称性

来源收益低于-1%的配对另外统计，并保留最差观察。涨、跌两组必须使用同样的窗口、缺失和可得规则。是否存在非对称影响，取决于实际结果；不能预先写“美股下跌一定更影响A股”。重复试阈值和多个市场也会带来数据窥探，后续验证需要保留独立区间。



```python
condition_down = pairs["source_return"] < -0.01
sample_down = pairs.loc[condition_down, "target_return"]
down_stats = {"sample_size": len(sample_down), "win_rate": (sample_down > 0).mean(),
              "avg_return": sample_down.mean(), "median_return": sample_down.median(),
              "worst_return": sample_down.min()}
print(down_stats)
```



## 10. 输出完整Markdown报告

下面保留矩阵、正负条件统计和数据来源，输出的是代码运行后的真实值。无样本的比例显示`N/A`，不凭空生成一张精确报表。报告还应附样本首尾、市场代理、复权、日历和数据版本，避免同名文件代表不同研究合同。



```python
def format_pct(x):
    return f"{x:.2%}" if pd.notna(x) else "N/A"


report_lines = []
report_lines.append("# 跨市场相关性分析报告")
report_lines.append("")
report_lines.append("## 收益率相关性矩阵")
report_lines.append("")
report_lines.append(corr.round(3).to_markdown())
report_lines.append("")
report_lines.append("## 按可得时刻匹配的纳斯达克上一已知观察涨超 1% 后，创业板表现")
report_lines.append("")
report_lines.append(f"- 样本数量：{stats['sample_size']}")
report_lines.append(f"- 上涨概率：{format_pct(stats['win_rate'])}")
report_lines.append(f"- 平均收益：{format_pct(stats['avg_return'])}")
report_lines.append(f"- 中位数收益：{format_pct(stats['median_return'])}")
report_lines.append("")
report_lines.append("## 按可得时刻匹配的纳斯达克上一已知观察跌超 1% 后，创业板表现")
report_lines.append("")
report_lines.append(f"- 样本数量：{down_stats['sample_size']}")
report_lines.append(f"- 上涨概率：{format_pct(down_stats['win_rate'])}")
report_lines.append(f"- 平均收益：{format_pct(down_stats['avg_return'])}")
report_lines.append(f"- 最差收益：{format_pct(down_stats['worst_return'])}")
report_lines.append("")
report_lines.append("数据来源：QuantDash")

with open("cross_market_report.md", "w", encoding="utf-8") as f:
    f.write("\n".join(report_lines))
```



## 11. 从统计到交易，仍缺哪些条件

| 研究环节 | 当前得到的内容 | 后续仍需证明 |
| --- | --- | --- |
| 相关矩阵 | 共同观察的描述性关系 | 时段与样本外稳定性 |
| 前后移位 | 不同行偏移的探索 | 信息在当时是否可得 |
| 条件统计 | 明确配对范围的分布 | 决策后收益与费用 |
| 实际交易 | 本文没有模拟 | 成交、滑点、约束、风险与公司行为 |

开盘价可能已经反映隔夜信息，不能把收盘到收盘的统计均值都算成开盘后能取得的收益。参数和阈值反复挑选也可能只是对历史拟合，模型要保留真实试验数量与独立验证，不作买卖或收益保证。

## 12. 补充排查

**1. 为什么不能先对齐价格再算pct_change？**

对齐时可能删除某市场的正常交易日，收益就从单交易日变成跨数日，而另一市场区间不同。先在各自序列算，再明确配对规则，才能解释观察单位。

**2. shift一行为什么不就是前一天美股？**

行由当前样本索引定义，节假日可能删去多个日期。真正隔夜研究需要可靠日历与可得时刻，不能只靠行号或显示日期判断。

**3. 正相关可以解释谁影响谁吗？**

不能单凭相关系数。共同驱动、样本选择与反向影响都可能存在，描述性关系与因果结论需要不同证据。

## 13. 小结

统一取数入口只是开始。先处理本地交易序列、复权、缺失日与可得时刻，再看相关、滚动与条件分布；结果带上明确边界，跨市场直觉才变成可以复核的研究问题。

## 14. 参考

- [QuantDash SDK 0.1.0批量日线与时间参数](https://pypi.org/project/quantdash/0.1.0/)
