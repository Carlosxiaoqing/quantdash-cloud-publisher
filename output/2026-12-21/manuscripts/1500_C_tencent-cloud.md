# 紧凑JSON行情进pandas：先验数组形状，再保留逐行缺值

**一句话回答：** 列式K线先按timestamp核对各数组长度与顺序，再按同一位置组行；某个close缺值应留在原行，短数组应拒绝，不能逐列删空后zip。

## 1. 逐列清理会把缺值变成错行

紧凑JSON用一组timestamp和多组价格、数量数组表达同一批bar。若对每列分别过滤None，第二根close缺失会使第三根价格顶到第二根时间上。zip还可能按最短数组截断，让尾部记录无声消失。

这比显式NaN更危险，因为表里每个数字看起来都合法，错的是它们的对应关系。应先把形状当作合同检查，再讨论哪一行价格可用于研究；不能先“清干净”各列再尝试拼回时间。

## 2. 模型字段和实际转换边界

QuantDash 0.1.0的CompactKlineData声明timestamp、OHLC、volume、amount数组，prev_close为可选数组。可选指可以不出现，不表示出现后可以任意长度。下面的检查器按这份窄合同要求必要列，不擅自给缺amount补零。

| 检查阶段 | 失败时处理 |
| --- | --- |
| 必要数组存在 | 缺项拒绝 |
| 数组长度一致 | 短列拒绝，不截断 |
| timestamp整数、唯一、有序 | 键不明拒绝 |
| 按位置组行 | 保留单行缺值状态 |

SDK自身DataFrame转换对缺amount有兜底实现，但不能把该兜底当作服务真实返回零成交额。直接审查原始dict能更清楚地区分缺字段与零值。

## 3. 两种人为损坏输入有不同结果

第2根close为None时保留三行，标记该行missing_value，第3根价格仍配第3个时间。volume缩短或可选prev_close短列则直接报错。样本故意损坏，用于检验解析器，不是在指称真实API返回损坏数据。

```python
import pandas as pd
from copy import deepcopy
REQUIRED=["timestamp","open","high","low","close","volume","amount"]
def compact_frame(data,symbol):
    if not set(REQUIRED).issubset(data):raise ValueError("missing_required_array")
    n=len(data["timestamp"])
    for key in REQUIRED+[k for k in ["prev_close"] if k in data]:
        if not isinstance(data[key],list) or len(data[key])!=n:raise ValueError("array_length_mismatch:"+key)
    ts=data["timestamp"]
    if any(type(x) is not int for x in ts) or len(set(ts))!=n:raise ValueError("invalid_timestamp")
    if ts!=sorted(ts):raise ValueError("timestamp_not_sorted")
    # 按同一位置组行，None保留；不单独过滤某个数组。
    frame=pd.DataFrame({key:data[key] for key in REQUIRED})
    if "prev_close" in data:frame["prev_close"]=data["prev_close"]
    frame.insert(0,"symbol",symbol)
    frame["row_state"]=frame[REQUIRED].isna().any(axis=1).map({True:"missing_value",False:"shape_ready"})
    return frame
# 人为损坏输入，不是声称API会产生这些响应。
fixture={"timestamp":[1000,2000,3000],"open":[10.,11.,12.],"high":[12.,13.,14.],
         "low":[9.,10.,11.],"close":[11.,None,13.],"volume":[100,200,300],"amount":[1000.,2000.,3000.]}
f=compact_frame(fixture,"SYN_A")
assert len(f)==3 and pd.isna(f.loc[1,"close"])
assert f.loc[2,"timestamp"]==3000 and f.loc[2,"close"]==13.
assert f["row_state"].tolist()==["shape_ready","missing_value","shape_ready"]
short=deepcopy(fixture);short["volume"]=[100,300]
try:compact_frame(short,"SYN_A");raise AssertionError("短数组必须拒绝")
except ValueError as e:assert str(e)=="array_length_mismatch:volume"
bad_optional=deepcopy(fixture);bad_optional["prev_close"]=[9.]
try:compact_frame(bad_optional,"SYN_A");raise AssertionError("可选数组出现时也需等长")
except ValueError:pass
print(f)
```

## 4. 读取原始形式后再做窄合同验收

to_dataframe=False取得原始紧凑对象，再交给本地检查器。Key由QUANTDASH_API_KEY读取；下段没有执行联网，当前账户与实际窗口仍需确认。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    raw=qd.klines.get("600519.SH",period="1d",count=5,adjust="none",to_dataframe=False)
checked=compact_frame(raw,"600519.SH")
if checked.empty:raise ValueError("empty_window")
# 时间戳单位为毫秒。排序/数组形状通过以后，还需做价格与业务语义校验。
checked["market_time"]=pd.to_datetime(checked["timestamp"],unit="ms",utc=True).dt.tz_convert("Asia/Shanghai")
print(checked[["symbol","market_time","close","row_state"]])
```

timestamp是毫秒，示例按上海时区展示；人工1000等时间戳仅用于对齐演示，不是A股交易时点。实际市场日期、价格有效性、OHLC边界和量额单位属于后续独立检查，shape_ready不等于业务验收已通过。

## 5. 取第N根之前，先明确是哪个排序版本

当形状和时间键通过后，才适合用iloc定位。若确需排序，应该整张表按时间一起排序，不能只对timestamp数组排序。缺价格行也应携带键和原因进入后续状态，不以dropna悄悄改变第N根的含义。

本文仅支持紧凑结构解析，不保证资料完整或价格正确。返回空窗口、可选列缺少、服务异常和字段类型变化都应保留真实结果；不能为了得到DataFrame就自动截断、补零或猜测行对应关系。

## 6. FAQ

**Q：1. 为什么zip能运行反而危险？**

**A：** 它可能按最短数组截断，且无法知道逐列删空后哪些值已经错位。

**Q：2. 可选prev_close能不检查吗？**

**A：** 缺少可以保持缺少，出现时仍需按同一timestamp序列检查长度与语义。

**Q：3. shape_ready可以直接算指标吗？**

**A：** 还不能，价格有限性、正值、OHLC关系、时区及业务口径仍需继续核验。

## 7. 小结

先保住行的身份，再处理行的缺值。结构失败要响亮，字段缺失要可见，数字才不会在一次清理中换了属于自己的时间。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
