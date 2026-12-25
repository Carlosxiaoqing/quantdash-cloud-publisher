# 在 Jupyter 里并排保留 AKShare 和 QuantDash：只替换一个日线调用

**一句话回答：** 用两个模块别名保存原函数和候选函数，限制到一个已结束的日线区间，外连接比较公共字段，最后重启内核验证切换能撤回。

## 1. 先排除笔记本里的隐式状态

上一个单元把 ak 指向替代模块，下一个单元还在调用原库的其他函数，这种错误往往要到内核重启才暴露。先在副本中搜索所有导入、别名赋值和 stock_zh_a_hist 调用。若已有 quantdash-migrate scan 的静态报告，把它当作候选清单，再检查动态别名和没有执行过的单元。

| 位置|保留的绑定|验收 |
| --- | --- | --- |
| 原模块|original|其他入口继续可用 |
| 候选模块|adapter|只查单股日线 |
| 对齐结果|日期外连接|保留单边缺行 |

## 2. 用 Python 复现关键步骤

在安装并获权使用两端依赖的研究环境中定义函数，调用方显式传入最近一年内已结束的起止日期，格式为 YYYYMMDD。先以数个交易日运行。检查 _merge 的 left_only 与 right_only，再比较 both 行的四个价格。这里固定单股，换成多个代码时必须将代码也加入联接键。

```python
import akshare as original
from quantdash_akshare import daily as adapter

def compare(start, end):
    params = dict(symbol="000001", period="daily", start_date=start,
                  end_date=end, adjust="")
    old = original.stock_zh_a_hist
    alternative = adapter.stock_zh_a_hist_em
    left = old(**params)
    right = alternative(**params)
    assert original.stock_zh_a_hist is old
    fields = ["日期", "开盘", "收盘", "最高", "最低"]
    import pandas as pd
    def standard(frame):
        out = frame[fields].copy()
        out["日期"] = pd.to_datetime(out["日期"], errors="raise").dt.date
        if out.isna().any().any() or out["日期"].duplicated().any():
            raise ValueError("invalid daily rows")
        return out
    return standard(left).merge(standard(right), on="日期", how="outer",
                                suffixes=("_old", "_candidate"),
                                indicator=True, validate="one_to_one")
```

## 3. 接到获权数据源

需要追查候选值时，下面是独立 SDK 对照入口。请把参数换成与样本一致的完整代码，再按上海交易日截取两端共同区间。示例取最近三十根，不能保证涵盖任意日期。原生表即使有量额，也不应把它们填进首版六列适配器的缺项中。

```python
from quantdash import QuantDash

def bars(symbol="600519.SH"):
    qd = QuantDash()
    data = qd.klines.get(symbol, period="1d", count=30,
                         adjust="none", to_dataframe=True)
    if data.empty or data["timestamp"].duplicated().any():
        raise ValueError("check timestamps")
    fields = ["timestamp", "open", "high", "low", "close", "volume", "amount"]
    return data[fields].sort_values("timestamp").copy()
```

## 4. 适用范围与排查顺序

固定版本只支持已结束的单只 A 股不复权日线，跨度最多 366 个自然日。六列为日期、代码和开收高低。扩展 history 的行为未验证。原库版本若列名不同就显式映射，禁止在没有确认单位和复权方向的情况下自动比较。

## 5. FAQ

**Q：1. 如何演练回退？**

**A：** 保留原模块导入，只把目标单元的调用切回 old。重启后按顺序执行所有单元，对照其他函数的来源模块及关键输出。

**Q：2. 两端日期都一致还需要比较什么？**

**A：** 按同一价格精度检查四价差异，记录容差和应用理由。空表不能因为没有差值就标成通过。

## 6. 小结

一次迁移只让一个调用点发生变化。把公共列的差异表、两个包版本和重启后的运行顺序一起交付，回退时才有可用的参照。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [AKShare 适配器首版兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
