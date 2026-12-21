# Notebook历史线防混接：把复权、粒度和数据版本放进对象合同

**一句话回答：** 每次查询显式传adjust，并把证券、周期、截止与版本绑定在对象上；只有合同相同的数据才允许追加。

## 1. 变量名为什么不够可靠

在长会话里，df今天代表不复权价格，下一次运行又代表后复权。列名仍是close，类型仍是DataFrame，concat不会提醒口径改变。图上出现一次大跳跃后再查，很难判断来自市场、复权还是执行顺序。

防错位置应在数据进入内存时，而不是画图前人工回忆。给每份结果一个明确合同，并让所有合并入口强制比较。变量可以重命名，但合同随数据流动。一个单独贴在图例上的字符串没有约束力，因为旧图例也可能被新变量复用。

## 2. 两次查询都显式指定复权

下面使用QuantDash获取相同标的和研究截止下的两种表示。安装quantdash并在环境中设置QUANTDASH_API_KEY。示例不说明两个序列价格倍率，也不声称当前账户的复权数据完整。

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

源码核实get会将显式adjust传给接口。返回DataFrame包含价格和日期，但不自动携带本文设计的合同对象，因此调用方必须从真实请求参数绑定元数据。不能查询后随手把adjust列填成希望看到的口径。

## 3. 合并身份和查询证据分层保存

|元数据|合并要求|
|---|---|
|symbol|相同完整代码|
|period|相同时间粒度|
|adjust|相同复权方式|
|cutoff_ms|相同研究截止|
|version|同一已确认观察版本|
|start/count|保留各段查询证据，可不同|

截止相同仍可能在两次取数间发生修订，所以本例额外要求同一版本。版本是本地保存的输入身份，不是服务自动颁发的修订号。要跨截止或版本追加，应显式核对重叠区并建立新版本，不能简单去掉字段让比较通过。

## 4. 完整的对象与合并门禁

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

例子用不可变数据类保存合同，价格行也转为嵌套元组，避免仅冻结最外层却留下可修改字典。两种复权无论先后都拒绝；同合同重叠行价格不同也拒绝，杜绝keep="last"悄悄覆盖。实际转换DataFrame时应逐行校验、排序并处理重复；示例timestamp只是合成键。

## 5. 如何修改分析而不污染旧结果

建议notebook只负责展示，查询函数返回有合同的对象，计算函数接收对象并将合同写入结果。想看另一种复权就创建新对象和独立图，不覆盖缓存目录。任务重启时同时读数据和元信息，缺一份就拒绝恢复。

本地门禁不支持把一条复权曲线自动变成另一条，也不能用一个常数比率完成跨除权日转换。真正转换需要已核实的因子与基准。如果查询本身不足、数据修订或合同标签误写，类型封装仍可能失败；因此请求参数和原始响应身份必须可追溯，不能把封装当成数据真实性保证。

## 6. FAQ

**Q：1. DataFrame.attrs能代替封装吗？**

**A：** 可以辅助记录，但有些变换可能丢失或不检查attrs。关键是所有合并入口强制比较，而不只是存一份字典。

**Q：2. 不同截止一定不能拼吗？**

**A：** 可以设计专门的核验流程，再建立新的完整版本；本文通用追加函数保守拒绝跨截止混接。

**Q：3. 同名列为什么不能直接对齐？**

**A：** 列名描述字段，不描述复权、范围及观察版本。相同close列可能有不同经济含义。

## 7. 小结

把查询口径变成随数据同行的合同，在合并入口执行检查，才能让notebook重跑顺序不再决定价格序列含义。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
