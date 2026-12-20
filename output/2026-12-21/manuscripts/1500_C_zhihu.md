# 不再保留第二个行情账号，旧股票程序还怎样做回归验收？

**一句话回答：** 可以保留自己的合同与合成验收材料，而不是保留另一份在线依赖；但它只能回答程序是否遵守合同，不能证明今天行情彼此一致。

## 1. 验收依据不一定要是一条长期在线接口

迁移结束后，个人可能希望停止双源运行。真正应留下的是旧应用实际需要的字段、价格口径和可接受输出，而不是让后续开发一直依靠旧账号还能登录。失去在线来源，不应等于失去程序回归检查。

先确认说明和代码是否有权留存，真实数据与认证材料则按各自条件处理。下面只用人工夹具，不保存行情下载，也不把某个供应商的完整能力复制成本地承诺。

## 2. 失败之后先问是哪一层变了

一份有用的材料应分开记录配置、输入、实现和独立预期。配置改了，不能直接怪程序；关键价格改了，不能叫纯代码回归；输入相同却把open当close，才是这次要暴露的实现问题。

| 观察 | 对维护者的意义 |
| --- | --- |
| config不同 | 先核价格合同 |
| 必要输入不同 | 核资料变更 |
| 只有额外无关列 | 标记载荷变化，价格预期可不变 |
| 相同条件输出错 | 定位实现回归 |

黄金输出应独立确认，不从当前函数再算一遍。摘要只绑定公开配置和人工内容，既不是数据真实性证明，也不应混入Key等凭证。

## 3. 用错误函数证明夹具确实有区分力

人工表里open与close不同，便于抓到错列；添加一个不用的备注列，不应改变价格输出。还加入配置和数据变化作为对照，避免把所有失败都混成一个状态。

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

## 4. 上线资料仍需另记一次验收

QuantDash批量读取的一侧可以按真实字典形态检查结构与行数，但这不是对人工黄金价的在线复现。环境变量提供认证，实际窗口和权限由真实响应说明。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    frames=qd.klines.batch(["600519.SH","000001.SZ"],period="1d",count=5,adjust="none",to_dataframe=True)
summary={s:{"rows":len(f),"columns":list(f.columns)} for s,f in frames.items()}
print(summary)
# 在线数据不是人工黄金样本；需按真实范围、权限和日期另做对照，不能拿它替换FIXTURE。
```

这里没有运行请求，也没有建立一个会自动替换旧样本的流程。在线对照应使用明确授权的有限范围，并把失败、缺行与未执行的项留在报告中。离线合同通过，不能替在线数据写通过。

## 5. 保留旧版本比每次重写预期更重要

把合同、夹具、独立预期与实现版本一起留存，后来即使改变列名或价格定义，也能说明过去和现在分别验收了什么。需要升级时，形成新版本而非覆写旧黄金值。

本方法不代表完整迁移或所有市场正确，只支持自有应用的一段边界清楚的合同检查。它也不要求共享真实行情或旧凭证；可复现应依赖公开的人工事实与明确规则，而非别人能否接入你的账号。

## 6. FAQ

**Q：1. 人工样本为什么比随手留一份真行情更适合分享？**

**A：** 它能控制错误场景，也避免把真实行情许可与个人认证混入示例。实际共享仍按自己的材料权利处理。

**Q：2. 所有变化都该让测试直接失败吗？**

**A：** 应先分类，关键数据和合同变化与无关列新增的意义不同，不能只留一个模糊红灯。

**Q：3. 什么时候可以改黄金输出？**

**A：** 在需求合同确实改变并独立核对新预期后，升级版本，保留旧材料与变更原因。

## 7. 小结

把程序合同留住，比把第二个账号留住更能解释回归。离线材料和在线证据分开，后续会话才知道哪些已经完成、哪些仍需核查。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
