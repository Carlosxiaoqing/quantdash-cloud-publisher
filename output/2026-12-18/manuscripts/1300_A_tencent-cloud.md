# Python盘后复盘报告：市场分布、自选趋势、风险规则与归档

**一句话回答：** 每日复盘可以拆成行情资格、市场分布、指数、自选、量能、趋势和风险规则，再同时保存Markdown与结构化记录；运行耗时要实测，不能预先保证三分钟。

## 1. 报告先定义回答什么

目标不是替读者判断买卖，而是稳定回答几个可核对的问题：有效样本上涨下跌分布如何，关注标的相对指数怎样，哪些标的满足演示放量或趋势条件，哪些触发了风险复核规则。数据取得、计算完成、通知发送各自有状态，不能把脚本结束等同于所有资料都已更新。

| 模块 | 输出 | 关键边界 |
| --- | --- | --- |
| 市场概况 | 涨跌家数、幅度阈值数量、金额字段合计 | 不是股票池完整性保证 |
| 指数 | 指定代码和前收盘变化 | 缺代码不能静默略过 |
| 自选 | 代码、价格、变化及观测日 | 跨市场分开解释 |
| 放量 | 当前量/前20根均量 | 单位与同日覆盖先核对 |
| 趋势 | 5/20/60均线和偏离度 | 仅研究状态，不预测价格 |
| 风险复核 | 连跌、区间回撤等演示规则 | 未触发不代表没有风险 |

## 2. 先建立可拒绝的行情入口

安装quantdash和pandas，Key只通过环境设置。以下公共函数与后续片段放在同一个文件。日线必须更新到上海报告日，空表、重复键、缺标的、非有限数和零前收盘会报错。这个保守条件可能排除停牌证券，应在报告中记录，而不是当成供应商故障。周末和休市日需另由可信交易日历控制。

```python
import pandas as pd
import math
from datetime import datetime
from zoneinfo import ZoneInfo

def checked_quotes(client, **kwargs):
    out = client.quotes.get(**kwargs).copy()
    if out.empty or out["symbol"].duplicated().any():
        raise ValueError("快照为空或证券重复")
    for col in ["last_price", "prev_close", "amount", "volume"]:
        out[col] = pd.to_numeric(out[col], errors="raise")
        if not out[col].map(math.isfinite).all():
            raise ValueError("快照非有限数: " + col)
    if (out[["last_price", "prev_close"]] <= 0).any().any():
        raise ValueError("无效现价或前收盘")
    requested = kwargs.get("symbols")
    if requested and set(requested) - set(out["symbol"]):
        raise ValueError("快照缺请求标的")
    out["observed_date"] = pd.to_datetime(out["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    expected = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")
    cn = out["symbol"].str.endswith((".SH", ".SZ", ".BJ"))
    if not out.loc[cn, "observed_date"].eq(expected).all():
        raise ValueError("A股快照不是报告目标日，先核交易日/停牌/覆盖")
    return out

def checked_klines(client, symbols, **kwargs):
    frames = client.klines.batch(symbols, **kwargs)
    if set(symbols) - set(frames):
        raise ValueError("日线批量缺标的")
    target = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")
    result = {}
    for sym, frame in frames.items():
        one = frame.sort_values("trade_date").reset_index(drop=True).copy()
        if one.empty or one["trade_date"].duplicated().any() or str(one["trade_date"].iloc[-1])[:10] != target:
            raise ValueError("日线日期不完整或未更新到目标日: " + sym)
        for field in ["open", "close", "high", "low", "volume"]:
            one[field] = pd.to_numeric(one[field], errors="raise")
            if not one[field].map(math.isfinite).all():
                raise ValueError("日线数值不完整")
        if (one["close"] <= 0).any() or (one["volume"] < 0).any():
            raise ValueError("日线价格/数量无效")
        result[sym] = one
    return result
```

客户端金额、数量列存在不等于已核实所有市场的单位。下面金额展示只是原字段除1e8的缩放，不把它叫人民币亿元。确认具体单位后再改显示标签，跨市场金额不能直接相加。

## 3. 有效股票样本的涨跌分布

±0.1%定义本例平盘带，±9.5%只作大幅变化筛选，不是涨跌停识别。涨跌停需要当时标的限价和交易规则，不能以主板常见幅度套全部股票。分母是实际通过资格检查的返回样本，不冒充全市场固定数量。



