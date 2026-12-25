# 合上电脑再打开，弹出的“一分钟异动”值得相信吗？

**一句话回答：** 先看两次报价各自的时间。如果中间隔了一顿午饭，提醒只能说明两次观察有差距，无法据此认定变化发生在最后一分钟。

## 1. 一条通知里最好有两个时间

早上最后一次看见 101，回来时已经是 107。屏幕上只写“刚刚上涨”，这个刚刚可能指程序恢复工作，也可能指消息刚到。它没有交代价格在哪一刻变化。让提醒显示从什么时候的什么价格，到什么时候的什么价格，很多误解就消失了。

| 信息|能回答什么|不能回答什么 |
| --- | --- | --- |
| 报价时间|这条数据有多旧|两点之间每一笔变化 |
| 弹窗时间|何时看到通知|变化发生时刻 |
| 最近一次成功采样|程序有没有停过|停顿期间的路径 |

## 2. 哪些信息能从接口中得到

用配置好个人访问权限的后端可以看到快照中的最新价、昨收和毫秒时间。想看今天相对昨天怎么样，可以拿昨收做比较。想看合盖前后一小段内的变化，则必须有足够接近的两条观测，还要知道中间有没有重新开市。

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

假设观察只在四个时刻进行，前两次间隔半分钟，然后缺了很长一段，最后再过二十秒。试着把 107 换成 120，断档判断仍然不变。因为不管跳了多高，缺失的时间证据都不会因此回来。例子里的百分之二只是规则示意。

```python
def observe(previous, current, resumed=False):
    t, price = current
    if resumed or previous is None:
        return current, "warmup"
    old_t, old_price = previous
    if t <= old_t:
        return previous, "ignore"
    if t - old_t > 60_000:
        return current, "gap"
    if old_price <= 0 or price <= 0:
        return None, "invalid"
    return current, ("move" if abs(price / old_price - 1) >= 0.02 else "quiet")

state = None
for point in [(0, 100), (30_000, 101), (900_000, 107), (920_000, 108)]:
    state, decision = observe(state, point)
    print(point, decision)
```

## 4. 适用范围与排查顺序

唤醒后的第一条数据仅适用于重建观察起点。若它本身也是旧缓存，还要继续等。关掉程序后，本地变量会消失；即使软件把基线写进文件，超过时间或跨过交易段也不能当作连续观察。休眠期间发生过什么，需要另外核对获权历史资料。

## 5. FAQ

**Q：1. 为什么恢复后宁可少报一次？**

**A：** 可以单独提示离线期间前后价差较大，但不能给它贴上短时急变的标签。两种消息的证据要求不同。

**Q：2. 程序移到一直开机的服务器就够了吗？**

**A：** 网络、上游和工作线程仍可能停顿。服务器解决的是电脑合盖问题，报价本身的时间仍要检查。

## 6. 小结

看到突发提醒，先找首尾时刻、观察长度和是否刚刚恢复。缺了这些背景，价格差只能说明两张截图不同。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
