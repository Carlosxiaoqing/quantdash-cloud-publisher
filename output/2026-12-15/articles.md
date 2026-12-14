# QuantDash 2026-12-15 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-15_1300_A_csdn -->
#### CSDN

来源：Sheet2 第178行｜调用行情 API 遇到限频（429）怎么办？Python重试与异常处理最佳实践

标题：行情API错误处理：429退避、异常分流与批量控速

摘要：完整区分不可重试和暂时失败，保留SDK配置、业务分支和有限退避代码，说明双层预算与日志边界。

正文：

**一句话回答：** 按错误类型分流，再为短暂失败设置有限退避，比捕获所有异常后固定等一秒更可靠。401、403和参数错误先修配置或请求；429、部分5xx、连接与超时才进入明确的重试预算。

##### 1. 固定等待为何会掩盖根因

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

##### 2. HTTP码和类型化异常对应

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

##### 3. 使用客户端配置，不叠加无限重试

```python
from quantdash import QuantDash

# 调高重试次数、放宽超时（网络差时更稳）
qd = QuantDash(max_retries=5, timeout=60.0)   # 也会读取 QUANTDASH_API_KEY
df = qd.klines.get("600519.SH", to_dataframe=True)
```

客户端示例提供max_retries和timeout配置；材料描述默认会对连接、超时、429和部分5xx做带抖动的指数退避。默认值及覆盖范围要随版本核验，不因为看到“内置重试”就无限等待。

SDK内部已经尝试后，外层再尝试会放大请求量与等待时间。例如内层每轮最多若干次、外层再做5轮，总调用数不是5次。应明确把重试交给哪一层；自定义调度需要自行掌控时，可核对所用版本的关闭内部重试方式，而不是让两层预算相乘。

##### 4. 业务层保留明确的错误分支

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

##### 5. 主动限制批量并发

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

##### 6. 自定义调用的有限退避包装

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

##### 7. FAQ

**Q：1. SDK已带重试，外层还需要一套吗？**

**A：** 不应无条件叠加。内层处理瞬时失败，业务层处理终止、排队和错误记录；若保留外层重试，需计算总次数和总耗时并限定预算。

**Q：2. 持续429应该先改什么？**

**A：** 先降低并发或整体请求节奏，核对服务端等待建议和当前配额，改用合适批量和缓存。不能靠反复重试或更换Key绕过服务限制。

**Q：3. 403与400怎样在代码中分开？**

**A：** 根据SDK的PermissionError和BadRequestError分别分支，并记录status_code辅助诊断；二者都不应被当作短暂网络故障自动重试。

**Q：4. 超时时间应该怎样调整？**

**A：** 示例QuantDash(timeout=60.0)展示配置方式，但数值应依据延迟测量和任务截止时间决定。超时越长不等于系统更可靠，还需保留失败路径。

##### 8. 小结

让失败有类别、重试有上限、批量有节奏、结果有对账，才是可恢复的数据流程。重试不会补齐权限，也不等于数据已经正确。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第130行｜量化数据接口哪个好？别先看价格，先做这份 30 分钟验收

标题：量化数据接口怎么验收：从边界样本到有效请求成本

摘要：按需求、边界样本、批量时延、数据语义和授权逐项验收，用持续探测代替没有负载条件的供应商排名。

正文：

**一句话回答：** 没有适合所有负载的数据接口。先写清市场、频率、历史和用途，再用边界样本测数据口径与错误行为，最后比较有效数据成本；研究、盘中扫描与公开展示的验收重点不同。

##### 1. 先把需求变成可检查条目

“每10秒获取全A快照，计算变化排名，收盘后保存日线供pandas处理”比“要一个好接口”明确得多。它能推导查询规模、数据类型和时效要求，也能区分单证券小脚本与全市场系统。

| 维度 | 需要写下的条件 |
| --- | --- |
| 市场 | A股、ETF、港股、美股及所需品种 |
| 数据 | 快照、K线、分时、盘口或元数据 |
| 频率 | 日频、分钟、数秒还是逐笔 |
| 标的量 | 单只、数百只或当前全市场 |
| 历史 | 起始年份、频率和完整区间 |
| 用途 | 个人研究、内部系统、展示或再分发 |
| 技术 | Python、REST与表格输出要求 |

示例中的10秒只是负载定义，不证明任何接口能提供该等级服务。先确定最低需要的数据，再决定哪些能力必须测试，避免功能表很长却无法支撑核心流程。

##### 2. 边界样本比单只热门股票更有用

至少覆盖沪、深、北各一个样本，加入一只ETF、上市或停牌等边界对象，并在需要时加入港美证券。再选一段包含分红送转的历史，核对代码格式、空值、上市前记录、停牌、交易日、时区和复权跳点。

退市边界不能仅从当前池枚举；拿不到完整样本时要记录覆盖缺口，不用“未返回”直接证明对象不存在。时间戳还需区分事件时间、报价时间和响应取得时间，三者可能不是一回事。

##### 3. 批量性能与有效请求成本

记录批量标的上限、成功响应的P50/P95、429比例、超时比例、单日有效请求数和有效行情单位成本。总调用数便宜，不代表完整、合格且及时的数据便宜；失败、缺字段和延迟超限应在有效样本定义中说明。

原生市场池可减少逐只遍历开销，但仍要对账请求名单与返回名单。报价覆盖、批量窗口和请求计量规则随服务不同，不能由一次成功推断全负载稳定性。

##### 4. 逐项核对数据语义

向当前接入说明确认：快照更新节奏、时间戳含义、分钟bar标记区间起点还是终点、成交量单位、复权算法、因子覆盖、是否含未完成bar，以及修订数据如何回补。材料中约3秒的历史刷新描述，只展示应询问的字段语义，不是本文对当前时延的保证。

同名字段也可能口径不同。历史研究优先时间一致性与复权复现，盘中扫描更看采样节奏、完整性和延迟；硬实时或逐笔需求不能靠一个“实时快照”名称满足。

##### 5. 持续探测并保留原始观察

下面只读两证券快照，输出UTC取样时间、耗时、行数和价格空值数。依赖quantdash，API Key由环境提供；代码没有在本文运行。建议负载范围内连续观察，例如7天，并将实际交易日与休市时段区分统计。

```python
from datetime import datetime, timezone
import json
import time

from quantdash import QuantDash

client = QuantDash()

while True:
    started = time.monotonic()
    record = {"fetched_at": datetime.now(timezone.utc).isoformat()}
    try:
        df = client.quotes.get(
            symbols=["600519.SH", "000001.SZ"],
            to_dataframe=True,
        )
        record.update(
            ok=True,
            rows=len(df),
            elapsed_ms=round((time.monotonic() - started) * 1000),
            null_prices=int(df["last_price"].isna().sum()),
        )
    except Exception as exc:
        record.update(ok=False, error_type=type(exc).__name__)
    print(json.dumps(record, ensure_ascii=False))
    time.sleep(60)
```

循环每60秒只是示例频率，不会在本次任务中启动。生产探测应可取消、有日志轮转和保留期限，另记请求证券与覆盖率。失败率和时延分位数需要后续汇总，这段代码本身没有计算P95，也未验证值是否新鲜或准确。不要把Key、原始敏感请求头或带凭据URL写入日志。

##### 6. SDK检查与商业使用边界

审查默认超时、错误类型、批量拆分、环境变量读取、DataFrame字段与近期维护记录。使用成熟HTTP库或开放源码便于检查实现，不等于可用性已获保证；示例以QuantDash说明统一市场池、K线与元数据等接口的接入形态，不作采购排名。

个人使用、内部服务、公开展示、导出和向第三方再分发是不同用途。需要分别核对数据授权、缓存期限、展示范围、续费退款、SLA及泄露责任。技术能取到数据，不代表合同自动允许再分发；逐笔委托、交易执行或硬实时要求需独立确认。

##### 7. 按场景设权重，不照抄名次

| 研究型维度 | 示例权重 | 得分证据 |
| --- | --- | --- |
| 历史完整性与口径 | 25% | 缺失、复权、交易日校验 |
| 市场及数据覆盖 | 20% | 是否满足最低需求 |
| 批量与性能 | 15% | 上限和P50/P95 |
| 稳定性 | 15% | 持续成功率及异常 |
| SDK与文档 | 10% | 字段、错误语义和示例 |
| 授权与支持 | 10% | 合同边界与响应 |
| 总成本 | 5% | 每个有效数据点成本 |

权重总计100%，只是研究场景的讨论起点。盘中应用可提高时效和稳定性比重，公开产品则更重授权；任何分数都应能追溯到观测或合同，不能靠品牌印象填表。

##### 8. FAQ

**Q：1. 网上测评能直接代替自己的验收吗？**

**A：** 不能。测试日期、网络、证券池和权限可能不同；可用测评整理候选，再以自己的负载和边界样本复核，不直接继承排名。

**Q：2. 试用阶段最值得检查哪些项目？**

**A：** 核对核心工作流能否完整运行，包括字段语义、异常、批量与特殊证券处理，而不是只看能否取得一条看似正常的报价。

**Q：3. 已接入后还需要复核吗？**

**A：** 应周期性核验版本、字段、权限和质量，例如每季度复盘；重大升级前做回归。实际周期由业务风险决定，不把一次验收当长期有效证明。

##### 9. 小结

可比较的结果来自一致需求和可追溯证据：边界样本、持续负载、数据口径、SDK行为及使用授权。先验收，再讨论有效成本，才能让选择与真正要完成的任务对应。

##### 10. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第178行｜调用行情 API 遇到限频（429）怎么办？Python重试与异常处理最佳实践

标题：为什么行情接口失败后，不应该什么异常都重试？

摘要：完整区分不可重试和暂时失败，保留SDK配置、业务分支和有限退避代码，说明双层预算与日志边界。

正文：

**一句话回答：** 重试不是失败后的统一按钮，而是对“这次失败可能自行恢复”的判断。坏密钥、缺权限和坏参数通常不会因多等几秒改变；短暂网络与服务端限流则需要控制节奏和总预算。

##### 1. 固定等待为何会掩盖根因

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

##### 2. HTTP码和类型化异常对应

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

##### 3. 使用客户端配置，不叠加无限重试

```python
from quantdash import QuantDash

# 调高重试次数、放宽超时（网络差时更稳）
qd = QuantDash(max_retries=5, timeout=60.0)   # 也会读取 QUANTDASH_API_KEY
df = qd.klines.get("600519.SH", to_dataframe=True)
```

SDK重试解决的是一部分瞬时问题，而不是所有业务失败。这里展示的max_retries、timeout用于给客户端设边界；材料中的默认次数与错误覆盖并不是永久承诺，升级后应重新验证。

若客户端已经做了多次尝试，业务层再循环5轮，实际请求数就会继续累加。应先列出每层预算，选定主要负责重试的一层；需要统一调度时，查看当前版本如何配置内部重试，避免在不知情下重复放大。

##### 4. 业务层保留明确的错误分支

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

##### 5. 主动限制批量并发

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

##### 6. 自定义调用的有限退避包装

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

##### 7. FAQ

**Q：1. 为什么两层重试可能更糟？**

**A：** 因为一次外层调用内部可能已经重试多次，叠加后请求和延迟会超出直觉。明确每层责任与截止时间，比提高数字更重要。

**Q：2. 一直被限频就只能继续等吗？**

**A：** 应先找整体速率、并发和批量计数的原因，按服务建议退避并利用缓存。持续限频是调度问题，不能把无限排队或反复请求当作解决。

**Q：3. 如何知道是没有权限还是参数写错？**

**A：** 检查类型化异常及status_code：403指向功能授权，400指向输入校验。注意SDK同名异常与内置异常的差异，不靠猜测字符串分类。

**Q：4. 把timeout调大就算修复网络了吗？**

**A：** 没有。放宽时限只改变等待预算，仍需判断连接、服务端和业务错误。应按延迟与任务上限设置，而不是让失败长期隐藏。

##### 8. 小结

可靠性来自可解释的失败路径，而不是不断提高重试次数。先分清不能恢复与暂时失败，再把预算、日志和缓存连起来，才能在故障时保留真实状态。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-15_1500_A_csdn -->
#### CSDN

来源：Sheet2 第183行｜如何用五档盘口数据判断买卖盘力量？（委比/委差实战）

标题：五档盘口计算委比委差：限价核验与批量封板观察

摘要：完整计算可见挂单比值，并加入价格限制、数组长度和连续状态边界，避免把挂单量直接解释为成交或资金流。

正文：

**一句话回答：** 五档数据描述尚未成交的报价与挂单量。买卖量差可构造委差和委比；封板判断还要结合当日限价、买卖一档及时间，不能只见卖一量为零就认定涨停。

##### 1. 五档可见信息的范围

买一至买五是可见买价层级，卖一至卖五是对应卖价层级。它们是某个时点的挂单存量，不是成交量，更不是全部潜在意愿；撤单和隐藏委托都会使读数改变。

```python
from quantdash import QuantDash

qd = QuantDash()

depth = qd.depth.get("600519.SH")
print(f"标的: {depth['symbol']}  地区: {depth['region']}")
levels = min(5, len(depth["bid_prices"]), len(depth["bid_volumes"]),
             len(depth["ask_prices"]), len(depth["ask_volumes"]))
for i in range(levels):
    print(f"  买{i+1}: {depth['bid_prices'][i]:>10.2f} x {depth['bid_volumes'][i]:<6}"
          f" | 卖{i+1}: {depth['ask_prices'][i]:>10.2f} x {depth['ask_volumes'][i]}")
```

| 字段 | 内容 | 检查 |
| --- | --- | --- |
| bid_prices/bid_volumes | 可见买方档位价与量 | 同档下标对应 |
| ask_prices/ask_volumes | 可见卖方档位价与量 | 空档和数组长度 |
| symbol/region | 证券与市场 | 不混证券或交易制度 |
| timestamp | 观察时间 | 不与后续快照假定同步 |

示例依赖quantdash并读取QUANTDASH_API_KEY。不能不检查长度就认定所有时点都有5个有效档位，也应确认价格与量的单位，尤其跨市场时。

##### 2. 委差与委比的计算

```python
def order_book_strength(depth):
    bid = sum(depth["bid_volumes"])
    ask = sum(depth["ask_volumes"])
    weibi_diff = bid - ask                     # 委差
    weibi = (bid - ask) / (bid + ask) * 100 if (bid + ask) else None  # 无挂单时比例未定义
    return (round(weibi, 2) if weibi is not None else None), weibi_diff

depth = qd.depth.get("000001.SZ")
weibi, diff = order_book_strength(depth)
print(f"委比: {weibi}%  委差: {diff}")
```

委差用相同挂单单位相减，委比再除以双方总和，乘100后才是百分数。双方都为零时没有可解释的比例，示例修正为返回缺值，不以0误称买卖均衡。

| 教学分类 | 表示什么 | 不表示什么 |
| --- | --- | --- |
| 高于+50% | 可见五档买量相对较多 | 确定上涨或净买入 |
| -50%至+50% | 相对差异不大 | 未来价格平稳 |
| 低于-50% | 可见卖量相对较多 | 确定下跌 |

阈值是描述性分组，不是经过验证的买卖规则。挂单量与成交额单位不同，不能直接相除比较“封单比金额大”；若需金额尺度，要先用对应价格换算并说明时间窗口。

##### 3. 加入限价的当前封板检查

```python
def check_limit(symbol):
    depth = qd.depth.get(symbol)
    meta = qd.instruments.get(symbol)
    ext = meta.get("ext") or {}
    tick = ext.get("tick_size")
    if not tick or tick <= 0 or not all(depth.get(k) for k in
            ("bid_prices", "bid_volumes", "ask_prices", "ask_volumes")):
        return "数据不足", None
    lu, ld = ext.get("limit_up"), ext.get("limit_down")
    bp, bv = depth["bid_prices"][0], depth["bid_volumes"][0]
    ap, av = depth["ask_prices"][0], depth["ask_volumes"][0]
    if lu is not None and abs(bp - lu) < tick / 2 and bv > 0 and av == 0:
        return "当前涨停封板候选", bv
    if ld is not None and abs(ap - ld) < tick / 2 and av > 0 and bv == 0:
        return "当前跌停封板候选", av
    return "未确认封板", None

state, seal = check_limit("600519.SH")
print(f"状态: {state}  可见封单量: {seal}")
```

买一有量、卖一无量可以是候选状态，仍需验证买一确实位于有效涨停价；跌停则检查相反侧。缺报价、空数组和缺限价应返回数据不足，不能默认正常或封板。

比较采用元数据的tick_size定义容差，缺少它时不猜通用价格精度。有效限价也会因板块、上市阶段和当日制度不同而变化，固定±10%不能覆盖全部证券。代码只是当前观察的候选确认，不模拟买卖排队。

##### 4. 批量初筛与盘口复核

```python
import pandas as pd

# 1. 全 A 行情
quotes = qd.quotes.get(universes=["CN_Stock"], to_dataframe=True)

# 2. 标的元数据里的涨停价（SDK 自动分批）
insts = qd.instruments.batch(quotes["symbol"].tolist())
limit_up = {x["symbol"]: x["ext"]["limit_up"]
            for x in insts if x.get("ext", {}).get("limit_up") is not None}

# 3. 价格初筛：最新价 ≈ 涨停价
def near_limit(row):
    lu = limit_up.get(row["symbol"])
    return lu is not None and abs(row["last_price"] - lu) < 1e-3

candidates = quotes[quotes.apply(near_limit, axis=1)]

# 4. 盘口确认：结合限价、买一量与空卖一检查当前候选（SDK 自动分批）
depths = qd.depth.batch(candidates["symbol"].tolist())
meta_by_symbol = {x["symbol"]: x for x in insts}
def sealed_now(symbol, d):
    ext = meta_by_symbol.get(symbol, {}).get("ext") or {}
    tick, lu = ext.get("tick_size"), limit_up.get(symbol)
    if not tick or tick <= 0 or lu is None:
        return False
    if not all(d.get(k) for k in ("bid_prices", "bid_volumes", "ask_volumes")):
        return False
    return (abs(d["bid_prices"][0] - lu) < tick / 2
            and d["bid_volumes"][0] > 0 and d["ask_volumes"][0] == 0)
sealed = [s for s, d in depths.items() if sealed_now(s, d)]

print(f"涨停封板: {len(sealed)} 只")
print(candidates[candidates["symbol"].isin(sealed)][["symbol", "ext.name", "last_price"]])
```

批量先按当前快照与限价缩小范围，再查询盘口。最新价初筛和盘口来自不同请求，时间可能不同；结果只能说明这次观察中的状态，不能证明全天封死或之后不会撤单。

批量方法组织拆分不代表无频率或权限限制。先检查返回代码和请求代码是否一致，对缺失数据单列原因；当前市场池与盘口权限也要分别确认。要观察开板或挂单撤回，应连续记录状态变化，单帧无法还原两个采样点之间发生过什么。

##### 5. FAQ

**Q：1. 能用这段代码取得十档盘口吗？**

**A：** 不能由五档示例推导十档能力。材料围绕A股买卖各五档，当前深度、市场和权限须按实际接口确认。

**Q：2. 快照多久刷新一次？**

**A：** 材料曾有约3秒刷新描述，不能当作当前固定延迟或逐笔覆盖。应同时观察服务刷新、报价时间和传输延迟。

**Q：3. 为什么委比会突然反转？**

**A：** 挂单新增和撤回会迅速改变可见两侧总量，成交与价格也会变化。需连续观察，不从单次变化推断交易主体或意图。

**Q：4. 多证券盘口怎样组织查询？**

**A：** 可用depth.batch取得以symbol为键的结果，再逐项核对成功、空档和失败。仍需遵守权限和配额，不把自动分批当成全成功保证。

##### 6. 小结

委差、委比和封板状态需要明确挂单范围、单位与时间。先区分挂单与成交，再把限价和缺失处理加入检查，才能让盘口读数保持可解释。

##### 7. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第134行｜不装 TA-Lib，用 Python 从零计算 6 个常用股票技术指标（附完整代码）

标题：纯pandas计算六类技术指标：公式、初始化与完整批量代码

摘要：完整实现MA、MACD、RSI、布林带、ATR和成交量比率，补齐排序、零分母和字段读取，解释与软件不一致的真实原因。

正文：

**一句话回答：** MA、MACD、RSI、布林带、ATR和成交量比率可以用pandas的滚动与指数运算实现，不必为了这些公式额外调用TA-Lib。但一致的公式不等于所有软件默认参数都一致，数据顺序、初始化和预热窗口同样决定结果。

##### 1. 准备价格与成交量

TA-Lib的安装方式取决于平台、包版本和二进制分发情况，不能一概说每个系统都必须手动编译。这里选择纯pandas，是为了把公式与边界展开；实际仍依赖quantdash、pandas与numpy，并非“零依赖”。API Key由QUANTDASH_API_KEY读取。

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()

df = qd.klines.get("600519.SH", period="1d", count=200,
                    adjust="forward", to_dataframe=True)

df = df.sort_values("trade_date").reset_index(drop=True)
if len(df) < 60:
    raise ValueError("历史不足60根，不能比较完整MA60状态")
print(f"共 {len(df)} 根 K 线")
print(df[["close", "high", "low", "volume"]].tail(5))
```

先排序日期、检查非空与所需列，再进行滚动。200根是本次请求设置，不是所有指标都已达到相同收敛精度的保证；上市时间短、缺失或停牌也可能缩短有效样本。前复权有助减少机械除权跳变，但复权锚点和数据版本仍应保存。

##### 2. MA：窗口均值与交叉

MA_N(t)是包括当前bar的最近N个收盘的算术平均。下例计算5、10、20、60四个窗口，并观察最新状态是否依次排列；预热未满时均值为空，不应按假0值建立趋势。

```python
df["ma5"]= df["close"].rolling(5).mean()
df["ma10"] = df["close"].rolling(10).mean()
df["ma20"] = df["close"].rolling(20).mean()
df["ma60"] = df["close"].rolling(60).mean()

