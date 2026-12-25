# 股票代码 000001 在 Excel 里变成 1，还能知道它原来是哪只吗？

**一句话回答：** 单看一个数字无法恢复市场和品种。只有当原表明确说明交易所、证券类型和固定长度时，补回前导零才有可核对的依据。

## 1. 为什么一眼就能猜到的答案也可能错

你记得这是一张深圳股票清单，别人收到的却是一份混合市场文件。同一个数字可能来自不同宽度的编号，还可能是表格的序号。先用纯文本方式查看 CSV 里的字符，如果那里仍是六位，问题只在打开方式；如果文件里已经是 1，就要回到导出规则找证据。

| 手头证据|还能判断什么|下一步 |
| --- | --- | --- |
| 文本仍是六位|显示被改了|按文本重新导入 |
| 只剩一位但有列说明|可以提出候选|查看证券名称与市场 |
| 只有一列数字|信息不足|请提供原清单 |

## 2. 哪些信息能从接口中得到

候选出现之后，先用元数据把名称、地区、品种和交易所摆到一起，不要急着看涨跌。后端函数只接收你提供的代码。第一次给空的确认列表，核对完再提交确实属于你的那些代码。即便证券身份已确认，行情也有可能暂时缺报。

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

下面模拟五行导出。第一行和第二行最终给出同一候选，但两者保留的原始文字不同。把第二行的交易所删除，程序会主动停下来。这个试验可以用来检查导入工具是否真的遵守你提供的列说明。

```python
import csv
from io import StringIO

def normalize(text):
    for row in csv.DictReader(StringIO(text)):
        value = row["code"].strip()
        suffix = row["exchange"].strip()
        explicit = row["schema"] == "cn_stock_6"
        digits = value.isascii() and value.isdigit()
        if explicit and suffix in {"SH", "SZ"} and digits and 1 <= len(value) <= 6:
            yield value, value.zfill(6) + "." + suffix, "candidate"
        else:
            yield value, None, "manual"

sample = """code,exchange,schema
000001,SZ,cn_stock_6
1,SZ,cn_stock_6
1,,
1.0,SZ,cn_stock_6
00001,HK,hk_stock
"""
for item in normalize(sample):
    print(item)
```

## 4. 适用范围与排查顺序

查得到一个真实证券不代表它就是原表里的那一个。导入文件若来自多家券商，先按来源分别恢复列规则，再合并经确认的记录。出现名称不符、代码后缀不明、科学计数法或小数时，优先找导出前的文件。

## 5. FAQ

**Q：1. 改一下 Excel 显示格式不就好了吗？**

**A：** 显示六个位置可以让数字看起来完整，却不会补回遗失的市场信息。另存为文本后再检查文件内容更可靠。

**Q：2. 我记得这只股票的价格，能据此认出来吗？**

**A：** 价格会变化，多个标的也可能同价。找历史对账单上的完整代码和证券名称，证据强得多。

## 6. 小结

能恢复多少取决于文件还保留了什么。留一份未经修改的导出和一张修复对照表，遇到无法确认的行就暂停，比把整列变成漂亮的六位数更有用。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=zhihu)
