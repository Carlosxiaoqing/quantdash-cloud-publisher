# Python筛选均线多头排列：MA5/10/20/60与末日覆盖检查

**一句话回答：**按MA5>MA10>MA20>MA60且收盘>MA5的明确规则筛选，可得到一组历史价格形态候选。它描述均线的相对位置，不证明各周期资金一致买入，也不保证所有均线都在上升或价格即将继续涨。

## 1. 四个不等式要一起核对

只打印MA5、MA20和MA60不足以确认包含MA10的完整排列。本文把四条均线全部计算并返回，使用未舍入值进行严格比较；等号不满足条件。收盘>MA5是额外的价格条件，不能说它天然包含在“多头排列”四个字里。

| 条件 | 可描述的关系 |
| --- | --- |
| MA5>MA10 | 更短期均值在较短期均值上方 |
| MA10>MA20 | 10根均值高于20根均值 |
| MA20>MA60 | 中期均值位于更长均值之上 |
| close>MA5 | 最后收盘高于最短均值 |

这些是价格平均的位置，不是资金流向测量。四条线的当天位置有序，并不必然意味着每条线较昨日上升；若要均线斜率为正，需要单独加入并公开该条件。

## 2. 完整市场扫描：先检查日期，再计算均线

```bash
python -m pip install quantdash pandas numpy
# 安全配置QUANTDASH_API_KEY，不将真实凭证写入脚本。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def alignment(close, windows=(5,10,20,60)):
    if len(windows) != 4 or list(windows) != sorted(set(windows)) or min(windows) < 1:
        raise ValueError("需要四个递增的正窗口")
    if len(close) < max(windows):
        return None
    ma = {w:float(close.rolling(w, min_periods=w).mean().iloc[-1]) for w in windows}
    if not np.isfinite(list(ma.values())).all():
        return None
    ordered = all(ma[a] > ma[b] for a,b in zip(windows[:-1],windows[1:]))
    return {"matched":bool(ordered and close.iloc[-1] > ma[windows[0]]),
            "close":float(close.iloc[-1]), **{f"ma{w}":v for w,v in ma.items()}}

def ma_bullish_screen(symbols, target_day, count=120, windows=(5,10,20,60)):
    if count < max(windows):
        raise ValueError("count小于最长均线窗口")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            raw = data.get(symbol)
            if raw is None or raw.empty:
                raise ValueError("空日线")
            d = raw[["trade_date", "close"]].copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("日期异常")
            d = d.sort_values("trade_date")
            d = d.loc[d["trade_date"] <= target]
            c = pd.to_numeric(d["close"], errors="raise")
            if d.empty or d["trade_date"].iloc[-1] != target:
                raise ValueError("末日未对齐")
            if not np.isfinite(c).all() or (c <= 0).any():
                raise ValueError("价格异常")
            result = alignment(c, windows)
            if result is None:
                raise ValueError("不足完整窗口")
            audit.append({"symbol":symbol, "status":"checked"})
            if result["matched"]:
                hits.append({"symbol":symbol, **result})
        except Exception as error:
            audit.append({"symbol":symbol, "status":str(error)})
    return pd.DataFrame(hits, columns=["symbol","matched","close"]+[f"ma{w}" for w in windows]), pd.DataFrame(audit)

def run_full_market(target_day, windows=(5,10,20,60)):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    output, audits = [], []
    for i in range(0,len(symbols),150):
        part = symbols[i:i+150]
        try:
            hit,audit = ma_bullish_screen(part,target_day,count=max(120,max(windows)),windows=windows)
            output.append(hit);audits.append(audit)
        except Exception as error:
            audits.append(pd.DataFrame({"symbol":part,"status":type(error).__name__}))
    hits = pd.concat(output,ignore_index=True) if output else pd.DataFrame(columns=["symbol"])
    if not hits.empty:
        hits = hits.sort_values("symbol")
    return hits, pd.concat(audits,ignore_index=True) if audits else pd.DataFrame()

# hits, audit = run_full_market("2026-12-11")
# print(hits.head(20).round(2)); print(audit["status"].value_counts())
```

计算MA60最低需要60个有效价格，不是数学上必须65根；示例count120提供更多观察，但仍不证明没有缺交易日。切换为10/20/60/120时，最长窗口、请求根数和有效样本检查都会同步变化。

代码按150只分块，批次和单股失败都进入audit，未命中与未成功检查分别记录。没有候选时返回空表，不因空concat报错。150不是平台限频保证，具体请求容量和权限仍须核对。

## 3. 历史例子、滞后与联合规则

一组10只股票的历史演示曾报告招商银行出现MA5>MA20>MA60且收盘在MA5上方，但没有完整列出MA10，不能据此独立验证本文四条完整规则。本次没有重新取数，也不将该旧例声称为今天仍成立。

排列状态往往在价格已经变化后出现，不是起涨点证明。“刚成立”还需要前一日完整状态作比较，而不能只看当前一行。均线高度发散可用乖离率另行描述，但加过滤并不保证风险下降或收益改善；需预先定义阈值与样本外检验。

## 4. 复权、流动性和可交易性仍要单独处理

本例以forward保持历史价格调整一致，不宜在公司行动前后混用报价口径；这也不意味着复权价格就是实盘可成交价格。最后日线必须完整，陈旧行情、停牌和缺日可能让均线看似平稳却不具可交易性。

成交额、买卖价差、涨跌停和止损执行都不在排列本身之内。若增加流动性条件，需要真实字段、单位与截止时点，不凭空假定“所有命中股都流动性好”。当前标的池不应直接用于历史点时回测，参数也不应在单段行情反复调到最好。

## 5. 常见问题（FAQ）

**Q：1. 为什么还加收盘>MA5？**

**A：** 这是本文额外要求，排除均线仍有序但当前收盘已低于短均线的情况。它只能收窄形态集合，不能保证减少错误信号或提高收益。

**Q：2. 排列与均线金叉有什么区别？**

**A：** 排列是同一时点多条均线的顺序状态，金叉是两个时点间的穿越事件。谁更早取决于所比较周期和历史路径，不能无条件认定金叉必然先于完整排列。

**Q：3. 空头排列怎么写？**

**A：** 反向要求MA5<MA10<MA20<MA60且close<MA5即可得到对称的形态条件，但它本身不是可执行做空权限或建议，A股标的的卖空约束须独立核对。

**Q：4. 全市场取数是否有固定免费范围？**

**A：** 没有在这里作承诺。标的池、历史长度和批量调用范围需符合当前账号权限与官方说明，不保留历史套餐或升级建议。

## 6. 小结

让规则中的每一条均线都可见，比把形态叫作“强势”更有用。固定窗口、截止日与异常处理后，再单独讨论斜率、流动性和执行，才能清楚知道名单筛掉了什么，又仍然遗漏哪些风险。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
