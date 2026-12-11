# Python实现KDJ：RSV窗口、递推初值与零区间处理

**一句话回答：**先按窗口高低价计算RSV，再用K和D的递推平滑，最后令J=3K-2D。经典9/3/3参数并不能单独保证与终端相同，还要明确初值、复权、缺失和高低区间为零时的处理。

## 1. 公式、边界与参数先公布

RSV=100×(C-Ln)/(Hn-Ln)，近n根范围包含当前已完成观察。默认K_t=(2/3)K_(t-1)+(1/3)RSV_t，D_t=(2/3)D_(t-1)+(1/3)K_t。D使用当前K，而不是上一K；rolling(3).mean()是简单均值，不能替代这种递归。

| 项目 | 本文约定 |
| --- | --- |
| RSV窗口n | 9 |
| K/D平滑 | 各3，alpha=1/3 |
| K/D初值 | 默认首有效RSV，可选前值50模式 |
| J | 3K-2D，不截断 |
| 状态线 | 按K严格>80、<20，边界归中间区 |
| 零高低宽度 | RSV与当根K/D/J未知，后续有效段重启 |

K/D在有效0至100输入及范围内初值的递推下通常保持0至100；J是线性放大差异，可能为负或超过100，不能把它裁剪成看似正常的摆动值。

## 2. 读取120根日线并实现两种种子

```bash
python -m pip install quantdash pandas numpy
# 密钥由QUANTDASH_API_KEY安全配置，不写真实值。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def clean_kline(raw):
    if raw is None or raw.empty:
        raise ValueError("日线为空")
    d = raw[["trade_date", "high", "low", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for name in ["high", "low", "close"]:
        d[name] = pd.to_numeric(d[name], errors="raise")
    x = d[["high", "low", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("价格异常")
    if ((d["high"] < d["close"]) | (d["low"] > d["close"])).any():
        raise ValueError("高低价关系不合法")
    return d

def kdj(d, n=9, k_smooth=3, d_smooth=3, seed="first_rsv"):
    if min(n,k_smooth,d_smooth) < 1 or seed not in ["first_rsv","50"]:
        raise ValueError("参数错误")
    lo = d["low"].rolling(n,min_periods=n).min()
    hi = d["high"].rolling(n,min_periods=n).max()
    width = hi-lo
    rsv = 100*(d["close"]-lo)/width.where(width > 0)
    k, dd = pd.Series(np.nan,index=d.index), pd.Series(np.nan,index=d.index)
    previous_k = previous_d = None
    for i,value in enumerate(rsv):
        if not np.isfinite(value):
            previous_k = previous_d = None
            continue  # 本根未知，后续有效段重新初始化，不沿用旧值。
        if previous_k is None:
            if seed == "first_rsv":
                current_k = current_d = float(value)
            else:
                current_k = (1-1/k_smooth)*50 + value/k_smooth
                current_d = (1-1/d_smooth)*50 + current_k/d_smooth
        else:
            current_k = (1-1/k_smooth)*previous_k + value/k_smooth
            current_d = (1-1/d_smooth)*previous_d + current_k/d_smooth
        k.iloc[i], dd.iloc[i] = current_k, current_d
        previous_k, previous_d = current_k, current_d
    out = d.copy()
    out["RSV"],out["K"],out["D"],out["J"] = rsv,k,dd,3*k-2*dd
    return out

d = clean_kline(qd.klines.get("600519.SH",period="1d",count=120,
                            adjust="forward",to_dataframe=True))
out = kdj(d,9,3,3)
print(out[["trade_date","K","D","J"]].tail(3))
```

first_rsv模式使首个有效K、D等于该RSV，与连续有效序列上的首值递归思路对应。50模式把上一K、D设为50后进行第一次更新，初期结果会不同。较长序列可能减弱种子影响，但不能以“count120”或“参数一样”保证可忽略；应取相同输入直接比较尾部差异。

