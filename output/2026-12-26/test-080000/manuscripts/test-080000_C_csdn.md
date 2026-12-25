# 盘前评分复核：用 CSV 找出横截面排名漂移的原因

**一句话回答：** 把原始因子、对手集合、并列处理和权重分栏输出，同一标的即使两项原值不动，也可能仅因样本新增而改变综合分。

## 1. 给分数增加一个可解释的分母

定义相对位置为胜出的对手数加半个平局数，再除以对手总数。这样三个标的时分母为二，加入一个就变成三。两个因子都按越大越高处理，增长项占六成，流动性占四成。这个定义便于逐项对账，换用包含自身的百分位函数时要同步修改预期。

| 变量|初始池|增加 D 后 |
| --- | --- | --- |
| A 的原值|5 和 8|5 和 8 |
| 增长项位置|1/2|1/3 |
| 流动性位置|1/2|2/3 |
| 综合得分|0.5|约 0.4667 |

## 2. 用 Python 复现关键步骤

先把下面的 CSV 字符串换成手工能核对的四行。D 的增长强于 A，流动性却弱于 A。两项分数方向相反，权重不等使最终结果略降。如果把 D 改成 A 的完全复制品，平局计半就能保持两项位置不变。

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

## 3. 接到获权数据源

若要把实验接入获权盘前任务，可先按快照成交额截取候选，保存每只代码的时间戳，再请求二十一根前复权日线。以首尾有效收盘价计算二十段变化时，须先确认交易日一致、首价为正且当日未完成的日线已剔除。量纲统一后再映射到 CSV 字段。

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

## 4. 适用范围与排查顺序

这里自写的权重不代表任何现成筛选工具的内部公式。未验证账户能读取整池或足量历史。缺行时同时输出截取前名单、缺失名单、用于评分的交集；不能把没有历史的标的记成负增长。默认仅考虑最近一年内获权样本。

## 5. FAQ

**Q：1. 为什么分数不等于排名？**

**A：** 排名忽略差距，分数还受多个维度与权重共同作用。同一个综合分附近可能挤着很多标的。

**Q：2. 预筛也要存版本吗？**

**A：** 要。即使历史计算完全一致，改一次成交额门槛就可能换掉一批比较对象，导致整列分数移动。

## 6. 小结

将成员表也当作输入保存。查分数变化时用旧成员跑新数据，再用新成员跑同一份数据，分别估计行情变化和换样本的影响。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
