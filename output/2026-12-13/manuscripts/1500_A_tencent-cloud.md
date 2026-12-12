# Python批量导出股票行情：多Sheet工作簿、CSV长表和失败清单

**一句话回答：**先用klines.batch取得统一周期与复权口径的多股行情，校验并按日期排序，再用ExcelWriter生成多Sheet或用UTF-8 BOM导出CSV；空结果、名称冲突和部分失败必须保留下来，文件生成不代表数据完整。

## 1. 把交付格式与研究数据分开

Excel适合少量股票逐页查看，CSV便于交换和导入工具，长期增量存储则更适合数据库或Parquet。手工逐只下载容易混入不同复权方式与日期范围，批量取数的价值是先固定参数，再统一落地，而不是把缺失数据也包装成一份看似完整的报表。

本文示例取三只股票各60根前复权日线。返回数量可能因上市时间、停牌或服务范围不足而少于60，所以导出前还要检查实际日期范围、请求数量与成功数量。symbol、name等列可随结果保留；timestamp与trade_time如需写Excel，应先按文档确认单位和时区，不能把带时区对象直接交给不支持它的格式。

## 2. 取数参数与依赖准备

| 参数 | 例值 | 导出前需固定的含义 |
| --- | --- | --- |
| symbols | 三只带市场后缀的代码 | 保存请求列表和漏项 |
| period | 1d，也可分别请求5m或60m | 不同周期分文件或目录 |
| count | 60或250 | 是期望根数，不是完整性保证 |
| adjust | forward | 对复权口径、提取日期和用途作记录 |
| to_dataframe | True | 便于pandas检查及写入 |

安装示意如下，只有决定在自己的环境执行时才运行，本文未安装任何包。SDK及各依赖的实际版本应固定并记录，避免升级后字段变化。

```bash
python -m pip install pandas openpyxl quantdash
```
前复权便于连续价格研究，但不是所有任务都应使用前复权：核对实际成交价可能需要不复权数据。导出时应明确选择，避免同一工作簿混入不同口径。

## 3. 可复核的Excel和CSV实现

```python
import re
from pathlib import Path
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def clean_bars(batch, symbols):
    good, issues = {}, []
    for sym in symbols:
        frame = batch.get(sym)
        try:
            if frame is None or frame.empty:
                raise ValueError("empty response")
            d = frame.copy()
            required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
            if not required.issubset(d.columns):
                raise ValueError("missing columns")
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d.trade_date.duplicated().any():
                raise ValueError("duplicate date")
            cols = ["open", "high", "low", "close", "volume", "amount"]
            d[cols] = d[cols].apply(pd.to_numeric, errors="coerce")
            if not np.isfinite(d[cols].to_numpy()).all():
                raise ValueError("invalid numeric value")
            if (d[["open", "high", "low", "close"]] <= 0).any().any():
                raise ValueError("invalid price")
            if (d[["volume", "amount"]] < 0).any().any():
                raise ValueError("negative volume or amount")
            if "symbol" in d and not d.symbol.eq(sym).all():
                raise ValueError("symbol mismatch")
            d["symbol"] = sym
            good[sym] = d.sort_values("trade_date").reset_index(drop=True)
        except (ValueError, TypeError, KeyError) as exc:
            issues.append({"symbol": sym, "error": str(exc)})
    return good, issues

def unique_name(value, used, max_length=31):
    base = re.sub(r"[^A-Za-z0-9_-]", "_", str(value)).strip("_") or "stock"
    stem = base[:max_length]
    candidate, n = stem, 1
    while candidate.casefold() in used:
        suffix = "_" + str(n)
        candidate = stem[:max_length-len(suffix)] + suffix
        n += 1
    used.add(candidate.casefold())
    return candidate

def export_excel(good, issues, path):
    if not good:
        raise ValueError("no valid bars; do not create an empty success workbook")
    target = Path(path)
    if target.exists():
        raise FileExistsError(target)
    used = {"export_issues"}
    with pd.ExcelWriter(target, engine="openpyxl") as writer:
        for sym, d in good.items():
            if len(d) > 1048575:
                raise ValueError("Excel row limit exceeded with header")
            d.to_excel(writer, sheet_name=unique_name(sym, used), index=False)
        if issues:
            pd.DataFrame(issues).to_excel(writer, sheet_name="export_issues", index=False)
    return str(target)

def export_csv(good, out_dir):
    if not good:
        raise ValueError("nothing to export")
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=False)
    used, tables = set(), []
    for sym, d in good.items():
        name = unique_name(sym, used, max_length=80)
        d.to_csv(folder / (name + ".csv"), index=False, encoding="utf-8-sig")
        tables.append(d)
    big = pd.concat(tables, ignore_index=True)
    big.to_csv(folder / "all_stocks_long.csv", index=False, encoding="utf-8-sig")
    return str(folder)

# 主动运行前核对权限、目标目录与依赖；本文未执行：
# symbols = ["600519.SH", "000001.SZ", "601398.SH"]
# bt = qd.klines.batch(symbols, period="1d", count=60,
#                      adjust="forward", to_dataframe=True)
# good, issues = clean_bars(bt, symbols)
# export_excel(good, issues, "stocks_daily.xlsx")
# export_csv(good, "csv_daily")
```
clean_bars会将问题记录与有效表分开，export_excel把失败清单写到专门Sheet；CSV路径则应另外保存同一issues清单，例如写成JSON归档。示例没有执行SDK请求或写出真实行情文件。实际部署还应在异常时保留不完整产物标记，必要时采用临时文件与原子重命名，不能将中途失败的工作簿报为完成。

