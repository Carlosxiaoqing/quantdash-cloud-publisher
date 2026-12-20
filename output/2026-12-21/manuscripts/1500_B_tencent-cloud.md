# 给行情特征做未来扰动：三根后续bar能否改变过去的值？

**一句话回答：** 固定同一份历史快照，只改变截止日之后的输入，再比较过去特征是否逐点不变；前缀变化说明存在未来依赖线索，但单项通过不是整套策略免责。

## 1. 图形合理不等于特征只用了过去

滚动指标画出来很平滑，仍可能把后面的数据带进早先值。常见例子包括居中窗口，以及先用整张表计算均值标准差再回填每个日期。回测表看似完整，信息可得时间却已经被改写。

未来扰动测试只回答一个窄问题：改变未来输入会不会改变过去输出。它不看收益是否好看，也不需要真实极端行情；应先固定原始快照，使其他因素保持不变。

## 2. 比较时必须把输入变化控制住

截止日之前的价格、键、参数与索引都应完全相同，仅让未来三根人工值显著变化。不要一边重新抓数据，一边用新旧结果比较，否则历史修订和复权变化会混入，无法区分是代码依赖还是输入版本改变。

| 算法 | 本例预期 | 原因 |
| --- | --- | --- |
| 尾随3根均线 | 历史前缀不变 | 每点只用当前及过去 |
| 居中3根均线 | 边界前缀变化 | 包含后续一根 |
| 全表标准化 | 多处前缀变化 | 均值标准差使用未来 |

预热期NaN也属于输出合同，应比较缺值位置，不先删掉它们。给差异设置容忍度时，也要区分浮点实现误差与实质依赖，不能用宽容忍阈值掩盖明显变化。

## 3. 只改未来三根的离线对照

十二个人工观测键并非实际交易日历。代码验证过去输入未改，再将三种函数的历史前缀分别比较。错误函数故意保留作对照，不应用在正式策略中。

```python
import pandas as pd
# 人工十二根bar，所有价格仅用于依赖方向演示。
frame=pd.DataFrame({"trade_date":pd.date_range("2024-01-01",periods=12),
                    "close":[10.,11.,12.,11.,13.,12.,14.,13.,15.,14.,16.,15.]})
cutoff=frame.loc[8,"trade_date"]
changed=frame.copy(deep=True)
future=changed["trade_date"]>cutoff
assert future.sum()==3
changed.loc[future,"close"]*=1000
assert changed.loc[~future].equals(frame.loc[~future])
def trailing(f):return f["close"].rolling(3,min_periods=3).mean()
def centered(f):return f["close"].rolling(3,min_periods=3,center=True).mean()
def whole_sample_scale(f):
    x=f["close"];return (x-x.mean())/x.std(ddof=0)
def prefix_unchanged(function,before,after,through):
    a=function(before).loc[before["trade_date"]<=through]
    b=function(after).loc[after["trade_date"]<=through]
    return a.equals(b)  # 同一索引、相同缺值位置与数值；不先删NaN。
checks={"trailing_ma":prefix_unchanged(trailing,frame,changed,cutoff),
        "centered_ma":prefix_unchanged(centered,frame,changed,cutoff),
        "whole_sample_z":prefix_unchanged(whole_sample_scale,frame,changed,cutoff)}
assert checks=={"trailing_ma":True,"centered_ma":False,"whole_sample_z":False}
print(checks)
# 通过不代表收盘信号可以按同一收盘价成交，信号可用时间仍要另验。
```

## 4. 真实样本先固定，再进入同一检查

SDK负责提供显式口径的日线，Key从QUANTDASH_API_KEY读取。下面只展示固定样本的准备步骤，没有执行联网或回测。实际数据应另记来源、请求参数和内容身份。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    frozen=qd.klines.get("600519.SH",period="1d",count=60,adjust="none",to_dataframe=True)
if frozen.empty or frozen["trade_date"].duplicated().any():raise ValueError("invalid_snapshot")
frozen=frozen.sort_values("timestamp").reset_index(drop=True)
frozen["trade_date"]=pd.to_datetime(frozen["trade_date"])
# 先保存自己的固定样本与参数；比较时只复制该快照，不再次拉取新版本混入修订。
print(frozen[["symbol","trade_date","close"]].tail())
```

是否采用调整价应由研究问题决定；本例用none减少口径歧义，不证明其他调整没有修订。后续扰动必须在同一快照副本上进行，不能把不同下载时点的两张表当作只改变了未来。

## 5. 通过一项后还要检查可用时间和全流程

尾随均线在这个夹具中前缀不变，只能说明这次依赖方向检查没有发现问题。信号若用收盘后才能得到的字段，仍不能按同一收盘价假设成交；全样本选股、未来标签、训练划分和证券池也可能带来其他信息问题。

本文仅支持对单项特征做本地扰动审查，不提供完整策略无偏保证。应将未通过的函数、最早变化日期、输入版本和参数一起记录，再定位依赖位置；修复后形成新验收，而不覆盖旧失败记录。

## 6. FAQ

**Q：1. 前缀不变就能证明策略没有未来信息吗？**

**A：** 不能，这只检查当前函数和样本，数据可用时间、证券池、训练流程及成交模型仍需单独审查。

**Q：2. 为什么不删掉均线开始的NaN再比较？**

**A：** 预热缺值位置本身也是合同，删掉可能遮住索引或窗口对齐问题。

**Q：3. 两次下载结果不同能用此测试判错吗？**

**A：** 先固定同一快照，否则资料修订与口径变化会混入，不能单独归因给函数。

## 7. 小结

让未来输入只能影响它之后的结果，是一项可检查的要求。保存固定样本、对照错误函数并记录前缀差异，能把看似合理的图形变成更具体的证据。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