```python
from quantdash import QuantDash

qd = QuantDash()

all_cn = checked_quotes(qd, universes="CN_Stock", to_dataframe=True)

all_cn["change_pct"] = (all_cn["last_price"] - all_cn["prev_close"]) / all_cn["prev_close"]

total = len(all_cn)
up = len(all_cn[all_cn["change_pct"] > 0.001])
down = len(all_cn[all_cn["change_pct"] < -0.001])
flat = total - up - down
large_up = len(all_cn[all_cn["change_pct"] > 0.095])
large_down = len(all_cn[all_cn["change_pct"] < -0.095])
total_amount = all_cn["amount"].sum()

print("=" * 50)
print("【市场概况】")
print(f"  总标的: {total} 只")
print(f"  上涨: {up} 只 ({up/total:.1%})")
print(f"  下跌: {down} 只 ({down/total:.1%})")
print(f"  平盘: {flat} 只")
print(f"  涨幅>9.5%: {large_up} 只")
print(f"  跌幅>9.5%: {large_down} 只")
print(f"  全市场成交额: {total_amount/1e8:.0f} 原字段/1e8")

if up > down * 1.5:
    print(f"  → 今日普涨，{up/total:.0%} 的股票收红")
elif down > up * 1.5:
    print(f"  → 今日普跌，{down/total:.0%} 的股票收绿")
else:
    print(f"  → 今日涨跌参半，市场分化")
```



## 4. 指数作为独立参照

保留上证、深证、创业板、沪深300和中证500代码。请求返回缺项时公共入口会拒绝，避免一份看似完整的报告少掉指数。变化使用有效前收盘作分母，不能拿指数点位和股票价格比较绝对高低。



```python
from quantdash import QuantDash

qd = QuantDash()

indices = {
    "上证指数": "000001.SH",
    "深证成指": "399001.SZ",
    "创业板指": "399006.SZ",
    "沪深300": "000300.SH",
    "中证500": "000905.SH",
}

index_symbols = list(indices.values())
quotes = checked_quotes(qd, symbols=index_symbols, to_dataframe=True)

print("\n【指数表现】")
for name, sym in indices.items():
    row = quotes[quotes["symbol"] == sym]
    if row.empty:
        continue
    price = row["last_price"].values[0]
    prev = row["prev_close"].values[0]
    chg = (price - prev) / prev
    arrow = "↑" if chg > 0 else ("↓" if chg < 0 else "→")
    print(f"  {name}: {price:.2f}  {arrow} {chg:+.2%}")
```



## 5. 自选清单与跨市场标记

自选中的AAPL.US保留为跨市场例子，但上海收盘时美股会话不同，必须单列观测日期和币种理解。涨跌超过±3%仅用醒目标记，金额缩放也不使不同币种可比。实际盘后报告应把不同市场分区展示，不将它们称为同一交易日排名。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

my_watchlist = [
    "600519.SH",  # 贵州茅台
    "000001.SZ",  # 平安银行
    "300750.SZ",  # 宁德时代
    "002594.SZ",  # 比亚迪
    "601318.SH",  # 中国平安
    "000858.SZ",  # 五粮液
    "600036.SH",  # 招商银行
    "AAPL.US",    # 苹果
]

quotes = checked_quotes(qd, symbols=my_watchlist, to_dataframe=True)
quotes["change_pct"] = (quotes["last_price"] - quotes["prev_close"]) / quotes["prev_close"]
quotes = quotes.sort_values("change_pct", ascending=False)

print("\n【自选股表现】")
for _, row in quotes.iterrows():
    sym = row["symbol"]
    price = row["last_price"]
    chg = row["change_pct"]
    amount = row["amount"]
    tag = "🔴" if chg > 0.03 else ("🟢" if chg < -0.03 else "  ")
    print(f"  {tag} {sym:>12s}  {price:>10.2f}  {chg:>+7.2%}  成交额 {amount/1e8:.1f}原字段/1e8")
