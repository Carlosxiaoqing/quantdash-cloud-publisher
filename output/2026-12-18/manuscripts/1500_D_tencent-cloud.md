# Python ETF轮动：开盘执行、持仓记账、成本和参数比较

**一句话回答：** ETF轮动可以用少量标的练习完整研究链，但必须把收盘信号、次日开盘执行和收益区间分开，延后一行并不自动解决所有成交时点问题。

## 1. 轮动假设与练习范围

在宽基、成长、红利、债券、货币、黄金或海外相关ETF中按相对强弱选择，只是一项待检验假设。近期强势可能延续，也可能反转；多类别也不保证相关性低。本文保留五只ETF示例、60间隔动量、单持仓、成本、指标、持仓解释、参数扫描和Top2扩展，不提供收益保证。

## 2. 单标的、ETF池与权限

使用510300.SH日线及CN_ETF快照示例，具体标的和历史范围由实际权限决定。股票池名称不证明全部ETF都可用，数据入口也不替读者完成规模、跟踪指数或流动性筛选。Key只通过环境变量提供。



```python
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get(
    "510300.SH",
    period="1d",
    count=300,
    adjust="forward",
    to_dataframe=True,
)

print(df.tail())
```





```python
etfs = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
print(etfs.head())
```





```python
ETF_POOL = [
    "510300.SH",  # 沪深300 ETF 示例
    "510500.SH",  # 中证500 ETF 示例
    "159915.SZ",  # 创业板 ETF 示例
    "588000.SH",  # 科创50 ETF 示例
    "518880.SH",  # 黄金 ETF 示例
]
```



## 3. 批量日线与开收盘共同矩阵

取1000根forward日线的请求保留。矩阵只在所有标的共同首尾区间内构造，区间内部有缺值就报错，不用ffill伪造可交易价格。收盘矩阵用于信号，开盘矩阵用于执行示意，最大120回看窗预热后设置统一评价起点，比较参数时不让各自从不同日期开始。



```python
from quantdash import QuantDash

qd = QuantDash()

dfs = qd.klines.batch(
    ETF_POOL,
    period="1d",
    count=1000,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)
```





```python
import numpy as np
import pandas as pd

def build_close_matrix(dfs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    series = []

    for symbol, df in dfs.items():
        if df.empty or df["trade_date"].duplicated().any():
            raise ValueError("ETF历史为空或重日期")
        one = df.sort_values("trade_date").set_index("trade_date")["close"]
        one.name = symbol
        series.append(one)

    close = pd.concat(series, axis=1).sort_index()
    start = max(x.first_valid_index() for x in series)
    end = min(x.last_valid_index() for x in series)
    close = close.loc[start:end]
    if close.empty or close.isna().any().any():
        raise ValueError("共同区间仍有缺价格，不前向填充或造零收益")
    if not np.isfinite(close.to_numpy(dtype=float)).all() or (close <= 0).any().any():
        raise ValueError("收盘价格无效")
    return close

close = build_close_matrix(dfs)
print(close.tail())
if set(ETF_POOL)-set(dfs):
    raise ValueError("ETF池缺标的，不能静默改变候选池")
open_prices = pd.DataFrame({symbol: df.set_index("trade_date")["open"] for symbol,df in dfs.items()}).reindex(index=close.index, columns=close.columns)
if open_prices.isna().any().any() or not np.isfinite(open_prices.to_numpy(dtype=float)).all() or (open_prices <= 0).any().any():
    raise ValueError("开盘价缺失或无效")
if len(close) < 125:
    raise ValueError("不足最大120回看窗与执行预热")
EVALUATION_START = close.index[122]
```



trade_date为A股当地日期。缺证券、重日期、非正或非有限价格都会停止。调整后开收盘用于理想化收益研究，不是历史实际委托价格；严格撮合需要不复权价与分红现金流等资料，不能用图形连续性证明可成交。

## 4. 60间隔动量和空仓条件

close/close.shift(60)-1需要61个收盘。最大动量为正才选择，所有品种不为正时空仓；并列时按固定列顺序选择，应记录这是规则而非发现。预热阶段不产生有效信号，评价开始以前显式置零，统一从现金出发。



