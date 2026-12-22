# 跨市场周报如何标半日市：会话证据与行情完整性分列

**一句话回答：** 先用适用市场与日期的已核实会话资料标注正常、半日或未知；日线成交量小不能自动解释成半日市或行情不完整。

## 1. 成交量少有很多种可能

周报中某市场的一天成交量较少，可能引出两个完全不同的猜测：市场只开了半天，或者数据只更新了一半。仅凭数字大小，两种猜测都没有足够证据。数据完整与交易会话长短是不同维度，应分别核查。

展示时可以在日期旁加会话标签，但标签必须来自独立核实资料。正常交易日也可能低量，半日也未必恰好只有一半成交量。不要按固定比例缩放到“全天等效量”后，再把它称作真实观察。

## 2. 日线只承担价格和日期输入

以下使用QuantDash的日线查询框架，明确范围和不复权。真实使用需安装quantdash、配置环境密钥并核实账户可用历史。示例未执行，不能据此声称某个市场某日有完整日线。

```python
import os
from quantdash import QuantDash

def daily_observations(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    return qd.klines.get(symbol, period="1d", count=30,
        start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True)
# 半日状态来自独立、适用于该市场和日期的会话资料，不由成交量计算。
```

所读K线结构有OHLC、量额和时间，没有为本文提供已经核实的short_session字段。因此半日状态放在本地派生层，不能伪装成接口返回字段。也不使用港美历史分钟反推这件事，避免把尚未核实的分钟覆盖作为依据。

## 3. 两份状态分别命名

|状态维度|证据来源|不应采用的替代|
|---|---|---|
|session_state|市场日期适用的会话资料|成交量大小|
|data_completeness|查询范围、标签和独立质量核查|半日标签|
|observed_range|真实返回日期与时间|电脑生成报告时间|
|calendar_evidence|资料身份、版本与有效范围|一个无来源的布尔值|

会话资料应带市场、日期和适用版本，特殊日期不沿用普通周模板。若资料未知就写unknown；不能看到行情存在而替日历填normal，也不能因为某份日历说short就确认行情全部到齐。

## 4. 完整的合成标注例子

```python
def annotate(bar, calendar, expected_market):
    entry = calendar.get((expected_market,bar["day"]))
    state, evidence = "unknown", None
    if entry is not None and entry.get("source_id") and entry.get("session") in {"normal","short"}:
        if entry.get("market") == expected_market and entry.get("day") == bar["day"]:
            state, evidence = entry["session"], entry["source_id"]
    return {**bar, "session_state":state, "calendar_evidence":evidence,
            "data_completeness":"not_determined_by_session_label"}

# 人工日历结构与成交量，不是真实港美交易安排。
calendar = {("TEST_HK",d):dict(market="TEST_HK",day=d,session=s,source_id="synthetic-calendar")
            for d,s in [("2026-12-17","normal"),("2026-12-18","short")]}
rows = [dict(day=d,volume=v) for d,v in
        [("2026-12-17",100),("2026-12-18",100),("2026-12-21",1)]]
result = [annotate(r,calendar,"TEST_HK") for r in rows]
assert [r["session_state"] for r in result] == ["normal","short","unknown"]
assert result[-1]["volume"] == 1 and result[-1]["session_state"] == "unknown"
assert all(r["data_completeness"] != "complete" for r in result)
print(result)
```

例子让正常日和半日的量相同，又让未知日只有1，证明标签不依赖量。source_id仅是合成资料身份，投入使用前需要真实核实，代码不能验证资料本身。data_completeness保持独立未确定，避免把会话标注通过误读为数据完整通过。

## 5. 周报解释还要控制比较范围

若要比较活跃度，应说明样本是正常日、半日还是混合；是否分组统计以及如何归一化属于研究设计，不可直接凭标签除以时长。市场日期与报告时区也要分开，防止跨午夜把会话资料关联错日。

本文不支持当前交易所安排、任意历史日期或完整日历覆盖的保证，也没有取得并运行真实会话资料。缺少独立证据时保留未知，后续补充形成修订版本，不覆盖此前报告的依据。价格观察、日历属性和完整性结论分别保存，才方便读者复查。

## 6. FAQ

**Q：1. 成交量约一半能标半日吗？**

**A：** 不能，仅有量的比例不证明会话安排，需要适用市场与日期的独立资料。

**Q：2. 日历确认半日就表示数据齐了？**

**A：** 不表示，交易会话标签和行情完整性仍是两份独立检查。

**Q：3. 没有日历时能继续出报告吗？**

**A：** 可以展示获授权的价格观察，但会话列留unknown，不用默认普通日补齐。

## 7. 小结

会话标签解释市场安排，完整性状态解释数据证据。两列独立，周报就不会把低成交量误当成半日或更新故障。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