# 判断均线多头排列
latest = df.iloc[-1]
is_bullish = latest["ma5"] > latest["ma10"] > latest["ma20"] > latest["ma60"]
print(f"均线多头排列: {is_bullish}")
print(f"MA5={latest['ma5']:.2f}  MA10={latest['ma10']:.2f}  "
      f"MA20={latest['ma20']:.2f}  MA60={latest['ma60']:.2f}")
```

交叉需要同时比较当前与上一bar，不能仅看快线高于慢线就说今天刚发生金叉：

```python
df["golden_cross"]= (df["ma5"] > df["ma20"]) & (df["ma5"].shift(1) <= df["ma20"].shift(1))
df["death_cross"] = (df["ma5"] < df["ma20"]) & (df["ma5"].shift(1) >= df["ma20"].shift(1))

recent_golden = df[df["golden_cross"]].tail(3)
recent_death = df[df["death_cross"]].tail(3)
print(f"\n最近 3 次金叉: {recent_golden['trade_date'].tolist()}")
print(f"最近 3 次死叉: {recent_death['trade_date'].tolist()}")
```

日期字段采用trade_date，不依赖未确认的datetime列。材料中的状态与交叉分别保留：多头排列是某时点关系，金叉/死叉则是关系改变事件，二者不能交换。若用收盘生成交易信号，还需在之后可执行的时点成交，而不是把事件与收益同日倒置。

##### 3. MACD：递推均线与柱体倍数

定义EMA12和EMA26，DIF=EMA12-EMA26，DEA是DIF的9期EMA，柱体按本例采用2×(DIF-DEA)。这个倍数会随实现约定不同，比较时先统一。

```python
ema12 = df["close"].ewm(span=12, adjust=False).mean()
ema26 = df["close"].ewm(span=26, adjust=False).mean()

df["dif"] = ema12 - ema26
df["dea"] = df["dif"].ewm(span=9, adjust=False).mean()
df["macd"] = (df["dif"] - df["dea"]) * 2

latest = df.iloc[-1]
print(f"DIF={latest['dif']:.3f}  DEA={latest['dea']:.3f}  MACD={latest['macd']:.3f}")

# MACD 金叉：DIF 从下穿上 DEA
df["macd_golden"] = (df["dif"] > df["dea"]) & (df["dif"].shift(1) <= df["dea"].shift(1))
```

ewm(span=N, adjust=False)采用递推形式，但初始值默认取法未必与行情软件一样。不能由adjust=False就宣称“保证一致”；还要检查样本起点、种子和预热长度。DIF上穿DEA只是一个定义明确的事件，不附带收益保证。

##### 4. RSI：上涨与下跌幅的平滑比例

令U为正向价差、D为负向价差的绝对值，先平滑avgU、avgD，RSI=100×avgU/(avgU+avgD)，等价于100-100/(1+RS)。这里使用alpha=1/period的递推平滑，展示6期与14期。

```python
def calc_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    return rsi

df["rsi6"] = calc_rsi(df["close"], 6)
df["rsi14"] = calc_rsi(df["close"], 14)

latest = df.iloc[-1]
print(f"RSI6={latest['rsi6']:.1f}  RSI14={latest['rsi14']:.1f}")

if latest["rsi6"] > 80:
    print("RSI6 超买区域")
elif latest["rsi6"] < 20:
    print("RSI6 超卖区域")
else:
    print("RSI6 正常区域")
```

示例80/20分组只是描述RSI6位置，不是自动买卖建议。没有下跌而有上涨时，极限趋于100；涨跌均为零时比值无定义，pandas可能保留NaN，应先定义平坦段处理而不是当0。递推初值与常见先用SMA种子的Wilder实现也可能不同，不能在没有对账时宣称逐点相同。

##### 5. 布林带：均值、标准差与位置

中轨取MA20，上下轨分别为中轨加减2倍标准差。pandas默认rolling.std使用样本标准差ddof=1；若另一个软件用ddof=0，两者本就不同，比较之前必须写清这一参数。

```python
period = 20
df["boll_mid"] = df["close"].rolling(period).mean()
df["boll_std"] = df["close"].rolling(period).std()
df["boll_upper"] = df["boll_mid"] + 2 * df["boll_std"]
df["boll_lower"] = df["boll_mid"] - 2 * df["boll_std"]

latest = df.iloc[-1]
print(f"上轨={latest['boll_upper']:.2f}  "
      f"中轨={latest['boll_mid']:.2f}  "
      f"下轨={latest['boll_lower']:.2f}")
print(f"当前价={latest['close']:.2f}")

# 布林带宽度（衡量波动率）
df["boll_width"] = (df["boll_upper"] - df["boll_lower"]) / df["boll_mid"].where(df["boll_mid"] != 0)
print(f"布林带宽度={df['boll_width'].iloc[-1]:.4f}")

# 价格在布林带中的位置（0=下轨，1=上轨）
df["boll_pct"] = (df["close"] - df["boll_lower"]) / (df["boll_upper"] - df["boll_lower"]).where(lambda x: x != 0)
print(f"%B={df['boll_pct'].iloc[-1]:.2f}")
```

带宽=(上轨-下轨)/中轨，%B=(close-下轨)/(上轨-下轨)。%B不是概率，可以小于0或大于1，表示价格越出轨道；区间宽度为零时比例无定义。这里用新列的最新值直接读取，避免提前缓存latest行后再新增字段导致KeyError。

波动带扩张或收窄只描述该样本的价格离散程度，不证明下一步趋势方向。若数据含未完成bar，当前均值和标准差也会继续变化；回测中应保留形成信号的真实时间。

##### 6. ATR：真实波幅的平滑口径

TR取当日高低差、最高相对昨收绝对差、最低相对昨收绝对差三者最大值。ATR用于量化波幅，本例采用14期简单均值，不是所有平台默认的Wilder递推ATR。

```python
df["prev_close"]= df["close"].shift(1)
df["tr"] = pd.concat([
    df["high"] - df["low"],
    (df["high"] - df["prev_close"]).abs(),
    (df["low"] - df["prev_close"]).abs()
], axis=1).max(axis=1)

df["atr14"] = df["tr"].rolling(14).mean()

latest = df.iloc[-1]
print(f"ATR14={latest['atr14']:.2f}")
print(f"占股价比例={latest['atr14']/latest['close']*100:.2f}%")

# 用 ATR 设置止损
stop_loss = latest["close"] - 2 * latest["atr14"]
print(f"研究阈值（2倍ATR）: {stop_loss:.2f}")
```

close减2倍ATR在这里仅是研究阈值，不是适合任何个人或证券的止损建议。ATR单位与价格相同；除以close可以得到相对波幅，但价格须有效且非零。首行没有昨收时TR退化为可用高低差，应了解这一初始化约定。

##### 7. 成交量比率：先说明均量是否含当前

这里的量比为当前成交量除以包含当前bar的5期平均量；另存10期均量供对照。这与“当前量除以前5日均量”不同，后者必须把均量滞后，不应只改文字。

```python
df["vol_ma5"]= df["volume"].rolling(5).mean()
df["vol_ma10"] = df["volume"].rolling(10).mean()
df["vol_ratio"] = df["volume"] / df["vol_ma5"].where(df["vol_ma5"] > 0)

latest = df.iloc[-1]
print(f"今日量比（vs 5日均量）: {latest['vol_ratio']:.2f}")

if latest["vol_ratio"] > 3:
    print("极端放量")
elif latest["vol_ratio"] > 2:
    print("明显放量")
elif latest["vol_ratio"] > 1.5:
    print("温和放量")
elif latest["vol_ratio"] < 0.5:
    print("明显缩量")
else:
    print("量能正常")
```

3、2、1.5和0.5只是示例分类阈值。均量为零时不计算比率，盘中尚未完成的日成交量也不能直接当成完整日与过往整日比较。停复牌、股本变化及成交量单位都会影响观察，不由放量直接推断净资金方向。

##### 8. 完整整合函数

将同一套定义封装到一处，便于代码复用和逐列对账。函数显式排序、检查必要字段，并补齐布林带宽度/%B，让单项与整合结果对应：

```python
def calc_all_indicators(df):
    """传入含 OHLCV 的 DataFrame，返回附带所有指标的 DataFrame"""
    required = {"trade_date", "close", "high", "low", "volume"}
    if not required.issubset(df.columns):
        raise ValueError("指标输入缺字段")
    d = df.sort_values("trade_date").reset_index(drop=True).copy()

    # MA
    for n in [5, 10, 20, 60]:
        d[f"ma{n}"] = d["close"].rolling(n).mean()

    # MACD
    ema12 = d["close"].ewm(span=12, adjust=False).mean()
    ema26 = d["close"].ewm(span=26, adjust=False).mean()
    d["dif"] = ema12 - ema26
    d["dea"] = d["dif"].ewm(span=9, adjust=False).mean()
    d["macd"] = (d["dif"] - d["dea"]) * 2

    # RSI
    delta = d["close"].diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)
    for period in [6, 14]:
        ag = gain.ewm(alpha=1/period, adjust=False).mean()
        al = loss.ewm(alpha=1/period, adjust=False).mean()
        d[f"rsi{period}"] = 100 - 100 / (1 + ag / al)

    # 布林带
    d["boll_mid"] = d["close"].rolling(20).mean()
    std = d["close"].rolling(20).std()
    d["boll_upper"] = d["boll_mid"] + 2 * std
    d["boll_lower"] = d["boll_mid"] - 2 * std
    width = d["boll_upper"] - d["boll_lower"]
    d["boll_width"] = width / d["boll_mid"].where(d["boll_mid"] != 0)
    d["boll_pct"] = (d["close"] - d["boll_lower"]) / width.where(width != 0)

    # ATR
    prev_c = d["close"].shift(1)
    tr = pd.concat([
        d["high"] - d["low"],
        (d["high"] - prev_c).abs(),
        (d["low"] - prev_c).abs()
    ], axis=1).max(axis=1)
    d["atr14"] = tr.rolling(14).mean()

    # 量比
    d["vol_ratio"] = d["volume"] / d["volume"].rolling(5).mean().where(lambda x: x > 0)

    return d
```

调用时使用同一数据源、样本长度和复权设置；不要把之前别的窗口结果当作这次输出。

```python
df = qd.klines.get("600519.SH", period="1d", count=200,
                    adjust="forward", to_dataframe=True)
df = calc_all_indicators(df)

latest = df.iloc[-1]
print(f"MA5={latest['ma5']:.2f}  RSI14={latest['rsi14']:.1f}  "
      f"MACD={latest['macd']:.3f}  ATR={latest['atr14']:.2f}  "
      f"量比={latest['vol_ratio']:.2f}")
```

保留中间列便于定位差异：先看输入价格，再看EMA或TR，再看最终值。若只比较最终一行却不保留起点，无法判断是数据、初始化还是公式的不同。

##### 9. 多证券批量计算

```python
symbols = ["600519.SH", "000001.SZ", "300750.SZ",
           "601318.SH", "002594.SZ", "000858.SZ"]

dfs = qd.klines.batch(symbols, period="1d", count=200,
                       adjust="forward", to_dataframe=True)

summary = []
for sym, kdf in dfs.items():
    if len(kdf) < 60:
        print(f"{sym}: 历史不足60根，跳过完整状态比较")
        continue
    kdf = calc_all_indicators(kdf)
    latest = kdf.iloc[-1]
    summary.append({
        "代码": sym,
        "收盘价": round(latest["close"], 2),
        "RSI14": round(latest["rsi14"], 1),
        "MACD": round(latest["macd"], 3),
        "量比": round(latest["vol_ratio"], 2),
        "均线状态": "多头" if latest["ma5"] > latest["ma10"] > latest["ma20"] else "非多头",
    })

print(pd.DataFrame(summary).to_string(index=False))
```

batch按代码返回表格，空返回单独跳过并应记录原因。这里选择六只证券、200根日线作为教学规模，不声称几秒完成，也未执行新取数。字段缺失或历史不足时，不能用“非多头”替代“数据不可判定”；正式报告应保存缺项状态。

##### 10. 与行情软件不一致时的核对顺序

先对齐证券、复权方式、日期起止和当前bar是否完整；再检查EMA种子、RSI平滑、标准差ddof、ATR是SMA还是递推，以及MACD柱体是否乘2。增加历史长度通常能减轻部分初始化差异，却不能保证所有定义差异自动消失。

没有新运行记录时，不写“已经与某软件逐行一致”。有效核验应保存同一输入、参数和误差定义，分别比较预热段与稳定段；零方差、缺失和极端值也应纳入边界样本。

| 指标 | 本例核心定义 | 主要边界 |
| --- | --- | --- |
| MA | rolling均值 | 窗口长度与当前bar |
| MACD | 两EMA差与9期DEA | 递推种子、柱体倍数 |
| RSI | 涨跌分别平滑 | 平滑种子、无涨跌段 |
| 布林带 | MA20±2×样本标准差 | ddof、零带宽、%B可越界 |
| ATR | TR的14期简单均值 | 与Wilder口径不同 |
| 量比 | 当前量/含当前5期均量 | 零量、盘中不完整、停牌 |

##### 11. 小结

纯pandas可以完整表达六类指标，也把实现选择显露出来。指标计算正确、与别的软件同口径、交易策略有效是不同问题；先固定数据和公式，再讨论如何使用这些结果。

##### 12. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第183行｜如何用五档盘口数据判断买卖盘力量？（委比/委差实战）

标题：委比很高就能判断买盘强吗？把五档盘口的边界讲清楚

摘要：完整计算可见挂单比值，并加入价格限制、数组长度和连续状态边界，避免把挂单量直接解释为成交或资金流。

正文：

**一句话回答：** 盘口看见的是“现在有人挂着多少量”，而不是这些量已经成交。委比可以压缩五档两侧的差异，但解读封板、压力与后续价格时，还要把限价、时间和撤单风险放回去。

##### 1. 五档可见信息的范围

五档只是订单簿的一部分，而且是采样时刻的状态。某一侧量大，不等于全部市场都愿意买或卖；尚未成交的订单可以撤销，不能直接记作资金流入。

```python
from quantdash import QuantDash

qd = QuantDash()

depth = qd.depth.get("600519.SH")
print(f"标的: {depth['symbol']}  地区: {depth['region']}")
levels = min(5, len(depth["bid_prices"]), len(depth["bid_volumes"]),
             len(depth["ask_prices"]), len(depth["ask_volumes"]))
for i in range(levels):
    print(f"  买{i+1}: {depth['bid_prices'][i]:>10.2f} x {depth['bid_volumes'][i]:<6}"
          f" | 卖{i+1}: {depth['ask_prices'][i]:>10.2f} x {depth['ask_volumes'][i]}")
```

| 字段 | 内容 | 检查 |
| --- | --- | --- |
| bid_prices/bid_volumes | 可见买方档位价与量 | 同档下标对应 |
| ask_prices/ask_volumes | 可见卖方档位价与量 | 空档和数组长度 |
| symbol/region | 证券与市场 | 不混证券或交易制度 |
| timestamp | 观察时间 | 不与后续快照假定同步 |

客户端使用quantdash，凭据从环境读取。请求名里有“五档”不意味着每个时刻各数组都有5个有效元素；显示前先对齐下标、确认单位和缺失状态。

##### 2. 委差与委比的计算

```python
def order_book_strength(depth):
    bid = sum(depth["bid_volumes"])
    ask = sum(depth["ask_volumes"])
    weibi_diff = bid - ask                     # 委差
    weibi = (bid - ask) / (bid + ask) * 100 if (bid + ask) else None  # 无挂单时比例未定义
    return (round(weibi, 2) if weibi is not None else None), weibi_diff

depth = qd.depth.get("000001.SZ")
weibi, diff = order_book_strength(depth)
print(f"委比: {weibi}%  委差: {diff}")
```

先算可见买卖量之差，再对总量归一化，是委比的定义。没有任何有效挂单时比值无定义，保留None比填一个看似“多空平衡”的0更准确。

| 教学分类 | 表示什么 | 不表示什么 |
| --- | --- | --- |
| 高于+50% | 可见五档买量相对较多 | 确定上涨或净买入 |
| -50%至+50% | 相对差异不大 | 未来价格平稳 |
| 低于-50% | 可见卖量相对较多 | 确定下跌 |

这三个区间只是读数分类，未证明收益规律。若把封单与成交金额放在一起，先统一“股”和“元”的单位，再明确一个是此刻存量、一个是时段累计，不能直接当成同一数量比较。

##### 3. 加入限价的当前封板检查

```python
def check_limit(symbol):
    depth = qd.depth.get(symbol)
    meta = qd.instruments.get(symbol)
    ext = meta.get("ext") or {}
    tick = ext.get("tick_size")
    if not tick or tick <= 0 or not all(depth.get(k) for k in
            ("bid_prices", "bid_volumes", "ask_prices", "ask_volumes")):
        return "数据不足", None
    lu, ld = ext.get("limit_up"), ext.get("limit_down")
    bp, bv = depth["bid_prices"][0], depth["bid_volumes"][0]
    ap, av = depth["ask_prices"][0], depth["ask_volumes"][0]
    if lu is not None and abs(bp - lu) < tick / 2 and bv > 0 and av == 0:
        return "当前涨停封板候选", bv
    if ld is not None and abs(ap - ld) < tick / 2 and av > 0 and bv == 0:
        return "当前跌停封板候选", av
    return "未确认封板", None

state, seal = check_limit("600519.SH")
print(f"状态: {state}  可见封单量: {seal}")
```

卖一消失并不自动证明涨停，可能是无效或不完整盘口。需要拿到当日有效价格限制并比对买一或卖一；无法核验时，应明确数据不足，而不是给出确定交易状态。

价格核验依赖有效限价和最小变动单位，缺少就不下结论。交易制度随证券和日期不同，不能统一按上下10%猜算；即使确认此刻在限价，也仍不知道自己的订单是否能成交。

##### 4. 批量初筛与盘口复核

```python
import pandas as pd

# 1. 全 A 行情
quotes = qd.quotes.get(universes=["CN_Stock"], to_dataframe=True)

# 2. 标的元数据里的涨停价（SDK 自动分批）
insts = qd.instruments.batch(quotes["symbol"].tolist())
limit_up = {x["symbol"]: x["ext"]["limit_up"]
            for x in insts if x.get("ext", {}).get("limit_up") is not None}

# 3. 价格初筛：最新价 ≈ 涨停价
def near_limit(row):
    lu = limit_up.get(row["symbol"])
    return lu is not None and abs(row["last_price"] - lu) < 1e-3

candidates = quotes[quotes.apply(near_limit, axis=1)]

# 4. 盘口确认：结合限价、买一量与空卖一检查当前候选（SDK 自动分批）
depths = qd.depth.batch(candidates["symbol"].tolist())
meta_by_symbol = {x["symbol"]: x for x in insts}
def sealed_now(symbol, d):
    ext = meta_by_symbol.get(symbol, {}).get("ext") or {}
    tick, lu = ext.get("tick_size"), limit_up.get(symbol)
    if not tick or tick <= 0 or lu is None:
        return False
    if not all(d.get(k) for k in ("bid_prices", "bid_volumes", "ask_volumes")):
        return False
    return (abs(d["bid_prices"][0] - lu) < tick / 2
            and d["bid_volumes"][0] > 0 and d["ask_volumes"][0] == 0)
sealed = [s for s, d in depths.items() if sealed_now(s, d)]

print(f"涨停封板: {len(sealed)} 只")
print(candidates[candidates["symbol"].isin(sealed)][["symbol", "ext.name", "last_price"]])
```

扫描是两阶段观察：快照初筛，盘口确认。它们未必在同一毫秒取得，挂单变化可能发生在中间；即使结果显示封板，也不意味着能按该价格成交或封单不会马上撤销。

对账是批量调用之后必做的一步：没有返回的代码、空盘口和无权限不是同一种结果。若要识别撤单或开板，需要有带时间的连续记录，且仍可能错过采样之间的事件，自动分批不能补上这些信息。

##### 5. FAQ

**Q：1. 五档能代表完整订单簿吗？**

**A：** 不能。已展示的层级只是可见部分，更深委托、隐藏意愿和未来撤单不在同一个快照结论里；也不能据此断言有十档支持。

**Q：2. 材料说约3秒就代表当前延迟吗？**

**A：** 不代表。历史刷新说明和当前端到端延迟是不同证据，应核对实际版本、采样时点与服务语义，不能称为逐笔实时。

**Q：3. 买方挂单多为什么还会下降？**

**A：** 因为挂单未成交，可以撤回，也只覆盖部分深度。价格受实际成交和新订单影响，委比不是预测下一笔价格的充分条件。

**Q：4. batch返回是否等于所有代码都成功？**

**A：** 不等于。字典返回还需要按请求名单检查缺项、字段和时间，不完整时应报告原因，而不是只统计已有项。

##### 6. 小结

订单簿是随时会变化的观察，不是已经发生的交易承诺。把比值定义、无数据状态和当日价格限制说清楚，比把一个大封单直接解释成强弱结论更可靠。

##### 7. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-15_1300_B_csdn -->
#### CSDN

来源：Sheet2 第179行｜如何用 Python 做 A 股全市场扫描选股？（多条件筛选实战）

标题：Python全市场扫描：涨幅、金额、换手与均线组合筛选

摘要：保留快照、均线、量比、动量和存档全流程，修正涨停口径、20区间计算与空结果处理，调度仅为文章示例。

正文：

**一句话回答：** 先用全市场快照做粗筛，再对候选批量取复权历史，可把涨幅、金额、换手、均线和量比连成扫描流程。筛出的只是候选；数据时点、价格限制和历史回测必须另外校验。

##### 1. 当前全A快照与字段

市场池先确定今天能观察哪些证券，pandas再按预先写好的规则缩小范围。接口返回的数量随上市与退市变化，历史例子约5556只不是当前固定规模；也不能把今日池直接用作过去的股票池。

```python
from quantdash import QuantDash

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

df = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"A 股标的总数: {len(df)}")
print(df[["symbol", "last_price", "amount", "ext.name",
          "ext.change_pct", "ext.turnover_rate"]].head())
```

| 字段 | 含义 | 关键口径 |
| --- | --- | --- |
| last_price/prev_close | 最新价/昨收 | 缺失不填成合法零价 |
| amount | 成交额，元 | 盘中累计，保存取得时点 |
| ext.change_pct | 小数涨跌幅 | 0.02为2% |
| ext.turnover_rate | 小数换手率 | 0.0042为0.42% |
| ext.amplitude | 小数振幅 | 不是已乘100的显示数字 |
| ext.name | 简称 | 核对实际列名与展平形式 |

安装依赖quantdash和pandas，凭据从QUANTDASH_API_KEY读取。市场池权限与少量symbols指定查询分开核对，不能把403当成“今日没有股票”。

##### 2. 涨幅与金额筛选

```python
selected = df[
    (df["ext.change_pct"] > 0.02)
    & (df["ext.change_pct"] < 0.098)   # 示例涨幅上界，并非统一涨停线
    & (df["amount"] > 5e8)             # 成交额 > 5 亿
].sort_values("ext.change_pct", ascending=False)

print(f"符合条件: {len(selected)} 只")
print(selected[["symbol", "ext.name", "last_price", "ext.change_pct", "amount"]].head(20))
```

涨幅上下界2%与9.8%、成交额5亿元是教学阈值，不能把9.8%当成沪深京统一涨停线。不同板块、风险警示和上市阶段适用制度不同，判断当日能否交易需另查有效限价与实际状态。

| 教学资金情境 | 材料中的金额门槛示例 | 限制 |
| --- | --- | --- |
| 10万元以下 | 1亿元 | 不是可成交或容量保证 |
| 10万至100万元 | 3亿元 | 需结合价差与实际深度 |
| 100万元以上 | 5亿元及以上 | 不构成个体仓位建议 |

这些数字只说明可以改变过滤参数，不是按账户规模给出的通用交易规则。金额还随盘中时点累积，早盘与收盘直接用同阈值，样本定义也会不同。

##### 3. 换手活跃度过滤

```python
active = df[
    (df["ext.turnover_rate"] > 0.03)   # 换手率 > 3%
    & (df["ext.turnover_rate"] < 0.25) # 排除过度投机
    & (df["amount"] > 3e8)
]
print(f"活跃标的: {len(active)} 只")
```

换手率用小数表达，0.03才是3%。示例要求3%到25%，并配成交额3亿元；它描述相对活跃度，不证明有特定资金流入，更不能自动排除投机或流动性风险。

##### 4. 历史均线叠加

```python
import pandas as pd

# 先粗筛，控制批量规模
liquid = df[(df["amount"] > 5e8) & (df["ext.change_pct"] > 0)]
symbols = liquid["symbol"].tolist()[:300]

klines = qd.klines.batch(symbols, period="1d", count=80, adjust="forward",
                         to_dataframe=True, show_progress=True)

bullish = []
for sym, k in klines.items():
    k = k.sort_values("trade_date")
    if len(k) < 60:
        continue
    ma5  = k["close"].rolling(5).mean().iloc[-1]
    ma20 = k["close"].rolling(20).mean().iloc[-1]
    ma60 = k["close"].rolling(60).mean().iloc[-1]
    if ma5 > ma20 > ma60:                # 多头排列
        bullish.append({"symbol": sym, "name": k["name"].iloc[0],
                        "close": k["close"].iloc[-1]})

print(f"均线多头: {len(bullish)} 只")
```

先按快照缩小到最多300只，再取80根复权日线，计算5、20、60日均线。至少60根是均线窗口的基本要求；日期排序、缺失、证券名称字段与未完成日线都要检查。

批量方法组织分批和并发，实际max_workers、batch_size与频率应按版本和配额核对，不把历史默认100只、5线程写成永久保证。请求名单与返回名单不一致时，要保留缺项。

##### 5. 综合信号与空结果处理

```python
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
liquid = q[(q["amount"] > 5e8) & (q["ext.change_pct"] > 0) & (q["ext.change_pct"] < 0.098)]
symbols = liquid["symbol"].tolist()[:300]
klines = qd.klines.batch(symbols, period="1d", count=80, adjust="forward", to_dataframe=True)

rows = []
for sym, k in klines.items():
    k = k.sort_values("trade_date").reset_index(drop=True)
    if len(k) < 60:
        continue
    ma5, ma20, ma60 = (k["close"].rolling(n).mean().iloc[-1] for n in (5, 20, 60))
    mean_volume = k["volume"].iloc[-20:].mean()
    if pd.isna(mean_volume) or mean_volume <= 0:
        continue
    vol_ratio = k["volume"].iloc[-1] / mean_volume
    mom_20d = k["close"].iloc[-1] / k["close"].iloc[-21] - 1
    if ma5 > ma20 > ma60 and vol_ratio > 1.5 and mom_20d > 0.05:
        rows.append({"symbol": sym, "name": k["name"].iloc[0],
                     "vol_ratio": round(vol_ratio, 2), "mom_20d": round(mom_20d, 4)})

final = pd.DataFrame(rows, columns=["symbol", "name", "vol_ratio", "mom_20d"]).sort_values("mom_20d", ascending=False)
print(f"组合条件选出: {len(final)} 只")
print(final.to_string(index=False))
```

综合条件增加成交量倍数与20区间收益。20个收益区间要21个收盘，因此将起点修正为iloc[-21]；均量为最后20根、含当根，不能称为“此前20日均量”。分母为零的证券单独跳过，空结果也保留固定列结构。

##### 6. 结果存档与持续检验

```python
import json
from datetime import datetime

fname = f"scan_{datetime.now():%Y%m%d_%H%M}.json"
with open(fname, "w", encoding="utf-8") as f:
    json.dump(final.to_dict(orient="records"), f, ensure_ascii=False, indent=2)
```

```text
30 14 * * 1-5 cd /path/to/project && uv run python scan.py >> scan.log 2>&1
```

保存名单与取得时间，才方便以后核对同一批候选。历史评价还需要当时完整的输入、成交假设和未被选证券，不能只追踪成功个例。以下cron只作文本说明，没有在本次任务安装或运行；工作日也不等于交易日。

| 方案 | 应实际核验的能力 |
| --- | --- |
| AkShare/Ashare等工具 | 具体端点覆盖、字段变化、限制和重试 |
| Tushare | 所用接口、权限、频率及历史范围 |
| QuantDash示例 | 当前池、批量、字段与错误处理是否满足负载 |

不能由“免费”或“商业”标签直接给稳定性排名。扫描是策略输入，还需评估行业集中、风险警示、交易成本与样本外表现，不能将条件数量更多等同更安全。

##### 7. FAQ

**Q：1. 涨跌幅字段的0.02是什么意思？**

**A：** 它表示2%的小数形式，显示时才乘100。9.8%只是示例上限，不是适用于所有证券的涨停判定。

**Q：2. 全A证券数是固定的吗？**

**A：** 不固定。上市、退市、覆盖和取样时点都可能改变返回范围，记录当前实际值并保留异常缺项，不沿用历史数量。

**Q：3. 组合条件能自动避免高风险证券吗？**

**A：** 不能。流动性、ST等状态、行业暴露、基本面和可成交约束仍要独立评价，候选名单不构成买卖结论。

**Q：4. 市场池与少量证券查询权限一样吗？**

**A：** 不一定。用API Key核对相应功能权限、额度及当前说明；不承诺固定免费规模，也不以换参数绕过403。

##### 8. 小结

把快照粗筛、批量历史、综合条件与存档连成流程，再明确单位、时点与交易限制，候选才可复查。不要用一条9.8%条件代替沪深京全部涨停规则，也不要把扫描结果直接当策略收益。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第131行｜Python 获取 A 股实时行情：从安装到全市场 DataFrame

标题：Python实时行情接入：从环境变量到字段校验、缓存与异常分流

摘要：完整演示安装、单多证券、全市场查询和REST配置，修正把所有错误都重试的问题，不猜测服务域名或兼容版本。

正文：

**一句话回答：** 配置凭据后，用quotes.get读取指定证券或市场池，再检查返回字段、价格有效性和时间。实时看板还需要异常分类、缓存及更新时间展示，不能把一次DataFrame返回当成持续实时服务的证明。

##### 1. 安装与运行环境

```bash
pip install quantdash pandas
```

使用前核对当前包的Python兼容范围与依赖。材料中的Python3.9+和依赖清单属于当时版本信息，不能只替换品牌就认作当前安装契约。项目应记录实际环境、锁定经过验证的依赖，在升级前检查字段和错误行为。

##### 2. 凭据通过环境传递

Linux或macOS shell示例：

```bash
export QUANTDASH_API_KEY="your-api-key"
```

PowerShell的语法不同，以下仅作配置文本展示，不作为bash执行：

```text
$env:QUANTDASH_API_KEY="your-api-key"
```

```python
from quantdash import QuantDash

client = QuantDash()
```

your-api-key是需要由运行环境配置的示例值，不是真实密钥。不要将有效凭据放进Git、网页、截图或日志；报错时记录类型和状态，而不是打印客户端完整配置。

##### 3. 获取单只与多只行情

```python
quotes = client.quotes.get(
    symbols=["600519.SH", "000001.SZ", "601318.SH"],
    to_dataframe=True,
)
columns = ["symbol", "last_price", "prev_close", "volume", "ext.name", "ext.change_pct"]
missing = set(columns).difference(quotes.columns)
if missing:
    raise ValueError(f"响应缺少字段: {sorted(missing)}")
print(quotes[columns])
```

symbols保留交易所后缀，避免跨市场代码冲突。to_dataframe负责转换结构，不证明所有扩展列都一定存在；ext.name等名称取决于实际展平方式。查询成功仍需核对请求代码与返回代码，不把缺失证券静默删掉。

##### 4. 全A快照与必要字段

```python
quotes = client.quotes.get(universes="CN_Stock", to_dataframe=True)
required = {"symbol", "last_price", "volume"}
missing = required.difference(quotes.columns)
if missing:
    raise ValueError(f"响应缺少字段: {sorted(missing)}")
valid_quotes = quotes.dropna(subset=["last_price"]).copy()
print(f"收到 {len(valid_quotes)} 条有效行情")
```

CN_Stock是当前市场池，不是历史成分档案。接口403表示权限问题，不是合法空行情；少量symbols可查询，也不能据此推断有整个市场池权限。停牌、未开盘或价格缺失应另记状态，不能都补为0。

##### 5. 只为明确暂时失败设置重试

```python
from __future__ import annotations
import time
from typing import Any
import pandas as pd
from quantdash import (
    QuantDash, RateLimitError, InternalServerError,
    ConnectionError as QDConnectionError, TimeoutError as QDTimeoutError,
)

RETRYABLE = (RateLimitError, InternalServerError, QDConnectionError, QDTimeoutError)

def load_a_share_quotes(client: QuantDash, retries: int = 3) -> pd.DataFrame:
    if retries < 1:
        raise ValueError("尝试次数必须为正")
    last_error = None
    for attempt in range(retries):
        try:
            result: Any = client.quotes.get(universes="CN_Stock", to_dataframe=True)
            if not isinstance(result, pd.DataFrame) or result.empty:
                raise ValueError("行情响应为空或格式不正确")
            required = {"symbol", "last_price", "prev_close", "volume"}
            missing = required.difference(result.columns)
            if missing:
                raise ValueError(f"缺少字段: {sorted(missing)}")
            return result
        except RETRYABLE as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(2 ** attempt, 30))
    raise RuntimeError("暂时失败在预算内未恢复") from last_error

client = QuantDash()
df = load_a_share_quotes(client)
```

401、403、400和响应格式错误不进入上述白名单。429需要遵守服务端等待建议并降低整体速率，5xx与网络错误也只作有限重试；SDK内部若已重试，外层预算要合并计算。保留上一次缓存可以降级展示，但必须显式标注过期时间，不能伪装新行情。

##### 6. 安全计算涨跌幅

```python
import pandas as pd

mask = df["prev_close"].notna() & df["last_price"].notna() & df["prev_close"].gt(0)
df["change_pct_calculated"] = float("nan")
df.loc[mask, "change_pct_calculated"] = (
    df.loc[mask, "last_price"] / df.loc[mask, "prev_close"] - 1
)
df["change_pct_calculated"] = pd.to_numeric(df["change_pct_calculated"], errors="coerce")
```

这个值以小数表达，0.03才是3%。如果接口给出ext.change_pct，应核对它与所用prev_close的参考口径，尤其除权日，不能只因有差异就认定某个值错。缺失或零昨收不参与除法，排名也不要把无行情当成下跌100%。

##### 7. 刷新、缓存与观察时间

材料曾描述快照约3秒刷新，不等于今天每条证券有固定3秒时延，更不是逐笔数据。每100毫秒重复请求也不会自动提高上游信息频率。应按实际需求与配额设刷新节奏，多页面共享上游缓存，并保存fetched_at以及可用的数据时间戳。

上游失败时显示“数据暂不可用”和上次更新时间；保留经脱敏的响应样本帮助字段升级回归。请求成功率、内容新鲜度和价格质量是不同指标，不能只看HTTP200。盘前、集合竞价和跨日切换也需要独立定义。

##### 8. REST接入只使用已核验基址

材料给出Header鉴权方式，但不能把其他产品域名机械替换为猜测的QuantDash地址。QD_REST_BASE是此示例自定义配置，需从当前正式接入说明核验HTTPS基址，配置缺失就停止；不宣称它是SDK自带环境变量。

```bash
: "${QD_REST_BASE:?请配置已核验的REST HTTPS基址}"
: "${QUANTDASH_API_KEY:?请配置API Key}"
curl --fail-with-body --silent --show-error --get \
  -H "X-API-Key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbols=600519.SH,000001.SZ' \
  "${QD_REST_BASE%/}/v1/quotes"
```

不要把api_key放进公开URL。除鉴权外，还需核对当前路径、GET/POST规则、状态码和JSON结构。本文没有实际连通REST或执行行情查询，代码中的凭据也没有真实值。

##### 9. FAQ

**Q：1. 北交所可以使用怎样的代码格式？**

**A：** 材料中的A股范围包含沪深京，北交所代码以.BJ表示，例如430047.BJ这样的格式；具体证券代码、存续状态及当前覆盖仍须核对元数据。

**Q：2. ETF如何查询？**

**A：** 可使用已知ETF标准代码，或在权限允许时查询CN_ETF池。证券交易单位、市场规则和字段可用性不因使用同一方法而自动相同。

**Q：3. 实时快照等于逐笔成交吗？**

**A：** 不等于。固定节奏快照只展示采样状态，不能据此重建完整逐笔成交或委托流，也不构成低延迟交易保证。

**Q：4. 港股与美股怎样接入？**

**A：** 使用符合格式的.HK、.US代码或相应HK_Stock、US_Stock池，并核对市场权限、时区和币种。额度与费用以当前官方说明为准，不作套餐推荐。

##### 10. 小结

完整接入链路是凭据、指定证券、市场池、字段校验、错误分流、缓存与时间记录。统一DataFrame减少开发步骤，但真实数据质量和刷新保证仍需要独立观察。

##### 11. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第179行｜如何用 Python 做 A 股全市场扫描选股？（多条件筛选实战）

标题：把全A缩小成候选名单：一个Python扫描器解决了什么？

摘要：保留快照、均线、量比、动量和存档全流程，修正涨停口径、20区间计算与空结果处理，调度仅为文章示例。

正文：

**一句话回答：** 扫描器擅长回答“哪些证券满足已定义条件”，不负责回答“接下来一定买谁”。当前快照负责横截面，批量历史负责趋势，只有把时点与约束保留下来，候选名单才有研究意义。

##### 1. 当前全A快照与字段

名单是观察范围，不是交易承诺。先由当前市场池取得证券，再做条件筛选；过去出现过约5556只的记录不等于今天数量。回测还需重建历史范围，不能让今天的存续名单穿越到过去。

```python
from quantdash import QuantDash

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

df = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"A 股标的总数: {len(df)}")
print(df[["symbol", "last_price", "amount", "ext.name",
          "ext.change_pct", "ext.turnover_rate"]].head())
```

| 字段 | 含义 | 关键口径 |
| --- | --- | --- |
| last_price/prev_close | 最新价/昨收 | 缺失不填成合法零价 |
| amount | 成交额，元 | 盘中累计，保存取得时点 |
| ext.change_pct | 小数涨跌幅 | 0.02为2% |
| ext.turnover_rate | 小数换手率 | 0.0042为0.42% |
| ext.amplitude | 小数振幅 | 不是已乘100的显示数字 |
| ext.name | 简称 | 核对实际列名与展平形式 |

示例需要pandas、quantdash，Key由环境配置。能查询少量代码，不代表拥有整个市场池；权限失败应报告，而不是转成一个看似合法的空名单。

##### 2. 涨幅与金额筛选

```python
selected = df[
    (df["ext.change_pct"] > 0.02)
    & (df["ext.change_pct"] < 0.098)   # 示例涨幅上界，并非统一涨停线
    & (df["amount"] > 5e8)             # 成交额 > 5 亿
].sort_values("ext.change_pct", ascending=False)

print(f"符合条件: {len(selected)} 只")
print(selected[["symbol", "ext.name", "last_price", "ext.change_pct", "amount"]].head(20))
```

先看一个简单问题：涨幅落在2%到9.8%且交易金额超过5亿元，会留下哪些证券？这是固定涨幅带，不是对所有板块涨停制度的统一判断；可成交性还取决于当日价格限制、停牌和委托情况。

| 教学资金情境 | 材料中的金额门槛示例 | 限制 |
| --- | --- | --- |
| 10万元以下 | 1亿元 | 不是可成交或容量保证 |
| 10万至100万元 | 3亿元 | 需结合价差与实际深度 |
| 100万元以上 | 5亿元及以上 | 不构成个体仓位建议 |

表里的金额用来说明阈值选择，不提供适合某个人的资金安排。盘中成交额还在增长，同一门槛放在开盘后十分钟或接近收盘，会留下不同的候选总体。

##### 3. 换手活跃度过滤

```python
active = df[
    (df["ext.turnover_rate"] > 0.03)   # 换手率 > 3%
    & (df["ext.turnover_rate"] < 0.25) # 排除过度投机
    & (df["amount"] > 3e8)
]
print(f"活跃标的: {len(active)} 只")
```

热度和质量不是同义词。换手3%–25%搭配3亿元金额只是另一条候选规则，不能证明交易方向。尤其注意API中的0.03表示百分之三，不能拿3直接比较。

##### 4. 历史均线叠加

```python
import pandas as pd

# 先粗筛，控制批量规模
liquid = df[(df["amount"] > 5e8) & (df["ext.change_pct"] > 0)]
symbols = liquid["symbol"].tolist()[:300]

klines = qd.klines.batch(symbols, period="1d", count=80, adjust="forward",
                         to_dataframe=True, show_progress=True)

bullish = []
for sym, k in klines.items():
    k = k.sort_values("trade_date")
    if len(k) < 60:
        continue
    ma5  = k["close"].rolling(5).mean().iloc[-1]
    ma20 = k["close"].rolling(20).mean().iloc[-1]
    ma60 = k["close"].rolling(60).mean().iloc[-1]
    if ma5 > ma20 > ma60:                # 多头排列
        bullish.append({"symbol": sym, "name": k["name"].iloc[0],
                        "close": k["close"].iloc[-1]})

print(f"均线多头: {len(bullish)} 只")
```

快照更适合减少候选规模，趋势则要看一段价格历史。示例从最多300只取80根日线，按时间排序计算5/20/60日均线；历史不足、字段缺失与盘中未完成bar都可能使结论改变。

批量查询能组织工作，但不能替代成功名单对账。并发和每批数量应随实际配额配置；旧材料提到的100只与5线程不应被当成所有版本的固定契约。

##### 5. 综合信号与空结果处理

```python
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
liquid = q[(q["amount"] > 5e8) & (q["ext.change_pct"] > 0) & (q["ext.change_pct"] < 0.098)]
symbols = liquid["symbol"].tolist()[:300]
klines = qd.klines.batch(symbols, period="1d", count=80, adjust="forward", to_dataframe=True)

rows = []
for sym, k in klines.items():
    k = k.sort_values("trade_date").reset_index(drop=True)
    if len(k) < 60:
        continue
    ma5, ma20, ma60 = (k["close"].rolling(n).mean().iloc[-1] for n in (5, 20, 60))
    mean_volume = k["volume"].iloc[-20:].mean()
    if pd.isna(mean_volume) or mean_volume <= 0:
        continue
    vol_ratio = k["volume"].iloc[-1] / mean_volume
    mom_20d = k["close"].iloc[-1] / k["close"].iloc[-21] - 1
    if ma5 > ma20 > ma60 and vol_ratio > 1.5 and mom_20d > 0.05:
        rows.append({"symbol": sym, "name": k["name"].iloc[0],
                     "vol_ratio": round(vol_ratio, 2), "mom_20d": round(mom_20d, 4)})

final = pd.DataFrame(rows, columns=["symbol", "name", "vol_ratio", "mom_20d"]).sort_values("mom_20d", ascending=False)
print(f"组合条件选出: {len(final)} 只")
print(final.to_string(index=False))
```

最后同时要求均线、量比和动量成立。代码把20日动量的分母改为倒数第21个价格，并拒绝均量为零的记录。这里均量包含当前bar；若想比较前20日，必须另行滞后，不可只换一个名称。

##### 6. 结果存档与持续检验

```python
import json
from datetime import datetime

