# Python实现抛物线SAR：加速因子、翻转顺序与初始化边界

**一句话回答：** SAR用上一期点位、趋势极值EP和加速因子AF递推候选位置，再结合前两根高低价约束及反向穿越条件更新趋势。用前复权日线可减少公司行动造成的机械缺口，但初始化、触发先后和外包日处理必须明确，不能仅凭公式名称就保证与所有软件数值一致。

## 1. 为什么要把递推细节写出来

抛物线SAR由Wilder提出，常被用于趋势跟踪和移动停损研究。向上趋势的点位通常位于价格下方，向下趋势则通常位于上方；AF会在趋势扩展时逐步增加，使点位向EP靠近。指标给出的是计算规则，不是保证成交的止损单。

只知道`SAR_next = SAR_prev + AF * (EP - SAR_prev)`还不够。AF何时增加、翻转时使用哪个EP、最初假设哪个方向，以及当天同时创新高又跌破候选线时怎样处理，都会影响结果。TA-Lib安装是否方便与算法正确性是两件事；自行实现也不能省略这些约定。

## 2. 取得250根一致口径的日线

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
df = qd.klines.get(
    '600519.SH', period='1d', count=250,
    adjust='forward', to_dataframe=True,
)
if df is None or df.empty:
    raise ValueError('日线为空')
df = df.copy()
df['trade_date'] = pd.to_datetime(df['trade_date'], errors='raise')
df = df.sort_values('trade_date').reset_index(drop=True)
if df['trade_date'].duplicated().any():
    raise ValueError('交易日期重复')
for column in ['high', 'low', 'close']:
    df[column] = pd.to_numeric(df[column], errors='raise').astype(float)
prices = df[['high', 'low', 'close']]
if not np.isfinite(prices.to_numpy()).all() or prices.le(0).any().any():
    raise ValueError('价格必须为有限正数')
if (df['high'] < df['low']).any():
    raise ValueError('最高价低于最低价')
if ((df['close'] < df['low']) | (df['close'] > df['high'])).any():
    raise ValueError('收盘价不在高低价区间内')
if len(df) < 2:
    raise ValueError('至少需要两根价格')
print('实际根数:', len(df), '末条日期:', df['trade_date'].iloc[-1])
```

SAR依赖高低价，跨除权日直接使用未复权序列可能出现与正常交易波动不同的机械缺口。本文选用`adjust='forward'`统一价格尺度；也可以研究经验证的其他一致调整口径，但不能混合不同口径的高低收。前复权历史值还可能在之后的公司行动后重算，历史回测需要保存当时可见的快照。250是请求数量，不是保证得到完整250根。

## 3. 实现一个明确初始化和翻转顺序的SAR版本

下面固定初始多头、首根SAR为首根最低价，初始EP为首根最高价。每根先用上一期的状态生成候选线，约束后先判断是否翻转；没有翻转才用当前极值更新EP和AF。这避免在外包日先把当前新高加入EP，再把它误当成“上一段已知极值”用于同一天反转。

```python
def parabolic_sar(high, low, af_step=0.02, af_max=0.20):
    if not 0 < af_step <= af_max <= 1:
        raise ValueError('需要0 < af_step <= af_max <= 1')
    if not high.index.equals(low.index):
        raise ValueError('高低价索引必须一致')
    h = high.to_numpy(dtype=float)
    l = low.to_numpy(dtype=float)
    if len(h) < 2 or not np.isfinite(h).all() or not np.isfinite(l).all():
        raise ValueError('样本不足或包含非有限值')
    if (h <= 0).any() or (l <= 0).any() or (h < l).any():
        raise ValueError('高低价非法')
    sar = np.empty(len(h), dtype=float)
    state_up = np.empty(len(h), dtype=bool)
    up = True
    acceleration = af_step
    extreme = h[0]
    sar[0] = l[0]
    state_up[0] = up
    for i in range(1, len(h)):
        candidate = sar[i - 1] + acceleration * (extreme - sar[i - 1])
        if up:
            candidate = min(candidate, l[i - 1], l[max(i - 2, 0)])
            if l[i] < candidate:
                up = False
                sar[i] = extreme
                extreme = l[i]
                acceleration = af_step
            else:
                sar[i] = candidate
                if h[i] > extreme:
                    extreme = h[i]
                    acceleration = min(acceleration + af_step, af_max)
        else:
            candidate = max(candidate, h[i - 1], h[max(i - 2, 0)])
            if h[i] > candidate:
                up = True
                sar[i] = extreme
                extreme = h[i]
                acceleration = af_step
            else:
                sar[i] = candidate
                if l[i] < extreme:
                    extreme = l[i]
                    acceleration = min(acceleration + af_step, af_max)
        state_up[i] = up
    return pd.DataFrame({'SAR': sar, 'trend_up': state_up}, index=high.index)

