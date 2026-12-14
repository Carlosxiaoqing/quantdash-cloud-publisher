# Python网格回测：分位区间、ATR格距与未平仓风险

**一句话回答：** 网格的数据准备包含区间、格数和格距，代码可以用分位数和ATR把它们写清楚。但只统计已配对卖出的利润，会遗漏期末持仓；用全样本定区间再回测同一段历史，还带有前视。网格评估必须先承认这些模型边界。

## 1. 网格赚取的是什么差价

价格向下穿过预先规定的格线时分批买入，向上穿越时分批卖出，目的是研究震荡往返能否覆盖费用。格距太小，频繁成交可能只给费用增加贡献；格距太大，又可能长期没有交易。单边上涨会卖光后踏空，单边下跌则可能不断积累库存。

因此下面的流程并不是证明某个参数赚钱，而是拆解数据、成交假设和费用。标的510300.SH为教学ETF，所给阈值不代表对该证券的交易建议。依赖quantdash、numpy、pandas，凭据从QUANTDASH_API_KEY读取。

## 2. 先得到分位区间与ATR参考尺

```python
import numpy as np, pandas as pd
from quantdash import QuantDash

def grid_prep(symbol, count=250, n_grids=10):
    qd = QuantDash()                                   # 读取 QUANTDASH_API_KEY
    df = qd.klines.get(symbol, period="1d", count=count, adjust="forward", to_dataframe=True)
    df = df.sort_values("trade_date").reset_index(drop=True)

    # 区间：用 10%/90% 分位数，避免被极端值拉宽（比直接 min/max 更实用）
    lo_q, hi_q = df["close"].quantile(0.10), df["close"].quantile(0.90)
    levels = np.linspace(lo_q, hi_q, n_grids + 1)      # n_grids 格 → n_grids+1 条线

    # ATR(14) 作为"格距是否合理"的参考尺子
    tr = pd.concat([(df["high"] - df["low"]),
                    (df["high"] - df["close"].shift()).abs(),
                    (df["low"] - df["close"].shift()).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14).mean().iloc[-1])
    return df, levels, atr

df, levels, atr = grid_prep("510300.SH", count=250, n_grids=10)   # 沪深300ETF
print("区间: %.3f ~ %.3f | ATR14=%.4f" % (df["low"].min(), df["high"].max(), atr))
print("网格线:", [round(x, 3) for x in levels])
```

`n_grids=10`产生11条边界，端点来自收盘价10%和90%分位数，而不是历史最高和最低。打印的low.min/high.max仅供展示，不能误认为它们就是网格上下沿。ATR14用真实波幅的14日简单均值，此处不是Wilder递推平滑。

格距与ATR处于相近量级，是检查触发频率的思路，不是通用最优条件。代码在完整250日上估计区间和ATR，再把结果用于这250日，是带后见信息的教学示例；正式检验应由之前的训练窗口确定网格，在之后的数据评价，或严格逐时点更新，并保存每次参数。

## 3. 把双边近似费用写进配对利润

```python
def backtest_grid(df, levels, shares=100, fee=0.0006):
    levels = sorted(levels)
    realized = 0.0; trades = 0; buys = []      # buys: 已买入未卖出的格价(FIFO)
    prev = df["close"].iloc[0]
    for c in df["close"].iloc[1:]:
        for lv in levels:
            if prev > lv >= c:                 # 收盘下穿格线 → 买一格
                buys.append(lv); trades += 1
            elif prev < lv <= c and buys:      # 收盘上穿格线 → 卖一格(卖最早买的)
                bp = buys.pop(0)
                realized += (lv - bp) * shares - (lv + bp) * shares * fee   # 计双边费用
                trades += 1
        prev = c
    return {"realized_pnl": round(realized, 2), "open_grids": len(buys), "trades": trades}

print(backtest_grid(df, levels))
```

FIFO表示先买入的格先配对卖出。`fee`是每边近似比例，因此完整往返费用以买卖名义金额之和乘同一比例。该实现用收盘跨线推断精确格线成交，日线并不能证明盘中实际到达顺序、可成交量或限价单成交；也没有现金、最低收费、100份整数规则以外的资金约束。

历史教学记录曾显示已实现盈亏-94.21、期末7个未平格、交易计数197。这里只复述当时记录，不作新测；这些字段不构成完整账户回报。特别是`open_grids`未计入市值和浮动盈亏，不能仅看realized_pnl断定总损益，更不能由未平仓数量反推唯一的行情原因。

## 4. 参数与收益口径

| 参数/输出 | 代码含义 | 不应混淆的概念 |
| --- | --- | --- |
| count=250 | 日线样本根数 | 不是已完成样本外验证 |
| n_grids=10 | 分成10格 | 端点共11条线 |
| 10%/90% | 收盘分位区间 | 不等于最高最低价区间 |
| ATR14 | 简单均值真实波幅 | 仅作波动尺度参考 |
| shares=100 | 每次格线的份数 | 未模拟完整资金账户 |
| fee=0.0006 | 每边比例近似 | 不是当前真实券商税费表 |
| realized_pnl | 已配对交易净额 | 不含所有期末库存浮盈亏 |

## 5. 评价网格至少补齐四类约束

成本要按证券类别和交易日期确认。ETF与股票的税费制度不同，买卖两边也可能不对称，最低佣金和过户费用还会改变小额交易结果；不要把历史税率或示例0.0006当成今天通用费率。

价格跨格不代表真实成交。跳空可能越过多格，代码遍历顺序不等于盘中顺序；限价单可能排不到，市价成交则有滑点，涨跌停和停牌又会限制交易。使用前复权可以减少除权跳变，却不能直接把复权价格当作现实现金流结算价格。

完整绩效还需持仓市值、可用现金、最大库存与回撤，而不是只报实现利润。趋势市下的踏空和累仓，与震荡市的往返机会应分开评估。最后要把参数生成期和测试期分离，避免先看完整历史再挑出“合适”区间。

## 6. FAQ

**Q：1. 网格是否能保证赚到震荡差价？**

**A：** 不能。即使行情有往返，格距、费用和实际成交都可能使净结果为负；趋势、库存风险和资金不足还会改变策略路径。

**Q：2. 示例费率能直接用于当前股票账户吗？**

**A：** 不宜。示例对每边使用统一近似，实际应按券商、证券类别与生效日期分别处理买卖费用、最低收费和适用税费，不沿用旧税率。

**Q：3. ETF能使用相同的研究流程吗？**

**A：** 可以，先确认交易单位、流动性和该ETF的制度，再更换symbol取数。`qd.quotes.get(universes="CN_ETF")`可作为ETF候选信息入口，仍要检查权限和交易约束。

**Q：4. 使用日线和ETF列表需要什么权限？**

**A：** 有效API Key及对应接口权限是前提，当前额度和收费以官方说明为准，本文不承诺固定免费规模或建议购买某个套餐。

## 7. 小结

分位数、ATR和FIFO配对利润让模型的计算过程可见；训练测试分离、交易可执行性与期末库存估值，才让结果有评估意义。先检查哪些损益没有被代码统计，再讨论网格是否适合某一段行情。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
