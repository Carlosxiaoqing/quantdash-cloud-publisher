# 五种交易行为如何模拟：完整代码、复利、费用与样本边界

**一句话回答：** 可以用明确规则模拟追随、换股、集中持有、恢复等待与随机选择，但不同样本和执行假设不能被拼成一张“所有散户行为必然亏损”的证明。

## 1. 先界定这是什么实验

“七亏两平一赚”不是本次样本统计，也不能作为个人投资者必然亏损的事实前提。本篇讨论五种可编程的行为模型：三次同向观察后调整持仓、五次观察后低增长换股、单股与五股等权比较、等待恢复买入收盘价，以及随机持有十个观察。

这些模型不是对所有投资者动机的判断，随机选股也不能代表所有消息决策。文章没有运行新的历史取数或回测，不预先宣布哪种模型在绝大多数区间更差。每一项都保留自己的范围、基准与限制，实际结果由明确授权下的独立运行产生。

## 2. 数据、起始资金与基准

保留指数代理`000300.SH`、日线2000条、前复权请求和100万元名义起始资金。接口是否覆盖该标的与历史区间需要核实；2000条不等于固定年数，也不能凭请求数量宣称十年回测。

归一化净值从1开始，乘100万元仅转换金额，不改变收益率。样本应按交易日期排序、去重并验证价格正且有限；首次收益设0只表示没有前一观察可比，不意味着那天价格不变。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get(
    "000300.SH", period="1d", count=2000,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)
df["ret"] = df["close"].pct_change(fill_method=None).fillna(0)

# 基准：买入持有
df["buyhold"] = (1 + df["ret"]).cumprod()
bh_final = df["buyhold"].iloc[-1]

print(f"=== 基准：买入持有 ===")
print(f"  最终净值: {bh_final:.4f}")
print(f"  累计收益: {bh_final - 1:+.2%}")
print(f"  最大回撤: {(df['buyhold'] / df['buyhold'].cummax() - 1).min():.2%}")
print()
```



## 3. 模型一：三次同向观察后的持仓

保留“此前连续3次正收益进入、连续3次负收益退出”的规则。当天使用的条件仅来自此前观察，净值序列保留完整日期长度，不让前3天从图上消失。情景费率0.0015只在仓位变化时扣减，不代表当前账户佣金或税费。

这是日收益乘仓位的理想化归因模型，尚未建立真实次日开盘的订单和股数账本，不应该叫作实盘可成交收益。它回答的是固定规则与相同样本基准如何不同，不能由此推断参与者“贪婪”或“恐惧”。



```python
import pandas as pd
import numpy as np

def simulate_chase_and_panic(df):
    returns = df["ret"].reset_index(drop=True)
    position, previous_position, wealth = 0, 0, 1.0
    equity = []
    for i, ret in enumerate(returns):
        if i >= 3:
            known = returns.iloc[i-3:i]
            if (known > 0).all():
                position = 1
            elif (known < 0).all():
                position = 0
        cost = abs(position - previous_position) * 0.0015
        wealth *= 1 + position * ret - cost
        equity.append(wealth)
        previous_position = position
    return pd.Series(equity, index=df["trade_date"], dtype=float)

