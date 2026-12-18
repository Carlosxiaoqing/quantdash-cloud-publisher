# 行情Agent先核股票身份：候选、元数据和用户确认的三段流程

**一句话回答：** 自然语言简称只能生成待确认候选；自建行情工具应先校验代码、名称和交易所，得到明确选择后才读取价格。

## 1. 先确认在问谁，再确认价格是多少

用户只说“查一下腾讯”，系统可能遇到不同市场、相关企业或不完整代码。模型若根据熟悉程度选一个股票，再返回价格，读者不容易发现身份已经被悄悄替换。错误代码的真实行情也会产生错误答案。

本文采用本地允许列表和用户明确选择来产生候选，然后调用QuantDash的instruments.batch核对symbol、name、exchange。这个接口按代码读取元数据，不支持据此声称它提供中文模糊搜索或自动企业关系识别。

## 2. 将候选、验证与选择分成三个状态

本地别名表是应用自己的资料，不能当作官方股票身份库。示例故意在“腾讯”标签下放入不同标的与无后缀代码，检验系统会不会把它们直接等同。候选被接口识别，也不等于用户选择了它；即使只剩一个有效代码，仍需确认需求。

| 状态 | 含义 | 能否读取快照 |
| --- | --- | --- |
| unresolved | 无允许候选或无完整元数据 | 不能 |
| needs_confirmation | 存在经过字段核验的候选 | 等明确选择 |
| confirmed | 用户选择在已核实列表中 | 可以针对该代码读取 |
| quote_missing_or_mismatch | 快照为空或身份不一致 | 不生成价格答案 |

无后缀代码不会自动补市场。规则可以根据业务扩展，但必须展示依据，不能用“通常是这只”替代明确选择。元数据响应缺名称或交易所时也不应猜填。

## 3. 完整离线示例：歧义不会触发行情调用

下列数据是人工字段样例，名称和交易所都使用占位文本，不代表实际公司资料。mock记录快照调用次数：未选择时不查价；无后缀代码不被接受；明确选择00700.HK后才查；空元数据不会被视为真股票。

```python
ALLOWED = {"00700.HK", "TME.US"}
# 人工别名表故意混入不同标的与无效代码，表示待确认候选，不是企业身份映射。
ALIASES = {"腾讯": ["00700.HK", "TME.US", "00700"]}

def resolve(query, selected, instruments, quote):
    proposed = ALIASES.get(query, [query])
    candidates = list(dict.fromkeys(s for s in proposed if s in ALLOWED))
    if not candidates:
        return {"status":"unresolved", "candidates":[], "quote":None}
    records = instruments(candidates)  # SDK instruments.batch返回列表。
    seen = set()
    verified = []
    for item in records:
        symbol = item.get("symbol")
        if symbol not in candidates or symbol in seen:
            raise ValueError("元数据出现越界或重复代码")
        seen.add(symbol)
        if not item.get("name") or not item.get("exchange"):
            continue
        verified.append({k:item[k] for k in ("symbol","name","exchange")})
    index = {x["symbol"]:x for x in verified}
    if selected not in index:
        return {"status":"needs_confirmation" if verified else "unresolved",
                "candidates":verified, "quote":None}
    prices = quote([selected])
    if len(prices) != 1 or prices[0].get("symbol") != selected:
        return {"status":"quote_missing_or_mismatch", "candidates":verified, "quote":None}
    return {"status":"confirmed", "instrument":index[selected], "quote":prices[0]}

calls = []
def mock_instruments(symbols):
    # 全为离线字段样例，名称仅作占位，不是实际公司资料。
    return [{"symbol":s,"name":"synthetic "+s,"exchange":"synthetic_exchange"}
            for s in symbols]
def mock_quote(symbols):
    calls.append(symbols)
    return [{"symbol":symbols[0],"last_price":100,"timestamp":0}]
a = resolve("腾讯",None,mock_instruments,mock_quote)
assert a["status"] == "needs_confirmation" and not calls
assert resolve("00700",None,mock_instruments,mock_quote)["status"] == "unresolved"
b = resolve("腾讯","00700.HK",mock_instruments,mock_quote)
assert b["status"] == "confirmed" and calls == [["00700.HK"]]
c = resolve("腾讯","00700.HK",lambda s:[],mock_quote)
assert c["status"] == "unresolved" and c["quote"] is None
print(a,b,c,sep="\n")
```

resolve没有根据中文文本拼接服务端搜索请求。它只把本地候选里的允许代码发给元数据客户端，再把真实响应放回候选表。若服务端意外返回越界或重复代码，函数拒绝继续，避免字典覆盖隐藏身份异常。

## 4. SDK接入只替换取数函数

instruments.batch返回元数据列表，quotes.get的原始结果也是列表。不能把前者误当按symbol索引的字典；收到快照后还要核对返回代码确实是被选择的代码。示例通过环境变量QUANTDASH_API_KEY读取密钥，不在候选、工具参数或日志里传递它。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    answer = resolve("腾讯", "00700.HK", qd.instruments.batch,
                     lambda symbols: qd.quotes.get(symbols=symbols))
    print(answer)
# selected必须来自用户明确选择或已经保存的已确认身份，不能让模型擅自写入。
```

实际调用仍取决于市场权限、接口响应与字段完整性。上述示例没有验证真实账户覆盖，也没有将元数据读取称为中文搜索。若真实名称或交易所与用户预期不符，应回到确认阶段，而不是只要HTTP成功就继续回答。

## 5. 身份核验不能替代行情质量检查

确认代码只是第一道检查。价格还需核对last_price、timestamp、缺值与市场状态，不能因为身份对就保证快照实时或可成交。本文的人工timestamp为0，是离线样例标志，不可作为任何真实新鲜度证据。

应用应保存本地别名表版本、用户选择记录、元数据获取时点和最终代码。别名表变更或用户切换市场后，应失效旧确认。不要让一次“腾讯”选择永久覆盖此后所有上下文中的类似简称。

错误处理也要保持语义：权限失败是无法查证，不是公司不存在；空返回是本次无匹配资料，不是自动允许模型发明名称。自然语言层只能解释已经核实的候选，不应凭企业常识补齐缺失字段。

## 6. FAQ

**Q：1. instruments能直接搜索中文简称吗？**

**A：** 本文核实的是按代码获取元数据。中文候选来自自建本地表或用户选择，不能把它描述为官方模糊搜索能力。

**Q：2. 只剩一个有效候选，为什么仍要求确认？**

**A：** 接口识别一个代码只说明资料存在，不证明它就是用户想问的企业或市场。确认需要独立的用户意图依据。

**Q：3. 空响应能当作无价格股票吗？**

**A：** 不能先承认身份再标无价。元数据没有完成验证时应保持unresolved，不生成名称、交易所或价格结论。

## 7. 小结

简称生成候选，代码接口验证资料，用户确认绑定意图，快照再验证身份。把这几个动作分开，AI才不会用一份真实行情回答另一家公司的问题。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
