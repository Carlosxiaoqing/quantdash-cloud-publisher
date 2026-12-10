# Python研究收益率自相关与方差比：动量、反转和统计参考线

**一句话回答：**可用日收益率的lag-1至lag-5自相关及2/5/10期方差比，观察某段历史中的持续或反转倾向。但负相关不直接证明“抄底更赚钱”，正相关也不证明“追涨有效”；近似统计参考线、样本稳定性与真实策略成本必须分别检查。

## 1. 把“追涨还是抄底”变成可检验的问题

收益率自相关比较的是相邻或相隔若干观察的收益是否相关，不是股价水平的相关。若lag-1为负，上一日较高收益在样本里倾向与下一日较低收益相伴；正值则是同向变化倾向。这些都是统计关联，不能据此声称明天必然反转或延续。

一套策略还涉及阈值、持有期、交易时点、费用、涨跌停与风险预算。即使相关性存在，幅度也可能小到不足以覆盖交易成本。本文保留方向研究的完整计算，不把标签变成个股买卖建议。

## 2. 取750根日线，建立简单收益和对数收益

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY在安全环境中配置，不打印真实值。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=750,
                    adjust="forward", to_dataframe=True)


def returns_from_bars(bars):
    d = bars[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").set_index("trade_date")
    if d.index.hasnans or d.index.has_duplicates:
        raise ValueError("日期缺失或重复")
    c = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(c).all() or (c <= 0).any():
        raise ValueError("价格非正或缺失，不能用填充值替代")
    simple = c.pct_change(fill_method=None).dropna()
    log_return = np.log(c).diff().dropna()
    return simple, log_return

ret, log_ret = returns_from_bars(raw)
```

自相关沿用日简单收益；方差比需要把多期收益相加，因此另用对数收益构造可加的q期收益。对简单收益直接滚动求和只是小收益近似，不是精确复合收益。两种序列在程序里分开，避免同一个ret变量悄悄换了定义。

前复权有助于减少公司行动产生的机械价格跳变，但它并不自动解决停牌、缺日和点时可复现问题。这里的lag按相邻记录计数；若记录之间跨多个交易日，需要先核对实际日历和收益间隔，不能把所有间隔都当一个标准日。

## 3. 计算多阶自相关并保留不可定义值

```python
def autocorrs(r, lags=5):
    if not isinstance(lags, int) or lags < 1:
        raise ValueError("lags须为正整数")
    clean = pd.to_numeric(r, errors="raise").dropna().astype(float)
    if not np.isfinite(clean).all():
        raise ValueError("收益包含非有限值")
    out = {}
    for k in range(1, lags + 1):
        pair = pd.concat([clean, clean.shift(k)], axis=1).dropna()
        value = (clean.autocorr(lag=k) if len(pair) >= 3
                 and pair.iloc[:, 0].std() > 0 and pair.iloc[:, 1].std() > 0 else np.nan)
        out[f"lag{k}"] = float(value) if pd.notna(value) else None
    return out


def direction_reference(r):
    clean = r.dropna()
    n = len(clean)
    if n < 3 or clean.std(ddof=1) == 0:
        return {"n": n, "lag1": None, "threshold": None, "label": "不可判断"}
    value = clean.autocorr(lag=1)
    threshold = 1.96 / np.sqrt(n)
    if not np.isfinite(value):
        return {"n": n, "lag1": None, "threshold": threshold, "label": "不可判断"}
    label = ("负相关参考线外" if value < -threshold else
             "正相关参考线外" if value > threshold else "未超出近似参考线")
    return {"n": n, "lag1": float(value), "threshold": float(threshold), "label": label}

print(autocorrs(ret, 5))
print(direction_reference(ret))
```

| 统计量 | 问题 | 限定解释 |
| --- | --- | --- |
| lag-1自相关 | 相邻收益是否相关 | 负值偏反转，正值偏持续，均非收益保证 |
| lag-2至lag-5 | 关联是否衰减或呈周期 | 多阶检验增加偶然发现机会 |
| ±1.96/√N | 粗略白噪声参考线 | 不是任意金融收益下都有效的显著性检验 |
| 样本量N | 估计用了多少观察 | 记录多不代表行情制度或分布稳定 |

`±1.96/√N`是常见近似参照，依赖零自相关、较理想噪声等条件。异方差、序列依赖、重尾及同时筛许多股票，都会改变误判率。越过参考线可以提示进一步研究，不能在没有稳健标准误、多重比较控制或样本外检验时直接宣布“显著有效”。

同样，未越线并不能证明价格是随机游走，只表示在这一粗略检查下没有足够证据拒绝所看的关系。随机游走涉及更强的过程假设，不应简化成一个小lag-1数值。

## 4. 用可加收益计算方差比

```python
def variance_ratio(log_returns, q=5):
    if not isinstance(q, int) or q < 2:
        raise ValueError("q须为至少2的整数")
    r = pd.to_numeric(log_returns, errors="raise").dropna().astype(float)
    if not np.isfinite(r).all() or len(r) < q + 2:
        return np.nan
    var1 = r.var(ddof=1)
    if not np.isfinite(var1) or var1 <= 0:
        return np.nan
    aggregated = r.rolling(q, min_periods=q).sum().dropna()
    return float(aggregated.var(ddof=1) / (q * var1))

for q in (2, 5, 10):
    value = variance_ratio(log_ret, q)
    print({"q": q, "VR": value})
```

VR(q)比较q期可加收益的方差与q倍单期方差。总体意义下，低于1可能对应加权自相关的负贡献，高于1可能对应正贡献；它不只由lag-1决定，所以不同q与单阶相关可能给出不同侧面。

这里的滚动q期样本彼此重叠，估计值也有有限样本偏差。仅凭VR=0.99就贴“均值回归”标签没有统计依据；这不是完整的异方差稳健方差比检验，代码只输出描述量，不输出伪造p值或确定策略结论。

## 5. 批量研究五只股票，固定观察截止日

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(codes, period="1d", count=500,
                       adjust="forward", to_dataframe=True)


def compare_basket(batch, symbols, target_date):
    rows = []
    target = pd.Timestamp(target_date)
    for symbol in symbols:
        try:
            k = batch.get(symbol)
            if k is None or k.empty:
                raise ValueError("未返回日线")
            k = k.copy()
            k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
            k = k.loc[k["trade_date"] <= target]
            r, logs = returns_from_bars(k)
            if r.empty or r.index[-1].normalize() != target.normalize():
                raise ValueError("缺少目标收盘日，不能用旧日期混排")
            item = direction_reference(r)
            rows.append({"symbol": symbol, "date": str(target.date()), **item,
                         "VR2": variance_ratio(logs, 2), "VR5": variance_ratio(logs, 5),
                         "VR10": variance_ratio(logs, 10)})
        except (ValueError, KeyError, TypeError) as exc:
            rows.append({"symbol": symbol, "label": "数据不合格", "error": str(exc)})
    return pd.DataFrame(rows)

# 仅展示如何指定已结束的交易日，本文未查询该日行情。
print(compare_basket(data, codes, "2026-12-10").to_string(index=False))
```

请求500根是容量选择，不保证每只股票恰有499个日收益。上市时间、停牌和缺日需要保留说明；异常记录不应被静默删除后让剩余股票看起来覆盖全样本。若做全市场研究，还涉及当前股票池的幸存者偏差和更多重复检验问题。

## 6. 时间变化与真实回测仍然必要

可以用250日滚动窗口观察lag-1是否稳定。250个收益常被用作约一年的起点，并不是“至少250就足够可靠”的统计保证；更长样本降低某些估计噪声，也可能混合完全不同的市场阶段。

```python
rolling_lag1 = ret.rolling(250, min_periods=250).apply(
    lambda window: pd.Series(window).autocorr(lag=1), raw=True)
print(rolling_lag1.tail(5))
```

日频关系不能直接迁移到周频或分钟频率；微观结构、停牌间隔与交易成本可能改变可用性。不要把“A股整体更偏某种风格”当成未经检验的前提。方向统计只能用于提出研究假设，策略需另定规则、避免未来信息，并在一致执行和成本口径下做样本外回测。

## 7. 常见问题（FAQ）

**Q：1. lag-1为负究竟能说明什么？**

**A：** 它说明该段样本里相邻收益存在反向关联倾向，强度与可靠性还要进一步评估。它不等于某次下跌后必涨，也不足以证明低吸策略的净收益优于追涨。

**Q：2. VR低于1或高于1怎么读？**

**A：** 分别提示q期波动累积小于或大于单期方差线性累积的描述关系，可能对应负或正的加权自相关。需要统一可加收益定义、q与重叠处理；单凭大小不构成显著性结论。

**Q：3. 250个观察是否就够了？**

**A：** 250日可作为初步窗口，但可靠性取决于效应大小、分布、结构变化与检验设计。既要避免很短样本的噪声，也要检查长样本混合不同阶段的问题。

**Q：4. 批量研究是否要付费？**

**A：** QuantDash当前的标的、历史深度、批量范围和额度以账号权限与官方说明为准。不要依据历史套餐名称推断能否覆盖全市场，也不承诺接口速度。

## 8. 小结

自相关和方差比可以为持续或反转研究提供描述证据，但“统计倾向”“近似参考线”“策略净收益”是三个层次。先清理收益口径与时间间隔，再检查稳定性和统计假设，最后用完整回测判断，才能避免把一个标签当成交易答案。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
