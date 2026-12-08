# 用 pandas 计算 BBI：四均线合成、预热与真实穿越判断

**一句话回答：** BBI是3、6、12、24期简单均线的等权平均，用同口径日线即可计算；判断收盘位于BBI上方、下方或相等之前，应先排除尚未预热的NaN，穿越则必须比较连续两根有效观察，不能把首次有效值误记为信号。

## 1. 四条均线为何要合成一条线

同时观察多条均线，会面临不同周期给出不同描述的情况。BBI（Bull and Bear Index，多空指标）把几条均线合成一个参考值，减少图表上需要比较的线条数量。这里的“多头、空头”只是价格相对指标的位置，不是一个已经验证有效的交易建议。

它的公式很简单：`BBI = (MA3 + MA6 + MA12 + MA24) / 4`。计算不依赖TA-Lib，用pandas的rolling就能完成。价格跨越除权事件时，未复权序列可能出现并非普通市场涨跌造成的断点，因此示例统一使用前复权日线，并保留实际数据版本的概念。

本文展示250根单股日线、默认四周期、穿越提取和五只股票60根日线的批量观察，没有联网运行或提供实测行情结果。

## 2. 获取并检查日线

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
        raise ValueError("日线为空或缺少交易日期、收盘价")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("存在重复交易日期")
    k["close"] = pd.to_numeric(k["close"], errors="coerce")
    bad = ~np.isfinite(k["close"]) | (k["close"] <= 0)
    k.loc[bad, "close"] = np.nan
    return k


qd = QuantDash()
df = prepare(qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
))
```

日期排序要求输入采用统一、可排序的格式；混合格式需先按契约解析。无效价格保留为缺失，不用上一根价格填补虚构观察。前复权也不意味着历史序列不会随着后续事件或修订变化，严谨复现仍需保存数据快照。

## 3. 计算BBI并保留未知与相等状态

```python
def bbi(close: pd.Series, windows=(3, 6, 12, 24)) -> pd.Series:
    if not windows or any(not isinstance(w, int) or isinstance(w, bool) or w < 1 for w in windows):
        raise ValueError("均线周期必须为正整数")
    averages = [close.rolling(w, min_periods=w).mean() for w in windows]
    return sum(averages) / len(averages)


df["BBI"] = bbi(df["close"])
df["pos"] = "未就绪"
valid = df[["close", "BBI"]].notna().all(axis=1)
difference = df["close"] - df["BBI"]
df.loc[valid & difference.gt(0), "pos"] = "上方"
df.loc[valid & difference.lt(0), "pos"] = "下方"
df.loc[valid & difference.eq(0), "pos"] = "相等"
print(df[["trade_date", "close", "BBI", "pos"]].tail(5).to_string(index=False))
```

直接把 `close > BBI` 的False映射成空头，会把NaN预热期和价格恰好相等都归到空头。四状态写法让这些情况保持清楚，不把“还算不出指标”包装成市场方向。

| 参数或字段 | 本例值/定义 | 使用限制 |
| --- | --- | --- |
| `windows` | `(3,6,12,24)` | 默认四条简单均线 |
| `BBI` | 四条均线等权平均 | 不是四种独立证据的投票 |
| 收盘大于BBI | 价格在参考线上方 | 可描述偏多位置，不保证后续上涨 |
| 收盘小于BBI | 价格在参考线下方 | 可描述偏弱位置，不等同于做空信号 |
| 收盘相等 | 差值为0 | 单独保留，避免混入方向 |
| 预热不足 | NaN | 不参与信号或筛选 |

最长周期为24，在无缺失情况下第24根观察首次有完整BBI；穿越判断还需要前一根有效值，因此最早要25根。请求不少于30根只是留有余量，并不能保证中间缺失之后指标仍然有效。

## 4. 只比较两根有效值来判断穿越

```python
pair_valid = valid & valid.shift(1, fill_value=False)
previous = difference.shift(1)
df["cross_up"] = pair_valid & previous.le(0) & difference.gt(0)
df["cross_down"] = pair_valid & previous.ge(0) & difference.lt(0)
signals = df.loc[df["cross_up"] | df["cross_down"],
                 ["trade_date", "close", "BBI", "pos", "cross_up", "cross_down"]]
