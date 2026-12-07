# 用 pandas 计算 VR 指标：平盘日折半、预热与零分母处理

**一句话回答：** VR 把一个窗口内上涨日成交量加上半数平盘量，与下跌日成交量加上半数平盘量相比，再乘以 100。用 QuantDash 取得统一前复权日线后，pandas 可以完成计算；首行没有昨收、缺失成交量和分母为零时应保留无效状态，经验阈值只能作为观察条件。

## 1. VR 观察的是涨跌日之间的量能分配

只看收盘走势，会忽略成交量分别出现在上涨日还是下跌日。VR 将这些日子的量分组，在窗口内比较相对强弱，从而提供一种不同于单纯价格变化的观察角度。

但“上涨日量较大”不能直接证明某类资金正在吸筹，“下跌日量较大”也不能直接证明某些参与者正在出货。指标描述的是价格方向与成交量的统计关系，没有识别交易者身份和意图。

还应区分 VR、OBV 与量比：OBV 按方向累计成交量，量比比较当前量与参考均量，VR 比较窗口内涨跌日量的分配。它们的输入与尺度不同，不能因为都包含成交量就互相替换。

## 2. 获取价格与成交量，先保证日期有序

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

示例沿用 `600519.SH`、250 根日线和前复权 `forward`，排序后再比较收盘变化：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
df = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)
```

方向来自相邻交易日的收盘差，因此价格口径必须统一。混入不一致的复权价，可能把公司行为造成的变化误分到涨跌一侧；复现时还应保存实际数据快照，而不只保存参数。

成交量也要来自同一字段口径。对单只证券，如果整个窗口都按同一单位乘上相同系数，VR 比值会抵消这个系数；若混入不同市场、不同定义的量，不能据此认为仍可比较。

## 3. 写出包含平盘量的完整公式

令窗口为 `n`，上涨日总量为 U，下跌日总量为 D，平盘日总量为 F，则：

`VR = (U + 0.5 × F) / (D + 0.5 × F) × 100`。

平盘量同时折半加入两侧，不能只保留涨跌日。第一根价格没有前一根收盘，方向未知，不应把它当成平盘，也不应当成一条已经有效分类的零成交记录。

```python
def vr(frame: pd.DataFrame, n: int = 26) -> pd.Series:
    if type(n) is not int or n < 1:
        raise ValueError("n 必须为正整数")
    change = frame["close"].diff()
    volume = frame["volume"]
    valid = change.notna() & volume.notna()
    if (volume.dropna() < 0).any():
        raise ValueError("成交量存在负值，应先核对数据")

    up_volume = volume.where(change > 0, 0.0).where(valid)
    down_volume = volume.where(change < 0, 0.0).where(valid)
    flat_volume = volume.where(change == 0, 0.0).where(valid)
    flat_sum = flat_volume.rolling(n, min_periods=n).sum()
    up = up_volume.rolling(n, min_periods=n).sum() + 0.5 * flat_sum
    down = down_volume.rolling(n, min_periods=n).sum() + 0.5 * flat_sum
    return up.div(down.where(down.ne(0))) * 100

df["VR"] = vr(df, n=26)
print(df[["trade_date", "close", "VR"]].tail(5).to_string(index=False))
```

由于第一条方向缺失，完整 26 个已分类观测通常需要至少 27 根价格记录。缺数还会延后有效结果，`count=26` 并不能保证计算出一条 26 日 VR。工程中可请求更多历史，例如不少于 40 根，再按实际有效样本检查。

当下跌量加半数平盘量为零时，比值没有定义。代码将该分母屏蔽，返回 NaN，而不是让无穷值进入“高位”分类。分母很小但不为零时，VR 仍可能很大，也需要查看量能构成。

## 4. 经验区间和无效值分别处理

常见观察会使用 40、80、160、350 等分界，但这些经验值不是普遍适用的价格区间或买卖规则。下面明确边界，并给无效值单独一个分支：

```python
def vr_state(value):
    if pd.isna(value):
        return "样本不足或分母无效"
    if value <= 40:
        return "较低参考区"
    if value < 80:
        return "偏低参考区"
    if value <= 160:
        return "中间参考区"
    if value < 350:
        return "较活跃参考区"
    return "较高参考区"

