# Python日内分时分析：VWAP单位、时段量分布和无未来异动检测

**一句话回答：** 分时分析能描述一天内的量价分布、VWAP和波动节奏，但单位、会话、完整性与信息时点必须先验收，不能由分钟bar推断主力身份或真实成交路径。

## 1. 当日分时与历史分钟分开

QuantDash的intraday面向当日分时，客户端列出1m/5m/15m/30m/60m；历史分钟另用klines.get及相应权限。A股连续交易通常有240个交易分钟，但实际bar数量受停牌、会话、聚合边界和覆盖影响，不保证固定240条。图表、VWAP、时段占比和波动分析都建立在实际收到的观测上，不填造缺失bar。

先安装quantdash、pandas及绘图库，在自己的环境设置Key。公共函数从原始返回检查amount确实存在，防止转换时把缺列补零；空、重复、混日与非有限数据会停止。VWAP另外要求读者核实量额单位并提供换算，不能默认为金额除数量就一定得到价格。



```python
import pandas as pd
import math
import os
from zoneinfo import ZoneInfo

def minute_frame(raw, symbol):
    if "amount" not in raw or len({len(v) for v in raw.values()}) != 1:
        raise ValueError("缺原始amount或列长不同")
    out = pd.DataFrame(raw).sort_values("timestamp").reset_index(drop=True)
    if out.empty or out["timestamp"].duplicated().any():
        raise ValueError("分钟样本为空或时间重复")
    for field in ["open", "high", "low", "close", "volume", "amount"]:
        out[field] = pd.to_numeric(out[field], errors="raise")
        if not out[field].map(math.isfinite).all():
            raise ValueError("分钟数值缺失或非有限")
    if (out[["open", "high", "low", "close"]] <= 0).any().any() or (out[["volume", "amount"]] < 0).any().any():
        raise ValueError("分钟价格或量额无效")
    times = pd.to_datetime(out["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai")
    if times.dt.date.nunique() != 1:
        raise ValueError("当日分时样本混合多个交易日")
    out["trade_time"] = times.dt.strftime("%Y-%m-%d %H:%M:%S")
    out["symbol"] = symbol
    return out

def get_minutes(client, symbol, **kwargs):
    kwargs.pop("to_dataframe", None)
    return minute_frame(client.klines.intraday(symbol, to_dataframe=False, **kwargs), symbol)

def get_minutes_batch(client, symbols, **kwargs):
    kwargs.pop("to_dataframe", None)
    data = client.klines.intraday_batch(symbols, to_dataframe=False, **kwargs)
    if set(symbols)-set(data):
        raise ValueError("分时批量缺标的")
    return {sym: minute_frame(raw, sym) for sym, raw in data.items()}

def vwap_ratio(amount, volume):
    # 由读者核实字段单位后设置换算，SDK没有替本例确认这个合同。
    vf = float(os.environ["EXAMPLE_VOLUME_MULTIPLIER"])
    af = float(os.environ["EXAMPLE_AMOUNT_MULTIPLIER"])
    if not all(math.isfinite(x) and x > 0 for x in [vf, af]):
        raise ValueError("单位换算必须为正有限数")
    if hasattr(volume, "where"):
        return amount*af / (volume*vf).where(volume > 0)
    return amount*af/(volume*vf) if volume > 0 else float("nan")
```



## 2. 获取、批量观察并画图

保留600519.SH的1m示例及三只股票的5m批量。批量返回按代码分表，缺证券不能静默略过。图中横轴为观测序号，不能拿连续序号解释午休中真实经过时间；需要真实时间间隔时另用trade_time轴。



```python
from quantdash import QuantDash

qd = QuantDash()

df = get_minutes(qd,
    "600519.SH",
    period="1m",
    to_dataframe=True,
)

df = df.sort_values("trade_time").reset_index(drop=True)
print(f"数据量: {len(df)} 条")
print(df[["trade_time", "open", "high", "low", "close", "volume", "amount"]].head(10))
```





```python
symbols = ["600519.SH", "000001.SZ", "300750.SZ"]

intraday_data = get_minutes_batch(qd,
    symbols,
    period="5m",
    to_dataframe=True,
    show_progress=True,
)

for sym, idf in intraday_data.items():
    print(f"{sym}: {len(idf)} 条 5 分钟线")
```