eq1 = simulate_chase_and_panic(df)
print("追随三次同向观察的教学模型:", eq1.iloc[-1] - 1)
print("同范围最大回撤:", (eq1 / eq1.cummax().clip(lower=1) - 1).min())
```



## 4. 模型二：五个观察不足1%就换股

保留八只研究股票、2000条前复权历史、耐心窗口5与增长阈值1%。股票集合是当前明确研究范围，不是历史点时指数成分；参与共同有效日期前先在各自完整序列计算收益，不能先对价格交集再混合不同时间跨度。

换股时才承担0.002的情景成本，持仓每天不会重复扣一次换股费。例子保留随机种子42以便复核，选到的新股票从下一观察开始参与，不能反过来吃到触发换股当天才观察到的收益。末尾已决定但还未进入下一观察的操作，也不应计为已成交。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

stock_pool = ["600519.SH", "000001.SZ", "601318.SH", "300750.SZ",
              "002594.SZ", "000858.SZ", "600036.SH", "000333.SZ"]

klines = qd.klines.batch(
    stock_pool, period="1d", count=2000,
    adjust="forward", to_dataframe=True,
)

# 准备收益率矩阵
returns_dict = {}
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").set_index("trade_date")
    returns_dict[sym] = kdf["close"].pct_change(fill_method=None)

returns_df = pd.DataFrame(returns_dict).dropna()

def simulate_frequent_switch(returns_df: pd.DataFrame, patience_days: int = 5) -> pd.Series:
    rng = np.random.default_rng(42)
    symbols = returns_df.columns.tolist()
    if len(symbols) < 2 or returns_df.empty:
        raise ValueError("换股实验至少需要两股和有效观察")
    current_stock = rng.choice(symbols)
    hold_days = 0
    equity = [1.0]
    next_cost = 0.002

    for i in range(len(returns_df)):
        ret = returns_df[current_stock].iloc[i]
        equity.append(equity[-1] * (1 + ret - next_cost))
        next_cost = 0.0  # 持有不重复收费，下一次真实换股才设置情景费用。

        hold_days += 1

        if hold_days >= patience_days:
            cum_ret = equity[-1] / equity[-patience_days - 1] - 1 if len(equity) > patience_days else 0
            if cum_ret < 0.01:  # 5天涨不到1%就换
                other_stocks = [s for s in symbols if s != current_stock]
                current_stock = rng.choice(other_stocks)
                next_cost = 0.002
                hold_days = 0

    return pd.Series(equity, dtype=float)

eq2 = simulate_frequent_switch(returns_df, patience_days=5)
eq_hold = (1 + returns_df.mean(axis=1)).cumprod()  # 基准：等权持有所有

print(f"模式二：频繁换股（5天不涨就换）")
print(f"  最终净值: {eq2.iloc[-1]:.4f}")
print(f"  累计收益: {eq2.iloc[-1] - 1:+.2%}")
print(f"  等权持有: {eq_hold.iloc[-1] - 1:+.2%}")
print()
```



这项模型的收益与八股共同范围的基准比较，不应直接拿另一份指数的不同日期结果来下结论。源数据缺失导致共同范围改变时，应该报告排除日期和名单；不要因为曲线有数值就忽略样本选择。

## 5. 模型三：单股与五股每日等权

保留五只股票、每股单独净值与回撤，以及每日等权收益的组合基准。每天对收益取平均，实际代表理想化每日再平衡，不能叫“买入后不再调整”的持有；若评估真实再平衡成本，还需加入相应交易和现金规则。

分散不保证收益更高或回撤必然最低。相关资产仍可能一起下跌，应以同范围实际曲线比较。回撤50%需要随后上涨100%才恢复，是算术关系，不是某只股票真实经历，也不提供固定仓位建议。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

stock_pool = ["600519.SH", "000001.SZ", "601318.SH", "300750.SZ", "002594.SZ"]

klines = qd.klines.batch(
    stock_pool, period="1d", count=2000,
    adjust="forward", to_dataframe=True,
)

returns_dict = {}
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").set_index("trade_date")
    returns_dict[sym] = kdf["close"].pct_change(fill_method=None)
returns_df = pd.DataFrame(returns_dict).dropna()

print("模式三：全仓单吊 vs 分散持有")
print()

for sym in stock_pool:
    single_eq = (1 + returns_df[sym]).cumprod()
    max_dd = (single_eq / single_eq.cummax() - 1).min()
    print(f"  全仓 {sym}: 收益{single_eq.iloc[-1]-1:+.2%}  最大回撤{max_dd:.2%}")

