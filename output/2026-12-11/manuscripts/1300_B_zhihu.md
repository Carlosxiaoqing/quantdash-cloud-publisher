# 负自相关就适合抄底吗？用Python检查收益的“记忆”与方差比

**一句话回答：**负的lag-1自相关表示某段样本中，相邻收益有反向联系的倾向；正值表示同向联系倾向。可以把它与多阶自相关、方差比和滚动窗口一起观察，但不能直接得出“该追涨”或“该抄底”，因为统计相关还没有回答交易规则、可成交性和扣费后收益。

## 1. 先区分价格上涨和收益有记忆

一条不断上行的价格曲线，价格水平之间自然可能很相关；这不等于今天的收益能预测明天的收益。这里真正研究的是收益序列，lag-1比较相邻观察，lag-2再隔一个观察，以此类推。

即使某段历史确实偏反转，收益幅度也可能很小，或者只在不易成交的时点出现。反过来，正相关也不能保证一条追涨规则在费用、仓位和回撤约束下有效。需要把“提出假设的统计量”与“验证策略的回测”分开。

## 2. 先取得价格，再明确两种收益

```bash
python -m pip install quantdash pandas numpy
# 使用安全提供的 QUANTDASH_API_KEY，不写真实凭证。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
bars = qd.klines.get("600519.SH", period="1d", count=750,
                     adjust="forward", to_dataframe=True)


def make_returns(frame):
    ordered = frame[["trade_date", "close"]].copy()
    ordered["trade_date"] = pd.to_datetime(ordered["trade_date"], errors="raise")
    ordered = ordered.sort_values("trade_date").set_index("trade_date")
    if ordered.index.has_duplicates or ordered.index.hasnans:
        raise ValueError("交易日期无法唯一确定")
    close = pd.to_numeric(ordered["close"], errors="coerce")
    if not np.isfinite(close).all() or close.le(0).any():
        raise ValueError("收盘价含缺失、无穷或非正数")
    return close.pct_change(fill_method=None).dropna(), np.log(close).diff().dropna()

simple_returns, log_returns = make_returns(bars)
```

自相关部分使用简单收益，对应相邻价格涨跌比例。方差比要把多天收益相加，改用可加的对数收益，避免把简单收益求和误当精确复利收益。区分变量名称也便于后续审计，不会一段代码里换定义而不说明。

前复权用于减少公司行动的机械跳变，不会自动补齐停牌或丢失交易日。lag在这段代码里是记录间隔，而不一定是一个完整市场日。如果个股长期停牌后才出现下一行，相邻收益的持有期已经改变，不能不加检查地套用普通日频解释。

## 3. 给相关值加上样本信息，而不是直接贴买卖标签

```python
def acf_table(r, max_lag=5):
    values = pd.to_numeric(r, errors="raise").dropna().astype(float)
    if not np.isfinite(values).all():
        raise ValueError("收益不是有限值")
    rows = []
    for lag in range(1, max_lag + 1):
        pairs = pd.concat([values, values.shift(lag)], axis=1).dropna()
        good = (len(pairs) >= 3 and pairs.iloc[:, 0].std() > 0
                and pairs.iloc[:, 1].std() > 0)
        corr = values.autocorr(lag=lag) if good else np.nan
        rows.append({"lag": lag, "pairs": len(pairs), "autocorrelation": corr})
    return pd.DataFrame(rows)


def rough_label(r):
    valid = r.dropna()
    if len(valid) < 3 or valid.std(ddof=1) == 0:
        return {"n": len(valid), "lag1": None, "reference": None, "label": "数据不足或无波动"}
    value = valid.autocorr(lag=1)
    bound = 1.96 / np.sqrt(len(valid))
    if not np.isfinite(value):
        label = "相关不可定义"
    elif value < -bound:
        label = "负向关联值得进一步检验"
    elif value > bound:
        label = "正向关联值得进一步检验"
    else:
        label = "未越近似参考线"
    return {"n": len(valid), "lag1": float(value) if np.isfinite(value) else None,
            "reference": float(bound), "label": label}

print(acf_table(simple_returns, 5).to_string(index=False))
print(rough_label(simple_returns))
```

| 观察 | 可以先想到什么 | 还不能推出什么 |
| --- | --- | --- |
| lag-1负值 | 收益反向关联 | 下跌后必反弹、抄底净收益更高 |
| lag-1正值 | 收益同向关联 | 上涨会继续、突破规则一定盈利 |
| 多阶相关变化 | 关联长度或周期可能不同 | 每一阶发现都独立可靠 |
| 越过±1.96/√N | 值得做更严谨的检验 | 金融收益条件下已获得通用95%结论 |
| 未越近似线 | 当前描述证据较弱 | 已证明随机游走或完全不可预测 |

这个参考线源于较理想的白噪声近似，金融收益的重尾、波动聚集与异方差可能让它失准。检验很多股票和多个lag又会增加偶然命中；真正的统计显著性需要匹配假设的检验、稳健误差和多重比较控制，不能把一个阈值当成所有场景通用的证书。

