# 股票API的免费范围怎么验：把权限、数据返回和任务需求分开记录

**一句话回答：** 先确定自己要完成的任务，再分别核实官方当前说明、请求是否获准、返回数据是否满足要求；“免费”“不用Key”和“有这个SDK方法”是三件事。

## 1. 先写任务清单，不从套餐口号推能力

一个收盘后查看两只股票的脚本，与全市场扫描、分钟线回放、五档盘口不是同一需求。先把市场、研究名单、周期、复权、历史区间、调用频率和必要字段落成一行配置，再谈哪部分能使用。否则第一次拿到几行价格，很容易被误解为后续所有任务都已验证。

本文以沪深各一只股票组成的显式名单为例，研究日线固定为`period="1d"`、`adjust="none"`。这只是一组请求条件，不保证账号能访问，也不把两个标的扩展为沪深京全市场。收费与匿名访问范围必须另查当前服务说明；没有可核实的说明，就保留“待确认”，不能凭演示改成“免费可用”。

QuantDash Python SDK 0.1.0存在`quotes.get`和`klines.get`入口，但它的默认服务客户端在未提供Key且环境中没有Key时，会先在本地拒绝初始化。因此，用`QuantDash()`不传参数，并不能证明请求没有认证信息：客户端可能读取`QUANTDASH_API_KEY`。

## 2. 将能力分成三列证据

| 验收项目 | 说明资料确认了什么 | 自己的请求还要确认什么 |
| --- | --- | --- |
| 单股日线 | 方法签名支持周期、数量、起止毫秒和复权参数 | 指定股票、日期是否返回完整有效数据 |
| 显式名单快照 | `symbols`可接收字符串或列表 | 每只请求股票是否出现、时间戳是否合适 |
| 整池查询 | SDK存在`universes`参数 | 账号权限、实际返回范围、缺失项 |
| 匿名或免费范围 | 必须有当前服务条款或说明 | 请求不能偷偷带入Key，不能混用已授权会话 |
| 分钟、盘口、其他市场 | 需要逐项单独核实 | 不能由A股日线成功推导 |

三列可以分别是“资料已确认／账号尚未执行／任务不适用”。不要只放一个绿色“支持”按钮。方法存在属于客户端契约；权限属于服务器判断；字段完整性又是数据验收。把这三层拆开，记录才可以供下一次维护复核。

## 3. 先构造请求，离线检查是否夹带认证

下面只生成URL和本地请求对象，不访问服务。示例使用SDK实现中出现的API域名与路径，给出毫秒窗口的明确算法。日期是已结束的历史日期，不是当前行情；`count`只是请求数量，不能用它承诺必然返回同样多的有效交易日。

```python
from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode
from urllib.request import Request
from zoneinfo import ZoneInfo

SH = ZoneInfo("Asia/Shanghai")
BASE = "https://api.quantdash.net"
SYMBOLS = ["600519.SH", "000001.SZ"]

def day_bounds(text):
    day = date.fromisoformat(text)
    start = datetime.combine(day, time.min, tzinfo=SH)
    stop = start + timedelta(days=1)
    return int(start.timestamp() * 1000), int(stop.timestamp() * 1000) - 1

start_ms, end_ms = day_bounds("2026-12-01")
requests = [
    Request(BASE + "/v1/quotes?" + urlencode({"symbols": ",".join(SYMBOLS)})),
    Request(BASE + "/v1/klines?" + urlencode({
        "symbol": SYMBOLS[0], "period": "1d", "count": 1,
        "start_time": start_ms, "end_time": end_ms, "adjust": "none",
    })),
]
for request in requests:
    headers = {name.lower() for name, value in request.header_items()}
    assert "x-api-key" not in headers
    assert "authorization" not in headers
    assert "cookie" not in headers
    print(request.full_url)
# 本例不调用 urlopen，也不宣称这些匿名请求会成功。
```

