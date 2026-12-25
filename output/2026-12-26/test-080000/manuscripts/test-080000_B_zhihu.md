# 问 AI “平安涨了多少”，怎样看出它查的是哪家公司？

**一句话回答：** 让回答先列出你给的候选和市场，再由你点名要看的那一个。只给出精确到两位小数的涨幅，仍然无法证明股票选对了。

## 1. 一个简称藏着两个选择

假设你的清单里同时有平安银行和中国平安。今天关注的是银行，昨天刚讨论过保险。此时把昨天的对话当作默认代码，很可能得到一段听上去流畅、对象却错了的解释。一次有用的追问应同时展示公司名称、完整代码和证券类型，让你可以明确否定所有候选。

| 看到的文字|可能缺失的信息|下一句该问什么 |
| --- | --- | --- |
| 平安|公司全称|银行还是保险公司 |
| 000001|交易市场|完整代码带什么后缀 |
| 涨了多少|比较基准|相对昨收还是某天收盘 |

## 2. 哪些信息能从接口中得到

让查询程序在可信环境读取个人密钥，先把两枚候选代码交给元数据函数，确认时再传回选中的那枚。返回的代码、地区和证券类型都能拿来交叉检查。假如报价列表里没有它，函数会在第二个返回值列出缺项，下一句应说明现在缺报价。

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

## 3. 把判断放进一个小实验

试着把第三次选择改成一个从未列出的代码。合理的行为是回到确认页，不能因为数字相似而自动纠正。这个小实验用的是合成候选，匹配只在字面上完成，没有接入证券目录。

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

## 4. 适用范围与排查顺序

简称的字面命中不代表公司身份已经确定。同一家公司还可能在不同市场挂牌，币种与交易时间各不相同。若问题问的是今天相对昨收的变化，还得核实快照所属交易日、昨收有效性以及取数时间，才能谈百分比。

## 5. FAQ

**Q：1. 清单只剩一只也必须追问吗？**

**A：** 如果你只说简称，清单可能漏了真正想查的对象。让系统复述候选并提供“都不是”的出口，代价很小。

**Q：2. 确认以后能直接拿最新价当收盘价吗？**

**A：** 盘中观测只反映那一刻。要回答某日收盘，应另行核对已经结束的交易日和日线口径。

## 6. 小结

下次检查股票问答，先遮住涨幅，看剩余文字能否唯一指向你想问的证券。连对象都找不回来的答案，数字再精细也难以复核。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
