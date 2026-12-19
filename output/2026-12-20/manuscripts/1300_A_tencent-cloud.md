# pandas处理A股日K：清洗、六类指标与批量交叉事件

**一句话回答：** 用pandas处理日K，先核对代码、日期、复权和有效价格，再计算MA、MACD、RSI、布林带与量指标；信号事件不等于已经成交的策略收益。

## 1. OHLCV是一份有口径的时间序列

每根已结束日K概括一个交易日的价格与量，序列上的rolling和ewm是后续指标的基础。但列名相同不代表不同来源语义相同：时区、复权、数量单位和资料修订都可能影响计算。这里用A股示例说明数据处理，不提供买卖建议或未经执行的结果。

| 字段 | 含义 | 计算前要确认 |
| --- | --- | --- |
| open | 开盘价 | 当前复权口径 |
| high | 最高价 | 不小于开、收、低 |
| low | 最低价 | 不大于开、收、高 |
| close | 收盘价 | 有限正数及会话是否结束 |
| volume | 成交量字段 | 单位及历史可比性 |
| amount | 成交额字段 | 原始字段是否实际提供 |

日线时间戳存在并不保证当前会话已最终结束。真实研究应选择明确截止并保存输入快照，不让未结束的一根日K混入声称已完成的历史指标。

## 2. 获取500根日线，读取实际结构

依赖使用quantdash、pandas、numpy，画图时可再使用matplotlib。下面命令仅为读者环境示例，不在本文生成过程执行。Key通过QUANTDASH_API_KEY读取，不写在源码里。




```bash
pip install quantdash pandas numpy matplotlib
```





```python
import numpy as np
import pandas as pd
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    df = qd.klines.get("600519.SH",period="1d",count=500,
                       adjust="forward",to_dataframe=True)
print("actual_shape",df.shape)
print("actual_columns",df.columns.tolist())
```



count=500是请求数量，不应预写“必定返回500行9列”。客户端转换还可有name、trade_time等字段，必须看实际返回。amount在原始缺字段时可能由转换器填0，若成交金额是研究核心，应检查原始响应，不把表列存在当成真实金额证明。

别的数据源也能进入同一分析层，但需要先建立等价的数据合同，不能只因都有close就说后续含义完全相同。权限、覆盖与实际首尾也要记录。

## 3. 探索与清洗先于指标

先看head、dtypes、缺值和describe，再检查重复时戳、重复交易日与价格关系。不要默认前向填补收盘或将缺量填零，否则会把无观测改写成真实平盘或无成交。




```python
print(df.head())
print(df.dtypes)
print(df.isnull().sum())
if not df.empty:
    print(df[["open","high","low","close","volume"]].describe())

def clean_bars(frame):
    required = ["timestamp","trade_date","open","high","low","close","volume"]
    if frame.empty or not set(required).issubset(frame.columns):
        raise ValueError("日线为空或字段不足")
    x = frame.copy().sort_values("timestamp").reset_index(drop=True)
    if x["timestamp"].duplicated().any() or x["trade_date"].duplicated().any():
        raise ValueError("日线观测重复")
    for column in ["open","high","low","close","volume"]:
        x[column] = pd.to_numeric(x[column],errors="coerce")
    if not np.isfinite(x[["open","high","low","close","volume"]]).all().all():
        raise ValueError("数值有缺失或非有限值")
    if (x[["open","high","low","close"]]<=0).any().any() or (x["volume"]<0).any():
        raise ValueError("价格或成交量无效")
    if ((x["high"]<x[["open","close","low"]].max(axis=1)) |
        (x["low"]>x[["open","close","high"]].min(axis=1))).any():
        raise ValueError("OHLC关系异常")
    x["trade_date"] = pd.to_datetime(x["trade_date"],errors="raise")
    return x.set_index("trade_date").sort_index()

df = clean_bars(df)
# 固定历史切片示例，不称为当前最近一年。
df_recent = df.loc["2025-06-01":]
print("slice_rows",len(df_recent))
```



这份清洗拒绝明显无效输入，未自动判定停牌或排除所有公司行为。固定日期切片可能为空，应保留这个结果；不能因标题写着最近一年，就让旧日期随时间失去准确含义。

## 4. 六类指标分别定义参数与预热

### 4.1 收盘价格涨跌幅

pct_change默认行为可能受pandas版本影响，因此显式fill_method=None，不把缺值向前填平。输出乘100后单位为百分数，不能再混入以小数表示的其他涨跌列。




