# 给股票问答加一道确认：用 Python 拦住“平安”的歧义查询

**一句话回答：** 把用户提供的候选代码逐个查成标的卡片，确认市场、类型和完整代码之后再读报价，模型只能在本轮候选中选择。

## 1. 先定义问答程序允许进入的状态

“平安今天怎么样”很容易在检索的第一步就跑偏。若直接取名称中含有平安的第一项，即使价格和收益算法都正确，最后也可能回答了另一家公司。把候选集合的版本存进本轮会话，确认动作带上这个版本，切换自选清单后旧按钮立即失效。

| 状态|输入|允许输出 |
| --- | --- | --- |
| ask|简称和候选列表|候选卡片 |
| review|代码越界或品种不符|要求核对 |
| snapshot|用户确认的完整代码|对应快照及缺失清单 |

## 2. 用 Python 复现关键步骤

本地示例使用两条手写元数据，交易所缩写只用于演示。首次调用应返回两个选择；第二次显式确认银行；第三次变更后缀必须退回核对。真实服务还应验证确认来自用户交互事件，不能把模型自己生成的 confirmed 字段当授权。

```python
options = {
    "000001.SZ": ("平安银行", "CN", "stock", "SZ"),
    "601318.SH": ("中国平安", "CN", "stock", "SH"),
}
def decide(text, candidates, confirmed=None):
    matches = {s: v for s, v in candidates.items() if text and text in v[0]}
    if confirmed is None:
        return "ask", sorted(matches.items())
    if confirmed not in matches or matches[confirmed][1:3] != ("CN", "stock"):
        return "review", []
    return "snapshot", [confirmed]

print(decide("平安", options))
print(decide("平安", options, "000001.SZ"))
print(decide("平安", options, "000001.SH"))
```

## 3. 接到获权数据源

在后端设置 QUANTDASH_API_KEY。先以空确认列表调用 inspect_codes，核对返回的 name、region、type、exchange，随后将经确认的单个代码交给同一版本的候选集合。SDK 的 instruments.get 按标识读取元数据，这里没有假设它能做任意中文模糊搜索。

```python
from quantdash import QuantDash

def inspect_codes(codes, confirmed):
    qd = QuantDash()
    options = {}
    for code in dict.fromkeys(codes):
        item = qd.instruments.get(code)
        if item["symbol"] != code:
            raise ValueError("identity mismatch")
        options[code] = (item["name"], item["region"], item["type"], item["exchange"])
    if not confirmed:
        return options
    wanted = set(confirmed)
    if not wanted <= options.keys():
        raise ValueError("unknown selection")
    rows = qd.quotes.get(symbols=sorted(wanted))
    seen = {r["symbol"] for r in rows}
    if seen - wanted or len(seen) != len(rows):
        raise ValueError("unexpected response")
    return rows, sorted(wanted - seen)
```

## 4. 适用范围与排查顺序

示例只支持预先提供的候选，并且决策层限定境内股票。元数据请求失败就停止该轮，不要删掉失败项后自动认定剩下的唯一候选。报价缺行与昨收为零都应中止收益计算，二者分别记录为缺数和分母无效。

## 5. FAQ

**Q：1. 能把用户上次的选择当默认值吗？**

**A：** 可以显示最近一次选择供确认。市场、品种或候选集改变时让旧选择失效，避免跨对话误用。

**Q：2. 为什么按代码核对报价，不按返回顺序取首行？**

**A：** 接口可能只返回部分结果。按位置对应会把第二只股票的价格填进第一只的空位。

## 6. 小结

给问答系统写测试时，把错误后缀和过期确认放到正常用例前面。最重要的断言是这些分支没有产生任何收益数字。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
