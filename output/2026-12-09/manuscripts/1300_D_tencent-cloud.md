# DMA平行线差怎样计算：10/50/10参数、零轴和交叉分开判断

**一句话回答：** DMA是短期简单均线减长期简单均线，AMA是该差值的m期简单均线；用10/50/10示例计算时，应区分DMA/AMA交叉与DMA零轴交叉，等待完整预热并检查两根有效值，不能把差值直接称为价格加速度或交易收益。

## 1. 均线差描述的是位置关系

一条均线很难同时表达短期价格相对长期平均的位置。DMA把两条简单均线相减，差值为正表示短期均值高于长期均值，负值则相反；AMA再把这个差值平滑，作为另一种比较基准。

公式为 `DMA = SMA(close, short) - SMA(close, long)`，`AMA = SMA(DMA, m)`。它是均线差和信号线，不是物理意义上的速度或加速度。差值扩大也要结合正负方向理解，不能笼统写成趋势一定增强。

本文用250根前复权日线展示指标，五只股票各120根用于批量交叉观察，没有进行取数或实际筛选，也没有计算策略收益。

## 2. 取回数据并显式处理缺失价格

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def prepare(frame):
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("日线为空或必要字段缺失")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("交易日重复")
    close = pd.to_numeric(k["close"], errors="coerce")
    k["close"] = close.where(np.isfinite(close) & (close > 0))
    return k


qd = QuantDash()
df = prepare(qd.klines.get("600519.SH", period="1d", count=250,
                            adjust="forward", to_dataframe=True))
```

无效价格保留NaN，不自动复制上一根来制造交易。日期应使用统一的可排序格式；若输入格式混杂，先按文档解析。复权可以减轻除权事件造成的价格断点，但仍需保存实际数据版本，不能忽略后续修订。

## 3. 完整实现两级简单均线

```python
def dma(close: pd.Series, short: int = 10, long: int = 50, m: int = 10):
    values = [short, long, m]
    if any(not isinstance(v, int) or isinstance(v, bool) or v < 1 for v in values):
        raise ValueError("窗口必须为正整数")
    if short >= long:
        raise ValueError("本例要求短周期小于长周期")
    difference = (close.rolling(short, min_periods=short).mean()
                  - close.rolling(long, min_periods=long).mean())
    average = difference.rolling(m, min_periods=m).mean()
    return difference, average


df["DMA"], df["AMA"] = dma(df["close"], short=10, long=50, m=10)
print(df[["trade_date", "close", "DMA", "AMA"]].tail(5).to_string(index=False))
```

| 参数/字段 | 本例值或定义 | 需要统一的条件 |
| --- | --- | --- |
| short | 10 | 短期SMA窗口 |
| long | 50 | 长期SMA窗口 |
| m | 10 | DMA再平滑的窗口 |
| DMA | 短均值减长均值 | 与价格有相同量纲 |
| AMA | DMA的m期简单均值 | 此处不是KAMA等自适应均线 |

10/50/10是这里的常见示例，不声称所有软件的所有版本都采用这一默认。跨软件比较，还需一致的均线类型、初始窗口、缺失处理和复权方式。改为5/20/5会改变响应速度，不是仅换一个显示名称。

无缺失时，DMA在第50根首次有效，AMA在第 `50+10-1=59`根首次有效；比较连续两根DMA/AMA交叉最早需要60根。请求120或250根有利于留下观察空间，但中途缺失会重新使窗口无效，不能只检查总行数。

## 4. 将信号线交叉和零轴交叉分别记录

```python
def signal_flags(k):
    d, a = k["DMA"], k["AMA"]
    both = d.notna() & a.notna()
    pair = both & both.shift(1, fill_value=False)
    golden = pair & d.shift(1).le(a.shift(1)) & d.gt(a)
    dead = pair & d.shift(1).ge(a.shift(1)) & d.lt(a)
    d_pair = d.notna() & d.shift(1).notna()
    zero_up = d_pair & d.shift(1).le(0) & d.gt(0)
    zero_down = d_pair & d.shift(1).ge(0) & d.lt(0)
    return golden, dead, zero_up, zero_down


