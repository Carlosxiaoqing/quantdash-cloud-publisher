# Python计算最大回撤与恢复期：水下段、前高谷底和未修复样本

**一句话回答：**对正净值序列计算`equity / equity.cummax() - 1`可得水下曲线，最小值是最大回撤。时间维度还要区分连续水下观察数、前高至修复、谷底至修复，以及末尾尚未修复的右删失区间；回到前高不等于严格创新高，自然日应直接用日期相减。

## 1. 回撤不是一段每天都下跌的行情

从历史峰值到谷底之间可以出现反弹，只要没有回到旧峰值，仍处于同一个回撤过程。最大回撤衡量样本内最深的峰谷比例损失，不是“连续阴线最长的一段”，也不保证覆盖投资者实际买入以来的全部亏损。

深度相同，持续时间可以很不一样。假设同为-30%，三个月修复与两年未修复有不同的资金占用体验；这些是解释指标的假设情形，不是本文的新测量结果。只给一个最小值，会隐藏尚未修复的区间和观察窗口的限制。

## 2. 用750根价格构造示例曲线

```bash
python -m pip install quantdash pandas numpy matplotlib
# API Key通过安全环境的 QUANTDASH_API_KEY提供。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
bars = qd.klines.get("600519.SH", period="1d", count=750,
                     adjust="forward", to_dataframe=True)


def price_equity(frame):
    out = frame[["trade_date", "close"]].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").set_index("trade_date")
    if out.empty or out.index.hasnans or out.index.has_duplicates:
        raise ValueError("无有效数据或日期缺失/重复")
    close = pd.to_numeric(out["close"], errors="coerce").astype(float)
    if not np.isfinite(close).all() or (close <= 0).any():
        raise ValueError("价格必须为正且有限")
    return (close / close.iloc[0]).rename("equity")

equity = price_equity(bars)
```

这是前复权价格归一化的买入持有研究曲线，不是逐笔模拟交易、现金分红、再投资、费用和税收的完整净值。复权减少公司行动的机械跳变，不能替代真实现金及股份记账。若输入的是组合，应先在别处形成口径一致、包含现金和成本的净值序列，再使用下面通用算法。

## 3. 水下曲线与最大回撤

```python
peak = equity.cummax()
drawdown = equity / peak - 1
mdd = float(drawdown.min())
mdd_date = drawdown.idxmin() if mdd < 0 else None
print("最大回撤:", f"{mdd:.2%}")
print("谷底日期:", None if mdd_date is None else str(mdd_date.date()))
```

| 名称 | 定义 | 解释边界 |
| --- | --- | --- |
| peak | 截至当前观察的历史最高净值 | 只在已取样本内，不是上市以来峰值 |
| drawdown | equity/peak−1 | 非正，0表示达到样本前高 |
| 最大回撤 | drawdown最小值 | 可能有并列谷底，本文取最先出现者 |
| 水下观察数 | 连续drawdown<0的记录数 | 未核对日历前不能冒称完整交易日数 |
| 修复 | 净值重新≥回撤前峰值 | 达到旧高即可，不要求严格高于 |

全部单调不降时最大回撤为0，没有真正的水下谷底，代码用None表示“无回撤事件”，而不是把第一天硬说成谷底。浮点数据若需要容差，应预先统一定义；本文使用严格小于0的水下判定，不把“接近前高”自动算已修复。

## 4. 连续水下长度和当前水下长度

```python
underwater = drawdown < 0
segment = (~underwater).cumsum()
spells = underwater.groupby(segment).sum()
longest_observed_underwater = int(spells.max()) if len(spells) else 0
current_underwater = int(underwater.iloc[::-1].cumprod().sum())
print("最长已观察连续水下:", longest_observed_underwater)
print("当前连续水下:", current_underwater)
```

这里最长长度可能包含样本末尾尚未修复的事件，它只说明“已经观察了这么久”，不是这次回撤最终用了多久。当前水下0表示最新观察已达到前高；并不表示在前高附近、也不保证下一天不会回撤。

连续低于前高的行数不包含前高行和修复行。前高至修复的记录步数、谷底至修复的步数又是不同量。要把这些区别直接落到事件表中，不能都叫“恢复期”再混着比较。

## 5. 提取每个回撤事件及三个关键日期

