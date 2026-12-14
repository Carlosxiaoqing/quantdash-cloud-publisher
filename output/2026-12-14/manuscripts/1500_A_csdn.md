# Python组合风险计算：相关矩阵、年化波动与欧拉贡献

**一句话回答：** 组合波动率由权重和协方差共同决定，不能把各股波动率直接相加。批量复权日线变成共同日期收益率后，可计算相关矩阵、年化风险及欧拉风险贡献。

## 1. 等权为何不等于独立风险

六只证券等权，并不等于六份独立风险。如果多只银行和保险股受相同因素驱动，证券数量增加可能只是在同一方向上重复暴露。示例组合包括600519.SH、000001.SZ、601318.SH、600036.SH、000858.SZ、300750.SZ，以120根日线展示计算。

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

收益用相邻有效交易日收盘计算；缺失日期不应默认前向填充，否则会制造零收益或不一致跨度。下面按共同完整观测估计协方差，样本可能少于119行。quantdash、pandas和numpy为依赖，凭据由QUANTDASH_API_KEY读取。跨市场时还要单独处理不同交易日和收盘时点，不能把按日期拼表当成同时可交易。

## 3. 相关系数解释共同变化程度

```python
corr = rets.corr()
print(corr.round(2).to_string())
```

历史教学矩阵中，000001与601318曾约0.64，600519与000001约0.48、与601318约0.56；300750与前三者的示例相关约0.17、0.08、0.25。它们仅属于当时窗口，不是本次查询结果，也不能据此认定某证券永远适合分散。共同下跌时相关可能升高，但并非所有危机都严格变成1。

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

这里把原始协方差乘252作为日频年化近似。`Sigma @ w`是协方差加权项，严格的边际波动贡献为该项除以组合波动率；再乘各自权重得到RC，其合计应接近总波动。不要把未除波动率的向量直接称为每单位权重的边际波动。

历史演示曾得到等权年化波动约0.177，该数字依赖完整样本、权重和估计方法，不代表当前风险。RC可以为负，表示该成分对当时组合有对冲作用；负值不是负风险或保证获利。若组合波动为零，则贡献分母为零，需要停止分解而非返回无限值。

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

权重和cov列顺序若错位，矩阵乘法仍可能给出一个数，却对应错误的投资组合。封装明确按输入symbols重新排列列，并检查长度、重复代码、权重和及有限值；批量缺证券时直接报告，而不是默默用其他顺序继续。单只证券没有两两相关均值，返回空值表达不适用。

窗口过短噪声大，过长则可能掩盖结构变化；60日以下尤其需要留意估计误差，但任何长度都不是稳定性的保证。周频年化一般用52，日频示例用252，不能在相同结果里混搭。这里没有优化权重、执行再平衡或计算费用。

## 6. FAQ

**Q：1. 组合波动为何常小于各股波动的加权平均？**

**A：** 在非负权重等条件下，未完全正相关的收益具有分散化作用。相关性不为1时协方差项不会全部满额叠加，但实际效果仍依权重与样本关系而定。

**Q：2. RC相加等于总波动的依据是什么？**

**A：** 波动率对权重是一次齐次函数，欧拉分解给出各权重乘边际波动的合计。零波动或不合适的协方差估计需要先处理。

**Q：3. 可以进一步计算风险平价吗？**

**A：** 可以在协方差基础上求解使各成分RC满足目标的权重，但这需要额外优化和约束；本例只提供风险分解，不冒充风险平价求解器。

**Q：4. 批量历史查询有何权限前提？**

**A：** 需要有效API Key和对应历史、批量及市场权限。当前配额和收费以官方说明为准，不提供固定免费数量。

## 7. 小结

先统一日期和列顺序，再分解风险，是组合体检的核心。历史相关系数只是一个窗口估计，风险贡献也不等于收益贡献；保留输入、权重与窗口，结论才可复查。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
