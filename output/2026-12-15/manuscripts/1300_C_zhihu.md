# 分时均价和放量信号能说明什么？用Python厘清分钟数据口径

**一句话回答：** 想看今天的走势，和想回看过去多天的分钟数据，是两个问题。intraday与历史1m接口分别处理它们；拿到数据之后，均价、量能和振幅还取决于排序、单位和样本截止时间。

## 1. 当日分时与历史分钟线

当日分时不应被当成任意长度的历史库，历史分钟K线也未必正好按日整段返回。应先定义所需日期与频率，再确认最新bar是否完成、返回记录属于哪个市场交易时段。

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

运行环境配置quantdash与API Key，示例不写真实凭据。1/5/15/30/60分钟是材料列出的频率，当前市场和历史权限还须核对，不是所有市场自动共享同一覆盖。

## 3. 累计量价均价近似

```python
df = qd.klines.intraday("600519.SH", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)

typical = (df["high"] + df["low"] + df["close"]) / 3
df["vwap"] = (typical * df["volume"]).cumsum() / df["volume"].cumsum().where(lambda x: x > 0)

print(df[["trade_time", "close", "vwap"]].tail(10).to_string(index=False))
```

常见黄色均价线并没有唯一实现。下面用每根bar的典型价和成交股数求累计加权，属于可解释的近似；它不含逐笔价格分布，也不能证明真实资金流向。若改用成交额，先统一amount与volume的单位。

没有成交时，加权均价没有定义，不应填一个真实0价。若把公式扩展到多日，累计窗口要每天重置；否则得到的是跨日累计量价，而不再是当天均价线。

## 4. 观察量能异常

```python
avg_vol = df["volume"].mean()
spikes = df[df["volume"] > avg_vol * 3]     # 成交量超过均值 3 倍
print("放量时段：")
print(spikes[["trade_time", "close", "volume"]].to_string(index=False))
```

超过均值3倍只是一个定义。盘中样本尚未完成、开收盘量本就较大，因此应说明基准取到哪里。回看全天再给早盘打标签，可以用于事后统计，却不能冒充早盘已经知道的实时信号。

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

首根开盘到当前价格的变化，和行情软件常见的昨收涨跌幅不是同一基准。首尾值读取前要确认有数据，开盘值必须为正；停牌、缺失和未完整交易日都需要单列。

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

多证券分时是字典而非一张自动对齐的总表，先检查每只的时间和字段。组合示例用当前涨幅、成交额缩小范围，再看末5根是否比之前更放量；命中条件不意味着接下来必然继续拉升。

不足30条和基准量为零的对象应保留缺项原因。末5条也未必等于5分钟：周期变长或数据断档时，真实跨度随之改变。命名指标时要区分bar数量与自然时间。

## 7. FAQ

**Q：1. 最新一根分时一定已经完整吗？**

**A：** 不一定。“最新”表示观察到的记录，不必然是已结束区间；更新时间和bar边界要从实际接口语义确认。

**Q：2. 为什么不能把当日分时当长历史？**

**A：** intraday针对当日场景，跨日回看应选择历史分钟方法并核对深度。相似列名不会让两个接口的覆盖变成一样。

**Q：3. A股分时能力等于港美也相同吗？**

**A：** 不能作这种推断。应分别核对各市场可用的分钟、日线和历史范围，并把无权限与不支持区分记录。

**Q：4. 能从一分钟K线还原每笔成交吗？**

**A：** 无法。bar的高低收与总量没有逐笔顺序，不能恢复所有成交事件，更不能由触价判断自己的委托一定成交。

## 8. 小结

分时图好看不等于含义清楚。明确当日还是历史、近似还是真实成交均价、当前观察还是事后标签，才能让一段盘中代码得到可复核的解释。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