```python
import pandas as pd
import matplotlib.pyplot as plt
from quantdash import QuantDash

qd = QuantDash()

df = get_minutes(qd, "600519.SH", period="1m", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)
```





```python
ax1.plot(df.index, df["close"], color="#1f77b4", linewidth=1)
ax1.set_ylabel("价格")
ax1.set_title("600519.SH 分时走势")
ax1.grid(True, alpha=0.3)

ax2.bar(df.index, df["volume"], color="#2ca02c", alpha=0.6, width=0.8)
ax2.set_ylabel("成交量")
ax2.set_xlabel("分钟序号")

plt.tight_layout()
plt.savefig("intraday_chart.png", dpi=150)
plt.show()
```



## 3. VWAP的单位条件和用途

只有amount换算成对应货币、volume换算成对应证券数量后，累计金额/累计数量才与报价同量纲。示例使用EXAMPLE_AMOUNT_MULTIPLIER与EXAMPLE_VOLUME_MULTIPLIER作为读者自定义配置，未确认时不填默认1。累计量为零处保留NaN，不宣告VWAP为0。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

df = get_minutes(qd, "600519.SH", period="1m", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)

df["cum_amount"] = df["amount"].cumsum()
df["cum_volume"] = df["volume"].cumsum()
df["vwap"] = vwap_ratio(df["cum_amount"], df["cum_volume"])

print(f"当日 VWAP: {df['vwap'].iloc[-1]:.2f}")
print(f"最新价:    {df['close'].iloc[-1]:.2f}")
print(f"偏离度:    {(df['close'].iloc[-1] / df['vwap'].iloc[-1] - 1) * 100:.2f}%")

print("\nVWAP 走势（每 30 分钟）:")
print(df.iloc[::30][["trade_time", "close", "vwap"]].to_string(index=False))
```



| 用途 | 可以解释的内容 | 不能自动保证 |
| --- | --- | --- |
| 执行基准 | 在同窗口同单位比较成交均价 | 低于VWAP不等于最优执行 |
| 相对位置 | 当前价在累计基准上方或下方 | 不证明支撑、阻力或反弹 |
| 研究特征 | 可纳入明确时点的模型 | 不等于可独立买卖信号 |
| 拆单参考 | 作为执行目标的一部分 | 不保证成交或跟踪误差 |

## 4. 成交量分布与跨证券观察

先计算当日各bar量占比，再比较三只股票首尾30m观测。总量为零不作除法，尚未收盘时“尾部bar”不等于收盘前30分钟。开头和尾部聚合口径需要实际会话确认，不能把少数观测当成完整日。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

df = get_minutes(qd, "600519.SH", period="5m", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)

df["trade_time_str"] = df["trade_time"].astype(str)

total_vol = df["volume"].sum()
if total_vol <= 0:
    raise ValueError("总量为零，不能计算占比")
df["vol_pct"] = df["volume"] / total_vol * 100

print("=== 各时段成交量占比 ===")
for _, row in df.iterrows():
    bar = "█" * int(row["vol_pct"] * 2)
    print(f"{row['trade_time_str'][-8:]}  {row['vol_pct']:5.1f}%  {bar}")
```





```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ"]

intraday_data = get_minutes_batch(qd, symbols, period="30m", to_dataframe=True)

for sym, idf in intraday_data.items():
    idf = idf.sort_values("trade_time").reset_index(drop=True)
    total = idf["volume"].sum()
    if total <= 0:
        print(sym, "总量为零，未计算时段占比"); continue
    idf["vol_pct"] = idf["volume"] / total * 100

    first_30min = idf["vol_pct"].iloc[0] if len(idf) > 0 else 0
    last_30min = idf["vol_pct"].iloc[-1] if len(idf) > 0 else 0

    print(f"{sym}: 首30min={first_30min:.1f}%  尾30min={last_30min:.1f}%  "
          f"首尾合计={first_30min + last_30min:.1f}%")
```



量的集中只说明该样本的分布，不能推出某机构进场。做“比往常异常”需要多日同会话、同口径的基线，而非单日占比本身。

## 5. 滚动波动率是尺度约定

