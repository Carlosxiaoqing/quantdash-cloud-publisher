# 为什么行情接口失败后，不应该什么异常都重试？

**一句话回答：** 重试不是失败后的统一按钮，而是对“这次失败可能自行恢复”的判断。坏密钥、缺权限和坏参数通常不会因多等几秒改变；短暂网络与服务端限流则需要控制节奏和总预算。

## 1. 固定等待为何会掩盖根因

最常见的错误不是没有异常处理，而是把所有失败都当成网络抖动。假设get_data是已有取数函数，下面这种写法可能把配置错误隐藏成很慢的脚本，还可能在一轮重试结束后没有清楚的失败结果。

```python
import time

# 反面教材：什么错都重试
for _ in range(5):
    try:
        data = get_data()
        break
    except Exception:
        time.sleep(1)
```

## 2. HTTP码和类型化异常对应

| 状态 | 典型含义 | 处理 |
| --- | --- | --- |
| 400 | 参数不合要求 | 修正输入，不盲重试 |
| 401 | 凭据缺失或无效 | 检查配置，不打印Key |
| 403 | 无相应功能权限 | 核对实际授权范围 |
| 404 | 资源不存在 | 核对资源与代码 |
| 429 | 速率超过限制 | 降速、按建议等待 |
| 5xx | 服务端暂时异常 | 选择性有限重试 |

```python
from quantdash import (
    QuantDash, AuthenticationError, PermissionError, BadRequestError,
    NotFoundError, RateLimitError, InternalServerError,
    ConnectionError, TimeoutError, APIError,
)
```

先看状态码，再看SDK提供的具体类型。不要依赖异常消息里是否出现“权限”等文字，更不能捕获到内置PermissionError就认定捕获了SDK错误。版本里的导出类、code和status_code要在接入时核对。

材料里的旧错误记录包含10/min、41191ms等数值，另有99x周期触发400的案例。这里仅解释错误含义，未向服务发请求；当前配额与版本必须另行核对。

## 3. 使用客户端配置，不叠加无限重试

```python
from quantdash import QuantDash

# 调高重试次数、放宽超时（网络差时更稳）
qd = QuantDash(max_retries=5, timeout=60.0)   # 也会读取 QUANTDASH_API_KEY
df = qd.klines.get("600519.SH", to_dataframe=True)
```

SDK重试解决的是一部分瞬时问题，而不是所有业务失败。这里展示的max_retries、timeout用于给客户端设边界；材料中的默认次数与错误覆盖并不是永久承诺，升级后应重新验证。

若客户端已经做了多次尝试，业务层再循环5轮，实际请求数就会继续累加。应先列出每层预算，选定主要负责重试的一层；需要统一调度时，查看当前版本如何配置内部重试，避免在不知情下重复放大。

## 4. 业务层保留明确的错误分支

```python
from quantdash import (
    QuantDash, AuthenticationError, PermissionError,
    BadRequestError, RateLimitError, APIError,
)

qd = QuantDash()

def safe_get_kline(symbol):
    try:
        return qd.klines.get(symbol, period="1d", count=100, to_dataframe=True)
    except AuthenticationError:
        raise SystemExit("API Key 无效，请检查 QUANTDASH_API_KEY")
    except PermissionError:
        print(f"[跳过] {symbol}: 当前账户无此市场或功能权限")
        return None
    except BadRequestError as e:
        print(f"[参数错误] {symbol}: {e.message}（code={e.code}）")
        return None
    except RateLimitError:
        # 内置重试后仍限频：说明整体节奏过快，降速
        print(f"[限频] {symbol}: 稍后再试，建议降低并发/加间隔")
        return None
    except APIError as e:
        print(f"[API错误] {symbol}: {e.status_code} {e.message}")
        return None
```

外层的职责是决定失败是否需要中止、跳过或排队。凭据不对就停止并检查配置，没有权限就记录缺项，非法周期则修调用。None不能与“查询成功但没有数据”混报，日志应能还原这两条路径。

