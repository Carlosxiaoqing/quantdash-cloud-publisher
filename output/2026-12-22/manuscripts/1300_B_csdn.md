# Python读取最近20个有效行情日：逐股验收日期与样本不足

**一句话回答：** 先请求20条日线候选，再逐股检查有效日期数；20个自然日、20条响应和20个合格行情日是不同的计数。

## 1. 窗口先定义为返回的有效记录

“过去20日”如果没有说明是哪种日，会把三种问题混在一起：日历倒退20天、取20根K线、取20个满足质量要求的市场日期。节假日导致前者样本较少，缺价或重复日期又会让后两者不同。工程上应明确报告所用的是20个合格返回日，而非借此声称官方交易日完整。

本文的合格条件是日期不晚于研究截止、收盘价为有限正数、同一标的一日不重复。该条件只服务价格窗口，不代表所有行情业务都应拒绝零值，更不负责判断停牌或退市原因。若要比较五只股票，还需决定它们各自最近20日，还是共同日期交集。

## 2. 查询参数和真实范围一起保留

准备安装 quantdash，密钥从 QUANTDASH_API_KEY 读取。日期示例选择周末截止，是为了说明查询末端可以落在非交易日，不代表当天应该有日线。end_time 使用带上海时区的时刻转成毫秒，避免服务器默认时区改变研究边界。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

symbols = ["600000.SH", "000001.SZ", "600519.SH", "000002.SZ", "601318.SH"]
cutoff = datetime(2026, 12, 20, 23, 59, 59, tzinfo=ZoneInfo("Asia/Shanghai"))
qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = {s: qd.klines.get(s, period="1d", count=20,
          end_time=int(cutoff.timestamp()*1000), adjust="none",
          to_dataframe=True) for s in symbols}
print({s: len(df) for s, df in frames.items()})
```

即使请求 count=20，仍要逐个查看返回数据，不能对五只股票统一写“20日齐全”。服务不足、权限、历史可用长度或本地质量剔除都可能造成不足；原因没有证据时用 insufficient，而不是自动标停牌。

## 3. 让结果携带完整度状态

```python
from datetime import date
from math import isfinite

def last_valid(rows, cutoff_day, need=20):
    unique, rejected = {}, []
    for r in rows:
        d = date.fromisoformat(r["trade_date"])
        price = r.get("close")
        if d > cutoff_day or not isinstance(price, (int, float)) or not isfinite(price) or price <= 0:
            rejected.append(r)
            continue
        if d in unique:
            raise ValueError("duplicate_trade_date")
        unique[d] = r
    selected = [unique[d] for d in sorted(unique)[-need:]]
    return {"status": "complete" if len(selected) == need else "insufficient",
            "observed_days": len(selected), "rows": selected,
            "last_day": selected[-1]["trade_date"] if selected else None,
            "rejected": rejected}

# 只用于验证筛选合同；这些合成日期不构成官方交易日历。
rows = [{"trade_date": f"2026-12-{i:02}", "close": 10+i/100} for i in range(1, 21)]
a = last_valid(rows, date(2026, 12, 20))
b = last_valid(rows[:-1], date(2026, 12, 20))
c = last_valid(rows + [{"trade_date": "2026-12-21", "close": 11}], date(2026, 12, 20))
assert a["observed_days"] == 20 and a["status"] == "complete"
assert b["status"] == "insufficient" and b["observed_days"] == 19
assert c["last_day"] <= "2026-12-20" and len(c["rejected"]) == 1
print(a["status"], b["status"], c["last_day"])
```

合成例子故意使用连续编号日期，只检查本地筛选功能；不能把它列为20个真实交易日。实际运行时使用响应中的 trade_date，重复日期报错，超出截止的行排除，不从未来补回。若响应少于20条，可以另行按受控范围查询更多历史候选，但每次请求和选择都要记录，不能无界重试。

## 4. 自选表应该显示哪些列

|列|用途|
|---|---|
|symbol|保留完整证券代码|
|requested_count|说明想取多少候选|
|observed_days|通过质量检查的不同日期数|
|first_day / last_day|描述实际样本范围|
|status|complete或insufficient|
|rejected_count|揭示截止外行或缺价剔除|

complete只表示本地“20个合格返回日”条件满足，不表示从官方交易日历核对过无缺失。多标的横向比较应输出日期集合差异；同样都是20行，也可能来自不同的首尾范围。不要先做交集再悄悄称每只股票都具有完整窗口。

## 5. 不足时宁可缺项，也不偷换窗口

研究截止最好选在目标日已结束且数据可用之后；当天仍在交易时出现的日线可能尚未定稿。end_time限制查询末端，不能自动证明行已闭合。只有日期字符串而没有数据观察时刻的缓存，也可能混入之后修订的信息。

发现19条后，报告指标为空和实际19条范围，或按明确的业务配置采用短窗并改标签。把最近一条重复一次、周末前向填充、借用下一交易日，都会制造与“20个有效日”不同的研究对象。这里不支持把样本充足解释成信号可靠或收益保证。

## 6. FAQ

**Q：1. count=20为什么还要检查？**

**A：** 它是请求数量，不是每个标的完整返回20个可用交易日的服务保证，返回行也可能被本地质量规则排除。

**Q：2. 周末截止要改成周五吗？**

**A：** 可以保留用户截止时刻，并报告实际最后日期。若业务需要官方最近交易日，应另外引入核实的日历，而不是只减一天。

**Q：3. 五股都是20条就能直接横向比较吗？**

**A：** 还需核对各股日期集合、复权和数据观察范围；行数相同不代表同一时段。

## 7. 小结

把候选数量、合格日期数和真实首尾范围分开保存，窗口不足就明确不足。这样报告的“20日”才有可核查的含义。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
