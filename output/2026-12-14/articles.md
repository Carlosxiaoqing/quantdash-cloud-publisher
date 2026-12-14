# QuantDash 2026-12-14 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-14_1300_A_csdn -->
#### CSDN

来源：Sheet2 第162行｜配对交易怎么用 Python 做？价差 z-score 回测（附 A 股做空的现实限制）

标题：Python配对交易回测：批量复权价、价差z-score与做空约束

摘要：用两只银行股演示对齐日线、估计对冲比率和次日生效的价差信号，区分教学收益、前视偏差与可执行交易。

正文：

**一句话回答：** 配对交易先把两只证券的价格对齐，估计对冲比率，再对对数价差计算滚动z-score，研究偏离后是否回归。数据接口只负责输入；协整、估计时点、交易成本与能否借券，才决定这段计算能否变成可执行策略。

##### 1. 先区分价差研究和市场中性交易

两家同业银行可能一起上涨，但“涨跌相关”不足以说明两者的相对价格会回到固定区间。配对交易研究的是相对偏离：价差高时卖出A、买入B，价差低时反向操作；回到中心区域再退出。若缺少卖空腿，得到的只是单边均值回归变体，风险结构已经改变。

示例用工商银行601398.SH、建设银行601939.SH的250根复权日线。处理顺序是交易日内连接、OLS斜率、对数价差、60日滚动标准化、开平仓规则。不要把先得到相关系数当成完成整个检验，也不要把价差累计值当成账户收益率。

##### 2. 批量取数，按交易日保留共同样本

设置QUANTDASH_API_KEY后，所需包为quantdash、numpy和pandas。初始化读取环境变量，示例不写密钥。

```python
import numpy as np, pandas as pd
from quantdash import QuantDash

def load_pair(a, b, count=250):
    qd = QuantDash()                                   # 读取 QUANTDASH_API_KEY
    bt = qd.klines.batch([a, b], period="1d", count=count,
                         adjust="forward", to_dataframe=True)      # {symbol: DataFrame}
    pa = bt[a].sort_values("trade_date").set_index("trade_date")["close"]
    pb = bt[b].sort_values("trade_date").set_index("trade_date")["close"]
    return pd.concat([pa.rename("a"), pb.rename("b")], axis=1).dropna()  # 按交易日对齐

df = load_pair("601398.SH", "601939.SH", count=250)   # 工商银行 / 建设银行
```

`klines.batch`返回以代码为键的DataFrame。两腿分别排序后，用`trade_date`做索引再拼接，`dropna()`留下共同交易日。缺失不是零价格，停牌和上市时间不同可能缩短样本。对数输入必须为正，重复日期和非正价格应在正式研究前检查；前复权可减少除权机械跳变，却不能消除取数版本差异。

##### 3. 估计beta并把价差标准化

```python
def spread_z(df, win=60):
    la, lb = np.log(df["a"]), np.log(df["b"])
    beta = float(np.polyfit(lb, la, 1)[0])             # 对冲比率(最小二乘斜率)
    spread = la - beta * lb                             # 对数价差
    z = (spread - spread.rolling(win).mean()) / spread.rolling(win).std()
    out = df.copy(); out["spread"] = spread; out["z"] = z
    return out, beta

out, beta = spread_z(df, win=60)
print(f"对冲比率 beta={beta:.3f}  最新 z={out['z'].iloc[-1]:.2f}")
```

这里的价差是`log(A)-beta*log(B)`，并非两只股票的简单价格差。rolling均值和标准差把价差转成以标准差为单位的偏离；最初59个观测没有完整窗口，零标准差也没有可解释的标准化信号。

必须看到代码的边界：beta通过**完整250日样本**估计。随后把这个beta用于同一段历史，会把后来的信息带到早期。它适合展示价差构造，不能称为严格无前视的样本外回测。严格研究需先划训练期固定beta，再在后续测试期交易，或只使用每个决策时点之前的窗口估计。滚动beta还会改变价差自身的含义，要保持收益定义一致。

##### 4. 给信号加一日延迟，再读懂输出

```python
def backtest_pairs(out, entry=2.0, exit=0.5):
    z = out["z"].values
    pos, positions = 0, []
    for zi in z:
        if np.isnan(zi):
            positions.append(0); continue
        if pos == 0:
            if zi > entry:   pos = -1      # 价差偏高 → 做空价差(卖A买B)
            elif zi < -entry: pos = 1      # 价差偏低 → 做多价差(买A卖B)
        elif abs(zi) < exit:
            pos = 0                        # 回归到均值附近 → 平仓
        positions.append(pos)
    out = out.copy()
    out["pos"] = pd.Series(positions, index=out.index).shift(1).fillna(0)   # 信号次日生效
    out["pnl"] = out["pos"] * out["spread"].diff()                          # 价差日收益
    trades = int((out["pos"].diff().abs() > 0).sum())
    return out, round(float(out["pnl"].sum()), 4), trades

_, pnl, trades = backtest_pairs(out)
print(f"价差累计收益(对数单位)={pnl}  交易次数={trades}")
```

开仓阈值2.0，回归阈值0.5；区间内维持已有方向，预热缺值不持仓。`shift(1)`解决的是“收盘信号不能在同一收盘价无条件成交”，不能修复上一节的全样本beta问题。`spread.diff()`乘方向是价差的对数单位收益，不含两腿资金权重、保证金、借券成本与费用，不能直接标成实盘净值。

一组历史教学记录给出beta约0.347、末端z约1.14、累计价差约+0.028、7次仓位变动。这些数值不是本次执行结果，也不描述当前市场；数据日期、复权锚点与估计方式改变后都需要重新计算。小幅价差更说明不能忽视成本。

##### 5. 参数和实盘前提逐项核对

| 项目 | 示例含义 | 研究时需核对 |
| --- | --- | --- |
| count=250 | 两腿日线长度 | 对齐后实际剩余样本数 |
| beta | 全样本OLS斜率 | 改为训练期或滞后滚动估计 |
| win=60 | 价差标准化窗口 | 预热期、零方差与结构变化 |
| entry/exit | 2.0开仓、0.5平仓 | 参数敏感性，避免反复挑最好结果 |
| pos.shift(1) | 下一日使用仓位 | 成交价格、停牌与涨跌停限制 |
| pnl | 方向乘价差变化 | 不等同完整资金账户收益 |

A股个股融券的标的、券源和成本有实际限制；ETF也不能仅因是ETF就假定可以直接卖空。股指期货、合规可借券标的等载体各有门槛，换载体后还要重新验证两腿关系。协整检验可辅助判断价差平稳性，常见ADF方法依赖statsmodels，但检验通过不保证关系永久成立。重组和基本面变化都可能造成结构断裂。

佣金、印花税、借券利息和滑点尚未计入，频繁进出可能吞掉看似有利的微小偏离。用收盘数据进行历史研究时，还须防止复权锚点、股票池和参数选择带来的前视。

##### 6. FAQ

**Q：1. 有多空两腿就能免受大盘影响吗？**

**A：** 只有对冲比率和价差关系保持适用时，系统性风险才可能减少。关系断裂、持仓权重失配或借券变化都会让中性假设失效，并非无风险套利。

**Q：2. 应该怎样找候选配对？**

**A：** 可先在业务接近的同业证券里找相关性较高的组合，再检查协整与稳定性。单一相关系数无法证明价差会回归，也不能代替样本外检验。

**Q：3. 没有可用卖空渠道还值得研究吗？**

**A：** 可以用来理解相对估值与统计方法；若改成低估一方买入、回归后卖出，须明确这是单边策略，不能继续沿用市场中性收益和风险结论。

**Q：4. 数据调用是否涉及付费或额度？**

**A：** 接口使用需要API Key，相应历史数据与批量权限以官方当前说明和账户实际权限为准。本文不提供固定免费数量或套餐购买建议。

##### 7. 小结

取数、对齐、beta、价差和z-score组成了教学流程；可交易性的验证还需要协整复检、正确的估计时间与两腿费用。保留信号延迟，同时承认全样本估计的限制，才能把一段演示代码与可信的策略评价分开。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第103行｜如何用 Python 做量价分析？放量突破与 OBV 量价背离识别

标题：Python量价分析：放量突破、OBV与背离信号的边界

摘要：以复权日线计算相对均量、前期高点和OBV，区分价格确认、成交量方向代理与实际资金流。

正文：

**一句话回答：** 将成交量除以自身近期均量，可把“放量”变成条件；将收盘价与前N日高点比较，可识别放量突破；再看价格新高是否有OBV新高配合，得到量价背离提示。它们是研究信号，不是确认买卖点，更不是真实资金净流入统计。

##### 1. 先把价格和成交量的比较口径固定

价格越过前高而成交量不足，和价格上涨同时成交活跃，是不同的市场现象。这里用相对均量而非绝对股数，避免把大盘股和小盘股的成交规模直接相提并论。OBV则把涨日成交量记正、跌日记负，累计成一条方向代理曲线。

数据准备要保证时间顺序和日期对齐。用前复权价减少除权日的机械跳变，但成交量仍是接口返回的股数，不因为价格复权就自动成为“复权成交量”。停复牌、送转和股本变化都需单独检查，不能把OBV描述成可直接观测的资金进出。

##### 2. 从日线构造放量突破条件

依赖quantdash、numpy和pandas，客户端读取QUANTDASH_API_KEY。下例窗口20日、相对均量阈值1.5倍：

```python
import numpy as np, pandas as pd
from quantdash import QuantDash

def volume_price(symbol, count=250, vol_k=1.5, win=20):
    qd = QuantDash()                                    # 读取 QUANTDASH_API_KEY
    df = qd.klines.get(symbol, period="1d", count=count, adjust="forward", to_dataframe=True)
    df = df.sort_values("trade_date").reset_index(drop=True)

    df["vol_ma"] = df["volume"].rolling(win).mean()
    df["is_high_vol"] = df["volume"] > vol_k * df["vol_ma"]        # 放量：量 > K 倍均量
    df["hh"] = df["high"].rolling(win).max().shift(1)              # 前 win 日最高价
    df["breakout_vol"] = (df["close"] > df["hh"]) & df["is_high_vol"]   # 放量突破前高
    return df

df = volume_price("000001.SZ", count=250)
print("放量突破前高天数:", int(df["breakout_vol"].sum()))
print(df[df["breakout_vol"]][["trade_date", "close", "volume"]].tail(3).to_string(index=False))
```

`hh`先求滚动最高再`shift(1)`，所以比较对象不含当天最高价。均量则与代码一致，包含当日成交量；若研究要以“之前20日均量”为基准，应明确再滞后，不能混称同一个指标。窗口未满的记录没有完整参考，处理NaN时不能误补成有效突破。

历史教学样本曾在000001.SZ的250日区间记录9次信号；这不是新运行结果，区间更新后数量会变化。程序输出筛出的日期、收盘与成交股数，便于逐条复核突破是否与停牌、除权等事件重合。

##### 3. 给OBV增加可检查的背离条件

```python
def add_obv_divergence(df, win=20):
    df = df.copy()
    df["obv"] = (np.sign(df["close"].diff()).fillna(0) * df["volume"]).cumsum()
    df["price_nh"] = df["close"] >= df["close"].rolling(win).max()   # 价格创 win 日新高
    df["obv_nh"] = df["obv"] >= df["obv"].rolling(win).max()          # OBV 同期是否新高
    df["bearish_div"] = df["price_nh"] & (~df["obv_nh"])             # 价新高但量能未跟上
    return df

df = add_obv_divergence(df)
print("顶背离天数:", int(df["bearish_div"].sum()))
print(df[df["bearish_div"]][["trade_date", "close", "obv"]].tail(3).to_string(index=False))
```

价格处于20日窗口新高，而OBV没有同步达到窗口新高，被记为顶背离。平盘日价格差为零，因此不对累计值作正负贡献。这个滚动极值法是清晰的操作定义，不等同于“两个局部峰值”的所有技术分析画法；底背离可对称研究价格新低但OBV未新低。

同一历史教学区间曾出现7次顶背离。不要把这个次数写成今天刚获得的结果，也不要由此推导固定命中率。背离可能持续、失效或被新高覆盖，必须保留价格结构和风险约束。

##### 4. 字段与阈值怎样解释

| 项目 | 口径 | 使用时注意 |
| --- | --- | --- |
| volume | A股成交股数 | 不与“手”混用 |
| amount | 成交额 | 是价和数量共同影响的金额 |
| vol_k | 相对均量倍数 | 示例1.5，也可研究1.5–2.0等阈值 |
| win | 均量与新高窗口 | 示例20日，窗口不足时不完整 |
| hh | 前win日最高价 | 已滞后一日排除当日高点 |
| obv | 涨跌方向乘成交量的累计 | 不是逐笔买卖资金净额 |

`amount`方便按成交金额讨论交易活跃度，但不是“完全不受股价影响”；金额本来就包含价格。跨股票比较还受市值、流通盘和交易制度影响，必要时使用换手率或各自归一化尺度。OBV传统定义使用volume，不应在未说明时将它悄悄换成amount。

##### 5. 让信号与交易评价分开

一字板可能价格新高但成交稀少；停复牌可能使累积量发生阶跃。这些不是简单删除异常值就能解决，应按事件标注并评估是否剔除。复权后的高低收与原始成交股数要逐日对齐，不能把来自不同日期的数据拼在一起。

本示例只做指标扫描，没有订单和净值模拟。做策略回测时，收盘形成的条件至少应按可成交时点滞后使用，考虑涨跌停、停牌、手续费和滑点。放量也可能对应抛售；“量能确认”并不自动提高到确定性结论。阈值需要样本外检验，不能不断调参挑选最顺眼的历史片段。

##### 6. FAQ

**Q：1. 出现放量突破就可以直接买入吗？**

**A：** 不能这样推断。它只说明价格与活动量满足一组条件，可能继续也可能回落；还需评估市场环境、回踩结构、流动性及可承受风险。

**Q：2. OBV比直接看成交量多了什么？**

**A：** 它把成交股数与收盘涨跌方向结合，得到累计方向代理。单根成交量只表示大小，但OBV也不能证明真实资金净流入或买方身份。

**Q：3. 放量判断应该选择volume还是amount？**

**A：** 两者都可作为相对活动量指标，但含义不同。volume统计股数，amount统计交易金额；应统一基准并说明价格、流通盘的影响，经典OBV使用前者。

**Q：4. 数据权限和费用如何确认？**

**A：** 使用有效API Key，按实际日线、批量与全市场接口权限调用；额度和费用以官方当前说明为准，不在示例中承诺固定免费数量或套餐。

##### 7. 小结

三个条件分别回答活动量是否增大、价格是否越过过去的高点、累积方向代理是否同步。明确均量是否含当天、突破是否排除当天和OBV并非资金流，才能让量价分析具有可复核的口径。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第162行｜配对交易怎么用 Python 做？价差 z-score 回测（附 A 股做空的现实限制）

标题：两只股票相关就能套利吗？把配对交易的计算与现实约束讲清楚

摘要：从相关不等于价差回归切入，完整保留取数、标准化与回测代码，解释全样本估计和A股卖空限制。

正文：

**一句话回答：** 两只股票走势相似，只说明它们可能同涨同跌，不能保证价差总能回归。配对交易可以用Python计算，但从一条z-score曲线走到可交易的多空组合，还隔着统计关系、估计时点、费用和卖空条件。

##### 1. 配对交易到底押注什么

假设同业两家银行股长期联系紧密，一方相对另一方突然偏贵。策略押注的是这种相对偏离缩小，不是预测大盘明天涨跌。偏高时空A多B，偏低时多A空B；只有两腿都能落地，才有资格继续讨论对冲效果。

最容易被忽略的问题有三个：价格是否在相同交易日、价差是否有稳定的统计含义、生成历史信号时是否用了未来信息。下面按这三个问题展开计算，再回到A股现实条件。示例为601398.SH与601939.SH，窗口和阈值仅用于说明流程，不是交易推荐。

##### 2. 第一件事不是算相关，而是对齐数据

QuantDash客户端从QUANTDASH_API_KEY读取凭据。安装依赖quantdash、numpy、pandas后，可以批量获取两只股票的250根前复权日线：

```python
import numpy as np, pandas as pd
from quantdash import QuantDash

def load_pair(a, b, count=250):
    qd = QuantDash()                                   # 读取 QUANTDASH_API_KEY
    bt = qd.klines.batch([a, b], period="1d", count=count,
                         adjust="forward", to_dataframe=True)      # {symbol: DataFrame}
    pa = bt[a].sort_values("trade_date").set_index("trade_date")["close"]
    pb = bt[b].sort_values("trade_date").set_index("trade_date")["close"]
    return pd.concat([pa.rename("a"), pb.rename("b")], axis=1).dropna()  # 按交易日对齐

df = load_pair("601398.SH", "601939.SH", count=250)   # 工商银行 / 建设银行
```

这里的拼接并不是把第1行硬配第1行，而是用`trade_date`对齐，再删除任意一腿缺失的日期。上市时间、停牌以及数据缺口都会影响最后的共同区间。做对数运算前应排除非正价格，正式计算也要确认日期唯一。前复权处理除权造成的机械跳变，但重新取历史时的复权锚点仍需留档。

##### 3. 把“偏贵”写成可比较的量

