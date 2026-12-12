# Python全市场RSI超卖筛选：批量日线、Wilder口径与异常清单

**一句话回答：**用股票池确定范围，批量读取前复权日线，按Wilder规则计算RSI(14)，筛出未舍入数值低于30的候选；同时保留停牌、数据不足和失败记录，超卖名单只能用于后续研究，不能直接当买入指令。

## 1. 先明确筛选清单的意义

RSI衡量一定时期上涨与下跌变动的相对强弱，不是估值指标。全市场筛选的四项工作分别是拿到完整标的池、对齐日线复权、固定平滑定义和控制批量取数。仅把一只股票的RSI复制到循环里，并不能说明结果已覆盖全市场。

下跌趋势中RSI可能长期低位钝化，RSI<30不保证反弹。技术研究还应结合价格结构、成交量、均线或ADX等趋势信息，预设风险预算；高RSI也不能独立作为卖出保证。这个示例不下单，不承诺任何收益。

## 2. 参数与Wilder边界处理

| 项目 | 本文设置 | 含义和限制 |
| --- | --- | --- |
| 周期n | 14 | 常见参数，也可研究6或12，输出列不再硬写rsi14 |
| 超卖线 | 30；更严格时可研究20 | 使用last<thr，恰好等于阈值不入选 |
| 超买线 | 常用70，或研究80 | 需要独立改为last>70，不能反转空表 |
| 取数长度 | 默认120根 | n+5仅是最低门槛，稳定对齐应提供更多预热 |
| 平滑 | 首n个涨跌变化的均值，再按1/n递推 | 与直接ewm首值初始化可能有短期差异 |
| 分批 | 示例150个代码 | 仅示意，实际大小与间隔按账户限额设置 |

平均损失为0但存在平均收益时，RSI应为100；只有损失时为0；收益和损失都为0时，本文约定为中性50并说明口径。若仅把分母0换成NaN，会漏掉持续上涨的边界，也容易在后续比较时悄悄丢掉数据。

## 3. 完整流程：指标函数、分批筛选与失败记录

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
COLUMNS = ["symbol", "trade_date", "close", "rsi", "oversold"]

def wilder_rsi(close, n=14):
    s = pd.to_numeric(close, errors="coerce").astype(float)
    if n < 2 or not np.isfinite(s).all() or (s <= 0).any():
        raise ValueError("invalid period or close")
    delta = s.diff()
    gain, loss = delta.clip(lower=0), (-delta).clip(lower=0)
    ag = pd.Series(np.nan, index=s.index)
    al = ag.copy()
    if len(s) <= n:
        return ag
    ag.iloc[n], al.iloc[n] = gain.iloc[1:n+1].mean(), loss.iloc[1:n+1].mean()
    for i in range(n+1, len(s)):
        ag.iloc[i] = (ag.iloc[i-1]*(n-1) + gain.iloc[i]) / n
        al.iloc[i] = (al.iloc[i-1]*(n-1) + loss.iloc[i]) / n
    out = 100 - 100 / (1 + ag / al.replace(0, np.nan))
    out = out.mask((ag > 0) & (al == 0), 100.0)
    out = out.mask((ag == 0) & (al > 0), 0.0)
    return out.mask((ag == 0) & (al == 0), 50.0)

def rsi_oversold_screen(symbols, expected_date, count=120, n=14, thr=30.0):
    if not 0 <= thr <= 100:
        raise ValueError("threshold outside RSI range")
    batch = qd.klines.batch(symbols, period="1d", count=count,
                            adjust="forward", to_dataframe=True)
    hits, issues = [], []
    for sym in symbols:
        frame = batch.get(sym)
        try:
            if frame is None or len(frame) < n+5:
                raise ValueError("missing bars or insufficient warmup")
            d = frame.copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            d = d.sort_values("trade_date").reset_index(drop=True)
            if d.trade_date.duplicated().any():
                raise ValueError("duplicate date")
            if d.trade_date.iloc[-1].date() != pd.Timestamp(expected_date).date():
                raise ValueError("stale or unexpected final trading date")
            last = float(wilder_rsi(d.close, n).iloc[-1])
            if not np.isfinite(last):
                raise ValueError("RSI is not ready")
            hits.append({"symbol": sym, "trade_date": str(d.trade_date.iloc[-1].date()),
                         "close": float(d.close.iloc[-1]), "rsi": last,
                         "oversold": last < thr})
        except (KeyError, ValueError, TypeError) as exc:
            issues.append({"symbol": sym, "error": str(exc)})
    rows = pd.DataFrame(hits, columns=COLUMNS)
    result = rows.loc[rows.oversold.astype(bool)].sort_values("rsi")
    return result, issues

