# 纯pandas计算六类技术指标：公式、初始化与完整批量代码

**一句话回答：** MA、MACD、RSI、布林带、ATR和成交量比率可以用pandas的滚动与指数运算实现，不必为了这些公式额外调用TA-Lib。但一致的公式不等于所有软件默认参数都一致，数据顺序、初始化和预热窗口同样决定结果。

## 1. 准备价格与成交量

TA-Lib的安装方式取决于平台、包版本和二进制分发情况，不能一概说每个系统都必须手动编译。这里选择纯pandas，是为了把公式与边界展开；实际仍依赖quantdash、pandas与numpy，并非“零依赖”。API Key由QUANTDASH_API_KEY读取。

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

df = qd.klines.get("600519.SH", period="1d", count=200,
                    adjust="forward", to_dataframe=True)

df = df.sort_values("trade_date").reset_index(drop=True)
if len(df) < 60:
    raise ValueError("历史不足60根，不能比较完整MA60状态")
print(f"共 {len(df)} 根 K 线")
print(df[["close", "high", "low", "volume"]].tail(5))
```

先排序日期、检查非空与所需列，再进行滚动。200根是本次请求设置，不是所有指标都已达到相同收敛精度的保证；上市时间短、缺失或停牌也可能缩短有效样本。前复权有助减少机械除权跳变，但复权锚点和数据版本仍应保存。

## 2. MA：窗口均值与交叉

MA_N(t)是包括当前bar的最近N个收盘的算术平均。下例计算5、10、20、60四个窗口，并观察最新状态是否依次排列；预热未满时均值为空，不应按假0值建立趋势。

```python
df["ma5"]= df["close"].rolling(5).mean()
df["ma10"] = df["close"].rolling(10).mean()
df["ma20"] = df["close"].rolling(20).mean()
df["ma60"] = df["close"].rolling(60).mean()

# 判断均线多头排列
latest = df.iloc[-1]
is_bullish = latest["ma5"] > latest["ma10"] > latest["ma20"] > latest["ma60"]
print(f"均线多头排列: {is_bullish}")
print(f"MA5={latest['ma5']:.2f}  MA10={latest['ma10']:.2f}  "
      f"MA20={latest['ma20']:.2f}  MA60={latest['ma60']:.2f}")
```

交叉需要同时比较当前与上一bar，不能仅看快线高于慢线就说今天刚发生金叉：

```python
df["golden_cross"]= (df["ma5"] > df["ma20"]) & (df["ma5"].shift(1) <= df["ma20"].shift(1))
df["death_cross"] = (df["ma5"] < df["ma20"]) & (df["ma5"].shift(1) >= df["ma20"].shift(1))

recent_golden = df[df["golden_cross"]].tail(3)
recent_death = df[df["death_cross"]].tail(3)
print(f"\n最近 3 次金叉: {recent_golden['trade_date'].tolist()}")
print(f"最近 3 次死叉: {recent_death['trade_date'].tolist()}")
```

日期字段采用trade_date，不依赖未确认的datetime列。材料中的状态与交叉分别保留：多头排列是某时点关系，金叉/死叉则是关系改变事件，二者不能交换。若用收盘生成交易信号，还需在之后可执行的时点成交，而不是把事件与收益同日倒置。

## 3. MACD：递推均线与柱体倍数

定义EMA12和EMA26，DIF=EMA12-EMA26，DEA是DIF的9期EMA，柱体按本例采用2×(DIF-DEA)。这个倍数会随实现约定不同，比较时先统一。

```python
ema12 = df["close"].ewm(span=12, adjust=False).mean()
ema26 = df["close"].ewm(span=26, adjust=False).mean()

df["dif"] = ema12 - ema26
df["dea"] = df["dif"].ewm(span=9, adjust=False).mean()
df["macd"] = (df["dif"] - df["dea"]) * 2

latest = df.iloc[-1]
print(f"DIF={latest['dif']:.3f}  DEA={latest['dea']:.3f}  MACD={latest['macd']:.3f}")

# MACD 金叉：DIF 从下穿上 DEA
df["macd_golden"] = (df["dif"] > df["dea"]) & (df["dif"].shift(1) <= df["dea"].shift(1))
```

ewm(span=N, adjust=False)采用递推形式，但初始值默认取法未必与行情软件一样。不能由adjust=False就宣称“保证一致”；还要检查样本起点、种子和预热长度。DIF上穿DEA只是一个定义明确的事件，不附带收益保证。

## 4. RSI：上涨与下跌幅的平滑比例

令U为正向价差、D为负向价差的绝对值，先平滑avgU、avgD，RSI=100×avgU/(avgU+avgD)，等价于100-100/(1+RS)。这里使用alpha=1/period的递推平滑，展示6期与14期。

```python
def calc_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

df["rsi6"] = calc_rsi(df["close"], 6)
df["rsi14"] = calc_rsi(df["close"], 14)

latest = df.iloc[-1]
print(f"RSI6={latest['rsi6']:.1f}  RSI14={latest['rsi14']:.1f}")

if latest["rsi6"] > 80:
    print("RSI6 超买区域")
