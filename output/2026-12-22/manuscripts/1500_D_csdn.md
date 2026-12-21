# 多场景报告只取一次行情：用冻结输入隔离成本假设与数据变化

**一句话回答：** 把取数从场景函数中移出，冻结带口径的输入；各情境只改变假设，并在结果中保存同一份输入摘要。

## 1. 每次重取会混入第二个变量

比较两种手续费时，如果每次都重新请求价格，结果差异可能同时来自成本和行情版本。即使请求参数相同，数据也可能被修订，账户返回范围或缺失状态也可能不同。报告只写“参数A优于B”，便会把输入变化误解释成参数效果。

建立三个阶段：准备并验收输入、冻结研究快照、运行多个场景。场景函数不持有客户端，不自行补数据；缺少必要行直接失败，回到输入阶段处理并生成新版本。这样每次改变数据都会留下明确边界。

## 2. 显式取数并确认共同范围

下面使用QuantDash批量日线，固定截止、周期和不复权。调用返回symbol到DataFrame的映射，应逐标的核对日期、重复与质量，不把一张表的最后一行当成所有股票共同末端。真实执行前需配置环境密钥与权限。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
# 此调用只放在输入准备阶段，不能在每个场景函数里重复调用。
frames = qd.klines.batch(["600000.SH", "000001.SZ"], period="1d", count=20,
    end_time=1797638400000, adjust="none", to_dataframe=True, max_workers=1)
for symbol, frame in frames.items():
    print(symbol, frame[["timestamp", "trade_date", "close"]].tail())
```

“单次取数”在这里指一次受控的输入准备阶段，不保证只有一个HTTP请求。批量方法可能分块，DataFrame名称解析也可能触发元数据请求，SDK重试和服务计费更不能由这一行代码推导。本文没有进行联网查询。

## 3. 输入身份包含参数和内容

|层面|需要保存|
|---|---|
|查询合同|标的、粒度、复权、截止、范围|
|实际内容|排序后的时间和价格、缺项清单|
|观察版本|本地快照身份及准备时间|
|场景假设|成本、执行时刻、股数等明确配置|
|结果关联|输入摘要与场景配置|

只比较查询参数不够，因为相同参数可能取得不同版本；只比较价格摘要也不够，因为同样的数值可能有不同口径。冻结嵌套元组而不只是最外层对象，防止一个场景修改后影响后一个。摘要用于内容关联，不证明真实性或完整性。

## 4. 完整的冻结输入与双场景示例

```python
import json
import hashlib
from dataclasses import dataclass
from decimal import Decimal

@dataclass(frozen=True)
class Input:
    contract: tuple
    rows: tuple

def identity(data):
    text = json.dumps({"contract":data.contract, "rows":data.rows},
                      sort_keys=True, separators=(",",":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()

def scenario(data, cost_bps):
    if cost_bps < 0:
        raise ValueError("negative_cost")
    # 仅合成单股、固定股数、期初买入期末卖出的纸面情境。
    prices = [Decimal(str(r[2])) for r in data.rows]
    if len(prices) < 2 or any(not p.is_finite() or p <= 0 for p in prices):
        raise ValueError("bad_prices")
    qty, rate = Decimal("100"), Decimal(str(cost_bps))/Decimal("10000")
    gross = (prices[-1]-prices[0])*qty
    cost = (prices[0]+prices[-1])*qty*rate
    return {"input_sha256":identity(data), "cost_bps":cost_bps,
            "gross_pnl":str(gross), "assumed_cost":str(cost), "net_pnl":str(gross-cost)}

# 行结构是(timestamp, symbol, close)，合成样本仅单股，不能混股首尾计算。
data = Input(("600000.SH", "1d", "none", 2000, "example-v1"),
             ((1000,"600000.SH",10), (2000,"600000.SH",11)))
before = identity(data)
results = [scenario(data, x) for x in (5, 20)]
assert all(r["input_sha256"] == before for r in results)
try:
    data.rows[0][2] = 999
except TypeError:
    pass
else:
    raise AssertionError("mutable_input")
assert identity(data) == before
print(results)
```

代码使用两条单股合成价格，100股、首日买入末日卖出，成本按双边成交额乘一个假设费率。5和20基点都只是情境，不是某市场或服务收费标准。结果毛损益相同、假设成本不同，且引用相同输入摘要。尝试修改嵌套价格必须失败，顺序不应改变其他场景。

## 5. 从示例到真正研究还缺什么

多股时不能把所有价格混在一个列表取首尾；必须按证券建立持仓与交易账本，再按日期估值。现金、分红、税费、最小费用、滑点、成交限制和缺价都需要独立合同。这个示例不支持声称已经完成真实历史回测，也不是SDK回测服务。

若要改变研究截止、复权或输入质量，应重新准备快照，并把新一组场景与旧组分开。输入共享只能控制一个实验变量，不能证明手续费设定合理、交易可以成交或结果具有预测能力。保存被拒绝场景和错误原因，不能只留下最漂亮的一组输出。

## 6. FAQ

**Q：1. 用同一个DataFrame引用就算冻结吗？**

**A：** 不算。场景可能原地修改它。应使用不可变结构、深复制隔离或受控只读接口，并核对执行前后身份。

**Q：2. 参数相同的两次查询可以视为同一输入吗？**

**A：** 应比较实际内容与观察版本，不能仅凭查询参数认定相同。

**Q：3. 怎样减少比较中的干扰？**

**A：** 场景函数只接收已验收输入和明确假设，不在内部取数、补数或改数据；结果保存输入摘要与全部配置。

## 7. 小结

先固定研究数据，再改变情境假设。让取数、计算和结果关联各有清晰合同，才能知道报告差异究竟来自哪里。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