```



## 6. 放量只比较同一日线数量口径

取21根日线，最新一根与此前20根比较，避免当前量进入基准，也避免未经核实就把快照量与日线量混算。至少21根才计算；量比>1.8是演示阈值，不表示资金身份或后续方向。若均量为零，本例不会发出放量结论。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

my_watchlist = [
    "600519.SH", "000001.SZ", "300750.SZ", "002594.SZ",
    "601318.SH", "000858.SZ", "600036.SH",
]

klines = checked_klines(qd,
    my_watchlist, period="1d", count=21,
    adjust="forward", to_dataframe=True, show_progress=True,
)

today_quotes = checked_quotes(qd, symbols=my_watchlist, to_dataframe=True)

print("\n【放量异动】")
alerts = []
for sym, kdf in klines.items():
    if len(kdf) < 21:
        continue
    avg_vol = kdf["volume"].iloc[-21:-1].mean()
    today_row = today_quotes[today_quotes["symbol"] == sym]
    if today_row.empty:
        continue
    today_vol = kdf["volume"].iloc[-1]
    vol_ratio = today_vol / avg_vol if avg_vol > 0 else 0

    if vol_ratio > 1.8:
        chg = (today_row["last_price"].values[0] - today_row["prev_close"].values[0]) / today_row["prev_close"].values[0]
        alerts.append({
            "symbol": sym,
            "vol_ratio": vol_ratio,
            "change_pct": chg,
        })

if alerts:
    alerts.sort(key=lambda x: x["vol_ratio"], reverse=True)
    for a in alerts:
        direction = "放量上涨" if a["change_pct"] > 0.01 else ("放量下跌" if a["change_pct"] < -0.01 else "放量横盘")
        print(f"  ⚠️  {a['symbol']}  量比={a['vol_ratio']:.1f}x  涨跌={a['change_pct']:+.2%}  → {direction}")
else:
    print("  今日自选股无明显放量")
```



## 7. 均线排列和价格偏离

5、20、60根均线使用同一调整口径，80根用于预热。多空排列是这组关系的标签，不是交易建议。价格偏离MA20写成百分数，跨除权事件或样本不足时应先复核数据，不把缺结果填成空头。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

my_watchlist = [
    "600519.SH", "000001.SZ", "300750.SZ", "002594.SZ",
    "601318.SH", "000858.SZ", "600036.SH",
]

klines = checked_klines(qd,
    my_watchlist, period="1d", count=80,
    adjust="forward", to_dataframe=True, show_progress=True,
)

print("\n【趋势状态】")
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    if len(kdf) < 60:
        continue

    ma5 = kdf["close"].rolling(5).mean().iloc[-1]
    ma20 = kdf["close"].rolling(20).mean().iloc[-1]
    ma60 = kdf["close"].rolling(60).mean().iloc[-1]
    close = kdf["close"].iloc[-1]

    if ma5 > ma20 > ma60:
        status = "📈 多头排列"
    elif ma5 < ma20 < ma60:
        status = "📉 空头排列"
    elif close > ma20:
        status = "↗️  偏强（价格在20日线上方）"
    else:
        status = "↘️  偏弱（价格在20日线下方）"

    # 距离20日线的偏离度
    deviation = (close - ma20) / ma20 * 100

    print(f"  {sym:>12s}  {status}  偏离MA20: {deviation:+.1f}%")
```



## 8. 风险规则保留可解释窗口

近5个收益间隔需要6个收盘，近20个间隔需要21个收盘；与20根最高价相比的回撤是窗口高点回撤，不是完整持仓损益。-0.5%、-8%、-15%、-10%均是示例阈值，不能把“未触发”写成安全。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

my_watchlist = [
    "600519.SH", "000001.SZ", "300750.SZ", "002594.SZ",
    "601318.SH", "000858.SZ", "600036.SH",
]

klines = checked_klines(qd,
    my_watchlist, period="1d", count=30,
    adjust="forward", to_dataframe=True, show_progress=True,
)

print("\n【风险提示】")
has_warning = False

for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    if len(kdf) < 10:
        continue

    warnings = []

    recent_5d = kdf.tail(6)
    down_days = (recent_5d["close"].pct_change().dropna() < -0.005).sum()
    if down_days >= 4:
        warnings.append(f"近5天有{down_days}天下跌")

    ret_5d = kdf["close"].iloc[-1] / kdf["close"].iloc[-6] - 1 if len(kdf) >= 6 else 0
    if ret_5d < -0.08:
        warnings.append(f"近5日跌幅 {ret_5d:.1%}")

    ret_20d = kdf["close"].iloc[-1] / kdf["close"].iloc[-21] - 1 if len(kdf) >= 21 else 0
    if ret_20d < -0.15:
        warnings.append(f"近20日跌幅 {ret_20d:.1%}")

    high_20d = kdf["high"].iloc[-20:].max()
    drawdown = kdf["close"].iloc[-1] / high_20d - 1
    if drawdown < -0.10:
        warnings.append(f"较20日高点回撤 {drawdown:.1%}")

    if warnings:
        has_warning = True
        print(f"  🚨 {sym}: {'; '.join(warnings)}")

if not has_warning:
    print("  ✅ 自选股未触发演示阈值（不等于没有风险）信号")
```