fname = f"scan_{datetime.now():%Y%m%d_%H%M}.json"
with open(fname, "w", encoding="utf-8") as f:
    json.dump(final.to_dict(orient="records"), f, ensure_ascii=False, indent=2)
```

```text
30 14 * * 1-5 cd /path/to/project && uv run python scan.py >> scan.log 2>&1
```

结果保存之后才能讨论复盘，但只保存入选名单不足以做无偏回测。还应留下输入版本和全体候选。后面的cron仅展示调度语法；周一到周五含有假期，更新程序还需判断交易日，本次没有创建任何任务。

| 方案 | 应实际核验的能力 |
| --- | --- |
| AkShare/Ashare等工具 | 具体端点覆盖、字段变化、限制和重试 |
| Tushare | 所用接口、权限、频率及历史范围 |
| QuantDash示例 | 当前池、批量、字段与错误处理是否满足负载 |

工具名称并不能证明稳定性，具体端点与工作流才是比较对象。候选生成之后，还要另看行业和交易风险；堆叠更多条件可能减少名单，却不会自动降低未来亏损。

##### 7. FAQ

**Q：1. 为什么涨幅条件不用2而是0.02？**

**A：** 接口把百分之二存成小数0.02；若误拿2比较就改变了门槛。固定上界9.8%也不能取代当日限价核验。

**Q：2. 接口是否永远返回5556只？**

**A：** 不会。那个数字是旧样例观察，实际名单会变化。应记录本次范围，并区分无权限、响应异常和真实空结果。

**Q：3. 筛选后就可以省略其他研究吗？**

**A：** 不能。程序只缩小范围，风险状态、行业集中、费用、成交限制和历史检验仍是另外的问题，不因条件变多就保证结果优良。

**Q：4. 没有市场池权限时应如何理解错误？**

**A：** 403表示当前调用条件或权限不满足，应保存缺项并核对官方当前范围。可用少量指定代码作获授权范围内的研究，但不能把它说成全市场覆盖。

##### 8. 小结

好的扫描器会把规则说清楚，也把自己没有解决的问题留出来。先保证数据与时点一致，再检验候选的后续表现，程序化筛选才不会变成批量追逐热点。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-15_1500_B_csdn -->
#### CSDN

来源：Sheet2 第184行｜如何用 Python 按市值 / 流通市值筛选股票？（小市值策略数据准备）

标题：Python市值截面计算：股本合并、分层与候选过滤

摘要：五段完整代码保留元数据、全市场、分层和等权表示，修正NaN误归小盘与空候选除零，强调历史时点。

正文：

**一句话回答：** 总市值用价格乘总股本，流通市值用价格乘流通股本。先统一单位和时点，再按代码合并当前快照与元数据，才能做可检查的分层和候选筛选。

##### 1. 总规模和流通规模的研究问题

市值既随价格变，也会因股本变化而改变。按总规模和按流通规模研究的是不同问题，不能只因两个值名称相近就互换。小规模特征本身不保证收益，还可能伴随流动性、拥挤和退市风险。

##### 2. 单证券股本与字段

```python
from quantdash import QuantDash

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

inst = qd.instruments.get("600519.SH")
ext = inst["ext"]
print(ext["total_shares"], ext["float_shares"], ext["listing_date"])
# 1250081601.0  1250081601.0  2001-08-27
```

元数据中的股本单位是股，乘以人民币价格得到元，再除1e8才是亿元。行情与元数据分两次取得，应记录各自时点及覆盖，不能把今天股本直接应用于过去价格来重建历史因子。

| 字段 | 定义 | 使用边界 |
| --- | --- | --- |
| total_shares | 总股本，股 | 总市值口径 |
| float_shares | 流通股本，股 | 流通规模口径 |
| tick_size | 最小价格单位 | 不是市值单位 |
| limit_up/limit_down | 当日适用限价 | 不能当永久不变属性 |
| listing_date | 上市日期 | 次新与历史范围校验 |

示例输出中的股数及2001-08-27是历史字段格式记录，不是本文重新查询的当前股本。依赖quantdash、pandas，凭据由QUANTDASH_API_KEY读取。

##### 3. 当前全市场合并计算

```python
import pandas as pd

# 1. 全 A 实时价
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)[["symbol", "last_price", "ext.name"]]

# 2. 批量股本（SDK 自动分批，默认每批 200）
insts = qd.instruments.batch(q["symbol"].tolist(), show_progress=True)
shares = pd.DataFrame([
    {"symbol": i["symbol"],
     "total_shares": i.get("ext", {}).get("total_shares"),
     "float_shares": i.get("ext", {}).get("float_shares")}
    for i in insts
])

# 3. 合并并计算市值（单位：亿元）
m = q.merge(shares, on="symbol", how="inner", validate="one_to_one").dropna(subset=["total_shares"])
m = m[(m["last_price"] > 0) & (m["total_shares"] > 0)].copy()
m["total_mktcap"] = m["last_price"] * m["total_shares"] / 1e8
m["float_mktcap"] = m["last_price"] * m["float_shares"] / 1e8

print(m[["symbol", "ext.name", "last_price", "total_mktcap", "float_mktcap"]].head())
```

内连接只留下双方都有的代码，不证明查询全量成功；被丢弃的对象应有缺项记录。代码检查合并唯一性，对价格与总股本作有效性过滤；流通股本若缺失，不用总股本冒充。

市值为0可能来自错误报价或无效股本，不能让它进入“小市值”排序。盘中last_price也有更新时间与市场状态，缺失、停牌和未开盘记录需要明确处理。不同数据源可比较时，还应核对自由流通与流通股本的具体定义。

##### 4. 分层函数与未知值

```python
def tier(cap):
    if pd.isna(cap):
        return "数据不足"
    if cap >= 1000:   # ≥ 1000 亿
        return "大盘"
    if cap >= 100:    # 100~1000 亿
        return "中盘"
    return "小盘"      # < 100 亿

m["tier"] = m["float_mktcap"].apply(tier)
print(m["tier"].value_counts())
```

1000亿、100亿是示例分层边界，不是通用大中小盘标准。缺失值要标成数据不足，不能因比较都为False就默认落入小盘。

##### 5. 候选过滤与流动性

```python
# 结合成交额（需在 quotes 里保留 amount 字段）
q2 = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
q2 = q2.merge(shares, on="symbol", how="inner", validate="one_to_one").dropna(subset=["float_shares"])
q2["float_mktcap"] = q2["last_price"] * q2["float_shares"] / 1e8

small = q2[
    (q2["float_mktcap"] >= 20)          # 流通市值 ≥ 20 亿，避免过度微盘
    & (q2["float_mktcap"] <= 50)        # ≤ 50 亿，聚焦小盘
    & (q2["amount"] > 1e8)              # 流动性
    & (~q2["ext.name"].str.contains("ST", na=False))  # 剔除 ST
].sort_values("float_mktcap")

print(f"小市值候选: {len(small)} 只")
print(small[["symbol", "ext.name", "last_price", "float_mktcap", "amount"]].head(20))
```

20亿到50亿元、成交额超过1亿元和名称不含ST，只是一组教学筛选。名称是风险状态的近似，不覆盖所有风险警示；上市时长过滤也没有在这段直接实现，若需要，应把listing_date加入元数据并按当前日期检查。

当前池只覆盖现在仍在市的证券，不能用它直接评价过去的小市值策略；历史股本、历史ST状态、退市缺失和成交限制都可能影响结果。价格前复权也不能补齐这些横截面缺口。

##### 6. 等权表示候选

```python
topN = small.head(20).copy()
topN["weight"] = 1 / len(topN) if len(topN) else float("nan")
print(topN[["symbol", "ext.name", "float_mktcap", "weight"]].to_string(index=False))
```

等权只是把候选的形式权重相加为1，并没有考虑波动、容量或实际持仓。若没有候选，不进行1/0除法；实际少于20只时也不能假装已经有20只。

定期扫描与再平衡是另一个有交易含义的流程，需独立定义何时取得信息、何时成交、如何处理买不到与卖不出。这里没有模拟订单、重新平衡账户或给出组合收益。

| 接入方式 | 股本与市值需核对什么 |
| --- | --- |
| 聚合工具 | 每个端点字段、单位与更新日期 |
| Tushare等接口 | 所用基础属性、权限和时点 |
| QuantDash示例 | instruments.ext映射与快照价格时间 |

比较的是具体字段合同与成功覆盖，不以免费或商业标签推断稳定性；批量自动分组也仍受实际配额和返回缺项影响。

##### 7. FAQ

**Q：1. 股本字段的单位怎样换成亿元？**

**A：** 材料定义为股，乘以人民币价格得到元，再除1e8得到亿元。跨币种时还需确认汇率与计价，不混淆展示单位。

**Q：2. 总市值和流通市值应怎样选择？**

**A：** 研究公司总体规模用总股本口径，流通规模与交易相关特征可用流通股本。二者回答的问题不同，应在规则中写清。

**Q：3. 多久重新计算当前市值？**

**A：** 按策略实际观察时点用价格和有效股本重算。股本相对价格变化少但也会更新，历史市值不能当成当前值。

**Q：4. 全市场股本与价格查询有何权限前提？**

**A：** 需要API Key及相应市场池、批量元数据和行情权限。当前额度与费用查看官方说明，不承诺固定免费规模。

##### 8. 小结

价格、股本、代码和时间共同定义一份市值截面。先排除未知被误归类，再区分筛选、分层和实际交易，候选结果才不会被过度解释。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第135行｜周末花 10 分钟，用 Python 自动复盘上周 A 股行情

标题：Python周度行情报告：日历周、ETF代理与自选样本复核

摘要：保留市场概览、代码组样本、自选、四类事件和Markdown报告，修正五根等于一周、历史时点与重复取数的混淆。

正文：

**一句话回答：** 周度数据报告应先固定目标周，再分别计算市场代理、自选样本和已定义事件，最后输出带口径与缺项的Markdown。最近5根不一定是一周，当前活跃样本也不等于历史板块指数；自动化应让这些差异更可见。

##### 1. 一份周报告具体回答什么

报告分四部分：市场方向与量能、代码组样本差异、自选证券表现、以及明确规则触发的事件。它帮助记录可重复观察，不直接给出下周买卖决定，也不承诺十分钟或十秒完成。

依赖quantdash、pandas和numpy，凭据从QUANTDASH_API_KEY读取。下面代码按章节顺序组合为一个脚本；本篇没有运行行情查询、生成实际报告、创建cron或发送消息。

##### 2. 固定已结束的观察周，再计算市场代理

周末运行时取刚结束交易阶段所在自然周，工作日运行则取上一周。日期范围以周一至周日表示，实际有几根交易bar由数据决定；假期不强行补成5根。若接口历史范围不足，应标注缺失而非继续使用最近几根假装完整。

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
from datetime import date, timedelta, datetime, timezone
from zoneinfo import ZoneInfo

qd = QuantDash()

def completed_week_bounds(today=None):
    today = today or datetime.now(ZoneInfo("Asia/Shanghai")).date()
    monday = today - timedelta(days=today.weekday())
    if today.weekday() < 5:
        monday -= timedelta(days=7)
    return monday, monday + timedelta(days=6)

week_start, week_end = completed_week_bounds()

def clean_history(frame):
    d = frame.sort_values("trade_date").reset_index(drop=True).copy()
    td = pd.to_datetime(d["trade_date"]).dt.date
    return d.loc[td <= week_end].reset_index(drop=True)

def select_week(frame, offset=0):
    lo = week_start - timedelta(days=7 * offset)
    hi = week_end - timedelta(days=7 * offset)
    td = pd.to_datetime(frame["trade_date"]).dt.date
    return frame.loc[(td >= lo) & (td <= hi)].copy()


# 主要指数 ETF（用 ETF 代替指数，能拿到成交额）
indices = {
    "沪深300ETF": "510300.SH",
    "中证500ETF": "510500.SH",
    "创业板ETF": "159915.SZ",
    "科创50ETF": "588000.SH",
}

print("=" * 60)
print(f"  A 股周复盘报告 | {date.today()}")
print("=" * 60)

print("\n📊 主要指数周度表现")
print("-" * 50)

market_summary = []
for name, symbol in indices.items():
    df = qd.klines.get(symbol, period="1d", count=80,
                        adjust="forward", to_dataframe=True)
    df = clean_history(df)
    if df.empty:
        continue

    # 取最近 5 个交易日（一周）
    week = select_week(df)
    if week.empty:
        continue
    prev_week = select_week(df, offset=1)

    week_open = week["open"].iloc[0]
    week_close = week["close"].iloc[-1]
    week_high = week["high"].max()
    week_low = week["low"].min()
    week_ret = (week_close - week_open) / week_open
    week_amount = week["amount"].sum()
    prev_amount = prev_week["amount"].sum() if not prev_week.empty else np.nan

    amount_change = (week_amount - prev_amount) / prev_amount if prev_amount > 0 else np.nan

    market_summary.append({"name": name, "symbol": symbol, "return": week_ret,
                           "high": week_high, "low": week_low,
                           "amount_change": amount_change, "bars": len(week)})
    print(f"  {name:<6}  周内开收: {week_ret*100:>+6.2f}%  "
          f"最高: {week_high:.3f}  最低: {week_low:.3f}  "
          f"成交额变化: {amount_change*100:>+5.1f}%")
```

代码以四只ETF代理观察相关指数方向，ETF并不是指数本身，还含跟踪误差、费用与交易特性。周内幅度定义为目标周首根开盘到末根收盘，不等于常见的上周末收盘到本周末收盘收益；打印和报表均应标明基准。

成交额变化比较目标周与前一个自然周的有效bar总额，若前周没有样本或金额为零，结果保留缺值，不填0伪装“无变化”。假期交易天数不同也会影响总额，可另外报告日均量，但不能悄悄更换指标。

clean_history明确剔除目标周之后的日线，让后面的均线与事件不使用未来的价格。count=80仅是取数设置，不保证极端长假或缺失时一定覆盖目标范围；正式使用应验证起止日期和预期交易日。

##### 3. 代码组的当前活跃样本，不当成正式板块指数

```python
# 当前快照选取活跃样本，再查询目标周历史
all_quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
all_quotes["ext.change_pct"] = all_quotes["ext.change_pct"].astype(float)
all_quotes["amount"] = all_quotes["amount"].astype(float)
all_quotes["last_price"] = all_quotes["last_price"].astype(float)

# 用代码前缀做简易分板块
def get_board(symbol):
    code = symbol.split(".")[0]
    if symbol.endswith(".BJ"):
        return "北交所"
    if code.startswith("688"):
        return "科创板"
    elif code.startswith("300") or code.startswith("301"):
        return "创业板"
    elif code.startswith("002"):
        return "深主板"
    elif code.startswith(("600", "601", "603", "605")):
        return "沪主板"
    elif code.startswith(("000", "001")):
        return "深主板"
    return "其他"

all_quotes["board"] = all_quotes["symbol"].apply(get_board)

# 从每个板块抽取前 20 只（按成交额），批量拉周 K 线看周涨幅
board_symbols = {}
for board in ["沪主板", "深主板", "创业板", "科创板", "北交所"]:
    bdf = all_quotes[all_quotes["board"] == board]
    top = bdf.nlargest(20, "amount")["symbol"].tolist()
    board_symbols[board] = top

all_syms = []
for syms in board_symbols.values():
    all_syms.extend(syms)

dfs = qd.klines.batch(sorted(set(all_syms)), period="1d", count=80,
                       adjust="forward", to_dataframe=True, show_progress=True)

print("\n📈 板块周度表现（按当前活跃样本均值）")
print("-" * 50)

board_results = {}
board_counts = {}
for board, syms in board_symbols.items():
    rets = []
    for s in syms:
        if s in dfs and len(dfs[s]) >= 2:
            kdf = clean_history(dfs[s])
            week = select_week(kdf)
            if week.empty:
                continue
            week_ret = (week["close"].iloc[-1] - week["open"].iloc[0]) / week["open"].iloc[0]
            rets.append(week_ret)

    avg_ret = np.mean(rets) if rets else np.nan
    board_counts[board] = len(rets)
    board_results[board] = avg_ret

for board, ret in sorted(board_results.items(), key=lambda x: x[1], reverse=True):
    if pd.isna(ret):
        print(f"  {board}: 数据不足")
        continue
    bar = "█" * int(max(0, ret * 200))
    neg_bar = "░" * int(max(0, -ret * 200))
    print(f"  {board:<6}  {ret*100:>+6.2f}%  {bar}{neg_bar}")
```

当前快照按成交额挑每组最多20只，再计算这些对象在目标周的均值。这有明确的当前样本选择条件：若目标周之后的活跃度改变，候选也可能变化。因此它是复盘样本，不是无前视的历史板块回测，也不代表全部行业成分。

代码前缀分组只是粗略市场板块归类，002不再单列为一个仍独立存在的“中小板”，并补充.BJ分组；正式分类应优先采用带时间的元数据。它不是行业分类、也不能称为“龙头”资格认证。

这里修正涨跌幅字段为ext.change_pct，并将无成功样本的均值保留NaN。条形图只作观察幅度的文字展示，不能让空组自动显示成0收益。请求证券、成功证券和缺项数量需要一起保留。

##### 4. 自选列表的周内表现

```python
# 教学自选证券清单
my_watchlist = [
    ("600519.SH", "贵州茅台"),
    ("000001.SZ", "平安银行"),
    ("300750.SZ", "宁德时代"),
    ("601318.SH", "中国平安"),
    ("002594.SZ", "比亚迪"),
    ("000858.SZ", "五粮液"),
    ("600036.SH", "招商银行"),
    ("601012.SH", "隆基绿能"),
]

symbols = [s for s, _ in my_watchlist]
name_map = {s: n for s, n in my_watchlist}

# 批量拉最近 25 天数据（4 周 + 余量）
dfs = qd.klines.batch(symbols, period="1d", count=80,
                       adjust="forward", to_dataframe=True)

print("\n📋 自选股周度表现")
print("-" * 60)

watchlist_summary = []
for symbol in symbols:
    if symbol not in dfs or len(dfs[symbol]) < 5:
        continue

    kdf = clean_history(dfs[symbol])
    week = select_week(kdf)
    if week.empty:
        continue
    name = name_map.get(symbol, symbol)

    week_ret = (week["close"].iloc[-1] - week["open"].iloc[0]) / week["open"].iloc[0]
    week_high = week["high"].max()
    week_low = week["low"].min()
    week_vol_avg = week["volume"].mean()

    # 对比上周量能
    prev_week = select_week(kdf, offset=1)
    vol_change = ""
    if not prev_week.empty:
        prev_vol_avg = prev_week["volume"].mean()
        if prev_vol_avg > 0:
            vc = (week_vol_avg - prev_vol_avg) / prev_vol_avg
            vol_change = f"{vc*100:>+5.0f}%"

    # MA20 位置
    if len(kdf) >= 20:
        ma20 = kdf["close"].rolling(20).mean().iloc[-1]
        above_ma20 = "✅" if week["close"].iloc[-1] > ma20 else "❌"
    else:
        above_ma20 = "—"

    watchlist_summary.append({
        "symbol": symbol, "name": name,
        "week_ret": week_ret, "above_ma20": above_ma20,
        "vol_change": vol_change,
    })

    print(f"  {name:<6} {symbol}  "
          f"周内开收: {week_ret*100:>+6.2f}%  "
          f"站上MA20: {above_ma20}  "
          f"量能变化: {vol_change}")
```

自选名单仅是八只证券的教学样本，不描述作者持仓，也不提供投资推荐。每个对象先截到目标周末，再从目标周取开收、最高最低、均量与MA20位置；不足20根时不判断均线，使用“—”表达数据不足。

周量能变化与前一个自然周日均量比较，和市场代理部分的成交额总量不是同一个指标。价格幅度、金额变化和成交股数变化分开命名，不因为都叫“周表现”就直接放在同一量纲排名。

##### 5. 四类规则事件只描述已定义条件

```python
print("\n🔔 关键信号")
print("-" * 60)

signals = []

for symbol in symbols:
    if symbol not in dfs or len(dfs[symbol]) < 20:
        continue

    kdf = clean_history(dfs[symbol])
    name = name_map.get(symbol, symbol)
    close = kdf["close"].values
    volume = kdf["volume"].values
    high = kdf["high"].values

    # 信号 1：目标周末收盘突破此前20根日线高点
    high_20 = high[-21:-1].max() if len(high) >= 21 else np.nan
    if close[-1] > high_20:
        signals.append(f"  🔺 {name}({symbol}) 突破 20 日新高")

    # 信号 2：MA5 金叉 MA20（本周发生）
    ma5_arr = pd.Series(close).rolling(5).mean().values
    ma20_arr = pd.Series(close).rolling(20).mean().values
    for i in range(1, len(kdf)):
        day = pd.Timestamp(kdf.loc[i, "trade_date"]).date()
        if not week_start <= day <= week_end:
            continue
        if ma5_arr[i-1] <= ma20_arr[i-1] and ma5_arr[i] > ma20_arr[i]:
            signals.append(f"  {name}({symbol}) {day} MA5金叉MA20")
        elif ma5_arr[i-1] >= ma20_arr[i-1] and ma5_arr[i] < ma20_arr[i]:
            signals.append(f"  {name}({symbol}) {day} MA5死叉MA20")

    # 信号 3：周成交量异常放大
    td = pd.to_datetime(kdf["trade_date"]).dt.date
    prior = kdf[(td >= week_start - timedelta(days=14)) & (td < week_start)]
    week = select_week(kdf)
    if not prior.empty and not week.empty:
        avg_vol_prev = prior["volume"].mean()
        avg_vol_week = week["volume"].mean()
        if avg_vol_prev > 0 and avg_vol_week > avg_vol_prev * 2:
            signals.append(f"  {name}({symbol}) 目标周均量为此前两周有效bar均量的"
                           f"{avg_vol_week / avg_vol_prev:.1f}倍")

    # 信号 4：连续下跌后止稳
    if len(close) >= 8:
        prev_5 = [close[i] < close[i-1] for i in range(-6, -1)]
        if sum(prev_5) >= 4 and close[-1] > close[-2]:
            signals.append(f"  🔄 {name}({symbol}) 连续收低后末日回升")

if signals:
    for s in signals:
        print(s)
else:
    print("  本周自选股无特殊信号")
```

