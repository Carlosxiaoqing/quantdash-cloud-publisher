# Python筛选低波动股票：60日收益、完整窗口与全市场覆盖审计

**一句话回答：**用N个日简单收益的样本标准差乘√252，按未舍入的年化波动率升序排列，再按事先定义的比例选取候选。至少需要N+1个有效价格，固定截止日、缺数和流动性处理；低历史波动只是一个风险维度，不等于安全、低估或未来收益更高。

## 1. “低波异象”不能替代本次样本验证

低波动相关研究关注某些样本里低波组合的风险调整表现，但它不是每个时期、每个市场都成立的赚钱公式。本文只构造历史波动率排名，不声称已经复现任何长期异象，也没有计算组合净收益。

极低波动还可能来自停牌、陈旧报价或流动性不足。价格每天变化很小，不代表能按这个价格交易，也不能排除基本面恶化和持续阴跌。先做数据与可交易性检查，再解释低波名单，顺序不能颠倒。

## 2. 定义N个收益需要N+1个价格

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全运行环境提供，勿写入分享文件。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import math

qd = QuantDash()


def annualized_vol(close, n=60, annual_days=252):
    if not isinstance(n, int) or n < 2 or annual_days <= 0:
        raise ValueError("n至少2，年化期数为正")
    values = pd.to_numeric(close, errors="coerce").astype(float)
    if len(values) < n + 1:
        raise ValueError("不足N+1个价格，不能缩短窗口混排")
    window = values.iloc[-(n + 1):]
    if not np.isfinite(window).all() or window.le(0).any():
        raise ValueError("窗口内价格无效")
    r = window.pct_change(fill_method=None).dropna()
    return float(r.std(ddof=1) * np.sqrt(annual_days)), float(r.eq(0).mean())
```

| 参数与口径 | 示例值 | 限制 |
| --- | --- | --- |
| n | 60，可另看120/250 | 指收益条数，不是价格条数 |
| 收益 | 简单日收益 | 同一复权口径，不用填价制造零收益 |
| 标准差 | ddof=1 | 对照其他实现时核对自由度 |
| 年化 | ×√252 | 常用缩放约定，不是实际未来年波动保证 |
| 低波比例 | 10%，可研究20% | 分母为通过检查的标的数，取整规则要公开 |
| 批量 | 每批150只 | 容量示例，不保证不触发限频 |

平方根缩放来自对等频、方差累积等条件的近似。收益有自相关、时变波动或不等间隔时，√252不一定描述未来一年的真实方差。周频和月频常用√52、√12，也要同时改收益频率、窗口和解释，不能只换一个常数。

## 3. 单批扫描：日期、窗口和可选成交额门槛

```python
def low_vol_screen(symbols, target_date, count=120, n=60, min_avg_amount=None):
    if count < n + 1:
        raise ValueError("count必须覆盖N+1个价格")
    symbols = list(dict.fromkeys(symbols))
    batch = qd.klines.batch(symbols, period="1d", count=count,
                            adjust="forward", to_dataframe=True)
    target = pd.Timestamp(target_date)
    rows, audit = [], []
    for symbol in symbols:
        try:
            frame = batch.get(symbol)
            if frame is None or frame.empty:
                raise ValueError("未返回日线")
            d = frame.copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("日期缺失或重复")
            d = d.loc[d["trade_date"] <= target].sort_values("trade_date")
            if d.empty or d["trade_date"].iloc[-1].normalize() != target.normalize():
                raise ValueError("没有目标已收盘日，不采用陈旧记录")
            vol, zero_fraction = annualized_vol(d["close"], n)
            avg_amount = None
            if min_avg_amount is not None:
                if not np.isfinite(min_avg_amount) or min_avg_amount < 0:
                    raise ValueError("成交额门槛须为非负有限数，且事先核对单位")
                if "amount" not in d:
                    raise ValueError("要求流动性过滤但缺amount")
                amount = pd.to_numeric(d["amount"], errors="coerce").iloc[-n:]
                if len(amount) != n or not np.isfinite(amount).all() or amount.lt(0).any():
                    raise ValueError("成交额窗口不完整")
                avg_amount = float(amount.mean())
                if avg_amount < min_avg_amount:
                    audit.append({"symbol": symbol, "status": "liquidity_excluded",
                                  "avg_amount": avg_amount})
                    continue
            rows.append({"symbol": symbol, "date": str(target.date()), "n": n,
                         "ann_vol": vol, "zero_return_fraction": zero_fraction,
                         "avg_amount": avg_amount,
                         "liquidity_filter_applied": min_avg_amount is not None})
            audit.append({"symbol": symbol, "status": "valid"})
        except (ValueError, KeyError, TypeError) as error:
            audit.append({"symbol": symbol, "status": "unavailable", "error": str(error)})
    cols = ["symbol", "date", "n", "ann_vol", "zero_return_fraction", "avg_amount",
            "liquidity_filter_applied"]
    ranked = pd.DataFrame(rows, columns=cols).sort_values(["ann_vol", "symbol"])
    return ranked.reset_index(drop=True), pd.DataFrame(audit)

