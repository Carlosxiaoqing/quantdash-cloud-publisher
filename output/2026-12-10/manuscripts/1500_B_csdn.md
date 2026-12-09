# Python构造波动率锥：同窗口历史分位、当前值与绘图

**一句话回答：** 分别计算5、10、20、60、120期的滚动年化波动率，再对每个窗口统计历史最小、25%分位、中位、75%分位和最大值，可以把当前波动放到同口径历史分布中观察。波动率锥描述历史相对位置，不保证均值回归，也不能直接据此认定期权贵或便宜。

## 1. 一个35%的年化波动率为什么不够

20期年化35%与120期年化35%使用的平滑跨度不同，必须分别与各自窗口的历史分布比较。跨窗口可以同时观察不同尺度的状态，却不能把一个窗口的当前值塞进另一个窗口的历史分位。

波动有时表现出持续性或均值回复特征，但不是所有样本都满足同一稳定过程。财报、停复牌和制度或市场状态变化也可能改变分布。“历史高位”不是预测下一天马上回落的结论。波动率锥的名称也不要求实际分位曲线一定形成规则锥形。

## 2. 取得750根日线，计算对数收益

```bash
pip install quantdash pandas numpy matplotlib
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
df = qd.klines.get('600519.SH', period='1d', count=750,
                   adjust='forward', to_dataframe=True)
if df is None or df.empty:
    raise ValueError('价格数据为空')
df = df.copy()
df['trade_date'] = pd.to_datetime(df['trade_date'], errors='raise')
df = df.sort_values('trade_date').set_index('trade_date')
if df.index.has_duplicates:
    raise ValueError('日期重复')
close = pd.to_numeric(df['close'], errors='raise').astype(float)
if not np.isfinite(close.to_numpy()).all() or close.le(0).any():
    raise ValueError('对数收益需要有限正价格')
if len(close) < 500:
    raise ValueError('本演示要求至少500根价格，不能用短样本冒充长期分布')
logret = np.log(close / close.shift(1)).dropna()
print('价格区间:', close.index[0], close.index[-1], '收益数:', len(logret))
```

前复权用于维持一致的价格尺度，减少公司行动机械缺口对收益统计的影响，但也要明确分红与复权的具体定义，不能混用端点。500根是这里选择的最低演示条件，不是分位数已经可靠的数学保证；750根请求也可能因权限或历史不足而未完整返回。

对数收益可以跨期相加，波动率并不能无条件相加。若缺失交易日或停牌让相邻记录跨多个市场交易日，应先核对时间跨度；这里没有自动填价，把跨缺口收益冒充普通日收益会影响年化解释。

## 3. 各窗口采用相同年化口径

```python
TRADING_DAYS = 252
WINDOWS = [5, 10, 20, 60, 120]

def ann_vol(returns, window):
    if window < 2:
        raise ValueError('样本标准差需要至少两个观察')
    return returns.rolling(window, min_periods=window).std(ddof=1) * np.sqrt(TRADING_DAYS)

volatility = pd.DataFrame({w: ann_vol(logret, w) for w in WINDOWS}).dropna()
if len(volatility) < 2:
    raise ValueError('没有足够的共同历史和当前观察')
current = volatility.iloc[-1]
history = volatility.iloc[:-1]
```

标准差使用`ddof=1`。日频乘根号252是常见的波动尺度换算，依赖相应稳定性和跨期相关结构近似；自相关明显时不能将它视为任意分布的精确年化。周频或月频也不能仍直接套用同一个因子。

把多窗口表对齐后再`dropna`，让各窗口历史分布使用相同的结束日期集合，避免120期统计从更晚日期开始却没有说明。当前一行从历史基准中排除，防止它同时参与自己的分位参照。滚动窗口之间仍高度重叠，历史条数不等于独立样本数。

## 4. 输出锥形表与当前经验位置

