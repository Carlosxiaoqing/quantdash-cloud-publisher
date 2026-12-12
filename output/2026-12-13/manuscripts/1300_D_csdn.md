# Python计算ADX：用趋势强弱过滤突破信号，并处理Wilder预热

**一句话回答：**ADX衡量趋势强度，+DI与−DI辅助辨别方向；用一致复权的日线计算TR、DM、DI和DX，再做Wilder平滑，才能把趋势过滤器接到策略前面，ADX较高也不代表价格一定上涨。

## 1. 先把强弱与方向分开

均线交叉和价格突破在震荡行情里可能反复触发。加入ADX的目的，是先判断这类顺势逻辑是否处在合适环境，再考虑信号，而非额外制造一个买点。+DI占优表示上行方向动量更强，−DI占优表示下行方向动量更强；两者差距经归一化和平滑后形成ADX，最终数值不带涨跌方向。

常见划分是ADX低于20偏震荡，20至25为过渡，达到25后认为趋势较明确。这是研究起点，不能跨品种、周期和样本不加验证地套用。上涨和下跌都可能有高ADX，已经走出较大行情之后ADX才上升也很常见。

## 2. 沿计算链核对数据和初始化

输入使用同一口径的前复权高、低、收日线，按交易日期升序排列。数据缺失、重复日期和高低价关系异常都应先拒绝，不用前值填充伪造一根K线。除权处理可以减少机械跳空，但历史复权序列仍须记录快照，不能直接等同当时可成交的价格。

| 环节 | 定义与检查重点 |
| --- | --- |
| TR | 当日高低差、高价对昨收差绝对值、低价对昨收差绝对值的最大值 |
| +DM/−DM | 高价上移与低价下移竞争；只有较大且为正的一边保留，相等时都记0 |
| ATR | TR的Wilder均值，用于归一化方向动量 |
| +DI/−DI | 各自平滑DM除以ATR，再乘100 |
| DX | 两个DI差值的绝对值除以DI之和，再乘100 |
| ADX | DX的第二层Wilder平滑，只表达强弱 |

递推系数1/n与Wilder一致，但直接调用ewm(alpha=1/n, adjust=False)通常从第一个观测值起算，不等于先用n期算术均值初始化。要与某款软件逐点对齐，还需相同的首期处理、预热长度和缺失值规则。下面显式使用均值种子，并让第一行没有昨收的TR/DM保持缺失；n=14时ADX通常要到第28根数据才开始有效。

## 3. 完整实现：日线、DI、ADX和状态输出

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()  # 由受控环境提供凭据，不写入代码

def wilder_mean(series, n):
    if n < 2:
        raise ValueError("n must be at least 2")
    s = pd.to_numeric(series, errors="coerce").astype(float)
    out = pd.Series(np.nan, index=s.index)
    start = s.first_valid_index()
    if start is None:
        return out
    k = s.index.get_loc(start)
    if s.iloc[k:].isna().any():
        raise ValueError("internal missing value; repair the input first")
    if len(s) < k + n:
        return out
    seed = k + n - 1
    out.iloc[seed] = s.iloc[k:k+n].mean()
    for i in range(seed + 1, len(s)):
        out.iloc[i] = (out.iloc[i-1] * (n-1) + s.iloc[i]) / n
    return out

def adx_table(frame, n=14):
    required = {"trade_date", "high", "low", "close"}
    if frame is None or not required.issubset(frame.columns):
        raise ValueError("missing daily bars or fields")
    d = frame.copy().sort_values("trade_date").reset_index(drop=True)
    if d["trade_date"].duplicated().any():
        raise ValueError("duplicate trade dates")
    for col in ["high", "low", "close"]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    v = d[["high", "low", "close"]]
    if not np.isfinite(v.to_numpy()).all() or (v <= 0).any().any():
        raise ValueError("invalid OHLC")
    if ((d.high < d.low) | (d.close > d.high) | (d.close < d.low)).any():
        raise ValueError("inconsistent OHLC")
    up, down = d.high.diff(), -d.low.diff()
    plus_dm = up.where((up > down) & (up > 0), 0.0)
    minus_dm = down.where((down > up) & (down > 0), 0.0)
    tr = pd.concat([d.high-d.low, (d.high-d.close.shift()).abs(),
                    (d.low-d.close.shift()).abs()], axis=1).max(axis=1)
    tr.iloc[0] = plus_dm.iloc[0] = minus_dm.iloc[0] = np.nan
    atr = wilder_mean(tr, n)
    p = 100 * wilder_mean(plus_dm, n) / atr.replace(0, np.nan)
    m = 100 * wilder_mean(minus_dm, n) / atr.replace(0, np.nan)
    total = p + m
    dx = 100 * (p-m).abs() / total.replace(0, np.nan)
    # 完全无方向动量且 ATR 有效时，约定 DX=0；ATR=0 仍为不可判断。
    dx = dx.mask((total == 0) & (atr > 0), 0.0)
    d["plus_di"], d["minus_di"] = p, m
    d["adx"] = wilder_mean(dx, n)
    return d