if not df.empty:
    current = df["VR"].iloc[-1]
    print(f"VR={current:.1f}，{vr_state(current)}")
```

| 示例区间 | 可观察的含义 | 不能直接推出什么 |
| --- | --- | --- |
| `VR <= 40` | 涨跌日量分配明显偏向较低比值 | 不保证已经见底 |
| `40 < VR < 80` | 相对偏低 | 不等于安全买入区 |
| `80 <= VR <= 160` | 接近中间参考区 | 不代表风险消失 |
| `160 < VR < 350` | 上涨日量相对活跃 | 不证明趋势一定延续 |
| `VR >= 350` | 比值较高，需看分母与量构成 | 不必然马上反转 |

行情阶段、证券特征与参数都会改变指标分布。高 VR 既可能伴随趋势延续，也可能出现在其他结构中；低 VR 也可能维持很久。将这些值作为描述标签，比把它们直接命名为交易结论更准确。

## 5. 用同一公式生成低位观察清单

批量调用保留五只证券、60 根日线和前复权口径，结果按各自日期排序后计算：

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(
    codes, period="1d", count=60,
    adjust="forward", to_dataframe=True,
)
low_vr = []
for symbol, bars in data.items():
    if bars.empty:
        continue
    bars = bars.sort_values("trade_date")
    values = vr(bars, n=26)
    latest = values.iloc[-1]
    if pd.notna(latest) and latest <= 60:
        low_vr.append({
            "symbol": symbol,
            "trade_date": bars["trade_date"].iloc[-1],
            "VR": round(float(latest), 1),
        })
print("低 VR 观察候选:", low_vr)
```

这里的 `<=60` 是观察清单的筛选条件，与前表 `<=40` 的分区标签不同，不能混成同一个定义。保留日期，是为了看出不同证券最后一条有效结果是否对应同一天。

这段代码只计算返回的数据，不自动证明五只证券都完整取回。批量请求的失败、缺项和授权范围应按接口实际结果检查；清单本身也不是买入名单。

## 6. 使用前的检查顺序

先检查数据是否有序，价格与成交量字段是否完整，是否存在负量或缺失。再检查窗口是否充分、第一条方向是否被误分类，以及分母是否为零或非常小。

方向判断使用 `close.diff()`。平盘条件依据当前数据精度下的相等关系；若另设容差，会改变分组定义，应明确记录，而不是为让指标更平滑偷偷修改。

最后再讨论阈值和趋势。如果需要平滑观察，可研究 VR 的 6 日移动平均，但它同样需要预热，并不会使经验阈值变成确定信号。本文只给计算与观察方法，没有进行交易回测或提出收益结论。

## 7. FAQ

**Q：1. VR、OBV 和量比是不是同一个量能指标？**

**A：** 不是同一种统计。OBV 侧重带方向累计，量比侧重相对参考均量的放大，VR 比较窗口内涨跌日成交量。使用时应先明确想描述哪种关系。

**Q：2. 为什么这里采用 26 日？**

**A：** 26 是常见示例窗口。缩短会更灵敏，也更易受少量样本影响；可同时观察例如 6 日 VR 均线，但任何参数变化都应重新评估，而非预设更好。

**Q：3. VR 很高就应该卖出吗？**

**A：** 高值只说明相对量能结构，不能确定下一步方向。应查看价格、趋势及分母构成，不根据单个阈值作确定交易判断。

**Q：4. 单只与批量计算有哪些数据条件？**

**A：** 需要有效 API Key、足够历史样本和对应接口权限。批量或整池能力以当前账号授权及官方说明为准，示例不承诺套餐或固定额度。

## 8. 小结

VR 的关键是正确划分涨、跌、平盘量，并把半数平盘量加入两侧。保持日期和价格口径一致，保留预热缺失与无定义分母，再把阈值作为观察标签使用，才能让这个看似简单的比值具有明确含义。

## 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
