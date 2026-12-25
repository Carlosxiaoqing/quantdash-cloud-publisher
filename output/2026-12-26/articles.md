# QuantDash 2026-12-26 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-26_1300_A_csdn -->
#### CSDN

来源：Sheet2 第300行｜量研台导出的 Excel 过了一周还能看懂吗？

标题：用 pandas 给行情 Excel 加一张说明页：一周后仍能还原导出范围

摘要：把标的、周期、价格口径和实际日期范围写入文件名，再把数据来源、时区与有效行数放进说明页，避免同名文件覆盖。

正文：

**一句话回答：** 把标的、周期、价格口径和实际日期范围写入文件名，再把数据来源、时区与有效行数放进说明页，避免同名文件覆盖。

##### 1. 从两个都叫行情.xlsx 的文件开始

一份按日导出，一份按五分钟导出，文件管理器给第二份加了括号。后来复制到不同目录，括号也被去掉了。单看收盘价并不能反推出每行代表多长时间。若量研台已有导出，先打开行情和说明核对字段，缺什么就在自己的归档流程里补什么。别直接改掉只读留存的下载件。

| 字段|从哪里取|用途 |
| --- | --- | --- |
| symbol 与 period|实际请求或图表设置|区分标的和周期 |
| adjust|价格设置|避免混算 |
| 起止日期|有效时间列|防止把申请范围当实得 |
| source|运行模式|区分练习与获权数据 |

##### 2. 用 Python 复现关键步骤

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

##### 3. 接到获权数据源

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

##### 4. 适用范围与排查顺序

文件名不代表经过验证的数据质量。同一天内的两次分钟级导出仍可能重名，再加起止时分与版本号。说明页可以记录筛选条件和导出时间，禁止写入个人密钥。若要保留跨周版本，在外部清单记录文件摘要与工具版本。

##### 5. FAQ

**Q：1. 没有说明页还能补救吗？**

**A：** 回查当时的请求日志或图表参数。依据不足的字段标记未知，不要拿当前页面的默认值倒填。

**Q：2. 只看两行时间差能判断周期吗？**

**A：** 缺行和午休会改变相邻间隔。用时间差发现异常，再用请求参数确认周期。

##### 6. 小结

完成导出后随机抽一份文件，先读说明再核对首尾时间、条数和周期。离开当前电脑仍能完成这一步，说明归档保留了足够的上下文。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=csdn)

---

<!-- article:2026-12-26_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第282行｜网页行情每秒刷新一次，如何证明慢请求没有越积越多？

标题：行情页面每秒轮询一次，如何测出慢请求造成的并发堆积

摘要：同时记录每次开始、结束和仍在途的请求数，用固定间隔和完成后调度做对照，并以选择代次阻止过期结果回写。

正文：

**一句话回答：** 同时记录每次开始、结束和仍在途的请求数，用固定间隔和完成后调度做对照，并以选择代次阻止过期结果回写。

##### 1. 一秒刷新到底约束了哪个时刻

如果一个请求需要 2.4 秒，下一次定时器仍在第一秒触发，第三次就会与前两次重叠。请求耗时固定时数量会稳定在一个峰值；若挂起永不结束，情况才会随时间恶化。区分“有并发”和“积压持续增长”可以避免误诊。

| 指标|怎么记录|异常信号 |
| --- | --- | --- |
| 在途数|开始加一结束减一|长期只增不减 |
| 最大年龄|当前时间减最早开始|超过超时约定 |
| 弃用结果|代次不匹配|切换频繁或请求慢 |

##### 2. 在隔离环境验证处理逻辑

用最小堆保存模拟结束时间，八秒窗口内固定调度峰值为三，串行调度为一。最后一行模拟从 A 切到 B 又切回 A，仅比代码会误收旧值。浏览器中把下一次计时放在请求完成的清理分支，切换时取消旧计时器并请求中止旧读取。

```python
from heapq import heappush, heappop

def simulate(fixed, duration=2.4):
    queue, start, peak = [], 0.0, 0
    while start < 8:
        while queue and queue[0] <= start:
            heappop(queue)
        heappush(queue, start + duration)
        peak = max(peak, len(queue))
        start += 1 if fixed else duration + 1
    return peak

def accept(reply, selected):
    return (reply["symbol"], reply["generation"]) == selected

print(simulate(True), simulate(False))
print(accept(dict(symbol="A", generation=1), ("A", 3)))
```

##### 3. 服务端取数与异常处理

受控后端读取含毫秒时间戳的最新价与昨收，前端只访问自己的授权接口。为每次请求同时传回请求号和选择代次，渲染前核对 symbol 与时间顺序。服务端日志也要独立统计在途数，因为取消浏览器等待不一定取消上游工作。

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

##### 4. 适用范围与排查顺序

这里的固定耗时不代表线上延迟。把测试替身改为慢速、超时、失败交替，检查异常路径是否也会释放计数。设置并发上限与超时预算，限流时延长间隔。页面隐藏后暂停轮询，恢复可见时只安排一轮，不回放错过的全部节拍。

##### 5. FAQ

**Q：1. 完成后再等一秒还能每秒得到一次结果吗？**

**A：** 不能，间隔还包含取数耗时。若要求保持节拍，可在忙时跳过新一轮并单独统计跳过次数。

**Q：2. 在途数回到零就安全了吗？**

**A：** 还要看最后显示的源时间和标的。慢响应可能在结束之前把更早的数值写到了最新页面。

##### 6. 小结

用峰值、最老请求年龄和过期回写次数一起验收。这样既能查出占用资源的请求，也能发现资源已经释放但页面显示错误的情形。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第300行｜量研台导出的 Excel 过了一周还能看懂吗？

标题：一周前导出的股票 Excel 还能用吗？先做一次不打开网页的复核

摘要：关掉行情页后，如果只看文件就能解释每行的时间跨度、价格口径和来源，这份表才适合交给下周的自己继续分析。

正文：

**一句话回答：** 关掉行情页后，如果只看文件就能解释每行的时间跨度、价格口径和来源，这份表才适合交给下周的自己继续分析。

##### 1. 把两份同名表交给一个没看过图的人

对方最先问的可能是“这两个 10.2 有什么区别”。一个可能代表某天结束时的价格，另一个只是盘中短短五分钟的最后一笔。如果两张表都只写了日期，甚至无法确定它们是否在同一时刻结束。先读说明，再回到行情页对照，往往比翻聊天记录快得多。

| 问题|查哪一项|不能用什么猜 |
| --- | --- | --- |
| 哪只证券|含市场的完整代码|工作簿所在目录 |
| 什么周期|明确的时间粒度|表格总行数 |
| 能否同图比较|复权与币种|相近价格 |
| 来自哪里|模拟或获权查询|软件图标 |

##### 2. 哪些信息能从接口中得到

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

##### 3. 把判断放进一个小实验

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

##### 4. 适用范围与排查顺序

有说明页不代表内容一定正确。把首行、末行和有效记录总数与说明互相核对，注意隐藏行与筛选器。跨时区共享时保留源时间以及本地解释。对于缺少来源说明的文件，宁可暂时只作练习，也不把它混进真实研究。

##### 5. FAQ

**Q：1. 可以把模拟和真实样本存在一个目录吗？**

**A：** 最好分开，并让工作簿自己也标明模式。单个文件被转发后，目录名就失去了作用。

**Q：2. 为什么不用今天重新下载一份？**

**A：** 滚动窗口会移动，历史也可能修订。保留旧文件才有机会解释旧图当时为什么是那个样子。

##### 6. 小结

把文件名当目录索引，把说明页当作数据的使用说明。两个地方各留一点信息，下次就能从一张表继续工作。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-26_1500_A_csdn -->
#### CSDN

来源：Sheet2 第304行｜为什么单只日线能查，换成全市场行情就不行？

标题：单股日线能查，整池快照却失败：按参数、授权和覆盖逐层排查

摘要：一次单股日线成功只能证明那次请求可用。按单股快照、代码列表和市场池逐步改变查询范围，才能缩小错误发生的环节。

正文：

**一句话回答：** 一次单股日线成功只能证明那次请求可用。按单股快照、代码列表和市场池逐步改变查询范围，才能缩小错误发生的环节。

##### 1. 先把两个同时变化的条件拆开

