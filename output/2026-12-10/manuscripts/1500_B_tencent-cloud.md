# Python检测MACD背离：收盘摆动点、DIF比较与确认日期

**一句话回答：** 可以先计算12/26/9的DIF、DEA和柱，再比较相邻两个已确认的收盘摆动高点：价格更高而对应DIF更低，标为顶背离候选；低点与DIF方向相反则是底背离候选。左右窗口用到了后续数据，因此信号应记录确认日期，不能回写成中心点当天已经可知。

## 1. 先确定比较哪一种价格、哪一条指标线

本文沿用收盘价找摆动点，并在同一日期读取DIF，不是用日内high/low，也不是分别挑价格和DIF各自最漂亮的两个极值。DIF是快慢EMA之差，柱是DIF与DEA之差再乘2，二者含义不同；选择DIF并不证明它在所有行情里更稳定或噪声更少。

同一个背离名称下，平顶是否允许、窗口多大、两点最小间隔、EMA初始化和复权口径不同，都会改变结果。先固定这些约定，再讨论信号数量，避免事后看图挑点。

## 2. 取250根前复权日线并计算MACD

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def load_close(symbol, count=250, closed_date=None):
    frame = qd.klines.get(symbol, period='1d', count=count,
                          adjust='forward', to_dataframe=True)
    if frame is None or frame.empty:
        raise ValueError('没有日线')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date').reset_index(drop=True)
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    frame['close'] = pd.to_numeric(frame['close'], errors='raise').astype(float)
    if not np.isfinite(frame['close'].to_numpy()).all() or frame['close'].le(0).any():
        raise ValueError('收盘价必须为有限正数')
    if closed_date is not None:
        target = pd.Timestamp(closed_date).normalize()
        frame = frame.loc[frame['trade_date'].dt.normalize() <= target].reset_index(drop=True)
    return frame

def macd(close, fast=12, slow=26, signal=9):
    if not 0 < fast < slow or signal < 1:
        raise ValueError('MACD参数无效')
    difference = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
    average = difference.ewm(span=signal, adjust=False).mean()
    dif = difference.copy()
    dea = average.copy()
    dif.iloc[:slow - 1] = np.nan
    dea.iloc[:slow + signal - 2] = np.nan
    histogram = (difference - average) * 2.0
    histogram.iloc[:slow + signal - 2] = np.nan
    return dif, dea, histogram

example = load_close('000001.SZ', 250, closed_date='2026-12-09')
dif, dea, hist = macd(example['close'])
```

EMA采用`adjust=False`的递推，并从第一条价格建立内部状态；显示时遮蔽部分预热段。它不保证与采用另一种种子或显示期的软件逐点一致，250根也不是“完全收敛”的证明。前复权维持价格尺度一致，历史回测还需要注意调整数据当时是否可得。

## 3. 只保留唯一局部极值，并给出右侧确认延迟

```python
def swing_positions(close, left=3, right=3, kind='high'):
    if left < 1 or right < 1 or kind not in {'high', 'low'}:
        raise ValueError('摆动点参数错误')
    positions = []
    for i in range(left, len(close) - right):
        window = close.iloc[i - left:i + right + 1]
        if window.isna().any():
            continue
        center = close.iloc[i]
        extremum = window.max() if kind == 'high' else window.min()
        if center == extremum and window.eq(center).sum() == 1:
            positions.append(i)
    return positions

