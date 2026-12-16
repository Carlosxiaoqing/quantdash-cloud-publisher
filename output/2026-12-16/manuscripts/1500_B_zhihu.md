# 成交量相差一百倍，怎样判断是单位问题，还是比较错了对象？

**一句话回答：** 把单位差异当作待验证的解释，而不是看到100倍就自动认定“一个是手、一个是股”；还要核对证券、时间区间、累计方式与金额量纲，才能判断两份数据是否可比较。

## 1. 先问“这两个数在描述同一件事吗”

两张表都写成交量，可能一张是整日累计，另一张是单分钟发生量；一张是股，另一张是其他数量单位；一张已经更新到收盘，另一张还停在盘中。即使来源都没有错误，直接相除也可能得到很大的倍数。

因此，数据迁移不能只把列名统一成英文就结束。要把每个数的语义带过来：什么证券、哪个市场、哪段区间、是否累计、量与金额分别用什么单位、未返回如何表示。

一个可以复查的记录包括端点、依赖版本、字段说明和样本观察时间。没有这些材料，结论应是“单位尚待确认”，而不是先选一个倍率修成想要的结果。

## 2. 100倍差异可以完全合理

假设两份**合成样本**都描述同一段交易：1000个量单位，每单位100股，与100000股等价；成交额1050000元，也可以写成1050千元。只看原数会误判数量和金额同时不同，注明单位后却没有矛盾。

| 合成记录 | 原始量 | 每量单位股数 | 原始金额 | 每金额单位元数 |
| --- | --- | --- | --- | --- |
| 样本甲 | 1000 | 100 | 1050000 | 1 |
| 样本乙 | 100000 | 1 | 1050 | 1000 |

这里的100只是演示参数，不是股票市场普遍的交易规则，也不是任一真实供应商的量单位判断。最小下单数量、盘口数量单位和行情成交量单位也不是天然同一个概念，不能互相替代。

## 3. 用独立合同描述单位

下面把数值与合同分别保存，缺少单位信息就拒绝转换。示例本身不调用任何数据源；它展示的是应用层如何避免隐含倍率。

```python
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class UnitContract:
    shares_per_volume: float
    yuan_per_amount: float
    window: str
    currency: str = "CNY"


def canonical_trade(volume, amount, contract):
    if contract.currency != "CNY" or not contract.window:
        raise ValueError("需要明确币种和统计窗口")
    values = [volume, amount, contract.shares_per_volume, contract.yuan_per_amount]
    if not all(math.isfinite(float(x)) for x in values):
        raise ValueError("输入包含非有限值")
    if volume < 0 or amount < 0 or contract.shares_per_volume <= 0 or contract.yuan_per_amount <= 0:
        raise ValueError("数值或倍率不合法")
    shares = volume * contract.shares_per_volume
    yuan = amount * contract.yuan_per_amount
    mean_price = yuan / shares if shares > 0 else None
    return {"shares": shares, "yuan": yuan, "mean_price": mean_price,
            "window": contract.window}


a = canonical_trade(1000, 1050000, UnitContract(100, 1, "synthetic-day"))
b = canonical_trade(100000, 1050, UnitContract(1, 1000, "synthetic-day"))
assert a == b
print(a)
```

转换后的量额比可以用作价格量纲检查，但必须仍然限定在同一窗口。累计金额除单分钟量即使算出一个数字，也没有这一均价含义。若量为零而金额非零，不能用默认分母把异常藏起来。

## 4. 百分数与代码同样容易被悄悄改坏

涨幅5%可以用数字5表示，也可以用`0.05`表示。通用计算通常使用小数比例，展示时再格式化成百分数；同名`pct`或`rate`字段未必足以确定是哪种写法。

昨收为零、缺失或异常时，涨幅应标记不可计算，而非填成0%。下面是独立的安全计算示例，数值仍是合成输入：

```python
import math


def change_fraction(last, previous):
    if last is None or previous is None:
        return None
    if not math.isfinite(last) or not math.isfinite(previous) or last <= 0 or previous <= 0:
        return None
    return last / previous - 1


value = change_fraction(10.5, 10.0)
print(f"展示为百分数：{value:.2%}")
assert change_fraction(10.5, 0.0) is None
```

股票代码也有类似问题：读CSV时如果把`000001`当成整数1，之后再转字符串并不能自动恢复证券身份。应在读入时指定字符串类型，并保留市场后缀；不同市场的代码位数与规则要分别确认，不能一律补六位。

## 5. 真实SDK能证明到哪一步

QuantDash 0.1.0模型包含量与金额字段，支持在快照和K线等不同结构里返回；但本次静态读取的通用字段说明不足以替所有端点确定量的计量单位。更特别的是，K线转换器在原始金额缺失时可能补零，列存在不等于金额数据已完整验证。

固定版本日线兼容模块只输出日期、代码和OHLC，明确不提供尚未逐字段核实的成交量与金额。该兼容层不支持的量额字段，不应由应用填上零后写成“兼容完成”。需要量能筛选时，应该另行验证拥有相应字段的真实入口。

对真实数据源也应保留这个证据边界。不能把这篇文章的甲、乙样本贴上两家供应商名称，变成“已测得差100倍”；更不能由某个价格样本一致推导全部量额、分钟或股票池都一致。

## 6. FAQ

**Q：1. 单位文档没写清楚，还能继续研究吗？**

**A：** 可以先验证不依赖该字段的部分，将单位列为明确缺项。依赖量额的筛选不能据猜测运行并声称结果可靠；应取得合同说明或获权样本再核对。

**Q：2. 为什么不能挑一个倍率，让两个来源先对齐？**

**A：** 因为这会把验证变成拟合目标。时点、累计方式和数据缺失也可能造成差异，倍率恰好能解释一个样本，不代表解释了其他日期或标的。

**Q：3. 统一到元和股以后就完成了吗？**

**A：** 还需要相同证券、区间、时间和有效数据资格。量纲一致只是可比较的必要条件，并不是行情真实性或完整性的充分证明。

## 7. 小结

排查一百倍差异，先确认比较对象，再确认单位，最后才做换算和数值对照。代码、百分数和缺失语义都应与量额一起记录。明确承认哪些字段还未验证，比给每张表补出看似齐全的列更接近真实可用的数据合同。

## 8. 参考

- [QuantDash发布包与模型说明](https://pypi.org/project/quantdash/0.1.0/)
- [兼容接口量额边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
