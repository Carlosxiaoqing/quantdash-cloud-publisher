# 港美当日分时与历史分钟分开：先验意图、权限和实际日期

**一句话回答：** 先验证当前账户实际权限与返回日期；当日分时方法没有日期参数，不能拿今天的响应回答某个历史日的问题。

## 1. 能传入代码不等于完成了能力核实

一个函数接受00700.HK或AAPL.US字符串，只说明客户端可以构造请求。是否有账户权限、该市场当前是否有数据、返回属于哪一天，还需要真实响应与文档合同。更不能因为看见当日分时就推导任意日期历史分钟也可查。

工具应该先保存查询意图：用户要哪个市场、哪一天、哪个周期。若意图是旧日期，而选用的方法只有当日范围，应直接拒绝这条路，不把日期删掉继续查询。否则返回虽然有数字，却回答了另一个问题。

## 2. 按核实版本调用真实存在的方法

所读QuantDash 0.1.0的klines.intraday接受symbol、period、count与to_dataframe，没有历史日期、起止时间或adjust参数。方法说明是当日可用分钟数据，不能扩写成所有账户港美覆盖保证。下面仅展示错误分类和调用路径，需先配置quantdash与环境密钥。

```python
import os
from quantdash import QuantDash

def observe_today(symbol):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    try:
        data = qd.klines.intraday(symbol, period="1m")
        return {"http_status":200, "data":data}
    except Exception as exc:
        return {"http_status":getattr(exc,"status_code",None), "data":None,
                "error_type":type(exc).__name__}
# 无日期、start_time或adjust参数；不输出可能含敏感信息的完整异常。
```

403只能说明这次请求遭到权限拒绝，不能自动推出市场永久不支持；未知错误也不该被吞成空行情。用HTTP状态和错误类型记录即可，不把凭证或完整环境写进日志。历史查询是另一份能力合同，本例不对港美历史分钟作保证。

## 3. 三道本地检查各司其职

|检查|回答的问题|不回答的问题|
|---|---|---|
|意图日期|是否适合当日方法|账户能否读行情|
|响应权限|本次是否获准|所有证券与所有时间覆盖|
|实际市场日期|收到的数据属于哪些日|是否全时段完整、已闭合|

香港与纽约有不同时区，不能统一用上海日期判断美股会话。expected_current_day应来自已确认的业务时间政策，返回timestamp转换后的日期仍需核对；客户端本地日期不替服务端“当日”定义作证。跨午夜会话需要更完整的会话合同，不能只用日期相等处理全部场景。

## 4. 完整的意图和日期护栏

```python
from datetime import datetime, date
from zoneinfo import ZoneInfo

ZONES = {"HK":"Asia/Hong_Kong", "US":"America/New_York"}
def assess(symbol, requested_day, expected_current_day, http_status, data):
    region = symbol.rsplit(".",1)[-1]
    if region not in ZONES:
        return {"status":"unsupported_local_scope"}
    if requested_day != expected_current_day:
        return {"status":"historical_intent_rejected"}
    if http_status == 403:
        return {"status":"permission_denied", "actual_dates":[]}
    if http_status != 200 or data is None:
        return {"status":"unknown", "actual_dates":[]}
    days = sorted({datetime.fromtimestamp(ts/1000,ZoneInfo(ZONES[region])).date()
                   for ts in data.get("timestamp",[])})
    return {"status":"candidate_date_matched" if days == [requested_day] else "date_unverified",
            "actual_dates":[d.isoformat() for d in days]}

# 合成响应，只验证意图与返回日期；没有执行真实港美查询。
day = date(2026,12,18)
ts = int(datetime.fromisoformat("2026-12-18T10:00:00+08:00").timestamp()*1000)
a = assess("00700.HK",day,day,200,{"timestamp":[ts]})
b = assess("AAPL.US",day,day,403,None)
c = assess("00700.HK",date(2026,12,17),day,200,{"timestamp":[ts]})
assert a["status"] == "candidate_date_matched"
assert b["status"] == "permission_denied"
assert c["status"] == "historical_intent_rejected"
print(a,b,c)
```

第一组只表示合成返回日期匹配，不等于完整性或真实权限通过。第二组明确拒绝权限，第三组在旧日期意图上停止，不自动查询替代报价。实际系统应在网络请求前先执行意图门禁；这里把分类集中展示，便于逐项观察状态。

## 5. 把未经核实的部分留在结果中

报告可列出请求意图、调用方法、HTTP状态、数据实际日期、首尾时间和核查范围。尚未验证的市场覆盖写成未验证，不用代码示例当套餐证明。空数据也可能来自时段、权限或范围，需要独立排查，不能立即标为休市。

本文不支持任意港美历史分钟回放、全会话覆盖或实时延迟承诺，也没有执行实际验权。要做历史分钟研究，应重新核实相应历史接口的市场、日期和账户条件；不能通过切换方法后隐藏条件，给用户一个看似成功的错误答案。

## 6. FAQ

**Q：1. 当日方法能传昨天日期吗？**

**A：** 所核对签名没有该参数。旧日期应走另经核实的历史能力，不能给当日方法虚构日期参数。

**Q：2. 港股请求403是否就换美股试？**

**A：** 先保留原意图与权限错误。其他市场是独立请求，不能用它的成功填补原市场答案。

**Q：3. 日期匹配就算数据完整吗？**

**A：** 不算，还需范围、会话、字段及闭合等检查，本例仅验证日期归属。

## 7. 小结

方法、权限和日期分别核查，旧日期不降级为今天。回答范围与用户意图一致，比分时表里有数字更重要。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