从一只股票的日线直接跳到整个市场的盘口观察，既换了接口，也换了标的范围。收到异常后盲目把 count 改小，往往连参数都改错了。先在同一运行环境保留一个获权单股查询作对照，再逐项改变输入。每次记录方法、字段、错误类型和返回数，禁止保存认证头。

| 调用|用途|检查点 |
| --- | --- | --- |
| klines.get|单只日线|标的与周期 |
| quotes.get 的 symbols|单个或多个快照|是否漏回代码 |
| quotes.get 的 universes|池级行情|市场池权限与覆盖范围 |

##### 2. 用 Python 复现关键步骤

先离线运行 route。前两组各生成一种合法形状，空列表和同时传两种范围应在本地失败。应用只允许指定的池名，若需要扩展要单独审核。这个检查只处理形状，完整代码的有效性还要用元数据和实际授权核对。

```python
def route(symbols=None, pool=None):
    if (symbols is None) == (pool is None):
        raise ValueError("provide one scope")
    if pool is not None:
        if pool != "CN_Stock":
            raise ValueError("unsupported pool in this app")
        return {"universes": pool}
    if not isinstance(symbols, list) or not symbols:
        raise ValueError("expected a non-empty list")
    if not all(isinstance(s, str) and s.strip() for s in symbols):
        raise ValueError("invalid code")
    return {"symbols": list(dict.fromkeys(s.strip() for s in symbols))}

for codes, pool in [(["600519.SH"], None), (None, "CN_Stock"),
                    ([], None), (["000001.SZ"], "CN_Stock")]:
    try:
        print(route(codes, pool))
    except ValueError as exc:
        print(str(exc))
```

##### 3. 接到获权数据源

后端通过 QUANTDASH_API_KEY 配置授权。按 daily、one、list、pool 的顺序分别调用下方函数，不自动循环。先查控制台对当前模式的说明，未获整池许可就停在 list。单只和多只用同一个 symbols 参数，整池另走 universes；不要把两者拼在一次请求里。

```python
from quantdash import QuantDash

def read(scope):
    qd = QuantDash()
    if scope == "daily":
        return qd.klines.get("600519.SH", period="1d", count=1, adjust="none")
    if scope == "one":
        return qd.quotes.get(symbols=["600519.SH"])
    if scope == "list":
        return qd.quotes.get(symbols=["600519.SH", "000001.SZ"])
    if scope == "pool":
        return qd.quotes.get(universes="CN_Stock")
    raise ValueError(scope)
```

##### 4. 适用范围与排查顺序

参数错误通常能在本地复现。收到服务端拒绝先区分凭证、访问范围和频率限制；成功空表再查市场状态与标的覆盖。当前免费范围未验证，最小验证路径是先做离线检查，再按账户明确允许的最小请求验证，不承诺任何请求免计费。

##### 5. FAQ

**Q：1. 拆成几千次单股就可以替代整池吗？**

**A：** 不能据此绕过权限。即使允许逐只读取，还涉及时间错位、退市样本和请求预算，数据语义也不同。

**Q：2. 单只报价缺一条该怎么办？**

**A：** 按完整代码做请求与响应的集合差，记录缺项。把缺失写成零价格会污染后续涨跌幅统计。

##### 6. 小结

保存第一次失败之前最后一条成功请求及两者的参数差异。排查就能从一组可复核的条件开始，无需反复换密钥碰运气。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第286行｜多个行情任务同时启动，怎样把配额分给交互查询与后台补数？

标题：多个行情任务抢配额时，怎样给交互查询保留容量？

摘要：把交互与补数分成两个队列，共用一个总预算，每个调度周期先保障少量交互容量，再让补数借用空闲部分。

正文：

**一句话回答：** 把交互与补数分成两个队列，共用一个总预算，每个调度周期先保障少量交互容量，再让补数借用空闲部分。

##### 1. 先确定一个预算单位指什么

后台一次补数可能涉及上百只代码，用户打开详情页只要一只。若两个动作各记为一次，就会低估自动分块的开销。真实系统按服务方的计量规则把工作换算为成本，在出站位置核销。队列任务数、网络请求次数和数据库写入次数应分别观察。

| 计数|发生位置|用途 |
| --- | --- | --- |
| 入队数|接收任务|测需求 |
| 预算消耗|实际出站|控制峰值 |
| 重试量|异常处理|追踪放大 |
| 写入行数|存储端|检查有效产出 |

##### 2. 在隔离环境验证处理逻辑

合成调度器每轮四个单位，启动时有十六个补数项，随后三轮各来一个交互项。关闭保留时，交互项在编号为 4 的第五轮才一起获得服务；开启后它们能各自在到达轮执行。返回的第二项保存双队列积压，便于比较最后一项补数被推迟了多久。

```python
from collections import deque

def schedule(reserve):
    queues = {"ui": deque(), "backfill": deque([0]*16)}
    waits, backlog = [], []
    for tick in range(6):
        if tick in (1, 2, 3):
            queues["ui"].append(tick)
        budget = 4
        if reserve and queues["ui"]:
            waits.append(tick - queues["ui"].popleft())
            budget -= 1
        while queues["backfill"] and budget:
            queues["backfill"].popleft()
            budget -= 1
        while queues["ui"] and budget:
            waits.append(tick - queues["ui"].popleft())
            budget -= 1
        backlog.append((len(queues["ui"]), len(queues["backfill"])))
    return waits, backlog

print(schedule(False))
print(schedule(True))
```

##### 3. 服务端取数与异常处理

获权后端要对照实际分块核算。下例向两只标的请求三十根日线，取回后检查缺失或空表。扩展到更大清单时，SDK 可能并发发送多批请求；若只能控制调用入口，应限制每次清单长度和并行数，预留重试成本，并核对出站计数。

```python
from quantdash import QuantDash

def history():
    names = ["600519.SH", "000001.SZ"]
    frames = QuantDash().klines.batch(names, period="1d", count=30,
                                      adjust="none", to_dataframe=True)
    missing = [s for s in names if s not in frames or frames[s].empty]
    return frames, missing
```

##### 4. 适用范围与排查顺序

模拟每项等价不代表真实计费。分布式部署需要共享预算或事先分配节点份额，避免每个进程都拿到完整上限。保留容量只调整优先级，不增加授权；遇到服务端限流应按要求等待并收缩任务量，不使用多个密钥绕行。

##### 5. FAQ

**Q：1. 交互请求持续很多会不会饿死补数？**

**A：** 给两边都设最小服务份额和最长等待告警。当合计需求超过长期容量时，必须削峰或减少非必要工作。

**Q：2. 失败重试放回队首吗？**

**A：** 先判断错误能否恢复，再按截止时间和退避规则重新排队。反复失败的任务进入单独的排查清单。

##### 6. 小结

对比策略时同时看交互等待和补数清空时间。前者改善而后者长期积压，就需要重新估算每轮真实可用的预算。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第304行｜为什么单只日线能查，换成全市场行情就不行？

标题：能查一只股票的历史，为什么还看不到整个 A 股市场？

摘要：单只股票的历史记录和一整个市场的当前报价回答的是两个问题。要判断卡在哪里，最好先确认同一只股票能否读到快照。

正文：

**一句话回答：** 单只股票的历史记录和一整个市场的当前报价回答的是两个问题。要判断卡在哪里，最好先确认同一只股票能否读到快照。

##### 1. 先问自己真正需要多大的范围

如果你只关心自选股里的十个代码，读取市场池再过滤会多出权限和范围问题。相反，若你要统计市场里上涨的比例，一份便利抽取的自选股列表又不能充当全体。先把想回答的问题写成一句话，再选所需数据，能少走很多弯路。

| 想知道什么|可以先尝试|仍要核对 |
| --- | --- | --- |
| 一只股票昨天怎样|日线|是否已收盘 |
| 两只股票此刻怎样|指定代码快照|时间是否接近 |
| 市场有多少只上涨|获权市场池|样本覆盖与缺项 |

##### 2. 哪些信息能从接口中得到

如果你有可用账户，先看控制台写明的可访问范围。下面的例子把历史、单个快照、列表和市场池做成四个独立选项。只试自己被允许的那一项，个人密钥由运行环境提供。拿到数字后还要看具体代码和报价时间，别把行情返回的条数当上市公司总数。

```python
from quantdash import QuantDash

def read(scope):
    qd = QuantDash()
    if scope == "daily":
        return qd.klines.get("600519.SH", period="1d", count=1, adjust="none")
    if scope == "one":
        return qd.quotes.get(symbols=["600519.SH"])
    if scope == "list":
        return qd.quotes.get(symbols=["600519.SH", "000001.SZ"])
    if scope == "pool":
        return qd.quotes.get(universes="CN_Stock")
    raise ValueError(scope)
```

