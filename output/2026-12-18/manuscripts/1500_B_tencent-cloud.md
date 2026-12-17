# Python跨市场日线研究：统一入口、动量比较与时间货币边界

**一句话回答：** A股、美股和港股可以共用QuantDash的代码与日线入口，但相同字段名不代表同一交易日、币种、信息时点或交易制度，策略复用仍需要市场层验收。

## 1. 统一证券身份，保留市场差异

| 市场 | 格式 | 示例 |
| --- | --- | --- |
| 上交所 | CODE.SH | 600519.SH |
| 深交所 | CODE.SZ | 000858.SZ |
| 北交所 | CODE.BJ | 830799.BJ |
| 美股 | TICKER.US | AAPL.US / TSLA.US / MSFT.US |
| 港股 | CODE.HK | 00700.HK / 09988.HK |

代码是字符串，港股前导零不能丢。同一klines.get调用可以传不同市场代码，实际市场、标的和周期权限仍以自己的账户与响应为准。接口入口统一减少字段搬运，不意味着不需要跨市场适配，更不能推断所有市场都有相同分钟历史或整池覆盖。

## 2. 单标的与批量日线

保留三个市场单标的250根示例和六只股票批量例子，明确forward调整。每个trade_date是相应市场本地日期，不能随意当成UTC日。count相同也不保证起止区间相同，需要另外检查首尾日期、缺项和价格口径。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = {
    "A股_茅台": "600519.SH",
    "美股_苹果": "AAPL.US",
    "港股_腾讯": "00700.HK",
}

for label, sym in symbols.items():
    df = qd.klines.get(
        sym,
        period="1d",
        count=250,
        adjust="forward",
        to_dataframe=True,
    )
    if df.empty:
        raise ValueError("当前标的无日线，先核覆盖与权限")
    df = df.sort_values("trade_date").reset_index(drop=True)
    print(f"\n{label} ({sym})")
    print(f"  数据量: {len(df)} 条")
    print(f"  起始日: {df['trade_date'].iloc[0]}")
    print(f"  最新日: {df['trade_date'].iloc[-1]}")
    print(f"  最新收盘价: {df['close'].iloc[-1]}")
```





```python
all_symbols = ["600519.SH", "000858.SZ", "AAPL.US", "MSFT.US", "00700.HK", "09988.HK"]