elif latest["rsi6"] < 20:
    print("RSI6 超卖区域")
else:
    print("RSI6 正常区域")
```

示例80/20分组只是描述RSI6位置，不是自动买卖建议。没有下跌而有上涨时，极限趋于100；涨跌均为零时比值无定义，pandas可能保留NaN，应先定义平坦段处理而不是当0。递推初值与常见先用SMA种子的Wilder实现也可能不同，不能在没有对账时宣称逐点相同。

## 5. 布林带：均值、标准差与位置

中轨取MA20，上下轨分别为中轨加减2倍标准差。pandas默认rolling.std使用样本标准差ddof=1；若另一个软件用ddof=0，两者本就不同，比较之前必须写清这一参数。

```python
period = 20
df["boll_mid"] = df["close"].rolling(period).mean()
df["boll_std"] = df["close"].rolling(period).std()
df["boll_upper"] = df["boll_mid"] + 2 * df["boll_std"]
df["boll_lower"] = df["boll_mid"] - 2 * df["boll_std"]

latest = df.iloc[-1]
print(f"上轨={latest['boll_upper']:.2f}  "
      f"中轨={latest['boll_mid']:.2f}  "
      f"下轨={latest['boll_lower']:.2f}")
print(f"当前价={latest['close']:.2f}")

# 布林带宽度（衡量波动率）
df["boll_width"] = (df["boll_upper"] - df["boll_lower"]) / df["boll_mid"].where(df["boll_mid"] != 0)
print(f"布林带宽度={df['boll_width'].iloc[-1]:.4f}")

# 价格在布林带中的位置（0=下轨，1=上轨）
df["boll_pct"] = (df["close"] - df["boll_lower"]) / (df["boll_upper"] - df["boll_lower"]).where(lambda x: x != 0)
print(f"%B={df['boll_pct'].iloc[-1]:.2f}")
```

带宽=(上轨-下轨)/中轨，%B=(close-下轨)/(上轨-下轨)。%B不是概率，可以小于0或大于1，表示价格越出轨道；区间宽度为零时比例无定义。这里用新列的最新值直接读取，避免提前缓存latest行后再新增字段导致KeyError。

波动带扩张或收窄只描述该样本的价格离散程度，不证明下一步趋势方向。若数据含未完成bar，当前均值和标准差也会继续变化；回测中应保留形成信号的真实时间。

## 6. ATR：真实波幅的平滑口径

TR取当日高低差、最高相对昨收绝对差、最低相对昨收绝对差三者最大值。ATR用于量化波幅，本例采用14期简单均值，不是所有平台默认的Wilder递推ATR。

```python
df["prev_close"]= df["close"].shift(1)
df["tr"] = pd.concat([
    df["high"] - df["low"],
    (df["high"] - df["prev_close"]).abs(),
    (df["low"] - df["prev_close"]).abs()
], axis=1).max(axis=1)

df["atr14"] = df["tr"].rolling(14).mean()

latest = df.iloc[-1]
print(f"ATR14={latest['atr14']:.2f}")
print(f"占股价比例={latest['atr14']/latest['close']*100:.2f}%")

# 用 ATR 设置止损
stop_loss = latest["close"] - 2 * latest["atr14"]
print(f"研究阈值（2倍ATR）: {stop_loss:.2f}")
```

close减2倍ATR在这里仅是研究阈值，不是适合任何个人或证券的止损建议。ATR单位与价格相同；除以close可以得到相对波幅，但价格须有效且非零。首行没有昨收时TR退化为可用高低差，应了解这一初始化约定。

## 7. 成交量比率：先说明均量是否含当前

这里的量比为当前成交量除以包含当前bar的5期平均量；另存10期均量供对照。这与“当前量除以前5日均量”不同，后者必须把均量滞后，不应只改文字。

```python
df["vol_ma5"]= df["volume"].rolling(5).mean()
df["vol_ma10"] = df["volume"].rolling(10).mean()
df["vol_ratio"] = df["volume"] / df["vol_ma5"].where(df["vol_ma5"] > 0)

latest = df.iloc[-1]
print(f"今日量比（vs 5日均量）: {latest['vol_ratio']:.2f}")

if latest["vol_ratio"] > 3:
    print("极端放量")
elif latest["vol_ratio"] > 2:
    print("明显放量")
elif latest["vol_ratio"] > 1.5:
    print("温和放量")
elif latest["vol_ratio"] < 0.5:
    print("明显缩量")
else:
    print("量能正常")