##### 3. 把判断放进一个小实验

这里给了四个无需联网的请求选择。你可以把同一只股票和整个市场同时交给程序，它会拒绝猜测。这个小例子能帮助你读懂一些报错：有些错误在请求离开电脑前已经发生，当然也就不能只靠升级账户解决。

```python
def route(symbols=None, pool=None):
    if (symbols is None) == (pool is None):
        raise ValueError("provide one scope")
    if pool is not None:
        if pool != "CN_Stock":
            raise ValueError("unsupported pool in this app")
        return {"universes": pool}
    if not isinstance(symbols, list) or not symbols:
        raise ValueError("expected a non-empty list")
    if not all(isinstance(s, str) and s.strip() for s in symbols):
        raise ValueError("invalid code")
    return {"symbols": list(dict.fromkeys(s.strip() for s in symbols))}

for codes, pool in [(["600519.SH"], None), (None, "CN_Stock"),
                    ([], None), (["000001.SZ"], "CN_Stock")]:
    try:
        print(route(codes, pool))
    except ValueError as exc:
        print(str(exc))
```

##### 4. 适用范围与排查顺序

知道 SDK 有这个参数不代表你的套餐能调用它。对免费试用，最稳妥的起点是本地模拟，再核实当下的费用与许可。若同一环境下列表成功而市场池被明确拒绝，留存脱敏错误编号与请求范围，向服务方确认即可。

##### 5. FAQ

**Q：1. 市场池里为什么找不到我关心的股票？**

**A：** 检查它是否属于所选市场和证券类别，再看该次是否缺报或停牌。不要把不在列表里直接解释成退市。

**Q：2. 看到价格就能拿来算今天的表现吗？**

**A：** 还要核对交易日期、最新价和昨收是否有效。休市时看到的快照也可能来自上一个交易段。

##### 6. 小结

先把需要的范围说清楚，再逐个验证。这样你会知道问题是请求写错、访问权不足，还是数据范围本来就不符合研究需要。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-26_1300_B_csdn -->
#### CSDN

来源：Sheet2 第301行｜电脑合盖再打开，盘中异动提醒还可信吗？

标题：Python 盘中异动监控：休眠后丢弃旧基线，再恢复短窗口提醒

摘要：用源时间检查两条快照的跨度，唤醒、跨交易段或数据长时间中断后先重建基线，避免把十几分钟的变化算成一分钟异动。

正文：

**一句话回答：** 用源时间检查两条快照的跨度，唤醒、跨交易段或数据长时间中断后先重建基线，避免把十几分钟的变化算成一分钟异动。

##### 1. 把告警条件改写成含时间的表达式

“涨幅超过百分之二就报警”少写了一个关键条件：相对哪个时刻。若目标是相邻两次观察间、且不超过一分钟的变动，电脑合盖前的最后一条记录就可能失去比较资格。记录源时间与本地接收时间，分别查数据空档与进程停顿。

| 条件|保留的状态|动作 |
| --- | --- | --- |
| 首次或唤醒|当前点|预热 |
| 重复或倒序|旧点|忽略 |
| 相差超过六十秒|当前点|记录断档 |
| 跨度合规|新基线|计算区间变化 |

##### 2. 用 Python 复现关键步骤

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

##### 3. 接到获权数据源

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

##### 4. 适用范围与排查顺序

此规则仅适用于同一连续交易时段。进程退出会清空内存，重启后必须等待新采样。若做持久化，恢复时同时核对规则版本、交易日和时间跨度。没有新的有效报价时应显示等待数据，不允许把缓存接收时间改成本机当前时间。

##### 5. FAQ

**Q：1. 出现相同毫秒但价格不一样呢？**

**A：** 保留冲突记录并核查上游定义。示例忽略非递增时刻，避免把同一时刻解释为一段持续变化。

**Q：2. 午休也要重置吗？**

**A：** 短时连续监控应按交易段重置。若想研究午间跳变，另设跨段规则与独立事件名。

##### 6. 小结

把断档次数和真正的阈值命中次数分开记录。运维需要看到数据中断，研究者需要看到可比较的价格变化，两者不能共用一个告警数字。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第283行｜同一秒有二十个页面查同一只股票，如何只发起一次上游读取？

标题：用 asyncio 合并相同股票快照请求：二十个等待者只共享一次读取

摘要：在单个事件循环中按有效授权范围与完整查询参数登记进行中的任务，其他请求等待同一结果，读取结束后立即撤销登记。

正文：

**一句话回答：** 在单个事件循环中按有效授权范围与完整查询参数登记进行中的任务，其他请求等待同一结果，读取结束后立即撤销登记。

##### 1. 先弄清哪些查询可以共用

二十个页面都打开同一行股票，但不同用户的市场授权、延迟级别和字段可能不同。服务器先校验每个请求，再根据服务端确认的租户与授权版本构造键。不能接受浏览器自报的权限标签，也不要把原始密钥拼入日志或缓存键。

| 维度|处理|漏掉的风险 |
| --- | --- | --- |
| 租户与权限版本|服务端确定|跨用户泄露 |
| 标的与查询种类|规范化后入键|回错数据 |
| 未完成任务|共享引用|上游并发过高 |
| 完成后的结果|移出字典|意外变成长缓存 |

##### 2. 在隔离环境验证处理逻辑

示例的第一次模拟读取故意超时，二十个同时等待的调用应共享这一次失败。随后两个不同租户各读一次，总调用数应到三。回调先检查任务身份，避免旧任务结束时删掉同键的新任务。shield 让一个用户取消等待时不连带取消其他人。

```python
import asyncio

class Flights:
    def __init__(self):
        self.active = {}

    async def read(self, tenant, scope, symbol, loader):
        key = (tenant, scope, symbol, "quote")
        task = self.active.get(key)
        if task is None or task.done():
            task = asyncio.create_task(loader(symbol))
            self.active[key] = task
            def cleanup(done):
                if self.active.get(key) is done:
                    self.active.pop(key)
                if not done.cancelled():
                    done.exception()
            task.add_done_callback(cleanup)
        return await asyncio.shield(task)

async def test():
    calls = []
    async def fake(name):
        calls.append(name)
        await asyncio.sleep(0.01)
        if len(calls) == 1:
            raise TimeoutError()
        return name
    f = Flights()
    results = await asyncio.gather(
        *(f.read("A", "read", "X", fake) for _ in range(20)),
        return_exceptions=True)
    print(len(calls), sum(isinstance(x, TimeoutError) for x in results))
    await asyncio.gather(*(f.read(t, "read", "X", fake) for t in ["A", "B"]))
    print(len(calls))

if __name__ == "__main__":
    asyncio.run(test())
```

##### 3. 服务端取数与异常处理

实际后端可给同步 snapshot 包一层异步 loader，在其中 await asyncio.to_thread(snapshot, symbol)，并为上游本身设置可控的超时。例子传回一个字典，调用者若要修改字段应先复制。不同报价时点或访问范围的用户即便看同一代码也不应强行合并。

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

##### 4. 适用范围与排查顺序

该实现只支持单进程、单事件循环。字典查找与登记之间没有 await，跨线程使用时这个前提就变了。上游请求完成后新请求会再次取数，同一秒先后到达不一定只读一次。如果确需短期复用，另外规定授权范围、过期时长和旧值标识。

##### 5. FAQ

**Q：1. 所有等待者都断开怎么办？**

**A：** 这里允许上游在自己的超时范围内结束并取走异常。若要主动取消，可维护等待者计数，并确认底层 I/O 确实支持取消。

**Q：2. 首个请求失败会不会引发集体重试？**

**A：** 可能。让同键的重试也通过同一个入口，并由统一预算控制退避，避免每个网页各发一轮。

##### 6. 小结

先用失败和跨租户两个用例检查共享边界，再统计上游调用数。只降低请求量却把权限不同的结果混在一起，不能算合格。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第301行｜电脑合盖再打开，盘中异动提醒还可信吗？

标题：合上电脑再打开，弹出的“一分钟异动”值得相信吗？

摘要：先看两次报价各自的时间。如果中间隔了一顿午饭，提醒只能说明两次观察有差距，无法据此认定变化发生在最后一分钟。

