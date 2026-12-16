# 换数据源后的MA20验收：先各算窗口，再按交易日对齐

**一句话回答：** 两侧都先按各自真实日线计算20个观测的均值，再对齐共同日期比较；如果先取日期交集再算，会把缺日证据删掉，可能掩盖迁移后指标口径已经改变。

## 1. 最后收盘相同不代表MA20相同

20日均线依赖窗口中的20个有效观测。来源少一天、日期重复、排序倒序或包含未完成K线，即使最后一个收盘完全相同，窗口成员仍可能不同。只比较最终选股布尔值也不够：两条均线可以不同，但都暂时低于现价，差异在下一次接近阈值时才显现。

固定证券、起止日期、复权和字段以后，应先验证日期和数值，再比较原始OHLC及指标。本文讨论的兼容适配器只支持已结束A股不复权日线；不能把这个验收直接当作复权、分钟或成交量一致性的证明。

## 2. 建立比较前的最小合同

| 检查项 | 通过条件 | 失败时应保留什么 |
| --- | --- | --- |
| 日期 | 可解析、无缺失、无重复 | 具体失败类型或日期摘要 |
| OHLC | 有限正数且字段完整 | 不合格列，不能填零 |
| 价格调整 | 两侧相同 | 口径名称与锚点说明 |
| 日线范围 | 只用已结束交易日 | 请求区间、最后有效日期 |
| 窗口 | 各侧先形成20个观测 | 有效MA点数，不足不称为一致 |

同一个`rolling(20)`是否表示20个交易日，还取决于日期完整性。若来源漏了一个本应存在的交易日，滚动20行实际上跨越了更长时间，应用需要先报告缺日，而不是把算法输出继续称作完全相同的窗口。

## 3. 用一个合成反例看出交集陷阱

下例只创建本地表，不代表真实股票行情。两侧共同日期的OHLC完全相同，但第二张表删掉了第10个观测。到最后一个日期，第一侧最近20个收盘是2到21，均值11.5；第二侧只有20个观测，均值11.05。这个差异来自窗口成员，而不是供应商价格不同。

```python
import pandas as pd
from quantdash_akshare.compare import compare_daily

calendar = pd.bdate_range("2026-07-01", periods=21)
price = pd.Series(range(1, 22), dtype="float64")
left = pd.DataFrame({
    "日期": calendar, "开盘": price, "收盘": price,
    "最高": price + 0.1, "最低": price - 0.1,
})
right = left.drop(index=9).reset_index(drop=True)
result = compare_daily(left, right, ohlc_tolerance=0.0050001)
print(result)

left_ma = left.set_index("日期")["收盘"].rolling(20).mean()
right_ma = right.set_index("日期")["收盘"].rolling(20).mean()
last_day = calendar[-1]
print("合成最后MA20", left_ma.loc[last_day], right_ma.loc[last_day])
assert abs(left_ma.loc[last_day] - 11.5) < 1e-12
assert abs(right_ma.loc[last_day] - 11.05) < 1e-12
assert result.only_adapter == 1 and result.compared_ma20 == 1
```

`pd.bdate_range`只构造工作日，不是实际交易所日历，所以该例仅验证比较算法。真实检查需要证券相应交易日与停牌规则。固定版本`compare_daily`按两侧各自完整序列先滚动，再对齐有效均线，正是为了不让共同日期集合掩盖缺失。

如果先把两张表都裁成20个共同日期，两侧就会在同一组价格上得到相同均值。那不是证明两来源都完整，而是验证程序主动删除了原来不同的窗口证据。

## 4. 把OHLC差异与均线差异分别输出

固定版本比较函数会报告共同日期、单侧日期、OHLC最大差、MA20最大差、首个超过OHLC容差的日期和有效MA比较点数。不同指标的含义不能互相替代。尤其是没有有效MA点时，输出中的差值零不能理解为“均线验证通过”，必须同时看`compared_ma20`。

可以在应用层增加均线差异列表，明确采用的容差。下面只处理已经规范化并以日期为索引的收盘序列：

```python
import pandas as pd


def compare_ma_series(left_close, right_close, tolerance=1e-8):
    if tolerance < 0:
        raise ValueError("容差不能为负")
    a = left_close.sort_index().rolling(20).mean()
    b = right_close.sort_index().rolling(20).mean()
    compared = pd.concat([a.rename("left_ma20"), b.rename("right_ma20")], axis=1).dropna()
    if compared.empty:
        return {"status": "insufficient_overlap", "points": 0, "first_difference": None}
    compared["absolute_difference"] = (compared["left_ma20"] - compared["right_ma20"]).abs()
    bad = compared.loc[compared["absolute_difference"] > tolerance]
    return {"status": "compared", "points": len(compared),
            "max_difference": float(compared["absolute_difference"].max()),
            "first_difference": bad.index[0].isoformat() if not bad.empty else None}


print(compare_ma_series(left.set_index("日期")["收盘"], right.set_index("日期")["收盘"]))
```

`0.0050001`是固定比较函数用于OHLC的绝对价格容差，不是所有市场的标准，也不是均线可随意接受的差值。数值核对容差、报价最小单位和策略阈值属于不同概念，应分别记录，不能用一个宽阈值同时掩盖价格与窗口问题。

## 5. 真实来源对照怎么进行

在有权限的环境中分别查询同一证券、相同已结束日期范围、不复权日线，先保留查询参数与版本，再进入比较函数。适配器返回不包含量额，不能把OHLC检查扩展成成交量正确性结论。

日期交集之外的部分要保留。如果单侧缺日，先检查停牌、上市时间、来源覆盖和解析规则，再决定是否属于合法差异；不得直接把另一侧价格向前填充后继续当作真实观测。排序可以规范化，重复日期必须解决原因，不能随意保留第一条。

仓库的样本验证报告只覆盖其中列出的三个证券及指定区间。它说明该次样本的OHLC与MA20比较结果，不证明所有证券、历史深度、复权或账号权益。迁移自己的脚本时仍需重新做与实际范围对应的检查。

## 6. FAQ

**Q：1. 同一个函数算两次，为什么换源以后还会不同？**

**A：** 计算规则相同不代表输入窗口相同。缺失、重复、排序、复权与未完成K线都会改变参与计算的价格；应先核窗口成员，再追查公式。

**Q：2. 能否先取共同日期，避免缺数影响比较？**

**A：** 原始价格可以在共同日期比较，但MA20必须先在各自序列上计算，并单列缺日。先删除单侧日期会改变窗口，无法再观察真实迁移差异。

**Q：3. MA20最大差为零就算通过了吗？**

**A：** 还要有足够的有效比较点，确认日期范围和缺数。没有可比较窗口时差值零没有通过含义；少量样本一致也不能外推到整个历史或所有证券。

## 7. 小结

稳妥的顺序是固定合同、验证日期与OHLC、在各侧独立计算、对齐后输出差异。合成11.5与11.05只说明缺一个观测会改变窗口，不是任何供应商的实盘价格。把比较点数、单侧缺日和容差一起留档，均线验收才可复查。

## 8. 参考

- [固定版本compare_daily实现](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/src/quantdash_akshare/compare.py)
- [限定范围的样本验收报告](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/validation.md)
