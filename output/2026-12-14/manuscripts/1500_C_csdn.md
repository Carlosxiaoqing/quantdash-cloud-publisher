# Python多因子打分：60区间动量、换手与对数市值

**一句话回答：** 把动量、换手和流通市值分别标准化后按方向加权，可构造一个当前截面的综合分数。标准化解决量纲问题，不证明多个因子相加就比单因子稳健。

## 1. 因子方向先于权重

涨幅、换手率与市值的数值尺度不同，直接相加没有意义。这里用动量与换手正向、对数流通市值负向作教学组合；高换手和小盘也可能对应拥挤与流动性风险，不将它们自动解释成更优投资。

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

以当前快照前300条作演示样本，不是随机抽样或完整全A。停牌、低流动性、价格异常和无有效因子记录应先检查。当前接口顺序改变会改变这300只，所以可复现性还要求保存名单、查询时点和版本。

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

60个收益区间需要61个有效价格点。下面据此修正取数根数与起点索引，历史不足61行不强行当作完整60日动量。全部价格按trade_date排序，前复权仅用于减少机械除权跳变，不代表已经解决样本前视。

## 4. 股本映射与流通市值

```python
insts = qd.instruments.batch(syms)   # 返回 list[dict]
float_shares = {i["symbol"]: (i["ext"].get("float_shares") or 0) for i in insts}
sub["float_shares"] = sub["symbol"].map(float_shares)
sub["float_mcap"] = sub["last_price"] * sub["float_shares"]   # 流通市值
```

流通股数的单位是股，与最新价相乘得到对应货币的金额。缺失股本不能当作真零市值；非正市值不能进入对数。股本、价格及换手来自不同请求时应确认时点一致，避免将最新股本用于过去的因子计算。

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

z-score按截面总体标准差ddof=0计算。若截面方差为零，这个因子没有区分能力，代码让它贡献0；若全列无有效值，则应报告数据不足。填零和填均值是具体插补策略，会改变分数分布，正式使用应比较剔除或插补方案。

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

封装展示同一计算链，不进行收益回测。默认count改为61，以对应60区间；不同count时要相应解释动量跨度，不把“有两行即可算出的变动”统称60日动量。检查权重长度、空池、缺字段和批量返回，是调用前后都需要的工作。

当前换手率和当前股本只用于当前打分。历史策略必须用当时可见的截面，信号形成后才在可执行时点交易，不能用今日快照回测过去。多因子模型还需流动性、风险警示和行业暴露等约束，全市场批量则要遵守额度并保留未返回清单。

## 7. FAQ

**Q：1. 权重只能采用1、1、-1吗？**

**A：** 这只是等权方向示例。可研究IC加权、风险约束或其他方法，但需训练测试分离和稳健性分析，不在同一历史段反复挑最好权重。

**Q：2. 可以加入波动率或其他因子吗？**

**A：** 可从K线计算波动、从快照读取振幅或从元数据读取规模，先明确时点、方向和标准化，新增变量仍需要样本外检验。

**Q：3. 数据调用是否有费用或权限要求？**

**A：** 需要API Key及股票池、批量历史和元数据权限，当前可用范围与费用以官方说明为准，不承诺固定免费量。

## 8. 小结

多因子分数的可复核性来自因子定义、名单、时点和标准化规则。先把缺值与窗口长度讲清，再做样本外评估；综合分数本身不是收益、概率或稳定性证明。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
