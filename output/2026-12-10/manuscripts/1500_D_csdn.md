# Python计算60日与120日滚动夏普：无风险利率、年化和多股票对比

**一句话回答：**先从口径一致的收盘价计算日简单收益，减去对应的日无风险收益，再在固定窗口内计算`均值÷样本标准差×√252`。滚动序列可以暴露近期风险调整收益与全样本不同的阶段；窗口不足或标准差为0时应保留NaN，而不是输出无穷大或拿过去最后一个有效值冒充当前值。

## 1. 为什么一个全样本夏普不够

假设某策略全样本夏普为1.2，这个示意数字无法说明最近半年是否已经恶化。把观察窗向前滑动，就能看到相同长度样本下的局部表现：60日较敏感，120日约半年，250日约一年。窗口越长往往越平滑，但也更慢地反映变化；短窗口的极端值则可能主要来自估计噪声。

滚动夏普不是胜率，也没有把回撤持续时间、尾部亏损或可成交性直接纳入。用单只股票收益演示时，它描述的是这个价格序列的风险调整收益，不能自动代表一套包含持仓、现金、费用和杠杆的真实交易策略。

## 2. 取得日线，先把收益口径固定下来

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY在安全环境中配置，文章代码不输出它。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=750,
                    adjust="forward", to_dataframe=True)


def daily_returns(data):
    if not {"trade_date", "close"}.issubset(data.columns):
        raise ValueError("缺少日期或收盘价")
    frame = data[["trade_date", "close"]].copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
    frame = frame.sort_values("trade_date").set_index("trade_date")
    if frame.index.hasnans or frame.index.has_duplicates:
        raise ValueError("日期缺失或重复")
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    if not np.isfinite(frame["close"]).all() or (frame["close"] <= 0).any():
        raise ValueError("收盘价必须为正且有限，不能填充后假装有效")
    return frame["close"].pct_change(fill_method=None).rename("return")

ret = daily_returns(raw)
```

前复权用于减少分红送转等公司行动造成的机械价格跳变，但具体复权算法和收益含义仍以数据定义为准，不能不经核对就称其为含税费的总回报。第一条价格没有前一个观察，收益自然是NaN。

代码检查了价格和日期，却没有从未提供的接口构造完整市场交易日历。停牌和缺日可能让相邻两条价格的间隔超过一天；此时`pct_change`得到的是跨间隔收益，不能不加判断地当成一个标准交易日收益来年化。应核对日历与持有期定义，不随意把缺失填成0。

## 3. 正确处理无风险利率和零波动窗口

```python
TRADING_DAYS = 252


def excess_daily(returns, rf=0.0):
    r = pd.to_numeric(returns, errors="raise").astype(float)
    if np.isinf(r.to_numpy()).any():
        raise ValueError("收益含无穷大")
    if isinstance(rf, pd.Series):
        if not rf.index.equals(r.index):
            raise ValueError("无风险日收益必须与收益日期完全对齐")
        risk_free = pd.to_numeric(rf, errors="raise").astype(float)
        if not np.isfinite(risk_free).all():
            raise ValueError("无风险序列存在缺失或非有限值")
    else:
        risk_free = float(rf)
        if not np.isfinite(risk_free):
            raise ValueError("无风险日收益必须为有限值")
    return r - risk_free


def rolling_sharpe(returns, window=120, rf=0.0, annual_days=252):
    if not isinstance(window, int) or window < 2 or annual_days <= 0:
        raise ValueError("window至少2，annual_days为正")
    excess = excess_daily(returns, rf)
    mean = excess.rolling(window, min_periods=window).mean()
    std = excess.rolling(window, min_periods=window).std(ddof=1)
    return np.sqrt(annual_days) * mean / std.where(std > 0)


RF_DAILY = 0.0  # 教学简化，不表示真实无风险收益为0。
series = pd.DataFrame({
    "sharpe_60": rolling_sharpe(ret, 60, RF_DAILY),
    "sharpe_120": rolling_sharpe(ret, 120, RF_DAILY),
})
print(series.tail(5).to_string())
```

120个日收益至少需要121个有效价格；请求750根可以提供历史对照，但返回长度取决于实际可用数据，不能保证每个标的都满足。窗口里有未知收益时不会悄悄缩短窗口，标准差为0时也不会把夏普称为无限好。

| 参数与定义 | 本文选择 | 注意事项 |
| --- | --- | --- |
| 日收益 | 简单收益`P_t/P_(t-1)-1` | 不与对数收益混算 |
| window | 60、120，可另看250 | 对应有效日收益观察，不是自然日 |
| rf | 日无风险简单收益 | 不能直接填年利率0.02 |
| 标准差 | `ddof=1`样本标准差 | 与使用总体标准差的软件会有差别 |
| 年化因子 | 日频`√252` | 只是约定，需满足近似统计条件 |
| 0波动或不满窗 | NaN | 输出不可定义，不伪造排名 |

如果给定年有效无风险收益2%，可以先按一致的252期几何复利约定换算为日收益；这不是对所有利率产品的通用计息法，实际国债、货基或存款的日计息和可投资性要另行确认。

```python
annual_rf = 0.02  # 假设值，不是当前利率报价。
rf_from_annual = (1 + annual_rf) ** (1 / TRADING_DAYS) - 1
sharpe_120_with_rf = rolling_sharpe(ret, 120, rf_from_annual)
print(sharpe_120_with_rf.tail(3).to_string())
```

当无风险收益固定时，减常数不改变窗口标准差，但会改变分子，尤其在低波动或低收益阶段影响可能明显。不能笼统说对横向比较影响很小。若无风险收益逐日变化，本文对超额收益本身计算标准差，必须先按日期严格对齐。

## 4. 把当前滚动值与静态值并列，而不是混为一谈

```python
def static_sharpe(returns, rf=0.0, annual_days=252):
    e = excess_daily(returns, rf).dropna()
    if len(e) < 2:
        return np.nan
    sd = e.std(ddof=1)
    return np.sqrt(annual_days) * e.mean() / sd if sd > 0 else np.nan

