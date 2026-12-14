# Python跳空扫描与当日回补统计：快照、复权与样本口径

**一句话回答：** 用`open/prev_close-1`衡量开盘相对昨收的跳变，再用当日low或high是否触及昨收，统计当日回补。这个定义可直接计算，但不等于所有技术分析中的“全天价格区间不重叠缺口”，更不能把日后回补标签用于当天交易。

## 1. 把“缺口”先写成明确条件

本文使用开盘跳空口径：今天开盘与前一交易日收盘比较。阈值3%用于当前扫描，2%用于历史示例，二者不能混作同一个样本。严格的高低价区间缺口需要另外比较两日high/low，不应在名称相似时直接替换定义。

难点通常不在除法，而在昨收基准、除权和交易事件。实时快照里的prev_close与软件的除权参考价口径要确认；历史日线则保持open、high、low、close复权一致。停牌复牌后的跳变和一字板，应当视为带有特殊成交条件的事件。

## 2. 当前快照扫描：先去掉无效价格

```python
import pandas as pd
from quantdash import QuantDash

def scan_gap_today(threshold=0.03):
    qd = QuantDash()  # 读取 QUANTDASH_API_KEY
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 全 A 快照
    q = q[(q["prev_close"] > 0) & (q["open"] > 0)].copy()
    q["gap_pct"] = q["open"] / q["prev_close"] - 1               # 跳空幅度
    up = q[q["gap_pct"] >= threshold]                           # 高开跳空
    return up.sort_values("gap_pct", ascending=False)[
        ["symbol", "ext.name", "prev_close", "open", "last_price", "gap_pct"]
    ]

gap_up = scan_gap_today(0.03)
print("今日高开 >= 3% 只数:", len(gap_up))
print(gap_up.head().to_string(index=False))
```

quantdash和pandas是示例依赖，QUANTDASH_API_KEY由客户端读取。筛选先要求昨收和开盘为正，再算gap_pct，降序排列高开候选。`ext.name`是示例返回的名称列，实际环境需检查字段展平形式，不能在列名缺失时默默显示错误名称。

若扫描低开，把比较条件改成`gap_pct <= -threshold`。当前CN_Stock返回范围随市场变化，本文不保证固定证券数量；全市场池的权限也需实际账户满足。集合竞价、盘前和开盘后取到的open含义可能不同，保存快照时间有助复核。

## 3. 历史日线统计当日是否触及昨收

```python
def gap_fill_stats(symbol, count=250, thr=0.02):
    qd = QuantDash()
    df = qd.klines.get(symbol, period="1d", count=count,
                       adjust="forward", to_dataframe=True)
    df = df.sort_values("trade_date").reset_index(drop=True)
    df["prev_close"] = df["close"].shift(1)
    df["gap_pct"] = df["open"] / df["prev_close"] - 1

    up = df[df["gap_pct"] >= thr]
    dn = df[df["gap_pct"] <= -thr]
    up_filled = up[up["low"] <= up["prev_close"]]     # 高开当天回补
    dn_filled = dn[dn["high"] >= dn["prev_close"]]    # 低开当天回补
    return {
        "symbol": symbol, "bars": len(df),
        "up_gaps": len(up), "up_filled_sameday": len(up_filled),
        "down_gaps": len(dn), "down_filled_sameday": len(dn_filled),
    }

for s in ["600519.SH", "000001.SZ"]:
    print(gap_fill_stats(s, count=250))
```

高开样本以low不高于昨收为“当日回补”，低开则以high不低于昨收判断。代码返回数量，不直接返回概率；计算频率时须分别用高开数和低开数作分母，分母为零应报告无样本，而非回补率0%。第一根历史K线没有前日收盘，因此无法用本窗口判断它是否跳空。

历史教学记录在600519.SH的250日样本内有2次不低于2%的高开，其中1次当天触及昨收；4次低开均未当日回补。样本极少，不能推出稳定的50%或0%长期概率；这里未新取数，也未复跑该统计。

## 4. 关键字段和比较基准

| 字段/参数 | 示例定义 | 边界 |
| --- | --- | --- |
| prev_close | 快照昨收/历史收盘shift(1) | 与除权参考口径核对 |
| open | 本交易日开盘 | 缺失和零值不参与除法 |
| threshold/thr | 3%扫描、2%历史示例 | 改阈值会改变事件总体 |
| adjust=forward | 前复权日线 | OHLC一致，仍需事件核查 |
| low/high | 当天极值 | 只能判断触及，不证明成交 |
| count=250 | 取数根数 | 单票事件稀少，不等于大样本 |

## 5. 从事件计数到可信统计

除权除息的机械跳变不能直接解释成情绪变化。历史用一致前复权口径，实时扫描则应核验当日参考昨收与除权事件，可结合`qd.klines.ex_factors`等信息逐日标注；不是见到负跳空就认定市场恐慌。

一字涨停开盘高跳并不意味着能买到，长期停牌后复牌也不能和普通交易日混作同类样本。若研究“N日内回补”，需明确事件日、后续窗口、未回补的观察截止和重复事件规则。后续价格属于标签，不能泄漏进事件发生时的筛选或成交判断。

多证券、长历史可以增加样本，却仍需考虑板块制度和时间分组，避免只在最有利的阈值上报告结果。日线极值表示价格曾触及某水平，不保证限价单排队成交，更不包含费用和滑点。

## 6. FAQ

**Q：1. 怎样只看创业板或科创板？**

**A：** 扫描后可按代码前缀区分，例如300/301与688；正式使用应核对交易所和板块信息，避免将前缀筛选当成永久完整的分类规则。

**Q：2. ETF、港股和美股能沿用公式吗？**

**A：** 可研究CN_ETF、HK_Stock、US_Stock等对应池，但交易日、时区、价格调整和交易制度不同。港美市场的价格限制与A股不能简单等同，阈值分布需要重新评价。

**Q：3. 为什么和行情软件的跳空幅度不一致？**

**A：** 先比较昨收是实际昨收还是除权参考，再核对复权口径、日期及快照时点。跨除权日混用调整和未调整价格，容易制造不属于市场交易的跳变。

**Q：4. 当前扫描和历史日线需要哪些权限？**

**A：** 有效API Key及相应股票池、市场和历史接口权限是前提，额度及费用以当前官方说明为准，不以历史免费数量或套餐作保证。

## 7. 小结

先定义开盘跳空，再核实昨收和复权，最后统计同一时间窗口内的回补事件。数量、样本频率、未来标签和可执行交易是不同层次，不能用同一个“回补概率”概括所有结果。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
