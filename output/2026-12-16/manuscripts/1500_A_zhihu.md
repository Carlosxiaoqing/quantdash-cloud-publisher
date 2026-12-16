# 五只自选股能复用全市场筛选逻辑吗？可以，但不能复用结论的分母

**一句话回答：** 相同的pandas条件可以处理自选股或股票池数据，前提是字段与单位已经统一；它们的覆盖面和抽样方式不同，所以命中率、排名和市场判断不能直接互换。

## 1. 代码可以相同，研究问题未必相同

“这五只股票里哪些符合条件”与“整个市场哪些符合条件”共享一部分计算，却不是同一个统计问题。自选名单通常带有人工偏好，股票池还会受到当前权限、停牌和返回覆盖影响。把函数扩成接收更多行，不会自动消除这些差异。

比较稳妥的做法，是先规定筛选函数需要的输入：代码、最新价、小数形式的涨幅。数据入口负责把不同来源映射到这个合同，函数只负责执行既定条件。范围变大时，取数、覆盖和请求预算单独调整，条件保持不动。

## 2. 先把接口范围与字段说清楚

QuantDash原生`quotes.get`可以给`symbols`或`universes`，不能同时提供。指定五个代码与`CN_Stock`股票池查询需要分别验证，不宜把“方法接受这个参数”理解为“当前账号可以读取全部范围”。本文不据样例承诺免费权益。

SDK发布代码中快照扩展字段带`ext.`前缀，最新价和昨收可以用于构造小数涨幅；没有必要把一个未保证存在的`change_rate`写成必需列。2%是`0.02`，如果另一份输入用数字2表达百分数，必须在进入条件函数以前完成转换。

| 要素 | 先确认什么 | 扩大范围后还要确认什么 |
| --- | --- | --- |
| 代码 | 字符串与交易所后缀 | 唯一代码集合与覆盖缺口 |
| 最新价 | 数值有效、观察时间明确 | 不同证券是否属于同一观察日 |
| 涨幅 | 分数还是百分数 | 昨收缺失与新股等特殊状态 |
| 范围 | 指定列表或股票池 | 权限、限频、停牌与更新时间 |

## 3. 一个只做条件判断的函数

下面以价格超过10、涨幅超过2%作为演示条件。传入值已经是统一的小数比例，不读取账号、不请求行情，也不承担范围判断。数值不合格时明确拒绝，而不是给价格补零。

```python
import pandas as pd


def apply_rule(table):
    columns = ["symbol", "price", "change_fraction"]
    if not set(columns).issubset(table.columns):
        raise ValueError("统一合同缺列")
    f = table.loc[:, columns].copy()
    if f["symbol"].isna().any() or f["symbol"].duplicated().any():
        raise ValueError("标的缺失或重复")
    for column in ("price", "change_fraction"):
        f[column] = pd.to_numeric(f[column], errors="raise")
        if f[column].isna().any() or f[column].isin([float("inf"), -float("inf")]).any():
            raise ValueError("筛选值不是有限数")
    if f["price"].le(0).any():
        raise ValueError("价格不是有效正数")
    return f.loc[f["price"].gt(10) & f["change_fraction"].gt(0.02)].copy()


# 本地合成演示，不代表实际证券当日表现
sample = pd.DataFrame({"symbol": ["A", "B", "C", "D", "E"],
                       "price": [12, 20, 8, 15, 30],
                       "change_fraction": [0.03, -0.01, 0.05, 0.01, 0.04]})
matched = apply_rule(sample)
print(matched)
print("仅在这份合成五项列表内的比例:", len(matched) / len(sample))
```

即使这个例子产生40%的比例，它也只属于构造的五项列表。不能把它写成市场有40%的股票符合条件；把五项扩成几百项，也必须先说明它们如何进入样本。

## 4. 接入真实快照时，映射层承担什么

