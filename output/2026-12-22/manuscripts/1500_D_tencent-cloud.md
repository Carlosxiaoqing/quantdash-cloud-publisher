# 股票与ETF行情池合并：按证券代码计数，保留池来源与类型冲突

**一句话回答：** 以完整symbol标识证券，保留每次来自哪个查询池；名称相同不合并，代码跨池出现则保留观测并复核证券类型。

## 1. 把简称当键会制造两种错误

股票和ETF可能有相似或相同简称。按名称分组会把两只证券合成一行；反过来，同一代码从两个池出现，如果每行都计数，会把一只证券算成两只。报表必须区分证券身份、查询来源和观察次数，三者不能共用一列“数量”。

完整证券代码适合作为本地合并键，名称只是显示字段。查询池表示本次从哪里获得候选，不必然等于证券最终类型。若一个代码同时出现在股票和ETF候选里，应进入复核，而不是由最后一次请求覆盖前一次分类。

## 2. 按实际可用清单读取候选池

QuantDash的quotes.get接受universes或symbols，两者不能同时传，默认返回行情列表。CN_Stock、CN_ETF在本题作为候选池标识；执行前必须确认实际清单和账户授权，方法支持字符串不等于这些池对当前账户必然可用。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)

def fetch_pools(verified_universe_ids):
    # 标识来自已核实且获授权的池清单；不能默认当前账户可用。
    requested = {"CN_Stock": "stock", "CN_ETF": "etf"}
    if not set(requested).issubset(verified_universe_ids):
        raise ValueError("universe_not_verified")
    observations = []
    for pool in requested:
        rows = qd.quotes.get(universes=[pool])
        observations.extend({"pool":pool, "quote":row} for row in rows)
    return observations

# 取得实际可用池清单后才调用fetch_pools；本文不伪造核实结果。
```

两次查询顺序执行，不构成跨池同一时刻快照。每个quote的timestamp随观测保留，不能统一替换成任务时间。本文没有执行真实池请求，不声称股票与ETF字段完整度、数量单位、更新频率或覆盖完全相同。

## 3. 统计分母先说清楚

|统计项|计数依据|
|---|---|
|响应观测数|每次返回的观察记录|
|唯一证券数|不同完整symbol|
|单池候选数|该pool内唯一symbol|
|确认类型数|池预期与元数据一致且无冲突|
|待复核数|跨池矛盾、未知池或缺元数据|

元数据可用instruments.get按完整代码查询，并据symbol关联，不按列表位置。模型中type包含stock与etf，但某次响应是否有对应字段仍要检查。简称与行情ext.type缺失时不猜类型，更不能把None当成股票。

## 4. 完整的来源保留与去重示例

```python
from collections import defaultdict
from copy import deepcopy

EXPECTED = {"CN_Stock":"stock", "CN_ETF":"etf"}
def merge(observations, metadata):
    grouped = defaultdict(list)
    for item in observations:
        grouped[item["quote"]["symbol"]].append(deepcopy(item))
    result = []
    for symbol in sorted(grouped):
        items = grouped[symbol]
        pools = sorted({x["pool"] for x in items})
        types = {EXPECTED[p] for p in pools if p in EXPECTED}
        meta = metadata.get(symbol)
        reasons = []
        if len(types) != 1 or any(p not in EXPECTED for p in pools):
            reasons.append("pool_type_conflict")
        if meta is None or meta.get("symbol") != symbol or meta.get("type") not in types:
            reasons.append("metadata_missing_or_conflict")
        result.append({"symbol":symbol, "pools":pools,
                       "security_type":next(iter(types)) if len(types)==1 and not reasons else None,
                       "status":"review" if reasons else "confirmed",
                       "reasons":reasons, "observations":items})
    return result

# 不同证券同简称，仍是两行；同代码误入两池，仍只有一行但需复核。
obs = [{"pool":p, "quote":{"symbol":s, "timestamp":1000, "ext":{"name":"同名样本"}}}
       for p,s in [("CN_Stock","600000.SH"), ("CN_ETF","510000.SH")]]
meta = {s:{"symbol":s,"type":t} for s,t in [("600000.SH","stock"),("510000.SH","etf")]}
a = merge(obs, meta)
b = merge(obs+[dict(pool="CN_ETF", quote=obs[0]["quote"])], meta)
assert len(a) == 2 and all(x["status"] == "confirmed" for x in a)
assert len(b) == 2 and b[1]["status"] == "review"
assert len(b[1]["observations"]) == 2
print(a, b)
```

合成第一组不同代码共用“同名样本”，仍输出两行。第二组把股票代码又放入ETF池，不多算证券，但保留两条观察和pool_type_conflict。代码仅合并身份，不为冲突证券选择最新价格；如果需要价格，必须另行定义观察时间、质量和优先级政策，不能用执行顺序代替。

## 5. 让未确认项继续留在报表里

输出应保留所有证券和对应observations，确认分类和待复核分开展示。若同一池同一代码重复返回，唯一证券数不增加，但观察数应反映重复，并核对时间和版本。需要跨日比较时保存元数据观察时刻，不把今天的类型强加到所有过去日期。

这里不支持全市场覆盖、自动纠错或字段一致性保证；池权限不足时记录该池失败，而不把另一个池的结果冒充完整合集。数据保存与分享遵守授权，分类报表也不构成选股建议。身份清楚以后，价格、量和类型统计才能各自使用正确分母。

## 6. FAQ

**Q：1. 同简称是不是同一证券？**

**A：** 不是。身份应使用完整代码，简称可以重复或变化，只适合展示。

**Q：2. 代码跨池出现就直接删一条吗？**

**A：** 证券层面可按代码只计一次，但保留各来源观测和冲突原因，不能无声丢掉证据。

**Q：3. CN_ETF可以直接认定当前账户可用吗？**

**A：** 不能。先核实可用池和授权，查询失败就记录真实缺口，不把客户端接受字符串当作可用性证明。

## 7. 小结

证券按代码计数，观察按来源和时间保存，类型按证据确认。把这三层分开，才能既避免重复又不掩盖池之间的冲突。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
