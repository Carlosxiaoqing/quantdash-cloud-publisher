# Python动量选股：成交额筛选、20日收益排名与多周期交集

**一句话回答：** 用当前成交额选择候选，再批量取得复权日线，计算20日收益并按降序排列，是一个可以核对每一步的动量筛选器。它筛出区间相对强势，不预测下一天收益。

## 1. 从候选池开始，而不是直接追涨幅榜

复权、请求组织与流动性是三个独立问题：除权机械跳变会扭曲收益，逐只取数会增加请求开销，流动性不足则让纸上排名与实际成交脱节。示例以全A当前快照的成交额排序，选出200只候选；这是一张当前筛选表，不能直接反过来当成过去某天可见的股票池。

```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()                                        # 读取 QUANTDASH_API_KEY
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 当前全A快照
# 用当日成交额取流动性最好的前 N 只作为候选（避免选到买不进的小票）
cand = q.sort_values("amount", ascending=False)["symbol"].head(200).tolist()
```

成交额过滤改善的是样本交易活跃度，不保证涨停时能买到，也不保证下跌时能退出。盘中amount是截至取样时点的累计金额，同一时点比较才有意义；停牌、缺值和异常报价要先检查。quantdash和pandas是示例依赖，API Key由客户端读取。

## 2. 按区间收益排名，短样本直接跳过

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

收益的分母取倒数第`lookback+1`个收盘，因此计算20个交易区间至少需要21个观测。`count=30`留有余量；不足的证券跳过，而不是把它们填成零涨幅。日期需排序、代码需唯一，若一个标的缺少name字段，应在数据映射时明确处理；若所有返回都为空，排序前也需要先检查结果是否含收益列。

历史教学记录采用的是成交额Top20候选，并非上面代码的200只。该记录的前五项为XD剑桥科45.98%、远东股份43.60%、源杰科技26.94%、兴森科技20.73%、天孚通信16.18%。它们仅说明当时那一候选集的20日排序，不是本次查询结果，不应在改成200只后继续称为新输出。

## 3. 用20日与60日交集观察持续性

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

先分别获取20日与60日排名，再按symbol合并，只保留两个收益都为正的记录，最后仍按20日收益排序。两组查询分别取40与80根，满足各自的预热需求。交集减少的是定义上“一个周期强、另一个周期弱”的样本，不保证更高收益；两个条件也会减少候选数量。

## 4. 参数口径与数据检查

| 项目 | 示例 | 需要确认的边界 |
| --- | --- | --- |
| universes | CN_Stock | 当前时点全A范围，不是历史成分表 |
| amount | 当日成交额 | 统一快照时点与币种/单位 |
| adjust | forward | 减少除权导致的收益失真 |
| lookback | 20、60 | 可扩展120等周期，但先定义问题 |
| count | 大于lookback | 要有lookback+1个有效价格 |
| ret_Nd | 期末/期初-1 | 是区间简单收益，不是年化收益 |

前复权应与数据版本一起保存；更换取数日期后，长期比较不宜只依赖未留档的重算。排名舍入到四位小数便于展示，但近似相同的收益可能出现并列，精细研究可保留原始精度后再显示。

## 5. 使用排名时最容易漏掉什么

动量存在反转，近期最强并不排除随后的剧烈回撤。分散、仓位约束和交易成本是额外的策略问题，不能靠选第一名代替。新股有效历史不足应剔除或另作定义，停复牌也可能使区间收益不具有同样的可比性。

更重要的是时间一致性。用当前快照筛选活跃证券再回测过去，已经用了当时未知的成交活跃度和存续信息。历史研究需按当时上市时间、可用成分、流动性和可交易状态重建候选池，同时承认当前接口可能缺少退市股。信号形成和下一次可执行成交之间还应有明确时序，不把收盘排名当作同价成交。

## 6. FAQ

**Q：1. 动量排名和每天的涨幅榜有什么不同？**

**A：** 动量比较20日、60日等完整区间，而不是仅比较今天。多周期共同为正可以排除一部分单日突升，但不能证明未来持续。

**Q：2. 是否应减去指数或行业的区间收益？**

**A：** 可将证券区间收益减去同一期间的宽基或行业收益，作为超额动量。比较区间和复权口径必须一致，否则相减失去含义。

**Q：3. 几百只股票同时取数怎样处理限频？**

**A：** 批量接口提供分批、并发及部分429/5xx重试处理；仍需遵守实际限额，可将长历史缓存到本地，按批组织并检查缺失返回。

**Q：4. 调用这些数据是否需要相应额度？**

**A：** 客户端需要API Key，历史、批量和股票池接口按账户实际权限使用。当前额度及费用查看官方说明，不继承固定免费数字。

## 7. 小结

把候选池、前复权区间收益与多周期交集连起来，可以得到可检查的动量筛选流程。工程上留存失败和缺样本记录，研究上区分当前筛选与历史回测，排名才不会被误当成收益承诺。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
