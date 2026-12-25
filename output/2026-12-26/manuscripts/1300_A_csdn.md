# 用 pandas 给行情 Excel 加一张说明页：一周后仍能还原导出范围

**一句话回答：** 把标的、周期、价格口径和实际日期范围写入文件名，再把数据来源、时区与有效行数放进说明页，避免同名文件覆盖。

## 1. 从两个都叫行情.xlsx 的文件开始

一份按日导出，一份按五分钟导出，文件管理器给第二份加了括号。后来复制到不同目录，括号也被去掉了。单看收盘价并不能反推出每行代表多长时间。若量研台已有导出，先打开行情和说明核对字段，缺什么就在自己的归档流程里补什么。别直接改掉只读留存的下载件。

| 字段|从哪里取|用途 |
| --- | --- | --- |
| symbol 与 period|实际请求或图表设置|区分标的和周期 |
| adjust|价格设置|避免混算 |
| 起止日期|有效时间列|防止把申请范围当实得 |
| source|运行模式|区分练习与获权数据 |

## 2. 用 Python 复现关键步骤

下面用 pandas、openpyxl 和同一条合成记录做命名碰撞测试，并不演示周期聚合。两个周期应该各生成一份工作簿。重复运行会因文件已存在而拒绝覆盖。毫秒列保留用于复算，本地时间转为字符串以避开 Excel 对带时区时间的限制。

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

## 3. 接到获权数据源

在个人授权的 Python 环境，bars 可以独立读取日线。接入上面的函数时只传 1d，并把 source 改成真实来源。检查字段和时间覆盖后再调用，不要把一次手动查询当作图表传入的数据。amount 为零时需核对上游是否提供过金额，不能直接据此判断无成交。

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

文件名不代表经过验证的数据质量。同一天内的两次分钟级导出仍可能重名，再加起止时分与版本号。说明页可以记录筛选条件和导出时间，禁止写入个人密钥。若要保留跨周版本，在外部清单记录文件摘要与工具版本。

## 5. FAQ

**Q：1. 没有说明页还能补救吗？**

**A：** 回查当时的请求日志或图表参数。依据不足的字段标记未知，不要拿当前页面的默认值倒填。

**Q：2. 只看两行时间差能判断周期吗？**

**A：** 缺行和午休会改变相邻间隔。用时间差发现异常，再用请求参数确认周期。

## 6. 小结

完成导出后随机抽一份文件，先读说明再核对首尾时间、条数和周期。离开当前电脑仍能完成这一步，说明归档保留了足够的上下文。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=csdn)
