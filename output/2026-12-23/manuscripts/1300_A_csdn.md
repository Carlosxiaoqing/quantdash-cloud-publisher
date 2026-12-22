# 行情快照同一时间戳出现不同价格：保留版本，不自动覆盖

**一句话回答：** 相同symbol和毫秒timestamp只能建立关联；内容不同就保留冲突版本，不能仅凭后到顺序自动覆盖历史。

## 1. 同一个键不等于同一个观察

轮询快照时，两次响应可能携带相同的事件时间，却有不同的价格或其他字段。如果存储使用主键冲突就更新，第一次看到的内容会消失，后续研究无法解释当时使用了哪个版本。简单改成保留第一次也不充分，因为第二版可能包含需要核查的变化。

先拆开三个概念：行情事件时间、本地接收次序、响应内容。事件键用于关联，接收次序描述程序何时看到，内容身份用于判定是否重复。三者共同保留，才能讨论后续版本政策；不能把本地现在的时刻写回timestamp来假装是一条新行情。

## 2. 按实际字段读取，别先丢掉毫秒

配置quantdash及环境变量QUANTDASH_API_KEY后，可用下面的调用框架。Quotes.get默认返回列表，timestamp以毫秒表示，symbol是完整市场代码。这里只展示字段读取，没有执行行情请求或形成任何实测结果。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["600000.SH"])
for row in rows:
    print({k: row.get(k) for k in ["symbol", "timestamp", "last_price", "volume"]})
```

若轮询间隔为一秒，事件键仍应保留接口给出的毫秒值。先除以1000再转整数，会把本来不同的事件并到同一秒，制造人工冲突。价格比较还要明确字段集合与数值表示；完整响应变化和只看last_price变化，回答的是不同问题。

## 3. 状态机把重复和迟到分开

|状态|判定|处理|
|---|---|---|
|new|首次看到事件键的内容|存入版本集合|
|duplicate|事件键与规范内容都相同|不新增内容版本，保留观察记录|
|conflict|事件键相同但内容不同|保留两版，等待政策|
|late=True|事件时间早于当前高水位|不让当前指针倒退|

迟到是独立标记，一条旧记录也可能重复或冲突。高水位只反映已见过的最大事件时间，不证明数据完整或最新。若时间戳异常跳到未来，还需单独校验；本文示例以外层已核实字段和时间单位为前提。

## 4. 完整的版本保留代码

```python
import json
from copy import deepcopy

class Observations:
    def __init__(self):
        self.events, self.high_water, self.audit = {}, {}, []

    def add(self, payload, received_at):
        row = deepcopy(payload)
        key = (row["symbol"], row["timestamp"])
        content = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
        versions = self.events.setdefault(key, {})
        late = key[1] < self.high_water.get(key[0], key[1])
        state = "duplicate" if content in versions else "conflict" if versions else "new"
        versions.setdefault(content, row)
        self.high_water[key[0]] = max(key[1], self.high_water.get(key[0], key[1]))
        item = dict(sequence=len(self.audit)+1, received_at=received_at,
                    symbol=key[0], event_timestamp=key[1], state=state, late=late)
        self.audit.append(item)
        return item

# 合成输入，毫秒事件键与本地观测序是两种时间证据。
store = Observations()
a = {"symbol":"600000.SH", "timestamp":2000, "last_price":10}
x = store.add(a, "local-1")
y = store.add(dict(a), "local-2")
z = store.add({**a, "last_price":10.1}, "local-3")
w = store.add({**a, "timestamp":1000}, "local-4")
assert [x["state"], y["state"], z["state"]] == ["new", "duplicate", "conflict"]
assert w["late"] and len(store.events[("600000.SH",2000)]) == 2
assert store.high_water["600000.SH"] == 2000
print(store.audit)
```

这里用规范JSON内容直接判等，避免只比较价格遗漏其他字段。实际大规模存储可以用内容摘要辅助索引，但仍要保存输入与版本关系，不能把摘要当成上游真实性证明。示例只在内存中运行逻辑，未做磁盘持久化或并发事务；真实数据库需把版本写入和观察日志放在受控事务内。

## 5. 需要自动选用时，再定义独立政策

可用于当前展示的版本不等于可以改写历史研究输入。若合同允许采用最新观察，应保存选择依据和版本号；若没有确认修订规则，冲突数据不进入依赖确定价格的计算。老记录到达时追加观察，不把最新事件指针改回过去。

本地检测不支持判断冲突来自交易所、服务修订、缓存还是程序变换，更不能据此评价某个接口线上质量。重启恢复时同时恢复版本集合和高水位，按授权保存必要字段，不保留密钥或凭证。

## 6. FAQ

**Q：1. 同时间后到的一条一定更可靠吗？**

**A：** 没有这种保证。后到只是本地观察顺序，是否具有替代效力需要明确的修订合同。

**Q：2. 同价格就能去重吗？**

**A：** 要看定义。若成交量等字段变化，完整快照仍不同；应固定比较字段及规范化版本。

**Q：3. 迟到数据应该删掉吗？**

**A：** 可以不用于当前展示，但保留其观察与版本关系有助复查，不能靠删除掩盖顺序问题。

## 7. 小结

把事件关联、内容版本和接收次序分别保存，重复不膨胀，冲突不消失，迟到也不会倒退当前指针。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
