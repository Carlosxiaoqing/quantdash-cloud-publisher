# 美股代码变更后别自动拼历史：主体证据、日期边界和价格合同一起核对

**一句话回答：** 当前代码和名称不足以证明历史同一证券；只有外部主体关系、生效边界及价格口径都核实后，才关联两段观察。

## 1. 同一个代码也可能不是同一段历史身份

研究者看到公司换了代码，常把旧曲线与新曲线直接concat。可旧码之后可能被另一个主体使用，当前元数据也只描述当前可见信息。仅凭名称相似或代码后缀正确，无法证明所有日期属于同一证券。

更安全的输入层按代码和观察范围分段保存。主体映射属于独立证据，不由价格连续性或当前简称推断。没有资料时分别画两段，远比先拼好再用脚注提醒“可能不完全一致”更容易复查。

## 2. 分别查看可见元数据与日线

QuantDash的instruments.get可读取当前元数据，日线get可按明确范围请求价格。以下框架没有执行真实查询，不提供已退市或旧代码可查性的保证；需要密钥、授权及具体历史范围核查。

```python
import os
from quantdash import QuantDash

def read_each(symbols, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    metadata = qd.instruments.get(symbols)
    prices = {s:qd.klines.get(s,period="1d",start_time=start_ms,
              end_time=end_ms,adjust="none",to_dataframe=True) for s in symbols}
    return metadata, prices
# 当前元数据不提供本例的历史稳定主体ID，旧码可查性需另核实。
```

所读元数据没有为本分析提供全球稳定的历史主体ID或完整代码沿革。示例中的external_entity因此明确是本地外部证据字段，不是API新增返回。两个列表不按位置关联，价格也不因为元数据名称相同就合并。

## 3. 三类证据缺一不可

|证据层|应核查|
|---|---|
|身份关系|旧码与新码对应的证券/主体及资料来源|
|时间边界|变更生效日、旧码重用区间、资料获知时间|
|价格合同|币种、复权、粒度与公司行为影响|
|观察版本|查询范围、实际首尾与修订记录|

同主体不必然是可直接比较的一股：份额或证券类别可能不同。代码只做关联护栏，不自动换算价格。外部关系证据适用哪个区间也要核查，不能把一次关系确认扩展到旧码所有未来日期。

## 4. 完整的拒绝与关联示例

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Segment:
    symbol: str
    external_entity: str
    currency: str
    adjust: str
    rows: tuple  # (market_date, close)

def join_if_verified(old, new, evidence):
    if not evidence or not evidence.get("identity_verified") or not evidence.get("source_id"):
        return {"status":"separate", "reason":"identity_evidence_missing"}
    if not old.external_entity or old.external_entity != new.external_entity:
        return {"status":"separate", "reason":"entity_mismatch"}
    if (old.currency,old.adjust) != (new.currency,new.adjust):
        return {"status":"separate", "reason":"price_contract_mismatch"}
    cut = evidence.get("cutover")
    if not cut or not old.rows or not new.rows:
        return {"status":"separate", "reason":"boundary_unknown"}
    if not (max(d for d,p in old.rows) < cut <= min(d for d,p in new.rows)):
        return {"status":"separate", "reason":"boundary_conflict"}
    return {"status":"linked_observations", "rows":tuple(sorted(old.rows+new.rows)),
            "segments":[old.symbol,new.symbol],"evidence":evidence["source_id"],
            "continuous_price_proven":False}

# 虚构旧码、改名后代码，以及后来重用旧码的另一个主体。
a = Segment("OLD.US","entity-1","USD","none",(("2026-01-02",10),))
b = Segment("NEW.US","entity-1","USD","none",(("2026-02-02",11),))
c = Segment("OLD.US","entity-2","USD","none",(("2026-03-02",20),))
e = dict(identity_verified=True,source_id="synthetic-event",cutover="2026-02-01")
assert join_if_verified(a,b,None)["status"] == "separate"
assert join_if_verified(a,c,e)["reason"] == "entity_mismatch"
assert join_if_verified(a,b,e)["status"] == "linked_observations"
print(join_if_verified(a,b,e))
```

三个Segment都是虚构资料。没有证据时旧新码分开；同名旧码属于另一主体时明确拒绝；证据与边界满足后仅形成linked_observations，仍不宣称价格经济连续。正式输入还应检查每段日期唯一、有序与数值合法，并保存外部证据有效范围。

## 5. 保持分段并不会妨碍研究

图表可共享时间轴，但各段标明代码和证据状态。需要做跨段统计时，先解决身份、份额与价格表示；不能用前值填补代码变更间隙来制造连续成交。发现资料修订应建立新映射版本，旧报告仍可追溯。

本文不支持旧码自动纠错、全球历史ID或所有退市标的覆盖的承诺，也没有执行真实公司行为核查。查询到两个结果，只证明各自有观察，不证明可以拼接。缺证时独立展示是明确的数据边界，不是让算法猜一个最像的主体。

## 6. FAQ

**Q：1. 当前名称相同可以当同一主体吗？**

**A：** 不能，名称可能变化或重名，历史关联需要独立且有生效范围的身份资料。

**Q：2. 价格看起来接得上是否算证据？**

**A：** 只能作为观察线索，不能替代证券关系和价格口径核实。

**Q：3. 确认同主体后就能算整段收益吗？**

**A：** 还要处理证券类别、份额、复权和现金流等条件，关联观察不等于收益序列已可比较。

## 7. 小结

代码分段先保留，历史关系后核实。让身份和价格合同都成为可审查输入，才能避免旧码重用把两家公司拼成一条线。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
