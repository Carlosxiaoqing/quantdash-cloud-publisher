# 停用第二个行情源后，怎样保存可复用的迁移验收包？

**一句话回答：** 保留有权使用的合同说明、合成夹具、独立黄金输出与版本记录；离线合同通过和在线数据对照必须是两个状态。

## 1. 不长期双跑，也不丢掉验收依据

迁移结束后继续付两个来源的成本未必适合个人需求，但直接删除旧环境又会让后续修改缺少参照。可复用的材料不是一堆旧账号配置，而是能说明旧应用消费了什么、什么输出算正确，以及哪些部分尚未在线核实。

只保留自己有权留存的说明和代码，市场数据及服务访问条件另行遵守。本文以人工数据建立本地价格合同，不将它说成某家供应商全部接口的副本，更不需要把旧凭证或真实行情一起分享。

## 2. 将三类变化从“测试失败”中拆开

公开配置决定周期和复权；输入夹具描述传给适配器的事实；实现版本描述程序如何处理；黄金输出则应独立写出预期，不由待测程序重新生成。否则程序错了，预期也跟着错。

| 变化 | 本例状态 |
| --- | --- |
| 周期或复权配置变动 | config_changed |
| 关键价格/键发生改变 | required_data_changed |
| 输入不变但close错读open | code_regression |
| 只增加无关列 | nonessential_payload_change |

SHA-256只是公开内容标识，不证明来源真实或算法正确；Key、Cookie与整份环境不参与摘要。必要列与全部原始payload分别记录，才能避免一个无关备注变化把价格合同误判为失败。

## 3. 三个字段情境加两种控制变量

代码包含保留必要列、增加无关列和错误收盘映射，还分别改变配置和关键数据。黄金价格以独立字面量保存，错误实现故意读取open，预期应被识别。没有执行这些人工断言。

```python
import pandas as pd
import hashlib,json
from copy import deepcopy
CONFIG={"contract":"local-price-v1","period":"1d","adjust":"none"}
FIXTURE=[{"symbol":"SYN_A","trade_date":"2024-01-02","open":9.,"close":10.},
         {"symbol":"SYN_A","trade_date":"2024-01-03","open":10.,"close":11.}]
GOLDEN=[{"symbol":"SYN_A","trade_date":"2024-01-02","close":10.},
        {"symbol":"SYN_A","trade_date":"2024-01-03","close":11.}]
REQUIRED=["symbol","trade_date","open","close"]
def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def required_view(data):return [{k:r[k] for k in REQUIRED} for r in data]
def correct(data):
    f=pd.DataFrame(data)
    if f.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_key")
    return f[["symbol","trade_date","close"]].to_dict("records")
def wrong_close(data):
    f=pd.DataFrame(data);f["close"]=f["open"]
    return f[["symbol","trade_date","close"]].to_dict("records")
def assess(data,config,implementation):
    if fingerprint(config)!=fingerprint(CONFIG):return "config_changed"
    if fingerprint(required_view(data))!=fingerprint(required_view(FIXTURE)):return "required_data_changed"
    if implementation(data)!=GOLDEN:return "code_regression"
    return "nonessential_payload_change" if fingerprint(data)!=fingerprint(FIXTURE) else "offline_contract_passed"
extra=deepcopy(FIXTURE)
for r in extra:r["unused_note"]="synthetic-extra"
changed=deepcopy(FIXTURE);changed[0]["close"]=12.
assert assess(FIXTURE,CONFIG,correct)=="offline_contract_passed"
assert assess(extra,CONFIG,correct)=="nonessential_payload_change"
assert assess(changed,CONFIG,correct)=="required_data_changed"
assert assess(FIXTURE,{**CONFIG,"adjust":"forward"},correct)=="config_changed"
assert assess(FIXTURE,CONFIG,wrong_close)=="code_regression"
manifest={"synthetic":True,"config_sha256":fingerprint(CONFIG),"fixture_sha256":fingerprint(FIXTURE),
          "golden_sha256":fingerprint(GOLDEN),"implementation_version":"example-v1","online_verification":"not_run"}
print(manifest)
```

## 4. 新SDK结果是另一项在线验收

批量DataFrame实际是字典，代码按键查看结果结构。认证从QUANTDASH_API_KEY读取；下段没有联网执行，不代表当前账户覆盖已经验证。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    frames=qd.klines.batch(["600519.SH","000001.SZ"],period="1d",count=5,adjust="none",to_dataframe=True)
summary={s:{"rows":len(f),"columns":list(f.columns)} for s,f in frames.items()}
print(summary)
# 在线数据不是人工黄金样本；需按真实范围、权限和日期另做对照，不能拿它替换FIXTURE。
```

合成夹具不能替在线数据做准确度判定。应另行定义授权样本、日期、字段及容忍范围，记录真实缺行和错误；不能把新的真实响应写回FIXTURE，再宣称旧测试继续通过。

## 5. 验收材料应独立于供应商在线状态

建议将合同说明、输入、黄金输出、配置、实现版本和未运行范围一起版本化。停用第二源以后仍能验证自己的适配器是否悄悄改列，但无法凭离线通过证明今天两源价格相同。

本文仅支持本地兼容合同回归，不是生产行情一致性证明。未来扩大字段范围或修改价格定义，应显式升级合同及黄金材料，保留旧版本；不要通过更新预期把一项真实回归变成“已经修复”。

## 6. FAQ

**Q：1. 黄金样本能从当前程序自动导出吗？**

**A：** 不能只依赖待测实现，应独立确认预期，否则相同错误会同时进入结果与预期。

**Q：2. 加无关列为什么还要记录payload变化？**

**A：** 价格合同可保持通过，但原始载荷确实变了，分别标记有助于定位变动来源。

**Q：3. 停用旧源后离线通过就够了吗？**

**A：** 它足以检查这一小段自有合同，在线覆盖和数据一致性仍是独立未完成范围。

## 7. 小结

迁移验收包的价值在于分清变化来自哪里。合成事实、独立预期和明确未运行项，比长期依赖另一在线源更容易形成可复用的本地证据。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