# 等权分散
equal_ret = returns_df.mean(axis=1)
equal_eq = (1 + equal_ret).cumprod()
equal_dd = (equal_eq / equal_eq.cummax() - 1).min()
print(f"\n  五股每日等权再平衡基准（未计成本）: 收益{equal_eq.iloc[-1]-1:+.2%}  最大回撤{equal_dd:.2%}")
```



## 6. 模型四：恢复到买入收盘价需要多少观察

每5个观察采样一个买入点，往后查找第一次收盘价不低于进入价的位置。返回的是交易观察数，不能直接当自然日；没有恢复的样本属于截至样本末端仍未观察到事件，即右删失，不代表永远不会恢复。

恢复后的平均等待只对已恢复样本成立，不能代表全部买入点。应同时保存未恢复数量、各点可观察剩余长度、样本截止日期与最低相对价格。价格回到原值也没有计入费用、分红或机会成本。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get(
    "000001.SZ", period="1d", count=5000,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)

# 模拟：在每一交易观察买入，计算需要多少交易观察才能回本
recovery_days = []

for buy_idx in range(0, len(df) - 1, 5):  # 每5交易观察采样一次
    buy_price = df["close"].iloc[buy_idx]
    recovered = False

    for future_idx in range(buy_idx + 1, len(df)):
        if df["close"].iloc[future_idx] >= buy_price:
            days = future_idx - buy_idx
            recovery_days.append({
                "buy_date": df["trade_date"].iloc[buy_idx],
                "buy_price": buy_price,
                "recovery_days": days,
                "max_drawdown": (df["close"].iloc[buy_idx:future_idx+1].min() / buy_price - 1),
            })
            recovered = True
            break

    if not recovered:
        recovery_days.append({
            "buy_date": df["trade_date"].iloc[buy_idx],
            "buy_price": buy_price,
            "recovery_days": None,
            "max_drawdown": (df["close"].iloc[buy_idx:].min() / buy_price - 1),
        })

rec_df = pd.DataFrame(recovery_days)

recovered = rec_df[rec_df["recovery_days"].notna()]
not_recovered = rec_df[rec_df["recovery_days"].isna()]

print(f"模式四：死扛不止损（000001.SZ）")
print(f"  采样买入点: {len(rec_df)} 个")
print(f"  样本截止前达到买入收盘价比例: {(len(recovered)/len(rec_df) if len(rec_df) else float("nan")):.1%}")
print(f"  样本截止时仍未观察到恢复: {len(not_recovered)} 个买入点")
print()
if len(recovered) > 0:
    print(f"  回本交易观察数统计（已回本的）:")
    print(f"    平均: {recovered['recovery_days'].mean():.0f} 交易观察")
    print(f"    中位数: {recovered['recovery_days'].median():.0f} 交易观察")
    print(f"    最长: {recovered['recovery_days'].max():.0f} 交易观察")
    print(f"    90分位: {recovered['recovery_days'].quantile(0.9):.0f} 交易观察")
print()
print(f"  套牢期间最大浮亏:")
print(f"    平均: {rec_df['max_drawdown'].mean():.1%}")
print(f"    最惨: {rec_df['max_drawdown'].min():.1%}")
```



如果要分析自然日，可以用真实交易日期相减，不能简单把20个交易观察叫作20天。比较不同买入时点还要注意，越靠近样本末端，观察恢复的机会越短；未经删失分析的平均数不宜做强结论。

## 7. 模型五：零信息随机选择的分布

保留15只研究股票、十观察持有、1000次模拟和0.003每段情景成本。随机是一个零信息对照，不等同于真实消息的质量，也不能通过它判定所有“听消息”行为的期望。固定随机种子只是复现随机抽样，不证明统计结论。

持有期收益必须使用`prod(1+r)-1`，不能把多个日收益直接相加。只计完整十观察段，尾部不足一段的部分应明确排除；模拟收益仍受样本股票、共同日期、再平衡与成本假设影响。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

stock_pool = [
    "600519.SH", "000001.SZ", "601318.SH", "300750.SZ", "002594.SZ",
    "000858.SZ", "600036.SH", "000333.SZ", "601012.SH", "600276.SH",
    "002415.SZ", "300059.SZ", "600809.SH", "000651.SZ", "300124.SZ",
]

