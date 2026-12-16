# 两个数据源收盘价一样，为什么20日均线仍然对不上？

**一句话回答：** 均线比较的是一段窗口，不是最后一个价格；若两侧少了不同日期，先删掉不共同的日子再计算，反而会把最需要发现的迁移问题隐藏起来。

## 1. 不要急着归因于公式或供应商

迁移取数入口时，一个常见检查是看最后收盘是否相同，再看选股结果有没有变化。这两个检查有用，但都不足以确认20日均线输入一致。均线取决于20个观测的成员、价格口径与当时可知范围，最后一行相同并不约束前面的19行。

即使两个来源共同日期的每一个价格都相同，其中一侧如果缺了一天，最近20行就会多包含更早的一天。此时算法仍然正确执行`rolling(20)`，但它处理的时间范围已经不同。这正是输入合同变化比代码变化更隐蔽的地方。

## 2. 一个不需要真实行情的反例

用连续21个合成价格1到21作为第一侧序列，第二侧删除价格为10的那一天。两者最后收盘都是21，共同日期的OHLC也完全一致；第一侧最后20个价格均值为11.5，第二侧的20个价格均值为11.05。

| 检查结果 | 第一侧 | 第二侧 |
| --- | --- | --- |
| 最后收盘 | 21 | 21 |
| 全部观测数 | 21 | 20 |
| 最近20个观测 | 不含最早价格1 | 含价格1、缺价格10 |
| 最后MA20 | 11.5 | 11.05 |

这不是价格纠错，也不是实盘数值，只是窗口成员不同的算术结果。下面给出完整的本地构造和对齐比较；工作日序列同样仅用于示例，不冒充实际证券交易日历。

```python
import pandas as pd

calendar = pd.bdate_range("2026-07-01", periods=21)
a = pd.Series(range(1, 22), index=calendar, dtype="float64", name="close")
b = a.drop(calendar[9])
ma_a = a.sort_index().rolling(20).mean()
ma_b = b.sort_index().rolling(20).mean()
comparison = pd.concat([ma_a.rename("a"), ma_b.rename("b")], axis=1).dropna()
comparison["difference"] = (comparison["a"] - comparison["b"]).abs()
print("共同价格完全一致:", a.loc[b.index].equals(b))
print("第一侧单独拥有的日期:", list(a.index.difference(b.index).date))
print(comparison)
assert len(comparison) == 1
assert abs(comparison.iloc[-1]["difference"] - 0.45) < 1e-12
```

如果先对a、b做交集，再各自求20日均线，两边都只剩同样20个价格，于是结果会“恢复一致”。但这个处理相当于修改了第一侧的窗口，证明的已经不是迁移前后的输入等价。

## 3. 该怎样安排真正的验收顺序

先固定同一标的、日期区间、复权和已完成数据范围。检查日期是否重复、是否有空值、价格是否有效，分别排序。再保存单侧日期差异，在各自有效序列上算滚动指标，最后按共同日期比较指标。

把缺失日期单列并不意味着它一定是供应商错误。停牌、上市时间、请求边界、账号覆盖和日历处理都可能解释差异。关键是先保留证据，不让“为了比较方便”破坏本来要检查的事实。

固定版本QuantDash适配器的`compare_daily`采用先各自滚动再对齐的方式，并报告共同日期、单侧日期、OHLC及MA20最大差和有效MA点数。其输入是日期与OHLC，不支持借此验证成交量、分钟或复权。

## 4. 小样本一致究竟能说明什么

项目里的日线验证报告列出三个证券在指定不复权历史区间的对照。这样的报告能说明对应样本、版本和配置的结果，不能替你的账户验证全部证券，也不能顺带证明分钟历史、复权模式或成交量单位。

同样，“最大MA差为零”要连同有效点数一起阅读。如果两侧都不足20个观测，没有可比较的均线，那么零差值并没有实际通过含义。报告应明确“未形成有效窗口”，而不是将其涂成绿色。

可以用一个小函数强制检查比较资格，让不足窗口和有效一致得到不同状态：

```python
import pandas as pd


def inspect_ma_equivalence(left, right, tolerance=1e-8):
    if tolerance < 0:
        raise ValueError("容差不能为负")
    for name, series in [("left", left), ("right", right)]:
        if series.index.has_duplicates or series.index.hasnans:
            raise ValueError(name + " 日期无效")
        numeric = pd.to_numeric(series, errors="raise")
        if numeric.isna().any() or numeric.le(0).any() or numeric.isin(
            [float("inf"), -float("inf")]).any():
            raise ValueError(name + " 价格无效")
    x = pd.to_numeric(left, errors="raise").sort_index().rolling(20).mean()
    y = pd.to_numeric(right, errors="raise").sort_index().rolling(20).mean()
    paired = pd.concat([x.rename("x"), y.rename("y")], axis=1).dropna()
    missing = {"only_left": len(left.index.difference(right.index)),
               "only_right": len(right.index.difference(left.index))}
    if paired.empty:
        return {"status": "no_valid_ma_window", "points": 0, **missing}
    difference = (paired["x"] - paired["y"]).abs()
    bad = difference[difference > tolerance]
    return {"status": "difference" if not bad.empty else "within_tolerance",
            "points": len(paired), "maximum_difference": float(difference.max()),
            "first_difference": bad.index[0].isoformat() if not bad.empty else None,
            **missing}


print(inspect_ma_equivalence(a, b))
```

这个应用函数只接受已经以日期为索引的收盘序列，它没有读取真实行情。更完整的输入检查还需要OHLC关系、交易时点和对齐范围，不应把示例函数当作所有策略的通用认证。

## 5. 容差、策略阈值与观察范围要分开

价格有最小报价单位，计算有浮点误差，均线又可能参与策略阈值判断。三者不是同一个容差。固定比较代码的OHLC绝对容差，不应自动变成MA20或所有市场的标准。

如果策略刚好处于临界位置，小差异就可能改变条件；如果离阈值很远，最终选择可能没变，但仍应解释输入差异。验收的目的不是寻找一个足够大的容差让报告全部通过，而是说明哪些差异被接受、依据是什么以及影响范围。

## 6. FAQ

**Q：1. 为什么不把缺日价格向前填充，再统一计算？**

**A：** 向前填充会创造新的观测。除非策略本来就明确使用这种日历与填充规则，否则会改变研究口径。更合适的第一步是解释缺失原因并保留原始日期差异。

**Q：2. 两侧筛选出来的股票一样，还需要继续核对吗？**

**A：** 需要。同一个布尔结果可以由不同输入得出；靠近阈值、窗口变化或扩大样本后差异可能显现。应把数据层与策略结果层分开验收。

**Q：3. 三个样本的报告能用于全市场迁移吗？**

**A：** 可以帮助理解比较方法，不能替代自己的全范围检查。证券、区间、库版本、复权和账号权限都限定了结果，未知范围应保持未验证。

## 7. 小结

均线对不上时，先看参与计算的是哪20个观测。独立计算、保留缺日、对齐指标，再一起阅读容差和有效点数，能避免让“为了比较而删数据”制造虚假的一致性。本文的11.5与11.05只属于合成反例，不是新的行情实测。

## 8. 参考

- [独立窗口比较实现](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/src/quantdash_akshare/compare.py)
- [样本验证与未验证范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/validation.md)