快照转换需要检查昨收和时间戳。昨收为零不能用任意常数替代，时间戳应按毫秒解释；读取完成时间与行情时间也不同。下面仅提供原生字段到统一合同的转换，不判断市场覆盖或是否已收盘。

```python
import pandas as pd


def from_native_quotes(snapshot):
    needed = {"symbol", "last_price", "prev_close", "timestamp"}
    if snapshot is None or snapshot.empty or not needed.issubset(snapshot.columns):
        raise ValueError("原生快照没有满足合同")
    latest = pd.to_numeric(snapshot["last_price"], errors="raise")
    previous = pd.to_numeric(snapshot["prev_close"], errors="raise")
    if latest.isna().any() or previous.isna().any() or latest.le(0).any() or previous.le(0).any():
        raise ValueError("最新价或昨收缺失/非正")
    if latest.isin([float("inf"), -float("inf")]).any() or previous.isin(
        [float("inf"), -float("inf")]).any():
        raise ValueError("价格非有限")
    times = pd.to_datetime(snapshot["timestamp"], unit="ms", utc=True, errors="raise")
    if times.isna().any():
        raise ValueError("缺少行情时间")
    f = pd.DataFrame({"symbol": snapshot["symbol"].astype("string"),
                      "price": latest, "change_fraction": latest / previous - 1})
    return f, {"oldest": times.min().isoformat(), "newest": times.max().isoformat()}
```

指定标的和股票池的结果都可以经过此映射，但查询范围要跟随结果保存。若账户只有较小范围权限，保留较小范围的真实状态即可，不自动扩大请求；若请求被拒绝，记录拒绝，不悄悄换输入后称原任务完成。

## 5. 增加一份范围说明，比多一个排名更重要

输出可以附带范围名称、请求代码数、返回唯一代码数、无效行数、行情时间分布和匹配数量。如果有缺失或过滤，比例的分母是请求范围、有效返回还是完整市场，应明确写出。

| 运行状态 | 结果可以如何表述 |
| --- | --- |
| 自选五只且全部有效 | 自选五只中的匹配清单 |
| 股票池返回但尚未核覆盖 | 此次返回样本中的匹配，覆盖待验 |
| 有时间陈旧或无效行 | 合格子样本结果与缺项清单 |
| 权限拒绝或空响应 | 本轮没有完成取数，不能解释为零匹配 |

股票池快照也不能恢复任意历史日期的证券全集。若拿当前池回测过去，还需要处理当时尚未上市和已经退市的证券。复用筛选函数降低的是程序组织成本，不能直接证明统计代表性或历史研究有效。

固定日线兼容适配器不支持快照、股票池和批量查询。原生SDK与兼容层是不同范围；选择后者不能自动完成从自选快照到全市场快照的扩展。

## 6. FAQ

**Q：1. 我先用五只股票验证，有什么实际价值？**

**A：** 可以先确认字段映射、数值单位、异常分支和结果结构，降低排错范围。它验证的是一条小路径，不是全市场权限或覆盖的替代证明。

**Q：2. 为什么不让筛选函数自己去获取行情？**

**A：** 分开以后，同样条件可以接离线样本和不同查询范围，失败也容易定位到取数或计算层。若把二者混在一个函数里，扩大范围时更难知道究竟改了什么。

**Q：3. 结果里有效数据只有一部分，能否照常报命中率？**

**A：** 可以对明确的有效子样本描述比例，但必须同时说明剔除和分母。若任务要求整个请求范围完整，出现缺项就应标为未完成，不能把子样本率写成市场率。

## 7. 小结

同一个pandas条件可以从五行数据用到更多行，但输入范围与结论范围必须一直可见。先统一字段，再确认权限、时间和覆盖，最后只对实际验证的范围解释结果。可复用的代码不应成为扩大统计结论的理由。

## 8. 参考

- [原生SDK查询参数与字段](https://pypi.org/project/quantdash/0.1.0/)
- [窄日线兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
