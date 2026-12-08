# 用Python筛“缩量企稳”：5/60日均量比、收盘区间与缺项校验

**一句话回答：** 可用近5根均量除近60根均量描述相对缩量，再用近5根收盘最高/最低减1筛出窄区间候选；这只是两个可观察的统计条件，不能证明抛压耗尽、筹码清理完成或即将上涨。

## 1. 为什么绝对成交量不足以定义缩量

同样100万手，对不同股票可能代表完全不同的活跃度。与自身历史均量比较，可以减少规模差异，但仍应确认单位、时间范围和数据质量。近5根均量与近60根均量有重叠，后一个窗口包含前一个，不是“最近5天对更早60天”的独立比较。

所谓“企稳”在本例中也很有限：只检查5根收盘价的最高/最低比值，不使用盘中high/low，不检验是否创新低，更不能直接判断卖方意愿。连续小幅下跌也可能落入窄区间，因此筛选结果只能称作低量、收盘区间较窄的候选。

本文保留5/60、至少65根、120根请求、0.6/0.05、300分块和历史示例数字，不执行取数或输出当前候选。

## 2. 定义指标与质量策略

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def dry_up_metrics(frame, closed_trade_date, short=5, long=60):
    if not 0 < short < long:
        raise ValueError("短长窗口不合法")
    if frame is None or frame.empty or not {"trade_date", "close", "volume"}.issubset(frame.columns):
        raise ValueError("日线缺失或字段不足")
    pd.to_datetime(closed_trade_date, format="%Y-%m-%d", errors="raise")
    k = frame.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k.trade_date.duplicated().any():
        raise ValueError("日期重复")
    k = k.loc[k.trade_date <= closed_trade_date].reset_index(drop=True)
    if len(k) < long + 5 or k.trade_date.iloc[-1] != closed_trade_date:
        raise ValueError("不足65根观察或缺少目标收盘日")
    volume = pd.to_numeric(k["volume"], errors="coerce").tail(long)
    close = pd.to_numeric(k["close"], errors="coerce").tail(short)
    if not np.isfinite(volume).all() or not np.isfinite(close).all():
        raise ValueError("计算窗口含无效量价")
    if (volume <= 0).any() or (close <= 0).any():
        raise ValueError("零量/负量或非正价格待核对，不作为缩量候选")
    ratio = volume.tail(short).mean() / volume.mean()
    close_range = close.max() / close.min() - 1
    return {"trade_date": closed_trade_date,
            "vol_ratio": float(ratio), "amp": float(close_range)}
```

近60根中出现零量就暂停该标的计算，是本例的保守质量策略，不代表所有零量记录都是错误。停牌可能返回零量，也可能不返回记录；仅凭65根观察不能证明没有停牌，更不等于上市65个自然日。

| 参数/字段 | 本例 | 含义与限制 |
| --- | --- | --- |
| short / long | 5 / 60 | 近5均量与包含它的近60均量 |
| 最低长度 | long+5=65 | 保留演示过滤，非上市日期证明 |
| vol_ratio | 均量比 | 与自己比，不直接跨源混单位 |
| vol_ratio阈值 | <0.6 | 示例经验条件，非普遍定律 |
| amp | 近5根收盘max/min-1 | 不是盘中振幅或“未创新低”检验 |
| amp阈值 | <0.05 | 收盘区间小于5%，不证明趋势转向 |
| 请求口径 | 120根、forward | 仍需核对实际覆盖和复权版本 |

## 3. 单股观察与300一组的批量扫描

```python
def scan(client, closed_trade_date, limit=600, chunk=300):
    quote = client.quotes.get(universes="CN_Stock", to_dataframe=True)
    if quote is None or quote.empty or "symbol" not in quote:
        raise ValueError("没有股票清单")
    if quote.symbol.isna().any() or quote.symbol.duplicated().any():
        raise ValueError("清单标识缺失或重复")
    codes = quote.symbol.astype(str).tolist()
    if limit is not None:
        codes = codes[:limit]
    hits, skipped = [], []
    for start in range(0, len(codes), chunk):
        group = codes[start:start + chunk]
        data = client.klines.batch(group, period="1d", count=120,
                                    adjust="forward", to_dataframe=True)
        if not isinstance(data, dict):
            raise TypeError("批量结果不符合分标的DataFrame约定")
        for symbol in group:
            try:
                metrics = dry_up_metrics(data.get(symbol), closed_trade_date)
                if metrics["vol_ratio"] < 0.6 and metrics["amp"] < 0.05:
                    hits.append((symbol, metrics["trade_date"],
                                 round(metrics["vol_ratio"], 3), round(metrics["amp"], 4)))
            except ValueError as error:
                skipped.append((symbol, str(error)))
    hits.sort(key=lambda row: row[2])
    return hits, skipped, len(codes)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--closed-date", required=True,
                        help="由调用者核实已收盘的交易日，YYYY-MM-DD")
    args = parser.parse_args()
    qd = QuantDash()
    single = qd.klines.get("600519.SH", period="1d", count=120,
                           adjust="forward", to_dataframe=True)
    print("单股量价观察", dry_up_metrics(single, args.closed_date))
    candidates, skipped, requested_count = scan(qd, args.closed_date)
    print("请求数", requested_count, "候选数", len(candidates), candidates[:10])
    print("跳过与缺项", skipped)
