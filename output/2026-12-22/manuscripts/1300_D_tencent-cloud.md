# 盘口负价差先做交叉检查：普通、锁住、交叉与缺边分开

**一句话回答：** 卖一减买一为负时只说明观察到交叉盘口，不能证明存在可执行套利；先确认同一快照、档位顺序和两边有效性。

## 1. 价差符号不能代替交易判断

看板常把价差画成一个数字，负数时再用醒目颜色提示。问题是这个数字可能来自两个不同时间的缓存，也可能来自缺边补零，甚至来自错误排序。即使来自同一个响应，也不能据此断定订单可以在两个价格立即成交。

应先分辨四类观察状态：正常正价差、买卖同价、买一高于卖一、至少一边缺少可用首档。分类只描述输入，不能自动归因于竞价、链路延迟、交易机制或数据错误；一次响应没有足够证据说明原因。

## 2. 接口调用只取同一个快照

QuantDash的depth.get读取单个标的盘口，所核对返回结构包含买卖价格数组、数量数组及毫秒timestamp。SDK示例按索引表示档位；在具体账户数据接入时还应核对首档及方向，不应先重新排序价格后让数量沿用旧顺序。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
snapshot = qd.depth.get("600000.SH")
print({k: snapshot.get(k) for k in
       ["symbol", "timestamp", "bid_prices", "bid_volumes", "ask_prices", "ask_volumes"]})
```

打印字段是教学观察方式，正式日志还需遵循数据使用授权。代码不包含密钥值，凭证只从环境读取。本文没有执行真实盘口请求，不声称某个账户五档齐全或更新频率达标。数组长度和数量单位都应由实际合同确认。

## 3. 先确定可用首档的含义

|类别|本地条件|说明|
|---|---|---|
|normal|ask1大于bid1|正价差观察|
|locked|ask1等于bid1|同价观察，不代表成交保证|
|crossed|ask1小于bid1|交叉观察，需复核|
|missing_side|首档不完整或无有效量|不计算数值|
|unknown|档位顺序未确认|不做符号分类|

这里把正价格、正数量且两数组长度相等定义为可用首档。这是保守的本地门禁，并非对所有市场空档编码的官方声明。数量为零不等于字段缺失，两者都要保留；如果服务另有空档约定，应核实后形成独立版本。

## 4. 完整的四类分类器

```python
from decimal import Decimal

def top(side_prices, side_volumes):
    if not side_prices or not side_volumes:
        return None
    if len(side_prices) != len(side_volumes):
        return None
    price, volume = side_prices[0], side_volumes[0]
    if price is None or volume is None:
        return None
    p, v = Decimal(str(price)), Decimal(str(volume))
    return (p, v) if p.is_finite() and v.is_finite() and p > 0 and v > 0 else None

def spread_state(book, order_verified):
    if not order_verified:
        return {"state": "unknown", "timestamp": book["timestamp"]}
    bid = top(book.get("bid_prices", []), book.get("bid_volumes", []))
    ask = top(book.get("ask_prices", []), book.get("ask_volumes", []))
    if bid is None or ask is None:
        return {"state": "missing_side", "timestamp": book["timestamp"], "spread": None}
    spread = ask[0]-bid[0]
    state = "normal" if spread > 0 else "locked" if spread == 0 else "crossed"
    return {"state": state, "timestamp": book["timestamp"], "spread": str(spread)}

# 单响应、各一档的合成输入；不表示真实盘口。
base = {"symbol": "600000.SH", "timestamp": 1000,
        "bid_prices": [10], "bid_volumes": [20], "ask_volumes": [30]}
books = [{**base, "ask_prices": [p]} for p in (10.1, 10, 9.9)]
books.append({**base, "ask_prices": [], "ask_volumes": []})
results = [spread_state(b, True) for b in books]
assert [r["state"] for r in results] == ["normal", "locked", "crossed", "missing_side"]
print(results)
```

Decimal在这里用于对已读入数字的十进制展示进行运算，不会恢复网络JSON解析前可能丢失的精度。示例无阈值容差，正式系统应依据已核实tick_size决定是否需要规范化；不能随意四舍五入让交叉变正常。买卖来自book同一个对象，timestamp随结果一起返回。

## 5. 告警应该告诉人检查什么

交叉时保存标的、时间、完整响应身份、两边首档、门禁政策和当前状态。后续观察可以作为新的版本对比，不能覆盖之前证据后声称异常从未发生。如果两个缓存时间不同，先标时间不一致，不把它送进上述四类的正常分类。

缺边不自动认定停牌，负价差也不支持直接自动下单。可用性还受到延迟、账户、交易规则、订单执行和费用影响，本文没有验证这些条件。用途限于本地研究与数据质量排查，盘口数组也不等于任意深度或历史订单簿服务。

## 6. FAQ

**Q：1. 负价差能否显示为零避免误报？**

**A：** 不能静默改值。保留crossed状态和实际差值，显示层可以提示待核查，但不篡改输入。

**Q：2. 没有卖一时减零行不行？**

**A：** 不行。缺边应输出缺失状态和空价差，零会制造错误符号。

**Q：3. 同一响应是否证明两边可立即成交？**

**A：** 不能。它有助于消除本地拼接不同响应的问题，但执行可能性仍需独立证据。

## 7. 小结

价差是观察值，状态是解释边界。先把同快照、首档和缺失检查做好，再讨论异常原因，不能把交叉读成交易机会。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
