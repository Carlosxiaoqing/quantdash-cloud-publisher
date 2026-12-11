# Python计算Sortino与Calmar：下行偏差口径、年化和零分母

**一句话回答：**Sortino用相对目标的下行偏差衡量风险，Calmar用年化收益除以最大回撤绝对值。计算前先统一收益频率、样本区间及分母定义；只在负收益子样本取均方根，与在全部日期上计算下行偏差不是同一种口径。

## 1. 三个比率分别惩罚什么

Sharpe把相对无风险基准的总体收益波动放入分母；Sortino关注低于目标收益的偏差；Calmar直接使用观察区间内的最深净值回撤。它们回答的是不同问题，不能因为某个数更大就说某只股票更值得持有。

| 指标 | 分子 | 分母 | 需要公布的选择 |
| --- | --- | --- | --- |
| Sharpe | 平均超额收益并年化 | 全部超额收益样本标准差 | rf与ddof |
| Sortino | 相对目标的平均收益并年化 | 低于目标偏差的均方根 | 目标和平均时的样本集合 |
| Calmar | 区间CAGR | 最大回撤绝对值 | 区间起止和净值口径 |

下行偏差不是把负收益取出来再计算普通标准差。本文默认目标与日无风险收益都为0，以便单独观察定义；实际应用若使用不同目标和无风险利率，需要分别命名，不应默认它们总相同。

## 2. 读取500根日线，实现完整计算

```bash
python -m pip install quantdash pandas numpy
# 密钥使用QUANTDASH_API_KEY安全提供。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()
TRADING_DAYS = 252

def clean_close(frame):
    if frame is None or frame.empty:
        raise ValueError("空行情")
    k = frame[["trade_date", "close"]].copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    k = k.sort_values("trade_date").set_index("trade_date")
    c = pd.to_numeric(k["close"], errors="raise").astype(float)
    if len(c) < 3 or not np.isfinite(c).all() or (c <= 0).any():
        raise ValueError("需要至少三个有效正价格")
    return c

def ratios(close, rf_daily=0.0, annual_days=252):
    ret = close.pct_change(fill_method=None).dropna()
    if len(ret) < 2 or annual_days <= 0:
        raise ValueError("收益样本不足或年化因子错误")
    excess = ret - rf_daily
    sigma = excess.std(ddof=1)
    # 低于目标的平方偏差在全样本上平均，其余日期贡献0。
    downside = np.minimum(excess, 0.0)
    dd = np.sqrt(np.mean(downside ** 2))
    # 另一种口径：仅负偏差子样本上的均方根，数值通常不同。
    negative = excess[excess < 0]
    conditional_dd = np.sqrt(np.mean(negative ** 2)) if len(negative) else np.nan
    years = (len(close) - 1) / annual_days
    annual_return = (close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1
    equity = close / close.iloc[0]
    mdd = (equity / equity.cummax() - 1).min()
    return {"Sharpe":np.sqrt(annual_days)*excess.mean()/sigma if sigma > 0 else np.nan,
            "Sortino":np.sqrt(annual_days)*excess.mean()/dd if dd > 0 else np.nan,
            "conditional_downside_rms":conditional_dd,
            "CAGR":annual_return, "MDD":mdd,
            "Calmar":annual_return/abs(mdd) if mdd < 0 else np.nan,
            "observations":len(ret)}

close = clean_close(qd.klines.get("600519.SH", period="1d", count=500,
                               adjust="forward", to_dataframe=True))
print(close.index.min(), close.index.max(), ratios(close))
```

代码默认采用全样本下行偏差：每个日期保留一项min(超额收益,0)的平方，非下行日为0，最后对所有收益日取平均。conditional_downside_rms则只对低于目标的日期求均方根，便于核对另一类实现。两者会因下行日期占比不同而变化，不可混用数值排名。

## 3. 年化、最大回撤和不可定义的情形

CAGR依据末价/初价和有效价格间隔数n-1计算，252是日频常用年化约定，实际交易日数随年份变化。若要按真实日历年计算，可另用起止日期差，并对所有样本统一，不能一部分按日历、一部分按交易观察数。

MDD来自价格归一化后的累计峰值跌幅，是负数。Calmar分母取绝对值；没有任何回撤时，代码返回NaN，不将0分母称为“无限优秀”。波动为0或没有下行观察时，Sharpe/Sortino也没有有限可比较值。负CAGR得到负Calmar是正常结果，不能只删负数留下好看的排名。

历史前复权价格有助于处理公司行动断点，却不自动代表现金分红再投资的总收益；真实策略应基于包含费用和现金流的净值，而不是单股收盘价直接替代组合表现。

## 4. 四只股票比较时先严格对齐日期

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ"]
data = qd.klines.batch(codes, period="1d", count=500,
                       adjust="forward", to_dataframe=True)
valid, audit = {}, []
for symbol in codes:
    try:
        valid[symbol] = clean_close(data.get(symbol))
    except Exception as error:
        audit.append({"symbol":symbol, "status":str(error)})
rows = []
reference = valid.get("600519.SH")
if reference is not None:
    for symbol, close in valid.items():
        if not close.index.equals(reference.index):
            audit.append({"symbol":symbol, "status":"日期不完全一致，未比较"})
            continue
        rows.append({"symbol":symbol, **ratios(close)})
else:
    audit.append({"symbol":"600519.SH", "status":"共同日期基准不可用"})
result = pd.DataFrame(rows)
print(result.round(4).to_string(index=False))
print(pd.DataFrame(audit).to_string(index=False))
```

仅设置count=500不能保证四只股票有同样起止日期，停牌、新上市或缺数会使窗口不同。这里选择一只样本作为共同日期基准，日期不一致就报告并排除，没有向前填价或删掉个别日期来制造可比性。该严格策略可能减少可比标的，但原因透明。

500个价格约有499个日收益，远少于常见的三年Calmar观察长度。三年只是常见报告习惯，非公式硬性要求；任何区间都必须标注起止、样本数和是否覆盖完整交易日。所谓大于1较好只是经验参考，不是跨品种、跨区间的保证。

## 5. 常见问题（FAQ）

**Q：1. Sortino一定比Sharpe大吗？**

**A：** 不能保证。它们使用的分母不同，Sortino还受目标收益和下行偏差口径影响；超额收益均值为负时，缩小正分母反而会让负比率更低。应比较定义而不是预设大小顺序。

**Q：2. Calmar超过1就合格吗？**

**A：** 只能作为特定研究中的参考线。回撤是路径与样本区间的结果，短样本可能没有经历主要风险；需要同时列出CAGR、MDD、时间范围、费用和样本外表现。

**Q：3. 252为何出现在这些公式中？**

**A：** 本文按日收益用252作交易日年化因子：波动或平均收益比率常见平方根缩放，CAGR按相同约定换算年数。月频常用12，但换频时不能直接搬用日频因子。

**Q：4. 批量比较是否需要某种付费套餐？**

**A：** 所需日线深度、标的和批量调用权限以当前账号与官方说明为准。计算公式本身不依赖套餐名，不在文章中沿用历史免费额度或升级建议。

## 6. 小结

先让每个分母的含义可复核，再讨论比率高低。统一日期、收益口径和年化，并保留0分母、负收益及缺数状态，三个比率才有可能共同解释历史风险，而不是给单一排名提供虚假的确定性。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
