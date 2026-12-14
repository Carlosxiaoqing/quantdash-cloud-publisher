# Python量价分析：放量突破、OBV与背离信号的边界

**一句话回答：** 将成交量除以自身近期均量，可把“放量”变成条件；将收盘价与前N日高点比较，可识别放量突破；再看价格新高是否有OBV新高配合，得到量价背离提示。它们是研究信号，不是确认买卖点，更不是真实资金净流入统计。

## 1. 先把价格和成交量的比较口径固定

价格越过前高而成交量不足，和价格上涨同时成交活跃，是不同的市场现象。这里用相对均量而非绝对股数，避免把大盘股和小盘股的成交规模直接相提并论。OBV则把涨日成交量记正、跌日记负，累计成一条方向代理曲线。

数据准备要保证时间顺序和日期对齐。用前复权价减少除权日的机械跳变，但成交量仍是接口返回的股数，不因为价格复权就自动成为“复权成交量”。停复牌、送转和股本变化都需单独检查，不能把OBV描述成可直接观测的资金进出。

## 2. 从日线构造放量突破条件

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

## 3. 给OBV增加可检查的背离条件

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

## 4. 字段与阈值怎样解释

| 项目 | 口径 | 使用时注意 |
| --- | --- | --- |
| volume | A股成交股数 | 不与“手”混用 |
| amount | 成交额 | 是价和数量共同影响的金额 |
| vol_k | 相对均量倍数 | 示例1.5，也可研究1.5–2.0等阈值 |
| win | 均量与新高窗口 | 示例20日，窗口不足时不完整 |
| hh | 前win日最高价 | 已滞后一日排除当日高点 |
| obv | 涨跌方向乘成交量的累计 | 不是逐笔买卖资金净额 |

`amount`方便按成交金额讨论交易活跃度，但不是“完全不受股价影响”；金额本来就包含价格。跨股票比较还受市值、流通盘和交易制度影响，必要时使用换手率或各自归一化尺度。OBV传统定义使用volume，不应在未说明时将它悄悄换成amount。

## 5. 让信号与交易评价分开

一字板可能价格新高但成交稀少；停复牌可能使累积量发生阶跃。这些不是简单删除异常值就能解决，应按事件标注并评估是否剔除。复权后的高低收与原始成交股数要逐日对齐，不能把来自不同日期的数据拼在一起。

本示例只做指标扫描，没有订单和净值模拟。做策略回测时，收盘形成的条件至少应按可成交时点滞后使用，考虑涨跌停、停牌、手续费和滑点。放量也可能对应抛售；“量能确认”并不自动提高到确定性结论。阈值需要样本外检验，不能不断调参挑选最顺眼的历史片段。

## 6. FAQ

**Q：1. 出现放量突破就可以直接买入吗？**

**A：** 不能这样推断。它只说明价格与活动量满足一组条件，可能继续也可能回落；还需评估市场环境、回踩结构、流动性及可承受风险。

**Q：2. OBV比直接看成交量多了什么？**

**A：** 它把成交股数与收盘涨跌方向结合，得到累计方向代理。单根成交量只表示大小，但OBV也不能证明真实资金净流入或买方身份。

**Q：3. 放量判断应该选择volume还是amount？**

**A：** 两者都可作为相对活动量指标，但含义不同。volume统计股数，amount统计交易金额；应统一基准并说明价格、流通盘的影响，经典OBV使用前者。

**Q：4. 数据权限和费用如何确认？**

**A：** 使用有效API Key，按实际日线、批量与全市场接口权限调用；额度和费用以官方当前说明为准，不在示例中承诺固定免费数量或套餐。

## 7. 小结

三个条件分别回答活动量是否增大、价格是否越过过去的高点、累积方向代理是否同步。明确均量是否含当天、突破是否排除当天和OBV并非资金流，才能让量价分析具有可复核的口径。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
