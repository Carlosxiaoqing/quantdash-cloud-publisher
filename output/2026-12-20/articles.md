# QuantDash 2026-12-20 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-20_1300_A_csdn -->
#### CSDN

来源：Sheet2 第216行｜股票 API 报价保留几位小数？别让展示舍入改变你的价格比较

标题：股票API价格显示两位后，怎样保留排序与阈值的真实含义？

摘要：用三笔合成报价分离数值、显示和比较，说明Decimal解析边界以及不能从小数位猜tick。

正文：

**一句话回答：** 价格比较应使用收到的有效数值，展示层才按自定规则舍入；两位显示相同不表示两笔报价相等，更不证明市场报价刻度。

##### 1. 相同显示值可能来自不同价格

个人看板统一显示两位小数，页面会更整齐，但低价证券的一些细小变化可能被合并。若排序、告警或区间判断又从显示字符串读回数值，展示规则便悄悄改变了计算结果。

这里讨论的是应用如何处理字段，不是规定某市场必须保留几位。QuantDash快照的last_price提供价格数值，具体可报价刻度、结算和费用规则需另有依据；不能从一张看板的字符长度推断。

##### 2. 将原值、比较和显示分层

内部保留收到的数值及symbol、timestamp，比较条件明确使用哪一层。展示结果可以配原值详情或提示，告诉读者“屏幕显示相同，内部数值不同”，避免生成“两个价格完全一样”的错误解释。

| 层 | 示例职责 | 不该承担的职责 |
| --- | --- | --- |
| 接收 | 保留字段与观测时刻 | 自动猜交易刻度 |
| 规范化 | 校验有限正数与数值类型 | 把无效价补成零 |
| 比较 | 用原精度排序和阈值 | 使用格式化字符串 |
| 展示 | 自定小数位和舍入方式 | 反过来修改原值 |

十进制解析可以避免一些二进制浮点表示差异，但不能修复上游已经舍入或丢失的信息。需要精确保留响应小数时，应在JSON文本解码阶段选择Decimal；若已经拿到Python浮点，之后转Decimal只能保留该浮点的可见表示。

##### 3. 三笔合成报价验证两个出口

下面三笔都是人工数字，SYN_A与SYN_B显示为1.23，但在1.2343阈值两侧。代码同时保存原数值字符串、展示文本与比较布尔值，排序完全不读取display。

```python
import json
from decimal import Decimal, ROUND_HALF_UP
raw = r'{"data":[{"symbol":"SYN_A","last_price":1.2341},{"symbol":"SYN_B","last_price":1.2344},{"symbol":"SYN_C","last_price":1.2500}]}'
rows = json.loads(raw,parse_float=Decimal)["data"]  # 人工响应，不是行情。
def price(value):
    d = value if isinstance(value,Decimal) else Decimal(str(value))
    if not d.is_finite() or d<=0:
        raise ValueError("价格必须为有限正数")
    return d

def display(value):
    return format(price(value).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP),".2f")

def view(row,threshold):
    p = price(row["last_price"])
    return {"symbol":row["symbol"],"raw_decimal":str(p),"display":display(p),
            "above_threshold":p>threshold}
threshold = Decimal("1.2343")
result = [view(r,threshold) for r in sorted(rows,key=lambda x:price(x["last_price"]),reverse=True)]
a,b = rows[:2]
assert display(a["last_price"])==display(b["last_price"])=="1.23"
assert price(a["last_price"])!=price(b["last_price"])
assert not view(a,threshold)["above_threshold"] and view(b,threshold)["above_threshold"]
assert [x["symbol"] for x in result]==["SYN_C","SYN_B","SYN_A"]
print(result)
```

ROUND_HALF_UP只是一种应用显示规则，不是平台保证。换成其他舍入方式，也应只影响显示字段。若业务确实需要先按已核实tick规范化价格，应另建明确字段与依据，不能借两位格式化来隐式实现。

##### 4. 接入快照时看清SDK转换边界

QuantDash的quotes.get原始模式返回列表，每项有symbol、last_price、prev_close与毫秒timestamp。Key由QUANTDASH_API_KEY读取。这个例子只打印收到的数值，不给出当前行情或覆盖承诺。

```python
from decimal import Decimal
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    quotes = qd.quotes.get(symbols=["600519.SH","000001.SZ"])
for q in quotes:
    value = Decimal(str(q["last_price"]))
    print(q["symbol"],"received_value",str(value),"timestamp",q["timestamp"])
# str(float)仅转写收到的数值，不能恢复此前JSON浮点解析已经丢失的位数。
```

SDK普通JSON解析可能已将小数变成浮点，因此该段不能声称恢复了服务端全部十进制字符。如果应用需要审计响应的精确小数文本，应使用经过验证的REST读取与显式解码流程，并遵守权限和日志脱敏要求。

##### 5. 比较结论仍要带身份与时点

不同股票的价格差不能只按数字大小解释成贵贱，跨币种、不同复权和不同时点更需单独核查。本文仅适用于同一明确比较口径下的数值与显示分离，不代表估值、成交或收益判断。

缺数、非正数与非有限值应保留错误状态。为了排版把None写成0.00，会把“没有观测”变成真实零价，影响排序甚至触发告警。展示层可以写缺失标签，但不要为完整页面制造数值。

##### 6. FAQ

**Q：1. 两个价格显示都是1.23，可以直接判断相等吗？**

**A：** 不能。应比较保留的数值字段，显示舍入可能把不同值合并；说明文字也要与真实比较结果一致。

**Q：2. Decimal能恢复已经丢失的小数位吗？**

**A：** 不能。它能按十进制计算，但收到的浮点若已损失信息，后续转换无法还原此前字符。

**Q：3. 显示四位就证明市场最小变动是0.0001吗？**

**A：** 不证明。显示精度与交易规则是不同来源的合同，最小价格变动需要独立核实。

##### 7. 小结

先保留和校验数值，再计算条件，最后格式化展示。原值、显示与解释各有明确出口，舍入才不会悄悄改写你的价格规则。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-20_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第170行｜Python 量化入门：用 pandas 处理 A 股 K 线数据并计算技术指标

标题：pandas处理A股日K：清洗、六类指标与批量交叉事件

摘要：保留完整OHLCV探索、MA、MACD、RSI、布林带、量比和五股票批量流程，明确预热、复权与信号边界。

正文：

**一句话回答：** 用pandas处理日K，先核对代码、日期、复权和有效价格，再计算MA、MACD、RSI、布林带与量指标；信号事件不等于已经成交的策略收益。

##### 1. OHLCV是一份有口径的时间序列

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

##### 2. 获取500根日线，读取实际结构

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

##### 3. 探索与清洗先于指标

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

##### 4. 六类指标分别定义参数与预热

###### 4.1 收盘价格涨跌幅

pct_change默认行为可能受pandas版本影响，因此显式fill_method=None，不把缺值向前填平。输出乘100后单位为百分数，不能再混入以小数表示的其他涨跌列。




```python
df["change_pct"] = df["close"].pct_change(fill_method=None)*100
print(df[["close","change_pct"]].tail(10))
```



###### 4.2 MA5、MA10、MA20、MA60

rolling需要足够观测数，预热位置保留NaN。短均线上方只表示这个价格序列的算术关系，不自动证明趋势会继续或值得买入。




```python
for window in [5,10,20,60]:
    df[f"ma{window}"] = df["close"].rolling(window,min_periods=window).mean()
print(df[["close","ma5","ma10","ma20","ma60"]].tail(10))
```



###### 4.3 MACD的指数均值口径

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

###### 4.4 RSI采用简单滚动均值，明确零分母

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

###### 4.5 布林带的标准差约定

周期20，中轨均线，上下轨为均线加减两倍样本标准差，ddof=1显式写出。触及上轨、下轨或带宽收窄只是统计位置，不提供必然超买、超卖或变盘结论。




```python
period = 20
df["boll_mid"] = df["close"].rolling(period,min_periods=period).mean()
df["boll_std"] = df["close"].rolling(period,min_periods=period).std(ddof=1)
df["boll_upper"] = df["boll_mid"]+2*df["boll_std"]
df["boll_lower"] = df["boll_mid"]-2*df["boll_std"]
print(df[["close","boll_upper","boll_mid","boll_lower"]].tail(10))
```



###### 4.6 成交量均值与含当日量比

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

##### 5. 金叉死叉先保存为事件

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

##### 6. 批量处理五只股票，不漏掉失败项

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

##### 7. 复权是研究记录的一部分

前复权、后复权与不复权会改变历史价格水平及指标，不能混在同一序列而不说明。这里显式使用forward，重跑时应保存查询截止、实际首尾和资料版本，尤其调整历史可能随公司行为或修订变化。

异常跳空可能与公司行为、停牌、缺数或数据问题有关，不能仅凭图形判定原因。后复权也不自动等于含所有现金分红、税费和再投资的账户总收益；若要比较真实收益，需另外建立资金与执行模型。

##### 8. 小结

完整流程从读取和清洗开始，依次计算涨跌幅、MA、MACD、简单均值RSI、布林带和量比，再输出交叉事件及批量状态。pandas足以表达这些基础步骤，但公式写出来不等于策略有效；输入口径、预热和执行边界仍需逐项核查。

##### 9. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-20_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第216行｜股票 API 报价保留几位小数？别让展示舍入改变你的价格比较

标题：股票看板上两个价格都是1.23，为什么不能说它们相等？

摘要：从相同显示值的误读切入，解释数值比较、十进制解析和市场精度之间的边界。

正文：

**一句话回答：** 看板上两个“1.23”可能根本不相等；先保留收到的价格，再决定如何展示，别让显示文本成为计算输入。

##### 1. 页面读起来舒服，数字却可能被误读

把所有报价统一成两位小数，会隐藏部分差异。读者可能因此认为价格没变，脚本若同样把格式化文本转回数值，还可能错过阈值或改错排序。问题不是两位显示一定不对，而是它承担了不该承担的计算职责。

本文没有给任何市场制定报价位数。last_price是快照里的价格字段，页面留几位是你自己的展示选择；手续费、最小变动价位与可成交价格不能由这个选择推出。

##### 2. 一份价格至少有两种表达

一份用于计算的数值，一份给人阅读的文本，最好同时带上代码和观测时间。若显示相同而内部比较不同，应把差异解释清楚，不要在自然语言里断言“完全一样”。

| 你想回答的问题 | 应读取哪一份 |
| --- | --- |
| 哪笔数值更大 | 校验过的原数值 |
| 是否超过精确阈值 | 数值与同口径阈值 |
| 页面显示几位 | 应用格式化规则 |
| 是否符合市场tick | 独立核实的交易规则 |
| 能否证明同步行情 | 另核身份与时间戳 |

Decimal适合明确的十进制计算，但不代表能找回已经丢掉的小数位。若JSON文本尚未解析，可以指定parse_float；如果先经过浮点解析再转字符串，得到的只是收到的数值表示。

##### 3. 不用真实行情也能看见舍入的影响

下面故意给三笔人工报价，其中两笔在屏幕上都变成1.23，却处在阈值两侧。raw_decimal与display同时输出，above_threshold直接来自前者，所以说明文字不会被展示层误导。

```python
import json
from decimal import Decimal, ROUND_HALF_UP
raw = r'{"data":[{"symbol":"SYN_A","last_price":1.2341},{"symbol":"SYN_B","last_price":1.2344},{"symbol":"SYN_C","last_price":1.2500}]}'
rows = json.loads(raw,parse_float=Decimal)["data"]  # 人工响应，不是行情。
def price(value):
    d = value if isinstance(value,Decimal) else Decimal(str(value))
    if not d.is_finite() or d<=0:
        raise ValueError("价格必须为有限正数")
    return d

def display(value):
    return format(price(value).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP),".2f")

def view(row,threshold):
    p = price(row["last_price"])
    return {"symbol":row["symbol"],"raw_decimal":str(p),"display":display(p),
            "above_threshold":p>threshold}
threshold = Decimal("1.2343")
result = [view(r,threshold) for r in sorted(rows,key=lambda x:price(x["last_price"]),reverse=True)]
a,b = rows[:2]
assert display(a["last_price"])==display(b["last_price"])=="1.23"
assert price(a["last_price"])!=price(b["last_price"])
assert not view(a,threshold)["above_threshold"] and view(b,threshold)["above_threshold"]
assert [x["symbol"] for x in result]==["SYN_C","SYN_B","SYN_A"]
print(result)
```

这个样例并非市场精度测量。它只验证应用设计：排序用数值，展示可自行舍入，解释引用真实比较结果。若改动页面小数位，原有比较布尔值不应随之改变。

##### 4. 真实快照并不自动保留全部响应字符

QuantDash原始快照返回列表，里面有last_price、prev_close及timestamp。通过环境变量读取Key后，可以查看已收到的字段，但不能因为用了Decimal就声称恢复服务端曾经发送的所有小数。

```python
from decimal import Decimal
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    quotes = qd.quotes.get(symbols=["600519.SH","000001.SZ"])
for q in quotes:
    value = Decimal(str(q["last_price"]))
    print(q["symbol"],"received_value",str(value),"timestamp",q["timestamp"])
# str(float)仅转写收到的数值，不能恢复此前JSON浮点解析已经丢失的位数。
```

若目标是精确响应审计，需要在经过验证的REST路径中保留数值文本并显式解码，同时隐藏密钥。接口权限、数据覆盖和观测新鲜度仍要分别检查，方法存在并不是这些条件已经满足。

##### 5. 少显示几位，不等于可以少检查几项

空响应不能显示为0.00，非有限或负值也不应为了排版进入排行榜。跨币种、跨复权或非同一时点的价格，即便精度保留再多，也可能不适合直接比较。

本文仅支持说明数值与显示如何分离，不支持由此判断股票估值或可成交性。真正需要按tick规范化时，应另写有规则依据的处理层，保留处理前后的值，而不是让格式化悄悄修改资料。

##### 6. FAQ

**Q：1. 为什么显示没变化，阈值状态却变了？**

**A：** 可能是原值发生了小于显示精度的变化。应展示原值详情并说明阈值使用的精度，而不是强迫内部逻辑跟显示相同。

**Q：2. 用字符串比较价格会更精确吗？**

**A：** 普通字符串排序不是数值排序。应先按明确数值规则解析，再比较；显示字符串只负责阅读。

**Q：3. 保留更多小数位能证明数据更实时吗？**

**A：** 不能。精度与新鲜度属于不同维度，后者需要观测时间和市场状态等证据。

##### 7. 小结

先决定数值含义，再决定页面样式。让收到的价格、比较结论和显示文本分别可查，读者才不会把舍入后的表象当成全部事实。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-20_1500_A_csdn -->
#### CSDN

来源：Sheet2 第220行｜累计成交量算出来的增量是负数，该扔掉一条还是重置基线？

标题：累计成交量出现负增量：迟到、跨日和修订怎样分段？

摘要：通过合成序列区分时间回退、跨日重建和同日回落，只有已核实合同内的同段观测计算增量。

正文：

**一句话回答：** 累计量相减出现负数时，应先区分迟到、跨日与同日回落；只有口径已核实且处于同段的两笔观测，才计算增量，不能取绝对值修饰结果。

##### 1. 负数不止一种原因

轮询自选股时，将两次volume直接相减，看起来能得到“每分钟成交”。但旧响应晚到会让时间倒序，跨日可能归零，同日数值也可能修订。不同市场、账户或来源的字段未必都满足统一累计假设。

QuantDash快照有volume与毫秒timestamp，这只证明字段存在，不代表本例所需的累计口径、单位和重置规则已经得到保证。先核对合同，再讨论差分。

##### 2. 给每一段一个明确边界

至少按代码、市场时区交易日与观测时戳保存基线。同代码不同日期不能直接连成一个累计段；迟到记录不能覆盖较新的基线；同日回落应隔离，等待资料核查，而不是取绝对值变成正成交。

| 情况 | 本例动作 | 是否给增量 |
| --- | --- | --- |
| 首笔 | 建基线 | 否 |
| 同日且时间递增、量不降 | 正常同段比较 | 是 |
| 时间回退或重复 | 保留较新基线 | 否 |
| 新交易日 | 另建基线 | 否 |
| 同日量回落 | 隔离疑似修订段 | 否 |
| 口径未核实 | 不启用差分 | 否 |

这里的增量属于两次观测之间，不自动等于精确的一分钟成交。采样不均匀或中间请求失败时，应同时输出elapsed_ms，而不是给所有结果统一贴上分钟标签。

##### 3. 人工序列覆盖四类分叉

以下100、120等数量均为合成值，true开关只代表人工夹具的合同。旧响应不移动基线，跨日5建立新段，同日8回到4则进入隔离，后续6也不会被当成可信新增量。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
CN = ZoneInfo("Asia/Shanghai")
class VolumeSegment:
    def __init__(self,symbol,confirmed_cumulative=False):
        self.symbol,self.confirmed = symbol,confirmed_cumulative
        self.last = None
        self.quarantined = False
    def feed(self,row):
        if not self.confirmed:
            return {"status":"contract_unverified","delta":None}
        if row.get("symbol")!=self.symbol:
            raise ValueError("代码不一致")
        ts,v = row.get("timestamp"),row.get("volume")
        if type(ts) is not int or ts<=0 or type(v) is not int or v<0:
            raise ValueError("时间戳或量无效")
        day = datetime.fromtimestamp(ts/1000,CN).date().isoformat()
        current = {"timestamp":ts,"volume":v,"day":day}
        if self.last is None:
            self.last = current
            return {"status":"baseline","delta":None}
        previous = self.last
        if ts<=previous["timestamp"]:
            return {"status":"late_or_duplicate","delta":None}
        if day!=previous["day"]:
            self.last,self.quarantined = current,False
            return {"status":"new_day_baseline","delta":None}
        if self.quarantined:
            return {"status":"revision_quarantine","delta":None}
        if v<previous["volume"]:
            self.quarantined = True
            return {"status":"suspected_revision","delta":None,
                    "old_volume":previous["volume"],"new_volume":v}
        self.last = current
        return {"status":"same_segment","delta":v-previous["volume"],
                "elapsed_ms":ts-previous["timestamp"]}

