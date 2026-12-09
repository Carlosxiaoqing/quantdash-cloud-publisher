# Python量化均线粘合：五条均线离散度与同日候选筛选

**一句话回答：** 可以将5、10、20、30、60期均线的总体标准差除以它们的均值，再乘100，得到均线离散度。数值小表示这些均线彼此接近，不证明资金正在蓄势，也不证明之后更容易变盘；批量比较还要统一收盘日、预热和价格口径。

## 1. 把图上的“挤在一起”变成一个定义

直接看均线差值会受价格尺度影响，使用标准差与均值的比值可以消除统一正比例缩放的影响。这是针对五条均线取值的变异系数，不是股票收益波动率，也不是市场多空力量的直接测量。

粘合可能伴随横盘，也可能在其他路径中出现；没有后续独立样本，不应断言它已经提高某种突破概率。成交量或后续价格突破可以另行加入规则，但需要单独验证，不能用“放量后再动作”代替研究边界。

## 2. 六只股票、90根复权日线的示例

```bash
pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
symbols = ['600519.SH', '000001.SZ', '600036.SH',
           '000858.SZ', '600900.SH', '300750.SZ']
batch = qd.klines.batch(symbols, period='1d', count=90,
                        adjust='forward', to_dataframe=True)
```

90根为最长60期均线留出一些历史余量，但不是保证每只都返回90根。前复权用于统一跨公司行动的价格尺度；其他明确一致的调整口径也可研究，不能将复权后的价格当成实际成交价。当前股票池或单组样本同样不能代表所有历史证券。

## 3. 明确标准差口径并检查预热

```python
def convergence(close, mas=(5, 10, 20, 30, 60)):
    if not mas or any(not isinstance(m, int) or isinstance(m, bool) or m < 1 for m in mas):
        raise ValueError('均线窗口必须为正整数')
    close = pd.to_numeric(close, errors='raise').astype(float)
    if len(close) < max(mas):
        return None
    if not np.isfinite(close.to_numpy()).all() or close.le(0).any():
        raise ValueError('收盘价必须为有限正数')
    values = np.array([close.rolling(m, min_periods=m).mean().iloc[-1] for m in mas])
    denominator = float(values.mean())
    if not np.isfinite(values).all() or denominator <= 0:
        return None
    return float(values.std(ddof=0) / denominator * 100.0)
```

NumPy默认`ddof=0`，这里显式保留总体标准差定义，避免改用pandas的默认样本标准差后阈值悄悄变化。60根有效收盘已足以计算当前MA60，额外余量是数据管理选择，不能说数学上必须“60加若干根”才有定义。前期NaN也不能直接填零参与离散度。

| 参数 | 示例 | 含义与限制 |
| --- | --- | --- |
| `mas` | 5/10/20/30/60 | 比较五个不同窗口末值 |
| `count` | 90 | 请求量，返回不足要记录 |
| 标准差 | `ddof=0` | 换口径会改变比值 |
| `thr` | 默认1.5%，演示3.0% | 不是通用突破概率阈值 |
| 候选阈值区间 | 1%至3% | 供比较，不是当前最优值 |
| `adjust` | forward | 同一价格尺度，不能混合字段 |

## 4. 按同一个已收盘日组织候选

