# 成交量很低、价格横着走，能否证明“缩量企稳”？

**一句话回答：** 可以把低量与窄收盘区间定义成明确候选条件，却不能据此证明抛压耗尽；本文用5/60根均量比<0.6和5根收盘max/min-1<5%进行筛选，保留停牌、缺失、收盘日和样本范围检查，不把名单变成买入建议。

## 1. 先分清观察到的现象和解释

如果一只股票近期成交量降到自己的较低水平，而收盘价格变化不大，我们能够直接观察到的是量和价的统计状态。“想卖的人都卖完了”“马上要变盘”则是另一层推断，不能从这两个数值直接证明。

使用相对均量有其合理性：100万手对不同股票的含义不同。但近5根均量与近60根均量有重叠，长期窗口包含近期窗口，不是用一个完全独立的早期基准。价格条件也仅来自收盘，不包含盘中高低价，更没有保证不再创新低。

下面保留完整单股与批量实现，用明确的数据边界讨论这种候选，而不使用未经验证的当前行情或收益结果。

## 2. 给“低量”和“区间窄”写下具体定义

| 观察项 | 本文约定 |
| --- | --- |
| 近期窗口 | 5根日线 |
| 参考窗口 | 60根日线，包含最近5根 |
| 比值 | 近期均量/参考均量，要求<0.6 |
| 价格范围 | 5根收盘最高/最低-1，要求<0.05 |
| 历史长度 | 至少65根观察，保留演示过滤设置 |
| 取数 | 120根前复权日线 |
| 观察日期 | 必须是调用者确认已经收盘的目标交易日 |

65根不是65个自然日，也不自动证明没有停牌。下面对近60根零量采用“先核查、暂不入选”的保守策略，不把暂停交易造成的低量算成理想候选。

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np


def measure(frame, closed_day, short=5, long=60):
    if not 0 < short < long:
        raise ValueError("观察窗口设置不合理")
    if frame is None or frame.empty or not {"trade_date", "volume", "close"}.issubset(frame.columns):
        raise ValueError("没有完整量价记录")
    pd.to_datetime(closed_day, format="%Y-%m-%d", errors="raise")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("需要处理重复日期")
    k = k.loc[k.trade_date <= closed_day].reset_index(drop=True)
    if len(k) < long + 5 or k.trade_date.iloc[-1] != closed_day:
        raise ValueError("目标日缺失或观察长度不足65根")
    quantities = pd.to_numeric(k.volume, errors="coerce").tail(long)
    prices = pd.to_numeric(k.close, errors="coerce").tail(short)
    if not np.isfinite(quantities).all() or not np.isfinite(prices).all():
        raise ValueError("近期计算区间存在无效值")
    if (quantities <= 0).any() or (prices <= 0).any():
        raise ValueError("出现零量、负量或非正价格，暂不筛选")
    return {"trade_date": closed_day,
            "vol_ratio": float(quantities.tail(short).mean() / quantities.mean()),
            "amp": float(prices.max() / prices.min() - 1)}
