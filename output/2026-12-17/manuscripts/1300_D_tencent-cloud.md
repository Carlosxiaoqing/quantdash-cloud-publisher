# Python实时行情入口怎么选：四条路径与可复核的轮询验收

**一句话回答：** 选择实时行情入口应先核对所需范围、时间字段、权限、错误合同和维护成本；“正式API”或“社区工具”都不能单独证明某个账号、网络与时段下最稳定。

## 1. 把“最稳”拆成可验证的要求

监控脚本需要的不只是拿到最新价，还包括标的完整、时间可解释、错误能被定位、调用节奏符合服务规则。临时查询、长期观察、全市场筛选和盘口研究的范围不同，不应被一个方案名称统一代替。

本文保留AKShare、efinance、Tushare与原生SDK四条路径的代码形态，讨论如何比较；没有声称四者都在本次实测，也不发布无依据的封禁概率、当前费用或SLA排名。具体函数与权限以实际安装版本及其说明为准，不把一类数据工具概括成必然不稳定。

## 2. AKShare：先核函数与实际来源

既有脚本可能使用`stock_zh_a_spot_em`取快照，并从中文列中选取所需字段。列名是否中文不是质量优劣的证据，真正需要的是固定字段映射、数值口径和异常行为。若依赖上游网页或接口，来源变化可能影响程序，应该记录实际错误再定位，不由一次失败推断所有云服务器都会被限制。



```python
import akshare as ak

# 获取全部 A 股实时行情
df = ak.stock_zh_a_spot_em()
print(df[["代码", "名称", "最新价", "涨跌幅", "成交量"]].head(10))
```





```python
# akshare 返回的列名
# ['序号', '代码', '名称', '最新价', '涨跌幅', '涨跌额', '成交量', '成交额', ...]
# 用中文做列名，一旦有空格或特殊字符就很麻烦
```



## 3. efinance：调用简短也需要相同验收

另一类既有用法是通过股票资源调用实时查询方法。即使接入代码更短，返回范围、字段与刷新说明仍要独立核对。多个库若依赖相同来源，也不能因为使用了两个不同包名，就认为已经具备独立备用源。

下面只保留常见调用形式；使用前核对本地版本与该工具当前文档，不把本文示例当作新运行结果。



```python
import efinance as ef

# 获取实时行情
df = ef.stock.get_realtime_quotes()
print(df.head())
```



## 4. Tushare：日线与盘中快照不能混作同类

`pro.daily(trade_date=...)`表达指定交易日的日线查询，不应作为“盘中实时行情”的成功证据。与实时任务比较时，应先确认正在比较的是同一类接口、同一时间条件，而不是把盘后结果与盘中报价混列。

认证方式、具体可用接口、频率和费用条件需查询当前说明，本文不重述未核实的积分或价格数字，也不据此评价其是否适合所有个人用户。



```python
import tushare as ts

ts.set_token("your-token")
pro = ts.pro_api()

# 获取当天行情
df = pro.daily(trade_date="20260623")
print(df.head())
```



## 5. QuantDash：显式名单、整池与跨市场分别核实

SDK 0.1.0提供统一的快照入口，显式`symbols`与`universes`互斥。默认服务客户端会使用配置Key，不能因调用`QuantDash()`就推断无Key；当前免费、整池和其他市场范围需要另核账户权限。先用自己明确的少量名单验证覆盖与字段，再决定是否扩展。



```python
from quantdash import QuantDash

qd = QuantDash()

# 指定股票的实时行情
quotes = qd.quotes.get(
    symbols=["600519.SH", "000001.SZ", "300750.SZ"],
    to_dataframe=True,
)
print(quotes[["symbol", "last_price", "prev_close", "volume", "amount"]])
```





```python
# 获取全部 A 股实时行情（需核对当前账户范围）
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"总共 {len(all_cn)} 只 A 股")

# 获取全部 ETF
all_etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
```



统一字段有助于数据工程，但同名不代表单位、交易时段或权限一致。下面保留跨市场参数写法，展示的是客户端支持这种标识组织方式，不是所有市场已在同一账号下通过了新验收。



```python
# 一次拿三个市场的行情
quotes = qd.quotes.get(
    symbols=["600519.SH", "AAPL.US", "00700.HK"],
    to_dataframe=True,
)
```





```python
# SDK 0.1.0客户端按异常类型决定重试：
# 连接/超时、服务端错误与限流类可进入重试；认证/参数等错误不能混作同一种。
# 默认最多3次重试属于客户端配置，不是可用性或SLA保证。
```



## 6. 每30秒观察一次：完整循环要有结束条件

轮询不能只有`while True`加`sleep`。应有可靠时段判断、明确迭代或取消条件、失败状态、名单核对与请求耗时记录。30秒是示例安排，不是官方建议频率；它必须符合实际授权和任务时效需求。

下面先保留既有渠道的有限次数观察例子，再给原生SDK观察函数。两者都不吞掉失败，也不把缺记录默默删出名单。



```python
import time
import akshare as ak

def inspect_existing_channel(watchlist, iterations=3):
    for turn in range(iterations):
        try:
            frame = ak.stock_zh_a_spot_em()
            selected = frame[frame["代码"].astype(str).isin(watchlist)].copy()
            missing = sorted(set(watchlist) - set(selected["代码"].astype(str)))
            print(selected[["代码", "名称", "最新价", "涨跌幅"]].to_string(index=False))
            print("未返回名单:", missing)
        except Exception as error:
            print("请求失败类别:", type(error).__name__)
            raise
        if turn + 1 < iterations:
            time.sleep(30)
# 仅在已有使用条件和交易时段判断下显式调用。
```