正文：

**一句话回答：** 先看两次报价各自的时间。如果中间隔了一顿午饭，提醒只能说明两次观察有差距，无法据此认定变化发生在最后一分钟。

##### 1. 一条通知里最好有两个时间

早上最后一次看见 101，回来时已经是 107。屏幕上只写“刚刚上涨”，这个刚刚可能指程序恢复工作，也可能指消息刚到。它没有交代价格在哪一刻变化。让提醒显示从什么时候的什么价格，到什么时候的什么价格，很多误解就消失了。

| 信息|能回答什么|不能回答什么 |
| --- | --- | --- |
| 报价时间|这条数据有多旧|两点之间每一笔变化 |
| 弹窗时间|何时看到通知|变化发生时刻 |
| 最近一次成功采样|程序有没有停过|停顿期间的路径 |

##### 2. 哪些信息能从接口中得到

用配置好个人访问权限的后端可以看到快照中的最新价、昨收和毫秒时间。想看今天相对昨天怎么样，可以拿昨收做比较。想看合盖前后一小段内的变化，则必须有足够接近的两条观测，还要知道中间有没有重新开市。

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

##### 3. 把判断放进一个小实验

假设观察只在四个时刻进行，前两次间隔半分钟，然后缺了很长一段，最后再过二十秒。试着把 107 换成 120，断档判断仍然不变。因为不管跳了多高，缺失的时间证据都不会因此回来。例子里的百分之二只是规则示意。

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

##### 4. 适用范围与排查顺序

唤醒后的第一条数据仅适用于重建观察起点。若它本身也是旧缓存，还要继续等。关掉程序后，本地变量会消失；即使软件把基线写进文件，超过时间或跨过交易段也不能当作连续观察。休眠期间发生过什么，需要另外核对获权历史资料。

##### 5. FAQ

**Q：1. 为什么恢复后宁可少报一次？**

**A：** 可以单独提示离线期间前后价差较大，但不能给它贴上短时急变的标签。两种消息的证据要求不同。

**Q：2. 程序移到一直开机的服务器就够了吗？**

**A：** 网络、上游和工作线程仍可能停顿。服务器解决的是电脑合盖问题，报价本身的时间仍要检查。

##### 6. 小结

看到突发提醒，先找首尾时刻、观察长度和是否刚刚恢复。缺了这些背景，价格差只能说明两张截图不同。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-26_1500_B_csdn -->
#### CSDN

来源：Sheet2 第305行｜一只股票全天涨幅很小，如何拆开隔夜跳空与日内变化？

标题：日涨幅只有 0.1%，开盘却跳高 10%：用 Python 拆解两段收益

摘要：以同一价格口径的前收、今开和今收为三个端点，把隔夜与日内变化按增长倍数相乘，再用直接计算的日收益检查残差。

正文：

**一句话回答：** 以同一价格口径的前收、今开和今收为三个端点，把隔夜与日内变化按增长倍数相乘，再用直接计算的日收益检查残差。

##### 1. 为什么两个百分数不能直接相加

假设昨天收在 100，今天开在 110，最后收在 100.10。隔夜相对 100 上涨百分之十，日内相对 110 下跌百分之九。直接相加会得到百分之一，但实际变化只有千分之一。少算的交叉项正是两个收益的乘积，等于负零点九个百分点。

| 区间|计算方式|分母 |
| --- | --- | --- |
| 隔夜|今开除以前收减一|前收 |
| 日内|今收除以今开减一|今开 |
| 全天|今收除以前收减一|前收 |
| 校验|两段增长倍数之积减全天倍数|无量纲 |

##### 2. 用 Python 复现关键步骤

示例以字符串创建十进制价格，保留中间计算精度。第二轮把参考价换成 90，模拟除权时把调整后的参考价错接到另一口径。此时恒等式依然可能成立，但经济含义已经变了。检查残差只能发现计算错误，不能替你发现数据来源混用。

```python
from decimal import Decimal as D

def split(previous, opening, closing):
    p, o, c = map(D, (previous, opening, closing))
    if not all(v.is_finite() and v > 0 for v in (p, o, c)):
        raise ValueError("nonpositive or invalid price")
    gap, session = o/p - 1, c/o - 1
    day = c/p - 1
    residual = (1+gap)*(1+session) - 1 - day
    return gap, session, day, residual

for previous in ("100", "90"):
    print(split(previous, "110", "100.10"))
```

##### 3. 接到获权数据源

后端获权读取按时间排序的不复权日线。选取相邻两个确认收完的有效交易日，前一行取 close，后一行取 open 和 close。排除当前未走完的交易日，核查停牌造成的长间隔。volume 和 amount 用来辅助查异常，未确认单位前不参与计算。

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

##### 4. 适用范围与排查顺序

这套分解仅适用于端点定义明确的价格变化，不能自动得到现金分红再投资后的总收益。遇到拆股、除息与配股，保留事件信息并统一参考口径。展示时最后再转为百分数，残差判断应在未四舍五入的值上完成。

##### 5. FAQ

**Q：1. 零开盘价可以用昨收代替吗？**

**A：** 不可以。这样会强制隔夜收益为零，把所有变化压到日内。先查停牌或字段缺失。

**Q：2. 为什么分钟首条价格与日线开盘不一致？**

**A：** 先看分钟标签、竞价处理和交易时段定义。两个字段的形成规则没有对齐时不能直接互换。

##### 6. 小结

把三组端点、两段变化和残差放在同一行。程序负责验证恒等式，研究者还要检查三个价格是否真的属于可比较的口径。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=returns&utm_source=csdn)

---

<!-- article:2026-12-26_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第287行｜股票 MCP 应该拆成几个工具？从查报价和查历史的参数冲突谈起

标题：股票 MCP 工具如何拆分：给报价和历史日线各写一份参数约束

摘要：将多代码快照和单代码历史拆成两个只读工具，分别限定字段、周期、数量与可访问标的，在请求发出前拒绝互相冲突的参数。

正文：

**一句话回答：** 将多代码快照和单代码历史拆成两个只读工具，分别限定字段、周期、数量与可访问标的，在请求发出前拒绝互相冲突的参数。

##### 1. 一个万能查询入口会让哪些错误通过

假设工具同时接受 symbols、universes、symbol、period 和 count。模型询问一只股票最近五天，可能顺手把上轮的市场池也带进来。若服务端选择一个字段静默忽略其他字段，使用者甚至不知道查错了范围。将工具按返回形状拆开，错误就能定位到具体字段。

| 工具|允许输入|返回约定 |
| --- | --- | --- |
| get_quotes|非空代码数组|每个代码的快照与缺项 |
| get_klines|一个代码及日线条数|按时间排序的序列 |
| 未登记工具|无|拒绝执行 |

##### 2. 在隔离环境验证处理逻辑

本地验证器限定两个示范标的，列表长度最多五项，历史限一至三十根日线。三组错误分别覆盖空数组、同时给代码和市场池、非法周期。这里用 type 检查整数以拒绝布尔值。线上应由服务端按当前用户生成允许列表，不能把示范名单当授权。

```python
def validate(tool, args):
    if not isinstance(args, dict):
        raise TypeError("object required")
    if tool == "get_quotes":
        if set(args) != {"symbols"}:
            raise ValueError("only symbols allowed")
        codes = args["symbols"]
        if not isinstance(codes, list) or not 1 <= len(codes) <= 5:
            raise ValueError("one to five codes")
    elif tool == "get_klines":
        if set(args) != {"symbol", "period", "count"}:
            raise ValueError("wrong fields")
        n = args["count"]
        if args["period"] != "1d" or type(n) is not int or not 1 <= n <= 30:
            raise ValueError("bad range")
        codes = [args["symbol"]]
    else:
        raise ValueError("unknown tool")
    if any(c not in ("600519.SH", "000001.SZ") for c in codes):
        raise ValueError("outside authorized example")
    return list(dict.fromkeys(codes))

for name, args in [("get_quotes", {"symbols":[]}),
                   ("get_quotes", {"symbols":["600519.SH"], "universes":"CN_Stock"}),
                   ("get_klines", {"symbol":"000001.SZ", "period":"7x", "count":5})]:
    try:
        validate(name, args)
    except ValueError as exc:
        print(str(exc))
```

##### 3. 服务端取数与异常处理

