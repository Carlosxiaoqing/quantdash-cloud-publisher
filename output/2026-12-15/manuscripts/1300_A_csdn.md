# 行情API错误处理：429退避、异常分流与批量控速

**一句话回答：** 按错误类型分流，再为短暂失败设置有限退避，比捕获所有异常后固定等一秒更可靠。401、403和参数错误先修配置或请求；429、部分5xx、连接与超时才进入明确的重试预算。

## 1. 固定等待为何会掩盖根因

同一个请求失败，可能是密钥错误、接口权限不足、非法周期，也可能只是短暂网络抖动。它们的处理方式不同。下面反例中的get_data代表业务调用，问题不在try本身，而在不区分错误、没有总时间预算且固定等待。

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

HTTP状态与SDK异常应一起记录。材料给出AuthenticationError、PermissionError、BadRequestError等类型，具体导出和属性以所用SDK版本核对；不要把SDK的PermissionError与Python内置同名异常混为一谈。

历史错误消息曾出现`Rate limit exceeded (10/min). Retry after 41191ms`，非法周期99x曾对应400。这只是当时错误格式和参数校验的样例，不是当前账户每分钟固定10次的限制，也不是本次新发出的测试请求。

## 3. 使用客户端配置，不叠加无限重试

```python
from quantdash import QuantDash

# 调高重试次数、放宽超时（网络差时更稳）
qd = QuantDash(max_retries=5, timeout=60.0)   # 也会读取 QUANTDASH_API_KEY
df = qd.klines.get("600519.SH", to_dataframe=True)
```

客户端示例提供max_retries和timeout配置；材料描述默认会对连接、超时、429和部分5xx做带抖动的指数退避。默认值及覆盖范围要随版本核验，不因为看到“内置重试”就无限等待。

SDK内部已经尝试后，外层再尝试会放大请求量与等待时间。例如内层每轮最多若干次、外层再做5轮，总调用数不是5次。应明确把重试交给哪一层；自定义调度需要自行掌控时，可核对所用版本的关闭内部重试方式，而不是让两层预算相乘。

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

业务函数将不可重试问题分别处理，保留真实错误类型。Key无效应检查受保护环境配置；403需核对当前功能与市场权限，参数错误应修输入。返回None与合法空表是不同状态，调用方必须另记失败原因。

异常对象中的message、code、status_code可用于结构化记录，但不要记录Key、带凭据URL或未经清理的完整请求头。接口调用成功后还应核对字段、日期、证券数和空值；格式校验失败不是网络错误，不宜丢回通用重试器。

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

批量入口减少逐证券调用的调度开销，但计费、限流与分批请求数量仍依服务端规则。不要把几千代码分成几十批，就推断限频永远不会触发；批量中的部分失败同样需要逐项对账。

max_workers=3、batch_size=100是教学设置，不是所有账户的最优值。配额若以请求、标的数或数据量计量，降并发与合并批次的效果不同。对长历史保留本地缓存、失败清单和最后成功检查点，可减少重复下载。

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

自定义包装器只捕获列出的可恢复异常，最后一次仍失败就抛出，不返回假成功。示例修正max_attempts小于1的静默路径；实际还应考虑服务端Retry-After、端到端截止时间以及取消信号。

读取行情通常具有幂等性质，仍需注意同一次返回是否含未完成K线。对于会创建资源或提交订单的其他服务，不应直接套这个包装器；网络超时可能意味着服务端已完成操作，必须先对账。本文没有执行任何业务请求或交易。

| 接入方式 | 需要核对的错误行为 | 批量与稳定性判断 |
| --- | --- | --- |
| AkShare/Ashare等聚合工具 | 不同数据端点可能不同，逐项验证 | 自行核对重试与上游变化 |
| 带类型异常的SDK | 状态码、导出类型和异常属性 | 仍需检查部分失败与版本 |
| 直接REST | 自行实现状态处理、等待和解析 | HTTP标准不代表数据或SLA保证 |

不以免费或商业标签直接推断服务可用性；合同、实际负载与长期探测分别提供不同证据。

## 7. FAQ

**Q：1. SDK已带重试，外层还需要一套吗？**

**A：** 不应无条件叠加。内层处理瞬时失败，业务层处理终止、排队和错误记录；若保留外层重试，需计算总次数和总耗时并限定预算。

**Q：2. 持续429应该先改什么？**

**A：** 先降低并发或整体请求节奏，核对服务端等待建议和当前配额，改用合适批量和缓存。不能靠反复重试或更换Key绕过服务限制。

**Q：3. 403与400怎样在代码中分开？**

**A：** 根据SDK的PermissionError和BadRequestError分别分支，并记录status_code辅助诊断；二者都不应被当作短暂网络故障自动重试。

**Q：4. 超时时间应该怎样调整？**

**A：** 示例QuantDash(timeout=60.0)展示配置方式，但数值应依据延迟测量和任务截止时间决定。超时越长不等于系统更可靠，还需保留失败路径。

## 8. 小结

让失败有类别、重试有上限、批量有节奏、结果有对账，才是可恢复的数据流程。重试不会补齐权限，也不等于数据已经正确。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