## 4. 方差比观察多个期限的累积波动

```python
def variance_ratio(log_r, q=5):
    if not isinstance(q, int) or q < 2:
        raise ValueError("聚合长度须至少2")
    clean = pd.to_numeric(log_r, errors="raise").dropna().astype(float)
    if not np.isfinite(clean).all() or len(clean) < q + 2:
        return np.nan
    one_period = clean.var(ddof=1)
    if not np.isfinite(one_period) or one_period <= 0:
        return np.nan
    q_period = clean.rolling(q, min_periods=q).sum().dropna()
    return float(q_period.var(ddof=1) / (q * one_period))

print({q: variance_ratio(log_returns, q) for q in [2, 5, 10]})
```

VR将q期收益方差除以q倍单期收益方差。在合适假设下，接近1对应近似线性累积，小于或大于1分别提示负或正的加权序列关联。它涉及多个lag的组合，所以和lag-1不总是同方向，不应勉强把所有结果塞进“追涨/抄底”二分标签。

滚动q期收益存在重叠，有限样本下估计还可能偏移。这里不是完整的方差比显著性检验，VR略低于1也可能只是噪声；代码没有输出p值，更没有把所有VR<1的股票认定为有效反转交易对象。

## 5. 一篮子股票在同一截止日比较

```python
symbols = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
batch = qd.klines.batch(symbols, period="1d", count=500,
                        adjust="forward", to_dataframe=True)


def basket_diagnostics(data, symbols, closed_day):
    limit = pd.Timestamp(closed_day)
    records = []
    for symbol in symbols:
        try:
            frame = data.get(symbol)
            if frame is None or frame.empty:
                raise ValueError("没有返回行情")
            frame = frame.copy()
            frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
            frame = frame.loc[frame["trade_date"] <= limit]
            simple, logs = make_returns(frame)
            if simple.empty or simple.index[-1].normalize() != limit.normalize():
                raise ValueError("目标收盘日缺失，不以更早数据代替")
            records.append({"symbol": symbol, "date": str(limit.date()), **rough_label(simple),
                            "VR2": variance_ratio(logs, 2), "VR5": variance_ratio(logs, 5),
                            "VR10": variance_ratio(logs, 10)})
        except (ValueError, KeyError, TypeError) as error:
            records.append({"symbol": symbol, "label": "未完成数据检查", "error": str(error)})
    return pd.DataFrame(records)

# 日期用于说明参数，不是本文运行过的扫描结果。
print(basket_diagnostics(batch, symbols, "2026-12-10").to_string(index=False))
```

每只请求500根不等于有效样本相同。应保留实际N、最后日期和失败原因；如果最新日线未结束，不能与已收盘股票混为一个比较截面。若扩展到全市场，当前股票池还可能遗漏退市标的，历史研究需留意幸存者偏差。

## 6. 一段历史的方向不必延续到下一段

```python
rolling_ac = simple_returns.rolling(250, min_periods=250).apply(
    lambda part: pd.Series(part).autocorr(lag=1), raw=True)
print(rolling_ac.tail(5))
```

250个日收益可以作为初步观察窗，不能承诺达到了就足够；样本更多有时提高精度，有时混入不同波动和制度阶段。把固定样本结论与滚动变化并列，至少能看到关系是否反复变号，而不是只挑一段支持预设故事的历史。

同一只股票在日频、周频和分钟频率的关系也可能不同。关于整个A股市场偏动量或反转的泛化判断，需要独立数据支持，不能替代个股和区间检验。最终策略还要明确何时知道信号、何时执行、费用与限制，留出样本外验证。

## 7. 常见问题（FAQ）

**Q：1. 负的lag-1是不是抄底信号？**

**A：** 它最多提供样本内的反向关联线索，不是一次下跌后的买点。还要看估计误差、效应幅度、频率以及扣费后策略是否成立。

**Q：2. 方差比为什么可以辅助观察？**

**A：** 它查看多期波动是否按单期方差线性累积，对多个lag的加权影响较敏感。小于1或大于1都应结合采样、重叠与统计误差理解，不直接映射成确定交易动作。

**Q：3. 一年数据够不够？**

**A：** 大约250个收益适合做起步诊断，但不存在统一的足够样本数。短样本不稳，过长样本也可能跨越多个结构阶段，要同时检查稳定性与样本外表现。

**Q：4. 批量分析需要哪种权限？**

**A：** 以当前QuantDash账号的历史长度、标的范围、批量接口权限和额度为准。先检查少量标的数据，不能把旧套餐描述或调用速度当成当前保证。

## 8. 小结

相关为正或为负，只是研究起点。把收益定义、多阶关联、方差比、滚动稳定性与统计近似的局限同时摆出来，再设计独立回测，才能回答某个交易规则是否有效，而不是用一个相关值替代全部判断。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
