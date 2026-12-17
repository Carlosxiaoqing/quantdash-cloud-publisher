# 回测与执行为何不同：七类偏差及现金持仓教学模板

**一句话回答：** 回测结果需要同时经过信号可得时间、费用、成交约束、历史名单与样本外检验；修正一行`shift`并不能把理想化收益自动变成可成交结果。

## 1. 收盘信号与同日收益不能互相偷看

看见年化30%、夏普2.5或回撤8%的假设情景，并不能解释后来一次实盘结果。这里不声称发生过“实盘亏12%”，也不展示新的收益实测。文章保留七类偏差的检查路径，读者应使用明确授权、日期固定的数据独立复核。

下面的前几段是同一DataFrame上的计算对照：当天收盘形成信号，再乘当天收盘到收盘收益，会将本来尚未知的信息带入持仓。信号移后一观察可以消除这种明显同周期偷看，但它仍只是收益归因模型，不等于按第二天开盘真实成交。



```python
# 用收盘价计算信号，又用同一天的收盘价假设成交
df["signal"] = (df["ma20"] > df["ma60"]).astype(int)
df["position"] = df["signal"]  # 今天信号今天就用
df["ret"] = df["close"].pct_change()
df["strategy_ret"] = df["position"] * df["ret"]
```





```python
df["position"] = df["signal"].shift(1).fillna(0)  # 今天的信号，明天才执行
```





```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get("600519.SH", period="1d", count=1000, adjust="forward", to_dataframe=True)
df = df.sort_values("trade_date").reset_index(drop=True)

df["ma20"] = df["close"].rolling(20).mean()
df["ma60"] = df["close"].rolling(60).mean()
df["signal"] = (df["ma20"] > df["ma60"]).astype(int)
df["ret"] = df["close"].pct_change().fillna(0)

# 作弊版：当天信号当天用
df["cheat_ret"] = df["signal"] * df["ret"]
cheat_equity = (1 + df["cheat_ret"]).cumprod()

# 延后一观察的归因模型，仍不是实际成交模型
df["position"] = df["signal"].shift(1).fillna(0)
df["honest_ret"] = df["position"] * df["ret"]
honest_equity = (1 + df["honest_ret"]).cumprod()

print(f"作弊版累计收益: {cheat_equity.iloc[-1] - 1:+.2%}")
print(f"延后一观察归因收益: {honest_equity.iloc[-1] - 1:+.2%}")
print(f"差距: {(cheat_equity.iloc[-1] - honest_equity.iloc[-1]) / honest_equity.iloc[-1] * 100:.1f}%")
```



比较结果只说明该数据与假设下两种计算方式不同，不能预先说收益一定减少20%–40%。完整执行还要从上一持仓状态出发，处理次日价格、现金、股数及无法成交的情况，不能把想持有的仓位直接当作已经买到。

## 2. 交易成本：费率必须有时点和方向

佣金、最低费用、卖出相关税费等规则可能随日期和账户条件变化，不能把一张旧费率表写成当前事实。以下`0.0015`保留为单边情景参数，买入、卖出都按模型设定扣减，不代表真实税率或一轮交易的统一固定价格。

费用由仓位变化触发，初始首次建仓也应计入。把绝对仓位差乘费率是简化近似，金额、整手、最低收费和现金约束仍需在更细的执行账本里处理。



```python
import pandas as pd
import numpy as np

# 接上面的代码
cost_per_trade = 0.0015  # 单边成本
df["trade"] = df["position"].diff().abs().fillna(df["position"].abs())  # 1 = 发生交易
df["cost"] = df["trade"] * cost_per_trade

df["net_ret"] = df["honest_ret"] - df["cost"]
net_equity = (1 + df["net_ret"]).cumprod()

total_trades = df["trade"].sum()
total_cost = df["cost"].sum()

print(f"总交易次数: {total_trades:.0f}")
print(f"总交易成本: {total_cost:.2%}")
print(f"扣成本前收益: {honest_equity.iloc[-1] - 1:+.2%}")
print(f"扣成本后收益: {net_equity.iloc[-1] - 1:+.2%}")
```



## 3. 盘口价差不是历史滑点证据

当前盘口可以帮助描述当下买卖报价，但不能拿今天的一档价差给数年前每次交易指定滑点。SDK的盘口结果是字典，必须用键访问；缺档、零价和交叉报价应单独报告，不能假设数组永远有五档。

