# DPO 的 shift 方向怎么写：区分标准定义、滞后均线变体与居中显示

**一句话回答：** 采用“较早价格减去当前 N 日均线”的定义时，非居中 DPO 写作 `close.shift(N//2+1) - SMA(N)`；把结果再向过去移动，可用于历史图形居中，但会把后来的信息画在较早日期上。`close - SMA(N).shift(...)` 是另一种量，不能只因也有滚动均线和 shift 就当成同一个指标。

## 1. 为什么谈 DPO 必须先谈索引

DPO 用于观察去趋势后的历史波动与周期结构。讨论时常出现“前移”“后移”等词，但不同图形软件可能用不同的显示位置，直接把这些词翻成 pandas 的正负 `shift`，容易写出另一种计算。

因此先定义：在计算日 t，窗口长度为 N，位移 `k=N//2+1`，非居中结果为 `close[t-k] - SMA_N[t]`。它使用截至 t 已有的信息，但比较的是较早的价格与当前窗口均值，不是“当前价格减去当前均线”。

若为了对齐历史周期，把这个结果移到 t-k 的位置，图上较早日期的值就引用了后来的均线。这个居中版本适合回顾性展示，不能直接当作较早时点已经可得的交易特征。

## 2. 取得统一口径的日线

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY="your-api-key"
```

示例保留 `600519.SH`、250 根前复权日线，排序后再计算位移与均线：

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)
```

价格定义应一致，以减少公司行为跳变对均线比较的干扰。前复权参数本身不是全部数据质量的保证，复现仍要保留取数日期、实际价格和版本；不能混入不同复权口径后继续计算。

本文没有重新执行联网调用，也不在没有新记录的情况下给出当前 DPO 数值。计算方法只依赖 pandas 与 NumPy，不需要 TA-Lib。

## 3. 将两种不同的公式明确写开

下面把非居中定义作为默认，只有明确用于回顾图形时才选择 `centered=True`：

```python
def dpo(close: pd.Series, n: int = 20, centered: bool = False) -> pd.Series:
    if type(n) is not int or n < 1:
        raise ValueError("n 必须为正整数")
    k = n // 2 + 1
    average = close.rolling(n, min_periods=n).mean()
    value = close.shift(k) - average
    return value.shift(-k) if centered else value

df["DPO"] = dpo(df["close"], n=20, centered=False)
print(df[["trade_date", "close", "DPO"]].tail(6).to_string(index=False))
```

当 `n=20` 时，`k=11`。非居中值的正负表达的是 11 个观测之前的价格相对截至计算日的 20 日均值，而非当前价是否高于当前均线。

为避免两个公式混用，也把“当前价格减滞后均线”的变体单列出来：

```python
def price_minus_lagged_average(close: pd.Series, n: int = 20) -> pd.Series:
    k = n // 2 + 1
    average = close.rolling(n, min_periods=n).mean()
    return close - average.shift(k)
```

两个函数都可以计算，但数值与时间含义不同。不能在文档里采用第一种解释，程序却运行第二种，再拿结果与其他软件比较。

| 项目 | 公式或含义 | 时间边界 |
| --- | --- | --- |
| `n` | 均线窗口，示例 20 | 需要足够历史样本 |
| `k` | `n//2+1`，示例 11 | 是观测位移，不是自然日 |
| 非居中 DPO | `close.shift(k)-SMA(n)` | 在计算日只用已发生数据 |
| 居中显示 | 上式再 `shift(-k)` | 较早标签包含较晚数据 |
| 滞后均线变体 | `close-SMA(n).shift(k)` | 是另一种价格偏离量 |

非居中标准定义通常从满足均线窗口的位置开始有效；滞后均线变体需要额外位移预热。居中显示末尾还会出现缺失。可以请求至少约 `2n` 的样本作为保守起点，再看实际有效记录，不能把不同定义的 NaN 直接互相填补。

## 4. 以零轴穿越间隔观察历史节奏

使用同一条已明确对齐方式的 DPO，统计严格由负变正的相邻观测：

