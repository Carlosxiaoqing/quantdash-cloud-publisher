# 美股周线跨年归档：市场日期、北京时间展示和业务周尾分开

**一句话回答：** 北京时间展示跨年不应改变市场业务归属；保留接口标签，另核实周期与最后交易日，再决定周线归档键。

## 1. 日期变了，事件未必换了一周

一个合成观察瞬间在纽约是12月31日下午，在北京已经是1月1日。若数据库按电脑显示日期创建年度目录，同一条记录可能被放入下一年；换一台机器又被放回上一年，形成重复归档。

先区分接口时间戳、市场时区日期、用户展示时区和业务周归属。时区转换不改变瞬间，业务周也不应随显示设置改变。周线标签可能代表某种周期位置，不能看到时间就直接叫作收盘时间。

## 2. 周线和日线分别读取，合同另外核实

QuantDash的get可显式使用1w或1d，返回时间可按市场时区解释。下面将两个候选范围分开，起止毫秒与不复权保持一致；真实运行需要账户权限和环境密钥。代码未执行联网查询。

```python
import os
from quantdash import QuantDash

def weekly_and_daily(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    args = dict(start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True)
    weekly = qd.klines.get(symbol, period="1w", count=10, **args)
    daily = qd.klines.get(symbol, period="1d", count=30, **args)
    return weekly, daily
# 周线timestamp是否代表周首/周尾需另核实，不直接视作收盘时刻。
```

日线用于核对指定业务范围内最后实际可见日期，但仅有“最后一条”仍不证明就是官方最后交易日。必须结合适用日历和周聚合合同。香港和纽约也不能默认同一周尾或相同假日安排；这些资料不由当前示例猜测。

## 3. 归档所需字段

|字段|作用|
|---|---|
|api_label_market_date|保留时间戳在市场时区的日期|
|last_daily_date|本次取得日线的实际末端|
|business_end_date|核实条件满足后才填的业务周尾|
|business_year|由业务归属派生，不取电脑年份|
|archive_key|标的、周期、业务边界和复权|

观察版本另行保存，不能把时区变更当作新行情事件。相同周期键遇到不同内容，应按版本政策处理，而不是在另一个年度目录重新创建一份。若采用ISO周编号，还需明确周所属年份和本地市场边界，不能只存一个裸周数。

## 4. 完整的跨年与提前周尾例子

```python
from datetime import datetime
from zoneinfo import ZoneInfo

def archive_boundary(symbol, api_timestamp, daily_days, policy):
    zone = ZoneInfo("America/New_York" if symbol.endswith(".US") else "Asia/Hong_Kong")
    api_date = datetime.fromtimestamp(api_timestamp/1000,zone).date().isoformat()
    actual = sorted({d for d in daily_days if policy["start"] <= d <= policy["end"]})
    last = actual[-1] if actual else None
    confirmed = bool(policy.get("period_verified") and policy.get("calendar_evidence")
                     and last == policy.get("expected_last_day") and last is not None)
    return {"api_label_market_date":api_date, "last_daily_date":last,
            "business_end_date":last if confirmed else None,
            "business_year":int(last[:4]) if confirmed else None,
            "archive_key":(symbol,"1w",policy["start"],policy["end"],"none"),
            "status":"boundary_matched" if confirmed else "unverified"}

# 合成收盘观察瞬间、会话政策与日线日期，不是API时间标签保证。
t = datetime.fromisoformat("2026-12-31T16:00:00-05:00")
assert t.astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat() == "2027-01-01"
p = dict(start="2026-12-28",end="2027-01-01",expected_last_day="2026-12-31",
         period_verified=True,calendar_evidence="synthetic-calendar")
a = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-30","2026-12-31"],p)
b = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-30"],
                     {**p,"expected_last_day":"2026-12-30"})
c = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-31"],{**p,"period_verified":False})
assert a["business_year"] == 2026 and b["business_end_date"] == "2026-12-30"
assert c["business_year"] is None
print(a,b,c)
```

两组会话政策均为合成，示范同一个展示瞬间可跨年，以及最后交易日提前时如何核对。period_verified=False时business_year保持为空，避免仅凭日期推断周标签。实际日线不足、周期未确认或日历缺失都应进入类似未核实状态。

## 5. 不要用归档政策伪造市场完整性

archive_key为本地业务设计，必须记录政策版本与资料出处。实际周线是否对应这个范围，需要独立验证，不是给一个start/end标签就已经完成。没有记录的一周不能用上一周复制，不能把周线为空解释成全部停市。

本文不支持把时间戳当官方收盘时刻、保证所有周都有bar或给出历史会话日历。跨年只是一个容易观察的边界案例，日常时区和夏令时变化也应保留带时区的瞬间。让显示层和归属层各自有合同，重复与错年才可定位。

## 6. FAQ

**Q：1. 直接用北京时间年份存不行吗？**

**A：** 可作为展示索引，但若业务要求市场周归属，应单独保存业务键，不能用显示年份替代。

**Q：2. 周线时间戳一定是周五收盘吗？**

**A：** 不能假定，需要核实接口周期标签和适用市场会话。

**Q：3. 日线最后日期少一天怎么办？**

**A：** 先核对日历、范围与数据可用性；证据不足时不确认周尾，也不补一根假日线。

## 7. 小结

保存同一瞬间的多种展示，但只按已核实的业务周期归档。接口标签、实际末日和周尾结论分别可见，跨年不会制造重复身份。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
