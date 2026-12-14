# Python双均线回测：信号时点、开盘收益区间与费用对齐

**一句话回答：** 双均线流程是复权数据、收盘信号、下一开盘目标仓位、持仓区间收益和成本。关键不只是把signal移一行，而是让每一笔开盘到开盘的收益乘上该区间开始时已经持有的仓位。

## 1. 双均线描述趋势状态

MA5高于MA20可定义持有状态，低于或等于则为空仓；上穿和下穿对应状态切换。它是教学型趋势规则，不是已验证的获利规律。示例依赖quantdash、numpy、pandas，客户端由QUANTDASH_API_KEY读取凭据。

收盘后才能知道当日完整均线，不能同时假定在该收盘价无条件成交。即使改用下一开盘，也要检查收益区间：t开盘才新建的仓位，不能赚到t-1开盘至t开盘已经结束的涨幅。

## 2. 完整实现与时间索引

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

def backtest_ma(symbol, fast=5, slow=20, count=500,
                fee=0.0003, slippage=0.001, init_cash=1_000_000):
    if not 0 < fast < slow or count < slow + 2 or init_cash <= 0:
        raise ValueError("均线窗口、根数或初始资金不合法")
    qd = QuantDash()
    df = qd.klines.get(symbol, period="1d", count=count,
                       adjust="forward", to_dataframe=True)
    df = df.sort_values("trade_date").reset_index(drop=True)
    if len(df) < slow + 2 or not df["open"].gt(0).all():
        raise ValueError("有效历史不足或开盘价无效")
    df["ma_fast"] = df["close"].rolling(fast).mean()
    df["ma_slow"] = df["close"].rolling(slow).mean()
    df["signal"] = (df["ma_fast"] > df["ma_slow"]).astype(int)
    # t-1收盘信号决定t开盘调整后的目标仓位。
    df["position"] = df["signal"].shift(1).fillna(0)
    # 结束于t开盘的收益，必须用t-1开盘后已持有的仓位。
    df["held_position"] = df["position"].shift(1).fillna(0)
    df["daily_ret"] = df["open"].pct_change(fill_method=None).fillna(0)
    df["strat_ret"] = df["held_position"] * df["daily_ret"]
    df["turnover"] = df["position"].diff().abs().fillna(0)
    df["cost"] = df["turnover"] * (fee + slippage)
    df["strat_ret_net"] = (1 + df["strat_ret"]) * (1 - df["cost"]) - 1
    df["nav"] = (1 + df["strat_ret_net"]).cumprod()
    df["equity"] = init_cash * df["nav"]
    returns = df["strat_ret_net"].iloc[1:]
    total = float(df["nav"].iloc[-1] - 1)
    intervals = len(df) - 1
    ann = (1 + total) ** (250 / intervals) - 1
    std = returns.std()
    risk_free_daily = 1.02 ** (1 / 250) - 1
    sharpe = ((returns.mean() - risk_free_daily) / std * np.sqrt(250)
              if std > 0 else np.nan)
    max_dd = (df["nav"] / df["nav"].cummax() - 1).min()
    return df, {"symbol": symbol, "total_return": round(total, 4),
                "ann_return": round(ann, 4), "sharpe": round(sharpe, 2),
                "max_drawdown": round(float(max_dd), 4),
                "trades": int(df["turnover"].sum())}

df, stats = backtest_ma("600519.SH", fast=5, slow=20)
print(stats)
```

position表示某个开盘调仓后的目标状态，held_position表示刚刚结束的开盘区间实际使用的旧状态。收益先按held_position结算，再在当前开盘按目标变化扣费用，避免把前一日收盘才知道的信息作用到此前区间。

示例净值采用比例持仓与比例费用近似，没有逐股现金账户、最低佣金、整手数量或真实分红结算。init_cash只将净值映射为equity，不是完整订单撮合和资金约束模型。最后一个观测对应最后开盘估值，没有凭空结算最后开盘之后尚不存在的收益。

## 3. 参数与绩效定义

| 项目 | 示例 | 解释 |
| --- | --- | --- |
| fast/slow | 5/20 | 快慢均线，必须fast小于slow |
| count | 500 | 日线请求根数，不等于完整上市史 |
| adjust | forward | 研究用前复权口径 |
| fee/slippage | 0.0003/0.001 | 每次比例换仓的教学近似 |
| 年化因子 | 250 | 全文采用同一日频约定 |
| 无风险参考 | 年2% | 教学比较值，非当前利率声明 |
| trades | 仓位状态变动计数 | 不是完整买卖回合数 |

年化收益根据实际观测区间数计算，夏普采用日均超额收益除以日收益标准差再乘根号250，不把几何年化收益减2%直接称为标准夏普。空仓预热阶段仍属于所报告样本，评价其他起止区间应同步裁剪基准。

## 4. 同估值时点比较基准

```python
df["bench_nav"] = df["open"] / df["open"].iloc[0]
print(f"策略最终净值: {df['nav'].iloc[-1]:.3f}")
print(f"基准开盘到开盘净值: {df['bench_nav'].iloc[-1]:.3f}")
```

基准与策略都按开盘估值，避免一方开盘、一方收盘形成时点错配。这里基准未加自身交易成本，策略则含近似费用，做正式横向评价应明确这种差异；没有任何新回测数字在本文被实际测出。

## 5. 多证券运行与模型边界

```python
symbols = ["600519.SH", "000001.SZ", "601318.SH"]
results = [backtest_ma(s)[1] for s in symbols]
print(pd.DataFrame(results).to_string(index=False))
```

改变样本或参数后，不沿用上一组输出。应作样本外区间与参数敏感性检查，记录是否只在少数组合上好看。多次调参选择最好结果本身也会引入偏差。

开盘价是历史观测，不是成交保证；一字涨停、停牌、成交量不足与价格冲击可能阻止交易。前复权数据减少机械跳变，但不替代公司行为与现金流账本。卖出税费、过户费、最低佣金等按证券、券商和生效日期另建规则，不把旧印花税数字当作今天费率。

## 6. FAQ

**Q：1. 异常高的回测收益应先检查哪里？**

**A：** 先查信息与收益区间、成交价和样本选择，包括新仓是否赚到了建仓前收益。前视只是可能原因之一，不能断言某个固定比例的错误都来自它。

**Q：2. 费率参数能直接套实盘吗？**

**A：** 示例是统一比例近似，实际买卖费用、滑点、最低收费及税费须分方向和日期确认。不能用一个fee值声称已经完整模拟所有成本。

**Q：3. 换成5分钟线就得到分钟策略了吗？**

**A：** 数据可按目标周期查询，但还需重新定义交易时段、日界、T+1约束与年化尺度。不能只改period还沿用250作为每年bar数量。

## 7. 小结

用已知信息生成信号，再让仓位、收益区间和成本落在同一时间轴上，是回测可信度的起点。完整代码仍是教学模型，成交约束、历史样本和成本规则需要另外验证。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
