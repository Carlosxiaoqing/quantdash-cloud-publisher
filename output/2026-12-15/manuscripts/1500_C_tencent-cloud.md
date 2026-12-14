# Python批量取历史K线：串行、线程池和原生batch的边界

**一句话回答：** 批量历史查询能减少逐证券调度工作，原生batch还可能组织分块、并发与重试。但“最快”必须在相同证券、日期、缓存和配额下测量；接口名字不能证明固定几秒完成或完全没有风控风险。

## 1. 先确定负载，而不是比较几行代码

数百只证券技术筛选、自选批量研究和当前全市场扫描，负载并不相同。需要明确证券数、每只根数、周期、复权、字段和成功标准，再记录耗时、限频与缺项。没有同条件执行记录，不把旧的秒数区间当成性能排名。

## 2. 串行循环示例

```python
import akshare as ak
import time

symbols = ["600519", "000001", "300750"]  # 三只教学样本

all_data = {}
for i, sym in enumerate(symbols):
    try:
        df = ak.stock_zh_a_hist(symbol=sym, period="daily",
                                 start_date="20260101", end_date="20260828",
                                 adjust="qfq")
        all_data[sym] = df
    except Exception as e:
        print(f"{sym} 失败类型: {type(e).__name__}")

    if (i + 1) % 5 == 0:
        time.sleep(1)  # 等待仅为节奏示例，不保证适合上游限制

print(f"获取完成，共 {len(all_data)} 只")
```

这里实际列出三只样本，不用省略号对象冒充200个有效代码。日期20260101至20260828是固定教学范围，不代表运行当天最近历史。每5只等待的条件改在完成一组后触发；sleep数值仍只是示例，不保证适合当前端点。

循环能明确隔离每只失败，但还要核对空表与schema；返回None不应计为有效历史。AkShare、Tushare等工具的能力依具体端点，不能由这一段循环断言整个项目都没有批量或缓存方式。

## 3. 自建线程池需要隔离异常

```python
from concurrent.futures import ThreadPoolExecutor
import akshare as ak

def fetch_one(sym):
    try:
        table = ak.stock_zh_a_hist(symbol=sym, period="daily",
                                  start_date="20260101", end_date="20260828",
                                  adjust="qfq")
        return sym, table, None
    except Exception as exc:
        return sym, None, type(exc).__name__

results, failures = {}, {}
with ThreadPoolExecutor(max_workers=5) as pool:
    for sym, table, error in pool.map(fetch_one, symbols):
        if error:
            failures[sym] = error
        else:
            results[sym] = table
print("失败代码及类型:", failures)
```

worker将异常类型与证券对应，避免pool.map遇到一个异常就让整张结果字典无法构建。max_workers=5仅是教学并发量，是否允许、是否更快依服务限制与网络条件。上游公开或正式接口都可能限流，不应宣称某种API并发永远不会被拒绝。

线程安全、超时、重试预算、失败重排和取消仍要由调用方设计；额外线程不会自动增加账户配额。不要为追求吞吐绕过服务限制。

## 4. 原生batch返回代码到表格的映射

```python
from quantdash import QuantDash
qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "601318.SH", "002594.SZ",
           # 五只教学样本
           ]

dfs = qd.klines.batch(
    symbols,
    period="1d",
    count=60,            # 最近 60 根 K 线
    adjust="forward",    # 前复权
    to_dataframe=True,
    show_progress=True   # 显示进度条
)

print(f"获取完成，共 {len(dfs)} 只")
# dfs 是一个 dict: {symbol: DataFrame}
```

SDK从QUANTDASH_API_KEY读取凭据。这里五只示例证券请求60根前复权日线；count是bar数量，不是自然日。dfs需按代码对账，不能仅凭len(dfs)就确认每张表非空、日期齐全。

材料描述了自动分块、并发、部分重试与结果合并。具体默认线程数、重试次数、哪些状态可恢复，都应以当前版本和配额核对；内置行为不等于“再也不需要错误处理”。

| 组织方式 | 代码职责 | 测量与风险 |
| --- | --- | --- |
| 逐只循环 | 逐对象调用和错误记录 | 序列耗时、等待与空返回 |
| 平台接口循环 | 按实际权限请求 | 不继承旧固定频率数字 |
| 自建线程池 | 并发调度与异常隔离 | 限流、线程安全和总预算 |
| 原生batch | 按所用SDK组织分批 | 仍查缺项、时延与额度 |

代码短不等于更可靠，成熟封装也不是SLA。报告P50/P95、成功覆盖和有效数据成本，比不含条件的“3–5秒”更有意义；本篇没有执行新的性能测试。

## 5. 全市场规模与失败对账