```python
def spread_z(df, win=60):
    la, lb = np.log(df["a"]), np.log(df["b"])
    beta = float(np.polyfit(lb, la, 1)[0])             # 对冲比率(最小二乘斜率)
    spread = la - beta * lb                             # 对数价差
    z = (spread - spread.rolling(win).mean()) / spread.rolling(win).std()
    out = df.copy(); out["spread"] = spread; out["z"] = z
    return out, beta

out, beta = spread_z(df, win=60)
print(f"对冲比率 beta={beta:.3f}  最新 z={out['z'].iloc[-1]:.2f}")
```

先对价格取对数，再用B解释A的斜率作为beta，构造`log(A)-beta*log(B)`。这个数值经过60日滚动均值与标准差处理，才得到z-score。因此z=2的含义是相对所选窗口偏高约两个标准差，不是A比B贵两元。

代码清晰展示了方法，却有一个重要局限：beta是用整个样本估计的。若用它评价样本早期交易，就等于让早期持仓知道了后面的价格。诚实的做法是把这段视作教学构造；真正的样本外研究应在训练期估计、在之后的测试期使用，或把滚动估计严格滞后一日。滚动beta也会使价差序列变化，不能只换一行参数就宣称完成了可执行回测。

窗口未满时z为空，标准差为零时也不能把结果当作有效偏离。这些观测应该留在数据检查和预热处理中，而不是强行填成强信号。

##### 4. 再看一套最小开平仓规则

```python
def backtest_pairs(out, entry=2.0, exit=0.5):
    z = out["z"].values
    pos, positions = 0, []
    for zi in z:
        if np.isnan(zi):
            positions.append(0); continue
        if pos == 0:
            if zi > entry:   pos = -1      # 价差偏高 → 做空价差(卖A买B)
            elif zi < -entry: pos = 1      # 价差偏低 → 做多价差(买A卖B)
        elif abs(zi) < exit:
            pos = 0                        # 回归到均值附近 → 平仓
        positions.append(pos)
    out = out.copy()
    out["pos"] = pd.Series(positions, index=out.index).shift(1).fillna(0)   # 信号次日生效
    out["pnl"] = out["pos"] * out["spread"].diff()                          # 价差日收益
    trades = int((out["pos"].diff().abs() > 0).sum())
    return out, round(float(out["pnl"].sum()), 4), trades

_, pnl, trades = backtest_pairs(out)
print(f"价差累计收益(对数单位)={pnl}  交易次数={trades}")
```

这套规则在z超过2或低于-2时建立相反方向，绝对值回到0.5以内退出。仓位延迟一日，使今天收盘的信号作用于之后的收益。注意，这个延迟只处理成交时序，不能抹掉全样本beta产生的前视。

输出里的累计pnl是价差变化的累加，单位来自对数价差；它不是带本金、两腿权重和融资融券账单的净收益。历史教学例曾记录beta约0.347、末端z约1.14、累计约+0.028、7次仓位变化。这里没有新运行取数或回测，不能据这些历史数字判断今天是否存在套利机会。

| 需要设定的量 | 示例 | 它影响什么 |
| --- | --- | --- |
| 日线数量 | 250 | 可用估计样本及对齐长度 |
| 标准化窗口 | 60日 | 偏离参考的中心和波动 |
| 建仓阈值 | ±2.0 | 何时进入偏离状态 |
| 退出阈值 | 0.5 | 多接近中心才平仓 |
| 仓位延迟 | 1日 | 信号能作用的第一个收益区间 |

##### 5. 为什么有代码仍不代表能在A股照做

第一道门是统计关系。相关性高并不意味着价差平稳，可以用协整相关检验与ADF方法作进一步判断，相关工具如statsmodels需要另行依赖。检验还应随时间复核，行业变化、重组等都可能让旧关系不再成立。

第二道门是交易载体。普通个股卖空涉及融券资格、券源和利息；两只ETF也不是天然可空。若换成期货或可借券载体，应重新检查合约和风险；若只买“便宜的一腿”，则保留了方向敞口，已经不是同一种策略。

第三道门是净收益。两腿的佣金、税费、滑点与借券成本都可能侵蚀小幅价差。示例没有模拟这些成本，也没有保证涨跌停、停牌时能按预期成交。不要在成本未知时，把教学pnl包装成已经验证的赚钱能力。

##### 6. FAQ

**Q：1. 配对交易为什么不等于没有市场风险？**

**A：** 中性只是建立在适用对冲比率和稳定相对关系上的目标。两腿无法同步成交、关系改变或持仓失配时，仍可能出现显著亏损。

**Q：2. 候选股票只要相关系数够高就行吗？**

**A：** 不够。可以从同业和相近业务筛起，再验证价差的稳定与协整性质；相关性只是初筛信息，不能证明将来一定回归。

**Q：3. 不能融券时，研究还能如何使用？**

**A：** 可以理解相对强弱，也可以另行评估合规载体或单边版本。但必须重新定义风险与收益，不能把多空演示结果直接迁到仅做多的账户。

**Q：4. 批量历史数据是否需要相应权限？**

**A：** 需要有效API Key和所用接口的实际权限；额度、可查询范围等查看官方当前说明，不将历史套餐或固定免费额度视为长期承诺。

##### 7. 小结

配对交易最值得保留的不是某个阈值，而是一条清楚的验证链：共同日期的价格，合理的价差，决策时点可获得的参数，最后才是能执行的持仓。缺少其中一环，漂亮的均值回归图也只是一项研究现象。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-14_1500_A_csdn -->
#### CSDN

来源：Sheet2 第170行｜如何用 Python 算多只股票的相关性矩阵与组合波动率？

标题：Python组合风险计算：相关矩阵、年化波动与欧拉贡献

摘要：完整实现六证券收益矩阵和风险贡献，修正列顺序、缺失补值及边际风险定义，历史结果仅作示例。

正文：

**一句话回答：** 组合波动率由权重和协方差共同决定，不能把各股波动率直接相加。批量复权日线变成共同日期收益率后，可计算相关矩阵、年化风险及欧拉风险贡献。

##### 1. 等权为何不等于独立风险

六只证券等权，并不等于六份独立风险。如果多只银行和保险股受相同因素驱动，证券数量增加可能只是在同一方向上重复暴露。示例组合包括600519.SH、000001.SZ、601318.SH、600036.SH、000858.SZ、300750.SZ，以120根日线展示计算。

##### 2. 取复权收盘并统一收益日期

```python
from quantdash import QuantDash
import pandas as pd, numpy as np

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

portfolio = ["600519.SH", "000001.SZ", "601318.SH",
             "600036.SH", "000858.SZ", "300750.SZ"]

kb = qd.klines.batch(portfolio, period="1d", count=120, adjust="forward",
                     to_dataframe=True)   # 返回 {symbol: DataFrame}
```

```python
closes = pd.DataFrame({
    s: d.sort_values("trade_date").set_index("trade_date")["close"]
    for s, d in kb.items()
})
closes = closes.reindex(columns=portfolio)
rets = closes.pct_change(fill_method=None).dropna()     # 对齐交易日后的日收益率
print("收益率矩阵形状:", rets.shape)     # 例如 (119, 6)
```

收益用相邻有效交易日收盘计算；缺失日期不应默认前向填充，否则会制造零收益或不一致跨度。下面按共同完整观测估计协方差，样本可能少于119行。quantdash、pandas和numpy为依赖，凭据由QUANTDASH_API_KEY读取。跨市场时还要单独处理不同交易日和收盘时点，不能把按日期拼表当成同时可交易。

##### 3. 相关系数解释共同变化程度

```python
corr = rets.corr()
print(corr.round(2).to_string())
```

历史教学矩阵中，000001与601318曾约0.64，600519与000001约0.48、与601318约0.56；300750与前三者的示例相关约0.17、0.08、0.25。它们仅属于当时窗口，不是本次查询结果，也不能据此认定某证券永远适合分散。共同下跌时相关可能升高，但并非所有危机都严格变成1。

##### 4. 年化风险与可相加的贡献

```python
w = np.repeat(1 / len(portfolio), len(portfolio))   # 等权组合
cov = rets.cov() * 252                               # 年化协方差矩阵
port_vol = np.sqrt(w @ cov.values @ w)               # 年化组合波动率
print("年化组合波动率:", round(port_vol, 4))          # 实测约 0.177

# 边际风险贡献 -> 风险贡献（RC 之和 = 组合波动率）
mrc = (cov.values @ w) / port_vol
rc = w * mrc
risk_contrib = pd.Series(rc, index=portfolio).sort_values(ascending=False)
print("各标的风险贡献:\n", risk_contrib.round(4).to_string())
print("RC 合计校验:", round(risk_contrib.sum(), 4))   # ≈ port_vol
```

这里把原始协方差乘252作为日频年化近似。`Sigma @ w`是协方差加权项，严格的边际波动贡献为该项除以组合波动率；再乘各自权重得到RC，其合计应接近总波动。不要把未除波动率的向量直接称为每单位权重的边际波动。

历史演示曾得到等权年化波动约0.177，该数字依赖完整样本、权重和估计方法，不代表当前风险。RC可以为负，表示该成分对当时组合有对冲作用；负值不是负风险或保证获利。若组合波动为零，则贡献分母为零，需要停止分解而非返回无限值。

| 量 | 表达式 | 含义 |
| --- | --- | --- |
| 年化协方差 | 日收益cov×252 | 依频率定义的近似尺度 |
| 组合波动 | sqrt(wᵀΣw) | 组合收益标准差 |
| 边际波动贡献 | Σw/σ | 权重变化的一阶影响 |
| RC | w⊙(Σw)/σ | 合计等于组合波动 |
| 平均两两相关 | 上三角非对角均值 | 不含自身相关的1 |

##### 5. 封装时把权重顺序写死

```python
def portfolio_risk(symbols, weights=None, count=120):
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError("证券代码必须非空且唯一")
    qd = QuantDash()
    kb = qd.klines.batch(symbols, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    if set(kb) != set(symbols):
        raise ValueError("批量返回证券不完整")
    closes = pd.DataFrame({s: kb[s].sort_values("trade_date")
                           .set_index("trade_date")["close"] for s in symbols})
    rets = closes.reindex(columns=symbols).pct_change(fill_method=None).dropna()
    if len(rets) < 2:
        raise ValueError("共同收益观测不足")
    w = (np.repeat(1 / len(symbols), len(symbols)) if weights is None
         else np.asarray(weights, dtype=float))
    if w.shape != (len(symbols),) or not np.isfinite(w).all() or not np.isclose(w.sum(), 1):
        raise ValueError("权重长度、有限值或合计不正确")
    cov = rets.cov() * 252
    variance = float(w @ cov.values @ w)
    if not np.isfinite(variance) or variance <= 0:
        raise ValueError("组合方差无效，不能分解")
    vol = float(np.sqrt(variance))
    rc = pd.Series(w * (cov.values @ w) / vol, index=cov.columns)
    values = rets.corr().values[np.triu_indices(len(symbols), 1)]
    avg = float(values.mean()) if len(values) else None
    return {"port_vol": round(vol, 4), "avg_corr": avg,
            "risk_contrib": rc.round(4).to_dict()}

print(portfolio_risk(portfolio))
```

权重和cov列顺序若错位，矩阵乘法仍可能给出一个数，却对应错误的投资组合。封装明确按输入symbols重新排列列，并检查长度、重复代码、权重和及有限值；批量缺证券时直接报告，而不是默默用其他顺序继续。单只证券没有两两相关均值，返回空值表达不适用。

窗口过短噪声大，过长则可能掩盖结构变化；60日以下尤其需要留意估计误差，但任何长度都不是稳定性的保证。周频年化一般用52，日频示例用252，不能在相同结果里混搭。这里没有优化权重、执行再平衡或计算费用。

##### 6. FAQ

**Q：1. 组合波动为何常小于各股波动的加权平均？**

**A：** 在非负权重等条件下，未完全正相关的收益具有分散化作用。相关性不为1时协方差项不会全部满额叠加，但实际效果仍依权重与样本关系而定。

**Q：2. RC相加等于总波动的依据是什么？**

**A：** 波动率对权重是一次齐次函数，欧拉分解给出各权重乘边际波动的合计。零波动或不合适的协方差估计需要先处理。

**Q：3. 可以进一步计算风险平价吗？**

**A：** 可以在协方差基础上求解使各成分RC满足目标的权重，但这需要额外优化和约束；本例只提供风险分解，不冒充风险平价求解器。

**Q：4. 批量历史查询有何权限前提？**

**A：** 需要有效API Key和对应历史、批量及市场权限。当前配额和收费以官方说明为准，不提供固定免费数量。

##### 7. 小结

先统一日期和列顺序，再分解风险，是组合体检的核心。历史相关系数只是一个窗口估计，风险贡献也不等于收益贡献；保留输入、权重与窗口，结论才可复查。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第110行｜如何用 Python 监控 A 股涨停跌停与封板/炸板？

标题：Python涨跌停监控：当日限价、盘口封单与连续状态记录

摘要：用全A快照、标的限价和五档盘口建立观察链，区分近板、封板与炸板，不把一次快照或挂单量当作成交保证。

正文：

**一句话回答：** 先取得每只证券当日的limit_up与limit_down，再比较最新价，最后用盘口及连续时间记录判断封板状态变化。固定±10%不足以覆盖不同制度；单次快照也不足以证明发生过炸板或封单将一直存在。

##### 1. 先用当日字段，而不是手算一个统一比例

板块、风险警示、上市阶段及临时制度都会影响价格限制。本文不把ST、次新或北交所概括成永久不变的单一比例，使用元数据给出的当日适用值，并保留时间和缺失标记。该字段仍需核对数据更新时间，不能把陈旧元数据视为当日交易所真值。

##### 2. 快照与限价按symbol映射

依赖quantdash和pandas，客户端从QUANTDASH_API_KEY读取凭据：

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
codes = q["symbol"].tolist()

# 涨跌停价来自 instruments 的 ext（交易所口径，已含 ST/次新差异）
insts = qd.instruments.batch(codes)
lu = {i["symbol"]: i["ext"].get("limit_up")   for i in insts}
ld = {i["symbol"]: i["ext"].get("limit_down") for i in insts}
q["limit_up"]   = q["symbol"].map(lu)
q["limit_down"] = q["symbol"].map(ld)
```

quotes与instruments是两个请求，可能并非同一时刻。应检查代码匹配、字段有效性与日期，limit值为空或不适用时单列待核验，不能拿零或旧值参与比较。停牌、未开盘、无有效最新价也应先过滤；volume为零是线索，不能单靠它识别所有停牌。

##### 3. 容差分类只能先叫“接近限价”

```python
q["is_limit_up"]= q["last_price"] >= q["limit_up"]   * 0.999
q["is_limit_down"] = q["last_price"] <= q["limit_down"] * 1.001

up   = q[q["is_limit_up"]]
down = q[q["is_limit_down"]]
print(f"涨停家数: {len(up)}   跌停家数: {len(down)}")
print(up[["symbol", "ext.name", "last_price", "limit_up", "ext.change_pct"]]
      .head(10).to_string(index=False))
```

0.999和1.001给出约0.1%的宽容差，在部分价位上会包含尚未真正触及涨跌停的证券。因此这里得到的是教学近板候选，不应把打印的“涨停家数”当成严格交易所封板统计。严谨判断应依据tick_size进行价格量化、确认当日有效限价，并把近板与真正触板分开。

| 字段 | 来源 | 含义/限制 |
| --- | --- | --- |
| last_price | quotes | 最新快照价格，需核对时间 |
| limit_up/limit_down | instruments.ext | 当日适用限价，缺失不强行估算 |
| ext.change_pct | quotes.ext | 小数形式涨跌幅，0.03为3% |
| ext.turnover_rate | quotes.ext | 小数形式换手率，字段依实际返回 |
| tick_size | instruments.ext | 价格最小变动单位，用于量化比较 |

##### 4. 盘口封单只描述此刻的挂单

```python
def seal_strength(symbol):
    d = qd.depth.get(symbol)   # dict: bid_prices/bid_volumes/ask_prices/ask_volumes
    lu_px = insts_map[symbol]["ext"].get("limit_up")
    bid1_px, bid1_vol = d["bid_prices"][0], d["bid_volumes"][0]
    sealed = abs(bid1_px - lu_px) < 1e-6 and bid1_vol > 0   # 买一在涨停价且有封单
    return {"symbol": symbol, "bid1_px": bid1_px, "seal_vol": bid1_vol, "sealed": sealed}

insts_map = {i["symbol"]: i for i in insts}
for s in up["symbol"].head(5):
    print(seal_strength(s))
```

函数读取买一价和量，观察买一是否在涨停价且仍有挂单。正式处理要检查数组非空、limit_up有效与盘口时间戳；1e-6是示例浮点容差，不代替不同证券的tick规则。卖档是否存在、报价是否同步也应记录，而非只看一个布尔值。

`bid_prices/bid_volumes`与`ask_prices/ask_volumes`按档位对应，symbol、region、timestamp用于识别证券、市场和观察时间。单帧封单很大也可能撤销，不能推断封得必牢。若与当日成交额比较，应先把挂单股数乘对应价格变成挂单金额，不能用“股”直接除以“元”下结论。

##### 5. 封装快照与记录状态迁移

```python
def limit_board_snapshot():
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    insts = qd.instruments.batch(q["symbol"].tolist())
    lu = {i["symbol"]: i["ext"].get("limit_up") for i in insts}
    ld = {i["symbol"]: i["ext"].get("limit_down") for i in insts}
    q["limit_up"] = q["symbol"].map(lu); q["limit_down"] = q["symbol"].map(ld)
    up = q[q["last_price"] >= q["limit_up"] * 0.999]
    down = q[q["last_price"] <= q["limit_down"] * 1.001]
    return {"涨停": len(up), "跌停": len(down),
            "涨停清单": up[["symbol", "ext.name"]].values.tolist()}

