# Tushare 每分钟调用超限怎么办：限速、退避和批量完整性检查

**一句话回答：** 先确认 Tushare 当前接口的权限与频次规则，按配额限制请求并对临时故障作有上限的退避；若采用 QuantDash 行情 SDK，可利用已有的429/5xx重试与批量并发接口减少重复代码，但仍要控制总速率、检查缺失标的，不能把重试当成无限调用权限。

## 1. 超限不是增加重试次数就能解决的

循环请求几百只股票时，Tushare 可能提示“每分钟最多访问N次”等限制。不同接口的频次和数据权限与账户条件有关，应查看当前官方规则及实际响应。文本限频提示不必然以标准HTTP 429形式出现，不能仅凭一个状态码判断所有请求。

手工循环通常还要承担三件事：限制单位时间请求数、为临时错误安排退避、保存未完成标的以便之后补齐。如果循环里只有固定 `sleep`，多个任务一起跑仍可能超额；如果所有错误都重试，非法参数和无权限也会被反复发送。

SDK 内置重试有助于减少样板代码，但它只处理已定义的瞬时故障。持续超配额时，正确措施是降低负载、等待配额窗口或核对实际授权，而不是用更高并发和更多重试硬撑。

## 2. 先明确一套有限的请求策略

处理原有任务时，先记录触发限制的接口、调用规模、账户适用的频次及其他并行任务。凭证和请求头不进入日志。明确鉴权失败和参数错误应停止，限频按服务规则等待，网络或服务端暂时错误才进入有限重试。

| 维度 | Tushare 任务中应核对 | QuantDash SDK 的对应机制 |
| --- | --- | --- |
| 限额 | 具体接口与账户条件下的频次 | 账户实际速率及数据权限，仍有上限 |
| 暂时故障 | 按当前客户端能力安排有界重试 | 提供429/5xx指数退避与jitter机制 |
| 次数 | 在调用层明确总预算 | `max_retries`，给定SDK契约默认3，可配置 |
| 多标的 | 循环、调度与缺失记录需要管理 | `klines.batch` 分块并发，`max_workers`可调 |
| 限频识别 | 根据实际错误结构判断 | `RateLimitError` 及 `code/status_code` |

指数退避意味着连续失败时逐步延长间隔；jitter 是给等待时间加入随机扰动，减少多个请求同时醒来再次拥堵。它们不保证成功，也不增加账户额度。SDK行为仍应对照安装版本验证，不能只凭一张表推定所有客户端完全一致。

## 3. 用明确参数发起五标的批量请求

下例保留250根前复权日线、五个股票代码、`max_workers=5`、`max_retries=5` 和30秒超时。真实Key从环境读取；显式 `api_key="your-api-key"` 是可用的参数形式，但不要在仓库里填入真实值。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash, RateLimitError, AuthenticationError, BadRequestError
import pandas as pd


def normalize_batch(result):
    # 返回契约应按所安装SDK核对；适配显式支持的两种数据容器
    if isinstance(result, dict):
        return result
    if isinstance(result, pd.DataFrame):
        if "symbol" not in result.columns:
            raise ValueError("合并表缺少symbol，不能推定标的身份")
        return {str(symbol): part.copy()
                for symbol, part in result.groupby("symbol", sort=False)}
    raise TypeError("不支持的批量返回结构，停止处理")


def safe_status(label, error):
    print(label, "code", getattr(error, "code", None),
          "status_code", getattr(error, "status_code", None))


def fetch_batch(client, symbols):
    try:
        result = client.klines.batch(
            symbols, period="1d", count=250,
            adjust="forward", to_dataframe=True, max_workers=5,
        )
    except RateLimitError as error:
        safe_status("重试后仍限频：保留任务，停止本轮请求", error)
        return {}, list(symbols)
    except AuthenticationError as error:
        safe_status("鉴权不通过：修复凭证后再处理", error)
        return {}, list(symbols)
    except BadRequestError as error:
        safe_status("参数不合法：核对请求后再处理", error)
        return {}, list(symbols)
    mapping = normalize_batch(result)
    accepted, missing = {}, []
    required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
    for symbol in symbols:
        frame = mapping.get(symbol)
        if (not isinstance(frame, pd.DataFrame) or frame.empty
                or not required.issubset(frame.columns)):
            missing.append(symbol)
            continue
        if "symbol" in frame.columns and not frame["symbol"].astype(str).eq(symbol).all():
            missing.append(symbol)
            continue
        accepted[symbol] = frame.copy()
    return accepted, missing


