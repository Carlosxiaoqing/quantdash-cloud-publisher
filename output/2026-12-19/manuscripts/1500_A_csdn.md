# 自建只读MCP历史价格工具：指定日期查询不能回落实时快照

**一句话回答：** 自建只读MCP行情工具应把代码、日期与复权口径设为必填，将某日价格问题固定路由到历史日线；缺值或无权限时返回状态，不回落到最新价。

## 1. 一次错误路由会把真数字变成假答案

用户问“某年某月某日收盘多少”，工具却调用快照接口，得到的数字可能本身真实，但不属于被问日期。模型若照着数字补一句历史说明，就把正确字段放进了错误时间。问题不只在模型措辞，而在工具契约没有约束价格类型。

本文实现的是自建处理器核心，不是QuantDash官方MCP服务。MCP传输、认证、工具注册和客户端协议需另行核实；这里不部署服务、不调用模型，也不提供下单动作。研究价格查询与投资建议有不同职责。

## 2. 输入合同必须先于模型自由描述

代码必须来自固定允许列表；日期按该市场本地自然日解析；adjust由调用者明确给出。没有日期或口径时先提问，不在后台静默默认。日线查询使用该日的起止毫秒窗口，返回后还要检查实际trade_date，避免把最近一条当成目标日。

| 项目 | 合同 | 遇到缺项怎么办 |
| --- | --- | --- |
| symbol | 带市场后缀且在白名单 | 拒绝或请求明确选择 |
| requested_date | 市场本地日期 | 不改成今天 |
| adjust | none/forward/backward | 不猜价格口径 |
| actual_trade_date | 实际返回日线日期 | 无匹配则为null |
| price/source | close与明确日线来源 | 不借快照补齐 |
| status | observed/absent/错误 | 进入回答而非被抹去 |

日线可能尚未结束，因此正式历史收盘工具还应限制到已确认结束的会话。下面的例子使用过去日期，重点验证路由和结果日期，不把某个timestamp存在视为最终收盘证明。

## 3. 三个离线场景约束错误回落

模拟正常日期、周末无数据与403。fake_fetch即使返回前一日数据，周末请求也保持absent，不改写该条日期。整个函数没有quotes分支，权限错误同样不会触发“换接口试试”的隐式补值。

```python
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from math import isfinite
ZONES = {"600519.SH": "Asia/Shanghai", "00700.HK": "Asia/Hong_Kong",
         "AAPL.US": "America/New_York"}
ADJUSTS = {"none", "forward", "backward"}

def historical_price(symbol, requested_date, adjust, fetch):
    if symbol not in ZONES or adjust not in ADJUSTS:
        raise ValueError("代码或价格口径不在允许范围")
    day = date.fromisoformat(requested_date)
    zone = ZoneInfo(ZONES[symbol])
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day+timedelta(days=1), time.min, zone)
    result = {"symbol": symbol, "requested_date": day.isoformat(),
              "actual_trade_date": None, "adjust": adjust, "price": None,
              "price_field": "close", "source": "QuantDash klines.get/1d",
              "status": "absent"}
    try:
        rows = fetch(symbol=symbol, start_time=int(start.timestamp()*1000),
                     end_time=int(end.timestamp()*1000)-1, adjust=adjust)
    except Exception as exc:
        # 不把服务器错误正文、请求头或密钥放进模型上下文。
        result.update(status="permission_denied" if getattr(exc,"status_code",None)==403
                      else "query_error", error_type=type(exc).__name__)
        return result
    matches = [r for r in rows if r.get("trade_date") == day.isoformat()]
    if len(matches) > 1:
        raise ValueError("同日存在多条日线，拒绝猜选")
    if matches:
        p = float(matches[0]["close"])
        if not isfinite(p) or p <= 0:
            raise ValueError("收盘价无效")
        result.update(actual_trade_date=matches[0]["trade_date"], price=p, status="observed")
    return result

calls = []
def fake_fetch(**request):
    calls.append(request)
    return [{"trade_date":"2024-01-05","close":100.0}]
class Denied(Exception):
    status_code = 403
def denied(**request):
    raise Denied()
normal = historical_price("AAPL.US","2024-01-05","none",fake_fetch)
weekend = historical_price("AAPL.US","2024-01-06","none",fake_fetch)
blocked = historical_price("AAPL.US","2024-01-05","none",denied)
assert normal["status"] == "observed" and normal["actual_trade_date"] == "2024-01-05"
assert weekend["status"] == "absent" and weekend["price"] is None
assert blocked["status"] == "permission_denied" and blocked["price"] is None
assert all("start_time" in r and "end_time" in r for r in calls)
print(normal, weekend, blocked, sep="\n")
```

人工收盘100只为检验流程，没有对应真实行情。客户端异常只向调用者暴露类别与状态，不能把异常中的请求头、Key或内部响应正文直接塞进模型上下文。若出现重复日线，示例明确拒绝，而不是随便挑第一条。

## 4. 用SDK适配历史取数，再接入自己的协议层

QuantDash客户端的klines.get提供symbol、period、count、start_time、end_time、adjust及DataFrame选择。这里不猜测额外REST基址，只通过已核对的客户端调用历史日线。环境变量QUANTDASH_API_KEY由服务进程读取，工具参数不接受Key。

```python
from quantdash import QuantDash
# historical_price是前述自建函数；只注册这个受限处理器，不注册实时价替代分支。
with QuantDash() as qd:
    def fetch(**request):
        frame = qd.klines.get(period="1d", count=100,
            to_dataframe=True, **request)
        return frame.to_dict("records")
    result = historical_price("AAPL.US", "2024-01-05", "none", fetch)
    print(result)
```

实际历史覆盖和权限需由账户验证；此处理器仅支持明确日期的历史日线，不支持用快照替代缺项。返回空不一定证明周末休市，也可能是数据缺项；absent只表示这次没有目标日观测。若要解释休市，应另查可靠日历，不能从单次空响应直接推断原因。

## 5. 协议接入还需要哪些服务约束

真实MCP注册应把schema的必填字段、枚举、错误状态与处理器保持一致，并在入口认证、限流、设置超时和响应大小限制。文章只展示读取价格的核心，没有声称已经提供某种官方工具端点或完成了客户端集成。

回复模板也要受约束：observed可以陈述“某代码某交易日某口径收盘为某值”；absent应说明没有观测；permission_denied应说明权限不足。任何状态都不能将最新价标为请求日，更不能让模型从常识填入缺失价格。

审计记录可保存请求日期、symbol、adjust、执行时点、状态与观测日期，不保存Key。若之后补齐，应以新查询记录追加，不覆盖旧时点的错误结果。这样能区分资料后来补全与系统当时已经知道的事实。

## 6. FAQ

**Q：1. 周末没有日线，为什么不自动用周五价格？**

**A：** 用户问的是指定日，不是最近交易日。可以另外提供显式“最近已知观测”，但必须保留真实日期并说明语义改变，不能冒充周末收盘。

**Q：2. 403后调用quotes能提高成功率吗？**

**A：** 不能拿不同语义的快照替代历史收盘。权限错误应明确返回，后续授权或查询策略需要独立处理。

**Q：3. 这些代码说明官方MCP已经可用了吗？**

**A：** 没有。它是自建只读处理器示例，协议封装、工具注册与客户端兼容仍需另行确认。

## 7. 小结

历史价格工具的正确性来自严格的输入、固定的历史路由与真实观测日期。模型可以解释结果，但不能替工具补出不存在的某日价格。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
