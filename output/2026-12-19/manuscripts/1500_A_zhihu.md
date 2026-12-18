# AI报出的历史股价，怎么确认不是拿最新价替代的？

**一句话回答：** AI能报出一个价格，不表示它回答了你问的那一天；自建工具必须同时证明价格类型、实际日期和查询状态。

## 1. 最危险的答案可能用了真实数字

假设问题是“某年某月某日收盘价”，但工具拿到的是最新成交快照。数字没有被模型凭空编造，却依然答错了问题。只要求模型引用工具结果还不够，工具本身要保证返回的资料属于所问日期和口径。

这里讨论一种自建只读MCP工具设计，不宣称QuantDash已有官方MCP服务。示例不运行模型、不实现下单，也不把读取行情扩展为投资建议。真正接入客户端时，还需单独验证协议、认证与工具注册。

## 2. 把“哪一天”变成无法省略的输入

symbol必须明确市场，requested_date按市场时区解释，adjust必须由请求明确。漏填就提问，而不是默认今天。历史窗口只取目标自然日，收到结果后再核对trade_date；哪怕返回一条看起来合理的其他日期，也不能直接接受。

| 常见做法 | 引入的风险 | 本文约束 |
| --- | --- | --- |
| 日期缺失就查最新 | 历史问题悄然变实时 | 日期必填 |
| 空结果拿前值顶上 | 其他交易日被重命名 | 保留absent |
| 权限错误换快照 | 字段语义发生改变 | 明确错误状态 |
| 模型自行补复权 | 同名价格含义不同 | adjust必填 |
| Key作为工具参数 | 密钥进入上下文 | 服务进程独立读取 |

这套约束仅支持已确认结束会话的历史收盘查询。请求一个盘中日期时，还需要会话状态核验，不能因为返回日线就声称已经最终收盘。

## 3. 人工数据能把错误路径暴露出来

下面给正常日期返回人工收盘100；给周末请求故意返回前一天的记录；第三个场景模拟403。目标是确保后两者没有价格，也不会转用quotes。所有价格与错误均为离线测试输入。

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

周末场景的absent只代表没有匹配日期，不自动解释成休市。真实系统还可能遇到停牌、权限和数据缺失。想说明缺失原因，必须有独立证据，不能让模型从“看起来像周末”直接编出交易日历结论。

## 4. 真正取价时保留这套合同

下面使用QuantDash日线客户端适配fetch，Key由QUANTDASH_API_KEY环境变量进入服务进程。请求层只传代码、窗口与复权，不把任何密钥传给模型。DataFrame转记录后仍由historical_price核对日期与有效价格。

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

方法签名不保证所有市场与日期在当前账户可用。网络错误、403和空响应分别保留状态。错误处理只返回异常类别，避免把服务器正文和请求细节带入上下文；内部日志也应按同样原则隐藏敏感值。

## 5. 返回的状态应当直接约束自然语言

observed意味着可以陈述目标代码、日期、close与复权口径；absent意味着不能生成价格句子；permission_denied意味着查询被权限阻止。模型应解释这些状态，而不是把状态当作可以忽略的技术噪声。

如果产品还想提供“距离所问日期最近的已知价格”，应设计另一种明确返回实际日期的查询，先得到用户意图确认。把两种问题共用一个隐藏的回落路径，会使读者无法判断自己看到的是目标日数据还是替代观测。

工具接入之后还需要身份认证、频率和体积限制，以及保留不含密钥的审计记录。本文的核心函数不是可直接暴露到公网的完整服务，也没有声称MCP协议层已经实现。职责分清之后，AI才能围绕证据组织答案。

## 6. FAQ

**Q：1. 为什么模型说“根据数据”也可能答错？**

**A：** 因为被引用的数据可能属于错误时点或字段。证据既要存在，还要与问题要求的日期、代码和价格口径匹配。

**Q：2. 找不到那天，直接写最近收盘可以吗？**

**A：** 只有在清楚标明实际日期和替代语义时才可另行展示，不能把它写成请求日的收盘。

**Q：3. 只读工具是否可以把Key交给模型代传？**

**A：** 不应这样设计。密钥只供服务进程调用客户端，工具schema与返回资料都不包含它。

## 7. 小结

防止历史价格幻觉，先约束工具路由，再约束模型措辞。缺日期、缺观测、缺权限都应成为明确结果，而不是触发一个貌似有用的最新价答案。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