df["golden"], df["dead"], df["zero_up"], df["zero_down"] = signal_flags(df)
if len(df) >= 2:
    latest = df.iloc[-1]
    print("DMA/AMA交叉", bool(latest.golden), bool(latest.dead))
    print("DMA零轴交叉", bool(latest.zero_up), bool(latest.zero_down))
    if pd.isna(latest.DMA):
        position = "未就绪"
    elif latest.DMA > 0:
        position = "短均值高于长均值"
    elif latest.DMA < 0:
        position = "短均值低于长均值"
    else:
        position = "两均值相等"
    print("均值位置", position)
```

DMA在零轴之下也可能上穿AMA，表示差值相对它自己的平滑值发生变化，不等于已经位于零轴之上。反过来，DMA为正也可能下穿AMA。因此，两类条件可以组合研究，但不能在解释中互相替代。

这里把相等纳入前一根边界，当前根必须严格超过另一侧。NaN不被映射为空头，DMA恰好为零也单列。收盘才形成的信号若用于交易，应安排在之后的可执行时点，本文不创建订单。

## 5. 五标的120根日线批量观察

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(codes, period="1d", count=120,
                       adjust="forward", to_dataframe=True)
hits, missing = [], []
for symbol in codes:
    try:
        k = prepare(data.get(symbol))
        k["DMA"], k["AMA"] = dma(k["close"])
        if len(k) < 2 or k[["DMA", "AMA"]].tail(2).isna().any().any():
            missing.append((symbol, "有效预热窗口不足"))
            continue
        golden, _, _, _ = signal_flags(k)
        if golden.iloc[-1]:
            hits.append((symbol, k["trade_date"].iloc[-1]))
    except (ValueError, TypeError, KeyError):
        missing.append((symbol, "返回缺失或结构异常"))
print("各标的末根DMA金叉", hits)
print("未完成观察", missing)
```

返回末根不保证属于今天，也不保证不同股票末根日期一致，输出保留日期以便检查。这里仅演示五只股票，不宣称已经跑过全市场。扩大规模时还要核查整池范围、批量完整性与访问频率。

## 6. 解释与参数的限制

DMA是价格差，同样的数值在不同价格尺度的股票上不必有相同意义。若要做跨证券排序，应先明确是否需要归一化，并重新验证定义，不能将绝对差值直接称为可比强度。

SMA带来滞后，横盘中仍可能反复交叉。ADX等趋势过滤只是可研究的附加条件，不保证消除假信号；参数越多，也越需要防止样本内挑选。均线差变化不是对未来收益的确定预测。

## 7. 常见问题 FAQ

**Q：1. DMA与MACD的主要区别是什么？**

**A：** 本文DMA使用简单均线差及其简单均线AMA，MACD常用EMA差和DEA。灵敏度与具体参数、初始化有关，不能仅凭指标名称断言哪一个必然更快或更好。

**Q：2. 怎样看待10/50/10和5/20/5？**

**A：** 它们是不同窗口组合，短组合通常响应更快，也可能增加波动与交叉。先固定定义和样本，比较成本及样本外表现，不应只选择历史最好看的参数。

**Q：3. 为什么开头会有很多NaN？**

**A：** 两级滚动窗口需要预热，默认情况下59根才首次产生AMA，60根才可比较一次完整交叉。缺失数据也会使窗口失效，不要补成零后继续发信号。

**Q：4. 单只和批量取数是否有固定免费权限？**

**A：** 本地rolling计算不请求服务，实际取数的市场、数量和频次依据账号权限及官方当前说明。这里没有核验套餐，不作免费范围承诺。

## 8. 小结

DMA应拆成均值位置、相对信号线变化和零轴变化三个层次理解。明确预热、相等与缺失的处理，再讨论参数和趋势，才能让一段很短的公式变成可核对的指标实现。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
