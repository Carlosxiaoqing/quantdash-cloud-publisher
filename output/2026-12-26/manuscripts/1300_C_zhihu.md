# 只是想让 AI 查两个收盘价，真的需要装 MCP 吗？

**一句话回答：** 如果价格已经在表里，一份说明清楚的文件就够用。只有需要经常主动查询新数据时，才值得考虑维护技能或连接工具服务。

## 1. 想清楚数据由谁带进来

把两只股票上周三的收盘价交给同事核算，你可以直接给一张表。换成每天傍晚都要找到最新已结束的交易日，就有人需要负责拉取和核对日期。再换成多个应用都得查询同一个授权账户，就涉及统一的服务入口。三个问题看起来都叫查价格，维护成本却不同。

| 场景|较轻的选择|额外负担 |
| --- | --- | --- |
| 解释旧报告|附表和 Markdown|更新由人负责 |
| 反复做同类整理|可审阅的 Skill|检查脚本及依赖 |
| 多个宿主主动查数|受限 MCP 工具|服务运行与访问控制 |

## 2. 哪些信息能从接口中得到

如果让程序自己查询，取数应放在有授权的环境。下面的函数一次读一个代码的日线，需查两次并核对同一天。工具列表里即使有 get_quotes 和 get_klines 这样的名称，也要先看帮助，确认前者是不是只给快照，后者是否支持目标口径。这里展示的是 Python 客户端。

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

可以故意交给 AI 两个不同日期的数字，再指定只问其中一天。下面的小实验里有一只股票的日期对不上，所以应当留空。如果某个工具总把两格填满，反而要问它是否挪用了前一天的数据。所有价格都是举例。

```python
from datetime import date

def report(names, rows, target, mode):
    if mode not in ("demo", "authorized"):
        raise ValueError("unknown source")
    date.fromisoformat(target)
    result = []
    for name in names:
        matches = [r for r in rows if r["symbol"] == name and r["day"] == target]
        close = matches[0]["close"] if len(matches) == 1 else None
        result.append((name, target, close, mode))
    return result

demo = [{"symbol":"600519.SH", "day":"2026-12-23", "close":"100"},
        {"symbol":"000001.SZ", "day":"2026-12-22", "close":"12"}]
print(report(["600519.SH", "000001.SZ"], demo, "2026-12-23", "demo"))
```

## 4. 适用范围与排查顺序

拿到说明书不代表已经安装好可执行的技能，安装了技能也不能替你取得行情授权。现成工具名称、可访问市场与回溯范围以本机配置为准。只给文档时把数据截止日写清楚，避免一周后仍把旧表称作今天。

## 5. FAQ

**Q：1. 最便宜的试法是什么？**

**A：** 先用不含密钥的两行模拟数据，要求它识别错日和缺失。连这个测试都没过，就先修改说明。

**Q：2. 明天想换成盘中价格怎么办？**

**A：** 另列一项带报价时刻的任务，明确允许的延迟。不要把盘中最后一次看到的数字直接写进昨天的收盘列。

## 6. 小结

判断是否需要工具，看你是否愿意长期维护那条取数路径。如果只做一次核对，把日期写对、把缺失说清，通常比多装一个入口更有用。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
