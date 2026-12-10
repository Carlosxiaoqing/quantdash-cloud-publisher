# Python计算PSY心理线：上涨天数、12日预热与75/25边界

**一句话回答：**PSY是过去N个有效日收益方向里“上涨”所占的百分比，常用N=12。先用连续同口径收盘判断涨跌，再滚动统计；首行没有前收，不能当成一个已知的不涨日。PSY只数方向，不衡量涨跌金额、投资者真实心理或未来反转概率。

## 1. 一个上涨日为什么不等于一种强度

涨0.1%和涨9%在PSY中都记1；下跌与平盘在本文约定下都记0。于是，少数大跌配合许多微涨，也可能得到偏高的PSY。它描述价格方向出现频次，不是资金净流入，也不是对所有投资者情绪的直接测量。

常见参数为12日，也可以并列看6日和24日。短窗口的离散跳动更大：12日每增加或减少一个上涨观察，PSY大约变化8.33个百分点；不能把这种台阶当成连续概率估计。强趋势里高值、低值都可能持续，极端区间不代表马上反转。

## 2. 取复权日线并检查价格

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由运行环境安全提供，不打印密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=120,
                    adjust="forward", to_dataframe=True)


def ordered_closes(frame):
    if not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("缺少日期或收盘价")
    out = frame[["trade_date", "close"]].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").reset_index(drop=True)
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    out["close"] = pd.to_numeric(out["close"], errors="coerce")
    if not np.isfinite(out["close"]).all() or (out["close"] <= 0).any():
        raise ValueError("收盘价须为正且有限")
    return out

df = ordered_closes(raw)
```

前复权用于减少公司行动造成的机械价格跳变对涨跌方向的干扰，具体仍要核对调整方式。120根是请求值，不保证所有股票都有这么多有效观察；停牌、上市时间和缺行情可能改变覆盖。代码没有悄悄前向填充价格，也没有把缺日解释成平盘。

## 3. 完整PSY函数与预热规则

```python
def psy(close, n=12):
    if not isinstance(n, int) or n < 1:
        raise ValueError("n须为正整数")
    c = pd.to_numeric(close, errors="raise").astype(float)
    if not np.isfinite(c).all() or (c <= 0).any():
        raise ValueError("价格序列不合格")
    change = c.diff()
    up = change.gt(0).astype(float).where(change.notna())
    return up.rolling(n, min_periods=n).mean() * 100

df["psy"] = psy(df["close"], 12)
df["psyma_6"] = df["psy"].rolling(6, min_periods=6).mean()
print(df[["trade_date", "close", "psy", "psyma_6"]].tail(3).to_string(index=False))
```

首行没有前一根收盘，方向未知；若直接把`close.diff() > 0`的首个False转成0，就会提前产生一个看似完整的12日窗口。这里保留首行NaN，至少13个有效价格才出现第一个12方向PSY；再取6点PSY均线，最早需要18个价格观察。

平盘与未知方向不同。平盘有明确前后价格，所以算非上涨；数据缺失则不能这样处理。以上函数拒绝缺价格，避免漏掉的行情被算成不涨日。若实际停牌跨了多天，相邻记录的方向只是相邻可用价格的变化，不自动等于某个固定市场交易日的方向。

| 参数或位置 | 本文定义 | 解释 |
| --- | --- | --- |
| n | 12，可比较6/24 | N个有效方向观察 |
| PSY范围 | 0至100 | 上涨观察占全部窗口的比例 |
| 50 | 一半观察上涨 | 其余可为平盘或下跌，不等于买卖力量完全平衡 |
| >75 | 严格高区间 | N=12时至少10个上涨观察 |
| <25 | 严格低区间 | N=12时至多2个上涨观察 |
| PSYMA | PSY的滚动均线 | 额外平滑，会增加预热和滞后 |

9个上涨日对应75，3个上涨日对应25，恰好在边界上；按本文严格不等式都归中性，不能把“约9天涨”直接写成大于75的条件。若研究包含边界的阈值，需要同时修改定义和代码。

## 4. 给两只股票输出状态，保留不可判断

```python
def psy_state(symbol, count=120, n=12):
    data = qd.klines.get(symbol, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    clean = ordered_closes(data)
    if clean.empty:
        return {"symbol": symbol, "psy": None, "zone": "无数据"}
    value = psy(clean["close"], n).iloc[-1]
    if pd.isna(value):
        return {"symbol": symbol, "psy": None, "zone": "方向窗口不足"}
    zone = "高区间(>75)" if value > 75 else ("低区间(<25)" if value < 25 else "中性")
    return {"symbol": symbol, "trade_date": str(clean["trade_date"].iloc[-1].date()),
            "psy": round(float(value), 1), "zone": zone}

print(psy_state("600519.SH"))
print(psy_state("000001.SZ"))
```

历史演示曾记录600519.SH约33.3、000001.SZ约41.7，都处于25至75的中性区间，并且都低于50。这些不是本次取回的行情结果，不能称为当前信号；本文没有执行查询或指标计算。盘中尚未完成的日线会继续变化，使用收盘观察时需要核实末根已完成。

## 5. PSY均线与指标比较

PSYMA只是给频次序列增加平滑。用PSY与其均线交叉做观察，会带来额外滞后，也不能保证过滤的全是假信号。价格处于单边趋势时，PSY可能长期偏一侧；震荡时则可能频繁跨越阈值，如何使用应由明确规则和样本外检验决定。

与RSI相比，PSY忽略涨跌幅大小；RSI的常用实现会对正负价格变动做平滑后计算比例。两者可以展示不同侧面，但一个更高、一个更低不构成资金流向结论。PSY50也不代表成交量、多空持仓或真实心理恰好各占一半。

可以自行构造数据检查首行预热：单调上升的13个价格，最后12方向PSY为100；完全相同的13个价格，平盘按非上涨处理，结果为0。这些只是公式边界示例，本次未执行断言。

```python
rising = pd.Series(np.arange(10.0, 23.0))
flat = pd.Series(np.repeat(10.0, 13))
assert pd.isna(psy(rising, 12).iloc[11])
assert psy(rising, 12).iloc[12] == 100
assert psy(flat, 12).iloc[12] == 0
```

## 6. 常见问题（FAQ）

**Q：1. PSY和RSI的关键差别是什么？**

**A：** PSY对上涨方向计数，每天只有1或0；RSI还利用价格变动幅度及平滑约定。PSY更容易解释，但少数大跌与多数小涨可能被频次掩盖，必须回到价格路径理解。

**Q：2. 大于75就应当卖出吗？**

**A：** 不能这样推导。高PSY只说明这段观察里上涨日较多，强趋势可持续很久；它没有给出反转时点、交易成本或可成交条件。

**Q：3. 为什么与终端软件数值有差别？**

**A：** 先比对日期范围、复权、最新日线是否完成、平盘处理与首行预热。软件可能采用不同约定，不能只核对周期12就认为结果必定相同。

**Q：4. 计算是否需要付费？**

**A：** QuantDash的标的范围、历史长度和调用额度以当前账号权限及官方说明为准。先验证所需日线字段与可用范围，不依赖历史套餐名称或固定免费数量。

## 7. 小结

PSY的实现不复杂，难点是把上涨、平盘和未知方向分清，并让阈值与计数边界一致。保留预热缺失和末根日期，把PSY当成价格方向频次观察，结合幅度、趋势和其他证据解释，才不会把一个台阶指标误读成交易指令。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