print(limit_board_snapshot()["涨停"], "只涨停")
```

封装仅返回快照分类，并未自动识别历史炸板。动态观察需保存连续时间的价格、限价、买一挂单和成交信息，定义从“已确认封板”到“价格离开涨停/挂单变化”的转换。轮询会漏掉两个采样点之间的短暂开板，不能称为逐笔事件全捕获。

一字板与盘中封板也应结合当日价格路径和成交活动判断；当下振幅或单帧状态不足以断言全天封死。quotes/depth为快照能力，真实时延需测量，不提供固定秒级延迟或可交易性保证。停牌、异常价格和不同市场规则应在汇总前剔除或单独列示。

##### 6. FAQ

**Q：1. 为什么不直接用昨收乘1.1？**

**A：** 证券适用规则、上市阶段和舍入单位不同，且有无涨跌幅限制的日期。取得当日有效限价并核验时间，比统一比例更可靠，但元数据本身也要检查。

**Q：2. 怎样理解封单大小？**

**A：** 它是某时点的挂单存量，需结合价位、流动性、已成交量和后续撤单变化观察。跨单位比较应换算成金额，不能由绝对股数保证封板稳固。

**Q：3. 单次调用能识别炸板吗？**

**A：** 不能完整识别。需要有先前封板状态和后续离板记录，说明采样间隔与漏检风险；单帧最多证明当前看到的状态。

**Q：4. 全市场与盘口调用需要哪些权限？**

**A：** 有效API Key及对应股票池、盘口、元数据权限是前提，额度和费用按官方当前说明确认，不引用历史套餐或固定免费规模。

##### 7. 小结

监控应分成近板候选、当下盘口确认和连续状态变化三个层次。保留每个层次的时间、口径和缺失，比把所有结果统称“涨停与炸板识别”更便于复核，也避免将挂单误认为确定成交。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第170行｜如何用 Python 算多只股票的相关性矩阵与组合波动率？

标题：股票买了六只，风险就分散了吗？用协方差给组合做体检

摘要：完整实现六证券收益矩阵和风险贡献，修正列顺序、缺失补值及边际风险定义，历史结果仅作示例。

正文：

**一句话回答：** 分散化不是“多买几只”的计数题。每只证券有多大波动、它们是否一起变化，以及你给了多少权重，必须一起进入协方差计算，才能判断风险集中在哪里。

##### 1. 等权为何不等于独立风险

如果账户里的股票都被同一个行业因素驱动，六只也可能像一个方向的放大器。下面选六只A股作为教学组合，用同一段120根复权日线建立收益矩阵，再把总体波动拆到成分，而不是凭持仓数量判断是否分散。

##### 2. 取复权收盘并统一收益日期

```python
from quantdash import QuantDash
import pandas as pd, numpy as np

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

portfolio = ["600519.SH", "000001.SZ", "601318.SH",
             "600036.SH", "000858.SZ", "300750.SZ"]

kb = qd.klines.batch(portfolio, period="1d", count=120, adjust="forward",
                     to_dataframe=True)   # 返回 {symbol: DataFrame}
```

```python
closes = pd.DataFrame({
    s: d.sort_values("trade_date").set_index("trade_date")["close"]
    for s, d in kb.items()
})
closes = closes.reindex(columns=portfolio)
rets = closes.pct_change(fill_method=None).dropna()     # 对齐交易日后的日收益率
print("收益率矩阵形状:", rets.shape)     # 例如 (119, 6)
```

拼接收盘后，先关闭pct_change的默认补值，再保留共同有效收益行。否则休市或数据缺口可能被伪装成零波动。实际行数未必为119。环境中需要quantdash、numpy和pandas；跨市场还需对收盘时间和日历另外作时点分析。

##### 3. 相关系数解释共同变化程度

```python
corr = rets.corr()
print(corr.round(2).to_string())
```

在一份历史示例里，平安银行与中国平安相关为0.64，茅台与二者分别0.48、0.56；宁德时代对这三只股票约为0.17、0.08、0.25。这里不更新这些数字，也不据此推荐分散标的。历史窗口之外，相关可能显著变化，压力期也不必精确等于1。

##### 4. 年化风险与可相加的贡献

```python
w = np.repeat(1 / len(portfolio), len(portfolio))   # 等权组合
cov = rets.cov() * 252                               # 年化协方差矩阵
port_vol = np.sqrt(w @ cov.values @ w)               # 年化组合波动率
print("年化组合波动率:", round(port_vol, 4))          # 实测约 0.177

