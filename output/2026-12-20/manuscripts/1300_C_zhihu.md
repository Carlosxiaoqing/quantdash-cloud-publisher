# 脚本还在运行，为什么不能据此说股票数据接口正常？

**一句话回答：** 一个“脚本运行中”的绿灯太粗；你真正需要知道的是当前账户的快照和历史窗口分别拿到了什么。

## 1. 为什么页面还在刷新，研究却已经缺资料

循环没有退出，不等于每次都拿到了新行情。某个端点权限变化后，脚本可能继续显示旧值；休市时资料自然不变，又可能被错误标红。把这些情况全部压成一个健康布尔值，会同时制造漏报和误报。

本文设计两个小探针，分别看单股快照和固定历史日线，不宣称全服务健康或SLA。它们只说明此账户、此代码和此窗口的本次结果。

## 2. “检查得少”也可以“说明得清楚”

快照只请求一个已确认代码，日线固定period、adjust和毫秒边界。失败后不自动改成全市场，因为大范围查询并不能解释小请求为何失败，还可能消耗更多预算。

| 看到的状态 | 可以说明 | 不能说明 |
| --- | --- | --- |
| observed | 需要字段符合本例条件 | 所有市场实时可用 |
| permission_denied | 该端点返回403 | 全账户全部资源失效 |
| query_error | 该次请求没有完成 | 市场没有交易 |
| observed_closed | 独立休市背景下有观测 | SDK提供了日历 |
| paused_budget | 本地没有再发请求 | 平台服务故障 |

市场是否休市要从独立资料来，不由价格是否更新自动决定。时间戳也应保留原值，不能每轮用当前时间给旧价格重新盖章。

## 3. 人工夹具让四类边界可见

下面没有连接行情服务。它故意让快照正常、日线403，再模拟超时、普通休市和预算耗尽。调用记录确认不会出现全池重试，未请求也不会被记为远端错误。

```python
from math import isfinite

def probe(name,fetch,market_closed=False,budget_allows=True):
    if not budget_allows:
        return {"endpoint":name,"status":"paused_budget","rows":None}
    field = "last_price" if name=="quotes" else "close"
    try:
        rows = fetch()
    except Exception as exc:
        status = "permission_denied" if getattr(exc,"status_code",None)==403 else "query_error"
        return {"endpoint":name,"status":status,"error_type":type(exc).__name__}
    if not rows:
        return {"endpoint":name,"status":"empty","rows":0}
    good = all(r.get(field) is not None and isfinite(float(r[field])) and float(r[field])>0
               and type(r.get("timestamp")) is int for r in rows)
    return {"endpoint":name,"status":("observed_closed" if market_closed else "observed")
            if good else "invalid_fields","rows":len(rows),"market_closed":market_closed}

class Forbidden(Exception): status_code = 403
calls = []
def quote():
    calls.append("one_symbol_quotes")
    return [{"last_price":100,"timestamp":1000}]
def daily():
    calls.append("fixed_window_daily")
    raise Forbidden()
def timeout(): raise TimeoutError()
result = [probe("quotes",quote),probe("klines",daily)]
assert [r["status"] for r in result]==["observed","permission_denied"]
assert probe("quotes",timeout)["status"]=="query_error"
assert probe("quotes",quote,market_closed=True)["status"]=="observed_closed"
before = len(calls)
assert probe("quotes",quote,budget_allows=False)["status"]=="paused_budget"
assert len(calls)==before and set(calls)=={"one_symbol_quotes","fixed_window_daily"}
print(result)
```

字段检查通过只是小样本合同成立。重复代码、窗口完整性、新鲜度与会话最终状态仍需在各自任务中进一步核实，不能从这个结果推出整套研究资料都合格。

## 4. SDK接入保持同一职责边界

环境变量提供Key，两个方法分别取数。日线DataFrame转记录后送入同一检查器；权限与覆盖由真实账户决定，文章没有给出任何当前行情成绩。

```python
from quantdash import QuantDash
from datetime import datetime, timezone
start = int(datetime(2024,1,2,tzinfo=timezone.utc).timestamp()*1000)
end = int(datetime(2024,1,6,tzinfo=timezone.utc).timestamp()*1000)
with QuantDash(timeout=5,max_retries=0) as qd:
    quote_status = probe("quotes",lambda:qd.quotes.get(symbols=["600519.SH"]))
    def get_daily():
        frame = qd.klines.get("600519.SH",period="1d",adjust="none",count=5,
                              start_time=start,end_time=end,to_dataframe=True)
        return frame.to_dict("records")
    daily_status = probe("klines",get_daily)
print({"snapshot":quote_status,"history":daily_status})
```

固定历史窗为空并不自动等于休市或停牌。需要把参数、实际返回和错误类别分别保留。关闭内部重试只是此例控制尝试次数的选择，正式任务的退避应另行记录，不能默默把预算扩大。

## 5. 告警应指出缺的是哪一项

日线拒绝就暂停依赖该窗的研究，快照正常则保留它自己的结果。不要把一项失败扩展成整个看板清空，也不要因为另一项成功就隐藏错误。预算不足时应明确暂停，不用更大请求追求一个绿色标签。

本文不代表官方自动探活或跨市场可用性保证。长期运行记录应保存历史状态，恢复后仍能知道哪段时间没有资料，而不只看到最终恢复的绿灯。

## 6. FAQ

**Q：1. 两个探针都正常，能证明别的代码也正常吗？**

**A：** 不能。样本范围之外需要另外验证，健康标签应写清自己的覆盖边界。

**Q：2. 权限错误为什么不和网络超时合并？**

**A：** 二者处理不同。权限拒绝不应盲目重试，超时也不说明资源未授权，保留类别才便于正确恢复。

**Q：3. 配额不足时探针要优先继续跑吗？**

**A：** 不应擅自扩大预算。可以按项目规则暂停并记录未请求状态，不能把它包装成平台失败。

## 7. 小结

把绿灯拆成具体端点、样本和窗口的证据。少量请求配明确状态，往往比反复拉全市场更能解释系统究竟缺了什么。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