```python
cone = pd.DataFrame({
    'min': history.min(),
    'p25': history.quantile(0.25),
    'median': history.median(),
    'p75': history.quantile(0.75),
    'max': history.max(),
    'current': current,
}).reindex(WINDOWS)
print((cone * 100).round(1).to_string())

ranks = {}
for window in WINDOWS:
    past = history[window]
    now = current[window]
    less = int(past.lt(now).sum())
    equal = int(past.eq(now).sum())
    rank = (less + 0.5 * equal) / len(past)
    ranks[window] = rank
    tag = '历史相对高位' if rank >= 0.8 else ('历史相对低位' if rank <= 0.2 else '中间区域')
    print(f'{window:3d}期 当前{now * 100:.1f}% 经验位置{rank * 100:.0f}% {tag}')
```

| 列 | 含义 | 需要避免的误读 |
| --- | --- | --- |
| min/max | 该窗口过去观察的极值 | 不是未来上下界 |
| p25/median/p75 | 历史分布分位 | 不是置信区间或未来预测区间 |
| current | 最新完整输入对应的波动 | 最新原始日线是否收盘要核对 |
| 经验位置 | 小于当前数加一半并列数占比 | 不是未来回落概率 |

使用半数并列值是明确的秩定义；若使用严格小于占比，会在大量并列时得到不同数值。例如全部相同的历史值，半秩法将相同当前值放在50%位置，而严格小于会为0。0.8/0.2是演示标签，不构成交易阈值或收益承诺。

## 5. 绘图代码与表使用同一批统计

```python
import matplotlib.pyplot as plt

x = np.asarray(WINDOWS, dtype=float)
y = cone * 100.0
fig, ax = plt.subplots(figsize=(8, 5))
ax.fill_between(x, y['p25'].to_numpy(), y['p75'].to_numpy(),
                alpha=0.2, label='Historical 25%-75%')
ax.plot(x, y['min'].to_numpy(), '--', label='Historical min')
ax.plot(x, y['max'].to_numpy(), '--', label='Historical max')
ax.plot(x, y['median'].to_numpy(), marker='o', label='Historical median')
ax.plot(x, y['current'].to_numpy(), marker='x', label='Current')
ax.set_xticks(WINDOWS)
ax.set_xlabel('Return observations per window')
ax.set_ylabel('Annualized volatility (%)')
ax.legend()
fig.tight_layout()
fig.savefig('volatility_cone.png', dpi=150)
plt.close(fig)
```

这些线都来自同一个`cone`表，不能另填一组看起来像波动率锥的数字。本文没有执行行情、绘图或保存图片，代码只供使用者在具备数据条件时运行。当前点若高于历史最大值，经验位置可以达到100%，这表示超过所选历史观察，不表示模型确认了一个未来上限。

## 6. 解读前还要核对什么

短窗口通常对新变化更敏感，长窗口包含更多旧收益，但不存在所有情况下都更稳的简单保证。样本窗口是否包含极端行情、当前值是否对应完整收盘、波动是否发生结构变化，都会影响分位解释。

若用于期权研究，历史已实现波动只是参照之一。隐含波动涉及未来期限、风险溢价、供需和定价模型，必须先匹配期限和定义；“隐含波动高于历史中位数”不直接等于期权昂贵。简单收益与对数收益在小幅变化时接近，但大幅波动时差异可能明显，整个历史与当前必须保持一致。

## 7. FAQ

**Q：1. 波动率锥可以用来判断什么？**

**A：** 它描述当前已实现波动在各自窗口历史中的位置，可辅助识别不同尺度的状态。它不直接提供未来波动概率，也不能单独给期权定价或确定策略仓位。

**Q：2. 为什么不能只画20期？**

**A：** 多窗口可以同时显示短期与长期观察尺度，但每个窗口都应与自身历史比较。窗口间的差异提供额外描述，不代表某条线一定更有预测力。

**Q：3. 简单收益和对数收益能混着用吗？**

**A：** 不应混用。两者在小变动时近似，在大幅变化时可能不同；对数收益可加不等于波动率可加。选定一种定义后，历史、当前和年化解释都应一致。

**Q：4. 数据访问需要哪些条件？**

**A：** 需要有效API Key，日线历史长度、额度及多证券批量能力以当前账户与官方说明为准。不能将历史不足解释为波动很低，也不能用小样本补成声称长期可靠的锥。

## 8. 小结

波动率锥把一个孤立的数字放回同窗口历史分布。收益定义、共同历史区间、并列秩处理和年化条件都明确之后，图表才便于复核。它仍然是历史描述，本文没有进行行情实测或给出当前市场结论。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
