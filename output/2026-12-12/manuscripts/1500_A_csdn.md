# Python计算CCI：同窗口平均绝对偏差、0.015与阈值穿越

**一句话回答：**CCI用典型价相对其窗口均值的偏离，除以0.015倍平均绝对偏差。MD要在同一个窗口内计算，不能用标准差替代；±100是参考线，零分母和预热不足应保留为不可判定。

## 1. 逐项核对公式，比寻找现成指标名更重要

典型价TP=(H+L+C)/3，MA(TP)是n根典型价均值，MD是窗口里每个TP到该窗口均值的绝对距离再取平均。然后CCI=(TP-MA)/(0.015×MD)。这里是平均绝对偏差，不是平方偏差、标准差或中位绝对偏差。

| 字段 | 计算约定 |
| --- | --- |
| TP | 当根最高、最低、收盘的算术平均 |
| MA | 同一个n根窗口的TP均值 |
| MD | mean(abs(TP_window-mean(TP_window))) |
| 常数 | 0.015，经验缩放 |
| n | 默认14，也可用20并明确记录 |
| 参考区间 | ±100，非硬上限/下限 |

先计算每根相对各自滚动均线的偏差，再把这些偏差滚动平均，会混入不同基准，不等价于同窗口MD。代码中rolling.apply把当前窗口整体送入函数，正是为了避免这个错误。

## 2. 日线取数与完整CCI函数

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

使用forward作为连续价格示例，并保持H/L/C处于同一口径；不能只复权收盘而保留未复权高低价。日期排序、唯一键和价格关系检查先于公式，结构合法也不保证完整无漏数，仍需按研究目标核对交易日历与可读范围。

当窗口TP全部相同，MD=0，公式不能定义。前n-1根也没有完整窗口，这两种NaN均不能偷偷填成0再称中性。样本应从足够长的、已完成的同周期K线中选择，不把盘中变化的末根当最终值。

## 3. 状态与穿越是两类输出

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

当前CCI>100是高位状态，上一根不大于100且当前大于100才是上穿事件；负向参考线同理。代码保留未发生穿越和不可判定两种结果。打印时附末根日期，并用未舍入数值判阈值，避免显示值恰好100引发混淆。

历史示例里600519约-140.6、000001约41.6，分别对应低位与中间区。本次没有取数或重算，不能把它们作为当前行情，也不意味着上面的完整校验和不同样本会给出同样值。

## 4. 超买、顺势和均值回归不能混用

把CCI高于100解释为超买等待回归，和把上穿100解释为趋势启动，是不同的交易假设，方向甚至可能相反。必须先说明研究哪一种，再明确成交时点和风险约束；单纯穿线不证明后续收益。

CCI可超过±200、±300，没有RSI那种固定0至100的显示范围。对固定有限窗口，公式本身仍有约束，不必把“不是固定±100范围”夸大成可以任意无限。0.015有历史经验尺度意义，但不会保证任何样本恰有70%至80%的值在±100内。漏掉它会让数值缩小约66.7倍，而不是产生另一个可直接沿用阈值的同名指标。

震荡中反复穿线和趋势中长期停留在一侧都可能发生。均线、ADX或止损若加入系统，需要独立实现和验证，不能靠免责声明让未定义策略变得完整。

## 5. 常见问题（FAQ）

**Q：1. 0.015为什么不能省略？**

**A：** 它决定CCI的尺度。省略后，结果只有完整公式的0.015倍，原来的±100参考线不能照用。这个经验缩放并不是对当前样本分布比例的数学保证。

**Q：2. CCI低于-100能说明应当买入吗？**

**A：** 不能，价格可以继续低于近期中心，且阈值只是状态描述。趋势、持有期、下单时点、费用和可成交性必须在另一个完整规则里定义。

**Q：3. CCI和RSI有什么本质差别？**

**A：** RSI使用涨跌变化的平滑并通常落在0至100，CCI用典型价到窗口均值的距离和平均绝对偏差。响应快慢与参数有关，不能无条件断言谁更早或更准。

**Q：4. 计算该指标有固定套餐要求吗？**

**A：** 公式本身不要求套餐名；数据前提是当前账号可读取对应标的与历史日线。范围和额度按官方现行说明核对，不沿用历史免费数量。

## 6. 小结

CCI算对的关键是同一窗口的中心和平均绝对偏差。把不可定义、当前状态、穿越事件和历史示例分开记录，才能让一个指标值成为可审查的技术输入，而不是未经验证的交易建议。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
