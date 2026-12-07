# 为行情取数增加本地 Parquet 缓存：键、有效期与批量一致性

**一句话回答：** 用完整请求参数生成缓存键，命中且未过期时读 Parquet，未命中时才请求 QuantDash 并原子保存。单只和批量必须采用相同的有效期规则；“最近 N 根”会随日期推进，复权和历史修订也会改变结果，因此缓存不是永久不变的真实行情。

## 1. 缓存解决重复请求，不改变数据定义

调试时多次使用同一证券、周期和复权参数，重复联网会增加等待与请求量。读穿透缓存把已经取得的数据保留在本地，后续满足同一键与有效期的请求可以复用文件。

但历史日线也可能修订，前复权基准还可能随公司行为变化。当日未收线的 K 线更不能视为固定历史。缓存必须明确“在什么条件下可以复用”，不能把文件存在直接等同于当前数据有效。

还应区分缓存与研究快照：缓存服务于重复访问和刷新；研究快照服务于记录一次确定版本。长期复现可以保留带参数、时间和哈希的快照，不应完全依赖会过期或被清理的缓存目录。

## 2. 定义完整缓存键和存储格式

示例需要 Parquet 引擎，先声明依赖和运行时凭据：

```bash
pip install quantdash pandas pyarrow
export QUANTDASH_API_KEY="your-api-key"
```

缓存键保留接口、证券、周期、复权、数量与请求日。请求日仅用于隔离“最近 N 根”缓存，不是传给行情接口的历史截至日期。

```python
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import time
import uuid
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
CACHE_DIR = Path("./quantdash_cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def cache_path(symbol, period, adjust, count, request_day=None):
    if request_day is None:
        request_day = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    key = {
        "method": "klines.get", "symbol": symbol,
        "period": period, "adjust": adjust,
        "count": count, "request_day": request_day,
    }
    encoded = json.dumps(key, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{digest}.parquet"
```

| 键的组成 | 为什么需要 |
| --- | --- |
| `symbol` | 不同证券的数据不能互换 |
| `period` | 日线与分钟线范围不同 |
| `adjust` | 不同复权口径改变价格定义 |
| `count` | 最近记录数量影响结果 |
| `request_day` | 避免跨日把旧的最近窗口冒充新窗口 |
| 方法名 | 区分不同数据能力的结果 |

本例固定 `to_dataframe=True`，因此没有再把输出形式做成可变参数。若增加起止时间、字段过滤或其他影响结果的参数，也应纳入键。不同授权或数据范围的账户应隔离目录，不把真实 API Key 写入文件名。

## 3. 共用有效期检查和原子落盘

先把“文件有效”和“读取文件”分开。零或负有效期表示强制刷新，系统时间倒退造成的负年龄不视为正常命中：

```python
def read_fresh(path, max_age_hours):
    if max_age_hours <= 0 or not path.exists():
        return None
    age_seconds = time.time() - path.stat().st_mtime
    if not 0 <= age_seconds <= max_age_hours * 3600:
        return None
    return pd.read_parquet(path)

def write_cache(frame, path):
    if frame.empty:
        raise ValueError("未返回K线，不把空结果写成正常缓存")
    clean = frame.reset_index(drop=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        clean.to_parquet(temp, engine="pyarrow", index=False)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return clean
```

临时文件与目标位于同一目录，写完再替换，减少读到半个文件的机会。它没有实现跨进程请求去重：两个进程同时未命中时，仍可能各自联网。需要并发控制时应另加锁，并区分文件写入完整性和请求合并。

这里保留行情日期列，重置普通行索引。如果业务依赖自定义索引，应把索引写入格式作为额外契约。缓存损坏、Parquet 引擎缺失等读取错误也不应被伪装成正常命中；本例让异常显式暴露，便于定位。

## 4. 单只请求的读穿透流程

```python
def get_klines_cached(
    symbol, period="1d", adjust="forward", count=250,
    max_age_hours=12,
):
    path = cache_path(symbol, period, adjust, count)
    cached = read_fresh(path, max_age_hours)
    if cached is not None:
        return cached
    fresh = qd.klines.get(
        symbol, period=period, adjust=adjust,
        count=count, to_dataframe=True,
    )
    return write_cache(fresh, path)
```

`max_age_hours=12` 是示例，不是适用于所有行情的默认最佳值。盘后历史研究可以考虑 12 或 24 小时等策略，但盘中和未收线数据需要更严格的刷新定义；快照与盘口不宜沿用这套长缓存。

这层包装不会自动识别或过滤当日未收线记录，调用者仍需先核对结束时点和数据范围。一次失效后的请求若失败，本例不会暗中返回过期文件冒充新数据。是否允许离线读取旧快照，应由另一个明确模式表达，并标明日期与参数。