下面只展示已有权限下如何查看当前价差，再保留固定0.1%滑点的压力情景。盘口数量单位不在此处推断；价差只是报价差异，不等于你的成交价或冲击成本。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "601318.SH"]

for sym in symbols:
    depth = qd.depth.get(sym)
    if not depth.get("bid_prices") or not depth.get("ask_prices"):
        print(sym, "盘口缺档"); continue
    bid1 = depth["bid_prices"][0]
    ask1 = depth["ask_prices"][0]
    mid = (bid1 + ask1) / 2
    spread_bps = (ask1 - bid1) / mid * 10000 if mid > 0 else float("nan")

    print(f"{sym}: 买一={bid1:.2f} 卖一={ask1:.2f} 价差={spread_bps:.1f}bps")
```





```python
slippage = 0.001  # 假设单边滑点 0.1%
df["net_ret_with_slippage"] = df["honest_ret"] - df["trade"] * (cost_per_trade + slippage)
slippage_equity = (1 + df["net_ret_with_slippage"]).cumprod()

print(f"加滑点后收益: {slippage_equity.iloc[-1] - 1:+.2%}")
```



## 4. 幸存者偏差：扩大今天的名单仍不是历史名单

使用今天的指数成分研究过去，会漏掉当时存在而后来被移出的股票。把它换成今天的全市场列表，同样可能漏掉退市、上市时点和历史可交易性；“全市场”三个字没有消除时间穿越。

当前快照只用于展示当前返回范围。真正的历史研究需要可靠的点时证券主表、上市退市和成分生效信息，并记录缺失覆盖。没有这些资料，应将范围限制列为未解决项，不能把策略结果叫作已经去除了幸存者偏差。



```python
from quantdash import QuantDash

qd = QuantDash()

# 当前快照只能用于当前观察；它不能证明历史点时股票池
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"当前全市场 A 股数量: {len(all_cn)}")

# 历史研究另需包含退市/上市/成分变化的点时名单，不回填当前快照
```



## 5. 涨跌停与无法成交要变成真实状态

不能对所有A股、所有年份统一使用9.5%收益阈值判涨停。板块、风险警示、制度变更、无涨跌幅限制时段与价格最小单位都会影响规则；日线大涨也不能证明你当时排不到或排得到订单。

下面要求独立核实的逐日可买、可卖标记。它们不是SDK凭日收益自动给出的事实，更不是由快照推断的历史盘口。如果缺标记，程序明确阻断，不在模型中悄悄假设全部可成交。卖出受限时也不能把持仓直接清零。



```python
import pandas as pd

def attach_execution_flags(raw_bars, verified_flags):
    raw = raw_bars.copy()
    flags = verified_flags.copy()
    for frame in (raw, flags):
        frame["trade_date"] = frame["trade_date"].astype(str)
        if frame["trade_date"].duplicated().any():
            raise ValueError("日期重复")
    out = raw.merge(flags[["trade_date", "can_buy", "can_sell"]],
                    on="trade_date", how="left", validate="one_to_one")
    if out[["can_buy", "can_sell"]].isna().any().any():
        raise ValueError("缺少逐日可成交状态，不猜涨跌停规则")
    for name in ("can_buy", "can_sell"):
        if not out[name].isin([True, False]).all():
            raise ValueError("执行标记必须为明确布尔值")
    return out
# verified_flags需来自独立核实的历史交易约束，不能由统一9.5%收益阈值生成。
```



## 6. 过拟合：训练期选参数，测试期只评一次

保留短均线5至30、步长5，长均线30至80、步长10的参数扫描，并按时间切60%训练、40%测试。不能反复查看测试结果再挑新参数，否则测试期也成为训练素材。需要记录尝试组数，不只展示最漂亮的一条。

测试指标使用过去数据作滚动预热是允许的，前提是每个信号仅依赖当时以前的观察。下面在完整时序上计算因果滚动，再按区间评分，避免测试段重新从零冷启动造成另一种不可解释差异。这里仍是理想化收益基准，不含完整成交约束。



```python
import pandas as pd
from quantdash import QuantDash

with QuantDash() as qd:
    full = qd.klines.get("600519.SH", period="1d", count=2000,
                         adjust="forward", to_dataframe=True)
full = full.sort_values("trade_date").reset_index(drop=True)
if len(full) < 200 or full["trade_date"].duplicated().any():
    raise ValueError("样本不足或日期重复")
split = int(len(full) * 0.6)

