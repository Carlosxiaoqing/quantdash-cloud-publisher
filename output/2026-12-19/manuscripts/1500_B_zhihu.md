# 只说“查腾讯”，AI为什么不该直接选一个股票代码？

**一句话回答：** AI不该替你决定一句“查腾讯”究竟指哪个代码；确认市场与标的，应发生在任何价格调用之前。

## 1. 身份猜错，比数字算错更隐蔽

一个系统可以准确读取某只股票的最新价，却仍然答错你的问题，因为它选错了公司、市场或证券。用户看到熟悉简称与看似精确的价格，很难意识到中间缺少了身份确认。

解决方式不是让模型更自信地猜，而是把简称处理降为候选生成。候选来自应用自己的允许列表或用户明确输入，随后用QuantDash代码元数据核实名称和交易所。读取元数据与理解中文企业关系是两种不同能力。

## 2. 有资料，不代表就是你想问的那个

instruments按代码查资料，不能从方法名推断中文模糊搜索。即使某候选确实返回完整资料，也只能说明它被接口识别；用户问的是否就是这只，还需要明确选择。本文故意用一张混有不同标的的人工别名表，说明别名关系不能被当成官方事实。

| 你看到的情况 | 工具应该如何回答 |
| --- | --- |
| 简称对应多个待选代码 | 展示已核实候选并追问 |
| 代码没有市场后缀 | 请求补充，不自行补市场 |
| 元数据空响应 | 保持身份未解析 |
| 已明确选择且字段完整 | 才对该代码读快照 |
| 价格返回另一代码 | 报身份不一致，不展示为目标价 |

元数据里的名称、exchange和symbol应一起展示。只给一个代码或一个中文名字，都会削弱用户发现选错市场的机会。

## 3. 一个不会擅自选股的人工例子

下面所有名称与交易所都是占位值。标签“腾讯”故意包含两个不同代码以及一个无后缀项，并不表示这些标的是同一企业。测试关注的是：没有选择时快照调用为零，空元数据也不会被拼成真实股票。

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

无后缀项被允许列表排除，剩下的候选也不会自动胜出。selected必须来自明确用户动作或已保存的身份确认，不能由语言模型为了完成任务随手填写。否则“多了一层确认参数”仍只是表面约束。

## 4. 真实客户端仍要复核返回对象

QuantDash的instruments.batch给出列表，每项包含symbol、name、exchange等字段；quotes.get原始结果也按列表处理。函数检查越界、重复、空响应和快照身份，不依赖响应顺序来猜对应关系。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    answer = resolve("腾讯", "00700.HK", qd.instruments.batch,
                     lambda symbols: qd.quotes.get(symbols=symbols))
    print(answer)
# selected必须来自用户明确选择或已经保存的已确认身份，不能让模型擅自写入。
```

真实权限、覆盖与新鲜度仍需另外验证。身份正确不意味着价格最新，更不意味着能按该价格成交。人工示例中的timestamp为0，不可拿来论证实时性；实际应用应检查时间戳、缺值与市场状态。

## 5. 确认应当可追溯，也应当能失效

用户曾确认过某个市场，不表示以后一切简称都可以沿用。别名表更新、场景切换或用户选择变化时，应重新确认。可记录表版本、候选获取时点、选择依据与最终symbol，但密钥始终留在服务进程环境里。

权限失败与代码不存在也不能混成一种答案。前者表示本次没法核实，后者需要可靠身份依据。模型不应为了让页面完整，把缺失名称或交易所用常识补出来。

这种设计并未提供官方中文搜索，也没有宣称模型理解全部证券身份。它只是让每一次自然语言查询都经过可见、有限的证据路径，降低“数字真实而对象错误”的风险。

## 6. FAQ

**Q：1. AI知道腾讯的常见港股代码，还需要确认吗？**

**A：** 熟悉代码不等于理解当前问题的具体市场与证券。工具应展示已核实身份，由用户意图明确绑定后再查询。

**Q：2. 可以让元数据接口替我理解中文简称吗？**

**A：** 本文调用的是代码查询方法。自然语言到候选的映射是自建应用资料，需要单独维护与核对。

**Q：3. 候选没返回名称时，模型补一下可以吗？**

**A：** 不应补成已验证事实。保持未解析或提示字段不足，比生成一个看似合理的股票身份更可靠。

## 7. 小结

先明确你在问谁，再读取它的价格。把候选和确认交给可核查流程，AI的回答才不会在第一步就选错对象。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