highs = swing_positions(example['close'], left=3, right=3, kind='high')
lows = swing_positions(example['close'], left=3, right=3, kind='low')
print('收盘摆动高点数:', len(highs), '低点数:', len(lows))
```

右侧3根意味着位于b的中心点，最早到b+3这根收盘后才能确认为局部极值。序列最后3根不会形成完整确认窗口。平台型平顶/平底在这里被排除，若希望保留，应另定一致规则，不能悄悄改变历史样本。

| 参数 | 本文设定 | 必须说明 |
| --- | --- | --- |
| fast/slow/signal | 12/26/9 | EMA递推及预热约定 |
| left/right | 默认3/3，可比较3至5 | right产生真实确认延迟 |
| 价格 | close | 不同于用high/low定位 |
| 指标 | 对应价格点日期的DIF | 不另挑DIF自身峰谷 |
| min_gap | 默认1个记录位置 | 可作间隔过滤，不等于自然日 |

## 4. 顶底背离使用同一套配对流程

```python
def macd_divergence(symbol, count=250, left=3, right=3, min_gap=1,
                    closed_date=None):
    if min_gap < 1:
        raise ValueError('最小间隔至少为1')
    frame = load_close(symbol, count, closed_date)
    if len(frame) < 26 + 9 + left + right:
        raise ValueError('预热和摆动确认所需数据不足')
    values, _, _ = macd(frame['close'])
    signals = []
    point_counts = {}
    for kind, label in [('high', '顶背离'), ('low', '底背离')]:
        pivots = swing_positions(frame['close'], left, right, kind)
        point_counts[kind] = len(pivots)
        for a, b in zip(pivots, pivots[1:]):
            if b - a < min_gap or pd.isna(values.iloc[a]) or pd.isna(values.iloc[b]):
                continue
            price_a, price_b = frame['close'].iloc[a], frame['close'].iloc[b]
            dif_a, dif_b = values.iloc[a], values.iloc[b]
            matched = (price_b > price_a and dif_b < dif_a) if kind == 'high' else (price_b < price_a and dif_b > dif_a)
            if matched:
                signals.append({
                    'type': label,
                    'previous_pivot_date': frame['trade_date'].iloc[a],
                    'pivot_date': frame['trade_date'].iloc[b],
                    'confirmed_at': frame['trade_date'].iloc[b + right],
                    'price_a': float(price_a), 'price_b': float(price_b),
                    'dif_a': float(dif_a), 'dif_b': float(dif_b),
                })
    signals.sort(key=lambda item: item['confirmed_at'])
    return {'swing_highs': point_counts['high'], 'swing_lows': point_counts['low'],
            'top_divergences': sum(s['type'] == '顶背离' for s in signals),
            'bottom_divergences': sum(s['type'] == '底背离' for s in signals),
            'last': signals[-1] if signals else None, 'signals': signals}

# 日期是参数演示；调用前核对它已收盘及最近返回窗口覆盖。
print(macd_divergence('000001.SZ', closed_date='2026-12-09'))
print(macd_divergence('601899.SH', closed_date='2026-12-09'))
```

相邻高点是按价格极值序列配对，间隔过滤只跳过不满足条件的相邻对，并不会自动改成更远处的另一对。记录中心日期与确认日期可以防止图形回看时出现前视。若进一步做交易研究，执行点应在信号可知之后，不能假定在中心点当天就已经成交。

历史示例曾报告平安银行250根内19个摆动高点、1次顶背离，中心日期为 **2026-08-26**；紫金矿业27个摆动高点、2次顶背离。这些仅是当时条件下的历史输出，本文没有重新复算；增加预热与确认规则后数量也可能变化，不能把8月26日直接叫成当天可交易信号日期。

## 5. 边界与后续研究

背离是两种统计不一致的候选，不是反转承诺。强趋势中可能多次出现背离，窗口3与5、最小间隔、收盘或高低价口径会改变结果。图形校准可以帮助检查定义，却不能据此挑出对历史最有利的参数。

DIF、DEA和柱各有不同响应结构，柱不是简单的“二次平滑DIF”，也不必然噪声更多。结合量能、趋势或支撑区域需要固定额外规则和时点，不能把多个条件同向当成过审或收益保证。本文没有运行行情、信号检测或收益回测。

## 6. FAQ

**Q：1. 为什么本文用DIF而不用柱？**

**A：** 这里研究价格摆动点与快慢EMA差之间的关系，选择DIF是定义的一部分。柱比较DIF相对DEA的变化，属于另一种背离口径，不能未经检验就说某个版本永远更稳。

**Q：2. 底背离要改哪些条件？**

**A：** 用唯一局部最低收盘替代最高收盘，比较后一低点价格更低、对应DIF更高。代码已包含该对称分支，仍需等待右侧确认，不是直接把历史最低点标成当日已知信号。

**Q：3. 为什么与别人画出的结果不同？**

**A：** 除left/right和最小间隔外，价格字段、EMA种子、预热、相等值处理、数据日期与复权版本都可能不同。统一这些条件才有比较基础，也不能预先保证不同供应商数据最终完全一致。

**Q：4. 访问行情和批量扫描需要什么权限？**

**A：** 需要有效API Key，历史范围、额度及批量能力以当前账户和官方说明为准。单股示例没有证明全市场访问条件，本文也未实际调用或测量扫描速度。

## 7. 小结

自动检测背离应先固定价格点、指标线和配对方式，并把信号可知的确认日期单独保存。这样得到的是可复核的候选事件，而不是把未来确认过的图形回写成历史即时决策。

## 8. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