```python
from quantdash import QuantDash
from time import sleep, perf_counter
import pandas as pd

def monitor(watchlist, in_session, iterations=3, interval=30):
    if not watchlist or len(watchlist) != len(set(watchlist)):
        raise ValueError("观察名单为空或重复")
    with QuantDash(max_retries=0, timeout=15.0) as qd:
        for turn in range(iterations):
            if not in_session():
                print("不在已确认的观察时段，停止轮询")
                break
            begin = perf_counter()
            frame = qd.quotes.get(symbols=watchlist, to_dataframe=True)
            elapsed = perf_counter() - begin
            if frame.empty or frame["symbol"].duplicated().any():
                raise ValueError("快照为空或标的重复")
            missing = sorted(set(watchlist) - set(frame["symbol"]))
            unexpected = sorted(set(frame["symbol"]) - set(watchlist))
            if missing or unexpected:
                raise ValueError(f"名单不一致: missing={missing}, unexpected={unexpected}")
            frame = frame.copy()
            for field in ("last_price", "prev_close", "volume", "timestamp"):
                frame[field] = pd.to_numeric(frame[field], errors="raise")
            if (frame["prev_close"] <= 0).any():
                raise ValueError("昨收无效，不计算涨跌幅")
            frame["change_fraction"] = frame["last_price"] / frame["prev_close"] - 1
            print(frame[["symbol", "last_price", "change_fraction", "volume", "timestamp"]].to_string(index=False))
            print("本次应用调用耗时秒:", elapsed)
            if turn + 1 < iterations:
                sleep(max(0, interval - elapsed))
# in_session由可靠日历/时段服务提供，不能只按工作日判断。
```



`in_session`需要可靠交易日历与开闭市判断，工作日不一定交易。休市时应解释记录的实际观察时间；不应每30秒拿到相同值就宣布服务异常。RTT是应用调用耗时，报价年龄应另用毫秒标签与校准墙钟核对。

## 7. 五档盘口：返回结构、缺档和数量单位

盘口属于另一个请求范围，不能由快照成功推断权限已满足。SDK返回字典，不是带属性的对象；价量数组需要等长，实际档数可以少于五，空档也应如实展示。

下例保留价格与原始数量，不自行给数量加“手”单位。单位必须来自对应市场字段说明，不能跨市场统一换算。盘口报价也不证明你的实际订单会在这些价格和数量成交。



```python
from quantdash import QuantDash
with QuantDash() as qd:
    depth = qd.depth.get("600519.SH")
    asks = list(zip(depth.get("ask_prices", []), depth.get("ask_volumes", [])))
    bids = list(zip(depth.get("bid_prices", []), depth.get("bid_volumes", [])))
    if len(depth.get("ask_prices", [])) != len(depth.get("ask_volumes", [])):
        raise ValueError("卖盘价量长度不一致")
    if len(depth.get("bid_prices", [])) != len(depth.get("bid_volumes", [])):
        raise ValueError("买盘价量长度不一致")
    for level, (price, quantity) in reversed(list(enumerate(asks, 1))):
        print("卖", level, price, "原始数量", quantity)
    print("---")
    for level, (price, quantity) in enumerate(bids, 1):
        print("买", level, price, "原始数量", quantity)
```



## 8. 比较成本时，使用同一份验收清单

| 维度 | 需要记录的证据 | 不宜先下的结论 |
| --- | --- | --- |
| 函数与字段 | 安装版本、调用参数、列映射 | 接口简短就更可靠 |
| 范围 | 显式名单、实际返回、缺失项 | 返回一个样本就覆盖全部 |
| 时效 | 观察时刻、记录标签、失败分布 | 某次RTT等于全链路延迟 |
| 维护成本 | 排障耗时和变更频率 | 所有开源工具必然更贵 |
| 权限费用 | 当前官方条件及账号实际授权 | 免费范围、套餐和额度永久不变 |
| 运行网络 | 同一网络与时段的实际记录 | 一个云IP失败代表所有环境失败 |

例如假设3次排障、每次1小时的算术情景，可以用来说明时间成本的计算方式，但不是任何产品的真实维护结论。费用、稳定性和范围应在相同条件下评估，缺资料的单元格写“待核实”，不靠推测填满比较表。

## 9. 建议的选择流程

先明确只需盘后日线还是盘中快照，再列出标的、字段和时效。对现有渠道执行一个小范围验收，若满足任务就保留；若发现具体限制，再评估另一个已授权入口，而不是因为“API”或“爬虫”标签就预先选择赢家。

正式运行前配置超时、停止条件、敏感日志脱敏与缺失报告；需要跨市场或盘口时，增加独立验收记录。SDK重试可以减少重复业务代码，但不能承诺一天不失败，更不能代替限流规则和错误处理。

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

Key通过环境管理，示例中的占位值不是可用密钥。不要打印Key检查配置，也不将它提交到仓库。检查变量是否存在即可；认证失败时保留错误类别，避免将敏感请求头写进日志。

## 10. 补充排查

**1. 正式API是否意味着永远不会失败？**

不是。网络、认证、范围、限流和服务变更都可能影响请求。应核实实际条款并保留运行证据，不能由SDK存在推出SLA。

**2. 某个日线接口能用，是否就适合盘中监控？**

不足以判断。日线和盘中快照的观察时点与字段含义不同，应按实时任务的时间和覆盖条件另行验收。

**3. 轮询更勤，行情就一定更新得更快吗？**

不一定。客户端采样频率与服务更新频率是两件事，过密调用还可能触发限制。先确认必要时效与账户规则，不将重复请求当成提升数据能力的方法。

## 11. 小结

实时行情选型应围绕明确任务和真实证据。保留已有渠道能满足的部分，逐项检查新范围，让字段、时效、费用和错误都可解释，才是适合长期维护的接口选择过程。

## 12. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
