# 收到股票到价消息，却找不到成交记录，该先查什么？

**一句话回答：** 先找提醒所用的两次报价，再去券商查同一账户的委托流水。即使提醒判断正确，也可能从头到尾都没有委托。

## 1. 通知里那个十元到底是什么

把观察线想成一把尺。第一次看尺子，价格在 9.97，第二次已经在 10.04。你确实看见它从线下到了线上，却没看见两次之间每一笔买卖。尤其容易误读的是手机弹窗只写了“到达 10 元”，看上去很像一个准确的成交价。把它改写为“上次 9.97，本次 10.04，跨过 10 元”，证据就清楚多了。

| 要问的问题|应查看的位置|不够用的证据 |
| --- | --- | --- |
| 越线了吗|两条带时间的快照|单个最新价 |
| 发单了吗|正确账户的委托回报|通知已读 |
| 买到多少|逐条成交回报|委托数量 |

## 2. 哪些信息能从接口中得到

查行情只需要知道标的。示例函数在配置了个人环境变量的 Python 端读取快照，取回最新价、昨收和源时间。昨收回答的是相对前一交易日涨跌了多少。即使它低于目标，今天也可能早就越过目标很多次。这个函数既不连接券商账户，也不读取持仓。

```python
from quantdash import QuantDash

def snapshot(symbol="600519.SH"):
    qd = QuantDash()
    df = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if df.empty:
        raise LookupError(symbol)
    part = df.loc[df["symbol"] == symbol, ["timestamp", "last_price", "prev_close"]]
    if len(part) != 1 or part.isna().any().any():
        raise ValueError("ambiguous or incomplete quote")
    return part.to_dict("records")[0]
```

## 3. 把判断放进一个小实验

可以把下面三次观察当成手机屏幕的三张截图。最后一次虽然价格更高，却没有再从线下走一遍。最后一行专门试一次时间倒流，看看延迟消息会不会骗过规则。数字全是构造的，时间从零开始计。

```python
from decimal import Decimal

def cross(before, after, level, max_gap_ms):
    t0, p0 = before
    t1, p1 = after
    if not 0 < t1 - t0 <= max_gap_ms:
        return "rebuild"
    a, b, line = map(Decimal, (p0, p1, level))
    if min(a, b, line) <= 0:
        raise ValueError("bad price")
    return "notify" if a < line <= b else "quiet"

samples = [(1000, "9.97"), (3000, "10.04"), (4000, "10.06")]
for left, right in zip(samples, samples[1:]):
    print(cross(left, right, "10.00", 5000))
print(cross(samples[1], samples[0], "10.00", 5000))
```

## 4. 适用范围与排查顺序

这套解释仅适用于观察型提醒。如果另有委托服务，沿着通知编号找对应操作记录，再用账户及委托号向券商核对。委托可能排队、撤回或只成交一部分。缺少委托证据时先查清原状态，避免为了试验再下同一笔单。

## 5. FAQ

**Q：1. 屏幕曾显示正好十元，为什么还不能确定成交？**

**A：** 那是市场的一次价格观测。你的订单是否在场、排在哪里、成交多少，需要账户级证据。

**Q：2. 先收到弹窗，后看到更低的价格，提醒错了吗？**

**A：** 把推送到达时间和报价时间分开看。即使价格后来回落，较早的那次穿越仍可能真实发生。

## 6. 小结

给提醒加上观测区间，给交易保留券商流水。以后拿到一张截图，先看它回答的是哪个问题，再决定去哪里查下一步。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
