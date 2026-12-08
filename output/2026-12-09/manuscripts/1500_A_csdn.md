# MACD零轴上金叉扫描：300只样本、批量日线与收盘时点校验

**一句话回答：** 先取得CN_Stock证券清单，再批量读取120根前复权日线，筛选相邻两根DIF/DEA刚发生上穿且当前DIF>0的标的；必须明确已收盘交易日、样本范围和缺项，不能把前300只演示写成已经完成全市场选股。

## 1. 把筛选条件写成可复核的布尔表达式

本例的条件只有两个：上一根DIF不高于DEA、当前根DIF高于DEA；以及当前DIF大于0。前者表示一次向上交叉，后者表示快EMA高于慢EMA。它们不是“价格一定进入上升趋势”或“信号一定更可靠”的证明。

手动翻看全市场难以稳定复现，所以把清单、取数、指标和筛选分开保存。批量接口可以减少重复调用代码，但相对循环的速度取决于数据规模、并发、缓存和服务条件，本文没有实际测量，不声称快一个量级。

下面保留12/26/9、120根、最低40根、前300只及历史5个候选的示例信息。实际代码未执行，不产生今天的选股结论。

## 2. 获取清单，显式限定演示范围

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if quotes is None or quotes.empty or "symbol" not in quotes.columns:
    raise ValueError("没有可核查的股票清单")
if quotes.symbol.isna().any() or quotes.symbol.duplicated().any():
    raise ValueError("清单存在缺失或重复证券")
symbols = quotes["symbol"].astype(str).head(300).tolist()
data = qd.klines.batch(symbols, period="1d", count=120,
                       adjust="forward", to_dataframe=True)
print("清单记录数", len(quotes), "本次请求标的数", len(symbols))
```

前300只取决于本次返回顺序，不是随机样本，更不是所有A股。历史“5000多只”的描述不应成为固定清单数量。若用于历史回测，今天的CN_Stock清单也不是历史时点的成分股集合，须另外处理退市与幸存者偏差。

## 3. 实现DIF与DEA，说明EMA初始化

```python
def macd(close, fast=12, slow=26, signal=9):
    if not 0 < fast < slow or signal < 1:
        raise ValueError("MACD参数不合法")
    fast_line = close.ewm(span=fast, adjust=False, min_periods=fast).mean()
    slow_line = close.ewm(span=slow, adjust=False, min_periods=slow).mean()
    dif = fast_line - slow_line
    dea = dif.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return dif, dea
```

`adjust=False`使用递归形式，不保证与所有行情软件逐点一致；首值、预热和缺失规则仍需统一。120根和40根下限是本例的观察设置，不是EMA已经完全收敛的数学证明。较长历史可能改变窗口起点附近的数值，接近交叉边界时尤其需要关注。

| 项目 | 本例约定 | 应核验什么 |
| --- | --- | --- |
| 证券范围 | CN_Stock返回清单前300只 | 清单日期、顺序与覆盖 |
| 日线 | 120根、forward | 真实日期、复权和缺失 |
| 参数 | fast/slow/signal=12/26/9 | EMA种子与预热一致 |
| 金叉 | DIF前值≤DEA前值，当前> | 两根都有效且已经结束 |
| 零轴过滤 | 当前DIF>0 | 是均值关系，非收益保证 |
| 最低记录 | 40根 | 只是跳过过短样本 |

## 4. 先确认目标日已收盘，再扫描交叉

示例日期沿用历史演示标签，实际运行必须由调用者确认目标交易日已经收盘。接口没有在这里被赋予一个猜测的交易日历方法。

```python
def screen(mapping, requested, closed_trade_date):
    pd.to_datetime(closed_trade_date, format="%Y-%m-%d", errors="raise")
    hits, skipped = [], []
    for symbol in requested:
        k = mapping.get(symbol)
        required = {"trade_date", "close"}
        if k is None or k.empty or not required.issubset(k.columns):
            skipped.append((symbol, "日线缺失或字段不足"))
            continue
        k = k.copy()
        k["trade_date"] = k["trade_date"].astype(str)
        k = k.sort_values("trade_date").reset_index(drop=True)
        if k.trade_date.duplicated().any():
            skipped.append((symbol, "日期重复"))
            continue
        k = k.loc[k.trade_date <= closed_trade_date].reset_index(drop=True)
        if len(k) < 40 or k.trade_date.iloc[-1] != closed_trade_date:
            skipped.append((symbol, "样本不足或目标日未返回"))
            continue
        close = pd.to_numeric(k["close"], errors="coerce")
        if not np.isfinite(close).all() or (close <= 0).any():
            skipped.append((symbol, "价格无效，不自动填补"))
            continue
        dif, dea = macd(close)
        if pd.concat([dif, dea], axis=1).tail(2).isna().any().any():
            skipped.append((symbol, "有效预热不足"))
            continue
        golden = dif.iloc[-2] <= dea.iloc[-2] and dif.iloc[-1] > dea.iloc[-1]
        above_zero = dif.iloc[-1] > 0
        if golden and above_zero:
            hits.append({"symbol": symbol, "trade_date": closed_trade_date,
                         "DIF": float(dif.iloc[-1]), "DEA": float(dea.iloc[-1])})
    return hits, skipped


