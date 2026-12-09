# Python计算ROC变动率：零轴、同日排名与背离候选

**一句话回答：** ROC是当前收盘价相对N个交易位置之前的简单收益率乘以100，公式为`(close / close.shift(N) - 1) * 100`。它可以描述区间动量、构造同日排序或观察与价格不一致的候选，但不能把绝对值增大直接等同于趋势加速度，也不能用一个候选形态保证反转。

## 1. 先把单位与价格口径确定下来

ROC不用复杂递推，最容易出错的往往是输入：N日到底指交易记录还是自然日，两个端点是否同一复权口径，排名是否落在同一个收盘日。接口能提供数据，并不会自动解决这些研究定义。

前复权有助于减少公司行动造成的机械断层；也可以研究其他明确一致的调整口径，但不能混合端点。ROC使用比值百分数，MTM使用价格差值，两者量纲不同。对于正价格，ROC下界是-100%而上方没有有限界，不能一概说正负两个方向都无界。

## 2. 读取250根日线并计算12日、25日ROC

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def clean_bars(frame):
    if frame is None or frame.empty:
        raise ValueError('没有K线')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date').reset_index(drop=True)
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    frame['close'] = pd.to_numeric(frame['close'], errors='raise').astype(float)
    if not np.isfinite(frame['close'].to_numpy()).all() or frame['close'].le(0).any():
        raise ValueError('收盘价必须为有限正数')
    return frame

def roc(close, n=12):
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError('n必须为正整数')
    return (close / close.shift(n) - 1.0) * 100.0

df = clean_bars(qd.klines.get('600519.SH', period='1d', count=250,
                              adjust='forward', to_dataframe=True))
df['ROC12'] = roc(df['close'], 12)
df['ROC25'] = roc(df['close'], 25)
print(df[['trade_date', 'close', 'ROC12', 'ROC25']].tail(5).to_string(index=False))
```

前N行没有可比端点，应保留NaN。首个有效N日ROC需要N+1根价格，不能将“取N根就够”作为条件。若记录跨停牌或缺口，`shift(N)`仍按位置移动，未必等于N个完整市场交易日；要先核对实际日期，不用填零或随意补价掩盖缺口。

## 3. 零轴穿越与平滑，分别代表什么

| 参数或状态 | 含义 | 限制 |
| --- | --- | --- |
| N=6/12 | 较短回看候选 | 噪声和换手影响需另测 |
| N=25/125 | 较长回看候选 | 不保证总是更优或同等灵敏 |
| ROC大于0 | 当前价高于N期前 | 描述端点关系，不证明未来上涨 |
| ROC小于0 | 当前价低于N期前 | 不是自动做空指令 |
| 零轴上/下穿 | 符号跨过0 | 等号和NaN需要定义 |
| 绝对值变大 | 区间收益幅度变大 | 不等同于严格的价格加速度 |

```python
if len(df) >= 14:
    previous, current = df['ROC12'].iloc[-2], df['ROC12'].iloc[-1]
    if pd.notna(previous) and pd.notna(current):
        if previous <= 0 < current:
            print('ROC12上穿零轴')
        elif previous >= 0 > current:
            print('ROC12下穿零轴')
        else:
            print('没有按本文规则发生零轴穿越')
df['ROC12_ma'] = df['ROC12'].rolling(6, min_periods=6).mean()
```

这个规则把前值等于0、后值进入正区间算上穿，反方向类似；从负值到恰好0还不算上穿。6根均线会平滑ROC，也增加观察延迟：完整的ROC12再取6根平均，至少需要18根价格。平滑不能保证消除错误信号。

## 4. 五只股票示例与全池扩展路径

同一N下的ROC可以用于比较区间价格涨幅，但横截面必须对齐目标日期。下面用5只股票、60根价格计算20期ROC，要求调用者显式提供已经收盘的目标交易日，避免自动把停牌股票的较早末条与其他股票的今日末条混排。

```python
codes = ['600519.SH', '000001.SZ', '300750.SZ', '601318.SH', '000858.SZ']

