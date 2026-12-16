# 选股数据怎么配：从日线、股票池到盘口和跨市场的需求清单

**一句话回答：** 先把策略要计算的量列出来，再选择行情类型、时间频率、价格口径和取数方式；接口覆盖与长期可运行性需要分别验收，不能从一个成功的日线示例推断整套数据需求都已满足。

## 1. 日线策略首先需要一份清楚的输入表

计算均线、MACD或RSI与研究盘中成交分布，使用的输入并不相同。选数据源时，先写“需要什么数据才能完成计算”，比先比较工具名称更有效。需求应包含股票范围、研究时点、更新频率、历史深度、必需字段和可接受的缺失情况。

| 研究任务 | 基础输入 | 需要进一步决定的口径 |
| --- | --- | --- |
| 收盘后的均线或动量筛选 | 日线日期及OHLC | 复权方式、窗口预热、交易日排序 |
| 放量或流动性筛选 | 成交量、成交额 | 股/手、元/千元、停牌及异常值 |
| 涨跌停相关观察 | 未复权价格与实际涨跌停边界 | 板块、ST、特殊上市阶段 |
| 历史回测 | 当时可知的价格与标的范围 | 公司行动、退市、幸存者偏差 |

前复权可以让价格序列更便于比较，但不能据此写成“所有回测都必须只使用前复权”。不同研究可能选择未复权价加分红处理，或固定锚点的调整序列；关键是策略和成交模拟使用一致的合同。成交额也不是OHLCV缩写中自动包含的字段，应当单独列出。

如果策略只消费日期和OHLC，一个明确限制在不复权历史日线的兼容入口可能够用；如果依赖成交量、快照或分钟频率，就必须确认这些能力存在，不能在缺字段时补零冒充。

## 2. 全市场扫描增加的是覆盖与批处理问题

从几只自选股扩大到市场范围后，除了每只股票的K线，还需要回答“今天应该查询哪些股票”。手工代码列表容易失效，但服务端标的池也不能仅凭名称就认为覆盖完整。记录所请求的池、返回的唯一代码数、行情日期分布，以及停牌和新股是否有数据。

QuantDash原生SDK提供`quotes.get(universes="CN_Stock")`作为标的池查询入口，也提供`klines.batch`读取多标的K线。这是访问方式，不是账号权限或实时覆盖的保证。以下是一个少量指定标的的日线合同检查示例，先验证格式，再扩大请求范围：

```python
import pandas as pd
from quantdash import QuantDash

symbols = ["600519.SH", "000001.SZ"]
with QuantDash(timeout=15.0, max_retries=1) as qd:
    histories = qd.klines.batch(
        symbols, period="1d", count=250, adjust="forward",
        to_dataframe=True, max_workers=2, show_progress=False,
    )
for symbol in symbols:
    frame = histories.get(symbol)
    if frame is None or frame.empty:
        raise RuntimeError(f"缺少标的日线：{symbol}")
    required = {"timestamp", "open", "high", "low", "close", "volume"}
    if not required.issubset(frame.columns):
        raise ValueError("日线不满足研究字段合同")
    stamp = pd.to_numeric(frame["timestamp"], errors="raise")
    if stamp.isna().any() or stamp.duplicated().any():
        raise ValueError("时间戳缺失或重复")
    print(symbol, len(frame), "最后时间戳", stamp.max())
```

`count=250`是请求数量，不是承诺一定有250根有效K线。新上市、停牌、历史覆盖与账号权限都可能使结果不同。批量工具还可能拆分请求，因此要把并发、请求次数、重试和失败恢复纳入预算，而不是把“一个Python调用”当成“零循环、零错误处理”。

## 3. 日内分析需要分钟线，盘口研究还要独立的深度数据

研究开盘区间、尾盘量能或日内VWAP，需要分钟K线或当日分时。分析买卖价差、挂单数量和盘口流动性，则需要深度快照。日线无法恢复分钟成交路径；五档挂单也不等于已经成交的逐笔交易。

| 数据类型 | 能观察什么 | 不能直接推断什么 |
| --- | --- | --- |
| 1分钟/5分钟K线 | 区间价格与成交量分布 | 区间内逐笔顺序、真实成交执行 |
| 当日分时 | 指定当日窗口走势 | 任意年份的历史分钟覆盖 |
| 五档盘口 | 时点上的买卖报价与挂单 | 订单一定成交、真实冲击成本 |
| 多标的批量 | 批量访问同类数据 | 不限频、无权限差异或同时刻快照 |