def run_full_market(expected_date, thr=30.0, batch_size=150):
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    pool = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    if pool is None or pool.empty or "symbol" not in pool:
        raise ValueError("universe is unavailable")
    symbols = pool.symbol.dropna().drop_duplicates().tolist()
    chunks, issues = [], []
    for i in range(0, len(symbols), batch_size):
        part, failures = rsi_oversold_screen(symbols[i:i+batch_size], expected_date, thr=thr)
        chunks.append(part)
        issues.extend(failures)
    hits = pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame(columns=COLUMNS)
    return hits.sort_values("rsi"), pd.DataFrame(issues)

# 收盘后确认目标交易日，再主动运行；本示例未调用：
# hits, skipped = run_full_market(expected_date="YYYY-MM-DD")
```
取数失败与单只数据无效是两类事件：上面的批量接口请求若整体报错，会中断并保留真实错误，不能伪装成没有超卖标的；单只标的校验失败则进入issues清单。生产研究还需要按服务约定加入有上限的重试、请求间隔与断点记录，150只分组本身不构成防限频保证。交易日字段若是整数或其他格式，应按接口明确格式解析，禁止猜测时间戳单位。

## 4. 怎样检查结果完整性

结果至少检查股票池总数、成功计算数量、无数据数量、过期数量及接口错误数量，而不是只看命中名单长短。输出保留交易日期和原始RSI浮点值，展示时才保留一位小数；否则29.96显示30.0可能被误解为没有满足条件。股票池应去重并保存当次快照，复盘不能拿今天的成分股替代历史池而忽略退市和新上市股票。

停牌股最后一根有效K线可能早于目标日，函数会将其列为过期。上市时间短、可取历史不足或长期缺失也会进入异常清单。expected_date必须是已完成的目标交易日，不直接用自然日替代交易日历。日内未结束的日线不适合与完整收盘样本混用。

例如一个八只股票的演示集合里，如果有某只RSI约26，只能说明它满足阈值，不能据此宣称全市场扫描成功；这里没有执行这类扫描，也没有真实的命中数量或股票推荐。

## 5. 数据、费用和解释范围

前复权有助于减少除权缺口对涨跌差分的污染，但历史快照和调整口径仍应记录，不能把复权价格直接当成交报价。与行情软件不一致时，除平滑系数外还要检查种子、可用历史、缺失处理和交易日期。

全市场universe、批量接口、日线深度与并发限额是否开放，需要以当前账号授权为准。不要从示例批大小推断免费额度，也不要因为没有返回某只股票就认为其不存在。超买筛选可以复用同一指标，把比较改成大于70，并单独命名输出，仍要保留日期与错误。

## 6. 常见问题（FAQ）

**Q：1. 为何RSI和常用行情软件有细小差别？**

**A：** 逐项比对复权日线、期数、首个均值种子、预热长度以及软件的缺失处理。rolling简单均值与Wilder递推本来就不同，直接ewm的初始值也可能留下差异。

**Q：2. RSI低于30可以马上买入吗？**

**A：** 不应这样理解。它只标识近期相对弱势，下跌趋势里可能反复低于30。需另行验证信号和风险控制，并按可交易时点处理停牌、涨跌停和成本。

**Q：3. 能否同时做RSI大于70的提示？**

**A：** 可以，保留同一指标和有效性检查，改用last>70筛选；提示不等于必须减仓，需结合研究规则和持仓约束。

**Q：4. 全市场运行是否一定需要某种付费套餐？**

**A：** 不能从代码判断。先确认账户的universe、日线、批量数量及历史深度权限，再估算调用量和预算；本文没有实际验证现行价格或套餐。

## 7. 小结

一份可信的RSI清单要同时交付命中项和未覆盖项。固定Wilder初始化、零损失边界、目标交易日及分批记录，才能把RSI<30作为可复核的候选条件，而不是把超卖误写成必涨。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