第一类用目标周末收盘比较之前20根日线最高价，少于21根不退化成较短窗口。第二类遍历目标周实际日期，记录MA5与MA20发生的交叉，不把固定最后5个bar当作完整自然周。

第三类比较目标周日均量与之前两自然周有效bar均量，假期和缺失需另外解释。第四类仅表示最近5个日变化中至少4次收低后末日回升；日线无法证明“尾盘止稳”或未来反转，因此不使用这些更强结论。

这些事件不是四套已经验证有效的策略。若将条件用于交易，还要定义信号形成时点、下一可执行成交、停牌涨跌停、费用与历史成分；报告存在一条信号，不意味着可以成交或获得收益。

##### 6. 输出时复用同一批数据

```python
def generate_weekly_report():
    """复用已取得的目标周样本，生成Markdown；不在输出时重新取数。"""
    lines = [f"# A股数据周观察 | {week_start} 至 {week_end}",
             f"生成时间UTC：{datetime.now(timezone.utc).isoformat()}",
             "价格幅度口径为目标周首个有效bar开盘至最后有效bar收盘。",
             "## 主要ETF代理", "| 对象 | 有效bar | 开收幅度 | 最高 | 最低 | 成交额变化 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for item in market_summary:
        amount = (f"{item['amount_change']:+.1%}"
                  if pd.notna(item["amount_change"]) else "数据不足")
        lines.append(f"| {item['name']} | {item['bars']} | {item['return']:+.2%} | "
                     f"{item['high']:.3f} | {item['low']:.3f} | {amount} |")
    lines += ["## 当前活跃样本的目标周表现", "| 代码组 | 成功样本 | 平均开收幅度 |",
              "| --- | --- | --- |"]
    for board, ret in board_results.items():
        value = f"{ret:+.2%}" if pd.notna(ret) else "数据不足"
        lines.append(f"| {board} | {board_counts[board]} | {value} |")
    lines += ["## 自选样本", "| 名称 | 代码 | 开收幅度 | MA20位置 | 均量变化 |",
              "| --- | --- | --- | --- | --- |"]
    for item in watchlist_summary:
        lines.append(f"| {item['name']} | {item['symbol']} | {item['week_ret']:+.2%} | "
                     f"{item['above_ma20']} | {item['vol_change']} |")
    lines.append("## 条件事件")
    lines.extend(f"- {item.strip()}" for item in signals)
    if not signals:
        lines.append("未发现已定义事件；不等于没有风险。")
    report = "\n".join(lines)
    filename = f"weekly_review_{week_end:%Y%m%d}.md"
    with open(filename, "w", encoding="utf-8") as file:
        file.write(report)
    print(f"报告已保存到 {filename}")
    return report

report = generate_weekly_report()
```

报告包含ETF代理、代码组样本、自选与事件四个模块，不只在终端打印板块结果却在文件里遗漏。生成函数复用前面已取数据，避免输出阶段再次请求导致同一报告前后使用不同快照。文件日期采用目标周末，而不是随意用运行日作为观察区间。

仍应保存实际数据取得时点、输入版本和失败名单；文件生成时间不是所有行情的事件时间。正式报告可另存原始表与校验摘要，以便以后分清是指标修改、名单变化还是上游数据被更正。

##### 7. 调度表达式仅作示例

```text
0 10 * * 6 cd /your/path && uv run python weekly_review.py
```

这是周六10点的传统cron文本，需要服务器时区、环境和依赖条件配合。它不是本次任务实际安装的日程，也没有建立推送。若扩展到外部消息，应由使用者另行授权并定义错误、重复发送和凭据管理规则。

交易周取样、行情入库延迟、节假日及半日交易，不会被“每周六运行”自动解决。脚本应明确数据不足时停止还是带缺项生成，不能把失败轮次当成一份完整周报。

##### 8. 手工与自动观察的分工

| 维度 | 人工观察 | 程序报告 | 仍需保留的检查 |
| --- | --- | --- | --- |
| 耗时 | 随样本与问题变化 | 随请求与计算变化 | 不宣称固定加速倍数 |
| 覆盖 | 可深入个别对象 | 执行固定名单和规则 | 名单不是全市场无偏样本 |
| 一致性 | 依赖记录纪律 | 同版本可重复 | 参数变化需留版本 |
| 积累 | 需要主动归档 | 可保存Markdown和原始表 | 不能只留最终结论 |
| 选择偏差 | 可能受主观影响 | 同样含设计与样本偏差 | 人工复核不可省略 |

QuantDash在这里承担日线、当前快照和批量历史三个取数入口，剩下是本地表格与规则逻辑。接口一致性减少组织工作，但网络耗时、权限与字段正确性仍需实际测量；不由几行调用推导“几秒保证完成”。

##### 9. 小结

先固定日历周，再写清ETF代理、当前样本和自选范围，用一致输入输出四类观察。让缺项、时间和方法边界保留下来，周报才是一份可复查的研究记录，而不是自动生成的下周判断。

##### 10. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第184行｜如何用 Python 按市值 / 流通市值筛选股票？（小市值策略数据准备）

标题：按小市值筛选之前，先分清股数、价格和未知数据

摘要：五段完整代码保留元数据、全市场、分层和等权表示，修正NaN误归小盘与空候选除零，强调历史时点。

正文：

**一句话回答：** 想按公司规模还是可流通规模分组，先决定用哪一种股本。价格和股数相乘很简单，真正的风险是单位、时间和缺失值处理让“未知”被错当成“小市值”。

##### 1. 总规模和流通规模的研究问题

同一家公司的价格每天变化，增发、送转等也会改变股本。总规模和流通规模不解决同一个研究问题；选“小”并不等于风险更小，低流动性和样本存续问题仍然存在。

##### 2. 单证券股本与字段

```python
from quantdash import QuantDash

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

inst = qd.instruments.get("600519.SH")
ext = inst["ext"]
print(ext["total_shares"], ext["float_shares"], ext["listing_date"])
# 1250081601.0  1250081601.0  2001-08-27
```

股本不是以“万股”或“亿元”直接存储，材料定义为股。先将股数与同币种价格相乘，再换成亿元展示；历史截面必须使用当时股本，不能把现在的数据往回贴。

| 字段 | 定义 | 使用边界 |
| --- | --- | --- |
| total_shares | 总股本，股 | 总市值口径 |
| float_shares | 流通股本，股 | 流通规模口径 |
| tick_size | 最小价格单位 | 不是市值单位 |
| limit_up/limit_down | 当日适用限价 | 不能当永久不变属性 |
| listing_date | 上市日期 | 次新与历史范围校验 |

样例注释里的股数和上市日期展示字段格式，不代表本次取得的最新记录。使用环境需有quantdash、pandas及受保护凭据，本文没有实际调用接口。

##### 3. 当前全市场合并计算

```python
import pandas as pd

# 1. 全 A 实时价
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)[["symbol", "last_price", "ext.name"]]

# 2. 批量股本（SDK 自动分批，默认每批 200）
insts = qd.instruments.batch(q["symbol"].tolist(), show_progress=True)
shares = pd.DataFrame([
    {"symbol": i["symbol"],
     "total_shares": i.get("ext", {}).get("total_shares"),
     "float_shares": i.get("ext", {}).get("float_shares")}
    for i in insts
])

# 3. 合并并计算市值（单位：亿元）
m = q.merge(shares, on="symbol", how="inner", validate="one_to_one").dropna(subset=["total_shares"])
m = m[(m["last_price"] > 0) & (m["total_shares"] > 0)].copy()
m["total_mktcap"] = m["last_price"] * m["total_shares"] / 1e8
m["float_mktcap"] = m["last_price"] * m["float_shares"] / 1e8

print(m[["symbol", "ext.name", "last_price", "total_mktcap", "float_mktcap"]].head())
```

join以后行数变少，可能是缺元数据，而不一定代表证券本身不存在。应检查每代码一条的约束并记录漏项；总股本有值也不说明流通股本必然完整，二者不能互相填补。

未知不能假装便宜。报价无效、股本错误或市场未开盘，都可能把计算带偏；跨来源比较时，还要确认所谓流通与自由流通是不是同一范围。保留这些状态比硬凑完整排行更重要。

##### 4. 分层函数与未知值

```python
def tier(cap):
    if pd.isna(cap):
        return "数据不足"
    if cap >= 1000:   # ≥ 1000 亿
        return "大盘"
    if cap >= 100:    # 100~1000 亿
        return "中盘"
    return "小盘"      # < 100 亿

m["tier"] = m["float_mktcap"].apply(tier)
print(m["tier"].value_counts())
```

这组阈值用于展示一个分层函数。真实研究可以另定边界，但要留下版本；NaN不能被自动归进小盘，否则恰好把最不了解的对象排到前面。

##### 5. 候选过滤与流动性

```python
# 结合成交额（需在 quotes 里保留 amount 字段）
q2 = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
q2 = q2.merge(shares, on="symbol", how="inner", validate="one_to_one").dropna(subset=["float_shares"])
q2["float_mktcap"] = q2["last_price"] * q2["float_shares"] / 1e8

small = q2[
    (q2["float_mktcap"] >= 20)          # 流通市值 ≥ 20 亿，避免过度微盘
    & (q2["float_mktcap"] <= 50)        # ≤ 50 亿，聚焦小盘
    & (q2["amount"] > 1e8)              # 流动性
    & (~q2["ext.name"].str.contains("ST", na=False))  # 剔除 ST
].sort_values("float_mktcap")

print(f"小市值候选: {len(small)} 只")
print(small[["symbol", "ext.name", "last_price", "float_mktcap", "amount"]].head(20))
```

示例提出价格规模与成交活跃度共同筛选，再用名称过滤ST。它并不是完整风险识别器，新的风险标签或历史状态还要另查。若要排除次新股，代码还需真正取得并解析上市时间，不能只在文字里说已经完成。

如果拿今天仍存续的名单回看过去，已经丢失部分历史公司。股本和风险警示也需当时版本，不能靠给价格选前复权就把历史名单补齐。

##### 6. 等权表示候选

```python
topN = small.head(20).copy()
topN["weight"] = 1 / len(topN) if len(topN) else float("nan")
print(topN[["symbol", "ext.name", "float_mktcap", "weight"]].to_string(index=False))
```

权重1/N是一个表格分配，不是一份可执行组合。候选少时按真实数量表示，没有候选则留空；之后的交易费用、停牌和成交限制不因等权而消失。

把表格权重变成订单还需要时序、现金和成交规则，遇到停牌或限价时也要留未完成记录。本文只形成数据候选，没有实际交易、调仓或收益测试。

| 接入方式 | 股本与市值需核对什么 |
| --- | --- |
| 聚合工具 | 每个端点字段、单位与更新日期 |
| Tushare等接口 | 所用基础属性、权限和时点 |
| QuantDash示例 | instruments.ext映射与快照价格时间 |

应比较各端点真实返回与约定，而不是给工具贴标签。自动批量化减少一些组织工作，但仍要检查权限、配额和遗漏代码。

##### 7. FAQ

**Q：1. 把股数当万股会错在哪里？**

**A：** 会使金额尺度成倍失真。先确认股本单位是股，再乘价格并换亿元；不要从显示数量大小猜单位。

**Q：2. 小市值一定指总市值吗？**

**A：** 不一定。总规模与可流通规模不同，先定义研究对象再选字段，不能因同名“市值”就随意切换。

**Q：3. 旧市值能直接当今天的规模吗？**

**A：** 不能。价格和股本都可能变化，应按实际时点重算；历史研究也必须使用当时可见的股本与证券状态。

**Q：4. 自动分批是不是就没有接口限制？**

**A：** 不是。并发、批量和账户权限仍需核对，失败和缺失要逐项记录，不能由接口名推断无限或全成功。

##### 8. 小结

算出一个乘积不是难点，知道这个乘积描述谁、哪个时点和哪种股本才是关键。用真实缺项状态替代看似完整的排名，才能继续做可信的规模研究。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-15_1300_C_csdn -->
#### CSDN

来源：Sheet2 第181行｜如何获取股票的日内分时数据做盘中分析？（分钟级）

标题：Python当日分时分析：VWAP近似、放量与批量扫描

摘要：七段完整分时与批量示例，说明VWAP近似、成交量零值、当天开盘基准及在线信号时间边界。

正文：

**一句话回答：** intraday用于当日分钟走势，get(period="1m")用于历史分钟线。按时间排序后，可以研究近似VWAP、量能异常和日内振幅，再将快照候选与批量分时连接。

##### 1. 当日分时与历史分钟线

两类接口都可能带trade_time，但应用边界不同：当日分时回答今天从开盘到观察时点的走势，历史分钟接口可跨日取样。取到最新一分钟也不代表该bar已完整，应核对时间戳、更新节奏与市场覆盖。

##### 2. 单证券与不同周期

```python
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.intraday("600519.SH", to_dataframe=True)
print(df[["symbol", "name", "trade_time", "open", "high", "low", "close", "volume"]].tail())
```

```python
df5 = qd.klines.intraday("600519.SH", period="5m", to_dataframe=True)
```

示例依赖quantdash，客户端读取QUANTDASH_API_KEY。材料列出的周期为1m、5m、15m、30m、60m，实际支持范围按市场与当前版本确认，不能由方法名推断港美也有相同分钟深度。

##### 3. 累计量价均价近似

```python
df = qd.klines.intraday("600519.SH", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)

typical = (df["high"] + df["low"] + df["close"]) / 3
df["vwap"] = (typical * df["volume"]).cumsum() / df["volume"].cumsum().where(lambda x: x > 0)

print(df[["trade_time", "close", "vwap"]].tail(10).to_string(index=False))
```

用高低收均值乘成交量再累计，是bar级VWAP近似，不等于逐笔真实成交均价。如果amount与volume单位匹配且都有效，可另研究成交额/成交量口径，但不能混用字段或把价格高于均价解释成已知买方净流入。

累计成交量为零时分母不应参与计算，代码用缺值表达未定义；不是把没有成交当成均价为0。跨日历史数据若沿用同一公式，应按交易日分别累计，不能把昨日日末均价滚入今日。

##### 4. 观察量能异常

```python
avg_vol = df["volume"].mean()
spikes = df[df["volume"] > avg_vol * 3]     # 成交量超过均值 3 倍
print("放量时段：")
print(spikes[["trade_time", "close", "volume"]].to_string(index=False))
```

这里将截至当前样本的平均量作基准，超过3倍标为量能异常。样本随观察时间增长，早期事件的基准也会变；历史在线回测应只用事件时点前可见的均值，不能让全天数据提前参与。

##### 5. 当日收益与振幅

```python
if df.empty or not df["open"].iloc[0] > 0:
    raise ValueError("分时为空或开盘基准无效")
open_price = df["open"].iloc[0]
last = df["close"].iloc[-1]
high = df["high"].max()
low = df["low"].min()

print(f"日内涨跌: {(last/open_price-1):.2%}")
print(f"日内振幅: {(high-low)/open_price:.2%}")
```

日内收益和振幅都用当天首个bar的开盘作分母，和“相对昨收”不是同一指标。数据为空、开盘非正或不完整交易日应先处理，再读首尾行。

##### 6. 批量与快照粗筛的组合

```python
dfs = qd.klines.intraday_batch(["600519.SH", "000001.SZ", "601318.SH"], to_dataframe=True)
for sym, d in dfs.items():
    d = d.sort_values("trade_time")
    if d.empty:
        print(f"{sym}: 分时数据不足")
        continue
    print(f"{sym}: {len(d)} 条分钟线，最新价 {d['close'].iloc[-1]}")
```

```python
# 1. 全 A 行情，先按涨幅和成交额粗筛
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
q = q[q["prev_close"] > 0].copy()
q["change_pct"] = (q["last_price"] - q["prev_close"]) / q["prev_close"]
cand = q[(q["change_pct"] > 0.03) & (q["amount"] > 3e8)]["symbol"].tolist()[:100]

# 2. 取分时，看最近 5 分钟量能是否明显放大
dfs = qd.klines.intraday_batch(cand, to_dataframe=True)
hot = []
for sym, d in dfs.items():
    d = d.sort_values("trade_time")
    if len(d) < 30:
        continue
    recent = d["volume"].iloc[-5:].mean()
    base = d["volume"].iloc[:-5].mean()
    if base > 0 and recent > base * 2:
        hot.append({"symbol": sym, "vol_ratio": round(recent / base, 2)})

print(sorted(hot, key=lambda x: -x["vol_ratio"])[:20])
```

批量返回按symbol映射，先确认各表非空和有序。扫描器先以当前涨幅3%、金额3亿元粗筛最多100只，再比较最近5根平均量与更早样本均量；这是当前状态研究，不是完整涨幅路径或买点识别。

均量为零时不计算量比，历史少于30条时跳过；最好另记为什么跳过，而不是当作没有异常。最近5根只有在默认1m且无缺失时才接近5分钟，若换成5m周期就变成5个bar，不能继续称为5分钟。

##### 7. FAQ

**Q：1. 当日分时覆盖到什么时候？**

**A：** 它面向当日交易时段，实际可见范围截至数据更新时间；最新bar可能未完成，需按当前接口语义核对。

**Q：2. intraday与历史1m接口怎样选择？**

**A：** 盘中观察用当日分时更直接，跨多日研究用get的分钟周期并明确历史范围、交易日和权限。

**Q：3. 分钟覆盖能否直接套到所有市场？**

**A：** 不能。材料主要围绕A股分钟能力，其他市场支持周期与深度应按当前说明和实际权限确认。

**Q：4. 分时数据是不是逐笔tick？**

**A：** 不是。分钟bar压缩了区间信息，不能还原逐笔成交、买卖方向和内部顺序，也不能据此保证订单执行。

##### 8. 小结

单只、周期、近似均价、量能与批量扫描组成了分时分析链。先确认时间和数据边界，再解释每个指标；bar级信息不应被放大成逐笔事实或确定交易信号。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第132行｜A股股票数据 API 怎么选？量化开发者的 7 项检查清单

标题：A股数据API接入前的七项检查：覆盖、时效、复权与可用成本

摘要：用明确需求、边界样本和持续质量观察评价行情接口，区分数据读取、交易执行及使用授权，不给供应商排名。

正文：

**一句话回答：** 先核对市场覆盖、更新语义、K线口径、批量能力、SDK行为、质量记录和有效成本，再决定接口是否适合研究频率。功能列表长、价格低或一次返回成功，都不能单独证明适用。

##### 1. 市场与代码范围具体到对象

A股至少拆为沪、深、北，并确定是否还需ETF、港股、美股。标准代码如600519.SH、000001.SZ、430047.BJ把证券与交易所共同表示；字符串格式正确仍要核对对象是否存在、是否仍在交易。

QuantDash示例采用CN_Stock、CN_ETF等池和单证券方法说明接入，作为统一接口样本，不构成对其他供应商的排名。当前池覆盖与历史退市样本不是同一件事，回测需要另外说明历史范围。

##### 2. 把实时拆成更新与延迟

逐笔、定频快照和延迟行情不能混称。应分别询问更新时间、典型及尾部延迟、盘前盘后行为、集合竞价、停牌、跨日切换，以及是否存在合同层面的服务等级承诺。

材料曾在2026-09-02记录约3秒刷新的描述，它只是历史信息，不是当前每条证券3秒到达的保证。快照不能由名称推导为逐笔成交、逐笔委托或低延迟交易数据。公开展示和再分发的授权也需独立确认，不能由接口可访问推出。

##### 3. K线周期、时间与复权需要一起固定

核对1m、5m、15m、30m、60m是否适用于目标市场，日周月如何划分，bar的时区和边界是什么，是否包含尚未完成的bar。相同count在不同市场覆盖的自然日期不同。

再确认前复权、后复权和不复权的具体定义、比例与差值调整的适用范围，以及独立事件因子能否完整取得。材料提到这些调整方式，不代表任何证券或接口都接受任意组合参数；研究应保存实际参数和数据版本。

##### 4. 先验证批量的完整性

```python
from quantdash import QuantDash
client = QuantDash()  # 从 QUANTDASH_API_KEY 读取
quotes = client.quotes.get(
    universes="CN_Stock",
    to_dataframe=True,
)
print(quotes[["symbol", "last_price", "ext.name"]].head())
```

示例依赖quantdash，客户端从QUANTDASH_API_KEY读取凭据；实际展示前先检查所选列是否存在。市场池方法减少逐证券调度步骤，批量K线通常以symbol映射DataFrame，但“有批量方法”仍不代表无限代码数或全成功。

应对账请求与返回名单，记录部分空表、失败和实际覆盖。测试单证券、几十只、数百只及目标全负载，分别测请求计数和响应耗时；不要从一批成功推断所有规模都满足限频与内存约束。

##### 5. SDK检查表要落到当前版本

| 检查项 | 应取得的依据 |
| --- | --- |
| Python兼容范围 | 当前包元信息与安装验证 |
| Key管理 | 环境变量读取和日志脱敏 |
| HTTP与超时 | 连接、读取与总预算配置 |
| 错误类型 | 400/401/403/429及网络异常分流 |
| 批量与表格 | 拆分、并发、DataFrame字段和类型 |
| 维护状态 | 版本记录、升级与回归方式 |

