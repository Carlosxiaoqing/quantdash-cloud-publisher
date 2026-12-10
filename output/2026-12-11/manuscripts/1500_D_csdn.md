# Python把多只股票对齐成宽表：日期并集、严格pivot与缺失收益处理

**一句话回答：**将每只股票的唯一交易日期设为索引，再按列合并，或把长表按`trade_date×symbol`严格pivot，可得到价格宽表。原始缺失应保留；收益计算明确使用`pct_change(fill_method=None)`，不把缺价默认变成零收益。日期并集也不等于权威市场交易日历。

## 1. 行数相同也可能日期错位

多只股票各取250根，可能由于停牌、上市日、缺数据或不同末日，对应不同日期。直接按第1行、第2行拼在一起，会把不同交易日错误地比较，污染相关性、组合风险和轮动输入。

正确的键是日期与标的，不是位置。先确保每个键唯一，再讨论共同日期或缺失填充。已有长表里如果同一日期、同一股票出现两条不同价格，自动求平均并不能证明得到了一条真实行情。

## 2. 批量读取与逐股检查

```bash
python -m pip install quantdash pandas numpy
# 运行环境安全提供 QUANTDASH_API_KEY，不显示真实凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(codes, period="1d", count=250,
                       adjust="forward", to_dataframe=True)


def valid_close_series(frame):
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("缺少该标的日线")
    d = frame[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise").dt.normalize()
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期空缺或同日多条，先确定冲突规则")
    d["close"] = pd.to_numeric(d["close"], errors="raise").astype(float)
    observed = d["close"].dropna()
    if not np.isfinite(observed).all() or observed.le(0).any():
        raise ValueError("有非正或无穷价格")
    return d.sort_values("trade_date").set_index("trade_date")["close"]

series, audit = {}, []
for symbol in codes:
    try:
        series[symbol] = valid_close_series(data.get(symbol))
        audit.append({"symbol": symbol, "status": "returned",
                      "observed_prices": int(series[symbol].notna().sum())})
    except (ValueError, TypeError, KeyError) as error:
        series[symbol] = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
        audit.append({"symbol": symbol, "status": "unavailable", "error": str(error)})
```

失败标的保留空列与审计，而不是从结果里悄悄消失。已有记录中的真实空值也保留为NaN；价格0或无穷不能伪装成一个正常收盘。前复权要求各股票各自口径一致，不代表不同股票的绝对价格可以直接比较估值。

## 3. 两种建表方式在唯一键条件下等价

```python
closes = pd.DataFrame(series).reindex(columns=codes).sort_index()
print(closes.tail(3))
print("宽表形状:", closes.shape, "缺失单元:", int(closes.isna().sum().sum()))

parts = [s.rename("close").rename_axis("trade_date").reset_index().assign(symbol=symbol)
         for symbol, s in series.items() if len(s)]
if parts:
    long = pd.concat(parts, ignore_index=True)
    if long.duplicated(["trade_date", "symbol"]).any():
        raise ValueError("长表键重复，不能静默聚合价格")
    pivoted = long.pivot(index="trade_date", columns="symbol", values="close")
    pivoted = pivoted.reindex(index=closes.index, columns=codes).sort_index()
else:
    pivoted = pd.DataFrame(index=closes.index, columns=codes, dtype=float)
print("两种路径数值一致:", closes.equals(pivoted))
print(pd.DataFrame(audit).to_string(index=False))
```

`pivot_table`默认可以对重复键聚合，例如均值；这里改用严格pivot并主动拒绝重复，避免把不一致行情平均掉。若业务确实需要聚合，应先定义它为什么合理，比如分钟合成日线的OHLC规则，而不是让默认参数替你做决定。

逐列合并形成的是“这些标的出现过的日期并集”。所有标的在某个真实交易日都缺行情时，那天不会出现在并集里，所以不能称它已经是完整市场日历。若有经过核验的交易日索引，可显式reindex，并把新出现的NaN作为待核对缺口。

```python
union_days = closes.index
closes = closes.reindex(union_days).sort_index()
print("各标的缺失观察数:")
print(closes.isna().sum().to_string())
# 若已从可信来源准备verified_sessions，可显式closes.reindex(verified_sessions)。
# 不使用自然日date_range来假装交易日历。
```

## 4. 先分类缺失，再决定能不能沿用旧价

