# 北京已经元旦了，美股这一周该算哪一年？

**一句话回答：** 先按市场与已核实周期确定归属，再转换给用户看；电脑显示的新年份不能替周线决定身份。

## 1. 同一瞬间会有两个日期

纽约12月31日的一个下午时刻，在北京可能已经是下一年。两种显示都可以正确，问题出在程序把其中一种显示误当成数据身份。有人按北京文件夹存一份，又按市场日期存另一份，最后以为收到两条不同周线。

我会保留时间戳这一瞬间，再把市场日期、展示日期和业务归属分列。更重要的是，周线标签本身未必表示最终收盘；没有合同之前，不该让“看起来是周尾”的日期直接进入年度统计。

## 2. 日线能帮忙，但不能代替日历

QuantDash的1w和1d可以作为两个候选输入。真实执行需要密钥与权限，下面没有查询结果，也没有证明某个市场整段历史完整。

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

查看实际最后一条日线有助于发现范围问题，但它也可能只是数据取得的末端。判断交易周是否已结束，还需要独立核实的会话资料与周聚合定义。不能把港股、美股的周尾一律当成同一个星期几，或者用一个市场的日历解释另一个市场。

## 3. 我希望报表留下这些区别

|看到的日期|它表示什么|
|---|---|
|接口标签市场日期|时间戳按对应时区显示|
|最后已取得日线日|本次数据的实际末端|
|确认业务周尾|外部规则与实际输入共同核对后的结论|
|用户展示日期|为了阅读做的时区转换|

年度汇总按哪一层，需要提前决定。若只看最后两位周号，没有年份、周期边界和市场，跨年更容易重名。若归档键含业务起止，显示成北京或纽约都不会让同一范围突然变成另一条记录。

## 4. 看一个不依赖真实行情的边界例子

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

代码用合成会话政策展示普通年末、提前周尾和周期未确认三种情况。显示时间跨到2027年时，已确认业务年仍可为2026；失去周期证据则留空。这里不是发布真实假日安排，也不说明API周线标签就等于示例的下午时刻。

## 5. 未知归属应该保留，不要猜一个目录

没有足够证据时，先保存输入及观察版本，业务归属待确认。若后来核实周期，应形成关联或修订，而不是把旧记录复制到新目录同时保留两份有效数据。相同键的新内容也要按版本处理，不能让不同显示日期掩盖修订。

本文不支持完整交易日历、每周必有bar或时间戳就是收盘时刻的承诺。夏令时、特殊会话和数据缺口需要各自核查。把显示时间与研究身份分开，是避免错年和重复归档的基础，而不是跨市场结果可以直接相加的许可。

## 6. FAQ

**Q：1. 既然timestamp唯一，为何还要业务键？**

**A：** 时间戳帮助定位瞬间，业务键表达证券、周期、范围和口径；周线标签尚需核实其含义。

**Q：2. 一年最后一周归属能自行定义吗？**

**A：** 可以有明确研究政策，但要标注并保持一致，不能把本地政策冒充接口或交易所规则。

**Q：3. 没有周线能用日线随手补一条吗？**

**A：** 那是另一项聚合算法，需要完整会话与OHLC合同，不能悄悄冒充接口周线。

## 7. 小结

日期显示服务阅读，业务归属服务研究。让它们独立保存，跨年就不再自动制造另一份历史。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
