# 快照与日线怎样分别探活：小样本、字段和权限状态

**一句话回答：** 快照和历史日线应分别用小样本探针验证字段与失败类别；一个端点正常不代表另一个有权限，更不需要用全市场请求来证明进程还活着。

## 1. 进程运行与资料可用是两种状态

定时脚本还在打印时间，可能只说明循环没有退出。账户的某个数据权限、历史窗口或网络路径已经改变时，页面仍可能一直刷新旧结果。反过来，市场休市后价格不更新，也不能立即判为服务故障。

这里将快照与固定历史窗拆成两项结果，不合并成一个笼统的“正常”。探针只覆盖当前账户、代码和窗口，不代表其他市场、全部数据或任何SLA。

## 2. 每个探针都写清合同

QuantDash快照可以指定一个symbol，日线则使用1d、明确复权和毫秒窗口。健康检查不是重跑完整研究任务，尤其不应在某个小请求失败时升级成全池重试。

| 检查对象 | 最小输入 | 输出含义 |
| --- | --- | --- |
| quotes | 一只已确认代码 | 本次快照字段是否存在有效 |
| klines | 同代码固定历史窗 | 该窗口是否有合格日线 |
| 403 | 对应端点拒绝 | 不推断其他端点也失败 |
| 超时 | 本次请求未完成 | 不伪造空行情 |
| 预算暂停 | 本地允许次数不足 | 没请求，不能算服务失败 |

休市状态由独立核实的市场资料或人工配置传入。探针没有调用交易日历，也不能从一条旧快照推出休市原因。时间戳应留作后续新鲜度检查，不用进程时钟替代它。

## 3. 离线覆盖四种不同情况

下面的快照100和时间戳1000都是人工输入。快照正常而日线403时，两项状态分开；超时保留错误；普通休市观测不误报成全局故障；预算暂停不会发请求。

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

observed只表示这组字段符合样例检查，并不证明实时、完整或可成交。完整探针还可记录耗时、请求参数和字段名，但不要输出Key、Cookie或完整异常正文。

## 4. 接真实方法时保持小范围

下面从QUANTDASH_API_KEY读取认证信息，分别调用单股快照和固定历史窗。max_retries=0使每个客户端动作不因内部自动重试扩大次数，便于理解预算；真实任务可另设有界策略。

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

空窗口可能涉及日期、权限或数据缺项，不应仅凭empty判断停牌。实际字段类型、重复日期和窗口边界还需更严格检查；本示例用于区分探针职责，不是覆盖全部行情质量问题的工具。

## 5. 告警与恢复不要扩大请求规模

某一端点403应暂停该端点相关研究并记录实际错误，不换Key、换市场或全池试探。网络超时可进入明确次数的退避，但失败记录不能被后续成功覆盖成“从未异常”。预算不足则暂停探针，保留未请求状态。

本文仅支持本地端点级检查，不提供官方可用率承诺。需要长期观测时，应保存每次状态与配置版本，避免只留最后一个绿灯掩盖中间故障。

## 6. FAQ

**Q：1. 快照成功可以说明历史日线也有权限吗？**

**A：** 不可以。应分别检查所需端点、代码和窗口，保留各自结果。

**Q：2. 周末快照时间旧，是故障吗？**

**A：** 不能直接判断。要结合独立会话信息和用途，新鲜度规则不能把普通休市自动算成服务异常。

**Q：3. 小样本失败后拉全市场能更确定吗？**

**A：** 通常只会扩大资源消耗与范围。应先定位权限、网络或字段问题，不用全池请求替代诊断。

## 7. 小结

让每个端点对自己的小合同负责，区分观测、空、错误和未请求。健康检查越明确，越不需要靠大请求制造“系统还活着”的错觉。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
