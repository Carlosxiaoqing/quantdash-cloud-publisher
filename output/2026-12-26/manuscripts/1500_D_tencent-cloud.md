# 切换股票后旧图突然回来？同时给成功和失败回调加代次检查

**一句话回答：** 请求发出时冻结标的和递增代次，只有与当前选择完全一致的响应才能更新图表，旧请求的失败与清理逻辑也必须遵守这条规则。

## 1. 复现一次先发后到

页面先查 A，用户随后点了 B。B 的数据先回来，标题与曲线都正确；稍后 A 超时，通用异常处理清空了画布。另一个变体是 A 成功得更晚，把 B 的标题留在旧图上。只在成功回调里比一次股票代码，只能处理其中一部分。

| 动作|保存的信息|允许的更新 |
| --- | --- | --- |
| 开始读取|代码与新代次|置为加载 |
| 成功返回|原请求标识|核对后替换数据 |
| 异常返回|同一标识|只改当前错误提示 |
| 结束清理|同一标识|只结束自己的加载状态 |

## 2. 在隔离环境验证处理逻辑

这个离线 Python 状态机不依赖浏览器，直接手工安排完成顺序。两轮都让 B 先完成，分别测试旧 A 返回数据和旧 A 报错。预期均丢弃旧请求且保留 20、21。再试 A、B、A 三次选择，第一轮 A 的标识也不能用于最后一轮。

```python
class Chart:
    def __init__(self):
        self.generation = 0
        self.symbol = None
        self.state = None

    def start(self, symbol):
        self.generation += 1
        self.symbol = symbol
        self.state = ("loading", symbol)
        return symbol, self.generation

    def finish(self, token, values=None, error=None):
        if token != (self.symbol, self.generation):
            return "discard"
        if error is not None:
            self.state = ("error", error)
        elif not values:
            self.state = ("empty", self.symbol)
        else:
            self.state = ("ready", tuple(values))
        return "accepted"

for fail in (False, True):
    chart = Chart()
    old = chart.start("A")
    latest = chart.start("B")
    chart.finish(latest, [20, 21])
    print(chart.finish(old, [10, 11], "timeout" if fail else None))
    print(chart.state)
```

## 3. 服务端取数与异常处理

实际行情由获权后端独立查日线。将完整证券代码传给 bars，核验后返回按时间排列的价格列表；在前端用局部常量捕获请求发出时的标识。服务端返回的证券、周期和复权方式也要对照，防止缓存键过窄导致拿错序列。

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

代次只解决本地提交顺序，不代表上游读取已经取消。可请求浏览器终止旧连接，后台仍需超时与并发限制。多图组件各自维护代次，组件销毁时令旧标识失效。异步计算指标、绘制完成和 finally 清理也要核对标识。

## 5. FAQ

**Q：1. 切换周期但不换代码怎么办？**

**A：** 每次影响数据的变化都增加代次，把周期、价格口径和窗口写入查询快照，同样走更新检查。

**Q：2. 当前请求失败能保留旧图吗？**

**A：** 若保留，必须清楚显示旧标的、原时刻和错误状态。否则清空当前图并提示重试，不能用新标题包装旧数据。

## 6. 小结

把标题、曲线和加载状态按同一个请求标识提交。验收时故意让失败比成功晚到，往往能找到正常点选时不易出现的界面错误。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
