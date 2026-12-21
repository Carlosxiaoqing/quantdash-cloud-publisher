# 北交所样本识别别只看数字前缀：代码后缀与元数据交叉核对

**一句话回答：** 把.BJ后缀当作候选条件，再用已核实的交易所映射、区域和证券类型交叉检查；仅凭数字前缀不能完成分类。

## 1. 数字看起来像，不代表证券身份已确定

从代码表筛选样本时，常见做法是判断开头几位数字。这样容易把历史格式、录入错误或其他证券混入统计。更危险的是发现不符合预期就自动改后缀，程序可能把用户想查询的证券变成另一个标识。

保留输入，分别记录代码后缀判断和元数据判断，再比较它们。冲突是一项有用结果，应进入复核清单。本文讨论本地研究样本识别，不提供历史所有代码映射，也不以数字规则推断某只股票当前一定存在或账户一定有权限。

## 2. 先读元数据，再按授权观察行情

QuantDash的instruments.get传入列表时返回元数据列表，字段模型含symbol、code、exchange、region和type。quotes.get按代码列表读取行情。下面的920047.BJ及沪深代码只是查询参数例子，代码没有实际执行，也不声称当前有这些返回。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
symbols = ["920047.BJ", "600000.SH", "000001.SZ"]
metadata = qd.instruments.get(symbols)
quotes = qd.quotes.get(symbols=symbols)
print([{k:r.get(k) for k in ["symbol", "code", "exchange", "region", "type"]}
       for r in metadata])
print([{k:r.get(k) for k in ["symbol", "timestamp", "last_price"]} for r in quotes])
```

关联必须按完整symbol，不能按两个列表相同位置zip，因为缺项会让后续全部错位。元数据缺失和行情缺失分别记录；有元数据不等于有行情权限，有行情也不自动补全交易所或证券类型。

## 3. 哪些证据足以进入北交所股票样本

|检查|处理|
|---|---|
|输入完整代码以.BJ结束|成为候选，不直接定性|
|返回symbol与输入一致|防止关联到其他证券|
|exchange映射已确认|与后缀交叉核对|
|region为CN，type为stock|限定本题研究范围|
|字段缺失或冲突|review，保留输入不改码|

所核对SDK把exchange定义为字符串，没有给本文提供完整取值映射。因此不能猜一个字符串当成线上北交所代码。应从有证据的文档和授权样本确认并记录映射版本；没有映射时即使后缀正确也保持review。

## 4. 完整的分类与冲突示例

```python
def classify(symbol, metadata, bj_exchange_values):
    suffix_bj = symbol.endswith(".BJ")
    if metadata is None:
        return {"symbol":symbol, "status":"review", "reason":"missing_metadata"}
    if metadata.get("symbol") != symbol:
        return {"symbol":symbol, "status":"review", "reason":"symbol_mismatch"}
    if bj_exchange_values is None:
        return {"symbol":symbol, "status":"review", "reason":"unverified_exchange_mapping"}
    keys = ("exchange", "region", "type")
    if any(metadata.get(k) is None for k in keys):
        return {"symbol":symbol, "status":"review", "reason":"missing_field"}
    exchange_bj = metadata["exchange"] in bj_exchange_values
    if suffix_bj != exchange_bj:
        return {"symbol":symbol, "status":"review", "reason":"suffix_exchange_conflict"}
    if suffix_bj and (metadata["region"] != "CN" or metadata["type"] != "stock"):
        return {"symbol":symbol, "status":"review", "reason":"region_or_type_conflict"}
    return {"symbol":symbol, "status":"bj_stock" if suffix_bj else "other"}

# TEST_BJ为合成枚举，不能直接作为线上exchange实际值。
allowed = {"TEST_BJ"}
metadata = {"symbol":"920047.BJ", "exchange":"TEST_BJ", "region":"CN", "type":"stock"}
assert classify("920047.BJ", metadata, allowed)["status"] == "bj_stock"
assert classify("920047.BJ", None, allowed)["reason"] == "missing_metadata"
assert classify("920047.BJ", metadata, None)["status"] == "review"
wrong = {**metadata, "symbol":"920047.SH"}
assert classify("920047.SH", wrong, allowed)["reason"] == "suffix_exchange_conflict"
print(classify("920047.BJ", metadata, allowed))
```

离线例子特意使用TEST_BJ，说明它不是产品枚举。正确样本、缺元数据、映射未核实和错误后缀分别有结果。代码从不把920047.SH改成.BJ，只报告后缀与合成交易所映射冲突；真实环境需要先装入实际已核实的映射。数字前缀完全不参与决定。

## 5. 报表保留拒绝路径比强行归类更重要

建议分别列出候选数、元数据确认数、行情有返回数、冲突数和未知数。分类后再按实际需要统计，而不是让unknown自动落入“其他市场”。元数据观察时刻与行情时间也需保留，不能把今天的分类直接当成所有历史日期的身份。

本文不支持全部历史证券覆盖、历史改码关系或自动纠错。证券类型字符串的存在也不证明所有扩展字段齐全。缺项原因没有证据就留未知，后续核实只更新新的分类版本，原输入和此前判定保持可追溯。

## 6. FAQ

**Q：1. 看到.BJ还要查元数据吗？**

**A：** 若报表要求确认普通股票身份，应核对区域、类型及交易所。后缀只是候选依据。

**Q：2. exchange应该填什么值？**

**A：** 按实际文档和获授权返回核实，不照抄本文的TEST_BJ；映射未确认时保持待审。

**Q：3. 错误后缀能否自动纠正？**

**A：** 本文不纠正。先保留输入和冲突原因，再由明确的校验流程确认目标证券，避免查询对象被悄悄改变。

## 7. 小结

用完整标识关联元数据与行情，保留分类依据和冲突。让未知有去向，比用前缀规则给所有输入硬贴市场标签更可靠。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