```bash
pip install quantdash
```

不把材料中旧的Python3.9+或某些默认重试次数机械继承为当前版本承诺。源码可检查是一类证据，实际环境测试是另一类；开源也不自动等于可用性已经验证。

##### 6. 用持续观察证明哪些质量

可在符合配额的条件下进行7–14天等覆盖多个交易日的观察，记录状态、耗时、数据时间、空值与重复率。对关键证券检查OHLC逻辑、成交量非负、日期完整、停牌和上市前范围，再与另一个合法可用来源抽样核对。

请求成功与内容正确要分开。无条件向前填充可能为未上市、停牌或跨市场休市制造伪数据；估值上沿用前价和交易中假定新成交也应区分。持续质量记录须标注窗口，不能用少数成功样本排除所有故障。

##### 7. 成本按有效负载估计

```text
教学近似日请求量 = 证券数 × 每日刷新次数 ÷ 每批证券数
```

这一近似需结合API的计量方式修正：原生市场池未必按逐证券请求计数，批量也可能按数据量或返回标的计费。还要加入重试、峰值、缓存、历史深度和分市场权限等因素，不依赖可能过期的套餐金额。

能覆盖普通历史、快照和批量研究，不代表能下单、取得逐笔委托、使用交易所共址服务或公开再分发。券商交易接口、市场数据接口与商业授权是三条需要分别确认的边界。

##### 8. FAQ

**Q：1. 免费能力可以不经验证就用于长期系统吗？**

**A：** 不能只按免费或商业标签决定。先核对授权、频率、错误处理与质量，再设置缓存和降级；任何接入方式都需要对应负载的证据。

**Q：2. 行情API与券商API有何区别？**

**A：** 行情接口面向读取市场信息，券商接口可能涉及账户、委托和成交。本示例讨论数据读取，不将它描述成交易执行能力。

**Q：3. 第一次接入先验哪些对象？**

**A：** 至少准备沪、深、北各一个证券，一只ETF和一个停牌或异常边界样本，同时验证坏凭据、无权限和限流响应。具体测试不得超过获准负载。

##### 9. 小结

七项检查回答的是“这个接口对这份需求是否有证据支持”，而不是谁在所有场景排名第一。把覆盖、时间、口径、工程、质量和成本分别记录，选择才可以复核。

##### 10. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第181行｜如何获取股票的日内分时数据做盘中分析？（分钟级）

标题：分时均价和放量信号能说明什么？用Python厘清分钟数据口径

摘要：七段完整分时与批量示例，说明VWAP近似、成交量零值、当天开盘基准及在线信号时间边界。

正文：

**一句话回答：** 想看今天的走势，和想回看过去多天的分钟数据，是两个问题。intraday与历史1m接口分别处理它们；拿到数据之后，均价、量能和振幅还取决于排序、单位和样本截止时间。

##### 1. 当日分时与历史分钟线

当日分时不应被当成任意长度的历史库，历史分钟K线也未必正好按日整段返回。应先定义所需日期与频率，再确认最新bar是否完成、返回记录属于哪个市场交易时段。

##### 2. 单证券与不同周期

```python
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.intraday("600519.SH", to_dataframe=True)
print(df[["symbol", "name", "trade_time", "open", "high", "low", "close", "volume"]].tail())
```

```python
df5 = qd.klines.intraday("600519.SH", period="5m", to_dataframe=True)
```

运行环境配置quantdash与API Key，示例不写真实凭据。1/5/15/30/60分钟是材料列出的频率，当前市场和历史权限还须核对，不是所有市场自动共享同一覆盖。

##### 3. 累计量价均价近似

```python
df = qd.klines.intraday("600519.SH", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)

typical = (df["high"] + df["low"] + df["close"]) / 3
df["vwap"] = (typical * df["volume"]).cumsum() / df["volume"].cumsum().where(lambda x: x > 0)

print(df[["trade_time", "close", "vwap"]].tail(10).to_string(index=False))
```

常见黄色均价线并没有唯一实现。下面用每根bar的典型价和成交股数求累计加权，属于可解释的近似；它不含逐笔价格分布，也不能证明真实资金流向。若改用成交额，先统一amount与volume的单位。

没有成交时，加权均价没有定义，不应填一个真实0价。若把公式扩展到多日，累计窗口要每天重置；否则得到的是跨日累计量价，而不再是当天均价线。

##### 4. 观察量能异常

```python
avg_vol = df["volume"].mean()
spikes = df[df["volume"] > avg_vol * 3]     # 成交量超过均值 3 倍
print("放量时段：")
print(spikes[["trade_time", "close", "volume"]].to_string(index=False))
```

超过均值3倍只是一个定义。盘中样本尚未完成、开收盘量本就较大，因此应说明基准取到哪里。回看全天再给早盘打标签，可以用于事后统计，却不能冒充早盘已经知道的实时信号。

##### 5. 当日收益与振幅

```python
if df.empty or not df["open"].iloc[0] > 0:
    raise ValueError("分时为空或开盘基准无效")
open_price = df["open"].iloc[0]
last = df["close"].iloc[-1]
high = df["high"].max()
low = df["low"].min()

print(f"日内涨跌: {(last/open_price-1):.2%}")
print(f"日内振幅: {(high-low)/open_price:.2%}")
```

首根开盘到当前价格的变化，和行情软件常见的昨收涨跌幅不是同一基准。首尾值读取前要确认有数据，开盘值必须为正；停牌、缺失和未完整交易日都需要单列。

##### 6. 批量与快照粗筛的组合

```python
dfs = qd.klines.intraday_batch(["600519.SH", "000001.SZ", "601318.SH"], to_dataframe=True)
for sym, d in dfs.items():
    d = d.sort_values("trade_time")
    if d.empty:
        print(f"{sym}: 分时数据不足")
        continue
    print(f"{sym}: {len(d)} 条分钟线，最新价 {d['close'].iloc[-1]}")
```

```python
# 1. 全 A 行情，先按涨幅和成交额粗筛
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
q = q[q["prev_close"] > 0].copy()
q["change_pct"] = (q["last_price"] - q["prev_close"]) / q["prev_close"]
cand = q[(q["change_pct"] > 0.03) & (q["amount"] > 3e8)]["symbol"].tolist()[:100]

# 2. 取分时，看最近 5 分钟量能是否明显放大
dfs = qd.klines.intraday_batch(cand, to_dataframe=True)
hot = []
for sym, d in dfs.items():
    d = d.sort_values("trade_time")
    if len(d) < 30:
        continue
    recent = d["volume"].iloc[-5:].mean()
    base = d["volume"].iloc[:-5].mean()
    if base > 0 and recent > base * 2:
        hot.append({"symbol": sym, "vol_ratio": round(recent / base, 2)})

print(sorted(hot, key=lambda x: -x["vol_ratio"])[:20])
```

多证券分时是字典而非一张自动对齐的总表，先检查每只的时间和字段。组合示例用当前涨幅、成交额缩小范围，再看末5根是否比之前更放量；命中条件不意味着接下来必然继续拉升。

不足30条和基准量为零的对象应保留缺项原因。末5条也未必等于5分钟：周期变长或数据断档时，真实跨度随之改变。命名指标时要区分bar数量与自然时间。

##### 7. FAQ

**Q：1. 最新一根分时一定已经完整吗？**

**A：** 不一定。“最新”表示观察到的记录，不必然是已结束区间；更新时间和bar边界要从实际接口语义确认。

**Q：2. 为什么不能把当日分时当长历史？**

**A：** intraday针对当日场景，跨日回看应选择历史分钟方法并核对深度。相似列名不会让两个接口的覆盖变成一样。

**Q：3. A股分时能力等于港美也相同吗？**

**A：** 不能作这种推断。应分别核对各市场可用的分钟、日线和历史范围，并把无权限与不支持区分记录。

**Q：4. 能从一分钟K线还原每笔成交吗？**

**A：** 无法。bar的高低收与总量没有逐笔顺序，不能恢复所有成交事件，更不能由触价判断自己的委托一定成交。

##### 8. 小结

分时图好看不等于含义清楚。明确当日还是历史、近似还是真实成交均价、当前观察还是事后标签，才能让一段盘中代码得到可复核的解释。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-15_1500_C_csdn -->
#### CSDN

来源：Sheet2 第185行｜如何用 Python 获取 A 股历史 K 线数据？（前复权/后复权详解）

标题：Python历史K线查询：周期、复权与带时区的范围

摘要：五段完整查询与存档代码，固定时区、年底边界和复权参数，说明比例调整、总回报与历史交易价的区别。

正文：

**一句话回答：** 历史K线查询要同时固定证券、周期、时间范围和复权口径。前后复权是派生价格，不复权更接近历史交易价；它们适合不同问题，不能只拿到OHLCV就开始计算。

##### 1. 结构化历史数据与必要参数

手工导出CSV并不天然错误，但如果没有记录周期、时区、复权和取得时间，数据就很难复查。程序化查询可以明确参数并重复取数，仍需检查返回字段、日期完整性和历史覆盖。

```python
from quantdash import QuantDash

qd = QuantDash()

# 获取贵州茅台最近 10 根日 K 线
df = qd.klines.get("600519.SH", period="1d", count=10, adjust="forward", to_dataframe=True)
print(df[["trade_date", "open", "high", "low", "close", "volume"]])
```

示例环境配置quantdash，客户端读取QUANTDASH_API_KEY，不在代码保存真实凭据。标准证券代码保留交易所后缀，避免同名或跨市场冲突。

| 后缀 | 市场 | 示例 |
| --- | --- | --- |
| .SH | 上海 | 600519.SH |
| .SZ | 深圳 | 000001.SZ |
| .BJ | 北京 | 920047.BJ |
| .US | 美国 | AAPL.US |
| .HK | 香港 | 00700.HK |

##### 2. 周期大小写与实际覆盖

| period | 含义 | 材料范围 |
| --- | --- | --- |
| 1d | 日 | A/港/美日频场景 |
| 1w | 周 | 周期切分需核验 |
| 1M | 月 | 大写M不同于分钟m |
| 1Q/1Y | 季/年 | 当前接口与市场覆盖需核对 |
| 1m/5m/15m/30m/60m | 分钟 | 材料主要围绕A股 |

支持某周期不等于历史深度无限。日内trade_time与日线trade_date也不是可随意互换的列，时间戳和本地交易日应根据实际schema检查。

##### 3. 复权参数与用途

| adjust | 材料定义 | 使用时需要明确 |
| --- | --- | --- |
| forward | 前复权比例口径 | 较新锚点，历史可能随事件变化 |
| backward | 后复权比例口径 | 不等于实际当日委托价 |
| forward_additive | 前向差值调整 | 绝对差研究，不直接当比例收益 |
| backward_additive | 后向差值调整 | 同样需确认具体定义与范围 |
| none | 不复权 | 历史OHLC观察，不含逐笔顺序 |

```python
# 前复权（默认）——以较新锚点作比例调整
df_fwd = qd.klines.get("600519.SH", period="1d", count=250, adjust="forward", to_dataframe=True)

# 后复权——以较早锚点作比例调整，仍须记录定义与版本
df_bwd = qd.klines.get("600519.SH", period="1d", count=250, adjust="backward", to_dataframe=True)

# 不复权——原样返回真实成交价
df_raw = qd.klines.get("600519.SH", period="1d", count=250, adjust="none", to_dataframe=True)
```

前复权与后复权通常选择不同锚点进行比例调整，比较相同事件范围时可能只相差常数尺度，因此区间收益可一致；这不等于任何供应商、任何版本和任何现金流模型都自动相同。

分红送转会造成机械价格变化，但调整价格本身不等于完整含税费、持股数量与分红再投入的账户总回报。新的除权或历史纠错也可能改变派生序列。长期复现应保存原始价、事件数据、锚点和版本，不能说仅换成backward就永久不会变。

核对历史挂单、限价时优先使用不复权口径及当时有效元数据；日线只有开高低收，不能从一根bar还原具体时刻的委托与逐笔成交。

##### 4. 用带时区的毫秒时间边界

```python
import datetime
from zoneinfo import ZoneInfo

tz = ZoneInfo("Asia/Shanghai")
start = int(datetime.datetime(2024, 1, 1, tzinfo=tz).timestamp() * 1000)
end = int(datetime.datetime(2025, 1, 1, tzinfo=tz).timestamp() * 1000) - 1
df = qd.klines.get("000001.SZ", period="1d", start_time=start, end_time=end,
                    adjust="forward", to_dataframe=True)
print(f"目标2024年范围返回 {len(df)} 根记录")
```

用不带时区的datetime调用timestamp会依赖机器本地设置。这里明确Asia/Shanghai，并用次年起点前一毫秒表示目标年份末端；实际接口区间端点是否包含，仍应按当前说明核验。

##### 5. 截止时间与最近根数

```python
end = int(datetime.datetime(2024, 7, 1, tzinfo=tz).timestamp() * 1000) - 1
df = qd.klines.get("600519.SH", period="1d", count=20, end_time=end, adjust="forward", to_dataframe=True)
```

count表示根数而不是自然日长度。end_time配count可取某截止时点以前的最近记录，但不能由请求范围推断一定存在完整上市史，也要确认返回排序与截断规则。

##### 6. 本地文件与复现信息

```python
# CSV：通用、可读
df.to_csv("600519_daily.csv", index=False)

# Parquet：体积小、读写快，适合大量标的（需先 pip install pyarrow）
df.to_parquet("600519_daily.parquet", index=False)
```

保存原始响应或表格时，把证券代码、周期、复权、时区、取得时间和覆盖范围一并记录。Parquet需要合适引擎，CSV更通用；文件格式不会自动解决复权历史变化。

安装pyarrow或其他已支持引擎后才能写Parquet，示例index=False避免把DataFrame索引误作行情字段。文件命名应与实际symbol一致，混合证券表还要有明确的symbol列与唯一键。

##### 7. FAQ

**Q：1. 历史表通常需要检查哪些列？**

**A：** 除OHLC与volume，还核对symbol、名称、原始时间戳和实际日期/时间列。可用字段依周期和市场，不能按一张表的schema推断全部。

**Q：2. 不写adjust是否能依赖默认值？**

**A：** 材料描述服务默认前复权，但研究代码更适合显式传参并记录版本。客户端省略参数不意味着本地固定了永不变化的默认值。

**Q：3. count和时间区间能保证全部历史吗？**

**A：** 不能。它们定义请求目标，实际覆盖还受证券存续、可用深度、上限和权限影响；应检查返回边界与缺口。

**Q：4. 历史与批量接口的权限怎样确认？**

**A：** 需要有效API Key及对应历史、市场和批量功能范围；当前额度与费用以官方说明为准，不承诺固定免费规模。

##### 8. 小结

按同一时间与价格口径取得可验证的历史，比只拿到一张表更重要。显式参数、边界检查和版本归档组成复现链，任何一种复权都不能替代完整交易与现金流定义。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第136行｜Python 批量获取几百只股票的历史 K 线，最快的方法是什么？

标题：Python批量取历史K线：串行、线程池和原生batch的边界

摘要：完整比较三种组织方式，保留批量指标、筛选和简化收益计算，强调对账、限额与同负载测量，不承诺最快。

正文：

**一句话回答：** 批量历史查询能减少逐证券调度工作，原生batch还可能组织分块、并发与重试。但“最快”必须在相同证券、日期、缓存和配额下测量；接口名字不能证明固定几秒完成或完全没有风控风险。

##### 1. 先确定负载，而不是比较几行代码

数百只证券技术筛选、自选批量研究和当前全市场扫描，负载并不相同。需要明确证券数、每只根数、周期、复权、字段和成功标准，再记录耗时、限频与缺项。没有同条件执行记录，不把旧的秒数区间当成性能排名。

##### 2. 串行循环示例

```python
import akshare as ak
import time

symbols = ["600519", "000001", "300750"]  # 三只教学样本

all_data = {}
for i, sym in enumerate(symbols):
    try:
        df = ak.stock_zh_a_hist(symbol=sym, period="daily",
                                 start_date="20260101", end_date="20260828",
                                 adjust="qfq")
        all_data[sym] = df
    except Exception as e:
        print(f"{sym} 失败类型: {type(e).__name__}")

    if (i + 1) % 5 == 0:
        time.sleep(1)  # 等待仅为节奏示例，不保证适合上游限制

print(f"获取完成，共 {len(all_data)} 只")
```

这里实际列出三只样本，不用省略号对象冒充200个有效代码。日期20260101至20260828是固定教学范围，不代表运行当天最近历史。每5只等待的条件改在完成一组后触发；sleep数值仍只是示例，不保证适合当前端点。

循环能明确隔离每只失败，但还要核对空表与schema；返回None不应计为有效历史。AkShare、Tushare等工具的能力依具体端点，不能由这一段循环断言整个项目都没有批量或缓存方式。

##### 3. 自建线程池需要隔离异常

```python
from concurrent.futures import ThreadPoolExecutor
import akshare as ak

def fetch_one(sym):
    try:
        table = ak.stock_zh_a_hist(symbol=sym, period="daily",
                                  start_date="20260101", end_date="20260828",
                                  adjust="qfq")
        return sym, table, None
    except Exception as exc:
        return sym, None, type(exc).__name__

results, failures = {}, {}
with ThreadPoolExecutor(max_workers=5) as pool:
    for sym, table, error in pool.map(fetch_one, symbols):
        if error:
            failures[sym] = error
        else:
            results[sym] = table
print("失败代码及类型:", failures)
```

worker将异常类型与证券对应，避免pool.map遇到一个异常就让整张结果字典无法构建。max_workers=5仅是教学并发量，是否允许、是否更快依服务限制与网络条件。上游公开或正式接口都可能限流，不应宣称某种API并发永远不会被拒绝。

线程安全、超时、重试预算、失败重排和取消仍要由调用方设计；额外线程不会自动增加账户配额。不要为追求吞吐绕过服务限制。

##### 4. 原生batch返回代码到表格的映射

```python
from quantdash import QuantDash
qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "601318.SH", "002594.SZ",
           # 五只教学样本
           ]

dfs = qd.klines.batch(
    symbols,
    period="1d",
    count=60,            # 最近 60 根 K 线
    adjust="forward",    # 前复权
    to_dataframe=True,
    show_progress=True   # 显示进度条
)

print(f"获取完成，共 {len(dfs)} 只")
# dfs 是一个 dict: {symbol: DataFrame}
```

SDK从QUANTDASH_API_KEY读取凭据。这里五只示例证券请求60根前复权日线；count是bar数量，不是自然日。dfs需按代码对账，不能仅凭len(dfs)就确认每张表非空、日期齐全。

材料描述了自动分块、并发、部分重试与结果合并。具体默认线程数、重试次数、哪些状态可恢复，都应以当前版本和配额核对；内置行为不等于“再也不需要错误处理”。

| 组织方式 | 代码职责 | 测量与风险 |
| --- | --- | --- |
| 逐只循环 | 逐对象调用和错误记录 | 序列耗时、等待与空返回 |
| 平台接口循环 | 按实际权限请求 | 不继承旧固定频率数字 |
| 自建线程池 | 并发调度与异常隔离 | 限流、线程安全和总预算 |
| 原生batch | 按所用SDK组织分批 | 仍查缺项、时延与额度 |

代码短不等于更可靠，成熟封装也不是SLA。报告P50/P95、成功覆盖和有效数据成本，比不含条件的“3–5秒”更有意义；本篇没有执行新的性能测试。

##### 5. 全市场规模与失败对账

```python
# 全市场代码与批量历史
# 第一步：获取全市场标的
all_quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
symbols = all_quotes["symbol"].tolist()
print(f"全市场共 {len(symbols)} 只")

# 第二步：批量拉最近 20 天日 K 线（全部）
dfs = qd.klines.batch(
    symbols,
    period="1d",
    count=20,
    adjust="forward",
    to_dataframe=True,
    show_progress=True
)
print(f"成功获取 {len(dfs)} 只")
```

```python
missing = set(symbols) - set(dfs)
empty = [symbol for symbol, frame in dfs.items() if frame.empty]
print("未返回代码:", sorted(missing))
print("空历史表:", empty)
```

请求20根只是展示大范围接口，不保证覆盖所有上市历史，也不足以评价一个中长期均线策略。500、1000或更多证券仍须按权限和计量方式控制；市场池是当前在市范围，不能直接代替历史全样本。

##### 6. 其他数据类型的批量入口

```python
symbols_50 = symbols[:50]

# 批量获取五档盘口
depths = qd.depth.batch(symbols_50)

# 批量获取日内分钟线
intraday = qd.klines.intraday_batch(symbols_50, period="1m", to_dataframe=True)

# 批量获取标的信息
instruments = qd.instruments.batch(symbols_50)
```

先定义symbols_50，避免未定义变量。盘口、日内分时与标的元数据返回结构不必相同，不能把一个代码字典的解析直接照搬到所有方法。每种功能、市场和历史深度分别核对权限，部分失败分别落盘。

##### 7. 批量技术指标

```python
import pandas as pd
for symbol, df in dfs.items():
    df = df.sort_values("trade_date").copy()
    if len(df) < 20:
        continue
    df["ma5"] = df["close"].rolling(5).mean()
    df["ma20"] = df["close"].rolling(20).mean()
    df["vol_ratio"] = df["volume"] / df["volume"].rolling(10).mean().where(lambda x: x > 0)
```

显式排序trade_date，MA20未预热的行保留缺值。当前量除含当前bar的10期均量是此代码量比定义，不等于此前10日均量；分母为零不计算。跨证券对比应保持相同区间和字段单位。

##### 8. 批量候选筛选

```python
selected = []
for symbol, df in dfs.items():
    df = df.sort_values("trade_date").copy()
    if len(df) < 20:
        continue
    latest = df.iloc[-1]
    ma20 = df["close"].rolling(20).mean().iloc[-1]

    if (latest["close"] > ma20 and
        latest["volume"] > df["volume"].iloc[-11:-1].mean() * 2):
        selected.append(symbol)

print(f"符合条件：{len(selected)} 只")
```