```python
values = df["DPO"]
sign = np.sign(values)
cross_mask = (sign.shift(1) < 0) & (sign > 0)
cross_up = df.index[cross_mask].to_numpy()
if len(cross_up) >= 2:
    gaps = np.diff(cross_up)
    print("严格负转正的平均间隔:", round(float(gaps.mean()), 1), "个交易观测")
else:
    print("穿越次数不足，不能估计间隔")
```

这里保留了严格的负到正条件，遇到中间恰好为零的情况，不会自动计作相同穿越。若需要另外一种过零定义，应明确修改与记录。

由于已把输入整理成按交易日排序的连续行索引，`np.diff` 得到的是观测间隔，不是自然日天数。停牌缺失、样本覆盖和周期变化都会影响它；平均间隔只是描述，不能当成未来拐点的日历。

## 5. 用历史分位描述相对位置

DPO 没有一条适用于所有证券的固定高低线。可以对当前这份历史样本计算 80% 与 20% 分位，描述末端观测的位置：

```python
valid = df["DPO"].dropna()
if valid.empty:
    print("有效DPO样本不足")
else:
    q80, q20 = valid.quantile(0.8), valid.quantile(0.2)
    current = df["DPO"].iloc[-1]
    if pd.isna(current):
        state = "末端无有效值"
    elif q80 <= q20:
        state = "分位区间未形成有效区分"
    elif current >= q80:
        state = "样本相对高位"
    elif current <= q20:
        state = "样本相对低位"
    else:
        state = "样本中间区域"
    print(f"DPO={current:.2f}，{state}；80/20分位={q80:.2f}/{q20:.2f}")
```

这是一份样本的事后描述，没有实现交易策略。若在历史回测中逐日使用阈值，不能把全样本分位回填给较早日期，应只使用当时可获得的窗口或扩展样本，并考虑阈值可得时点。

也不能把正 DPO 直接解释成未来要跌，或负 DPO 解释成马上反弹。它描述一种价格与均线的关系，缺少对未来方向的确定预测能力。

## 6. 比较软件或构造特征前的检查

先核对公式究竟是哪一种，接着核对 `n=20`、`k=11`、价格口径、排序与居中设置。即使列名都叫 DPO，这些条件不同也可能得到不同数值。

再看标签是否包含未来信息。非居中定义在计算日可由既有数据计算，不代表居中画法在较早日期也同样可得；负位移的显示操作尤其需要与策略输入分开。

最后检查预热与解释。窗口越大不意味着一定过滤掉所有噪声，也不保证找到了某个真实市场周期。应在不同区间核查统计关系，保留缺失，不以填值或参数筛选制造稳定节奏。

## 7. FAQ

**Q：1. DPO 与当前价格减当前均线有什么差别？**

**A：** 本文定义的非居中 DPO 使用较早价格减去当前窗口均线，包含明确位移；普通乖离没有这一价格位移。“当前价减滞后均线”又是另一个变体，三者不能混用。

**Q：2. DPO 能直接预测拐点吗？**

**A：** 不能。穿越间隔和分位只是历史描述。居中版本还把较晚数据放到较早标签上，不能直接当作当时已知信息；非居中计算也不因此成为确定的择时信号。

**Q：3. n 应该怎样选择？**

**A：** 可以从示例 20 开始，明确对应位移 11，再观察不同窗口与区间的结果。改变周期应同时核对预热、对齐和解释，不只挑某段历史最好看的参数。

**Q：4. 行情调用有哪些条件？**

**A：** 需要有效 API Key、足够历史覆盖和当前账号允许的请求能力。批量或整池访问以实际授权及官方说明为准，不由示例保证固定额度。

## 8. 小结

DPO 最容易出错的地方是把自然语言的“移动”直接翻成代码。先写清楚每个价格与均线属于哪一天，再区分非居中计算、居中展示和滞后均线变体，之后才讨论历史节奏与分位。索引定义清楚，指标结果才有共同的比较基础。

## 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
