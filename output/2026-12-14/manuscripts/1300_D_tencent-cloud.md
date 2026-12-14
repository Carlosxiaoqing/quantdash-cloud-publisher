# A股底仓做T研究：5分钟触轨模型与成交顺序的局限

**一句话回答：** A股股票做T依赖已有可卖底仓，并不使当天新买股票获得当天卖出资格。用5分钟线和上下轨可以描述一套触发条件，但只挑两轨都触及的日期统计，会遗漏失败回合；相同K线内先后顺序也无法由OHLC确定。

## 1. 把底仓与当日新增仓位分开

“先卖后买”使用已有可卖股份，“先买后卖”也只能卖原来可卖的底仓，而非当天买入的新股份。两条腿都完成时，日终股数可恢复原水平；若只触发一条腿，持股和现金已经变化，不能把这一天从评估中删掉。

研究需要多日连续分钟数据、交易日分组、可卖数量与资金约束。本例围绕300750.SZ的100股既有底仓，用开盘上下0.5%作轨道，属于触轨演示，不是自动交易建议。

## 2. 取得按时间排序的5分钟线

```python
import pandas as pd
from quantdash import QuantDash

def load_5m(symbol, count=1000):
    qd = QuantDash()  # 读取环境变量 QUANTDASH_API_KEY
    df = qd.klines.get(symbol, period="5m", count=count,
                       adjust="forward", to_dataframe=True)
    return df.sort_values("timestamp").reset_index(drop=True)

df = load_5m("300750.SZ", count=1000)   # 约 21 个交易日的 5m 线
print(df.shape, df["trade_date"].nunique())
```

客户端读取QUANTDASH_API_KEY，运行依赖quantdash和pandas。标准完整A股交易日通常约48根5分钟K线，1000根约覆盖20多个交易日，但缺失、停牌、取数边界和当日未完结会改变天数，应以trade_date实际计数为准。

前复权帮助减少跨除权日跳变，但现金结算和真实股份变化不能只靠复权价格模拟。若研究更细粒度的执行，还需核对K线时间戳表示区间起点还是终点以及数据是否已完整形成。

## 3. 观察上下轨触及，而非宣称完整交易模拟

```python
def backtest_t0(df, band=0.005, base_shares=100, fee=0.0006):
    rows = []
    for day, g in df.groupby("trade_date"):
        g = g.reset_index(drop=True)
        anchor = g.loc[0, "open"]              # 当日锚点
        hi, lo = anchor * (1 + band), anchor * (1 - band)
        first_hi = first_lo = None
        for i, r in g.iterrows():
            if first_hi is None and r["high"] >= hi:
                first_hi = i
            if first_lo is None and r["low"] <= lo:
                first_lo = i
        sell_px = buy_px = kind = None
        if first_hi is not None and first_lo is not None:
            if first_hi < first_lo:            # 先冲高：反 T（先卖后买）
                sell_px, buy_px, kind = hi, lo, "反T"
            else:                              # 先杀跌：正 T（先买后卖）
                buy_px, sell_px, kind = lo, hi, "正T"
        if sell_px is not None:
            gross = (sell_px - buy_px) * base_shares
            cost = (sell_px + buy_px) * base_shares * fee     # 双边费用近似
            rows.append({"day": day, "kind": kind,
                         "sell": round(sell_px, 2), "buy": round(buy_px, 2),
                         "pnl": round(gross - cost, 2)})
    return pd.DataFrame(rows)

res = backtest_t0(df, band=0.005, base_shares=100)
print("完成 T 的天数:", len(res), " 累计盈亏:", round(res["pnl"].sum(), 2))
print(res.head().to_string(index=False))
```

hi、lo分别是首根开盘的1±band；函数记录当天第一次触及两条轨道的K线位置，先触及上轨称反T，先触及下轨称正T。买卖金额之和乘fee用于双边费用近似。

这里有三处不能省略的限制。第一，两轨在同一根K线触及，索引相等时程序分到正T，但OHLC不知道先高后低还是先低后高；必须标注顺序不明，不能当成确定成交。第二，仅收集两轨都出现的日子，会把只买未卖或只卖未买的失败日忽略，产生选择偏差。第三，结果为空时res没有pnl列，示例打印前应检查空表，不能把KeyError解释为策略盈亏。

因此它不是严格无未来、完整执行的回测，也不保证每个交易日持仓恢复。严谨实现需逐根维护现金、可卖底仓与已触发订单，给同根冲突设保守规则，并把未完成腿的期末市值纳入结果。

## 4. 历史数字与参数怎样读

一组历史触轨演示曾记录约21个交易日中10个完成回合、名义累计3329.84元。它假定精确上下轨成交且漏掉未完成日，不能当成当前实测，更不是严格的现实收益上界：不同库存处理可能改变整体路径。这里只保留其历史教学属性。

| 参数 | 示例 | 模型边界 |
| --- | --- | --- |
| period | 5m | 可进一步研究1m/15m/30m/60m |
| count | 1000 | 根数而非完整交易日保证 |
| adjust | forward | 研究价格口径，不代替现金账本 |
| band | 0.005 | 相对开盘的0.5%阈值 |
| base_shares | 100 | 须有可卖底仓及买入资金 |
| fee | 0.0006 | 每边统一近似，不是当前费率表 |

## 5. 执行和费用检查

精确触价不等于挂单成交：限价排队、市场冲击、滑点、一字涨跌停和停牌都会影响执行。买卖费用应依证券、券商和交易日期分别确定，最低佣金、适用税费等不能用旧的统一税率替代；fee的名称应与公式保持一致。

短分钟历史难以涵盖趋势、跳空和极端事件，约20日样本不足以推断长期盈利。若分段取更长历史，需要处理重复时间戳、缺失与复权版本。收盘后才知道某日两轨都触及，不能把这个未来条件用来决定开盘是否参与。

## 6. FAQ

**Q：1. 做T是不是必然降低成本？**

**A：** 不是。交易失误、趋势、费用和未完成回合可能增加损失。触轨配对利润也不是账户成本变化，需要连同底仓、现金和期末市值评价。

**Q：2. 手续费怎样设置才不误导？**

**A：** 示例只用统一比例近似。正式研究按当前生效的证券类别、买卖方向、最低佣金及税费分别计算，不沿用历史印花税数字作为现行规则。

**Q：3. 能换1分钟线或当日分时吗？**

**A：** 可用period="1m"研究更细历史，`qd.klines.intraday(symbol, to_dataframe=True)`用于当日分时。更细K线仍不能保证逐笔先后和挂单成交，数据用途要区分。

**Q：4. 分钟历史是否受权限或配额限制？**

**A：** 需要有效API Key与对应历史深度、市场和接口权限。可用范围与额度查看官方当前说明，不承诺固定免费规模。

## 7. 小结

已有底仓、明确轨道与分钟数据，只构成模型起点。把同根顺序、未完成腿、可卖数量和实际费用记录下来，才能从触价现象走向更可信的交易评价，不能只汇总成功回合。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
