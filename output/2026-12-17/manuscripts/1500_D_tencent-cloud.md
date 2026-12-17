# 涨停后的价格表现如何研究：历史规则、T+1与有限资金账本

**一句话回答：** 先用可靠逐日限制识别事件，再分别计算事件分布和有限资金执行；样本请求5000条不等于十年验证，重叠事件、T+1和无法成交都不能被一条收益连乘省略。

## 1. 研究问题与现成结论分开

可以研究涨停后第二、第三和第五个观察的价格表现、次日开盘溢价以及连板分组，但这不意味着已经得出了长期正负期望。本文没有执行新的历史回测，不公布“胜率40%–50%”或“连板率10%–20%”等未核实结果，也不把精选存续股票的结果称作完整A股十年证据。

保留不复权日线、20只示例研究股票与5000条请求。实际首尾日期、缺失、上市退市和账户范围必须记录；5000只是请求参数，不能证明每只股票都有5000个交易日，更不能凭股票代码补齐缺失制度信息。

## 2. 历史涨停定义不能统一用9.5%

不同板块、风险警示、制度变更及无价格限制交易日，需要各自历史规则。用日收益大于9.5%会把不同制度混在一起，也可能在除权附近误判。下面要求独立核实的逐日上限与最小价位，按半个最小价位容差识别收盘位于上限的观察。

历史限制文件还带可买、可卖标记供之后的执行情景使用；这些字段不是本文臆造出来的SDK历史接口，而是运行者需独立取得、说明来源的外部输入。没有可靠限制的日期只能记未知，不能当成未涨停。



```python
import pandas as pd
from pathlib import Path

LIMITS = pd.read_csv(Path("verified-historical-limits.csv"))
# 文件需含symbol,trade_date,limit_up,tick_size,can_buy,can_sell。
# 来源应独立核实到当时板块、风险警示、制度与无涨跌幅限制情形。

def attach_limits(symbol, frame):
    one = frame.drop(columns=["limit_up", "tick_size", "can_buy", "can_sell", "limit_known", "is_limit_up", "first_board"], errors="ignore").copy()
    one["trade_date"] = one["trade_date"].astype(str)
    if one.empty or one["trade_date"].duplicated().any():
        raise ValueError("日线为空或日期重复")
    selected = LIMITS[LIMITS["symbol"] == symbol].copy()
    selected["trade_date"] = selected["trade_date"].astype(str)
    if selected["trade_date"].duplicated().any():
        raise ValueError("历史限制日期重复")
    one = one.merge(selected.drop(columns="symbol"), on="trade_date", how="left",
                    validate="one_to_one").sort_values("trade_date").reset_index(drop=True)
    known = one["limit_up"].notna() & (one["limit_up"] > 0) & one["tick_size"].notna() & (one["tick_size"] > 0)
    for field in ("can_buy", "can_sell"):
        one[field] = one[field].map({True: True, False: False})
    one["limit_known"] = known
    one["is_limit_up"] = known & ((one["close"] - one["limit_up"]).abs() <= one["tick_size"] / 2)
    previous_by_calendar = dict(zip(selected.sort_values("trade_date")["trade_date"],
                                    selected.sort_values("trade_date")["trade_date"].shift(1)))
    expected_previous = one["trade_date"].map(previous_by_calendar)
    adjacent = one["trade_date"].shift(1) == expected_previous
    previous_known = known.shift(1).fillna(False) & adjacent
    previous_up = one["is_limit_up"].shift(1).fillna(False)
    one["first_board"] = known & one["is_limit_up"] & previous_known & ~previous_up
    return one

import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

symbols = [
    "000001.SZ", "600519.SH", "000858.SZ", "601318.SH",
    "002594.SZ", "300750.SZ", "600036.SH", "000333.SZ",
    "601012.SH", "600276.SH", "000568.SZ", "601888.SH",
    "002415.SZ", "300059.SZ", "600809.SH", "000651.SZ",
    "002304.SZ", "300124.SZ", "002475.SZ", "600887.SH",
]

klines = qd.klines.batch(
    symbols, period="1d", count=5000,
    adjust="none",   # 用不复权数据，否则涨跌幅会被复权扭曲
    to_dataframe=True, show_progress=True,
)

klines = {sym: attach_limits(sym, frame) for sym, frame in klines.items()}
print("实际样本范围:", {s: [str(f["trade_date"].min()), str(f["trade_date"].max())]
                         for s, f in klines.items()})
all_limit_ups = []

for sym, df in klines.items():
    df = attach_limits(sym, df)
    df["ret"] = df["close"].pct_change(fill_method=None)

    for i in range(1, len(df)):
        if bool(df["is_limit_up"].iloc[i]):
            all_limit_ups.append({
                "symbol": sym,
                "date": df["trade_date"].iloc[i],
                "close": df["close"].iloc[i],
                "idx": i,
            })

print(f"共找到 {len(all_limit_ups)} 次涨停")
print(f"本次返回 {len(klines)} 只标的，范围待另核")
```



