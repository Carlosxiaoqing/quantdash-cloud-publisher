# Python 盘中异动监控：休眠后丢弃旧基线，再恢复短窗口提醒

**一句话回答：** 用源时间检查两条快照的跨度，唤醒、跨交易段或数据长时间中断后先重建基线，避免把十几分钟的变化算成一分钟异动。

## 1. 把告警条件改写成含时间的表达式

“涨幅超过百分之二就报警”少写了一个关键条件：相对哪个时刻。若目标是相邻两次观察间、且不超过一分钟的变动，电脑合盖前的最后一条记录就可能失去比较资格。记录源时间与本地接收时间，分别查数据空档与进程停顿。

| 条件|保留的状态|动作 |
| --- | --- | --- |
| 首次或唤醒|当前点|预热 |
| 重复或倒序|旧点|忽略 |
| 相差超过六十秒|当前点|记录断档 |
| 跨度合规|新基线|计算区间变化 |

## 2. 用 Python 复现关键步骤

下面模拟第 30 秒到第 900 秒之间没有采样。101 到 107 虽然跳幅明显，输出应是 gap。随后 107 到 108 才进入正常比较。这里计算的是限时相邻变化，若要求完整滚动一分钟，需要保留更长队列并定义如何选取左端点。

```python
def observe(previous, current, resumed=False):
    t, price = current
    if resumed or previous is None:
        return current, "warmup"
    old_t, old_price = previous
    if t <= old_t:
        return previous, "ignore"
    if t - old_t > 60_000:
        return current, "gap"
    if old_price <= 0 or price <= 0:
        return None, "invalid"
    return current, ("move" if abs(price / old_price - 1) >= 0.02 else "quiet")

state = None
for point in [(0, 100), (30_000, 101), (900_000, 107), (920_000, 108)]:
    state, decision = observe(state, point)
    print(point, decision)
```

## 3. 接到获权数据源

获权后端以每个代码独立的状态接收快照。先校验时间新鲜度与价格为有限正数，再把 timestamp 和 last_price 交给 observe。prev_close 用于日内相对昨收的统计，不参与本例。检测到操作系统唤醒或市场重新开盘时显式传入 resumed=True。

```python
from quantdash import QuantDash

def snapshot(symbol="600519.SH"):
    qd = QuantDash()
    df = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if df.empty:
        raise LookupError(symbol)
    part = df.loc[df["symbol"] == symbol, ["timestamp", "last_price", "prev_close"]]
    if len(part) != 1 or part.isna().any().any():
        raise ValueError("ambiguous or incomplete quote")
    return part.to_dict("records")[0]
```

## 4. 适用范围与排查顺序

此规则仅适用于同一连续交易时段。进程退出会清空内存，重启后必须等待新采样。若做持久化，恢复时同时核对规则版本、交易日和时间跨度。没有新的有效报价时应显示等待数据，不允许把缓存接收时间改成本机当前时间。

## 5. FAQ

**Q：1. 出现相同毫秒但价格不一样呢？**

**A：** 保留冲突记录并核查上游定义。示例忽略非递增时刻，避免把同一时刻解释为一段持续变化。

**Q：2. 午休也要重置吗？**

**A：** 短时连续监控应按交易段重置。若想研究午间跳变，另设跨段规则与独立事件名。

## 6. 小结

把断档次数和真正的阈值命中次数分开记录。运维需要看到数据中断，研究者需要看到可比较的价格变化，两者不能共用一个告警数字。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
