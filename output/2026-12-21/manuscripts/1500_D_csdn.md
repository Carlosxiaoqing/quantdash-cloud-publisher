# Baostock调整标记迁移：先核业务含义，再显式选择adjust

**一句话回答：** 先核对现用旧配置对应的价格业务定义，再映射到明确的none、forward或backward；未知数字值必须拒绝，不能让SDK默认替你作决定。

## 1. 替换参数名并不能替换价格合同

旧Baostock脚本可能在配置文件中保存数字adjustflag。迁移时若将这个数字直接塞进新SDK的adjust，或者遇到不认识的值就用默认设置，函数可能仍然返回数据，但价格含义已经失去追踪。

应从自己现用版本的正式说明和实际调用记录解释旧值，再写出“业务上要哪种价格”。本文不提供未经核实的Baostock数字编码表，也不把人工夹具代号当作官方值。关键是把翻译过程显式化，而不是凭记忆替换。

## 2. 分两步映射，留一份审计记录

QuantDash 0.1.0模型明确包含none、forward、backward等字符串枚举。旧值进入时，先获得有证据的业务含义，再选择新请求值；不使用get(old_value,默认复权)这样的兜底。

| 层次 | 需要记录 |
| --- | --- |
| 旧配置 | 实际值、库版本、出处 |
| 业务定义 | 原价或明确调整方向 |
| 新请求 | 显式adjust与周期 |
| 映射审计 | 合同版本及核对依据 |

同名“前复权”也不保证两家算法、分红处理和修订规则相同。这里只翻译业务选择，数值等价性要另取有权使用的样本核查，不能由枚举映射直接写通过。

## 3. 三类夹具都必须有明确结果

示例使用RAW_DEMO和ADJ_DEMO人工代号，分别代表已经给定的原价与调整价业务定义。未知数字串被拒绝。evidence字段只要求记录齐全，不会自动证明来源真实，正式使用必须核对真实材料。

```python
import json
# 人工旧值代号，不是Baostock官方数字编码；真实映射须核对现用版本。
REVIEWED={"RAW_DEMO":{"meaning":"unadjusted","evidence":"synthetic-contract-r1"},
          "ADJ_DEMO":{"meaning":"forward_adjusted","evidence":"synthetic-contract-r1"}}
TARGET={"unadjusted":"none","forward_adjusted":"forward","backward_adjusted":"backward"}
def translate(legacy_value,reviewed,mapping_version):
    if not mapping_version:raise ValueError("missing_mapping_version")
    if legacy_value not in reviewed:raise ValueError("unknown_legacy_adjustment")
    row=reviewed[legacy_value]
    if not row.get("evidence") or row.get("meaning") not in TARGET:raise ValueError("unreviewed_business_meaning")
    return {"legacy_value":legacy_value,"meaning":row["meaning"],"adjust":TARGET[row["meaning"]],
            "mapping_version":mapping_version,"evidence":row["evidence"]}
raw=translate("RAW_DEMO",REVIEWED,"demo-v1")
adj=translate("ADJ_DEMO",REVIEWED,"demo-v1")
assert raw["adjust"]=="none" and adj["adjust"]=="forward"
# 数字串不自动解释，也不回落到SDK默认值。
for unknown in ["2","UNKNOWN"]:
    try:translate(unknown,REVIEWED,"demo-v1");raise AssertionError("未知旧值应拒绝")
    except ValueError as e:assert str(e)=="unknown_legacy_adjustment"
bad={"X":{"meaning":"unknown_formula","evidence":"synthetic"}}
try:translate("X",bad,"demo-v1");raise AssertionError("未知业务定义应拒绝")
except ValueError:pass
print(json.dumps([raw,adj],ensure_ascii=False,indent=2))
```

## 4. 把审核后的选择写进真实请求

下段仅展示明确选择不复权的一次请求，而不是自动采用上面的人工映射。Key来自QUANTDASH_API_KEY；未执行联网，也没有验证当前覆盖。

```python
from quantdash import QuantDash
# 已明确本次业务选择为不复权；不要把未经审核的旧数字值直接传给adjust。
request={"symbol":"600519.SH","period":"1d","count":20,"adjust":"none"}
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get(**request,to_dataframe=True)
if bars.empty or bars["trade_date"].duplicated().any():raise ValueError("window_not_verified")
print({"request":request,"rows":len(bars),"actual_dates":[bars["trade_date"].min(),bars["trade_date"].max()]})
```

应将请求参数与实际返回日期一起保留。不要只保存最后的DataFrame，因为后续看见价格差异时，还需要知道当时到底选择了哪种口径；空窗或重复日期不能靠换一个默认值反复试到“有数据”。

## 5. 迁移验收不能止于参数被接受

接口接受一个字符串，只说明该请求的形式可以表达。后续仍要检查标的身份、日期、价格定义与研究用途。若已有旧结果，保留旧输入，再对新口径形成单独输出，避免一条配置更新把历史报告全部覆写。

本文仅支持显式调整合同和本地映射守卫，不承诺全套Baostock功能兼容，也未证明两家调整数值相同。缺少旧版本依据时，应报告映射未完成，而不是把猜测写成一个看起来专业的对照表。

## 6. FAQ

**Q：1. 知道旧值是数字，为什么不能直接传？**

**A：** 两个接口的枚举合同不同，数值形式不等于同样含义；先恢复业务定义。

**Q：2. 未知值退回none是不是更安全？**

**A：** 也不应静默决定，原价同样是一种价格选择，必须显式拒绝并等待依据。

**Q：3. 选了forward是否证明旧研究可以复现？**

**A：** 不证明，算法、资料版本和窗口仍需对照，映射只是先说明想请求什么。

## 7. 小结

让每一次价格选择有定义、有出处、有版本。旧数字可以被翻译，未知含义不能被默认值掩盖。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
