# 从单股到批量研究：K线、分时、盘口与失败对账的完整用法

**一句话回答：** batch减少重复请求组织代码，但使用者仍要核对请求与返回名单、字段和失败范围；分块、并发与重试是可配置的客户端机制，不是几秒完成或全部成功的保证。

## 1. 串行循环的问题不只是等待

逐只请求500个标的，并在每次之后固定等待0.5秒，仅等待就需要250秒，还没有计算网络时间。但把循环变成并发不代表错误处理可以消失。尤其不能写`except: pass`，否则失败股票会从结果里无声消失，接下来的统计分母也会改变。

下面将串行例子写成接收取数函数的完整教学函数，明确返回失败类别。真实请求参数与权限由调用者配置；失败原因不明时，不把所有错误都当成可以重试。



```python
import time

def serial_fetch(symbols, get_one):
    results, failures = {}, []
    for symbol in symbols:
        try:
            results[symbol] = get_one(symbol)
        except Exception as error:
            failures.append({"symbol": symbol, "error_type": type(error).__name__})
        time.sleep(0.5)
    return results, failures
```



## 2. 基本日线批量调用与覆盖检查

安装`quantdash`、`pandas`，在已有授权环境配置`QUANTDASH_API_KEY`。SDK 0.1.0的`klines.batch(..., to_dataframe=True)`实际返回“标的→DataFrame”字典，虽然某些类型注解容易让人误以为是单张表，处理时应以真实返回合同为准。

本例保留5个显式样本、日线250条与前复权参数；250是请求数量，不等于正好一年，也不保证每只股票返回250个交易日。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH"]

# 一行搞定
dfs = qd.klines.batch(
    symbols,
    period="1d",
    count=250,
    adjust="forward",
    to_dataframe=True,
)

def require_coverage(requested, mapping):
    missing = sorted(set(requested) - set(mapping))
    extras = sorted(set(mapping) - set(requested))
    if missing or extras:
        raise ValueError(f"批量覆盖未通过: missing={missing}, unexpected={extras}")
    return mapping

require_coverage(symbols, dfs)
# 返回字典：{symbol: DataFrame}
for sym, df in dfs.items():
    print(f"{sym}: {len(df)} 条数据")
```



## 3. 分块、线程、重试分别在做什么

| 参数或阶段 | SDK 0.1.0实现 | 实际使用边界 |
| --- | --- | --- |
| K线分块 | 默认100个标的一块 | 服务可能限制更低，应显式调整 |
| 并发 | 默认最大5线程 | 并发不会扩大账户授权与配额 |
| 进度 | 可选tqdm，按块推进 | 不等于每股数据验收都通过 |
| HTTP重试 | 客户端默认最多3次重试 | 依实际异常类别，非所有错误重试 |
| K线多块失败 | 合并成功块，内部保留错误集合 | 公开返回值没有完整错误报告，仍须名单对账 |
| 单块失败 | 请求异常可直接抛出 | 不可一概声称所有batch都部分成功 |

源码中的K线`_run_batch`与通用批量工具并非同一错误策略。不要把K线多块行为推广到盘口和标的信息，也不要因进度显示100%便认定500只都在结果里。500只分5块不等于耗时必然等于1块，网络、排队、重试和序列化都会影响总耗时。



```python
dfs = qd.klines.batch(
    symbols,
    period="1d",
    count=500,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,  # 显示 tqdm 进度条
)
```



## 4. 实战一：20只日线的收益与波动对比

保留20只研究标的、250条请求、区间收益、日收益波动年化和成交额均值四项信息。先检查数据非空和日期唯一；收益保留数字再排序，不对格式化的`+9.0%`字符串作大小比较。年化波动的252是假设的年交易日数量，样本短或日期缺失时不能把输出当稳定估计。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

symbols = [
    "600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH",
    "000858.SZ", "600036.SH", "000333.SZ", "601012.SH", "600276.SH",
    "600900.SH", "601398.SH", "600030.SH", "000651.SZ", "002415.SZ",
    "600887.SH", "601166.SH", "000568.SZ", "600809.SH", "002304.SZ",
]

dfs = qd.klines.batch(
    symbols, period="1d", count=250,
    adjust="forward", to_dataframe=True, show_progress=True,
)

results = []
for sym, df in dfs.items():
    if df is None or len(df) < 2:
        continue
    df = df.sort_values("trade_date").reset_index(drop=True)
    ret = df["close"].iloc[-1] / df["close"].iloc[0] - 1
    vol = df["close"].pct_change().std() * (252 ** 0.5)
    avg_amount = df["amount"].mean()

    results.append({
        "代码": sym,
        "区间收益": ret,
        "年化波动": f"{vol:.1%}",
        "日均成交额(亿)": f"{avg_amount / 1e8:.1f}",
    })

result_df = pd.DataFrame(results, columns=["代码", "区间收益", "年化波动", "日均成交额(亿)"]).sort_values("区间收益", ascending=False)
print(result_df.to_string(index=False))
```