def row(iso,volume):
    return {"symbol":"600519.SH","timestamp":int(datetime.fromisoformat(iso).timestamp()*1000),"volume":volume}
s = VolumeSegment("600519.SH",confirmed_cumulative=True) # 仅人工合同，不是官方保证。
seq = [row("2024-01-08T10:00:00+08:00",100),row("2024-01-08T10:01:00+08:00",120),
       row("2024-01-08T10:00:30+08:00",110),row("2024-01-09T09:31:00+08:00",5),
       row("2024-01-09T09:32:00+08:00",8),row("2024-01-09T09:33:00+08:00",4),
       row("2024-01-09T09:34:00+08:00",6)]
result = [s.feed(x) for x in seq]
assert [r["delta"] for r in result]==[None,20,None,None,3,None,None]
assert result[2]["status"]=="late_or_duplicate"
assert result[3]["status"]=="new_day_baseline"
assert result[5]["status"]=="suspected_revision" and result[6]["status"]=="revision_quarantine"
assert VolumeSegment("600519.SH").feed(seq[0])["status"]=="contract_unverified"
print(result)
```

隔离状态不会自动“修好”资料。需要保存回落的原记录、前后时间和处理依据；若人工确认了修订或新段，应显式建立新的状态实例并记录原因，不能悄悄重置后把后续曲线当成连续历史。

##### 4. 接口字段与本地假设分开

真实快照通过symbols小请求取得，Key由QUANTDASH_API_KEY读取。默认不开累计合同，即使接口成功返回，也只报告contract_unverified，不输出貌似精确的增量。

```python
from quantdash import QuantDash
state = VolumeSegment("600519.SH",confirmed_cumulative=False)
with QuantDash(max_retries=0) as qd:
    rows = qd.quotes.get(symbols=["600519.SH"])
for q in rows:
    print(state.feed(q))
# 真实应用先独立核对所用市场/账户的volume单位、是否累计及重置条件。
# 默认False有意不计算；不能只因字段叫volume就打开合同开关。
```

日期转换按示例沪深代码使用Asia/Shanghai，其他市场应采用各自核实的时区与会话分段，不能照搬。字段类型声明也不能替代数据质量检查；缺值、重复代码和异常时间戳都要单列。

##### 5. 不用数据修饰代替故障判断

负数可能来自迟到或资料修订，不能仅凭它断言平台故障、股票停牌或成交撤销。取绝对值会掩盖方向，把无法解释的回落变成额外成交，反而制造错误。

本文仅适用于已核实累计假设下的本地分段示例，不提供所有市场统一规则。相减之前还要核对数量单位、请求覆盖和观测时点，不能将人工样例当作服务保证。

##### 6. FAQ

**Q：1. 负增量直接设为零可以吗？**

**A：** 不能无标志处理。应保留迟到、跨日或疑似修订状态，否则零会被误读成确实没有成交。

**Q：2. 同日回落后用新数值继续算，是否足够？**

**A：** 未必。需要先解释修订与基线，示例选择隔离后续段，直到有依据显式重建。

**Q：3. 每60秒请求一次，就一定得到分钟量吗？**

**A：** 不一定。实际观测时差、失败和数据更新会影响区间，应保留时戳差与原累计值。

##### 7. 小结

先核口径，再按代码、日期与时间分段。只有同一可信段的观测才相减，其余状态如实保留，负数就不会被修饰成不存在的成交。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=volume&utm_source=csdn)

---

<!-- article:2026-12-20_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第206行｜一日只拉一次历史股票数据，如何证明你上月错过了哪几天的运行？

标题：每日历史行情任务漏了哪天：独立运行账本区分未跑与跑空

摘要：用两周人工日历与运行记录区分关机漏跑、空响应和配置休会，保留计划、执行和观测三类时间。

正文：

**一句话回答：** 日线文件不能证明任务哪天跑过；应独立记录计划日、执行时刻、请求窗口与实际返回日期，再用外部核实日历区分未跑、跑空和非交易日。

##### 1. 最终合并表看不见任务历史

每天拉一次历史数据，最后只保留一张合并CSV，可能掩盖关机漏跑、空响应与休市。一个月后发现缺日期，单看len或最后一行，很难知道应该补哪一次任务。

运行账本与行情表承担不同职责。前者说明应用是否发出过请求，后者说明得到了哪些观测；QuantDash日线不是这里的交易日历，也不能从空返回断定某只股票不可交易。

##### 2. 一个计划日不是一个必有价格的日期

计划日可以对应固定历史窗，实际执行可能晚到或失败，返回交易日又可能不同。至少保存这三类时间，不能给它们共用一个date字段。

| 字段 | 意义 |
| --- | --- |
| planned_day | 原本打算执行任务的日期 |
| executed_at | 真实执行时点 |
| request_window_ms | 查询资料的毫秒范围 |
| actual_trade_dates | 实际获得的日线日期 |
| classification | 结合执行记录与日历的结果 |

如果日历缺失，应标unknown；如果任务没跑，就没有可用的返回日期证据。不要把未跑当成空响应，也不要把计划中的自然日数量当成应有K线数量。

##### 3. 两周虚构记录覆盖一次关机和一次空响应

以下人工日历故意把1月8日设为休会，不对应真实市场安排。1月3日没有执行记录，1月4日执行成功但空返回，二者与配置休会日分开列出。

```python
from datetime import date,datetime,timedelta,time
from zoneinfo import ZoneInfo
CN = ZoneInfo("Asia/Shanghai")
def window(day):
    d = date.fromisoformat(day)
    start = datetime.combine(d,time.min,CN)
    end = datetime.combine(d+timedelta(days=1),time.min,CN)
    return [int(start.timestamp()*1000),int(end.timestamp()*1000)-1]

def reconcile(days,calendar,ledger):
    result = []
    for day in days:
        run = ledger.get(day)
        if day not in calendar: label = "calendar_unknown"
        elif not calendar[day]: label = "non_trading_day_config"
        elif run is None: label = "not_run"
        elif run["status"]=="failed": label = "query_failed"
        elif not run["actual_trade_dates"]: label = "ran_empty"
        else: label = "returned_observations"
        result.append({"planned_day":day,"classification":label,"executed":run is not None,
                       "request_window_ms":run["request_window_ms"] if run else None,
                       "actual_trade_dates":run["actual_trade_dates"] if run else None,
                       "executed_at":run["executed_at"] if run else None})
    return result

# 两周人工日历：周一至周五标开市，故意把1月8日设休会，不是真实市场日历。
days = [(date(2024,1,1)+timedelta(days=i)).isoformat() for i in range(14)]
calendar = {d:date.fromisoformat(d).weekday()<5 for d in days}
calendar["2024-01-08"] = False
ledger = {}
for day in days:
    if not calendar[day] or day=="2024-01-03":continue  # 模拟关机漏跑。
    ledger[day] = {"planned_day":day,"executed_at":day+"T16:30:00+08:00",
                   "request_window_ms":window(day),"status":"success",
                   "actual_trade_dates":[] if day=="2024-01-04" else [day]}
rows = reconcile(days,calendar,ledger)
by = {x["planned_day"]:x for x in rows}
assert by["2024-01-03"]["classification"]=="not_run" and not by["2024-01-03"]["executed"]
assert by["2024-01-04"]["classification"]=="ran_empty" and by["2024-01-04"]["executed"]
assert by["2024-01-08"]["classification"]=="non_trading_day_config"
assert len(rows)==14
print(rows)
```

非交易日配置和实际是否执行仍同时保留；若程序误在休会日运行，也不应该从账本抹去那次访问。分类不替代原始运行日志，真实错误类型与次数还应另存。

##### 4. 真实日线读取附上运行记录

QuantDash的klines.get接受明确起止毫秒、period和adjust。这个例子读取固定日期窗口，Key从QUANTDASH_API_KEY进入客户端；没有把count=5当成应有5个交易日。

```python
from quantdash import QuantDash
from datetime import timezone
planned_day = "2024-01-04"
start,end = window(planned_day)
record = {"planned_day":planned_day,"request_window_ms":[start,end],
          "executed_at":datetime.now(timezone.utc).isoformat(),"symbol":"600519.SH",
          "period":"1d","adjust":"none"}
try:
    with QuantDash(max_retries=0) as qd:
        frame = qd.klines.get("600519.SH",period="1d",adjust="none",count=5,
            start_time=start,end_time=end,to_dataframe=True)
    record.update(status="success",actual_trade_dates=sorted(set(frame["trade_date"].tolist())) if not frame.empty else [])
except Exception as exc:
    record.update(status="failed",actual_trade_dates=[],error_type=type(exc).__name__)
print(record)
# 将每次尝试作为新记录持久化；不要覆盖同日旧失败。只有成功查询才谈返回日期。
```

成功返回后再保存真实trade_date，空表保留空数组；失败保留错误类型而不是完整敏感正文。正式账本建议追加独立run_id、开始与结束时刻，查询结束前先写started，避免进程被杀后完全没有痕迹。

##### 5. 补查范围应由证据决定

未跑可以安排新的独立恢复任务；跑空应先核窗口、权限与数据条件；非交易日按外部日历说明。恢复记录应链接旧任务，但不覆盖旧事实，也不把后来补齐资料说成当时已经拥有。

本文仅支持运行可观测性，不提供官方交易日历或证券状态判断。多个交易日资料一并返回时，不能凭条数逆推出每天都执行成功，依旧需要独立账本。

##### 6. FAQ

**Q：1. 合并CSV行数够多，就说明任务没漏跑吗？**

**A：** 不能。一次请求可能覆盖多日，条数不能证明计划日的执行历史。

**Q：2. 跑空和没跑为什么要分开？**

**A：** 前者有真实请求与结果，后者没有这次访问证据，后续诊断和恢复路径不同。

**Q：3. 空日线能证明当天股票不可交易吗？**

**A：** 不能。还需日历、权限、停牌等独立证据，不能由一次空返回直接归因。

##### 7. 小结

把任务时间与价格日期拆开记录。没有执行、执行跑空和配置休会三种事实都可见，才知道历史缺口应从哪里核查，而不是凭合并表猜测。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-20_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第220行｜累计成交量算出来的增量是负数，该扔掉一条还是重置基线？

标题：累计成交量相减成了负数，为什么不该直接取绝对值？

摘要：从差分隐藏的前提出发，用离线序列区分迟到、跨日和疑似修订，并保留不确定状态。

正文：

**一句话回答：** 不要急着把负数变正；它可能说明你比较的两笔资料不属于同一个可以相减的累计段。

##### 1. “后一次减前一次”隐藏了多少前提

个人脚本看到volume就作差，常把输出叫作每分钟成交。这个名字隐含了累计口径、同代码、同交易日、按时间递增和固定观测间隔。任何一个前提不成立，数字就可能失去含义。

快照字段存在不代表这些前提都被保证。不同市场与账户的量单位、累计和重置行为需要独立核对；未验证时不应先计算，再用阈值把异常压掉。

##### 2. 回退时间与回退数量要分开看

旧响应晚到时，不能让它替换更新基线；新一天的量归零时，应另开一段；同日时间向前而量下降时，需要记录疑似修订。三者的处理不同，不能共用一条“负数设零”的规则。

| 观察 | 保留的解释状态 |
| --- | --- |
| 首次出现 | 尚无可比较基线 |
| 旧时戳到达 | 迟到或重复 |
| 交易日变化 | 新段开始 |
| 同日新时戳量下降 | 疑似修订，等待核查 |
| 同段单调增长 | 可以给该观测区间增量 |

两笔间隔不是固定一分钟时，增量也不能自动标成分钟量。把elapsed_ms一起保存，比统一给结果起一个漂亮名字更有用。

##### 3. 一段人工序列说明为什么不取绝对值

下面按示意沪深时区分段，所有数量都由人工构造。首次100到120可相减；迟到110被保留为状态；次日5不与120比较；8回落到4后进入隔离，随后6仍不输出增量。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
CN = ZoneInfo("Asia/Shanghai")
class VolumeSegment:
    def __init__(self,symbol,confirmed_cumulative=False):
        self.symbol,self.confirmed = symbol,confirmed_cumulative
        self.last = None
        self.quarantined = False
    def feed(self,row):
        if not self.confirmed:
            return {"status":"contract_unverified","delta":None}
        if row.get("symbol")!=self.symbol:
            raise ValueError("代码不一致")
        ts,v = row.get("timestamp"),row.get("volume")
        if type(ts) is not int or ts<=0 or type(v) is not int or v<0:
            raise ValueError("时间戳或量无效")
        day = datetime.fromtimestamp(ts/1000,CN).date().isoformat()
        current = {"timestamp":ts,"volume":v,"day":day}
        if self.last is None:
            self.last = current
            return {"status":"baseline","delta":None}
        previous = self.last
        if ts<=previous["timestamp"]:
            return {"status":"late_or_duplicate","delta":None}
        if day!=previous["day"]:
            self.last,self.quarantined = current,False
            return {"status":"new_day_baseline","delta":None}
        if self.quarantined:
            return {"status":"revision_quarantine","delta":None}
        if v<previous["volume"]:
            self.quarantined = True
            return {"status":"suspected_revision","delta":None,
                    "old_volume":previous["volume"],"new_volume":v}
        self.last = current
        return {"status":"same_segment","delta":v-previous["volume"],
                "elapsed_ms":ts-previous["timestamp"]}

def row(iso,volume):
    return {"symbol":"600519.SH","timestamp":int(datetime.fromisoformat(iso).timestamp()*1000),"volume":volume}
s = VolumeSegment("600519.SH",confirmed_cumulative=True) # 仅人工合同，不是官方保证。
seq = [row("2024-01-08T10:00:00+08:00",100),row("2024-01-08T10:01:00+08:00",120),
       row("2024-01-08T10:00:30+08:00",110),row("2024-01-09T09:31:00+08:00",5),
       row("2024-01-09T09:32:00+08:00",8),row("2024-01-09T09:33:00+08:00",4),
       row("2024-01-09T09:34:00+08:00",6)]
result = [s.feed(x) for x in seq]
assert [r["delta"] for r in result]==[None,20,None,None,3,None,None]
assert result[2]["status"]=="late_or_duplicate"
assert result[3]["status"]=="new_day_baseline"
assert result[5]["status"]=="suspected_revision" and result[6]["status"]=="revision_quarantine"
assert VolumeSegment("600519.SH").feed(seq[0])["status"]=="contract_unverified"
print(result)
```

隔离不是判定平台出错。它只是承认当前证据不足以把新一段继续解释为同一累计序列。核查后可以显式建立新段，但应保留原因和旧记录，不能悄悄改基线抹掉异常。

##### 4. 真实取数也不默认开启假设

QuantDash的原始快照列表提供volume和timestamp，示例仍把confirmed_cumulative保留为False。调用成功与累计合同成立是两回事，不能只凭字段名打开开关。

```python
from quantdash import QuantDash
state = VolumeSegment("600519.SH",confirmed_cumulative=False)
with QuantDash(max_retries=0) as qd:
    rows = qd.quotes.get(symbols=["600519.SH"])
for q in rows:
    print(state.feed(q))
# 真实应用先独立核对所用市场/账户的volume单位、是否累计及重置条件。
# 默认False有意不计算；不能只因字段叫volume就打开合同开关。
```

真实流程还要检查代码匹配、类型、空值和时区。本文使用Asia/Shanghai只对应示例场景，港美市场分段规则必须另核，不应复制同一自然日逻辑后声称全市场通用。

##### 5. 保留异常，比得到连续曲线更重要

取绝对值会把回落变成正成交，设零则会把未知变成“没有成交”。二者都可能让后续量比或异动规则得到错误解释。记录状态和观测值，才能分辨迟到、休市边界和修订等原因。

这个本地例子不代表官方统一累计规则，也不能由负差推断停牌或故障。它解决的是“证据不足时不要继续造一个量”，不是自动解释所有市场事件。

##### 6. FAQ

**Q：1. 旧响应更晚收到，为什么不算最新？**

**A：** 接收时刻与行情观测时戳不同。计算应按观测顺序检查，不能让晚收到的旧资料覆盖更新基线。

**Q：2. 跨日归零是错误吗？**

**A：** 在已核实的日累计合同下可能是新段开始，但不能把这一假设推广到所有市场和账户。

**Q：3. 隔离后什么时候继续算？**

**A：** 先核查口径与回落原因，再显式重建段并保留记录，不通过静默重置假装连续。

##### 7. 小结

负数首先是边界问题，不是需要美化的显示问题。把时间、日期、代码和累计合同放回计算里，能算的段才算，不能解释的段就保留状态。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=volume&utm_source=zhihu)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-20_1300_B_csdn -->
#### CSDN

来源：Sheet2 第217行｜调试股票 API 时，为什么别把 API Key 放进 URL 或分享日志？

标题：股票API调试日志怎样脱敏：URL、认证头与异常统一出口

摘要：用人工假Key同时检查URL、头和异常，保留状态与参数线索，不把凭证放入分享资料。

正文：

**一句话回答：** Key应由环境进入认证头，不进URL；日志、异常与截图分享都走同一脱敏出口，同时保留状态、参数范围和耗时帮助排查。

##### 1. 调试资料不该成为另一份凭证

把请求URL和错误全文发给别人，可能同时发出了可复用Key。URL可能进入浏览器历史、代理日志和截图；即便某请求返回403，也不能推断Key失效到可以公开。诊断需要的是何时、请求什么、哪种错误，不是认证值本身。

