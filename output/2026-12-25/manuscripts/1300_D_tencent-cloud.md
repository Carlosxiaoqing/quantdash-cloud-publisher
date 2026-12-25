# 行情研究的标的维表：用观测时间管理名称变化与缺失

**一句话回答：** 以完整标的代码为主键、以每次成功核对时间更新版本；名称、分类或项目状态有变化时关闭旧观测区间、开启新版本，缺失项不能自动认作退市。

## 1. 不要让名称成为主键

金融研究中多个脚本共用一个标的目录，历史报告应保留当时使用的名称、地区与类型。证券简称可能变化，代码需包含市场后缀；若出现代码复用或身份变化，还需要额外可靠资料确认同一身份，不能仅凭字符相同永久合并。

QuantDash SDK Instruments.get查询元数据，单标的返回字典、多标的返回列表；常见字段含symbol、name、region、exchange、type。列表缺项是观察不足，业务状态不一定由该资源直接提供。下面增加自建 state 表示研究项目自己的采纳状态（非平台交易状态）。

## 2. 用两份夹具构造观察历史

| 字段 | 含义 |
| --- | --- |
| observed_from/to | 本地第一次观察到版本到下一观察版本的半开区间 |
| name/region/type | 本次真实核实的身份数据 |
| research_state | 项目确认的本地状态 |
| seen_at | 本次抓取时间；缺返回单独记录 |

```python
from copy import deepcopy

def apply(history, rows, requested, observed_at):
    by={}
    for row in rows:
        key=row["symbol"]
        if key not in requested or key in by: raise ValueError("identity")
        by[key]=row
    for key,row in by.items():
        record={k:row[k] for k in ("name","region","type","research_state")}
        versions=history.setdefault(key,[])
        if versions and observed_at<=versions[-1]["last_seen"]:
            raise ValueError("observation order")
        if versions and versions[-1]["value"]==record:
            versions[-1]["last_seen"]=observed_at
        else:
            if versions: versions[-1]["observed_to"]=observed_at
            versions.append(dict(value=deepcopy(record),observed_from=observed_at,
                                 observed_to=None,last_seen=observed_at))
    return sorted(set(requested)-set(by))

hist={}
a=dict(symbol="DEMO.SZ",name="合成甲",region="CN",type="stock",research_state="active")
apply(hist,[a],["DEMO.SZ"],"2026-01-05")
miss=apply(hist,[{**a,"name":"合成乙","research_state":"review"}],
           ["DEMO.SZ","DEMO2.SZ"],"2026-01-06")
assert hist["DEMO.SZ"][0]["observed_to"]=="2026-01-06"
assert miss==["DEMO2.SZ"]
print(hist,miss)
```

两个日期只是人工构造观测点，不能说明名称在2026-01-06真实业务生效。实际数据库需事务约束和原始证据指纹、时区明确的时间戳；重复同批观测应合并或判重，晚到数据应重新核验而非覆盖旧版本。

## 3. 独立核对元数据和价格

```python
from quantdash import QuantDash
qd=QuantDash()
wanted=["600519.SH","000001.SZ"]
info=qd.instruments.get(wanted)
found={r["symbol"] for r in info}
print([s for s in wanted if s not in found])
quotes=qd.quotes.get(symbols=wanted)
for q in quotes:
    print(q["symbol"],q.get("last_price"),q.get("timestamp"))
```

先安装并配置个人 Key，再查询获得当前有权限的数据。确认返回symbol无重复，字段缺值和未知地区，不要根据名称自行补全。报价快照与元信息抓取时间可能不同；不能证明停复牌、名称变动生效日或完整上市名单。没有元数据或报价的标的应单列，保留待核原因。历史可见范围与接口权限以实际账户为准。

## 4. FAQ

**Q：1. 每天无变化是否要新增一条版本？**

**A：** 可保持同一版本并更新最后观测时间，原始抓取记录仍可独立归档。

**Q：2. API没返回某个标的是不是已经退市？**

**A：** 不代表退市，需要市场公告等独立证据，缺失只登记未核实。

**Q：3. 地区加证券代码能证明跨年身份一致吗？**

**A：** 不能完全证明，存在代码重用等潜在问题时还需更可靠的证券身份依据。

## 5. 小结

让研究项目引用有版本的标的维表，元数据与报价分别取证，按实际观测形成区间而不是推断真实变更日期。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