```python
lookback = 60

momentum = close / close.shift(lookback) - 1
selected = momentum.fillna(float("-inf")).idxmax(axis=1)
best_momentum = momentum.max(axis=1)

signal = pd.DataFrame(0, index=close.index, columns=close.columns)

for date in close.index:
    if pd.notna(best_momentum.loc[date]) and best_momentum.loc[date] > 0:
        symbol = selected.loc[date]
        signal.loc[date, symbol] = 1
```



## 5. 收盘信号不能获得此前的开盘收益

close在t日形成信号，最早按本例在t+1开盘执行；t+1开盘到t+2开盘的收益，归到t+2这一行。所以执行目标是signal.shift(1)，而每行开盘到开盘收益对应的区间持仓是signal.shift(2)。不能用t日收盘信息拿到t到t+1整段日收益，并假装没有成交时间假设。



```python
signal.loc[signal.index < EVALUATION_START] = 0
ret = open_prices.pct_change(fill_method=None).fillna(0)
```





```python
execution_weights = signal.shift(1).fillna(0)
position = signal.shift(2).fillna(0)
```





```python
portfolio_ret = (position * ret).sum(axis=1)
equity = (1 + portfolio_ret).cumprod()
```



成本按当前开盘目标权重变化计收，手续费0.0003和滑点0.0002是演示比例。换出再换入的权重变化会计算两侧，不把换仓称为只交易一笔。先按旧持仓估值，再按当前净值扣成本是理想化权重模型，仍忽略整手、资金细节、停牌、涨跌停、不同ETF交易制度及动态冲击。



```python
fee = 0.0003
slippage = 0.0002

turnover = execution_weights.diff().abs().sum(axis=1).fillna(0)
cost = turnover * (fee + slippage)

portfolio_ret_after_cost = (1 + portfolio_ret) * (1 - cost) - 1
equity_after_cost = (1 + portfolio_ret_after_cost).cumprod()
```



## 6. 指标从共同评价期计算

以初始净值1为基准，累计收益取终值减1，不让首日费用从分母中被抹掉；回撤峰值也包含初始1，首笔亏损不会被忽略。252是A股交易年近似约定，夏普使用零无风险基准，不能与采用其他频率或基准的结果直接比较。



```python
import numpy as np

def calc_metrics(equity: pd.Series, returns: pd.Series) -> dict:
    returns = returns.loc[returns.index >= EVALUATION_START]
    if returns.empty or not np.isfinite(returns).all():
        raise ValueError("评价期收益为空或不完整")
    equity = (1+returns).cumprod()
    total_return = equity.iloc[-1] - 1
    annual_return = (1 + total_return) ** (252 / len(equity)) - 1
    drawdown = equity / equity.cummax().clip(lower=1.0) - 1
    max_drawdown = drawdown.min()
    sharpe = 0 if returns.std() == 0 else returns.mean() / returns.std() * np.sqrt(252)

    return {
        "total_return": total_return,
        "annual_return": annual_return,
        "max_drawdown": max_drawdown,
        "sharpe": sharpe,
    }

metrics = calc_metrics(equity_after_cost, portfolio_ret_after_cost)
print(metrics)
```





```python
import matplotlib.pyplot as plt

equity_after_cost.plot(figsize=(10, 5), title="ETF Rotation Equity")
plt.tight_layout()
plt.savefig("etf_rotation_equity.png", dpi=160)
```



## 7. 报告持仓与收益区间

输出上一开盘区间的实际模型持仓，同时另列当前开盘后的目标。这样能解释“今天换仓但本行收益仍来自旧仓”的现象。CASH表示零权重，不把idxmax在全零行返回的第一只ETF误报为持仓。没有实际执行代码，这里不给出净值、收益或图表实测结果。



```python
holding = position.idxmax(axis=1)
has_position = position.sum(axis=1) > 0
holding = holding.where(has_position, "CASH")

report = pd.DataFrame({
    "holding_over_previous_open_interval": holding,
    "target_after_current_open": execution_weights.idxmax(axis=1).where(execution_weights.sum(axis=1)>0, "CASH"),
    "portfolio_ret": portfolio_ret_after_cost,
    "equity": equity_after_cost,
})

print(report.tail(20))
```