computed = parabolic_sar(df['high'], df['low'])
df[['SAR', 'trend_up']] = computed
state = pd.Series('相等', index=df.index, dtype='object')
state.loc[df['close'] > df['SAR']] = '多'
state.loc[df['close'] < df['SAR']] = '空'
df['pos'] = state
print(df[['trade_date', 'close', 'SAR', 'pos', 'trend_up']].tail(8).to_string(index=False))
```

`trend_up`是递推内部状态，`pos`是收盘价相对SAR的描述，两者不要混为同一变量。日内同时跨越多个关键位置的外包日，只有OHLC无法重建先后路径；不同SAR实现对它的处理可能不同，甚至影响当日状态解释。因此这是一个约定清楚的实现版本，不宣称逐点复现所有终端或所有库。

## 4. 分别识别算法翻转与收盘位置变化

```python
df['flip'] = df['trend_up'].ne(df['trend_up'].shift())
confirmed = df.loc[df['flip'] & df.index.to_series().gt(0)]
print(confirmed[['trade_date', 'close', 'SAR', 'trend_up']].tail(5).to_string(index=False))
close_position_changed = df['pos'].ne(df['pos'].shift()) & df.index.to_series().gt(0)
print('收盘相对位置变化:')
print(df.loc[close_position_changed, ['trade_date', 'close', 'SAR', 'pos']].tail(5).to_string(index=False))
```

内部状态从空转多或多转空，与收盘相对线的位置变化是两个可观察事件。相等单独标记，不把它无条件归到空头。使用当前完整高低价得到的翻转，只能在这些价格已经发生后确认；若用日线研究执行策略，还需要给出收盘确认或日内触发的具体时点，不能事后用全日最高最低价假设早已成交。

## 5. 参数及移动停损的含义

| 量 | 本文取值或定义 | 作用与边界 |
| --- | --- | --- |
| `af_step` | 0.02 | 趋势出现新极值时增加AF |
| `af_max` | 0.20 | 限制AF上限，不是最大亏损比例 |
| EP | 当前趋势记录的极值 | 向上看高价，向下看低价 |
| 前两根约束 | 上行取较低低价，下行取较高高价 | 不包含当前根进入约束 |
| 初始方向 | 多头 | 会影响初始点位及早期翻转 |
| `SAR` | 递推点位 | 是研究参考位置，不保证实际成交 |

```python
last = df.iloc[-1]
if bool(last['trend_up']):
    print(f"上行状态，SAR参考位置={last['SAR']:.2f}")
else:
    print(f"下行状态，SAR参考位置={last['SAR']:.2f}")
```

把SAR作为移动停损研究时，还必须区分参考价、触发价和实际成交价。跳空可能越过线，涨跌停与流动性也可能阻止成交；“跌破就按SAR价止损”并不是由这个计算函数保证的。A股单纯现货研究里的下行状态，也不等于自动建立空头仓位。

## 6. 初始化与行情状态的限制

建议至少观察60根可以作为减少开头影响的经验起点，但60根不保证不同初始化已完全收敛。初始多空、EP、等号触发、前两根约束和翻转顺序不同，都可能产生不止“极小误差”，应逐点对照后再比较策略。

增加AF步长或上限会在其他条件相同时使候选线更快向EP移动，但在完整路径上不保证每段都增加相同次数的翻转。横盘时SAR容易反复变向；ADX等趋势过滤可以作为另一套明确规则测试，`ADX < 20`也只是常见经验阈值，不是普遍适用的开关。任何过滤都可能改变样本和执行表现，不能保证减少亏损。

## 7. FAQ

**Q：1. 0.02和0.20必须固定吗？**

**A：** 可以调整，二者分别控制AF增加步长和上限。先固定默认口径有助于比较实现；之后应在独立区间验证参数，不因某一段曲线更漂亮就确定为更优。

**Q：2. SAR与均线停损哪个更好？**

**A：** SAR随趋势极值和AF递推，均线取决于窗口或平滑系数，响应机制不同。哪个更贴近、触发更早或误触更多，都与参数和价格路径有关，不能把“更快锁定利润”当作固定优势。可以在相同执行条件下比较。

**Q：3. 震荡时频繁翻转怎么办？**

**A：** 先检查行情是否符合趋势跟踪的使用假设，再决定是否引入ADX等过滤。20可以作为待检验的阈值候选，但须同时记录过滤后的样本、机会损失和费用，不能把过滤当成避免亏损的保证。

**Q：4. 单股与批量计算需要什么权限？**

**A：** 行情调用需要有效API Key，历史范围、额度以及`klines.batch`、`universes`的访问能力以当前账户与官方说明为准。本地SAR计算使用pandas和NumPy，不依赖TA-Lib；能算单只不等于已具备全池取数权限。

## 8. 小结

一个可复核的SAR实现需要同时交代公式、极值约束、翻转顺序和初始化。把递推状态、收盘相对位置和真实执行分开，才能避免“点位算出来就等于已止损”的误解。本文没有运行行情请求、指标计算或回测，也没有承诺与所有软件完全一致。

## 9. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
