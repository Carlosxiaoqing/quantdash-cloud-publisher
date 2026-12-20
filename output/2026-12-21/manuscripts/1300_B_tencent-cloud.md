# 股票名称表迁移：代码作键，改名事件与当前展示分开存

**一句话回答：** 以明确代码维持记录身份，当前名称只作展示；历史名称需要单独的出处、生效日和获知时点，不能由今天的name反写过去。

## 1. 一张当前名称表不等于名称历史

若行情、研究标签和文件目录都靠公司全称连接，改名会使旧记录看起来失去对应关系。相反，两只不同证券的简称相同，又可能被误合成同一条。这类问题与价格读取是否成功无关，是主键和时间合同的问题。

先让K线继续按代码与日期索引，展示名放在附加表中。代码本身也不保证永远对应同一法律实体；历史代码变更、合并与跨市场映射需要其他证据，不能通过同名或近似名称推断。

## 2. 把历史事件与当前观测分层

QuantDash instruments.get单代码返回字典，可核对symbol、name、exchange。模型并没有承诺完整名称沿革、旧代码重用或更名生效公告。读取当前名字时，只能记录这次观测。

| 资料 | 应保留的时间 | 用途 |
| --- | --- | --- |
| 当前名称快照 | observed_at | 当前展示 |
| 有出处的改名事件 | effective和recorded | 有条件的历史回看 |
| 已交付历史报表 | asof及输入版本 | 重现当时展示 |

生效日回答名字何时开始适用，获知日回答研究者何时拥有这条资料。只按生效日期连接，有可能让历史研究提前知道后来才补入的消息。

## 3. 两只同名股票与一股改名的夹具

下面是人工事件，不对应真实公司公告。新甲在合成表中既是A的新名字，也是B一直使用的名字；查询按代码完成，不靠名字聚合。一次历史报表被复制保留，后续事件不覆写它。

```python
from datetime import date
from copy import deepcopy
# 合成改名事件：生效日期与研究者获知日期分开。
events=[{"symbol":"SYN_A","effective":"2020-01-01","recorded":"2020-01-01","name":"甲公司","source":"synthetic-v1"},
        {"symbol":"SYN_A","effective":"2024-01-05","recorded":"2024-01-06","name":"新甲","source":"synthetic-v2"},
        {"symbol":"SYN_B","effective":"2020-01-01","recorded":"2020-01-01","name":"新甲","source":"synthetic-other"}]
def name_asof(symbol,day,knowledge_day,history):
    keys=[(r["symbol"],r["effective"],r["recorded"]) for r in history]
    if len(keys)!=len(set(keys)):raise ValueError("ambiguous_name_event")
    selected=[r for r in history if r["symbol"]==symbol
              and date.fromisoformat(r["effective"])<=date.fromisoformat(day)
              and date.fromisoformat(r["recorded"])<=date.fromisoformat(knowledge_day)]
    if not selected:return None
    return max(selected,key=lambda r:(r["effective"],r["recorded"]))["name"]
assert name_asof("SYN_A","2024-01-05","2024-01-05",events)=="甲公司"
assert name_asof("SYN_A","2024-01-05","2024-01-06",events)=="新甲"
assert name_asof("SYN_B","2024-01-05","2024-01-06",events)=="新甲"
# 生成过的历史展示是独立快照，后来获知改名不覆写它。
report={"symbol":"SYN_A","asof":"2024-01-04","name":"甲公司"}
frozen=deepcopy(report)
current={"SYN_A":"新甲","SYN_B":"新甲"}
assert report==frozen and len(current)==2
print(report);print({s:name_asof(s,"2024-01-05","2024-01-06",events) for s in current})
```

## 4. SDK接入只追加当前快照

认证从QUANTDASH_API_KEY读取。下段核对一个代码的当前资料，缺名称或交易所即保留未完成，不用后缀或模糊搜索猜出名称。它未执行真实查询。

```python
from quantdash import QuantDash
from datetime import datetime,timezone
with QuantDash(max_retries=0) as qd:
    item=qd.instruments.get("600519.SH")
if item.get("symbol")!="600519.SH" or not item.get("name") or not item.get("exchange"):
    raise ValueError("current_metadata_incomplete")
observation={"symbol":item["symbol"],"name":item["name"],"exchange":item["exchange"],
             "observed_at":datetime.now(timezone.utc).isoformat(),"kind":"current_metadata_snapshot"}
print(observation)
# 不自动添加effective字段；当前元数据不是更名公告或完整名称历史。
```

当前快照可供新报表显示，但不能直接当成过去的事件表。若要更新历史名称，需要另外提供可使用的公告或资料，以及准确日期；存储时间也不应冒充事件的生效时间。

## 5. 回看与纠错都需要版本

同一事件可能在以后被更正。可以追加带新记录时间的版本，再决定哪份资料在某次研究中可见，保留此前报表和输入清单。对没有历史证据的日期，应该显示名称未确认或仅显示代码，而不是默认套用今天的名字。

本文仅支持本地事件选择与当前元数据分层，不代表提供完整历史名称服务。跨市场发行人身份、退市及代码重用等场景还需要单独的证券身份合同。名称表迁移成功，只能说明已核过的范围可以重现。

## 6. FAQ

**Q：1. 同简称能证明是同一家公司吗？**

**A：** 不能。至少保持证券代码和市场身份，不通过名字合并价格记录。

**Q：2. observed_at可以直接作改名生效日吗？**

**A：** 不可以，它只是你读取资料的时点；生效日必须有独立出处。

**Q：3. 历史报表需要随当前名字一起更新吗？**

**A：** 应先保留当时版本，新的展示需求可以形成新报表，而不是覆写用于复现的历史交付。

## 7. 小结

把代码身份、当前展示与历史事件分开。名字可以变化，过去的报表和当时可见的资料应仍能被准确解释。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