```python
df["change_pct"] = df["close"].pct_change(fill_method=None)*100
print(df[["close","change_pct"]].tail(10))
```



### 4.2 MA5、MA10、MA20、MA60

rolling需要足够观测数，预热位置保留NaN。短均线上方只表示这个价格序列的算术关系，不自动证明趋势会继续或值得买入。




```python
for window in [5,10,20,60]:
    df[f"ma{window}"] = df["close"].rolling(window,min_periods=window).mean()
print(df[["close","ma5","ma10","ma20","ma60"]].tail(10))
```



### 4.3 MACD的指数均值口径

保留fast=12、slow=26、signal=9与adjust=False递推，柱值采用2×(DIF−DEA)。有的图表采用不同初始化或倍率，因此比较之前要统一定义。初始值依首个样本，前段不是无限历史的成熟估计。




```python
def calc_macd(close,fast=12,slow=26,signal=9):
    if not 0<fast<slow or signal<=0:
        raise ValueError("MACD参数无效")
    ema_fast = close.ewm(span=fast,adjust=False).mean()
    ema_slow = close.ewm(span=slow,adjust=False).mean()
    dif = ema_fast-ema_slow
    dea = dif.ewm(span=signal,adjust=False).mean()
    return dif,dea,(dif-dea)*2

df["dif"],df["dea"],df["macd"] = calc_macd(df["close"])
df["macd_ready"] = np.arange(len(df))>=33  # 本例研究预热标志，不是官方标准。
print(df[["close","dif","dea","macd","macd_ready"]].tail(10))
```



DIF上穿DEA或柱从负转正可以定义一个事件，但“事件”不等于已验证反转，更不包含执行价格和成本。

### 4.4 RSI采用简单滚动均值，明确零分母

本例沿用简单移动平均的gain/loss口径，不混称Wilder平滑。第一笔diff为空，要在有足够变化值后再评价；只有上涨无下跌时为100，只有下跌无上涨时为0，两者都为零时本地约定50并明确记录。




```python
def calc_rsi(close,period=14):
    if period<=0:
        raise ValueError("RSI周期必须为正")
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.rolling(period,min_periods=period).mean()
    avg_loss = loss.rolling(period,min_periods=period).mean()
    rs = avg_gain/avg_loss.where(avg_loss!=0)
    result = 100-100/(1+rs)
    result = result.mask((avg_loss==0)&(avg_gain>0),100)
    result = result.mask((avg_gain==0)&(avg_loss>0),0)
    result = result.mask((avg_gain==0)&(avg_loss==0),50)
    return result

df["rsi_6"] = calc_rsi(df["close"],6)
df["rsi_14"] = calc_rsi(df["close"],14)
print(df[["close","rsi_6","rsi_14"]].tail(10))
```



70与30是常见观察阈值，不保证回调或反弹。组合多个周期也不自动提高效果，需要独立样本与完整评价，而不是多加一个指标就声称更可靠。

### 4.5 布林带的标准差约定

周期20，中轨均线，上下轨为均线加减两倍样本标准差，ddof=1显式写出。触及上轨、下轨或带宽收窄只是统计位置，不提供必然超买、超卖或变盘结论。




```python
period = 20
df["boll_mid"] = df["close"].rolling(period,min_periods=period).mean()
df["boll_std"] = df["close"].rolling(period,min_periods=period).std(ddof=1)
df["boll_upper"] = df["boll_mid"]+2*df["boll_std"]
df["boll_lower"] = df["boll_mid"]-2*df["boll_std"]
print(df[["close","boll_upper","boll_mid","boll_lower"]].tail(10))
```



### 4.6 成交量均值与含当日量比

保留5日、20日量均值和volume/vol_ma20。这个20日均量包含当日，不应被称作“此前20日”的基线。若要与此前20个已结束日比较，另用shift(1)后滚动，并保留两个不同字段名。




```python
df["vol_ma5"] = df["volume"].rolling(5,min_periods=5).mean()
df["vol_ma20"] = df["volume"].rolling(20,min_periods=20).mean()
df["vol_ratio"] = df["volume"]/df["vol_ma20"].where(df["vol_ma20"]>0)
prior20 = df["volume"].shift(1).rolling(20,min_periods=20).mean()
df["vol_ratio_prior20"] = df["volume"]/prior20.where(prior20>0)
big_vol_days = df[df["vol_ratio"]>2]
print("含当日均量比分组数量",len(big_vol_days))
print(big_vol_days[["close","change_pct","volume","vol_ratio"]].tail())
```