真正测试匿名访问时，不能拿浏览器里已登录的请求作证，也不应输出认证头、Cookie或环境变量内容。需要授权Key的独立实验应使用另一份配置并明确标注。这样，匿名失败不会误伤已授权任务，已授权成功也不会被包装成无Key成功。

## 4. 用合成响应验证状态分类

以下完整程序只处理手写响应，不调用行情接口。认证错误、权限不足、限流、服务错误、成功但空数据应当是不同状态；任何一种错误都不能通过返回一张全零表“修好”。

```python
from dataclasses import dataclass

@dataclass
class Check:
    name: str
    state: str
    accepted: bool
    detail: str

def classify(name, status, payload, shape):
    if status == 401:
        return Check(name, "authentication_failed", False, "核对认证方式")
    if status == 403:
        return Check(name, "permission_denied", False, "请求范围未获准")
    if status == 429:
        return Check(name, "rate_limited", False, "按服务端规则等待")
    if status != 200:
        return Check(name, "request_failed", False, "保留HTTP状态")
    if not isinstance(payload, dict) or "data" not in payload:
        return Check(name, "contract_error", False, "缺少data")
    data = payload["data"]
    if not isinstance(data, shape):
        return Check(name, "contract_error", False, "返回结构不匹配")
    if not data:
        return Check(name, "empty", False, "成功响应没有有效数据")
    return Check(name, "needs_field_review", False, "还要核标的、日期、字段")

cases = [
    ("快照认证", 401, {"message": "synthetic"}, list),
    ("日线权限", 403, {"message": "synthetic"}, dict),
    ("空快照", 200, {"data": []}, list),
    ("有记录但未验收", 200, {"data": [{"symbol": "600519.SH"}]}, list),
]
for args in cases:
    result = classify(*args)
    print(result.name, result.state, result.accepted, result.detail)
assert all(not classify(*args).accepted for args in cases)
```

即使收到200和非空`data`，本例仍不给“通过”。快照至少需要核对请求集合与返回集合、`timestamp`及必要价格字段；日线还要检查目标日期是否真的存在、OHLC有限、日期唯一、复权条件固定。只有这些条件满足，某个具体任务的“账号已验证”列才有证据。

## 5. 怎样填写最终验收记录

建议逐条保存测试时间、请求条件、资料版本、HTTP状态、标的缺失清单、字段问题和最终结论。敏感请求头不入记录。一次通过只绑定这一组条件；改市场、加标的、换复权或扩大时间范围，都要增加新记录。

免费额度和更新频率尤其不能由SDK默认值推断。SDK里的超时、重试、分块数量是客户端实现，不是服务端配额；一次短请求的耗时也不能转化为延迟保证。遇到限制时，应按实际错误停止或等待，而不是不断调并发尝试越过限制。

## 6. FAQ：常见问题

**Q：1. 构造出无Key请求，就能说接口免费吗？**

**A：** 不能。请求构造只证明没有主动加认证头；是否允许访问、允许哪些范围及使用条件，仍需要当前官方说明与实际响应。本文没有把构造示例标成成功调用。

**Q：2. 单股不复权日线成功后，整池和分钟线能直接勾选支持吗？**

**A：** 不能。每个市场、周期、查询范围都对应不同的验收条件。两只股票的结果只证明这两只在相应日期与请求参数下被检验过。

**Q：3. 为什么200也可能验收失败？**

**A：** 网络成功不代表任务完成。返回可能为空、漏标的、缺目标日或包含无法解释的字段。失败清单保留实际原因，才能区分访问能力与数据质量。

## 7. 小结

先定义任务，再区分资料证据、账号响应和数据验收。没有执行的项目保持待确认，没有核实的免费能力不写成承诺，这比一张没有条件的“接口支持表”更适合维护个人研究脚本。

## 8. 参考

- [QuantDash SDK 0.1.0发布页](https://pypi.org/project/quantdash/0.1.0/)
- [日线兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