```

这不是交易所标准“日振幅”公式，变量amp在此只表示多根收盘价格区间。若把它改为high/low或加入“未创新低”，就已经改变策略条件，不能继续沿用同一份历史命中数字。

## 3. 单只观察之后，再扩大到清单

```python
def build_pool(client, closed_day, limit=600, chunk=300):
    snapshot = client.quotes.get(universes="CN_Stock", to_dataframe=True)
    if snapshot is None or snapshot.empty or "symbol" not in snapshot:
        raise ValueError("股票池读取未完成")
    if snapshot.symbol.isna().any() or snapshot.symbol.duplicated().any():
        raise ValueError("证券标识不完整或重复")
    codes = snapshot.symbol.astype(str).tolist()
    if limit is not None:
        codes = codes[:limit]
    pool, unavailable = [], []
    for offset in range(0, len(codes), chunk):
        group = codes[offset:offset + chunk]
        tables = client.klines.batch(group, period="1d", count=120,
                                      adjust="forward", to_dataframe=True)
        if not isinstance(tables, dict):
            raise TypeError("返回结构不是分标的DataFrame字典")
        for symbol in group:
            try:
                values = measure(tables.get(symbol), closed_day)
                if values["vol_ratio"] < 0.6 and values["amp"] < 0.05:
                    pool.append((symbol, values["trade_date"],
                                 round(values["vol_ratio"], 3), round(values["amp"], 4)))
            except ValueError as error:
                unavailable.append((symbol, str(error)))
    pool.sort(key=lambda value: value[2])
    return pool, unavailable, len(codes)


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser()
    cli.add_argument("--closed-date", required=True, help="已确认收盘的交易日YYYY-MM-DD")
    options = cli.parse_args()
    qd = QuantDash()
    daily = qd.klines.get("600519.SH", period="1d", count=120,
                          adjust="forward", to_dataframe=True)
    print("单只观察", measure(daily, options.closed_date))
    pool, unavailable, requested_count = build_pool(qd, options.closed_date)
    print("请求标的", requested_count, "候选数量", len(pool), pool[:10])
    print("不完整记录", unavailable)
```

默认前600只、每组300是演示范围，不能称为已经扫完所有A股。若在授权允许下改用完整清单，可设limit为None，同时管理真实频率和分块错误。接口调用失败会中断并报告，不会自动无限重试；某一标的缺失则独立留在unavailable。

已收盘日期需要外部可信的交易日与时间核实，本文没有编造SDK日历方法。仅有目标日期字符串不证明收盘完成；最近120根窗口也不保证覆盖任意早期日期的65根预热。

## 4. 用历史示例解释阈值，而不是给出今天名单

材料中一份标注2026-10-05的演示，记录600519.SH均量比0.831、收盘区间1.86%。按本例条件，价格区间足够窄，但均量比没有低于0.6，所以不命中。这个标签不能当成已核实的交易日，更不是本文新取得的行情。

同一历史记录的前600只扫描有117个候选，列举920925.BJ为0.239、301158.SZ为0.250，002828.SZ为0.261且区间1.12%。保留这些数值，是为了说明条件如何解释；不能据此声称重新执行会得到同样名单。历史SDK标记0.1.4也不转换成当前QuantDash版本要求。

## 5. 哪些结论仍然没有被证明

低量不直接证明卖压枯竭，也不识别资金身份。窄收盘区间可能继续下移，甚至在少量交易下形成不稳定价格。后续放量突破可以作为另一个待检验条件，却不能让此前信号自动获得正确性。

换成成交额也不是原样替代：amount包含成交价格变化，用它作比值会得到不同指标，且部分市场可能没有可用成交额。不同板块与市值的分布差异，也可能使统一0.6和5%阈值产生不同筛选效果。

如果研究要使用未来的放量确认，应明确等待确认之后才能作决定，不能将事后知道的突破回填为此前的成功候选。本文没有交易执行或收益计算，不能评价这组条件的实际获利能力。

## 6. 常见问题 FAQ

**Q：1. 它是不是“放量上涨”的反面买点？**

**A：** 两者可以作为量能状态的不同研究入口，但都没有直接观测资金意图。是否形成买点还需要独立规则、时序和风险检验，不应把词语对称当成逻辑证明。

**Q：2. 成交量与成交额做比值有什么差别？**

**A：** 本例volume在同一单位下与自身历史比较，amount还包含价格影响。更换字段就要重新验证分布、阈值和可用性，不能继续声称结果等价。

**Q：3. 全市场筛选是否有固定免费额度？**

**A：** 需要查看当前账号对股票池、批量、数量和频率的实际权限。本文没有核验收费范围，本地计算与远端取数也应分开判断。

## 7. 小结

一个有用的候选池应说明自己观察了什么，也说明没有证明什么。把均量比、收盘区间、日期和缺失写清楚，才能避免将量价描述包装成交易动机或未来方向。

## 8. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