## 8. 20/40/60/120参数扫描

每个参数在同一评价起点运行，同一开盘执行/收益记账及成本合同保持一致。不要只挑最高夏普，应检查相邻参数、不同观察期和训练验证划分。若只有一个窗口表现好，首先考虑选择偏差和过拟合，而不是宣称找到了最佳参数。



```python
def run_rotation(close: pd.DataFrame, lookback: int) -> dict:
    momentum = close / close.shift(lookback) - 1
    selected = momentum.fillna(float("-inf")).idxmax(axis=1)
    best_momentum = momentum.max(axis=1)

    signal = pd.DataFrame(0, index=close.index, columns=close.columns)
    for date in close.index:
        if pd.notna(best_momentum.loc[date]) and best_momentum.loc[date] > 0:
            signal.loc[date, selected.loc[date]] = 1

    signal.loc[signal.index < EVALUATION_START] = 0
    ret = open_prices.pct_change(fill_method=None).fillna(0)
    execution_weights = signal.shift(1).fillna(0)
    position = signal.shift(2).fillna(0)
    portfolio_ret = (position * ret).sum(axis=1)

    turnover = execution_weights.diff().abs().sum(axis=1).fillna(0)
    cost = turnover * 0.0005
    portfolio_ret = (1 + portfolio_ret) * (1 - cost) - 1
    equity = (1 + portfolio_ret).cumprod()

    metrics = calc_metrics(equity, portfolio_ret)
    metrics["lookback"] = lookback
    return metrics

results = [run_rotation(close, lb) for lb in [20, 40, 60, 120]]
result_df = pd.DataFrame(results).sort_values("sharpe", ascending=False)
print(result_df)
```



## 9. Top2和其他扩展

Top2仅在正动量品种中等权，少于两只则按实际数量分配。必须重新计算执行目标、区间持仓、换手和费用，不能只改信号却继续引用单持仓净值。



```python
top_n = 2
signal = pd.DataFrame(0, index=close.index, columns=close.columns)

for date in momentum.index:
    row = momentum.loc[date].dropna()
    row = row[row > 0].sort_values(ascending=False).head(top_n)
    if len(row) > 0:
        signal.loc[date, row.index] = 1 / len(row)
signal.loc[signal.index < EVALUATION_START] = 0
execution_weights_top = signal.shift(1).fillna(0)
position_top = signal.shift(2).fillna(0)
turnover_top = execution_weights_top.diff().abs().sum(axis=1).fillna(0)
net_top = (1+(position_top*ret).sum(axis=1))*(1-turnover_top*0.0005)-1
print(calc_metrics((1+net_top).cumprod(), net_top))
```



| 扩展 | 需要增加的规则 |
| --- | --- |
| 多持仓 | 同分、实际数量、权重和成本重算 |
| 波动率权重 | 只使用当时已知波动、零波动处理 |
| 趋势过滤 | 指标可得时点和执行延迟 |
| 周/月再平衡 | 实际交易日及下次可执行开盘 |
| 成交额过滤 | 单位与当时覆盖，不用当前池回填历史 |
| 债券/黄金等 | 真实类别、交易机制和历史可得范围 |

## 10. 适合练习，也保留真实缺点

少量标的、清楚矩阵和容易解释的规则，适合学习多资产数据链。它同样会遇到趋势反转、频繁切换成本、池选择偏差和参数过拟合，过去有效不代表未来有效。今天手选的五只ETF也不是历史幸存者无偏样本，不能由这份池推断整个资产类别表现。

## 11. 小结

选池、取数、对齐、信号、执行延迟、成本、指标和持仓报告缺一不可。QuantDash提供行情入口，本地模型定义可检验假设；先把每一行收益来自哪一段持仓解释清楚，再讨论任何性能结果。本文未执行联网取数、绘图或回测。

## 12. 参考

- [QuantDash SDK 0.1.0 ETF与批量日线入口](https://pypi.org/project/quantdash/0.1.0/)
