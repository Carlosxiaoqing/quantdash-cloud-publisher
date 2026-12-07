# Python 实现 EMV：从中价移动、量纲到零轴筛选

**一句话回答：** EMV 用相邻两日中价变化和当日振幅、成交量组合描述量价关系；用 QuantDash 的同口径日线配合 pandas 可计算14日 EMV 和9日信号线，但必须先处理零成交、零振幅及样本预热，不能把指标正负当作资金意图或收益保证。

## 1. “移动得轻松”是一种量价描述

两个交易日涨幅相近，成交量和日内振幅却可能不同。EMV（Ease of Movement，简易波动指标）将价格中点的移动与量价“阻力”结合，试图从另一个角度描述这种差异。所谓轻松上涨，是对指标构造的解释，并不能据此确认有人吸筹、出货或未来一定上涨。

与单看收盘涨跌不同，EMV 需要最高价、最低价、成交量和前一日中价。跨除权事件时，价格口径变化会引入不属于真实趋势的跳跃，因此示例统一取前复权 OHLC。复权不会自动解决坏值、停牌或成交量单位差异，这些仍须检查。

本文保留250根单标的日线、14日平滑、9日信号线及五只股票60根批量计算的完整流程，没有执行行情请求或报告实测筛选结果。

## 2. 明确公式和单位再写代码

对第 t 根日线定义：

- 中价 `mid_t = (high_t + low_t) / 2`。
- 移动距离 `distance_t = mid_t - mid_(t-1)`。
- 阻力项 `box_t = (volume_t / vol_scale) / (high_t - low_t)`。
- 单期值 `raw_t = distance_t / box_t`，等价于 `distance_t × range_t × vol_scale / volume_t`。
- `EMV_t = raw_t` 的14期简单均值；信号线为 EMV 的9期简单均值。

| 参数或信号 | 本例设置 | 解释与限制 |
| --- | --- | --- |
| `n` | 14 | 对单期 EMV 平滑，不能跳过预热 |
| `vol_scale` | `1e5` | 正缩放常数，改变幅度，不改变有效值的符号 |
| 信号线 | 9 | 平滑后的 EMV 再作均线 |
| `EMV > 0` | 正值区域 | 平滑量价指标偏向上行，不是独立买入条件 |
| `EMV < 0` | 负值区域 | 中价移动综合偏负，不足以单独证明滞涨 |
| 零轴上穿 | 前值≤0、当前>0 | 一个状态变化提示，需要其他验证 |

提供的 A 股材料将 `volume` 标为手。实际使用必须核对当前接口、市场和证券类型的单位；不能将这个约定外推到所有市场。若改用股而仍取同一个 `vol_scale`，数值量级会改变，不可直接拿绝对阈值跨源比较。EMV 不是无量纲百分比。

## 3. 获取并校验250根前复权日线

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def prepare(frame):
    required = {"trade_date", "high", "low", "close", "volume"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("日线为空或必要字段缺失")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("不能含重复日期")
    for c in ["high", "low", "close", "volume"]:
        k[c] = pd.to_numeric(k[c], errors="coerce")
    if (k["high"] < k["low"]).any() or (k["volume"] < 0).any():
        raise ValueError("负成交量或高低价倒置")
    return k


af = QuantDash()
df = prepare(af.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
))
```

代码没有把无法解析的数值替换成零；后续将其标为无效观察。日期排序假定接口给出一致的可排序格式。真实环境若返回混合时间戳格式，应先按明确格式解析。不要对停牌缺口补出一根看似正常交易的日线。

## 4. 安全计算 EMV 与9期均线

```python
def emv(k: pd.DataFrame, n: int = 14, vol_scale: float = 1e5):
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("n必须为正整数")
    if not np.isfinite(vol_scale) or vol_scale <= 0:
        raise ValueError("vol_scale必须为有限正数")
    high, low, volume = k["high"], k["low"], k["volume"]
    mid = (high + low) / 2
    span = high - low
    distance = mid - mid.shift(1)
    valid = (np.isfinite(high) & np.isfinite(low) & np.isfinite(volume)
             & np.isfinite(distance) & (high > 0) & (low > 0)
             & (span > 0) & (volume > 0))
    # 等价公式避开先除振幅再反除；无效值仍保留NaN而非伪造0
    raw = (distance * span * vol_scale / volume.where(volume > 0)).where(valid)
    raw = raw.replace([np.inf, -np.inf], np.nan)
    return raw.rolling(n, min_periods=n).mean()