def score(frame, begin, end, short, long):
    close = pd.to_numeric(frame["close"], errors="raise")
    signal = (close.rolling(short).mean() > close.rolling(long).mean()).astype(int)
    position = signal.shift(1).fillna(0)
    returns = close.pct_change(fill_method=None).fillna(0)
    selected = (position * returns).iloc[begin:end]
    return (1 + selected).prod() - 1

trials = []
for short in range(5, 31, 5):
    for long in range(30, 81, 10):
        if short >= long:
            continue
        trials.append({"short": short, "long": long,
                       "train_return": score(full, 0, split, short, long)})
best = max(trials, key=lambda row: row["train_return"])
# 测试段只评估训练段选定的一组参数；此前数据仅用于向后滚动预热。
out_of_sample = score(full, split, len(full), best["short"], best["long"])
print("尝试参数组数:", len(trials), "训练最优:", best)
print("独立测试段收益（未含执行约束和费用）:", out_of_sample)
```



## 7. 复权版本：同日比较，保留查询时点

前复权序列可能因公司行为重新计算，保存过的研究价格不应被下一次请求静默覆盖。比较前复权与不复权时先按交易日期对齐，不能假定两个响应同一行对应同一天；相同请求数量也不证明日期相同。

不复权也不是自动正确的总回报数据：分红、拆分与持仓股数变化仍需模型处理。保存原始查询条件、复权方式、观察时间与内容指纹，才有资格解释之后的变化。



```python
import pandas as pd
from quantdash import QuantDash
with QuantDash() as qd:
    forward = qd.klines.get("600519.SH", period="1d", count=500,
                            adjust="forward", to_dataframe=True)
    unadjusted = qd.klines.get("600519.SH", period="1d", count=500,
                               adjust="none", to_dataframe=True)
for frame in (forward, unadjusted):
    frame["trade_date"] = frame["trade_date"].astype(str)
    if frame.empty or frame["trade_date"].duplicated().any():
        raise ValueError("样本为空或日期不唯一")
if set(forward["trade_date"]) != set(unadjusted["trade_date"]):
    raise ValueError("不同复权返回日期不一致")
aligned = forward[["trade_date", "close"]].merge(
    unadjusted[["trade_date", "close"]], on="trade_date", validate="one_to_one",
    suffixes=("_forward", "_none")).sort_values("trade_date")
first = aligned.iloc[0]
print(first["trade_date"], first["close_forward"], first["close_none"])
# 保存请求条件和当前数据指纹；本次差异不证明三个月前使用过什么版本。
```



## 8. 带现金与持仓账本的完整教学模板

以下整合信号延迟、次日开盘执行、买卖方向费用、情景滑点与不可成交持仓状态。信号用调整价格计算，执行用原始价格，两个日期集合必须一致；历史约束文件在运行前由研究者独立取得并核实。主函数依赖第5节的`attach_execution_flags`，把该函数一并保存即可运行。

它仍没有完整模拟分红送转、退市结算、撮合优先级、盘口深度与动态冲击。因此输出叫作“明确执行假设下的教学结果”，不叫“去作弊后的真实收益”。没有执行记录，也不提供本次年化、夏普或胜率。



```python
import math
import pandas as pd
from pathlib import Path
from quantdash import QuantDash

BUY_COST = 0.0015    # 教学情景每次买入费率，不是当前税率。
SELL_COST = 0.0015   # 教学情景每次卖出费率。
SLIPPAGE = 0.001     # 固定情景滑点，不能视为盘口实测。

