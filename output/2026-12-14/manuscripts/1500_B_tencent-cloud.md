# 跨市场日历对齐：共同日期、收益区间与收盘信息时点

**一句话回答：** A股、美股和港股不能按行号对齐。可先比较共同日期与自然时间区间，再明确收益覆盖的区间和收盘先后；日期inner join解决键匹配，却不自动消除休市跨度、单股停牌与跨时区前视。

## 1. 日期错位之外，还有信息可见性

春节、国庆、感恩节及各市场其他假期不同，250根日线覆盖的起止自然日也不同。若直接截取同样长度并相减，就会把不同日期当成同一天。更隐蔽的是同名交易日并不同时收盘：A股收盘时，同一当地日期的美股往往尚未开盘。

本文先保留一套日期连接教学流程，再明确它能证明什么、不能证明什么。依赖quantdash与pandas，凭据从QUANTDASH_API_KEY读取。三只证券仅作数据样本，不构成完整交易所日历。

## 2. 获取三地日线并检查观察到的日期

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

a  = qd.klines.get("600519.SH", period="1d", count=250, to_dataframe=True)   # A 股
us = qd.klines.get("AAPL.US",   period="1d", count=250, to_dataframe=True)   # 美股
hk = qd.klines.get("00700.HK",  period="1d", count=250, to_dataframe=True)   # 港股

cal_a, cal_us, cal_hk = set(a["trade_date"]), set(us["trade_date"]), set(hk["trade_date"])
print("A 交易日:", len(cal_a), "US:", len(cal_us), "HK:", len(cal_hk))
```

`trade_date`表示该市场的本地交易日。单只股票有数据，可以证明它在该日期有对应记录；缺数据却不必然证明市场休市，可能是停牌、接口缺失、历史范围不足等原因。严谨市场日历应结合官方日历、宽基或多证券样本，而不是从一只股票的缺行直接推断。

## 3. 先裁共同起止区间，再比较集合

```python
lo = max(min(cal_a), min(cal_us), min(cal_hk))
hi = min(max(cal_a), max(cal_us), max(cal_hk))
fa = {d for d in cal_a if lo <= d <= hi}
fu = {d for d in cal_us if lo <= d <= hi}

print("A 开市但美股休市:", sorted(fa - fu)[:6])
print("美股开市但 A 股休市:", sorted(fu - fa)[:6])
```

比较之前还应统一trade_date的数据类型，处理空样本与重复日期。代码lo、hi同时考虑三地范围，fa、fu只对A/US作差；如果要完整三市场分析，还应将HK裁到同一范围再求交集和差集。

历史教学窗口曾出现A开/US休约6日、US开/A休约16日，三地共同交易日约230。它们不是固定年历常数，也不是本次重新取数的结果。11月感恩节、圣诞附近与国庆附近都可能造成差异，但具体日期和年份必须逐项核对，不能把无年份列表当成通用休市表。

## 4. 按日期inner join的实际含义

```python
la = a[["trade_date", "close"]].rename(columns={"close": "a_close"})
lu = us[["trade_date", "close"]].rename(columns={"close": "us_close"})

merged = pd.merge(la, lu, on="trade_date", how="inner").sort_values("trade_date")
merged["a_ret"]  = merged["a_close"].pct_change()
merged["us_ret"] = merged["us_close"].pct_change()

corr = merged[["a_ret", "us_ret"]].dropna().corr().iloc[0, 1]
print(f"共同交易日: {len(merged)}  A/US 日收益相关系数: {corr:.3f}")
```

这避免按行号错配价格，但先取交集再pct_change，会把上一个共同日期到当前共同日期的变动合并起来。有一方在中间额外交易时，该收益是“共同观察区间收益”，未必是各自单交易日日收益。因此打印标签不应让人误以为所有观测都对应相同长度的24小时窗口。

如果问题是比较各自日收益，应先在各市场完整日历内计算收益，再按明确的观察规则对齐；如果问题是共同估值区间，应如实说明跨假期区间。缺失不盲目前向补齐，估值用途的持有价格与交易收益用途的零收益也不能混用。

## 5. 一行shift不等于解决跨市场传导

```python
merged["us_ret_lag1"]= merged["us_ret"].shift(1)  # 昨夜美股 -> 今日A股
lead = merged[["a_ret", "us_ret_lag1"]].dropna().corr().iloc[0, 1]
print(f"昨夜美股 vs 今日A股 相关: {lead:.3f}")
```

这行代码只是把“上一个共同观察行”的美股收益移到当前行，并不保证那一行恰好是A股决策时点之前最近一次美股收盘。长假、单边休市、夏令时和不同收盘时间都可能使简单日期滞后失配。

研究隔夜传导或择时，应记录每条收益可获得的真实收盘时间，统一UTC等时间基准，再用只允许向过去匹配的as-of逻辑，将A股决策时点关联到已经收盘的美股信息。日线分析也需要考虑时间可见性；不能说只有分钟研究才需要处理时区。

## 6. 字段、口径与数据边界

| 项目 | 用途 | 必须说明 |
| --- | --- | --- |
| trade_date | 本地交易日键 | 相同日期不等于同步收盘 |
| count=250 | 每市场请求根数 | 不保证同一自然日期跨度 |
| timestamp | 毫秒时间戳 | 事件发生/可见时间需核对 |
| inner join | 保留共同观察日 | 不等于完整市场日历 |
| pct_change | 相邻保留行收益 | 交集后可能跨多个交易日 |
| shift(1) | 滞后一行 | 不保证最新可见隔夜收益 |

前复权口径也应按研究目的保持一致；跨币种组合还要汇率处理。A股amount与港美可能为空或0的成交额字段不能直接比较，volume也需核对各市场单位。快照时延与个股停牌单列，不以交易日集合直接消除。

## 7. FAQ

**Q：1. 从K线提取日期就完全不需要交易日历了吗？**

**A：** 可快速得到样本观察日，但单股缺行不等于市场休市。完整分析仍应核验官方或可靠市场日历，明确停牌与数据缺失。

**Q：2. 为什么三个市场同取250根仍不齐？**

**A：** 假期、停牌和可用历史不同，同样根数覆盖不同自然时段。先限定共同范围，再根据研究问题决定连接和缺失规则。

**Q：3. 当日相关与隔夜传导如何选择对齐？**

**A：** 前者需说明共同日期收益覆盖什么区间；后者必须只匹配决策时点之前已经可见的外市场收盘，不能机械认为inner join后shift一次即可无前视。

**Q：4. 跨市场查询是否受权限限制？**

**A：** 各市场与历史接口需要有效凭据和对应权限，当前可用范围、额度和收费以官方说明为准，不将历史免费能力当作固定保证。

## 8. 小结

日期键、收益区间和信息时间是三项检查。按日期连接只是第一步，样本日历不完整和收盘先后仍可能让模型误用信息。让每一行对应的事件和可见时点可解释，跨市场相关才有明确含义。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
