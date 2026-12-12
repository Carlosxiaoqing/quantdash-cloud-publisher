# Python筛选52周新高：排除当日、固定250日窗口并保留未覆盖清单

**一句话回答：**把最新已收盘价格与此前250根日线的最高价比较，并用同日成交额过滤；全市场股票池只是当前范围，足够历史、统一复权、固定目标日和批量错误记录，才让“52周新高”这个名称与实际计算一致。

## 1. 先固定“新高”的严格定义

这里的比较是最新收盘≥此前250根日线high的最大值，不包含当日high；相等算触及，若要求严格突破，应改为大于。它和“盘中最高价创新高”“最高收盘价创新高”是三种不同筛选。52周约250个交易日只是惯用近似，本文精确定义为250根有效日线；若要自然日期往前52周，应使用带日期边界的区间。

窗口必须真的拥有前250根加当前1根。只拿60根的新股就称52周新高，或者把260根请求全部历史都取最大，都会造成名称与计算不一致。260是请求根数，不是给非交易日留空行；接口日线通常按已存在交易记录返回，还需核对缺失记录和停牌处理。

## 2. 股票池与字段先留快照

| 快照列 | 常见含义 | 注意事项 |
| --- | --- | --- |
| symbol | 带市场后缀的代码 | 去重并保存请求范围 |
| ext.name | 名称 | 若版本字段不同需映射，不假定name在顶层 |
| last_price | 观察时点最新价 | 不直接混入收盘日线筛选 |
| amount | 快照成交额 | 本实现筛选采用目标日线的amount |
| ext.change_pct | 涨跌幅小数 | 0.03展示为3%，按文档核对单位 |
| ext.turnover_rate | 换手率小数 | 不与百分数字符串混用 |

全市场可能是数千只标的，但5561行18列之类形状只是历史演示，不能当当前固定规模。本次没有请求股票池。CN_Stock范围也需按服务说明确认，不应从名称推断任何时点都覆盖所有上市、退市或特殊证券。

## 3. 完整实现：固定历史窗口与分批任务

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
COLUMNS = ["symbol", "trade_date", "close", "hist_high", "amount", "is_new_high"]

def week52_high_screen(symbols, expected_date, lookback=250, near=0.0, min_amount=5e7):
    if lookback < 1 or not 0 <= near < 1 or min_amount < 0:
        raise ValueError("invalid screen parameters")
    batch = qd.klines.batch(symbols, period="1d", count=max(260, lookback+1),
                            adjust="forward", to_dataframe=True)
    rows, issues = [], []
    for sym in symbols:
        try:
            frame = batch.get(sym)
            if frame is None or len(frame) < lookback+1:
                raise ValueError("not enough history for the declared lookback")
            d = frame.copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            d = d.sort_values("trade_date").reset_index(drop=True)
            if d.trade_date.duplicated().any():
                raise ValueError("duplicate date")
            if d.trade_date.iloc[-1].date() != pd.Timestamp(expected_date).date():
                raise ValueError("last date does not match completed target day")
            for col in ["high", "close", "amount"]:
                d[col] = pd.to_numeric(d[col], errors="coerce")
            v = d[["high", "close", "amount"]].tail(lookback+1)
            if not np.isfinite(v.to_numpy()).all():
                raise ValueError("missing or infinite value")
            if (v[["high", "close"]] <= 0).any().any() or (v.amount < 0).any():
                raise ValueError("invalid price or amount")
            if (v.close > v.high).any():
                raise ValueError("close above high")
            previous_high = float(d.high.iloc[-lookback-1:-1].max())
            last = d.iloc[-1]
            rows.append({"symbol": sym, "trade_date": str(last.trade_date.date()),
                         "close": float(last.close), "hist_high": previous_high,
                         "amount": float(last.amount),
                         "is_new_high": bool(last.close >= previous_high*(1-near))})
        except (ValueError, KeyError, TypeError) as exc:
            issues.append({"symbol": sym, "error": str(exc)})
    table = pd.DataFrame(rows, columns=COLUMNS)
    hit = table.loc[table.is_new_high.astype(bool) & (table.amount >= min_amount)]
    return hit.sort_values("amount", ascending=False), issues

