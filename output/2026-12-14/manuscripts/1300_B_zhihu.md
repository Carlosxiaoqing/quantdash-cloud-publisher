# 涨幅榜之外，怎样用Python判断股票的区间相对强弱？

**一句话回答：** 相对强弱榜能告诉你一段时间谁涨得更多，却不能告诉你谁接下来一定更强。要让这张榜有研究价值，先弄清复权、候选池和成交活跃度，再计算名次。

## 1. 为什么先问哪些股票有资格比较

强弱判断之前，先统一可比条件。下面用当前全A快照按交易金额选200只活跃证券，再取日线比较区间表现。价格要复权，请求尽量批量化，但这都无法使今天的候选名单自动成为过去可见的信息。

```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()                                        # 读取 QUANTDASH_API_KEY
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 当前全A快照
# 用当日成交额取流动性最好的前 N 只作为候选（避免选到买不进的小票）
cand = q.sort_values("amount", ascending=False)["symbol"].head(200).tolist()
```

选择成交活跃的股票只是减少部分流动性问题：涨跌停和停牌依然可能阻止交易。盘中金额会持续积累，所以同榜数据应来自一致时点。运行环境需要quantdash和pandas，凭据通过环境变量提供。

## 2. 二十日强弱如何变成一张排序表

```python
def momentum_rank(symbols, lookback=20, count=30):
    qd = QuantDash()
    bt = qd.klines.batch(symbols, period="1d", count=count,
                         adjust="forward", to_dataframe=True)   # 返回 {symbol: DataFrame}
    rows = []
    for s, df in bt.items():
        df = df.sort_values("trade_date")
        if len(df) < lookback + 1:
            continue
        ret = df["close"].iloc[-1] / df["close"].iloc[-1 - lookback] - 1   # N 日区间收益
        rows.append({"symbol": s, "name": df["name"].iloc[-1], "ret_Nd": round(float(ret), 4)})
    res = pd.DataFrame(rows).sort_values("ret_Nd", ascending=False).reset_index(drop=True)
    res.insert(0, "rank", range(1, len(res) + 1))
    return res

rank = momentum_rank(cand, lookback=20, count=30)
print(rank.head(10).to_string(index=False))
```

观察20个区间需要21个价格点，这是count必须大于lookback的原因。排序日期后，代码跳过历史太短的证券。还应为缺少name、重复日期和完全空返回保留检查分支，不能把缺数据解释成收益为零。

有一组历史示例只取成交额前20只，其前五名曾显示XD剑桥科45.98%、远东股份43.60%、源杰科技26.94%、兴森科技20.73%、天孚通信16.18%。这些是当时20日样本的记录；本文没有重新取数，扩大候选池后不能沿用它们充当计算结果。

## 3. 短期强势与中期强势能否同时成立

```python
def multi_period(symbols):
    r20 = momentum_rank(symbols, lookback=20, count=40).rename(columns={"ret_Nd": "r20"})
    r60 = momentum_rank(symbols, lookback=60, count=80).rename(columns={"ret_Nd": "r60"})
    m = r20.merge(r60[["symbol", "r60"]], on="symbol")
    # 要求 20 日与 60 日动量都为正 → 更稳的强势
    strong = m[(m["r20"] > 0) & (m["r60"] > 0)].sort_values("r20", ascending=False)
    return strong

print(multi_period(cand).head(10).to_string(index=False))
```

多周期并不是把20日收益再计算一次：它分别查询40和80根数据，按代码合并20日、60日结果。筛选要求两期都上涨，输出仍以短期涨幅排序。筛得更少不等于筛得更准，是否有用还须独立检验。

## 4. 参数口径与数据检查

| 项目 | 示例 | 需要确认的边界 |
| --- | --- | --- |
| universes | CN_Stock | 当前时点全A范围，不是历史成分表 |
| amount | 当日成交额 | 统一快照时点与币种/单位 |
| adjust | forward | 减少除权导致的收益失真 |
| lookback | 20、60 | 可扩展120等周期，但先定义问题 |
| count | 大于lookback | 要有lookback+1个有效价格 |
| ret_Nd | 期末/期初-1 | 是区间简单收益，不是年化收益 |

若要在以后复核这张榜，保存的不应只有名次，还应包括取数时点、复权方式和价格样本。展示时四位小数可能掩盖微小差异，排序与显示精度可以分开处理。

## 5. 使用排名时最容易漏掉什么

持续上涨和未来安全并不是同一件事，动量回撤时往往很急。排名未解决分散、费用和仓位管理；新股与停牌股也未必具有相同长度的可比历史，必须在筛选规则中说明。

真正回测时，应重新构造每个历史时点能看到的名单。今天的成交额、今日仍上市的证券，都不能倒灌到过去；仅按上市日期过滤仍补不回已经退市的股票。收盘才能确定的排名，也不能被假定在同一个收盘价无摩擦成交。

## 6. FAQ

**Q：1. 已经有涨幅榜，为什么还计算动量？**

**A：** 单日榜容易受一次事件支配；区间排名把视角拉到数周或数月。叠加两个周期是在研究持续性，并不是消灭反转风险。

**Q：2. 所谓相对强弱一定要对照大盘吗？**

**A：** 在同一候选池横向排收益已经是一种相对比较；若关心超额表现，再扣除同区间基准收益。行业不同还应留意暴露差异。

**Q：3. 做全市场排名需要怎样组织请求？**

**A：** 尽量以批量查询替代逐只请求，同时保留失败清单和缓存。SDK针对部分429/5xx作重试并不意味着无限并发，服务端配额仍须遵守。

**Q：4. 使用批量和全市场接口有哪些权限前提？**

**A：** 凭据从环境变量读取，具体历史范围、批量规模和universes权限以当前账户和官方说明为准，不能把过往套餐作为今日承诺。

## 7. 小结

一张强弱榜首先是一份定义清楚的比较结果。它的价值来自比较对象和日期都可解释，而不是把过去涨得多直接等同于未来值得买。先固定样本时点，再看排名与反转风险。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