这里的股票名单是示例研究范围，不是历史指数成分或完整市场。成交额只在本来源且单位已确认的情况下换算成亿元；跨来源或跨市场不能看到同名`amount`就默认单位相同。数据请求成功后还要记录每股日期范围、行数、重复日期和缺失值。

## 5. 实战二：日内分时的上午占比

日内入口与历史分钟入口不能混淆。`intraday_batch`针对当日日内数据，例子保留三个标的，并明确以09:30至11:30为上午窗口。先按市场当地时间解释`trade_time`，不能把整个带日期的字符串与裸时间比较；跨市场时段也不能照搬A股午休规则。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ"]

# 批量拉日内 1 分钟线
dfs = qd.klines.intraday_batch(symbols, to_dataframe=True)

for sym, df in dfs.items():
    if df is None or df.empty:
        print(sym, "无有效日内数据"); continue
    times = pd.to_datetime(df["trade_time"]).dt.strftime("%H:%M:%S")
    morning_vol = df.loc[(times >= "09:30:00") & (times <= "11:30:00"), "volume"].sum()
    total_vol = df["volume"].sum()
    pct = morning_vol / total_vol if total_vol > 0 else 0
    print(f"{sym}: 上午成交占比 {pct:.1%}  总 {len(df)} 根分钟线")
```



上午成交量占比只在同一日内序列和可比单位下计算。盘中执行时，全天量还未完成，比例应标注“截至观察时刻”，不能与完整收盘日直接比较。总量为0时要保留这一状态，不把输出0%解释成从未交易。

## 6. 实战三：盘口价差与四五档缺失

盘口返回字典，使用键访问价格数组。先检查是否有买一和卖一，中价大于0才定义相对价差。价差bps为`(ask1-bid1)/mid*10000`，它不是实际冲击成本，更不能用当下盘口替代历史回测的历史盘口。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ"]

# 批量查盘口
depths = qd.depth.batch(symbols)

print(f"{'标的':<12} {'买一':>10} {'卖一':>10} {'价差(bps)':>10}")
print("-" * 45)
for sym, d in depths.items():
    if not d.get("bid_prices") or not d.get("ask_prices"):
        print(sym, "盘口缺档"); continue
    bid1 = d["bid_prices"][0]
    ask1 = d["ask_prices"][0]
    mid = (bid1 + ask1) / 2
    spread_bps = (ask1 - bid1) / mid * 10000 if mid > 0 else 0
    print(f"{sym:<12} {bid1:>10.2f} {ask1:>10.2f} {spread_bps:>10.1f}")
```



## 7. 实战四：标的信息和跨市场范围

标的信息批量返回列表，与K线字典不同；扩展字段可以不存在或为空。示例保留A股、美股与港股标识，仅演示参数与数据组织，不证明当前账户对每个市场和标的均有权限。

标的信息中的上市时间等字段如果需要作为历史筛选条件，应验证当时可得版本，不能把当前元数据无条件回填历史。



```python
from quantdash import QuantDash

qd = QuantDash()

# 查一批标的的基本信息
symbols = ["600519.SH", "000001.SZ", "AAPL.US", "00700.HK"]
insts = qd.instruments.batch(symbols)

for inst in insts:
    ext = inst.get("ext") or {}
    print(f"{inst['symbol']:>12s}  {inst['name']:<8s}  "
          f"地区={inst['region']}  类型={inst['type']}  "
          f"上市={ext.get('listing_date', 'N/A')}")
```



## 8. 实战五：复权因子不是事件计数

`ex_factors(..., to_dataframe=True)`返回包含标的、时间和因子的长表。下面统计的是返回的因子记录数，不能直接把每一条称作一次除权除息事件；接口粒度、重复值和有效日期还需要额外解释。因子重建价格也必须按官方定义核实方向与基准。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "000858.SZ", "002594.SZ"]

df = qd.klines.ex_factors(symbols, to_dataframe=True)

# 每只票有多少条因子记录
for sym in symbols:
    sub = df[df["symbol"] == sym]
    print(f"{sym}: {len(sub)} 条因子记录")