def run_full_market(expected_date, min_amount=5e7, near=0.0, batch_size=150):
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    pool = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    if pool is None or pool.empty or "symbol" not in pool:
        raise ValueError("universe unavailable")
    symbols = pool.symbol.dropna().drop_duplicates().tolist()
    pieces, issues = [], []
    for i in range(0, len(symbols), batch_size):
        hits, errors = week52_high_screen(symbols[i:i+batch_size], expected_date,
                                          near=near, min_amount=min_amount)
        pieces.append(hits)
        issues.extend(errors)
    result = pd.concat(pieces, ignore_index=True) if pieces else pd.DataFrame(columns=COLUMNS)
    return result.sort_values("amount", ascending=False), pd.DataFrame(issues)

# 示例未运行：
# pool = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
# print(pool[["symbol", "ext.name", "last_price", "amount"]].head())
# hits, errors = run_full_market(expected_date="YYYY-MM-DD")
```
批量请求整体异常不会被记录成零命中；应保存真实错误并中断该批次，单只数据问题则进入issues。空结果仍保留列结构，避免空concat报错，也不会把没拿到数据说成市场没有新高股票。目标日必须是已经结束的交易日，整数日期或特殊时间格式需要按接口明确解析。

## 4. near与流动性过滤怎样解释

near=0使用close≥hist_high；near=0.02时，下限变成历史高点的98%，也会包含已经突破高点的股票。若只想看“尚未突破但接近”，应额外加close<hist_high，不把near名单误称纯突破前清单。比较用未舍入值，展示时再处理小数。

min_amount=5e7是5000万元示意门槛，必须先确认amount确实以元计，不能把手、股或千元混入。成交额达标不保证下一开盘能成交，也不代表突破后必涨。可以在研究中加入风险约束、基本面或止损，但不能直接从筛选结果生成买入承诺。

## 5. 当前筛选与历史回测不是一回事

前复权便于减少除权断层对价格比较的影响，但需要记录调整口径和快照；新高规则依赖历史数据是否完整。当前池不含已退市证券可能形成幸存者偏差，跳过不足250根的新股只保证窗口足够，不能消除退市样本缺失。回测必须另外获取当时的股票池与信息可得时点。

按100至200个代码试批，150只是示例，不保证不会触发限频。实际限额、重试和并发行为要确认SDK版本与账号设置，并保存批次检查点；缓存增量数据可减少重复读取。不能承诺内置429重试一定存在或一定成功。若改为半年，应明确lookback如125，而非只改count后仍比较250根。全市场、历史深度及费用需实际核验。

## 6. 常见问题（FAQ）

**Q：1. 为什么与行情软件的新高名单不同？**

**A：** 不只看复权，还要比对新高是收盘还是最高价、窗口是否含当日、250根还是自然52周、相等是否算突破，以及目标日与缺失数据。统一定义后再逐股定位。

**Q：2. 可以筛接近新高但还没突破吗？**

**A：** near=0.02允许价格达到历史高点98%以上，但默认也包括已突破项。若只要接近未突破，请同时要求close<hist_high，并保留未舍入价格比较。

**Q：3. 全市场会很慢或被限频吗？**

**A：** 有可能。批量接口与150分批能组织工作，不能保证额度或速度；按实际限额设置间隔和有界重试，记录失败，缓存日线做增量更新。

**Q：4. 全市场股票池与历史日线是否免费？**

**A：** 取决于实际账户的范围、历史深度和调用限制。这里未验证现行服务价格，也不把少量示例的可用性推广到全市场。

## 7. 小结

可信的新高清单应把定义写死：此前多少根、比较什么价格、何时可得、哪些股票未覆盖。固定窗口和交易日，保留错误与流动性单位，才能把强势候选与可交易收益清楚区分。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