## 3. 事件后的区间表现与T+1

保留次日开盘为参考进入价，以及事件后第1、第2、第5个观察的收盘价比值。第1项是入场当天开盘到收盘的价格区间，在A股普通股票T+1条件下不能直接解释为当天买入卖出的可实现收益；最早普通卖出日还要到下一交易观察，并受实际交易约束影响。

事件窗口重叠时，这些记录是条件样本，不是独立连续交易。下例只统计价格表现，没有假设每条事件都能投入全部资金；连板状态也按下一观察已核实限制判断，未知单列。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

symbols = [
    "000001.SZ", "600519.SH", "000858.SZ", "601318.SH",
    "002594.SZ", "300750.SZ", "600036.SH", "000333.SZ",
    "601012.SH", "600276.SH", "000568.SZ", "601888.SH",
    "002415.SZ", "300059.SZ", "600809.SH", "000651.SZ",
]

klines = qd.klines.batch(
    symbols, period="1d", count=5000,
    adjust="none", to_dataframe=True, show_progress=True,
)

results = []

for sym, df in klines.items():
    df = attach_limits(sym, df)
    df["ret"] = df["close"].pct_change(fill_method=None)

    for i in range(1, len(df) - 5):
        if not bool(df["is_limit_up"].iloc[i]):
            continue

        # 涨停次日买入（用次日开盘价）
        if i + 1 >= len(df):
            continue
        buy_price = df["open"].iloc[i + 1]
        if buy_price <= 0:
            continue

        # 入场日开收区间观察，不能当A股买入当天卖出的收益
        ret_1d = df["close"].iloc[i + 1] / buy_price - 1

        # 第3日收益
        ret_2d = df["close"].iloc[i + 2] / buy_price - 1 if i + 2 < len(df) else None

        # 第5日收益
        ret_5d = df["close"].iloc[i + 5] / buy_price - 1 if i + 5 < len(df) else None

        # 是否连板（次日也涨停）
        next_ret = df["ret"].iloc[i + 1]
        is_连板 = bool(df["is_limit_up"].iloc[i + 1]) if df["limit_known"].iloc[i + 1] else None

        results.append({
            "symbol": sym,
            "date": df["trade_date"].iloc[i],
            "ret_1d": ret_1d,
            "ret_2d": ret_2d,
            "ret_5d": ret_5d,
            "is_连板": is_连板,
            "first_board": bool(df["first_board"].iloc[i]),
            "open_pct": (buy_price / df["close"].iloc[i] - 1),  # 次日开盘溢价
        })

rdf = pd.DataFrame(results, columns=["symbol", "date", "ret_1d", "ret_2d", "ret_5d", "is_连板", "first_board", "open_pct"])

print(f"=== 涨停次日表现统计（{len(rdf)} 次涨停样本）===")
print()

for label, col in [("入场日开收观察（非T+0交易）", "ret_1d"), ("进入后第2观察收盘", "ret_2d"), ("进入后第5观察收盘", "ret_5d")]:
    valid = rdf[col].dropna()
    print(f"  {label}:")
    print(f"    平均收益: {valid.mean():+.2%}")
    print(f"    中位数:   {valid.median():+.2%}")
    print(f"    胜率:     {(valid > 0).mean():.1%}")
    print(f"    最大赚:   {valid.max():+.2%}")
    print(f"    最大亏:   {valid.min():+.2%}")
    print()
