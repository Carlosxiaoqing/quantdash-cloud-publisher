# 拆分前后成交量怎样比较：保留原字段，用事件边界分段

**一句话回答：** 价格复权和成交数量口径是两件事，因子能提示价格序列的变化边界，却不能直接证明成交量应乘哪一个倍数。

## 1. 为什么“价格连续”仍会看到放量断点

假设一股拆成两股，拆分前价格100、成交100股，拆分后价格50、成交200股。两天价格乘数量都为一万元，原始股数却翻倍。若把历史价格调到连续口径，再把原始成交量放进同一个放量指标，就可能把制度性的数量变化误读为交易热度变化。这只是人工情景，不对应某只股票的真实拆分记录。

更复杂的是，行情中的volume未必就是本例的“股”：它可能具有市场和产品相关的单位。不能从数值大小或价格是否连续倒推单位，更不能把一个市场的惯例传播到全部代码。

## 2. 数据层先保留原字段和标签

取日线时明确 `adjust`，保留 `volume` 原值、代码、时间、周期、请求调整标签和拉取信息。QuantDash客户端有 `klines.ex_factors` 返回 `timestamp` 与 `ex_factor`，可用来检查价格因子变化；该结构并不是现金分红明细，也未提供能直接证明成交数量单位的字段。缺少数量处理依据时，选择按事件前后分段，而不是自创“复权量”。

| 数据对象 | 能用于什么 | 不能直接推断什么 |
| --- | --- | --- |
| 原始volume | 在已知单位内比较数量 | 不能只因调价就认为同比例调量 |
| adjust标签 | 说明请求价格口径 | 不证明volume受到了同样变换 |
| ex_factor序列 | 标记因子变化和待核查边界 | 不等于拆股比例或现金分红金额明细 |
| 当地交易日 | 对齐研究窗口 | 不替代市场事件和单位资料 |

## 3. 用人工样本揭示错误比较

下面把拆分前价格乘0.5以示意价格连续，成交量却始终保留原样。分段内比值不跨边界计算，因此事件第一日返回空值，避免把两种数量基准硬接起来。代码还给出因子变化检测器，第一条因子只作为观测基线，不能当作发生事件的证据。

```python
import pandas as pd

# 人工2:1拆分情景；日期、价格、数量都只是教学样本。
daily = pd.DataFrame({"trade_date": ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"],
                      "close": [100.0, 102.0, 51.0, 52.0],
                      "volume": [100, 100, 200, 200],
                      "segment": ["before", "before", "after", "after"]})
daily["adjust"] = "none"
daily["volume_unit"] = "synthetic_shares"
daily["continuous_price_demo"] = daily["close"] * [0.5, 0.5, 1.0, 1.0]
daily["within_segment_volume_ratio"] = daily.groupby("segment")["volume"].transform(
    lambda x: x / x.shift(1))
assert daily.loc[2, "volume"] / daily.loc[1, "volume"] == 2
assert daily.loc[2, "continuous_price_demo"] == daily.loc[1, "continuous_price_demo"]
assert pd.isna(daily.loc[2, "within_segment_volume_ratio"])
print(daily)

def factor_change_dates(factors):
    f = factors.copy().sort_values("timestamp")
    if f["timestamp"].duplicated().any():
        raise ValueError("因子时间重复")
    f["ex_factor"] = pd.to_numeric(f["ex_factor"], errors="raise")
    if f["ex_factor"].isna().any() or (f["ex_factor"] <= 0).any():
        raise ValueError("因子缺失或非正")
    # 第一个已见因子是基线，不当作刚发生事件。
    changed = f["ex_factor"].ne(f["ex_factor"].shift()) & f["ex_factor"].shift().notna()
    return f.loc[changed, ["timestamp", "ex_factor"]]

```

这组断言说明：连续价格与原始数量突变完全可以同时出现。它没有建立任何真实股票的拆分比例，也没有给出通用换算公式。如果拿不到事件或数量单位资料，最多把跨边界比较标为待核，不应为了让曲线好看而悄悄填入调整量。

## 4. 真实接口如何接线

以下是有相应数据权限时的读者自测入口。代码不把获取因子等同于获得交易事件档案，也不自动将因子倍数应用到volume。对固定历史窗口，应补充毫秒起止并核对返回覆盖；因子变化需要窗口前的基线，只有窗口内第一条记录可能不足以判断首次变化。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    prices = qd.klines.get("600000.SH", period="1d", count=100,
                            adjust="none", to_dataframe=True)
    factors = qd.klines.ex_factors(["600000.SH"], to_dataframe=True)
# prices保留volume原列；factors使用timestamp/ex_factor，不能据此认定现金分红金额。
# 事件窗口与价格窗口需进一步核对，特别是窗口前一个有效因子。

```

如果日线与因子以不同时间锚点表示同一交易日，先按对应市场时区解释时间，再形成经过核对的事件标记，不要靠数组行号拼接。缺因子的日期不能默认因子为1，空结果也不能解释为窗口内绝无事件。

## 5. 研究中保守的两种做法

数量口径未核实，可以先在明确边界两侧分别计算均量或放量比例，要求每段有足够预热样本；另一种是只比较单位、市场和事件状态一致的样本。两者都会减少可用区间，但保留了比较含义。若后来获得完整可靠的数量调整规则，再作为一个新的派生字段计算，并登记来源、规则版本和适用范围，不覆盖原volume。

窗口内停牌、零成交和数据缺失仍要分开。零不是缺，缺也不应填零。跨事件的分段处理只解决口径连续性，并不自动处理所有成交异常，更不说明放量会带来何种价格方向。

因子变化不代表成交数量已按同一规则调整，未知单位时本例仅适用于明确分段内的比较。

## 6. FAQ

**Q：1. 前复权价连续，是不是意味着成交量也已经调整？**

**A：** 不能据此判断。请求中的价格调整标签与数量字段处理需要分别核实，未知时保留原值并标记限制。

**Q：2. 因子翻倍就一定是一拆二吗？**

**A：** 不一定。因子反映价格调整关系，其变化可能涉及不同事件组合，不能替代真实事件说明或数量单位资料。

**Q：3. 没有可信事件记录还能研究放量吗？**

**A：** 可以缩小到口径明确的同类样本，或把疑似边界分开计算并披露排除规则，不能把未知当作无事件。

## 7. 小结

先保存原数量，再说明价格调整和事件边界。宁可少比较一段无法解释的数据，也不要用一个价格因子制造看似精确的数量口径。

## 8. 参考

- [QuantDash SDK 0.1.0日线及因子接口](https://pypi.org/project/quantdash/0.1.0/)
