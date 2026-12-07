# 回测月度动量轮动：排名、次月开盘执行与同区间基准

**一句话回答：** 用 QuantDash 批量取得候选的前复权日线，计算 60 日动量，在月末收盘选出前 2 只，下一交易日开盘调整权重。回测必须连续携带持仓、保留隔夜收益，并用相同起点的等权买入持有作比较；不能把原始价格的平均值当成等权组合净值。

## 1. 动量规则之外，还需要一条完整时间轴

动量轮动研究的是候选之间的相对强弱。每期选排名靠前的标的，再定期更新组合，与只对单只证券做择时不同。

但排名公式并不能决定回测是否可信。用月末收盘得到的信息，最早只能安排在后续可成交时点执行；持仓从一个月延续到下个月时，也不能遗漏月末收盘到次月开盘之间的价格变化。

本文使用固定五只 ETF 作为代码示例、60 日回看、每月前 2 只等权和统一单边比例费用 `0.0006`。没有增加“动量必须为正”的门槛，因此即使候选全部下跌，也可能持有相对更强的两只。这是规则定义，不代表对行情方向的预测。

## 2. 获取数据，明确缺失处理

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

批量取 500 根前复权日线，分别构造开盘与收盘宽表。日期转成明确索引，缺项不静默忽略：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
codes = ["510300.SH", "510500.SH", "159915.SZ", "512880.SH", "518880.SH"]
data = qd.klines.batch(
    codes, period="1d", count=500,
    adjust="forward", to_dataframe=True,
)
if set(codes) - set(data):
    raise ValueError("候选数据缺项，先核对覆盖与请求结果")

prepared = {}
for symbol in codes:
    frame = data[symbol].copy()
    frame["date"] = pd.to_datetime(frame["trade_date"].astype(str))
    frame = frame.sort_values("date").set_index("date")
    if frame.index.has_duplicates:
        raise ValueError(f"{symbol} 存在重复日期")
    prepared[symbol] = frame
closes = pd.DataFrame({s: prepared[s]["close"] for s in codes}).astype(float).sort_index()
opens = pd.DataFrame({s: prepared[s]["open"] for s in codes}).astype(float).reindex(closes.index)
if closes.empty or closes.isna().any().any() or opens.isna().any().any():
    raise ValueError("本示例要求完整可对齐价格，缺失需单独建模")
if (closes <= 0).any().any() or (opens <= 0).any().any():
    raise ValueError("价格必须有效且为正")
print(closes.tail(3))
```

这里选择遇到缺失就停止，而不是前向填充后假装能够成交。正式模型可以处理停牌和不同上市区间，但需要保留不可交易状态；删掉日期也会改变窗口与月末识别，不能随意处理。

## 3. 月末排名，安排下一交易日执行

```python
LOOKBACK = 60
TOP_N = 2
FEE = 0.0006

momentum = closes.pct_change(LOOKBACK, fill_method=None)
dates = list(closes.index)
targets = {}
decisions = {}
for i in range(len(dates) - 1):
    decision_day, execution_day = dates[i], dates[i + 1]
    if decision_day.to_period("M") == execution_day.to_period("M"):
        continue
    ranked = momentum.loc[decision_day].dropna()
    selected = list(ranked.nlargest(TOP_N).index) if len(ranked) >= TOP_N else []
    weight = pd.Series(0.0, index=codes)
    if selected:
        weight.loc[selected] = 1.0 / TOP_N
    targets[execution_day] = weight
    decisions[execution_day] = decision_day

active_days = [day for day, weight in targets.items() if weight.sum() > 0]
if not active_days:
    raise ValueError("预热后没有有效月度执行日期")
