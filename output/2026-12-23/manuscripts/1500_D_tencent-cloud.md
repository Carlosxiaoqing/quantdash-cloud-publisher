# 港股有行情不等于港股通可交易：市场观察与通道日历分开

**一句话回答：** 港股快照成功只证明这次取得了行情观察；港股通日期、交收安排、标的及账户权限还需要各自独立证据。

## 1. 两个状态常被一个绿色图标混淆

看板更新成功，程序便把“港股通可交易”也标成绿色。这个推断越过了多个条件：有市场行情、通道日期安排、交收日条件、标的资格和账户权限不是同一件事。一个条件有证据，不能替另一个填空。

报告应先拆开市场观察状态和通道资料状态。即使通道日期已确认，也不意味着行情账户有读取权限；即使价格存在，也不意味着经纪商允许当前账户下单。本文只做状态表达，不进行交易可行性判断。

## 2. 行情调用只负责这一条证据

下面的QuantDash快照函数读取指定港股的授权响应，真实执行前需安装quantdash并配置环境密钥。它没有执行任何委托，也没有在本任务访问真实行情。错误只记录状态与类型，不输出完整凭证信息。

```python
import os
from quantdash import QuantDash

def observe_hk(symbol):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    try:
        return {"http_status":200, "quotes":qd.quotes.get(symbols=[symbol])}
    except Exception as exc:
        return {"http_status":getattr(exc,"status_code",None), "quotes":[],
                "error_type":type(exc).__name__}
# 只观察行情响应；通道交易与交收日期来自独立核实资料。
```

symbol和timestamp可用于确认返回对象与观察时点，但需要另核实日期与时效，不能拿一条旧快照当作今天市场状态。所读快照结构没有为本文提供港股通账户或通道状态字段，不从region="HK"增加这些结论。

## 3. 独立资料按用途分别绑定

|维度|资料与状态|
|---|---|
|行情读取|有观察、权限拒绝或未知|
|通道交易日期|外部交易日历的适用日期与证据|
|交收日期|独立交收安排及版本|
|标的资格|适用标的清单及生效范围，本文未核实|
|账户权限|经纪商确认，本文未核实|

本例日历字段是自建结构，不假装交易所文件原本就使用这些字段。应将核实资料转成带source_id、日期和状态的记录，并保留资料本体与版本。本次没有取得指定公开日历正文，因此不声明任何真实日期的通道安排。

## 4. 完整的两种缺项夹具

```python
def report(symbol, day, quote_result, calendars):
    quotes = [q for q in quote_result.get("quotes",[]) if q.get("symbol") == symbol]
    market = "permission_denied" if quote_result.get("http_status") == 403 else (
             "quote_observed" if quote_result.get("http_status") == 200 and quotes else "unknown")
    states = {}
    evidence = {}
    for kind in ["trading", "settlement"]:
        entry = calendars.get((kind,day))
        valid = entry is not None and entry.get("day") == day and entry.get("source_id")
        states[kind] = entry["state"] if valid and entry.get("state") in {"yes","no"} else "unknown"
        evidence[kind] = entry.get("source_id") if valid else None
    return {"symbol":symbol, "day":day, "market_data_state":market,
            "quote_timestamp":quotes[0].get("timestamp") if quotes else None,
            "channel_date_states":states, "calendar_evidence":evidence,
            "account_order_permission":None, "symbol_channel_eligibility":None}

# 人工日历结构与响应字段片段，不含真实价格或真实通道日安排。
day = "2026-12-18"
a = report("00700.HK",day,{"http_status":200,"quotes":[{"symbol":"00700.HK","timestamp":1000}]},{})
c = {(k,day):dict(day=day,state="yes",source_id="synthetic-"+k)
     for k in ["trading","settlement"]}
b = report("00700.HK",day,{"http_status":403,"quotes":[]},c)
assert a["market_data_state"] == "quote_observed"
assert set(a["channel_date_states"].values()) == {"unknown"}
assert b["market_data_state"] == "permission_denied"
assert set(b["channel_date_states"].values()) == {"yes"}
assert a["account_order_permission"] is b["account_order_permission"] is None
print(a,b)
```

第一组有合成行情字段片段、无通道资料，日期状态仍未知；第二组有两种合成日历、行情权限拒绝，两边也不互补。交易日期和交收日期分别保存，代码不根据一个yes自动推断可交易；账户权限与标的资格始终留空。夹具不含真实价格或现行安排。

## 5. 让未知保持它原来的含义

通道资料缺失时，可以继续展示获准的快照，但旁边明确“日期状态待确认”。资料说yes时也不将行情权限拒绝改成可用。若要给出交易相关结论，需要另行核实适用规则、日期、账户和标的，不能由这张研究表代替经纪商确认。

本文不支持任何账户、标的或当天可下单的保证，也不提供真实通道状态服务实测。交易与交收日历之间如何共同影响业务，还需依据对应规则解释，不能简单用两个布尔值与运算发布结论。状态分层能减少误读，不会自动补齐缺少的业务能力。

## 6. FAQ

**Q：1. 拿到港股价格就说明港股通开通了吗？**

**A：** 不能，行情读取与通道账户权限是独立条件，需向相应资料和经纪商分别核实。

**Q：2. 日历资料齐全却拿不到行情怎么办？**

**A：** 保留日历证据和行情权限错误，不能用日期状态替代价格或读取权限。

**Q：3. 表里为什么没有can_trade=True？**

**A：** 这份分析没有完整交易权限、标的资格与通道规则证据，不能给出可下单结论。

## 7. 小结

行情、交易日期、交收安排与账户资格分层记录。缺证不互相填补，研究表才不会把一次更新成功变成未经核实的交易许可。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
