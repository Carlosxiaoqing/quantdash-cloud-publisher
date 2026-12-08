# MACD金叉为什么不能只输出一个全市场名单？

**一句话回答：** 名单只有连同股票池范围、已收盘日期、EMA定义和缺失情况一起保存才可复核；用QuantDash批量日线可以筛选DIF刚上穿DEA且DIF>0的候选，但前300只只是演示，零轴过滤也不是可靠性或收益保证。

## 1. 先问名单是怎样得到的

“今天有几只MACD金叉”听起来很明确，实际至少隐藏了四个选择：股票池来自哪个时点，末根K线是否结束，EMA从哪里初始化，以及缺数据的股票去了哪里。只留下命中代码，后续很难解释为什么重跑结果不同。

本例关注的是一次刚发生的交叉，而不是所有DIF长期高于DEA的股票。筛选表达为前一根DIF≤DEA、当前DIF>DEA，并要求当前DIF>0。后一个条件只是快EMA高于慢EMA，不足以证明价格下一步一定上涨。

下面提供完整清单、批量日线、指标和筛选流程，不会实际访问行情，也不把历史演示包装成今天的候选名单。

## 2. 300只样本与整个市场要分开说

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if market is None or market.empty or "symbol" not in market.columns:
    raise ValueError("没有得到股票清单")
if market.symbol.isna().any() or market.symbol.duplicated().any():
    raise ValueError("股票清单含空标识或重复项")
requested = market.symbol.astype(str).head(300).tolist()
prices = qd.klines.batch(requested, period="1d", count=120,
                         adjust="forward", to_dataframe=True)
print("整池返回条数", len(market), "演示请求数量", len(requested))
```

`.head(300)`依赖这次清单的顺序，不是抽样设计，也没有覆盖所有证券。历史所说的5000多只会随着市场和数据覆盖变化，不应作为脚本必须返回的固定数字。

如果目的是历史回测，还要解决历史股票池。今天仍在清单中的股票不等于过去所有可交易股票，不能把它回填到每个历史日期后宣称没有幸存者偏差。

## 3. 一样叫MACD，数值仍需要同一定义

```python
def compute_macd(close, fast=12, slow=26, signal=9):
    if fast <= 0 or fast >= slow or signal <= 0:
        raise ValueError("快慢周期或信号周期不合法")
    short_ema = close.ewm(span=fast, adjust=False, min_periods=fast).mean()
    long_ema = close.ewm(span=slow, adjust=False, min_periods=slow).mean()
    difference = short_ema - long_ema
    signal_line = difference.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return difference, signal_line
```

这里的12/26/9和递归EMA是明确约定。`adjust=False`不会自动统一所有软件的起始值和缺失规则，120根也不是绝对收敛证明。最低40根用于排除特别短的样本，接近交叉边界时仍可能受窗口起点影响。

| 需要留下的条件 | 本例怎样设置 |
| --- | --- |
| 股票范围 | CN_Stock当次清单的前300只 |
| 价格输入 | 最近120根前复权日线 |
| 计算规则 | 12/26/9，递归EMA，显式预热 |
| 刚上穿 | 前一根不高于、当前高于DEA |
| 零轴条件 | 当前DIF严格大于0 |
| 数据门槛 | 至少40根，目标收盘日必须返回 |

## 4. 已收盘日期是调用者必须确认的前提

不能只取末行就称为今天收盘信号。盘中日线可能仍在形成，某只股票也可能没有返回目标日期。以下函数要求传入已确认结束的交易日，拒绝把更早的末根冒充目标日。

```python
def select_candidates(results, symbols, closed_day):
    pd.to_datetime(closed_day, format="%Y-%m-%d", errors="raise")
    selected, incomplete = [], []
    for symbol in symbols:
        frame = results.get(symbol)
        if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
            incomplete.append((symbol, "没有完整日线字段"))
            continue
        frame = frame.copy()
        frame["trade_date"] = frame["trade_date"].astype(str)
        frame = frame.sort_values("trade_date").reset_index(drop=True)
        if frame.trade_date.duplicated().any():
            incomplete.append((symbol, "重复日期待核查"))
            continue
        frame = frame.loc[frame.trade_date <= closed_day].reset_index(drop=True)
        if len(frame) < 40 or frame.trade_date.iloc[-1] != closed_day:
            incomplete.append((symbol, "预热不足或缺少目标日"))
            continue
        close = pd.to_numeric(frame.close, errors="coerce")
        if not np.isfinite(close).all() or (close <= 0).any():
            incomplete.append((symbol, "价格无效"))
            continue
        dif, dea = compute_macd(close)
        if pd.concat([dif, dea], axis=1).tail(2).isna().any().any():
            incomplete.append((symbol, "指标尚未就绪"))
            continue
        crossed = dif.iloc[-2] <= dea.iloc[-2] and dif.iloc[-1] > dea.iloc[-1]
        if crossed and dif.iloc[-1] > 0:
            selected.append({"symbol": symbol, "trade_date": closed_day,
                             "DIF": float(dif.iloc[-1]), "DEA": float(dea.iloc[-1])})
    return selected, incomplete


