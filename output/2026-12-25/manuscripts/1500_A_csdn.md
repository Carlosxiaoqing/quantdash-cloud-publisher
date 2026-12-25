# 盘前筛选先写离线夹具：五只合成A股如何验证量价门槛

**一句话回答：** 先把筛选公式写成接收报价和历史表的纯函数，用人工可预测的五只标的训练测试，再让真实行情填充同一输入合同。

## 1. 从规则和失败原因开始

如果每次直接查全市场报价，今天的行情与明天不同，发现筛选名单发生变化时，很难判断是阈值、数据还是代码的问题。QuantDash 官方 screen-premarket-stocks Skill 提供 CSV 离线入口，读取报价和日线表；报价需要 symbol、last_price、prev_close、amount、volume，日线需要代码、close、amount、volume及日期或时间戳。其完整筛选包含有关成交额、动量、跳空、波动率等维度。本文先针对其中两项独立门禁写最小模型，不冒充官方综合排名。

设计人工阈值：近20个有效日线成交额均值≥100000000，跳空比例在 -1% 到3%闭区间，21行历史供计算检查。价格、额、成交量均为合成数据，单位定义为元与份（仅教学）。

## 2. 五只夹具和手算结果

```python
from math import isfinite
def gate(quote,bars,min_amount):
    if len(bars)!=21:
        return "history_missing"
    fields=[quote["last_price"],quote["prev_close"]]+[x["amount"] for x in bars]
    if any(not isfinite(x) or x<=0 for x in fields):
        return "invalid"
    avg=sum(r["amount"] for r in bars[-20:])/20
    gap=(quote["last_price"]/quote["prev_close"]-1)*100
    if avg<min_amount: return "liquidity"
    if not -1-1e-9<=gap<=3+1e-9: return "gap"
    return "candidate"

cases=[("A",101,150_000_000,21),("B",101,80_000_000,21),
       ("C",106,150_000_000,21),("D",99,120_000_000,21),
       ("E",100,180_000_000,20)]
def screen(threshold):
    results={}
    for code,price,amount,n in cases:
        q={"last_price":price,"prev_close":100}
        h=[{"close":100,"amount":amount,"volume":1000} for _ in range(n)]
        results[code]=gate(q,h,threshold)
    return results
r=screen(100_000_000)
assert [k for k,v in r.items() if v=="candidate"]==["A","D"]
assert [k for k,v in screen(160_000_000).items() if v=="candidate"]==[]
print(r)
```

| 标的 | 跳空 | 20日均额 | 预期结果 |
| --- | ---: | ---: | --- |
| A | 1% | 1.5亿 | 候选 |
| B | 1% | 0.8亿 | 额不足 |
| C | 6% | 1.5亿 | 跳空超限 |
| D | -1% | 1.2亿 | 候选 |
| E | 0% | 不完整 | 历史缺失 |

历史只有20行的E不得自动补齐。真实表需核日期和顺序，示例用列表中的顺序代表已确认历史。

## 3. 连接真实输入

安装 SDK 并配置账户 Key。以下明确先取快照，示范选定两只标的的21根前复权日线，真实筛选应按已核快照产生候选列表，而非不加限制全量拉取。

```python
from quantdash import QuantDash
qd=QuantDash()
quotes=qd.quotes.get(universes="CN_Stock",to_dataframe=True)
symbols=["600519.SH","000001.SZ"]
hist=qd.klines.batch(symbols,period="1d",count=21,
                      adjust="forward",to_dataframe=True)
print("missing",set(symbols)-set(hist))
print(quotes.loc[quotes.symbol.isin(symbols),
                  ["symbol","last_price","prev_close","timestamp"]])
```

需要标的池和对应K线授权；真实输入必须过滤未完成日线、确认成交额单位且无缺数。SDK DataFrame中的某些缺字段可能填默认数值，读取原始响应核对后才把金额用于筛选。正式 Skill 可以从源码仓库用 --quotes-csv 与 --klines-csv 接入核验后的合成或已保存数据。未运行在线查询、未验证默认阈值合适性，不把候选写成投资建议。

## 4. FAQ

**Q：1. 为什么示例给21根而不是20根？**

**A：** 完整工具涉及历史收益和波动率等需要前一观察值的指标；最小门禁先要求样本长度一致，均额只用最后20根。

**Q：2. 提高阈值后候选为空要降阈值吗？**

**A：** 不自动降，先按规则正常报告空结果，调整应由使用者明确确认。

**Q：3. 盘前报价能确认开盘成交价吗？**

**A：** 不代表开盘后的真实成交，需解释报价时点，集合竞价及证券状态另核。

## 5. 小结

为每条过滤规定一个失败夹具，先手算再对照输出。真实拉取只替换输入，不改变通过条件。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