下方给出校验后分发的 Python 函数，与上一段放在同一模块。快照调用 quotes.get，日线调用 klines.get 并显式选不复权。通过环境变量在受信端注入密钥，返回给调用者之前再加数据时间、价格定义和缺项，避免直接暴露底层错误。

```python
from quantdash import QuantDash

def dispatch(tool, args):
    codes = validate(tool, args)
    with QuantDash() as qd:
        if tool == "get_quotes":
            return qd.quotes.get(symbols=codes)
        return qd.klines.get(codes[0], period="1d",
                             count=args["count"], adjust="none")
```

##### 4. 适用范围与排查顺序

这里未验证特定 MCP 安装包采用哪些工具名称。例子只覆盖业务参数和调用映射，协议协商、工具描述、会话身份与响应编码仍要由宿主实现。模型不能传任意 URL、请求头或凭证。若要支持全市场查询，单独审核权限及成本。

##### 5. FAQ

**Q：1. 是不是每个参数都要拆一个工具？**

**A：** 不用。相同权限、结果形状与计量规则的变化可以作为参数，例如同一日线工具内改变条数。

**Q：2. 输入合法就一定成功吗？**

**A：** 还要看实际账户、服务状态和数据范围。工具应区分参数失败、拒绝访问和有效空结果，不能让模型盲目重试。

##### 6. 小结

用负例驱动工具设计。只要一个额外字段可能改变查询权限、成本或时间含义，就值得把它从当前入口明确排除。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第305行｜一只股票全天涨幅很小，如何拆开隔夜跳空与日内变化？

标题：股票收盘几乎没变，为什么盯盘时却感觉跌了很多？

摘要：看昨收到今收，和看开盘到收盘，起点差了一个隔夜跳空。股票完全可能全天微涨，开盘后却一路回落。

正文：

**一句话回答：** 看昨收到今收，和看开盘到收盘，起点差了一个隔夜跳空。股票完全可能全天微涨，开盘后却一路回落。

##### 1. 用三个价格还原这一天

昨天收盘时价格是 100，今天一开盘跳到 110，傍晚只剩 100.10。昨晚看完收盘就离开的人，看到的是多了 0.10。开盘才打开软件的人，看到的是回落 9.90。两个人都没看错，他们脑子里的起点不同。至于当天中途走过什么路径，这三个数字本身并没有说。

| 从哪里开始看|走到哪里|相对变化 |
| --- | --- | --- |
| 昨天收盘|今天开盘|上涨 10% |
| 今天开盘|今天收盘|下跌 9% |
| 昨天收盘|今天收盘|上涨 0.1% |

##### 2. 哪些信息能从接口中得到

如果从独立的 Python 查询中找这三个价格，先核实收盘已经完成，读前一天的收盘和下一天的开收。示例明确选择不复权。遇上除权日，行情软件显示的比较基准可能经过处理，最好先问清图上所谓的昨收具体是什么。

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

##### 3. 把判断放进一个小实验

可以把 100 当成一把刻度尺，先放大到 1.10 倍，再缩到这个新长度的 0.91 倍。两次操作后得到 1.001 倍。代码的最后一项用来检查两种算法差多少。第二次故意换一个昨收，提醒我们输入口径同样重要。

```python
from decimal import Decimal as D

def split(previous, opening, closing):
    p, o, c = map(D, (previous, opening, closing))
    if not all(v.is_finite() and v > 0 for v in (p, o, c)):
        raise ValueError("nonpositive or invalid price")
    gap, session = o/p - 1, c/o - 1
    day = c/p - 1
    residual = (1+gap)*(1+session) - 1 - day
    return gap, session, day, residual

for previous in ("100", "90"):
    print(split(previous, "110", "100.10"))
```

##### 4. 适用范围与排查顺序

两段收益不代表任何人的实际交易盈亏。谁在哪个时刻买入、能否成交、有没有分红与费用，都需要另一套证据。连续两个有效交易日中间可能隔着长假，把“隔夜”理解为从一次收盘到下一次开盘更准确。

##### 5. FAQ

**Q：1. 把涨十和跌九抵消，为什么还差这么多？**

**A：** 后面的百分之九是按 110 算的，扣掉的是 9.9。直接相加相当于两次都用 100 作基准。

**Q：2. 能看出盘中最大跌幅吗？**

**A：** 不能。要研究从峰值回落多少，需要有先后顺序的更细价格记录，知道最高和最低也未必知道谁先出现。

##### 6. 小结

听到“今天涨了”时多问一句相对什么时候。把三个价格按顺序摆出来，比只看收盘旁边那个百分比更能说明当天发生了什么。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-26_1300_C_csdn -->
#### CSDN

来源：Sheet2 第302行｜该给 AI 一个 Markdown 文件、安装 Skill，还是配置 MCP？

标题：给 AI 查两只股票收盘价：Markdown、Skill 与 MCP 的实现边界

摘要：先把目标交易日、完整代码和价格口径写成验收条件，再按是否需要重复执行、是否允许联网，选择说明文件、可复用技能或受控工具。

正文：

**一句话回答：** 先把目标交易日、完整代码和价格口径写成验收条件，再按是否需要重复执行、是否允许联网，选择说明文件、可复用技能或受控工具。

##### 1. 三个入口共用一份结果合同

任务指定某个已结束交易日的两只 A 股收盘价。Markdown 可以给出字段解释与随附样本；Skill 可以组织检查步骤、脚本和使用说明；MCP 服务可向获准客户端暴露可调用的查询工具。三者都应返回代码、实际日期、价格口径、来源和缺项。安装文件本身没有授予行情权限。

| 形式|在哪里执行|先配置什么 |
| --- | --- | --- |
| Markdown|阅读端分析现有表|文件和字段说明 |
| Skill|支持的宿主及运行环境|依赖与执行许可 |
| MCP|受控工具服务|协议连接与查询权限 |

##### 2. 用 Python 复现关键步骤

下面用两行模拟收盘记录验收输出。第二只只有前一天的数据，不能把它填到目标日。多条冲突时也暂留空，实际程序应另记冲突原因。将这个用例放在三条路径的最后，可以发现某个入口是否偷偷选了最新可用日期。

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

##### 3. 接到获权数据源

真实获权服务中，可将自定义 get_klines 的数据读取交给 bars，分别传入两只完整代码，把 timestamp 按上海时区转成交易日，再按目标日核对。若要查盘中报价，可为 get_quotes 另接 qd.quotes.get(symbols=[代码])。快照的最新价不替代指定日收盘。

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

##### 4. 适用范围与排查顺序

示例不代表已经实现 MCP 握手、工具注册或现有安装包。部署要另核对宿主版本、工具清单、参数约束、日志脱敏与调用预算。只读资料的场景无需赋予工具执行权。历史查不到时返回缺项，不能靠模型推断价格。

##### 5. FAQ

**Q：1. 同一套脚本能被 Skill 和 MCP 复用吗？**

**A：** 可以把取数与整理做成纯函数，外侧分别负责技能入口和协议消息。调用方仍需单独做权限验证。

**Q：2. 文件中能放 API Key 吗？**

**A：** 不要随文档或技能分发。把凭证放在获准执行端的机密配置里，给模型的返回值只留必要行情字段。

##### 6. 小结

先验收相同的两行输出，再决定是否值得增加运行环境。这样从离线文件迁移到在线工具时，日期与价格定义不必一起重写。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第284行｜历史日线有两份不同结果，怎么同时保留当时所见和最新修订？

标题：一根日线两份收盘价：按交易日和入库时间保存历史版本

摘要：对同一交易日追加新版本，查询时先按研究截止时刻过滤可见记录，再选每个业务键的最后一版，同时支持复现旧报告和读取新修订。

正文：

**一句话回答：** 对同一交易日追加新版本，查询时先按研究截止时刻过滤可见记录，再选每个业务键的最后一版，同时支持复现旧报告和读取新修订。

##### 1. 为什么覆盖更新会污染回测

周一收盘后保存的价格为 100，周三补录成 100.20。周二完成的研究只能看见第一版。如果数据表以代码和日期作为唯一键执行覆盖，周四再跑一次周二的模型，输入就包含了当时拿不到的信息。必须把市场发生时间和系统实际见到它的时间分别保留。

| 字段|含义|约束 |
| --- | --- | --- |
| day|市场交易日|按标的时区解释 |
| seen|本系统确认入库时间|带时区不可倒填 |
| seq|提交顺序|同一时刻用于决胜 |
| adjust|价格口径|不同口径不得覆盖 |

