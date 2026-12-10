# 最大回撤相同，为什么持有体验不同？Python拆解水下时间与修复过程

**一句话回答：**最大回撤只描述峰值到谷底最深跌了多少，还应观察低于前高持续了几条记录、从谷底到修复用了多久，以及到样本末尾是否仍未修复。用`净值/截至当时最高净值−1`构造水下曲线后，可以把这些时间分别统计；“回到前高”和“严格创新高”也应分开。

## 1. 一个百分数不包含完整的等待过程

假设两段投资经历都曾回撤20%，一段一个月修复，另一段三年还没回到前高，单看最大回撤会把两者放在同一行。这些是假设情景，目的是说明持续时间有独立信息，并非本文实测。

回撤期间也可以多次反弹。只要仍低于旧高，就处于水下；因此它不是“最长连续下跌天数”的另一种叫法。更重要的是，尚未恢复的事件没有最终恢复时长，不能为了填满表格而把观察结束日当成回本日。

## 2. 先准备一条可以解释的曲线

```bash
python -m pip install quantdash pandas numpy matplotlib
# QUANTDASH_API_KEY通过安全配置传入，不写入文章或输出。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=750,
                    adjust="forward", to_dataframe=True)


def normalized_path(bars):
    frame = bars[["trade_date", "close"]].copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
    frame = frame.sort_values("trade_date").set_index("trade_date")
    if frame.empty or frame.index.hasnans or frame.index.has_duplicates:
        raise ValueError("日期或样本不合格")
    close = pd.to_numeric(frame["close"], errors="coerce").astype(float)
    if not np.isfinite(close).all() or close.le(0).any():
        raise ValueError("需有限正价格，不填补缺失价格")
    return (close / close.iloc[0]).rename("equity")

nav = normalized_path(raw)
```

前复权价格归一化方便研究一条连续价格路径，却不能自动代表现金分红再投、费用与税收逐项处理后的账户净值。真正的策略或组合净值应先在自己的持仓与现金台账中建立，再输入算法。使用前复权只是价格口径选择，不是“真实投资回报”认证。

750根也不是必然覆盖完整三年。停牌、上市时间和缺数据会改变行数；如果只看到一部分历史，样本开始之前的峰值和已经经历的水下时间无法从这里恢复出来。

## 3. 深度、观察数与日历时间各有定义

```python
running_high = nav.cummax()
underwater_curve = nav / running_high - 1
max_drawdown = float(underwater_curve.min())
trough_date = underwater_curve.idxmin() if max_drawdown < 0 else None
below = underwater_curve.lt(0)
groups = (~below).cumsum()
lengths = below.groupby(groups).sum()
longest_observed = int(lengths.max()) if len(lengths) else 0
current_observed = int(below.iloc[::-1].cumprod().sum())
print({"max_drawdown": max_drawdown, "trough_date": trough_date,
       "longest_observed_underwater": longest_observed,
       "current_underwater": current_observed})
```

| 想了解什么 | 需要报告的量 | 不能混用的口径 |
| --- | --- | --- |
| 最深跌幅 | 水下曲线最小值 | 不是最差单日收益 |
| 连续在前高以下多久 | 连续负回撤观察数 | 不含峰值与修复端点 |
| 完整等待多久 | 前高到修复的步数/日历日 | 不等同谷底到修复 |
| 从最低点恢复多久 | 谷底到修复的步数 | 不包含之前的下跌阶段 |
| 当前还在等多久 | 未完成事件已观察长度 | 不是最终恢复期 |

最新水下长度0意味着这次观察达到旧峰值，不是“差不多接近前高”。本文把达到或超过旧峰值定义为修复；若要研究严格创新高，等号不能再作结束条件，结果会有所变化。

## 4. 用事件表把前高、谷底和修复对应起来

