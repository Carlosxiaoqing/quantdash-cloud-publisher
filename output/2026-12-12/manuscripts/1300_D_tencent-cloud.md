# Python做放量选股：排除当日均量、统一截止日与全局排序

**一句话回答：**用末日成交量除以前N根完整日线的平均成交量，排除当日即可得到日线放量倍数。以N=20、倍数≥2为示例筛选时，应检查至少21根观察、均量零值、停复牌和共同末日；放量不直接证明资金流向或下一日涨跌。

## 1. 日线放量和盘中量比不是同一个指标

这篇讨论收盘后的全天成交量。常见盘中“量比”通常把当前每分钟成交量与过去若干日每分钟均量比较，必须考虑已经交易的时间；如果午间把半天累计量直接除以完整日均量，得到的比值与这里不同。

| 参数 | 本文默认 | 统计含义 |
| --- | --- | --- |
| n | 20 | 先前n个观察的均量窗口 |
| k | 2.0 | 当前量至少为基准两倍 |
| 其他阈值参考 | 1.5或3.0 | 需事先定义并样本外验证 |
| count | max(30,n+1) | 确保包含当前观察和基准窗口 |
| 基准 | 不含当日 | 避免当日大成交量抬高自身分母 |

排除当日不是为了保证“预测有效”，只是明确相对历史基准的测量。对同一股票，量单位在整个窗口保持一致时会在比值中抵消；若接口或公司行动导致单位定义改变，就不能直接比较。

## 2. 从倍数到全市场筛选的完整实现

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY在运行环境中安全配置。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def volume_ratio(volume, n=20):
    if n < 1 or len(volume) < n+1:
        return np.nan
    sample = pd.to_numeric(volume.tail(n+1), errors="raise")
    if not np.isfinite(sample).all() or (sample < 0).any():
        return np.nan
    baseline = sample.iloc[:-1].mean()
    return float(sample.iloc[-1]/baseline) if baseline > 0 else np.nan

def volume_surge_screen(symbols, target_day, count=30, n=20, k=2.0):
    if count < n+1 or not np.isfinite(k) or k <= 0:
        raise ValueError("根数不足或阈值错误")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    rows, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            frame = data.get(symbol)
            if frame is None or frame.empty:
                raise ValueError("空日线")
            d = frame[["trade_date", "volume", "close"]].copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("日期异常")
            d = d.sort_values("trade_date")
            d = d.loc[d["trade_date"] <= target]
            if len(d) < n+1 or d["trade_date"].iloc[-1] != target:
                raise ValueError("样本不足或末日未对齐")
            close = pd.to_numeric(d["close"].tail(2), errors="raise")
            if not np.isfinite(close).all() or (close <= 0).any():
                raise ValueError("价格异常")
            ratio = volume_ratio(d["volume"], n)
            if not np.isfinite(ratio):
                raise ValueError("均量为零或成交量异常")
            change = 100*(close.iloc[-1]/close.iloc[-2]-1)
            rows.append({"symbol":symbol, "vol_ratio":ratio,
                         "chg_pct":float(change), "surge":ratio >= k})
            audit.append({"symbol":symbol, "status":"checked"})
        except Exception as error:
            audit.append({"symbol":symbol, "status":str(error)})
    result = pd.DataFrame(rows, columns=["symbol","vol_ratio","chg_pct","surge"])
    hits = result.loc[result["surge"] == True].copy()
    if not hits.empty:
        hits = hits.sort_values(["vol_ratio", "symbol"], ascending=[False, True])
    return hits, pd.DataFrame(audit)

def run_full_market(target_day, n=20, k=2.0):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    parts, audits = [], []
    for i in range(0, len(symbols), 150):
        group = symbols[i:i+150]
        try:
            hit, audit = volume_surge_screen(group, target_day,
                                             count=max(30,n+1), n=n, k=k)
            parts.append(hit); audits.append(audit)
        except Exception as error:
            audits.append(pd.DataFrame({"symbol":group, "status":type(error).__name__}))
    hits = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["symbol","vol_ratio","chg_pct","surge"])
    if not hits.empty:
        hits = hits.sort_values(["vol_ratio", "symbol"], ascending=[False, True])
    return hits, pd.concat(audits, ignore_index=True) if audits else pd.DataFrame()

# 仅在目标交易日的完整日线已经可用时运行。
# hits, audit = run_full_market("2026-12-11", n=20, k=2.0)
# print(hits.head(20).round(2)); print(audit["status"].value_counts())
```

函数先对数字和日期做结构检查，空表和零均量保留审计原因。列表没有命中时返回有列的空表，不因concat空集合失败。所有块合并后再全局降序排列，而不是让前150只股票的结果永远排在前面。筛选使用原始精度，round只用于展示。

## 3. 涨跌幅、停复牌和标的覆盖怎样一起看

chg_pct给出相邻收盘价变化，与放量倍数共同描述价格与交投；“放量上涨就是抢筹”“放量下跌就是出货”都超出了这两列能够证明的范围。每一笔成交同时有买方与卖方，需要订单和交易者等额外信息才能研究更具体的资金行为。

新股历史不足会被排除，停牌后复牌可能让近期均量偏低，进而产生很高倍数。仅检查len>=n+1不能识别复牌首日，代码也没有伪装成已经验证连续交易；需要真实交易日历和停复牌状态追加筛查。观察日期缺口不能随意用0或前值填成完整样本。

当前CN_Stock名单适合当前截面观察，但不是历史时点完整股票名单。150只分块只用于管理请求，限频、重试等待和容量仍依赖真实服务约束；批次失败会被记录，不能把失败标的说成未放量。

## 4. 空名单、阈值和复权的边界

小样本没有达到2倍很正常，但也要先查看audit，确认它是全部成功检查后的无命中。全市场无候选同样是合法结果，不能为得到文章里的数字去降低阈值或换样本。

示例日线请求采用forward供涨跌幅比较，但价格复权不意味着成交量自动变成某种“复权量”。成交量采用接口实际定义，需保证当前和基准期间单位一致。1.5、2、3倍都不是通用买入线；高波动、流动性不足、涨跌停和冲击成本都可能限制实际交易。

## 5. 常见问题（FAQ）

**Q：1. 这是行情软件的量比吗？**

**A：** 本文是完整当日总量/过去20个日线观察均量。软件盘中量比常按每分钟速度和过去5日等窗口计算，时间归一和样本范围不同，不能直接拿两个数值对表。

**Q：2. 倍数阈值如何选？**

**A：** 2是明确的教学起点，1.5或3会产生不同候选集合。应按标的范围与研究目标预先设定，用多阶段、样本外数据检查，不以一次筛选结果反推最好阈值。

**Q：3. 几只股票都没有命中是否说明代码有错？**

**A：** 不一定，放量事件可能没有发生。先确认成功覆盖数量、末日一致性和基准可定义，再解释空名单；扩大范围也不能保证一定命中。

**Q：4. 全市场扫描需要什么数据授权？**

**A：** 需要当前可读的标的池、日线和批量接口额度。具体以账号权限及官方现行说明为准，不继承旧套餐名、免费数量或升级号召。

## 6. 小结

放量倍数的核心是可比较的基准，而不是给成交量贴上资金意图标签。排除当日、处理零值、统一末日和保存覆盖审计后，名单才说明哪些样本满足同一规则；是否交易仍需另行研究。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