##### 2. 在隔离环境验证处理逻辑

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

##### 3. 服务端取数与异常处理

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

##### 4. 适用范围与排查顺序

本地首次发现修订的时间不代表供应方正式发布时间。多来源合并前给业务键增加来源和周期，处理撤销时追加失效标记，避免过滤后错误复活旧值。保留原始输入要符合许可与留存规则，报告同时绑定代码版本和参数。

##### 5. FAQ

**Q：1. 每天保存完全相同的行会不会膨胀？**

**A：** 可以对规范化内容做去重，另存每次观察的时间和对应版本。相同输入仍有独立的观察证据。

**Q：2. 前复权历史整段改变也按修订处理吗？**

**A：** 先识别因子基准变化。将复权口径、基准和因子版本纳入标识，避免把正常重算误报为源数据错误。

##### 6. 小结

把研究运行时点变成查询参数。以后面对两个不同答案，就能分别展示当时可见版本和当前可见版本，并解释差异从何时开始出现。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第302行｜该给 AI 一个 Markdown 文件、安装 Skill，还是配置 MCP？

标题：只是想让 AI 查两个收盘价，真的需要装 MCP 吗？

摘要：如果价格已经在表里，一份说明清楚的文件就够用。只有需要经常主动查询新数据时，才值得考虑维护技能或连接工具服务。

正文：

**一句话回答：** 如果价格已经在表里，一份说明清楚的文件就够用。只有需要经常主动查询新数据时，才值得考虑维护技能或连接工具服务。

##### 1. 想清楚数据由谁带进来

把两只股票上周三的收盘价交给同事核算，你可以直接给一张表。换成每天傍晚都要找到最新已结束的交易日，就有人需要负责拉取和核对日期。再换成多个应用都得查询同一个授权账户，就涉及统一的服务入口。三个问题看起来都叫查价格，维护成本却不同。

| 场景|较轻的选择|额外负担 |
| --- | --- | --- |
| 解释旧报告|附表和 Markdown|更新由人负责 |
| 反复做同类整理|可审阅的 Skill|检查脚本及依赖 |
| 多个宿主主动查数|受限 MCP 工具|服务运行与访问控制 |

##### 2. 哪些信息能从接口中得到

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

##### 3. 把判断放进一个小实验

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

##### 4. 适用范围与排查顺序

拿到说明书不代表已经安装好可执行的技能，安装了技能也不能替你取得行情授权。现成工具名称、可访问市场与回溯范围以本机配置为准。只给文档时把数据截止日写清楚，避免一周后仍把旧表称作今天。

##### 5. FAQ

**Q：1. 最便宜的试法是什么？**

**A：** 先用不含密钥的两行模拟数据，要求它识别错日和缺失。连这个测试都没过，就先修改说明。

**Q：2. 明天想换成盘中价格怎么办？**

**A：** 另列一项带报价时刻的任务，明确允许的延迟。不要把盘中最后一次看到的数字直接写进昨天的收盘列。

##### 6. 小结

判断是否需要工具，看你是否愿意长期维护那条取数路径。如果只做一次核对，把日期写对、把缺失说清，通常比多装一个入口更有用。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-26_1500_C_csdn -->
#### CSDN

来源：Sheet2 第306行｜在 VS Code 能取行情，Jupyter 却报没有安装 quantdash 怎么办？

标题：VS Code 能查行情，Jupyter 却找不到 quantdash：从内核路径开始排查

摘要：在脚本和 notebook 各打印一次解释器路径、发行版版本及模块来源，先解决环境错位，再分别检查密钥继承和行情网络。

正文：

**一句话回答：** 在脚本和 notebook 各打印一次解释器路径、发行版版本及模块来源，先解决环境错位，再分别检查密钥继承和行情网络。

##### 1. 看到 ModuleNotFoundError 时先别换密钥

编辑器状态栏选中的解释器、集成终端激活的虚拟环境、笔记本实际运行的内核可能是三个进程。终端里 pip 显示安装成功，只说明那个安装命令找到了包。内核在 import 阶段停止时，业务请求甚至还没有发出去。

| 证据|要比较的内容|排查方向 |
| --- | --- | --- |
| sys.executable|解释器绝对路径|是否选错内核 |
| metadata.version|发行版版本|当前环境是否安装 |
| spec.origin|模块文件路径|是否同名遮蔽 |
| key present|是否继承变量|进程启动顺序 |

##### 2. 用 Python 复现关键步骤

这段诊断只用标准库，分别放到能跑通的脚本和失败的第一格。输出中包含本机路径，分享时先删去个人目录。若解释器不同，优先在 notebook 的内核选择器中换到已有环境。确需补依赖时，使用该内核对应解释器的 -m pip，并遵守项目锁定版本，安装完成后重启。

```python
import importlib.util
import os
import sys
from importlib import metadata

print("python", sys.executable)
print("prefix", sys.prefix)
print("version", sys.version_info[:3])
for pkg in ("quantdash", "pandas"):
    try:
        print(pkg, metadata.version(pkg))
    except metadata.PackageNotFoundError:
        print(pkg, "distribution missing")
    spec = importlib.util.find_spec(pkg)
    print("module", spec.origin if spec else "not found")
print("key present", bool(os.environ.get("QUANTDASH_API_KEY")))
```

##### 3. 接到获权数据源

环境一致且可以导入后，配置好 QUANTDASH_API_KEY，再在有访问权的环境定义 bars 并调用一次。这里用 pandas 表模式，需同时具备 pandas。若已能创建客户端却在查询时失败，检查域名解析、证书及响应状态，先保留脱敏错误类别。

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

##### 4. 适用范围与排查顺序

变量存在不代表密钥有效。远程 Jupyter 的内核运行在另一台机器，不能只设置本地终端变量。检查同名 quantdash.py 或工作目录下的同名包；改名后重启，避免旧模块残留。不要将令牌值或完整环境字典贴进笔记本。

##### 5. FAQ

**Q：1. 发行版存在但依旧报缺模块呢？**

**A：** 读完整异常里缺少的模块名，可能是依赖而非主包。对照模块来源和安装记录，先定位第一个失败的导入。

**Q：2. 为什么重启后又失败？**

**A：** 核对重新连接的内核名称及启动脚本。只在某一格临时改过 sys.path 或环境变量，重启后这些改动不会自动重现。

##### 6. 小结

最终从空内核按顺序运行“路径检查、依赖导入、单股请求”。哪个环节先失败，就在哪个层面修复，避免把环境和业务错误混在一起。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第288行｜行情监控重启后如何恢复冷却时间？给开源提醒工具设计一个本地状态表

标题：行情提醒重启后怎样继续冷却？用 SQLite 保存规则版本与到期时刻

摘要：把最后一次触发和到期时刻持久化，用标的、方向、订阅者与规则版本组成键，进程恢复后先查状态再决定是否生成提醒。

正文：

**一句话回答：** 把最后一次触发和到期时刻持久化，用标的、方向、订阅者与规则版本组成键，进程恢复后先查状态再决定是否生成提醒。

##### 1. 先检查现有工具把状态存在哪里

进程启动时创建一个字典，触发后写入当前时间，关停时没有落盘，下一次启动就会忘掉刚发过的提醒。先在测试配置中检查状态目录、启动读回逻辑和重启前后的记录。若所用版本已经有持久化，先核实它的过期语义，避免同时维护两个互相冲突的计时器。

| 字段|存储形式|设计理由 |
| --- | --- | --- |
| k|带命名空间的规则键|隔离不同订阅 |
| at|UTC 秒|检查时钟回退 |
| until_s|绝对到期秒|跨重启比较 |
| version|键中的规则版本|参数变化可显式切换 |

##### 2. 在隔离环境验证处理逻辑

模拟时钟从一天末尾开始，每次调用重新打开数据库。第二次已经跨日但只过三十秒，仍应拒绝。切换到 v2 可独立触发，最后一次旧版本也已过期。例子用临时目录便于隔离，实际重启要把数据库放在持久卷；每次判断都在同一写事务内完成。