if __name__ == "__main__":
    af = QuantDash(max_retries=5, timeout=30.0)
    symbols = ["600519.SH", "000001.SZ", "601318.SH", "000333.SZ", "600036.SH"]
    data, pending = fetch_batch(af, symbols)
    print("收到记录的标的", sorted(data))
    print("仍需核对或补取", pending)
    print("每个标的返回行数", {s: len(k) for s, k in data.items()})
```

代码兼容字典分标的表与带 `symbol` 的合并表，不将两者混称为同一种返回类型；实际客户端约定应在接入时确认。非预期返回结构会显式失败，不试图猜测。成功返回的行数也需要检查，250是请求窗口，不保证所有股票都有250根历史。

分块隔离的意义是部分失败时可能保留其他成功分块，不是整个批次天然完整。上例将没有有效结果的标的单独放入 `pending`，后续在符合限频策略的时间补取；不能把重跑整个批次当作唯一恢复方式。

## 4. 单次快照也要有失败出口

```python
af = QuantDash(max_retries=5, timeout=30.0)
try:
    quote = af.quotes.get(symbols="600519.SH")
    print("快照请求完成，仍需按返回契约检查记录")
except RateLimitError as error:
    print("限频未恢复，应按规则等待",
          "code", getattr(error, "code", None),
          "status_code", getattr(error, "status_code", None))
```

默认3次重试、`max_retries=0` 关闭、示例调为5次，都是该SDK接口契约中的配置方式。这里的次数是重试预算，不应不加区分地当作总请求数或端到端时长。每次请求的超时与多次退避叠加后，总耗时可能超过30秒，任务还需要独立的总时间预算。

若调用外层再套一个重试循环，实际请求次数会被放大；多个任务共用一个Key，也应共享速率预算。不要一边调高 `max_workers`，一边无限增大 `max_retries`，然后把持续超限称为短时抖动。

## 5. 上线前还需要核对哪些边界

并发上限不等于请求速率，单次分块大小、响应时间和其他调用都会影响单位时间负载。`max_workers=5` 是明确展示的参数，不是所有账号都适用的最优值。应从保守规模开始，根据真实错误和服务规则调整。

保存请求参数、标的清单、成功与缺失状态，有助于只补取缺口。历史缓存也应记录复权方式、日期和数据版本，不能为了减小请求量混用不同口径。本文只检查基础结构，没有把返回有效等同于每个价格都已完成质量审计。

行情迁移不覆盖财务三大表、龙虎榜及其他参考数据需求，这些仍应通过原有经过验证的接口维护。没有理由因为日线改用另一套SDK就删除这些依赖。本文未实际调用任一服务，也不承诺当前免费额度、套餐速率或性能。

## 6. 常见问题 FAQ

**Q：1. 换成 QuantDash 就没有频次限制了吗？**

**A：** 仍有限额。内置退避只让临时429或服务端错误的处理更集中，持续超额必须减少负载并遵守账户权限，不能把自动重试当作不限量调用。

**Q：2. 默认重试几次，可以关闭吗？**

**A：** 该SDK约定默认为3次，`QuantDash(max_retries=0)` 可关闭，示例用5次。具体重试状态、等待细节与版本行为应按安装版本核验，不能依赖无限重试实现任务完成。

**Q：3. 批量取数还要自己写线程池吗？**

**A：** `klines.batch` 已提供分块并发，通常用 `max_workers` 控制即可。你仍要管理总任务频率、缺失清单和恢复时间，不必再叠加另一层高并发。

**Q：4. 如何区分限频、鉴权和参数错误？**

**A：** 用对应的 `RateLimitError`、`AuthenticationError` 和 `BadRequestError` 分支，再记录必要的 `code/status_code`。常见429对应限频、401对应鉴权，但不要解析完整异常字符串替代类型判断，也不要盲目重试后两类错误。

## 7. 小结

限频治理需要限速、有限退避、部分结果记录和明确的失败出口。SDK可以减轻实现负担，研究任务仍必须对负载、返回完整性和数据质量负责，才能避免“请求结束”被误记为“全部取数成功”。

## 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
