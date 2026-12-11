# CCI到了-100就算便宜吗？从Python公式看位置、尺度与策略差别

**一句话回答：**CCI低于-100只说明典型价相对近期中心的负向偏离较大，不证明估值便宜或即将反弹。理解它需要同时核对平均绝对偏差、缩放常数、窗口和状态/穿越的区别。

## 1. 先回答“偏离谁”，再解释超买超卖

CCI的中心不是公司价值，而是最近n根典型价的均值。典型价由最高、最低、收盘取平均，所以高低波动也会进入计算。它描述短期统计位置，不直接回答股票是否低估，更不能据此承诺反弹。

同样低于-100，有人用来研究均值回归，有人将继续下穿视为弱势确认。若不先选择假设，同一个数字会被拿来支持相反操作。本文只给出完整计算与状态，不把经验标签转换成确定买卖动作。

## 2. 用同一窗口算中心与绝对偏差

```bash
python -m pip install quantdash pandas numpy
# 请从安全环境读取QUANTDASH_API_KEY。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def hlc(raw):
    if raw is None or raw.empty:
        raise ValueError("无日线")
    d = raw[["trade_date", "high", "low", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期异常")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for field in ["high", "low", "close"]:
        d[field] = pd.to_numeric(d[field], errors="raise")
    x = d[["high", "low", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("价格不合法")
    if ((d["high"] < d["close"]) | (d["low"] > d["close"])).any():
        raise ValueError("高低收关系错误")
    return d

def cci(d, n=14):
    if n < 2:
        raise ValueError("n至少为2")
    tp = (d["high"] + d["low"] + d["close"])/3
    mean = tp.rolling(n, min_periods=n).mean()
    md = tp.rolling(n, min_periods=n).apply(
        lambda x: np.mean(np.abs(x-x.mean())), raw=True)
    return (tp-mean)/(0.015*md.where(md > 0))

d = hlc(qd.klines.get("600519.SH", period="1d", count=120,
                     adjust="forward", to_dataframe=True))
d["CCI"] = cci(d, 14)
print(d[["trade_date", "close", "CCI"]].tail(3))
```

MD不是标准差，也不是相对每根自己的滚动均值偏差后再滚动。当前窗口中的每一个TP，都要减去当前这个窗口的同一个均值，再求绝对值平均。否则程序看似输出CCI，实际分母已经换了定义。

14和20只是常见窗口，必须和比较软件的参数一致。价格调整方式、日期范围、最后一根是否完成和异常数据都会影响数值；前复权只是本例的输入选择，并不保证自动对齐所有终端。

## 3. 两只股票的观察方式，以及历史数值的限制

```python
def cci_state(symbol, count=120, n=14):
    d = hlc(qd.klines.get(symbol, period="1d", count=count,
                         adjust="forward", to_dataframe=True))
    values = cci(d, n)
    current = values.iloc[-1]
    if not np.isfinite(current):
        zone = "不可判定"
    elif current > 100:
        zone = "高位(>100)"
    elif current < -100:
        zone = "低位(<-100)"
    else:
        zone = "中间区"
    cross = "不可判定"
    if len(values) >= 2 and np.isfinite(values.iloc[-2:]).all():
        before = values.iloc[-2]
        cross = "上穿+100" if before <= 100 < current else "下穿-100" if before >= -100 > current else "未发生所列穿越"
    return {"symbol":symbol, "last_date":str(d["trade_date"].iloc[-1]),
        "CCI":float(current) if np.isfinite(current) else None,
        "zone":zone, "threshold_cross":cross}

for symbol in ["600519.SH", "000001.SZ"]:
    print(cci_state(symbol))
```

上面的结果同时报告zone、threshold_cross和last_date。只看当前值无法知道何时发生穿线，缺失的前一个观察也不能补成有效事件。等于100或-100归中间区域是本文明确约定，改为含边界需要同步文案与代码。

一组历史数据曾显示600519约-140.6、000001约41.6；在本文约定下前者低位、后者中间。这里没有重新查询这些数，更没有把它们当作当前可用信号。保留日期和口径比重复历史数值更重要。

## 4. 尺度、范围与平滑印象要分开

0.015是经验缩放常数，不能保证每个市场和窗口都有70%至80%落在±100。省略后绝对数值约缩小66.7倍，继续使用原阈值会改变名单。

| 常见混淆 | 更准确的理解 |
| --- | --- |
| ±100是边界 | 它们只是参考线，CCI可能超过±200或±300 |
| MD等于波动率 | MD是绝对距离平均，不是收益标准差 |
| 低位等于便宜 | 只是相对局部典型价中心的位置 |
| 上穿等于盈利 | 只是两个时点的相对阈值改变 |
| NaN等于中性 | 可能是样本不足或分母0，应单列未知 |

RSI通常有0至100范围，CCI没有这类固定显示界；KDJ也不能笼统说三条线都在0至100，因为J可能越界。比较指标前应先说清公式，谁更敏感取决于参数与样本。

持续趋势中CCI可能长期停留在某一侧；横盘时来回穿线也可能增加。策略若额外使用趋势过滤、风险预算或止损，要把新规则作为整体重新检验，不能认定多个相关指标一致就获得独立确认。

## 5. 常见问题（FAQ）

**Q：1. 为什么偏偏用0.015？**

**A：** 这是CCI的传统经验尺度，用于让数字便于围绕±100讨论；不是对任意当前数据的覆盖比例承诺。对照实现时应保留它，否则必须另行定义阈值。

**Q：2. 出现超卖状态可以直接下单吗？**

**A：** 状态只能描述输入，无法证明后续走势。还需公开信号何时可知、何时可成交、成本与仓位规则，并验证是否适用于不同阶段。

**Q：3. CCI比RSI更适合突破吗？**

**A：** 两者的输入与标准化方式不同，不能从公式直接保证哪个策略更有效。应按具体窗口、参数、执行方式及样本外结果来判断，不能只凭指标名字。

**Q：4. 取数是否默认不受额度限制？**

**A：** 不默认。具体历史深度、标的和请求额度以当前账号和官方说明为准；本文不使用旧套餐或免费数量作为复现保证。

## 6. 小结

把CCI拆成中心、偏差和尺度后，超买超卖就不再是含糊口号。先保留未知、清楚说明参考线，再区分逆势与顺势假设，才有可能围绕同一份数据讨论策略是否成立。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