## 9. 组合成完整Markdown报告

下面整合函数沿用同一公共校验入口，固定A股自选列表，保存上海日期文件。趋势模块是MA5与MA20的简化关系，独立60日模块可按需要并入，不能把两者标签混作同一指标。组合报告同时检查收盘是否突破此前20根最高价或跌破最低价，基准排除当前根；这只是明确窗口的新高低定义，不等于所有历史新高低。报告中仍需披露数据时间与排除情况；生成耗时取决于权限、请求和网络，没有新的实测时间。



```python
# daily_review.py
import json
from datetime import datetime
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

MY_WATCHLIST = [
    "600519.SH", "000001.SZ", "300750.SZ", "002594.SZ",
    "601318.SH", "000858.SZ", "600036.SH",
]

INDICES = {
    "上证指数": "000001.SH",
    "深证成指": "399001.SZ",
    "创业板指": "399006.SZ",
}

def generate_report():
    lines = []
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    lines.append(f"# 每日复盘报告 {now.strftime('%Y-%m-%d %H:%M')}")
    lines.append("")

    # === 市场概况 ===
    all_cn = checked_quotes(qd, universes="CN_Stock", to_dataframe=True)
    all_cn["change_pct"] = (all_cn["last_price"] - all_cn["prev_close"]) / all_cn["prev_close"]

    total = len(all_cn)
    up = len(all_cn[all_cn["change_pct"] > 0.001])
    down = len(all_cn[all_cn["change_pct"] < -0.001])
    large_up = len(all_cn[all_cn["change_pct"] > 0.095])
    large_down = len(all_cn[all_cn["change_pct"] < -0.095])
    total_amount = all_cn["amount"].sum()

    lines.append("## 市场概况")
    lines.append(f"- 上涨 {up} 只 ({up/total:.0%}) | 下跌 {down} 只 ({down/total:.0%})")
    lines.append(f"- 涨幅>9.5% {large_up} 只 | 跌幅>9.5% {large_down} 只")
    lines.append(f"- 全市场成交额: {total_amount/1e8:.0f} 原字段/1e8")
    lines.append("")

    # === 指数 ===
    idx_quotes = checked_quotes(qd, symbols=list(INDICES.values()), to_dataframe=True)
    lines.append("## 指数表现")
    for name, sym in INDICES.items():
        row = idx_quotes[idx_quotes["symbol"] == sym]
        if row.empty:
            continue
        chg = (row["last_price"].values[0] - row["prev_close"].values[0]) / row["prev_close"].values[0]
        lines.append(f"- {name}: {row['last_price'].values[0]:.2f} ({chg:+.2%})")
    lines.append("")

    # === 自选股 ===
    wl_quotes = checked_quotes(qd, symbols=MY_WATCHLIST, to_dataframe=True)
    wl_quotes["change_pct"] = (wl_quotes["last_price"] - wl_quotes["prev_close"]) / wl_quotes["prev_close"]
    wl_quotes = wl_quotes.sort_values("change_pct", ascending=False)

    lines.append("## 自选股表现")
    for _, row in wl_quotes.iterrows():
        lines.append(f"- {row['symbol']}  {row['last_price']:.2f}  {row['change_pct']:+.2%}")
    lines.append("")

    # === 趋势 & 放量 ===
    klines_data = checked_klines(qd,
        MY_WATCHLIST, period="1d", count=60,
        adjust="forward", to_dataframe=True,
    )

    lines.append("## 趋势 & 异动")
    for sym, kdf in klines_data.items():
        kdf = kdf.sort_values("trade_date").reset_index(drop=True)
        if len(kdf) < 21:
            continue

        ma5 = kdf["close"].rolling(5).mean().iloc[-1]
        ma20 = kdf["close"].rolling(20).mean().iloc[-1]
        trend = "多头" if ma5 > ma20 else "空头"

        avg_vol = kdf["volume"].iloc[-21:-1].mean()
        today_vol = kdf["volume"].iloc[-1]
        vol_ratio = today_vol / avg_vol if avg_vol > 0 else 1
        vol_tag = f" ⚠放量{vol_ratio:.1f}x" if vol_ratio > 1.8 else ""

        prior_high = kdf["high"].iloc[-21:-1].max()
        prior_low = kdf["low"].iloc[-21:-1].min()
        extreme = (" 收盘突破此前20根最高价" if kdf["close"].iloc[-1] > prior_high else
                   " 收盘跌破此前20根最低价" if kdf["close"].iloc[-1] < prior_low else "")
        lines.append(f"- {sym}: {trend}{vol_tag}{extreme}")
    lines.append("")

    # === 风险提示 ===
    lines.append("## 风险提示")
    risk_count = 0
    for sym, kdf in klines_data.items():
        kdf = kdf.sort_values("trade_date").reset_index(drop=True)
        if len(kdf) < 21:
            continue
        ret_5d = kdf["close"].iloc[-1] / kdf["close"].iloc[-6] - 1
        high_20d = kdf["high"].iloc[-20:].max()
        dd = kdf["close"].iloc[-1] / high_20d - 1
        if ret_5d < -0.08 or dd < -0.10:
            lines.append(f"- 🚨 {sym}: 5日{ret_5d:+.1%}, 回撤{dd:.1%}")
            risk_count += 1
    if risk_count == 0:
        lines.append("- ✅ 未触发演示阈值（不等于没有风险）")

    return "\n".join(lines)


report = generate_report()
print(report)

filename = f"review_{datetime.now(ZoneInfo("Asia/Shanghai")).strftime('%Y%m%d')}.md"
with open(filename, "w", encoding="utf-8") as f:
    f.write(report)
print(f"\n已保存到 {filename}")
```



