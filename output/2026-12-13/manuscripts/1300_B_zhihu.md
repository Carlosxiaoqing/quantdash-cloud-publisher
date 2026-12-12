# 个人需要分钟数据，为什么不一定是在找Level-2？

**一句话回答：**想看走势、最新价格和前五档，与想研究逐笔委托和排队是不同需求。分钟K线是时间聚合，五档是可见盘口快照；无论轮询多快，都不能凭它们完整重建交易所逐笔或队列产品。

## 1. 先写研究问题，再选数据名字

如果问题是5分钟内价格如何变化，可以从分钟K线开始；如果问题是当前买卖前几档有多少挂单，五档快照可以提供部分信息；如果要知道每笔委托及队列先后，就需要不同的信息产品。不能把“更实时”与“更深层”当同一个维度。

这里使用的QuantDash入口包括klines、intraday、quotes和depth。它的五档不被扩写成十档或逐笔。Level-2具体包含哪些内容，仍要看市场、产品规范、终端与许可，不是一个脱离合同的统一包。

## 2. 用代码看见可见盘口，也保留不知道的部分

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境提供，不输出真实凭证。
```

```python
from quantdash import QuantDash
import numpy as np
qd = QuantDash()

k5 = qd.klines.get("600519.SH",period="5m",count=48,
                    adjust="none",to_dataframe=True)
if k5 is None or k5.empty:
    print("历史分钟为空，核对权限与日期")
else:
    print(k5.tail(3)[["trade_time","open","high","low","close","volume"]])
today = qd.klines.intraday("600519.SH",to_dataframe=True)
print("分时返回数",0 if today is None else len(today))
# 还需按实际时间戳排序、确认返回交易日及末根是否完成。

def visible_book(depth):
    result = {}
    totals = {}
    for side in ["bid","ask"]:
        prices = np.asarray(depth[side+"_prices"],dtype=float)
        volumes = np.asarray(depth[side+"_volumes"],dtype=float)
        if len(prices) != len(volumes) or len(prices) > 5:
            raise ValueError("本例五档结构与实际响应不一致")
        if not np.isfinite(prices).all() or not np.isfinite(volumes).all():
            raise ValueError("盘口存在非有限值")
        if (prices < 0).any() or (volumes < 0).any() or ((prices == 0)&(volumes > 0)).any():
            raise ValueError("盘口价量异常")
        mask = prices > 0
        result[side] = list(zip(prices[mask].tolist(),volumes[mask].tolist()))
        totals[side] = float(volumes[mask].sum())
    denominator = totals["bid"]+totals["ask"]
    result["visible_imbalance"] = (totals["bid"]-totals["ask"])/denominator if denominator > 0 else None
    return result

book = visible_book(qd.depth.get("600519.SH"))
print("可见买档",book["bid"],"可见卖档",book["ask"])
ratio = book["visible_imbalance"]
print("可见档位委比", "不可定义" if ratio is None else f"{ratio:+.2%}")
```

示例保留了5m48根、当天分时与五档三个入口，核心是看清返回对象。48根不意味着完整最近一天，分时根数也不固定；实际起止日期、缺分钟与末根完成状态需要另查。

深度里可能有零价空档，没有有效挂单时委比不可定义。即使得到+80%的可见委比，也只是这一刻前几档数量偏向某侧，不等于80%上涨概率，且不能把挂单数量未经核对就改成股、手或金额。

## 3. 为什么五档不能替代队列和逐笔

| 观察 | 可以说明 | 不能说明 |
| --- | --- | --- |
| 买一挂单较大 | 当前可见一档数量较多 | 委托是否会撤、你的队列位置 |
| 最新价等于涨停价 | 同口径时点价格在限制价 | 全天封住、下一笔一定成交 |
| 分钟成交量 | 该周期聚合后的量 | 每笔成交时间与先后 |
| 快照发生变化 | 两时点状态不同 | 变化全部来自成交 |

快照刷新曾有约3秒的历史描述，但刷新周期、网络传输、缓存与终端显示共同影响体验。不能用这句话保证当前端到端时延，也不能靠加快轮询获得不存在的逐笔事件。

## 4. 个人可用和价格必须逐项确认

分钟与五档的具体历史长度、标的、容量和使用方式，应按账号当前范围核对。Level-2可从相应授权渠道询问，但个人能否获得、能否程序导出及如何计费，不能一概而论；终端展示权也不自动包含再分发权。

对照AkShare等其他入口时，也要看具体接口和授权，不以是否收费直接判断稳定性。跨除权日的原始分钟价格需要明确调整方案，跨市场还要另核对时区与交易时段。先做字段需求清单和小样本验收，再决定是否需要更细数据，不能凭“大家都够用”替别人作结论。

## 5. 常见问题（FAQ）

**Q：1. 这里能拿交易所逐笔和十档吗？**

**A：** 本文所用SDK范围不包括这些Level-2内容。需要时应寻找许可覆盖实际用途的专门产品，并核对字段、导出方式与报价，不从五档接口猜出额外能力。

**Q：2. 看封单是不是五档就能完全解决？**

**A：** 五档可以展示某一时点可见买卖量，配合同日限制价可描述价格位置；但不能证明全天封板、排队结构或实际成交机会。要支持哪种结论，决定了还缺什么数据。

**Q：3. 个人分钟查询需要支付多少？**

**A：** 本篇没有当前价格或固定免费数量的依据。可读范围、历史深度与额度以账号及官方说明为准，任何价格判断都不应由历史套餐名称直接推导。

## 6. 小结

数据不是越细就自动越适合，而是要与问题的信息要求一致。把可见状态、时间聚合和事件序列明确区分，并记录权限和样本限制，才能避免买错数据或过度解读一个快照。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