```

3、2、1.5和0.5只是示例分类阈值。均量为零时不计算比率，盘中尚未完成的日成交量也不能直接当成完整日与过往整日比较。停复牌、股本变化及成交量单位都会影响观察，不由放量直接推断净资金方向。

## 8. 完整整合函数

将同一套定义封装到一处，便于代码复用和逐列对账。函数显式排序、检查必要字段，并补齐布林带宽度/%B，让单项与整合结果对应：

```python
def calc_all_indicators(df):
    """传入含 OHLCV 的 DataFrame，返回附带所有指标的 DataFrame"""
    required = {"trade_date", "close", "high", "low", "volume"}
    if not required.issubset(df.columns):
        raise ValueError("指标输入缺字段")
    d = df.sort_values("trade_date").reset_index(drop=True).copy()

    # MA
    for n in [5, 10, 20, 60]:
        d[f"ma{n}"] = d["close"].rolling(n).mean()

    # MACD
    ema12 = d["close"].ewm(span=12, adjust=False).mean()
    ema26 = d["close"].ewm(span=26, adjust=False).mean()
    d["dif"] = ema12 - ema26
    d["dea"] = d["dif"].ewm(span=9, adjust=False).mean()
    d["macd"] = (d["dif"] - d["dea"]) * 2

    # RSI
    delta = d["close"].diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    for period in [6, 14]:
        ag = gain.ewm(alpha=1/period, adjust=False).mean()
        al = loss.ewm(alpha=1/period, adjust=False).mean()
        d[f"rsi{period}"] = 100 - 100 / (1 + ag / al)

    # 布林带
    d["boll_mid"] = d["close"].rolling(20).mean()
    std = d["close"].rolling(20).std()
    d["boll_upper"] = d["boll_mid"] + 2 * std
    d["boll_lower"] = d["boll_mid"] - 2 * std
    width = d["boll_upper"] - d["boll_lower"]
    d["boll_width"] = width / d["boll_mid"].where(d["boll_mid"] != 0)
    d["boll_pct"] = (d["close"] - d["boll_lower"]) / width.where(width != 0)

    # ATR
    prev_c = d["close"].shift(1)
    tr = pd.concat([
        d["high"] - d["low"],
        (d["high"] - prev_c).abs(),
        (d["low"] - prev_c).abs()
    ], axis=1).max(axis=1)
    d["atr14"] = tr.rolling(14).mean()

    # 量比
    d["vol_ratio"] = d["volume"] / d["volume"].rolling(5).mean().where(lambda x: x > 0)

    return d
```

调用时使用同一数据源、样本长度和复权设置；不要把之前别的窗口结果当作这次输出。

```python
df = qd.klines.get("600519.SH", period="1d", count=200,
                    adjust="forward", to_dataframe=True)
df = calc_all_indicators(df)

latest = df.iloc[-1]
print(f"MA5={latest['ma5']:.2f}  RSI14={latest['rsi14']:.1f}  "
      f"MACD={latest['macd']:.3f}  ATR={latest['atr14']:.2f}  "
      f"量比={latest['vol_ratio']:.2f}")
```

保留中间列便于定位差异：先看输入价格，再看EMA或TR，再看最终值。若只比较最终一行却不保留起点，无法判断是数据、初始化还是公式的不同。

## 9. 多证券批量计算

```python
symbols = ["600519.SH", "000001.SZ", "300750.SZ",
           "601318.SH", "002594.SZ", "000858.SZ"]

dfs = qd.klines.batch(symbols, period="1d", count=200,
                       adjust="forward", to_dataframe=True)

summary = []
for sym, kdf in dfs.items():
    if len(kdf) < 60:
        print(f"{sym}: 历史不足60根，跳过完整状态比较")
        continue
    kdf = calc_all_indicators(kdf)
    latest = kdf.iloc[-1]
    summary.append({
        "代码": sym,
        "收盘价": round(latest["close"], 2),
        "RSI14": round(latest["rsi14"], 1),
        "MACD": round(latest["macd"], 3),
        "量比": round(latest["vol_ratio"], 2),
        "均线状态": "多头" if latest["ma5"] > latest["ma10"] > latest["ma20"] else "非多头",
    })

print(pd.DataFrame(summary).to_string(index=False))
```

batch按代码返回表格，空返回单独跳过并应记录原因。这里选择六只证券、200根日线作为教学规模，不声称几秒完成，也未执行新取数。字段缺失或历史不足时，不能用“非多头”替代“数据不可判定”；正式报告应保存缺项状态。

## 10. 与行情软件不一致时的核对顺序

先对齐证券、复权方式、日期起止和当前bar是否完整；再检查EMA种子、RSI平滑、标准差ddof、ATR是SMA还是递推，以及MACD柱体是否乘2。增加历史长度通常能减轻部分初始化差异，却不能保证所有定义差异自动消失。

没有新运行记录时，不写“已经与某软件逐行一致”。有效核验应保存同一输入、参数和误差定义，分别比较预热段与稳定段；零方差、缺失和极端值也应纳入边界样本。

| 指标 | 本例核心定义 | 主要边界 |
| --- | --- | --- |
| MA | rolling均值 | 窗口长度与当前bar |
| MACD | 两EMA差与9期DEA | 递推种子、柱体倍数 |
| RSI | 涨跌分别平滑 | 平滑种子、无涨跌段 |
| 布林带 | MA20±2×样本标准差 | ddof、零带宽、%B可越界 |
| ATR | TR的14期简单均值 | 与Wilder口径不同 |
| 量比 | 当前量/含当前5期均量 | 零量、盘中不完整、停牌 |

## 11. 小结

纯pandas可以完整表达六类指标，也把实现选择显露出来。指标计算正确、与别的软件同口径、交易策略有效是不同问题；先固定数据和公式，再讨论如何使用这些结果。

## 12. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
