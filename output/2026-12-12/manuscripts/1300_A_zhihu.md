# 连阳等于连续上涨吗？用Python区分K线实体与昨收收益

**一句话回答：**不一定。连续收阳比较每天的收盘和开盘，连续上涨则比较本日收盘和昨收；相同的一组日线可能得到不同长度。用批量日线筛选时，还必须把观察不足和停牌缺日与真正的条件中断区分开。

## 1. 先问你要统计的到底是哪种“涨”

“低开后收回来一些”可以是一根阳线，却不代表相对昨日盈利。单凭颜色数天数，回答不了连续持有收益的问题。因此本文把阳线形态和跨日收益分开，并保留一套可以分别替换条件的Python流程。

阳线是close>open，阴线是close<open；连涨使用close>前一收盘，连跌反向。等号不属于任何严格上涨条件。第一行没有昨收，不能凭空补一个价格。所有这些比较都是历史价格观察，不是对明日走势的概率保证。

## 2. 从一只股票理解“当前”长度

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

算法倒序读取标志，第一处不成立就停；它计算的是紧贴末端的连续段，而不是整个窗口里阳线总数。一段先跌后涨的60根日线，即使总共有40根阳线，也可能只有末尾2连阳。若全部请求数据都成立，计数被窗口截住，只能解释为至少这么长。

## 3. 把定义带到市场名单时，先统一截止日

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

扫描使用CN_Stock当前名单、每块300只、默认10根日线及至少3连阳。遇到失败不是默默消失，而是放进audit；缺数据不等于未入选。代码只要求返回末日一致，尚不能证明中间没有漏交易日，严谨的连续交易日判定还需外部日历和停牌状态。

如果要比较“连涨”，需要先取得至少N+1个有效价格，且核对公司行动与复权。不要只把列名换掉却仍仅拿N根价格。当前截面的名单也不应伪装为历史当日可见的完整投资范围。

## 4. 名单可以描述什么，不能说明什么

末日成交量高于近n日均量，和逐日放量是两个测试。前者允许中间某天缩量；后者要求相邻成交量持续递增。无论用哪种，筛出的都只是满足规则的样本，不能直接下“更强、更值得买”的结论。

| 现象 | 应怎样解释 |
| --- | --- |
| 十字星 | 开收相等，严格连阳中断 |
| 一字涨停 | 可能开收相等，并非必然阳线，且成交受限 |
| 缺少交易日 | 先核对停牌或漏数，不直接拼接为连续交易日 |
| 10根全阳 | 已知至少10根，真实起点可能更早 |
| 日内尚未收盘 | 当前颜色未定，不能当完成日线 |

复权要服务于比较目标：同日开收通常共同缩放，不会因此改变阳线符号；跨日昨收比较才更容易受除权断点影响。复权价也不是对所有策略都适用的真实成交价。

## 5. 常见问题（FAQ）

**Q：1. 为什么看着收阳，账户当天仍可能亏损？**

**A：** 因为阳线只意味着收盘高于当天开盘；若股票大幅低开，收盘即使回升仍可能低于上一收盘。颜色与隔夜持有的价格变化基准不同。

**Q：2. 把上涨条件反过来就能看连续下跌吗？**

**A：** 可以复用计数器，但要分别定义阴线与跨日下跌，并保持相等中断、首个昨收未知的约定。样本缺口不能简单当作另一个有效价格。

**Q：3. 前复权会把阴线变阳线吗？**

**A：** 在同日开收采用同一正调整因子的常见情况下不会。使用前复权是为了统一价格序列并减少跨日机械跳变，不是为了修改蜡烛实体的方向。

**Q：4. 扫描所有股票是否有固定免费范围？**

**A：** 本文不假定固定额度。标的池、批量根数、历史深度和请求频率都受当前账号权限约束，先确认可读范围，再观察覆盖审计。

## 6. 小结

先说清“涨”以谁为基准，再让程序按同一规则处理所有样本。连续形态、量能条件、可交易性和历史收益属于不同层次；能保留未知与截断信息的名单，比一个看似完整却混淆口径的排名更便于复核。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
