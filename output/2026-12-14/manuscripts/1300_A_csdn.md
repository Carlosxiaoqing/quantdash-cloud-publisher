# Python配对交易回测：批量复权价、价差z-score与做空约束

**一句话回答：** 配对交易先把两只证券的价格对齐，估计对冲比率，再对对数价差计算滚动z-score，研究偏离后是否回归。数据接口只负责输入；协整、估计时点、交易成本与能否借券，才决定这段计算能否变成可执行策略。

## 1. 先区分价差研究和市场中性交易

两家同业银行可能一起上涨，但“涨跌相关”不足以说明两者的相对价格会回到固定区间。配对交易研究的是相对偏离：价差高时卖出A、买入B，价差低时反向操作；回到中心区域再退出。若缺少卖空腿，得到的只是单边均值回归变体，风险结构已经改变。

示例用工商银行601398.SH、建设银行601939.SH的250根复权日线。处理顺序是交易日内连接、OLS斜率、对数价差、60日滚动标准化、开平仓规则。不要把先得到相关系数当成完成整个检验，也不要把价差累计值当成账户收益率。

## 2. 批量取数，按交易日保留共同样本

设置QUANTDASH_API_KEY后，所需包为quantdash、numpy和pandas。初始化读取环境变量，示例不写密钥。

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

`klines.batch`返回以代码为键的DataFrame。两腿分别排序后，用`trade_date`做索引再拼接，`dropna()`留下共同交易日。缺失不是零价格，停牌和上市时间不同可能缩短样本。对数输入必须为正，重复日期和非正价格应在正式研究前检查；前复权可减少除权机械跳变，却不能消除取数版本差异。

## 3. 估计beta并把价差标准化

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

这里的价差是`log(A)-beta*log(B)`，并非两只股票的简单价格差。rolling均值和标准差把价差转成以标准差为单位的偏离；最初59个观测没有完整窗口，零标准差也没有可解释的标准化信号。

必须看到代码的边界：beta通过**完整250日样本**估计。随后把这个beta用于同一段历史，会把后来的信息带到早期。它适合展示价差构造，不能称为严格无前视的样本外回测。严格研究需先划训练期固定beta，再在后续测试期交易，或只使用每个决策时点之前的窗口估计。滚动beta还会改变价差自身的含义，要保持收益定义一致。

## 4. 给信号加一日延迟，再读懂输出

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

开仓阈值2.0，回归阈值0.5；区间内维持已有方向，预热缺值不持仓。`shift(1)`解决的是“收盘信号不能在同一收盘价无条件成交”，不能修复上一节的全样本beta问题。`spread.diff()`乘方向是价差的对数单位收益，不含两腿资金权重、保证金、借券成本与费用，不能直接标成实盘净值。

一组历史教学记录给出beta约0.347、末端z约1.14、累计价差约+0.028、7次仓位变动。这些数值不是本次执行结果，也不描述当前市场；数据日期、复权锚点与估计方式改变后都需要重新计算。小幅价差更说明不能忽视成本。

## 5. 参数和实盘前提逐项核对

| 项目 | 示例含义 | 研究时需核对 |
| --- | --- | --- |
| count=250 | 两腿日线长度 | 对齐后实际剩余样本数 |
| beta | 全样本OLS斜率 | 改为训练期或滞后滚动估计 |
| win=60 | 价差标准化窗口 | 预热期、零方差与结构变化 |
| entry/exit | 2.0开仓、0.5平仓 | 参数敏感性，避免反复挑最好结果 |
| pos.shift(1) | 下一日使用仓位 | 成交价格、停牌与涨跌停限制 |
| pnl | 方向乘价差变化 | 不等同完整资金账户收益 |

A股个股融券的标的、券源和成本有实际限制；ETF也不能仅因是ETF就假定可以直接卖空。股指期货、合规可借券标的等载体各有门槛，换载体后还要重新验证两腿关系。协整检验可辅助判断价差平稳性，常见ADF方法依赖statsmodels，但检验通过不保证关系永久成立。重组和基本面变化都可能造成结构断裂。

佣金、印花税、借券利息和滑点尚未计入，频繁进出可能吞掉看似有利的微小偏离。用收盘数据进行历史研究时，还须防止复权锚点、股票池和参数选择带来的前视。

## 6. FAQ

**Q：1. 有多空两腿就能免受大盘影响吗？**

**A：** 只有对冲比率和价差关系保持适用时，系统性风险才可能减少。关系断裂、持仓权重失配或借券变化都会让中性假设失效，并非无风险套利。

**Q：2. 应该怎样找候选配对？**

**A：** 可先在业务接近的同业证券里找相关性较高的组合，再检查协整与稳定性。单一相关系数无法证明价差会回归，也不能代替样本外检验。

**Q：3. 没有可用卖空渠道还值得研究吗？**

**A：** 可以用来理解相对估值与统计方法；若改成低估一方买入、回归后卖出，须明确这是单边策略，不能继续沿用市场中性收益和风险结论。

**Q：4. 数据调用是否涉及付费或额度？**

**A：** 接口使用需要API Key，相应历史数据与批量权限以官方当前说明和账户实际权限为准。本文不提供固定免费数量或套餐购买建议。

## 7. 小结

取数、对齐、beta、价差和z-score组成了教学流程；可交易性的验证还需要协整复检、正确的估计时间与两腿费用。保留信号延迟，同时承认全样本估计的限制，才能把一段演示代码与可信的策略评价分开。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
