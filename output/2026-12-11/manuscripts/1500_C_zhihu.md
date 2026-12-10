# CR低就意味着筑底吗？Python计算前日中价比值与均线的边界

**一句话回答：**CR比较的是近N条观察中，高价超过前日中价的非负差值之和，与前日中价超过低价的非负差值之和。它不是成交量指标，也不是筑底概率。默认26条跨日价差需要至少27根HLC，分母为0或预热不足时，应保留不可判断。

## 1. 先把“意愿”这个名字还原成价格公式

CR的参照点是前一天最高和最低的平均，BR的常见参照点是前一天收盘。两种公式描述的是不同价格关系；参照取中间位置不等于它直接测量了更中性的真实投资者心理。

公式还规定两侧都只保留正部分。若今天最高价没高过昨天中价，上侧贡献为0而不是负数；若今天最低价在昨天中价上方，下侧也为0。把负值原样求和，或者换成今天中价，就已经换了定义。

## 2. 用同口径HLC建立输入

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY从安全配置中读取，不在正文填写。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
prices = qd.klines.get("600519.SH", period="1d", count=250,
                       adjust="forward", to_dataframe=True)


def valid_prices(raw):
    cols = ["trade_date", "high", "low", "close"]
    if raw is None or raw.empty or not set(cols).issubset(raw.columns):
        raise ValueError("没有完整HLC日线")
    frame = raw[cols].copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
    frame = frame.sort_values("trade_date").reset_index(drop=True)
    if frame["trade_date"].isna().any() or frame["trade_date"].duplicated().any():
        raise ValueError("日期不唯一或缺失")
    for name in ["high", "low", "close"]:
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
        if not np.isfinite(frame[name]).all() or frame[name].le(0).any():
            raise ValueError("存在非有限或非正价格")
    if ((frame["high"] < frame["low"]).any()
            or (frame["close"] < frame["low"]).any()
            or (frame["close"] > frame["high"]).any()):
        raise ValueError("高低收盘范围冲突")
    return frame
```

跨日价差需要一致的价格调整方式，前复权可以减少送转等机械跳价干扰，但不是所有数据问题的解决器。停牌、缺行或复权快照变化仍应记录；“前一条记录”若跨了很久，也不能毫无说明地解释为标准的一日变化。

## 3. 让分母异常和预热直接出现在结果中

```python
def calculate_cr(raw, n=26):
    if not isinstance(n, int) or n < 1:
        raise ValueError("窗口需为正整数")
    frame = valid_prices(raw)
    yesterday_mid = (frame["high"].shift() + frame["low"].shift()) / 2
    upward = (frame["high"] - yesterday_mid).clip(lower=0)
    downward = (yesterday_mid - frame["low"]).clip(lower=0)
    positive_sum = upward.rolling(n, min_periods=n).sum()
    negative_sum = downward.rolling(n, min_periods=n).sum()
    frame["CR"] = 100 * positive_sum / negative_sum.where(negative_sum > 0)
    frame["denominator_zero"] = negative_sum.eq(0)
    return frame

result = calculate_cr(prices, 26)
print(result[["trade_date", "close", "CR", "denominator_zero"]].tail(5).to_string(index=False))
```

第一根没有昨天中价，因此保留缺失；不能填0凑齐26个方向价差。CR也没有0至100的上界，它是一个乘100的比值。若分母为0，输出NaN并记录标记，避免无穷大或异常值被错划进低值名单。

| 容易混淆的位置 | 这里如何定义 |
| --- | --- |
| 基准日期 | 昨天，使用shift(1) |
| 正负价差 | 每天先clip到非负，再滚动求和 |
| 完整窗口 | N=26时至少27个价格观察 |
| 分母为0 | 不定义比值，保留状态，不填0 |
| 分母很小但正 | 可能有很大的有效比值，需回查数据与口径 |

250根只是请求容量，不是保证有效样本已足够的证据。即使使用60根批量请求，也应对每个标的实际返回和末日状态逐一检查。

## 4. 区间和均线应按具体约定阅读

```python
result["CR_MA10"] = result["CR"].rolling(10, min_periods=10).mean()
result["CR_MA20"] = result["CR"].rolling(20, min_periods=20).mean()


