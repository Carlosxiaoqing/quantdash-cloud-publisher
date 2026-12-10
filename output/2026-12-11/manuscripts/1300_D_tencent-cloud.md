# Python回测定期定额DCA：每20条观察投入1000元与一次性买入对照

**一句话回答：**按预先固定的观察间隔投入同样金额，可计算累计份额、累计投入和期末市值，再与相同总预算的期初一次性买入比较。但期末市值除累计投入的简单比率并未考虑资金投入时点；一次性对照还隐含全部资金起初已可用，不能无条件代表工资逐月到账的情景。

## 1. 先说明比较的是哪一种资金安排

定投分散的是投入时点，不是保证摊低成本或保证收益。每次金额固定时，价格低买到的份额多、价格高买到的份额少；最终平均买入成本仍可能高于也可能低于初始价格，取决于路径。长期下跌的标的同样可能越投越亏。

本文采用“总预算一开始已备好”的对照：DCA把未投入预算留在现金中，现金收益简化为0；一次性方案在起点全部买入。这样终端预算一致，但两条路径的风险暴露与资金在场时间不同，正是需要解释的比较条件。

如果资金只会随工资逐期到来，期初全额买入在没有借款的情况下并不可行。那是另一组现金流约束，应设计同样可用资金的方案比较，不能把这次结果简单外推成所有投资者的最优选择。

## 2. 参数、价格与成本口径

```bash
python -m pip install quantdash pandas numpy
# 用安全环境中的 QUANTDASH_API_KEY初始化，不打印密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()


def clean_prices(frame):
    d = frame[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d.empty or d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("数据为空或交易日期不合格")
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(d["close"]).all() or d["close"].le(0).any():
        raise ValueError("价格必须为正且有限")
    return d
```

| 参数与口径 | 教学设置 | 限制 |
| --- | --- | --- |
| count | 500根日线 | 实际可用条数未必500 |
| every | 20条日线观察 | 约月度，不等于每个自然月同一天 |
| amount | 每次1000元总支出 | 默认允许小数份额 |
| fee | 默认0 | 可按成交金额加入简化单边费率 |
| 成交假设 | 固定计划日收盘价 | 预先决定日期，不按当天已知涨跌择时，但真实收盘成交仍需机制支持 |
| 期末 | 持有份额按最后收盘估值 | 不强制卖出，不扣没有发生的卖出费 |
| 现金收益 | 0 | 不代表真实货币资金收益 |

前复权日线有助于减少公司行动产生的机械跳价，但用调整后价格买卖小数份额不是对分红到账和再投的精确记账。若要复现真实账户，需要原始成交价格、现金和股份变化、税费、整数手与具体交易规则，不能直接说“前复权已经精确包含全部红利再投资”。

## 3. 完整定投与一次性对照函数

```python
def dca_backtest(symbol, count=500, every=20, amount=1000.0, fee=0.0):
    if not isinstance(every, int) or every < 1:
        raise ValueError("every须为正整数")
    if not np.isfinite(amount) or amount <= 0 or not np.isfinite(fee) or not (0 <= fee < 1):
        raise ValueError("金额与费率不合法")
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    df = clean_prices(raw)
    buy_positions = list(range(0, len(df), every))
    total_budget = amount * len(buy_positions)
    cash, shares, invested = total_budget, 0.0, 0.0
    orders, path = [], []
    buy_set = set(buy_positions)
    for i, row in df.iterrows():
        px = float(row["close"])
        if i in buy_set:
            # 每期amount含交易成本，费用按成交金额乘fee计算。
            quantity = amount / (px * (1 + fee))
            shares += quantity
            cash -= amount
            invested += amount
            orders.append({"date": row["trade_date"], "price": px,
                           "outlay": amount, "shares_bought": quantity})
        path.append({"date": row["trade_date"], "cash": cash,
                     "asset_value": shares * px, "total_wealth": cash + shares * px})
    last_price = float(df["close"].iloc[-1])
    final_value = shares * last_price
    lump_shares = total_budget / (float(df["close"].iloc[0]) * (1 + fee))
    lump_value = lump_shares * last_price
    return {
        "symbol": symbol, "first_date": str(df["trade_date"].iloc[0].date()),
        "last_date": str(df["trade_date"].iloc[-1].date()), "observations": len(df),
        "buys": len(orders), "invested": invested, "initial_budget": total_budget,
        "dca_final_asset_value": final_value,
        "dca_ret_pct": (final_value / invested - 1) * 100,
        "lump_ret_pct": (lump_value / total_budget - 1) * 100,
        "cash_at_end": cash,
        "cash_inclusive_path": pd.DataFrame(path), "orders": pd.DataFrame(orders),
    }

for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    result = dca_backtest(symbol)
    print({k: v for k, v in result.items() if k not in {"cash_inclusive_path", "orders"}})
```