```python
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

def claim(path, key, now, seconds):
    if seconds <= 0:
        raise ValueError("invalid cooldown")
    db = sqlite3.connect(path, timeout=3)
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS state (k TEXT PRIMARY KEY, at INTEGER, until_s INTEGER)")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT at, until_s FROM state WHERE k=?", (key,)).fetchone()
            if row and (now < row[0] or now < row[1]):
                return False
            db.execute("INSERT OR REPLACE INTO state VALUES (?,?,?)",
                       (key, now, now + seconds))
            return True
    finally:
        db.close()

with TemporaryDirectory() as folder:
    file = Path(folder) / "cooldown.db"
    for key, now in [("A:v1", 86380), ("A:v1", 86410),
                     ("A:v2", 86410), ("A:v1", 86445)]:
        print(key, claim(file, key, now, 60))
```

##### 3. 服务端取数与异常处理

获权后端拿到最新报价，先根据毫秒时间戳和价格判断是否形成有效信号。再用服务端统一的 UTC 秒执行 claim，避免把行情毫秒与冷却秒混用。示例中的 A 是简化键，生产中加入订阅、规则与市场信息，保留可追溯的版本变更。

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

##### 4. 适用范围与排查顺序

此处实现的是本地扩展，未验证某个开源版本是否默认支持它。占用冷却窗口后通知仍可能发送失败，必须另记投递状态。若要可靠送达，可同事务写待发事件并用事件编号去重。多节点不能各自使用独立数据库来保证同一份冷却状态。

##### 5. FAQ

**Q：1. 过了午夜要不要清空？**

**A：** 按规则决定。持续六十秒与每个交易日一次有不同的过期语义，后者需要交易日历和市场时区。

**Q：2. 系统时间突然向后跳怎么办？**

**A：** 保留原记录并告警，不要把负时间差当成已过期。时间恢复后再按绝对到期时刻重新核对。

##### 6. 小结

把信号出现、允许投递和已经送达分别记录。重启测试也要覆盖跨日和规则升级，否则只测正常触发很难看出状态丢失。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第306行｜在 VS Code 能取行情，Jupyter 却报没有安装 quantdash 怎么办？

标题：明明装了 quantdash，为什么 Jupyter 还说没有这个包？

摘要：先确认安装包的 Python 和执行单元格的 Python 是不是同一个。弄清运行位置后，就能区分缺包、缺权限和取数失败。

正文：

**一句话回答：** 先确认安装包的 Python 和执行单元格的 Python 是不是同一个。弄清运行位置后，就能区分缺包、缺权限和取数失败。

##### 1. 有两个窗口，就可能有两套环境

在 VS Code 打开一份脚本，右上角运行按钮把它交给了项目环境。你又在网页上打开 notebook，浏览器只负责展示内容，代码可能由服务器上的另一个内核执行。两边打开的是同一个文件夹，也不能说明它们能看到相同的包。

| 你看到的现象|最值得问的问题|先做什么 |
| --- | --- | --- |
| 刚导入就报错|谁在运行这一格|对比解释器 |
| 能导入但初始化失败|变量何时注入|重启并检查存在性 |
| 调用时才超时|内核在哪里联网|核对远端网络 |

##### 2. 哪些信息能从接口中得到

接下来的例子展示从导入到日线读取之间还有哪些步骤。只定义函数并不会自动拿到价格。确认有权限且个人密钥在内核启动时可用，再调用一次。返回表格还依赖 pandas，所以要看清报错里究竟提到哪个包。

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

##### 3. 把判断放进一个小实验

把这几行代码分别放进两个窗口，它不会发出行情请求。比较两次输出中 Python 的位置和包所在目录。若一个指向电脑的虚拟环境，另一个指向远程路径，先选对已有内核。确定没有合适内核之后，再考虑在获准环境安装依赖。

```python
import importlib.util
import os
import sys
from importlib import metadata

print("python", sys.executable)
print("prefix", sys.prefix)
print("version", sys.version_info[:3])
for pkg in ("quantdash", "pandas"):
    try:
        print(pkg, metadata.version(pkg))
    except metadata.PackageNotFoundError:
        print(pkg, "distribution missing")
    spec = importlib.util.find_spec(pkg)
    print("module", spec.origin if spec else "not found")
print("key present", bool(os.environ.get("QUANTDASH_API_KEY")))
```

##### 4. 适用范围与排查顺序

检查输出中的 True 只说明那个进程能读到非空变量，不代表它拥有查询权限。不要在分享屏幕时打印密钥。对公司托管的 notebook，修改电脑上的设置通常影响不到远端进程，应从管理员提供的环境和机密设置入口处理。

##### 5. FAQ

**Q：1. 两边 Python 版本号完全一样呢？**

**A：** 同一版本可以创建多个相互隔离的环境。绝对路径和模块实际文件位置比单看版本号更能说明问题。

**Q：2. 换内核会丢掉以前的变量吗？**

**A：** 新内核通常没有旧进程的内存对象。切换前保存笔记本，再从第一格按顺序运行，避免把残留结果当作新输出。

##### 6. 小结

判断问题时记住先后顺序。程序先找到包，才能构造客户端，最后才轮到行情查询。最早出现的错误通常比最后一屏提示更有用。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-26_1300_D_csdn -->
#### CSDN

来源：Sheet2 第303行｜盘前候选池只看前 300 只历史，会漏掉哪些股票？

标题：盘前预筛只取前 300 名会漏什么？用第 301 名做一次反例测试

摘要：先按成交额缩小股票池，再按历史因子重排会永久排除第一阶段之外的标的。用不同上限下的入选交集衡量这项取舍。

正文：

**一句话回答：** 先按成交额缩小股票池，再按历史因子重排会永久排除第一阶段之外的标的。用不同上限下的入选交集衡量这项取舍。

##### 1. 把两次排序分别记下来

盘前任务想在开盘前算完所有候选，常会先对便宜的快照排序，再对较少的股票查历史。快照中的成交额与真正用于排序的历史因子并不必然同向。若第 301 名恰好有最高的后续得分，后面的算法无论写得多准确都看不到它。

| 步骤|输入|需要存档 |
| --- | --- | --- |
| 快照截取|成交额与完整代码|源时间和边界名次 |
| 历史读取|候选清单|缺失与窗口不足 |
| 最终打分|已核对的历史样本|因子版本和前五名 |

##### 2. 用 Python 复现关键步骤

先用内存 CSV 构造 302 只虚拟证券。第 300 名的因子为 11，第 301 名被设成 500。两次计算只改一个上限，预期前五名有四只重合。比较的是请求的代码量，实际请求次数还要看分块策略。真实比较可把 100、300、500 三档结果并列。

```python
import csv
from io import StringIO

lines = ["symbol,amount,factor"] + [
    f"S{j:03},{1000-j},{500 if j==301 else j%17}"
    for j in range(1, 303)]
rows = list(csv.DictReader(StringIO("\n".join(lines))))

def screen(n):
    pre = sorted(rows, key=lambda r: (-int(r["amount"]), r["symbol"]))[:n]
    best = sorted(pre, key=lambda r: (-int(r["factor"]), r["symbol"]))[:5]
    return {r["symbol"] for r in best}, len(pre)

first, a = screen(300)
second, b = screen(301)
print(a, b, sorted(first & second), sorted(second - first))
print("S301" in first, "S301" in second)
```

##### 3. 接到获权数据源

获权环境中先读取 CN_Stock，检查每条快照属于哪个时段，不能假定盘前金额就代表昨天全日。按清理后的成交额截取，再查二十一根前复权日线。缺失名单返回给上层，另验重复日期、时间跨度和首尾价。例子演示数据路径，因子留给已定义的研究规则。

```python
from quantdash import QuantDash

def collect(limit):
    if limit <= 0:
        raise ValueError("positive limit needed")
    qd = QuantDash()
    rows = qd.quotes.get(universes="CN_Stock")
    ranked = sorted(rows, key=lambda x: (-x["amount"], x["symbol"]))
    chosen = [r["symbol"] for r in ranked[:limit]]
    if not chosen or len(set(chosen)) != len(chosen):
        raise ValueError("empty or duplicate universe")
    frames = qd.klines.batch(chosen, period="1d", count=21,
                             adjust="forward", to_dataframe=True)
    gaps = [s for s in chosen if s not in frames or len(frames[s]) != 21]
    return [(r["symbol"], r["timestamp"]) for r in ranked[:limit]], frames, gaps
```

##### 4. 适用范围与排查顺序

这段自建流程不代表 screen-premarket-stocks 某个部署版本的实际默认参数。可先阅读所装版本的排序键和截断位置。没有全池权限时从获权本地清单开始，报告只覆盖候选集。若用更大样本作参照，也要明确它可能仍漏掉范围外的股票。

