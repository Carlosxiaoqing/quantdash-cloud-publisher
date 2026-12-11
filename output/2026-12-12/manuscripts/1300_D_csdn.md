# Python做BIAS选股：均线偏离、负乖离阈值与全市场覆盖审计

**一句话回答：**BIAS=100×(收盘价-MA)/MA，以百分比描述价格相对均线的距离。用同一周期、复权和截止日计算，再筛BIAS≤-8等候选条件；负乖离只说明低于均线，不能单凭它判断价格已经见底。

## 1. 先定义均线，再讨论超跌

6日、12日和24日均线给出不同参照，同一收盘价可能同时在短均线上方、长均线下方。因此名单必须带周期，不能把不同n的负值放在一张表里直接排名。均线包含当前收盘，窗口中有n个价格即可计算，不必把价格数和收益率所需的N+1个价格混为一谈。

| 项目 | 示例设置 | 解释 |
| --- | --- | --- |
| n | 6，另可研究12/24 | 收盘简单均线窗口 |
| 负阈值 | ≤-8% | 只是候选线，非见底线 |
| 正阈值 | ≥+8% | 表示正偏离，非必跌线 |
| count | 默认60且不小于n | 返回观察数量 |
| 复权 | forward | 保持跨日价格调整一致 |

高波动组更容易出现大负值，统一-8%可能主要选出波动大的股票，而不是更便宜的股票。可考虑按波动分组或用每只标的历史BIAS分位数，但需要先建立足够历史和一致样本，不能把低分位直接叫买入概率。

## 2. 批量函数与150只分块的完整流程

```bash
python -m pip install quantdash pandas numpy
# 账号凭证由QUANTDASH_API_KEY安全环境提供。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def bias(close, n=6):
    if n < 1:
        raise ValueError("n必须为正整数")
    ma = close.rolling(n, min_periods=n).mean()
    return 100*(close-ma)/ma.where(ma > 0)

def bias_screen(symbols, target_day, count=60, n=6, thr=-8.0):
    if count < n:
        raise ValueError("请求根数小于窗口")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    rows, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            raw = data.get(symbol)
            if raw is None or raw.empty:
                raise ValueError("无日线")
            d = raw[["trade_date", "close"]].copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("日期异常")
            d = d.sort_values("trade_date")
            d = d.loc[d["trade_date"] <= target]
            c = pd.to_numeric(d["close"], errors="raise")
            if len(d) < n or d["trade_date"].iloc[-1] != target:
                raise ValueError("窗口不足或末日未对齐")
            if not np.isfinite(c).all() or (c <= 0).any():
                raise ValueError("价格异常")
            value = float(bias(c, n).iloc[-1])
            if not np.isfinite(value):
                raise ValueError("BIAS不可定义")
            rows.append({"symbol":symbol, "bias_%":value, "below_threshold":value <= thr})
            audit.append({"symbol":symbol, "status":"checked"})
        except Exception as error:
            audit.append({"symbol":symbol, "status":str(error)})
    result = pd.DataFrame(rows, columns=["symbol", "bias_%", "below_threshold"])
    if not result.empty:
        result = result.sort_values(["bias_%", "symbol"])
    return result.loc[result["below_threshold"] == True].copy(), pd.DataFrame(audit)

def run_full_market(target_day, n=6, thr=-8.0):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    out, audits = [], []
    for i in range(0, len(symbols), 150):
        part = symbols[i:i+150]
        try:
            result, audit = bias_screen(part, target_day, count=max(60,n), n=n, thr=thr)
            out.append(result); audits.append(audit)
        except Exception as error:
            audits.append(pd.DataFrame({"symbol":part, "status":type(error).__name__}))
    hits = pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["symbol","bias_%","below_threshold"])
    if not hits.empty:
        hits = hits.sort_values(["bias_%", "symbol"])
    return hits, pd.concat(audits, ignore_index=True) if audits else pd.DataFrame()

# 确认目标日收盘数据完整后，再在自己的授权数据环境运行。
# hits, audit = run_full_market("2026-12-11", n=6, thr=-8.0)
# print(hits.head(20).round(2)); print(audit["status"].value_counts())
```

结果按未舍入BIAS升序，展示时才round；否则-7.996可能显示-8.00，被误判成达标。代码先处理空表，再排序和合并，市场没有候选时返回空表，不会因空列表concat报错。审计区分没有命中和根本没有检查成功。150只分块是容量示例，不能保证避免平台限频。

## 3. 保留历史演示的边界，不把名字当结论

一个10只股票的历史样例曾出现6日BIAS约-5.5%至+0.7%，本次没有重新运行。即使最小值看起来为负，它也没有达到本文≤-8%的筛选线，不能把这组样例称为已经筛出符合门槛的超跌股。排名逻辑与候选条件是两件事。

下降趋势里价格可以长期低于不断下移的均线。成交量、K线形态或其他指标可形成另外的联合规则，但共同来源的指标不构成独立预测证据，必须验证样本外表现、费用及可成交性。

## 4. 范围、复权与缺数要怎样理解

BIAS没有RSI的0至100或经典WR的-100至0那样通用的固定显示区间，能出现超过±8%的值。但不能笼统说数学上完全无界：正价格、当前价包含在n期简单均线时，-100<BIAS<100(n-1)，n=1恒为0。这些界限不等于实用阈值，只用来检查概念。

价格序列口径应一致，前复权能缓和公司行动断点，并不意味着任何研究都必须使用它。当前标的池不是历史时点可用标的池；缺交易日、停牌或陈旧行情需要日历和状态资料，代码末日检查只能排除一部分问题。不要用ffill凑够n根后声称是有效连续样本。

## 5. 常见问题（FAQ）

**Q：1. 负乖离多少才可以叫超跌？**

**A：** 没有统一数字。6日的-5%至-10%是常见经验参考，但要结合标的波动和研究目标；分组或历史最负5%分位也只是另一个筛选定义，不能直接解释为反弹概率。

**Q：2. BIAS与RSI、WR测量的东西相同吗？**

**A：** 不同。BIAS是价格相对均线的百分比，RSI利用涨跌变化的平滑，WR描述区间高低位置。它们可能相关，不能把三者同时指向低位当作三份独立证据。

**Q：3. 进入负乖离名单可以直接买入吗？**

**A：** 不可以。持续下行会让负乖离维持很久，买卖还需要明确时点、费用、风险预算与可成交性。名单只表示当前输入满足规则。

**Q：4. 全市场取数是否保证某个固定额度？**

**A：** 不保证。标的池、历史深度和批量调用能力需按当前账号及官方说明核对，文章不保留旧套餐名、免费数量或升级建议。

## 6. 小结

BIAS筛选的核心是可复核的参照：同一均线、同一日期和同一调整口径。把门槛命中、缺失失败和历史演示分开记录，再研究分组与分位数，才能避免把“偏离均线”误读成“价格即将回归”。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
