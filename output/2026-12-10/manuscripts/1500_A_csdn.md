# Python筛选52周低点：区分贴近低点、盘中新低和收盘破位

**一句话回答：** 用250个交易观察近似52周时，必须区分“收盘贴近包含今天的窗口最低价”与“今天跌破此前窗口低点”。前者是距离筛选，后者需要把今天从基准窗口排除。先统一复权、目标收盘日和足够历史，再做批量扫描，不能把60根数据或盘中快照直接称作完整52周新低。

## 1. 三种判断不能用同一个名字

若最低价窗口包含今天，则`last_close >= last_low >= rolling_low`在正常OHLC中成立。此时判断`last_close <= rolling_low * 1.001`，实际是在找收盘距离窗口低点不超过0.1%的股票；它不证明刚刚跌破以前的低点。

真正的刷新可以比较今天最低价与前250根的最低价，收盘破位则比较今天收盘与同一个旧基准。等于旧低点是触及，不等于严格创低。新低后收盘已经回升，仍可能是当天刷新过盘中低点，这又与贴低收盘不同。

## 2. 取260根日线，检查日期和价格关系

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
WIN = 250

def clean_low_bars(frame):
    if frame is None or frame.empty:
        raise ValueError('K线为空')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date').reset_index(drop=True)
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    for name in ['low', 'close']:
        frame[name] = pd.to_numeric(frame[name], errors='raise').astype(float)
    if not np.isfinite(frame[['low', 'close']].to_numpy()).all():
        raise ValueError('存在缺失或非有限价格')
    if frame[['low', 'close']].le(0).any().any() or frame['close'].lt(frame['low']).any():
        raise ValueError('价格或低收关系错误')
    return frame

bars = qd.klines.get('600519.SH', period='1d', count=260,
                     adjust='forward', to_dataframe=True)
df = clean_low_bars(bars)
```

示例用前复权保持历史价格尺度一致，减少公司行动引起的机械缺口，但它不等于实际成交价，也不是唯一可用的研究口径。不同调整规则不能混用，历史时点还需考虑复权数据何时可得。260是请求根数，实际返回不足应跳过；上市不足一年、停牌和缺数都可能使“250条观察”与一个完整交易年不同。

## 3. 一次返回低点、距离和严格刷新标记

```python
def near_52w_low(frame, win=250, tol=0.001):
    if not isinstance(win, int) or win < 1 or tol < 0:
        raise ValueError('窗口或容差不合法')
    frame = clean_low_bars(frame)
    if len(frame) < win + 2:
        return None  # 同时判断今天和昨天刷新，需要更多历史
    recent_low = float(frame['low'].tail(win).min())
    prior_low = float(frame['low'].iloc[-win - 1:-1].min())
    previous_prior_low = float(frame['low'].iloc[-win - 2:-2].min())
    last_close = float(frame['close'].iloc[-1])
    last_low = float(frame['low'].iloc[-1])
    today_break = last_low < prior_low
    yesterday_break = float(frame['low'].iloc[-2]) < previous_prior_low
    return {
        'date': frame['trade_date'].iloc[-1].date().isoformat(),
        'window': win, 'rolling_low': recent_low, 'prior_low': prior_low,
        'close': last_close, 'dist_pct': (last_close / recent_low - 1.0) * 100.0,
        'near_window_low': last_close <= recent_low * (1.0 + tol),
        'intraday_new_low': today_break,
        'close_below_prior_low': last_close < prior_low,
        'new_low_today_not_yesterday': today_break and not yesterday_break,
    }

