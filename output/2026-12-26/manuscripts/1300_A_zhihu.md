# 一周前导出的股票 Excel 还能用吗？先做一次不打开网页的复核

**一句话回答：** 关掉行情页后，如果只看文件就能解释每行的时间跨度、价格口径和来源，这份表才适合交给下周的自己继续分析。

## 1. 把两份同名表交给一个没看过图的人

对方最先问的可能是“这两个 10.2 有什么区别”。一个可能代表某天结束时的价格，另一个只是盘中短短五分钟的最后一笔。如果两张表都只写了日期，甚至无法确定它们是否在同一时刻结束。先读说明，再回到行情页对照，往往比翻聊天记录快得多。

| 问题|查哪一项|不能用什么猜 |
| --- | --- | --- |
| 哪只证券|含市场的完整代码|工作簿所在目录 |
| 什么周期|明确的时间粒度|表格总行数 |
| 能否同图比较|复权与币种|相近价格 |
| 来自哪里|模拟或获权查询|软件图标 |

## 2. 哪些信息能从接口中得到

量研台里的模拟练习可以在没有真实行情的情况下帮助熟悉表格。要重新取数，个人获权后可在单独的 Python 环境请求三十根不复权日线。它按这一次的查询条件工作，不能重建上周浏览器恰好加载的范围，也不保证复现后来修订过的价格。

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

## 3. 把判断放进一个小实验

这个本地练习故意把一条假数据贴上两种周期标签，只观察文件管理，不推算五分钟行情。安装 pandas 和 openpyxl 后在空目录试一遍，分别打开两个文件的第二个页签。若把文件名互换，说明页应该能帮你发现标签矛盾。

```python
from pathlib import Path
import pandas as pd

def export(frame, folder, period):
    data = frame.sort_values("timestamp").copy()
    dt = pd.to_datetime(data.timestamp, unit="ms", utc=True).dt.tz_convert("Asia/Shanghai")
    if dt.empty or dt.isna().any() or dt.duplicated().any():
        raise ValueError("invalid time range")
    start, end = dt.min().strftime("%Y%m%d"), dt.max().strftime("%Y%m%d")
    name = f"600519.SH_{period}_none_{start}_{end}.xlsx"
    meta = dict(symbol="600519.SH", period=period, adjust="none",
                zone="Asia/Shanghai", source="simulation", rows=len(data))
    data["local_time"] = dt.dt.strftime("%Y-%m-%d %H:%M:%S")
    with (Path(folder) / name).open("xb") as stream:
        with pd.ExcelWriter(stream, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name="行情", index=False)
            pd.DataFrame([meta]).to_excel(writer, sheet_name="说明", index=False)

if __name__ == "__main__":
    demo = pd.DataFrame({"timestamp": [1797897600000], "close": [10.2]})
    for period in ("1d", "5m"):
        export(demo, ".", period)
```

## 4. 适用范围与排查顺序

有说明页不代表内容一定正确。把首行、末行和有效记录总数与说明互相核对，注意隐藏行与筛选器。跨时区共享时保留源时间以及本地解释。对于缺少来源说明的文件，宁可暂时只作练习，也不把它混进真实研究。

## 5. FAQ

**Q：1. 可以把模拟和真实样本存在一个目录吗？**

**A：** 最好分开，并让工作簿自己也标明模式。单个文件被转发后，目录名就失去了作用。

**Q：2. 为什么不用今天重新下载一份？**

**A：** 滚动窗口会移动，历史也可能修订。保留旧文件才有机会解释旧图当时为什么是那个样子。

## 6. 小结

把文件名当目录索引，把说明页当作数据的使用说明。两个地方各留一点信息，下次就能从一张表继续工作。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=zhihu)