## 4. 名称、编码与空结果边界

Excel的Sheet名最多31字符，不允许冒号、反斜杠、斜杠、问号、星号和方括号；点号本身允许，不能说代码中的点必然报错。这里使用更保守的字符集合，同时处理截断后重名与大小写重名，不只是replace点号。CSV文件名同样避免路径字符，并给冲突加后缀。

UTF-8-SIG为CSV加BOM，常能帮助Excel识别中文，但不同区域设置的分隔符、日期推断和长数字显示还需导入向导核对。不要把股票代码转为整数而丢掉前导0；symbol带市场后缀更利于区分。CSV是文本数据，若存在外部自由文本以等号等开头，还应根据下游用途处理电子表格公式解释问题。

空批次不能直接pd.concat空列表，也不应创建没有可见Sheet的成功工作簿。Excel每页最多1,048,576行，表头也占一行；大批量分钟线可能更快触及限制。代码对已有目标拒绝覆盖，防止无意覆盖上一份交付。

## 5. 分批、多个周期和长期存储

几百只股票可从100至200的小批次试起，但具体上限与请求间隔只能按账号限制配置。不要假设SDK必然对429和超时执行了可靠重试，应核对所用版本行为，保留失败批次并采用有界重试。批量成功不等于每只证券都返回完整历史。

多个周期分别调用klines.batch，并写到如daily和minute不同目录，同时记录period、adjust、请求时间及实际日期范围。多Sheet数量过大时会影响打开速度与查阅，长表CSV保留symbol更便于BI导入；持续更新则使用带唯一键的SQLite或列式存储，避免每天反复复制整个Excel。权限和费用同样应在实际账户确认，本文不作套餐保证。

## 6. 常见问题（FAQ）

**Q：1. CSV里的中文显示乱码怎么办？**

**A：** 可用encoding="utf-8-sig"保存，再在Excel导入时明确编码、分隔符与列类型。BOM通常能改善识别，但代码列前导0和日期自动转换还需额外核对。

**Q：2. 一个Excel可以放几百个Sheet吗？**

**A：** 即使可以创建，性能和使用体验也可能很差。少量逐票查看使用多Sheet，更大范围优先分文件CSV、含symbol的长表或数据库，并保留失败项。

**Q：3. 日线和分钟线能一起导出吗？**

**A：** 可以分别用不同period获取，按周期写入不同工作簿或目录；日期与时间戳解析也分开核验，不把不同频率混为相同粒度。

**Q：4. 批量导出需要付费吗？**

**A：** 本地pandas写文件与远端数据权限是两件事。需确认账号允许的标的数量、历史深度、周期和请求频率，本文没有测试现行收费方案。

## 7. 小结

先交付可解释的数据范围，再选择Excel或CSV。统一参数、名称去重、编码、空结果和失败清单一起做好，小规模报表才方便查看，大规模数据也能转向更合适的存储。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
