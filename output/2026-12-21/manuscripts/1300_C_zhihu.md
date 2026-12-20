# 换美股周线接口前，为什么要先问自己看的到底是哪种价格？

**一句话回答：** 原价、调整价与个人成本回答不同问题；先固定用途和旧脚本参数，再迁移周线，才能解释新旧报表为何不同。

## 1. 两个周报都写收盘价，仍可能不可比

旧yfinance脚本生成一张周报，新SDK也能返回周线，表头都是close。可是一旦两张表使用的调整方式不同，相同的收益公式会给出不同答案。此时先改公式去追旧结果，反而可能把输入差异藏起来。

应先找旧环境版本和调用设置。这里不猜第三方当前默认，也不把曾经运行成功当成口径证据。本人持仓成本还属于另一份事实：成交与份额记录不能被行情周报覆盖。

## 2. 用“拿来做什么”决定输入合同

原价展示可以明确选择none，价格研究则另选写清楚的调整口径。QuantDash客户端支持1w及显式adjust，但参数可传不等于账户覆盖已经实测。

| 问题 | 应先确定 |
| --- | --- |
| 当时市场显示的价格 | 原价、市场日期、币种 |
| 某种调整后的价格变化 | 调整定义、窗口与数据版本 |
| 自己到底花了多少钱 | 实际成交、费用和份额变动 |

本文为研究示例选择forward，其他研究可以有自己的明示合同。不要因新旧参数名字相近，就推断分红或拆分算法完全一致。

## 3. 一段人工历史怎样得出两个变化值

下面用两份人工序列区分用途。W3同一位置的比值不同，原因是输入不同；程序也会拒绝把调整流交给原价展示。日期标签W1到W4只是演示，不对应真实行情。

```python
import pandas as pd
import math
# 人工变价历史；不是AAPL真实走势，也不代表任何供应商的复权公式。
raw=pd.DataFrame({"week":["W1","W2","W3","W4"],"close":[100.,102.,51.,52.]})
adjusted=pd.DataFrame({"week":["W1","W2","W3","W4"],"close":[50.,51.,51.,52.]})
bundle={"display":{"basis":"raw","adjust":"none","currency":"USD","frame":raw},
        "research":{"basis":"adjusted","adjust":"forward","currency":"USD","frame":adjusted}}
def select(purpose,streams):
    wanted={"display":("raw","none"),"research":("adjusted","forward")}[purpose]
    item=streams[purpose]
    if (item["basis"],item["adjust"])!=wanted:raise ValueError("basis_mismatch")
    if item["currency"]!="USD" or item["frame"]["week"].duplicated().any():raise ValueError("contract_mismatch")
    frame=item["frame"].copy()
    if not frame["close"].map(lambda x:pd.notna(x) and math.isfinite(x)).all() or (frame["close"]<=0).any():raise ValueError("invalid_close")
    frame["price_change"]=frame["close"]/frame["close"].shift(1)-1
    return frame
shown=select("display",bundle);study=select("research",bundle)
assert shown.loc[2,"price_change"]==-0.5 and study.loc[2,"price_change"]==0
bad={**bundle,"display":bundle["research"]}
try:select("display",bad);raise AssertionError("口径本应拒绝")
except ValueError as e:assert str(e)=="basis_mismatch"
print(shown);print(study)
```

## 4. 实际迁移时要记录环境与参数

先核对安装版本，再保留旧脚本实际设置。新侧将period与adjust显式传入，两次读取仍须分别检查窗口，而非假定返回12个完整周。

```python
from quantdash import QuantDash
from importlib.metadata import version,PackageNotFoundError
print({"quantdash_version":version("quantdash")})
try:old_version=version("yfinance")
except PackageNotFoundError:old_version="not_installed"
print({"legacy_library_version":old_version})
# 旧脚本参数还需从自己的配置/调用记录核对，不能凭库版本猜auto_adjust等设置。
with QuantDash(max_retries=0) as qd:
    display=qd.klines.get("AAPL.US",period="1w",count=12,adjust="none",to_dataframe=True)
    research=qd.klines.get("AAPL.US",period="1w",count=12,adjust="forward",to_dataframe=True)
for name,frame in [("display",display),("research",research)]:
    if frame.empty or frame["trade_date"].duplicated().any():raise ValueError(name+"_window_invalid")
    print(name,frame[["timestamp","trade_date","close"]].tail())
```

认证值从环境读取，结果里只记录公开参数。若旧库不在当前环境，输出not_installed是在报告证据缺口，不是推定某个历史版本。这里没有跑网络，也没有验证当前美股覆盖。

## 5. 看见平滑序列后仍需防止另一种误解

调整价序列用于某种价格研究，不会自动变成自己的投资收益。个人分红到账、再投份额、费用和税务若参与问题，必须来自独立记录。周线相邻变化还需注明是否含当前未结束周。

这套分流不代表所有供应商算法等价，也不代替账户权限核查。保存旧输入与旧结果以后，新口径应形成新版本，才能让读者知道改变来自数据定义，而不是代码在无声地变动。

## 6. FAQ

**Q：1. 为什么不直接相信库的默认选择？**

**A：** 默认可能随版本或旧脚本设置不同，明确记录才便于复现。

**Q：2. 把展示和研究拆开会重复吗？**

**A：** 它们服务不同合同；重复的是必要的身份信息，不能为了省列而混用价格。

**Q：3. 四周人工数据证明新源更准确吗？**

**A：** 没有。它只演示口径错配的后果，不是供应商准确度或真实收益测试。

## 7. 小结

迁移周线之前先辨认价格的用途。原价、调整价和个人成本各有来源，清楚的标签才能让同一条公式给出可解释的结果。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