```



均值、中位数、正值比例和极端值都可以描述样本，但不能预先写出多半亏损或某类板更值得买的结论。若只保留未来5个观察完整的事件，样本末端会被截断，应明确记录筛选范围，而不是把没有未来窗口的事件当作失败。

## 4. 次日开盘溢价的含义

相对事件日收盘的高开幅度可以说明参考进入价的位置，不等于入场瞬间已经亏损。若以前收为共同基准，次日开盘为1.03、收盘为1.02，则开盘到收盘为`1.02/1.03-1`，约-0.97%，并不是简单相减得到一个精确-1%。

下面保留低开超过2%、低开0–2%、高开0–2%、2–5%、5–10%和10%以上六个演示区间。范围之外和缺失也要报告；分布不能替代真实成交价、排队顺序与费用。



```python
print("=== 涨停次日开盘溢价分布 ===")
print(f"  平均开盘溢价: {rdf['open_pct'].mean():+.2%}")
print(f"  中位数溢价:   {rdf['open_pct'].median():+.2%}")
print()

bins = [(-1, -0.02), (-0.02, 0), (0, 0.02), (0.02, 0.05), (0.05, 0.10), (0.10, 1)]
labels = ["低开>2%", "低开0-2%", "高开0-2%", "高开2-5%", "高开5-10%", "高开>10%"]

for (lo, hi), label in zip(bins, labels):
    pct = ((rdf["open_pct"] >= lo) & (rdf["open_pct"] < hi)).mean()
    print(f"  {label}: {pct:.1%}")
```



## 5. 连板条件统计与首板定义

连板率的分母只包括次日限制已知的样本，不能把未知状态自动当作未连板。比例倒数不是独立试验的等待保证；事件互相重叠、样本集中在同一行情阶段时，独立性通常不成立。

首板还必须核对前一个观察确实是可靠历史日历中的上一交易日；缺前日资料时保持未知，不能用次日开盘幅度代替。次日开盘包含事件发生之后的信息，用它定义事件自身类型还会引入不合适的事后条件。



```python
known_next = rdf[rdf["is_连板"].notna()].copy()
连板率 = known_next["is_连板"].astype(bool).mean() if len(known_next) else float("nan")
print("次日限制已知样本数:", len(known_next), "条件连板率:", 连板率)
if pd.notna(连板率) and 连板率 > 0:
    print("比例倒数（非独立试验等待保证）:", 1 / 连板率)
连板组 = known_next[known_next["is_连板"].astype(bool)]
非连板组 = known_next[~known_next["is_连板"].astype(bool)]
```





```python
print(f"  连板组 (n={len(连板组)}):")
print(f"    入场日价格区间观察: {连板组['ret_1d'].mean():+.2%}")
print(f"  非连板组 (n={len(非连板组)}):")
print(f"    入场日价格区间观察: {非连板组['ret_1d'].mean():+.2%}")
```



## 6. 成交额与量比的分组研究

保留事件成交额与此前20观察均值的比值。两者都在同一历史日线系列内比较，单位仍需核实；此前基准为0或缺失时报告未知，不把比值强行写成1。代码中的`vol_ratio`实际按成交额计算，报告应称成交额相对倍数，不能混作成交量比。

分位分组遇到大量相同值时允许减少组数，输出真实区间，不硬套低、中、高三组。倍数区间保留1.5和3作为研究参数，最后一档用无穷上界，避免大于100的异常值悄悄掉出分组。样本少于5个的组不做强比较。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

# 假设已经有 rdf（上面的结果 DataFrame）

# 维度1: 成交额大小
# 需要在构建 results 时加入成交额字段，这里补充
symbols = list(set(rdf["symbol"].tolist()))
klines = qd.klines.batch(
    symbols, period="1d", count=5000,
    adjust="none", to_dataframe=True,
)

enriched = []
for _, row in rdf.iterrows():
    sym = row["symbol"]
    if sym not in klines:
        continue
    kdf = klines[sym]
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    match = kdf[kdf["trade_date"] == row["date"]]
    if match.empty:
        continue

    amount = match["amount"].values[0]
    volume = match["volume"].values[0]
    prev_amount = kdf[kdf["trade_date"] < row["date"]]["amount"].tail(20).mean()
    vol_ratio = amount / prev_amount if prev_amount > 0 else float("nan")

    enriched.append({
        **row.to_dict(),
        "amount": amount,
        "vol_ratio": vol_ratio,
    })

edf = pd.DataFrame(enriched)
if edf.empty:
    print("没有可分组事件；不生成组间结论")
else:
    print("=== 按成交额分组的涨停次日表现 ===")
    edf["amount_group"] = pd.qcut(edf["amount"], q=3, duplicates="drop")

    for group in edf["amount_group"].dropna().unique():
        g = edf[edf["amount_group"] == group]
        print(f"  {group} (n={len(g)}): 次日均值{g['ret_1d'].mean():+.2%}  胜率{(g['ret_1d']>0).mean():.0%}")

    print()
    print("=== 按量比分组的涨停次日表现 ===")
    edf["vol_group"] = pd.cut(edf["vol_ratio"], bins=[0, 1.5, 3, float("inf")], labels=["量比<1.5", "量比1.5-3", "量比>3"])

    for group in ["量比<1.5", "量比1.5-3", "量比>3"]:
        g = edf[edf["vol_group"] == group]
        if len(g) < 5:
            continue
        print(f"  {group} (n={len(g)}): 次日均值{g['ret_1d'].mean():+.2%}  胜率{(g['ret_1d']>0).mean():.0%}")
```