```python
def ma_squeeze_screen(codes, closed_date, count=90, thr=1.5):
    if thr < 0:
        raise ValueError('阈值不能为负')
    target = pd.Timestamp(closed_date).normalize()
    data = qd.klines.batch(codes, period='1d', count=count,
                           adjust='forward', to_dataframe=True)
    rows, skipped = [], []
    for code in codes:
        frame = data.get(code)
        if frame is None or frame.empty:
            skipped.append((code, '缺项'))
            continue
        frame = frame.copy()
        frame['trade_date'] = pd.to_datetime(frame['trade_date'], errors='raise')
        frame = frame.sort_values('trade_date').reset_index(drop=True)
        if frame['trade_date'].duplicated().any():
            raise ValueError(f'{code}: 日期重复')
        frame = frame.loc[frame['trade_date'].dt.normalize() <= target]
        if frame.empty or frame['trade_date'].iloc[-1].normalize() != target:
            skipped.append((code, '目标日期不匹配'))
            continue
        dispersion = convergence(frame['close'])
        if dispersion is None:
            skipped.append((code, '最长均线预热不足'))
            continue
        rows.append({'symbol': code, 'date': target.date().isoformat(),
                     'dispersion_pct': dispersion, 'squeeze': dispersion <= thr})
    result = pd.DataFrame(rows, columns=['symbol', 'date', 'dispersion_pct', 'squeeze'])
    return result.sort_values('dispersion_pct'), skipped

# 仅展示调用形式，运行前核对真实收盘状态和返回窗口。
ranked, skipped = ma_squeeze_screen(symbols, '2026-12-09', thr=3.0)
print(ranked.round({'dispersion_pct': 2}).to_string(index=False))
print('未纳入:', skipped)
```

比较和筛选使用未四舍五入的数值，只在显示时保留两位。结果包含所有有效证券及`squeeze`标记，不能把排序表整张叫成已满足阈值的名单。目标日不匹配的停牌或缺项记录不会与其他股票的今日价格混排；数据日期连续性仍须按研究需求核实。

一组历史示例报告长江电力`600900.SH`约 **0.52%**、贵州茅台`600519.SH`约 **0.90%**，宁德时代`300750.SZ`约 **6.27%**。它们只表示该组历史条件下的离散程度，本文没有重新取数或测量，不把这些数值当成当前排序。

## 5. 全池分块与相对阈值

```python
pool = qd.quotes.get(universes='CN_Stock', to_dataframe=True)
if pool is None or pool.empty or 'symbol' not in pool:
    raise ValueError('没有可用股票池')
all_codes = pool['symbol'].dropna().drop_duplicates().tolist()
chunks = [all_codes[i:i + 300] for i in range(0, len(all_codes), 300)]
print('池内证券:', len(all_codes), '分块:', len(chunks))
# 对每块调用ma_squeeze_screen，固定同一closed_date，合并完整有效结果和skipped。
```

分块300是本地示例，实际请求范围、并发与缓存要适应账户条件，不能在没有测速记录时承诺批量一定快很多或不超额度。若合并全池有效结果后研究最低5%分位，应记录清单覆盖与跳过项；缺项多时那个分位并不是完整市场分位。

归一化去掉了价格水平的统一比例影响，却不消除波动特征、行业结构或缺失样本差异。使用固定1%至3%阈值或最低5%分位是两种不同规则，都不能根据本期最漂亮的结果反复调整后再称作独立检验。量能萎缩条件也可能减少样本、遗漏机会，不自动提高候选质量。

## 6. FAQ

**Q：1. 为什么用标准差除以均值？**

**A：** 它将五条均线的绝对差异转成相对尺度，同一组价格统一乘一个正数时比值不变。这样便于跨价格水平比较，但并没有把不同证券的风险和收益分布标准化。

**Q：2. 粘合后是否更可能马上突破？**

**A：** 不能从一个低离散值直接推出概率结论，也可能继续横盘。要研究后续突破，应先固定方向、时间、成交量和执行定义，再进行样本外检验，不能把粘合本身当成确认。

**Q：3. 全池扫描会慢或超额度吗？**

**A：** 取决于证券数、请求规模、网络、缓存和账户条件。可以分块并记录缺项与耗时，但本例未执行全池测速，也不承诺固定批量大小适用于所有权限。

**Q：4. 小批量和全市场的权限相同吗？**

**A：** 调用需要有效API Key，标的池、历史和额度以当前账户及官方说明为准。本地离散度计算依赖pandas和NumPy，数据访问能力需要单独确认。

## 7. 小结

均线粘合可以被定义为五个均线末值的相对离散度。保留`ddof`、窗口、同日比较和缺项，再讨论固定阈值或分位数，才是一套可复核的筛选流程。本文未运行行情请求、候选筛选或收益回测。

## 8. 参考

- [QuantDash Python SDK文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