def adx_state(symbol, count=250, n=14):
    bars = qd.klines.get(symbol, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    if bars is None or bars.empty:
        return {"symbol": symbol, "state": "无数据"}
    last = adx_table(bars, n).iloc[-1]
    values = last[["plus_di", "minus_di", "adx"]].astype(float)
    if not np.isfinite(values).all():
        return {"symbol": symbol, "state": "预热不足或零波幅"}
    a, p, m = last.adx, last.plus_di, last.minus_di
    state = "强趋势" if a >= 25 else ("过渡" if a >= 20 else "震荡")
    direction = "偏多" if p > m else ("偏空" if m > p else "无方向优势")
    return {"symbol": symbol, "trade_date": str(last.trade_date),
            "adx": round(a, 1), "plus_di": round(p, 1),
            "minus_di": round(m, 1), "state": state, "direction": direction}

# 手动核对数据日期和权限后，才在自己的研究环境调用：
# print(adx_state("000001.SZ"))
# print(adx_state("600519.SH"))
```
代码保留了获取250根前复权日线及逐标的查询两部分，但示例调用已注释。此处只检查语法与计算路径，没有取得当前市场数据。对于全平价格导致ATR为0的情况，结果不可判断；如果有效区间内部出现缺失，函数会报错，提醒检查输入，而不是把无效ADX归入震荡。日期字符串也必须按接口约定标准化；跨格式混排时应先转换为明确的日期类型再排序。

## 4. 理解输出，避免把演示数值当行情

例如一组假设输出中，ADX=35.7、+DI=24.9、−DI=11.7，对应强趋势且方向偏多；另一组ADX=14.2、+DI=20.6、−DI=26.4，则是弱趋势环境下方向偏空。这些数字只演示解释方法，不代表平安银行或贵州茅台目前的指标，更不是本次运行结果。显示值可以四舍五入，筛选应使用未舍入值。

把过滤器接入回测时，应在当日完整收盘数据可用后生成信号，下一可交易时点再考虑成交；还要处理停牌、涨跌停、滑点和费用。不能用当日完整高低收在同一根尚未结束的K线上成交。震荡时停用突破策略，也不意味着均值回归必然有效。

## 5. 阈值、复权和滞后是三道边界

ADX经过两层平滑，适合确认已有趋势而非预测拐点。周期改小会更敏感，也可能增加假信号；周期改大可能漏掉行情前段。阈值应在样本外验证，避免反复调参数只追求历史曲线。

与软件数值不同，先检查交易日期、复权方式、OHLC、种子和预热范围，再看平滑系数；不要只换成rolling均值来凑数。日线权限、历史深度、调用次数和批量规模都要按实际账户确认，本文不宣称某个免费套餐一定包含全部能力。

## 6. 常见问题（FAQ）

**Q：1. ADX到多少才算有趋势？**

**A：** 20和25是常见经验分界，低于20常被视作震荡，20至25观察，25以上偏趋势。实际采用前应按研究周期验证，并与数据有效性一起判断。

**Q：2. 高ADX能说明是上涨吗？**

**A：** 不能。多空方向需要另外比较+DI和−DI，强下跌同样会让ADX升高；两者相等时应明确返回无方向优势。

**Q：3. 怎样与均线或突破策略结合？**

**A：** 可先检查ADX是否达到约定阈值，再决定是否启用顺势信号。把过滤规则、信号时点和下一时点成交规则写进回测，加入交易成本，并比较加入前后的样本外表现。

**Q：4. 计算ADX需要什么数据权限或费用？**

**A：** 计算本身在本地完成；取日线所需权限、可用历史及调用限额以当前账户和服务约定为准。先用可获取的小样本核对，不把示例当作套餐承诺。

## 7. 小结

把行情清洗、Wilder初始化与零分母处理固定下来，ADX才是可解释的状态指标。它帮助分辨趋势环境，方向仍由DI辅助，交易是否可行还取决于时间、流动性与风险约束。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
