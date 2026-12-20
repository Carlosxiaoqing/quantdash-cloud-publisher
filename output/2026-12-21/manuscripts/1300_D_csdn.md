# AKShare恢复后何时切回：连续影子验收与一次性来源决策

**一句话回答：** 旧渠道恢复可读以后，先在有限授权窗口做同口径影子对照；达到预设连续合格条件再切回，并保留每次结果的实际来源。

## 1. 恢复可连接不等于恢复可比较

旧渠道故障时改用另一条行情路径，之后一次成功响应很容易让脚本立刻切回。可连接性只能说明某次请求完成，不能证明字段、日期、复权和缺行都与研究合同相符。反复在两源之间切换，也会让旧结果难以重现。

这里讨论本地选择策略，不宣称AKShare或QuantDash自带自动容灾。旧渠道读取必须在自己的授权与频率规则内，故障恢复不是重新加大请求量的理由。影子验证也不应无期限运行。

## 2. 把网络恢复、数据合格与决策分开

可先固定一个代码、有限日线窗口与显式不复权，再核对同日期的OHLC。连接失败、口径不一致和价格残差超出阈值，都会使当前样本不合格，但应在真实日志中保留不同原因。

| 阶段 | 能证明 | 仍不能证明 |
| --- | --- | --- |
| 一次请求成功 | 当次可读取 | 稳定恢复 |
| 连续合同通过 | 样本窗口可比较 | 所有市场等价 |
| 显式切回事件 | 新请求使用所选源 | 历史结果已被重算 |

连续次数是应用选择，下面用3说明状态，不代表服务SLA。跨日计数时还应明确每个样本的时间和唯一性，不能把同一缓存响应重复三次当成三次独立恢复证据。

## 3. 四段恢复过程的人工夹具

人工序列依次经历失败、一次成功、再次失败和连续合格。比较函数检查键与价格，状态机只作选择记录；没有任何网络请求、真实定时器或切源操作。

```python
from dataclasses import dataclass,field
import math
OHLC=("open","high","low","close")
def comparable(old,new):
    if any(old[k]!=new[k] for k in ["symbol","trade_date","adjust"]):return False
    for key in OHLC:
        a,b=old.get(key),new.get(key)
        if not isinstance(a,(int,float)) or not isinstance(b,(int,float)):return False
        if not math.isfinite(a) or not math.isfinite(b) or a<=0 or b<=0:return False
        if abs(a-b)>0.001:return False  # 人工应用阈值，不是服务精度承诺。
    return True
@dataclass
class Gate:
    required:int=3
    streak:int=0
    primary:str="quantdash"
    switches:int=0
    audit:list=field(default_factory=list)
    def observe(self,day,transport_ok,price_match):
        eligible=transport_ok and price_match
        if self.primary=="quantdash":
            self.streak=self.streak+1 if eligible else 0
            if self.streak>=self.required:
                self.primary="legacy";self.switches+=1
        self.audit.append({"day":day,"eligible":eligible,"streak":self.streak,"selected_source":self.primary})
        return self.primary
sample={"symbol":"SYN_A","trade_date":"2024-01-02","adjust":"none",
        "open":10.,"high":12.,"low":9.,"close":11.}
assert comparable(sample,dict(sample))
wrong={**sample,"adjust":"forward"};assert not comparable(wrong,sample)
g=Gate()
# 失败、短暂成功、再次失败、连续合格，随后继续观测。
for day,ok in enumerate([False,True,False,True,True,True,True],1):
    g.observe(day,ok,comparable(sample,sample))
assert [r["selected_source"] for r in g.audit[:5]]==["quantdash"]*5
assert g.switches==1 and g.primary=="legacy"
print(g.audit)
```

## 4. 用实际日线准备对照的一侧

Key由QUANTDASH_API_KEY读取，示例只展示QuantDash这一侧，实际窗口、字段与日期仍要验收。它没有调用旧渠道，也没有执行联网。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    shadow=qd.klines.get("600519.SH",period="1d",count=10,adjust="none",to_dataframe=True)
if shadow.empty or shadow["trade_date"].duplicated().any():raise ValueError("shadow_window_invalid")
print(shadow[["symbol","trade_date","open","high","low","close"]].tail())
# 旧渠道只用自己已有且获授权的读取层，按相同标的/日期/口径另行准备样本。
```

真实比较时，旧样本与新样本应各留来源和版本；相同日期仍可能存在修订，不要静默挑一个替另一个。失败时保存原有主源状态与未完成原因，不自动让请求数量膨胀。

## 5. 切回以后要能解释此前结果

应把source、切换时间、所用合同及通过的样本范围写进运行记录。已经生成的研究结果保留其当时来源；若要按另一源重算，形成新的输出版本。这样切回动作不会把过去的故障痕迹抹掉。

本文仅支持本地状态决策，不提供全市场恢复保证。切回后的持续监控与新的故障策略属于另一项明确配置；例子只允许一次决策，不能被当成会自动反复切源的生产系统。

## 6. FAQ

**Q：1. 一次成功为什么还要继续观察？**

**A：** 网络能读与数据满足合同是不同证据，单次响应不能覆盖波动和口径差异。

**Q：2. 3次合格是官方恢复标准吗？**

**A：** 不是，它是人工示例阈值，实际应按任务、预算和允许频率制定。

**Q：3. 切回后旧结果要更新吗？**

**A：** 先保留原来源和输出；需要重算时另建版本，避免历史研究失去可追踪性。

## 7. 小结

先验证，再明确决策，最后保留来源。旧渠道恢复不应让研究在两套价格之间无声反复变化。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
