# Python因子排名可重现：同日特征、并列政策和缺值一起固定

**一句话回答：** 先确认每个分值来自同一研究日，再显式选择全部保留并列或固定名额；用完整代码作确定性次序，不让输入顺序决定名单。

## 1. 稳定排序不能替你决定业务政策

Python排序稳定意味着相等键保留输入次序，并不意味着输入次序有研究意义。API返回顺序、并发完成顺序或文件顺序变化时，同分边界就可能换人。若只写sort_values后head(10)，读者不知道第十名同分的人为何被排除。

将问题拆为三步：哪些记录有资格参与、同分如何编号、边界如何选择。本文使用竞争排名：两个第一之后下一名为第三；选择名单则单独决定。全保留并列可能超过名额，固定名额需要一个非经济性的确定次序，不能把代码顺序解释成更优信号。

## 2. 先从同日数据构建特征

QuantDash的klines.batch可显式请求日线、截止与复权，所核对实现以symbol映射到DataFrame。下面只展示少量候选数据的读取。实际特征计算应确认每股都有指定日期，不可各自拿末行后当同一天横向排名。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = qd.klines.batch(["600000.SH", "000001.SZ", "600519.SH"],
    period="1d", count=2, end_time=1797638400000,
    adjust="none", to_dataframe=True, max_workers=1)
# frames 是 symbol -> DataFrame；先核对共同研究日再计算特征。
for symbol, frame in frames.items():
    print(symbol, frame[["trade_date", "close"]].tail())
```

示例end_time是毫秒参数，不代表此次已执行或拿到这些股票。响应缺项、缺当日、收盘价无效时进入excluded。排名函数不是SDK内置能力；任何量价特征的定义、预热长度、复权和样本范围都需由研究者另行固定。

## 3. 输入与输出合同

|项目|本文规定|
|---|---|
|有效日期|严格等于expected_day|
|分值|有限数，None/NaN不参与|
|同分名次|竞争排名，共享名次|
|all_ties|边界同分全部纳入|
|fixed_count|按symbol次序截取固定名额|
|重复代码|拒绝，防止同股重复占位|

证券代码应是已确认的完整标识，包括市场后缀。不能用简称作次序，因为简称可能重名或变化；也不能用随机数打散同分而不保存种子与政策。若分值四舍五入后展示，要说明排名使用未舍入值还是展示值，否则肉眼同分可能名次不同。

## 4. 完整的确定性排名示例

```python
from math import isfinite

def ranking(rows, expected_day, limit, tie_policy):
    if limit < 1 or tie_policy not in {"all_ties", "fixed_count"}:
        raise ValueError("bad_policy")
    if len({r["symbol"] for r in rows}) != len(rows):
        raise ValueError("duplicate_symbol")
    valid, excluded = [], []
    for r in rows:
        value = r.get("score")
        if r["day"] != expected_day or not isinstance(value, (int, float)) or not isfinite(value):
            excluded.append(r["symbol"])
        else:
            valid.append(r)
    ordered = sorted(valid, key=lambda r: (-r["score"], r["symbol"]))
    ranks = {r["score"]: 1+sum(x["score"] > r["score"] for x in ordered) for r in ordered}
    if tie_policy == "fixed_count":
        selected = ordered[:limit]
    else:
        cutoff = ordered[min(limit, len(ordered))-1]["score"] if ordered else None
        selected = [r for r in ordered if r["score"] >= cutoff]
    return [{**r, "rank": ranks[r["score"]]} for r in selected], sorted(excluded)

# 合成分值；不代表行情因子或推荐名单。
rows = [dict(symbol=s, day="2026-12-18", score=v) for s,v in
        [("600000.SH", 2.0), ("000001.SZ", 2.0), ("600519.SH", None)]]
a = ranking(rows, "2026-12-18", 1, "fixed_count")
b = ranking(list(reversed(rows)), "2026-12-18", 1, "fixed_count")
assert a == b and a[0][0]["symbol"] == "000001.SZ"
assert len(ranking(rows, "2026-12-18", 1, "all_ties")[0]) == 2
print(a)
```

在合成材料中两只股票同分，固定名额政策按代码决定输出，反转输入依然一致；全部并列政策则输出两只。缺值明确列到排除名单，绝不先填成0。若真实因子允许负分，0本来可能比负分高，因此缺失填0会改变研究结果。

## 5. 验收从名单和排除原因开始

对多种输入排列应得到相同结果；同分边界、全缺值、重复代码、日期不一致和名额大于有效数都要检查。报告同时列出有效数、排除数、同分政策、名次算法和研究日期，便于解释人数为何超出或少于目标。

本文不支持以排名高低给出收益承诺或买卖建议。自选池本身会带来选择偏差，使用今天名单研究过去也可能产生幸存者偏差。确定性只保证相同输入和规则产生同一结果，不能证明分值定义正确、数据完整或策略具有预测力。

## 6. FAQ

**Q：1. 并列一定要全部保留吗？**

**A：** 取决于研究设计。固定名额和全部保留都可行，但需要事先声明，不能看结果临时改。

**Q：2. 为什么缺失不能当0？**

**A：** 0可能是合法分值，会参与排序并超过负分。缺失表达未知，应该独立排除或使用另有依据的处理政策。

**Q：3. 同分按代码截取有投资含义吗？**

**A：** 没有。它只是为了确定性设置的次序，不能将其解释成优劣判断。

## 7. 小结

把资格、名次和边界选择拆开，输入顺序就不会替你决定名单。稳定结果是研究的基础条件，而不是策略有效性的证据。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