5m收益的6根滚动标准差乘sqrt(48)只是按典型48个5m间隔缩放的日尺度近似，不是年化，也不自动适用缺bar或特殊会话。它使用已观测收盘变化，不能重建单根内部波动路径。Top20%按当天已有值排序，盘后描述与实时门槛必须分开。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

df = get_minutes(qd, "600519.SH", period="5m", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)

df["ret"] = df["close"].pct_change(fill_method=None)

df["minute_index"] = range(len(df))

df["rolling_vol"] = df["ret"].rolling(6).std() * np.sqrt(48)

print("=== 日内波动率变化 ===")
print(df[["trade_time", "close", "ret", "rolling_vol"]].dropna().to_string(index=False))

high_vol_periods = df[df["rolling_vol"] > df["rolling_vol"].quantile(0.8)].copy()
print(f"\n高波动时段 (Top 20%): {len(high_vol_periods)} 个 5 分钟 bar")
if not high_vol_periods.empty:
    print(high_vol_periods[["trade_time", "close", "rolling_vol"]].to_string(index=False))
```



## 6. 上午与下午收益的描述

按09:30–11:30和13:00–15:00的时刻筛选，避免漏掉15:00边界。实际bar时间代表开始还是结束要核对；样本未完整时只能叫已观察区间收益。上午上涨下午回落是单日模式，不说明“上午动量、下午反转”已经得到统计证明。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

df = get_minutes(qd, "600519.SH", period="1m", to_dataframe=True)
df = df.sort_values("trade_time").reset_index(drop=True)

df["trade_time_str"] = df["trade_time"].astype(str)

clock = pd.to_datetime(df["trade_time"]).dt.hour*60 + pd.to_datetime(df["trade_time"]).dt.minute
morning = df[clock.between(570, 690)].copy()
afternoon = df[clock.between(780, 900)].copy()

if not morning.empty and not afternoon.empty:
    morning_ret = morning["close"].iloc[-1] / morning["open"].iloc[0] - 1
    afternoon_ret = afternoon["close"].iloc[-1] / afternoon["open"].iloc[0] - 1
    full_day_ret = df["close"].iloc[-1] / df["open"].iloc[0] - 1

    print(f"上午收益: {morning_ret:+.4f} ({morning_ret*100:+.2f}%)")
    print(f"下午收益: {afternoon_ret:+.4f} ({afternoon_ret*100:+.2f}%)")
    print(f"全天收益: {full_day_ret:+.4f} ({full_day_ret*100:+.2f}%)")

    if morning_ret > 0 and afternoon_ret < 0:
        print("→ 今日呈现上午涨、下午回落的模式")
    elif morning_ret < 0 and afternoon_ret > 0:
        print("→ 今日呈现上午跌、下午反弹的模式")
    elif morning_ret > 0 and afternoon_ret > 0:
        print("→ 今日上下午均上涨，趋势延续")
    else:
        print("→ 今日上下午均下跌")
```



## 7. VWAP偏离的多证券排列

保持完整自选列表，金额和数量换算后再算偏离。正负只表示相对统计基准的位置，不是估值高低或买入机会。缺完整窗口、零量或无效VWAP应列为不可计算，而不是伪造零偏离。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

watchlist = [
    "600519.SH", "000001.SZ", "601318.SH", "300750.SZ",
    "002594.SZ", "000858.SZ", "601012.SH", "600036.SH",
]

intraday_data = get_minutes_batch(qd,
    watchlist,
    period="1m",
    to_dataframe=True,
    show_progress=True,
)

vwap_results = []
for sym, idf in intraday_data.items():
    idf = idf.sort_values("trade_time").reset_index(drop=True)
    if len(idf) < 10:
        continue

    cum_amount = idf["amount"].sum()
    cum_volume = idf["volume"].sum()
    vwap = vwap_ratio(cum_amount, cum_volume)
    if not math.isfinite(vwap) or vwap <= 0:
        continue

    last_price = idf["close"].iloc[-1]
    deviation = (last_price / vwap - 1) * 100 if vwap > 0 else 0

    vwap_results.append({
        "symbol": sym,
        "last_price": last_price,
        "vwap": round(vwap, 2),
        "deviation_pct": round(deviation, 2),
    })

