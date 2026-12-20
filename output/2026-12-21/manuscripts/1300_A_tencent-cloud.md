# 股票数据迁移双跑怎样停：按字段验收，给两个来源分别设预算

**一句话回答：** 双跑应有有限窗口、逐字段验收和每个来源独立预算；一个字段有疑点，只保留该范围的对照，不让整套旧源无限续跑。

## 1. 长期双跑为什么会失去终点

迁移开始时，旧源与新源各读一遍有助于发现口径差异。但如果只写“再观察一阵”，全量双跑会变成默认运行状态。没有结束标准，就无法区分仍在排查的问题与早已完成的验证。

先列出必须验证的股票、字段、复权和窗口。通过的项应形成验收记录，剩余异常项另建清单。本文不比较供应商当前价格、免费额度或真实账单，也不以接口返回一次成功证明长期稳定。

## 2. 验收合同与费用计数是两条线

价格比较必须先对齐日期、代码与复权。下面的0.01只是人工差异阈值，不是市场最小报价刻度，也不能代表复权算法误差的普遍容忍度。若调整口径不同，应先标为不可直接比较。

| 状态 | 本地处理 |
| --- | --- |
| 足够窗口且字段一致 | 停止该项旧源影子读取 |
| 某代码某字段异常 | 仅该键保留复核计划 |
| 旧源预算不足 | 暂停旧源对应读取，保留未完成项 |
| 新源预算不足 | 暂停新源对应读取，不自动加读旧源 |

逻辑调用次数不是精确账单。SDK重试、批量拆分和名称元数据都可能改变底层请求数；真实计费要依据自己的合约和供应商记录，不能按字段数乘出一个貌似准确的费用。

## 3. 两周人工记录如何产生停止清单

示例仅使用观测序号，不模拟真实交易日历。四个股票/字段键中三个合格，最后一个保留异常。两个来源各自检查下一轮是否超出应用上限；这不是实际调度器，也没有发起双源请求。

```python
from collections import defaultdict
from decimal import Decimal
# 两周人工观测序号；不代表真实交易日或当前收费方案。
rows=[]
for day in range(1,15):
    for symbol in ["SYN_A","SYN_B"]:
        for field in ["open","close"]:
            rows.append({"day":day,"symbol":symbol,"field":field,"adjust":"none",
                         "old_ok":True,"new_ok":True,
                         "delta":"0.03" if (day==14 and symbol=="SYN_B" and field=="close") else "0.001"})
def shadow_plan(records,window=10,tolerance=Decimal("0.01")):
    groups=defaultdict(list)
    for row in records:groups[(row["symbol"],row["field"],row["adjust"])].append(row)
    output=[]
    for key,group in groups.items():
        group=sorted(group,key=lambda r:r["day"])
        if len({r["day"] for r in group})!=len(group):raise ValueError("duplicate_day")
        sample=group[-window:]
        passed=len(sample)==window and all(r["old_ok"] and r["new_ok"] and abs(Decimal(r["delta"]))<=tolerance for r in sample)
        output.append({"key":key,"stop_old_shadow":passed,
                       "reason":"window_passed" if passed else "scoped_review_required"})
    return output
# 应用自己的逻辑调用上限，不是供应商配额。一次请求可能返回多个字段。
budgets={"old":{"used":29,"cap":30},"new":{"used":28,"cap":40}}
def may_request(provider,next_calls):
    b=budgets[provider]
    return next_calls>=0 and b["used"]+next_calls<=b["cap"]
plan=shadow_plan(rows)
assert sum(r["stop_old_shadow"] for r in plan)==3
assert next(r for r in plan if r["key"][:2]==("SYN_B","close"))["stop_old_shadow"] is False
assert not may_request("old",2) and may_request("new",2)
print(plan);print({k:may_request(k,2) for k in budgets})
```

## 4. QuantDash日线作为一侧输入

0.1.0客户端可表达日线周期与显式adjust，返回DataFrame里有OHLC及日期。Key由QUANTDASH_API_KEY读取；下面代码仅展示新源一个逻辑调用，未执行联网。

```python
from quantdash import QuantDash
# 只展示新源一次逻辑读取；旧源由自己的授权适配器提供，不自动双跑。
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty or bars["trade_date"].duplicated().any():raise ValueError("incomplete_or_duplicate")
print({"logical_calls":1,"returned_rows":len(bars),
       "actual_start":bars["trade_date"].min(),"actual_end":bars["trade_date"].max()})
```

若要同旧文件比较，应先记录旧文件的授权、定义与实际日期，再选同键数据。请求20根不保证覆盖某两周；不能为补齐观察窗而生成缺失bar。to_dataframe的名称解析也可能带来额外元数据读取，不宜把logical_calls直接当服务端账单。

## 5. 到期但未通过，应保留未完成而非悄悄延期

有限窗口到期后仍有差异，可以把对应代码、字段、资料版本和疑点带入单独调查。暂停双跑不等于承认某一方错误；旧源退出也不意味着其他市场已经验收。

本文仅支持本地验收与预算决策，不支持自动采购、账单读取或无限故障重试。两个来源任何一边达到应用限制，都应先停止该边并报告，不能通过把压力转移给另一边来绕开预算。

## 6. FAQ

**Q：1. 一次请求返回多个字段，应该算多次吗？**

**A：** 本地先按实际逻辑调用记账，字段验收另记；底层请求和供应商计费仍需单独对照。

**Q：2. 一个复权问题会让所有股票继续双跑吗？**

**A：** 应将问题缩到具体键和窗口，已经通过的项目保留验收结果，不默认重新扩大范围。

**Q：3. 达到预算后能自动改用另一源吗？**

**A：** 不能由本例自动决定。另一源也有独立限制和数据口径，切换需要自己的明确规则。

## 7. 小结

让双跑以验收清单结束，而不是以感觉结束。字段问题局部留痕，来源预算各自负责，退出旧源后仍能解释留下了什么证据。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