QuantDash客户端会构造x-api-key头。HTTP头名称大小写不影响这个含义，但认证头仍是敏感资料，不能因为没有放在URL里就任意打印。隐藏Key是应用自己的责任，不代表SDK会自动清洗所有日志。

##### 2. 先定义允许记录什么

建议保留GET等方法、代码清单、日线周期/窗口、状态码、耗时与响应字段名。401、403、429分别留下原始状态，不通过删除错误信息来“脱敏”。请求头只保留必要名称，未知参数默认不进入分享记录。

| 出口 | 处理方式 | 仍保留的排错线索 |
| --- | --- | --- |
| URL | 只允许公开查询键，去认证和fragment | 端点与股票代码 |
| 请求头 | 敏感值替换，其他值也可省略 | 使用了哪些头 |
| 异常文本 | 已知密钥及常见认证片段替换 | 类别与错误状态 |
| 截图 | 只展示清洗后的诊断页 | 状态、耗时、字段 |

截图没有自动识别秘密的保证。应先输出清洗后的内容，再截图；已有包含真实值的图片不能只靠改日志文件来修复，分享前需要另行确认敏感区域不再可见。

##### 3. URL、头和异常使用一个出口

下面把人工假Key同时放入三个位置，验证清洗后均没有原值及其URL编码。示例还保留403、123毫秒和标的字段，说明脱敏不需要删掉所有有用证据。

```python
import re
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode,quote,quote_plus
SENSITIVE = {"x-api-key","api_key","apikey","authorization","token","cookie"}
PUBLIC_PARAMS = {"symbol","symbols","period","count","adjust","start_time","end_time"}

def clean_text(text,secrets):
    out = str(text)
    for secret in secrets:
        if secret:
            for form in {secret,quote(secret,safe=""),quote_plus(secret)}:
                out = out.replace(form,"[REDACTED]")
    return re.sub(r"(?i)((?:x-api-key|api[_-]?key|authorization|token)\s*[:=]\s*)[^\s,;&]+",
                  r"\1[REDACTED]",out)

def safe_url(url,secrets):
    u = urlsplit(url)
    params = [(k,clean_text(v,secrets)) for k,v in parse_qsl(u.query,keep_blank_values=True)
              if k in PUBLIC_PARAMS]
    # 不保留用户名密码、fragment或未知查询字段。
    host = u.hostname or ""
    return clean_text(urlunsplit((u.scheme,host,u.path,urlencode(params),"")),secrets)

def safe_headers(headers):
    return {k:("[REDACTED]" if k.lower() in SENSITIVE else "[VALUE_OMITTED]")
            for k in headers}

def diagnostic(url,headers,error,status,elapsed_ms,secrets):
    return {"method":"GET","url":safe_url(url,secrets),"headers":safe_headers(headers),
            "error":clean_text(error,secrets),"http_status":status,"elapsed_ms":elapsed_ms,
            "response_fields":["symbol","last_price","timestamp"]}

# 假Key只用于离线脱敏夹具，不是可用凭证。
fake = "DEMO_NOT_A_KEY/a+b"
url = "https://api.quantdash.net/v1/quotes?symbols=600519.SH&api_key="+quote(fake,safe="")
headers = {"X-API-Key":fake,"Accept":"application/json"}
error = "request rejected; x-api-key="+fake
record = diagnostic(url,headers,error,403,123,[fake])
import json
serialized = json.dumps(record,ensure_ascii=False)
assert all(form not in serialized for form in [fake,quote(fake,safe=""),quote_plus(fake)])
assert record["http_status"]==403 and record["elapsed_ms"]==123
assert "600519.SH" in record["url"] and "api_key" not in record["url"]
assert record["headers"]["X-API-Key"]=="[REDACTED]"
print(record)
```

这个函数不是万能秘密扫描器。它依赖允许字段、已知敏感值和有限格式，不能保证识别任意文件、Cookie或嵌套对象。正式项目应更偏向结构化日志，不要先拼接整个请求对象再期待正则全部修好。

##### 4. 认证与排错分别传递

真实调用只从QUANTDASH_API_KEY读取Key，并交给SDK构建认证头。不在参数里加api_key，不将完整客户端对象、环境或异常响应全文输出到聊天。

```python
import os
from quantdash import QuantDash
key = os.environ.get("QUANTDASH_API_KEY")
if not key:
    raise ValueError("QUANTDASH_API_KEY未设置")
# SDK构建x-api-key认证头，Key不放进查询参数；不要打印key或客户端认证属性。
with QuantDash(api_key=key,max_retries=0) as qd:
    rows = qd.quotes.get(symbols=["600519.SH"])
    print({"rows":len(rows),"fields":sorted(rows[0]) if rows else []})
```

max_retries=0让这个示例只尝试一次，便于区分本次失败；实际重试策略需另行设计。账户权限和覆盖未在这里验证，成功读取字段名也不代表全服务可用。

##### 5. 真实凭证曾经泄露时如何处理

脱敏只能保护后续输出，不能收回已经传播的凭证。应按账号的既有流程处理泄露值及留存记录，不能因为消息已删除就继续假定旧Key安全。本例不读取或展示任何真实密钥，也不执行密钥更换操作。

本文仅适用于个人项目的诊断卫生，不是官方自动脱敏服务。分享资料时还需检查账号标识、真实行情及数据使用条件，不能只看Key是否消失。

##### 6. FAQ

**Q：1. 放在请求头里，就可以完整打印请求了吗？**

**A：** 不可以。头部认证同样敏感，调试应记录名称和脱敏值，避免整对象日志。

**Q：2. 403证明Key不能用，可以公开吗？**

**A：** 不证明。它可能只反映某个资源没有权限，凭证本身仍可能对其他请求有效。

**Q：3. 日志脱敏后，之前的截图也自动安全吗？**

**A：** 不会。截图是独立副本，必须逐份确认，最好只截清洗后的诊断内容。

##### 7. 小结

认证值只进受控调用路径，诊断资料只出白名单出口。保留状态与请求范围，删除秘密值，才能既排查问题又避免把调试材料变成凭证副本。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-20_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第203行｜用其他平台看行情时，怎样给 QuantDash 保留能定位的请求编号？

标题：行情请求怎样留可定位编号：逻辑任务、尝试与重试账本

摘要：以一次429后成功和一次403停止的人工记录，区分访问次数与业务结果，避免编号和凭证混淆。

正文：

**一句话回答：** 请求编号应由本地把逻辑任务与每次尝试分别关联；同一任务成功或停止只产生一条业务结果，重试日志保留各次状态与等待。

##### 1. 一张截图难以说明是哪次尝试

个人脚本失败后，若只留“取不到”，往往无法知道是哪只股票、哪个窗口、是否已经重试或最后有没有成功。相反，把服务器完整错误和请求头发出去，又可能泄露Key。需要的是结构化关联，不是更多未经清洗的文本。

logical_request_id表示一件业务读取，attempt_id表示一次实际尝试。它们都是应用生成，不是QuantDash承诺会返回的Header，也不能拿本地编号冒充供应商工单号。

##### 2. 访问记录与业务结果分开

| 记录 | 一条对应什么 | 核查用途 |
| --- | --- | --- |
| 访问 | 一次尝试 | 状态、耗时、范围与返回行数 |
| 业务结果 | 一个逻辑任务结束 | 成功、拒绝、延期或未完成 |
| 等待 | 明确的重试要求 | 是否尊重毫秒提示与自身预算 |

记录可以包含安全股票代码与窗口，但不含认证头、Key或完整异常正文。若日线任务还需period、adjust、start/end，应一起登记，使编号能定位到实际数据口径。

##### 3. 429后成功与403停止的合成例子

下面第一个任务先429再200，第二个403立即停止，共3条访问记录、2条业务结果，其中成功完成只有1条。假响应不含真实行情，wait_ms只收集等待值，不执行真实休眠。


```python
from uuid import uuid4
from time import monotonic

def logical_read(symbols,fetch,wait_ms,max_attempts=2,max_wait_ms=30000):
    logical_id = str(uuid4())
    accesses = []
    waited = 0
    outcome = "not_started"
    for index in range(max_attempts):
        attempt_id = str(uuid4())
        started = monotonic()
        try:
            response = fetch(symbols)
        except Exception as exc:
            accesses.append({"logical_request_id":logical_id,"attempt_id":attempt_id,
                             "symbols":list(symbols),"status":"transport_error",
                             "error_type":type(exc).__name__,"elapsed_ms":(monotonic()-started)*1000})
            outcome = "transport_error";break
        status = response["http_status"]
        data = response.get("data",[])
        accesses.append({"logical_request_id":logical_id,"attempt_id":attempt_id,
                         "symbols":list(symbols),"status":status,
                         "rows":len(data) if isinstance(data,list) else None,
                         "elapsed_ms":(monotonic()-started)*1000})
        if status==200:
            outcome = "completed";break
        if status!=429:
            outcome = "permission_denied" if status==403 else "http_failed";break
        delay = response.get("retry_after_ms")
        if type(delay) is not int or delay<0 or waited+delay>max_wait_ms:
            outcome = "deferred_retry_hint_or_budget";break
        if index+1>=max_attempts:
            outcome = "attempt_limit";break
        wait_ms(delay);waited += delay  # 不将服务要求的等待偷偷缩短。
    business = {"logical_request_id":logical_id,"symbols":list(symbols),
                "outcome":outcome,"attempts":len(accesses),"waited_ms":waited}
    return accesses,business

def sequence(rows):
    it = iter(rows)
    return lambda symbols:next(it)
waits = []
a,one = logical_read(["600519.SH"],sequence([
    {"http_status":429,"retry_after_ms":1500},
    {"http_status":200,"data":[{"symbol":"600519.SH","synthetic":True}]}]),waits.append)
b,two = logical_read(["00700.HK"],sequence([{"http_status":403}]),waits.append)
assert len(a+b)==3 and len([one,two])==2 and waits==[1500]
assert one["outcome"]=="completed" and two["outcome"]=="permission_denied"
assert len({x["attempt_id"] for x in a+b})==3
assert len({x["logical_request_id"] for x in a})==1
print({"accesses":a+b,"business_results":[one,two]})
```

retry_after_ms在这里来自结构化响应，并不是随意猜一个秒数。若提示缺失、无效或超过项目可等待预算，示例延期而不是缩短等待后继续。403不自动重试、换Key或扩到其他市场。

##### 4. REST调用可以适配同一记录合同

已核实的客户端使用x-api-key与股票端点；下面用httpx构造一次GET，显式把可能的毫秒等待提示交给本地控制器。它不依赖SDK内部重试，因此不会把多次网络尝试藏在一个attempt_id里。


```python
import os,time,httpx
key = os.environ.get("QUANTDASH_API_KEY")
if not key: raise ValueError("Key未设置，不打印环境")
def fetch(symbols):
    response = httpx.get("https://api.quantdash.net/v1/quotes",
        params={"symbols":",".join(symbols)},headers={"X-API-Key":key},timeout=5)
    body = response.json()
    return {"http_status":response.status_code,"data":body.get("data",[]),
            "retry_after_ms":body.get("retry_after_ms")}
# 自定义单次传输没有SDK内部重试；不记录请求头或服务器完整正文。
# accesses,business = logical_read(["600519.SH"],fetch,lambda ms:time.sleep(ms/1000))
```

真实返回的data和字段仍需另做身份、缺项及质量检查。200只表示传输层结果，不能直接解释为全部价格完整；这个日志包装不负责验证行情本身，也没有报告当前账户覆盖。

##### 5. 什么信息适合给自己或支持方

可分享本地编号、发生时刻、端点类型、代码范围、状态与耗时，再附脱敏的字段清单。不要为了“编号一致”给Key算公开摘要，也不把所有响应体塞进日志。排查跨平台问题时，先说明本地编号的含义，避免对方误认为它是官方请求头。

本文仅支持个人应用可观测性，不提供官方请求追踪服务。成功后的访问记录仍保留，失败任务也有业务结果，才能区分一度失败后恢复与从未成功。

##### 6. FAQ

**Q：1. 重试成功后，还要保留429那条吗？**

**A：** 要。它说明访问次数与等待过程，不能只留最终200而丢失资源消耗和故障历史。

**Q：2. 超过可等待预算，可以把提示时间截短吗？**

**A：** 不应为了继续请求而缩短服务要求。可以延期或停止，并明确没有完成剩余尝试。

**Q：3. logical_request_id能在官方响应里找到吗？**

**A：** 本例编号完全本地生成，不声称官方会回传或支持按它查询。

##### 7. 小结

一个任务一个结果，每次尝试各有编号。把等待、状态和安全参数串起来，调试才能还原过程，而不是只剩一张无法定位的截图。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-20_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第217行｜调试股票 API 时，为什么别把 API Key 放进 URL 或分享日志？

标题：把股票API报错发给别人之前，哪些信息必须先隐藏？

摘要：从截图和异常可能泄露Key的问题出发，展示统一清洗出口及其不能覆盖的边界。

正文：

**一句话回答：** 可以分享“哪里失败了”，不该连同“用什么秘密访问”一起分享；认证头、URL与异常都必须先清洗。

##### 1. 一张报错截图也可能带走Key

个人脚本调试时，很容易把完整URL、请求头或堆栈贴进聊天。只要里面有可复用的Key，接收者看到的就不只是排错线索。请求失败也不能说明凭证已经没有价值，尤其403可能只针对某种资源权限。

QuantDash使用认证头传Key，客户端可以从QUANTDASH_API_KEY读取。头部认证比把Key写在URL里更适合这个合同，但头本身依然需要隐藏，不能直接截图整个请求。

##### 2. 分享前先决定别人真正需要什么

股票代码、周期、窗口、耗时与错误状态通常足以开始定位；认证值、Cookie和整份环境则不应进入分享包。清洗的目标是留下有效线索，不是把所有错误都改成“失败”。

| 应保留 | 应排除 |
| --- | --- |
| 方法和端点 | URL中的认证参数 |
| 非敏感标的与窗口 | 真实Key和Cookie |
| 401/403/429等状态 | 请求头完整认证值 |
| 耗时和字段名 | 未审核的环境转储 |

截图最好来自已经清洗的诊断页。给文字日志加了过滤器，不会改变已有图片、剪贴板或别人保存的副本；这些出口需要分别确认。

##### 3. 三处故意放同一假Key，再走统一清洗

以下是离线演示。假值不是凭证，目的在于检查URL编码、头部和错误字符串是否都被处理。清洗后仍能看见请求代码、403与耗时，便于继续讨论问题。

```python
import re
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode,quote,quote_plus
SENSITIVE = {"x-api-key","api_key","apikey","authorization","token","cookie"}
PUBLIC_PARAMS = {"symbol","symbols","period","count","adjust","start_time","end_time"}

def clean_text(text,secrets):
    out = str(text)
    for secret in secrets:
        if secret:
            for form in {secret,quote(secret,safe=""),quote_plus(secret)}:
                out = out.replace(form,"[REDACTED]")
    return re.sub(r"(?i)((?:x-api-key|api[_-]?key|authorization|token)\s*[:=]\s*)[^\s,;&]+",
                  r"\1[REDACTED]",out)

def safe_url(url,secrets):
    u = urlsplit(url)
    params = [(k,clean_text(v,secrets)) for k,v in parse_qsl(u.query,keep_blank_values=True)
              if k in PUBLIC_PARAMS]
    # 不保留用户名密码、fragment或未知查询字段。
    host = u.hostname or ""
    return clean_text(urlunsplit((u.scheme,host,u.path,urlencode(params),"")),secrets)

def safe_headers(headers):
    return {k:("[REDACTED]" if k.lower() in SENSITIVE else "[VALUE_OMITTED]")
            for k in headers}

def diagnostic(url,headers,error,status,elapsed_ms,secrets):
    return {"method":"GET","url":safe_url(url,secrets),"headers":safe_headers(headers),
            "error":clean_text(error,secrets),"http_status":status,"elapsed_ms":elapsed_ms,
            "response_fields":["symbol","last_price","timestamp"]}

# 假Key只用于离线脱敏夹具，不是可用凭证。
fake = "DEMO_NOT_A_KEY/a+b"
url = "https://api.quantdash.net/v1/quotes?symbols=600519.SH&api_key="+quote(fake,safe="")
headers = {"X-API-Key":fake,"Accept":"application/json"}
error = "request rejected; x-api-key="+fake
record = diagnostic(url,headers,error,403,123,[fake])
import json
serialized = json.dumps(record,ensure_ascii=False)
assert all(form not in serialized for form in [fake,quote(fake,safe=""),quote_plus(fake)])
assert record["http_status"]==403 and record["elapsed_ms"]==123
assert "600519.SH" in record["url"] and "api_key" not in record["url"]
assert record["headers"]["X-API-Key"]=="[REDACTED]"
print(record)
```

白名单有助于减少未知字段泄露，已知密钥替换则处理示例中的异常文本。它不代表任何格式的秘密都会被自动识别；尤其嵌套对象、任意附件与截图内容并未由这个函数完整扫描。

##### 4. 真实调用只把Key交给客户端

下面的调用不会输出Key，只输出返回条数和字段名。max_retries=0用于让这个示例的失败尝试清楚可见，不构成生产重试建议。

```python
import os
from quantdash import QuantDash
key = os.environ.get("QUANTDASH_API_KEY")
if not key:
    raise ValueError("QUANTDASH_API_KEY未设置")
# SDK构建x-api-key认证头，Key不放进查询参数；不要打印key或客户端认证属性。
with QuantDash(api_key=key,max_retries=0) as qd:
    rows = qd.quotes.get(symbols=["600519.SH"])
    print({"rows":len(rows),"fields":sorted(rows[0]) if rows else []})
```

真实使用仍受账户授权、覆盖和服务状态影响。排错时应区分认证失败、资源拒绝和限流，不要让通用“网络错误”把所有状态吞掉，也不要把敏感服务器正文原样发出去。