## 5. 用实际记录验证命中，而不是预填性能数字

```python
start = time.perf_counter()
a = get_klines_cached("600519.SH")
first_done = time.perf_counter()
b = get_klines_cached("600519.SH")
second_done = time.perf_counter()
print(
    f"第一次调用 {first_done - start:.3f}s；"
    f"第二次调用 {second_done - first_done:.3f}s"
)
print("数据一致:", a.equals(b))
```

第一次调用也可能已经命中旧文件，不能不看状态就把它称为“请求加落盘耗时”。需要比较冷、热路径时，应明确清理或隔离测试目录，并记录是否真实发起请求。

本地读取通常减少网络往返，但速度受文件规模、磁盘、压缩和网络条件影响。没有新的执行记录，不应写成固定提升一个数量级或绝对零请求；只有成功命中且不执行其他联网步骤时，这次访问才避免了相应请求。

## 6. 批量请求也必须检查过期时间

只判断文件存在，会让批量接口读取已经过期的数据，与单只行为不一致。下面共用 `read_fresh`，把不存在和过期的证券一起列入待取集合：

```python
def get_many_cached(
    codes, period="1d", adjust="forward", count=250,
    max_age_hours=12,
):
    out, missing = {}, []
    request_day = datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()
    for symbol in dict.fromkeys(codes):
        path = cache_path(symbol, period, adjust, count, request_day)
        cached = read_fresh(path, max_age_hours)
        if cached is None:
            missing.append(symbol)
        else:
            out[symbol] = cached
    if missing:
        fetched = qd.klines.batch(
            missing, period=period, adjust=adjust,
            count=count, to_dataframe=True,
        )
        for symbol in missing:
            frame = fetched.get(symbol)
            if frame is None or frame.empty:
                continue
            path = cache_path(symbol, period, adjust, count, request_day)
            out[symbol] = write_cache(frame, path)
    return out

codes = ["600519.SH", "000001.SZ", "601318.SH"]
data = get_many_cached(codes)
print("得到:", list(data))
print("仍缺失:", [symbol for symbol in codes if symbol not in data])
```

这段只返回实际命中或取得的结果，不把缺项补成空行情。并发请求、接口重试和部分失败的具体表达，以当前 SDK 为准；缓存层没有增加访问权限，也不应把每次缺项无上限地反复请求。

## 7. 过期、复权与离线读取的边界

请求日变化后会进入新的键空间，但日期不是交易日历。跨市场、假日和不同更新节奏，需要自己的刷新策略，不能把北京时间的自然日隔离理解成所有市场都已更新。

前复权基准变化和历史修订，都可能使磁盘里的数据与今天重新请求的结果不同。需要当前版本就失效重取，需要复现旧研究就保留旧快照，两者不应混成一个“永远正确”的文件。

Parquet 适合保留列类型并压缩，pickle 则涉及兼容性和来源可信度等问题。目录会不断增长，应按保留策略清理；清理访问缓存时，不要误删有独立留档要求的研究快照。离线读取时明确指出所用文件的日期与口径，不标成最新行情。

## 8. FAQ

**Q：1. 缓存格式选 Parquet 还是 pickle？**

**A：** 表格行情通常可以优先考虑 Parquet，便于列类型与跨工具使用；读取需要相应引擎。pickle 有不同的兼容性和来源信任要求，不宜把任何下载文件都直接加载。

**Q：2. 怎样强制重新取数？**

**A：** 本例将 `max_age_hours<=0` 明确定义为不命中，也可以删除对应缓存文件。更改参数或请求日会使用不同键，但不能冒充指定历史截至日期的行情请求。

**Q：3. 业务缓存与 SDK 重试有什么区别？**

**A：** 缓存复用已有数据，重试处理失败请求，它们解决不同问题。是否存在 SDK 内置缓存或退避，应按实际版本确认，不由这段包装代码推定。

**Q：4. 会读到旧的当日数据吗？**

**A：** 如果有效期与数据变化不匹配，就可能发生。因此未收线和实时数据不能照搬长缓存；单只与批量也必须使用同一有效性规则。

**Q：5. 缓存是否改变数据授权或费用条件？**

**A：** 本地复用不增加接口权限。首次请求、刷新和批量范围仍受当前账号授权及官方说明约束；旧文件能读取，也不能替代数据使用条件的核查。

## 9. 小结

完整的本地缓存应包含完整键、有效期、明确刷新和可靠写入，批量流程同样适用。把“最近窗口”“研究快照”和“离线旧文件”分别定义，才能在减少重复请求的同时，不把旧数据悄悄当成新行情。

## 10. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
