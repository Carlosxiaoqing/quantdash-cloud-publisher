# Python统计A股连续涨停：候选阈值、规则日期和区间截断

**一句话回答：** 连板计数本身只是连续布尔值统计，难点是每个证券、每个日期的涨停标记是否可靠。百分比阈值只能做近似候选；精确收盘涨停应核对当日实际价格与有效涨停价，并处理上市初期、风险警示和规则变更。本文保留单股与候选扫描流程，不把前复权涨幅达到9.8%自动称作真实封板。

## 1. 先定义要统计哪一种“板”

收盘到达涨停价、盘中曾触及涨停、一字涨停、触板后打开，是不同事件。单根日线与收盘涨幅不足以还原封单和开板时间；高低价可以提供价格范围线索，精确日内顺序仍需要相应频率的数据，五档快照也不能自动还原整天历史。

这里关注收盘涨停序列和由它得到的当前连续段、样本内最长段及合计次数。若没有可信的当日规则和涨停价，只能输出清楚标注的近似候选。特别是“ST一律5%”“只看300前缀”以及“前复权后就是交易所涨停判定价”，都不能作为通用规则。

## 2. 取得250根日线，同时区分收益视角与实际价格视角

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

def load_bars(symbol, count=250, adjust='forward'):
    frame = qd.klines.get(symbol, period='1d', count=count,
                          adjust=adjust, to_dataframe=True)
    if frame is None or frame.empty:
        raise ValueError(f'{symbol}: 没有日线')
    frame = frame.copy()
    frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
    frame = frame.sort_values('trade_date').reset_index(drop=True)
    if frame['trade_date'].duplicated().any():
        raise ValueError('日期重复')
    frame['close'] = pd.to_numeric(frame['close'], errors='raise').astype(float)
    if not np.isfinite(frame['close'].to_numpy()).all() or frame['close'].le(0).any():
        raise ValueError('收盘价必须为有限正数')
    frame['ret'] = frame['close'].pct_change(fill_method=None)
    return frame

symbol = '600519.SH'
df = load_bars(symbol, 250, 'forward')
print(df[['trade_date', 'close', 'ret']].tail(3).to_string(index=False))
```

前复权收益有助于研究跨公司行动的价格变化，却不是实际交易价格。交易所涨停判定使用当日有效参考价、规则和最小价位等条件，除权日参考价不一定等于未经调整的昨日收盘。精确比较时，应使用`adjust='none'`的实际价格与可信的当日涨停价，不把复权后的两端收益直接代替官方价格限制。

## 3. 板块阈值是历史规则示例，不是完整规则引擎

| 场景 | 常见历史比例示例 | 仍需核对 |
| --- | --- | --- |
| 沪深主板普通交易日 | 10% | 证券状态、适用日期、特殊交易日 |
| 创业板300/301等 | 20% | 改革前后规则不同，不能用于所有历史 |
| 科创板688等 | 20% | 上市初期等例外 |
| 北交所`.BJ` | 30% | 首日等特殊安排 |
| 部分主板ST/*ST历史规则 | 5% | 不是所有板块、所有日期统一5% |

创业板2020年8月改革前后不能用一个固定20%规则覆盖，当前名称也不能反推过去每一天的风险警示状态。证券前缀可辅助分类，但完整判定还需要当日板块、状态、参考价和规则版本。以下函数只演示在**已经核实为常规交易日**的前提下，如何表达比例，不声称自动核实了当前所有制度。

```python
def illustrative_ratio(symbol, *, is_st=False, ordinary_rule_verified=False,
                       mainboard_st_5pct_verified=False):
    if not ordinary_rule_verified:
        return None
    code, separator, exchange = symbol.partition('.')
    if not separator:
        return None
    if exchange == 'SZ' and code.startswith(('300', '301')):
        return 0.20
    if exchange == 'SH' and code.startswith('688'):
        return 0.20
    if exchange == 'BJ':
        return 0.30
    mainboard = (exchange == 'SH' and code.startswith(('600', '601', '603', '605'))
                 or exchange == 'SZ' and code.startswith(('000', '001', '002')))
    if not mainboard:
        return None
    if is_st:
        return 0.05 if mainboard_st_5pct_verified else None
    return 0.10