```

本例先限定600只，与历史演示规模对应；并不是已完成全市场。设置limit为None可在授权范围允许时使用全部清单，分块规模和频率仍应按实际服务限制管理。批量请求错误会向上报告，不自动无限补拉；仅遍历成功返回的字典会漏掉缺项，因此循环以请求清单为准。

调用者必须先核实目标日已经结束，代码没有猜测交易日历。最近120根不保证包含任意较早目标日前的完整预热，缺少目标日或65根有效历史就停止该标的，不拿更早末根冒充目标日。

## 4. 历史数字应怎样使用

一份标注2026-10-05的演示记录给出600519.SH均量比0.831、收盘区间1.86%。在本例阈值下，区间条件满足而0.831大于0.6，因此不命中。这是对历史数值的条件解释，不是当前行情；记录标签也不证明该自然日就是实际交易日。

同一材料记录前600只样本得到117个候选，举例920925.BJ比值0.239、301158.SZ为0.250、002828.SZ为0.261且收盘区间1.12%。这些股票和数值不作为今日名单，历史SDK号0.1.4也不作为QuantDash当前版本要求。

## 5. 为什么这不是抛压或资金身份的证据

成交量下降可能涉及交易兴趣下降、停牌影响或其他市场状态，不能直接看见“浮筹已经洗干净”。窄收盘区间也可能继续缓慢下行。未来即使出现放量突破，也仍需要独立定义与验证，不是自动确认上涨的充分条件。

若用成交额替代成交量，得到的是另一个指标：金额还包含价格变化。两者不能简单视为等价，且某些市场amount不可用。不同板块、市值和样本阶段的比值分布可能不同，阈值应在明确样本与风险约束下检验，不能为命中更多而随意调整。

## 6. 常见问题 FAQ

**Q：1. 缩量筛选与放量筛选是否互为相反信号？**

**A：** 它们描述量能的不同状态，可以作为不同研究条件，但都不能单凭成交量识别资金进出或卖压耗尽。不要把观察统计直接解释成交易方向。

**Q：2. 应当用volume还是amount？**

**A：** 本例固定volume，与自身历史的同单位数量比较。改用amount会引入价格因素，需另行定义和验证，不能直接沿用结果或认为它消除了价格影响。

**Q：3. 全市场批量扫描需要怎样的权限？**

**A：** 对整池、批量、数量和频率分别按实际账号核查。本地比值计算不访问服务，但本文未核验当前免费额度或套餐条件。

## 7. 小结

把“缩量企稳”还原成均量比和收盘区间，能让条件可计算、可复核；同时也要承认它没有观测到交易动机或未来方向。保存日期、范围和缺项，才是候选池可靠的基础。

## 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
