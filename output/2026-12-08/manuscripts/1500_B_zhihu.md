# 让 AI 写选股策略，怎样判断它没有把未来答案写进去？

**一句话回答：** 先把数据接口和交易时间线写成硬约束，再检查 AI 产出的每个信号在成交之前是否已经可知；固定 QuantDash 的前复权日线能减少接口猜测，但不替代对收益计算和现实交易条件的审查。

## 1. “写出了代码”与“验证了想法”差在哪

你说“MA5上穿MA20就买”，AI 可能给出一个结果很好看的脚本，却在当天开盘使用当天收盘计算的金叉。价格没有错，公式也没有错，错的是信息穿越了时间。另一类脚本尚未走到回测，就因库不存在、字段拼错而停在取数阶段。

解决这两类问题的顺序不同。数据层需要稳定契约：指定 SDK、方法、列名和复权方式。策略层需要时间审计：何时算出信号，何时才允许成交。最后还要检查账户收益是否漏算未平仓头寸、比较基准是否用了同一个区间。不能把所有责任简化成“检查一下未来函数就行”。

以下例子针对600519.SH的250根日线，用于说明如何把一句话变成可检查的研究任务，不提供实测成绩。

## 2. 把一句策略改写成可以验收的需求

可以这样提要求：取贵州茅台近250根前复权日线，收盘确认MA5上穿MA20后，在下一根交易日线开盘买入；死叉后同样等下一开盘卖出。输出完整成交表、包含期末持仓估值的收益和同日起点的买入持有结果。不要编造已运行结果。

接着补上数据契约，避免模型擅自引入另一套数据源。

```text
使用 QuantDash Python SDK，不自行切换数据包或发明方法。
from quantdash import QuantDash
af = QuantDash()  # 读取 QUANTDASH_API_KEY
k = af.klines.get("600519.SH", period="1d", count=250,
                   adjust="forward", to_dataframe=True)
字段按接口核对：symbol/name/timestamp/trade_date/trade_time/
open/high/low/close/volume/amount。
全市场快照用 af.quotes.get(universes="CN_Stock", to_dataframe=True)。
沪深北股票分别带 .SH/.SZ/.BJ 后缀。
只能以已经结束的日线计算信号，信号后下一开盘执行。
输出导入、数据检查、交易计算、基准和限制，凭证不得写入正文。
```

`CN_Stock` 是当前全市场快照入口，不自动提供历史时点的股票池；把今天仍上市的股票全部回填到过去，会额外引入存活偏差。本文先研究单标的，暂不把这个问题掩盖在全市场收益里。

安装与环境变量应在自己的运行环境配置：

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

| 需要固定的东西 | 示例 | 为什么不能省 |
| --- | --- | --- |
| 取数方法 | `af.klines.get` | 防止模型输出虚构 API |
| 价格口径 | `forward` 前复权 | 开盘、均线和收盘必须可比 |
| 数据列 | OHLC、volume、amount、日期 | 检查存在性，不能靠报错后乱改 |
| 证券代码 | `600519.SH` | 市场归属决定实际标的 |
| 执行时间 | 收盘判断、下一开盘成交 | 避免提前利用尚未知的信息 |

## 3. 一份沿时间推进的完整实现

下面代码先验证价格，再在每个开盘读取此前两天的均线。与“先构造下一日成交价”相比，这种写法更容易解释：走到 `day` 时，`day-1` 已经结束，当前日收盘还没有参与任何决策。

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def get_daily(client):
    frame = client.klines.get(
        "600519.SH", period="1d", count=250,
        adjust="forward", to_dataframe=True,
    )
    required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("没有足够字段的日线结果")
    frame = frame.copy()
    frame["trade_date"] = frame["trade_date"].astype(str)
    frame = frame.sort_values("trade_date").reset_index(drop=True)
    if frame.trade_date.duplicated().any() or len(frame) < 22:
        raise ValueError("日期重复或样本少于22根")
    for field in ["open", "high", "low", "close"]:
        frame[field] = pd.to_numeric(frame[field], errors="coerce")
        if not np.isfinite(frame[field]).all() or (frame[field] <= 0).any():
            raise ValueError("价格不能缺失、无限或非正")
    if (frame.high < frame.low).any():
        raise ValueError("高低价关系异常")
    frame["fast"] = frame.close.rolling(5, min_periods=5).mean()
    frame["slow"] = frame.close.rolling(20, min_periods=20).mean()
    return frame