def approximate_flags(frame, ratios, tol=0.002):
    if not 0 <= tol < 0.01:
        raise ValueError('tol应显式限定')
    ratios = pd.Series(ratios, index=frame.index, dtype=float)
    valid = frame['ret'].notna() & ratios.notna() & ratios.gt(tol)
    flags = pd.Series(pd.NA, index=frame.index, dtype='boolean')
    flags.loc[valid] = frame.loc[valid, 'ret'].ge(ratios.loc[valid] - tol)
    return flags

# 仅演示“所有这些日子已核实适用普通10%”这一假设的代码路径。
# 真实研究须把每个日期的比例、特殊日和未知规则传入，不能照抄为已验证结论。
assumed_ratios = pd.Series(0.10, index=df.index)
flags = approximate_flags(df, assumed_ratios, tol=0.002)
```

`tol=0.002`是0.2个百分点，所以10%规则下会将9.8%以上标成候选，其中可能包括未真正到达涨停价的记录。它不能替代价格精度和四舍五入规则。第一根没有上一价格，规则未知或特殊日未核实也保留未知，不用False伪装成确定未涨停。

## 4. 精确标记的输入应该长什么样

如果已经从可信资料取得逐日官方上限价，可将其作为明确输入，与实际收盘价比较。下面的列是本地输入约定，不是虚构的SDK字段或端点。

```python
def close_at_official_limit(raw_frame, official_upper, tick=0.01):
    upper = pd.Series(official_upper, index=raw_frame.index, dtype=float)
    if tick <= 0:
        raise ValueError('最小价位必须为正')
    valid = upper.notna() & np.isfinite(upper) & upper.gt(0)
    result = pd.Series(pd.NA, index=raw_frame.index, dtype='boolean')
    result.loc[valid] = (raw_frame.loc[valid, 'close'] - upper.loc[valid]).abs().le(tick / 2)
    return result

# raw_frame = load_bars(symbol, 250, 'none')
# official_upper必须先按相同trade_date核对并对齐；无价格限制日保持未知。
```

同一交易日没有价格限制，不是“比例设成很大就能继续算”。IPO初期、重新上市、退市整理等场景各有适用规则，不能把某个名称全部套入一个例外结论。历史ST状态与当前`ext.name`也不是同一份信息；名称可提示进一步核对，不能自动成为跨历史的规则真值。

## 5. 统计当前段、最长确认段和样本截断

```python
def current_streak(series):
    length = 0
    for value in reversed(series.tolist()):
        if pd.isna(value):
            return {'count': length, 'lower_bound_only': True}
        if not bool(value):
            return {'count': length, 'lower_bound_only': False}
        length += 1
    return {'count': length, 'lower_bound_only': True}

def max_confirmed_streak(series):
    best = running = 0
    for value in series.tolist():
        if pd.isna(value) or not bool(value):
            running = 0
        else:
            running += 1
            best = max(best, running)
    return best

