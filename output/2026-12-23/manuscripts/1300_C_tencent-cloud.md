# 跨市场比较五天还是五根日K：把窗口口径和实际覆盖一起展示

**一句话回答：** 先决定研究需要同一日期范围还是同样观测数，再逐股显示真实首尾和有效数量；count=5不能证明是同一周。

## 1. 五根记录可能跨越不同长度

一个市场在指定周有五条日线，另一个只有四条。后者再往前补一条，就能同样得到五根，但观察范围已经延伸到上一周。若两列都叫“本周波动”，读者无法发现比较基准变了。

固定日期适合描述同一个日历窗口内发生的变化；固定记录数适合需要相同数量输入的本地统计。二者都可能有研究用途，但应在计算前选择，不能看哪种结果更完整就切换。缺失原因也不宜只根据数量猜成休市。

## 2. 使用显式参数取候选输入

QuantDash的klines.batch支持周期、数量、起止毫秒和复权参数，to_dataframe=True实际按代码返回DataFrame映射。以下将两个口径分开调用，不把接口默认值当研究定义。配置环境密钥并确认所用市场与账户权限之后才可执行。

```python
import os
from quantdash import QuantDash

def read_windows(symbols, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    fixed_count = qd.klines.batch(symbols, period="1d", count=5,
        end_time=end_ms, adjust="none", to_dataframe=True, max_workers=1)
    fixed_dates = qd.klines.batch(symbols, period="1d", count=1000,
        start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True, max_workers=1)
    return fixed_count, fixed_dates
# 两种候选都要逐股核对实际日期与行数，查询参数不是完整性保证。
```

count=1000只是示例候选上限，不是服务额度或整段完整保证。响应仍需在本地按目标日期过滤，核对每只证券实际首尾与行数。日期转换采用各市场时区，不能统一用电脑今天替代返回日期。

## 3. 报告中同时保留两组覆盖说明

|口径|固定的量|仍需报告的量|
|---|---|---|
|日期窗口|起止市场日期|有效根数、缺失说明|
|记录数窗口|目标观测数量|真实首尾、是否不足|
|同日交集|共同存在的日期|丢弃了哪些单边日期|

相同记录数不代表相同时间跨度；相同日期范围也不代表相同数量。若要衡量日收益波动，还需明确有效收益样本数、缺口处理和是否跨较长间隔。不应随意套一个年化常数来掩盖样本差异。

## 4. 完整的覆盖对照例子

```python
from datetime import date

def coverage(rows, start, end, last_n=None):
    items = sorted(rows, key=lambda r:r["day"])
    if len({r["day"] for r in items}) != len(items):
        raise ValueError("duplicate_day")
    selected = [r for r in items if date.fromisoformat(r["day"]) <= end
                and (start is None or date.fromisoformat(r["day"]) >= start)]
    if last_n is not None:
        selected = selected[-last_n:]
    return {"rows":selected, "count":len(selected),
            "first":selected[0]["day"] if selected else None,
            "last":selected[-1]["day"] if selected else None,
            "calendar_complete":None}

# 人工缺一日的两市场输入，不是真实节假日表。
hk = [{"day":d} for d in ["2026-12-04","2026-12-07","2026-12-08","2026-12-09","2026-12-11"]]
us = [{"day":f"2026-12-{i:02}"} for i in [7,8,9,10,11]]
start, end = date(2026,12,7), date(2026,12,11)
a, b = coverage(hk,start,end), coverage(us,start,end)
c, d = coverage(hk,None,end,5), coverage(us,None,end,5)
assert (a["count"], b["count"]) == (4,5)
assert c["count"] == d["count"] == 5 and c["first"] != d["first"]
assert all(x["calendar_complete"] is None for x in [a,b,c,d])
print(a,b,c,d)
```

合成香港侧少一个日期，固定窗内为四条；取最近五条则向前多一天，美股侧仍是五条同周记录。calendar_complete始终为空，因为这些输入没有官方交易日历证明。代码只比较覆盖，不计算真实收益，也没有把缺项补成价格。

## 5. 数量相同仍不能直接排名

两个市场的币种、收盘时刻和数据观察版本不同，固定五根只能控制一项条件。若做统计比较，必须保留各自窗口及缺价政策，不把不同间隔的收益混成等间隔样本。标题可以写“最近五个有效观察”，而不是暗示完全相同的一周。

本文不支持用返回行反推交易所日历，也不保证所有周都有日线。某只只有三条时就报告三条，不能复制前值制造五根。这里没有波动实测或策略收益结论，输出覆盖信息是为后续分析提供可审查边界。

## 6. FAQ

**Q：1. 两只都返回五根还要看日期吗？**

**A：** 要看。它们可能跨越不同长度的日历范围，研究问题也会随之变化。

**Q：2. 固定同一周就能证明缺失是休市吗？**

**A：** 不能。还要独立日历、数据权限和查询范围证据，单凭少一条无法判断原因。

**Q：3. 想要同数量又同日期怎么办？**

**A：** 先取共同日期交集，若不足目标数就报告不足，并列出丢弃范围，不默默延伸或补价。

## 7. 小结

窗口选择写进合同，实际首尾和样本数写进结果。让数量与时间范围各自可见，跨市场统计才有明确比较对象。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
