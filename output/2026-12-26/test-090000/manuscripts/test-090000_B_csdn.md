# CSV 股票代码丢失前导零：用字段约束生成候选，再校验市场

**一句话回答：** 先按文本读入并保存原值，只对已知六位股票代码且交易所明确的记录补零，经过元数据核对和人工确认再取行情。

## 1. 给自动修复划定一个足够窄的范围

从 Excel 复制后，单元格可能显示六位，导出的 CSV 却只剩一位。若先用浮点读入，之后连 1 和 1.0 的差别都抹掉了。导入程序应保留文件、行号与原始字符串。交易所和品种来自可信的导出约定，不能根据价格或名称相似度反推。

| 输入|已知条件|动作 |
| --- | --- | --- |
| 000001|深圳股票六位|保留原值 |
| 1|深圳股票六位|生成 000001.SZ 候选 |
| 1.0|数值转换过程不明|转人工 |
| 00001|香港证券|交给对应市场规则 |

## 2. 用 Python 复现关键步骤

示例用 csv.DictReader 默认的文本读取方式，显式判断 ASCII 数字和长度。前两条会指向同一个候选，原始行却必须分别保留。第三条缺少市场，第四条存在小数点，第五条属于其他规则，都不能进入自动补位。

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

## 3. 接到获权数据源

把去重后的候选交给配置了密钥的后端。用空的 confirmed 先查元数据，对照地区 CN、品种 stock、交易所与导入文件的对应关系。确认后再传回选中集合，按完整 symbol 回填报价。若一条报价缺失，在两条原始行上都保留缺失原因。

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

这段规则仅适用于有可靠列定义的沪深股票。长度正确不能证明上市身份，证券类别也可能与股票清单不一致。出现同一候选对应矛盾名称时，先隔离整组。保存映射表时显式写入文本格式，防止用户重新打开表格后再次丢零。

## 5. FAQ

**Q：1. 能直接对整列用 zfill 吗？**

**A：** 它只处理字符串长度，无法验证代码所属市场，还可能保留符号或空格。先把格式和证券身份分开验。

**Q：2. 候选代码重复要删掉一条吗？**

**A：** 查询时可以合并，审计时保留所有原始行。若原表含不同账户或来源，删除会破坏各自的对应关系。

## 6. 小结

把修复结果分为原值、候选、已确认和未返回四栏，比覆盖代码列更容易追查。下次换数据源时也能重跑映射，不必猜上一轮补了几个零。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