TARGET_CLOSED_DATE = "2026-10-09"  # 日期示例，运行前核实并换成实际已收盘交易日
hits, skipped = screen(data, symbols, TARGET_CLOSED_DATE)
print("零轴上金叉候选数", len(hits), "前8条", hits[:8])
print("缺项及跳过原因", skipped)
```

最近120根不保证覆盖目标日前120根。把一个较早目标日从最近窗口里切出来后，可用预热可能不足，应如实跳过，不能把这段代码当作任意历史区间下载器。目标日匹配也不能自动证明收盘完成，收盘确认是调用前提。

若将筛选结果用于交易回测，收盘后的信号应安排在之后的可执行时点，例如下一开盘；不能将它回填到同一天更早的价格。

## 5. 全市场扩展需要分块与缺项管理

```python
def fetch_in_chunks(client, requested, chunk_size=200):
    if chunk_size < 1:
        raise ValueError("分块大小必须为正")
    collected = {}
    for start in range(0, len(requested), chunk_size):
        block = requested[start:start + chunk_size]
        result = client.klines.batch(block, period="1d", count=120,
                                      adjust="forward", to_dataframe=True)
        if not isinstance(result, dict):
            raise TypeError("批量结果不符合分标的DataFrame契约")
        for symbol in block:
            if symbol in result:
                collected[symbol] = result[symbol]
    return collected
```

扩展时可评估每块200至500个标的，但实际规模应服从权限和频次；上述函数遇到调用异常会停止，不无限重试，也不把失败块当成空股票池。返回后仍用完整请求清单核对缺失，不能只遍历成功字典。

一份标注2026-10-09的历史演示记录，在前300只中得到5个候选：600351.SH、603686.SH、600977.SH、300018.SZ、601018.SH。这是历史案例，不是本文新计算结果，也不能保证目前再次调用仍得到这5只。历史SDK标记0.1.4不作为QuantDash当前安装版本依据。

## 6. 常见问题 FAQ

**Q：1. 为什么还要要求DIF在零轴上？**

**A：** 它把候选限定为快EMA高于慢EMA时出现的交叉。去掉条件可能增加候选，但不能仅凭数量推断质量；是否改善研究结果，需要相同样本和成本下验证。

**Q：2. 能把300只扩展为整个A股池吗？**

**A：** 可在实际授权允许时使用完整清单并分块取数，同时核对缺项、日期和频率。全市场数量随时间变化，当前股票池也不能直接用于无偏的历史回测。

**Q：3. 整池和批量取数的权限怎样确认？**

**A：** 按当前账户对universes、批量、市场和数量的授权核查。本文未验证免费范围或套餐条件，单只验证与整池规模也不应混为一谈。

## 7. 小结

MACD扫描需要保留范围、日期、指标定义和缺项记录。把“当前发生上穿”和“DIF为正”写清楚，再说明数据在何时已经可知，才能让候选列表成为可追溯的研究输出。

## 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
