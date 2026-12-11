# TRIX平滑三次就更可靠吗？用Python拆开趋势、预热与交叉

**一句话回答：**三次EMA能改变价格序列的频率响应，却不能证明信号更可靠。计算TRIX时要先看第三层EMA的百分比变化，再看它与MATRIX的相对位置，同时检查种子、样本长度和信号生成时点。

## 1. 平滑解决的是抖动，不是盈利证明

一条线看起来更稳，并不代表它能提前知道未来。TRIX把收盘价依次经过三层相同周期的EMA，再计算第三层的相邻变化率；这会保留更缓慢的变化，也可能使拐点出现较晚。震荡行情里交叉仍然可能密集，不能据此宣布它必然优于MACD。

MATRIX在本文是TRIX的9期简单均线。若软件用了另一种平滑或种子，两条线即使都标12/9也不一定完全相同。先核对算法定义，才有资格比较数值和交叉日期。

## 2. 用完整实现检查每层在做什么

```bash
python -m pip install quantdash pandas numpy
# 使用QUANTDASH_API_KEY环境绑定，不输出密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()

def closes(raw):
    if raw is None or raw.empty:
        raise ValueError("空日线")
    d = raw[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    d = d.sort_values("trade_date").reset_index(drop=True)
    d["close"] = pd.to_numeric(d["close"], errors="raise")
    if not np.isfinite(d["close"]).all() or (d["close"] <= 0).any():
        raise ValueError("价格必须为有限正数")
    return d

def trix(close, n=12, m=9, warmup=None):
    if n < 1 or m < 1:
        raise ValueError("周期必须为正整数")
    ema1 = close.ewm(span=n, adjust=False).mean()
    ema2 = ema1.ewm(span=n, adjust=False).mean()
    ema3 = ema2.ewm(span=n, adjust=False).mean()
    tr = ema3.pct_change(fill_method=None) * 100
    matrix = tr.rolling(m, min_periods=m).mean()
    discard = 3*n + m if warmup is None else warmup
    if discard < 0:
        raise ValueError("warmup不能为负")
    tr.iloc[:discard] = np.nan
    matrix.iloc[:discard] = np.nan
    return tr, matrix

def signal(t, s):
    if len(t) < 2 or not np.isfinite([t.iloc[-2], s.iloc[-2], t.iloc[-1], s.iloc[-1]]).all():
        return "不可判定", "不可判定"
    previous, current = t.iloc[-2]-s.iloc[-2], t.iloc[-1]-s.iloc[-1]
    cross = "上穿" if previous <= 0 < current else "下穿" if previous >= 0 > current else "未穿越"
    direction = "正值" if t.iloc[-1] > 0 else "负值" if t.iloc[-1] < 0 else "零值"
    return cross, direction

d = closes(qd.klines.get("600519.SH", period="1d", count=250,
                        adjust="forward", to_dataframe=True))
d["TRIX"], d["MATRIX"] = trix(d["close"], 12, 9)
print(d.tail(5)); print(signal(d["TRIX"], d["MATRIX"]))
```

单股示例取得250根前复权日线，明确排序和有效性。EMA3并不是三次各等12根后突然开始：首价递归从起点就有数，早期结果仍受初值影响。本文默认丢弃前3n+m根，是为了让预热选择可见；它只是一项约定，没有证明余下序列已经足够接近更长历史的结果。

## 3. 不要把上穿、正值和买入混成一件事

上穿回答TRIX是否从MATRIX下方跨到上方；正值回答第三层平滑价格是否较上一观察提高。它们可以给出不同描述，例如负区间也能发生上穿。恰为0应该保留零值，样本不足则不可判定，两者都不能直接归入空头。

| 你看到的现象 | 可以得到的有限结论 |
| --- | --- |
| TRIX>0 | 第三层EMA的相邻变化为正 |
| TRIX<0 | 平滑序列相邻变化为负 |
| TRIX上穿MATRIX | 两条派生序列的位置关系改变 |
| 无有效前两点 | 本次没有可判定的交叉状态 |
| 数值接近0 | 只说明该单位下的变化较小，不保证风险低 |

若把信号用于交易，收盘确认后通常只能安排之后的可成交时点，并考虑停牌、涨跌停和费用。本文没有把观察信号包装成实盘指令，也没有执行回测。

## 4. 先在五股例子检查覆盖，再考虑扩大范围

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
def scan_trix(symbols, target_day, count=120, n=12, m=9):
    if count < 3*n+m+2:
        raise ValueError("请求根数不足以留下两个预热后观察")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            k = closes(data.get(symbol))
            k = k.loc[k["trade_date"] <= target]
            if k.empty or k["trade_date"].iloc[-1] != target:
                raise ValueError("末日不一致")
            t, s = trix(k["close"], n, m)
            cross, direction = signal(t, s)
            audit.append({"symbol":symbol, "cross":cross, "direction":direction})
            if cross == "上穿":
                hits.append(symbol)
        except Exception as error:
            audit.append({"symbol":symbol, "error":str(error)})
    return hits, pd.DataFrame(audit)
# 示例目标日应先核实为完整且已更新的共同交易日。
# hits, audit = scan_trix(codes, "2026-12-11")
# print(hits); print(audit)
```

五只代码不代表完整市场，audit中不可判定也不等于没有上穿。实际按市场扫描时，还需管理标的池时点、分批容量、限频、缺失和统一末日。把当前股票名单直接拿去回测历史，会遗漏退市或不再上市的样本。

默认12比25响应更快，一般也更容易随短期变化波动。换周期后不应仍机械取同样的120根并声称收敛；需增加预热、延长输入，并比较重叠尾部的稳定性。常见TRIX落在较小百分比区间也不是固定范围，极端行情或异常输入都可能超出经验值。

## 5. 常见问题（FAQ）

**Q：1. 它和MACD能否简单选更平滑的那个？**

**A：** 不能只凭视觉平滑决定。MACD是不同EMA之差，TRIX是三层平滑后的变化率；用途、尺度和滞后不同，应在既定规则与样本外区间中评估。

**Q：2. n=25是不是一定更好？**

**A：** 更长周期通常更慢，不自动更好。使用12还是25，应先确定观察频率和允许滞后，并公开信号线参数，避免根据某几次历史拐点倒推最优参数。

**Q：3. NaN是代码出错还是正常预热？**

**A：** 两者都有可能。首项变化率与滚动均线会正常缺失，本文还显式遮罩早期值；日期或价格异常则应先修数据。没有NaN也不能证明初值影响消失。

**Q：4. 从五只扩大到全市场需要哪些权限？**

**A：** 需要真实可读取的标的池与对应历史日线、批量容量和请求额度。具体以当前账号与官方说明为准，本文不承诺固定免费范围或升级后的结果。

## 6. 小结

TRIX值得保留的不是“更可靠”的标签，而是一套明确的定义：三次平滑、一次变化率、一个信号线以及可复核的预热。把这些与样本、缺失和执行时序一同公开，才能看清它在研究中实际提供了什么信息。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