原生SDK的`depth.batch`可以查询多个代码的盘口，是否返回所需市场、档位和足够新鲜的时间戳仍要检查。下面仅检查访问与结构，不据此判断是否适合真实交易：

```python
from quantdash import QuantDash

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH"]
with QuantDash(timeout=15.0, max_retries=1) as qd:
    depths = qd.depth.batch(symbols)
for symbol in symbols:
    if symbol not in depths:
        raise RuntimeError("盘口返回标的缺失")
    depth = depths[symbol]
    keys = {"timestamp", "bid_prices", "bid_volumes", "ask_prices", "ask_volumes"}
    if not keys.issubset(depth):
        raise ValueError("盘口结构与需求不同")
    bid_count = len(depth["bid_prices"])
    ask_count = len(depth["ask_prices"])
    if bid_count != len(depth["bid_volumes"]) or ask_count != len(depth["ask_volumes"]):
        raise ValueError("盘口价格与数量长度不一致")
    print(symbol, "买卖档数", bid_count, ask_count, "时间", depth["timestamp"])
```

实际验收还应检查买卖价格顺序、非负数量、缺档、时间戳和单位。不能因为有五个位置就把零值占位当成五个有效档位，也不能在尚未核对数量单位前计算盘口金额。

## 4. 跨市场与长期运行要增加工程合同

A股、港股、美股可以复用数据获取函数，但不同市场有不同的货币、交易日、时区、代码格式与盘前盘后定义。统一接口解决部分接入成本，不能消除这些差异。计算跨市场相关性时，应先说明日期对齐和缺失处理，不能按行号拼接。

长期定时执行还需要明确超时、有限重试、权限失败、服务端限频、重复运行与告警。把网络错误自动重试几次，只是失败处理的一部分；若目标日期缺数、返回一半标的或列单位改变，SDK可能并不知道研究合同已经被破坏。

将这些能力写成验收项：错误是否可区分、日志是否脱敏、批量返回是否完整、是否保留查询版本与参数、是否能定位失败标的。没有实际连续观测时，不写“永远不会被封”“部署后不用维护”或“保证稳定一年”。

## 5. 用三个小任务评估现有工具

第一项是少量股票的历史日线：检查窗口、复权、排序、空结果和时间戳。第二项是指定范围的快照涨幅：检查最新价、昨收及快照时间。第三项是少量盘口：检查档位、价格数量与时点。三项都应先核权限，再按允许频率运行，不把请求成功理解为研究需求完全覆盖。

下面的快照涨幅示例只定义小数形式的收益变化，不依赖名为`change_rate`的列；昨收为零不能用一个随意的默认值替代：

```python
import pandas as pd
from quantdash import QuantDash

with QuantDash(timeout=15.0, max_retries=1) as qd:
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if snapshot.empty:
    raise RuntimeError("快照为空")
last = pd.to_numeric(snapshot["last_price"], errors="raise")
prev = pd.to_numeric(snapshot["prev_close"], errors="raise")
valid = last.notna() & prev.notna() & last.gt(0) & prev.gt(0)
valid &= ~last.isin([float("inf"), -float("inf")])
valid &= ~prev.isin([float("inf"), -float("inf")])
result = snapshot.loc[valid, ["symbol", "timestamp"]].copy()
result["change_fraction"] = last.loc[valid] / prev.loc[valid] - 1
print("快照行数", len(snapshot), "涨幅可计算行数", len(result))
print(result.head().to_string(index=False))
```

比较AKShare、efinance、Tushare或其他来源时，对每个具体端点建立同样的需求矩阵。不要把“没有某个统一入口”理解为“无法实现任务”，也不要把某份行情SDK样例当成财务报表、行业分类和历史成分接口的覆盖证明。文档、权限、服务条款和实测缺口应分别记录。

## 6. 小结

数据选型可以从日线研究开始，随着任务扩大逐步增加股票池、批量、分钟、盘口和跨市场要求。选择依据是你的输入合同与维护预算，而不是全能标签。本文的代码是待自行验收的访问示例，没有新行情实测、性能排名或账号权益承诺；如果现有工具已满足同样合同，不需要为了换工具而迁移。

## 7. 参考

- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