所谓缩量类型相对更好、巨量类型相对更差，必须由这个固定范围的真实结果支持；不能先写成经验事实再寻找符合的图。增加分组还会减少样本，并引入多重比较，后续需要保留独立验证区间。

## 7. 止损：数学截断不等于可成交规则

把每个负收益截到-3%或-5%，只是改写收益分布的代数操作。它没有证明价格触发后的订单会成交，也没有处理跳空、跌停、买入当日不能卖出、费用与日内路径。下面保留这种敏感性示例，但明确不将其称作止损策略，也不把这些重叠事件连乘成资本收益。



```python
import pandas as pd

# 纯数学敏感性展示，不是可成交止损；尤其不能在A股买入当天卖出。
reference = rdf["ret_1d"].dropna()
scenarios = {
    "原入场日区间观察": reference,
    "数学截断-3%（不可当真实止损）": reference.clip(lower=-0.03),
    "数学截断-5%（不可当真实止损）": reference.clip(lower=-0.05),
}
for name, values in scenarios.items():
    print(name, {"count": len(values), "mean": values.mean(), "worst": values.min()})
# 不把重叠事件的这些收益逐条连乘成资本曲线。
```



真正研究止损，应预先说明可交易日期、触发时点、报价来源、成交假设与卖出失败后的持仓。只用日线高低价也可能无法唯一还原日内先后顺序。缺少这些证据时，应保留未完成项，而不是声称严格止损一定改善结果。

## 8. 有限资金、单持仓与可成交约束的曲线

以下是一个有完整现金状态的教学账本：同日多个候选按标的排序，只允许空仓在开盘进入一只，持有5个观察后在收盘尝试退出；最短也需要下一交易观察才能退出。退出受限则保留持仓，不将不可能卖出改成现金。

日历来自独立可靠文件，而不是用某只股票恰好返回的日期猜下一交易日。缺目标日估值会停止，不能静默前填。费用0.0015每边只是情景参数，没有宣称当前税率；还没有完整模拟撮合、滑点、分红送转和所有特殊制度，因此输出仍不是实盘可实现结果。



```python
import math
import pandas as pd

def capital_curve(events, histories, calendar, holding_observations=5,
                  initial_cash=1_000_000, buy_cost=0.0015, sell_cost=0.0015):
    dates = sorted(set(str(x) for x in calendar))
    if len(dates) != len(calendar) or holding_observations < 2:
        raise ValueError("日历重复或持有期不满足至少下一交易观察退出")
    daily = {}
    for symbol, frame in histories.items():
        one = attach_limits(symbol, frame)
        daily[symbol] = one.set_index("trade_date")
    schedule = {}
    for row in events.itertuples(index=False):
        if row.date not in dates or dates.index(row.date) + 1 >= len(dates):
            continue
        entry_day = dates[dates.index(row.date) + 1]
        schedule.setdefault(entry_day, []).append(row.symbol)
    cash, position, ledger = float(initial_cash), None, []
    for number, day in enumerate(dates):
        # 只在开盘处理空仓入场；当日收盘退出后不倒回开盘买另一只。
        if position is None:
            for symbol in sorted(set(schedule.get(day, []))):
                frame = daily.get(symbol)
                if frame is None or day not in frame.index:
                    continue
                row = frame.loc[day]
                if pd.isna(row["can_buy"]) or not bool(row["can_buy"]):
                    continue
                price = float(row["open"])
                if not math.isfinite(price) or price <= 0:
                    raise ValueError("开盘价不合要求")
                quantity = int(cash / (price * (1 + buy_cost)) // 100) * 100
                if not quantity:
                    continue
                cash -= quantity * price * (1 + buy_cost)
                position = {"symbol": symbol, "quantity": quantity, "entry": number}
                break
        mark = cash
        if position is not None:
            frame = daily[position["symbol"]]
            if day not in frame.index:
                raise ValueError("持仓缺少目标日估值，不能静默前填")
            row = frame.loc[day]
            close = float(row["close"])
            if not math.isfinite(close) or close <= 0:
                raise ValueError("估值价格不合要求")
            age = number - position["entry"]
            if (age >= holding_observations - 1 and age >= 1
                    and pd.notna(row["can_sell"]) and bool(row["can_sell"])):
                cash += position["quantity"] * close * (1 - sell_cost)
                position = None
                mark = cash
            else:
                mark = cash + position["quantity"] * close
        ledger.append({"date": day, "cash": cash, "equity": mark,
                       "holding": None if position is None else position["symbol"]})
    result = pd.DataFrame(ledger)
    curve = pd.concat([pd.Series([initial_cash]), result["equity"]], ignore_index=True)
    metrics = {"total_return": curve.iloc[-1] / initial_cash - 1,
               "max_drawdown": (curve / curve.cummax() - 1).min(),
               "open_position_at_end": position is not None}
    return result, metrics

# calendar来自独立可靠交易日历；histories为同范围不复权日线。
# 有限资金只持有一只，按标的排序选同日候选；没有将所有重叠事件全仓连乘。
```