```python
# 全市场代码与批量历史
# 第一步：获取全市场标的
all_quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
symbols = all_quotes["symbol"].tolist()
print(f"全市场共 {len(symbols)} 只")

# 第二步：批量拉最近 20 天日 K 线（全部）
dfs = qd.klines.batch(
    symbols,
    period="1d",
    count=20,
    adjust="forward",
    to_dataframe=True,
    show_progress=True
)
print(f"成功获取 {len(dfs)} 只")
```

```python
missing = set(symbols) - set(dfs)
empty = [symbol for symbol, frame in dfs.items() if frame.empty]
print("未返回代码:", sorted(missing))
print("空历史表:", empty)
```

请求20根只是展示大范围接口，不保证覆盖所有上市历史，也不足以评价一个中长期均线策略。500、1000或更多证券仍须按权限和计量方式控制；市场池是当前在市范围，不能直接代替历史全样本。

## 6. 其他数据类型的批量入口

```python
symbols_50 = symbols[:50]

# 批量获取五档盘口
depths = qd.depth.batch(symbols_50)

# 批量获取日内分钟线
intraday = qd.klines.intraday_batch(symbols_50, period="1m", to_dataframe=True)

# 批量获取标的信息
instruments = qd.instruments.batch(symbols_50)
```

先定义symbols_50，避免未定义变量。盘口、日内分时与标的元数据返回结构不必相同，不能把一个代码字典的解析直接照搬到所有方法。每种功能、市场和历史深度分别核对权限，部分失败分别落盘。

## 7. 批量技术指标

```python
import pandas as pd
for symbol, df in dfs.items():
    df = df.sort_values("trade_date").copy()
    if len(df) < 20:
        continue
    df["ma5"] = df["close"].rolling(5).mean()
    df["ma20"] = df["close"].rolling(20).mean()
    df["vol_ratio"] = df["volume"] / df["volume"].rolling(10).mean().where(lambda x: x > 0)
```

显式排序trade_date，MA20未预热的行保留缺值。当前量除含当前bar的10期均量是此代码量比定义，不等于此前10日均量；分母为零不计算。跨证券对比应保持相同区间和字段单位。

## 8. 批量候选筛选

```python
selected = []
for symbol, df in dfs.items():
    df = df.sort_values("trade_date").copy()
    if len(df) < 20:
        continue
    latest = df.iloc[-1]
    ma20 = df["close"].rolling(20).mean().iloc[-1]

    if (latest["close"] > ma20 and
        latest["volume"] > df["volume"].iloc[-11:-1].mean() * 2):
        selected.append(symbol)

print(f"符合条件：{len(selected)} 只")
```

该条件用最新收盘高于MA20，且当前量超过前10根平均量两倍；它与上一节包含当前bar的量比基准不同，必须分别命名。命中只意味着满足定义，流动性、费用与未来表现仍需研究。

## 9. 简化收益演示不能代替成交回测

```python
results = {}
for symbol, df in dfs.items():
    df = df.sort_values("trade_date").copy()
    if len(df) < 20:
        continue
    df["ma5"] = df["close"].rolling(5).mean()
    df["ma20"] = df["close"].rolling(20).mean()
    df["signal"] = (df["ma5"] > df["ma20"]).astype(int)
    df["ret"] = df["close"].pct_change(fill_method=None) * df["signal"].shift(1)
    results[symbol] = (1 + df["ret"].fillna(0)).prod() - 1

results_df = pd.Series(results).sort_values(ascending=False)
print("教学简化累计变化 Top 10：")
print(results_df.head(10))
```

累计变化改为复利连乘，不把日收益直接求和称为净收益。信号滞后仍不保证可在上一收盘按同价成交；这里没有开盘执行、费用、整手数量或停牌涨跌停模型。若只请求20根，MA20刚刚形成，策略有效持仓样本尤其少，更不能将这个排行当实证结果。

正式回测应另取足够历史、划分预热与样本外阶段，固定信息时点和可执行成交规则。批量取数解决输入组织，不替代交易研究。

## 10. 环境、缓存与可恢复性

```bash
pip install quantdash pandas
```

配置所需凭据与接口权限后，先用真实小样本验证schema和错误，再扩大规模；历史数据可缓存并保存版本、成功游标和失败清单。中断恢复只处理缺项，不能用新返回覆盖旧研究输入却不留版本。

比较数据工具时，还应记录冷缓存和热缓存、数据压缩、请求计数与上游限制。聚合工具并非必然不稳定，商业接口也不承诺“被封风险为零”；边界与实际服务约定才是依据。

## 11. 小结

串行、线程池和batch是三种工作组织方式。明确负载、分层处理错误、按证券对账，再计算真正有效的数据成本，才能评价哪一种方式适合当前任务，而不是追逐一个缺少条件的最快数字。

## 12. 参考

[QuantDash Python SDK与批量接入说明](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
