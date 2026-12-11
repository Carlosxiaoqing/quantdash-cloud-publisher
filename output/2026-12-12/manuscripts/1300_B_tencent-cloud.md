# Python计算Williams %R：负值方向、区间位置与零分母

**一句话回答：**Williams %R等于-100×(近N根最高价-收盘价)/(近N根最高价-最低价)。有效高低区间内结果在-100到0之间，接近0表示靠近顶部，接近-100表示靠近底部；它描述位置，不直接给出反转时点。

## 1. 先确定负值口径，避免把方向看反

常见摆动指标有正数和负数两种画法，直接照搬阈值会把高低区颠倒。本文使用经典负值口径：-10比-90更靠近窗口高点，严格大于-20标记高位，严格小于-80标记低位；等于边界归中间区。名称上的“超买超卖”不表示买卖动作已经合理。

WR用high、low确定历史范围，用close定位，而不是计算近N天的涨跌幅。两个标的即使WR一样，区间宽度、波动幅度和趋势持续性也可能完全不同。

## 2. 读取120根日线，计算14根窗口

```bash
python -m pip install quantdash pandas numpy
# 使用QUANTDASH_API_KEY环境配置，代码不显示凭证。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()

def clean_hlc(raw):
    if raw is None or raw.empty:
        raise ValueError("没有日线")
    d = raw[["trade_date", "high", "low", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for name in ["high", "low", "close"]:
        d[name] = pd.to_numeric(d[name], errors="raise")
    x = d[["high", "low", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("价格不合法")
    if ((d["high"] < d["close"]) | (d["low"] > d["close"])).any():
        raise ValueError("高低收关系异常")
    return d

def williams_r(d, n=14):
    if n < 1:
        raise ValueError("n必须为正整数")
    high_n = d["high"].rolling(n, min_periods=n).max()
    low_n = d["low"].rolling(n, min_periods=n).min()
    width = high_n - low_n
    return -100 * (high_n - d["close"]) / width.where(width > 0)

d = clean_hlc(qd.klines.get("600519.SH", period="1d", count=120,
                          adjust="forward", to_dataframe=True))
d["wr"] = williams_r(d)
print(d[["trade_date", "close", "wr"]].tail(3))
```

示例采用forward使窗口内价格调整口径一致，不是对所有用途都强制前复权。若价格在公司行动前后不可比，滚动高低点会被断点影响；但复权数据也不能代替真实成交价或现金分红记账。

| 项目 | 本文定义 |
| --- | --- |
| n | 默认14，也可研究6或10 |
| Hn/Ln | 包含当前已完成K线的近n根最高/最低 |
| 结果 | 经典负值区间[-100,0] |
| 高位 | WR>-20 |
| 低位 | WR<-80 |
| 无有效范围 | 预热不足或Hn=Ln，返回NaN |

不能把零区间强制填成-50当中性，也不要把非法价格产生的越界值直接裁剪到边界来隐藏问题。

## 3. 输出状态时同时带上最后一根日期

```python
def wr_state(symbol, count=120, n=14):
    d = clean_hlc(qd.klines.get(symbol, period="1d", count=count,
                              adjust="forward", to_dataframe=True))
    value = williams_r(d, n).iloc[-1]
    if not np.isfinite(value):
        zone = "不可判定：预热不足或区间宽度为零"
    elif value > -20:
        zone = "高位区(>-20)"
    elif value < -80:
        zone = "低位区(<-80)"
    else:
        zone = "中间区"
    return {"symbol":symbol, "last_date":str(d["trade_date"].iloc[-1]),
            "wr":float(value) if np.isfinite(value) else None, "zone":zone}

for symbol in ["600519.SH", "000001.SZ"]:
    print(wr_state(symbol))
```

代码先检查可定义性，缺少14根或整个范围恒定时明确报不可判定，避免NaN在条件判断中落入“中性”。打印原始数值后再展示舍入，阈值用未舍入值，免得-20.04被显示为-20后改变归类。

一组历史演示给出600519约-87.2、000001约-43.3，分别对应低位和中间区。这些是历史示例值，本次没有请求或复算，不能当成今天的状态；使用函数时需要同时核对last_date，盘中未完成日线也可能继续变化。

## 4. 与RSV的关系及平滑的代价

同一窗口和相同高低收口径下，RSV=100×(C-Ln)/(Hn-Ln)，所以经典WR=RSV-100。二者是平移关系，方向一致，不是一个增大另一个减小的“符号相反”。若软件用正值的(100-RSV)，它才与经典负值WR互为相反数，比较时必须说明画法。

KDJ通常再对RSV作递归平滑。平滑可能减少短期波动，也会引入滞后，但不能据此保证WR每次都更早、或KDJ一定更准。相同信息派生出的两条线也不是独立证据。

若希望平滑WR，可用wr.rolling(3).mean()这类明确的新增序列；需要区分原始WR和WR均线。强趋势中指标可能长期停留在高位或低位，不能把阈值当反转保证。均线、ADX或风险约束若加入策略，都需要另行定义和回测，本文不调用未经说明的指标接口。

## 5. 常见问题（FAQ）

**Q：1. 为什么我的WR显示0到100？**

**A：** 可能使用了经典WR的相反数，也可能画的是RSV。先对比公式、窗口和阈值方向，再判断差异，不应仅因为正值就认定软件算错。

**Q：2. WR与KDJ应该选哪个？**

**A：** 两者共享区间位置这一信息，KDJ另有平滑与初值。应根据研究问题检查噪声、滞后和参数稳定性，而不是预设某个指标必然更早或更可靠。

**Q：3. 低于-80可以直接买入吗？**

**A：** 不可以。它仅意味着当前收盘更靠近这段高低范围底部，弱趋势可能持续；交易还涉及下一可成交时点、涨跌停、费用与风险预算。

**Q：4. 取日线有没有固定费用前提？**

**A：** 所用标的、历史深度及批量接口以当前账号权限和官方说明为准。这里没有继承历史套餐名称、升级建议或固定免费数量。

## 6. 小结

WR最重要的是把范围、符号和不可定义状态说清楚。完整日线输入、有效区间检查和带日期的状态输出，比单看“超卖”两个字更便于复核；任何买卖解释都需要独立的策略和执行证据。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
