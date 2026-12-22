# 两次快照时间一样、价格不一样，应该相信哪一次？

**一句话回答：** 先不要选“后到的那条”；相同时间下的不同内容需要保留证据，接收顺序不是价格正确性的证明。

## 1. 直接覆盖会让问题再也无法解释

假设第一次看到10，过一会儿看到10.1，但两条行情时间完全相同。若系统自动覆盖，昨天的报告可能使用10，今天重跑却得到10.1，数据文件上又找不到前一个版本。程序没有报错，研究依据却发生了变化。

我会先问两件事：时间有没有被本地截断，内容有没有经过不同变换？排除这些本地因素以后，也只能说观察到冲突，不能立即给上游原因下结论。保留两个版本的成本，通常比事后猜测变化来源小得多。

## 2. 接口时间和电脑收到的时间不能互换

QuantDash快照提供symbol与毫秒timestamp等字段。下面的代码保留完整代码和接口时间，密钥从环境读取，不在示例中写具体值。它只是一条调用路径，当前没有联网执行。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["600000.SH"])
for row in rows:
    print({k: row.get(k) for k in ["symbol", "timestamp", "last_price", "volume"]})
```

一秒取一次数据不意味着可以把事件时间也降成秒。两条毫秒不同的记录可能被截成同一个整数，造成“同时间不同价”的假象。本地接收时刻另存，表示观察发生在何时，不能拿来替换行情字段，更不能叫作交易所时间。

## 3. 比“覆盖还是丢弃”更有用的分类

|问题|记录方式|
|---|---|
|是不是同一事件位置|完整symbol加毫秒timestamp|
|是不是同一内容|固定字段与规范表示后判等|
|是不是比已见事件更旧|单独标记late|
|程序先后看到了什么|递增观测序和本地接收记录|

相同事件的相同内容可以不重复存一份大对象，但观察日志仍有价值。内容不同就形成版本集合。这样“晚到的旧记录”和“同键的新内容”不必被迫塞进同一个状态，也不会让前者把当前展示倒退。

## 4. 一个不会悄悄抹掉版本的例子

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

四次合成观察依次覆盖首次、重复、冲突和迟到。相同键下保留两份内容，高水位仍是2000。代码中的local-1等仅是本地观测标签，不是实际接收时间；实际落地应采用可信时钟，并让观察序在恢复后继续。这里没有进行行情或数据库实测。

## 5. 保存了冲突，不等于已经解决冲突

展示层可以有自己的选用政策，研究快照也可以冻结某个版本；两者都应指向明确内容。若需要“最新观察优先”，把它写成可追溯规则，而不是通过数据库默认覆盖完成。版本无法解释时，相关指标可以暂停计算。

这套方法不支持推断哪一家数据源有故障，也不保证快照时效。内容一致仅说明本地表示一致，不能证明行情没有变化。并发写入、异常未来时间、版本清理与存储许可还需要单独设计，不能把这个内存示例称为完整生产存储。

## 6. FAQ

**Q：1. 我只关心屏幕上的最新价，还要存旧版吗？**

**A：** 可以只展示一个版本，但应保留选择依据和必要冲突记录，否则屏幕变化无法复查。

**Q：2. 收到更旧时间的记录代表异常吗？**

**A：** 只说明相对本地已见高水位较旧。原因可能多样，应记录迟到而非直接判断接口故障。

**Q：3. 摘要相同能不能证明真实？**

**A：** 内容摘要用于本地关联和变化检查，不能证明数据来源、覆盖或真实性。

## 7. 小结

先让证据完整，再决定采用哪版。事件时间不替接收时间作证，后到也不替正确性作证。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