def describe_cr(v):
    if pd.isna(v) or not np.isfinite(v):
        return "没有可用比值"
    if v < 40:
        return "低区间观察"
    if v <= 160:
        return "中段观察"
    if v <= 300:
        return "较高中段"
    return "高区间观察"

print(describe_cr(result["CR"].iloc[-1]))
```

可以用<40、40至160、160以上至300、>300描述位置，有的研究会另关注400附近，但没有统一阈值保证底部或顶部。低值可能续弱，高值也可能续强；“超买”“超卖”标签不能替代明确交易规则。

筛≤60与筛<40不是同一件事，前者还包含40至60的中段。代码按未舍入值判断，并将不可定义状态单列，不让NaN通过一串比较后落入默认“正常”。

两条均线在这里不作平移，只是10和20点CR的滚动均值。传统a/b/c/d曲线的周期和移位规则需要单独核对，本例没有宣称复刻它们。若没有精确定义“向前”，不能贸然负shift，把以后才知道的数提前用于历史判断。26点CR再接MA10/20，至少分别需要36/46根价格。

## 5. 用五股例子做低CR候选表

```python
symbols = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
batch = qd.klines.batch(symbols, period="1d", count=60,
                        adjust="forward", to_dataframe=True)


def screen(data, symbols, target_day, limit=60.0):
    day = pd.Timestamp(target_day)
    selected, checks = [], []
    for symbol in symbols:
        try:
            k = data.get(symbol)
            if k is None or k.empty:
                raise ValueError("该标的没有返回")
            d = valid_prices(k)
            d = d.loc[d["trade_date"] <= day]
            if d.empty or d["trade_date"].iloc[-1].normalize() != day.normalize():
                raise ValueError("没有目标已收盘日期")
            current = calculate_cr(d, 26)["CR"].iloc[-1]
            if pd.isna(current) or not np.isfinite(current):
                raise ValueError("比值不可用或预热未满")
            if current <= limit:
                selected.append({"symbol": symbol, "CR": float(current), "day": str(day.date())})
            checks.append({"symbol": symbol, "status": "valid"})
        except (ValueError, KeyError, TypeError) as error:
            checks.append({"symbol": symbol, "status": "unavailable", "error": str(error)})
    return pd.DataFrame(selected, columns=["symbol", "CR", "day"]), pd.DataFrame(checks)

# 日期只作为参数示例，没有执行实际筛选。
selected, checks = screen(batch, symbols, "2026-12-10")
print(selected.to_string(index=False))
print(checks.to_string(index=False))
```

这是一篮子五只股票，不是全市场结果。要扩大范围，应另行核对标的池、分批、权限和数据覆盖，并保留每个失败原因。不能把接口返回的一部分结果包装成全部市场，也不能把盘中仍在变化的日线比值称为已确认收盘信号。

本文没有查询行情、计算CR或输出新的候选；没有用低CR承诺未来反弹，也没有给不同周期的传统移位线编造统一公式。

## 6. 常见问题（FAQ）

**Q：1. CR和BR的基准差在哪里？**

**A：** 一个常用前日高低均值，另一个常用前日收盘。两种价差统计反映不同参照关系，不足以认定哪一种直接代表真实多空意愿或普遍更可靠。

**Q：2. CR配几条均线才正确？**

**A：** 取决于你采用的完整约定。这里用无平移的MA10/20辅助观察；若需要传统四线，要明确周期和移动方向，不能偷用未来值或沿用别的软件结论。

**Q：3. 26这个周期如何理解？**

**A：** 它是26个完整的跨日价差观察，因第一根没有参照价，至少要27根HLC。若再平滑或存在缺行情，还要增加并核对实际覆盖。

**Q：4. 全市场扩展需要什么权限？**

**A：** 以当前QuantDash账号的标的、历史长度和批量范围为准。先验证数据与字段，不承诺免费数量、套餐门槛或任意市场都能一次返回。

## 7. 小结

先把CR还原成明确的价差比值，再检查预热、分母与阈值，才适合讨论它处于什么区间。均线和候选表提供的是观察方式，不是对真实心理、筑底概率或未来收益的直接测量。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
