# Python计算CR能量指标：前日中价、非负价差与零分母处理

**一句话回答：**CR以昨日`(high+low)/2`为基准，分别累计近N条观察的`max(今日high−昨日中价,0)`与`max(昨日中价−今日low,0)`，二者相除后乘100。默认N=26；第一条没有昨日中价，至少需要27根价格。分母为0时保留不可定义状态，不能把它当成低CR候选。

## 1. “能量”是价差统计，不是真实资金或意愿

CR使用高低价相对前日中价的偏移，BR的常见定义则使用前日收盘作为参照。两者基准不同，不代表CR已经直接测量投资者心理、买卖盘或真实资金流，更不能从“更居中”的基准推导哪一个普遍更准确。

两个差值都要先截断到非负，再在窗口里求和。若直接把负值一起累加，可能互相抵消，得到另一种指标。基准也必须来自前一天，使用当日中价会改变定义，不能仍称为同一个CR实现。

## 2. 获取250根前复权日线

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY从安全运行环境读取，不展示真实密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=250,
                    adjust="forward", to_dataframe=True)


def clean_hlc(frame):
    required = ["trade_date", "high", "low", "close"]
    if frame is None or frame.empty or not set(required).issubset(frame.columns):
        raise ValueError("日线为空或缺少HLC")
    d = frame[required].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for c in ["high", "low", "close"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
        if not np.isfinite(d[c]).all() or d[c].le(0).any():
            raise ValueError("价格非正、缺失或无穷")
    if ((d["high"] < d["low"]).any() or (d["close"] < d["low"]).any()
            or (d["close"] > d["high"]).any()):
        raise ValueError("HLC区间不一致")
    return d
```

前复权用于减少公司行动的机械价格跳变对跨日比较的影响，HLC必须来自同一口径。它不保证数据没有停牌或缺行，也不表示复权曲线就是已模拟费用和分红现金的账户净值。

## 3. 完整CR及分母状态

```python
def cr(frame, n=26):
    if not isinstance(n, int) or n < 1:
        raise ValueError("n须为正整数")
    d = clean_hlc(frame)
    prior_mid = ((d["high"] + d["low"]) / 2).shift(1)
    up = (d["high"] - prior_mid).clip(lower=0)
    down = (prior_mid - d["low"]).clip(lower=0)
    up_sum = up.rolling(n, min_periods=n).sum()
    down_sum = down.rolling(n, min_periods=n).sum()
    d["CR"] = up_sum / down_sum.where(down_sum > 0) * 100
    d["down_sum"] = down_sum
    d["zero_denominator"] = down_sum.eq(0)
    return d

df = cr(raw, n=26)
print(df[["trade_date", "close", "CR", "zero_denominator"]].tail(5).to_string(index=False))
```

首行prior_mid为NaN，价差也保持NaN，不将未知方向补0。因此26个完整跨日价差需要27根HLC，头部预热缺失是正常结果，不是接口出错。请求40根常能提供一定缓冲，但若还需要长均线，必须按总预热长度再计算。

| 字段或参数 | 定义 | 使用边界 |
| --- | --- | --- |
| n | 26条跨日价差 | 记录有缺日时不等于完整市场交易日数 |
| prior_mid | 昨日最高最低均值 | 不是当日中价，也不是昨日收盘 |
| up/down | 截断到0以上的高低偏移 | 无成交量和订单归因 |
| CR | 上侧累计/下侧累计×100 | 可大于100，不是0至100概率 |
| zero_denominator | 完整窗口下侧和为0 | 本文输出NaN，另保留标记 |

下侧累计很小但仍为正时，CR可能非常大，应检查原始HLC与价格调整，而不是随意截到300。下侧和为0时，可能是只有上侧价差，也可能两侧都为0；比例本身不可定义，不用0或普通区间标签掩盖。

## 4. 均线与区间只是观察规则

```python
df["CR_ma10"] = df["CR"].rolling(10, min_periods=10).mean()
df["CR_ma20"] = df["CR"].rolling(20, min_periods=20).mean()


def cr_zone(value):
    if pd.isna(value) or not np.isfinite(value):
        return "不可判断：预热或分母异常"
    if value < 40:
        return "低比值观察区"
    if value <= 160:
        return "中间观察区"
    if value <= 300:
        return "较高比值观察区"
    return "高比值观察区"

print(cr_zone(df["CR"].iloc[-1]))
```

| 示例区间 | 本文标签 | 不能据此保证 |
| --- | --- | --- |
| <40 | 低比值 | 已筑底或将反弹 |
| 40至160 | 中间区 | 无风险或收益稳定 |
| >160至300 | 较高比值 | 未来继续走强 |
| >300 | 高比值 | 马上回落；其他约定也可能关注400附近 |

这些是经验参考，不是经本文验证的临界值。筛选≤60又是另一条候选规则，包含40至60的一部分中间区，不能都叫超卖。代码完整划分区间，也避免NaN比较都为False后误落入“正常区”。

本例MA10和MA20是普通、不平移的CR均线。传统a/b/c/d线的周期与显示偏移存在不同约定，不能把这两条线冒称已经复刻某终端。若要加入偏移，应先固定公式和方向；不得用负shift把未来指标提前搬到过去。CR26的第一条均线MA10至少需36根价格，MA20至少需46根。

## 5. 五只股票批量筛选低CR

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
batch = qd.klines.batch(codes, period="1d", count=60,
                        adjust="forward", to_dataframe=True)


def low_cr_candidates(data, symbols, closed_day, threshold=60.0):
    target = pd.Timestamp(closed_day)
    hits, audit = [], []
    for symbol in symbols:
        try:
            raw = data.get(symbol)
            if raw is None or raw.empty:
                raise ValueError("未返回日线")
            d = clean_hlc(raw)
            d = d.loc[d["trade_date"] <= target]
            if d.empty or d["trade_date"].iloc[-1].normalize() != target.normalize():
                raise ValueError("目标收盘日缺失")
            result = cr(d, 26)
            current = result["CR"].iloc[-1]
            if pd.isna(current) or not np.isfinite(current):
                raise ValueError("CR预热不足或分母不可用")
            if current <= threshold:
                hits.append({"symbol": symbol, "CR": float(current), "date": str(target.date())})
            audit.append({"symbol": symbol, "status": "valid"})
        except (ValueError, KeyError, TypeError) as exc:
            audit.append({"symbol": symbol, "status": "unavailable", "error": str(exc)})
    return pd.DataFrame(hits, columns=["symbol", "CR", "date"]), pd.DataFrame(audit)

# 仅示范参数，未执行该日筛选。
hits, audit = low_cr_candidates(batch, codes, "2026-12-10")
print(hits.to_string(index=False))
print(audit.to_string(index=False))
```

这段代码只扫描列出的五只股票，不是已经完成了全市场统计。扩展时应先取得核验过的标的池，再遵循实际权限、额度和分批要求；不能根据五股返回就声称全市场覆盖。60根对26价差有容量余量，但停牌、缺日和不足历史仍要保留失败记录。

最新日线若没完成，CR与候选也会变化。阈值判断使用完整精度，展示时再舍入；低CR、高CR都可能在价格趋势中持续，不能单独作为买卖时点。本文没有运行指标或行情代码，没有新的CR数字或候选名单。

## 6. 常见问题（FAQ）

**Q：1. CR与BR为什么不是一回事？**

**A：** CR的常见基准是前日高低均值，BR通常用前日收盘。它们比较的价差不同，但都不是直接的心理、真实资金或订单指标，不能仅凭基准“更居中”宣称普遍更优。

**Q：2. CR均线如何理解？**

**A：** 本例使用无平移MA10/20作平滑观察。传统多线的周期及偏移需单独定义，核对显示移动方向，不能靠负shift提前使用未来值，也不保证交叉具有预测效果。

**Q：3. 默认26日要多少数据？**

**A：** 26个已知跨日价差至少需要27根HLC。若再计算10或20点CR均线，需要更多预热；停牌与缺行还要另核对，不能只看请求count。

**Q：4. 批量计算需要付费吗？**

**A：** 标的、历史长度和批量范围以当前QuantDash账号及官方说明为准。不承诺固定免费数量、套餐名称或全市场调用速度。

## 7. 小结

CR的可复核实现依赖三个细节：前日中价、非负价差、完整窗口和分母状态。把均线约定、阈值边界及实际扫描范围同时写清楚，再将结果当作价格行为描述，才能避免把“能量”名称误当交易证据。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
