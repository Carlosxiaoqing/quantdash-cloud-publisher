# 盘前预筛只取前 300 名会漏什么？用第 301 名做一次反例测试

**一句话回答：** 先按成交额缩小股票池，再按历史因子重排会永久排除第一阶段之外的标的。用不同上限下的入选交集衡量这项取舍。

## 1. 把两次排序分别记下来

盘前任务想在开盘前算完所有候选，常会先对便宜的快照排序，再对较少的股票查历史。快照中的成交额与真正用于排序的历史因子并不必然同向。若第 301 名恰好有最高的后续得分，后面的算法无论写得多准确都看不到它。

| 步骤|输入|需要存档 |
| --- | --- | --- |
| 快照截取|成交额与完整代码|源时间和边界名次 |
| 历史读取|候选清单|缺失与窗口不足 |
| 最终打分|已核对的历史样本|因子版本和前五名 |

## 2. 用 Python 复现关键步骤

先用内存 CSV 构造 302 只虚拟证券。第 300 名的因子为 11，第 301 名被设成 500。两次计算只改一个上限，预期前五名有四只重合。比较的是请求的代码量，实际请求次数还要看分块策略。真实比较可把 100、300、500 三档结果并列。

```python
import csv
from io import StringIO

lines = ["symbol,amount,factor"] + [
    f"S{j:03},{1000-j},{500 if j==301 else j%17}"
    for j in range(1, 303)]
rows = list(csv.DictReader(StringIO("\n".join(lines))))

def screen(n):
    pre = sorted(rows, key=lambda r: (-int(r["amount"]), r["symbol"]))[:n]
    best = sorted(pre, key=lambda r: (-int(r["factor"]), r["symbol"]))[:5]
    return {r["symbol"] for r in best}, len(pre)

first, a = screen(300)
second, b = screen(301)
print(a, b, sorted(first & second), sorted(second - first))
print("S301" in first, "S301" in second)
```

## 3. 接到获权数据源

获权环境中先读取 CN_Stock，检查每条快照属于哪个时段，不能假定盘前金额就代表昨天全日。按清理后的成交额截取，再查二十一根前复权日线。缺失名单返回给上层，另验重复日期、时间跨度和首尾价。例子演示数据路径，因子留给已定义的研究规则。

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

这段自建流程不代表 screen-premarket-stocks 某个部署版本的实际默认参数。可先阅读所装版本的排序键和截断位置。没有全池权限时从获权本地清单开始，报告只覆盖候选集。若用更大样本作参照，也要明确它可能仍漏掉范围外的股票。

## 5. FAQ

**Q：1. 为什么要固定代码作为第二排序键？**

**A：** 边界上可能有多只成交额相同。显式决胜条件有助于区分规则变化与输入顺序变化。

**Q：2. 增加一只候选就一定多一次网络请求吗？**

**A：** 未必。批量接口可能把它放在现有分块里，也可能刚好跨过分块边界。按实际出站计数另行核算。

## 6. 小结

给盘前报告补一行预筛上限、缺失数和相邻档位的前五交集。读者就能看到节省的取数范围和可能付出的遗漏代价。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