# 边际风险贡献 -> 风险贡献（RC 之和 = 组合波动率）
mrc = (cov.values @ w) / port_vol
rc = w * mrc
risk_contrib = pd.Series(rc, index=portfolio).sort_values(ascending=False)
print("各标的风险贡献:\n", risk_contrib.round(4).to_string())
print("RC 合计校验:", round(risk_contrib.sum(), 4))   # ≈ port_vol
```

风险贡献的顺序是先得到年化协方差，再计算组合标准差，最后做欧拉分解。协方差矩阵乘权重还不是边际波动本身：须除以组合标准差，再乘各项权重，得到可相加的RC。这样合计才与总风险对应。

过去的教学计算记录约17.7%的年化波动，这不是今日组合测量。某一项RC为负意味着它在该权重结构中抵消部分波动，并不等于证券没有风险。总波动为零时无法再按本公式相除，应先报告退化样本。

| 量 | 表达式 | 含义 |
| --- | --- | --- |
| 年化协方差 | 日收益cov×252 | 依频率定义的近似尺度 |
| 组合波动 | sqrt(wᵀΣw) | 组合收益标准差 |
| 边际波动贡献 | Σw/σ | 权重变化的一阶影响 |
| RC | w⊙(Σw)/σ | 合计等于组合波动 |
| 平均两两相关 | 上三角非对角均值 | 不含自身相关的1 |

##### 5. 封装时把权重顺序写死

```python
def portfolio_risk(symbols, weights=None, count=120):
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError("证券代码必须非空且唯一")
    qd = QuantDash()
    kb = qd.klines.batch(symbols, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    if set(kb) != set(symbols):
        raise ValueError("批量返回证券不完整")
    closes = pd.DataFrame({s: kb[s].sort_values("trade_date")
                           .set_index("trade_date")["close"] for s in symbols})
    rets = closes.reindex(columns=symbols).pct_change(fill_method=None).dropna()
    if len(rets) < 2:
        raise ValueError("共同收益观测不足")
    w = (np.repeat(1 / len(symbols), len(symbols)) if weights is None
         else np.asarray(weights, dtype=float))
    if w.shape != (len(symbols),) or not np.isfinite(w).all() or not np.isclose(w.sum(), 1):
        raise ValueError("权重长度、有限值或合计不正确")
    cov = rets.cov() * 252
    variance = float(w @ cov.values @ w)
    if not np.isfinite(variance) or variance <= 0:
        raise ValueError("组合方差无效，不能分解")
    vol = float(np.sqrt(variance))
    rc = pd.Series(w * (cov.values @ w) / vol, index=cov.columns)
    values = rets.corr().values[np.triu_indices(len(symbols), 1)]
    avg = float(values.mean()) if len(values) else None
    return {"port_vol": round(vol, 4), "avg_corr": avg,
            "risk_contrib": rc.round(4).to_dict()}

print(portfolio_risk(portfolio))
```

比公式更隐蔽的是列错位：形状完全合法的乘法也可能把A的权重分给B。函数因此固定证券顺序、拒绝不完整批量结果和无效权重。只有一只股票时不存在非对角证券对，平均相关留空而不是硬填一个数。

样本长度是噪声与变化速度之间的选择，短于60日更需警惕估计不稳，拉长也不保证未来关系持续。年化必须跟收益频率一致：周频52、日频例子252。下面没有实际调仓或费用模拟，不能把风险体检称为策略表现。

##### 6. FAQ

**Q：1. 等权持有为何仍可能高度集中？**

**A：** 相同权重只平均了资金，并没有平均驱动因素。若多只股票同步波动，相关性会使组合继续集中于共同方向。

**Q：2. 风险贡献为什么能够加总？**

**A：** 欧拉分解把一次齐次的组合标准差分到各权重；严格边际项含除以总波动这一步，因此不能随意省略分母。

**Q：3. 知道RC后就得到风险平价组合了吗？**

**A：** 没有。还需在约束下寻找权重并验证估计稳定性；眼前RC只是现有组合的体检结果，不是已经求解的最优答案。

**Q：4. 示例是否承诺批量数据免费可用？**

**A：** 不承诺。接口调用依赖凭据、当前额度和功能权限，实际范围以官方及账户情况为准，不沿用历史套餐宣传。

##### 7. 小结

把风险集中看清楚，比简单把资金分成若干份更有意义。但窗口外相关关系会变，分解也不会自动给出最佳仓位。先理解自己算出的量，再决定是否另做优化。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-14_1300_B_csdn -->
#### CSDN

来源：Sheet2 第164行｜如何用 Python 做动量选股（相对强弱排名）？找出近期最强势的股票

标题：Python动量选股：成交额筛选、20日收益排名与多周期交集

摘要：完整实现当前候选筛选、复权收益排名与双周期交集，并说明样本时点、缺失历史及动量反转风险。

正文：

**一句话回答：** 用当前成交额选择候选，再批量取得复权日线，计算20日收益并按降序排列，是一个可以核对每一步的动量筛选器。它筛出区间相对强势，不预测下一天收益。

##### 1. 从候选池开始，而不是直接追涨幅榜

复权、请求组织与流动性是三个独立问题：除权机械跳变会扭曲收益，逐只取数会增加请求开销，流动性不足则让纸上排名与实际成交脱节。示例以全A当前快照的成交额排序，选出200只候选；这是一张当前筛选表，不能直接反过来当成过去某天可见的股票池。

```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()                                        # 读取 QUANTDASH_API_KEY
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 当前全A快照
# 用当日成交额取流动性最好的前 N 只作为候选（避免选到买不进的小票）
cand = q.sort_values("amount", ascending=False)["symbol"].head(200).tolist()
```

成交额过滤改善的是样本交易活跃度，不保证涨停时能买到，也不保证下跌时能退出。盘中amount是截至取样时点的累计金额，同一时点比较才有意义；停牌、缺值和异常报价要先检查。quantdash和pandas是示例依赖，API Key由客户端读取。

##### 2. 按区间收益排名，短样本直接跳过

```python
def momentum_rank(symbols, lookback=20, count=30):
    qd = QuantDash()
    bt = qd.klines.batch(symbols, period="1d", count=count,
                         adjust="forward", to_dataframe=True)   # 返回 {symbol: DataFrame}
    rows = []
    for s, df in bt.items():
        df = df.sort_values("trade_date")
        if len(df) < lookback + 1:
            continue
        ret = df["close"].iloc[-1] / df["close"].iloc[-1 - lookback] - 1   # N 日区间收益
        rows.append({"symbol": s, "name": df["name"].iloc[-1], "ret_Nd": round(float(ret), 4)})
    res = pd.DataFrame(rows).sort_values("ret_Nd", ascending=False).reset_index(drop=True)
    res.insert(0, "rank", range(1, len(res) + 1))
    return res

rank = momentum_rank(cand, lookback=20, count=30)
print(rank.head(10).to_string(index=False))
```

收益的分母取倒数第`lookback+1`个收盘，因此计算20个交易区间至少需要21个观测。`count=30`留有余量；不足的证券跳过，而不是把它们填成零涨幅。日期需排序、代码需唯一，若一个标的缺少name字段，应在数据映射时明确处理；若所有返回都为空，排序前也需要先检查结果是否含收益列。

历史教学记录采用的是成交额Top20候选，并非上面代码的200只。该记录的前五项为XD剑桥科45.98%、远东股份43.60%、源杰科技26.94%、兴森科技20.73%、天孚通信16.18%。它们仅说明当时那一候选集的20日排序，不是本次查询结果，不应在改成200只后继续称为新输出。

##### 3. 用20日与60日交集观察持续性

```python
def multi_period(symbols):
    r20 = momentum_rank(symbols, lookback=20, count=40).rename(columns={"ret_Nd": "r20"})
    r60 = momentum_rank(symbols, lookback=60, count=80).rename(columns={"ret_Nd": "r60"})
    m = r20.merge(r60[["symbol", "r60"]], on="symbol")
    # 要求 20 日与 60 日动量都为正 → 更稳的强势
    strong = m[(m["r20"] > 0) & (m["r60"] > 0)].sort_values("r20", ascending=False)
    return strong

print(multi_period(cand).head(10).to_string(index=False))
```

先分别获取20日与60日排名，再按symbol合并，只保留两个收益都为正的记录，最后仍按20日收益排序。两组查询分别取40与80根，满足各自的预热需求。交集减少的是定义上“一个周期强、另一个周期弱”的样本，不保证更高收益；两个条件也会减少候选数量。

##### 4. 参数口径与数据检查

| 项目 | 示例 | 需要确认的边界 |
| --- | --- | --- |
| universes | CN_Stock | 当前时点全A范围，不是历史成分表 |
| amount | 当日成交额 | 统一快照时点与币种/单位 |
| adjust | forward | 减少除权导致的收益失真 |
| lookback | 20、60 | 可扩展120等周期，但先定义问题 |
| count | 大于lookback | 要有lookback+1个有效价格 |
| ret_Nd | 期末/期初-1 | 是区间简单收益，不是年化收益 |

前复权应与数据版本一起保存；更换取数日期后，长期比较不宜只依赖未留档的重算。排名舍入到四位小数便于展示，但近似相同的收益可能出现并列，精细研究可保留原始精度后再显示。

##### 5. 使用排名时最容易漏掉什么

动量存在反转，近期最强并不排除随后的剧烈回撤。分散、仓位约束和交易成本是额外的策略问题，不能靠选第一名代替。新股有效历史不足应剔除或另作定义，停复牌也可能使区间收益不具有同样的可比性。

更重要的是时间一致性。用当前快照筛选活跃证券再回测过去，已经用了当时未知的成交活跃度和存续信息。历史研究需按当时上市时间、可用成分、流动性和可交易状态重建候选池，同时承认当前接口可能缺少退市股。信号形成和下一次可执行成交之间还应有明确时序，不把收盘排名当作同价成交。

##### 6. FAQ

**Q：1. 动量排名和每天的涨幅榜有什么不同？**

**A：** 动量比较20日、60日等完整区间，而不是仅比较今天。多周期共同为正可以排除一部分单日突升，但不能证明未来持续。

**Q：2. 是否应减去指数或行业的区间收益？**

**A：** 可将证券区间收益减去同一期间的宽基或行业收益，作为超额动量。比较区间和复权口径必须一致，否则相减失去含义。

**Q：3. 几百只股票同时取数怎样处理限频？**

**A：** 批量接口提供分批、并发及部分429/5xx重试处理；仍需遵守实际限额，可将长历史缓存到本地，按批组织并检查缺失返回。

**Q：4. 调用这些数据是否需要相应额度？**

**A：** 客户端需要API Key，历史、批量和股票池接口按账户实际权限使用。当前额度及费用查看官方说明，不继承固定免费数字。

##### 7. 小结

把候选池、前复权区间收益与多周期交集连起来，可以得到可检查的动量筛选流程。工程上留存失败和缺样本记录，研究上区分当前筛选与历史回测，排名才不会被误当成收益承诺。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第105行｜网格交易怎么用 Python 准备数据并回测？（含手续费才是真相）

标题：Python网格回测：分位区间、ATR格距与未平仓风险

摘要：完整演示日线网格准备与计费模型，说明全样本区间、格线成交和浮亏遗漏如何影响结论。

正文：

**一句话回答：** 网格的数据准备包含区间、格数和格距，代码可以用分位数和ATR把它们写清楚。但只统计已配对卖出的利润，会遗漏期末持仓；用全样本定区间再回测同一段历史，还带有前视。网格评估必须先承认这些模型边界。

##### 1. 网格赚取的是什么差价

价格向下穿过预先规定的格线时分批买入，向上穿越时分批卖出，目的是研究震荡往返能否覆盖费用。格距太小，频繁成交可能只给费用增加贡献；格距太大，又可能长期没有交易。单边上涨会卖光后踏空，单边下跌则可能不断积累库存。

因此下面的流程并不是证明某个参数赚钱，而是拆解数据、成交假设和费用。标的510300.SH为教学ETF，所给阈值不代表对该证券的交易建议。依赖quantdash、numpy、pandas，凭据从QUANTDASH_API_KEY读取。

##### 2. 先得到分位区间与ATR参考尺

```python
import numpy as np, pandas as pd
from quantdash import QuantDash

def grid_prep(symbol, count=250, n_grids=10):
    qd = QuantDash()                                   # 读取 QUANTDASH_API_KEY
    df = qd.klines.get(symbol, period="1d", count=count, adjust="forward", to_dataframe=True)
    df = df.sort_values("trade_date").reset_index(drop=True)

    # 区间：用 10%/90% 分位数，避免被极端值拉宽（比直接 min/max 更实用）
    lo_q, hi_q = df["close"].quantile(0.10), df["close"].quantile(0.90)
    levels = np.linspace(lo_q, hi_q, n_grids + 1)      # n_grids 格 → n_grids+1 条线

    # ATR(14) 作为"格距是否合理"的参考尺子
    tr = pd.concat([(df["high"] - df["low"]),
                    (df["high"] - df["close"].shift()).abs(),
                    (df["low"] - df["close"].shift()).abs()], axis=1).max(axis=1)
    atr = float(tr.rolling(14).mean().iloc[-1])
    return df, levels, atr

df, levels, atr = grid_prep("510300.SH", count=250, n_grids=10)   # 沪深300ETF
print("区间: %.3f ~ %.3f | ATR14=%.4f" % (df["low"].min(), df["high"].max(), atr))
print("网格线:", [round(x, 3) for x in levels])
```

`n_grids=10`产生11条边界，端点来自收盘价10%和90%分位数，而不是历史最高和最低。打印的low.min/high.max仅供展示，不能误认为它们就是网格上下沿。ATR14用真实波幅的14日简单均值，此处不是Wilder递推平滑。

格距与ATR处于相近量级，是检查触发频率的思路，不是通用最优条件。代码在完整250日上估计区间和ATR，再把结果用于这250日，是带后见信息的教学示例；正式检验应由之前的训练窗口确定网格，在之后的数据评价，或严格逐时点更新，并保存每次参数。

##### 3. 把双边近似费用写进配对利润

```python
def backtest_grid(df, levels, shares=100, fee=0.0006):
    levels = sorted(levels)
    realized = 0.0; trades = 0; buys = []      # buys: 已买入未卖出的格价(FIFO)
    prev = df["close"].iloc[0]
    for c in df["close"].iloc[1:]:
        for lv in levels:
            if prev > lv >= c:                 # 收盘下穿格线 → 买一格
                buys.append(lv); trades += 1
            elif prev < lv <= c and buys:      # 收盘上穿格线 → 卖一格(卖最早买的)
                bp = buys.pop(0)
                realized += (lv - bp) * shares - (lv + bp) * shares * fee   # 计双边费用
                trades += 1
        prev = c
    return {"realized_pnl": round(realized, 2), "open_grids": len(buys), "trades": trades}

print(backtest_grid(df, levels))
```

FIFO表示先买入的格先配对卖出。`fee`是每边近似比例，因此完整往返费用以买卖名义金额之和乘同一比例。该实现用收盘跨线推断精确格线成交，日线并不能证明盘中实际到达顺序、可成交量或限价单成交；也没有现金、最低收费、100份整数规则以外的资金约束。

历史教学记录曾显示已实现盈亏-94.21、期末7个未平格、交易计数197。这里只复述当时记录，不作新测；这些字段不构成完整账户回报。特别是`open_grids`未计入市值和浮动盈亏，不能仅看realized_pnl断定总损益，更不能由未平仓数量反推唯一的行情原因。

##### 4. 参数与收益口径

| 参数/输出 | 代码含义 | 不应混淆的概念 |
| --- | --- | --- |
| count=250 | 日线样本根数 | 不是已完成样本外验证 |
| n_grids=10 | 分成10格 | 端点共11条线 |
| 10%/90% | 收盘分位区间 | 不等于最高最低价区间 |
| ATR14 | 简单均值真实波幅 | 仅作波动尺度参考 |
| shares=100 | 每次格线的份数 | 未模拟完整资金账户 |
| fee=0.0006 | 每边比例近似 | 不是当前真实券商税费表 |
| realized_pnl | 已配对交易净额 | 不含所有期末库存浮盈亏 |

##### 5. 评价网格至少补齐四类约束

成本要按证券类别和交易日期确认。ETF与股票的税费制度不同，买卖两边也可能不对称，最低佣金和过户费用还会改变小额交易结果；不要把历史税率或示例0.0006当成今天通用费率。

价格跨格不代表真实成交。跳空可能越过多格，代码遍历顺序不等于盘中顺序；限价单可能排不到，市价成交则有滑点，涨跌停和停牌又会限制交易。使用前复权可以减少除权跳变，却不能直接把复权价格当作现实现金流结算价格。

完整绩效还需持仓市值、可用现金、最大库存与回撤，而不是只报实现利润。趋势市下的踏空和累仓，与震荡市的往返机会应分开评估。最后要把参数生成期和测试期分离，避免先看完整历史再挑出“合适”区间。

##### 6. FAQ

**Q：1. 网格是否能保证赚到震荡差价？**

**A：** 不能。即使行情有往返，格距、费用和实际成交都可能使净结果为负；趋势、库存风险和资金不足还会改变策略路径。

**Q：2. 示例费率能直接用于当前股票账户吗？**

**A：** 不宜。示例对每边使用统一近似，实际应按券商、证券类别与生效日期分别处理买卖费用、最低收费和适用税费，不沿用旧税率。

**Q：3. ETF能使用相同的研究流程吗？**

**A：** 可以，先确认交易单位、流动性和该ETF的制度，再更换symbol取数。`qd.quotes.get(universes="CN_ETF")`可作为ETF候选信息入口，仍要检查权限和交易约束。

**Q：4. 使用日线和ETF列表需要什么权限？**

**A：** 有效API Key及对应接口权限是前提，当前额度和收费以官方说明为准，本文不承诺固定免费规模或建议购买某个套餐。

##### 7. 小结

分位数、ATR和FIFO配对利润让模型的计算过程可见；训练测试分离、交易可执行性与期末库存估值，才让结果有评估意义。先检查哪些损益没有被代码统计，再讨论网格是否适合某一段行情。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第164行｜如何用 Python 做动量选股（相对强弱排名）？找出近期最强势的股票

标题：涨幅榜之外，怎样用Python判断股票的区间相对强弱？

摘要：完整实现当前候选筛选、复权收益排名与双周期交集，并说明样本时点、缺失历史及动量反转风险。

正文：

**一句话回答：** 相对强弱榜能告诉你一段时间谁涨得更多，却不能告诉你谁接下来一定更强。要让这张榜有研究价值，先弄清复权、候选池和成交活跃度，再计算名次。

##### 1. 为什么先问哪些股票有资格比较

强弱判断之前，先统一可比条件。下面用当前全A快照按交易金额选200只活跃证券，再取日线比较区间表现。价格要复权，请求尽量批量化，但这都无法使今天的候选名单自动成为过去可见的信息。

```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()                                        # 读取 QUANTDASH_API_KEY
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 当前全A快照
# 用当日成交额取流动性最好的前 N 只作为候选（避免选到买不进的小票）
cand = q.sort_values("amount", ascending=False)["symbol"].head(200).tolist()
```

选择成交活跃的股票只是减少部分流动性问题：涨跌停和停牌依然可能阻止交易。盘中金额会持续积累，所以同榜数据应来自一致时点。运行环境需要quantdash和pandas，凭据通过环境变量提供。

##### 2. 二十日强弱如何变成一张排序表

```python
def momentum_rank(symbols, lookback=20, count=30):
    qd = QuantDash()
    bt = qd.klines.batch(symbols, period="1d", count=count,
                         adjust="forward", to_dataframe=True)   # 返回 {symbol: DataFrame}
    rows = []
    for s, df in bt.items():
        df = df.sort_values("trade_date")
        if len(df) < lookback + 1:
            continue
        ret = df["close"].iloc[-1] / df["close"].iloc[-1 - lookback] - 1   # N 日区间收益
        rows.append({"symbol": s, "name": df["name"].iloc[-1], "ret_Nd": round(float(ret), 4)})
    res = pd.DataFrame(rows).sort_values("ret_Nd", ascending=False).reset_index(drop=True)
    res.insert(0, "rank", range(1, len(res) + 1))
    return res

rank = momentum_rank(cand, lookback=20, count=30)
print(rank.head(10).to_string(index=False))
```

观察20个区间需要21个价格点，这是count必须大于lookback的原因。排序日期后，代码跳过历史太短的证券。还应为缺少name、重复日期和完全空返回保留检查分支，不能把缺数据解释成收益为零。

有一组历史示例只取成交额前20只，其前五名曾显示XD剑桥科45.98%、远东股份43.60%、源杰科技26.94%、兴森科技20.73%、天孚通信16.18%。这些是当时20日样本的记录；本文没有重新取数，扩大候选池后不能沿用它们充当计算结果。

##### 3. 短期强势与中期强势能否同时成立

```python
def multi_period(symbols):
    r20 = momentum_rank(symbols, lookback=20, count=40).rename(columns={"ret_Nd": "r20"})
    r60 = momentum_rank(symbols, lookback=60, count=80).rename(columns={"ret_Nd": "r60"})
    m = r20.merge(r60[["symbol", "r60"]], on="symbol")
    # 要求 20 日与 60 日动量都为正 → 更稳的强势
    strong = m[(m["r20"] > 0) & (m["r60"] > 0)].sort_values("r20", ascending=False)
    return strong

print(multi_period(cand).head(10).to_string(index=False))
```

多周期并不是把20日收益再计算一次：它分别查询40和80根数据，按代码合并20日、60日结果。筛选要求两期都上涨，输出仍以短期涨幅排序。筛得更少不等于筛得更准，是否有用还须独立检验。

##### 4. 参数口径与数据检查

| 项目 | 示例 | 需要确认的边界 |
| --- | --- | --- |
| universes | CN_Stock | 当前时点全A范围，不是历史成分表 |
| amount | 当日成交额 | 统一快照时点与币种/单位 |
| adjust | forward | 减少除权导致的收益失真 |
| lookback | 20、60 | 可扩展120等周期，但先定义问题 |
| count | 大于lookback | 要有lookback+1个有效价格 |
| ret_Nd | 期末/期初-1 | 是区间简单收益，不是年化收益 |

若要在以后复核这张榜，保存的不应只有名次，还应包括取数时点、复权方式和价格样本。展示时四位小数可能掩盖微小差异，排序与显示精度可以分开处理。

##### 5. 使用排名时最容易漏掉什么

持续上涨和未来安全并不是同一件事，动量回撤时往往很急。排名未解决分散、费用和仓位管理；新股与停牌股也未必具有相同长度的可比历史，必须在筛选规则中说明。

真正回测时，应重新构造每个历史时点能看到的名单。今天的成交额、今日仍上市的证券，都不能倒灌到过去；仅按上市日期过滤仍补不回已经退市的股票。收盘才能确定的排名，也不能被假定在同一个收盘价无摩擦成交。

##### 6. FAQ

**Q：1. 已经有涨幅榜，为什么还计算动量？**

**A：** 单日榜容易受一次事件支配；区间排名把视角拉到数周或数月。叠加两个周期是在研究持续性，并不是消灭反转风险。

**Q：2. 所谓相对强弱一定要对照大盘吗？**

**A：** 在同一候选池横向排收益已经是一种相对比较；若关心超额表现，再扣除同区间基准收益。行业不同还应留意暴露差异。

**Q：3. 做全市场排名需要怎样组织请求？**

**A：** 尽量以批量查询替代逐只请求，同时保留失败清单和缓存。SDK针对部分429/5xx作重试并不意味着无限并发，服务端配额仍须遵守。

**Q：4. 使用批量和全市场接口有哪些权限前提？**

**A：** 凭据从环境变量读取，具体历史范围、批量规模和universes权限以当前账户和官方说明为准，不能把过往套餐作为今日承诺。

##### 7. 小结

一张强弱榜首先是一份定义清楚的比较结果。它的价值来自比较对象和日期都可解释，而不是把过去涨得多直接等同于未来值得买。先固定样本时点，再看排名与反转风险。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-14_1500_B_csdn -->
#### CSDN

来源：Sheet2 第172行｜如何用 Python 获取全部 A 股代码列表与基础信息？

标题：Python获取A股与ETF清单：股票池、基础属性和落库

摘要：四步获取股票与ETF代码、映射批量属性并保存CSV，明确动态字段、当前池边界和字段单位。

正文：

**一句话回答：** 当前股票清单可先由CN_Stock获取代码与行情，再用instruments.batch补齐上市日期、股本和价格单位；ETF另从CN_ETF取得。落库时要保留查询时点，不能把当前快照用作历史横截面。

##### 1. 从当前全A池取得标准代码

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print("全 A 数量:", len(q))            # 实测约 5556
codes = q["symbol"].tolist()
print(codes[:5])                       # ['301069.SZ', '002666.SZ', ...]
```

依赖quantdash与pandas，QUANTDASH_API_KEY由客户端读取。标准代码带交易所后缀，例如600519.SH，不应去掉后缀后与其他市场混作唯一键。股票池范围由服务当前返回决定；历史示例曾约5556只，不是本文新取数或永恒数量。

| 快照字段 | 解释 | 例子/口径 |
| --- | --- | --- |
| symbol | 代码与交易所标识 | 600519.SH |
| ext.name | 证券简称 | 以实际展平字段为准 |
| last_price | 当前最新价 | 保存报价时点 |
| ext.change_pct | 涨跌幅 | 0.03表示3% |
| ext.turnover_rate | 换手率 | 小数而非已乘100 |
| ext.type | 证券类型 | 不是历史状态记录 |

##### 2. ETF池单独获取再合并

```python
etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
print("全 A ETF 数量:", len(etf))       # 实测约 1572
```

CN_Stock与CN_ETF分别提供相应候选范围，历史ETF数量约1572仅作当时记录。若需要同时分析股票与ETF，可合并两张表并保留品种、币种和交易单位。市场池权限不足时应处理PermissionError，而不是改名重试；已知单证券代码可按实际权限查询instruments.get，但它无法替代完整市场枚举。

##### 3. 用元数据补齐证券属性

```python
insts = qd.instruments.batch(codes[:200])   # 返回 list[dict]，支持批量
rows = [{
    "symbol": i["symbol"],
    "name": i["name"],
    "exchange": i["exchange"],          # SH / SZ / BJ
    "type": i["type"],                  # stock / etf ...
    "listing_date": i["ext"].get("listing_date"),
    "total_shares": i["ext"].get("total_shares"),
    "float_shares": i["ext"].get("float_shares"),
    "limit_up": i["ext"].get("limit_up"),
    "limit_down": i["ext"].get("limit_down"),
    "tick_size": i["ext"].get("tick_size"),
} for i in insts]
info = pd.DataFrame(rows)
print(info.head(3).to_string(index=False))
```

先以200只演示映射，不能把这部分结果称作全A全部基础信息。字段可能缺失，扩展字典和返回完整性都要检查，保留缺失值而非替成合法零值。上市日期须解析，证券名称和股本也可能在以后修正或更新。

| 元数据 | 含义 | 用途 |
| --- | --- | --- |
| symbol/code | 标准代码/本地代码 | 跨表关联 |
| name,exchange,type | 简称、交易所、品种 | 分类与展示 |
| ext.listing_date | 上市日期 | 次新筛选和时间校验 |
| total_shares,float_shares | 总/流通股本，单位股 | 结合价格估算市值 |
| limit_up,limit_down | 当日适用价格限制 | 不能当长期不变量缓存 |
| tick_size | 最小价格单位 | 订单价格量化 |

##### 4. 全量元数据整理与CSV落地

```python
insts_all = qd.instruments.batch(codes)     # 全量基础信息（约 5556）
base = pd.DataFrame([{
    "symbol": i["symbol"], "name": i["name"], "exchange": i["exchange"],
    "type": i["type"], "listing_date": i["ext"].get("listing_date"),
    "total_shares": i["ext"].get("total_shares"),
    "float_shares": i["ext"].get("float_shares"),
} for i in insts_all])

base.to_csv("a_share_list.csv", index=False)
print("已保存清单:", base.shape)
```

这段保存的是基础信息表，没有把实时行情一并自动合并。若还需要last_price、换手率等，应按symbol关联快照，检查唯一性，保存两次请求的时间和可用状态。`listing_date`与代码身份相对稳定，而限价、股本及简称的更新周期不同，不适合全都永久缓存。

市值可用最新价乘总股本，流通市值则乘流通股本；价格币种和股数单位必须明确。ext字段中的0.05表示5%，计算之前再乘100会改变含义，展示与计算应分开。

##### 5. 当前清单不能反向变成历史名单

当前在市池不含系统性完整的退市序列，做过去回测须有历史成分、上市/退市和状态记录。上市日期过滤可以排除当时还不存在的证券，无法找回已退市样本。不要用现在的ST标签、现在的股本或今天的快照成交额回看过去。

首次保存后，可以定期重取清单、检测新增和消失代码，再分层更新静态与动态字段。批量接口支持组织分批和并发，但仍受权限、限频和返回缺失影响，应核对请求数与成功记录数，不能只看进度结束就宣称全量齐备。

##### 6. FAQ

**Q：1. 如何只取沪市、深市或北交所？**

**A：** 在元数据按exchange过滤SH/SZ/BJ，或结合标准代码后缀；应对返回字段进行核对，不能凭股票名称推断交易所。

**Q：2. 上市日期能用于次新筛选吗？**

**A：** 可以解析ext.listing_date并按研究日期判断上市时长，但日期缺失需单列，新股上市也不意味着任何价格都能成交。

**Q：3. 股票和ETF可以放在同一张表吗？**

**A：** 可以分别获取CN_Stock与CN_ETF后concat，保留类型与交易单位；不要将两类品种当成同一交易制度。

**Q：4. 使用全市场池有何权限要求？**

**A：** 需要API Key及对应市场池权限，单标的元数据能力与全市场枚举是不同范围。当前配额与费用以官方说明为准。

##### 7. 小结

代码池、实时快照与基础属性应分别取数、按symbol关联并保留时间。全量与200只样例区分清楚，静态和当日字段分层更新，才是一份能长期维护的证券清单。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第112行｜如何对齐 A 股/美股/港股的交易日历做跨市场分析？

标题：跨市场日历对齐：共同日期、收益区间与收盘信息时点

摘要：完整演示三市场取数、共同区间和日期连接，同时指出单股日历不完整、交集收益不等于每日收益及简单shift的边界。

正文：

**一句话回答：** A股、美股和港股不能按行号对齐。可先比较共同日期与自然时间区间，再明确收益覆盖的区间和收盘先后；日期inner join解决键匹配，却不自动消除休市跨度、单股停牌与跨时区前视。

##### 1. 日期错位之外，还有信息可见性

春节、国庆、感恩节及各市场其他假期不同，250根日线覆盖的起止自然日也不同。若直接截取同样长度并相减，就会把不同日期当成同一天。更隐蔽的是同名交易日并不同时收盘：A股收盘时，同一当地日期的美股往往尚未开盘。

本文先保留一套日期连接教学流程，再明确它能证明什么、不能证明什么。依赖quantdash与pandas，凭据从QUANTDASH_API_KEY读取。三只证券仅作数据样本，不构成完整交易所日历。

##### 2. 获取三地日线并检查观察到的日期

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

##### 3. 先裁共同起止区间，再比较集合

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

##### 4. 按日期inner join的实际含义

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

##### 5. 一行shift不等于解决跨市场传导

```python
merged["us_ret_lag1"]= merged["us_ret"].shift(1)  # 昨夜美股 -> 今日A股
lead = merged[["a_ret", "us_ret_lag1"]].dropna().corr().iloc[0, 1]
print(f"昨夜美股 vs 今日A股 相关: {lead:.3f}")
```

这行代码只是把“上一个共同观察行”的美股收益移到当前行，并不保证那一行恰好是A股决策时点之前最近一次美股收盘。长假、单边休市、夏令时和不同收盘时间都可能使简单日期滞后失配。

研究隔夜传导或择时，应记录每条收益可获得的真实收盘时间，统一UTC等时间基准，再用只允许向过去匹配的as-of逻辑，将A股决策时点关联到已经收盘的美股信息。日线分析也需要考虑时间可见性；不能说只有分钟研究才需要处理时区。

##### 6. 字段、口径与数据边界

| 项目 | 用途 | 必须说明 |
| --- | --- | --- |
| trade_date | 本地交易日键 | 相同日期不等于同步收盘 |
| count=250 | 每市场请求根数 | 不保证同一自然日期跨度 |
| timestamp | 毫秒时间戳 | 事件发生/可见时间需核对 |
| inner join | 保留共同观察日 | 不等于完整市场日历 |
| pct_change | 相邻保留行收益 | 交集后可能跨多个交易日 |
| shift(1) | 滞后一行 | 不保证最新可见隔夜收益 |

前复权口径也应按研究目的保持一致；跨币种组合还要汇率处理。A股amount与港美可能为空或0的成交额字段不能直接比较，volume也需核对各市场单位。快照时延与个股停牌单列，不以交易日集合直接消除。

##### 7. FAQ

**Q：1. 从K线提取日期就完全不需要交易日历了吗？**

**A：** 可快速得到样本观察日，但单股缺行不等于市场休市。完整分析仍应核验官方或可靠市场日历，明确停牌与数据缺失。

**Q：2. 为什么三个市场同取250根仍不齐？**

**A：** 假期、停牌和可用历史不同，同样根数覆盖不同自然时段。先限定共同范围，再根据研究问题决定连接和缺失规则。

**Q：3. 当日相关与隔夜传导如何选择对齐？**

**A：** 前者需说明共同日期收益覆盖什么区间；后者必须只匹配决策时点之前已经可见的外市场收盘，不能机械认为inner join后shift一次即可无前视。

**Q：4. 跨市场查询是否受权限限制？**

**A：** 各市场与历史接口需要有效凭据和对应权限，当前可用范围、额度和收费以官方说明为准，不将历史免费能力当作固定保证。

##### 8. 小结

日期键、收益区间和信息时间是三项检查。按日期连接只是第一步，样本日历不完整和收盘先后仍可能让模型误用信息。让每一行对应的事件和可见时点可解释，跨市场相关才有明确含义。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第172行｜如何用 Python 获取全部 A 股代码列表与基础信息？

标题：怎样建立一份不把当前行情当历史事实的A股证券清单？

摘要：四步获取股票与ETF代码、映射批量属性并保存CSV，明确动态字段、当前池边界和字段单位。

正文：

**一句话回答：** 全市场代码表不只是一些字符串。它既有相对稳定的证券身份，也有随时间变化的行情、股本和状态；先从当前股票池取代码，再补元数据，才能知道每个字段究竟描述哪个时点。

##### 1. 从当前全A池取得标准代码

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print("全 A 数量:", len(q))            # 实测约 5556
codes = q["symbol"].tolist()
print(codes[:5])                       # ['301069.SZ', '002666.SZ', ...]
```

示例环境使用pandas和quantdash，密钥由环境提供。600519.SH这样的代码同时表达证券与市场身份，不能只保留六位数字做跨市场唯一键。5556只只是旧示例记录，今天实际范围应以接口返回为准。

| 快照字段 | 解释 | 例子/口径 |
| --- | --- | --- |
| symbol | 代码与交易所标识 | 600519.SH |
| ext.name | 证券简称 | 以实际展平字段为准 |
| last_price | 当前最新价 | 保存报价时点 |
| ext.change_pct | 涨跌幅 | 0.03表示3% |
| ext.turnover_rate | 换手率 | 小数而非已乘100 |
| ext.type | 证券类型 | 不是历史状态记录 |

##### 2. ETF池单独获取再合并

```python
etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
print("全 A ETF 数量:", len(etf))       # 实测约 1572
```

历史例子中的ETF约1572只，并不是本次查询数字。两池合并前应保留品种和交易单位等身份信息。权限不足要报告真实错误；知道个别代码时可另查instruments.get，但若不知道有哪些证券，单证券查询不会自动补出全市场名单。

##### 3. 用元数据补齐证券属性

```python
insts = qd.instruments.batch(codes[:200])   # 返回 list[dict]，支持批量
rows = [{
    "symbol": i["symbol"],
    "name": i["name"],
    "exchange": i["exchange"],          # SH / SZ / BJ
    "type": i["type"],                  # stock / etf ...
    "listing_date": i["ext"].get("listing_date"),
    "total_shares": i["ext"].get("total_shares"),
    "float_shares": i["ext"].get("float_shares"),
    "limit_up": i["ext"].get("limit_up"),
    "limit_down": i["ext"].get("limit_down"),
    "tick_size": i["ext"].get("tick_size"),
} for i in insts]
info = pd.DataFrame(rows)
print(info.head(3).to_string(index=False))
```

这一段只处理前200只，作用是展示映射方法。元数据没有返回或扩展字段为空时，应记录原因，不把未知股本补成真实零股。名称、股本和上市信息都有更新或纠错可能，解析日期也应保留异常。

| 元数据 | 含义 | 用途 |
| --- | --- | --- |
| symbol/code | 标准代码/本地代码 | 跨表关联 |
| name,exchange,type | 简称、交易所、品种 | 分类与展示 |
| ext.listing_date | 上市日期 | 次新筛选和时间校验 |
| total_shares,float_shares | 总/流通股本，单位股 | 结合价格估算市值 |
| limit_up,limit_down | 当日适用价格限制 | 不能当长期不变量缓存 |
| tick_size | 最小价格单位 | 订单价格量化 |

##### 4. 全量元数据整理与CSV落地

```python
insts_all = qd.instruments.batch(codes)     # 全量基础信息（约 5556）
base = pd.DataFrame([{
    "symbol": i["symbol"], "name": i["name"], "exchange": i["exchange"],
    "type": i["type"], "listing_date": i["ext"].get("listing_date"),
    "total_shares": i["ext"].get("total_shares"),
    "float_shares": i["ext"].get("float_shares"),
} for i in insts_all])

base.to_csv("a_share_list.csv", index=False)
print("已保存清单:", base.shape)
```

CSV里保存的是元数据整理结果，不能因此宣称同时有了当前行情。价格与换手率要另按symbol连接，并检查一对一关系和请求时点。上市日期通常少变，涨跌停价却是当日信息，缓存不应采用同一更新周期。

涉及金额计算时，用对应币种的价格乘以“股”为单位的股本。换手率0.05表达的是百分之五，展示成5%可以，参与公式时不应误当5。总市值与流通市值还要选不同股本。

##### 5. 当前清单不能反向变成历史名单

今日还在上市的证券，不等于某年全部存在过的公司。按上市日期过滤只能去掉当年尚未成立的候选，退市样本仍可能缺失。历史分析也不能直接套用当前风险警示、股本和成交金额。

维护清单可从新增、消失代码的差异开始，再分别处理属性变动。批量运行完成不等于没有漏项；应将请求名单与实际返回逐项对账，保留限频、无权限与缺失记录。

##### 6. FAQ

**Q：1. 得到全A之后如何按交易所分组？**

**A：** 证券元数据的exchange以及代码后缀都能辅助区分，先核验字段一致性再建分类，避免去后缀造成代码冲突。

**Q：2. 能不能靠上市时间识别较新的证券？**

**A：** 可以，但应先把字符串解析为日期，再区分已知上市时间和缺失时间。上市时长筛选并不保证证券具有足够流动性。

**Q：3. 为什么股票与ETF要先分池再合并？**

**A：** 两个池的品种和制度不同；合并有助统一分析，但类型列和单位仍必须留下，否则同一段筛选逻辑容易误用。

**Q：4. 没有市场池权限能直接枚举所有代码吗？**

**A：** 不能把单证券查询当作系统性枚举。已知代码可按实际权限查属性，完整市场池是否可用应查看账户与官方当前说明，不作套餐推荐。

##### 7. 小结

市场清单的价值在于身份、属性和时点都可解释，而不是表格行数够多。把今天的名单保存好，同时承认它不包含所有过去存在的公司，才能用于正确的问题。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-14_1300_C_csdn -->
#### CSDN

来源：Sheet2 第166行｜量化回测的幸存者偏差怎么破？用上市日期避免前视，并正视退市股缺失

标题：Python历史股票池校验：上市日期过滤与幸存者偏差边界

摘要：区分尚未上市的前视与已退市样本缺失，保留批量元数据和逐时点过滤代码，说明不能靠止损或基准消除选择偏差。

正文：

**一句话回答：** 上市日期过滤解决“尚未上市却已入池”，不能找回已退市证券。用当前全A名单做历史回测，始终要把这两类问题分别记录。

##### 1. 两种偏差分别从哪里进入

回测起点在2018年、某公司2023年才上市，却被放进2018年的候选集，这是时间前视；另一家公司2018年确实可交易，但后来退市，因此不在今天名单里，这是幸存者缺失。二者可以同时存在，不能用一条listing_date过滤就宣布历史股票池完整。

当前标的池只是当前状态的观察，不是历史成分档案。名称、ST标签、行业归属和交易状态也会随时间变化；如果直接用今天的标签筛选过去，同样引入额外信息。研究时须明确候选集可用的时点，不能只给价格加日期而忽略样本身份。

##### 2. 获取上市日期并建立第一道时间过滤

客户端先取当前CN_Stock快照，拿symbol批量查询元数据，再将ext.listing_date转为日期。无法解析的值会变成NaT，比较时自然被排除；应另存缺失清单，不把它们误记成“参考日期后上市”。示例依赖quantdash与pandas，密钥通过环境变量读取。

```python
import pandas as pd
from quantdash import QuantDash

def build_listed_universe(as_of: str):
    qd = QuantDash()                                  # 读取 QUANTDASH_API_KEY
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 当前在市全A
    syms = q["symbol"].tolist()
    metas = qd.instruments.batch(syms)                # 批量元数据(自动分批)，含 listing_date
    rows = [{"symbol": m["symbol"], "name": m.get("name", ""),
             "listing_date": m.get("ext", {}).get("listing_date")} for m in metas]
    df = pd.DataFrame(rows)
    df["listing_date"] = pd.to_datetime(df["listing_date"], errors="coerce")
    listed = df[df["listing_date"] <= pd.Timestamp(as_of)]   # 关键：剔除起点时未上市的票
    return df, listed

allu, listed = build_listed_universe("2020-01-01")
print(f"当前全A: {len(allu)}  2020-01-01 前已上市: {len(listed)}  "
      f"剔除(其后才上市): {len(allu) - len(listed)}")
```

一组历史教学样本只抽取了300只证券，其中194只在2020-01-01前上市，差额106。该数字不对应当前代码的全量请求，也不能保证差额全是后来上市，日期缺失也可能影响计数。本次未运行这些请求；当前股票总量也不写成固定5500多只的保证。

##### 3. 每个再平衡日重新确定候选

```python
def universe_as_of(listed: pd.DataFrame, date: str):
    # 回测每个再平衡日，只用"当日已上市"的票作为候选
    return set(listed.loc[listed["listing_date"] <= pd.Timestamp(date), "symbol"])

cand_2020 = universe_as_of(listed, "2020-06-30")
cand_2018 = universe_as_of(listed, "2018-06-30")
print("2018-06 候选数:", len(cand_2018), " 2020-06 候选数:", len(cand_2020))
```

这里返回的listed已经受2020-01-01截止条件限制。拿它再查询2018年可以继续缩小范围，但拿它模拟2020年之后的动态入池，会漏掉2020年之后上市的新股。若要跨多次再平衡日期，应该把完整的allu传入函数，在每个时点应用上市日期条件。

为了保留可复现性，应同时保存元数据来源日期和筛选理由。上市日期相对稳定，可以缓存，但纠错记录和代码变更仍要处理；服务端分批并发、部分429/5xx重试，不代表无请求限制或必然返回全部元数据。

##### 4. 字段与可修复范围

| 字段/方法 | 表示什么 | 不提供什么 |
| --- | --- | --- |
| CN_Stock快照 | 当前在市候选 | 完整历史退市名单 |
| instruments.batch | 批量元数据列表 | 自动重建所有过去的成分 |
| ext.listing_date | 上市日期 | 首日一定可成交的保证 |
| as_of | 校验时点 | 对其他前视来源的全面豁免 |
| NaT | 日期缺失或解析失败 | 不可解释为已知的上市时间 |

缺失退市证券会改变收益、波动、尾部损失和策略容量，方向和大小需具体研究，不应笼统声称所有策略都高估同样比例。若知道历史代码，可以尝试查询可用历史，但尝试成功也不等于获得了完整、系统性覆盖的退市数据库。

##### 5. 风控和基准为何不能补回缺失样本

更严格的退出规则、限制高风险低价/ST证券和比较宽基超额收益，可作为风险管理或稳健性分析；它们不会从数学上消除样本选择偏差。指数本身也有成分变更和指数规则，换基准不等于个股回测自动拥有历史退市记录。

上市不等于立即可交易：首日制度、一字板、长期停牌及复牌事件会影响成交。不能拿复牌之后的价格倒填停牌期间，也不能把今天的ST状态反向用于多年前筛选。对过去可交易范围、状态及日历缺口，应在策略结论外单列数据限制。

##### 6. FAQ

**Q：1. 接口能系统性提供退市股的完整历史吗？**

**A：** 当前在市池不能系统枚举所有历史退市证券；已知代码时可核对可用历史，但不能由个别可查询记录推断完整覆盖。

**Q：2. 过滤上市日期以后，回测就没有偏差了吗？**

**A：** 这只修复“在尚未上市时入池”的一类错误。幸存者缺失、历史状态、复权和参数估计时点等仍要独立检查，止损或基准不消除偏差。

**Q：3. 几千只证券的元数据怎样避免重复请求？**

**A：** SDK可分批处理并对部分错误重试，仍要遵守配额。缓存上市日期与失败清单，增量更新新证券，避免每次重复拉取静态信息。

**Q：4. 股票池和元数据有什么权限要求？**

**A：** 需要API Key与实际账户权限。全市场池、批量和历史范围的当前额度以官方说明为准，不承诺固定免费数量。

##### 7. 小结

把当前名单、上市日期和历史存在过的完整名单分开管理，才能知道回测究竟回答哪个问题。上市日期过滤是一项必要的数据校验，但退市缺失仍是结论的限制，不能靠风险提示或基准相减消除。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第106行｜不用 SDK 也能取 A 股数据：AlphaFeed REST API 用 cURL/HTTP 直连教程

标题：不用SDK如何处理行情REST请求：鉴权、列式JSON与错误分层

摘要：以可配置地址演示cURL和requests调用，完整说明端点用途、毫秒时间戳与SDK转换差异，不猜测缺失的服务基址。

正文：

**一句话回答：** REST调用不依赖某一种编程语言：发出带鉴权头的HTTPS请求，检查状态码，再解析响应的data字段即可。这里将服务地址作为应用配置，展示K线、快照、盘口和元数据的处理流程；缺少有效配置时程序应直接报错，不能猜测一个服务域名继续发送密钥。

##### 1. 为什么先把接入配置与数据解析分开

Go、Java、Node.js和Power Query都可以发送带自定义头的HTTP请求。Python SDK的价值不仅是发请求，还包括DataFrame转换、批量组织、部分重试、名称缓存和异常类型。绕过SDK并不绕过账户权限，也不自动获得这些工程能力。

下面沿用x-api-key头及/v1资源路径说明请求结构。服务基址须从当前官方接入说明或已核验的应用配置取得，本文没有验证新的REST服务地址，也不向推测域名发请求。`QD_REST_BASE`是本示例自定义配置名，不宣称它是SDK官方支持的环境变量；QUANTDASH_API_KEY则用于凭据。

##### 2. 用cURL请求单只日线

先在运行环境配置经过核验的HTTPS基址和API Key，示例不包含真实值。shell参数检查会在缺少配置时停止，避免发往错误地址。

```bash
: "${QD_REST_BASE:?需要已核验的REST HTTPS基址}"
: "${QUANTDASH_API_KEY:?需要受保护API Key}"
curl --fail-with-body --silent --show-error --get \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbol=600519.SH' \
  --data-urlencode 'period=1d' \
  --data-urlencode 'count=3' \
  --data-urlencode 'adjust=forward' \
  "${QD_REST_BASE%/}/v1/klines"
```

K线data采用列式结构：每个字段对应一个等长数组，同一数组下标属于同一个观测。以下仅是历史格式示例，不是本文请求的新响应：

```json
{"data":{"timestamp":[1788451200000,1788710400000],"open":[1295.88,1324.0],"high":[1338.86,1333.6],"low":[1295.6,1312.66],"close":[1330.0,1316.01],"volume":[45416,25250],"amount":[6022594729.0,3336029500.0]}}
```

symbol、name、trade_date等辅助列未必存在于REST原始列式数据，不能因SDK的DataFrame里有它们，就要求HTTP响应必然包含。转换前应检查各字段长度；timestamp和查询时间边界使用毫秒，不是秒。

##### 3. 快照请求：少量GET与批量POST

```bash
curl --fail-with-body --silent --show-error --get \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbols=600519.SH,000001.SZ' \
  "${QD_REST_BASE%/}/v1/quotes"

curl --fail-with-body --silent --show-error \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  -H 'Content-Type: application/json' \
  --data '{"symbols":["600519.SH","000001.SZ"]}' \
  "${QD_REST_BASE%/}/v1/quotes"

curl --fail-with-body --silent --show-error \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  -H 'Content-Type: application/json' \
  --data '{"universes":"CN_Stock"}' \
  "${QD_REST_BASE%/}/v1/quotes"
```

少量代码可用逗号分隔的GET，较多代码或股票池用POST避免URL过长；材料中的20只可作为请求拆分示例，不当成所有服务版本永远不变的阈值。快照data为对象数组，与K线列式结构不同，常见字段包括last_price、prev_close、open、high、low、volume、amount及ext内的name、change_pct、amplitude和turnover_rate。具体响应与可用权限应实际核对。

##### 4. 五档盘口和元数据

```bash
curl --fail-with-body --silent --show-error --get \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbol=600519.SH' \
  "${QD_REST_BASE%/}/v1/depth"

curl --fail-with-body --silent --show-error --get \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbols=600519.SH,000001.SZ' \
  "${QD_REST_BASE%/}/v1/instruments"
```

盘口与元数据是不同资源。前者面向买卖报价层级，后者用于代码信息、涨跌停价格、股本或上市日期等描述；不应以某一市场存在某字段为依据，假定全部市场一定返回同样信息。

##### 5. requests解析与时间转换

```python
import os
import requests
import pandas as pd
from urllib.parse import urlparse

base = os.environ["QD_REST_BASE"].rstrip("/")
parsed = urlparse(base)
if parsed.scheme != "https" or not parsed.hostname:
    raise ValueError("REST基址必须是已核验的HTTPS地址")
headers = {"x-api-key": os.environ["QUANTDASH_API_KEY"]}
response = requests.get(
    base + "/v1/klines", headers=headers, timeout=30,
    params={"symbol": "600519.SH", "period": "1d",
            "count": 3, "adjust": "forward"},
    allow_redirects=False,
)
if 300 <= response.status_code < 400:
    raise RuntimeError("拒绝未核验重定向")
response.raise_for_status()
payload = response.json()
data = payload["data"]
frame = pd.DataFrame(data)
frame["symbol"] = "600519.SH"
if "timestamp" in frame:
    frame["time_utc"] = pd.to_datetime(frame["timestamp"], unit="ms", utc=True)
print(frame)
```

pandas可将等长字段数组转为行，但不会替你确定交易所时区、交易日期和证券名称。时间戳先按UTC解释，再根据具体市场转换，不简单按本机日期截取。示例不自动重试；正式客户端应定义超时、退避、429等待及失败落盘策略，同时防止日志打印请求密钥。

##### 6. 资源路径与错误处理清单

| 资源 | 方法 | 主要参数 | 用途 |
| --- | --- | --- | --- |
| /v1/klines | GET | symbol,period,count,adjust,start_time,end_time | 单证券K线 |
| /v1/klines/batch | GET | symbols及K线参数 | 批量K线 |
| /v1/klines/intraday | GET | symbol | 当日分时 |
| /v1/klines/intraday/batch | GET | symbols | 批量当日分时 |
| /v1/klines/ex-factors | GET | symbols | 复权因子 |
| /v1/quotes | GET/POST | symbols或universes | 实时快照 |
| /v1/depth | GET | symbol | 五档盘口 |
| /v1/instruments | GET | symbols | 标的元数据 |

这些路径用于解释材料中的接口组织，接入时仍须以当前说明核对。成功才解析data；401通常表示凭据无效或过期，403表示功能权限不足，429表示限频，5xx为服务端错误。错误体可能包含code和message，但不能在读错误体之前跳过HTTP状态检查，也不能用重复重试解决无权限。

##### 7. FAQ

**Q：1. REST和SDK取到的是两套数据吗？**

**A：** 它们是相同数据能力的不同接入方式。SDK补充表格转换、分批、部分重试与缓存等便利；直连需自己实现相应错误处理，不能把SDK辅助列当作REST原生字段。

**Q：2. 可以把凭据写成Bearer Token吗？**

**A：** 本文接口材料采用x-api-key自定义头，不应擅自改为Authorization: Bearer。当前鉴权格式须与正式接入说明保持一致。

**Q：3. Go、Java或Excel可以直接访问吗？**

**A：** 可以用支持HTTPS、自定义请求头和JSON解析的客户端；例如Go的net/http、Java HTTP客户端或Power Query的Web.Contents。语言变化不会免除地址核验、权限和时间口径要求。

**Q：4. 不使用SDK是否能绕过费用和接口权限？**

**A：** 不能。相同账户的权限与配额仍适用，历史数据、股票池和市场范围以官方当前说明为准，不承诺固定免费额度。

##### 8. 小结

直连流程是配置已核验地址、附带鉴权、检查状态和解析data。K线与快照的结构差异、毫秒时间戳以及辅助列的来源，都比选哪一种语言更需要明确。未知的基址不应靠品牌名称猜出来。

##### 9. 参考

[QuantDash Python SDK接入说明](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第166行｜量化回测的幸存者偏差怎么破？用上市日期避免前视，并正视退市股缺失

标题：只用今天还上市的股票回测，为什么容易得出误导结论？

摘要：区分尚未上市的前视与已退市样本缺失，保留批量元数据和逐时点过滤代码，说明不能靠止损或基准消除选择偏差。

正文：

**一句话回答：** “当时还没上市”和“当时上市、后来退市”是两种不同的遗漏。前者可通过上市时间校验减少，后者需要历史完整名单与数据；仅拿今天仍在交易的股票，无法重建无偏历史。

##### 1. 两种偏差分别从哪里进入

想象两只证券：一只在回测年份之后才上市，另一只在回测期间上市却最终退出市场。今天的名单可能把前者带进过去，却把后者从过去抹掉。修复第一种错误，并不会自动把第二只股票补回来，这正是区分前视与幸存者偏差的原因。

需要带时间的不止行情。证券名字、行业、风险警示和是否可以交易，都可能在多年间改变；拿最新标签回看过去，也会泄露未来。历史股票池是一套随时间变化的记录，不能从单张今日快照直接推出。

##### 2. 获取上市日期并建立第一道时间过滤

下面先获取今日在市证券，再通过批量元数据读取上市时间。日期解析失败会成为NaT，因此筛选后的缺口既可能来自较晚上市，也可能来自元数据缺失。需要将缺失单独统计。运行依赖pandas和quantdash，凭据由QUANTDASH_API_KEY提供。

```python
import pandas as pd
from quantdash import QuantDash

def build_listed_universe(as_of: str):
    qd = QuantDash()                                  # 读取 QUANTDASH_API_KEY
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 当前在市全A
    syms = q["symbol"].tolist()
    metas = qd.instruments.batch(syms)                # 批量元数据(自动分批)，含 listing_date
    rows = [{"symbol": m["symbol"], "name": m.get("name", ""),
             "listing_date": m.get("ext", {}).get("listing_date")} for m in metas]
    df = pd.DataFrame(rows)
    df["listing_date"] = pd.to_datetime(df["listing_date"], errors="coerce")
    listed = df[df["listing_date"] <= pd.Timestamp(as_of)]   # 关键：剔除起点时未上市的票
    return df, listed

allu, listed = build_listed_universe("2020-01-01")
print(f"当前全A: {len(allu)}  2020-01-01 前已上市: {len(listed)}  "
      f"剔除(其后才上市): {len(allu) - len(listed)}")
```

历史演示曾在300只样本中留下194只，差106只。全量代码不等于这份抽样结果，差额也应区分较晚上市与日期未知。本文没有重新查询，不将过去样本数量包装为今天全A的固定规模。

##### 3. 每个再平衡日重新确定候选

```python
def universe_as_of(listed: pd.DataFrame, date: str):
    # 回测每个再平衡日，只用"当日已上市"的票作为候选
    return set(listed.loc[listed["listing_date"] <= pd.Timestamp(date), "symbol"])

cand_2020 = universe_as_of(listed, "2020-06-30")
cand_2018 = universe_as_of(listed, "2018-06-30")
print("2018-06 候选数:", len(cand_2018), " 2020-06 候选数:", len(cand_2020))
```

第二个函数本身按给定日期过滤，但它不能突破输入范围。若先把输入收窄到2020年初，后来的再平衡日期就永远看不到此后新上市的股票；动态回测应将完整allu交给该函数，分别计算各个历史时点可纳入的证券。

重复计算时，缓存应带上数据取得时间和异常原因。上市日期通常变化少，但修正和证券代码映射仍需追踪。批量方法能够组织请求，不会替研究者保证所有元数据一定齐全。

##### 4. 字段与可修复范围

| 字段/方法 | 表示什么 | 不提供什么 |
| --- | --- | --- |
| CN_Stock快照 | 当前在市候选 | 完整历史退市名单 |
| instruments.batch | 批量元数据列表 | 自动重建所有过去的成分 |
| ext.listing_date | 上市日期 | 首日一定可成交的保证 |
| as_of | 校验时点 | 对其他前视来源的全面豁免 |
| NaT | 日期缺失或解析失败 | 不可解释为已知的上市时间 |

样本缺失不仅影响年收益，还影响风险分布和极端损失。偏差有多大应通过具体数据判断，不能赋予统一修正系数。即使部分已退市代码能查询到旧K线，也仍然无法从今日名单得知所有遗漏对象。

##### 5. 风控和基准为何不能补回缺失样本

止损、风险警示证券限制和宽基对照，可以帮助研究风险，却不能补齐不存在的公司记录。指数采用自己的成分和维护规则，扣除一个指数收益，也不会使受偏差影响的个股样本突然变得完整。

还有交易层面的缺口：上市首日规则、连续一字板、停牌及复牌都可能阻止成交。历史时点能否交易，需要当时的信息佐证；后来的价格或现在的ST标签都不能代替。报告应把这些限制与策略表现同时列出。

##### 6. FAQ

**Q：1. 只要知道代码，就等于退市样本齐了吗？**

**A：** 不能。知道若干代码只解决了若干查询对象，无法证明没有遗漏其他失败或退市证券，完整历史名单仍是独立的数据问题。

**Q：2. 为什么上市时间检查不能证明收益可信？**

**A：** 检查时间只移除了一个明确的未来信息来源；失踪的退市样本和今天标签倒灌过去的问题还在。风险管理也无法把它们凭空还原。

**Q：3. 每次再平衡都要重新查全部上市日期吗？**

**A：** 不需要无条件反复请求相同静态元数据。可以缓存并补充新股，同时保留日期缺失与更正记录；批量与重试仍受实际服务限制。

**Q：4. 调用当前全市场池是否有接口权限限制？**

**A：** 有。客户端凭据和对应接口权限缺一不可，当前可用范围及额度应按官方和账户实际情况核对，历史套餐描述不作为今日依据。

##### 7. 小结

可信的研究不只是报出一条净值，也要说明历史证券名单从哪里来、哪些公司根本不在数据里。上市时间校验能堵住一个明确漏洞，不能为缺少退市股的长期结果提供无偏保证。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-14_1500_C_csdn -->
#### CSDN

来源：Sheet2 第174行｜如何用 Python 做多因子打分选股？

标题：Python多因子打分：60区间动量、换手与对数市值

摘要：完整串联当前快照、61根动量、股本与z-score打分，说明样本顺序、缺失插补和时间前视限制。

正文：

**一句话回答：** 把动量、换手和流通市值分别标准化后按方向加权，可构造一个当前截面的综合分数。标准化解决量纲问题，不证明多个因子相加就比单因子稳健。

##### 1. 因子方向先于权重

涨幅、换手率与市值的数值尺度不同，直接相加没有意义。这里用动量与换手正向、对数流通市值负向作教学组合；高换手和小盘也可能对应拥挤与流动性风险，不将它们自动解释成更优投资。

##### 2. 建立当前候选截面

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

##### 3. 用完整60个区间计算动量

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

##### 4. 股本映射与流通市值

```python
insts = qd.instruments.batch(syms)   # 返回 list[dict]
float_shares = {i["symbol"]: (i["ext"].get("float_shares") or 0) for i in insts}
sub["float_shares"] = sub["symbol"].map(float_shares)
sub["float_mcap"] = sub["last_price"] * sub["float_shares"]   # 流通市值
```

流通股数的单位是股，与最新价相乘得到对应货币的金额。缺失股本不能当作真零市值；非正市值不能进入对数。股本、价格及换手来自不同请求时应确认时点一致，避免将最新股本用于过去的因子计算。

##### 5. 标准化与综合排序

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

##### 6. 封装与时间一致性检查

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

##### 7. FAQ

**Q：1. 权重只能采用1、1、-1吗？**

**A：** 这只是等权方向示例。可研究IC加权、风险约束或其他方法，但需训练测试分离和稳健性分析，不在同一历史段反复挑最好权重。

**Q：2. 可以加入波动率或其他因子吗？**

**A：** 可从K线计算波动、从快照读取振幅或从元数据读取规模，先明确时点、方向和标准化，新增变量仍需要样本外检验。

**Q：3. 数据调用是否有费用或权限要求？**

**A：** 需要API Key及股票池、批量历史和元数据权限，当前可用范围与费用以官方说明为准，不承诺固定免费量。

##### 8. 小结

多因子分数的可复核性来自因子定义、名单、时点和标准化规则。先把缺值与窗口长度讲清，再做样本外评估；综合分数本身不是收益、概率或稳定性证明。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第114行｜如何存原始价+除权因子，随时复现前复权价？

标题：原始行情与除权因子分开存：前复权重建和按日期对账

摘要：完整说明单次因子连乘、锚点、事件日严格不等号与版本化存储，避免把历史零误差或原始数据不变写成保证。

正文：

**一句话回答：** 保存不复权OHLC与单次除权事件因子，再按指定锚点计算派生复权价，有助于重建研究输入。关键不仅是一个连乘公式，还包括因子有效范围、数据版本与按日期对账；不能保证任何供应商、任何时间都零误差，也不能假定原始价永不更正。

##### 1. 为什么前复权历史会变化

前复权把较早价格调整到选定较新锚点的口径。新增分红送转事件后，如果锚点随取数时点更新，以前某日的前复权值也可能改变。这不等于历史成交被改写，而是派生价格的参考基础变化。

仅保存一列未注明锚点的复权close，日后很难解释差异；每次覆盖重拉又会丢掉之前研究所见的数据。将原始行情、事件因子、取得时间和修正版本分开保存，才能追踪是锚点变化、事件补录还是行情纠错。

##### 2. 获取原始价与事件因子

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

symbol = "600519.SH"
raw = qd.klines.get(symbol, period="1d", count=400, adjust="none",
                    to_dataframe=True).sort_values("trade_date").reset_index(drop=True)
ef = qd.klines.ex_factors([symbol], to_dataframe=True).sort_values("trade_date")

print(ef[["trade_date", "ex_factor"]].tail(3).to_string(index=False))
```

示例依赖quantdash和pandas，凭据通过QUANTDASH_API_KEY提供。这里使用adjust="none"，事件接口返回单次比率；不能把它与累计复权因子混作一种东西。每次事件的定义、有效日和数据覆盖都须按接口实际口径确认。

| 字段 | 用途 | 核对事项 |
| --- | --- | --- |
| symbol | 证券身份 | 与行情代码完全对应 |
| trade_date | 事件生效日 | 统一日期类型与本地市场日 |
| timestamp | 毫秒时间戳 | 不凭示例数值猜生效日 |
| ex_factor | 单次事件调整比率 | 需为正、有限，不能当累计值 |

例如1.023663可作为事件比率的历史格式例，不代表当前某次分红。缺事件、重复事件或单位理解错误，都会让整个连乘结果失真。

##### 3. 指定锚点后重建前复权

```python
raw["td"]= pd.to_datetime(raw["trade_date"])
ex = ef.assign(td=pd.to_datetime(ef["trade_date"]))[["td", "ex_factor"]]

def forward_divisor(t):
    later = ex.loc[ex["td"] > t, "ex_factor"]   # 晚于当日的所有除权事件
    return later.prod() if len(later) else 1.0

raw["divisor"] = raw["td"].apply(forward_divisor)
raw["qfq_close"] = raw["close"] / raw["divisor"]
```

该公式为`P_forward(t)=P_raw(t)/Π factor(e)`，连乘范围满足`e>t`，也就是说事件生效当天不把该事件再除一次。最新事件之后的日期除数为1。这里按返回全部事件到最新锚点演示；若重现历史锚点T，还必须限制`e<=T`，不能把T以后新发生的事件带入当时所见序列。

对OHLC价格列应使用同一除数，volume和amount不按价格公式机械复权。正式处理先校验每个symbol、每个事件日期唯一，因子大于零，行情日期有序；事件很多时逐日apply不是最高效实现，可以在确认公式后再做累计乘积和日期映射优化。

##### 4. 比较结果时按键连接，不按行号相减

```python
fwd = qd.klines.get(symbol, period="1d", count=400, adjust="forward",
                      to_dataframe=True)
check = raw[["trade_date", "qfq_close"]].merge(
    fwd[["trade_date", "close"]], on="trade_date", how="outer",
    validate="one_to_one", indicator=True,
)
if not check["_merge"].eq("both").all():
    raise ValueError("原始价与复权价日期不一致，不能按行比较")
diff = (check["close"] - check["qfq_close"]).abs()
relative = diff / check["close"].abs().replace(0, float("nan"))
print("最大绝对误差:", diff.max())
print("最大相对误差(%):", relative.max() * 100)

```

独立请求即使count相同，也可能因时间、缺失或更正返回不同日期。外连接加one_to_one先检查范围和唯一性，再比较同日数值；实际验收还应按报价精度定义绝对与相对容差，不能单纯先round到六位再宣布无损。

历史教学记录在600519.SH的400日样本上曾显示舍入后最大绝对差0.0。它只说明当时样本与口径匹配，不是本次执行记录，也不证明所有数据精确逐位相同。出现差异时应检查锚点、事件覆盖、舍入、数据版本及查询边界，而非立刻认定SDK错误。

##### 5. 两类表加上版本和审计信息

| 表 | 核心列 | 建议补充 |
| --- | --- | --- |
| bars_raw | symbol,trade_date,open,high,low,close,volume,amount | 数据源、取数时点、修正版本 |
| ex_factors | symbol,trade_date,ex_factor | 事件版本、有效日、取得时间 |
| adjustment_runs | symbol,anchor_date,规则版本 | 输入版本与输出校验摘要 |

新增交易日可追加，供应商修正历史记录时则需留旧版本再更新，不能把“原始价”误称为永不改变的常量。除权事件也可能补录或更正，不只是在新除权日简单追加。审计依赖保留变更轨迹，而不是永不接受修正。

后复权采用不同锚点与累积方向，可由同一事件体系推导，但仍需确认供应商具体定义，不随意将单次因子乘到所有历史。港美amount缺失或0时，不能用价格式因子生成不存在的成交额，volume也须保留真实单位。

##### 6. FAQ

**Q：1. 为什么以前保存的前复权价后来对不上？**

**A：** 可能是新增除权事件使锚点改变，也可能是行情或事件被更正。保存原始价、事件版本和当时锚点，才能分别定位，而不是只反复覆盖结果。

**Q：2. 这里的ex_factor是累计因子吗？**

**A：** 示例使用单次事件比率。重建t到T的前复权价时，对满足t<事件日<=T的单次因子连乘作除数；若拿到累计因子，公式需要依其定义调整。

**Q：3. 行情和事件接口是否受权限限制？**

**A：** 需要API Key及对应历史、事件与批量范围权限。可用额度和费用以官方当前说明为准，不承诺固定免费数量或套餐。

##### 7. 小结

可复现性来自原始行情、事件定义、锚点和版本都被保存。公式决定派生价格，对账决定是否匹配，而保留修正历史决定未来能否还原过去的研究输入。零误差是一次测量结果，不能先写成产品承诺。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第174行｜如何用 Python 做多因子打分选股？

标题：多因子选股为什么要先统一尺度？从假设到可复核评分

摘要：完整串联当前快照、61根动量、股本与z-score打分，说明样本顺序、缺失插补和时间前视限制。

正文：

**一句话回答：** 综合分数并不是把几个热门指标随意加起来。先定义同一时点的候选集，再统一不同量纲，明确每项加减方向，最后检验而非预设这种组合是否真的有效。

##### 1. 因子方向先于权重

动量偏向近期强势，换手描述交易活跃，流通市值反映规模。三个方向可以被写成一个研究假设，却不能据此断言风险更低：高换手小盘组合有时恰恰更拥挤。尺度统一只是计算前提，效果需要独立证据。

##### 2. 建立当前候选截面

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

##### 3. 用完整60个区间计算动量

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

##### 4. 股本映射与流通市值

```python
insts = qd.instruments.batch(syms)   # 返回 list[dict]
float_shares = {i["symbol"]: (i["ext"].get("float_shares") or 0) for i in insts}
sub["float_shares"] = sub["symbol"].map(float_shares)
sub["float_mcap"] = sub["last_price"] * sub["float_shares"]   # 流通市值
```

价格乘股数得到市值，这条公式很简单，却要求两者描述同一个时点。未知流通股本不能变成“市值很小”的高分，非正金额也不能做对数。历史研究不能拿今天流通股数补过去的截面。

##### 5. 标准化与综合排序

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

##### 6. 封装与时间一致性检查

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

##### 7. FAQ

**Q：1. 综合分数的正负权重由谁决定？**

**A：** 它们表达研究者希望奖励或惩罚的特征。1、1、-1不是被证明最优的配置，可用独立样本研究权重，但不能把调参结果当保证。

**Q：2. 增加指标就一定更好吗？**

**A：** 不一定。更多变量可能引入共线性、噪声和过拟合；每一项都要有清楚的时点、经济含义及独立验证，不能只看拟合后的排名。

**Q：3. 示例意味着全市场能力免费吗？**

**A：** 不是。凭据与相应接口权限仍是条件，实际额度和计费看当前官方与账户说明；本文不提供购买或升级建议。

##### 8. 小结

一个分数能把假设表达清楚，却无法代替检验。把候选名单、数据时间、缺值规则和权重留存，才有可能区分是因子有效，还是样本和实现方式让结果看起来漂亮。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-14_1300_D_csdn -->
#### CSDN

来源：Sheet2 第168行｜如何用 Python 扫描 A 股跳空缺口并统计缺口回补概率？

标题：Python跳空扫描与当日回补统计：快照、复权与样本口径

摘要：完整实现全A高开筛选和单证券当日回补计数，区分开盘跳空、日间价格缺口及未来窗口标签。

正文：

**一句话回答：** 用`open/prev_close-1`衡量开盘相对昨收的跳变，再用当日low或high是否触及昨收，统计当日回补。这个定义可直接计算，但不等于所有技术分析中的“全天价格区间不重叠缺口”，更不能把日后回补标签用于当天交易。

##### 1. 把“缺口”先写成明确条件

本文使用开盘跳空口径：今天开盘与前一交易日收盘比较。阈值3%用于当前扫描，2%用于历史示例，二者不能混作同一个样本。严格的高低价区间缺口需要另外比较两日high/low，不应在名称相似时直接替换定义。

难点通常不在除法，而在昨收基准、除权和交易事件。实时快照里的prev_close与软件的除权参考价口径要确认；历史日线则保持open、high、low、close复权一致。停牌复牌后的跳变和一字板，应当视为带有特殊成交条件的事件。

##### 2. 当前快照扫描：先去掉无效价格

```python
import pandas as pd
from quantdash import QuantDash

def scan_gap_today(threshold=0.03):
    qd = QuantDash()  # 读取 QUANTDASH_API_KEY
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # 全 A 快照
    q = q[(q["prev_close"] > 0) & (q["open"] > 0)].copy()
    q["gap_pct"] = q["open"] / q["prev_close"] - 1               # 跳空幅度
    up = q[q["gap_pct"] >= threshold]                           # 高开跳空
    return up.sort_values("gap_pct", ascending=False)[
        ["symbol", "ext.name", "prev_close", "open", "last_price", "gap_pct"]
    ]

gap_up = scan_gap_today(0.03)
print("今日高开 >= 3% 只数:", len(gap_up))
print(gap_up.head().to_string(index=False))
```

quantdash和pandas是示例依赖，QUANTDASH_API_KEY由客户端读取。筛选先要求昨收和开盘为正，再算gap_pct，降序排列高开候选。`ext.name`是示例返回的名称列，实际环境需检查字段展平形式，不能在列名缺失时默默显示错误名称。

若扫描低开，把比较条件改成`gap_pct <= -threshold`。当前CN_Stock返回范围随市场变化，本文不保证固定证券数量；全市场池的权限也需实际账户满足。集合竞价、盘前和开盘后取到的open含义可能不同，保存快照时间有助复核。

##### 3. 历史日线统计当日是否触及昨收

```python
def gap_fill_stats(symbol, count=250, thr=0.02):
    qd = QuantDash()
    df = qd.klines.get(symbol, period="1d", count=count,
                       adjust="forward", to_dataframe=True)
    df = df.sort_values("trade_date").reset_index(drop=True)
    df["prev_close"] = df["close"].shift(1)
    df["gap_pct"] = df["open"] / df["prev_close"] - 1

    up = df[df["gap_pct"] >= thr]
    dn = df[df["gap_pct"] <= -thr]
    up_filled = up[up["low"] <= up["prev_close"]]     # 高开当天回补
    dn_filled = dn[dn["high"] >= dn["prev_close"]]    # 低开当天回补
    return {
        "symbol": symbol, "bars": len(df),
        "up_gaps": len(up), "up_filled_sameday": len(up_filled),
        "down_gaps": len(dn), "down_filled_sameday": len(dn_filled),
    }

for s in ["600519.SH", "000001.SZ"]:
    print(gap_fill_stats(s, count=250))
```

高开样本以low不高于昨收为“当日回补”，低开则以high不低于昨收判断。代码返回数量，不直接返回概率；计算频率时须分别用高开数和低开数作分母，分母为零应报告无样本，而非回补率0%。第一根历史K线没有前日收盘，因此无法用本窗口判断它是否跳空。

历史教学记录在600519.SH的250日样本内有2次不低于2%的高开，其中1次当天触及昨收；4次低开均未当日回补。样本极少，不能推出稳定的50%或0%长期概率；这里未新取数，也未复跑该统计。

##### 4. 关键字段和比较基准

| 字段/参数 | 示例定义 | 边界 |
| --- | --- | --- |
| prev_close | 快照昨收/历史收盘shift(1) | 与除权参考口径核对 |
| open | 本交易日开盘 | 缺失和零值不参与除法 |
| threshold/thr | 3%扫描、2%历史示例 | 改阈值会改变事件总体 |
| adjust=forward | 前复权日线 | OHLC一致，仍需事件核查 |
| low/high | 当天极值 | 只能判断触及，不证明成交 |
| count=250 | 取数根数 | 单票事件稀少，不等于大样本 |

##### 5. 从事件计数到可信统计

除权除息的机械跳变不能直接解释成情绪变化。历史用一致前复权口径，实时扫描则应核验当日参考昨收与除权事件，可结合`qd.klines.ex_factors`等信息逐日标注；不是见到负跳空就认定市场恐慌。

一字涨停开盘高跳并不意味着能买到，长期停牌后复牌也不能和普通交易日混作同类样本。若研究“N日内回补”，需明确事件日、后续窗口、未回补的观察截止和重复事件规则。后续价格属于标签，不能泄漏进事件发生时的筛选或成交判断。

多证券、长历史可以增加样本，却仍需考虑板块制度和时间分组，避免只在最有利的阈值上报告结果。日线极值表示价格曾触及某水平，不保证限价单排队成交，更不包含费用和滑点。

##### 6. FAQ

**Q：1. 怎样只看创业板或科创板？**

**A：** 扫描后可按代码前缀区分，例如300/301与688；正式使用应核对交易所和板块信息，避免将前缀筛选当成永久完整的分类规则。

**Q：2. ETF、港股和美股能沿用公式吗？**

**A：** 可研究CN_ETF、HK_Stock、US_Stock等对应池，但交易日、时区、价格调整和交易制度不同。港美市场的价格限制与A股不能简单等同，阈值分布需要重新评价。

**Q：3. 为什么和行情软件的跳空幅度不一致？**

**A：** 先比较昨收是实际昨收还是除权参考，再核对复权口径、日期及快照时点。跨除权日混用调整和未调整价格，容易制造不属于市场交易的跳变。

**Q：4. 当前扫描和历史日线需要哪些权限？**

**A：** 有效API Key及相应股票池、市场和历史接口权限是前提，额度及费用以当前官方说明为准，不以历史免费数量或套餐作保证。

##### 7. 小结

先定义开盘跳空，再核实昨收和复权，最后统计同一时间窗口内的回补事件。数量、样本频率、未来标签和可执行交易是不同层次，不能用同一个“回补概率”概括所有结果。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第108行｜A 股怎么做 T（T+0）？用 Python 回测日内高抛低吸值不值

标题：A股底仓做T研究：5分钟触轨模型与成交顺序的局限

摘要：完整保留分钟线与双轨模型，说明同根K线顺序、未完成回合、T+1和费用为何让演示结果偏乐观。

正文：

**一句话回答：** A股股票做T依赖已有可卖底仓，并不使当天新买股票获得当天卖出资格。用5分钟线和上下轨可以描述一套触发条件，但只挑两轨都触及的日期统计，会遗漏失败回合；相同K线内先后顺序也无法由OHLC确定。

##### 1. 把底仓与当日新增仓位分开

“先卖后买”使用已有可卖股份，“先买后卖”也只能卖原来可卖的底仓，而非当天买入的新股份。两条腿都完成时，日终股数可恢复原水平；若只触发一条腿，持股和现金已经变化，不能把这一天从评估中删掉。

研究需要多日连续分钟数据、交易日分组、可卖数量与资金约束。本例围绕300750.SZ的100股既有底仓，用开盘上下0.5%作轨道，属于触轨演示，不是自动交易建议。

##### 2. 取得按时间排序的5分钟线

```python
import pandas as pd
from quantdash import QuantDash

def load_5m(symbol, count=1000):
    qd = QuantDash()  # 读取环境变量 QUANTDASH_API_KEY
    df = qd.klines.get(symbol, period="5m", count=count,
                       adjust="forward", to_dataframe=True)
    return df.sort_values("timestamp").reset_index(drop=True)

df = load_5m("300750.SZ", count=1000)   # 约 21 个交易日的 5m 线
print(df.shape, df["trade_date"].nunique())
```

客户端读取QUANTDASH_API_KEY，运行依赖quantdash和pandas。标准完整A股交易日通常约48根5分钟K线，1000根约覆盖20多个交易日，但缺失、停牌、取数边界和当日未完结会改变天数，应以trade_date实际计数为准。

前复权帮助减少跨除权日跳变，但现金结算和真实股份变化不能只靠复权价格模拟。若研究更细粒度的执行，还需核对K线时间戳表示区间起点还是终点以及数据是否已完整形成。

##### 3. 观察上下轨触及，而非宣称完整交易模拟

```python
def backtest_t0(df, band=0.005, base_shares=100, fee=0.0006):
    rows = []
    for day, g in df.groupby("trade_date"):
        g = g.reset_index(drop=True)
        anchor = g.loc[0, "open"]              # 当日锚点
        hi, lo = anchor * (1 + band), anchor * (1 - band)
        first_hi = first_lo = None
        for i, r in g.iterrows():
            if first_hi is None and r["high"] >= hi:
                first_hi = i
            if first_lo is None and r["low"] <= lo:
                first_lo = i
        sell_px = buy_px = kind = None
        if first_hi is not None and first_lo is not None:
            if first_hi < first_lo:            # 先冲高：反 T（先卖后买）
                sell_px, buy_px, kind = hi, lo, "反T"
            else:                              # 先杀跌：正 T（先买后卖）
                buy_px, sell_px, kind = lo, hi, "正T"
        if sell_px is not None:
            gross = (sell_px - buy_px) * base_shares
            cost = (sell_px + buy_px) * base_shares * fee     # 双边费用近似
            rows.append({"day": day, "kind": kind,
                         "sell": round(sell_px, 2), "buy": round(buy_px, 2),
                         "pnl": round(gross - cost, 2)})
    return pd.DataFrame(rows)

res = backtest_t0(df, band=0.005, base_shares=100)
print("完成 T 的天数:", len(res), " 累计盈亏:", round(res["pnl"].sum(), 2))
print(res.head().to_string(index=False))
```

hi、lo分别是首根开盘的1±band；函数记录当天第一次触及两条轨道的K线位置，先触及上轨称反T，先触及下轨称正T。买卖金额之和乘fee用于双边费用近似。

这里有三处不能省略的限制。第一，两轨在同一根K线触及，索引相等时程序分到正T，但OHLC不知道先高后低还是先低后高；必须标注顺序不明，不能当成确定成交。第二，仅收集两轨都出现的日子，会把只买未卖或只卖未买的失败日忽略，产生选择偏差。第三，结果为空时res没有pnl列，示例打印前应检查空表，不能把KeyError解释为策略盈亏。

因此它不是严格无未来、完整执行的回测，也不保证每个交易日持仓恢复。严谨实现需逐根维护现金、可卖底仓与已触发订单，给同根冲突设保守规则，并把未完成腿的期末市值纳入结果。

##### 4. 历史数字与参数怎样读

一组历史触轨演示曾记录约21个交易日中10个完成回合、名义累计3329.84元。它假定精确上下轨成交且漏掉未完成日，不能当成当前实测，更不是严格的现实收益上界：不同库存处理可能改变整体路径。这里只保留其历史教学属性。

| 参数 | 示例 | 模型边界 |
| --- | --- | --- |
| period | 5m | 可进一步研究1m/15m/30m/60m |
| count | 1000 | 根数而非完整交易日保证 |
| adjust | forward | 研究价格口径，不代替现金账本 |
| band | 0.005 | 相对开盘的0.5%阈值 |
| base_shares | 100 | 须有可卖底仓及买入资金 |
| fee | 0.0006 | 每边统一近似，不是当前费率表 |

##### 5. 执行和费用检查

精确触价不等于挂单成交：限价排队、市场冲击、滑点、一字涨跌停和停牌都会影响执行。买卖费用应依证券、券商和交易日期分别确定，最低佣金、适用税费等不能用旧的统一税率替代；fee的名称应与公式保持一致。

短分钟历史难以涵盖趋势、跳空和极端事件，约20日样本不足以推断长期盈利。若分段取更长历史，需要处理重复时间戳、缺失与复权版本。收盘后才知道某日两轨都触及，不能把这个未来条件用来决定开盘是否参与。

##### 6. FAQ

**Q：1. 做T是不是必然降低成本？**

**A：** 不是。交易失误、趋势、费用和未完成回合可能增加损失。触轨配对利润也不是账户成本变化，需要连同底仓、现金和期末市值评价。

**Q：2. 手续费怎样设置才不误导？**

**A：** 示例只用统一比例近似。正式研究按当前生效的证券类别、买卖方向、最低佣金及税费分别计算，不沿用历史印花税数字作为现行规则。

**Q：3. 能换1分钟线或当日分时吗？**

**A：** 可用period="1m"研究更细历史，`qd.klines.intraday(symbol, to_dataframe=True)`用于当日分时。更细K线仍不能保证逐笔先后和挂单成交，数据用途要区分。

**Q：4. 分钟历史是否受权限或配额限制？**

**A：** 需要有效API Key与对应历史深度、市场和接口权限。可用范围与额度查看官方当前说明，不承诺固定免费规模。

##### 7. 小结

已有底仓、明确轨道与分钟数据，只构成模型起点。把同根顺序、未完成腿、可卖数量和实际费用记录下来，才能从触价现象走向更可信的交易评价，不能只汇总成功回合。

##### 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-14_1500_D_csdn -->
#### CSDN

来源：Sheet2 第175行｜如何用一套代码同时获取 A 股、美股、港股数据？

标题：Python统一获取A股、港股与美股：代码、时间与币种口径

摘要：保留单证券、市场池、时间戳、日期连接和批量示例，解释统一接口不能统一交易时点、收益币种和缺失成交额。

正文：

**一句话回答：** 标准证券代码与统一K线、快照接口能复用跨市场取数代码；但字段同名并不代表时间、货币和可用数据完全一致。日线取数、市场池与批量调用之后，还应分别核对日期、汇率及缺失字段。

##### 1. 代码后缀是证券身份的一部分

| 市场 | 后缀 | 示例 |
| --- | --- | --- |
| 上海 | .SH | 600519.SH |
| 深圳 | .SZ | 000001.SZ |
| 北京 | .BJ | 920047.BJ |
| 美国 | .US | AAPL.US |
| 香港 | .HK | 00700.HK |

港股代码按示例保留前导零，不把00700.HK写成任意省略位数的字符串。标准代码能避免不同交易所本地代码冲突，但市场后缀也不意味着所有品种、时段与历史深度都具有相同权限。

##### 2. 同一函数获取三地日线

```python
from quantdash import QuantDash

qd = QuantDash()

targets = {
    "A股-贵州茅台": "600519.SH",
    "美股-苹果": "AAPL.US",
    "港股-腾讯": "00700.HK",
}

for label, symbol in targets.items():
    df = qd.klines.get(symbol, period="1d", count=5, to_dataframe=True)
    print(f"\n=== {label} ({symbol}) ===")
    print(df[["trade_date", "open", "close", "volume"]].to_string(index=False))
```

客户端从QUANTDASH_API_KEY读取凭据，不在脚本中写真实Key。示例依赖quantdash；打印的trade_date、open、close、volume须按实际返回字段检查。同样的count=5表示各自5根K线，不保证覆盖相同自然日期；不要把循环顺序误当成市场同步。

##### 3. 市场池与批量下载

```python
cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # A股
us = qd.quotes.get(universes="US_Stock", to_dataframe=True)   # 美股
hk = qd.quotes.get(universes="HK_Stock", to_dataframe=True)   # 港股
etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)    # A股ETF

print(f"A股 {len(cn)} 只 | 美股 {len(us)} 只 | 港股 {len(hk)} 只")
```

| 池标识 | 当前候选范围 |
| --- | --- |
| CN_Stock | A股当前证券 |
| CN_ETF | 对应A股ETF池 |
| US_Stock | 美股市场池 |
| HK_Stock | 港股市场池 |

市场池权限与单证券查询是不同范围。某池报PermissionError时，应保存真实错误和缺项，不把换后缀当成绕过权限。数量以当前返回为准；当前池也不能直接充当完整历史成分表。

```python
symbols = ["600519.SH", "000001.SZ", "AAPL.US", "MSFT.US", "00700.HK"]
dfs = qd.klines.batch(symbols, period="1d", count=250, adjust="forward",
                      to_dataframe=True, show_progress=True)
for sym, df in dfs.items():
    print(f"{sym}: {len(df)} 根 K 线")
```

批量返回按symbol映射，应核对请求名单与成功名单、部分空表和失败项。show_progress只是进度展示，不证明所有证券都成功。样本使用前复权，跨证券分析需保持同一价格调整定义，并记录取数版本。

##### 4. 时区与毫秒时间戳

```python
import datetime, zoneinfo

# 用带时区的时间构造时间戳，避免本地时区歧义
tz_cn = zoneinfo.ZoneInfo("Asia/Shanghai")
start = int(datetime.datetime(2024, 1, 1, tzinfo=tz_cn).timestamp() * 1000)
```

时间戳表示绝对时刻，构造时间时仍必须明确时区。A股与香港常用UTC+8，美东有标准时与夏令时；使用America/New_York等时区规则，不能全年写死与北京相差12小时或13小时。start_time、end_time使用毫秒，误传秒会得到错误范围。

本地交易日可以用于标签和分组，但相同日期的美股收盘晚于A股收盘。日线信号也要核对可见时间，不是只有分钟同步才需要时区意识。

##### 5. 交易日不同，不能按行号截齐

```python
import pandas as pd

a = qd.klines.get("600519.SH", count=250, to_dataframe=True)[["trade_date", "close"]]
u = qd.klines.get("AAPL.US", count=250, to_dataframe=True)[["trade_date", "close"]]

merged = pd.merge(a, u, on="trade_date", how="inner", suffixes=("_cn", "_us"))
# inner join 只保留两市场都开盘的交易日，避免伪造数据
```

inner join保留两边出现过的日期，避免价格按行错配，但单证券缺行不必然是市场休市，也可能是停牌或数据缺失。若先取日期交集再算收益，相邻行可能跨多个交易日；应说明研究的是共同观察区间，或先在各自完整序列算收益后再定义对齐规则。

休市时不应盲目填出一笔交易或一根新K线。估值时沿用最近价格与策略交易中假定零收益，是不同用途，不能隐式混在同一统计里。研究隔夜传导应按实际收盘时点只向过去匹配，简单shift一行并不保证对应最近的可见海外收盘。

##### 6. 币种和成交额并不会自动统一

A股价格通常人民币、美股美元、港股港币。各自本币收益率无量纲，可比较定义一致的变化幅度，但跨市场投资者的共同计价收益还包含汇率影响；绝对价格、组合市值和货币风险必须换到目标币种，并明确汇率时间。

```python
k = qd.klines.get("AAPL.US", period="1d", count=3, to_dataframe=True)
print(list(k["amount"]))   # [0.0, 0.0, 0.0]  —— 美股/港股 amount 不可用
print(list(k["volume"]))   # 正常
```

历史样例中的港美amount曾返回0，表示数据未提供而非真实成交额为零；应结合字段文档与质量标记确认。volume也不能冒充金额。`last_price*volume`最多是估算，日内价格变化使它不等于逐笔成交额，跨市场单位与币种仍要核对。不能仅见amount=0就无条件覆盖所有记录。

##### 7. FAQ

**Q：1. 三个市场的分钟线范围相同吗？**

**A：** 不是由统一方法名就能推出相同覆盖。材料主要以A股分钟能力为例，港美日周月等范围、历史深度和实际权限应以当前说明核对，遇不支持需如实报告。

**Q：2. 港美数据是否需要对应市场权限？**

**A：** 需要按当前账户核对市场、接口和配额。统一客户端不代表所有市场无限可用，费用与可用范围查看官方当前说明，不推荐固定套餐。

**Q：3. 港股证券代码需要补齐位数吗？**

**A：** 应保持服务定义的标准代码格式，例如00700.HK。不要在清洗数字时丢失前导零，也不要将显示名称当成稳定唯一键。

**Q：4. 收益率没有单位，就能直接合成跨币种组合吗？**

**A：** 可比较一致定义的本币收益，但组合若以同一货币计价，必须加入汇率变动并对齐时间；否则算出的不是该投资者实际承受的组合回报。

##### 8. 小结

统一代码和接口减少重复开发，却不会消除金融数据的语义差异。把每条记录的证券、当地日期、绝对时点、币种和字段缺失说明清楚，才能让跨市场的同一套代码得到可解释的结果。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-14_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第116行｜如何批量下载全市场历史数据并搭建本地行情数据库？（增量更新）

标题：Python本地行情库：批量灌数、Parquet与SQLite及增量补漏

摘要：完整保留下载和落库路径，说明最近5根更新不等于任意断档补齐、SQLite重建与版本化审计的区别。

正文：

**一句话回答：** 先取得当前代码池并分批下载不复权历史，再存为Parquet或SQLite；日常更新通过重叠窗口合并去重。但“每天取最近5根”只是一个补尾模板，离线超过窗口就会漏数，不能当成完整增量算法。

##### 1. 本地库解决重复取数，不替代数据质量检查

研究经常重复读取同一历史，落地可以减少网络请求、保存输入并支持离线分析。首次灌数、更新游标、返回对账与数据版本应一起设计，否则一个下载完成提示不证明本地历史连续。

示例依赖quantdash和pandas，Parquet还需pyarrow，SQLite由Python标准库提供。代码中的目录和数据库只是文章示例，本文未运行取数、写入行情库或创建任何外部定时任务。

##### 2. 获取代码，再按200只分块下载

```python
from quantdash import QuantDash
qd = QuantDash()

quotes = qd.quotes.get(universes=["CN_Stock"], to_dataframe=True)
symbols = quotes["symbol"].tolist()
print(f"全 A 标的数: {len(symbols)}")
```

当前CN_Stock不是完整历史上市退市清单。需要历史股票池时应另外处理成分与退市缺失。初始化从QUANTDASH_API_KEY读取凭据，当前股票池权限以实际账户为准。

```python
# 每批取 200 只，避免单次请求过大
def chunk(lst, size):
    for i in range(0, len(lst), size):
        yield lst[i:i + size]

all_klines = {}
for batch in chunk(symbols, 200):
    dfs = qd.klines.batch(batch, period="1d", count=500,
                          adjust="none", to_dataframe=True, show_progress=True)
    all_klines.update(dfs)

print(f"已下载 {len(all_klines)} 只标的的历史数据")
```

`count=500`是每证券取数根数，不等于从上市至今全历史。应比较请求名单与实际返回，并记录空表、失败项和最早最晚日期。示例把数据全部放在all_klines字典，样本很大时内存会增长，可逐批持久化并记录检查点，避免失败后全盘重来。

保存adjust="none"使价格口径不与某个复权锚点绑定，但原始数据也可能因供应商纠错而改变。留存取数时点与修正版本，比声称“原始价永不变”更符合审计要求。

##### 3. Parquet：按证券文件或合并横截面

```python
import os
import pandas as pd

os.makedirs("data/daily", exist_ok=True)
for sym, df in all_klines.items():
    df.to_parquet(f"data/daily/{sym}.parquet", index=False)
```

```python
big = pd.concat(all_klines.values(), ignore_index=True)
big.to_parquet("data/all_daily.parquet", index=False)
```

按证券存储便于读单股，合并大表便于截面筛选。合并前要检查每张表有正确symbol列，不依赖字典键自动出现在数据中。无成功返回时不直接concat空列表。生产写入可以先写临时文件再原子替换，保留旧版本，避免中断留下半文件。

##### 4. SQLite：建索引不等于主键去重

```python
import sqlite3
import pandas as pd

conn = sqlite3.connect("market.db")
big = pd.concat(all_klines.values(), ignore_index=True)
big.to_sql("daily_kline", conn, if_exists="replace", index=False)
conn.execute("CREATE INDEX IF NOT EXISTS idx_sym_date ON daily_kline(symbol, trade_date)")
conn.commit()
conn.close()
```

这段是首次全量重建示例，`if_exists="replace"`会重建表，不能每次增量都照用。普通索引只加速查询，不阻止重复记录；正式增量应为symbol、trade_date（以及周期、版本等需要的键）定义唯一约束，并在事务中按规则更新或保留修正版本。

##### 5. 最近5根合并只是补尾模板

```python
import pandas as pd
from datetime import datetime
def incremental_update(symbols, data_dir="data/daily"):
    qd = QuantDash()
    for batch in chunk(symbols, 200):
        # 只取最近 5 根，足够覆盖节假日/停牌造成的空档
        dfs = qd.klines.batch(batch, period="1d", count=5,
                              adjust="none", to_dataframe=True)
        for sym, new in dfs.items():
            path = f"{data_dir}/{sym}.parquet"
            try:
                old = pd.read_parquet(path)
                merged = pd.concat([old, new], ignore_index=True)
                merged = merged.drop_duplicates(subset=["trade_date"], keep="last")
                merged = merged.sort_values("trade_date")
            except FileNotFoundError:
                merged = new
            merged.to_parquet(path, index=False)
    print(f"增量更新完成 @ {datetime.now():%Y-%m-%d %H:%M}")
```

按trade_date去重仅在每个文件固定一个symbol和周期的前提下合适。keep="last"让同日期新返回覆盖旧行，适用于选定版本策略，但不自动保留审计历史；更正值还应写变更日志。缺少目录要先创建，文件不存在时直接存最近5根也不等于已完成该证券首次灌库。

更关键的是窗口覆盖：停牌期间没有新K线，不代表长时间未运行后5根就能补齐所有空档。应读每证券最后成功日期，使用已核验的时间边界或分段请求向后补齐，并验证中间区间与预期交易日是否完整。失败证券不能推进全局游标，也不能把“部分返回”当作全批成功。

权限与限频错误需要分别处理。SDK的429退避和分批能力不能代替配额规划，max_workers/batch_size应按实际限制设置；某次历史消息中的10/min不是所有账户的统一当前额度。记录重试次数、失败清单和下次可继续的检查点。

##### 6. 调度、除权事件与本地读取

以下只展示传统cron表达式的含义，不在本次操作中安装或执行。周一到周五不等于交易日，节假日、半日交易和收盘数据延迟都需在更新器中确认；还应明确服务器时区。

```text
0 16 * * 1-5 cd /path/to/project && uv run python update.py >> update.log 2>&1
```

价格之外另存事件比率和数据版本：

```python
factors = qd.klines.ex_factors(symbols[:200], to_dataframe=True)
factors.to_parquet("data/ex_factors.parquet", index=False)
```

这段只下载前200只的事件，不可误称全市场因子齐备。单次事件因子与累计因子不同；以前复权到锚点T为例，对日期t的原始价除以满足t<事件日<=T的单次比率连乘积，不能笼统写成“直接乘某个因子”适用所有口径。

```python
import pandas as pd

df = pd.read_parquet("data/daily/600519.SH.parquet")
df = df.sort_values("trade_date")
```

本地读取前可核对文件版本、更新时间及覆盖范围，历史重算使用固定输入版本。volume和amount保留各自语义，不按价格公式随意复权。

##### 7. FAQ

**Q：1. 下载一次全A需要多久？**

**A：** 取决于证券数、历史长度、返回规模、网络与配额；进度只能显示运行情况，不保证固定耗时。用分批检查点和失败对账，比承诺“很快完成”更可靠。

**Q：2. 为什么选择存不复权价？**

**A：** 可以避免把数据绑定到某一当前前复权锚点，再由事件因子重建所需口径。但原始数据与事件仍须版本化，不能保证永远不更正。

**Q：3. 停牌证券用最近5根就够了吗？**

**A：** 停牌没有新观测时可不追加，但长期离线后的缺口可能远超5根。应按最后成功日期分段补齐并核查完整性，不能把短窗口去重当成通用补漏保证。

**Q：4. 应该选Parquet还是SQLite？**

**A：** 按证券读取与批量列式分析适合Parquet，灵活SQL查询适合SQLite。可以并存，但主键、事务、更新游标及版本策略必须一致，不能让两份库静默分叉。

##### 8. 小结

本地库的可靠性来自首次覆盖、增量边界、幂等键、失败重试和版本审计。批量接口解决请求组织，Parquet或SQLite解决存取，完整性仍需由更新流程逐项证明。

##### 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