dfs = qd.klines.batch(
    all_symbols,
    period="1d",
    count=250,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

for sym, df in dfs.items():
    print(f"{sym}: {len(df)} 条")
missing = set(all_symbols)-set(dfs)
if missing:
    raise ValueError(f"批量缺标的: {sorted(missing)}")
```



## 3. 相同动量规则的理想化比较

公共价格函数先拒绝空样本、重日、非正和非有限数。20间隔动量为正时，构造至少5个收益间隔的持有块，再把信号延后一条观测；hold_days因此实际生效，而不是只写在函数注释里。多个连续正动量块可以相连。



```python
import math

def validate_daily(frame):
    if frame.empty:
        raise ValueError("日线为空")
    out = frame.sort_values("trade_date").reset_index(drop=True).copy()
    if out["trade_date"].duplicated().any():
        raise ValueError("日线日期重复")
    for col in ["open", "high", "low", "close"]:
        out[col] = pd.to_numeric(out[col], errors="raise")
        if not out[col].map(math.isfinite).all() or (out[col] <= 0).any():
            raise ValueError("价格无效")
    return out
```





```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

def momentum_strategy(df: pd.DataFrame, lookback: int = 20, hold_days: int = 5) -> dict:
    """
    动量策略：如果过去 lookback 天收益为正，持有 hold_days 天。
    """
    df = validate_daily(df)
    if len(df) <= lookback:
        raise ValueError("动量样本不足")
    df["ret"] = df["close"].pct_change(fill_method=None)
    df.loc[0, "ret"] = 0.0
    df["momentum"] = df["close"].pct_change(lookback, fill_method=None)

    if hold_days <= 0 or lookback <= 0:
        raise ValueError("持有期和回看窗必须为正")
    signals, remaining = [], 0
    for value in df["momentum"]:
        if remaining > 0:
            signals.append(1); remaining -= 1
        elif pd.notna(value) and value > 0:
            signals.append(1); remaining = hold_days - 1
        else:
            signals.append(0)
    df["signal"] = signals
    df["position"] = df["signal"].shift(1).fillna(0)

    df["strategy_ret"] = df["position"] * df["ret"]
    df["equity"] = (1 + df["strategy_ret"]).cumprod()
    df["buyhold"] = (1 + df["ret"].fillna(0)).cumprod()

    total_ret = df["equity"].iloc[-1] - 1
    bh_ret = df["buyhold"].iloc[-1] - 1
    peak = df["equity"].cummax()
    max_dd = (df["equity"] / peak - 1).min()
    sharpe = (
        df["strategy_ret"].mean() / df["strategy_ret"].std() * np.sqrt(252)
        if df["strategy_ret"].std() > 0
        else 0
    )

    return {
        "start_date": str(df["trade_date"].iloc[0]),
        "end_date": str(df["trade_date"].iloc[-1]),
        "total_return": round(total_ret, 4),
        "buyhold_return": round(bh_ret, 4),
        "max_drawdown": round(max_dd, 4),
        "sharpe": round(sharpe, 2),
        "trade_days": len(df),
    }


test_symbols = {
    "贵州茅台": "600519.SH",
    "中国平安": "601318.SH",
    "比亚迪": "002594.SZ",
    "苹果": "AAPL.US",
    "微软": "MSFT.US",
    "特斯拉": "TSLA.US",
    "腾讯": "00700.HK",
    "美团": "03690.HK",
    "小米": "01810.HK",
}

all_syms = list(test_symbols.values())

klines = qd.klines.batch(
    all_syms,
    period="1d",
    count=500,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

results = []
for name, sym in test_symbols.items():
    if sym not in klines:
        continue
    metrics = momentum_strategy(klines[sym])
    metrics["name"] = name
    metrics["symbol"] = sym
    suffix = sym.rsplit(".", 1)[-1]
    metrics["market"] = "CN" if suffix in ("SH", "SZ", "BJ") else suffix
    results.append(metrics)

result_df = pd.DataFrame(results)
print(result_df[["name", "symbol", "market", "total_return", "buyhold_return", "max_drawdown", "sharpe"]].to_string(index=False))
```



这仍是收盘到收盘的理想化持仓收益，不保证信号出现后能以旧收盘成交。无手续费、汇率、卖空、停牌或涨跌停模型；252为统一统计缩放约定。记录start/end_date以说明500根在不同市场可能覆盖不同自然时间，未经固定窗口的结果不能当作某市场更适合动量的证据。

## 4. 按市场描述结果，不做因果归因

沪深京归为CN，避免把三个交易所误当成三个国家市场。市场均值只是所选九个样本的汇总，不能外推所有证券，也不支持“美股趋势必然更强”等判断。样本选择、观察期和成本变化都可能改变结论。



```python
summary = result_df.groupby("market").agg(
    avg_return=("total_return", "mean"),
    avg_sharpe=("sharpe", "mean"),
    avg_drawdown=("max_drawdown", "mean"),
    count=("symbol", "count"),
).round(4)

print("\n=== 按市场汇总 ===")
print(summary)
```



## 5. 多市场收益拼接与真正组合的区别

保留三个市场各五只证券及等权计算代码，但明确它实际是全部证券的本币收益拼接，没有实现“每市场动量TopN”。使用共同本地日期标签只是一个教学对照，不是共同可交易时点。它没有汇率，因此不应称为人民币、美元或其他基准货币的真实组合收益。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

portfolio_symbols = {
    "CN": ["600519.SH", "000858.SZ", "601318.SH", "002594.SZ", "000001.SZ"],
    "US": ["AAPL.US", "MSFT.US", "GOOGL.US", "AMZN.US", "TSLA.US"],
    "HK": ["00700.HK", "09988.HK", "03690.HK", "01810.HK", "02318.HK"],
}

all_syms = [s for group in portfolio_symbols.values() for s in group]

klines = qd.klines.batch(
    all_syms,
    period="1d",
    count=250,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

if set(all_syms)-set(klines):
    raise ValueError("组合请求缺标的，不能静默改权重")
returns_dict = {}
for sym, df in klines.items():
    df = validate_daily(df)
    df["ret"] = df["close"].pct_change(fill_method=None)
    returns_dict[sym] = df.set_index("trade_date")["ret"]

returns_df = pd.DataFrame(returns_dict).dropna()

if returns_df.empty:
    raise ValueError("没有共同本地日期标签，不能拼接收益")
n_assets = len(returns_df.columns)
equal_weight = 1.0 / n_assets

portfolio_ret = returns_df.mean(axis=1)
portfolio_equity = (1 + portfolio_ret).cumprod()

total_return = portfolio_equity.iloc[-1] - 1
max_dd = (portfolio_equity / portfolio_equity.cummax() - 1).min()
sharpe = portfolio_ret.mean() / portfolio_ret.std() * np.sqrt(252) if portfolio_ret.std() > 0 else 0

print(f"本币收益等权拼接（非统一货币可交易组合）")
print(f"  标的数量: {n_assets}")
print(f"  累计收益: {total_return:.2%}")
print(f"  最大回撤: {max_dd:.2%}")
print(f"  按252约定缩放的统计值: {sharpe:.2f}")

for market, syms in portfolio_symbols.items():
    cols = [s for s in syms if s in returns_df.columns]
    if not cols:
        continue
    market_ret = returns_df[cols].mean(axis=1)
    market_equity = (1 + market_ret).cumprod()
    print(f"\n  {market} 子组合:")
    print(f"    累计收益: {market_equity.iloc[-1] - 1:.2%}")
    print(f"    最大回撤: {(market_equity / market_equity.cummax() - 1).min():.2%}")
```



做真实组合需要先选基准货币，再按统一估值时点取得价格和对应汇率，保留未开市证券的来源价格日期、资金和调仓规则。异币种本地收益平均不能代替这一步。跨市场分散可能受相关性影响，但相关性会变化，不能从接口统一推出波动必然降低。

## 6. 对标快照保留原观测时间

保留比亚迪/特斯拉、腾讯/Meta、阿里/亚马逊、宁德时代/松下的示例代码。共同输出timestamp，缺证券显示N/A，零前收盘拒绝除法。对标只是观察，不证明公司估值可比或存在可执行套利；不能由海外涨跌直接推导本地开盘方向。



```python
from quantdash import QuantDash

qd = QuantDash()

pairs = [
    ("比亚迪 A", "002594.SZ", "特斯拉", "TSLA.US"),
    ("腾讯", "00700.HK", "Meta", "META.US"),
    ("阿里巴巴 HK", "09988.HK", "亚马逊", "AMZN.US"),
    ("宁德时代", "300750.SZ", "松下", "PCRFY.US"),
]

all_symbols = []
for pair in pairs:
    all_symbols.extend([pair[1], pair[3]])

quotes = qd.quotes.get(symbols=all_symbols, to_dataframe=True)

if quotes.empty or quotes["symbol"].duplicated().any():
    raise ValueError("快照为空或重复")
if not quotes[["last_price", "prev_close"]].apply(lambda col: col.map(lambda x: math.isfinite(float(x)))).all().all() or (quotes[["last_price", "prev_close"]] <= 0).any().any():
    raise ValueError("前收盘不可作分母")
print(quotes[["symbol", "timestamp", "last_price", "prev_close"]])

for cn_name, cn_sym, us_name, us_sym in pairs:
    cn_row = quotes[quotes["symbol"] == cn_sym]
    us_row = quotes[quotes["symbol"] == us_sym]

    cn_chg = (
        (cn_row["last_price"].values[0] - cn_row["prev_close"].values[0])
        / cn_row["prev_close"].values[0]
        if not cn_row.empty
        else None
    )
    us_chg = (
        (us_row["last_price"].values[0] - us_row["prev_close"].values[0])
        / us_row["prev_close"].values[0]
        if not us_row.empty
        else None
    )

    cn_str = f"{cn_chg:+.2%}" if cn_chg is not None else "N/A"
    us_str = f"{us_chg:+.2%}" if us_chg is not None else "N/A"

    print(f"{cn_name}({cn_sym}) {cn_str}  vs  {us_name}({us_sym}) {us_str}")
```



同一响应内各证券仍可能异步。非交易时段“最新可用”不必然等于上一交易日收盘，可能有停牌、权限或覆盖原因，应按时间和会话核对，不替接口编造统一保证。

## 7. 日历、货币与会话分开处理

下面保留价格表拼接，但只展示共同本地日期，去掉将ffill当作同步交易日的做法。需要估值时可在明确价格年龄和可得时间后前向沿用，不能把填充价格用于伪造交易机会。



```python
cn_df = klines["600519.SH"].set_index("trade_date")["close"].rename("maotai")
us_df = klines["AAPL.US"].set_index("trade_date")["close"].rename("aapl")

merged = pd.concat([cn_df, us_df], axis=1)

observed = merged.copy()
merged = observed.dropna()
print(f"共同本地日期标签（不是同时收盘）: {len(merged)} 天")
```



A股通常按Asia/Shanghai解释，港股按Asia/Hong_Kong，美股按America/New_York处理夏令时，不能全年固定EST。午休、提前收盘及节假日要用实际会话资料。本币收益可用于某些单标的描述，基准货币组合还必须考虑汇率。

## 8. 可继续研究的问题

| 方向 | 额外需要的约束 |
| --- | --- |
| 跨市场动量传导 | 先后收盘可得时刻、非同步收益 |
| A/H波动比较 | 同公司身份、货币和观察窗口 |
| 相关性状态变化 | 足够样本、窗口与危机期定义 |
| 60/30/10全球配置 | 统一估值/汇率/调仓/成本及实际资产范围 |
| 行业轮动迁移 | 历史行业与成分信息的时间版本 |

## 9. 小结

统一入口让数据组织更直接，却没有消除市场制度和时间差。先固定证券、窗口、调整口径，再分别验证信息可得、日历和币种，才能比较同一策略的有限样本结果。全文保留数据、策略、市场汇总、组合示意和对标模块，没有新增实测表现或收益承诺。

## 10. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