klines = qd.klines.batch(
    stock_pool, period="1d", count=2000,
    adjust="forward", to_dataframe=True,
)

returns_dict = {}
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").set_index("trade_date")
    returns_dict[sym] = kdf["close"].pct_change(fill_method=None)
returns_df = pd.DataFrame(returns_dict).dropna()

def simulate_random_tips(returns_df, hold_days=10, n_simulations=1000):
    """模拟 1000 次零信息随机选择操作，看平均结果"""
    symbols = returns_df.columns.tolist()
    final_returns = []
    rng = np.random.default_rng(42)

    for _ in range(n_simulations):
        equity = 1.0
        i = 0
        while i + hold_days <= len(returns_df):
            stock = rng.choice(symbols)
            period_ret = (1 + returns_df[stock].iloc[i:i+hold_days]).prod() - 1
            cost = 0.003  # 买卖各一次
            equity *= (1 + period_ret - cost)
            i += hold_days
        final_returns.append(equity - 1)

    return final_returns

rng = np.random.default_rng(42)
sim_results = simulate_random_tips(returns_df, hold_days=10, n_simulations=1000)
sim_series = pd.Series(sim_results)

# 同期基准
buyhold_ret = (1 + returns_df.mean(axis=1)).cumprod().iloc[-1] - 1

print(f"模式五：零信息随机对照（1000 次模拟）")
print(f"  平均收益:   {sim_series.mean():+.2%}")
print(f"  中位数收益: {sim_series.median():+.2%}")
print(f"  胜率:       {(sim_series > 0).mean():.1%}")
print(f"  最好情况:   {sim_series.max():+.2%}")
print(f"  最差情况:   {sim_series.min():+.2%}")
print(f"  等权持有基准: {buyhold_ret:+.2%}")
print()
print(f"  正收益模拟路径: {(sim_series > 0).sum()}/1000")
print(f"  跑赢基准的: {(sim_series > buyhold_ret).sum()}/1000")
```



均值、中位数、最好最差和正收益比例都可以作为分布描述，但不能只挑一个碰巧最好的路径讲故事。与等权基准比较时应使用完全相同范围与费用假设；一份有随机换仓费、另一份无再平衡费用的结果，差异不只来自选股方法。

## 8. 五项结果如何放在同一报告

不是每个实验都输出可串联的策略曲线。恢复等待是时长分析，随机模型输出的是1000次分布，不能把它们和单次收益不加区分地排序。下面明确范围与空项，缺少定义的指标保持空白。



```python
def curve_metrics(curve):
    values = pd.Series(curve, dtype=float)
    if values.empty:
        return {"return": None, "drawdown": None}
    peak = values.cummax().clip(lower=1)
    return {"return": values.iloc[-1] - 1, "drawdown": (values / peak - 1).min()}

comparison = [
    {"experiment": "三观察同向", "scope": "指数代理", **curve_metrics(eq1)},
    {"experiment": "五观察低增长换股", "scope": "八股共同有效日期", **curve_metrics(eq2)},
    {"experiment": "每日等权", "scope": "五股共同有效日期", **curve_metrics(equal_eq)},
    {"experiment": "恢复等待", "scope": "单股采样，含右删失", "return": None, "drawdown": None},
    {"experiment": "随机十观察持有", "scope": "十五股随机分布", "return": sim_series.mean(), "drawdown": None},
]
print(pd.DataFrame(comparison).to_string(index=False))
print("注意：范围、频率和分析对象不同，不按此表作策略优劣排名。")
```



| 实验 | 可以比较的内容 | 需要保留的限制 |
| --- | --- | --- |
| 三观察同向 | 同指数与同日期的规则归因 | 并非真实订单执行 |
| 五观察换股 | 同八股范围、同费用的对照 | 随机路径与换股成本 |
| 五股等权 | 同五股范围的风险分布 | 每日再平衡假设 |
| 恢复等待 | 已恢复与删失状态、等待分布 | 观察长度不相同 |
| 随机选择 | 多次模拟分布及同范围基准 | 不等同真实消息策略 |

## 9. 用已有交易记录做事后对照

可以把自己的已授权记录作为输入，但收盘价区间收益不是实际成交收益：成交价、数量、费用和现金流缺一不可。两个示例日期只是格式夹具，若不在交易日或请求区间没有唯一记录，应明确报告，而不是静默跳过或找最近一天代替。

比较“卖出时”和“延至本次样本末端”属于事后反事实，不代表当时应该做什么。观察截止必须预先固定，不能看到后续价格才挑最有利的卖点，也不能仅凭某次后续涨幅评价一次交易决定正确与否。



```python
# 把你过去的交易记录整理成列表
my_trades = [
    {"symbol": "600519.SH", "buy_date": "2024-01-15", "sell_date": "2024-03-10"},
    {"symbol": "300750.SZ", "buy_date": "2024-02-20", "sell_date": "2024-04-05"},

]

