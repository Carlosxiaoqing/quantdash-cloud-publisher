# 历史五分钟线和当日分时怎么验收？用两个交易日上午做对照

**一句话回答：** 把上个交易日上午的回放与今天上午的跟踪拆成两个用例，分别核对查询入口、时间戳归属和缺口，不能凭返回四十八行判定历史可用。

## 1. 先把与需求不符的结果列出来

数据表里恰好四十八行，最后一行属于今天下午。如果要复现上一交易日开盘后的走势，这张表可能一行也用不上。先按市场交易日历找两个相邻交易日，再指定同一代码、五分钟周期和上午交易段。节假日前后不要直接用自然日减一。

| 用例|候选调用|不通过的条件 |
| --- | --- | --- |
| 上个交易日上午|get 配合明确时间范围|结果只覆盖今天 |
| 当日上午|intraday|源日期不符 |
| 时点对比|统一复权和标签|起点与终点混用 |

## 2. 用 Python 复现关键步骤

下面只测试日期分组，合成时间戳一前一后，两个日期各应得到一个标签。窗口两端先都保留，方便辨认 09:30 是起始标签还是集合竞价标记。正式验收再按供应方规则构造应有标签，做缺项和额外项的集合差。

```python
from datetime import datetime
from zoneinfo import ZoneInfo

def morning(times, day):
    local = [datetime.fromtimestamp(t / 1000, ZoneInfo("Asia/Shanghai"))
             for t in times]
    labels = [t.strftime("%H:%M:%S") for t in local
              if t.date().isoformat() == day and 930 <= t.hour*100+t.minute <= 1130]
    if len(set(labels)) != len(labels):
        raise ValueError("duplicate")
    return sorted(labels)

def ms(text):
    return int(datetime.fromisoformat(text + "+08:00").timestamp()*1000)

sample = [ms("2026-12-23T09:35"), ms("2026-12-24T09:40")]
for date in ("2026-12-23", "2026-12-24"):
    print(date, morning(sample, date))
```

## 3. 接到获权数据源

获权后端可用 SDK 0.1.0 的两个入口各取一次样本。get 的 count 是最近条数，若不涵盖目标日，改用以毫秒表示的 start_time、end_time 限定范围，避免与 count 混用。intraday 面向当日，未提供任意历史日选择器。空表先记录，非空才读取 timestamp 列。

```python
from quantdash import QuantDash

def windows(symbol="600519.SH"):
    kd = QuantDash().klines
    recent = kd.get(symbol, period="5m", count=48, adjust="none", to_dataframe=True)
    today = kd.intraday(symbol, period="5m", to_dataframe=True)
    return recent, today
```

## 4. 适用范围与排查顺序

下列判断仅适用于示例 A 股时段。当前账户的历史分钟权限、最早日期和实际更新延迟未验证。只在获权且最近一年内核查；午休、停牌和未完成的最后一根分别标注。当日分时价格口径没有核清前不要直接与不复权历史做价差。

## 5. FAQ

**Q：1. 当日接口今天返回空，能判断没权限吗？**

**A：** 不能。先确认开市时间和市场状态，再核对响应错误及账户范围；成功空结果与明确拒绝要分开记录。

**Q：2. 五分钟间隔一致就能拼接吗？**

**A：** 先查边界标签、时区、是否含集合竞价和成交量单位。两套序列可以相差整根时间而看上去同样整齐。

## 6. 小结

验收表至少保存请求种类、目标交易日、首尾标签和缺失列表。这样才能说清支持的是当日观察、历史回放，还是其中一部分。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