start_day = min(active_days)
```

通过相邻观测跨月识别月末，使用的是日历关系，而不是下一日价格；实际数据日期还应与交易日历核对。样本末尾没有下一交易日时，不会凭空生成一次成交，也不把未完成月份的最后观测当成已经完成的月末交易。

| 参数或时点 | 示例定义 | 需要说明 |
| --- | --- | --- |
| `LOOKBACK` | 60 个交易观测 | 需要至少相应价格历史 |
| `TOP_N` | 2 只 | 所选标的等权 |
| 决策 | 月末收盘之后 | 排名只用当时及更早数据 |
| 执行 | 下一交易日开盘 | 不使用决策日收盘成交 |
| 候选池 | 固定五只 ETF | 不代表历史可投池已经复原 |

## 4. 连续持仓，而非拼接遗漏隔夜的月度片段

下面用归一化资金 1.0 与可分割份额表达组合。持仓数量跨日保留，开盘调仓后用收盘估值，因此月末到次月开盘的变化仍在组合中。

成本按费前目标权重的交易金额近似估算，再按费后净值建立目标持仓。这是比例成本模型，不是含最低佣金、税费与整手的真实账户账本。

```python
def simulate(weight_targets, start, decision_days=None):
    decision_days = decision_days or {}
    quantities = pd.Series(0.0, index=codes)
    cash = 1.0
    equity_rows, events = [], []
    for day in closes.loc[start:].index:
        opening = opens.loc[day]
        old_values = quantities * opening
        nav_before = cash + float(old_values.sum())
        if day in weight_targets:
            weight = weight_targets[day].reindex(codes).fillna(0.0)
            if (weight < 0).any() or weight.sum() > 1 + 1e-12:
                raise ValueError("本例只允许非负、不超过满仓的目标权重")
            target_before_fee = nav_before * weight
            traded_value = float((target_before_fee - old_values).abs().sum())
            cost = traded_value * FEE
            nav_after = nav_before - cost
            if nav_after <= 0:
                raise ValueError("成本假设导致组合净值无效")
            quantities = nav_after * weight / opening
            cash = nav_after * (1 - float(weight.sum()))
            events.append({
                "决策日": decision_days.get(day),
                "执行日": day,
                "持仓": list(weight[weight > 0].index),
                "双边换手近似": traded_value / nav_before,
                "成本": cost,
            })
        close_nav = cash + float((quantities * closes.loc[day]).sum())
        equity_rows.append({"date": day, "equity": close_nav})
    curve = pd.DataFrame(equity_rows).set_index("date")["equity"]
    return curve, pd.DataFrame(events)

strategy_curve, trades = simulate(targets, start_day, decisions)
print(trades.tail(6).to_string(index=False))
```

与“持仓代码集合变了多少”相比，交易金额能体现权重漂移：即使选中的两只不变，再平衡到等权也可能产生交易。完全换出再换入时也有两侧金额，不能把集合对称差简单解释成精确成本。

这段代码仍使用费前目标估算成本，实际费后数量对应的交易金额会略有差别，属于明确的近似。需要精确账户回放时，应建立逐笔现金、股数、费用和成交约束，而不是把近似换手率包装成真实账单。

## 5. 构造同起点的等权买入持有

把不同价格水平直接平均，得到的不是初始资金等权组合。等权买入持有应在共同起点按资金分配份额，之后固定份额不再重平衡。

```python
initial_equal_weight = pd.Series(1.0 / len(codes), index=codes)
benchmark_targets = {start_day: initial_equal_weight}
benchmark_curve, _ = simulate(benchmark_targets, start_day)

strategy_return = float(strategy_curve.iloc[-1]) - 1
benchmark_return = float(benchmark_curve.iloc[-1]) - 1
print(
    f"动量轮动累计 {strategy_return:.2%} | "
    f"同区间等权持有累计 {benchmark_return:.2%} | "
    f"执行调仓决策 {len(trades)} 次"
)
```

两条曲线从同一个开盘开始，初始买入采用相同的比例成本假设，期末都按收盘估值而不强制清仓。因此最后未实现盈亏包含在净值里，终点卖出成本没有被计算；如果要比较清仓结果，两边应同时处理。

这里输出由实际运行产生，没有预填收益数字，也没有声称本次已经联网验证策略表现。

## 6. 价格、候选池和执行约束仍需核查

前复权用于统一价格输入，但复现应留存取数日期和数据快照。候选池也应反映历史当时存在并可交易的证券，不能用现在挑出的赢家替代历史投资范围。

`FEE=0.0006` 是示例单边比例，不是账户实际收费声明。股票与 ETF 的费用结构不同，最低收费、税费、滑点与冲击成本都应按使用场景建模。这里还没有实现整手、停牌、涨跌停无法成交等约束。

动量窗口可研究 60、120、250 日，持有数量与调仓频率也会改变结果。应把参数选择与样本外检验分开，不反复调到某段历史最好，再把它解释成稳定规律。

## 7. FAQ

**Q：1. 为什么月末排名之后还要等到次月开盘？**

**A：** 月末收盘数据完成后才能得到该次排名，执行时点应在其后。这样定义了信息和交易的先后，但具体能否按开盘价成交，还需交易约束支持。

**Q：2. 回看窗口应该选多长？**

**A：** 60、120、250 日表达不同节奏，短窗口更敏感也更易受噪声影响。应在多个区间检验，而不是把某个窗口当成通用最优值。

**Q：3. 可以换成股票候选池吗？**

**A：** 可以研究相同排名框架，但费用、停牌、涨跌停、整手与历史可投范围都需要重新定义，不能只改代码列表就认为回测已经真实可执行。

**Q：4. 多标的取数的权限怎样确认？**

**A：** 需要有效 API Key，以及实际历史覆盖和批量能力授权；大候选池或整池接口按当前账号及官方说明核对，不由示例保证固定额度。

## 8. 小结

动量轮动需要同时说明排名规则和组合账本。月末决策、下一开盘执行，跨日携带持仓，以交易金额近似计费，再用同区间的真实等权基准比较，才能避免时间轴和基准定义掩盖策略结果。

## 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
