# 盘前候选池靠不靠谱？先用五只假的股票验收一次

**一句话回答：** 先问这个工具能不能把你明确认为不合格的样本排除掉，在这一点通过之前，没必要耗费真实行情额度。

## 1. 给每只合成股票安排一个角色

真正有用的测试不只是列出五条全都通过的记录。假设你的研究条件是过去20个已完结日线成交额均值至少一亿元、盘前相对前收变化不高于3%且不低于-1%。构造两只合格样本、一只低成交额、一只跳空过大、一只历史不足。官方 QuantDash 盘前筛选 Skill 支持 CSV 输入，方便用保存的报价和日线重放；实际工具还含多项因子、评分和数据边界。以下只讲如何用这两个条件做人工期望，不复制复杂排名。

| 合成标的 | 报价/前收 | 21行历史 |
| --- | --- | --- |
| P | 102/100 | 每日1.3亿元 |
| Q | 100/100 | 每日0.6亿元 |
| R | 110/100 | 每日2亿元 |
| S | 99/100 | 每日1亿元 |
| T | 100/100 | 缺最后2行 |

## 2. 先把名单手写出来

P和S通过；Q因为金额不够，R因为跳空过大，T缺日线。若金额门槛改为1.1亿元，S也不该出现。用整数比较价格以避免边缘计算误判（示例固定前收100，不代表真实标的定价精度）。

```python
from decimal import Decimal as D
def reason(p,prev,amounts,budget):
    if len(amounts)!=21: return "缺历史"
    if any(x<=0 for x in amounts) or p<=0 or prev<=0: return "无效值"
    if sum(amounts[-20:])<budget*20: return "低成交额"
    gap=(D(p)/D(prev)-1)*100
    if not D("-1")<=gap<=D("3"): return "跳空限制"
    return "进入候选"
data={"P":(102,[130_000_000]*21),"Q":(100,[60_000_000]*21),
      "R":(110,[200_000_000]*21),"S":(99,[100_000_000]*21),
      "T":(100,[180_000_000]*19)}
def names(min_amount):
    return {k:reason(p,100,h,min_amount) for k,(p,h) in data.items()}
print(names(100_000_000))
assert [k for k,v in names(100_000_000).items() if v=="进入候选"]==["P","S"]
assert [k for k,v in names(110_000_000).items() if v=="进入候选"]==["P"]
```

上线前加入负值、重复日期、字段缺失和另一市场标的，明确它们因何不参与。不能为了结果符合期望而自动改条件。

## 3. 数据源接入的顺序

先看报价是集合竞价、昨日最后值还是盘中快照。获权后可在本机安装 QuantDash，从自己环境变量读取密钥：

```python
from quantdash import QuantDash
qd=QuantDash()
q=qd.quotes.get(universes=["CN_Stock"],to_dataframe=True)
print(q[["symbol","last_price","prev_close","timestamp"]].head())
choose=["600519.SH","000001.SZ"]
b=qd.klines.batch(choose,period="1d",count=21,adjust="forward",
                  to_dataframe=True)
for s in choose:
    print(s,len(b[s]) if s in b else "missing")
```

示意代码用固定两只股票避免把整个标的池都送进历史接口；真正程序应先过滤再批量取数。需要核实标的池权限、快照延迟、amount的实际量纲以及每根K线日期。即使返回21行，也可能包括未结束当日或重复时间，必须核对。CSV完整测试方式由官方 Skill 实际说明确定；人工构造值不等同于真实行情或官方排名证明。

## 4. FAQ

**Q：1. 盘前先用纯人工数据有什么意义？**

**A：** 它能固定每个输入和预期输出，帮助识别程序逻辑错误，独立于市场变化。

**Q：2. 通过测试就说明筛选能盈利吗？**

**A：** 不代表盈利，仅能说明夹具对应的规则行为符合预期。

**Q：3. 缺少某只股票日线能先让它入池再补吗？**

**A：** 可设待查列表，不可将未知记录计入已通过候选，不能放松阈值凑数。

## 5. 小结

先让每次阈值变更都能被测试解释，之后才接入真实数据。把名单和原因同时输出，比只显示排序更适合后续复核。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