日志可以留错误类型、状态和业务对象，不能连同Key或原始请求头一起落盘。收到200也还要检查日期、字段和数量；数据校验失败应进入单独分支，而不是假装再等一下就会自动变正确。

## 5. 主动限制批量并发

```python
symbols = qd.quotes.get(universes="CN_Stock", to_dataframe=True)["symbol"].tolist()

# 用批量接口：自动分批(默认每批100)、限制并发(max_workers)
dfs = qd.klines.batch(
    symbols,
    period="1d", count=250, adjust="forward",
    to_dataframe=True,
    max_workers=3,        # 调低并发，主动为 API 减压
    batch_size=100,
    show_progress=True,
)
```

批量化的意义在于请求组织和并发控制，而不是获得无限额度。必须同时看成功返回了哪些代码、哪些失败，以及服务如何计数；进度条跑完不证明全市场数据已经齐全。

3个worker和100只一批用于说明配置，不意味着适合每个账户。先确认配额的计量方式，再调整批量或速率；历史缓存、游标和失败列表能让下一次只恢复缺项。

## 6. 自定义调用的有限退避包装

```python
import time, random
from quantdash import RateLimitError, InternalServerError, ConnectionError, TimeoutError

RETRYABLE = (RateLimitError, InternalServerError, ConnectionError, TimeoutError)

def with_retry(fn, *args, max_attempts=5, base=1.0, **kwargs):
    if max_attempts < 1 or base < 0:
        raise ValueError("尝试次数须为正，基础等待须非负")
    for attempt in range(max_attempts):
        try:
            return fn(*args, **kwargs)
        except RETRYABLE as e:
            if attempt == max_attempts - 1:
                raise
            delay = min(base * (2 ** attempt) + random.random(), 30)
            print(f"可重试错误 {type(e).__name__}，{delay:.1f}s 后重试…")
            time.sleep(delay)

df = with_retry(qd.klines.get, "600519.SH", to_dataframe=True)
```

下面的外层示例把可重试类型写成白名单，并限制总尝试数。次数为零不应悄悄返回None，所以先检查参数。生产实现还要服从服务端建议等待时间，并给整个任务设截止条件。

行情读取适合研究有限重试，但数据内容仍可能随未完成bar变化。若把同一逻辑用于有写入效果的接口，超时之后可能已经执行，必须先核对已有结果。本文只说明代码，没有实际查询或下单。

| 接入方式 | 需要核对的错误行为 | 批量与稳定性判断 |
| --- | --- | --- |
| AkShare/Ashare等聚合工具 | 不同数据端点可能不同，逐项验证 | 自行核对重试与上游变化 |
| 带类型异常的SDK | 状态码、导出类型和异常属性 | 仍需检查部分失败与版本 |
| 直接REST | 自行实现状态处理、等待和解析 | HTTP标准不代表数据或SLA保证 |

“商业”与“免费”不是可靠性的自动评级。应把合同保障、实际负载测试和持续观察分开评价。

## 7. FAQ

**Q：1. 为什么两层重试可能更糟？**

**A：** 因为一次外层调用内部可能已经重试多次，叠加后请求和延迟会超出直觉。明确每层责任与截止时间，比提高数字更重要。

**Q：2. 一直被限频就只能继续等吗？**

**A：** 应先找整体速率、并发和批量计数的原因，按服务建议退避并利用缓存。持续限频是调度问题，不能把无限排队或反复请求当作解决。

**Q：3. 如何知道是没有权限还是参数写错？**

**A：** 检查类型化异常及status_code：403指向功能授权，400指向输入校验。注意SDK同名异常与内置异常的差异，不靠猜测字符串分类。

**Q：4. 把timeout调大就算修复网络了吗？**

**A：** 没有。放宽时限只改变等待预算，仍需判断连接、服务端和业务错误。应按延迟与任务上限设置，而不是让失败长期隐藏。

## 8. 小结

可靠性来自可解释的失败路径，而不是不断提高重试次数。先分清不能恢复与暂时失败，再把预算、日志和缓存连起来，才能在故障时保留真实状态。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