def rank_roc20(symbols, closed_date):
    target = pd.Timestamp(closed_date).normalize()
    loaded = qd.klines.batch(symbols, period='1d', count=60,
                             adjust='forward', to_dataframe=True)
    rows, skipped = [], []
    for symbol in symbols:
        frame = loaded.get(symbol)
        if frame is None or frame.empty:
            skipped.append((symbol, '缺项'))
            continue
        frame = clean_bars(frame)
        frame = frame.loc[frame['trade_date'].dt.normalize() <= target]
        if len(frame) < 21 or frame['trade_date'].iloc[-1].normalize() != target:
            skipped.append((symbol, '目标收盘日不匹配或预热不足'))
            continue
        value = float(roc(frame['close'], 20).iloc[-1])
        rows.append({'symbol': symbol, 'date': target.date().isoformat(), 'ROC20': value})
    ranked = pd.DataFrame(rows, columns=['symbol', 'date', 'ROC20'])
    return ranked.sort_values('ROC20', ascending=False), skipped

# 示例日期仅作参数演示，运行前应核对真实交易日与最近返回窗口。
ranked, skipped = rank_roc20(codes, '2026-12-09')
print(ranked.round({'ROC20': 2}).to_string(index=False))
print('跳过:', skipped)
```

这是5只示例，不是全市场。若需要扩展，先读取有权限的股票池，再分批送入相同函数，记录分批缺项和起止日期：

```python
universe = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
if universe is None or universe.empty or 'symbol' not in universe:
    raise ValueError('没有可用全池清单')
all_codes = universe['symbol'].dropna().drop_duplicates().tolist()
chunks = [all_codes[i:i + 200] for i in range(0, len(all_codes), 200)]
print('池内证券数:', len(all_codes), '待处理分块数:', len(chunks))
# 对每个chunk调用rank_roc20并合并结果；保持相同closed_date，保留跳过清单。
```

200只是本地分块示例，不是服务端额度保证；实际请求大小、并发和缓存策略要适应账户条件。若使用历史日期，最近60根未必足够覆盖该日期前20根预热，函数会跳过而不是补造结果。相同N还不等于已做波动率标准化，高波动股票可能更容易出现在涨跌幅两端。

## 5. 窗口极值不一致只能当作粗筛

下面保留20根观察窗的“价格到达新高、ROC未同步”规则，同时给出对称低位候选。它没有比较两组已确认的摆动高低点，所以不把输出叫成精确顶底背离。

```python
window = 20
if len(df) >= 12 + window:
    price_part = df['close'].tail(window)
    roc_part = df['ROC12'].tail(window)
    if roc_part.notna().all():
        price_high = price_part.iloc[-1] >= price_part.max()
        momentum_high = roc_part.iloc[-1] >= roc_part.max()
        price_low = price_part.iloc[-1] <= price_part.min()
        momentum_low = roc_part.iloc[-1] <= roc_part.min()
        if price_high and not momentum_high:
            print('窗口新高而ROC未新高：待进一步检验的候选')
        if price_low and not momentum_low:
            print('窗口新低而ROC未新低：待进一步检验的候选')
```

相等算触及窗口极值，这与严格创新高又是不同定义。ROC变化还受到旧价格端点滚出窗口的影响，不能只解释为当下买卖力量突然变化。进一步研究摆动点背离需要明确极值确认延迟，并防止右侧数据提前进入历史信号。量、趋势或其他指标可作为独立规则比较，不能因此保证择时准确。

## 6. FAQ

**Q：1. ROC和MTM的主要区别是什么？**

**A：** MTM是`close-close.shift(N)`，量纲是价格；ROC用端点比值减1再乘100，量纲是百分数。后者便于比较不同价格水平的证券，但不自动解决波动率、行业和交易日期不一致的问题。

**Q：2. ROC与RSI应该选择哪个？**

**A：** RSI通常在0至100之间描述一段时间的涨跌强弱结构，ROC直接描述两个端点的区间收益。可以根据研究问题分别使用；ROC上方无有限界，但正价格情况下下方受-100%限制，不应把它与RSI只概括成“一个有界、一个完全无界”。

**Q：3. 开头的NaN为什么不能填0？**

**A：** 没有N期前的价格时，区间变动率没有定义。填0会把“未知”伪装成“没有变化”，可能影响均值、穿越与排序。单个ROC至少要N+1根价格，连续信号或平滑还需要更多预热。

**Q：4. 数据调用是否需要付费权限？**

**A：** 需要有效API Key，日线历史范围、额度以及批量、标的池能力取决于当前账户权限和官方说明。这里未请求全池行情或验证当前套餐，也没有对调用速度和可用量作承诺。

## 7. 小结

ROC的公式简单，真正需要约束的是复权、日期、预热和信号定义。保持同一交易日的横截面、保留缺项、区分极值候选与确认背离，可以让动量统计具有可复核的边界。本文未执行行情请求、筛选或任何交易回测。

## 8. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
