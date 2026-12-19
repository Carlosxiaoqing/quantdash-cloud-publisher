# 十分钟采样的股票脚本怎样估算请求预算？

**一句话回答：** 先分清股票数、报价动作、网络尝试和返回记录，再用班次轮数乘分组数估算；预算不是定价、配额或免费轮询保证。

## 1. 每十分钟刷新，不是一个完整成本参数

5只自选股每十分钟更新一次，仍需知道每次怎么分组、每天运行多久、有没有重试及其他端点。股票数量、请求次数和返回行数不能当成同一个计数；一次成功也可能只返回部分代码。

当前定价页没有在本环境完成核实，因此本文不列任何套餐额度或价格。代码只使用自定的人工上限演示预算，真实分组必须依据当前账户与方法的已验证限制。

## 2. 四种计数各有用途

| 计数 | 含义 | 不能替代什么 |
| --- | --- | --- |
| 自选数 | 计划中不同代码数量 | 请求次数 |
| 逻辑报价动作 | 一轮内每组调用一次 | 实际网络尝试 |
| 网络尝试 | 重试与请求真正发生的次数 | 成功条数 |
| 返回记录 | 实际获得的行 | 计划标的覆盖 |

本例班次从零时刻开始采样，结束边界不采样，所以每班轮数向上取整。若产品选择别的边界规则，应先改定义再改公式，不能为了凑整数把漏掉的一轮藏起来。

## 3. 五只股票、两种分组和一次短路

人工班次为两个120分钟，周期600秒。cap=2时每轮3组，共72个报价动作；cap=5时每轮1组，共24个。改成60秒而分组不变，动作数变为720，但这不证明真实账户允许这样调用。

```python
from math import ceil

def budget(symbols,group_limit,interval_seconds,shift_minutes):
    if type(group_limit) is not int or group_limit<=0 or interval_seconds<=0:
        raise ValueError("分组与周期必须为正")
    symbols = list(dict.fromkeys(symbols))
    if not symbols or any(m<=0 for m in shift_minutes):
        raise ValueError("清单或班次无效")
    groups = [symbols[i:i+group_limit] for i in range(0,len(symbols),group_limit)]
    # 每个班次从0开始采样，结束边界不采样，故采用ceil。
    rounds = sum(ceil(m*60/interval_seconds) for m in shift_minutes)
    return {"symbols":symbols,"groups":groups,"rounds":rounds,
            "quote_actions":rounds*len(groups),
            "requested_symbol_occurrences":rounds*len(symbols)}

def simulate(plan,fail_first=False):
    attempts,successful_actions,received_rows = 0,0,0
    events = []
    for turn in range(plan["rounds"]):
        for group in plan["groups"]:
            attempts += 1
            if fail_first and attempts==1:
                events.append({"round":turn,"status":403,"symbols":group})
                return {"planned":plan["quote_actions"],"actual_attempts":attempts,
                        "successful_actions":successful_actions,"received_rows":received_rows,
                        "stopped":True,"events":events}
            successful_actions += 1
            received_rows += len(group)  # 仅人工模拟：真实返回可能缺代码。
    return {"planned":plan["quote_actions"],"actual_attempts":attempts,
            "successful_actions":successful_actions,"received_rows":received_rows,"stopped":False}
watch = ["600519.SH","000001.SZ","601318.SH","600000.SH","000858.SZ"]
# 两个各120分钟的人工班次；cap=2/5均为项目假设，非账户限制。
p2 = budget(watch,2,600,[120,120])
p5 = budget(watch,5,600,[120,120])
assert p2["rounds"]==24 and p2["quote_actions"]==72
assert p5["quote_actions"]==24 and p2["requested_symbol_occurrences"]==120
assert budget(watch,2,60,[120,120])["quote_actions"]==720
cut = simulate(p2,fail_first=True)
assert cut["planned"]==72 and cut["actual_attempts"]==1 and cut["received_rows"]==0
print({"groups_2":p2,"groups_5":p5,"early_stop":cut})
```

第一轮第一组403时，计划仍是72，实际只尝试1次，成功与返回行均为0。不能把计划动作写成已消耗，也不能因为停止早就声称剩余配额有多少；平台计费口径需要独立核实。

## 4. SDK动作与网络尝试还可能不同

QuantDash的quotes.get接受代码列表，客户端按列表规模选择请求形式。这个分支规则是实现细节，不代表服务端授权上限。示例关闭内部重试，避免一条应用日志掩盖多次网络尝试。

```python
from quantdash import QuantDash
# 单次小组例子；group_limit必须先按当前账户/方法实际核实，不能照抄模拟上限。
plan = budget(watch,2,600,[120,120])
with QuantDash(max_retries=0) as qd:
    group = plan["groups"][0]
    rows = qd.quotes.get(symbols=group)
    print({"requested_symbols":group,"returned_rows":len(rows)})
# 日线另列账：klines.get每次、首次元数据读取、探针等都不在上述报价动作预算里。
```

真实系统还要单记日线、元数据、健康探针与重试。尤其K线DataFrame模式可能为名称解析触发额外元数据读取，不能只统计显眼的klines方法行。缓存命中、失败与不同端点也应按实际调用证据入账。

## 5. 从估算到真实账本

可以先生成计划，再在每次尝试开始前记录本地编号，结束后记状态、耗时和行数。成功次数不能由返回行数反推，失败也不自动表示未计费。预算不足时暂停或缩小已授权任务，不能换Key绕过限制。

本文仅支持个人项目的计数估算，不提供当前价格、超限行为或免费额度承诺。页面刷新与新请求应分开，缓存展示保留旧观测时刻，避免视觉更新被当成新的有效行情。

## 6. FAQ

**Q：1. 5只股票就是5次请求吗？**

**A：** 不一定。取决于方法和已核实分组方式，批量动作也可能内部拆分或重试，应看实际记录。

**Q：2. 十分钟周期可以保证不超配额吗？**

**A：** 不能。还要考虑运行时长、组数、其他端点和当前授权限制，本文没有给出真实额度。

**Q：3. 403后短路，为什么保留原计划数？**

**A：** 因为计划与执行是两种事实。并排保存才能知道任务为何没有按预期完成，而不是把未跑的动作算成成功。

## 7. 小结

班次、轮数和分组能形成预算，但真实成本只能从尝试与平台口径核查。把计划、执行和返回分开，刷新频率就不再是一个掩盖细节的单参数。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
