# 一根日线两份收盘价：按交易日和入库时间保存历史版本

**一句话回答：** 对同一交易日追加新版本，查询时先按研究截止时刻过滤可见记录，再选每个业务键的最后一版，同时支持复现旧报告和读取新修订。

## 1. 为什么覆盖更新会污染回测

周一收盘后保存的价格为 100，周三补录成 100.20。周二完成的研究只能看见第一版。如果数据表以代码和日期作为唯一键执行覆盖，周四再跑一次周二的模型，输入就包含了当时拿不到的信息。必须把市场发生时间和系统实际见到它的时间分别保留。

| 字段|含义|约束 |
| --- | --- | --- |
| day|市场交易日|按标的时区解释 |
| seen|本系统确认入库时间|带时区不可倒填 |
| seq|提交顺序|同一时刻用于决胜 |
| adjust|价格口径|不同口径不得覆盖 |

## 2. 在隔离环境验证处理逻辑

在合成版本表里分别传入周二和周四的中午，前者选中序号一，后者选中序号二。把截止点改到第一次入库之前，结果应为空。数据库实现可按代码、交易日、复权方式及来源分区，先过滤 seen 再按时间和序号倒序取首行。

```python
from datetime import datetime

versions = [
    ("600519.SH", "2026-12-21", "none", "2026-12-21T18:00+08:00", 1, "100.00"),
    ("600519.SH", "2026-12-21", "none", "2026-12-23T09:00+08:00", 2, "100.20"),
]

def asof(rows, cutoff):
    latest = {}
    for symbol, day, adjust, seen, seq, price in rows:
        stamp = datetime.fromisoformat(seen)
        if stamp > cutoff:
            continue
        key = symbol, day, adjust
        if key not in latest or (stamp, seq) > latest[key][:2]:
            latest[key] = (stamp, seq, price)
    return latest

for when in ("2026-12-22T12:00+08:00", "2026-12-24T12:00+08:00"):
    print(asof(versions, datetime.fromisoformat(when)))
```

## 3. 服务端取数与异常处理

获得授权后，按不复权日线查询并保存字段及查询版本。timestamp 对应行情时间，不可直接当作入库时刻。核查高低价关系、交易日与量额字段，金额为零时还要辨别是否来自客户端缺省值。示例只读近期样本，无法由一次查询还原服务端过往每个版本。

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

本地首次发现修订的时间不代表供应方正式发布时间。多来源合并前给业务键增加来源和周期，处理撤销时追加失效标记，避免过滤后错误复活旧值。保留原始输入要符合许可与留存规则，报告同时绑定代码版本和参数。

## 5. FAQ

**Q：1. 每天保存完全相同的行会不会膨胀？**

**A：** 可以对规范化内容做去重，另存每次观察的时间和对应版本。相同输入仍有独立的观察证据。

**Q：2. 前复权历史整段改变也按修订处理吗？**

**A：** 先识别因子基准变化。将复权口径、基准和因子版本纳入标识，避免把正常重算误报为源数据错误。

## 6. 小结

把研究运行时点变成查询参数。以后面对两个不同答案，就能分别展示当时可见版本和当前可见版本，并解释差异从何时开始出现。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