result = near_52w_low(df, WIN)
print(result if result is not None else '完整观察不足，未作52周判断')
```

这里保留250根窗口和0.001容差，同时将名称改成真实含义。`dist_pct`是当前收盘相对包含今天的窗口低点高出多少，不是从某个低点买入后的实际收益，也不能仅凭≤1%就证明“今天刚破”。`new_low_today_not_yesterday`有明确的两日条件，仍不表示更早一段从未刷新过。

为了得到两个相邻日的严格刷新标记，至少需要252根；如果只研究当前包含250根的距离，250根即可。60根可以做短历史低点研究，但不能不改名称就当作52周。若想用252作为一年近似，应同步增加所需样本，不能只换显示标签。

## 4. 字段和口径对照

| 字段 | 基准 | 表达的事件 |
| --- | --- | --- |
| `rolling_low` | 最新250根，含今天 | 当前观察窗内低点 |
| `prior_low` | 今天之前250根 | 严格刷新比较基准 |
| `near_window_low` | 收盘与当前低点、0.1%容差 | 贴近低点，不是严格突破 |
| `intraday_new_low` | 今天low小于prior_low | 当日最低价刷新 |
| `close_below_prior_low` | 今天close小于prior_low | 收盘也跌破旧低点 |
| `dist_pct` | close/rolling_low-1 | 从窗口最低位置算起的距离 |

使用low与使用close会得到不同事件，结果差异不保证很小。可以把函数里的基准改为收盘价序列研究收盘新低，但所有比较与字段名称都要同步改变。

## 5. 全池扫描前先固定目标收盘日期

```python
def scan_low_candidates(closed_date, win=250, tol=0.001):
    target = pd.Timestamp(closed_date).normalize()
    quotes = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
    if quotes is None or quotes.empty or 'symbol' not in quotes:
        raise ValueError('没有股票池')
    codes = quotes['symbol'].dropna().drop_duplicates().tolist()
    hits, skipped = [], []
    CHUNK = 300
    for start in range(0, len(codes), CHUNK):
        requested = codes[start:start + CHUNK]
        data = qd.klines.batch(requested, period='1d', count=260,
                               adjust='forward', to_dataframe=True)
        for symbol in requested:
            frame = data.get(symbol)
            if frame is None or frame.empty:
                skipped.append((symbol, '缺项'))
                continue
            frame = clean_low_bars(frame)
            frame = frame.loc[frame['trade_date'].dt.normalize() <= target]
            if frame.empty or frame['trade_date'].iloc[-1].normalize() != target:
                skipped.append((symbol, '目标日期不匹配'))
                continue
            info = near_52w_low(frame, win, tol)
            if info is None:
                skipped.append((symbol, '完整窗口不足'))
            elif info['near_window_low']:
                hits.append({'symbol': symbol, **info})
    return pd.DataFrame(hits), skipped

# 日期仅为参数演示，运行前确认其已收盘和数据覆盖范围。
hits, skipped = scan_low_candidates('2026-12-09')
print('贴近窗口低点候选数:', len(hits))
print(hits.head(10).to_string(index=False))
print('跳过数量:', len(skipped))
```

函数筛的是贴近低点候选；若目标改成盘中严格刷新，应明确使用`intraday_new_low`过滤，不能沿用旧输出名称。当前股票池、接口缺项和不足窗口也要保留，部分返回不能被包装成完整全市场统计。300是本地分块示例，不是额度保证；缓存可减少重复取数，但缓存日期和复权版本也需要记录。

## 6. 边界与使用限制

250个交易观察只是52周的常见近似，252或严格回看52个自然周可能得出不同边界结果。日期缺口、取数区间变化和股票池的当前成分也会改变候选，需要可信日历与时点清单才能开展更严格研究。

新低不是反弹承诺，也不自动是持仓卖出指令。成交量、后续价格或基本面可以构成另外的研究条件，但不能说“等某种放量形态就保证确认”。本文不提供买卖建议，也没有执行行情扫描或输出今日候选名单。

## 7. FAQ

**Q：1. 为什么常用250，有必要换成252吗？**

**A：** 它们都是交易年近似，不等于严格的52个自然周。选择时应固定窗口定义，并承认边界证券可能发生变化，不能预先保证两个结果差别很小。

**Q：2. 创新高是不是把公式镜像过来？**

**A：** 可以共用数据和批量框架，但需对应区分贴近包含今天的最高价、今天高价严格超过过去窗口、收盘突破过去窗口等事件。镜像时也必须排除今天的旧基准，不能只换一个比较符号。

**Q：3. 距离低点1%以内能说明刚破新低吗？**

**A：** 不能，它只说明当前收盘离观察窗最低位置较近。判断“今天刚刷新”至少要比较此前窗口，若还要求昨天未刷新，应再增加一天历史并显式定义条件。

**Q：4. 全池调用需要哪些权限？**

**A：** 需要有效API Key，历史根数、额度以及`universes`、`klines.batch`的能力以当前账户与官方说明为准。样本不足时保留缺项，不把权限或数据不足解释成没有候选。

## 8. 小结

先给“低点”与“刷新”取准确名字，再做批量筛选。统一日期、复权和窗口，保留不足样本及缺项，得到的是可复核的观察名单；它本身不证明未来价格会怎样走。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
