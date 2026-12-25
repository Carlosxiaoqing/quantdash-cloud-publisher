# 股票本身没变，为什么在盘前榜单上反而掉分？

**一句话回答：** 一个相对分数同时描述自己和同场比较的人。只要进入榜单的成员变了，即使股票的两个指标都没动，分数也可以下降。

## 1. 算一遍新成员对老成员的影响

假设 A 在增长上胜过 B、输给 C，在流动性上恰好相反。两个维度都赢了一半。再加入增长更高但流动性稍弱的 D，A 现在的成绩是一胜两负和两胜一负。因为第一个维度更受重视，两个方向没有抵消。你不需要假设行情突然发生了变化，就能解释这个小幅下降。

| 比较对象|A 的增长项|A 的流动性项 |
| --- | --- | --- |
| B|胜|负 |
| C|负|胜 |
| 新增的 D|负|胜 |

## 2. 哪些信息能从接口中得到

带着这个疑问去看数据来源，值得保留的是参加比较的代码及快照时刻。示例在有相应权限时按成交额收窄范围，再查二十一根前复权日线。它只准备报价与历史，增长和流动性怎样定义、停牌要不要参加，仍要由研究者明说。离线例子与接口可分开阅读。

```python
from quantdash import QuantDash

def collect(limit):
    if limit <= 0:
        raise ValueError("positive limit needed")
    qd = QuantDash()
    rows = qd.quotes.get(universes="CN_Stock")
    ranked = sorted(rows, key=lambda x: (-x["amount"], x["symbol"]))
    chosen = [r["symbol"] for r in ranked[:limit]]
    if not chosen or len(set(chosen)) != len(chosen):
        raise ValueError("empty or duplicate universe")
    frames = qd.klines.batch(chosen, period="1d", count=21,
                             adjust="forward", to_dataframe=True)
    gaps = [s for s in chosen if s not in frames or len(frames[s]) != 21]
    return [(r["symbol"], r["timestamp"]) for r in ranked[:limit]], frames, gaps
```

## 3. 把判断放进一个小实验

下面是一个可以替换名单的离线算例。运行时先看每次打印的原始行，再看人数、两项胜率和最后的加权值。把 0.6 与 0.4 互换，会发现同一个新成员还能让 A 加分。并列的同行各算半胜，自己排除在外。

```python
from io import StringIO
import csv
from statistics import mean

def evaluate(text, target):
    rows = list(csv.DictReader(StringIO(text)))
    if len(rows) < 2 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("invalid pool")
    row = next(r for r in rows if r["id"] == target)
    def position(field):
        other = [float(r[field]) for r in rows if r["id"] != target]
        x = float(row[field])
        return mean(1 if x > y else 0.5 if x == y else 0 for y in other)
    p, q = position("growth"), position("liquidity")
    return row, len(rows), p, q, 0.6 * p + 0.4 * q

base = "id,growth,liquidity\nA,5,8\nB,3,9\nC,7,4\n"
print(evaluate(base, "A"))
print(evaluate(base + "D,9,7\n", "A"))
```

## 4. 适用范围与排查顺序

综合分不代表预期回报。特别要留意样本是不是在盘前临时减少了：有时是新成员进入，有时是旧成员历史不足被排除。把没有足够记录的股票单列出来，复核相同交易日、相同价格口径和相同名单后再比较。

## 5. FAQ

**Q：1. 能不能每天固定一批股票？**

**A：** 可以做固定名单的对照组，同时保留真实动态榜单。前者适合解释变化，后者回答当天有哪些标的符合条件。

**Q：2. 新成员明明没有排第一，为何也有影响？**

**A：** 只要它在某一项比 A 强或弱，胜场和总场次就可能一起变，影响与它的最终名次无必然关系。

## 6. 小结

遇到掉分先找三张小表：自己的原值、当日比较名单、每个维度的相对位置。只有第一张表发生变化，才需要沿着因子原始数据继续查。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
