# 累计成交量出现负增量：迟到、跨日和修订怎样分段？

**一句话回答：** 累计量相减出现负数时，应先区分迟到、跨日与同日回落；只有口径已核实且处于同段的两笔观测，才计算增量，不能取绝对值修饰结果。

## 1. 负数不止一种原因

轮询自选股时，将两次volume直接相减，看起来能得到“每分钟成交”。但旧响应晚到会让时间倒序，跨日可能归零，同日数值也可能修订。不同市场、账户或来源的字段未必都满足统一累计假设。

QuantDash快照有volume与毫秒timestamp，这只证明字段存在，不代表本例所需的累计口径、单位和重置规则已经得到保证。先核对合同，再讨论差分。

## 2. 给每一段一个明确边界

至少按代码、市场时区交易日与观测时戳保存基线。同代码不同日期不能直接连成一个累计段；迟到记录不能覆盖较新的基线；同日回落应隔离，等待资料核查，而不是取绝对值变成正成交。

| 情况 | 本例动作 | 是否给增量 |
| --- | --- | --- |
| 首笔 | 建基线 | 否 |
| 同日且时间递增、量不降 | 正常同段比较 | 是 |
| 时间回退或重复 | 保留较新基线 | 否 |
| 新交易日 | 另建基线 | 否 |
| 同日量回落 | 隔离疑似修订段 | 否 |
| 口径未核实 | 不启用差分 | 否 |

这里的增量属于两次观测之间，不自动等于精确的一分钟成交。采样不均匀或中间请求失败时，应同时输出elapsed_ms，而不是给所有结果统一贴上分钟标签。

## 3. 人工序列覆盖四类分叉

以下100、120等数量均为合成值，true开关只代表人工夹具的合同。旧响应不移动基线，跨日5建立新段，同日8回到4则进入隔离，后续6也不会被当成可信新增量。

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

隔离状态不会自动“修好”资料。需要保存回落的原记录、前后时间和处理依据；若人工确认了修订或新段，应显式建立新的状态实例并记录原因，不能悄悄重置后把后续曲线当成连续历史。

## 4. 接口字段与本地假设分开

真实快照通过symbols小请求取得，Key由QUANTDASH_API_KEY读取。默认不开累计合同，即使接口成功返回，也只报告contract_unverified，不输出貌似精确的增量。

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

日期转换按示例沪深代码使用Asia/Shanghai，其他市场应采用各自核实的时区与会话分段，不能照搬。字段类型声明也不能替代数据质量检查；缺值、重复代码和异常时间戳都要单列。

## 5. 不用数据修饰代替故障判断

负数可能来自迟到或资料修订，不能仅凭它断言平台故障、股票停牌或成交撤销。取绝对值会掩盖方向，把无法解释的回落变成额外成交，反而制造错误。

本文仅适用于已核实累计假设下的本地分段示例，不提供所有市场统一规则。相减之前还要核对数量单位、请求覆盖和观测时点，不能将人工样例当作服务保证。

## 6. FAQ

**Q：1. 负增量直接设为零可以吗？**

**A：** 不能无标志处理。应保留迟到、跨日或疑似修订状态，否则零会被误读成确实没有成交。

**Q：2. 同日回落后用新数值继续算，是否足够？**

**A：** 未必。需要先解释修订与基线，示例选择隔离后续段，直到有依据显式重建。

**Q：3. 每60秒请求一次，就一定得到分钟量吗？**

**A：** 不一定。实际观测时差、失败和数据更新会影响区间，应保留时戳差与原累计值。

## 7. 小结

先核口径，再按代码、日期与时间分段。只有同一可信段的观测才相减，其余状态如实保留，负数就不会被修饰成不存在的成交。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=volume&utm_source=csdn)
