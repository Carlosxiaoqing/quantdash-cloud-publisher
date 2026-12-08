# 行情长表怎样存成Parquet和Feather：类型、列裁剪与分区边界

**一句话回答：** 将批量日线整理为带明确字段类型的长表后，可用pyarrow写入Parquet或Feather；它们能保存结构化类型并支持按列读取，但空间与速度取决于数据和引擎，分区目录也不会自动提供幂等增量或事务保证。

## 1. 先区分格式问题与数据质量问题

CSV便于交换和人工检查，但文件本身不携带完整的pandas类型契约。读回时可能重新推断数字、日期和字符串，前导零、精度或缺失表示都需要明确指定。不能说所有CSV字段都会变成字符串，也不能说Parquet永远原样保存所有Python对象类型。

Parquet采用列式存储并支持压缩，Feather适合Arrow兼容表的交换和中间结果。选择格式之前，仍应验证字段、缺失、证券身份和时间范围；文件格式不会修正错误行情。

本文保留五只股票各250根前复权日线、snappy压缩、单文件读写和分区过滤示例。没有实际取数、写文件或测速。

## 2. 批量读取并检查每个标的

```bash
python -m pip install quantdash pandas pyarrow
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(codes, period="1d", count=250,
                       adjust="forward", to_dataframe=True)
required = {"trade_date", "timestamp", "open", "high", "low", "close", "volume", "amount"}
parts = []
for symbol in codes:
    frame = data.get(symbol)
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("批量缺项，不写入完整快照：" + symbol)
    frame = frame.copy()
    if "symbol" in frame and not frame.symbol.astype(str).eq(symbol).all():
        raise ValueError("返回证券身份与请求不符")
    frame["symbol"] = symbol
    parts.append(frame)
big = pd.concat(parts, ignore_index=True)
big["symbol"] = big["symbol"].astype("string")
big["trade_date"] = pd.to_datetime(big["trade_date"], errors="raise").dt.strftime("%Y-%m-%d").astype("string")
ts = pd.to_numeric(big["timestamp"], errors="raise")
if ts.isna().any() or ts.mod(1).ne(0).any():
    raise ValueError("时间戳必须是完整毫秒整数")
big["timestamp"] = ts.astype("int64")
for field in ["open", "high", "low", "close", "volume", "amount"]:
    big[field] = pd.to_numeric(big[field], errors="raise")
if big[["symbol", "trade_date"]].duplicated().any():
    raise ValueError("重复证券交易日，需要先确定修订处理规则")
big = big.sort_values(["symbol", "trade_date"]).reset_index(drop=True)
print(big.shape, list(big.columns))
print(big.groupby("symbol").size().to_dict())
```

只有每只都返回250根时才有1250行，不能预先把请求数量当成实际行数。这里遇到缺少标的就停止，不把一部分成功结果冒充完整五标的快照。更细的价格范围、缺失和单位检查仍应在写入前补齐。

## 3. 单文件写入与按列读取

```python
big.to_parquet("klines.parquet", engine="pyarrow", compression="snappy")
big.to_feather("klines.feather")

parquet_back = pd.read_parquet("klines.parquet", engine="pyarrow")
feather_back = pd.read_feather("klines.feather")
print("Parquet读回类型", parquet_back.dtypes.astype(str).to_dict())
print("Feather读回行数", len(feather_back))

few_columns = pd.read_parquet("klines.parquet", columns=["symbol", "trade_date", "close"])
print(few_columns.head())
```

pyarrow可用于两种格式，fastparquet是Parquet的另一种引擎选择，不是Feather的通用替代。写入前统一object和StringDtype有助于减少歧义，读回仍应核对schema、空值和关键字段。不同pandas/Arrow版本、分区字典类型和不兼容对象列都可能影响具体dtype表现。

按列读取可以减少不需要的列进入内存，但实际磁盘读取、解码开销和行组组织会影响收益。不能仅凭文件更小就宣布一定更快。

## 4. 怎样理解历史体积对照

一组五只×250日、约1250行的历史记录给出如下近似值；它不是本文在当前机器上的新测量。