把全部事件收益按日期排序后逐条全仓连乘，会让同一天多只股票占用同一笔资金，也会让不同持有期事件互相重叠。上面的账本明确资金和时间限制，交易次数也不等于事件条数。两种结果不可放在同一个标题下声称是同一策略。

## 9. 更细分的条件怎么定义

下面保留首板子集统计，使用第2节预先定义的历史状态。板块同时涨停数量、首次触及时刻、当时市值和日内路径，都需要额外点时资料；不因为有日线OHLC，就假设这些字段可以直接得到。



```python
# 示例：只看"首板"（前一天不是涨停的涨停）
```





```python
print(f"首板次日表现 (n={len(首板)}):")
print(f"  平均收益: {首板['ret_1d'].mean():+.2%}")
print(f"  胜率:     {(首板['ret_1d'] > 0).mean():.0%}")
```



新增一个条件，就记录一次试验、实际样本数和未覆盖日期。不能从许多事后组合中只挑一个表现好看的小子集，然后说已经找到稳定正期望。统计探索与未来独立验证必须分开。

## 10. 一份完整研究报告应该留下什么

| 模块 | 必须留下的记录 | 不可省略的边界 |
| --- | --- | --- |
| 样本 | 股票名单、实际首尾、缺失与存续范围 | 不冒充历史全市场或十年 |
| 事件 | 历史上限、最小价位、未知限制 | 非统一9.5%标签 |
| 条件分布 | 各持有窗口、样本数、未知/截断 | 非独立可串联交易 |
| 分组 | 参数、分位实际区间、尝试次数 | 不从小组外推必然收益 |
| 执行 | 日历、资金、持仓、拒绝成交与费用 | 仍有撮合与公司行为限制 |
| 结论 | 对已运行范围的有限描述 | 无新实测就不报胜率/期望 |

研究路径仍然是提出假设、明确事件和执行规则、核实数据、输出统计，再评估尚未解决的偏差。不要把“看到涨停就追”或“某组一定亏损”作为文章替读者预先下好的交易结论。

## 11. 补充排查

**1. 请求5000条，是不是等于完成十年回测？**

不是。实际返回范围、停牌、上市时间和账户历史覆盖都需核实。报告真实首尾日期和有效观察数，不能由count直接写年限。

**2. 为什么不能当天开盘买入、收盘卖出作为A股默认规则？**

普通股票涉及T+1及实际交易约束，当日开收差只能先作价格区间观察。执行模型需要明确最早可卖日和失败后如何保留持仓。

**3. 止损截断后曲线更好，能说明应该采用这个阈值吗？**

不能。数学截断没有模拟成交，事后挑选阈值还可能过拟合。需要独立执行证据和样本外检验，不能由代数结果推出行动建议。

## 12. 小结

涨停事件研究的关键是定义真实历史规则、控制资金和时间，并把未知留在报告里。完整统计代码只是起点，不能替代历史限制、可成交性和独立验证，更不提供一项未经执行的长期收益结论。

## 13. 参考

- [QuantDash SDK 0.1.0不复权日线与批量入口](https://pypi.org/project/quantdash/0.1.0/)
