# 跨节周报怎样标时：报告截止与港美实际交易日分列

**一句话回答：** 跨市场周报应把报告截止时刻和每个标的最后实际交易日分开列，休市市场保留旧观测日期，不生成虚构的“周五收盘”。

## 1. 报告整齐不能靠修改行情日期

香港市场某个工作日休市而美股开市时，两地最后价格可能不在同一天。若报告模板强制每行都标周五，再把香港周四收盘填上，数值虽然不变，含义已经改变：读者会以为这是周五真实交易形成的价格。

本文只处理账面价格的标时，不讨论因子选择或收益归因。目标是输出一个截止时刻下可见的最后观测及其日期。实际休市原因需要交易日历等独立依据；日线缺一天并不能单独证明该市场当天休市，也可能涉及权限、停牌或资料缺失。

## 2. 请求边界与观测边界各管什么

QuantDash的klines.get接受end_time与count，可为00700.HK、AAPL.US分别获取截止时刻之前的日线。count是请求的条数边界，并不保证每个自然日都有数据。接口返回应检查实际timestamp、trade_date与字段，不能让本地的报告日期覆盖这些原始信息。

| 字段 | 含义 | 不应被解释成 |
| --- | --- | --- |
| report_cutoff | 本次报告统一截止时刻 | 股票最后交易时刻 |
| last_trade_date | 返回日线的实际市场日期 | 两市场共同的自然日 |
| observed_timestamp | 最后一条观测的毫秒时间戳 | 数据新鲜度服务保证 |
| currency | 原始报价币种 | 已换算人民币 |
| status | 有无合格历史观测 | 实时正常或休市证明 |

截止时刻若在某市场盘中，最后一根日K可能尚未结束。正式周报应另核实会话收盘，或选择已结束会话后的明确边界。仅比较timestamp小于截止时刻不能证明bar已经最终形成，这一限制必须保留。

## 3. 人工跨节样本：不同日期都能如实入表

下面把港股样本故意设为只到周四，而美股样本有周五。日期与价格都是人工输入，没有声明现实中的假日安排。验收重点是两条观测保留不同日期、相同报告截止、明确状态以及缺数时不填价。

```python
from datetime import datetime, timezone
from math import isfinite

def report_line(symbol, currency, cutoff, rows):
    if cutoff.tzinfo is None:
        raise ValueError("报告截止时间必须带时区")
    limit = int(cutoff.timestamp()*1000)
    valid = [r for r in rows if int(r["timestamp"]) <= limit]
    if len({r["trade_date"] for r in valid}) != len(valid):
        raise ValueError("重复交易日")
    base = {"symbol": symbol, "currency": currency,
            "report_cutoff": cutoff.isoformat(), "last_trade_date": None,
            "last_price": None, "status": "missing"}
    if not valid:
        return base
    row = max(valid, key=lambda r: int(r["timestamp"]))
    price = float(row["close"])
    if not isfinite(price) or price <= 0:
        raise ValueError("无效收盘价")
    base.update(last_trade_date=row["trade_date"], last_price=price,
                observed_timestamp=int(row["timestamp"]),
                status="last_observation_at_or_before_cutoff")
    return base

# 人工跨节样本：HK只到周四，US有周五；不是现实假日日历或真实价格。
cutoff = datetime(2024,1,6,12,tzinfo=timezone.utc)
def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp()*1000)
hk = [{"trade_date":"2024-01-04", "timestamp":ms("2024-01-04T08:00:00+00:00"), "close":300}]
us = [{"trade_date":"2024-01-05", "timestamp":ms("2024-01-05T21:00:00+00:00"), "close":180}]
a = report_line("00700.HK", "HKD", cutoff, hk)
b = report_line("AAPL.US", "USD", cutoff, us)
assert a["last_trade_date"] != b["last_trade_date"]
assert a["report_cutoff"] == b["report_cutoff"]
assert a["status"] == "last_observation_at_or_before_cutoff"
assert report_line("00700.HK", "HKD", cutoff, [])["status"] == "missing"
print(a, b, sep="\n")
```

函数没有按目标自然日创建新行情行，也没有把过时观测写成实时。它只选择截止前已有的最后记录。是否满足报告的最大陈旧期限，应由业务规则另外判断，例如“超过两场已开市会话仍无新值”；在没有核查日历之前，不应把自然日差直接等同于缺失交易日数。

## 4. 使用真实接口时仍要保留原币与原日期

真实调用沿用同一个带时区的cutoff，分别查询两只标的。不复权适合此处展示观测价格；若改为其他复权方式，应把选择写进报告元数据，不能同一张价格表混合口径却不说明。

```python
from quantdash import QuantDash
# cutoff和report_line沿用上段；真实用途请设本次报告明确的带时区截止时刻。
with QuantDash() as qd:
    output = []
    for symbol, currency in [("00700.HK", "HKD"), ("AAPL.US", "USD")]:
        frame = qd.klines.get(symbol, period="1d", adjust="none", count=10,
            end_time=int(cutoff.timestamp()*1000), to_dataframe=True)
        # 仅在确认这些日线所属会话已经收盘后用于正式周报。
        rows = frame.to_dict("records") if not frame.empty else []
        output.append(report_line(symbol, currency, cutoff, rows))
for item in output:
    print(item)
```

示例读取QUANTDASH_API_KEY环境变量，未展示密钥。市场覆盖、历史权限和返回完整性需要账户实际验证。本例只支持将已确认结束的日线作为历史价格展示，不支持据此声称盘中实时推送或外汇换算。

在真实报告中，可以同时保存请求参数、实际返回条数、最后记录的日期、查询执行时刻与异常类型。若某代码空返回，保留missing，而不是借另一市场的日期或其他代码的值代替。若服务拒绝，应记录明确错误并中止该行核算，不把旧缓存无标识地当作本次查询成功。

## 5. 周报展示应让日期差异可见

建议表格同时展示“目标报告截止”和“价格所属交易日”，在价格旁放原币单位。一个市场停在周四，另一个在周五，读者立即能看出估值并非同一交易时点。若需要共同日期比较，则另生成共同有效日期的对照表，且保留它与最新观测表的目的差异。

缺值与陈旧值也应分开。missing表示没有合格记录；last_observation_at_or_before_cutoff只是有最后历史观测，不能自动升级为fresh。休市、停牌和接口异常应由独立证据分辨，不要通过把所有空格向前填满来抹去原因。

对于跨节周，报告叙述可以写“港股价格观测截至某交易日，美股截至另一交易日”，而不是笼统说“两地周五收盘”。如果之后补齐更正，应保留原报告版本、补齐时点和调整说明，避免读者拿更新后的数据误当当时已知信息。

## 6. FAQ

**Q：1. 为了图表连续，可以前向填充吗？**

**A：** 可以生成明确标识的估值展示序列，但填充后的行不是新增交易观测。必须保留原始交易日、填充标志及用途，不能标成当日真实收盘。

**Q：2. 日线没返回，就能判断市场休市吗？**

**A：** 不能。还可能是停牌、权限或数据缺失。休市判断需要独立核查过的日历或市场信息。

**Q：3. 同一截止时刻为什么不保证价格同时？**

**A：** 截止是查询上限，各市场会话、时区和实际返回不同。观测所属日期与时间必须逐行检查。

## 7. 小结

跨市场周报要共享的是明确的报告边界，而不是伪造的统一价格日期。原币、实际交易日、观测时间戳和缺项状态一起展示，报告才有可以复核的时间含义。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=csdn)
