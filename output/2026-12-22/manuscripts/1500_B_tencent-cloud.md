# 五档价格数量不齐时别用zip截断：按位置保留缺配对档位

**一句话回答：** 同侧价格与数量必须保留位置关系；长度不齐时留下缺配对标记，不能用zip静默丢行，也不能把未知数量填成零。

## 1. 少一个数量会怎样改变观察

普通zip取最短数组长度。买价三项、买量两项时，第三个价格会从展示中消失。报表看似只有两档，却没有任何提示说明第三个价格曾经出现。更危险的补救是把缺量填成0，这会将未知解释成确知没有挂量。

正确的数据模型应同时表示“这一侧观察到几个位置”“每个位置有哪些字段”“哪些位置需要复核”。价格数量必须一起移动，不能分别排序后重新zip。另一侧数据完整时可以独立展示，但整个快照仍需带复核状态。

## 2. 核对批量返回再建立局部门禁

QuantDash的depth.batch在所读版本返回证券代码到MarketDepth的映射，字段包括四个价格数量数组和timestamp。以下代码只打印长度以便核对，不表示线上接口出现过数组错误，也不构成一次实际请求。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
books = qd.depth.batch(["600000.SH", "000001.SZ"], max_workers=1)
for symbol, book in books.items():
    print(symbol, {k: len(book.get(k, [])) for k in
          ["bid_prices", "bid_volumes", "ask_prices", "ask_volumes"]})
```

SDK并没有替本文补齐缺配对元素。调用方应检查单标的返回是否存在、四个字段是否为数组、时间戳是否符合毫秒合同。本文完整例子假定字段已经进入数组类型，只处理位置配对与数值门禁，不把未做的外层schema校验冒充已完成。

## 3. 三种状态不可折叠

|位置状态|数据表示|展示处理|
|---|---|---|
|complete|价格与数量存在且满足本地数值规则|按输入次序显示|
|missing_pair|一项缺失或None|保留档位，空字段不计算|
|invalid_value|两项存在但数值非法|保留证据并标复核|

数量为零是一条明确观测，本例保留为0；缺数量则为None。单位未核实时只显示接口数值，不自行乘100或标“手”。完整配对也不意味着该位置可立即成交，本文只讨论数据结构的完整性。

## 4. 完整的位置对齐代码

```python
from itertools import zip_longest
from copy import deepcopy
from math import isfinite

MISSING = object()
def align(prices, volumes):
    result = []
    for i, (p, v) in enumerate(zip_longest(prices, volumes, fillvalue=MISSING), 1):
        missing_p, missing_v = p is MISSING or p is None, v is MISSING or v is None
        finite_p = not missing_p and isinstance(p, (float, int)) and isfinite(p) and p > 0
        finite_v = not missing_v and isinstance(v, (float, int)) and isfinite(v) and v >= 0
        status = "missing_pair" if missing_p or missing_v else "complete" if finite_p and finite_v else "invalid_value"
        result.append({"level": i, "price": None if p is MISSING else p,
                       "volume": None if v is MISSING else v, "status": status})
    return result

def inspect(book):
    raw = deepcopy(book)
    sides = {s: align(raw[s+"_prices"], raw[s+"_volumes"]) for s in ["bid", "ask"]}
    return {"symbol": raw["symbol"], "timestamp": raw["timestamp"], "sides": sides,
            "review_required": any(x["status"] != "complete" for a in sides.values() for x in a)}

# 买侧少一项数量，卖侧完整；零量仍作为明确零量保留。
book = dict(symbol="600000.SH", timestamp=1000,
            bid_prices=[10, 9.99, 9.98], bid_volumes=[20, 0],
            ask_prices=[10.01, 10.02], ask_volumes=[30, 40])
result = inspect(book)
assert len(result["sides"]["bid"]) == 3
assert result["sides"]["bid"][2]["volume"] is None
assert result["sides"]["bid"][1]["volume"] == 0
assert all(x["status"] == "complete" for x in result["sides"]["ask"])
assert result["review_required"]
print(result)
```

MISSING哨兵区分数组较短与已有位置，但统一对外输出空字段以便序列化，同时status保留异常。实际审计还可加上原数组长度和缺失来源。第三个买价不丢，第二个买量0不被误判缺失，卖侧两项保持完整；本例完全是合成材料。

## 5. 后续计算必须尊重复核状态

如果策略要计算某档买卖量比，应先要求所需位置完整且分母满足条件；不能只过滤空量，再把第三档价格挪到第二档。若要显示“完整档数”，应同时显示观察位置总数，避免三项中一项待审被误读成只观测两档。

报错时保存输入身份和时间，不擅自交换、插值或重复上一档。没有证据时不能断言是接口故障，因为也可能是本地变换、缓存或类型处理造成。此检查不支持恢复历史盘口、推断订单意图或解释数量单位，保存和分享仍以授权为前提。

## 6. FAQ

**Q：1. 缺数量为什么不填0？**

**A：** 0表达确定的零量，缺失表达未知。两者在统计和告警中应有不同处理。

**Q：2. 能否直接丢弃整个快照？**

**A：** 依业务需求可以，但应保存拒绝原因。只读展示可保留完整另一侧，任何依赖缺项的计算则不得放行。

**Q：3. 价格数组能先排序吗？**

**A：** 若排序必须把同位置的完整记录一起移动，并有明确档位合同；不能只排序价格留下数量。

## 7. 小结

保留位置、保留未知、保留另一侧的独立状态。先让缺配对可见，再决定哪些统计可以使用，才能避免展示代码改写观察结果。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
