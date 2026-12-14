# 股票买了六只，风险就分散了吗？用协方差给组合做体检

**一句话回答：** 分散化不是“多买几只”的计数题。每只证券有多大波动、它们是否一起变化，以及你给了多少权重，必须一起进入协方差计算，才能判断风险集中在哪里。

## 1. 等权为何不等于独立风险

如果账户里的股票都被同一个行业因素驱动，六只也可能像一个方向的放大器。下面选六只A股作为教学组合，用同一段120根复权日线建立收益矩阵，再把总体波动拆到成分，而不是凭持仓数量判断是否分散。

## 2. 取复权收盘并统一收益日期

```python
from quantdash import QuantDash
import pandas as pd, numpy as np

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

portfolio = ["600519.SH", "000001.SZ", "601318.SH",
             "600036.SH", "000858.SZ", "300750.SZ"]

kb = qd.klines.batch(portfolio, period="1d", count=120, adjust="forward",
                     to_dataframe=True)   # 返回 {symbol: DataFrame}
```

```python
closes = pd.DataFrame({
    s: d.sort_values("trade_date").set_index("trade_date")["close"]
    for s, d in kb.items()
})
closes = closes.reindex(columns=portfolio)
rets = closes.pct_change(fill_method=None).dropna()     # 对齐交易日后的日收益率
print("收益率矩阵形状:", rets.shape)     # 例如 (119, 6)
```

拼接收盘后，先关闭pct_change的默认补值，再保留共同有效收益行。否则休市或数据缺口可能被伪装成零波动。实际行数未必为119。环境中需要quantdash、numpy和pandas；跨市场还需对收盘时间和日历另外作时点分析。

## 3. 相关系数解释共同变化程度

```python
corr = rets.corr()
print(corr.round(2).to_string())
```

在一份历史示例里，平安银行与中国平安相关为0.64，茅台与二者分别0.48、0.56；宁德时代对这三只股票约为0.17、0.08、0.25。这里不更新这些数字，也不据此推荐分散标的。历史窗口之外，相关可能显著变化，压力期也不必精确等于1。

## 4. 年化风险与可相加的贡献

```python
w = np.repeat(1 / len(portfolio), len(portfolio))   # 等权组合
cov = rets.cov() * 252                               # 年化协方差矩阵
port_vol = np.sqrt(w @ cov.values @ w)               # 年化组合波动率
print("年化组合波动率:", round(port_vol, 4))          # 实测约 0.177

# 边际风险贡献 -> 风险贡献（RC 之和 = 组合波动率）
mrc = (cov.values @ w) / port_vol
rc = w * mrc
risk_contrib = pd.Series(rc, index=portfolio).sort_values(ascending=False)
print("各标的风险贡献:\n", risk_contrib.round(4).to_string())
print("RC 合计校验:", round(risk_contrib.sum(), 4))   # ≈ port_vol
```

风险贡献的顺序是先得到年化协方差，再计算组合标准差，最后做欧拉分解。协方差矩阵乘权重还不是边际波动本身：须除以组合标准差，再乘各项权重，得到可相加的RC。这样合计才与总风险对应。

过去的教学计算记录约17.7%的年化波动，这不是今日组合测量。某一项RC为负意味着它在该权重结构中抵消部分波动，并不等于证券没有风险。总波动为零时无法再按本公式相除，应先报告退化样本。

| 量 | 表达式 | 含义 |
| --- | --- | --- |
| 年化协方差 | 日收益cov×252 | 依频率定义的近似尺度 |
| 组合波动 | sqrt(wᵀΣw) | 组合收益标准差 |
| 边际波动贡献 | Σw/σ | 权重变化的一阶影响 |
| RC | w⊙(Σw)/σ | 合计等于组合波动 |
| 平均两两相关 | 上三角非对角均值 | 不含自身相关的1 |

## 5. 封装时把权重顺序写死

```python
def portfolio_risk(symbols, weights=None, count=120):
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError("证券代码必须非空且唯一")
    qd = QuantDash()
    kb = qd.klines.batch(symbols, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    if set(kb) != set(symbols):
        raise ValueError("批量返回证券不完整")
    closes = pd.DataFrame({s: kb[s].sort_values("trade_date")
                           .set_index("trade_date")["close"] for s in symbols})
    rets = closes.reindex(columns=symbols).pct_change(fill_method=None).dropna()
    if len(rets) < 2:
        raise ValueError("共同收益观测不足")
    w = (np.repeat(1 / len(symbols), len(symbols)) if weights is None
         else np.asarray(weights, dtype=float))
    if w.shape != (len(symbols),) or not np.isfinite(w).all() or not np.isclose(w.sum(), 1):
        raise ValueError("权重长度、有限值或合计不正确")
    cov = rets.cov() * 252
    variance = float(w @ cov.values @ w)
    if not np.isfinite(variance) or variance <= 0:
        raise ValueError("组合方差无效，不能分解")
    vol = float(np.sqrt(variance))
    rc = pd.Series(w * (cov.values @ w) / vol, index=cov.columns)
    values = rets.corr().values[np.triu_indices(len(symbols), 1)]
    avg = float(values.mean()) if len(values) else None
    return {"port_vol": round(vol, 4), "avg_corr": avg,
            "risk_contrib": rc.round(4).to_dict()}

print(portfolio_risk(portfolio))
```

比公式更隐蔽的是列错位：形状完全合法的乘法也可能把A的权重分给B。函数因此固定证券顺序、拒绝不完整批量结果和无效权重。只有一只股票时不存在非对角证券对，平均相关留空而不是硬填一个数。

样本长度是噪声与变化速度之间的选择，短于60日更需警惕估计不稳，拉长也不保证未来关系持续。年化必须跟收益频率一致：周频52、日频例子252。下面没有实际调仓或费用模拟，不能把风险体检称为策略表现。

## 6. FAQ

**Q：1. 等权持有为何仍可能高度集中？**

**A：** 相同权重只平均了资金，并没有平均驱动因素。若多只股票同步波动，相关性会使组合继续集中于共同方向。

**Q：2. 风险贡献为什么能够加总？**

**A：** 欧拉分解把一次齐次的组合标准差分到各权重；严格边际项含除以总波动这一步，因此不能随意省略分母。

**Q：3. 知道RC后就得到风险平价组合了吗？**

**A：** 没有。还需在约束下寻找权重并验证估计稳定性；眼前RC只是现有组合的体检结果，不是已经求解的最优答案。

**Q：4. 示例是否承诺批量数据免费可用？**

**A：** 不承诺。接口调用依赖凭据、当前额度和功能权限，实际范围以官方及账户情况为准，不沿用历史套餐宣传。

## 7. 小结

把风险集中看清楚，比简单把资金分成若干份更有意义。但窗口外相关关系会变，分解也不会自动给出最佳仓位。先理解自己算出的量，再决定是否另做优化。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
