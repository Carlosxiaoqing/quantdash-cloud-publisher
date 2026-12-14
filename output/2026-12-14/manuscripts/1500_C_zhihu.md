# 多因子选股为什么要先统一尺度？从假设到可复核评分

**一句话回答：** 综合分数并不是把几个热门指标随意加起来。先定义同一时点的候选集，再统一不同量纲，明确每项加减方向，最后检验而非预设这种组合是否真的有效。

## 1. 因子方向先于权重

动量偏向近期强势，换手描述交易活跃，流通市值反映规模。三个方向可以被写成一个研究假设，却不能据此断言风险更低：高换手小盘组合有时恰恰更拥挤。尺度统一只是计算前提，效果需要独立证据。

## 2. 建立当前候选截面

```python
from quantdash import QuantDash
import pandas as pd, numpy as np

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print("全 A 数量:", len(q))   # 实测约 5556
```

```python
sub = q.head(300).copy()          # 演示子集；生产可用全量
syms = sub["symbol"].tolist()
```

下面选快照前300条只是方便展示，并不代表随机、均衡或全市场。若不保存当时名单，接口排序变化就会改变标准化总体，连同一股票的分数也会变化。无交易、无有效报价与缺失因子都应单独处理。

## 3. 用完整60个区间计算动量

```python
kb = qd.klines.batch(syms, period="1d", count=61, adjust="forward", to_dataframe=True)
mom = {}
for s, d in kb.items():
    d = d.sort_values("trade_date")
    if len(d) >= 61:
        mom[s] = d["close"].iloc[-1] / d["close"].iloc[-61] - 1   # 60日动量
sub["mom60"] = sub["symbol"].map(mom)
```

“取60根”与“计算60日收益”容易混淆：60个收盘只有59个间隔。示例改为请求61根并要求足够样本，再用倒数第61个价格作起点。上市时间不足或停牌导致的历史缺口不应靠缩短窗口悄悄补上。

## 4. 股本映射与流通市值

```python
insts = qd.instruments.batch(syms)   # 返回 list[dict]
float_shares = {i["symbol"]: (i["ext"].get("float_shares") or 0) for i in insts}
sub["float_shares"] = sub["symbol"].map(float_shares)
sub["float_mcap"] = sub["last_price"] * sub["float_shares"]   # 流通市值
```

价格乘股数得到市值，这条公式很简单，却要求两者描述同一个时点。未知流通股本不能变成“市值很小”的高分，非正金额也不能做对数。历史研究不能拿今天流通股数补过去的截面。

## 5. 标准化与综合排序

```python
def z(x):
    x = x.astype(float)
    scale = x.std(ddof=0)
    if not np.isfinite(scale):
        raise ValueError("因子无有效样本")
    return (x - x.mean()) / scale if scale > 0 else x * 0

logcap = np.log(sub["float_mcap"].replace(0, np.nan))
sub["score"] = (
    z(sub["mom60"].fillna(0))               # 动量越大越好 (+)
    + z(sub["ext.turnover_rate"].fillna(0)) # 换手越活跃越好 (+)
    - z(logcap.fillna(logcap.mean()))       # 市值越小越好 (-)，取对数抑制极值
)

top = sub.sort_values("score", ascending=False).head(20)
print(top[["symbol", "ext.name", "mom60", "ext.turnover_rate",
           "float_mcap", "score"]].to_string(index=False))
```

截面标准化依赖这一批候选的均值和方差。某列完全相同时不具有排序信息，按0处理；整列都不可用则拒绝计算。示例还演示了均值或零值插补，但这种选择本身就是建模假设，不是数据清洗的唯一答案。

| 因子 | 输入 | 示例方向 |
| --- | --- | --- |
| 动量 | 复权收盘区间收益 | 正向 |
| 换手 | ext.turnover_rate，小数 | 正向，非真实资金流 |
| 规模 | log(最新价×流通股数) | 负向，仅是研究假设 |
| change_pct/amplitude | 当前涨跌幅/振幅 | 可扩展，须重新定义方向 |

## 6. 封装与时间一致性检查

```python
def factor_score(n=300, count=61, weights=(1, 1, -1)):
    qd = QuantDash()
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True).head(n).copy()
    syms = q["symbol"].tolist()
    kb = qd.klines.batch(syms, period="1d", count=count, adjust="forward", to_dataframe=True)
    q["mom"] = q["symbol"].map({s: (d.sort_values("trade_date")["close"].iloc[-1] /
                                    d.sort_values("trade_date")["close"].iloc[0] - 1)
                                for s, d in kb.items() if len(d) >= count})
    fs = {i["symbol"]: (i["ext"].get("float_shares") or 0) for i in qd.instruments.batch(syms)}
    q["mcap"] = q["last_price"] * q["symbol"].map(fs)
    zc = z
    lm = np.log(q["mcap"].replace(0, np.nan))
    wm, wt, wc = weights
    q["score"] = (wm * zc(q["mom"].fillna(0)) + wt * zc(q["ext.turnover_rate"].fillna(0))
                  + wc * zc(lm.fillna(lm.mean())))
    return q.sort_values("score", ascending=False)

print(factor_score().head(10)[["symbol", "ext.name", "score"]].to_string(index=False))
```

函数把取数、动量、市值和标准化串在一起，并没有验证选股收益。count默认61才对应这里的60区间；改变根数以后，指标含义也要一起修改。数据不完整时应报告，不能让函数返回一个外观正常的排名冒充全量成功。

今日分数不能穿越时间：历史评价需要当时的换手、价格和股本，持仓也只能在信息出现之后形成。全市场请求须记录配额和失败项，策略层面仍要处理行业集中、交易活跃度与风险警示等条件。

## 7. FAQ

**Q：1. 综合分数的正负权重由谁决定？**

**A：** 它们表达研究者希望奖励或惩罚的特征。1、1、-1不是被证明最优的配置，可用独立样本研究权重，但不能把调参结果当保证。

**Q：2. 增加指标就一定更好吗？**

**A：** 不一定。更多变量可能引入共线性、噪声和过拟合；每一项都要有清楚的时点、经济含义及独立验证，不能只看拟合后的排名。

**Q：3. 示例意味着全市场能力免费吗？**

**A：** 不是。凭据与相应接口权限仍是条件，实际额度和计费看当前官方与账户说明；本文不提供购买或升级建议。

## 8. 小结

一个分数能把假设表达清楚，却无法代替检验。把候选名单、数据时间、缺值规则和权重留存，才有可能区分是因子有效，还是样本和实现方式让结果看起来漂亮。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
