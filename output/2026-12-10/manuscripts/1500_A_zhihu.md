# “贴近52周低点”和“今天刚创新低”，其实是两种筛选

**一句话回答：** 收盘接近最近250根最低价，只能说明价格贴近观察窗底部；要判断今天刷新旧低点，应把今天排除后建立基准，再比较当日低价或收盘。低位距离不等于突破时间，窗口不足也不能通过把门槛降到60根来冒充完整52周。

## 1. 先问清自己想找到什么

同一天可能出现三种情况：盘中跌到过去一年新低、收盘又回到较高位置；收盘贴着旧低点但今天没有刷新；或收盘确实跌破此前低点。如果把它们都叫成“刚破新低”，研究名单的含义就不清楚。

正常价格满足收盘不低于当日最低价。当低价窗口包含今天时，收盘也不会低于这个窗口的最低值，除非输入有误。加上0.1%容差后筛到的是“离低点很近”，而不是一个严格的新低事件。下面保留距离筛选，同时单独给出两个突破标记。

## 2. 先建立可用的价格观察序列

SDK提供日线，pandas和NumPy负责本地整理。这里采用260根请求、250根回看和前复权价格，不执行任何当前行情查询。

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def prepare_prices(table):
    if table is None or table.empty:
        raise ValueError('缺少日线')
    table = table.copy()
    table['trade_date'] = pd.to_datetime(table['trade_date'], errors='raise')
    table = table.sort_values('trade_date').reset_index(drop=True)
    if table['trade_date'].duplicated().any():
        raise ValueError('日期不唯一')
    for field in ['low', 'close']:
        table[field] = pd.to_numeric(table[field], errors='raise').astype(float)
    if not np.isfinite(table[['low', 'close']].to_numpy()).all():
        raise ValueError('价格不是完整有限值')
    if table[['low', 'close']].le(0).any().any() or table['close'].lt(table['low']).any():
        raise ValueError('价格关系不合法')
    return table

raw = qd.klines.get('600519.SH', period='1d', count=260,
                    adjust='forward', to_dataframe=True)
prices = prepare_prices(raw)
```

统一复权口径可以减少公司行动带来的机械跳变，其他经过验证的一致价格尺度也可以研究。复权后的价格不等于实际成交价，历史时点可用的调整信息还需单独确认。请求260根也不保证每只证券都有260根，停牌、次新和数据缺失都可能影响解释。

## 3. 将低点、距离和刷新放在同一个函数里

```python
def low_profile(table, window=250, tolerance=0.001):
    if not isinstance(window, int) or window <= 0 or tolerance < 0:
        raise ValueError('参数无效')
    table = prepare_prices(table)
    if len(table) < window + 2:
        return None
    current_floor = float(table['low'].iloc[-window:].min())
    older_floor = float(table['low'].iloc[-window - 1:-1].min())
    yesterday_floor = float(table['low'].iloc[-window - 2:-2].min())
    close = float(table['close'].iloc[-1])
    intraday = float(table['low'].iloc[-1])
    broke_today = intraday < older_floor
    broke_yesterday = float(table['low'].iloc[-2]) < yesterday_floor
    return {
        'date': table['trade_date'].iloc[-1].date().isoformat(),
        'window': window, 'window_low': current_floor, 'previous_window_low': older_floor,
        'close': close, 'distance_percent': 100 * (close / current_floor - 1),
        'near_low': close <= current_floor * (1 + tolerance),
        'new_intraday_low': broke_today,
        'close_break': close < older_floor,
        'new_today_not_yesterday': broke_today and not broke_yesterday,
    }

