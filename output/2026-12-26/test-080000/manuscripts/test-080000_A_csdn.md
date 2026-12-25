# Python 到价提醒的四段日志：从快照越线到券商成交回报

**一句话回答：** 用两个有效报价可以计算向上穿越，但只有券商提供的委托编号和成交明细才能把这件事同账户里的交易关联起来。

## 1. 把一条通知拆成四种记录

假设 10:00:01 看到 9.97，两秒后是 10.04，观察线为 10 元。程序把通知发送时间写回行情时间列，导出的表就像在 10 元完成了交易。改表时先把报价、规则、委托和成交分开。即便提醒系统只有前两张表也完全合理，后两张表缺席时绝不能自行填入价格。

| 记录|主键示例|能说明什么 |
| --- | --- | --- |
| 行情|代码和源时间|那次观测值 |
| 规则|规则版本和观测对|发生了穿越 |
| 委托|账户和委托编号|券商受理情况 |
| 成交|成交编号|成交价与数量 |

## 2. 用 Python 复现关键步骤

下面用相对毫秒和十进制字符串模拟三次轮询。第一次判断应通知，第二次仍在上方要保持安静。再把顺序反过来，旧包只能触发基线重建。五秒是演示允许的间隔，不能跨收盘保留它。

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

## 3. 接到获权数据源

在获权后端安装 quantdash 和 pandas，由进程读取 QUANTDASH_API_KEY。调用 snapshot 后按代码维护前一条观测，把毫秒 timestamp 和 str(last_price) 传入判断。prev_close 可解释日涨幅，不能替代上次采样价。SDK 0.1.0 的这条取数路径没有发单动作。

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

## 4. 适用范围与排查顺序

合成例只支持同一交易段、同一标的和同一规则。跳空时无法证实中间曾出现恰好 10 元的成交。通知重试用代码、方向、规则版本和触发时间做唯一键。若人工另行发单，按券商回报分别核对已报、部分成交、撤销与拒绝，别把消息送达回执写入成交量。

## 5. FAQ

**Q：1. 程序启动就在 10 元以上呢？**

**A：** 没有前一个有效点时先记基线。若需要启动即报，给它独立的事件类型，统计时不要混入穿越次数。

**Q：2. 两次相同时间戳但价格不同怎么办？**

**A：** 保存冲突样本并检查数据源修订规则。仅按到达顺序覆盖会制造无法复核的穿越。

## 6. 小结

验收时让三条模拟数据只产生一次提醒，再核对委托表仍为空。两个条件一起满足，才说明通知没有被误记成交易。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
