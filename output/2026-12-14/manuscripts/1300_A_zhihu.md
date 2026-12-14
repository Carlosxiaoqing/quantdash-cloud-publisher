# 两只股票相关就能套利吗？把配对交易的计算与现实约束讲清楚

**一句话回答：** 两只股票走势相似，只说明它们可能同涨同跌，不能保证价差总能回归。配对交易可以用Python计算，但从一条z-score曲线走到可交易的多空组合，还隔着统计关系、估计时点、费用和卖空条件。

## 1. 配对交易到底押注什么

假设同业两家银行股长期联系紧密，一方相对另一方突然偏贵。策略押注的是这种相对偏离缩小，不是预测大盘明天涨跌。偏高时空A多B，偏低时多A空B；只有两腿都能落地，才有资格继续讨论对冲效果。

最容易被忽略的问题有三个：价格是否在相同交易日、价差是否有稳定的统计含义、生成历史信号时是否用了未来信息。下面按这三个问题展开计算，再回到A股现实条件。示例为601398.SH与601939.SH，窗口和阈值仅用于说明流程，不是交易推荐。

## 2. 第一件事不是算相关，而是对齐数据

QuantDash客户端从QUANTDASH_API_KEY读取凭据。安装依赖quantdash、numpy、pandas后，可以批量获取两只股票的250根前复权日线：

```python
import numpy as np, pandas as pd
from quantdash import QuantDash

def load_pair(a, b, count=250):
    qd = QuantDash()                                   # 读取 QUANTDASH_API_KEY
    bt = qd.klines.batch([a, b], period="1d", count=count,
                         adjust="forward", to_dataframe=True)      # {symbol: DataFrame}
    pa = bt[a].sort_values("trade_date").set_index("trade_date")["close"]
    pb = bt[b].sort_values("trade_date").set_index("trade_date")["close"]
    return pd.concat([pa.rename("a"), pb.rename("b")], axis=1).dropna()  # 按交易日对齐

df = load_pair("601398.SH", "601939.SH", count=250)   # 工商银行 / 建设银行
```

这里的拼接并不是把第1行硬配第1行，而是用`trade_date`对齐，再删除任意一腿缺失的日期。上市时间、停牌以及数据缺口都会影响最后的共同区间。做对数运算前应排除非正价格，正式计算也要确认日期唯一。前复权处理除权造成的机械跳变，但重新取历史时的复权锚点仍需留档。

## 3. 把“偏贵”写成可比较的量

```python
def spread_z(df, win=60):
    la, lb = np.log(df["a"]), np.log(df["b"])
    beta = float(np.polyfit(lb, la, 1)[0])             # 对冲比率(最小二乘斜率)
    spread = la - beta * lb                             # 对数价差
    z = (spread - spread.rolling(win).mean()) / spread.rolling(win).std()
    out = df.copy(); out["spread"] = spread; out["z"] = z
    return out, beta

out, beta = spread_z(df, win=60)
print(f"对冲比率 beta={beta:.3f}  最新 z={out['z'].iloc[-1]:.2f}")
```

先对价格取对数，再用B解释A的斜率作为beta，构造`log(A)-beta*log(B)`。这个数值经过60日滚动均值与标准差处理，才得到z-score。因此z=2的含义是相对所选窗口偏高约两个标准差，不是A比B贵两元。

代码清晰展示了方法，却有一个重要局限：beta是用整个样本估计的。若用它评价样本早期交易，就等于让早期持仓知道了后面的价格。诚实的做法是把这段视作教学构造；真正的样本外研究应在训练期估计、在之后的测试期使用，或把滚动估计严格滞后一日。滚动beta也会使价差序列变化，不能只换一行参数就宣称完成了可执行回测。

窗口未满时z为空，标准差为零时也不能把结果当作有效偏离。这些观测应该留在数据检查和预热处理中，而不是强行填成强信号。

## 4. 再看一套最小开平仓规则