def simulate(frame, capital=100000.0, fee=0.0):
    if capital <= 0 or not 0 <= fee < 1:
        raise ValueError("资金和费率设置不合法")
    cash, units = float(capital), 0.0
    journal, values = [], []
    start = 21
    for day in range(start, len(frame)):
        past, latest = frame.iloc[day - 2], frame.iloc[day - 1]
        buy = past.fast <= past.slow and latest.fast > latest.slow
        sell = past.fast >= past.slow and latest.fast < latest.slow
        price = float(frame.iloc[day]["open"])
        if units == 0 and buy:
            units = cash / (price * (1 + fee))
            cost = units * price * fee
            cash -= units * price + cost
            journal.append((frame.iloc[day].trade_date, "buy", price, units, cost))
        elif units > 0 and sell:
            cost = units * price * fee
            cash += units * price - cost
            journal.append((frame.iloc[day].trade_date, "sell", price, units, cost))
            units = 0.0
        values.append((frame.iloc[day].trade_date,
                       cash + units * float(frame.iloc[day]["close"])))
    buy_hold_units = capital / (float(frame.iloc[start]["open"]) * (1 + fee))
    benchmark = buy_hold_units * float(frame.iloc[-1]["close"]) / capital - 1
    account_return = values[-1][1] / capital - 1
    return {
        "strategy_return": account_return,
        "benchmark_return": benchmark,
        "closed": sum(row[1] == "sell" for row in journal),
        "still_holding": units > 0,
        "journal": pd.DataFrame(journal, columns=["date", "side", "price", "qty", "fee"]),
        "nav": pd.DataFrame(values, columns=["date", "equity"]),
    }


if __name__ == "__main__":
    result = simulate(get_daily(QuantDash()))
    print(result["journal"].to_string(index=False))
    print("已平仓轮数", result["closed"], "期末持有", result["still_holding"])
    print("策略收益%", round(result["strategy_return"] * 100, 2))
    print("同区间持有收益%", round(result["benchmark_return"] * 100, 2))
```

示例假定日期字段采用可排序的统一格式；格式混杂时应先解析后排序。`22` 是20日均线首次有效、与前一有效值比较、再等一次开盘所需的最小窗口，250根则给策略提供更长观察区间，不等于足以证明长期效果。

## 4. 为什么不只把每笔已结束交易相乘

如果最后一次买入后还没卖出，只统计已经结束的交易，会忽略这段浮动盈亏。代码保留现金和数量，每天收盘对账户估值，最后一根仍持仓也计入收益。交易次数则明确指已经卖出的轮数，两者不是同一种统计。

这里的买入持有从策略第一个允许执行的开盘开始，以同一末日收盘估值。双方都没有期末强制清仓费用。`fee=0` 是教学简化，不是对实际费用的描述；设为非零时，买入数量已经扣除买入成本，卖出也计费。

账本允许碎股，不模拟最低佣金、印花税差异、涨跌停无法成交和停牌。它只能帮助审查研究逻辑，不能直接作为实盘执行器。前复权适合避免拆分除权造成的假跳跃，但历史复权序列还可能随后续事件更新，严谨研究需保存所用数据版本。

## 5. 验收时问 AI 这五个问题

第一，信号形成时，最后用到的是哪根已经结束的 K 线？第二，成交价的时间是否真的晚于信号？第三，`shift(-1)` 究竟用来记执行价，还是偷偷参与了选择？第四，结果是否包含未平仓头寸？第五，基准、费用和样本区间是否一致？

| 写法或现象 | 应当怎样理解 |
| --- | --- |
| `rolling(20)` 默认非居中 | 只含当前与过去，但仍要看后续怎样成交 |
| 当前收盘金叉、下一开盘成交 | 时序上可以成立，不必再多移一天 |
| `open.shift(-1)` | 可作为事后模拟的执行价，不能成为当期预测特征 |
| 全样本平均数、居中平滑 | 可能把未来分布或未来观测带回过去 |
| 超高收益、极少亏损 | 先复核数据时序、遗漏成本和样本选择 |

建议从单只股票、短窗口开始，打印每次交叉的日期和下一次执行日期。不要一上来扩大到整个市场，再用一个漂亮的百分比代替可解释的交易记录。模型的接口服从度、技术正确性和策略是否有经济意义，需要分别验收。

## 6. 常见问题 FAQ

**Q：1. 不会写代码的人能不能开始？**

**A：** 可以从这样的受限示例学习，但应先理解表格、均线与成交记录。不能识别缺失价格、时点倒置或账户余额异常时，应继续学习或找人复核，再考虑更复杂的研究。

**Q：2. 为什么不让 AI 自由选择数据源？**

**A：** 可复现的第一步是减少自由度。指定 QuantDash 后，可以对着同一份 SDK 文档核对接口和字段；更换数据源也应重新明确契约，而不是让模型猜测。

**Q：3. 防未来函数只要把信号 shift 一天吗？**

**A：** 不够，也可能多移一次。应从“何时知道、何时成交”逐笔推导，同时排查居中计算、未来收益筛选与全样本归一化。上例通过索引读取前两根已结束日线，没有再移动一次信号。

**Q：4. 这些功能是否一定免费？**

**A：** 文章未核验当前收费与授权政策。单标的日线、全市场快照和批量调用是否可用，应查看实际账户权限及官方现行文档，不沿用旧套餐描述。

## 7. 小结

自然语言降低了表达策略的门槛，却没有减少验证责任。把接口、日期和账户流转都写清楚，才能让 AI 输出变成可以讨论和修改的研究代码，而不是一段只靠收益数字取信于人的演示。

## 8. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