if not vwap_results:
    raise ValueError("没有可计算VWAP的样本")
vwap_df = pd.DataFrame(vwap_results).sort_values("deviation_pct")

print("=== VWAP 偏离度排行 ===")
print("正值高于VWAP，负值低于VWAP；不是估值贵便宜判断")
print(vwap_df.to_string(index=False))
```



## 8. 放量检测避免使用未来数据

当前bar只与此前已出现的最多20根均量比较，至少5根预热；不使用整日平均量去判定早盘实时异动。3倍是研究阈值，所选时段本身有季节性，实际应用应加入同会话多日对照。分钟bar放量不能识别“大单”或成交买卖方向。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def detect_volume_spike(symbol: str, threshold: float = 3.0) -> list:
    df = get_minutes(qd, symbol, period="5m", to_dataframe=True)
    df = df.sort_values("trade_time").reset_index(drop=True)

    if len(df) < 5:
        return []

    df["prior_avg"] = df["volume"].shift(1).rolling(20, min_periods=5).mean()
    spikes = []

    for _, row in df.iterrows():
        avg_vol = row["prior_avg"]
        if avg_vol > 0 and row["volume"] > avg_vol * threshold:
            ret = (row["close"] - row["open"]) / row["open"] * 100 if row["open"] > 0 else 0
            spikes.append({
                "time": str(row["trade_time"]),
                "volume": row["volume"],
                "vol_ratio": round(row["volume"] / avg_vol, 1),
                "bar_return": f"{ret:+.2f}%",
                "close": row["close"],
            })

    return spikes

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ"]

for sym in symbols:
    spikes = detect_volume_spike(sym, threshold=3.0)
    if spikes:
        print(f"\n[{sym}] 检测到 {len(spikes)} 次放量异动:")
        for s in spikes:
            print(f"  {s['time']} | 量比={s['vol_ratio']}x | 涨跌={s['bar_return']} | 价格={s['close']}")
    else:
        print(f"\n[{sym}] 今日无明显放量异动")
```



## 9. 归档当日分时与读取历史分钟

收盘后由读者自行保存原返回和参数，本示例没有创建任务。文件按证券与上海日期归档，完整性、重复版本及许可需要另外管理；仅有两三周样本不能保证某种回归概率稳定。历史接口取1000根5m只是请求条件，不是固定天数或账户覆盖保证。



```python
import json
from datetime import datetime
from quantdash import QuantDash

qd = QuantDash()

def save_daily_intraday(symbols: list, period: str = "5m"):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d")

    intraday_data = get_minutes_batch(qd,
        symbols, period=period, to_dataframe=True, show_progress=True,
    )

    for sym, idf in intraday_data.items():
        filename = f"intraday_{sym.replace('.', '_')}_{today}.csv"
        idf.to_csv(filename, index=False)
        print(f"已保存 {filename} ({len(idf)} 条)")

save_daily_intraday(["600519.SH", "000001.SZ", "300750.SZ"])
```





```python
df_5m = qd.klines.get(
    "600519.SH",
    period="5m",
    count=1000,
    adjust="forward",
    to_dataframe=True,
)
print(f"历史 5 分钟线: {len(df_5m)} 条")
print(f"起始: {df_5m['trade_time'].min()}")
print(f"截止: {df_5m['trade_time'].max()}")
```



## 10. 局限与小结

| 限制 | 处理要求 |
| --- | --- |
| 数据规模 | 100只、约240bar、250日约600万观测只是规模估算 |
| 噪声与短样本 | 多日样本、样本外和会话条件分别审查 |
| 会话边界 | 午休、集合竞价、收盘、部分bar需定义 |
| 成本和约束 | A股T+1、手续费、滑点及可成交性另建模 |
| 可观察范围 | 分时不是逐笔成交，不等于完整委托信息 |

从当日获取、图形、VWAP、时段占比、波动、动量、偏离到归档，各模块都能单独验收。细粒度数据增加的是观测维度，不会自动消除不确定性，也不产生收益承诺。本文代码未联网执行或回测实测。

## 11. 参考

- [QuantDash SDK 0.1.0分时及历史K线](https://pypi.org/project/quantdash/0.1.0/)