# 日期仅示范参数，本文未执行查询。
ranked, audit = low_vol_screen(["600519.SH", "000001.SZ"], "2026-12-10")
display = ranked.copy()
display["ann_vol_pct"] = display["ann_vol"] * 100
print(display.to_string(index=False))
print(audit.to_string(index=False))
```

成交额门槛默认None，表示尚未执行流动性验收，不会暗中选择一个任意“安全值”。如果启用，先核对amount的单位、市场定义和可用性，再提供门槛；它也只是历史成交额筛选，不能保证下次成交。零收益比例单列，便于发现异常安静窗口，不把所有零波动自动认定为低风险。

日期校验防止用不同末日的股票混排，但没有凭空补出完整交易日历。长时间停牌或中间缺行仍需另核对；N条记录跨越不同自然日数时，统一日频年化的解释可能不再成立。

## 4. 全市场分批，窗口变长时同步count

```python
def run_full_market(target_date, n=60, top_ratio=0.1, min_avg_amount=None):
    if not np.isfinite(top_ratio) or not (0 < top_ratio <= 1):
        raise ValueError("比例须在(0,1]之间")
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    if "symbol" not in q:
        raise ValueError("标的池缺symbol")
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    parts, audits = [], []
    count = max(120, n + 1)
    for i in range(0, len(symbols), 150):
        chunk = symbols[i:i + 150]
        table, audit = low_vol_screen(chunk, target_date, count=count, n=n,
                                      min_avg_amount=min_avg_amount)
        parts.append(table)
        audits.append(audit)
    cols = ["symbol", "date", "n", "ann_vol", "zero_return_fraction", "avg_amount",
            "liquidity_filter_applied"]
    full = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=cols)
    full = full.sort_values(["ann_vol", "symbol"]).reset_index(drop=True)
    coverage = pd.concat(audits, ignore_index=True) if audits else pd.DataFrame(columns=["symbol", "status"])
    k = math.floor(len(full) * top_ratio)
    return full.head(k).copy(), full, coverage

# low, all_ranked, coverage = run_full_market("2026-12-10", n=60, top_ratio=0.1)
# print(low.head(20).to_string(index=False))
# print(coverage["status"].value_counts())
```

120或250日窗口需要更多价格，count在这里同步至少取N+1，避免沿用默认120造成250日研究整批不足。排名按原始浮点波动率，展示时才换百分数和舍入；相同波动按symbol排序，避免表面上相同的舍入数值掩盖真实顺序。

取最低10%的分母是通过检查的有效集合，不是请求股票总数。这里用向下取整，少于10个有效股票时可能选0只，应明确报告而不是擅自凑1只。并列在分界处按事先定义的排序截取，也可以另定全纳入规则，但要说明数量会改变。

单批请求异常会中止上面的全市场函数，应保存已完成批次并按实际响应处理；150只一批不保证免于限频。即使所有请求成功，结果也只是当前标的池及权限覆盖范围，不代表任意历史时点的完整可投资市场。

## 5. 历史演示与低波解释边界

一组10只股票的历史演示曾记录约17%至46%的年化波动范围，其中平安银行约17%。这里没有复算，没有完整日期和样本清单，不能作为当前排名、当前波动水平或本版代码的实测输出。

低波不涵盖全部风险：资产可以缓慢下跌、发生跳跃、面临流动性与基本面问题。低波组合是否具有某种长期风险调整优势，要在明确股票池、再平衡、费用和样本外条件下独立研究，不能把“异象”当成这次筛选已验证的结果。

60日更关注近期，250日混合更长阶段，排名可能很不一样。长窗口常更平滑，但也可能掩盖近期结构变化。当前股票池用于回看还可能遗漏退市标的，数据完整、流动性筛选与点时股票池都需要留在研究记录里。

## 6. 常见问题（FAQ）

**Q：1. 为什么要乘平方根252？**

**A：** 这是把日收益标准差按一年约252个交易期缩放的惯例，背后有方差累积等近似假设。时序相关、缺日或时变波动会影响解释，不能当作未来年风险预测保证。

**Q：2. 波动最低就更安全吗？**

**A：** 不一定。历史价格摆动小不表示基本面安全或容易成交，停牌与陈旧报价也可能制造低波。它只是风险维度之一，需要另看下行、跳跃与流动性。

**Q：3. 怎样反过来研究高波动？**

**A：** 对完整、同窗口的有效排名改为降序，再按事先定义数量选取即可。不要只把已经截出的低波子集倒排，也不能由高波动直接推断特定题材、换手或未来收益。

```python
# 已取得all_ranked完整排名后，可使用：
# k = math.floor(len(all_ranked) * 0.1)
# high = all_ranked.sort_values(["ann_vol", "symbol"], ascending=[False, True]).head(k)
```

**Q：4. 全市场计算需要什么权限？**

**A：** 当前QuantDash账号的标的池、历史深度和批量额度应按官方说明及实际响应确认。本文不承诺免费数量、套餐门槛或固定扫描速度。

## 7. 小结

低波候选要建立在完整收益窗口、统一截止日和可解释的年化口径上。保留缺数、流动性过滤状态与排名取整规则，再把历史低波和未来投资安全分开，才是一张可以继续研究的名单。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