| 缺失背景 | 价格表默认处理 | 若用于账户估值 |
| --- | --- | --- |
| 上市前 | 保留NaN，不填0或未来价 | 没有可持有标的，不伪造估值 |
| 已核验停牌 | 保留原始NaN | 可另定旧价估值规则，但不代表能交易 |
| 退市后 | 保留NaN | 需按真实退出、清算等规则处理，不无限沿用 |
| 数据源漏数 | 保留并报告 | 应回补和核验，不把漏数当停牌 |

bfill用更晚观察回填早期空值，会把未来信息搬到过去，不适合作为历史回测价格输入。ffill只用旧观察，虽然不直接引用未来，但也不是任何场景都安全：它会把停牌或漏数段变成零收益，可能压低波动和扭曲相关性，甚至在退市后创造长期静止的虚拟资产。

如确需旧价估值，可在独立副本中使用经过核验的逐格允许矩阵与最大长度；原始表保留不动。下面函数假定allow_carry来自真实状态资料，而不是仅从“这里缺价”猜停牌。

```python
def carry_for_valuation(prices, allow_carry, max_gap=1):
    if not allow_carry.index.equals(prices.index) or not allow_carry.columns.equals(prices.columns):
        raise ValueError("允许矩阵必须与宽表完全对齐")
    if allow_carry.isna().any().any() or not isinstance(max_gap, int) or max_gap < 1:
        raise ValueError("允许矩阵不能缺值，最大沿用长度需为正整数")
    candidate = prices.ffill(limit=max_gap)
    permitted = allow_carry.eq(True)
    return candidate.where(prices.notna() | permitted)
```

首次有效价格之前即使允许矩阵错误设True，ffill也没有历史值可用，不会向前凭空制造上市前价格；但这不能替代正确上市、退市与停牌状态。估值沿用与交易可执行性仍要分开，不能因为估值表有数字就允许订单成交。

## 5. 收益和共同样本不做隐式填充

```python
rets = closes.pct_change(fill_method=None)
common_prices = closes.dropna(how="any")
common_returns = rets.dropna(how="any")
print("完整共同价格日期数:", len(common_prices))
print("完整共同收益日期数:", len(common_returns))
valid = rets.notna().astype(int)
pair_counts = valid.T.dot(valid)
print("逐对收益共同观察数:")
print(pair_counts.to_string())
if len(common_returns) >= 2:
    common_cov = common_returns.cov()
    print(common_cov)
else:
    print("共同收益不足，不能输出有意义的共同样本协方差")
```

缺失当天与紧接其后的收益可能都是NaN，因为相邻两次价格缺一个就不能算单期收益。不要先把价格dropna压缩日期再pct_change，否则可能把跨多天的变化当成单日。pandas不同版本的默认填充行为曾有差异，显式fill_method=None更易复核。

按所有标的完整的共同收益样本计算协方差，能统一日期，但也会丢弃大量观察，并可能因新股加入或缺数模式产生选择偏差，不是普遍“更稳”的保证。逐对删除会保留更多数据，却让不同相关系数来自不同区间，矩阵还可能不适合直接用于某些组合运算；应同时报告逐对样本数和矩阵性质。

本文没有执行批量取数、对齐或协方差计算，没有展示新的宽表和相关性结果。对于真实研究，还要保存价格调整快照、可投资股票池与时点可知的上市/退市信息，避免用今天的存续股票推断整个历史市场。

## 6. 常见问题（FAQ）

**Q：1. 为什么不应使用bfill？**

**A：** 它用后面的有效价格填前面的空值，历史模型会提前知道后来才出现的信息。即使不保证每次都抬高回测收益，它也会破坏时间可知性。

**Q：2. dict逐列合并和pivot哪个好？**

**A：** 日期和标的键唯一、字段口径一致时，两条路径都能形成同一宽表。已有长表用严格pivot方便；重复键必须先解释，不让pivot_table默认平均掩盖冲突。

**Q：3. 不同上市日期怎样对齐？**

**A：** 上市前保留NaN，不补0或未来值。共同样本分析要报告实际起止与样本损失，必要时事先固定研究股票池与区间，不能把dropna当成无偏处理保证。

**Q：4. 批量读取需要哪些权限？**

**A：** 以当前QuantDash账号的标的、历史长度和批量范围为准。本文不承诺固定免费数量或套餐门槛，先核对实际返回与覆盖再扩大范围。

## 7. 小结

价格宽表的可靠性来自唯一日期键、可解释的缺失和明确的收益间隔。保留原始NaN、区分日期并集与权威日历、拒绝未来填充，再报告共同样本的损失，才适合成为组合与相关性研究的输入。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