```python
def backtest_pairs(out, entry=2.0, exit=0.5):
    z = out["z"].values
    pos, positions = 0, []
    for zi in z:
        if np.isnan(zi):
            positions.append(0); continue
        if pos == 0:
            if zi > entry:   pos = -1      # 价差偏高 → 做空价差(卖A买B)
            elif zi < -entry: pos = 1      # 价差偏低 → 做多价差(买A卖B)
        elif abs(zi) < exit:
            pos = 0                        # 回归到均值附近 → 平仓
        positions.append(pos)
    out = out.copy()
    out["pos"] = pd.Series(positions, index=out.index).shift(1).fillna(0)   # 信号次日生效
    out["pnl"] = out["pos"] * out["spread"].diff()                          # 价差日收益
    trades = int((out["pos"].diff().abs() > 0).sum())
    return out, round(float(out["pnl"].sum()), 4), trades

_, pnl, trades = backtest_pairs(out)
print(f"价差累计收益(对数单位)={pnl}  交易次数={trades}")
```

这套规则在z超过2或低于-2时建立相反方向，绝对值回到0.5以内退出。仓位延迟一日，使今天收盘的信号作用于之后的收益。注意，这个延迟只处理成交时序，不能抹掉全样本beta产生的前视。

输出里的累计pnl是价差变化的累加，单位来自对数价差；它不是带本金、两腿权重和融资融券账单的净收益。历史教学例曾记录beta约0.347、末端z约1.14、累计约+0.028、7次仓位变化。这里没有新运行取数或回测，不能据这些历史数字判断今天是否存在套利机会。

| 需要设定的量 | 示例 | 它影响什么 |
| --- | --- | --- |
| 日线数量 | 250 | 可用估计样本及对齐长度 |
| 标准化窗口 | 60日 | 偏离参考的中心和波动 |
| 建仓阈值 | ±2.0 | 何时进入偏离状态 |
| 退出阈值 | 0.5 | 多接近中心才平仓 |
| 仓位延迟 | 1日 | 信号能作用的第一个收益区间 |

## 5. 为什么有代码仍不代表能在A股照做

第一道门是统计关系。相关性高并不意味着价差平稳，可以用协整相关检验与ADF方法作进一步判断，相关工具如statsmodels需要另行依赖。检验还应随时间复核，行业变化、重组等都可能让旧关系不再成立。

第二道门是交易载体。普通个股卖空涉及融券资格、券源和利息；两只ETF也不是天然可空。若换成期货或可借券载体，应重新检查合约和风险；若只买“便宜的一腿”，则保留了方向敞口，已经不是同一种策略。

第三道门是净收益。两腿的佣金、税费、滑点与借券成本都可能侵蚀小幅价差。示例没有模拟这些成本，也没有保证涨跌停、停牌时能按预期成交。不要在成本未知时，把教学pnl包装成已经验证的赚钱能力。

## 6. FAQ

**Q：1. 配对交易为什么不等于没有市场风险？**

**A：** 中性只是建立在适用对冲比率和稳定相对关系上的目标。两腿无法同步成交、关系改变或持仓失配时，仍可能出现显著亏损。

**Q：2. 候选股票只要相关系数够高就行吗？**

**A：** 不够。可以从同业和相近业务筛起，再验证价差的稳定与协整性质；相关性只是初筛信息，不能证明将来一定回归。

**Q：3. 不能融券时，研究还能如何使用？**

**A：** 可以理解相对强弱，也可以另行评估合规载体或单边版本。但必须重新定义风险与收益，不能把多空演示结果直接迁到仅做多的账户。

**Q：4. 批量历史数据是否需要相应权限？**

**A：** 需要有效API Key和所用接口的实际权限；额度、可查询范围等查看官方当前说明，不将历史套餐或固定免费额度视为长期承诺。

## 7. 小结

配对交易最值得保留的不是某个阈值，而是一条清楚的验证链：共同日期的价格，合理的价差，决策时点可获得的参数，最后才是能执行的持仓。缺少其中一环，漂亮的均值回归图也只是一项研究现象。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