```python
def drawdown_events(nav):
    if nav.empty or not nav.index.is_monotonic_increasing or nav.index.has_duplicates:
        raise ValueError("净值需有唯一、升序日期")
    values = pd.to_numeric(nav, errors="coerce").astype(float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("此算法要求正净值，破产或负净值须另作风险处理")
    dd = values / values.cummax() - 1
    rows = []
    peak_pos = 0
    start = None
    trough_pos = None
    for i in range(1, len(values)):
        if dd.iloc[i] < 0:
            if start is None:
                start = i
                trough_pos = i
            elif dd.iloc[i] < dd.iloc[trough_pos]:
                trough_pos = i
        else:
            if start is not None:
                rows.append((peak_pos, trough_pos, i, i - start))
                start = None
                trough_pos = None
            # 同样达到旧峰值时更新到最近一次峰值，避免从更早并列峰值计时。
            peak_pos = i
    if start is not None:
        rows.append((peak_pos, trough_pos, None, len(values) - start))
    result = []
    for p, t, r, underwater_n in rows:
        last = r if r is not None else len(values) - 1
        result.append({
            "peak_date": values.index[p], "trough_date": values.index[t],
            "recover_date": values.index[r] if r is not None else pd.NaT,
            "depth": float(dd.iloc[t]), "underwater_observations": underwater_n,
            "completed": r is not None,
            "peak_to_recovery_steps": r - p if r is not None else None,
            "trough_to_recovery_steps": r - t if r is not None else None,
            "observed_peak_to_end_days": (values.index[last] - values.index[p]).days,
        })
    columns = ["peak_date", "trough_date", "recover_date", "depth",
               "underwater_observations", "completed", "peak_to_recovery_steps",
               "trough_to_recovery_steps", "observed_peak_to_end_days"]
    return dd, pd.DataFrame(result, columns=columns)

dd, events = drawdown_events(equity)
print(events.to_string(index=False))
if not events.empty:
    deepest = events.loc[events["depth"].idxmin()]
    print("最深事件:", deepest.to_dict())
    completed = events.loc[events["completed"].eq(True)]
    print("已修复事件最长峰到修复步数:",
          None if completed.empty else completed["peak_to_recovery_steps"].max())
```

算法在等于前高时结束当前事件，并把峰值位置更新到最近一次等高点。例如同一水平停留多天后才跌下去，从最近一次到达前高的记录开始计时，避免`idxmax()`默认取第一个并列峰值而把平顶等待期也混进回撤。

尚未修复的事件用NaT和completed=False保留，不把样本末日当作恢复日期。对已完成事件可报告峰至修复、谷底至修复；对未完成事件只能报告截至样本末尾的已观察时长，比较恢复速度时应考虑右删失，不能把它当成已经结束的短事件。

自然日数直接用实际日期相减。乘“约1.4”无法精确处理长假、停牌和样本区间，不能用来声称真实恢复日历天数。只有核对了交易日完整性，记录步数才适合标为市场交易日数。

## 6. 水下图与样本边界

```python
import matplotlib.pyplot as plt

ax = dd.mul(100).plot(figsize=(10, 3), color="steelblue")
ax.axhline(0, color="black", linewidth=0.8)
ax.set_ylabel("Drawdown (%)")
ax.set_title("Underwater curve")
plt.tight_layout()
plt.savefig("underwater.png", dpi=150)
plt.close()
```

图形帮助同时观察深度与持续时间，但没有产生新的风险度量。本文未执行取数、事件统计或绘图，也没有展示虚构的最大回撤与恢复日期。请求750根只是一个示例范围，跨股票或策略比较时要固定观察区间、采样频率和净值口径。

如果回撤开始在样本之前，窗口内的cummax看不到更早高点，得到的损失和水下时间会被截短。对组合使用相同公式也一样，需要先明确净值从何时开始，是否含费用、现金与分红，而不是把个股价格接口直接称为组合净值服务。

## 7. 常见问题（FAQ）

**Q：1. 最大回撤和波动率有什么不同？**

**A：** 波动率衡量收益分散程度，最大回撤衡量样本内峰到谷的最大相对损失。回撤过程可以夹杂上涨，两个指标不是同一个“连续下跌”统计，应结合理解。

**Q：2. 为什么要同时报告恢复时间？**

**A：** 同样深度可能对应截然不同的资金占用期。需要说明是前高到修复、谷底到修复，还是尚未修复的已观察时间，不能把未结束事件当完整恢复期。

**Q：3. 水下曲线到底画什么？**

**A：** 就是净值除以截至当时历史峰值再减1的序列。0表示达到前高，低于0表示尚未修复；图中深而长的区间提示需要同时关注损失与持续时间。

**Q：4. 分析历史回撤是否需要付费？**

**A：** 行情长度、标的和批量范围以当前QuantDash账号及官方说明为准。组合净值还需要自己正确记账，不能从某个历史套餐描述推断任意组合分析已经具备。

## 8. 小结

先用一致正净值构造水下曲线，再把回撤事件拆成前高、谷底和修复三点；同时报告当前水下与未完成事件。把记录步数、日历时间和删失状态区分清楚，才能让“跌了多少、等了多久”成为可复核的风险描述。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