若Hn=Ln，区间位置没有定义。此处不是用前值悄悄补掉当前未知，而是保留NaN并重启之后的有效段。部分终端采用保持前值或填50等其他约定，输出差异应解释，而非默认为某方错误。

## 3. 金叉、死叉与区域状态各自输出

```python
def kdj_state(symbol,count=120,seed="first_rsv"):
    d = clean_kline(qd.klines.get(symbol,period="1d",count=count,
                                adjust="forward",to_dataframe=True))
    o = kdj(d,seed=seed)
    last = o.iloc[-1]
    valid_last = np.isfinite(last[["K","D","J"]].to_numpy(dtype=float)).all()
    cross = "不可判定"
    if len(o) >= 2 and np.isfinite(o[["K","D"]].iloc[-2:].to_numpy()).all():
        prev = o.iloc[-2]
        cross = "金叉" if prev["K"] <= prev["D"] and last["K"] > last["D"] else "死叉" if prev["K"] >= prev["D"] and last["K"] < last["D"] else "无交叉"
    zone = "不可判定" if not valid_last else "高位" if last["K"] > 80 else "低位" if last["K"] < 20 else "中间区"
    return {"symbol":symbol,"last_date":str(last["trade_date"]),
            **{name:float(last[name]) if valid_last else None for name in ["K","D","J"]},
            "signal":cross,"zone":zone,"seed":seed}

print(kdj_state("600519.SH"))
# 同一输入可改seed="50"比较尾部敏感性，不能只靠周期一致假定数值相同。
```

交叉需要前后两根有效K/D，上一K≤D且当前K>D才算金叉，反向为死叉。仅知道今天K高于D不代表刚发生交叉。区域状态则只看当前K，不能把低位状态和低位交叉混用。

一组历史示例曾列K约24.7、D约38.0、J约-1.8，说明J可以低于0；它们是独立舍入后的显示值，用显示K/D反算可能得到-1.9，这不等于证明底层公式错误。本次没有取数或重算，也不将该组值当作今天行情。

## 4. 终端对齐与策略解释的限制

排查差异时依次核对同一标的、周期、日期、完成状态和HLC价格，再看复权方式、RSV窗口、K/D权重、种子、零区间与缺失政策。仅把平滑改成ewm和复权设为forward，不足以保证J完全一样。

前复权用于保持价格调整口径一致，不是任何用途的唯一正确价格；历史复权因子和数据修订也会改变结果。停牌缺日不能随意补价，当前观察必须以最后日期核验。

强趋势中K可以长期高于80或低于20，交叉也可能频繁。所谓低位金叉更可靠需要单独研究证据，不是公式结论。趋势过滤、成交量或止损作为新规则加入后，仍需考虑费用、下单时点和可成交限制。

## 5. 常见问题（FAQ）

**Q：1. KDJ必须从50开始吗？**

**A：** 不是唯一选择。本文默认首有效RSV为种子，并提供前值50递推模式；使用哪种应公开。即使长序列差异可能衰减，也要用同一尾部输入验证，而不能默认已经一致。

**Q：2. J与软件差很多先查什么？**

**A：** 先检查相同日期与HLC、复权和窗口，再核对递推权重、初始化及零区间处理。J会放大K/D差异，不能只改成相同9/3/3就宣称问题解决。

**Q：3. 低位金叉能直接当买点吗？**

**A：** 不能。交叉只是派生序列的关系改变，可能滞后或反复；应明确信号可知时点、执行方式和风险规则，并用多阶段、样本外数据验证。

**Q：4. 日线是否有固定免费额度？**

**A：** 这里不作这类承诺。具体标的范围、历史深度和批量能力取决于当前账号与官方说明，文章不沿用历史套餐名或升级建议。

## 6. 小结

KDJ复现最容易被忽略的是初值和缺失政策，而不是公式那一行。把零区间保留未知、将交叉与状态分开，并让J自然越界，才能对照不同实现的真实差别，不把技术指标误当确定交易结论。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
