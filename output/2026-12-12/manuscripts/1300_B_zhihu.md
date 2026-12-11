# 只怕下跌时该看什么？用Python核对Sortino、Calmar和夏普

**一句话回答：**可以把Sortino和Calmar与Sharpe一起观察，但要先问清风险如何定义。Sortino的目标下行偏差、Calmar的区间最大回撤以及总体标准差并不能互相替代，样本长度与零分母也会改变解释。

## 1. 为什么同一条收益曲线会有三种评价

价格快速上涨也会抬高总体波动，Sharpe并不会把这种变化全部当“好风险”排除。若关心低于目标的收益，用Sortino能换一个观察角度；若更在意从历史峰值跌下来的深度，则需要Calmar及其最大回撤分母。没有一个角度能单独代表持有体验。

风险偏好与统计定义要分开。下行偏差不是“所有亏损的平均亏损”，最大回撤也不是“最差一天”。把两个分母混为一谈，得到的比率即使能运行也无法与其他报告比较。本文以日目标0和日rf=0演示，不将这个简化变成当前市场利率事实。

## 2. 先核对实现，再看打印出的数字

```bash
python -m pip install quantdash pandas numpy
# 密钥使用QUANTDASH_API_KEY安全提供。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()
TRADING_DAYS = 252

def clean_close(frame):
    if frame is None or frame.empty:
        raise ValueError("空行情")
    k = frame[["trade_date", "close"]].copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    k = k.sort_values("trade_date").set_index("trade_date")
    c = pd.to_numeric(k["close"], errors="raise").astype(float)
    if len(c) < 3 or not np.isfinite(c).all() or (c <= 0).any():
        raise ValueError("需要至少三个有效正价格")
    return c

def ratios(close, rf_daily=0.0, annual_days=252):
    ret = close.pct_change(fill_method=None).dropna()
    if len(ret) < 2 or annual_days <= 0:
        raise ValueError("收益样本不足或年化因子错误")
    excess = ret - rf_daily
    sigma = excess.std(ddof=1)
    # 低于目标的平方偏差在全样本上平均，其余日期贡献0。
    downside = np.minimum(excess, 0.0)
    dd = np.sqrt(np.mean(downside ** 2))
    # 另一种口径：仅负偏差子样本上的均方根，数值通常不同。
    negative = excess[excess < 0]
    conditional_dd = np.sqrt(np.mean(negative ** 2)) if len(negative) else np.nan
    years = (len(close) - 1) / annual_days
    annual_return = (close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1
    equity = close / close.iloc[0]
    mdd = (equity / equity.cummax() - 1).min()
    return {"Sharpe":np.sqrt(annual_days)*excess.mean()/sigma if sigma > 0 else np.nan,
            "Sortino":np.sqrt(annual_days)*excess.mean()/dd if dd > 0 else np.nan,
            "conditional_downside_rms":conditional_dd,
            "CAGR":annual_return, "MDD":mdd,
            "Calmar":annual_return/abs(mdd) if mdd < 0 else np.nan,
            "observations":len(ret)}

close = clean_close(qd.klines.get("600519.SH", period="1d", count=500,
                               adjust="forward", to_dataframe=True))
print(close.index.min(), close.index.max(), ratios(close))
```

关键选择藏在平均时用多少个日期：将非下行日的偏差置零并对全样本求均方根，是本文Sortino主口径；只保留负偏差后求RMS是条件下行口径。代码同时返回后者，供排查差异，但没有把两个分母都写成同一个标准答案。

零下行波动或零总体波动时返回NaN，意味着这段有限样本无法给出有限比率；不意味着资产没有风险。收益序列使用fill_method=None，不让缺价格默默变成零收益。

## 3. Calmar为什么特别依赖你截取哪一段

一次大回撤可能在区间外，也可能恰好落在末端。换一个起点就可能改变累计峰值、CAGR和最深回撤，因此应先固定区间，再比较资产。代码把最大回撤保留为负数显示，除法时才取其绝对值。

| 容易误解的项目 | 应公布的信息 |
| --- | --- |
| 年化收益 | 交易观察数或日历时间，是否n-1个间隔 |
| 回撤为0 | 返回不可定义，不排名为无穷大 |
| 500根日线 | 并不是三年，需列真实首末日 |
| rf | 日收益单位，不能直接填年利率百分数 |
| 复权价格 | 价格研究口径，不自动等于策略净值 |

Sharpe与Sortino的平方根年化依赖常见的缩放约定，实际收益存在自相关时未必具备同样统计性质。若无风险利率不为0，年率转日率应使用统一换算，并区分目标收益与无风险基准。

## 4. 横向比较需要相同的日期，而不是相同的行数

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ"]
data = qd.klines.batch(codes, period="1d", count=500,
                       adjust="forward", to_dataframe=True)
valid, audit = {}, []
for symbol in codes:
    try:
        valid[symbol] = clean_close(data.get(symbol))
    except Exception as error:
        audit.append({"symbol":symbol, "status":str(error)})
rows = []
reference = valid.get("600519.SH")
if reference is not None:
    for symbol, close in valid.items():
        if not close.index.equals(reference.index):
            audit.append({"symbol":symbol, "status":"日期不完全一致，未比较"})
            continue
        rows.append({"symbol":symbol, **ratios(close)})
else:
    audit.append({"symbol":"600519.SH", "status":"共同日期基准不可用"})
result = pd.DataFrame(rows)
print(result.round(4).to_string(index=False))
print(pd.DataFrame(audit).to_string(index=False))
```

这段流程只在日期索引完全一样时输出比率。审计表中的日期不一致或空行情，不会被当作没有风险的候选。要放宽对齐，须先解释缺失原因、交易状态和共同日历；删掉不利日期或跨缺口重新计算日收益会改变问题本身。

三个指标只描述同一份历史输入：Sharpe对总波动敏感，Sortino对目标与下行频次敏感，Calmar对路径和截取区间敏感。使用含费用、滑点与现金流的策略净值时，还要同步报告执行假设，不能把个股价格比率直接当组合可实现收益。

## 5. 常见问题（FAQ）

**Q：1. 索提诺听起来更合理，是否必然比夏普高？**

**A：** 并非如此。尤其当分子为负时，相同的分母变化会产生不同的大小直觉；此外目标收益和全样本/条件下行偏差都会影响结果。先统一定义再谈排名。

**Q：2. 卡玛应达到多少才值得关注？**

**A：** 没有脱离区间的通用门槛。即使数值高于1，也可能只是样本较短或尚未经历大回撤；需要对比收益、回撤幅度、时间长度和其他市场阶段。

**Q：3. 年化因子能随便选吗？**

**A：** 必须与收益频率一致并公开。这里日频采用252这个约定，月频通常改为12；观察数年化与真实日历年化也是不同的选择，不应在同一张比较表里混合。

**Q：4. 把四只股票放在一起算有固定费用要求吗？**

**A：** 读数权限取决于当前账号能用的标的、历史长度和batch调用额度，计算不要求某个历史套餐名称。请以当前官方说明确定数据前提。

## 6. 小结

比率是把一条路径压缩成一个数，压缩也会丢掉信息。把口径、日期和不可定义状态一并交代，Sortino和Calmar才是补充判断的工具；它们不替代净值曲线、风险约束和样本外验证。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
