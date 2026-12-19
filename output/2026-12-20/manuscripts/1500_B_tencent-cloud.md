# 行情工程问题怎样分享：合成夹具、固定文件与许可边界

**一句话回答：** 分享工程问题时，先用合成夹具复现字段和日期错误，只导出审查过的固定文件；示例仓库的代码许可不能自动授权SDK、行情或衍生数据再分发。

## 1. 朋友需要复现问题，不一定需要你的真实报价

如果问题是prev_close缺失、日线时戳重复或数组长度不一致，通常可以用人工值保留结构，而不把真实账户与市场资料一起打包。直接压缩整个项目目录，容易夹带Key、Cookie、账号标识和未经核实许可的数据文件。

QuantDash快照与K线的字段结构可以帮助设计夹具，但合成输入必须明确标记。不能将真实价格换个文件名后称作离线样例，也不能让分享者以为SYN_A是可直接查询的证券代码。

## 2. 许可说明要按资产分别理解

已核实的SDK-NOTICE说明，示例仓库的MIT范围针对其中公开示例、测试、文档和工具，不自动扩展到单独分发的SDK、API、行情及再分发权。实际使用仍应核对相应条款和授权，本文不对具体分享作法律判断。

| 分享对象 | 本例选择 | 需要额外核实 |
| --- | --- | --- |
| 复现步骤 | 固定README与脚本 | 所引用代码的许可 |
| 字段故障 | 人工JSON夹具 | 是否确实无真实数据来源 |
| 真实行情文件 | 留在本地 | 数据使用与再分发权 |
| SDK安装物 | 不打进分享包 | 单独适用的分发条件 |
| Key与账号 | 完全排除 | 不以脱敏片段代替审查 |

即使没有Key，真实报价也不因此自动变成可公开数据。反过来，合成夹具也只能证明程序在该结构下的行为，不能证明真实服务发生过同样故障。

## 3. 两个离线故障，用固定白名单导出

下例构造一组缺昨收快照与一组重复时戳日线。所有值来自本地生成器，代码不读取工作目录、真实行情或环境认证。导出候选必须与受审查的固定文件内容一致，额外auth.json被拒绝。

```python
import json
from copy import deepcopy

def make_bundle():
    fixtures = {"synthetic":True,"sdk_contract_version":"0.1.0",
        "quote_missing_prev":{"data":[{"symbol":"SYN_A","last_price":100,"timestamp":1000}]},
        "daily_duplicate":{"symbol":"SYN_B","timestamp":[1000,1000],
            "open":[10,10],"high":[12,12],"low":[9,9],"close":[11,11],"volume":[100,100]}}
    return {"README.md":"Offline synthetic reproducer. No network, keys, accounts or market files.\n",
            "fixtures/synthetic.json":json.dumps(fixtures,sort_keys=True,indent=2)+"\n",
            "repro.py":'import json\nprint("Load only fixtures/synthetic.json; do not query live data")\n'}

def validate_bundle(candidate):
    # 输出仅允许受审查生成器的固定文件与字节，不扫描/复制工作目录。
    expected = make_bundle()
    if set(candidate)!=set(expected):
        raise ValueError("unexpected_bundle_file")
    for name in expected:
        if candidate[name]!=expected[name]:
            raise ValueError("unreviewed_content:"+name)
    payload = json.loads(candidate["fixtures/synthetic.json"])
    if payload["synthetic"] is not True:
        raise ValueError("synthetic_marker_missing")
    return payload

def check_quote(rows):
    for row in rows:
        if row.get("prev_close") is None:
            raise ValueError("missing_prev_close")
def check_daily(data):
    lengths = {len(data[k]) for k in ["timestamp","open","high","low","close","volume"]}
    if len(lengths)!=1: raise ValueError("length_mismatch")
    if len(set(data["timestamp"]))!=len(data["timestamp"]): raise ValueError("duplicate_timestamp")

bundle = make_bundle();fixture = validate_bundle(bundle)
for function,value,expected_error in [
    (check_quote,fixture["quote_missing_prev"]["data"],"missing_prev_close"),
    (check_daily,fixture["daily_duplicate"],"duplicate_timestamp")]:
    try: function(value);raise AssertionError("本应复现错误")
    except ValueError as exc: assert str(exc)==expected_error
bad = deepcopy(bundle);bad["auth.json"]='{"api_key":"FAKE_SECRET_FOR_NEGATIVE_TEST"}'
try: validate_bundle(bad);raise AssertionError("额外凭证文件本应被拒绝")
except ValueError: pass
assert set(bundle)=={"README.md","fixtures/synthetic.json","repro.py"}
print({"files":sorted(bundle),"synthetic":fixture["synthetic"],"live_requests":0})
```

这不是能够识别所有秘密和真实价格的扫描器。它的保障来自不接收任意目录与任意内容，只交付已审查生成器的固定产物。若要扩大分享范围，应重新审查白名单和内容来源，而不是把验证函数当作通用防泄露认证。

## 4. 合成结构与官方字段保持对应

快照使用last_price、prev_close和timestamp，日线原始紧凑结构按timestamp、OHLC与volume数组组织。省略或重复是为重现明确问题，不代表接口总会这样返回，也不证明实际数据质量。

SYN_A、SYN_B只用于纯离线校验，禁止传给真实接口。夹具不调用quotes.get或klines.get，也不需要Key。若后续必须验证线上行为，应作为另一条受控查询保留结果，不能将其混入这个公开复现包。

## 5. 如何描述复现与未运行项

可以说明夹具的字段、期望错误和处理流程，并标明SDK合同版本。没有执行时就写未执行；没有真实访问时就不写“平台已确认故障”。复现脚本、依赖说明与人工样本一起保存，接收者才知道自己验证的是哪一层。

本文仅适用于自用验证材料的最小分享流程，不提供官方打包服务或许可结论。分享前仍要确认README、截图和附件没有额外账号信息，不能只检查JSON里有没有api_key字样。

## 6. FAQ

**Q：1. 没有Key的真实行情，可以直接放仓库吗？**

**A：** 不能仅据此判断。认证安全与数据许可是不同问题，应核对对应资料的使用和分发条件。

**Q：2. 示例仓库是MIT，SDK也自动是吗？**

**A：** 不自动。官方说明明确区分仓库内容与单独SDK、服务和行情等资产，应分别查看适用条件。

**Q：3. 合成例子能证明真实服务确有同样错误吗？**

**A：** 不能。它只重现特定结构下的程序行为，真实服务结论需要另外的受控证据。

## 7. 小结

分享最小工程问题，而非整个运行环境。用明确标记的合成结构和受审查文件表达故障，把凭证、真实行情与许可判断留在各自受控流程中。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [QuantDash SDK与服务许可说明](https://github.com/quantdash-net/QuantDash/blob/main/SDK-NOTICE.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
