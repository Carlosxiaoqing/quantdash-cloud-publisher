# Python筛选N连阳：连续阳线、连涨与有限窗口审计

**一句话回答：**先用close>open定义阳线，再从末根往回统计连续True；close>昨收属于另一个“连涨”口径。批量筛选必须核对共同末日、缺数、零成交和窗口截断，连阳本身不保证后续收益。

## 1. 先把两种连续走势分开

一根低开高走的K线可能收阳，却仍低于昨收；反过来，高开低走也可能高于昨收。若研究目标是实体颜色，用开收比较；若关心每日价格变化，比较相邻收盘。不要把两种名单混作同一个信号。

| 名称 | 严格条件 | 平盘处理 |
| --- | --- | --- |
| 连阳 | close > open | 十字线中断 |
| 连涨 | close > previous close | 相等中断，首行未知 |
| 连阴/连跌 | 对应条件改为< | 相等同样中断 |

连续只描述这段价格形态，不能直接推断资金流入或“强势必涨”。小实体、低流动性和涨跌停约束必须另外观察。

## 2. 先取60根日线，再计算末端连续长度

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境提供，不打印凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def checked_prices(raw):
    if raw is None or raw.empty:
        raise ValueError("没有日线")
    k = raw.copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    k = k.sort_values("trade_date").reset_index(drop=True)
    for col in ["open", "close", "volume"]:
        k[col] = pd.to_numeric(k[col], errors="raise")
        if not np.isfinite(k[col]).all() or (k[col] < 0).any():
            raise ValueError("价格或成交量异常")
    if (k[["open", "close"]] <= 0).any().any():
        raise ValueError("价格必须为正")
    return k

k = checked_prices(qd.klines.get("600519.SH", period="1d", count=60,
                      adjust="forward", to_dataframe=True))
k["is_yang"] = k["close"] > k["open"]
k["is_up"] = (k["close"] > k["close"].shift()).astype("boolean")
k.loc[0, "is_up"] = pd.NA

def current_streak(flags):
    total = 0
    for flag in reversed(list(flags)):
        if pd.isna(flag) or not bool(flag):
            break
        total += 1
    return total

print("末根日期", k["trade_date"].iloc[-1])
print("连阳", current_streak(k["is_yang"]))
print("连涨", current_streak(k["is_up"]))
```

current_streak只从最后一个观察向前走，遇到False或缺失即停止。它不会跳过中间的失败日。连涨的第一个价格没有昨收，因此保留未知；将NaN比较结果直接当False虽然常见，也应明确其语义。

## 3. 全市场按300只分批，保留未检查原因

```python
def scan_yang(target_day, n=3, count=10, chunk=300):
    if not 1 <= n <= count:
        raise ValueError("n必须在已请求根数之内")
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = snapshot["symbol"].dropna().drop_duplicates().tolist()
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for start in range(0, len(symbols), chunk):
        part = symbols[start:start+chunk]
        try:
            data = qd.klines.batch(part, period="1d", count=count,
                                  adjust="forward", to_dataframe=True)
        except Exception as error:
            audit.extend({"symbol":s, "status":type(error).__name__} for s in part)
            continue
        for symbol in part:
            try:
                frame = checked_prices(data.get(symbol))
                frame = frame.loc[frame["trade_date"] <= target]
                if len(frame) < n or frame["trade_date"].iloc[-1] != target:
                    raise ValueError("样本不足或末日未对齐")
                if (frame["volume"].tail(n) <= 0).any():
                    raise ValueError("窗口内有零成交量，需核对交易状态")
                streak = current_streak(frame["close"] > frame["open"])
                if streak >= n:
                    mean_volume = frame["volume"].tail(n).mean()
                    hits.append({"symbol":symbol, "streak":streak,
                        "left_censored":streak == len(frame),
                        "last_volume_above_n_mean":bool(frame["volume"].iloc[-1] > mean_volume)})
                audit.append({"symbol":symbol, "status":"checked"})
            except Exception as error:
                audit.append({"symbol":symbol, "status":str(error)})
    columns = ["symbol", "streak", "left_censored", "last_volume_above_n_mean"]
    result = pd.DataFrame(hits, columns=columns)
    if not result.empty:
        result = result.sort_values(["streak", "symbol"], ascending=[False, True])
    return result, pd.DataFrame(audit)

# target_day应是已经完成且已核实的共同交易日。
# result, audit = scan_yang("2026-12-11", n=3)
# print(result.head(10)); print(audit["status"].value_counts())
```

这里示范N=3、count=10，仅请求近期窗口以控制数据量。若窗口10根全为阳，实际连阳可能超过10根，left_censored为真，此时长度是下界而非精确总长。需要精确长度时扩大窗口，不能凭10根数据宣称历史连续长度。

当前标的池不等于历史时点标的池，以上扫描用于指定末日的观察，不可直接用于历史策略评估。批量接口的权限、容量和限频以实际账号为准，300只不是无条件安全的请求上限。

## 4. 量能过滤的真实含义和边界

last_volume_above_n_mean比较末日成交量与包含末日在内的近n根均量，不是“每天都比前一天放量”。若要求逐日递增，可单独检查volume.tail(n).diff().iloc[1:] > 0，但这是新的、更严格条件。均量过滤只补充形态描述，不证明更高收益。

日线应在收盘且数据更新后使用，盘中未完成K线的阴阳会变化。停牌导致缺观察或平价零量，需要真实交易状态与日历核验；跳过零量并不能证明其余日期完全连续。新股不足N根要报告不足，不能填价凑样本。

前复权主要缓和跨日公司行动的机械断点。同一天开收通常受同一正因子调整，阴阳关系并不会因此翻转；不能声称不复权就必然出现伪阴阳。一字涨停若open=close，严格close>open为假。是否另加涨幅、换手、实体长度或排除一字板，要作为独立规则公布。

## 5. 常见问题（FAQ）

**Q：1. 连阳和连涨为何不是同一回事？**

**A：** 前者以当天开盘为基准，后者以昨天收盘为基准。低开后收涨但仍未回到昨收时，会出现阳线与负日收益并存；必须先选定要研究的口径。

**Q：2. 怎样统计连阴或连跌？**

**A：** 分别使用close<open和close<close.shift(1)，再交给同一个末端计数函数。昨收缺失、价格相等和无有效交易数据的情况仍需显式处理中断。

**Q：3. 这里为什么采用前复权？**

**A：** 是为了跨日价格研究时减少公司行动断点的影响，并保持样本口径一致。它不是改变单日阳线判定的魔法，也不自动等于含现金分红的完整组合收益。

**Q：4. 全市场扫描需要什么权限？**

**A：** 需要账号能读取CN_Stock标的池与所需日线，并满足batch容量和调用额度。具体范围以当前官方说明和账号授权为准，不沿用固定免费数量或套餐结论。

## 6. 小结

N连阳筛选的顺序应是定义、日线校验、末端计数和覆盖审计。保留有限窗口下界与未对齐标的，才能解释名单为什么产生；量能或实体过滤只能作为附加条件，不能替代交易成本与可成交性研究。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