```



## 9. 实战六：200只研究股票的批量教学回测

200股研究通过明确名单文件输入，要求恰好200个不同标识。下面保留500条历史、MA20/MA60、信号后一观察持仓、累计收益与最大回撤。它是日收益乘持仓的教学基准，没有模拟具体订单、涨跌停、T+1、费用和滑点，不能称作可成交或真实实盘收益。

真实研究要对返回字典做覆盖核对，不足100条的数据会被跳过，跳过清单也应与结果一起保存。最终输出比较的是这份名单实际可得的样本，不是无遗漏的200只，更不是一项新的策略实测。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

# 假设你有一个 200 只票的股票池
from pathlib import Path
stock_pool = [x.strip() for x in Path("research-symbols.txt").read_text().splitlines() if x.strip()]
if len(stock_pool) != 200 or len(set(stock_pool)) != 200:
    raise ValueError("须提供200个不同研究标的，不把10个示例冒充200个")

# 一次性拉取所有数据
print("正在拉取数据...")
dfs = qd.klines.batch(
    stock_pool,
    period="1d",
    count=500,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)
print(f"拉取完成: {len(dfs)} 只票")

# 对每只票跑双均线策略
def backtest_ma(df: pd.DataFrame) -> dict:
    df = df.sort_values("trade_date").reset_index(drop=True)
    df["ma20"] = df["close"].rolling(20).mean()
    df["ma60"] = df["close"].rolling(60).mean()
    df["signal"] = (df["ma20"] > df["ma60"]).astype(int)
    df["position"] = df["signal"].shift(1).fillna(0)
    df["ret"] = df["close"].pct_change(fill_method=None).fillna(0)
    df["strat_ret"] = df["position"] * df["ret"]

    equity = (1 + df["strat_ret"]).cumprod()
    return {
        "total_return": equity.iloc[-1] - 1,
        "max_drawdown": (equity / equity.cummax() - 1).min(),
    }

results = []
for sym, df in dfs.items():
    if df is None or len(df) < 100:
        continue
    r = backtest_ma(df)
    r["symbol"] = sym
    results.append(r)

rdf = pd.DataFrame(results, columns=["total_return", "max_drawdown", "symbol"]).sort_values("total_return", ascending=False)

print(f"\n=== {len(rdf)} 只票回测完成 ===")
print(f"盈利的: {(rdf['total_return'] > 0).sum()} 只")
print(f"亏损的: {(rdf['total_return'] <= 0).sum()} 只")
print(f"平均收益: {rdf['total_return'].mean():+.2%}")
print(f"\n表现最好的 5 只:")
print(rdf.head()[["symbol", "total_return", "max_drawdown"]].to_string(index=False))
print(f"\n表现最差的 5 只:")
print(rdf.tail()[["symbol", "total_return", "max_drawdown"]].to_string(index=False))
```



## 10. 手写循环与batch如何合理比较

调用方式简化的收益是真实的：不必在每项业务逻辑里重复写分块与线程组织。但业务层的完整性检查、敏感错误脱敏、失败名单和重跑策略依然由你负责。下面保留一个显式串行函数入口与同参数batch对照，不能从代码行数推断可靠性。



```python
def retry_selected(symbols, get_one):
    results, failures = serial_fetch(symbols, get_one)
    # 只展示显式选择后的第二次尝试；实际权限/参数错误不自动重试。
    return results, failures
```





```python
dfs = qd.klines.batch(
    symbols, period="1d", count=500,
    adjust="forward", to_dataframe=True, show_progress=True,
)
```



| 比较维度 | 手写循环 | SDK batch |
| --- | --- | --- |
| 请求组织 | 自行循环、限速和分组 | 已有分块与线程参数 |
| 完整性 | 自己核名单与字段 | 同样需要核名单与字段 |
| 失败归因 | 可以逐请求保存，但需设计 | 不同资源的公开错误合同不同 |
| 速度 | 必须同网络同账号同范围实测 | 同样必须实测，不写固定秒数 |
| 可复现 | 保存输入与版本 | 保存输入、SDK版本及参数 |

与其他数据工具比较时，也应在相同账号、网络、时段、市场和名单下测量，不能把别人的配额规则概括成“不支持并发”，更不能凭手写sleep的总时长断定其他产品必然更慢。

## 11. 补充排查

**1. 哪些入口支持批量，返回类型都一样吗？**

K线、当日日内、盘口、标的信息和复权因子都有对应入口，快照本身支持多标的。返回可能是标的字典、列表或长表，应分别核实，不能套同一个迭代方式。

**2. 进度条已经完成，为什么仍然有股票缺失？**

进度表示块已处理，不表示每股通过验收。特别是K线多块实现可能只合并成功数据，应将请求集合与返回集合对账，不能把缺失默认为没有交易。

**3. 并发调大就能突破调用限制吗？**

不能。客户端并发与服务权限、限流独立。先按照真实规则缩小范围或等待，不将重试和并发当作绕过限制的工具。

## 12. 小结

从1只扩展到500只，真正需要扩展的是范围、失败和数据验收的记录能力。batch可以承担重复的请求组织，但不会替你证明完整覆盖、稳定耗时或策略收益。

## 13. 参考

- [QuantDash SDK 0.1.0发布页](https://pypi.org/project/quantdash/0.1.0/)