print(signals.tail(5).to_string(index=False))
```

本例把“上一根等于或低于、这一根高于”定义为上穿，下穿对称处理。若研究采用连续两根严格异号的定义，也应显式写出来，不要让相等状态的处理隐藏在字符串比较里。单纯检查 `pos.ne(pos.shift())` 会把未就绪到有效的变化也记录为事件。

收盘才知道的穿越，不能回填到同一天开盘交易。这里仅输出观察信号，没有回测、订单或收益曲线。若要研究交易效果，还要独立处理执行时点、费用和不可成交条件。

## 5. 批量观察五只股票是否位于线上方

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(
    codes, period="1d", count=60,
    adjust="forward", to_dataframe=True,
)
bull, skipped = [], []
for symbol in codes:
    try:
        k = prepare(data.get(symbol))
        line = bbi(k["close"])
        if len(line) == 0 or pd.isna(line.iloc[-1]) or pd.isna(k["close"].iloc[-1]):
            skipped.append((symbol, "样本或有效窗口不足"))
        elif k["close"].iloc[-1] > line.iloc[-1]:
            bull.append(symbol)
    except (ValueError, TypeError, KeyError):
        skipped.append((symbol, "返回为空或结构异常"))
print("当前位于BBI上方的候选", bull)
print("跳过记录", skipped)
```

五只股票的列表只是批量示例，不是已经完成的全市场扫描。扩展时应确认标的范围、同一观察日期、批量返回结构与权限，并保存缺失标的，不要把部分成功当作整池完整。

## 6. 参数和权重应怎样理解

四条均线在公式里的权重都是四分之一，但它们的历史窗口相互重叠。最近几根收盘同时进入四条均线，较早的收盘可能只进入24期线，因此每日价格的隐含权重并不相等；不能把这一现象解释为某条均线因为波动更大就获得了更高公式权重。

例如最近3根每根的系数为 `(1/3+1/6+1/12+1/24)/4 = 5/32`，而最早一段只进入24期线的每根系数为 `1/96`。这说明它为什么仍会对近期价格变化敏感，不证明它一定比任意单均线更稳健或噪声更小。

可用 `(3,6,9,18)` 等更短组合研究灵敏度，但这已经不同于默认BBI。跨平台对照须统一周期、均线类型和复权。震荡区间仍可能反复穿越，ADX等过滤也需要单独验证，不能为得到漂亮结果不断叠加规则。

## 7. 常见问题 FAQ

**Q：1. BBI相对单条均线的主要价值是什么？**

**A：** 它以一个价格尺度汇总几个窗口，方便观察价格与综合参考线的关系。是否改善噪声或交易结果，需要具体样本比较，不能从合成公式直接得出优势保证。

**Q：2. 默认3/6/12/24能改吗？**

**A：** 可以更改，但应记录参数并重新计算全段。更短或更长的组合会改变响应速度，与默认数值不再是同一口径，研究后不要只报告最佳参数。

**Q：3. 开头为什么没有指标数值？**

**A：** 24期均线尚未具备完整观察窗口，前23根自然为NaN；中途缺失也会使相关窗口失效。缺失不是空头，首次有效也不应自动成为穿越。

**Q：4. 这段单只或批量计算是否需要某种套餐？**

**A：** 本地rolling运算不访问服务，取数能否执行取决于实际账户权限与额度。本文没有核实当前免费范围或套餐门槛，不据历史说明作费用承诺。

## 8. 小结

BBI的难点不在四条均线相加，而在预热、相等、缺失与穿越定义。先让这些状态可区分，再讨论价格相对位置，才能避免把数据边界误读成市场信号。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