该条件用最新收盘高于MA20，且当前量超过前10根平均量两倍；它与上一节包含当前bar的量比基准不同，必须分别命名。命中只意味着满足定义，流动性、费用与未来表现仍需研究。

##### 9. 简化收益演示不能代替成交回测

```python
results = {}
for symbol, df in dfs.items():
    df = df.sort_values("trade_date").copy()
    if len(df) < 20:
        continue
    df["ma5"] = df["close"].rolling(5).mean()
    df["ma20"] = df["close"].rolling(20).mean()
    df["signal"] = (df["ma5"] > df["ma20"]).astype(int)
    df["ret"] = df["close"].pct_change(fill_method=None) * df["signal"].shift(1)
    results[symbol] = (1 + df["ret"].fillna(0)).prod() - 1

results_df = pd.Series(results).sort_values(ascending=False)
print("教学简化累计变化 Top 10：")
print(results_df.head(10))
```

累计变化改为复利连乘，不把日收益直接求和称为净收益。信号滞后仍不保证可在上一收盘按同价成交；这里没有开盘执行、费用、整手数量或停牌涨跌停模型。若只请求20根，MA20刚刚形成，策略有效持仓样本尤其少，更不能将这个排行当实证结果。

正式回测应另取足够历史、划分预热与样本外阶段，固定信息时点和可执行成交规则。批量取数解决输入组织，不替代交易研究。

##### 10. 环境、缓存与可恢复性

```bash
pip install quantdash pandas
```

配置所需凭据与接口权限后，先用真实小样本验证schema和错误，再扩大规模；历史数据可缓存并保存版本、成功游标和失败清单。中断恢复只处理缺项，不能用新返回覆盖旧研究输入却不留版本。

比较数据工具时，还应记录冷缓存和热缓存、数据压缩、请求计数与上游限制。聚合工具并非必然不稳定，商业接口也不承诺“被封风险为零”；边界与实际服务约定才是依据。

##### 11. 小结

串行、线程池和batch是三种工作组织方式。明确负载、分层处理错误、按证券对账，再计算真正有效的数据成本，才能评价哪一种方式适合当前任务，而不是追逐一个缺少条件的最快数字。

##### 12. 参考

