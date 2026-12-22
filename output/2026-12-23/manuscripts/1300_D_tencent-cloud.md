# 跨市场日线存储别用region作主键：完整代码、口径与元数据分层

**一句话回答：** region适合分组，不足以标识证券；存储键应保留完整symbol及价格口径，exchange和type作为有时点的元数据关联。

## 1. 区域聚合不该发生在输入层

把CN、US、HK当成数据身份，会让同区域的不同证券互相覆盖。即使保留数字裸码，同一串字符在不同交易所也可能指向不同对象。再将ETF和股票都归到“某地区”，资产类型也会失去区别。

应先保存最细的输入身份，再在查询或报表层做region汇总。聚合结果可以只显示地区，但必须能追溯到参与的证券代码与观察。不能为了表格整齐，先把原始层压成三行再希望以后恢复细节。

## 2. 用实际接口字段建立关联

QuantDash的instruments.get传列表时返回元数据列表，包含symbol、region、exchange、type等字段；日线batch按证券返回数据。下面固定周期和复权，展示两层读取关系。真实执行还需要环境密钥、账户权限和日期范围检查。

```python
import os
from quantdash import QuantDash

def metadata_and_prices(symbols, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    metadata = qd.instruments.get(symbols)
    prices = qd.klines.batch(symbols, period="1d", count=5,
        end_time=end_ms, adjust="none", to_dataframe=True, max_workers=1)
    return metadata, prices
# 按完整symbol关联，列表位置、region与简称都不替代证券身份。
```

必须按symbol关联，不依赖列表顺序，缺一项时不能让其他证券错位。exchange在所读模型中是字符串，其具体值需要实际证据；本文的合成TEST_SH等不会当作产品枚举。当前元数据也不是证券历史身份档案，观察时点应另存。

## 3. 键、属性与分组各有职责

|信息|角色|是否可替代主键|
|---|---|---|
|完整symbol|当前输入证券标识|作为身份组成部分|
|日期、period、adjust|价格观察口径|需要共同保留|
|exchange、type|市场与资产属性|不能靠猜补齐|
|region|分析分组标签|不能独立标识证券|
|观察版本|修订追溯|跨版本需有政策|

示例键不包含版本，因此同键重复直接拒绝，实际存储应有版本表或显式冲突机制。不能同键最后写入就覆盖。type未知时价格仍可在未分类层保留，但不自动算进股票统计。

## 4. 完整的存储和地区汇总示例

```python
from copy import deepcopy
from collections import defaultdict

def store_rows(observations, metadata):
    stored = {}
    for item in observations:
        row = deepcopy(item)
        key = (row["symbol"], row["day"], row["period"], row["adjust"])
        meta = metadata.get(row["symbol"])
        valid = meta is not None and meta.get("symbol") == row["symbol"]
        row["region"] = meta.get("region") if valid else None
        row["exchange"] = meta.get("exchange") if valid else None
        row["security_type"] = meta.get("type") if valid else None
        row["metadata_status"] = "known" if valid and all(
            row[k] is not None for k in ["region","exchange","security_type"]) else "unknown"
        if key in stored:
            raise ValueError("duplicate_key_requires_version_policy")
        stored[key] = row
    groups = defaultdict(list)
    for row in stored.values():
        groups[row["region"] or "unknown"].append(row["symbol"])
    return stored, dict(groups)

# 虚构代码X的裸码相同、地区相同但后缀不同；第三行缺证券类型。
obs = [dict(symbol=s, day="2026-12-18", period="1d", adjust="none", close=10)
       for s in ["X.SH","X.SZ","Y.HK"]]
meta = {s:dict(symbol=s,region=r,exchange=e,type=t) for s,r,e,t in
        [("X.SH","CN","TEST_SH","stock"),("X.SZ","CN","TEST_SZ","stock"),
         ("Y.HK","HK","TEST_HK",None)]}
rows, groups = store_rows(obs,meta)
assert len(rows) == 3 and len(groups["CN"]) == 2
assert rows[("Y.HK","2026-12-18","1d","none")]["metadata_status"] == "unknown"
print(groups)
```

三条人工记录全部保留，同裸码、同地区、不同后缀也不会覆盖。第三条缺type，metadata_status为unknown，地区仍可作为已知属性展示，证券类型统计则应将它留在未知组。groups保留成员代码，能够追溯CN两项来自谁，而不是只存一个数字2。

## 5. 数据库之外还需元数据版本

如果同一代码之后换了公司、交易所或证券类型，当前symbol不足以证明跨全部历史是同一对象。应将外部身份沿革、生效区间和获知时间单独管理，不用今天的属性覆盖早期记录。数据库主键不能解决所有历史身份问题。

本文不支持从region推导交易时段、手数、币种或可下单规则，也不承诺各资产字段齐全相同。汇总时披露未知属性、缺日期及冲突记录，按授权保存输入和元数据，才能避免“统一接口”被误解成“所有证券完全同质”。

## 6. FAQ

**Q：1. 用裸码加region够了吗？**

**A：** 未必。同区域内也有不同交易所和类型，完整代码及口径应保留，历史身份还要另核实。

**Q：2. type缺失就删除价格吗？**

**A：** 可保留价格与未知标签，避免数据丢失；依赖确认类型的统计应排除或单列。

**Q：3. region能否用来做报表总计？**

**A：** 可以作为分析维度，但聚合前应保留细项并说明币种、类型和口径，不能直接把不同单位相加。

## 7. 小结

输入先保留证券与观察身份，汇总随后进行。地区、交易所和类型的已知与未知都可追溯，跨市场存储才不会被简单标签压平。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
