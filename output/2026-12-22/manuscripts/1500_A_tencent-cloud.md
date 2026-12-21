# 盘口界面只看两档，存档仍要保留完整输入：分开原始层与展示层

**一句话回答：** 显示两档可以节省界面空间，但不应裁掉获授权存档中的其余档位；完整输入与派生视图用版本身份关联。

## 1. 一次切片可能抹掉未来复查的依据

界面只容得下两行买卖盘，于是程序把价格和数量都切成[:2]，再把这个对象存到文件。过几天研究需要查看第三至第五档，发现当时的输入已经丢了。问题不在界面简洁，而在把展示对象当成数据对象。

设计两层即可避免：第一层保存所接收的完整盘口及时间，第二层只引用第一层生成展示。派生视图可以重新构建，输入层不能被UI修改。是否可以保存、保存多久、能否分享仍由数据授权决定，完整保存不是授权豁免。

## 2. 批量接口的返回形态

QuantDash的depth.batch在所核对版本返回symbol到盘口字典的映射；单个盘口包含买卖价格数组、数量数组和毫秒timestamp。这里用两个代码说明输入形态，不代表真实数据已经获取，也不保证每个响应都有五档。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
books = qd.depth.batch(["600000.SH", "000001.SZ"], max_workers=1)
for symbol, book in books.items():
    print(symbol, book.get("timestamp"), len(book.get("bid_prices", [])))
# books 为 symbol -> 盘口字典；后续保存前还需核对授权和完整字段。
```

SDK按批处理请求不等于跨标的同一时刻快照。每只标的都必须保留自己的timestamp，不应用任务开始时间覆盖。接口叫五档也不代表任意深度，更不说明可以按任意历史时间恢复订单簿。

## 3. 原始层与视图层各自保留什么

|层次|必要内容|能否随界面裁剪|
|---|---|---|
|输入层|完整响应字段、真实timestamp、来源和观察身份|不能|
|派生层|前两档、请求显示层数、实际可用层数|可以重建|
|关联信息|输入内容摘要与转换版本|不能缺少|

价格和数量的位置必须保持关联，不能单独排序。原输入两档就只展示两档，零档就显示为空，不复制上一档凑五档。数量为0、字段为None和完全缺档也不相同；视图应保留这些差别，不为了绘图方便统一补0。

## 4. 完整的派生视图示例

```python
import json
import hashlib
from copy import deepcopy
from itertools import zip_longest

FIELDS = ["bid_prices", "bid_volumes", "ask_prices", "ask_volumes"]

def views(book, levels=2):
    if levels < 0:
        raise ValueError("negative_levels")
    raw = deepcopy(book)
    canonical = json.dumps(raw, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    result = {"symbol": raw["symbol"], "timestamp": raw["timestamp"],
              "input_sha256": digest, "levels_requested": levels}
    for side in ["bid", "ask"]:
        pairs = list(zip_longest(raw[side+"_prices"], raw[side+"_volumes"], fillvalue=None))
        result[side] = [dict(level=i+1, price=p, volume=v,
                            complete=p is not None and v is not None)
                        for i, (p, v) in enumerate(pairs[:levels])]
        result[side+"_observed_levels"] = len(pairs)
    return raw, result

# 5、2、0档都是合成样本；保留零量，不把它变成缺失。
for n in [5, 2, 0]:
    book = dict(symbol="600000.SH", timestamp=1000,
                bid_prices=[10-i/100 for i in range(n)], bid_volumes=[0]*n,
                ask_prices=[10.1+i/100 for i in range(n)], ask_volumes=[20]*n)
    before = deepcopy(book)
    raw, ui = views(book)
    assert book == before and raw == before
    assert len(ui["bid"]) == min(2, n) and len(raw["bid_prices"]) == n
    if ui["bid"]:
        ui["bid"][0]["volume"] = 999
        assert raw["bid_volumes"][0] == 0
    print(n, ui["input_sha256"], ui["bid_observed_levels"])
```

这里用规范JSON的SHA-256标识输入内容，不用它推断数据来自官方或没有缺项。deepcopy让UI修改不影响保存的输入。zip_longest保留价格数量不齐的位置，complete指出缺配对；请求两档不会反向裁剪raw。代码未进行真实存盘，也未执行合成断言。

## 5. 落盘与重建时的验收

实际系统先在授权范围内持久保存完整输入和元数据，再发布引用该输入的视图；中断时不能让视图指向一份从未保存的内容。重建时核对摘要、字段和转换版本，发现摘要不符则拒绝使用。视图不应包含密钥、Cookie或其他凭证。

归档完整性只针对已经收到的数据，不支持声称真实市场五档绝对完整。多个标的异步返回、接口延迟和空档编码需要独立说明。这里没有历史盘口、交易执行或数据再分发保证；研究者也不能仅凭多存三档推断市场流动性结论。

## 6. FAQ

**Q：1. 两档界面需要请求五次吗？**

**A：** 不需要按档位分别请求。使用实际响应派生两档视图，数量和权限以接口及账户为准。

**Q：2. 输入摘要能证明真实行情吗？**

**A：** 不能。它用于关联和检查本地内容是否变化，不证明上游真实性或覆盖完整。

**Q：3. 没有授权完整保存怎么办？**

**A：** 遵循授权允许的范围和期限，必要时只保留获准的派生记录，并明确未来复查能力受限。

## 7. 小结

展示裁剪只发生在派生层，获准保存的输入保留完整字段和真实时间。两层分开后，界面调整不会悄悄改变研究依据。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
