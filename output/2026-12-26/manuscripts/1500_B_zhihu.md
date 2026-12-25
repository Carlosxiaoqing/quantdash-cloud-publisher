# 股票收盘几乎没变，为什么盯盘时却感觉跌了很多？

**一句话回答：** 看昨收到今收，和看开盘到收盘，起点差了一个隔夜跳空。股票完全可能全天微涨，开盘后却一路回落。

## 1. 用三个价格还原这一天

昨天收盘时价格是 100，今天一开盘跳到 110，傍晚只剩 100.10。昨晚看完收盘就离开的人，看到的是多了 0.10。开盘才打开软件的人，看到的是回落 9.90。两个人都没看错，他们脑子里的起点不同。至于当天中途走过什么路径，这三个数字本身并没有说。

| 从哪里开始看|走到哪里|相对变化 |
| --- | --- | --- |
| 昨天收盘|今天开盘|上涨 10% |
| 今天开盘|今天收盘|下跌 9% |
| 昨天收盘|今天收盘|上涨 0.1% |

## 2. 哪些信息能从接口中得到

如果从独立的 Python 查询中找这三个价格，先核实收盘已经完成，读前一天的收盘和下一天的开收。示例明确选择不复权。遇上除权日，行情软件显示的比较基准可能经过处理，最好先问清图上所谓的昨收具体是什么。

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

## 3. 把判断放进一个小实验

可以把 100 当成一把刻度尺，先放大到 1.10 倍，再缩到这个新长度的 0.91 倍。两次操作后得到 1.001 倍。代码的最后一项用来检查两种算法差多少。第二次故意换一个昨收，提醒我们输入口径同样重要。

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

## 4. 适用范围与排查顺序

两段收益不代表任何人的实际交易盈亏。谁在哪个时刻买入、能否成交、有没有分红与费用，都需要另一套证据。连续两个有效交易日中间可能隔着长假，把“隔夜”理解为从一次收盘到下一次开盘更准确。

## 5. FAQ

**Q：1. 把涨十和跌九抵消，为什么还差这么多？**

**A：** 后面的百分之九是按 110 算的，扣掉的是 9.9。直接相加相当于两次都用 100 作基准。

**Q：2. 能看出盘中最大跌幅吗？**

**A：** 不能。要研究从峰值回落多少，需要有先后顺序的更细价格记录，知道最高和最低也未必知道谁先出现。

## 6. 小结

听到“今天涨了”时多问一句相对什么时候。把三个价格按顺序摆出来，比只看收盘旁边那个百分比更能说明当天发生了什么。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