当实际返回500条、every20，从索引0到480共买25次，总预算25000元；返回少于500条时，代码报告实际观察数、买入次数与预算，不沿用25次的历史输出。所有预定买入在样本末日之前完成，期末现金理论上为0，浮点计算可有微小误差。

预定日期按观察行数而不是完整市场交易日历推进，停牌或缺数会改变现实间隔。真实扣款还要决定非交易日顺延、当日无法成交怎样处理，以及金额不足整数手时是否留现金；这些规则没有在教学模型里被假装解决。

## 4. 收益比率不是年化资金加权收益

`最终市值/累计投入−1`可以描述累计支出对应的终端盈亏，但不反映每笔钱实际停留时间。若采用逐期外部流入，应按每笔流入与终值计算合适的资金加权收益；若评估策略本身的时间加权表现，也需要正确处理外部现金流。两种年化指标都不能从这个简单比率直接推出来。

在本例全部预算起初已备好的设定下，cash_inclusive_path把尚未投入的现金也留在账户财富中。若画收益或回撤，应使用这个同一预算下的总财富路径，不能只用不断注资的资产市值把新投入误当投资盈利。

默认fee0保留无费用演示口径；改为正费率时，DCA与一次性都按相同成交金额费率扣买入成本。它仍不是包含最低佣金、差异税费、冲击与真实滑点的执行模型，也没有执行最终卖出，不能称为真实实盘净收益。

## 5. 保留历史对照，不把旧数字当作新结果

历史示例约500条观察、每20条投1000元、未计手续费，记录如下。它没有在本文重新计算，且缺完整起止日期清单，不是当前三只股票的收益，也不保证与本版显式现金路径及数据快照相同。

| 历史标的 | 次数 | 累计投入 | 定投收益 | 一次性收益 |
| --- | --- | --- | --- | --- |
| 贵州茅台600519.SH | 25 | 25000 | -7.4% | -2.7% |
| 平安银行000001.SZ | 25 | 25000 | +8.3% | +23.7% |
| 招商银行600036.SH | 25 | 25000 | +8.3% | +32.5% |

这组记录中一次性方案都更高，不能据此保证未来仍如此。对于持续单调上行的理想路径，早投入一般能获得更多上涨暴露；波动与下跌路径则会改变比较。定投可分散单一投入时点的依赖，也可能失去早期上涨，不存在只靠分批就保证降低所有风险的结论。

若目标是定投指数，应研究实际可交易的ETF或基金及其费率、跟踪误差和现金规则，指数点位本身不能直接买入。宽基可以分散部分个股风险，但不能据此承诺长期上涨概率或消除市场风险。

## 6. 常见问题（FAQ）

**Q：1. 为什么有人愿意采用定投而不一次性买入？**

**A：** 分批可以匹配持续现金流、减少把全部预算集中在一个时点的依赖，也带来不同的资金暴露与纪律安排。是否更合适取决于资金实际可用时间和约束，不是“收益一定更高”的数学结论。

**Q：2. 定投指数与定投个股如何区分？**

**A：** 单一个股有集中风险，宽基相关基金能分散部分风险，但仍需核对可交易工具、费用与跟踪情况。指数点位不是证券价格，不能拿指数K线的小数份额模型直接当ETF实盘。

**Q：3. 这个函数可以直接用于实盘吗？**

**A：** 不可以把教学模型直接等同实盘。它按观察间隔、收盘价、小数份额和简化成本运行，未处理停牌、非交易日、整数手与真实公司行动；还需按账户现金流和执行规则重建。

**Q：4. 查询500根日线需要付费吗？**

**A：** 历史长度、标的和批量权限以当前QuantDash账号及官方说明为准。500是请求参数，不代表固定免费额度或保证返回的观察数。

## 7. 小结

定投对照最重要的是把钱何时可用、何时投入和期末怎样计价说清楚。用同额预算、保留现金、报告真实次数与日期，并区分简单盈亏比与年化资金收益，才能让“分批还是一次”成为有条件的模型比较，而不是收益口号。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
