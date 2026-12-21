# 同一个notebook重跑后曲线断了，先查是不是混了复权口径

**一句话回答：** 如果两个close列分别是不复权和后复权，它们不应被当成一条连续价格线；相同变量名无法证明兼容。

## 1. 重跑顺序有时比代码本身更隐蔽

notebook允许先执行下面的单元，再回来改上面的参数。一个变量被赋值之后，旧单元可能还保留对它的解释。数据类型、索引和列名都对，图却已经不是想象中的那种价格表示。此时直接归因于SDK，会错过最需要检查的内存状态。

我的建议是给数据一个身份证：哪只证券、什么周期、哪种复权、哪个研究截止以及哪一份输入版本。后面的函数读身份证，而不是相信变量叫raw还是adjusted。两份数据能不能合并应是明确判断，不应靠绘图时有没有明显跳点来发现。

## 2. 先把默认值从实验里拿走

QuantDash日线方法允许显式填写adjust。以下路径分别请求两种口径，真实运行前须准备环境密钥及权限。代码没有执行结果，不能从这里判断复权倍率或可查范围。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
common = dict(period="1d", count=30, end_time=1797638400000, to_dataframe=True)
unadjusted = qd.klines.get("600000.SH", adjust="none", **common)
backward = qd.klines.get("600000.SH", adjust="backward", **common)
print(len(unadjusted), len(backward))
# 两个对象独立保存和绘图，不按变量名判断它们是否兼容。
```

两种结果可以分别展示，用于研究价格表示的影响；这与把两段接成同一条线不同。数据加载时保存实际请求参数，避免后面拿到一个裸DataFrame就失去来源。SDK没有自动替本文建立本地合同，封装是调用方的责任。

## 3. 先决定何种差异可以接受

|差异|普通追加如何处理|
|---|---|
|证券不同|拒绝|
|分钟与日线不同|拒绝|
|复权不同|拒绝|
|研究截止不同|进入专门核验流程|
|观察版本不同|先查修订和重叠区|
|只是范围分段|合同相同且重叠无冲突才可合并|

严格一些可能让操作多一步，但能让错误在画图之前暴露。尤其不要在报错后把复权字段直接改名，这相当于换标签，没有改变价格。对确有需求的转换，应生成一份新对象和转换证据。

## 4. 一个会拒绝混合的最小实现

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Contract:
    symbol: str
    period: str
    adjust: str
    cutoff_ms: int
    version: str

@dataclass(frozen=True)
class Series:
    contract: Contract
    rows: tuple  # 每项为 (timestamp, close) 的不可变元组。

def append_series(left, right):
    if left.contract != right.contract:
        raise ValueError("incompatible_price_contract")
    data = dict(left.rows)
    if len(data) != len(left.rows):
        raise ValueError("duplicate_left_timestamp")
    for ts, price in right.rows:
        if ts in data and data[ts] != price:
            raise ValueError("conflicting_overlap")
        data[ts] = price
    return Series(left.contract, tuple(sorted(data.items())))

raw = Contract("600000.SH", "1d", "none", 2000, "snapshot-1")
adj = Contract("600000.SH", "1d", "backward", 2000, "snapshot-1")
a, b = Series(raw, ((1000, 10.0),)), Series(adj, ((2000, 50.0),))
# 合成价格。交换运行顺序仍应拒绝混合。
for x, y in [(a, b), (b, a)]:
    try:
        append_series(x, y)
    except ValueError as e:
        assert str(e) == "incompatible_price_contract"
    else:
        raise AssertionError("mixed_contract_accepted")
print(append_series(a, Series(raw, ((2000, 10.2),))))
```

合成例子中特意让两份对象在不同时间有价格，这样错误不会被时间戳冲突提前挡住，能真正检查复权门禁。交换输入顺序仍然拒绝，说明结果不依赖哪一个单元最后执行。同一合同出现不同重叠值时也失败，提醒使用者处理版本冲突。

## 5. 让计算结果也带上这份身份

不仅价格缓存需要合同，移动均线、收益率、图和导出的表格也要关联输入。重开程序加载旧指标时，先比较合同；用户只改显示范围可以复用同一输入，改复权则重新核查依赖。不要把旧指标贴到新曲线上。

这套封装不支持证明行情正确，更不是复权转换算法。价格调整可能与因子和基准有关，不能在不核实的情况下除一个常数就称完成转换。先保留两份独立结果，再决定研究要使用哪一份，通常比修补一条已混合的曲线更可靠。

## 6. FAQ

**Q：1. 我只要每次重启内核就行了吗？**

**A：** 重启能减少残留状态，但文件缓存和加载顺序仍可能混口径，数据身份与合并检查仍有价值。

**Q：2. 同一复权两次查询也会冲突吗？**

**A：** 可能出现范围、截止或数据修订差异。本文同时检查观察版本及重叠价格，不能只比adjust。

**Q：3. 画两张图是否就不用元数据？**

**A：** 仍需标注各自证券、复权和时间范围，否则独立图也可能被错误比较。

## 7. 小结

让数据说明自己，而不是让变量名替它作证。明确的合同和拒绝路径可以把长会话里的口径混乱变成可定位的错误。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