##### 5. FAQ

**Q：1. 为什么要固定代码作为第二排序键？**

**A：** 边界上可能有多只成交额相同。显式决胜条件有助于区分规则变化与输入顺序变化。

**Q：2. 增加一只候选就一定多一次网络请求吗？**

**A：** 未必。批量接口可能把它放在现有分块里，也可能刚好跨过分块边界。按实际出站计数另行核算。

##### 6. 小结

给盘前报告补一行预筛上限、缺失数和相邻档位的前五交集。读者就能看到节省的取数范围和可能付出的遗漏代价。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第285行｜行情 API 的平均延迟与 P95 差多少才会影响盘中任务？

标题：行情 API 的平均延迟和 P95 差多少才值得报警？从截止时间倒推

摘要：从整轮截止时间扣除计算、写入与调度余量，观察剩余预算内的超时比例，再用平均值与尾部分位数解释不同连接状态的差异。

正文：

**一句话回答：** 从整轮截止时间扣除计算、写入与调度余量，观察剩余预算内的超时比例，再用平均值与尾部分位数解释不同连接状态的差异。

##### 1. 把性能问题换算为任务能否按时完成

一个教学面板要求每轮六百毫秒以内完成，留给计算八十、写入七十、调度五十，实际能等取数的只有四百毫秒。平均值从一百升到一百五十未必就有用户影响，反过来一次很长的等待就可能让下一轮开始时上一轮还没结束。

| 观测|算法|用途 |
| --- | --- | --- |
| 平均耗时|总耗时除以样本数|估算整体负担 |
| P95|排序后取向上取整的百分位|观察慢请求 |
| 超预算率|慢于四百毫秒的次数占比|衡量任务影响 |
| 最大值|最慢一次|检查极端停顿 |

##### 2. 在隔离环境验证处理逻辑

以下毫秒值全部是模拟数据。冷启动组第十九个值为 600，复用组为 120。后者仍有一次 1200，P95 看不到这个极端点。样本只有二十个，改动一两条就足以改变结论。正式报告写清分位数算法、样本规模和观察窗口。

```python
from math import ceil
from statistics import mean

def summary(samples, budget):
    xs = sorted(samples)
    if not xs or min(xs) < 0:
        raise ValueError("invalid latency")
    return {"count": len(xs), "avg": mean(xs),
            "p95": xs[ceil(len(xs)*0.95)-1], "max": xs[-1],
            "late": sum(t > budget for t in xs)}

cold = [180]*18 + [600, 900]
warm = [120]*19 + [1200]
for batch in [cold, warm]:
    print(summary(batch, 400))
```

##### 3. 服务端取数与异常处理

获权后端以相同代码做单次快照。SDK 的小列表请求可以使用 GET /v1/quotes，凭证来自环境并通过 X-API-Key 传递。测冷启动时包含新建客户端和首次读取；测复用时把客户端移到循环外并区分首轮。记录客户端重试、连接状态及真实有效行，切勿把鉴权拒绝当成快速成功。

```python
from quantdash import QuantDash

def sample():
    qd = QuantDash()
    return qd.quotes.get(symbols=["600519.SH"])
```

##### 4. 适用范围与排查顺序

用单调时钟量耗时，源报价时间另做新鲜度核验。串行依赖应测整段时间，并行等待则关注最后一个必需分支。各分支的 P95 不能直接相加当作整体分位数。示例未验证任何生产延迟或账户可用频率，线上采样必须遵守调用限额。

##### 5. FAQ

**Q：1. 超时请求没有完整耗时怎么统计？**

**A：** 单列超时数和截止阈值。不要从总数里删除，也不要假装知道服务端最终耗时。

**Q：2. 均值很好但用户感觉卡顿呢？**

**A：** 查高峰时段的慢请求和队列等待，特别是同一时间触发的多个后台任务是否抢走交互查询的预算。

##### 6. 小结

告警优先对准有效结果能否赶上截止时间。分位数帮助定位长尾来自哪里，平均值帮助估算容量，三项指标各自回答不同的问题。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

### 第2篇 · 15:00

<!-- article:2026-12-26_1500_D_csdn -->
#### CSDN

来源：Sheet2 第307行｜把两年 A 股日线交给只接受 366 天的适配器怎么办？

标题：两年日线怎样接到 366 天的适配器？用获权归档做重叠核对

摘要：先区分每次请求允许的跨度和账户最早可读日期，早期部分使用已有授权归档，近期部分按共同交易日检查四价后再拼接。

正文：

**一句话回答：** 先区分每次请求允许的跨度和账户最早可读日期，早期部分使用已有授权归档，近期部分按共同交易日检查四价后再拼接。

##### 1. 把两个时间限制写进不同配置

首版适配器在本地检查起止日期，最多覆盖 366 个自然日，并且排除上海时区当日和未来。服务端许可决定哪些日期能够读取。两年报告若只允许近期一年在线取数，拆成多个小窗口也不能把更早的记录变成可访问数据。先在研究目录中清点已有归档和许可证。

| 条件|核对方法|不满足时 |
| --- | --- | --- |
| 单次跨度|结束日减开始日再加一|缩小获权区间 |
| 历史许可|控制台与合同|保留缺口 |
| 归档可用性|来源时间和使用范围|停止拼接 |
| 共同口径|单股不复权日线|隔离差异 |

##### 2. 用 Python 复现关键步骤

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

##### 3. 接到获权数据源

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

##### 4. 适用范围与排查顺序

六列合同不支持把未经核实的成交量与金额混进历史。扩展 history 与迁移扫描工具的版本要单独检查。重叠区四价一致也只能证明那几天相符，拼接后仍需用交易日历查缺日，标明停牌与未知空缺，保留每段来源指纹。

##### 5. FAQ

**Q：1. 没有重叠日期也能拼吗？**

**A：** 本例主动拒绝。可以另找同口径、已获权的交叉样本核实，否则分别展示两段并保留断点。

**Q：2. 相差一分钱能直接取平均吗？**

**A：** 先核查精度、舍入和复权。平均数可能从未出现过，建议保留两版并把处置依据写进差异表。

##### 6. 小结

研究要两年数据，交付时就列出每段真实可用范围。缺少早期授权归档时，给出缩短后的窗口比制造一条貌似连续的长历史可靠。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [AKShare 适配器首版兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第289行｜量化教学网页如何让旧图表请求不会覆盖刚切换的新股票？

标题：切换股票后旧图突然回来？同时给成功和失败回调加代次检查

摘要：请求发出时冻结标的和递增代次，只有与当前选择完全一致的响应才能更新图表，旧请求的失败与清理逻辑也必须遵守这条规则。

正文：

**一句话回答：** 请求发出时冻结标的和递增代次，只有与当前选择完全一致的响应才能更新图表，旧请求的失败与清理逻辑也必须遵守这条规则。

##### 1. 复现一次先发后到

页面先查 A，用户随后点了 B。B 的数据先回来，标题与曲线都正确；稍后 A 超时，通用异常处理清空了画布。另一个变体是 A 成功得更晚，把 B 的标题留在旧图上。只在成功回调里比一次股票代码，只能处理其中一部分。

| 动作|保存的信息|允许的更新 |
| --- | --- | --- |
| 开始读取|代码与新代次|置为加载 |
| 成功返回|原请求标识|核对后替换数据 |
| 异常返回|同一标识|只改当前错误提示 |
| 结束清理|同一标识|只结束自己的加载状态 |

##### 2. 在隔离环境验证处理逻辑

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

##### 3. 服务端取数与异常处理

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

##### 4. 适用范围与排查顺序

代次只解决本地提交顺序，不代表上游读取已经取消。可请求浏览器终止旧连接，后台仍需超时与并发限制。多图组件各自维护代次，组件销毁时令旧标识失效。异步计算指标、绘制完成和 finally 清理也要核对标识。

##### 5. FAQ

**Q：1. 切换周期但不换代码怎么办？**

**A：** 每次影响数据的变化都增加代次，把周期、价格口径和窗口写入查询快照，同样走更新检查。

**Q：2. 当前请求失败能保留旧图吗？**

**A：** 若保留，必须清楚显示旧标的、原时刻和错误状态。否则清空当前图并提示重试，不能用新标题包装旧数据。

##### 6. 小结

把标题、曲线和加载状态按同一个请求标识提交。验收时故意让失败比成功晚到，往往能找到正常点选时不易出现的界面错误。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---
