# 两年日线怎样接到 366 天的适配器？用获权归档做重叠核对

**一句话回答：** 先区分每次请求允许的跨度和账户最早可读日期，早期部分使用已有授权归档，近期部分按共同交易日检查四价后再拼接。

## 1. 把两个时间限制写进不同配置

首版适配器在本地检查起止日期，最多覆盖 366 个自然日，并且排除上海时区当日和未来。服务端许可决定哪些日期能够读取。两年报告若只允许近期一年在线取数，拆成多个小窗口也不能把更早的记录变成可访问数据。先在研究目录中清点已有归档和许可证。

| 条件|核对方法|不满足时 |
| --- | --- | --- |
| 单次跨度|结束日减开始日再加一|缩小获权区间 |
| 历史许可|控制台与合同|保留缺口 |
| 归档可用性|来源时间和使用范围|停止拼接 |
| 共同口径|单股不复权日线|隔离差异 |

## 2. 用 Python 复现关键步骤

用 pandas 模拟两份同一只股票的表，样本在同一天收盘价不同，应当返回冲突而不生成合并结果。恢复到相同数值后再看重叠日期是否只出现一次。真实归档先按代码过滤、统一到上海交易日并检查四价类型，避免不同标的在同一日期相互覆盖。

```python
import pandas as pd

def stitch(archive, recent):
    prices = ["开盘", "收盘", "最高", "最低"]
    def clean(data):
        part = data[["日期", *prices]].copy()
        part["日期"] = pd.to_datetime(part["日期"], errors="raise").dt.date
        if part.isna().any().any() or part["日期"].duplicated().any():
            raise ValueError("invalid rows")
        return part.set_index("日期").sort_index()
    a, b = clean(archive), clean(recent)
    days = a.index.intersection(b.index)
    if days.empty:
        raise ValueError("overlap required")
    conflicts = a.loc[days].compare(b.loc[days])
    if not conflicts.empty:
        return None, conflicts
    return pd.concat([a.drop(index=days), b]).sort_index(), conflicts

cols = ["日期", "开盘", "收盘", "最高", "最低"]
a = pd.DataFrame([["2026-01-05", 10, 11, 12, 9]], columns=cols)
b = a.copy()
b.loc[0, "收盘"] = 10
print(stitch(a, b)[1])
```

## 3. 接到获权数据源

下面是原生 SDK 的近期取数示例。要接到本地函数，先将 timestamp 按毫秒转成上海日期，把 open、close、high、low 映射到四个中文列名。使用首版 stock_zh_a_hist_em 时显式传入 YYYYMMDD 的起止日、daily 和空复权参数，六列输出还含代码。两条路径分别验收。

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

六列合同不支持把未经核实的成交量与金额混进历史。扩展 history 与迁移扫描工具的版本要单独检查。重叠区四价一致也只能证明那几天相符，拼接后仍需用交易日历查缺日，标明停牌与未知空缺，保留每段来源指纹。

## 5. FAQ

**Q：1. 没有重叠日期也能拼吗？**

**A：** 本例主动拒绝。可以另找同口径、已获权的交叉样本核实，否则分别展示两段并保留断点。

**Q：2. 相差一分钱能直接取平均吗？**

**A：** 先核查精度、舍入和复权。平均数可能从未出现过，建议保留两版并把处置依据写进差异表。

## 6. 小结

研究要两年数据，交付时就列出每段真实可用范围。缺少早期授权归档时，给出缩短后的窗口比制造一条貌似连续的长历史可靠。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [AKShare 适配器首版兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