##### 5. 脱敏是后续保护，不是历史删除证明

如果真实值已经传播，后续日志清洗不能让旧副本失效。应按账号既有流程处理泄露凭证，别把“删了消息”当作风险已经消失。本文没有读取、测试或轮换任何真实Key。

这个方案仅支持自建诊断出口，不是官方提供的自动日志卫生服务。分享前还要考虑账号标识与行情许可，隐藏Key并不自动允许分发其他资料。

##### 6. FAQ

**Q：1. 不放URL里，还要检查异常文本吗？**

**A：** 要。底层库、应用拼接或手写报错仍可能回显敏感值，所有外发出口都应经过同一规则。

**Q：2. 把Key打码一半够不够？**

**A：** 对一般诊断没有必要保留部分值。直接替换完整认证内容更清楚，也避免暴露可关联的凭证片段。

**Q：3. 示例断言通过就能保证分享包没有秘密吗？**

**A：** 不能。它只覆盖人工夹具的已知格式，真实附件和其他字段仍要按白名单与人工审查处理。

##### 7. 小结

把认证和诊断分开传递。让别人能看到状态、窗口与字段，看到秘密的机会则尽量不存在，排错才不会制造新的凭证副本。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-20_1500_B_csdn -->
#### CSDN

来源：Sheet2 第221行｜换电脑以后同一个行情脚本怎么自证走的是正确的配置？

标题：换电脑后怎样核对行情脚本的版本、目标与公开配置？

摘要：通过固定SDK与公开配置白名单比较新旧环境，再按代码元数据核对样本身份，不打印Key。

正文：

**一句话回答：** 换电脑后应在取数前核对实际SDK版本、目标主机、市场和公开参数摘要，再核验一只明确标的；“能返回数据”不证明配置和旧环境一致。

##### 1. 成功响应也可能来自错误配置

从Windows移到Mac或另一个Python环境，脚本可能用了不同包版本、兼容环境变量或旧清单。此时一个成功响应很容易让人忽略目标市场已经改变。研究结果不一致，未必是计算公式问题，可能从输入配置就不同。

本文固定quantdash 0.1.0用于说明可复现的客户端合同，不声称这是最新SDK，也未验证具体桌面操作系统。配置核对与真实账户权限是两项不同检查。

##### 2. 公开配置与秘密配置分开

版本、目标api.quantdash.net、代码、周期与复权可以形成公开报告；Key只在进程环境中读取，不写进JSON，也不对它算摘要后公开。配置指纹只能对明确白名单取值计算，不能直接哈希整个环境。

| 检查 | 为什么取数前做 |
| --- | --- |
| 实际安装版本 | 防止在另一解释器环境导入不同包 |
| 明确base_url | 防止隐含环境回退改变目标 |
| symbols与markets | 防止代码清单跨到意外市场 |
| period与adjust | 防止同名结果口径改变 |
| 公开指纹 | 便于旧新环境比较非敏感参数 |

字段缺失时不自动默认，尤其版本和目标不能靠“应该差不多”通过。显示报告时保留读取了哪些参数，比打印Key来证明认证更有意义。

##### 3. 两份假配置与错误分支

下面的配置和版本输入都是离线夹具。清单顺序不同但集合相同，指纹保持一致；代码被移除，指纹变化；版本缺失或不匹配会拒绝；CN目标中混入US代码也不继续。

```python
import hashlib,json,re
from copy import deepcopy
TARGET = "https://api.quantdash.net"
REGIONS = {"SH":"CN","SZ":"CN","HK":"HK","US":"US"}
REQUIRED = {"sdk_version","base_url","symbols","markets","period","adjust"}

def public_config(cfg,actual_version):
    if set(cfg)!=REQUIRED:
        raise ValueError("配置字段缺失或存在未允许字段")
    if cfg["sdk_version"]!="0.1.0" or actual_version!=cfg["sdk_version"]:
        raise ValueError("SDK版本不匹配")
    if cfg["base_url"]!=TARGET or cfg["period"]!="1d" or cfg["adjust"] not in {"none","forward","backward"}:
        raise ValueError("目标或参数不匹配")
    raw_symbols, raw_markets = cfg["symbols"], cfg["markets"]
    if not isinstance(raw_symbols,list) or not raw_symbols or any(
        not isinstance(s,str) or not re.fullmatch(r"[A-Z0-9]+\.(SH|SZ|HK|US)",s) for s in raw_symbols
    ):
        raise ValueError("代码清单无效")
    if not isinstance(raw_markets,list) or not raw_markets or any(
        not isinstance(m,str) or m not in {"CN","HK","US"} for m in raw_markets
    ):
        raise ValueError("市场清单无效")
    symbols, markets = sorted(set(raw_symbols)), set(raw_markets)
    if any(REGIONS.get(s.rsplit(".",1)[1]) not in markets for s in symbols):
        raise ValueError("代码与目标市场不符")
    return {**cfg,"symbols":symbols,"markets":sorted(markets)}

def report(cfg,actual_version):
    public = public_config(cfg,actual_version)
    fingerprint = hashlib.sha256(json.dumps(public,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {"sdk_version":actual_version,"target_host":"api.quantdash.net",
            "config":public,"config_sha256":fingerprint}
expected = {"sdk_version":"0.1.0","base_url":TARGET,"symbols":["600519.SH","000001.SZ"],
            "markets":["CN"],"period":"1d","adjust":"none"}
old = report(expected,"0.1.0")
new_config = deepcopy(expected);new_config["symbols"] = ["000001.SZ","600519.SH"]
assert report(new_config,"0.1.0")["config_sha256"]==old["config_sha256"]
changed = deepcopy(expected);changed["symbols"]=["600519.SH"]
assert report(changed,"0.1.0")["config_sha256"]!=old["config_sha256"]
for bad,version in [(expected,"0.2.0"),({k:v for k,v in expected.items() if k!="sdk_version"},"0.1.0")]:
    try: report(bad,version);raise AssertionError("本应拒绝")
    except ValueError: pass
wrong = deepcopy(expected);wrong["symbols"]=["AAPL.US"]
try: report(wrong,"0.1.0");raise AssertionError("市场不符本应拒绝")
except ValueError: pass
print(old)
```

SHA-256在这里仅作公开配置的内容标识，不是数据正确性证明，更不用于公开认证材料。相同指纹只说明列入白名单的值相同，操作系统、依赖、时区数据库和输入行情版本仍可能不同。

##### 4. 用实际包元数据和标的资料补齐报告

真实调用用importlib.metadata读取安装版本，并显式传Key和base_url，避免兼容环境回退。instruments.get按单代码返回字典，空响应或名称/交易所缺项时停下，不由代码后缀补出身份。

```python
import os
from importlib.metadata import version
from quantdash import QuantDash
# expected为上一段公开配置；也可从自己已审核的本地JSON读取。
actual = version("quantdash")
configuration = report(expected,actual)  # 在创建客户端前先拒绝版本或目标差异。
key = os.environ.get("QUANTDASH_API_KEY")
if not key:
    raise ValueError("未设置QUANTDASH_API_KEY，不打印环境")
with QuantDash(api_key=key,base_url=expected["base_url"],max_retries=0) as qd:
    if qd.base_url!=TARGET:
        raise ValueError("客户端实际目标不符")
    instrument = qd.instruments.get("600519.SH")
    if instrument.get("symbol")!="600519.SH" or not instrument.get("name") or not instrument.get("exchange"):
        raise ValueError("标的资料核验未完成")
print({"environment":configuration,"instrument":{k:instrument[k] for k in ["symbol","name","exchange"]}})
# 不记录Key的值、前缀、长度或摘要；配置摘要只包含REQUIRED白名单字段。
```

名称与交易所验证只针对该条返回，不证明全部市场覆盖，也不是同一发行人跨市场映射。真实运行前仍需核查Key权限、账户和当前数据条件，文章没有打印任何真实认证值。

##### 5. 复现报告能说明什么

可以先比较公开配置，再比较输入数据哈希与实际窗口，最后比较算法和依赖版本。不要反过来看到结果不同就改指标参数，那会把环境差异隐藏成策略变化。

本文仅支持客户端配置和样本身份核对，不代表Windows或Mac兼容测试已经完成。版本固定也不等于永久可用，升级时应显式记录新版本与验证结果，而不是悄悄覆盖旧报告。

##### 6. FAQ

**Q：1. 能取到600519.SH，就说明迁移成功了吗？**

**A：** 只能说明某次请求有结果，还需比较版本、目标、参数、实际日期和字段含义，不能跳过配置报告。

**Q：2. 为什么不记录Key摘要来区分环境？**

**A：** 排查公开配置通常不需要凭证衍生标识。Key只进入认证路径，账户诊断按受控流程处理。

**Q：3. 配置摘要一样，结果一定相同吗？**

**A：** 不一定。行情版本、依赖和执行时点等不在这个白名单内，需要继续按层核查。

##### 7. 小结

让新电脑先证明自己读到了哪些公开参数，再证明请求的是哪个标的。把环境、身份和资料版本分层，迁移问题才不会被一次成功响应掩盖。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-20_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第207行｜自用行情验证结果怎么分享给朋友，而不连原始报价也打包出去？

标题：行情工程问题怎样分享：合成夹具、固定文件与许可边界

摘要：用缺昨收与重复时戳两个离线夹具复现问题，固定白名单输出，不打包Key、账号、真实行情或SDK。

正文：

**一句话回答：** 分享工程问题时，先用合成夹具复现字段和日期错误，只导出审查过的固定文件；示例仓库的代码许可不能自动授权SDK、行情或衍生数据再分发。

##### 1. 朋友需要复现问题，不一定需要你的真实报价

如果问题是prev_close缺失、日线时戳重复或数组长度不一致，通常可以用人工值保留结构，而不把真实账户与市场资料一起打包。直接压缩整个项目目录，容易夹带Key、Cookie、账号标识和未经核实许可的数据文件。

QuantDash快照与K线的字段结构可以帮助设计夹具，但合成输入必须明确标记。不能将真实价格换个文件名后称作离线样例，也不能让分享者以为SYN_A是可直接查询的证券代码。

##### 2. 许可说明要按资产分别理解

已核实的SDK-NOTICE说明，示例仓库的MIT范围针对其中公开示例、测试、文档和工具，不自动扩展到单独分发的SDK、API、行情及再分发权。实际使用仍应核对相应条款和授权，本文不对具体分享作法律判断。

| 分享对象 | 本例选择 | 需要额外核实 |
| --- | --- | --- |
| 复现步骤 | 固定README与脚本 | 所引用代码的许可 |
| 字段故障 | 人工JSON夹具 | 是否确实无真实数据来源 |
| 真实行情文件 | 留在本地 | 数据使用与再分发权 |
| SDK安装物 | 不打进分享包 | 单独适用的分发条件 |
| Key与账号 | 完全排除 | 不以脱敏片段代替审查 |

即使没有Key，真实报价也不因此自动变成可公开数据。反过来，合成夹具也只能证明程序在该结构下的行为，不能证明真实服务发生过同样故障。

##### 3. 两个离线故障，用固定白名单导出

下例构造一组缺昨收快照与一组重复时戳日线。所有值来自本地生成器，代码不读取工作目录、真实行情或环境认证。导出候选必须与受审查的固定文件内容一致，额外auth.json被拒绝。

```python
import json
from copy import deepcopy

def make_bundle():
    fixtures = {"synthetic":True,"sdk_contract_version":"0.1.0",
        "quote_missing_prev":{"data":[{"symbol":"SYN_A","last_price":100,"timestamp":1000}]},
        "daily_duplicate":{"symbol":"SYN_B","timestamp":[1000,1000],
            "open":[10,10],"high":[12,12],"low":[9,9],"close":[11,11],"volume":[100,100]}}
    return {"README.md":"Offline synthetic reproducer. No network, keys, accounts or market files.\n",
            "fixtures/synthetic.json":json.dumps(fixtures,sort_keys=True,indent=2)+"\n",
            "repro.py":'import json\nprint("Load only fixtures/synthetic.json; do not query live data")\n'}

def validate_bundle(candidate):
    # 输出仅允许受审查生成器的固定文件与字节，不扫描/复制工作目录。
    expected = make_bundle()
    if set(candidate)!=set(expected):
        raise ValueError("unexpected_bundle_file")
    for name in expected:
        if candidate[name]!=expected[name]:
            raise ValueError("unreviewed_content:"+name)
    payload = json.loads(candidate["fixtures/synthetic.json"])
    if payload["synthetic"] is not True:
        raise ValueError("synthetic_marker_missing")
    return payload

def check_quote(rows):
    for row in rows:
        if row.get("prev_close") is None:
            raise ValueError("missing_prev_close")
def check_daily(data):
    lengths = {len(data[k]) for k in ["timestamp","open","high","low","close","volume"]}
    if len(lengths)!=1: raise ValueError("length_mismatch")
    if len(set(data["timestamp"]))!=len(data["timestamp"]): raise ValueError("duplicate_timestamp")

bundle = make_bundle();fixture = validate_bundle(bundle)
for function,value,expected_error in [
    (check_quote,fixture["quote_missing_prev"]["data"],"missing_prev_close"),
    (check_daily,fixture["daily_duplicate"],"duplicate_timestamp")]:
    try: function(value);raise AssertionError("本应复现错误")
    except ValueError as exc: assert str(exc)==expected_error
bad = deepcopy(bundle);bad["auth.json"]='{"api_key":"FAKE_SECRET_FOR_NEGATIVE_TEST"}'
try: validate_bundle(bad);raise AssertionError("额外凭证文件本应被拒绝")
except ValueError: pass
assert set(bundle)=={"README.md","fixtures/synthetic.json","repro.py"}
print({"files":sorted(bundle),"synthetic":fixture["synthetic"],"live_requests":0})
```

这不是能够识别所有秘密和真实价格的扫描器。它的保障来自不接收任意目录与任意内容，只交付已审查生成器的固定产物。若要扩大分享范围，应重新审查白名单和内容来源，而不是把验证函数当作通用防泄露认证。

##### 4. 合成结构与官方字段保持对应

快照使用last_price、prev_close和timestamp，日线原始紧凑结构按timestamp、OHLC与volume数组组织。省略或重复是为重现明确问题，不代表接口总会这样返回，也不证明实际数据质量。

SYN_A、SYN_B只用于纯离线校验，禁止传给真实接口。夹具不调用quotes.get或klines.get，也不需要Key。若后续必须验证线上行为，应作为另一条受控查询保留结果，不能将其混入这个公开复现包。

##### 5. 如何描述复现与未运行项

可以说明夹具的字段、期望错误和处理流程，并标明SDK合同版本。没有执行时就写未执行；没有真实访问时就不写“平台已确认故障”。复现脚本、依赖说明与人工样本一起保存，接收者才知道自己验证的是哪一层。

本文仅适用于自用验证材料的最小分享流程，不提供官方打包服务或许可结论。分享前仍要确认README、截图和附件没有额外账号信息，不能只检查JSON里有没有api_key字样。

##### 6. FAQ

**Q：1. 没有Key的真实行情，可以直接放仓库吗？**

**A：** 不能仅据此判断。认证安全与数据许可是不同问题，应核对对应资料的使用和分发条件。

**Q：2. 示例仓库是MIT，SDK也自动是吗？**

**A：** 不自动。官方说明明确区分仓库内容与单独SDK、服务和行情等资产，应分别查看适用条件。

**Q：3. 合成例子能证明真实服务确有同样错误吗？**

**A：** 不能。它只重现特定结构下的程序行为，真实服务结论需要另外的受控证据。

##### 7. 小结