```python
def episodes(series):
    if series.empty or not series.index.is_monotonic_increasing or series.index.has_duplicates:
        raise ValueError("输入需升序且日期唯一")
    value = pd.to_numeric(series, errors="coerce").astype(float)
    if not np.isfinite(value).all() or value.le(0).any():
        raise ValueError("只对正净值使用比例回撤；零或负净值另行处理")
    dd = value / value.cummax() - 1
    peak_index = 0
    first_underwater = None
    lowest_index = None
    raw_episodes = []
    for i in range(1, len(value)):
        if dd.iloc[i] < 0:
            if first_underwater is None:
                first_underwater, lowest_index = i, i
            elif dd.iloc[i] < dd.iloc[lowest_index]:
                lowest_index = i
        else:
            if first_underwater is not None:
                raw_episodes.append((peak_index, lowest_index, i, i - first_underwater))
                first_underwater, lowest_index = None, None
            peak_index = i
    if first_underwater is not None:
        raw_episodes.append((peak_index, lowest_index, None, len(value) - first_underwater))
    records = []
    for p, t, recovery, n in raw_episodes:
        end = recovery if recovery is not None else len(value) - 1
        records.append({
            "peak": value.index[p], "trough": value.index[t],
            "recovery": value.index[recovery] if recovery is not None else pd.NaT,
            "depth": float(dd.iloc[t]), "underwater_count": n,
            "is_completed": recovery is not None,
            "peak_to_recovery_steps": recovery - p if recovery is not None else None,
            "trough_to_recovery_steps": recovery - t if recovery is not None else None,
            "observed_calendar_days": (value.index[end] - value.index[p]).days,
        })
    cols = ["peak", "trough", "recovery", "depth", "underwater_count", "is_completed",
            "peak_to_recovery_steps", "trough_to_recovery_steps", "observed_calendar_days"]
    return dd, pd.DataFrame(records, columns=cols)

curve, table = episodes(nav)
print(table.to_string(index=False))
if not table.empty:
    deepest = table.loc[table["depth"].idxmin()]
    print("最大深度事件:", deepest.to_dict())
    done = table.loc[table["is_completed"].eq(True)]
    print("完成事件中最长等待步数:",
          None if done.empty else done["peak_to_recovery_steps"].max())
```

这个扫描过程每次回到前高就更新最近峰值位置。若前高水平连续出现几次，从最后一次到达该水平算起，避免使用`idxmax()`的第一个并列高点把平顶期也算入等待。谷底并列时保留最早一次最深观察，这一约定也应固定。

没有任何负回撤时，事件表为空；没有已完成事件时，最长完成恢复期为None，不把它写成0天。未修复事件保留NaT和is_completed=False，这叫右删失：真实持续时间可能更长，目前只能报告已经观察到的下限。

日历天数应从两个真实日期直接相减。把交易观察数乘约1.4只是粗略换算，长假和停牌会让它失真。记录步数只有在核对完整交易日历之后，才能准确称作市场交易日数。

## 5. 水下图怎么读

```python
import matplotlib.pyplot as plt

fig, ax = plt.subplots(figsize=(10, 3))
ax.plot(curve.index, curve * 100, color="steelblue")
ax.axhline(0, color="black", linewidth=0.8)
ax.set_title("Underwater path")
ax.set_ylabel("Drawdown (%)")
fig.tight_layout()
fig.savefig("underwater.png", dpi=150)
plt.close(fig)
```

曲线低谷越深，代表峰谷损失比例越大；低于0持续越久，代表等待越长。图本身不能告诉你未来多久修复，也不能替代风险来源分析。本文没有执行行情、统计或绘图，因此没有新的净值曲线、最大回撤数字或修复日期可以展示。

比较两个策略时，起止区间、采样频率与现金分红口径都要一致。用一个策略的完整十年与另一只股票最近750根比较，不是在比较同一个风险条件；窗口截掉更早高点还可能低估已发生的回撤和等待时间。

## 6. 常见问题（FAQ）

**Q：1. 波动率与最大回撤哪个更能说明风险？**

**A：** 两者描述不同侧面。波动率看收益的分散，回撤看已观察路径中峰谷损失；有反弹的回撤区间也可能很长，不能把它等同持续下跌或用其中一个完全代替另一个。

**Q：2. 恢复期到底从哪里开始算？**

**A：** 可以从前高算总等待，也可以从谷底算修复阶段，但必须标明。当前仍水下时，只能报告截至样本末尾的已观察时长，不能称作完整恢复期。

**Q：3. 水下曲线为什么不高于0？**

**A：** 分母是截至当时的最大净值，当前净值不会大于这个最大值，所以比例减1不为正。0表示达到旧高，负值表示尚未恢复到对应前高。

**Q：4. 获取数据需要哪种权限？**

**A：** 当前QuantDash账号能读取的标的、历史范围与批量额度，应以官方说明及实际响应确认。没有固定免费数量或套餐门槛可从本教程直接推断。

## 7. 小结

回撤深度回答“跌过多深”，事件表回答“这次从哪里开始、何时最深、是否已经修复”。把未完成事件保留下来、把记录与日历时间分开，比用一个模糊的“恢复天数”更能支持实际风险讨论。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
