# Python当日分时分析：VWAP近似、放量与批量扫描

**一句话回答：** intraday用于当日分钟走势，get(period="1m")用于历史分钟线。按时间排序后，可以研究近似VWAP、量能异常和日内振幅，再将快照候选与批量分时连接。

## 1. 当日分时与历史分钟线

两类接口都可能带trade_time，但应用边界不同：当日分时回答今天从开盘到观察时点的走势，历史分钟接口可跨日取样。取到最新一分钟也不代表该bar已完整，应核对时间戳、更新节奏与市场覆盖。

## 2. 单证券与不同周期

```python
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.intraday("600519.SH", to_dataframe=True)
print(df[["symbol", "name", "trade_time", "open", "high", "low", "close", "volume"]].tail())
```

```python
df5 = qd.klines.intraday("600519.SH", period="5m", to_dataframe=True)
```

示例依赖quantdash，客户端读取QUANTDASH_API_KEY。材料列出的周期为1m、5m、15m、30m、60m，实际支持范围按市场与当前版本确认，不能由方法名推断港美也有相同分钟深度。

## 3. 累计量价均价近似

```python
df = qd.klines.intraday("600519.SH", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)

typical = (df["high"] + df["low"] + df["close"]) / 3
df["vwap"] = (typical * df["volume"]).cumsum() / df["volume"].cumsum().where(lambda x: x > 0)

print(df[["trade_time", "close", "vwap"]].tail(10).to_string(index=False))
```

用高低收均值乘成交量再累计，是bar级VWAP近似，不等于逐笔真实成交均价。如果amount与volume单位匹配且都有效，可另研究成交额/成交量口径，但不能混用字段或把价格高于均价解释成已知买方净流入。

累计成交量为零时分母不应参与计算，代码用缺值表达未定义；不是把没有成交当成均价为0。跨日历史数据若沿用同一公式，应按交易日分别累计，不能把昨日日末均价滚入今日。

## 4. 观察量能异常

```python
avg_vol = df["volume"].mean()
spikes = df[df["volume"] > avg_vol * 3]     # 成交量超过均值 3 倍
print("放量时段：")
print(spikes[["trade_time", "close", "volume"]].to_string(index=False))
```

这里将截至当前样本的平均量作基准，超过3倍标为量能异常。样本随观察时间增长，早期事件的基准也会变；历史在线回测应只用事件时点前可见的均值，不能让全天数据提前参与。

## 5. 当日收益与振幅

```python
if df.empty or not df["open"].iloc[0] > 0:
    raise ValueError("分时为空或开盘基准无效")
open_price = df["open"].iloc[0]
last = df["close"].iloc[-1]
high = df["high"].max()
low = df["low"].min()

print(f"日内涨跌: {(last/open_price-1):.2%}")
print(f"日内振幅: {(high-low)/open_price:.2%}")
```

日内收益和振幅都用当天首个bar的开盘作分母，和“相对昨收”不是同一指标。数据为空、开盘非正或不完整交易日应先处理，再读首尾行。

## 6. 批量与快照粗筛的组合

```python
dfs = qd.klines.intraday_batch(["600519.SH", "000001.SZ", "601318.SH"], to_dataframe=True)
for sym, d in dfs.items():
    d = d.sort_values("trade_time")
    if d.empty:
        print(f"{sym}: 分时数据不足")
        continue
    print(f"{sym}: {len(d)} 条分钟线，最新价 {d['close'].iloc[-1]}")
```

```python
# 1. 全 A 行情，先按涨幅和成交额粗筛
q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
q = q[q["prev_close"] > 0].copy()
q["change_pct"] = (q["last_price"] - q["prev_close"]) / q["prev_close"]
cand = q[(q["change_pct"] > 0.03) & (q["amount"] > 3e8)]["symbol"].tolist()[:100]

# 2. 取分时，看最近 5 分钟量能是否明显放大
dfs = qd.klines.intraday_batch(cand, to_dataframe=True)
hot = []
for sym, d in dfs.items():
    d = d.sort_values("trade_time")
    if len(d) < 30:
        continue
    recent = d["volume"].iloc[-5:].mean()
    base = d["volume"].iloc[:-5].mean()
    if base > 0 and recent > base * 2:
        hot.append({"symbol": sym, "vol_ratio": round(recent / base, 2)})

print(sorted(hot, key=lambda x: -x["vol_ratio"])[:20])
```

批量返回按symbol映射，先确认各表非空和有序。扫描器先以当前涨幅3%、金额3亿元粗筛最多100只，再比较最近5根平均量与更早样本均量；这是当前状态研究，不是完整涨幅路径或买点识别。

均量为零时不计算量比，历史少于30条时跳过；最好另记为什么跳过，而不是当作没有异常。最近5根只有在默认1m且无缺失时才接近5分钟，若换成5m周期就变成5个bar，不能继续称为5分钟。

## 7. FAQ

**Q：1. 当日分时覆盖到什么时候？**

**A：** 它面向当日交易时段，实际可见范围截至数据更新时间；最新bar可能未完成，需按当前接口语义核对。

**Q：2. intraday与历史1m接口怎样选择？**

**A：** 盘中观察用当日分时更直接，跨多日研究用get的分钟周期并明确历史范围、交易日和权限。

**Q：3. 分钟覆盖能否直接套到所有市场？**

**A：** 不能。材料主要围绕A股分钟能力，其他市场支持周期与深度应按当前说明和实际权限确认。

**Q：4. 分时数据是不是逐笔tick？**

**A：** 不是。分钟bar压缩了区间信息，不能还原逐笔成交、买卖方向和内部顺序，也不能据此保证订单执行。

## 8. 小结

单只、周期、近似均价、量能与批量扫描组成了分时分析链。先确认时间和数据边界，再解释每个指标；bar级信息不应被放大成逐笔事实或确定交易信号。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
