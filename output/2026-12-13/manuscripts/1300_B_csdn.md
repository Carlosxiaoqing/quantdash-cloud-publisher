# 分钟线和Level-2怎么区分：Python五档盘口与可见委比示例

**一句话回答：**分钟线描述一段时间的聚合量价，Level-2涉及更细的委托、成交或深度产品，二者不是同一种数据。这里的SDK提供分钟、快照与五档盘口，不把五档或高频轮询包装成交易所逐笔与完整队列。

## 1. 四种信息层次分别能回答什么

| 数据层次 | 能看到的有限信息 | 不能据此恢复 |
| --- | --- | --- |
| quotes快照 | 最新价、涨跌幅等某时点状态 | 两次更新之间的全部事件 |
| 分钟K线 | 周期内开高低收及量额聚合 | 每一笔成交顺序和委托队列 |
| depth五档 | 买卖最多各五档的可见价量 | 十档、逐笔委托、队列明细 |
| 授权Level-2产品 | 具体合同约定的更深/逐笔数据 | 不超出对应市场产品规范和许可 |

“分钟级”是采样周期，“Level-2”是行情产品和信息深度，频率相近也不能互换。某个快照历史描述约3秒刷新，不代表端到端延迟恰好3秒，更不等于连续逐笔推送。

## 2. 先取分钟与五档，正确处理可见档位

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

分钟5m48根是约240标称分钟的数量级，不能确认完整一天；intraday返回也需检查日期、时区和未完成K线。深度数组必须把同一侧价格和数量按位置配对，不能排序价格后忘记同步数量。

委比只使用本次可见有效档位，买卖数量单位应相同。无挂单时分母为0，不能填成0后说多空平衡；挂单随撤单或新增快速变化，静态委比也不是实际成交方向或预测概率。

## 3. 个人渠道与成本按产品拆开核对

历史/当日分钟、实时快照和五档可通过对应行情接口申请使用，具体可得范围、延迟与容量以当前权限为准。Level-2则应寻找具有相应交易所授权、且许可覆盖用途的数据方或券商终端；不能笼统说个人一概买不到，也不能凭终端能看就认为程序可以导出或转售。

| 需求 | 本篇路径 | 成本与权利核对点 |
| --- | --- | --- |
| 历史分钟 | klines.get周期参数 | 深度、更新、回溯与调用额度 |
| 当日走势 | intraday | 日期语义、交易时段和缓存 |
| 五档 | depth.get | 可见档数、快照时点与数量单位 |
| 逐笔/十档/队列 | 授权范围内的专门产品 | 终端/账户/数据使用许可、导出和展示范围 |

收费可能与产品、终端或授权用途有关，本文没有当前报价。选择前先列研究真正需要的事件与时序，不能以“多数个人够用”替代需求验证。

## 4. 封板与交易路径的限制

最新价等于同日limit_up，加上买一可见挂单，可以描述某一时点的价格和盘口，但不能证明全天未开板、挂单可成交，或你的委托排队位置。若研究队列和逐笔撤单，需要五档快照以外的证据。

分钟线跨除权日拼接要明确价格调整；当日无事件也不等于数据没有漏数。两次快照之差可能同时混入成交、撤单与新委托，不能直接当成交量。是否需要更细数据，应由具体研究问题和授权范围决定，而不是为了追求标签升级。

## 5. 常见问题（FAQ）

**Q：1. QuantDash是否提供Level-2，价格多少？**

**A：** 本篇功能边界是分钟、快照和五档，不包含交易所逐笔、十档或完整委托队列。Level-2需另向具备相应用途授权的渠道确认产品与报价，不在这里推测费用。

**Q：2. 封板研究一定要Level-2吗？**

**A：** 取决于要验证的结论。某时点价格及可见买一挂单可由五档与限制价描述，完整排队结构、逐笔事件和可成交判断则不能由此保证；不把数据层次直接变成交易建议。

**Q：3. 分钟数据有固定的免费范围吗？**

**A：** 历史长度、标的、频率和批量能力以当前账号权限及官方说明为准。不保留旧套餐名、免费数量或升级号召，也不从一次成功推断无限可用。

## 6. 小结

先定义问题所需的信息粒度，再选择能合法取得的字段与时间范围。把分钟聚合、五档可见量和逐笔队列分开，正确保留空档与未知，就不会让一个简单盘口指标承担它没有提供的市场信息。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