print('当前候选连续段:', current_streak(flags))
print('样本内最长已确认候选段:', max_confirmed_streak(flags))
print('候选总数:', int(flags.fillna(False).sum()), '未知日数:', int(flags.isna().sum()))
```

遇到未知值，当前段只能说明已经看到多少个连续候选，不能宣称此前一定断板。整个回看窗口都为真时也只是下界，因为窗口之前可能继续；250根不等于全历史。样本内最长确认段同样不能越过缺数推断，填False仅用于合计已知True，不是给未知交易日定性。

“交易日连续”还要求日历完整。停牌时是按证券实际交易序列还是按市场交易日定义断板，需要研究者事先说明，不能由`dropna`无意决定。精确标记和近似标记都可送入上述计数函数，但结果名称必须反映输入质量。

## 6. 从快照缩小候选，再回看15根

快照`ext.change_pct`按给定接口约定是小数，0.098表示9.8%。不能统一筛9.8%以上后声称覆盖所有风险警示股票；应使用已核实的当日规则映射。下面函数只接收该映射，没有规则的证券明确跳过。

```python
def snapshot_candidates(snapshot, verified_ratios, tol=0.002):
    rows = snapshot.copy()
    rows['fractional_change'] = pd.to_numeric(rows['ext.change_pct'], errors='coerce')
    rows['verified_ratio'] = rows['symbol'].map(verified_ratios)
    valid = rows['fractional_change'].notna() & rows['verified_ratio'].notna()
    return rows.loc[valid & rows['fractional_change'].ge(rows['verified_ratio'] - tol), 'symbol'].tolist()

def scan_candidates(closed_date, today_rules, history_rules):
    target = pd.Timestamp(closed_date).normalize()
    quotes = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
    candidates = snapshot_candidates(quotes, today_rules)
    board_rows, skipped = [], []
    for code in candidates[:50]:
        bars = load_bars(code, 15, 'forward')
        bars = bars.loc[bars['trade_date'].dt.normalize() <= target].reset_index(drop=True)
        if bars.empty or bars['trade_date'].iloc[-1].normalize() != target:
            skipped.append((code, '末条日期不匹配'))
            continue
        rules_by_date = history_rules.get(code, {})
        ratios = bars['trade_date'].dt.strftime('%Y-%m-%d').map(rules_by_date)
        marked = approximate_flags(bars, ratios)
        segment = current_streak(marked)
        board_rows.append({'symbol': code, **segment})
    result = pd.DataFrame(board_rows, columns=['symbol', 'count', 'lower_bound_only'])
    return result.sort_values('count', ascending=False).head(10), skipped
```

这里保留前50只演示限制、15根回看和前10名输出，但需要真实的当日及逐日规则输入才运行；没有这些规则，不能用空映射后的空表冒充“今天没有连板股”。快照还必须与目标收盘日对应，盘中快照与收盘连板不同。15根价格只有14个可计算收益位置，长期连续段容易被截断。只对候选回看可减少请求，但仍要记录覆盖范围、缓存和缺项，不能把演示列表叫成完整梯队。

## 7. FAQ

**Q：1. 名称含ST就统一按5%吗？**

**A：** 名称可作为风险警示线索，不能跨板块和日期直接统一成5%。应核对当日规则与历史状态，双创、北交所或规则变更后的处理不应由一个当前名称覆盖。代码前缀也只能辅助识别。

**Q：2. 日线能精确分辨一字板和炸板吗？**

**A：** 合法日线的高低开收相等可以提供一字价格形态线索，但成交、实际涨停价和规则仍需核对。盘中封单、开板次数及先后顺序需要更细数据；某一刻五档快照不等于全日历史。

**Q：3. 连板从什么时候开始数？**

**A：** 从目标已收盘日向前检查符合定义的连续涨停日，遇到确定未涨停才确认结束；遇到未知或样本边界则报告下界。样本内最长段不能叫作全历史纪录，停牌和缺数的处理也要提前说明。

**Q：4. 全池扫描有什么权限前提？**

**A：** 需要有效API Key，标的池、历史与调用额度以账户和官方当前说明为准。精确规则及上限价还必须有可信来源，不能把能访问OHLCV等同于所有证券的历史涨停制度已经齐备。

## 8. 小结

连续计数容易实现，可靠的涨停标记才是统计前提。保留阈值候选、官方价格比较和规则未知三种情况，明确日期与回看截断，才能避免把一个百分比筛选包装成精确连板。本文未执行行情扫描、规则取证或任何当前连板统计。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
