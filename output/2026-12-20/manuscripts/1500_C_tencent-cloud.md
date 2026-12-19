# 旧行情脚本迁移：只换价格适配层，保留观察规则

**一句话回答：** 迁移时先定义本地观察合同，只把最新价和昨收映射进去；用同一组合成语义样本检查换位错误，不继承旧源没有证据的字段。

## 1. 规则没变，输入含义却可能变了

从新浪、东财相关脚本或其他旧程序迁移时，最容易出现的不是pandas语法错误，而是把最新价与昨收换位。两列都能转成数字，程序甚至继续产生“合理”的涨跌幅，错误更不容易被发现。

旧接口字段是否仍稳定，需要以自己的已核查样本和当前资料为准。本文不介绍抓取流程，也不声称任何旧站现在使用示例中的字段名。

## 2. 只给规则一份明确的本地输入

本地观察规则只需要symbol、last和previous，分别表示目标代码、最新价与对应昨收。QuantDash字段last_price和prev_close有明确角色，不能因为都是价格就互换。

| 本地字段 | 旧冻结样本示意 | 新客户端字段 |
| --- | --- | --- |
| symbol | 自己确认的code映射 | symbol |
| last | latest | last_price |
| previous | yesterday_close | prev_close |

没有证据的换手率、资金流或涨停状态不进入合同。迁移不应顺便猜出旧程序没有记录的字段，也不因为新接口列更多就改变观察规则。

## 3. 合成样本让语义交换真正失败

下面价格10.20与9.90完全人工，旧字典也是自建夹具。两适配器应得到同一观察对象；随后故意交换新字段值，fixture_contract按已知语义预期报警。

```python
from decimal import Decimal
from copy import deepcopy

def positive(value):
    x = Decimal(str(value))
    if not x.is_finite() or x<=0: raise ValueError("价格无效")
    return x

def old_observation(row):
    # 只是自己冻结样本的合同，不声称任何旧站当前字段仍如此。
    if row["code"]!="600519":raise ValueError("旧样本代码不匹配")
    return {"symbol":"600519.SH","last":positive(row["latest"]),
            "previous":positive(row["yesterday_close"])}

def new_observation(row):
    if row.get("symbol")!="600519.SH":raise ValueError("新响应代码不匹配")
    return {"symbol":row["symbol"],"last":positive(row["last_price"]),
            "previous":positive(row["prev_close"])}

def observe_rule(item,threshold=Decimal("0.02")):
    return item["last"]/item["previous"]-1>threshold

def fixture_contract(expected,actual):
    if expected!=actual:
        raise ValueError("fixture_semantic_mismatch")
    return True
old = {"code":"600519","latest":"10.20","yesterday_close":"9.90"}
new = {"symbol":"600519.SH","last_price":"10.20","prev_close":"9.90","timestamp":1000}
a,b = old_observation(old),new_observation(new)
assert fixture_contract(a,b) and observe_rule(a)==observe_rule(b)
swapped = deepcopy(new)
swapped["last_price"],swapped["prev_close"] = swapped["prev_close"],swapped["last_price"]
try:
    fixture_contract(a,new_observation(swapped))
    raise AssertionError("故意交换字段本应报警")
except ValueError as exc:
    assert str(exc)=="fixture_semantic_mismatch"
print({"synthetic":True,"old_rule":observe_rule(a),"new_rule":observe_rule(b)})
```

报警依据是受控夹具的已知对应关系，不是“最新价一定高于昨收”。真实股票可以下跌，不能用涨跌方向猜字段是否换位。夹具保护映射实现，但不证明每次真实上游数值都没有问题。

## 4. 新接口调用后仍核对身份与时点

QuantDash原始快照列表可以读取last_price、prev_close、symbol和timestamp，Key由QUANTDASH_API_KEY提供。接入后用同一个本地规则，不为了结果一致而把不同时点的真实报价强行对齐。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    rows = qd.quotes.get(symbols=["600519.SH"])
if len(rows)!=1:raise ValueError("快照缺项或重复")
item = new_observation(rows[0])
print({"symbol":item["symbol"],"observation_condition":observe_rule(item),
       "timestamp":rows[0]["timestamp"]})
# 实时值没有冻结旧值作答案；不把fixture_contract用于不同时间的真实报价比较。
```

两个来源如果观测时点不同，真实数字本来可能不同。不能把冻结旧价格当作当前答案验证新服务；线上质量还需时戳、权限、单位与资料来源依据。相近字段名也不自动证明跨源口径相同。

## 5. 迁移应该缩小变化面

保留规则函数，只替换输入适配层，再用受控样本测试。历史冻结样本应带版本与来源，新的线上结果另存，不覆盖旧证据。若某字段无法找到等价来源，应报告缺项，而不是补一个默认值继续观察。

本文仅支持自己的观察规则迁移，不提供旧站接口稳定性结论、自动备源或未授权读取方案。规则输出只是研究观察条件，不是买卖建议或成交承诺。

## 6. FAQ

**Q：1. 值都为正，为什么还会映射错误？**

**A：** 正数检查只验证数值基本形态，不能验证列的语义；最新价与昨收都为正也可能被交换。

**Q：2. 真实两源价格不同就说明迁移失败吗？**

**A：** 不一定，先核代码、时点与口径。不同时间的真实观测不能按合成等值夹具直接比较。

**Q：3. 新接口没有旧规则需要的字段怎么办？**

**A：** 明确列缺项并停止依赖它的部分，不从相似字段或模型常识猜一个替代值。

## 7. 小结

让规则输入的含义固定，再换适配器。受控语义夹具比“程序没报错”更能发现换位问题，但真实数据质量依旧需要独立检查。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
