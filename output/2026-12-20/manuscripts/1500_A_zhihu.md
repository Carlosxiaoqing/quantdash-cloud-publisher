# 累计成交量相减成了负数，为什么不该直接取绝对值？

**一句话回答：** 不要急着把负数变正；它可能说明你比较的两笔资料不属于同一个可以相减的累计段。

## 1. “后一次减前一次”隐藏了多少前提

个人脚本看到volume就作差，常把输出叫作每分钟成交。这个名字隐含了累计口径、同代码、同交易日、按时间递增和固定观测间隔。任何一个前提不成立，数字就可能失去含义。

快照字段存在不代表这些前提都被保证。不同市场与账户的量单位、累计和重置行为需要独立核对；未验证时不应先计算，再用阈值把异常压掉。

## 2. 回退时间与回退数量要分开看

旧响应晚到时，不能让它替换更新基线；新一天的量归零时，应另开一段；同日时间向前而量下降时，需要记录疑似修订。三者的处理不同，不能共用一条“负数设零”的规则。

| 观察 | 保留的解释状态 |
| --- | --- |
| 首次出现 | 尚无可比较基线 |
| 旧时戳到达 | 迟到或重复 |
| 交易日变化 | 新段开始 |
| 同日新时戳量下降 | 疑似修订，等待核查 |
| 同段单调增长 | 可以给该观测区间增量 |

两笔间隔不是固定一分钟时，增量也不能自动标成分钟量。把elapsed_ms一起保存，比统一给结果起一个漂亮名字更有用。

## 3. 一段人工序列说明为什么不取绝对值

下面按示意沪深时区分段，所有数量都由人工构造。首次100到120可相减；迟到110被保留为状态；次日5不与120比较；8回落到4后进入隔离，随后6仍不输出增量。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
CN = ZoneInfo("Asia/Shanghai")
class VolumeSegment:
    def __init__(self,symbol,confirmed_cumulative=False):
        self.symbol,self.confirmed = symbol,confirmed_cumulative
        self.last = None
        self.quarantined = False
    def feed(self,row):
        if not self.confirmed:
            return {"status":"contract_unverified","delta":None}
        if row.get("symbol")!=self.symbol:
            raise ValueError("代码不一致")
        ts,v = row.get("timestamp"),row.get("volume")
        if type(ts) is not int or ts<=0 or type(v) is not int or v<0:
            raise ValueError("时间戳或量无效")
        day = datetime.fromtimestamp(ts/1000,CN).date().isoformat()
        current = {"timestamp":ts,"volume":v,"day":day}
        if self.last is None:
            self.last = current
            return {"status":"baseline","delta":None}
        previous = self.last
        if ts<=previous["timestamp"]:
            return {"status":"late_or_duplicate","delta":None}
        if day!=previous["day"]:
            self.last,self.quarantined = current,False
            return {"status":"new_day_baseline","delta":None}
        if self.quarantined:
            return {"status":"revision_quarantine","delta":None}
        if v<previous["volume"]:
            self.quarantined = True
            return {"status":"suspected_revision","delta":None,
                    "old_volume":previous["volume"],"new_volume":v}
        self.last = current
        return {"status":"same_segment","delta":v-previous["volume"],
                "elapsed_ms":ts-previous["timestamp"]}

def row(iso,volume):
    return {"symbol":"600519.SH","timestamp":int(datetime.fromisoformat(iso).timestamp()*1000),"volume":volume}
s = VolumeSegment("600519.SH",confirmed_cumulative=True) # 仅人工合同，不是官方保证。
seq = [row("2024-01-08T10:00:00+08:00",100),row("2024-01-08T10:01:00+08:00",120),
       row("2024-01-08T10:00:30+08:00",110),row("2024-01-09T09:31:00+08:00",5),
       row("2024-01-09T09:32:00+08:00",8),row("2024-01-09T09:33:00+08:00",4),
       row("2024-01-09T09:34:00+08:00",6)]
result = [s.feed(x) for x in seq]
assert [r["delta"] for r in result]==[None,20,None,None,3,None,None]
assert result[2]["status"]=="late_or_duplicate"
assert result[3]["status"]=="new_day_baseline"
assert result[5]["status"]=="suspected_revision" and result[6]["status"]=="revision_quarantine"
assert VolumeSegment("600519.SH").feed(seq[0])["status"]=="contract_unverified"
print(result)
```

隔离不是判定平台出错。它只是承认当前证据不足以把新一段继续解释为同一累计序列。核查后可以显式建立新段，但应保留原因和旧记录，不能悄悄改基线抹掉异常。

## 4. 真实取数也不默认开启假设

QuantDash的原始快照列表提供volume和timestamp，示例仍把confirmed_cumulative保留为False。调用成功与累计合同成立是两回事，不能只凭字段名打开开关。

```python
from quantdash import QuantDash
state = VolumeSegment("600519.SH",confirmed_cumulative=False)
with QuantDash(max_retries=0) as qd:
    rows = qd.quotes.get(symbols=["600519.SH"])
for q in rows:
    print(state.feed(q))
# 真实应用先独立核对所用市场/账户的volume单位、是否累计及重置条件。
# 默认False有意不计算；不能只因字段叫volume就打开合同开关。
```

真实流程还要检查代码匹配、类型、空值和时区。本文使用Asia/Shanghai只对应示例场景，港美市场分段规则必须另核，不应复制同一自然日逻辑后声称全市场通用。

## 5. 保留异常，比得到连续曲线更重要

取绝对值会把回落变成正成交，设零则会把未知变成“没有成交”。二者都可能让后续量比或异动规则得到错误解释。记录状态和观测值，才能分辨迟到、休市边界和修订等原因。

这个本地例子不代表官方统一累计规则，也不能由负差推断停牌或故障。它解决的是“证据不足时不要继续造一个量”，不是自动解释所有市场事件。

## 6. FAQ

**Q：1. 旧响应更晚收到，为什么不算最新？**

**A：** 接收时刻与行情观测时戳不同。计算应按观测顺序检查，不能让晚收到的旧资料覆盖更新基线。

**Q：2. 跨日归零是错误吗？**

**A：** 在已核实的日累计合同下可能是新段开始，但不能把这一假设推广到所有市场和账户。

**Q：3. 隔离后什么时候继续算？**

**A：** 先核查口径与回落原因，再显式重建段并保留记录，不通过静默重置假装连续。

## 7. 小结

负数首先是边界问题，不是需要美化的显示问题。把时间、日期、代码和累计合同放回计算里，能算的段才算，不能解释的段就保留状态。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=volume&utm_source=zhihu)