| 格式 | 历史体积示例 | 特点与适用条件 |
| --- | --- | --- |
| CSV | 约187 KB | 通用文本，类型需读取方明确约定，便于交换 |
| Parquet | 约71 KB | 列式和压缩，适合按列及分区读取 |
| Feather | 约98 KB | Arrow表交换和中间缓存，性能需具体测量 |

71/187约为38%，可以理解为该样本接近“三分之一”的粗略描述，不能当作所有行情数据固定压缩率。字段数量、字符串重复度、压缩选项和文件规模都会改变结果。

小文件可能因引擎初始化和编解码开销而不比CSV快。Feather也没有在所有负载下都最快的保证；应同时记录数据规模、类型、机器、缓存状态及引擎版本，再比较读写任务。

## 5. 按标的分区与过滤读取

```python
from pathlib import Path
import json

folder = Path("klines_ds")
if folder.exists():
    raise FileExistsError("示例要求写入新的快照目录，不覆盖已有数据集")
big.to_parquet(folder, engine="pyarrow", partition_cols=["symbol"], compression="snappy")
one = pd.read_parquet(folder, engine="pyarrow",
                       filters=[("symbol", "==", "600519.SH")],
                       columns=["symbol", "trade_date", "close"])
print("单标的实际行数", len(one))
manifest = {"period": "1d", "adjust": "forward", "requested_count": 250,
            "symbols": codes, "rows": len(big),
            "dtypes_before_write": big.dtypes.astype(str).to_dict()}
(folder / "_snapshot_metadata.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
)
```

元数据文件以下划线开头，使用默认Arrow目录发现规则时会被忽略，不被误当作Parquet分片。分区列通常以目录路径编码，具体数据文件中可不再重复保存；读取数据集时由目录还原，类型可能表现为字典或分类形式。不要按毫秒时间戳这种高基数字段切出海量微小目录和文件。

| 组织方式 | 优点 | 需要承担的管理工作 |
| --- | --- | --- |
| 单文件Parquet | 简单，适合较小快照 | 替换、备份与版本留存 |
| 按symbol分区 | 标的范围过滤更方便 | 标的数量与小文件控制 |
| 按trade_date分区 | 按日期读取与分批处理方便 | 每日写入、迟到数据和修订规则 |

## 6. 分区不是增量入库的自动答案

向同一路径再次调用to_parquet，不等于自动追加、去重或幂等合并。增量逻辑需要自己定义键和覆盖策略，例如在明确的period、adjust数据集中，以symbol和trade_date识别一根日线，并处理服务端历史修订。

还需要考虑同一分区重复写、部分写失败、并发写入和读者看到的版本。示例只演示一次新快照，不宣称实现事务或全市场完整本地库。分钟数据若与日线混存，键还需包含精确时间，不能继续只按日期去重。

格式选择也不影响行情授权。写入本地文件是本地能力，获取历史数据、批量和整池的条件仍按账户核查。不要把压缩后的文件分享范围扩大到数据许可之外。

## 7. 常见问题 FAQ

**Q：1. Parquet与Feather怎样选择？**

**A：** 需要长期列式数据集、压缩和分区筛选时可评估Parquet；Arrow兼容中间结果可评估Feather。最终应按实际读写规模和生态兼容性选择，不凭格式名保证速度。

**Q：2. Parquet一定比CSV快吗？**

**A：** 不一定。小文件和整表读取可能由初始化开销主导，部分列与大规模数据才更可能体现优势。比较时应同时说明类型、压缩和缓存条件。

**Q：3. 全A数据能存一个文件吗？**

**A：** 技术上可按可承受规模组织，但分区可能更利于按需读取。分区数量、文件大小和更新策略需一并设计，不能仅按标的或日期切开就宣称增量问题已经解决。

**Q：4. 存储和取数是否都涉及数据服务费用？**

**A：** pandas/Arrow的本地文件操作不会发起额外行情调用，取数的权限和额度则依据实际账号。本文没有验证免费范围或当前套餐。

## 8. 小结

高效本地存储需要明确schema、查询方式和更新边界。列式格式可以提供更合适的读写工具，但数据完整性、类型核对与幂等更新仍是流水线自己的责任。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