profile = low_profile(prices)
print(profile if profile is not None else '历史不足，未作完整窗口判断')
```

这个函数要求window+2根，是因为还要比较昨天是否刷新；只做当前窗口距离时并不需要这么多历史。最后一项只代表“今天刷新、昨天没有刷新”，并没有声称一生第一次或更早多日从未刷新。严格小于与触及等于也是不同事件，应按研究定义选取。

对250根历史窗口，60根虽然可以用于一个较短低点研究，却没有完整的一年近似样本。如果选择252而不是250，应同步改所需历史和输出说明。缺失日若被直接删掉，250条观察也未必等于250个市场交易日，不能省略日历与交易状态的核对。

## 4. 如何解释距离，而不把它解释成时间

| 量 | 读法 | 不能直接推出 |
| --- | --- | --- |
| 含今天的窗口low最小值 | 观察窗内最低价格位置 | 低点发生在今天 |
| close相对该低点距离 | 当前收盘高于低点多少 | 从低点买入后已获得的真实收益 |
| 今日low小于此前窗口low | 今天刷新了旧盘中低点 | 收盘一定也破位 |
| 今日close小于此前窗口low | 收盘跌破旧盘中基准 | 明天继续跌或马上反弹 |
| 距离不超过0.1%或1% | 贴近程度筛选 | 今天刚突破 |

如果希望研究收盘新低，可以将历史基准也定义为收盘价序列，不能在解释时一会儿比较low、一会儿比较close。它们的候选集合可能明显不同，并不总是只有一点点数值差异。

## 5. 扩展到全池时，先约束到同一个收盘日

```python
def scan_near_low(closed_date, window=250, tolerance=0.001):
    date = pd.Timestamp(closed_date).normalize()
    pool = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
    if pool is None or pool.empty or 'symbol' not in pool:
        raise ValueError('股票池不可用')
    symbols = pool['symbol'].dropna().drop_duplicates().tolist()
    found, missing = [], []
    for offset in range(0, len(symbols), 300):
        batch = symbols[offset:offset + 300]
        frames = qd.klines.batch(batch, period='1d', count=260,
                                adjust='forward', to_dataframe=True)
        for symbol in batch:
            table = frames.get(symbol)
            if table is None or table.empty:
                missing.append((symbol, '没有返回数据'))
                continue
            table = prepare_prices(table)
            table = table.loc[table['trade_date'].dt.normalize() <= date]
            if table.empty or table['trade_date'].iloc[-1].normalize() != date:
                missing.append((symbol, '目标日期不符'))
                continue
            result = low_profile(table, window, tolerance)
            if result is None:
                missing.append((symbol, '观察不足'))
            elif result['near_low']:
                found.append({'symbol': symbol, **result})
    return pd.DataFrame(found), missing

# 仅为调用形式示例，运行前核对目标日期、收盘状态和实际历史覆盖。
watchlist, missing = scan_near_low('2026-12-09')
print('贴近低点候选:', len(watchlist))
print(watchlist.head(10).to_string(index=False))
print('未纳入项:', len(missing))
```

它没有将停牌股票的较早末条价格与其他股票的目标日混在一起。300分块与260根是示例规模，实际调用条件取决于权限、额度和数据覆盖；缓存还需保存日期、复权版本和缺项，不能把未返回证券默认为未创新低。

若筛选目标变成当日严格刷新，应明确改用`new_intraday_low`，若研究收盘破位则使用`close_break`。结果可以用于研究观察，但不应称为一份已经给出反弹概率或持仓去留建议的清单。

## 6. 为什么低点名单仍不是交易结论

52周常被近似为一个交易年，250、252和严格52个自然周各有边界，不能预先断言结果一定接近。当前股票池也未必包含历史退市或当时所有成分，历史研究需要时点证券清单。

创新低之后可能继续下跌，也可能回升；量能、后续价格和基本面可以成为另一套检验条件，但没有哪个简单确认形态自动保证方向。本文只给出可核对的数据规则，未执行行情请求、全市场扫描或任何回测。

## 7. FAQ

**Q：1. 只想找今天刚破位，距离指标够不够？**

**A：** 不够。距离只描述位置，刷新需要比较之前的窗口；若还要求昨天没有刷新，要增加相邻日条件。函数已经把这些字段分开，避免用一个“新低”标签概括不同事件。

**Q：2. 新高筛选能共用这套代码吗？**

**A：** 数据整理和批量框架可以复用，但高点基准也要明确是否包含今天。贴近高点、盘中突破旧高和收盘突破旧高是不同定义，不能仅把最小值换最大值后就跳过时点分析。

**Q：3. 为什么有的研究用250，有的用252？**

**A：** 两者都是交易年近似，严格自然周回看又是另一口径。应选择并固定一种定义，保留边界差异；一个接近阈值的证券可能因此改变分类，不能简单认为差异始终可以忽略。

**Q：4. 大范围扫描是否有额外调用条件？**

**A：** API Key、历史长度、额度及标的池和批量能力以当前账户和官方说明为准。完整窗口不足时应跳过或改成明确的短历史研究，不能用缺失或空结果证明市场没有候选。

## 8. 小结

先分清低点位置与刷新事件，才能让筛选结果回答自己的问题。统一日期、窗口和价格口径，保留缺项并避免把近低解释成刚破，观察名单才具备继续研究的基础。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