[QuantDash Python SDK与批量接入说明](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第185行｜如何用 Python 获取 A 股历史 K 线数据？（前复权/后复权详解）

标题：拿到历史价格之前，怎样确认复权和时间范围没有理解错？

摘要：五段完整查询与存档代码，固定时区、年底边界和复权参数，说明比例调整、总回报与历史交易价的区别。

正文：

**一句话回答：** 同一只股票、同一天的“价格”可能是原始成交口径，也可能是某个锚点下的调整值。获取历史数据之前先决定自己在研究什么，再固定周期和时间边界，才能知道后面的收益或图形有什么含义。

##### 1. 结构化历史数据与必要参数

从软件导出的表格和API表格都需要来源与参数。真正的问题不是是否用了CSV，而是看不出复权、日期边界与版本；自动查询能留下更明确的过程，却仍要验证返回是否完整。

```python
from quantdash import QuantDash

qd = QuantDash()

# 获取贵州茅台最近 10 根日 K 线
df = qd.klines.get("600519.SH", period="1d", count=10, adjust="forward", to_dataframe=True)
print(df[["trade_date", "open", "high", "low", "close", "volume"]])
```

客户端通过环境变量读取Key，示例不填真实值。代码还需保留市场后缀，否则同一串本地数字可能失去完整证券身份。

| 后缀 | 市场 | 示例 |
| --- | --- | --- |
| .SH | 上海 | 600519.SH |
| .SZ | 深圳 | 000001.SZ |
| .BJ | 北京 | 920047.BJ |
| .US | 美国 | AAPL.US |
| .HK | 香港 | 00700.HK |

##### 2. 周期大小写与实际覆盖

| period | 含义 | 材料范围 |
| --- | --- | --- |
| 1d | 日 | A/港/美日频场景 |
| 1w | 周 | 周期切分需核验 |
| 1M | 月 | 大写M不同于分钟m |
| 1Q/1Y | 季/年 | 当前接口与市场覆盖需核对 |
| 1m/5m/15m/30m/60m | 分钟 | 材料主要围绕A股 |

列出周期只是输入范围的一部分，不是数据深度保证。日线和分时的日期字段要分别确认，并区分绝对时间戳与交易所本地日期。

##### 3. 复权参数与用途

| adjust | 材料定义 | 使用时需要明确 |
| --- | --- | --- |
| forward | 前复权比例口径 | 较新锚点，历史可能随事件变化 |
| backward | 后复权比例口径 | 不等于实际当日委托价 |
| forward_additive | 前向差值调整 | 绝对差研究，不直接当比例收益 |
| backward_additive | 后向差值调整 | 同样需确认具体定义与范围 |
| none | 不复权 | 历史OHLC观察，不含逐笔顺序 |

```python
# 前复权（默认）——以较新锚点作比例调整
df_fwd = qd.klines.get("600519.SH", period="1d", count=250, adjust="forward", to_dataframe=True)

# 后复权——以较早锚点作比例调整，仍须记录定义与版本
df_bwd = qd.klines.get("600519.SH", period="1d", count=250, adjust="backward", to_dataframe=True)

# 不复权——原样返回真实成交价
df_raw = qd.klines.get("600519.SH", period="1d", count=250, adjust="none", to_dataframe=True)
```

两种比例复权在同一事件体系下可能仅差一个常数，因此同一段收益可相同。差值复权则是另一种数学口径，不能拿它直接替换比例收益；任何结论都要核对锚点、事件和版本。

调平除权跳变，不等于已经模拟了持股、分红再投入和费用。事件或原始数据仍可能更正；想复现旧研究，应保留输入版本与锚点，而不是以为后复权天然永远不变。

历史真实价需要不复权及当时规则配合，但一根OHLC没有内部路径。它不能证明某时刻存在某个委托，更不能保证自己的订单当时能够成交。

##### 4. 用带时区的毫秒时间边界

```python
import datetime
from zoneinfo import ZoneInfo

tz = ZoneInfo("Asia/Shanghai")
start = int(datetime.datetime(2024, 1, 1, tzinfo=tz).timestamp() * 1000)
end = int(datetime.datetime(2025, 1, 1, tzinfo=tz).timestamp() * 1000) - 1
df = qd.klines.get("000001.SZ", period="1d", start_time=start, end_time=end,
                    adjust="forward", to_dataframe=True)
print(f"目标2024年范围返回 {len(df)} 根记录")
```

时间范围不是两个没有时区的数字。机器处在另一时区时，naive datetime会转换到不同绝对时刻；示例改成显式上海时区，并明确年末边界，查询后仍要检查第一天和最后一天。

##### 5. 截止时间与最近根数

```python
end = int(datetime.datetime(2024, 7, 1, tzinfo=tz).timestamp() * 1000) - 1
df = qd.klines.get("600519.SH", period="1d", count=20, end_time=end, adjust="forward", to_dataframe=True)
```

“最近20根”不等于“最近20个自然日”。周末、假期、停牌、覆盖与服务限制都会改变实际范围，不能把参数写出来就宣布全历史齐备。

##### 6. 本地文件与复现信息

```python
# CSV：通用、可读
df.to_csv("600519_daily.csv", index=False)

# Parquet：体积小、读写快，适合大量标的（需先 pip install pyarrow）
df.to_parquet("600519_daily.parquet", index=False)
```

文件落盘只保存了当时的一份表格，不能让它自动解释自己。连同查询参数、数据版本和锚点一起存，后续才能判断差异来自新除权还是输入更正。

Parquet依赖可用引擎，示例不把索引自动写成行情列。存文件前还要确认命名对应实际证券；多证券合表时用显式代码和时间键，而不是靠文件位置猜身份。

##### 7. FAQ

**Q：1. 分钟与日线一定有相同日期列吗？**

**A：** 不一定。材料区分trade_date与trade_time，实际返回可能还有毫秒时间戳，使用前先按目标市场和周期核对。

**Q：2. 服务默认前复权就不必显式传参吗？**

**A：** 仍应显式记录。省略值可能交给服务端处理，版本和默认行为变化会影响复现，不能仅凭过去说明推断以后相同。

**Q：3. 传起止时间就等于有任意历史吗？**

**A：** 不是。请求区间与服务拥有的数据是两回事，上市前、停牌或深度限制都需如实标记，不能用填充制造完整历史。

**Q：4. 能否承诺这些示例永远免费可用？**

**A：** 不能。调用仍受实际凭据、权限与额度限制，官方当前说明才是依据，历史套餐不作当前保证。

##### 8. 小结

数据之所以可用，在于它与研究问题的时间和价格定义一致。把代码、周期、调整口径和取得版本留下来，才能让未来的自己知道今天算的是哪份历史。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-15_1300_D_csdn -->
#### CSDN

来源：Sheet2 第182行｜如何用 Python 写一个均线策略回测？（附避免未来函数的正确姿势）

标题：Python双均线回测：信号时点、开盘收益区间与费用对齐

摘要：完整修正开盘持仓与已结束收益的错配，计算净值、回撤及夏普，并明确交易可执行性与年化假设。

正文：

**一句话回答：** 双均线流程是复权数据、收盘信号、下一开盘目标仓位、持仓区间收益和成本。关键不只是把signal移一行，而是让每一笔开盘到开盘的收益乘上该区间开始时已经持有的仓位。

##### 1. 双均线描述趋势状态

MA5高于MA20可定义持有状态，低于或等于则为空仓；上穿和下穿对应状态切换。它是教学型趋势规则，不是已验证的获利规律。示例依赖quantdash、numpy、pandas，客户端由QUANTDASH_API_KEY读取凭据。

收盘后才能知道当日完整均线，不能同时假定在该收盘价无条件成交。即使改用下一开盘，也要检查收益区间：t开盘才新建的仓位，不能赚到t-1开盘至t开盘已经结束的涨幅。

##### 2. 完整实现与时间索引

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

def backtest_ma(symbol, fast=5, slow=20, count=500,
                fee=0.0003, slippage=0.001, init_cash=1_000_000):
    if not 0 < fast < slow or count < slow + 2 or init_cash <= 0:
        raise ValueError("均线窗口、根数或初始资金不合法")
    qd = QuantDash()
    df = qd.klines.get(symbol, period="1d", count=count,
                       adjust="forward", to_dataframe=True)
    df = df.sort_values("trade_date").reset_index(drop=True)
    if len(df) < slow + 2 or not df["open"].gt(0).all():
        raise ValueError("有效历史不足或开盘价无效")
    df["ma_fast"] = df["close"].rolling(fast).mean()
    df["ma_slow"] = df["close"].rolling(slow).mean()
    df["signal"] = (df["ma_fast"] > df["ma_slow"]).astype(int)
    # t-1收盘信号决定t开盘调整后的目标仓位。
    df["position"] = df["signal"].shift(1).fillna(0)
    # 结束于t开盘的收益，必须用t-1开盘后已持有的仓位。
    df["held_position"] = df["position"].shift(1).fillna(0)
    df["daily_ret"] = df["open"].pct_change(fill_method=None).fillna(0)
    df["strat_ret"] = df["held_position"] * df["daily_ret"]
    df["turnover"] = df["position"].diff().abs().fillna(0)
    df["cost"] = df["turnover"] * (fee + slippage)
    df["strat_ret_net"] = (1 + df["strat_ret"]) * (1 - df["cost"]) - 1
    df["nav"] = (1 + df["strat_ret_net"]).cumprod()
    df["equity"] = init_cash * df["nav"]
    returns = df["strat_ret_net"].iloc[1:]
    total = float(df["nav"].iloc[-1] - 1)
    intervals = len(df) - 1
    ann = (1 + total) ** (250 / intervals) - 1
    std = returns.std()
    risk_free_daily = 1.02 ** (1 / 250) - 1
    sharpe = ((returns.mean() - risk_free_daily) / std * np.sqrt(250)
              if std > 0 else np.nan)
    max_dd = (df["nav"] / df["nav"].cummax() - 1).min()
    return df, {"symbol": symbol, "total_return": round(total, 4),
                "ann_return": round(ann, 4), "sharpe": round(sharpe, 2),
                "max_drawdown": round(float(max_dd), 4),
                "trades": int(df["turnover"].sum())}

df, stats = backtest_ma("600519.SH", fast=5, slow=20)
print(stats)
```

position表示某个开盘调仓后的目标状态，held_position表示刚刚结束的开盘区间实际使用的旧状态。收益先按held_position结算，再在当前开盘按目标变化扣费用，避免把前一日收盘才知道的信息作用到此前区间。

示例净值采用比例持仓与比例费用近似，没有逐股现金账户、最低佣金、整手数量或真实分红结算。init_cash只将净值映射为equity，不是完整订单撮合和资金约束模型。最后一个观测对应最后开盘估值，没有凭空结算最后开盘之后尚不存在的收益。

##### 3. 参数与绩效定义

| 项目 | 示例 | 解释 |
| --- | --- | --- |
| fast/slow | 5/20 | 快慢均线，必须fast小于slow |
| count | 500 | 日线请求根数，不等于完整上市史 |
| adjust | forward | 研究用前复权口径 |
| fee/slippage | 0.0003/0.001 | 每次比例换仓的教学近似 |
| 年化因子 | 250 | 全文采用同一日频约定 |
| 无风险参考 | 年2% | 教学比较值，非当前利率声明 |
| trades | 仓位状态变动计数 | 不是完整买卖回合数 |

年化收益根据实际观测区间数计算，夏普采用日均超额收益除以日收益标准差再乘根号250，不把几何年化收益减2%直接称为标准夏普。空仓预热阶段仍属于所报告样本，评价其他起止区间应同步裁剪基准。

##### 4. 同估值时点比较基准

```python
df["bench_nav"] = df["open"] / df["open"].iloc[0]
print(f"策略最终净值: {df['nav'].iloc[-1]:.3f}")
print(f"基准开盘到开盘净值: {df['bench_nav'].iloc[-1]:.3f}")
```

基准与策略都按开盘估值，避免一方开盘、一方收盘形成时点错配。这里基准未加自身交易成本，策略则含近似费用，做正式横向评价应明确这种差异；没有任何新回测数字在本文被实际测出。

##### 5. 多证券运行与模型边界

```python
symbols = ["600519.SH", "000001.SZ", "601318.SH"]
results = [backtest_ma(s)[1] for s in symbols]
print(pd.DataFrame(results).to_string(index=False))
```

改变样本或参数后，不沿用上一组输出。应作样本外区间与参数敏感性检查，记录是否只在少数组合上好看。多次调参选择最好结果本身也会引入偏差。

开盘价是历史观测，不是成交保证；一字涨停、停牌、成交量不足与价格冲击可能阻止交易。前复权数据减少机械跳变，但不替代公司行为与现金流账本。卖出税费、过户费、最低佣金等按证券、券商和生效日期另建规则，不把旧印花税数字当作今天费率。

##### 6. FAQ

**Q：1. 异常高的回测收益应先检查哪里？**

**A：** 先查信息与收益区间、成交价和样本选择，包括新仓是否赚到了建仓前收益。前视只是可能原因之一，不能断言某个固定比例的错误都来自它。

**Q：2. 费率参数能直接套实盘吗？**

**A：** 示例是统一比例近似，实际买卖费用、滑点、最低收费及税费须分方向和日期确认。不能用一个fee值声称已经完整模拟所有成本。

**Q：3. 换成5分钟线就得到分钟策略了吗？**

**A：** 数据可按目标周期查询，但还需重新定义交易时段、日界、T+1约束与年化尺度。不能只改period还沿用250作为每年bar数量。

##### 7. 小结

用已知信息生成信号，再让仓位、收益区间和成本落在同一时间轴上，是回测可信度的起点。完整代码仍是教学模型，成交约束、历史样本和成本规则需要另外验证。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第133行｜想用 AI 写量化策略？先给它一个好用的数据接口

标题：让AI写量化代码前，先写清数据合同与验证规则

摘要：保留两种数据接入完整示例、方法说明、提示词和项目上下文，强调字段核对、代码审查和研究边界，不承诺一次运行成功。

正文：

**一句话回答：** AI生成代码是否可靠，取决于需求、接口说明、实际字段和验证步骤是否明确。统一命名与批量方法能减少映射工作，却不能保证模型不会猜错；给出数据合同、检查输出并作独立研究，比承诺“告诉AI就能直接跑”更有意义。

##### 1. 把数据接口看成有边界的工具

ChatGPT、Claude、Cursor或Codex可以辅助实现取数和策略代码，但它们不会自动知道当前安装版本、服务权限和每个市场的字段。看似合理的函数名、返回列和日期区间都需要核对，不能把生成文本当作真实执行记录。

例如某个AkShare历史接口使用stock_zh_a_hist，行情示例用stock_zh_a_spot_em，表格可能带“收盘”“成交量”等列。另一个SDK使用分层方法和英文OHLC列。这是接入结构的差别，既不证明所有AkShare端点都一样，也不证明统一接口的调用一定成功。

AI容易出错的对象包括：猜函数名、把中文列当英文列、把百分数当小数、忽略批量返回形式、拿自然日理解交易bar数量，以及让异常处理吞掉失败。把这些条件直接写进项目说明，可以减少含糊之处；减少含糊不等于完成验证。

##### 2. 用同一需求观察两种实现路径

教学任务是：从当前A股快照筛选涨幅大于5%、成交额大于3亿元的证券，再取得近期日线计算MA20，列出最新价格高于MA20的候选。它是一份筛选定义，不是交易建议，也不意味着满足条件的股票未来表现更好。

###### AkShare形式的完整教学示例

```python
import akshare as ak
import pandas as pd
import time

# 获取全市场行情
df = ak.stock_zh_a_spot_em()

# 筛选
df["涨跌幅"] = pd.to_numeric(df["涨跌幅"], errors="coerce")
df["成交额"] = pd.to_numeric(df["成交额"], errors="coerce")
candidates = df[(df["涨跌幅"] > 5) & (df["成交额"] > 3e8)]

# 获取 K 线并计算 MA20
results = []
for _, row in candidates.iterrows():
    code = row["代码"]
    try:
        kdf = ak.stock_zh_a_hist(symbol=code, period="daily",
                                  start_date="20260801", adjust="qfq")
        if kdf is not None and len(kdf) >= 20:
            kdf["close"] = pd.to_numeric(kdf["收盘"])  # ← 这里经常出错
            ma20 = kdf["close"].rolling(20).mean().iloc[-1]
            if kdf["close"].iloc[-1] > ma20:
                results.append({"code": code, "close": kdf["close"].iloc[-1],
                                "ma20": ma20})
    except Exception as e:
        print(f"Error: {code} - {type(e).__name__}")
    time.sleep(0.5)

print(pd.DataFrame(results))
```

这里的start_date=20260801是固定示例日期，不代表运行当天“最近20个交易日”的自动起点；若返回不足20个观测，代码会跳过。先查看当前端点字段和日期覆盖，必要时明确请求区间。sleep(0.5)只是节奏示例，不保证不会限流或被上游拒绝。

这段采用逐候选循环，不能由这一段推断该工具所有能力都没有批量或错误处理。异常只输出证券与类型，不展示完整敏感请求；失败项还应另存列表，不能因为循环走完就当作全部历史已取得。

###### QuantDash形式的完整教学示例

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()

# 获取全市场行情
df = qd.quotes.get(universes="CN_Stock", to_dataframe=True)

# 筛选
candidates = df[
    (df["ext.change_pct"].astype(float) > 0.05) &
    (df["amount"].astype(float) > 3e8)
]
symbols = candidates["symbol"].tolist()
print(f"筛选出 {len(symbols)} 只")

# 批量获取 K 线
dfs = qd.klines.batch(symbols, period="1d", count=25,
                       adjust="forward", to_dataframe=True)

# 计算 MA20 并筛选
results = []
for sym, kdf in dfs.items():
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    if len(kdf) < 20:
        continue
    ma20 = kdf["close"].rolling(20).mean().iloc[-1]
    if kdf["close"].iloc[-1] > ma20:
        results.append({"symbol": sym, "close": round(kdf["close"].iloc[-1], 2),
                         "ma20": round(ma20, 2)})

print(pd.DataFrame(results))
```

这一路径以当前CN_Stock池、ext.change_pct的小数涨跌幅和amount金额作粗筛，使用batch取得25根前复权日线。MA20至少需要20个有序价格点；这里按trade_date排序，不依赖返回的行顺序。

先核对所用字段存在、类型可转数字，以及候选为空或部分批量失败时如何处理。材料中的另一个字段名change_rate不能未经核验直接视为此快照合同，所以示例统一采用已给出的ext.change_pct。函数名称更整齐，不代表能跳过字段检查。

##### 3. 比较接入步骤，而不是排名AI能力

| 比较维度 | 逐候选示例 | 批量SDK示例 | 还需验证 |
| --- | --- | --- | --- |
| 返回列 | 示例中有中文字段映射 | OHLC英文列、快照扩展列 | 当前版本与具体端点 |
| 日期范围 | 固定start_date | count指定bar数量 | 覆盖是否满足问题 |
| 批量组织 | 显式循环与等待 | batch返回代码到表格的映射 | 部分失败与额度 |
| 错误处理 | 捕获类型并保留失败 | 检查SDK异常及返回清单 | 不静默吞错 |
| 可运行性 | 依赖版本和字段 | 同样依赖环境与权限 | 实际执行记录，而非推测 |

本文没有运行两套代码，没有做受控模型对比，也不声称某个方案“基本一次跑通”或保证更高原创准确率。代码行数受到校验和错误处理深度影响，短不一定可靠，长也不必然复杂。

##### 4. 方法层次帮助组织上下文，但不能据此发明方法

```text
qd.klines.get(...)          单证券K线
qd.klines.batch(...)        批量K线
qd.quotes.get(...)          当前行情
qd.depth.get(...)           盘口
qd.depth.batch(...)         批量盘口，须核对接口与权限
qd.instruments.get(...)     标的信息
qd.klines.intraday(...)     当日分时
```

这些是材料所列方法的说明性清单，不是可直接执行的完整调用。命名规律可以帮助阅读，但看到get不能自行猜出任何对象都存在batch；每个名称和参数应来自当前资料。与之相同，AkShare里出现stock_zh_a_hist也不能据名称推断实时或其他市场函数，必须查看具体接口。

```text
AkShare材料示例方法：
ak.stock_zh_a_hist(...)
ak.stock_zh_a_spot_em(...)
ak.stock_us_daily(...)
ak.stock_hk_spot_em(...)
```

统一参数风格减少重复学习，但“相似”不是“所有参数通用”。单证券、批量和分时各自的输入、周期、返回类型及权限都可能不同；把period、count、adjust随意复制给每个方法，仍可能产生参数错误。

##### 5. 五类常见接入问题逐项写进合同

| 问题 | 需要给AI的约束 | 输出后如何核查 |
| --- | --- | --- |
| 收盘列叫收盘还是close | 指明端点与实际schema | 打印脱敏列清单并检查 |
| 最近20天从哪天开始 | 说明要20根均线观测还是20收益区间 | 核对交易日、数量与末端日期 |
| 是否可批量 | 给出已确认的方法与返回类型 | 对账请求代码与成功代码 |
| 限流如何处理 | 指定并发和有界重试 | 区分429、权限与参数错误 |
| 涨跌幅用5还是0.05 | 标注单位和阈值 | 用已知样本人工核对 |

只提供open、high、low、close、volume、amount还不够：快照、K线和元数据的schema不同，字段缺失与市场差异也应写明。不要因为部分列统一，就让AI认为所有数据表永远有完全相同的列。

##### 6. 对话里的需求说明示例

下面文字是文章中的提示词示例，本次任务不会把它发给另一个模型或执行：

```text
使用Python与QuantDash SDK编写一个研究用扫描脚本。
1. 用quotes.get(universes="CN_Stock", to_dataframe=True)取当前快照。
2. 按成交额大于5亿元、涨幅大于3%筛选，涨幅单位为小数。
3. 对候选批量取最近30根日线，前复权，按trade_date排序。
4. 研究RSI14小于30且最新价高于MA20的条件。
5. 输出CSV，并保留缺字段、空结果、短样本和失败代码清单。
依赖quantdash、pandas。Key由QUANTDASH_API_KEY读取。
请先说明RSI平滑定义，不猜测SDK提供某个技术指标方法。
仅生成代码，实际调用和回测由使用者另外核验。
```

30根日线是示例数据窗口，对不同RSI初始化方法可能需要更长预热。两个条件能否同时满足，由数据决定，不能让生成器为了返回结果悄悄改阈值。

##### 7. 项目上下文应记录真实合同

在编程工具项目里，可以维护说明文件，内容例如：

```text
文件示例：CONTEXT.md
数据源使用QuantDash；初始化从QUANTDASH_API_KEY读取凭据。
常用调用由当前已核验文档提供：
quotes.get(universes="CN_Stock", to_dataframe=True)
klines.get(symbol, period="1d", count=N, adjust="forward", to_dataframe=True)
klines.batch(symbols, period="1d", count=N, adjust="forward", to_dataframe=True)
depth.get(symbol)
klines.intraday(symbol, period="1m", to_dataframe=True)
K线常见列：trade_date/open/high/low/close/volume/amount。
快照扩展列与其他市场字段须分别检查，不能假定所有schema一致。
标准代码示例：600519.SH、AAPL.US、00700.HK。
批量返回需逐代码对账；错误不要静默当空结果。
```

这里纠正了港股前导零格式，使用00700.HK。上下文文件要随版本、字段与权限更新；AI读到文件不会自动保证遵守，也不会替项目运行测试。应由代码校验、版本控制和人工审查共同验证。

##### 8. 把策略迭代拆成可检查的变更

| 轮次 | 研究修改 | 必须重新检查 |
| --- | --- | --- |
| 基线 | 双均线状态与成交规则 | 信息时点和净值定义 |
| 过滤 | RSI14小于70才允许入场 | RSI定义、预热和样本数 |
| 退出 | 以2倍ATR作风险阈值 | ATR口径、价格路径与执行 |
| 批量 | 多证券重复评价 | 当时成分和失败样本 |
| 参数 | 比较(5,20)、(10,30)、(20,60) | 样本外与多次选择偏差 |

每次修改都保留前后版本和测试记录，特别是异常处理是否被覆盖、列是否错位和前视是否进入。不能因为修改只花很短时间，就断言结果已通过金融研究验证；也不按编程速度推导策略收益。

AI可以辅助从需求、取数、表格处理走到策略代码，但Python、数据合同、交易规则和统计检验仍是使用者必须理解的部分。接口一致性减少一些机械映射，不会把研究门槛自动降低某个固定百分比，也不会消除错误。

##### 9. 小结

先给AI真实、有限、可核验的工具说明，再审查每次生成的代码和数据。保留方法、字段、单位、日期和失败路径，比让模型猜一套“看起来合理”的接口更有效；生成完成始终不等于运行成功或策略有效。

##### 10. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-15_1500_D_csdn -->
#### CSDN

来源：Sheet2 第186行｜选择 A 股行情 API 前，先核对这 10 个问题

标题：接入A股行情API前的十个核对问题与验收表

摘要：覆盖数据类型、市场、周期、复权、批量、schema、凭据、重试、质量和版本，保留对账与HTTP示例，不猜测域名。

正文：

**一句话回答：** 数据能返回只是起点，真正影响研究的是字段、时间、复权、批量与失败语义。把十项要求变成验收表，再用同一组证券和日期核对，比只看价格或功能数量更可复查。

##### 1. 需要快照、K线还是逐笔

快照描述采样时刻，K线压缩周期内OHLCV，逐笔和完整委托包含更细事件，三者不能互相代替。材料提到约3秒快照和五档盘口，不意味着当前固定时延、毫秒级逐笔或完整委托流。需求应写清频率、时间戳和允许延迟。

##### 2. 市场与资产范围

600519.SH、000001.SZ、430047.BJ、00700.HK、AAPL.US展示了市场后缀，不保证每个证券在任意时间都可用。验收至少覆盖沪深北、所需ETF和停牌/新上市等边界对象；当前池与完整历史退市样本分别核对。

##### 3. 周期与历史深度

材料列出1m、5m、15m、30m、60m、1d、1w、1M，并涉及季年周期；具体方法和市场支持仍应核验。遇到注释里出现与主文档不一致的10m，不应未经验证就加入可用集合。

周期合法不等于历史从上市首日完整覆盖。检查count上限、时间边界的毫秒单位、实际首尾日期与缺口，不能靠“支持历史K线”推断全部年份都在。

##### 4. 显式固定复权

前复权、后复权、不复权与差值调整对应不同问题。研究代码明确传adjust并记录取得日期、事件定义和锚点；省略参数可能交给服务端默认处理，不是客户端永久固定默认值。

复权能处理部分机械价格变化，不能自动重建分红现金流、历史股本或交易账户。对外报告只写“使用日线”不足以复现计算。

##### 5. 批量之后必须对账

```python
from quantdash import QuantDash

client = QuantDash()
requested_symbols = ["600519.SH", "000001.SZ"]
result = client.klines.batch(requested_symbols, period="1d", count=20,
                            adjust="forward", to_dataframe=True)
missing = set(requested_symbols) - set(result)
if missing:
    print("未返回:", sorted(missing))
empty = [symbol for symbol, table in result.items() if table.empty]
print("空表:", empty)
```

自动分批和并发不等于全成功，也不代表无限额度。历史默认每批100之类数字要随实际版本核对；对账请求集合、返回集合与空表后，再判断覆盖是否满足需求。

##### 6. 输出结构与计算栈

检查原始毫秒时间戳、本地交易日期/时间、symbol及可选名称、OHLC、volume、amount，以及空返回时schema是否稳定。to_dataframe只转换结构，不证明字段语义完全统一。

REST可能是列式JSON，快照可能是对象数组；分钟和日线时间列也可能不同。跨市场成交额为0或缺失时，要区分未提供与真实无成交，不能盲填或直接排名。

##### 7. 凭据只去已核验服务

```bash
: "${QD_REST_BASE:?需要已核验的REST HTTPS基址}"
: "${QUANTDASH_API_KEY:?需要受保护Key}"
curl --fail-with-body --silent --show-error --get \
  -H "X-API-Key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbols=600519.SH' \
  "${QD_REST_BASE%/}/v1/quotes"
```

QD_REST_BASE是此示例自定义配置名，不宣称SDK使用它。基址和路径要从当前接入说明确认，不把其他产品域名猜换为一个新地址。Key放环境或密钥服务，不进Git、公开URL、截图和日志。

##### 8. 超时、重试和限流

401检查凭据，403核对权限，400修参数；429按照服务端规则等待并降速，部分5xx、连接和超时才进入有限重试。SDK内部与外层重试预算要合并计算，不能无限叠加。

默认30秒、3次等材料描述不作为永不改变的契约，当前参数应按版本确认。最终失败必须保留原因和业务对象，不把超时后的空结果写成成功。

##### 9. 用小型金样本反复验收

选多个交易日与资产，检查low不高于open/close且high不低于它们，成交量非负、时间戳与交易日对应。除权日同时比较调整与原始序列，并检查重复、倒序、零成交、缺失和历史覆盖。

可以与另一个获授权来源抽样核对，但不同字段口径要先统一；发现差异不直接投票判断真伪。每次SDK或上游版本变化都需要回归，不能以一次验收代替长期质量记录。

##### 10. 文档与版本可追溯

保存包版本、Python兼容范围、文档与接口定义的实际取得版本。功能相同不代表包版本号相同，不把历史包0.1.4或Python3.9描述直接改成新产品当前承诺；具体SDK方法和REST路径也不凭名称猜测。

还要核对数据授权、缓存期限、展示和再分发范围。个人研究、公司内部服务和公开产品是不同用途，技术可调用不代表合同自动允许全部用途。

| 验收维度 | 必须保存 |
| --- | --- |
| 数据类型 | 快照/K线/分时/盘口/逐笔区分 |
| 刷新 | 频率、事件与响应时间、交易时段 |
| 市场 | 交易所、资产、代码与边界样本 |
| 历史 | 请求与实际起止、根数和缺口 |
| 价格 | 前/后/不复权及锚点、版本 |
| 工程 | 批量、分页、配额、超时与重试 |
| 质量 | 缺失、停牌、异常与修订记录 |
| 授权 | 存储、展示和再分发条款 |

##### 11. FAQ

**Q：1. 只按请求次数能判断额度是否够回测吗？**

**A：** 不能。还需结合每批代码数、历史根数、市场与功能范围，按实际计量规则估算有效数据量；先用目标负载核对，不承诺固定免费覆盖。

**Q：2. 有SDK就一定比直接REST更适合吗？**

**A：** 不一定。SDK便于pandas和统一异常，REST便于非Python服务或自行控制HTTP。关键是同一字段合同与可追溯版本，而不是工具标签。

##### 12. 小结

十项核对把数据、工程和使用范围拆成可验证的问题。记录真实样本与失败原因，接口选型才有可复查依据；本文不提供供应商收益或稳定性保证，也未实际调用这些示例。

##### 13. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-15_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第137行｜2026 年用 Python 获取 A 股股票数据的 3 种方式（附完整代码）

标题：Python读取A股数据的三类接入方式：完整示例与字段比较

摘要：保留AkShare、Tushare及QuantDash取数与复权代码、盘口分时和均线模板，用接口范围和数据语义比较，不继承营销性能结论。

正文：

**一句话回答：** 聚合工具、平台API和行情SDK提供不同接入路径，但它们不是互斥或天然分出高低的分类。先用相同证券、日期、复权和输出目标比较，再分别确认凭据、权限、字段与使用授权。

##### 1. 方式一：聚合工具的具体端点

```bash
pip install akshare
```

AkShare、efinance等工具可封装不同公开数据端点，各端点取得方式、更新、字段和限制可能不同。不能把整个项目简化成一种永不变化的数据来源，也不由“开源”推断商业使用授权。

```python
import akshare as ak
# 获取贵州茅台的日 K 线（前复权）
df = ak.stock_zh_a_hist(
    symbol="600519",
    period="daily",
    start_date="20260101",
    end_date="20260828",
    adjust="qfq"
)
print(df.head())
```

这里用600519的20260101至20260828作固定历史示例，不是本次新运行或当前日期范围。返回若采用“日期、开盘、收盘”等中文列，应核对当前schema后显式映射，不让后续指标默认它已有close和volume。

```python
# 获取全部 A 股实时行情
df_all = ak.stock_zh_a_spot_em()
print(f"共 {len(df_all)} 只股票")
print(df_all[["代码", "名称", "最新价", "涨跌幅", "成交额"]].head(10))
```

快照和历史是不同端点。字段转数字、单位、缺失、服务限制与上游变化都要逐项测试；等待和并发应按实际规则设置，不能笼统声称不加sleep就一定被封或某种工具永远没有批量能力。

##### 2. 方式二：Tushare平台接口

```bash
pip install tushare
```

```python
import os
import tushare as ts

pro = ts.pro_api(os.environ["TUSHARE_TOKEN"])
```

Token从受保护环境读取，不写进代码、截图或仓库。平台提供正式接口，不等于每类数据的来源、商业授权和可用性已自动证明；金融属性、财务和行情能力应按当前具体接口核验。

```python
# 获取贵州茅台日线
df = pro.daily(ts_code="600519.SH", start_date="20260101", end_date="20260828")

# 注意：返回数据是倒序的（最新的在前面）
df = df.sort_values("trade_date")
print(df.head())
```

材料中的daily例子为不复权日线，并显式排序trade_date。若需要调整价，可将同区间因子按日期合并：

```python
# 拉复权因子
adj = pro.adj_factor(ts_code="600519.SH", start_date="20260101", end_date="20260828")
adj = adj.sort_values("trade_date")

# 合并并计算前复权价
df = df.merge(adj[["trade_date", "adj_factor"]], on="trade_date", validate="one_to_one").sort_values("trade_date")
if df.empty or df["adj_factor"].iloc[-1] == 0:
    raise ValueError("复权因子数据不足或锚点无效")
df["close_adj"] = df["close"] * df["adj_factor"] / df["adj_factor"].iloc[-1]
```

这里以区间末因子作锚点，复现所选比例调整定义；因子必须是该供应商定义的累计体系，不能和单次事件比率混用。仅调整close不代表open/high/low也已相同处理，画OHLC图或策略计算时应对所有相关价格列使用一致规则。

实时、历史、财务及批量等能力可能有不同权限和限制，不能沿用旧积分门槛或每分钟次数作为当前契约。合并后还须检查缺失日期和因子值，不能把成功merge当作全年数据完整。

##### 3. 方式三：统一行情SDK的单证券与调整口径

```bash
pip install quantdash
```

```python
from quantdash import QuantDash
qd = QuantDash()  # 自动读取配置好的 API Key
```

QuantDash客户端由QUANTDASH_API_KEY读取凭据。统一方法减少一些多端点映射工作，但不提供“正式API因此永远稳定”的推论；当前权限、接口字段与超时仍须核对。

```python
# 获取贵州茅台日 K 线（前复权，最近 60 根）
df = qd.klines.get("600519.SH", period="1d", count=60,
                    adjust="forward", to_dataframe=True)
df = df.sort_values("trade_date").reset_index(drop=True)
print(df.head())
```

OHLC英文列利于pandas操作，日期仍应排序并确认样本长度。请求60根不等于60个自然日，也不保证覆盖任意上市历史。

```python
# 前复权（指定研究口径）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="forward", to_dataframe=True)

# 后复权（不同锚点的调整口径）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="backward", to_dataframe=True)

# 不复权（核对历史实际价格，限价另查有效元数据）
df = qd.klines.get("600519.SH", period="1d", count=60, adjust="none", to_dataframe=True)
```

比例前复权、后复权与不复权保留不同参考口径；材料还提及加法调整，适用场景与参数应按当前方法确认。后复权不等于已经计算全部分红再投和税费的“真实账户收益”，不复权也不能单凭日线自动判定当时涨跌停。

##### 4. 单只、市场池与批量历史

```python
# 单只股票
quote = qd.quotes.get(symbols=["600519.SH"], to_dataframe=True)

# 全部 A 股（一行搞定）
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"共 {len(all_cn)} 只")
```

市场池是当前观察范围，单证券可用不代表整个市场池有权限。数量随市场和覆盖变化，不能从打印总数推导完整退市历史。

```python
symbols = ["600519.SH", "000001.SZ", "300750.SZ", "601318.SH", "002594.SZ"]

# 5 只票一次搞定，SDK 自动并发
dfs = qd.klines.batch(symbols, period="1d", count=60,
                       adjust="forward", to_dataframe=True)
for sym, df in dfs.items():
    print(f"{sym}: {len(df)} 根 K 线")
```

以代码为键的表格仍需对账失败和空结果，不能从进度结束推断所有证券齐全。最大并发、分组大小与重试行为随版本和账户核对，不把“原生batch”当作无限吞吐。

##### 5. 五档盘口与当日分钟线

```python
depth = qd.depth.get("600519.SH")
if all(depth.get(key) for key in ("bid_prices", "bid_volumes", "ask_prices", "ask_volumes")):
    print(f"买一: {depth['bid_prices'][0]} × {depth['bid_volumes'][0]}")
    print(f"卖一: {depth['ask_prices'][0]} × {depth['ask_volumes'][0]}")
else:
    print("当前缺少可核验的第一档报价")
```

盘口按材料其他示例的字典数组结构读取，而不是混用未核验的depth.bids对象属性。空档和长度需要检查；买卖一档是可见未成交挂单，不是逐笔成交。

```python
# 获取日内1分钟线
df_1m = qd.klines.intraday("600519.SH", period="1m", to_dataframe=True)
print(f"今日 {len(df_1m)} 根 1 分钟 K 线")
```

日内分时面向当日分钟走势，不能凭同名接口推断全部市场相同覆盖。分钟bar也无法还原内部逐笔顺序，实时快照与逐笔行情需要分开。

##### 6. 按维度比较，而不是给工具贴固定标签

| 维度 | 聚合端点示例 | 平台API示例 | 统一SDK示例 |
| --- | --- | --- | --- |
| 数据来源 | 查看具体上游和授权 | 查所用数据类别来源 | 查市场数据来源与范围 |
| 凭据 | 各端点条件不同 | Token及功能权限 | API Key及功能权限 |
| 费用 | 按当前条款 | 按当前权限计量 | 按当前权限计量 |
| 实时 | 核验快照节奏 | 核验所需接口 | 快照不等于逐笔 |
| 批量 | 看实际端点 | 看实际端点 | batch仍需对账 |
| 复权 | 核对参数与公式 | daily与因子示例 | adjust及锚点 |
| 稳定性 | 持续观察而非品牌推断 | 同样需要负载证据 | 同样需要负载证据 |
| 周/月 | 核对直接返回或合成 | 核对周期与切分 | 核对period与覆盖 |
| 盘口 | 确认深度与时点 | 确认深度与时点 | 五档材料不推导十档 |
| 分钟 | 核对市场与历史长度 | 核对市场与历史长度 | 日内与历史分开 |
| 多市场 | 逐类核验 | 逐类核验 | 统一代码仍有时区币种差异 |

这张表保留比较问题，不宣称各工具的所有接口都有同一能力。尤其财务报表、交易执行和再分发不应由行情方法名推断，需求不同就要重新建立验收清单。

##### 7. 从需求到候选方案

学习或一次性研究可以重视安装、字段和可复现样本；财务与基本面研究应核对相应报表及历史版本；长期行情任务则更重时效、失败恢复、批量和存档。它们是评估维度，不是某个品牌对所有场景最优的结论。

选择前用同一套证券和区间作验证，保留错误码、字段、延迟分位数、缺项与实际有效成本。不以历史价格、积分或免费数量作当前承诺，也不把没有新执行记录的示例写成“全部跑通”。

##### 8. 获取、均线与状态输出模板

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()

# 获取数据
df = qd.klines.get("600519.SH", period="1d", count=120,
                    adjust="forward", to_dataframe=True)

# 显式排序后计算均线
df = df.sort_values("trade_date").reset_index(drop=True)
if len(df) < 60:
    raise ValueError("历史不足60根，不能比较MA60")

# 计算均线
df["ma5"] = df["close"].rolling(5).mean()
df["ma20"] = df["close"].rolling(20).mean()
df["ma60"] = df["close"].rolling(60).mean()

# 最新状态
latest = df.iloc[-1]
trend = "多头排列" if latest["ma5"] > latest["ma20"] > latest["ma60"] else "非多头"
print(f"600519.SH 最新收盘: {latest['close']:.2f}")
print(f"MA5={latest['ma5']:.2f}  MA20={latest['ma20']:.2f}  MA60={latest['ma60']:.2f}")
print(f"均线状态: {trend}")
```

该模板只取数据、计算MA5/20/60并打印状态，没有实际画图，也没有交易撮合。需要作图可另使用已验证的绘图库和日期轴，但不能将这里的打印称为完成了图表输出。没有新行情或策略结果在本文被执行得到。

##### 9. 小结

三类方式都需要对当前接口负责：凭据、数据范围、复权、单位、错误与授权。把同一问题用一致输入比较，比以行数、类别或未经复核的性能数字下结论更有价值。

##### 10. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
