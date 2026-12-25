# 图表和 Python SDK 的日线行数不同：先打印两边独有的交易日

**一句话回答：** 先冻结图表传入的实际数据，再把独立查询按上海交易日对齐。分别列出单边日期和共同区间，才能判断差异来自加载范围还是价格。

## 1. 两份同样长的序列也会错一整天

图上显示最近三十天，策略拿到的却可能还有预热段。另一边按条数发起请求，取数时当天的最后一根又可能刚刚出现。把两列直接按位置相减，看起来每天价格都变了。第一步应在指标计算之前保存数据副本，记录加载起止时刻以及是否包含尚未收完的日线。

| 维度|图表侧|查询侧 |
| --- | --- | --- |
| 来源|传入策略的实际表|独立 API 请求 |
| 范围|加载和预热区间|条数或起止时间 |
| 复权|记录当前选择|显式指定 none |
| 末根|是否完整|核实交易状态 |

## 2. 用 Python 复现关键步骤

下面只依赖 pandas，四条模拟日线分成两个三行切片。第一天只在左边，最后一天只在右边，中间两天共享。把右侧某个共同日期的收盘价改掉，日期差集应保持不变，共同表则会显示差异。这能把行缺失与数值变更分离。

```python
import pandas as pd

def reconcile(left, right):
    def index(frame):
        df = frame.copy()
        dates = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df["day"] = dates.dt.tz_convert("Asia/Shanghai").dt.date
        if df.day.isna().any() or df.day.duplicated().any():
            raise ValueError("expected one daily bar per session")
        return df.set_index("day")["close"]
    a, b = index(left), index(right)
    common = a.index.intersection(b.index)
    return {"chart_only": list(a.index.difference(b.index)),
            "query_only": list(b.index.difference(a.index)),
            "paired": pd.concat([a.loc[common], b.loc[common]], axis=1,
                                keys=["chart", "query"])}

t = 1797897600000
example = pd.DataFrame({"timestamp": [t + i*86400000 for i in range(4)],
                        "close": [12, 13, 14, 15]})
print(reconcile(example.iloc[:3], example.iloc[1:]))
```

## 3. 接到获权数据源

真实接入时先在量研台用模拟行情检查输入形状，确认图表侧 timestamp 已归一到毫秒，再将另一侧换成后端获权调用 bars 的结果。若实际字段是日期字符串，应按市场本地日期解析，不能把它直接强转为整数。count=30 指查询条数，不承诺和可见区域同长。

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

当前函数只支持单一标的日线。分钟数据按日期做唯一键会被当成重复。遇到空交集时先查标的、市场与单位；存在交集时再查停牌、复权方向、数据修订和指标预热丢行。量额单位不明就暂缓比较量额。

## 5. FAQ

**Q：1. 为什么不直接把两边都截成最后二十行？**

**A：** 末日可能不同。先找共同且完整的交易日，再从共同索引中取最后二十个才有可比性。

**Q：2. 价格相等是否足以证明同一来源？**

**A：** 只能说所选行和所查字段相符。两次独立请求可能偶然给出相同结果，追溯来源还需要参数和时间记录。

## 6. 小结

保留差集和共同表比保存两张图更有用。下一次回放时，可以先知道哪一天进入或离开窗口，再决定是否需要检查计算公式。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