# 拉数据，算每笔交易的实际收益，再算如果不卖会怎样
from quantdash import QuantDash
qd = QuantDash()

for trade in my_trades:
    df = qd.klines.get(
        trade["symbol"], period="1d", count=500,
        adjust="forward", to_dataframe=True,
    )
    df = df.sort_values("trade_date").reset_index(drop=True)
    df["trade_date"] = df["trade_date"].astype(str)

    buy_row = df[df["trade_date"] == trade["buy_date"]]
    sell_row = df[df["trade_date"] == trade["sell_date"]]
    latest = df.iloc[-1]

    if len(buy_row) != 1 or len(sell_row) != 1:
        print(trade["symbol"], "日期未唯一命中，不能生成成交结论")
        continue

    actual_ret = sell_row["close"].values[0] / buy_row["close"].values[0] - 1
    if_held_ret = latest["close"] / buy_row["close"].values[0] - 1

    print(f"{trade['symbol']}: 收盘价区间代理{actual_ret:+.2%}  延至本次样本末端{if_held_ret:+.2%}  "
          f"{'事后差额为正' if if_held_ret > actual_ret else '事后差额非正'}")
```



真实复盘应额外读取成交账本和现金流，用相同日期、复权与持仓变化解释结果；若采用公司行为调整序列，保留版本与时点，不能把不同版本价格混作同一笔实际交易。

## 10. 怎样设计更可复核的后续实验

不要由示例直接生成“每股不超过30%”或“亏8%必须卖”等行动规则。可以把持有期、换股阈值、集中度和费用作为预先声明的研究参数，做敏感性与样本外分析；每次变更记录试验数量，不只保留最满意的曲线。

起始资金相同也不保证不同实验可比。股票范围、日期、成本、执行模型、基准与公司行为必须一致，才能把差异归因到研究的行为规则。若条件不同，报告应写不同，不要用一个统一收益排名掩盖。

## 11. 补充排查

**1. 随机模型亏损，是否证明所有消息交易都亏损？**

不能。随机只是明确定义的零信息对照，真实消息机制、可得时间和样本选择未被这个模型表示。结论只能限于这组条件。

**2. 为什么换股成本不每天扣？**

交易费用应对应实际模型中的交易事件，持有不等于每日又买卖一次。若设置每日费用，必须是另一种有明确依据的费用合同，不能冒充换股成本。

**3. 没等到回本，能直接记作永久失败吗？**

不能。样本在某个时点结束，之后发生什么未知。未观察到恢复应保留删失状态，而不是将其等待时间填0或当作永远无法恢复。

## 12. 小结

五种行为模型可以帮助你把模糊操作写成可检验规则，但不能替你断言所有人的盈亏原因。固定范围、正确复利、交易事件费用与删失说明，才是比较结果之前必须完成的工作。

## 13. 参考

- [QuantDash SDK 0.1.0历史日线与批量接口](https://pypi.org/project/quantdash/0.1.0/)