该比值只有在同一证券、同一单位且资料可比时才有含义；不能从高量比推断净资金流。未结束日累计量与整日量也不宜直接比较。

## 5. 金叉死叉先保存为事件

MA5上穿MA20记1，下穿记−1，其余0。0表示没有新交叉，不是空仓；把事件转换为持仓需要另外的执行与状态规则。收盘后才可知的信号不能用于此前的收益区间。




```python
ready = df[["ma5","ma20"]].notna().all(axis=1)
previous_ready = ready.shift(1,fill_value=False)
buy_mask = ready & previous_ready & (df["ma5"]>df["ma20"]) & (df["ma5"].shift(1)<=df["ma20"].shift(1))
sell_mask = ready & previous_ready & (df["ma5"]<df["ma20"]) & (df["ma5"].shift(1)>=df["ma20"].shift(1))
df["signal"] = 0
df.loc[buy_mask,"signal"] = 1
df.loc[sell_mask,"signal"] = -1
signals = df[df["signal"]!=0]
print("交叉事件数",len(signals))
print(signals[["close","ma5","ma20","signal"]].tail(10))

buy_macd = (df["dif"]>df["dea"]) & (df["dif"].shift(1)<=df["dea"].shift(1))
buy_rsi = df["rsi_14"].notna() & (df["rsi_14"]<70)
combined_buy = df["macd_ready"] & buy_macd & buy_rsi
```



MACD交叉加RSI未高于70只是另一种候选条件。本文不计算回测、年化或交易成本，也不声称任何事件已经变成真实买卖。需要研究收益时，应单独定义信息可得时刻、下一可执行价格与费用。

## 6. 批量处理五只股票，不漏掉失败项

保持600519.SH、000858.SZ、601318.SH、000001.SZ、600036.SH，取200根前复权日线。batch的DataFrame模式实际按symbol返回字典，逐请求代码检查，而不是只遍历返回键后忽略缺项。




```python
symbols = ["600519.SH","000858.SZ","601318.SH","000001.SZ","600036.SH"]
with QuantDash(max_retries=0) as qd:
    dfs = qd.klines.batch(symbols,period="1d",count=200,adjust="forward",
                         to_dataframe=True,show_progress=True)
results = []
for symbol in symbols:
    frame = dfs.get(symbol)
    if frame is None or frame.empty:
        results.append({"symbol":symbol,"status":"missing"});continue
    try:
        one = clean_bars(frame)
        if len(one)<60:
            raise ValueError("少于60条，保留不足状态")
        one["ma5"] = one["close"].rolling(5,min_periods=5).mean()
        one["ma20"] = one["close"].rolling(20,min_periods=20).mean()
        one["rsi_14"] = calc_rsi(one["close"],14)
        latest = one.iloc[-1]
        results.append({"symbol":symbol,"status":"observed","trade_date":str(one.index[-1].date()),
                        "close":float(latest["close"]),"ma5>ma20":bool(latest["ma5"]>latest["ma20"]),
                        "rsi_14":round(float(latest["rsi_14"]),1)})
    except ValueError as exc:
        results.append({"symbol":symbol,"status":"invalid_or_insufficient","error_type":type(exc).__name__})
print(pd.DataFrame(results).to_string(index=False))
```



结果应带实际最后交易日，不把不同代码默认视为同期。批量失败、名称解析或市场权限变化都可能影响返回；客户端方法存在不证明当前账户已经获得全部资料。

## 7. 复权是研究记录的一部分

前复权、后复权与不复权会改变历史价格水平及指标，不能混在同一序列而不说明。这里显式使用forward，重跑时应保存查询截止、实际首尾和资料版本，尤其调整历史可能随公司行为或修订变化。

异常跳空可能与公司行为、停牌、缺数或数据问题有关，不能仅凭图形判定原因。后复权也不自动等于含所有现金分红、税费和再投资的账户总收益；若要比较真实收益，需另外建立资金与执行模型。

## 8. 小结

完整流程从读取和清洗开始，依次计算涨跌幅、MA、MACD、简单均值RSI、布林带和量比，再输出交叉事件及批量状态。pandas足以表达这些基础步骤，但公式写出来不等于策略有效；输入口径、预热和执行边界仍需逐项核查。

## 9. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