valid_120 = series["sharpe_120"].dropna()
current_120 = series["sharpe_120"].iloc[-1] if not series.empty else np.nan
print("最新日期:", ret.index[-1].date() if len(ret) else None)
print("当前滚动120:", current_120)
if not valid_120.empty:
    print("滚动区间最小/最大/均值:",
          valid_120.min(), valid_120.max(), valid_120.mean())
print("全部已取样本的静态夏普:", static_sharpe(ret, RF_DAILY))
```

静态值与当前120日的样本范围不同，差距可以提示阶段变化，却不能仅凭差距判定未来回报。全部滚动值的平均也不等于静态夏普，因为比例计算是非线性的，且相邻120日窗口共享119个日收益，不能把这些点当独立样本做显著性分析。

要判断“当前”必须读最后一行，不是`dropna().iloc[-1]`：如果最新窗口不可定义，后者会返回更早的有效值，制造当前仍有数值的错觉。上面只在计算历史区间摘要时去掉NaN。

## 5. 批量比较四只股票，保留失败和观察日期

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ"]
data = qd.klines.batch(codes, period="1d", count=400,
                       adjust="forward", to_dataframe=True)


def compare_latest(batch, symbols, target_date):
    cutoff = pd.Timestamp(target_date)
    rows = []
    for symbol in symbols:
        try:
            k = batch.get(symbol)
            if k is None or k.empty:
                raise ValueError("没有返回日线")
            r = daily_returns(k)
            r = r.loc[r.index <= cutoff]
            if r.empty or r.index[-1].normalize() != cutoff.normalize():
                raise ValueError("目标收盘日没有观察，不能用陈旧值排名")
            value = rolling_sharpe(r, 120).iloc[-1]
            rows.append({"symbol": symbol, "date": str(r.index[-1].date()),
                         "sharpe_120": float(value) if pd.notna(value) else None,
                         "status": "可计算" if pd.notna(value) else "窗口不足或零波动"})
        except (ValueError, TypeError, KeyError) as exc:
            rows.append({"symbol": symbol, "date": None,
                         "sharpe_120": None, "status": str(exc)})
    return pd.DataFrame(rows)

# 仅示范如何显式指定已收盘日，不代表已经查询该日行情。
comparison = compare_latest(data, codes, "2026-12-09")
print(comparison.to_string(index=False))
```

即使每只都取400根，还要确认相同截止日、频率、价格和利率口径。这里不把个股各自最后可用日混排，也不把缺记录的股票静默删除。若目标日不在最近400根范围，应调整取数方案；本段没有执行联网请求或产生真实排名。

## 6. 年化、风险和样本限制

年化的直观推导是：在日收益独立同分布、均值与方差稳定等近似条件下，T期超额收益均值按T放大，标准差按`√T`放大，所以比值乘`√T`。不是“均值和标准差都按平方根放大”。收益自相关、波动聚集和非等间隔观察会破坏这一简化。

日频常用252，周频常用52，月频常用12；换频率时收益序列、无风险收益和窗口长度都要同步改，不能只替换根号里的数。年化夏普还是估计量，短窗口的高值尤其不能等同长期可持续表现。

夏普惩罚上下两个方向的波动。若问题只关心下行，可以另外看滚动索提诺；若关注路径与最大回撤，可看回撤及卡玛比率，它们不能与夏普互相替代。真实策略还应计入成本、仓位限制和样本外表现，避免围绕过去某段高夏普反复调参。

## 7. 常见问题（FAQ）

**Q：1. 滚动夏普与静态夏普会差很多吗？**

**A：** 可能明显不同，也可能接近，要由实际样本判断。静态看整体，滚动看固定窗口的局部；它们覆盖的区间不同，不能预设一定出现近期恶化。

**Q：2. 选60日还是120日窗口？**

**A：** 60日适合较快观察但噪声更多，120日或250日可提供较长期参照。建议并列看多个窗口及收益和回撤，不因为一条曲线高就认定策略有效。

**Q：3. 为什么公式里出现平方根252？**

**A：** 它来自均值随期数线性放大、标准差随期数平方根放大的近似年化关系。只有等频且依赖结构等假设大致成立时才适用，252本身也是交易年长度约定。

**Q：4. 批量计算需要什么套餐？**

**A：** 查询长度、标的数和批量权限以当前QuantDash账号及服务说明为准。先核对单标的数据与字段，再确认批量范围；本文不承诺免费额度或固定付费门槛。

## 8. 小结

滚动夏普提供的是一个随窗口变化的风险调整收益估计。先统一收益、无风险利率和日期，再正确处理预热、零标准差和年化假设，最后把它同收益、回撤及其他风险指标结合，才适合用于观察阶段变化，而不是只保留一个漂亮数字。

## 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