## 10. 由读者自行配置运行时机

以下只是文本配置样例，本教程没有创建任何任务。星期一到星期五不等于交易日；15:05也不保证所有数据已更新。实际入口还需交易日历、数据就绪检查、失败日志和重跑去重，不能每次失败都重复推送。



```text
# 每个交易日 15:05 自动执行（收盘后 5 分钟，等数据更新）
5 15 * * 1-5 cd /path/to/project && uv run python daily_review.py >> review.log 2>&1
```





```bash
# 加到 ~/.zshrc 或 ~/.bashrc
```



## 11. 可选通知与结构化长期记录

通知属于额外出站动作，只有自己配置服务并核对其当前合同后才执行。下面保留消息接口示例，不声称免费额度或保证送达，不展示真实SendKey或Webhook。建议先生成并归档一次report，再将同一内容传入通知函数，避免再次取数形成不同版本。



```python
import requests

def send_to_wechat(title: str, content: str, sendkey: str):
    url = f"https://sctapi.ftqq.com/{sendkey}.send"
    data = {"title": title, "desp": content}
    resp = requests.post(url, data=data, timeout=15)
    print(f"推送结果: {resp.json()}")

report = generate_report()
send_to_wechat(
    title=f"复盘 {datetime.now(ZoneInfo("Asia/Shanghai")).strftime('%m/%d')}",
    content=report,
    sendkey="your-sendkey-here",
)
```





```python
import requests
import json

def send_to_dingtalk(content: str, webhook_url: str):
    data = {
        "msgtype": "markdown",
        "markdown": {
            "title": "每日复盘",
            "text": content,
        },
    }
    resp = requests.post(webhook_url, json=data, timeout=15)
    print(f"推送结果: {resp.json()}")

report = generate_report()
send_to_dingtalk(report, webhook_url="https://oapi.dingtalk.com/robot/send?access_token=xxx")
```



结构化保存包括日期、样本家数、幅度筛选和自选记录，字段名使用large_up/large_down防止被误读成真实涨跌停。跨月分析可统计涨跌分布和自选相对变化，但自选增删、停牌与覆盖变化也应同时登记，不能仅凭名单中的持续下跌推导是否应剔除。



```python
import json
from datetime import datetime

def save_structured_data(all_cn, wl_quotes, klines_data):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d")

    data = {
        "date": today,
        "market": {
            "total": len(all_cn),
            "up": int((all_cn["change_pct"] > 0.001).sum()),
            "down": int((all_cn["change_pct"] < -0.001).sum()),
            "large_up": int((all_cn["change_pct"] > 0.095).sum()),
            "large_down": int((all_cn["change_pct"] < -0.095).sum()),
            "total_amount": float(all_cn["amount"].sum()),
        },
        "watchlist": wl_quotes[["symbol", "last_price", "change_pct"]].to_dict("records"),
    }

    filename = f"data_{today}.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"结构化数据已保存到 {filename}")
```



## 12. 小结

把请求、数据就绪、统计、文件与通知分开验收，复盘才可长期对账。示例保留市场、指数、自选、量能、趋势和风险模块，删除未经执行的速度承诺；QuantDash在这里负责数据入口，本地规则负责计算，二者都不保证研究结论或交易收益。

## 13. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