df["EMV"] = emv(df, n=14, vol_scale=1e5)
df["EMV_ma"] = df["EMV"].rolling(9, min_periods=9).mean()
print(df[["trade_date", "close", "EMV", "EMV_ma"]].tail(5).to_string(index=False))
```

无缺失情况下，第一个单期值从第二根日线开始出现，14期 EMV 最早需要15根价格，叠加9期均线最早需要23根。建议请求至少40根，为预热和缺失留余地；250根便于观察更长趋势。零振幅或零量日会使相关窗口无效，后续必须等待一个完整有效窗口，不能直接把 NaN 当成零轴附近的指标。

即使代数形式在 `high==low` 时看起来可得零，也不应掩盖没有有效日内振幅的情形。这里显式置为 NaN，与正常交易产生的“中价恰好不动”区分开。

## 5. 零轴交叉与20期观察窗口

```python
if len(df) >= 2:
    prev, cur = df["EMV"].iloc[-2], df["EMV"].iloc[-1]
    if pd.notna(prev) and pd.notna(cur):
        if prev <= 0 < cur:
            print("EMV上穿零轴：记录偏强状态变化")
        elif prev >= 0 > cur:
            print("EMV下穿零轴：记录偏弱状态变化")

window = 20
recent = df.tail(window)
if len(recent) == window and recent[["close", "EMV"]].notna().all().all():
    price_high = recent["close"].iloc[-1] >= recent["close"].max()
    emv_high = recent["EMV"].iloc[-1] >= recent["EMV"].max()
    if price_high and not emv_high:
        print("观察提示：价格达20期高点，EMV未同步达20期高点")
```

这段“价格新高但指标未新高”的比较是窗口扫描，不等于已经确认的顶背离，也不能直接解释为放量出货。严格的背离分析还需要定义相邻峰值、峰之间的距离和确认条件。若用于回测，当前收盘才可知的信号只能安排在之后的可执行时点，不能反填到当天开盘。

## 6. 批量观察五只股票的正值状态

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = af.klines.batch(
    codes, period="1d", count=60,
    adjust="forward", to_dataframe=True,
)
hits, skipped = [], []
for symbol in codes:
    try:
        raw = data.get(symbol)
        k = prepare(raw)
        values = emv(k, n=14, vol_scale=1e5)
        if len(values) == 0 or pd.isna(values.iloc[-1]):
            skipped.append((symbol, "末值未通过预热或有效性检查"))
            continue
        value = float(values.iloc[-1])
        if value > 0:
            hits.append((symbol, round(value, 2)))
    except (ValueError, TypeError, KeyError):
        skipped.append((symbol, "该标的数据缺失或结构异常"))
print("EMV>0候选", hits)
print("跳过原因", skipped)
```

这里是五标的批量调用，不把它称为已经完成全市场筛选。需要扩展时，先获得适当的标的集合，再按实际权限、限频和返回完整性分批执行。不要仅遍历成功返回的字典而默默遗漏缺失标的；更不要在错误输出里打印完整鉴权请求。

## 7. 常见问题 FAQ

**Q：1. EMV 与 OBV 有什么差别？**

**A：** OBV 根据收盘相对前一日的方向累积成交量；EMV 组合中价移动、日内振幅与成交量。它们描述的维度不同，都不直接观测资金身份或净流入，不能将指标值当成真实资金流证据。

**Q：2. 为什么 EMV 幅度有时很不稳定？**

**A：** 成交量很小、振幅变化较大或单位不一致都可能放大量价比。先查坏值和量纲，再看平滑后的相对趋势，不宜用未经校准的绝对阈值比较不同品种。

**Q：3. vol_scale 应该怎样设置？**

**A：** `1e5` 是便于观察的示例。只要是固定正数，便只改变有效值的幅度，不改变零轴穿越；一旦改变单位或尺度，就应在同一规则下重算整段，不要分段任意调到想要的数值。

**Q：4. 单只或批量计算是否有固定免费额度？**

**A：** 此处不承诺免费配额或套餐门槛。请核对当前账户对历史日线、批量请求和市场范围的实际权限，权限不足时记录错误，不改数据口径来伪装计算成功。

## 8. 小结

一份可信的 EMV 实现不只是公式短，还要能说明每个参数、单位和缺失值怎样处理。统一价格口径、保留预热 NaN、明确筛选只是观察条件，才能让后续图表和回测有可核对的基础。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
