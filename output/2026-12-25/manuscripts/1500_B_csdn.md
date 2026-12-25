# 个人量化行情API选型：用一周任务表估算标的和刷新预算

**一句话回答：** 不要先买套餐再想用途；先列出每次查询多少标的、每隔多久刷新、每天运行多长时间，再按账户实际权限和计量方案选择。

## 1. 把研究任务变成预算清单

只做每日收盘后检查的研究者，与白天每5秒刷新几十只股票的人，数据需求差异很大。官方 SDK 能按一组完整代码查询报价；行情快照不是逐笔成交，读数据也不代表可下单。真实接口的限额、返回频率、行情市场和历史覆盖都需按账户核实，不应从一次成功访问推断永久免费。

| 任务 | 合成设定 |
| --- | --- |
| 上午观察 | 6只，120秒查询一次，60分钟 |
| 下午观察 | 6只，60秒查询一次，30分钟 |
| 日终检查 | 6只，单次 |
| 每周 | 5天，假定工作日均运行 |

区分标的数量上限、每分钟请求、每日消耗量及网络重试。固定时间段采用左闭右开：开始处查询，截止处停止。以下不表示任何平台配额。

## 2. 计算最小理论请求预算

```python
from math import ceil
tasks=[("am",6,3600,120),("pm",6,1800,60),("close",6,1,1)]
def estimate(tasks,group_size):
    total=0; points=0
    for task,n,duration,interval in tasks:
        if min(n,duration,interval,group_size)<=0: raise ValueError(task)
        ticks=ceil(duration/interval)
        batches=ceil(n/group_size)
        total+=ticks*batches
        points+=ticks*n
    return total,points
req,points=estimate(tasks,20)
assert req==61 and points==366
print("day",req,points,"week",5*req,5*points)
```

20是人工分组设置，不能把 SDK 小批GET路由的20视为账户硬上限。估算61个请求槽与366个标的读取槽/日，5天分别305、1830；调用同时到点、重试、辅助查询都可能增加峰值。实际脚本还需记录行情时间戳是否重复及过期，不能因为重新调用就默认有新的价格。

## 3. 获权后验证真实最小样本

```python
from quantdash import QuantDash
qd=QuantDash()
symbols=["600519.SH","000001.SZ"]
df=qd.quotes.get(symbols=symbols,to_dataframe=True)
if df.empty or not set(["symbol","last_price","prev_close","timestamp"])<=set(df):
    raise ValueError("快照缺项")
print(df[["symbol","last_price","prev_close","timestamp"]])
```

用自己的 Key 在安全环境查询，避免把密钥放在共享脚本。真实未返回标的、权限差异和数据延迟应保存。实际的免费功能、单次标的规模、分钟限额、包月价格与服务计量以官方和个人账户为准，本文不报未经核验的数字。

## 4. 三种决策条件

若当前免费获权接口能够在所需时间、市场及频率稳定满足观察需求，而且预算对照实际计量有余量，可先继续使用。若特定市场、分钟数据或请求频率超过权限，再根据有证据的缺口评估扩展。若只是偶尔人工查看价格或学习计算，可能暂不需要 API；先用合成数据完成逻辑和导出。在较快轮询时，应验证新快照产生速度与请求间隔是否匹配，避免重复取得相同数据。

## 5. FAQ

**Q：1. 六只股票意味着一个请求次数还是六个？**

**A：** 逻辑可合并，但实际分块及计量单位须以 SDK 传输与服务账户记录核对。

**Q：2. 免费额度是否包含全市场或深度数据？**

**A：** 不代表包含；每项能力要看当期权限，不能从快照授权推断。

**Q：3. 一周预算可以固定按五天吗？**

**A：** 这里只为合成任务估算，真实日历含节假日、停市及市场差异，需要实际调整。

## 6. 小结

先估算需求，后核调用和账单；把价格、频率、覆盖与授权分开验收，避免为没有使用的能力付费。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
