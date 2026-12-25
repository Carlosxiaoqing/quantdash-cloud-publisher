# 日涨幅只有 0.1%，开盘却跳高 10%：用 Python 拆解两段收益

**一句话回答：** 以同一价格口径的前收、今开和今收为三个端点，把隔夜与日内变化按增长倍数相乘，再用直接计算的日收益检查残差。

## 1. 为什么两个百分数不能直接相加

假设昨天收在 100，今天开在 110，最后收在 100.10。隔夜相对 100 上涨百分之十，日内相对 110 下跌百分之九。直接相加会得到百分之一，但实际变化只有千分之一。少算的交叉项正是两个收益的乘积，等于负零点九个百分点。

| 区间|计算方式|分母 |
| --- | --- | --- |
| 隔夜|今开除以前收减一|前收 |
| 日内|今收除以今开减一|今开 |
| 全天|今收除以前收减一|前收 |
| 校验|两段增长倍数之积减全天倍数|无量纲 |

## 2. 用 Python 复现关键步骤

示例以字符串创建十进制价格，保留中间计算精度。第二轮把参考价换成 90，模拟除权时把调整后的参考价错接到另一口径。此时恒等式依然可能成立，但经济含义已经变了。检查残差只能发现计算错误，不能替你发现数据来源混用。

```python
from decimal import Decimal as D

def split(previous, opening, closing):
    p, o, c = map(D, (previous, opening, closing))
    if not all(v.is_finite() and v > 0 for v in (p, o, c)):
        raise ValueError("nonpositive or invalid price")
    gap, session = o/p - 1, c/o - 1
    day = c/p - 1
    residual = (1+gap)*(1+session) - 1 - day
    return gap, session, day, residual

for previous in ("100", "90"):
    print(split(previous, "110", "100.10"))
```

## 3. 接到获权数据源

后端获权读取按时间排序的不复权日线。选取相邻两个确认收完的有效交易日，前一行取 close，后一行取 open 和 close。排除当前未走完的交易日，核查停牌造成的长间隔。volume 和 amount 用来辅助查异常，未确认单位前不参与计算。

```python
from quantdash import QuantDash

def bars(symbol="600519.SH"):
    qd = QuantDash()
    data = qd.klines.get(symbol, period="1d", count=30,
                         adjust="none", to_dataframe=True)
    if data.empty or data["timestamp"].duplicated().any():
        raise ValueError("check timestamps")
    fields = ["timestamp", "open", "high", "low", "close", "volume", "amount"]
    return data[fields].sort_values("timestamp").copy()
```

## 4. 适用范围与排查顺序

这套分解仅适用于端点定义明确的价格变化，不能自动得到现金分红再投资后的总收益。遇到拆股、除息与配股，保留事件信息并统一参考口径。展示时最后再转为百分数，残差判断应在未四舍五入的值上完成。

## 5. FAQ

**Q：1. 零开盘价可以用昨收代替吗？**

**A：** 不可以。这样会强制隔夜收益为零，把所有变化压到日内。先查停牌或字段缺失。

**Q：2. 为什么分钟首条价格与日线开盘不一致？**

**A：** 先看分钟标签、竞价处理和交易时段定义。两个字段的形成规则没有对齐时不能直接互换。

## 6. 小结

把三组端点、两段变化和残差放在同一行。程序负责验证恒等式，研究者还要检查三个价格是否真的属于可比较的口径。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=returns&utm_source=csdn)