CLOSED_DAY = "2026-10-09"  # 历史日期演示，实际使用前确认目标交易日已经收盘
candidates, incomplete = select_candidates(prices, requested, CLOSED_DAY)
print("命中数", len(candidates), "前8项", candidates[:8])
print("需要核对的缺项", incomplete)
```

指定较早日期时，最近120根窗口可能只保留很短的前置历史，因此函数可能返回预热不足。这并不是任意历史区间的下载方案，也不能用它复现一份未提供完整输入快照的历史名单。

交叉在收盘后才确认，交易回测就应使用之后的可执行价格，例如下一开盘。本文没有下单步骤；候选也不等于买点，不会因为过滤条件听起来合理就构成交易建议。

## 5. 从演示扩大规模，先补齐恢复与完整性

```python
def batched_history(client, symbols, size=200):
    if size <= 0:
        raise ValueError("批次大小应为正")
    combined = {}
    for offset in range(0, len(symbols), size):
        group = symbols[offset:offset + size]
        received = client.klines.batch(group, period="1d", count=120,
                                        adjust="forward", to_dataframe=True)
        if not isinstance(received, dict):
            raise TypeError("批量结果需符合分标的表结构")
        for symbol in group:
            if symbol in received:
                combined[symbol] = received[symbol]
    return combined
```

200至500一组只是可评估的分块大小，仍须遵守实际权限、频率和服务条件。函数遇到接口异常会向上报告，不悄悄跳过整个失败批次；最后以请求清单核对缺项，不把成功字典的长度当成全市场完整性。

批量方式未在本文做速度测试，不能承诺比循环快十倍。一次清单查询和批量请求省的是部分组织代码，返回质量与重试状态仍须管理。

一份标注2026-10-09的历史演示，在前300只样本得到5个候选：600351.SH、603686.SH、600977.SH、300018.SZ、601018.SH。它不代表本文新运行结果，更不代表这些股票现在仍满足条件。历史SDK号0.1.4只属于当时记录，不作为本例安装版本要求。

## 6. 常见问题 FAQ

**Q：1. 零轴上金叉为什么常被单独筛出来？**

**A：** 它将交叉限定在快EMA高于慢EMA时，便于研究一种明确状态。是否比零轴下更可靠，需要控制样本与成本后验证，不能仅用“上涨中回踩”这一叙述代替检验。

**Q：2. 真正扫完整个A股池，需要改变哪些部分？**

**A：** 将范围换成完整有效清单，并按授权和负载分块；记录每只股票的日期、预热与缺失情况。若做历史研究，还需额外准备当时的股票池，而不是直接使用今天的清单。

**Q：3. 是否能保证整池与批量请求免费？**

**A：** 本文没有核验当前权限或收费范围。应按账户对市场、数量和频率的实际授权处理，不能由单只调用成功推定整池同样可用。

## 7. 小结

一个可复核的MACD名单，需要连同股票池、收盘日、EMA约定和缺项一起交付。把这些条件保留，比输出更多股票代码更能帮助后续解释和验证。

## 8. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