分享最小工程问题，而非整个运行环境。用明确标记的合成结构和受审查文件表达故障，把凭证、真实行情与许可判断留在各自受控流程中。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [QuantDash SDK与服务许可说明](https://github.com/quantdash-net/QuantDash/blob/main/SDK-NOTICE.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-20_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第221行｜换电脑以后同一个行情脚本怎么自证走的是正确的配置？

标题：换电脑后行情脚本能运行，为什么还不能算复现成功？

摘要：从环境漂移切入，解释公开配置报告、固定版本与样本身份核对能证明及不能证明的内容。

正文：

**一句话回答：** 新电脑“能取数”只通过了很小一部分检查；先让脚本报告实际版本、目标和参数，再讨论研究结果是否可比。

##### 1. 看起来跑通，可能只是另一个环境跑通

换系统或Python解释器后，包版本、默认目标和代码列表都可能变化。若只看返回了几行数据，就认为迁移成功，之后的结果差异很容易被误判成策略效果。

这里选择0.1.0作为明确的SDK合同，不把它称为最新版本。本文也没有在Windows或Mac做兼容性实测，示例只说明配置应怎样自证。

##### 2. 哪些信息可以出现在报告里

api.quantdash.net目标、版本、代码和参数属于公开配置。认证值则留在进程环境，既不输出值，也不靠公开Key摘要来证明“用的是同一个”。不要将整份环境变量拿去计算指纹。

| 想排查的差异 | 可比较的资料 |
| --- | --- |
| 包导入变化 | 实际安装版本与解释器环境 |
| 目标变化 | 显式base_url与客户端实际值 |
| 市场变化 | 代码清单与目标市场 |
| 口径变化 | 周期和复权参数 |
| 配置是否一致 | 非敏感白名单内容标识 |

缺参数时停止，比给一个隐含默认值更容易定位。尤其版本和目标地址，不能由一次成功请求替代核查。

##### 3. 用离线配置演示哪些差异应被挡住

下面把同一清单调换顺序，内容标识不变；删除一个代码则发生变化。另两种夹具故意漏掉版本或填错误版本，CN配置中出现US代码也会被拒绝。没有任何真实Key参与指纹。

```python
import hashlib,json,re
from copy import deepcopy
TARGET = "https://api.quantdash.net"
REGIONS = {"SH":"CN","SZ":"CN","HK":"HK","US":"US"}
REQUIRED = {"sdk_version","base_url","symbols","markets","period","adjust"}

def public_config(cfg,actual_version):
    if set(cfg)!=REQUIRED:
        raise ValueError("配置字段缺失或存在未允许字段")
    if cfg["sdk_version"]!="0.1.0" or actual_version!=cfg["sdk_version"]:
        raise ValueError("SDK版本不匹配")
    if cfg["base_url"]!=TARGET or cfg["period"]!="1d" or cfg["adjust"] not in {"none","forward","backward"}:
        raise ValueError("目标或参数不匹配")
    raw_symbols, raw_markets = cfg["symbols"], cfg["markets"]
    if not isinstance(raw_symbols,list) or not raw_symbols or any(
        not isinstance(s,str) or not re.fullmatch(r"[A-Z0-9]+\.(SH|SZ|HK|US)",s) for s in raw_symbols
    ):
        raise ValueError("代码清单无效")
    if not isinstance(raw_markets,list) or not raw_markets or any(
        not isinstance(m,str) or m not in {"CN","HK","US"} for m in raw_markets
    ):
        raise ValueError("市场清单无效")
    symbols, markets = sorted(set(raw_symbols)), set(raw_markets)
    if any(REGIONS.get(s.rsplit(".",1)[1]) not in markets for s in symbols):
        raise ValueError("代码与目标市场不符")
    return {**cfg,"symbols":symbols,"markets":sorted(markets)}

def report(cfg,actual_version):
    public = public_config(cfg,actual_version)
    fingerprint = hashlib.sha256(json.dumps(public,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {"sdk_version":actual_version,"target_host":"api.quantdash.net",
            "config":public,"config_sha256":fingerprint}
expected = {"sdk_version":"0.1.0","base_url":TARGET,"symbols":["600519.SH","000001.SZ"],
            "markets":["CN"],"period":"1d","adjust":"none"}
old = report(expected,"0.1.0")
new_config = deepcopy(expected);new_config["symbols"] = ["000001.SZ","600519.SH"]
assert report(new_config,"0.1.0")["config_sha256"]==old["config_sha256"]
changed = deepcopy(expected);changed["symbols"]=["600519.SH"]
assert report(changed,"0.1.0")["config_sha256"]!=old["config_sha256"]
for bad,version in [(expected,"0.2.0"),({k:v for k,v in expected.items() if k!="sdk_version"},"0.1.0")]:
    try: report(bad,version);raise AssertionError("本应拒绝")
    except ValueError: pass
wrong = deepcopy(expected);wrong["symbols"]=["AAPL.US"]
try: report(wrong,"0.1.0");raise AssertionError("市场不符本应拒绝")
except ValueError: pass
print(old)
```

这个标识只能回答白名单配置是否一致，不能证明数据、依赖或系统相同。对Key、Cookie或整个账户对象做公开摘要，既没有必要，也超出了示例的诊断范围。

##### 4. 真正运行前再确认客户端和身份

安装版本由包元数据读取，Key来自QUANTDASH_API_KEY，目标显式传入。单代码instruments.get返回字典，核对symbol、name、exchange之后才把样本身份写进报告。

```python
import os
from importlib.metadata import version
from quantdash import QuantDash
# expected为上一段公开配置；也可从自己已审核的本地JSON读取。
actual = version("quantdash")
configuration = report(expected,actual)  # 在创建客户端前先拒绝版本或目标差异。
key = os.environ.get("QUANTDASH_API_KEY")
if not key:
    raise ValueError("未设置QUANTDASH_API_KEY，不打印环境")
with QuantDash(api_key=key,base_url=expected["base_url"],max_retries=0) as qd:
    if qd.base_url!=TARGET:
        raise ValueError("客户端实际目标不符")
    instrument = qd.instruments.get("600519.SH")
    if instrument.get("symbol")!="600519.SH" or not instrument.get("name") or not instrument.get("exchange"):
        raise ValueError("标的资料核验未完成")
print({"environment":configuration,"instrument":{k:instrument[k] for k in ["symbol","name","exchange"]}})
# 不记录Key的值、前缀、长度或摘要；配置摘要只包含REQUIRED白名单字段。
```

返回资料依赖真实账户权限。字段齐全也不代表跨市场发行人映射或其他代码均可访问，示例没有替你完成所有覆盖测试。

##### 5. 配置相同之后，还需比较什么

接下来应看实际数据窗口、来源版本和输入哈希，再看计算代码。不要为了让两台电脑结果靠近就先改均线窗口，否则可能把真正环境问题藏在调参里。

本方案不代表桌面OS已通过测试，也不保证未来版本行为不变。升级应形成新记录，旧报告与旧输入一起保留，才能解释差异来自哪里。

##### 6. FAQ

**Q：1. 为什么要显式写目标，而不是相信默认值？**

**A：** 因为环境和兼容配置可能改变默认选择。明确目标便于报告，也能在认证前拒绝意外地址。

**Q：2. 两台电脑的清单顺序不同，需要判定不一致吗？**

**A：** 如果任务定义只关心集合，可以先规范化顺序；若顺序有业务含义，则应另设合同，不能随意去重排序。

**Q：3. 固定SDK就能锁定所有研究结果吗？**

**A：** 不能。资料版本、时间窗口和其他依赖仍需分别记录，固定版本只解决其中一层。

##### 7. 小结

把能取数拆成版本、目标、公开参数与标的身份几项证据。新环境先交代自己是谁，再让结果进入旧研究的比较范围。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-20_1300_C_csdn -->
#### CSDN

来源：Sheet2 第218行｜快照和日线上线前如何分别做健康检查？不要每分钟拉一次全市场

标题：快照与日线怎样分别探活：小样本、字段和权限状态

摘要：用两个独立探针区分快照观测、日线403、超时、休市与预算暂停，避免全池探活。

正文：

**一句话回答：** 快照和历史日线应分别用小样本探针验证字段与失败类别；一个端点正常不代表另一个有权限，更不需要用全市场请求来证明进程还活着。

##### 1. 进程运行与资料可用是两种状态

定时脚本还在打印时间，可能只说明循环没有退出。账户的某个数据权限、历史窗口或网络路径已经改变时，页面仍可能一直刷新旧结果。反过来，市场休市后价格不更新，也不能立即判为服务故障。

这里将快照与固定历史窗拆成两项结果，不合并成一个笼统的“正常”。探针只覆盖当前账户、代码和窗口，不代表其他市场、全部数据或任何SLA。

##### 2. 每个探针都写清合同

QuantDash快照可以指定一个symbol，日线则使用1d、明确复权和毫秒窗口。健康检查不是重跑完整研究任务，尤其不应在某个小请求失败时升级成全池重试。

| 检查对象 | 最小输入 | 输出含义 |
| --- | --- | --- |
| quotes | 一只已确认代码 | 本次快照字段是否存在有效 |
| klines | 同代码固定历史窗 | 该窗口是否有合格日线 |
| 403 | 对应端点拒绝 | 不推断其他端点也失败 |
| 超时 | 本次请求未完成 | 不伪造空行情 |
| 预算暂停 | 本地允许次数不足 | 没请求，不能算服务失败 |

休市状态由独立核实的市场资料或人工配置传入。探针没有调用交易日历，也不能从一条旧快照推出休市原因。时间戳应留作后续新鲜度检查，不用进程时钟替代它。

##### 3. 离线覆盖四种不同情况

下面的快照100和时间戳1000都是人工输入。快照正常而日线403时，两项状态分开；超时保留错误；普通休市观测不误报成全局故障；预算暂停不会发请求。

```python
from math import isfinite

def probe(name,fetch,market_closed=False,budget_allows=True):
    if not budget_allows:
        return {"endpoint":name,"status":"paused_budget","rows":None}
    field = "last_price" if name=="quotes" else "close"
    try:
        rows = fetch()
    except Exception as exc:
        status = "permission_denied" if getattr(exc,"status_code",None)==403 else "query_error"
        return {"endpoint":name,"status":status,"error_type":type(exc).__name__}
    if not rows:
        return {"endpoint":name,"status":"empty","rows":0}
    good = all(r.get(field) is not None and isfinite(float(r[field])) and float(r[field])>0
               and type(r.get("timestamp")) is int for r in rows)
    return {"endpoint":name,"status":("observed_closed" if market_closed else "observed")
            if good else "invalid_fields","rows":len(rows),"market_closed":market_closed}

class Forbidden(Exception): status_code = 403
calls = []
def quote():
    calls.append("one_symbol_quotes")
    return [{"last_price":100,"timestamp":1000}]
def daily():
    calls.append("fixed_window_daily")
    raise Forbidden()
def timeout(): raise TimeoutError()
result = [probe("quotes",quote),probe("klines",daily)]
assert [r["status"] for r in result]==["observed","permission_denied"]
assert probe("quotes",timeout)["status"]=="query_error"
assert probe("quotes",quote,market_closed=True)["status"]=="observed_closed"
before = len(calls)
assert probe("quotes",quote,budget_allows=False)["status"]=="paused_budget"
assert len(calls)==before and set(calls)=={"one_symbol_quotes","fixed_window_daily"}
print(result)
```

observed只表示这组字段符合样例检查，并不证明实时、完整或可成交。完整探针还可记录耗时、请求参数和字段名，但不要输出Key、Cookie或完整异常正文。

##### 4. 接真实方法时保持小范围

下面从QUANTDASH_API_KEY读取认证信息，分别调用单股快照和固定历史窗。max_retries=0使每个客户端动作不因内部自动重试扩大次数，便于理解预算；真实任务可另设有界策略。

```python
from quantdash import QuantDash
from datetime import datetime, timezone
start = int(datetime(2024,1,2,tzinfo=timezone.utc).timestamp()*1000)
end = int(datetime(2024,1,6,tzinfo=timezone.utc).timestamp()*1000)
with QuantDash(timeout=5,max_retries=0) as qd:
    quote_status = probe("quotes",lambda:qd.quotes.get(symbols=["600519.SH"]))
    def get_daily():
        frame = qd.klines.get("600519.SH",period="1d",adjust="none",count=5,
                              start_time=start,end_time=end,to_dataframe=True)
        return frame.to_dict("records")
    daily_status = probe("klines",get_daily)
print({"snapshot":quote_status,"history":daily_status})
```

空窗口可能涉及日期、权限或数据缺项，不应仅凭empty判断停牌。实际字段类型、重复日期和窗口边界还需更严格检查；本示例用于区分探针职责，不是覆盖全部行情质量问题的工具。

##### 5. 告警与恢复不要扩大请求规模

某一端点403应暂停该端点相关研究并记录实际错误，不换Key、换市场或全池试探。网络超时可进入明确次数的退避，但失败记录不能被后续成功覆盖成“从未异常”。预算不足则暂停探针，保留未请求状态。

本文仅支持本地端点级检查，不提供官方可用率承诺。需要长期观测时，应保存每次状态与配置版本，避免只留最后一个绿灯掩盖中间故障。

##### 6. FAQ

**Q：1. 快照成功可以说明历史日线也有权限吗？**

**A：** 不可以。应分别检查所需端点、代码和窗口，保留各自结果。

**Q：2. 周末快照时间旧，是故障吗？**

**A：** 不能直接判断。要结合独立会话信息和用途，新鲜度规则不能把普通休市自动算成服务异常。

**Q：3. 小样本失败后拉全市场能更确定吗？**

**A：** 通常只会扩大资源消耗与范围。应先定位权限、网络或字段问题，不用全池请求替代诊断。

##### 7. 小结

让每个端点对自己的小合同负责，区分观测、空、错误和未请求。健康检查越明确，越不需要靠大请求制造“系统还活着”的错觉。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-20_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第204行｜存行情到 NAS 前，怎么从文件本身认出它是不是当前策略能用的版本？

标题：行情CSV存到NAS前：用旁车核对schema、复权与窗口

摘要：用三种人工CSV变体演示合同拒绝，导出与加载分层，未核实单位保留unknown。

正文：

**一句话回答：** 文件名只能提示用途，加载端应先用独立旁车核对schema、复权、窗口与内容，再让资料进入因子计算；同名CSV不代表同一合同。

##### 1. 为什么文件都叫daily却不能直接替换

个人NAS里可能有多份相似CSV，来源、调整方式和字段含义却不同。如果策略只检查文件存在，前复权可能替换不复权，多一列也可能改变下游选择。文件名无法充分表达这些差异。

本例为应用自建数据旁车，不是QuantDash官方版本服务或云同步能力。SDK提供日线读取合同，文件版本与加载规则由项目自己维护。

##### 2. 旁车应包含哪些可核查内容

至少写schema_id、来源方法、symbol、周期、adjust、请求窗口、实际观测首尾、行数与CSV内容标识。单位没有证据就写unknown，不能为了让manifest完整而猜“手”“股”或金额币种。

| 字段 | 核对的对象 | 不能证明什么 |
| --- | --- | --- |
| schema_id | 列合同版本 | 资料天然正确 |
| adjust | 价格调整口径 | 完整账户总收益 |
| requested_window_ms | 读取边界 | 每个交易日都有返回 |
| observed_timestamp_bounds | 实际首尾 | 独立交易日历 |
| csv_sha256 | 本地内容是否变动 | 来源真实性与许可 |

策略所需合同应独立于文件声明。若加载端完全相信旁车自己说什么，错误文件和错误旁车一致时，仍可能被误当作正确输入。

##### 3. 三种相似文件分别给出拒绝原因

下面使用人工OHLCV，不是历史行情。同一CSV只改adjust标签、增加extra列、删除close列时，都不会悄悄进入计算。变体重新计算了文件哈希，说明仅哈希通过还不足以证明合同符合。

```python
import io,json,hashlib
from copy import deepcopy
import numpy as np
import pandas as pd
COLUMNS = ["symbol","timestamp","trade_date","open","high","low","close","volume"]
CONTRACT = {"schema_id":"daily-research-v1","source":"QuantDash klines.get",
            "symbol":"600519.SH","period":"1d","adjust":"none",
            "requested_window_ms":[0,2000000000000]}

def csv_bytes(frame): return frame.to_csv(index=False).encode("utf-8")
def sidecar(content,contract):
    frame = pd.read_csv(io.BytesIO(content))
    return {**deepcopy(contract),"csv_sha256":hashlib.sha256(content).hexdigest(),
            "observed_timestamp_bounds":[int(frame["timestamp"].min()),int(frame["timestamp"].max())],
            "rows":len(frame),"units":{"volume":"unknown"}}

def load_checked(content,meta,expected):
    for key,value in expected.items():
        if meta.get(key)!=value: raise ValueError("contract_mismatch:"+key)
    if hashlib.sha256(content).hexdigest()!=meta.get("csv_sha256"):
        raise ValueError("content_hash_mismatch")
    frame = pd.read_csv(io.BytesIO(content))
    missing = set(COLUMNS)-set(frame.columns)
    extra = set(frame.columns)-set(COLUMNS)
    if missing: raise ValueError("missing_columns:"+",".join(sorted(missing)))
    if extra: raise ValueError("unexpected_columns:"+",".join(sorted(extra)))
    if frame.empty or frame["timestamp"].duplicated().any() or not (frame["symbol"]==expected["symbol"]).all():
        raise ValueError("empty_duplicate_or_wrong_symbol")
    for field in ["timestamp","open","high","low","close","volume"]:
        frame[field] = pd.to_numeric(frame[field],errors="coerce")
    if not np.isfinite(frame[["timestamp","open","high","low","close","volume"]]).all().all():
        raise ValueError("invalid_numeric")
    if (frame[["open","high","low","close"]]<=0).any().any() or (frame["volume"]<0).any():
        raise ValueError("invalid_price_or_volume")
    lo,hi = expected["requested_window_ms"]
    if not frame["timestamp"].between(lo,hi).all(): raise ValueError("outside_window")
    observed = [int(frame["timestamp"].min()),int(frame["timestamp"].max())]
    if observed!=meta["observed_timestamp_bounds"] or len(frame)!=meta["rows"]:
        raise ValueError("manifest_bounds_or_rows_mismatch")
    return frame.sort_values("timestamp").reset_index(drop=True)

# 完全人工的单行CSV；同内容不同复权、额外列、缺必需列分别拒绝。
f = pd.DataFrame([{"symbol":"600519.SH","timestamp":1704178800000,
    "trade_date":"2024-01-02","open":10,"high":12,"low":9,"close":11,"volume":100}],columns=COLUMNS)
content = csv_bytes(f);meta = sidecar(content,CONTRACT)
assert len(load_checked(content,meta,CONTRACT))==1
wrong_adjust = deepcopy(meta);wrong_adjust["adjust"]="forward"
variants = [(content,wrong_adjust,"contract_mismatch:adjust")]
for altered,label in [(f.assign(extra=1),"unexpected_columns:extra"),(f.drop(columns="close"),"missing_columns:close")]:
    data = csv_bytes(altered);variants.append((data,sidecar(data,CONTRACT),label))
for data,info,label in variants:
    try: load_checked(data,info,CONTRACT);raise AssertionError("本应拒绝")
    except ValueError as exc: assert str(exc)==label
print(meta)
```

哈希用于发现内容变化，不是认证来源。正式加载还可核对OHLC关系、日期与市场时区以及会话结束状态，本例不把这些未实现的检查说成已经完成。

##### 4. 接口导出先选定schema，再成对保存

QuantDash日线DataFrame可能还带name、trade_time、amount等列。示例明确选择合同列，不让下游依赖无说明的列增删。真实窗口应由用户核实后替换人工边界，不照抄为当前数据范围。

```python
from quantdash import QuantDash
from pathlib import Path
# CONTRACT的窗口为人工夹具；真实使用应换成自己核实且已结束的明确毫秒窗口。
with QuantDash(max_retries=0) as qd:
    frame = qd.klines.get(CONTRACT["symbol"],period="1d",adjust=CONTRACT["adjust"],count=100,
        start_time=CONTRACT["requested_window_ms"][0],end_time=CONTRACT["requested_window_ms"][1],to_dataframe=True)
if frame.empty: raise ValueError("空日线，不导出")
selected = frame[COLUMNS].copy()  # 导出合同明确只含这些列；SDK其他列另行保存，不静默猜义。
content = csv_bytes(selected);meta = sidecar(content,CONTRACT)
load_checked(content,meta,CONTRACT)
# 用户决定实际落盘时，再把content与json.dumps(meta)写入成对的新文件。
# 不覆盖旧快照；NAS同步与权限不在此示例中实现。
```

Key由QUANTDASH_API_KEY读取，不进入旁车。若金额是核心，需检查原始amount是否存在；客户端可能对原始缺字段填零，不能用一列零证明无成交。多次下载相同窗口也可能有修订，应另存版本而非覆盖。

##### 5. 加载失败应暂停因子，不自动找相似文件

contract_mismatch、missing_columns等状态应指明替换原因。不要因为本文件不能用，就在目录里挑另一份名字接近的资料继续跑。明确缺口比输出一条来源不明的曲线更有价值。

本文仅适用于本地合同校验与导出流程，不提供NAS同步、数据版本托管或许可判断。文件和旁车成对保存后，仍需受控的访问、备份与实际来源证据。

##### 6. FAQ

**Q：1. CSV内容没变，只改复权标签也要拒绝吗？**

**A：** 要。策略依赖的是明确口径，标签冲突说明合同不符，不能以字节相同来忽略语义。

**Q：2. 多一列一定有害吗？**

**A：** 不一定，但本例采用严格schema防止隐式变化。确需扩展应升级合同并验证下游，而不是静默接受。

**Q：3. 哈希和旁车都通过就证明来源真实吗？**

**A：** 不证明。它们只检查本地内容与预期合同，来源、许可和数据质量仍需独立依据。

##### 7. 小结

先让文件证明自己符合哪份合同，再计算指标。文件名、哈希和语义各有职责，只有同时保留，替换资料时才不会把版本差异藏起来。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-20_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第218行｜快照和日线上线前如何分别做健康检查？不要每分钟拉一次全市场

标题：脚本还在运行，为什么不能据此说股票数据接口正常？

摘要：从绿灯误导切入，区分端点观测、权限、超时和休市，用小样本探针限制结论范围。

正文：

**一句话回答：** 一个“脚本运行中”的绿灯太粗；你真正需要知道的是当前账户的快照和历史窗口分别拿到了什么。

##### 1. 为什么页面还在刷新，研究却已经缺资料

循环没有退出，不等于每次都拿到了新行情。某个端点权限变化后，脚本可能继续显示旧值；休市时资料自然不变，又可能被错误标红。把这些情况全部压成一个健康布尔值，会同时制造漏报和误报。

本文设计两个小探针，分别看单股快照和固定历史日线，不宣称全服务健康或SLA。它们只说明此账户、此代码和此窗口的本次结果。

##### 2. “检查得少”也可以“说明得清楚”

快照只请求一个已确认代码，日线固定period、adjust和毫秒边界。失败后不自动改成全市场，因为大范围查询并不能解释小请求为何失败，还可能消耗更多预算。

| 看到的状态 | 可以说明 | 不能说明 |
| --- | --- | --- |
| observed | 需要字段符合本例条件 | 所有市场实时可用 |
| permission_denied | 该端点返回403 | 全账户全部资源失效 |
| query_error | 该次请求没有完成 | 市场没有交易 |
| observed_closed | 独立休市背景下有观测 | SDK提供了日历 |
| paused_budget | 本地没有再发请求 | 平台服务故障 |

市场是否休市要从独立资料来，不由价格是否更新自动决定。时间戳也应保留原值，不能每轮用当前时间给旧价格重新盖章。

##### 3. 人工夹具让四类边界可见

下面没有连接行情服务。它故意让快照正常、日线403，再模拟超时、普通休市和预算耗尽。调用记录确认不会出现全池重试，未请求也不会被记为远端错误。

```python
from math import isfinite

def probe(name,fetch,market_closed=False,budget_allows=True):
    if not budget_allows:
        return {"endpoint":name,"status":"paused_budget","rows":None}
    field = "last_price" if name=="quotes" else "close"
    try:
        rows = fetch()
    except Exception as exc:
        status = "permission_denied" if getattr(exc,"status_code",None)==403 else "query_error"
        return {"endpoint":name,"status":status,"error_type":type(exc).__name__}
    if not rows:
        return {"endpoint":name,"status":"empty","rows":0}
    good = all(r.get(field) is not None and isfinite(float(r[field])) and float(r[field])>0
               and type(r.get("timestamp")) is int for r in rows)
    return {"endpoint":name,"status":("observed_closed" if market_closed else "observed")
            if good else "invalid_fields","rows":len(rows),"market_closed":market_closed}

class Forbidden(Exception): status_code = 403
calls = []
def quote():
    calls.append("one_symbol_quotes")
    return [{"last_price":100,"timestamp":1000}]
def daily():
    calls.append("fixed_window_daily")
    raise Forbidden()
def timeout(): raise TimeoutError()
result = [probe("quotes",quote),probe("klines",daily)]
assert [r["status"] for r in result]==["observed","permission_denied"]
assert probe("quotes",timeout)["status"]=="query_error"
assert probe("quotes",quote,market_closed=True)["status"]=="observed_closed"
before = len(calls)
assert probe("quotes",quote,budget_allows=False)["status"]=="paused_budget"
assert len(calls)==before and set(calls)=={"one_symbol_quotes","fixed_window_daily"}
print(result)
```

字段检查通过只是小样本合同成立。重复代码、窗口完整性、新鲜度与会话最终状态仍需在各自任务中进一步核实，不能从这个结果推出整套研究资料都合格。

##### 4. SDK接入保持同一职责边界

环境变量提供Key，两个方法分别取数。日线DataFrame转记录后送入同一检查器；权限与覆盖由真实账户决定，文章没有给出任何当前行情成绩。

```python
from quantdash import QuantDash
from datetime import datetime, timezone
start = int(datetime(2024,1,2,tzinfo=timezone.utc).timestamp()*1000)
end = int(datetime(2024,1,6,tzinfo=timezone.utc).timestamp()*1000)
with QuantDash(timeout=5,max_retries=0) as qd:
    quote_status = probe("quotes",lambda:qd.quotes.get(symbols=["600519.SH"]))
    def get_daily():
        frame = qd.klines.get("600519.SH",period="1d",adjust="none",count=5,
                              start_time=start,end_time=end,to_dataframe=True)
        return frame.to_dict("records")
    daily_status = probe("klines",get_daily)
print({"snapshot":quote_status,"history":daily_status})
```

固定历史窗为空并不自动等于休市或停牌。需要把参数、实际返回和错误类别分别保留。关闭内部重试只是此例控制尝试次数的选择，正式任务的退避应另行记录，不能默默把预算扩大。

##### 5. 告警应指出缺的是哪一项

日线拒绝就暂停依赖该窗的研究，快照正常则保留它自己的结果。不要把一项失败扩展成整个看板清空，也不要因为另一项成功就隐藏错误。预算不足时应明确暂停，不用更大请求追求一个绿色标签。

本文不代表官方自动探活或跨市场可用性保证。长期运行记录应保存历史状态，恢复后仍能知道哪段时间没有资料，而不只看到最终恢复的绿灯。

##### 6. FAQ

**Q：1. 两个探针都正常，能证明别的代码也正常吗？**

**A：** 不能。样本范围之外需要另外验证，健康标签应写清自己的覆盖边界。

**Q：2. 权限错误为什么不和网络超时合并？**

**A：** 二者处理不同。权限拒绝不应盲目重试，超时也不说明资源未授权，保留类别才便于正确恢复。

**Q：3. 配额不足时探针要优先继续跑吗？**

**A：** 不应擅自扩大预算。可以按项目规则暂停并记录未请求状态，不能把它包装成平台失败。

##### 7. 小结

把绿灯拆成具体端点、样本和窗口的证据。少量请求配明确状态，往往比反复拉全市场更能解释系统究竟缺了什么。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-20_1500_C_csdn -->
#### CSDN

来源：Sheet2 第222行｜股票 API 一次查三个市场，怎样区分单个市场未授权与全局故障？

标题：三市场股票API看板：按组保留观测、403与超时状态

摘要：用CN正常、HK未授权、US超时的合成响应实现有界分组读取，避免整页清空或猜价补齐。

正文：

**一句话回答：** 三市场看板应按市场分别验证代码和读取快照，保留每组状态；港股403或美股超时，不该让有效A股资料被清空，也不能据此断言全服务故障。

##### 1. 一个大异常不该覆盖所有分组

混合自选页把三个市场放在同一逻辑里，任意一处异常就返回空表，读者会以为所有资料都不可用。另一种错误是为了保持完整，把失败市场填成零或借用其他价格。两者都隐藏了实际证据。

应让每一组拥有自己的请求清单、身份核验、数据和错误标签。分组并不代表必须使用不同Key，而是把同一授权下的资源结果分开保存。

##### 2. 身份与快照各有一次检查

QuantDash的instruments按代码读取元数据，quotes按symbols读取快照。先核symbol、name和exchange，再对每组确认返回代码不越界、不重复，缺项不能靠模型补齐。

| 分组结果 | 页面可以展示 | 不应做的处理 |
| --- | --- | --- |
| CN有有效观测 | 保留该组数值和时戳 | 因HK失败而清空 |
| HK返回403 | 明确权限不足 | 换Key或猜价格 |
| US超时 | 明确请求未完成 | 当成休市或零价格 |
| 部分代码无有效字段 | 缺项列表 | 默默当全量成功 |

三个小样本都失败，也不能单凭它们证明官方全局故障。需要更广的独立证据，尤其权限、参数和网络路径本就可能分别出问题。

##### 3. 有界并发的三组人工响应

下面每组只有一个示例代码，名称、交易所、价格和时间戳都为人工夹具。CN正常、HK403、US超时分别保留；并发最多2组，不出现无限范围重试。

```python
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
GROUPS = {"CN":["600519.SH"],"HK":["00700.HK"],"US":["AAPL.US"]}

def group_read(market,symbols,metadata,quotes):
    try:
        instruments = metadata(symbols)
        by = {x["symbol"]:x for x in instruments}
        if len(by)!=len(instruments) or set(by)!=set(symbols):
            raise ValueError("元数据缺项重复或越界")
        if any(not by[s].get("name") or not by[s].get("exchange") for s in symbols):
            raise ValueError("身份字段不足")
        data = quotes(symbols)
        received = [x.get("symbol") for x in data]
        if len(set(received))!=len(received) or set(received)-set(symbols):
            raise ValueError("快照代码重复或越界")
        valid = []
        for x in data:
            if (x.get("last_price") is not None and isfinite(float(x["last_price"]))
                and float(x["last_price"])>0 and type(x.get("timestamp")) is int):
                valid.append({k:x[k] for k in ["symbol","last_price","timestamp"]})
        missing = sorted(set(symbols)-{x["symbol"] for x in valid})
        return {"market":market,"status":"observed" if not missing else "partial_or_invalid",
                "data":valid,"missing":missing}
    except Exception as exc:
        return {"market":market,"status":"permission_denied" if getattr(exc,"status_code",None)==403
                else "query_error","data":[],"error_type":type(exc).__name__}

class Forbidden(Exception): status_code = 403
calls = []
def meta(symbols):
    return [{"symbol":s,"name":"synthetic","exchange":"synthetic"} for s in symbols]
def price(symbols):
    calls.append(tuple(symbols))
    if symbols==GROUPS["HK"]: raise Forbidden()
    if symbols==GROUPS["US"]: raise TimeoutError()
    return [{"symbol":symbols[0],"last_price":100,"timestamp":1000}]
def one(item):
    market,symbols = item
    return group_read(market,symbols,meta,price)
with ThreadPoolExecutor(max_workers=2) as pool:
    results = dict(zip(GROUPS,pool.map(one,GROUPS.items())))
assert results["CN"]["status"]=="observed" and results["CN"]["data"]
assert results["HK"]["status"]=="permission_denied" and not results["HK"]["data"]
assert results["US"]["status"]=="query_error" and not results["US"]["data"]
assert len(calls)==3
print(results)
```

future的结果按原分组键保存，但价格字段仍需依自己的观测时点解释。并发完成时间接近不意味着市场价格同步，跨币种绝对值也不应直接排序成估值结论。

##### 4. 真实调用沿用同一个授权环境

每组独立客户端只读取QUANTDASH_API_KEY，不生成新Key，不尝试其他账户。元数据列表与快照列表分别核验，关闭内部重试使此例的尝试次数更清晰。

```python
from quantdash import QuantDash
# GROUPS和group_read沿用前段。每个分组只用同一受保护环境Key，不换Key绕过拒绝。
def real_one(item):
    market,symbols = item
    with QuantDash(timeout=5,max_retries=0) as qd:
        return group_read(market,symbols,
            lambda values:qd.instruments.get(values),
            lambda values:qd.quotes.get(symbols=values))
with ThreadPoolExecutor(max_workers=2) as pool:
    actual = dict(zip(GROUPS,pool.map(real_one,GROUPS.items())))
# 每个分组独立保留状态与原观测时戳，不将成功价格补入失败分组。
print(actual)
```

当前市场覆盖和账户权限没有在本文实测。将来持久保存时，可为CN、HK、US分别写响应文件与安全诊断，保持请求清单、字段和状态，不把Key或认证头写入文件。

##### 5. 汇总页应保留“不完整”的含义

如果只有CN成功，页面可以显示“CN有观测，HK权限不足，US请求未完成”，而不是“全球行情正常”或“全部服务故障”。旧缓存若要展示，也要保留旧日期与缓存标志，不能成为本轮新资料。

本例仅支持分组隔离与有限字段检查，不代表官方跨市场SLA，也不提供403绕过方案。时间戳、新鲜度、价格单位和最终会话状态仍需按市场各自核查。

##### 6. FAQ

**Q：1. 分市场查询意味着每组都要另一个Key吗？**

**A：** 不意味着。可以沿用同一受保护凭证，只是每组授权和返回状态要独立处理。

**Q：2. HK403之后多查几个港股能证明什么？**

**A：** 不能自动解决授权问题。应先记录资源拒绝并按账户权限核查，不扩大范围或切换凭证绕过。

**Q：3. 还有一组成功，能说系统完全正常吗？**

**A：** 不能。只能说该组样本有有效观测，其他组仍保留各自失败或缺项状态。

##### 7. 小结

分组不是把错误藏起来，而是让正确资料与失败原因同时可见。每个市场独立保留身份、时点和状态，整页才不会被一个异常错误清空。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-20_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第208行｜从新浪、东财脚本迁移时，怎样只换接口而不重写已有的观察规则？

标题：旧行情脚本迁移：只换价格适配层，保留观察规则

摘要：用冻结旧字典和合成新响应核对最新价与昨收的映射，故意换位报警，不猜旧源字段与额外能力。

正文：

**一句话回答：** 迁移时先定义本地观察合同，只把最新价和昨收映射进去；用同一组合成语义样本检查换位错误，不继承旧源没有证据的字段。

##### 1. 规则没变，输入含义却可能变了

从新浪、东财相关脚本或其他旧程序迁移时，最容易出现的不是pandas语法错误，而是把最新价与昨收换位。两列都能转成数字，程序甚至继续产生“合理”的涨跌幅，错误更不容易被发现。

旧接口字段是否仍稳定，需要以自己的已核查样本和当前资料为准。本文不介绍抓取流程，也不声称任何旧站现在使用示例中的字段名。

##### 2. 只给规则一份明确的本地输入

本地观察规则只需要symbol、last和previous，分别表示目标代码、最新价与对应昨收。QuantDash字段last_price和prev_close有明确角色，不能因为都是价格就互换。

| 本地字段 | 旧冻结样本示意 | 新客户端字段 |
| --- | --- | --- |
| symbol | 自己确认的code映射 | symbol |
| last | latest | last_price |
| previous | yesterday_close | prev_close |

没有证据的换手率、资金流或涨停状态不进入合同。迁移不应顺便猜出旧程序没有记录的字段，也不因为新接口列更多就改变观察规则。

##### 3. 合成样本让语义交换真正失败

下面价格10.20与9.90完全人工，旧字典也是自建夹具。两适配器应得到同一观察对象；随后故意交换新字段值，fixture_contract按已知语义预期报警。

```python
from decimal import Decimal
from copy import deepcopy

def positive(value):
    x = Decimal(str(value))
    if not x.is_finite() or x<=0: raise ValueError("价格无效")
    return x

def old_observation(row):
    # 只是自己冻结样本的合同，不声称任何旧站当前字段仍如此。
    if row["code"]!="600519":raise ValueError("旧样本代码不匹配")
    return {"symbol":"600519.SH","last":positive(row["latest"]),
            "previous":positive(row["yesterday_close"])}

def new_observation(row):
    if row.get("symbol")!="600519.SH":raise ValueError("新响应代码不匹配")
    return {"symbol":row["symbol"],"last":positive(row["last_price"]),
            "previous":positive(row["prev_close"])}

def observe_rule(item,threshold=Decimal("0.02")):
    return item["last"]/item["previous"]-1>threshold

def fixture_contract(expected,actual):
    if expected!=actual:
        raise ValueError("fixture_semantic_mismatch")
    return True
old = {"code":"600519","latest":"10.20","yesterday_close":"9.90"}
new = {"symbol":"600519.SH","last_price":"10.20","prev_close":"9.90","timestamp":1000}
a,b = old_observation(old),new_observation(new)
assert fixture_contract(a,b) and observe_rule(a)==observe_rule(b)
swapped = deepcopy(new)
swapped["last_price"],swapped["prev_close"] = swapped["prev_close"],swapped["last_price"]
try:
    fixture_contract(a,new_observation(swapped))
    raise AssertionError("故意交换字段本应报警")
except ValueError as exc:
    assert str(exc)=="fixture_semantic_mismatch"
print({"synthetic":True,"old_rule":observe_rule(a),"new_rule":observe_rule(b)})
```

报警依据是受控夹具的已知对应关系，不是“最新价一定高于昨收”。真实股票可以下跌，不能用涨跌方向猜字段是否换位。夹具保护映射实现，但不证明每次真实上游数值都没有问题。

##### 4. 新接口调用后仍核对身份与时点

QuantDash原始快照列表可以读取last_price、prev_close、symbol和timestamp，Key由QUANTDASH_API_KEY提供。接入后用同一个本地规则，不为了结果一致而把不同时点的真实报价强行对齐。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    rows = qd.quotes.get(symbols=["600519.SH"])
if len(rows)!=1:raise ValueError("快照缺项或重复")
item = new_observation(rows[0])
print({"symbol":item["symbol"],"observation_condition":observe_rule(item),
       "timestamp":rows[0]["timestamp"]})
# 实时值没有冻结旧值作答案；不把fixture_contract用于不同时间的真实报价比较。
```

两个来源如果观测时点不同，真实数字本来可能不同。不能把冻结旧价格当作当前答案验证新服务；线上质量还需时戳、权限、单位与资料来源依据。相近字段名也不自动证明跨源口径相同。

##### 5. 迁移应该缩小变化面

保留规则函数，只替换输入适配层，再用受控样本测试。历史冻结样本应带版本与来源，新的线上结果另存，不覆盖旧证据。若某字段无法找到等价来源，应报告缺项，而不是补一个默认值继续观察。

本文仅支持自己的观察规则迁移，不提供旧站接口稳定性结论、自动备源或未授权读取方案。规则输出只是研究观察条件，不是买卖建议或成交承诺。

##### 6. FAQ

**Q：1. 值都为正，为什么还会映射错误？**

**A：** 正数检查只验证数值基本形态，不能验证列的语义；最新价与昨收都为正也可能被交换。

**Q：2. 真实两源价格不同就说明迁移失败吗？**

**A：** 不一定，先核代码、时点与口径。不同时间的真实观测不能按合成等值夹具直接比较。

**Q：3. 新接口没有旧规则需要的字段怎么办？**

**A：** 明确列缺项并停止依赖它的部分，不从相似字段或模型常识猜一个替代值。

##### 7. 小结

让规则输入的含义固定，再换适配器。受控语义夹具比“程序没报错”更能发现换位问题，但真实数据质量依旧需要独立检查。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-20_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第222行｜股票 API 一次查三个市场，怎样区分单个市场未授权与全局故障？

标题：港股接口没权限，为什么不该让整个自选股页面变空？

摘要：从整页异常处理的误导出发，展示三市场分组、身份核验和部分成功的表达方式。

正文：

**一句话回答：** 某个市场读不到，不等于所有市场都坏了；把身份、请求和状态按市场保存，才能同时保住有效资料与真实错误。

##### 1. 一张空白看板隐藏了哪些差异

同一页面有沪深、港股和美股时，统一try/except可能在一个请求失败后清空所有数据。读者看见空白，却不知道是无权限、网络超时还是根本没有尝试。用零填满失败区域，同样会把未知伪装成价格。

更清楚的做法是每组单独回答“请求了谁、核实了谁、得到了什么”。分组属于应用组织方式，不代表平台要求每市场换一份Key。

##### 2. 元数据与价格都不能只靠顺序猜

instruments按代码返回名称和交易所等资料，quotes返回相应快照。列表顺序不是身份保证，需要核代码集合、重复和缺项。遇到空资料时，模型不应该补公司名或猜价格。

| 情况 | 应有的结果 |
| --- | --- |
| A股样本正常 | 原值和实际时戳仍可见 |
| 港股样本403 | 保留该组权限标签 |
| 美股样本超时 | 标记本次请求未完成 |
| 单代码字段无效 | 列缺项，不冒充全量 |

即便几个样本都失败，也还没有证明全局服务故障。参数、账户、网络与特定窗口都可能分别影响请求，结论不能超出样本。

##### 3. 两个worker处理三个离线分组

下面故意让CN有人工价格、HK抛403、US抛超时。结果分别留在自己的键里，错误不会抹掉CN，也不会触发其他市场或账户的替代读取。

```python
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
GROUPS = {"CN":["600519.SH"],"HK":["00700.HK"],"US":["AAPL.US"]}

def group_read(market,symbols,metadata,quotes):
    try:
        instruments = metadata(symbols)
        by = {x["symbol"]:x for x in instruments}
        if len(by)!=len(instruments) or set(by)!=set(symbols):
            raise ValueError("元数据缺项重复或越界")
        if any(not by[s].get("name") or not by[s].get("exchange") for s in symbols):
            raise ValueError("身份字段不足")
        data = quotes(symbols)
        received = [x.get("symbol") for x in data]
        if len(set(received))!=len(received) or set(received)-set(symbols):
            raise ValueError("快照代码重复或越界")
        valid = []
        for x in data:
            if (x.get("last_price") is not None and isfinite(float(x["last_price"]))
                and float(x["last_price"])>0 and type(x.get("timestamp")) is int):
                valid.append({k:x[k] for k in ["symbol","last_price","timestamp"]})
        missing = sorted(set(symbols)-{x["symbol"] for x in valid})
        return {"market":market,"status":"observed" if not missing else "partial_or_invalid",
                "data":valid,"missing":missing}
    except Exception as exc:
        return {"market":market,"status":"permission_denied" if getattr(exc,"status_code",None)==403
                else "query_error","data":[],"error_type":type(exc).__name__}

class Forbidden(Exception): status_code = 403
calls = []
def meta(symbols):
    return [{"symbol":s,"name":"synthetic","exchange":"synthetic"} for s in symbols]
def price(symbols):
    calls.append(tuple(symbols))
    if symbols==GROUPS["HK"]: raise Forbidden()
    if symbols==GROUPS["US"]: raise TimeoutError()
    return [{"symbol":symbols[0],"last_price":100,"timestamp":1000}]
def one(item):
    market,symbols = item
    return group_read(market,symbols,meta,price)
with ThreadPoolExecutor(max_workers=2) as pool:
    results = dict(zip(GROUPS,pool.map(one,GROUPS.items())))
assert results["CN"]["status"]=="observed" and results["CN"]["data"]
assert results["HK"]["status"]=="permission_denied" and not results["HK"]["data"]
assert results["US"]["status"]=="query_error" and not results["US"]["data"]
assert len(calls)==3
print(results)
```

这些数据不是实际行情。并发完成只决定处理节奏，不会把不同时区与会话的观测变成同时价格；跨币种比较仍需另一套明确口径。

##### 4. 接真实客户端时继续保持隔离

Key由同一个本地受保护环境读取，各分组显式调用元数据和快照方法。max_retries=0是为了使例子的尝试数清楚，不是要求正式项目永远不重试。

```python
from quantdash import QuantDash
# GROUPS和group_read沿用前段。每个分组只用同一受保护环境Key，不换Key绕过拒绝。
def real_one(item):
    market,symbols = item
    with QuantDash(timeout=5,max_retries=0) as qd:
        return group_read(market,symbols,
            lambda values:qd.instruments.get(values),
            lambda values:qd.quotes.get(symbols=values))
with ThreadPoolExecutor(max_workers=2) as pool:
    actual = dict(zip(GROUPS,pool.map(real_one,GROUPS.items())))
# 每个分组独立保留状态与原观测时戳，不将成功价格补入失败分组。
print(actual)
```

真实权限和覆盖仍需核实。持久文件可以分市场保存安全字段、代码清单、观测时刻与错误类型，不保存Key，也不让错误文本带出认证资料。

##### 5. 看板应该怎样描述部分成功

可以直接说哪一组有观测、哪一组被拒绝、哪一组未完成。若展示缓存，标清它属于旧时点，不能用当前刷新时刻重新命名。这样既不误报全局故障，也不以部分成功掩盖缺口。

本文不支持任何403绕过，也不代表全部市场质量已通过。新鲜度、数量单位与会话状态要按各组证据进一步确认，不能由一次成功样本推及所有证券。

##### 6. FAQ

**Q：1. 为什么不把三市场都放进一个大请求？**

**A：** 某些接口可以接受混合代码，但应用仍需保留每组身份和失败边界。这里用分组让权限与网络错误更容易定位。

**Q：2. 一组失败时能先显示旧缓存吗？**

**A：** 可以按产品规则展示，但必须标明旧观测时间和缓存身份，不冒充本次新查询。

**Q：3. 全部样本失败，就确定是平台故障吗？**

**A：** 仍不能确定。需要排除参数、账户和网络等原因，并有独立证据支持更大范围的判断。

##### 7. 小结

保持分组结果的边界，页面才能同时表达有资料和没资料。有效观测不被错误清空，错误也不被有效观测掩盖。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-20_1300_D_csdn -->
#### CSDN

来源：Sheet2 第219行｜午间休市要不要让行情看板一直刷新？按数据用途切换请求频率

标题：午休与闭市的行情看板怎样切换请求策略？

摘要：用四个时钟和人工假日配置区分盘中、午休、闭市，分离页面刷新、快照请求和收盘日线。

正文：

**一句话回答：** 午休和闭市可以切换本地请求模式，但交易时段必须有独立配置；刷新间隔是应用规则，不是数据平台的更新频率或套餐承诺。

##### 1. 界面刷新不必每次都拉新行情

个人看板在午休反复请求相同市场，可能消耗本来留给盘中的预算。页面时钟继续更新、资料没有变化，往往又让读者误以为报价刚刷新。应该分开页面渲染、发出请求和行情实际观测三种时间。

本文只讨论沪深股票的本地示意时段，不把同一规则套到港股、美股或其他资产。休市日与临时安排需要独立核查，QuantDash快照或日线不是这里的交易日历来源。

##### 2. 用模式表达请求目的

盘中模式可以按应用选定间隔读少量自选股；午休模式可只刷新界面、停止本市场快照；闭市模式则保留最后观测及日期。收盘日线是另一个历史任务，不拿快照替代最终收盘，也不在每次屏幕刷新时重复运行。

| 模式 | 本例快照策略 | 必须展示什么 |
| --- | --- | --- |
| active | 允许按本地60秒间隔尝试 | 真实观测时戳与失败状态 |
| lunch | 不发新快照请求 | 午休配置及最后观测 |
| closed | 不继续盘中轮询 | 报告日与价格所属日 |
| calendar_unknown | 暂停自动请求 | 日历配置缺失 |

60秒是示例应用参数，不代表官方数据更新、允许调用频率或免费额度。真实间隔应结合任务用途、账户限制和已核实的资料频率选择。

##### 3. 四个离线时钟与假日覆盖

以下采用带时区时间，分别检查11:29、12:00、13:01与15:10。人工日历故意把另一天设为休会，用于验证覆盖优先；它不是对现实假日的声明。

```python
from datetime import datetime, time
from zoneinfo import ZoneInfo
CN = ZoneInfo("Asia/Shanghai")
# 示意配置：真实交易日、临时休会由独立核实资料维护。
CALENDAR = {"2024-01-08":True,"2024-01-09":False}

def policy(moment,calendar):
    if moment.tzinfo is None:
        raise ValueError("时钟必须带时区")
    local = moment.astimezone(CN)
    day = local.date().isoformat()
    if day not in calendar:
        return {"date":day,"mode":"calendar_unknown","request_quotes":False,"daily_candidate":False}
    if not calendar[day]:
        return {"date":day,"mode":"closed","request_quotes":False,"daily_candidate":False}
    clock = local.time().replace(tzinfo=None)
    active = time(9,30)<=clock<time(11,30) or time(13)<=clock<time(15)
    lunch = time(11,30)<=clock<time(13)
    return {"date":day,"mode":"active" if active else "lunch" if lunch else "closed",
            "request_quotes":active,"local_interval_seconds":60 if active else None,
            "daily_candidate":clock>=time(15,10)}

fixture = [datetime.fromisoformat("2024-01-08T"+s+"+08:00")
           for s in ["11:29:00","12:00:00","13:01:00","15:10:00"]]
rows = [policy(t,CALENDAR) for t in fixture]
assert [r["mode"] for r in rows]==["active","lunch","active","closed"]
assert sum(r["request_quotes"] for r in rows)==2
assert rows[-1]["daily_candidate"] is True
assert not policy(datetime.fromisoformat("2024-01-09T11:29:00+08:00"),CALENDAR)["request_quotes"]
assert policy(datetime.fromisoformat("2024-01-10T12:00:00+08:00"),CALENDAR)["mode"]=="calendar_unknown"
print(rows)
```

区间按左闭右开处理，11:30与15:00不再算作盘中。特殊会话若不同，应修改已核实配置，不是让程序从旧价格猜测。日历未知时暂停，也比默认为普通工作日更能暴露资料缺口。

##### 4. 快照调用受模式控制，日线独立处理

QuantDash快照可以按symbols读取，不需要为了确认休市就查询CN_Stock。下面只示范允许时的一次小请求；Key由QUANTDASH_API_KEY读取，代码没有创建任何真实日程。

```python
from quantdash import QuantDash
# moment由应用传入，calendar独立核查；不是接口返回的交易日历。
# 此段仅示范允许时查询一只，不创建定时器或后台任务。
moment = datetime.fromisoformat("2024-01-08T13:01:00+08:00")
choice = policy(moment,CALENDAR)
with QuantDash(max_retries=0) as qd:
    if choice["request_quotes"]:
        result = qd.quotes.get(symbols=["600519.SH"])
        print("returned",len(result))
# 历史收盘任务另用klines.get(period="1d",adjust=...,end_time=毫秒边界)。
# daily_candidate只是本地调度候选，先确认会话与日线已结束，并由账本防止重复。
```

日线任务可使用明确period、adjust及毫秒截止参数，并记录实际返回交易日。15:10只是本例的候选缓冲时点，不证明服务已经形成最终日线；是否完成需要真实会话和返回状态支持。

##### 5. 控制频率还需预算与执行账本

策略切换不等于总请求量已经受控。SDK内部重试、多个进程和健康探针都可能产生额外尝试。应分别记录计划轮次、实际尝试与成功结果；跨进程时还要有共同预算，而不是每个界面各自认为“只请求了一次”。

本文仅支持纯策略选择与一次调用示意，不提供交易日历、快照推送或自动调度服务。缓存展示必须保留原观测时刻，不能用当前时间给旧报价重新盖章。

##### 6. FAQ

**Q：1. 午休时看板一定要完全停止更新吗？**

**A：** 不一定。界面可以更新本地状态，但是否重新请求应按数据用途和预算配置，不能把页面刷新等同新行情。

**Q：2. 收盘后再查快照，就是最终日线了吗？**

**A：** 不是。快照与日线字段和时间含义不同，应独立查询并核实已结束的会话。

**Q：3. 周一到周五就能当作交易日吗？**

**A：** 不能替代完整日历，节假日和临时安排需要独立覆盖，未知时应明确显示配置不足。

##### 7. 小结

先决定当前要读什么，再决定何时发请求。模式、观测时间与预算分别记录，午休和闭市才不会消耗资源又制造“刚刚更新”的错觉。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=strategy&utm_source=csdn)

---

<!-- article:2026-12-20_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第205行｜行情从测试脚本搬到定时器后，怎样检查定时器到底读到了哪几只股票？

标题：定时行情脚本读了哪份自选清单：期望、装入与请求分开记录

摘要：用旧新清单夹具记录新增移除与加载时刻，配置未重载时不发送请求，指纹只含公开代码。

正文：

**一句话回答：** 自选清单更新后，应并列记录期望清单、进程已装入清单、实际请求代码和加载时刻；页面一直刷新不证明新配置已经生效。

##### 1. 改了文件，不代表改了正在运行的对象

测试脚本每次启动会读新JSON，放进守护进程后可能只在启动时加载一次。此后文件改了，页面时钟仍动，程序却继续请求旧股票。只记录“获取成功”，很难发现配置根本没有装入。

这里用本地清单指纹帮助比较，不声称QuantDash会推送自选变化，也不推断服务器有你的持仓。接口只接收传入的symbols，应用需要自己说明这些代码来自哪一版配置。

##### 2. 三份清单各有职责

期望清单来自最新需求，已加载清单来自运行对象，返回清单来自本次响应。比较前可以去重、排序，但前提是该任务把清单当集合；若顺序有语义，就不能套用这个规范化。

| 字段 | 证明的事实 |
| --- | --- |
| expected | 此次希望读取谁 |
| actual_request_symbols | 进程准备发送谁 |
| loaded_at | 配置何时装入进程 |
| requested_at | 本次请求时点 |
| returned_symbols | 服务实际返回谁 |
| missing | 请求清单中缺了谁 |

指纹只对公开代码清单计算，不包含Key、Cookie或完整环境，也不对凭证生成公开衍生标识。指纹相同只证明清单规范化后相同，不证明价格新鲜或权限完整。

##### 3. 旧清单与新清单的离线验收

下面旧配置中有000001.SZ，新配置移除它并加入601318.SH。旧进程被识别后不发请求；重新装入新配置，才调用一次人工快照并记录新的加载时刻。

```python
import re,json,hashlib
from datetime import datetime

def normalized(symbols):
    if not isinstance(symbols,list) or not symbols:
        raise ValueError("清单为空或类型错误")
    values = [s.strip().upper() for s in symbols if isinstance(s,str)]
    if len(values)!=len(symbols) or any(not re.fullmatch(r"[A-Z0-9]{1,12}\.(SH|SZ|HK|US)",s) for s in values):
        raise ValueError("代码格式无效")
    return sorted(set(values))

def fingerprint(symbols):
    return hashlib.sha256(json.dumps(normalized(symbols),separators=(",",":")).encode()).hexdigest()

class LoadedWatchlist:
    def __init__(self,symbols,loaded_at):
        self.symbols,self.loaded_at = normalized(symbols),loaded_at
    def run(self,expected,requested_at,fetch):
        desired = normalized(expected)
        base = {"expected":desired,"actual_request_symbols":self.symbols,
                "loaded_at":self.loaded_at,"requested_at":requested_at,
                "expected_fingerprint":fingerprint(desired),
                "loaded_fingerprint":fingerprint(self.symbols),
                "added":sorted(set(desired)-set(self.symbols)),
                "removed":sorted(set(self.symbols)-set(desired))}
        if desired!=self.symbols:
            return {**base,"status":"stale_configuration","request_sent":False}
        rows = fetch(self.symbols)
        returned = [r["symbol"] for r in rows]
        if len(set(returned))!=len(returned) or set(returned)-set(self.symbols):
            raise ValueError("快照身份重复或越界")
        return {**base,"status":"observed" if set(returned)==set(self.symbols) else "partial_return",
                "request_sent":True,"returned_symbols":sorted(returned),
                "missing":sorted(set(self.symbols)-set(returned))}

old = ["600519.SH","000001.SZ"]
new = ["600519.SH","601318.SH"]
calls = []
def fake(symbols):
    calls.append(list(symbols))
    return [{"symbol":s,"last_price":100,"synthetic":True} for s in symbols]
worker = LoadedWatchlist(old,"2024-01-08T09:00:00+08:00")
stale = worker.run(new,"2024-01-08T10:00:00+08:00",fake)
assert stale["status"]=="stale_configuration" and not calls
assert stale["added"]==["601318.SH"] and stale["removed"]==["000001.SZ"]
worker = LoadedWatchlist(new,"2024-01-08T10:01:00+08:00")
current = worker.run(new,"2024-01-08T10:02:00+08:00",fake)
assert current["request_sent"] and len(calls)==1
assert current["loaded_at"]!="2024-01-08T09:00:00+08:00"
assert fingerprint(new)==fingerprint(list(reversed(new)))
print(stale,current,sep="\n")
```

不要在比较之前将actual直接赋成expected，否则差异会被程序自己抹去。生产程序可选择阻止或明确允许旧版本运行，但必须记录这种选择，不能让用户误以为最新清单已经起效。

##### 4. 实际接口按装入的清单查询

QuantDash快照方法接受symbols，Key由QUANTDASH_API_KEY读取。包装检查配置差异后再调用，不需要查询全市场来猜自选股，也不需要把认证材料放入报告。

```python
from quantdash import QuantDash
# desired_config与loaded_config应来自各自已核实版本，不能在报告前偷改为同一变量。
desired_config = new
loaded_config = new
worker = LoadedWatchlist(loaded_config,"2024-01-08T10:01:00+08:00")
with QuantDash(max_retries=0) as qd:
    record = worker.run(desired_config,"2024-01-08T10:02:00+08:00",
                        lambda symbols:qd.quotes.get(symbols=symbols))
print(record)
# 时间为示意，真实程序用带时区的实际加载/请求时刻；不输出环境Key或其摘要。
```

返回缺代码时，配置可能已经正确装入，但数据或权限仍有缺项，因此需要partial_return而不是再次说“配置没更新”。同样，列表匹配也不能证明数值有效，价格与时间戳应由另一层检查。

##### 5. 运行记录应让变更生效时点可见

保存旧、新清单版本和进程加载时刻，能回答哪次请求开始用了新代码。定时器若每次启动新进程，也应在每次启动记录配置来源，而不是假设工作目录与测试时一样。

本文仅支持本地可观测性，不实现推送、持仓同步或真实日程创建。报告可以显示清单差异，但不能从一次成功响应推断整个定时流程一直正确。

##### 6. FAQ

**Q：1. 页面时间不断变化，为什么还可能查旧股票？**

**A：** 页面渲染与配置重载是不同动作。进程可能保留旧对象，需要记录实际装入清单和加载时刻。

**Q：2. 指纹不同就一定是行情接口错误吗？**

**A：** 不是。它首先说明公开清单有差异，应先核对配置来源，不把本地装载问题归给接口。

**Q：3. 请求清单正确，返回少一只怎么办？**

**A：** 保留请求与返回的区别，列缺项和真实错误，再排查权限与数据条件，不能伪造价格补齐。

##### 7. 小结

让配置变更留下可以对照的清单与时间。进程加载、实际请求和接口返回分开记录，成功日志才不会掩盖一个从未生效的新清单。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

### 第2篇 · 15:00

<!-- article:2026-12-20_1500_D_csdn -->
#### CSDN

来源：Sheet2 第223行｜采样周期改成十分钟后，如何估算个人股票脚本的请求预算？

标题：十分钟采样的股票脚本怎样估算请求预算？

摘要：用5只股票、两种人工分组和首轮短路区分计划动作、实际尝试、成功次数与返回记录。

正文：

**一句话回答：** 先分清股票数、报价动作、网络尝试和返回记录，再用班次轮数乘分组数估算；预算不是定价、配额或免费轮询保证。

##### 1. 每十分钟刷新，不是一个完整成本参数

5只自选股每十分钟更新一次，仍需知道每次怎么分组、每天运行多久、有没有重试及其他端点。股票数量、请求次数和返回行数不能当成同一个计数；一次成功也可能只返回部分代码。

当前定价页没有在本环境完成核实，因此本文不列任何套餐额度或价格。代码只使用自定的人工上限演示预算，真实分组必须依据当前账户与方法的已验证限制。

##### 2. 四种计数各有用途

| 计数 | 含义 | 不能替代什么 |
| --- | --- | --- |
| 自选数 | 计划中不同代码数量 | 请求次数 |
| 逻辑报价动作 | 一轮内每组调用一次 | 实际网络尝试 |
| 网络尝试 | 重试与请求真正发生的次数 | 成功条数 |
| 返回记录 | 实际获得的行 | 计划标的覆盖 |

本例班次从零时刻开始采样，结束边界不采样，所以每班轮数向上取整。若产品选择别的边界规则，应先改定义再改公式，不能为了凑整数把漏掉的一轮藏起来。

##### 3. 五只股票、两种分组和一次短路

人工班次为两个120分钟，周期600秒。cap=2时每轮3组，共72个报价动作；cap=5时每轮1组，共24个。改成60秒而分组不变，动作数变为720，但这不证明真实账户允许这样调用。

```python
from math import ceil

def budget(symbols,group_limit,interval_seconds,shift_minutes):
    if type(group_limit) is not int or group_limit<=0 or interval_seconds<=0:
        raise ValueError("分组与周期必须为正")
    symbols = list(dict.fromkeys(symbols))
    if not symbols or any(m<=0 for m in shift_minutes):
        raise ValueError("清单或班次无效")
    groups = [symbols[i:i+group_limit] for i in range(0,len(symbols),group_limit)]
    # 每个班次从0开始采样，结束边界不采样，故采用ceil。
    rounds = sum(ceil(m*60/interval_seconds) for m in shift_minutes)
    return {"symbols":symbols,"groups":groups,"rounds":rounds,
            "quote_actions":rounds*len(groups),
            "requested_symbol_occurrences":rounds*len(symbols)}

def simulate(plan,fail_first=False):
    attempts,successful_actions,received_rows = 0,0,0
    events = []
    for turn in range(plan["rounds"]):
        for group in plan["groups"]:
            attempts += 1
            if fail_first and attempts==1:
                events.append({"round":turn,"status":403,"symbols":group})
                return {"planned":plan["quote_actions"],"actual_attempts":attempts,
                        "successful_actions":successful_actions,"received_rows":received_rows,
                        "stopped":True,"events":events}
            successful_actions += 1
            received_rows += len(group)  # 仅人工模拟：真实返回可能缺代码。
    return {"planned":plan["quote_actions"],"actual_attempts":attempts,
            "successful_actions":successful_actions,"received_rows":received_rows,"stopped":False}
watch = ["600519.SH","000001.SZ","601318.SH","600000.SH","000858.SZ"]
# 两个各120分钟的人工班次；cap=2/5均为项目假设，非账户限制。
p2 = budget(watch,2,600,[120,120])
p5 = budget(watch,5,600,[120,120])
assert p2["rounds"]==24 and p2["quote_actions"]==72
assert p5["quote_actions"]==24 and p2["requested_symbol_occurrences"]==120
assert budget(watch,2,60,[120,120])["quote_actions"]==720
cut = simulate(p2,fail_first=True)
assert cut["planned"]==72 and cut["actual_attempts"]==1 and cut["received_rows"]==0
print({"groups_2":p2,"groups_5":p5,"early_stop":cut})
```

第一轮第一组403时，计划仍是72，实际只尝试1次，成功与返回行均为0。不能把计划动作写成已消耗，也不能因为停止早就声称剩余配额有多少；平台计费口径需要独立核实。

##### 4. SDK动作与网络尝试还可能不同

QuantDash的quotes.get接受代码列表，客户端按列表规模选择请求形式。这个分支规则是实现细节，不代表服务端授权上限。示例关闭内部重试，避免一条应用日志掩盖多次网络尝试。

```python
from quantdash import QuantDash
# 单次小组例子；group_limit必须先按当前账户/方法实际核实，不能照抄模拟上限。
plan = budget(watch,2,600,[120,120])
with QuantDash(max_retries=0) as qd:
    group = plan["groups"][0]
    rows = qd.quotes.get(symbols=group)
    print({"requested_symbols":group,"returned_rows":len(rows)})
# 日线另列账：klines.get每次、首次元数据读取、探针等都不在上述报价动作预算里。
```

真实系统还要单记日线、元数据、健康探针与重试。尤其K线DataFrame模式可能为名称解析触发额外元数据读取，不能只统计显眼的klines方法行。缓存命中、失败与不同端点也应按实际调用证据入账。

##### 5. 从估算到真实账本

可以先生成计划，再在每次尝试开始前记录本地编号，结束后记状态、耗时和行数。成功次数不能由返回行数反推，失败也不自动表示未计费。预算不足时暂停或缩小已授权任务，不能换Key绕过限制。

本文仅支持个人项目的计数估算，不提供当前价格、超限行为或免费额度承诺。页面刷新与新请求应分开，缓存展示保留旧观测时刻，避免视觉更新被当成新的有效行情。

##### 6. FAQ

**Q：1. 5只股票就是5次请求吗？**

**A：** 不一定。取决于方法和已核实分组方式，批量动作也可能内部拆分或重试，应看实际记录。

**Q：2. 十分钟周期可以保证不超配额吗？**

**A：** 不能。还要考虑运行时长、组数、其他端点和当前授权限制，本文没有给出真实额度。

**Q：3. 403后短路，为什么保留原计划数？**

**A：** 因为计划与执行是两种事实。并排保存才能知道任务为何没有按预期完成，而不是把未跑的动作算成成功。

##### 7. 小结

班次、轮数和分组能形成预算，但真实成本只能从尝试与平台口径核查。把计划、执行和返回分开，刷新频率就不再是一个掩盖细节的单参数。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-20_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第209行｜旧行情程序只认识中文字段，迁移时怎样只给 Excel 翻译而不影响计算？

标题：行情导出中文表头：只翻译展示副本，不改内部计算列

摘要：用合成close与prev_close检查独立标签和列名保留，真实日线派生上一根收盘另命名，不冒充原生字段。

正文：

**一句话回答：** 内部计算保留英文字段和各自语义，中文表头只在最后的展示副本生成；相近价格字段必须有不同标签，不能通过一轮全局重命名混为一列。

##### 1. 给Excel翻译，不该改变指标代码

旧程序可能面向习惯中文表头的使用者，但pandas规则已经依赖close等英文字段。若把主表直接rename，再送回计算链，公式可能找不到列；若把close和prev_close都翻成“收盘”，还会让读者无法区分价格来源。

解决方法是维护内部合同，再生成展示副本。这里是自建导出层，不是QuantDash官方Excel插件，不能声称接口会自动提供所有中文表头或外部软件兼容。

##### 2. 相似字段先解释，再决定中文名

QuantDash日线DataFrame有close、trade_date等字段；它不保证转换后一定包含prev_close。快照的prev_close与某根历史日线的close也不能不加核对就互换。

| 内部字段 | 本文展示语义 | 来源要求 |
| --- | --- | --- |
| close | 日线收盘价 | 请求的周期与复权 |
| prev_close | 夹具中明确提供的昨收参考 | 本例为人工基准 |
| previous_bar_close | 上一根日K收盘 | 本地按已排序序列计算 |
| change_fraction | 小数价格变化 | 指明分母与区间 |

不明确的字段可以保留英文并在旁车说明，不能为翻译完整而猜义。上一根返回bar也未必是前一自然日，尤其有休市或资料缺口时更应说明。

##### 3. 两个价格字段不能共用一个显示名

下面全为人工值，内部表保持close与prev_close，展示副本用两个不同中文标签。故意给二者同一标签时拒绝，避免Excel中出现同名价格列。

```python
import pandas as pd
from copy import deepcopy

def display_copy(frame,labels):
    if not set(labels).issubset(frame.columns):
        raise ValueError("mapping_has_unknown_field")
    target = [labels.get(c,c) for c in frame.columns]
    if len(set(target))!=len(target):
        raise ValueError("duplicate_display_label")
    return frame.rename(columns=labels).copy(deep=True)

# 人工样本：prev_close是此夹具明确提供的基准，不声称日线DataFrame必带它。
internal = pd.DataFrame([{"symbol":"SYN_A","trade_date":"2024-01-02","close":11.0,"prev_close":10.0},
                         {"symbol":"SYN_B","trade_date":"2024-01-02","close":21.0,"prev_close":20.0}])
original = internal.copy(deep=True)
internal["change_fraction"] = internal["close"]/internal["prev_close"]-1
labels = {"symbol":"标的代码","trade_date":"交易日期","close":"日线收盘价",
          "prev_close":"昨收参考（人工基准）","change_fraction":"价格变化（小数）"}
exported = display_copy(internal,labels)
assert set(original.columns).issubset(internal.columns)
assert internal["close"].equals(original["close"]) and internal["prev_close"].equals(original["prev_close"])
assert "close" in internal and "日线收盘价" not in internal
assert exported["日线收盘价"].equals(internal["close"])
bad = {**labels,"prev_close":"日线收盘价"}
try: display_copy(internal,bad);raise AssertionError("标签冲突本应拒绝")
except ValueError as exc: assert str(exc)=="duplicate_display_label"
manifest = {"synthetic":True,"calculation_columns":list(internal.columns),"display_mapping":labels,
            "prev_close_provenance":"synthetic explicit baseline"}
print(exported.to_string(index=False));print(manifest)
```

manifest保存计算列、映射与基准来源，便于接收者理解导出语义。它不证明真实数据许可或来源真实性，也不是把副本再送回计算的理由。

##### 4. 日线接入保留缺项与派生字段身份

实际接口例子显式不复权，并按timestamp排序。上一根日K收盘由shift生成，命名为previous_bar_close，不冒充API原生prev_close。第一行没有此前观测，保持NaN，不用零或当前价补齐。

```python
from quantdash import QuantDash
import numpy as np
with QuantDash(max_retries=0) as qd:
    frame = qd.klines.get("600519.SH",period="1d",count=30,adjust="none",to_dataframe=True)
if frame.empty or frame["trade_date"].duplicated().any(): raise ValueError("空日线或日期重复")
frame = frame.sort_values("timestamp").reset_index(drop=True)
frame["close"] = pd.to_numeric(frame["close"],errors="coerce")
if not np.isfinite(frame["close"]).all() or (frame["close"]<=0).any():raise ValueError("价格无效")
frame["previous_bar_close"] = frame["close"].shift(1)
frame["bar_change_fraction"] = frame["close"]/frame["previous_bar_close"]-1
view = display_copy(frame,{"close":"日线收盘价","previous_bar_close":"上一根日K收盘（本地计算）",
                           "bar_change_fraction":"相邻观测价格变化（小数）"})
# 实际要写Excel时只导出view副本；不得将view赋回计算主表。
# view.to_excel("display-only.xlsx",index=False) 需对应Excel写入依赖。
print(view.tail())
```

Key由QUANTDASH_API_KEY读取。实际导出Excel需要相应写入引擎与权限，本例没有执行落盘。日期、复权、币种和数量单位也应随导出元数据说明，中文表头不能替代这些合同。

##### 5. 展示层变化要能被独立审核

新增或修改中文名时，先看标签是否唯一、是否准确描述字段，再确认计算主表列名和值都没有改变。若确需重构内部字段，应另做版本化迁移，不能用“只是翻译”掩盖计算接口变化。

本文仅支持本地展示副本，不保证所有第三方表格软件兼容。数据共享和真实行情使用条件仍需独立核对，字段翻成中文并不会改变资料许可。

##### 6. FAQ

**Q：1. 为什么不直接给主表rename一次？**

**A：** 因为下游代码可能依赖内部合同。展示副本能让表头调整不改变原计算列与数值。

**Q：2. close和prev_close都写“收盘”行吗？**

**A：** 不应共用含糊标签，二者语义与时点可能不同，应分别说明来源和分母。

**Q：3. 上一根日K收盘就是快照昨收吗？**

**A：** 不自动相同。请求窗口、缺口、复权与字段定义可能不同，派生值应保留自己的名称与来源。

##### 7. 小结

计算用稳定的内部字段，阅读用清楚的展示标签。把副本、映射和来源分开保存，翻译才不会悄悄改动规则或混淆价格含义。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=tencent)

---