def run_execution(adjusted, raw, flags, initial_cash=1_000_000):
    for frame in (adjusted, raw):
        if frame.empty or frame["trade_date"].duplicated().any():
            raise ValueError("数据为空或交易日期重复")
    a = adjusted[["trade_date", "close"]].copy()
    a["trade_date"] = a["trade_date"].astype(str)
    a = a.sort_values("trade_date")
    signal = (a["close"].rolling(20).mean() > a["close"].rolling(60).mean())
    a["desired"] = signal.shift(1).fillna(False).astype(bool)
    r = raw.copy()
    r["trade_date"] = r["trade_date"].astype(str)
    if set(a["trade_date"]) != set(r["trade_date"]):
        raise ValueError("信号与执行价格日期不一致")
    execution = attach_execution_flags(r, flags)
    data = execution.merge(a[["trade_date", "desired"]], on="trade_date",
                           validate="one_to_one").sort_values("trade_date")
    cash, shares = float(initial_cash), 0
    equity, records = [cash], []
    for row in data.itertuples(index=False):
        open_price, close = float(row.open), float(row.close)
        if not all(math.isfinite(x) and x > 0 for x in (open_price, close)):
            raise ValueError("执行价格不合要求")
        side, quantity, cost = "none", 0, 0.0
        # 当日只处理上一日已形成信号；受限时保留真实现金/持仓状态。
        if row.desired and shares == 0 and row.can_buy:
            fill = open_price * (1 + SLIPPAGE)
            quantity = int(cash / (fill * (1 + BUY_COST)) // 100) * 100
            cost = quantity * fill * BUY_COST
            cash -= quantity * fill + cost
            shares += quantity
            side = "buy" if quantity else "none"
        elif not row.desired and shares and row.can_sell:
            fill = open_price * (1 - SLIPPAGE)
            quantity = shares
            cost = quantity * fill * SELL_COST
            cash += quantity * fill - cost
            shares = 0
            side = "sell"
        mark = cash + shares * close
        equity.append(mark)
        records.append({"date": row.trade_date, "side": side, "quantity": quantity,
                        "cash": cash, "shares": shares, "fee": cost, "equity": mark})
    curve = pd.Series(equity, dtype=float)
    daily = curve.pct_change(fill_method=None).dropna()
    metrics = {"total_return": curve.iloc[-1] / initial_cash - 1,
               "max_drawdown": (curve / curve.cummax() - 1).min(),
               "sharpe_252": daily.mean() / daily.std() * math.sqrt(252)
                    if len(daily) > 1 and daily.std() > 0 else None,
               "fees": sum(item["fee"] for item in records)}
    return pd.DataFrame(records), metrics

if __name__ == "__main__":
    # 文件必须含trade_date/can_buy/can_sell，标记来源需独立核实。
    flags = pd.read_csv(Path("verified-execution-flags.csv"))
    with QuantDash() as qd:
        adjusted = qd.klines.get("600519.SH", period="1d", count=1000,
                                adjust="forward", to_dataframe=True)
        raw = qd.klines.get("600519.SH", period="1d", count=1000,
                           adjust="none", to_dataframe=True)
    ledger, metrics = run_execution(adjusted, raw, flags)
    ledger.to_csv("execution-ledger.csv", index=False)
    print("明确执行假设下的教学结果:", metrics)
```



## 9. 七类问题的复核顺序

| 偏差 | 最先检查的证据 | 修正的实际边界 |
| --- | --- | --- |
| 同周期信号偷看 | 信号可得时刻与收益区间 | shift只是第一步，执行另核 |
| 费用遗漏 | 交易方向、金额、日期和费率 | 不用统一旧税率代替账户成本 |
| 滑点忽略 | 历史报价、订单和成交条件 | 当下盘口不能回填历史 |
| 幸存者偏差 | 点时名单及上市退市 | 当前大名单仍不能替代 |
| 不可成交 | 当日可买可卖与队列约束 | 不将拒绝订单变成持仓 |
| 过拟合 | 参数尝试和时间切分记录 | 样本外也需要持续独立保留 |
| 复权变化 | 版本、公司行为、日期对齐 | 原始价也需处理权益变化 |

影响大小依策略而异，不宜先给五星排名或保证每项修正都会降低收益。若某次修正提高了表现，也不能因此跳过其余偏差。模型可信度来自假设可追溯，而不是收益越低越真实。

## 10. 补充排查

**1. 把信号shift一天，是否就可以按次日开盘收益计算？**

还不够。收盘到收盘的收益含不同持仓区间，真实次日开盘进入应维护现金、股数和成交价。应明确信号与收益区间，不能靠变量名“honest”保证正确。

**2. 历史交易约束缺失时，可以先假定全部成交吗？**

可以另做明确标注的理想化上界情景，但不能把它称作完成实盘约束验证。本文完整模板选择缺数据即停止，保留这一未完成项。

**3. 扣完费用且测试期盈利，能说明策略值得实盘吗？**

不能自动得出。还需评估样本范围、公司行为、成交模型、稳健性与风险，本篇只提供技术复核框架，不给交易指令或收益保证。

## 11. 小结

先分清信号、订单、成交和持仓，再核费用、名单、样本外与数据版本。七类偏差需要真实证据逐项解决，任何单行修正都不应被包装成实盘准确性的证明。

## 12. 参考

- [QuantDash SDK 0.1.0日线、盘口与返回结构](https://pypi.org/project/quantdash/0.1.0/)
