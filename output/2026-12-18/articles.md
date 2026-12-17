# QuantDash 2026-12-18 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-18_1300_A_csdn -->
#### CSDN

来源：Sheet2 第200行｜同一批日线下周重跑结果变了：怎样为 Python 研究冻结样本？

标题：Python日线研究怎样复现：冻结请求、内容摘要与逐行差异

摘要：固定600519.SH历史窗口的请求与本地数据版本，用人工双快照检验哈希和差异，区分本地冻结与服务端修订保证。

正文：

**一句话回答：** 想复现一次日线研究，要同时冻结请求条件、原始返回和解释口径；保存一个脚本，不能保证下周取到同一份价格。

##### 1. 先分清哪一层发生了变化

研究结果不同，可能是选股逻辑改了，也可能只是默认截止日期前移、复权基准变化、缺失数据补齐，或者依赖版本改变。把这些情况都归到“数据不稳定”，后续无法定位责任。这里把输入分成三层：请求描述说明想取什么，数据文件保留当时拿到什么，清单记录用什么规则解释这份文件。三层都固定，才有可比较的研究输入。

“冻结”是本地归档行为，不是把服务器上的历史行情锁住。即使同样调用 `klines.get`，后续返回也可能发生修订。研究程序应优先读取已批准样本，只有明确开展更新审查时才重新请求，不能在每次运行中悄悄刷新底层文件。

##### 2. 请求参数不能留给默认值

QuantDash 的单标的日线入口接受 `symbol`、`period`、`adjust`、`count`、毫秒起止时间。固定历史窗口仍要检查实际返回的最早和最晚时间，不能因为设置了起止就认定没有截断。示例用不复权日线减少基准解释歧义；若研究需要前复权，应明确改为 `forward`，把选择写进清单，保留该次返回，不把下一次相同参数的响应视作不可变版本。

| 清单项目 | 必须保留的内容 | 解决的问题 |
| --- | --- | --- |
| 标的与周期 | 完整代码、`1d` | 防止切换成其他市场或分钟线 |
| 价格调整 | `none/forward/backward` | 区分原始价格与调整口径 |
| 时间边界 | 时区、起止毫秒、返回首尾 | 识别日期偏移和窗口截断 |
| 返回结构 | 列名、行数、缺失处理规则 | 避免列转换悄悄改变样本 |
| 环境 | SDK版本、拉取时刻 | 区分实现变化和内容变化 |
| 内容摘要 | 规范化规则与SHA-256 | 给两次输入建立可核对身份 |

##### 3. 用人工双快照验证差异链路

下面先不用API。两份数据只修改一根收盘价，预期内容摘要和逐行差异同时变化。这验证的是本地程序设计，不是任何一只股票发生过该修订。代码拒绝重复时间键、不同列长以及NaN/无穷数；直接对重复键建字典，会在摘要前就丢掉冲突。

```python
import hashlib
import json
import math
from pathlib import Path
from copy import deepcopy

COLUMNS = ["timestamp", "open", "high", "low", "close", "volume", "amount"]

def canonical(payload):
    lengths = {len(payload[c]) for c in COLUMNS}
    if len(lengths) != 1 or not payload["timestamp"]:
        raise ValueError("列长度不一致或没有样本")
    rows = [dict(zip(COLUMNS, values)) for values in zip(*(payload[c] for c in COLUMNS))]
    if any(not isinstance(r["timestamp"], int) for r in rows):
        raise ValueError("timestamp必须是整数毫秒")
    if len({r["timestamp"] for r in rows}) != len(rows):
        raise ValueError("时间键重复，先排查再冻结")
    for r in rows:
        if not all(math.isfinite(float(r[c])) for c in COLUMNS):
            raise ValueError("不能冻结非有限数")
    return sorted(rows, key=lambda r: r["timestamp"])

def digest(rows):
    raw = json.dumps(rows, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()

def freeze(folder, payload, request, metadata):
    rows = canonical(payload)
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=False)
    manifest = {"request": request, "metadata": metadata,
                "columns": COLUMNS, "rows": len(rows), "data_sha256": digest(rows)}
    (path / "rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    (path / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return rows, manifest

def compare(left, right):
    a = {r["timestamp"]: r for r in left}
    b = {r["timestamp"]: r for r in right}
    return {"added": sorted(b.keys() - a.keys()), "removed": sorted(a.keys() - b.keys()),
            "changed": [{"timestamp": t, "before": a[t], "after": b[t]}
                        for t in sorted(a.keys() & b.keys()) if a[t] != b[t]]}

# 人工数据，不是真实行情；目录已存在时应显式换一个新目录。
first = {"timestamp": [1704150000000, 1704236400000],
         "open": [10.0, 10.2], "high": [10.4, 10.5], "low": [9.9, 10.1],
         "close": [10.2, 10.3], "volume": [100, 120], "amount": [1020, 1236]}
second = deepcopy(first)
second["close"][1] = 10.35
left = canonical(first)
right = canonical(second)
assert digest(left) != digest(right)
assert len(compare(left, right)["changed"]) == 1
print(json.dumps(compare(left, right), ensure_ascii=False, indent=2))
```

这里固定列顺序并按时间排序，是为了剔除无关的行顺序变化。JSON里的 `10` 和 `10.0` 仍可能形成不同字节；若以后新增数值归一化规则，应给规则加版本，而不是静默改变旧清单的摘要。SHA-256只能证明按既定规则得到相同内容，不代表行情正确、供应商没有漏行，或文件具备对外分发许可。

##### 4. 再把有权限的真实请求接入归档

安装依赖后由读者在自己的环境运行；API Key通过 `QUANTDASH_API_KEY` 配置，不写入清单、文件名或日志。SDK版本读取安装包元信息，而非手填一个自认为“当前”的版本。时间窗口明确用上海时区，避免机器部署到UTC环境后边界变化。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from importlib.metadata import version
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
request = {"symbol": "600519.SH", "period": "1d", "adjust": "none", "count": 1000,
           "start_time": int(datetime(2024, 1, 2, tzinfo=zone).timestamp() * 1000),
           "end_time": int(datetime(2024, 1, 10, 23, 59, 59, 999000, tzinfo=zone).timestamp() * 1000)}
with QuantDash() as qd:
    raw = qd.klines.get(**request)
metadata = {"retrieved_at": datetime.now(zone).isoformat(),
            "sdk_version": version("quantdash"), "request_timezone": "Asia/Shanghai"}
# 与上一段函数放在同一文件；使用新的目录，禁止覆盖既有样本。
# rows, manifest = freeze("sample-20240102-20240110-v1", raw, request, metadata)
```

示例没有自动覆盖旧目录。归档成功后，研究脚本应从 `rows.json` 读取，并重新计算摘要与 `manifest.json` 对照。若记录数触及请求上限，应先缩小窗口核对覆盖，再冻结。接口成功返回和研究样本完整是两个不同验收条件。

##### 5. 重跑报告要解释“哪里变了”

读两份清单时先比请求和规范化规则，条件不同就标为不可直接对照；条件相同再比内容摘要。摘要一致可以跳过逐行展开；摘要不同则输出新增、删除和字段变动，保留修改前后的整行。不要把新增日期和历史修订混成一个“差异数量”。

缺失交易日也需要解释：停牌、休市、权限不足、请求截断都可能造成不同现象。本例不内置交易日历，也不自动填充缺日。需要严格覆盖时，应另外输入经过核对的目标交易日集合，对预期集合与实际集合求差。保留旧版本并标记哪份获准进入研究，比直接覆盖后再寻找原因可靠。

##### 6. FAQ

**Q：1. 保存前复权数据，就能永久复现前复权算法吗？**

**A：** 保存这次返回可复现使用该份输入的计算，但不等于掌握服务端完整调整算法。要同时记录请求口径和返回内容，重新取数应作为新版本审查。

**Q：2. 两个摘要相同，能证明收益结果也一定相同吗？**

**A：** 只能约束被冻结的输入。代码、依赖、舍入、随机种子和交易假设改变仍会影响结果，研究清单应把这些另外登记。

**Q：3. 文件可以随文章直接公开给别人吗？**

**A：** 本地归档和对外分发是不同权限。摘要不产生授权，真实数据是否可以共享需按实际许可核对；教程可以使用明确标注的人工样例。

##### 7. 小结

把固定窗口转成显式请求，把收到的内容存成独立版本，再让差异报告解释变化，才形成可审查的样本链。这个流程控制本地输入，不承诺服务器历史数据永不修订，也不替代样本覆盖检查。

##### 8. 参考

- [QuantDash SDK 0.1.0发布包与接口实现](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第154行｜我用 Python 自动生成每日复盘报告，每天收盘后 3 分钟出结果

标题：Python盘后复盘报告：市场分布、自选趋势、风险规则与归档

摘要：完整拆解盘后复盘脚本，校验行情后生成市场、指数、自选、量能和风险模块，保留文本调度及可选通知示例。

正文：

**一句话回答：** 每日复盘可以拆成行情资格、市场分布、指数、自选、量能、趋势和风险规则，再同时保存Markdown与结构化记录；运行耗时要实测，不能预先保证三分钟。

##### 1. 报告先定义回答什么

目标不是替读者判断买卖，而是稳定回答几个可核对的问题：有效样本上涨下跌分布如何，关注标的相对指数怎样，哪些标的满足演示放量或趋势条件，哪些触发了风险复核规则。数据取得、计算完成、通知发送各自有状态，不能把脚本结束等同于所有资料都已更新。

| 模块 | 输出 | 关键边界 |
| --- | --- | --- |
| 市场概况 | 涨跌家数、幅度阈值数量、金额字段合计 | 不是股票池完整性保证 |
| 指数 | 指定代码和前收盘变化 | 缺代码不能静默略过 |
| 自选 | 代码、价格、变化及观测日 | 跨市场分开解释 |
| 放量 | 当前量/前20根均量 | 单位与同日覆盖先核对 |
| 趋势 | 5/20/60均线和偏离度 | 仅研究状态，不预测价格 |
| 风险复核 | 连跌、区间回撤等演示规则 | 未触发不代表没有风险 |

##### 2. 先建立可拒绝的行情入口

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

##### 3. 有效股票样本的涨跌分布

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



##### 4. 指数作为独立参照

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



##### 5. 自选清单与跨市场标记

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



##### 6. 放量只比较同一日线数量口径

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



##### 7. 均线排列和价格偏离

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



##### 8. 风险规则保留可解释窗口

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



##### 9. 组合成完整Markdown报告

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



##### 10. 由读者自行配置运行时机

以下只是文本配置样例，本教程没有创建任何任务。星期一到星期五不等于交易日；15:05也不保证所有数据已更新。实际入口还需交易日历、数据就绪检查、失败日志和重跑去重，不能每次失败都重复推送。



```text
# 每个交易日 15:05 自动执行（收盘后 5 分钟，等数据更新）
5 15 * * 1-5 cd /path/to/project && uv run python daily_review.py >> review.log 2>&1
```





```bash
# 加到 ~/.zshrc 或 ~/.bashrc
```



##### 11. 可选通知与结构化长期记录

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



##### 12. 小结

把请求、数据就绪、统计、文件与通知分开验收，复盘才可长期对账。示例保留市场、指数、自选、量能、趋势和风险模块，删除未经执行的速度承诺；QuantDash在这里负责数据入口，本地规则负责计算，二者都不保证研究结论或交易收益。

##### 13. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第200行｜同一批日线下周重跑结果变了：怎样为 Python 研究冻结样本？

标题：同一份日线研究为什么下周变了？先证明你用的是同一份样本

摘要：从复现条件判断开始，分开固定窗口、数据版本和研究环境，给出人工改值验收与真实请求归档接线。

正文：

**一句话回答：** 两次跑同一个Python文件，不等于做了同一项研究；先证明输入样本没变，再比较结果才有意义。

##### 1. 为什么“脚本没改”仍然不够

设想一个研究笔记写着“取最近一千根日线”。下周打开笔记，最近的截止日期已经改变；即使一行策略代码也没动，实际研究对象也不同。另一个容易混淆的情况是历史窗口固定，但前复权基准、缺失记录或某个价格被更新了。我们需要的是能回答“当时究竟使用了什么”的证据，而不是一次接口调用看起来正常。

可复现性至少包含三个问题：窗口和口径是不是同一套，拿到的每一行是不是同一份，运行这些行的程序环境是否相同。本文只解决前两项并登记环境版本；不会用一个内容摘要替代完整的实验管理。这里说的冻结是保留本地文件，服务端并没有因此获得一个可查询的不可变历史版本号。

##### 2. 在重新请求之前，先定义比较对象

对于 `600519.SH` 的一个固定历史区间，记录完整代码、日线周期、调整方式以及上海时区转换出的起止毫秒。还要登记 `count`，因为数量约束可能让看似宽阔的区间只返回其中一部分。不能从“响应非空”跳到“区间完整”。真实覆盖需依据返回首尾及经过核实的交易日集合检查，缺失不自动按上一日价格补平。

下面这张表说明两次结果不同时应先查哪一层，而不是立即把差异归因于策略。

| 观察到的变化 | 优先核对 | 处理方式 |
| --- | --- | --- |
| 只多了最近日期 | 是否用了相对窗口 | 新样本版本，不能直接称同窗重跑 |
| 历史某一日变价 | 调整标签与历史修订 | 输出前后字段，保留两版 |
| 股票或日期变少 | 覆盖、权限、截断 | 列出缺项，暂缓研究结论 |
| 摘要没变但结果不同 | 研究代码和环境 | 样本之外继续定位 |

##### 3. 一根收盘价改变，应留下什么痕迹

先构造两份只有一处不同的人工日线，完全不需要调用行情。规范化流程只接受同长度列、整数时间键和有限数，重复键立即报错。按时间排序后计算内容摘要，再以时间键展开字段差异。输出应该能让人定位是哪一行变了，而不是只显示“文件不一致”。

```python
import hashlib
import json
import math
from pathlib import Path
from copy import deepcopy

COLUMNS = ["timestamp", "open", "high", "low", "close", "volume", "amount"]

def canonical(payload):
    lengths = {len(payload[c]) for c in COLUMNS}
    if len(lengths) != 1 or not payload["timestamp"]:
        raise ValueError("列长度不一致或没有样本")
    rows = [dict(zip(COLUMNS, values)) for values in zip(*(payload[c] for c in COLUMNS))]
    if any(not isinstance(r["timestamp"], int) for r in rows):
        raise ValueError("timestamp必须是整数毫秒")
    if len({r["timestamp"] for r in rows}) != len(rows):
        raise ValueError("时间键重复，先排查再冻结")
    for r in rows:
        if not all(math.isfinite(float(r[c])) for c in COLUMNS):
            raise ValueError("不能冻结非有限数")
    return sorted(rows, key=lambda r: r["timestamp"])

def digest(rows):
    raw = json.dumps(rows, sort_keys=True, ensure_ascii=False,
                     separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()

def freeze(folder, payload, request, metadata):
    rows = canonical(payload)
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=False)
    manifest = {"request": request, "metadata": metadata,
                "columns": COLUMNS, "rows": len(rows), "data_sha256": digest(rows)}
    (path / "rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    (path / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return rows, manifest

def compare(left, right):
    a = {r["timestamp"]: r for r in left}
    b = {r["timestamp"]: r for r in right}
    return {"added": sorted(b.keys() - a.keys()), "removed": sorted(a.keys() - b.keys()),
            "changed": [{"timestamp": t, "before": a[t], "after": b[t]}
                        for t in sorted(a.keys() & b.keys()) if a[t] != b[t]]}

# 人工数据，不是真实行情；目录已存在时应显式换一个新目录。
first = {"timestamp": [1704150000000, 1704236400000],
         "open": [10.0, 10.2], "high": [10.4, 10.5], "low": [9.9, 10.1],
         "close": [10.2, 10.3], "volume": [100, 120], "amount": [1020, 1236]}
second = deepcopy(first)
second["close"][1] = 10.35
left = canonical(first)
right = canonical(second)
assert digest(left) != digest(right)
assert len(compare(left, right)["changed"]) == 1
print(json.dumps(compare(left, right), ensure_ascii=False, indent=2))
```

这段示例没有声称发生过真实价格修订。两个断言表达了程序验收条件，读者可以在离线环境自行验证。排序会排除行顺序噪声，却没有自动消除数字表示差异；一旦把 `10.0` 改为字符串或改变舍入规则，摘要也可能变化。因此清单还需记录规范化规则版本，规则升级不要覆盖以前的身份。

##### 4. 有账户权限时，怎样保存一次真实输入

QuantDash的客户端接受明确的周期、调整类型和毫秒边界，能够把请求写成可审查对象。默认返回是列式字典，正好可以在DataFrame转换前保留。下面仅展示读者自行取数的接线方式，Key从环境读取，采样时间和SDK安装版本另存元信息。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from importlib.metadata import version
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
request = {"symbol": "600519.SH", "period": "1d", "adjust": "none", "count": 1000,
           "start_time": int(datetime(2024, 1, 2, tzinfo=zone).timestamp() * 1000),
           "end_time": int(datetime(2024, 1, 10, 23, 59, 59, 999000, tzinfo=zone).timestamp() * 1000)}
with QuantDash() as qd:
    raw = qd.klines.get(**request)
metadata = {"retrieved_at": datetime.now(zone).isoformat(),
            "sdk_version": version("quantdash"), "request_timezone": "Asia/Shanghai"}
# 与上一段函数放在同一文件；使用新的目录，禁止覆盖既有样本。
# rows, manifest = freeze("sample-20240102-20240110-v1", raw, request, metadata)
```

将它与上节函数放在一个文件后，可取消最后一行注释写入新目录。目录已存在就停止，避免把昨日样本替换掉。写好以后，下次研究读本地 `rows.json` 并核对摘要，刷新行情只能走另一个显式步骤。这样研究重复运行与数据更新就有了清楚边界。

##### 5. 冻结之后仍要保留哪些疑问

冻结文件只是把观测固定，不会让错误内容自动变正确。漏掉一日、误选复权、数量单位解释错误，都能被完好地保存下来。所以内容身份检查之后还要做样本质量检查。若拿到的行数恰好等于请求上限，优先检查是否截断，不能直接当作完整窗口。

同理，SHA-256不授予分享行情的权利，也不说明来源许可。需要给他人复现时，可以交付人工样例、参数和处理代码；真实文件能否传播需另行确认。跨机器复算还应登记Python、相关依赖、策略版本及随机因素，这些信息不在行情接口的职责之内。

输入摘要不代表数据正确或拥有分发许可；它只能约束采用同一规范化规则的本地样本。

##### 6. FAQ

**Q：1. 固定开始和结束日期，为什么还需要保存数据？**

**A：** 同一窗口仍可能收到更新后的内容，也可能因权限或数量设置得到不同覆盖。保存当时实际收到的行，才能检查差异发生在哪一层。

**Q：2. 要不要为了摘要一致，把所有价格先四舍五入？**

**A：** 不宜为了掩盖差异而改值。确有业务精度规则时应明确版本，保留转换前输入，并把“按该精度相同”与“原始内容相同”区分开。

**Q：3. 本地冻结是否等价于供应商保证历史不变？**

**A：** 没有这种等价关系。本地版本使自己的计算输入可核对，服务端历史修订政策和版本查询能力需要独立依据。

##### 7. 小结

先固定比较对象，再给内容建立身份，最后解释新增、缺失和改值。研究复现的关键是能追溯输入与选择；接口调用成功，只是这条链路的起点。

##### 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

### 第2篇 · 15:00

<!-- article:2026-12-18_1500_A_csdn -->
#### CSDN

来源：Sheet2 第204行｜下载 A 股历史分钟线碰到一万根上限，怎样分片还不重复？

标题：A股历史分钟线如何分片：触顶缩窗、边界去重与冲突检查

摘要：用人工含端点接口演示数量触顶后的递归缩窗及唯一键合并，提供固定上海时区请求入口并保留覆盖限制。

正文：

**一句话回答：** 大窗口返回一万根不等于区间完整，触及数量上限时应缩窗再验；跨片用代码、周期、调整方式和时间戳组成唯一键，完全重复可合并，内容冲突必须停下。

##### 1. 条数很多，仍可能漏掉较早分钟

历史分钟请求同时受时间边界和数量参数影响。你要的是一个区间，服务端可能只返回其中符合数量约束的一部分。看见一万行只能证明拿到一万行，不能证明最早一分钟也在。另一方面，相邻窗口可能把共同端点都取回来，直接拼接就会重复。

QuantDash SDK的 `klines.get` 接受毫秒起止、周期、调整方式和count，精确版本说明中给出count上限10000。客户端签名不是账户分钟权限和实际年限的保证，端点包含规则及返回截断行为仍应在自己的接口合同中核对。下面算法对本地结果按含端点窗口验收；人工服务明确具有该语义，真实服务需要先验证再接入。

##### 2. 先定义片段身份和失败条件

每次请求记录代码、period、adjust、起止毫秒和实际数量。只用时间戳去重可能把不同证券或价格口径合并，因此唯一键是四项组合。若同键内容完全相同，可以视为相同观测的重复传输；若价格不同，就保存冲突并停止，不能靠先来后到选权威值。

| 观察 | 程序动作 |
| --- | --- |
| 返回数小于cap | 接受当前请求结果，另做覆盖核验 |
| 返回数恰等于或大于cap | 怀疑截断，二分缩小窗口 |
| 最小毫秒窗仍触顶 | 报错，检查合同，不无限重试 |
| 相邻片段同键同值 | 只保留一条观测 |
| 同键不同值或越界 | 保留诊断并停止 |

小于cap只是没有触顶，不自动证明缺失时段都能解释。最终覆盖仍需要交易日历、交易会话和实际资料，不能由分页器自行补造分钟。

##### 3. 离线复现端点重叠、触顶和幂等

人工服务故意只返回窗口内最后几条，让大窗产生截断。递归拆成左右不重叠的整数毫秒窗，左侧含mid、右侧从mid+1开始。另用两份重叠列表检查完全重复的合并，重复运行得到同样结果。

```python
import json

KEYS = ("symbol", "period", "adjust", "timestamp")

def merge_pages(pages):
    seen = {}
    for page in pages:
        for row in page:
            key = tuple(row[k] for k in KEYS)
            if key in seen and seen[key] != row:
                raise ValueError(f"同键内容冲突: {key}")
            seen[key] = row.copy()
    return sorted(seen.values(), key=lambda r: tuple(r[k] for k in KEYS))

def split_fetch(fetch, start, end, cap=10000):
    if start > end or cap <= 0:
        raise ValueError("窗口或cap无效")
    rows = fetch(start, end, cap)
    for r in rows:
        if not start <= r["timestamp"] <= end:
            raise ValueError("响应越过当前窗口")
    if len(rows) < cap:
        return rows
    # 恰好触顶也视为可能截断；一个毫秒内仍触顶则停止，不能无限重试。
    if start == end:
        raise ValueError("最小窗口仍触顶，需核查返回合同")
    mid = (start + end) // 2
    return merge_pages([split_fetch(fetch, start, mid, cap),
                        split_fetch(fetch, mid + 1, end, cap)])

# 人工服务：含两端点，达到cap后仅给最靠后的记录。
base = [{"symbol": "600000.SH", "period": "1m", "adjust": "none",
         "timestamp": t, "close": 10 + t / 1000} for t in [0, 1, 3, 4, 7]]
def simulated(start, end, cap):
    return [r.copy() for r in base if start <= r["timestamp"] <= end][-cap:]

result = split_fetch(simulated, 0, 7, cap=2)
assert len(result) == 5
assert {r["timestamp"] for r in result} == {0, 1, 3, 4, 7}
assert len(merge_pages([base[:3], base[2:]])) == 5
assert result == split_fetch(simulated, 0, 7, cap=2)
assert 2 not in {r["timestamp"] for r in result}  # 不补造缺失时刻。
print(json.dumps(result, ensure_ascii=False, indent=2))
```

测试cap=2只是让小样本也能触顶，不是接口限额。样例没有2、5、6这些时间点，结果保持缺失，不填平为假bar。真实请求若一日有缺口，应输出缺口及原因状态：休市、午休、停牌和请求失败各有不同含义。

##### 4. 明确上海时间后接入实际请求

A股示例选择 `600000.SH` 的固定历史日，使用带时区datetime转为整数毫秒。程序需要读者具备对应历史分钟权限；不对当前实际可取年限作承诺，也不把此例推广到港美历史分钟。下面沿用上一节函数，真实拉取调用默认注释，避免把教程当作已执行结果。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
start = int(datetime(2024, 1, 2, 9, 30, tzinfo=zone).timestamp() * 1000)
end = int(datetime(2024, 1, 2, 15, 0, tzinfo=zone).timestamp() * 1000)
with QuantDash() as qd:
    def fetch(a, b, cap):
        data = qd.klines.get("600000.SH", period="1m", adjust="none",
                             count=cap, start_time=a, end_time=b)
        fields = list(data)
        if len({len(data[f]) for f in fields}) != 1:
            raise ValueError("响应列长不一致")
        return [{**dict(zip(fields, values)), "symbol": "600000.SH",
                 "period": "1m", "adjust": "none"}
                for values in zip(*(data[f] for f in fields))]
    # 有权限时自行执行；先确认时间端点、覆盖和count规则。
    # rows = split_fetch(fetch, start, end, cap=10000)
```

第一次自测可以从很短区间开始，人工核对首尾时间和相邻窗公共端点，再放大窗口。对请求失败，应保留该片未完成状态，不能用空列表冒充无数据；重试应针对明确未完成的片段，不能每次重跑都从头覆盖所有历史文件。

##### 5. 分片归档还需要一份清单

清单登记每个窗口、尝试次数、返回范围、数量、内容摘要和错误。合并之后再统计唯一键数量、冲突数及覆盖缺口。文件写入用独立临时文件并在验收通过后替换目标，避免进程中断留下半份历史样本。这里的分片是读者本地程序行为，SDK没有因此提供历史不可变版本服务。

一万根上限也不是存储年限，更不是免费额度。分钟频率、市场、标的权限和账户限频需独立核实。遇到无权限，应报告真实拒绝，不能换成当日分时数据伪装成历史分钟。

窗口没有触顶不代表历史覆盖完整，真实端点与会话还需核对，不能从模拟服务推导账户权限。

##### 6. FAQ

**Q：1. 返回9999根就能证明没有截断吗？**

**A：** 只能说没有触及本次cap。覆盖可能受其他条件影响，仍需核对请求区间、会话和实际返回边界。

**Q：2. 为什么同键数据不同不能保留最后一次？**

**A：** 后一次可能是修订，也可能混入了不同口径或错误响应。需要保存两份证据并解释选择，时间顺序不是自动裁决规则。

**Q：3. 用更高并发能解决缺页吗？**

**A：** 并发只改变请求安排，不能证明覆盖。先把窗口、触顶和缺项验收做对，再按实际限频设置并发与重试。

##### 7. 小结

数量上限触发缩窗，唯一键保障合并，冲突与缺口保留为可见结果。分页成功只是拿齐已确认窗口的观测，不是为所有缺失时刻创造数据。

##### 8. 参考

- [QuantDash SDK 0.1.0历史K线实现](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第158行｜使用 Python 获取A股五档盘口数据分析流动性与主力行为

标题：Python五档盘口分析：价差、不平衡、静态深度和时间序列

摘要：完整保留盘口分析各模块，修正字典读取、未完全覆盖时均价、数量单位及重复采样，明确静态情景和意图判断限制。

正文：

**一句话回答：** 五档盘口可描述价差、可见挂单不平衡和静态深度，不能由此认定主力意图、完整Level-2信息或保证成交；数量单位和采样时点是计算前提。

##### 1. 先按字典结构验收盘口

QuantDash客户端返回MarketDepth字典，使用方括号读取，不使用对象属性。完整结构包含symbol、毫秒timestamp以及四个买卖价量数组。下面公共函数拒绝缺档、非正价格、异常方向和交叉盘口，后续指标只在满足本例五档要求后计算。若业务允许部分档位，需另定义指标，不能继续叫完整五档深度。



```python
import math
import os
from zoneinfo import ZoneInfo

def checked_depth(client, symbol):
    d = client.depth.get(symbol)
    if d.get("symbol") != symbol or not isinstance(d.get("timestamp"), int):
        raise ValueError("盘口身份或时间未知")
    for side, descending in [("bid", True), ("ask", False)]:
        prices, volumes = d.get(side+"_prices", []), d.get(side+"_volumes", [])
        if len(prices) != 5 or len(volumes) != 5:
            raise ValueError("本例依赖完整五档，缺档先排查")
        if any(not math.isfinite(float(x)) or x <= 0 for x in prices):
            raise ValueError("价格无效")
        if any(not math.isfinite(float(x)) or x < 0 for x in volumes):
            raise ValueError("挂单数量无效")
        if any((a <= b if descending else a >= b) for a,b in zip(prices, prices[1:])):
            raise ValueError("档位方向异常")
    if d["bid_prices"][0] > d["ask_prices"][0]:
        raise ValueError("交叉盘口，需核查")
    return d

def quantity_multiplier():
    # 单位由读者核实，缺失时拒绝金额估算，不默认把“手”当“股”。
    value = float(os.environ["DEPTH_VOLUME_MULTIPLIER"])
    if not math.isfinite(value) or value <= 0:
        raise ValueError("数量换算必须为正有限数")
    return value
```





```python
from quantdash import QuantDash

qd = QuantDash()

depth = checked_depth(qd, "600519.SH")

print("=== 卖盘（Ask）===")
for i in range(len(depth['ask_prices']) - 1, -1, -1):
    print(f"  卖{i+1}: {depth['ask_prices'][i]:.2f}  挂单量: {depth['ask_volumes'][i]}")

print(f"\n--- 最新价 ---")

print("\n=== 买盘（Bid）===")
for i in range(len(depth['bid_prices'])):
    print(f"  买{i+1}: {depth['bid_prices'][i]:.2f}  挂单量: {depth['bid_volumes'][i]}")
```



| 字段 | 含义 |
| --- | --- |
| bid_prices / bid_volumes | 买侧价格递减及配对数量 |
| ask_prices / ask_volumes | 卖侧价格递增及配对数量 |
| symbol | 完整证券身份 |
| timestamp | 行情观测时点，保留毫秒值 |

##### 2. 买卖价差与基点

价差为卖一减买一，除中间价乘10000得到bps。五只股票的示例代码保留，跨证券比较还受价格、步长、时点与交易规模影响。价差较小只是一项流动性观测，不等于实际交易成本一定低。



```python
from quantdash import QuantDash

qd = QuantDash()

def calc_spread(symbol: str) -> dict:
    depth = checked_depth(qd, symbol)

    bid1 = depth['bid_prices'][0]
    ask1 = depth['ask_prices'][0]
    mid_price = (bid1 + ask1) / 2
    spread = ask1 - bid1
    spread_bps = spread / mid_price * 10000

    return {
        "symbol": symbol,
        "bid1": bid1,
        "ask1": ask1,
        "spread": round(spread, 4),
        "spread_bps": round(spread_bps, 2),
        "mid_price": round(mid_price, 4),
    }

symbols = ["600519.SH", "000001.SZ", "601318.SH", "300750.SZ", "000858.SZ"]

for sym in symbols:
    info = calc_spread(sym)
    print(f"{info['symbol']}: 买一={info['bid1']:.2f} 卖一={info['ask1']:.2f} "
          f"价差={info['spread']:.4f} ({info['spread_bps']:.1f} bps)")
```



<5、5–20、20–50和>50bps可以作为自定义分组，不是通用市场评级。无滑点回测与显示价差明显不符时，应复核成交假设；单次盘口也不能给出自己的真实排队价格。

##### 3. 委托不平衡度

两侧数量总和比较，取值范围在有正总量时为[-1,1]。±0.2只是展示阈值，分母零不应解释成市场均衡。即使挂单持续不平衡，也要经过独立样本检验才能讨论预测关联，不能把挂单意愿当成成交事实。



```python
from quantdash import QuantDash

qd = QuantDash()

def order_imbalance(symbol: str) -> dict:
    depth = checked_depth(qd, symbol)

    total_bid = sum(depth['bid_volumes'])
    total_ask = sum(depth['ask_volumes'])
    total = total_bid + total_ask

    if total <= 0:
        return {"symbol": symbol, "total_bid_vol": total_bid, "total_ask_vol": total_ask,
                "imbalance": None, "interpretation": "没有可用挂单数量"}
    imbalance = (total_bid - total_ask) / total

    return {
        "symbol": symbol,
        "total_bid_vol": total_bid,
        "total_ask_vol": total_ask,
        "imbalance": round(imbalance, 4),
        "interpretation": "买盘强" if imbalance > 0.2 else ("卖盘强" if imbalance < -0.2 else "相对均衡"),
    }

symbols = ["600519.SH", "000001.SZ", "601318.SH", "300750.SZ", "002594.SZ"]

for sym in symbols:
    info = order_imbalance(sym)
    print(f"{info['symbol']}: 买盘={info['total_bid_vol']:>10,} "
          f"卖盘={info['total_ask_vol']:>10,} "
          f"不平衡度={info['imbalance']} → {info['interpretation']}")
```





```python
def imbalance_value(total_bid, total_ask):
    total = total_bid + total_ask
    return (total_bid-total_ask)/total if total > 0 else None
```



##### 4. 静态吃单情景与未覆盖部分

沿卖档累加金额，假定挂单不撤、可连续分割成交、不排队，得到静态情景均价。数量单位需由读者核实后给DEPTH_VOLUME_MULTIPLIER；报价货币和目标金额也必须同量纲。这个连续数量模型没有整手和实际可成交约束，不是下单工具。五档不足时只计算已覆盖金额/已覆盖数量，不能用目标总金额除已覆盖数量。



```python
from quantdash import QuantDash

qd = QuantDash()

def estimate_impact(symbol: str, buy_amount: float) -> dict:
    """估算买入指定金额时的价格冲击"""
    depth = checked_depth(qd, symbol)

    multiplier = quantity_multiplier()
    if not math.isfinite(buy_amount) or buy_amount <= 0:
        raise ValueError("目标金额必须为正有限数")
    filled_amount = 0
    filled_volume = 0
    levels_consumed = 0
    last_fill_price = 0

    for i in range(len(depth['ask_prices'])):
        price = depth['ask_prices'][i]
        vol = depth['ask_volumes'][i] * multiplier
        level_amount = price * vol

        if filled_amount + level_amount >= buy_amount:
            remaining = buy_amount - filled_amount
            partial_vol = remaining / price
            filled_volume += partial_vol
            filled_amount += remaining
            last_fill_price = price
            levels_consumed = i + 1
            break
        else:
            filled_amount += level_amount
            filled_volume += vol
            last_fill_price = price
            levels_consumed = i + 1

    avg_price = filled_amount / filled_volume if filled_volume > 0 else 0
    ask1_price = depth['ask_prices'][0]
    impact_bps = (avg_price / ask1_price - 1) * 10000 if ask1_price > 0 else 0

    return {
        "symbol": symbol,
        "buy_amount": buy_amount,
        "avg_fill_price": round(avg_price, 4),
        "ask1_price": ask1_price,
        "impact_bps": round(impact_bps, 2),
        "levels_consumed": levels_consumed,
        "fully_filled": filled_amount + 1e-8 >= buy_amount,
        "visible_filled_amount": filled_amount,
        "unfilled_amount": max(0, buy_amount-filled_amount),
    }

symbols = ["600519.SH", "000001.SZ", "300750.SZ"]

for sym in symbols:
    result = estimate_impact(sym, buy_amount=1_000_000)
    status = "✓ 可填满" if result["fully_filled"] else "✗ 五档不够"
    print(f"{result['symbol']}: "
          f"卖一={result['ask1_price']:.2f} "
          f"均价={result['avg_fill_price']:.2f} "
          f"冲击={result['impact_bps']:.1f}bps "
          f"吃掉{result['levels_consumed']}档 {status}")
```



修正后的fully_filled只表示静态目标金额是否覆盖，另返回未覆盖金额；99%近似不再冒充全部成交。五档外价格未知，不能外推剩余部分，也不能把50万或200万等示例情景写成实测冲击结果。

##### 5. 连续采样保留两种时间

10秒、5分钟仅为读者自测参数，实际频率需符合账户限制。墙钟保存本地到达时刻，monotonic控制时长，原行情timestamp与symbol同时保留。响应重复不代表发生新变化；采样失败与缺档先记录，不把失败替成一条平静盘口。



```python
import time
import json
from datetime import datetime
from quantdash import QuantDash

qd = QuantDash()

def collect_depth_snapshots(symbol: str, interval: int = 10, duration_minutes: int = 5):
    """每隔 interval 秒采样一次盘口快照"""
    snapshots = []
    if interval <= 0 or duration_minutes <= 0:
        raise ValueError("间隔和时长必须为正")
    end_time = time.monotonic() + duration_minutes * 60

    print(f"开始采样 {symbol} 盘口数据，间隔 {interval}s，持续 {duration_minutes} 分钟")

    while time.monotonic() < end_time:
        try:
            depth = checked_depth(qd, symbol)
            snapshot = {
                "time": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
                "timestamp": depth["timestamp"],
                "symbol": depth["symbol"],
                "bid_prices": depth['bid_prices'],
                "bid_volumes": depth['bid_volumes'],
                "ask_prices": depth['ask_prices'],
                "ask_volumes": depth['ask_volumes'],
            }
            snapshots.append(snapshot)

            total_bid = sum(depth['bid_volumes'])
            total_ask = sum(depth['ask_volumes'])
            imbalance = (total_bid - total_ask) / (total_bid + total_ask) if (total_bid + total_ask) > 0 else float("nan")

            print(f"[{snapshot['time'][-8:]}] "
                  f"bid1={depth['bid_prices'][0]:.2f} ask1={depth['ask_prices'][0]:.2f} "
                  f"imbalance={imbalance:+.3f}")

        except Exception as e:
            print("本轮采样失败:", type(e).__name__)

        time.sleep(interval)

    filename = f"depth_{symbol.replace('.', '_')}_{datetime.now(ZoneInfo("Asia/Shanghai")).strftime('%Y%m%d_%H%M')}.json"
    with open(filename, "w") as f:
        json.dump(snapshots, f, ensure_ascii=False, indent=2)

    print(f"\n采样完成，共 {len(snapshots)} 条，已保存到 {filename}")
    return snapshots

snapshots = collect_depth_snapshots("600519.SH", interval=10, duration_minutes=5)
```



本教程没有实际采样、写入真实盘口或创建任务。实际程序应记录失败轮次和请求参数，文件是否允许对外共享另按许可处理。固定休眠并不保证每10秒恰好获得一个独立观测。

##### 6. 从快照文件计算时序特征

设置DEPTH_SNAPSHOT_FILE指向自己已验收的文件。按行情时间排序，同标的同timestamp同内容仅保留一次；同键不同内容停止检查，不把本地接收时间当作市场新鲜度证据。6个观测的移动均值是计数窗口，实际间隔可能并不精确等于一分钟。



```python
import os
import pandas as pd
import json

with open(os.environ["DEPTH_SNAPSHOT_FILE"], "r") as f:
    snapshots = json.load(f)

records = []
seen = {}
ordered = sorted(snapshots, key=lambda s: s["timestamp"])
snapshots = []
for snap in ordered:
    key = (snap["symbol"], snap["timestamp"])
    content = {k:snap[k] for k in ["bid_prices", "bid_volumes", "ask_prices", "ask_volumes"]}
    if key in seen:
        if seen[key] != content:
            raise ValueError("同标的同时间盘口内容冲突")
        continue
    seen[key] = content
    snapshots.append(snap)
if not snapshots:
    raise ValueError("没有有效快照")
for snap in snapshots:
    total_bid = sum(snap["bid_volumes"])
    total_ask = sum(snap["ask_volumes"])
    imbalance = (total_bid - total_ask) / (total_bid + total_ask) if (total_bid + total_ask) > 0 else float("nan")
    spread = snap["ask_prices"][0] - snap["bid_prices"][0]
    mid = (snap["ask_prices"][0] + snap["bid_prices"][0]) / 2

    records.append({
        "time": snap["time"],
        "timestamp": snap["timestamp"],
        "mid_price": mid,
        "spread": spread,
        "imbalance": imbalance,
        "total_bid": total_bid,
        "total_ask": total_ask,
    })

depth_df = pd.DataFrame(records)
depth_df["time"] = pd.to_datetime(depth_df["time"])

depth_df["imbalance_ma"] = depth_df["imbalance"].rolling(6).mean()

depth_df["mid_return"] = depth_df["mid_price"].pct_change(fill_method=None)

corr = depth_df["imbalance_ma"].corr(depth_df["mid_return"].shift(-1))
print(f"委托不平衡度与下一期中间价变动的相关性: {corr:.4f}")

print("\n=== 盘口时序数据 ===")
print(depth_df[["time", "mid_price", "spread", "imbalance", "imbalance_ma"]].to_string(index=False))
```



与下一期中间价变化的相关性只是这批观测中的描述。重叠窗口、重复采样、选择时段和样本数量都会影响它；没有样本外、成本与执行约束，不能据此称为有效高频信号。

##### 7. 能做什么与证据之外的内容

| 可开展的工作 | 需要保留的限制 |
| --- | --- |
| 价差/可见深度比较 | 仅限当前展示档位与时点 |
| 委托不平衡监控 | 不证明交易者身份与意图 |
| 静态冲击情景 | 不含撤单、队列、五档外及动态成交 |
| 大额挂单提示 | 不等于大额真实成交或价格预测 |
| 辅助研究规则 | 仍需成本、样本外与实际市场制度 |

五档不是逐笔委托，也不是完整订单簿。需要何种Level-2/逐笔资料取决于任务，不能把一个统一层级名称当作能力保证。旧快照可能不适合当前判断，但陈旧原因仍需结合会话与活跃度解释。

##### 8. 三类应用保留不同输出

用于回测时，静态吃单只是敏感性情景，不可直接冒充真实成交。用于候选过滤，价差<20bps、可见金额>500000只是一套演示规则，需要先核单位。用于大挂单提示，5倍均值只是阈值，打印的是原字段数量，不擅自称“手”或机构防线。



```python
from quantdash import QuantDash

qd = QuantDash()

candidate_symbols = ["600519.SH", "000001.SZ", "002594.SZ", "300750.SZ"]

for sym in candidate_symbols:
    depth = checked_depth(qd, sym)
    spread = depth['ask_prices'][0] - depth['bid_prices'][0]
    mid = (depth['ask_prices'][0] + depth['bid_prices'][0]) / 2
    spread_bps = spread / mid * 10000

    ask_depth = sum(p * v * quantity_multiplier() for p, v in zip(depth['ask_prices'], depth['ask_volumes']))

    status = "通过" if spread_bps < 20 and ask_depth > 500_000 else "排除"
    print(f"{sym}: 价差={spread_bps:.1f}bps 卖盘深度={ask_depth:,.0f}报价货币单位 → {status}")
```





```python
from quantdash import QuantDash

qd = QuantDash()

def check_large_orders(symbol: str, threshold_multiplier: float = 5.0):
    depth = checked_depth(qd, symbol)

    all_volumes = depth['bid_volumes'] + depth['ask_volumes']
    avg_vol = sum(all_volumes) / len(all_volumes) if all_volumes else 0

    alerts = []
    for i, (price, vol) in enumerate(zip(depth['bid_prices'], depth['bid_volumes'])):
        if vol > avg_vol * threshold_multiplier:
            alerts.append(f"买{i+1} {price:.2f} 挂单 {vol:,} 原字段数量（平均的 {vol/avg_vol:.1f} 倍）")

    for i, (price, vol) in enumerate(zip(depth['ask_prices'], depth['ask_volumes'])):
        if vol > avg_vol * threshold_multiplier:
            alerts.append(f"卖{i+1} {price:.2f} 挂单 {vol:,} 原字段数量（平均的 {vol/avg_vol:.1f} 倍）")

    if alerts:
        print(f"[{symbol}] 发现大单:")
        for a in alerts:
            print(f"  {a}")
    else:
        print(f"[{symbol}] 未触发演示挂单阈值，不表示没有风险")

check_large_orders("600519.SH")
check_large_orders("000001.SZ")
```



##### 9. 与其他研究模块组合

| 既有模块 | 可以加入的盘口审查 |
| --- | --- |
| 均线信号 | 信号时点附近的价差与深度是否满足本地要求 |
| 全市场筛选 | 同时点资格通过后的流动性排序 |
| ETF轮动 | 资金规模与静态深度的敏感性比较 |
| 监控 | 与价格告警并列的挂单变化记录 |

组合更多数据并不自动接近真实交易；时间、字段单位和资料覆盖一致才有意义。先保存原观测和资格，再计算指标，避免多个接口异步拼接制造虚假的精度。

##### 10. 小结

从字典取数、价差、不平衡、静态深度、采样到相关性与过滤，完整链路都能逐项检查。保留未覆盖金额和未知单位，限制挂单意图推断，让盘口分析成为可复核的补充维度，而不是承诺收益或主力识别工具。

##### 11. 参考

- [QuantDash SDK 0.1.0盘口结构](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第204行｜下载 A 股历史分钟线碰到一万根上限，怎样分片还不重复？

标题：历史分钟线拿到一万行就完整了吗？从分窗到合并逐项证明

摘要：解释响应数量与覆盖的区别，用离线触顶例子验证边界、重复和幂等，说明真实接口合同及权限需独立核对。

正文：

**一句话回答：** 下载到“一万根”只是响应条数，不是历史区间完整的证明；要把窗口、上限和合并身份一起验收。

##### 1. 为什么“很多行”会带来虚假的安全感

研究者常把一大段日期交给接口，返回上万行便认为下载完成。但如果服务按条数截取较近部分，较早记录仍然缺失。分成两段又可能引入新问题：两个含端点窗口都收进同一根bar，图表看起来正常，滚动指标却重复计算了一次。

因此需要分别问两件事：每个窗口有没有疑似截断，全部窗口合并时有没有重复或冲突。前者靠缩小可疑窗口和核对边界，后者靠明确定义观测身份。只在最终DataFrame上调用一次drop_duplicates，无法回答前一个问题。

##### 2. 先说清楚算法能证明什么

本文的人工服务使用整数毫秒闭区间，达到cap时只返回较近记录。算法遇到触顶就二分，直到片内条数小于cap；不能再分仍触顶就报错。真实QuantDash客户端允许period、adjust、count和毫秒起止，但不能只凭参数名称假设所有服务端边界规则已经确认。读者接入前应以短窗核对端点和覆盖，不能把模拟定义当成接口实测。

| 层次 | 验收对象 | 不自动包含的保证 |
| --- | --- | --- |
| 单次请求 | 返回数、首尾时间、错误 | 账户拥有全部分钟历史 |
| 分片 | 当前窗是否触顶 | 非触顶就绝不缺数据 |
| 合并 | 四维键及同键内容一致 | 没有停牌、休市或供应缺口 |
| 研究样本 | 明确会话范围和排除规则 | 所有市场适用同一套日历 |

##### 3. 先用很小的上限验证程序

例子只用五条人工记录和cap=2，方便观察截断。它还验证相邻片段完全重复时可合并、重复调用输出一致，以及缺失时刻不会自动被生成。

```python
import json

KEYS = ("symbol", "period", "adjust", "timestamp")

def merge_pages(pages):
    seen = {}
    for page in pages:
        for row in page:
            key = tuple(row[k] for k in KEYS)
            if key in seen and seen[key] != row:
                raise ValueError(f"同键内容冲突: {key}")
            seen[key] = row.copy()
    return sorted(seen.values(), key=lambda r: tuple(r[k] for k in KEYS))

def split_fetch(fetch, start, end, cap=10000):
    if start > end or cap <= 0:
        raise ValueError("窗口或cap无效")
    rows = fetch(start, end, cap)
    for r in rows:
        if not start <= r["timestamp"] <= end:
            raise ValueError("响应越过当前窗口")
    if len(rows) < cap:
        return rows
    # 恰好触顶也视为可能截断；一个毫秒内仍触顶则停止，不能无限重试。
    if start == end:
        raise ValueError("最小窗口仍触顶，需核查返回合同")
    mid = (start + end) // 2
    return merge_pages([split_fetch(fetch, start, mid, cap),
                        split_fetch(fetch, mid + 1, end, cap)])

# 人工服务：含两端点，达到cap后仅给最靠后的记录。
base = [{"symbol": "600000.SH", "period": "1m", "adjust": "none",
         "timestamp": t, "close": 10 + t / 1000} for t in [0, 1, 3, 4, 7]]
def simulated(start, end, cap):
    return [r.copy() for r in base if start <= r["timestamp"] <= end][-cap:]

result = split_fetch(simulated, 0, 7, cap=2)
assert len(result) == 5
assert {r["timestamp"] for r in result} == {0, 1, 3, 4, 7}
assert len(merge_pages([base[:3], base[2:]])) == 5
assert result == split_fetch(simulated, 0, 7, cap=2)
assert 2 not in {r["timestamp"] for r in result}  # 不补造缺失时刻。
print(json.dumps(result, ensure_ascii=False, indent=2))
```

合并键不能只有timestamp，同一毫秒不同证券、周期或调整方式是不同观测。同键不同值也不应静默保留“最新一条”，应把冲突交给修订审查。这个设计让错误提前暴露，而不是混入后面的收益计算。

##### 4. 怎样谨慎换成真实历史请求

下面给出固定A股日的接线，时间先绑定Asia/Shanghai再转毫秒。实际请求需要相应权限，历史分钟并不等于当日分时，也不代表港股、美股有同样覆盖。精确客户端版本对count的说明是最大10000，这不是数据可用年限或账户额度。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
start = int(datetime(2024, 1, 2, 9, 30, tzinfo=zone).timestamp() * 1000)
end = int(datetime(2024, 1, 2, 15, 0, tzinfo=zone).timestamp() * 1000)
with QuantDash() as qd:
    def fetch(a, b, cap):
        data = qd.klines.get("600000.SH", period="1m", adjust="none",
                             count=cap, start_time=a, end_time=b)
        fields = list(data)
        if len({len(data[f]) for f in fields}) != 1:
            raise ValueError("响应列长不一致")
        return [{**dict(zip(fields, values)), "symbol": "600000.SH",
                 "period": "1m", "adjust": "none"}
                for values in zip(*(data[f] for f in fields))]
    # 有权限时自行执行；先确认时间端点、覆盖和count规则。
    # rows = split_fetch(fetch, start, end, cap=10000)
```

先用短窗观察实际首尾，再逐步扩大；请求异常应保存失败片段，不返回一个伪装成功的空列表。如果窗口恰好返回cap根，即使碰巧真的只有这么多，也选择继续拆分，因为额外核对比假定完整更容易审计。

##### 5. 下载任务需要保留未完成项

每片保存请求条件、数量、范围、摘要和错误，有权限但缺数据、无权限、网络失败和确实没有交易，是不同状态。最终合并报告同时列唯一bar数、去掉的相同记录数、冲突键和未解释缺口。不要按一分钟步长生成全日网格再把所有缺口填零，这会把午休、停牌和漏数都变成同一种“平静”。

分片器也无法识别所有交易会话。需要完整覆盖时，另输入有依据的日历和会话定义，按市场解释时间戳。重试只针对已知失败片段，保留旧版本文件，避免每次重新下载时覆盖掉可追溯证据。

##### 6. FAQ

**Q：1. 相邻窗口应不应该重叠？**

**A：** 可以按已核实的接口语义设计。本文递归用不重叠整数毫秒窗，另用合并器处理外部片段重叠；关键是边界规则明确而非凭感觉加减一天。

**Q：2. 如果一个窗口没有返回记录，能否标成休市？**

**A：** 不能仅据空响应判断。先排除请求失败、权限和覆盖范围，再结合实际会话与停牌资料解释。

**Q：3. 上限从10000改小会不会改变业务含义？**

**A：** 只要端点和分片覆盖相同，它改变请求安排而非目标样本。应使用幂等和覆盖检查证明这一点，而不只比较下载耗时。

##### 7. 小结

可靠下载需要一份能说明成功和未完成的清单。窗口缩小解决截断疑虑，键与内容检查解决拼接冲突，真实覆盖则仍由数据合同和会话资料共同决定。

##### 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-18_1300_B_csdn -->
#### CSDN

来源：Sheet2 第201行｜DataFrame 看起来能用，为什么 pandas 合并时行情变成两倍行数？

标题：pandas合并行情为什么翻倍：批量日线展平、主键和基数验收

摘要：从SDK字典返回到行情长表，演示重复主键导致合并膨胀，使用many_to_one和未匹配清单阻止静默错误。

正文：

**一句话回答：** 合并后多出行通常是键不唯一造成的一对多或多对多展开，先检查 `symbol+trade_date` 的基数，再决定采用哪一种 `merge(validate=...)`。

##### 1. 行数膨胀发生在什么地方

一张持仓表有某只股票某一天的两行，一张行情表也有同一天的两行，按代码和日期合并会得到四个组合。pandas并没有多造行情，而是忠实完成关系连接。错误出在把“每只每天唯一”当成默认前提。仅仅查看DataFrame前五行，很难发现位于文件尾部的重复键。

日线任务可以用 `symbol+trade_date` 做行情主键；分钟线还需时间戳、周期和调整口径等维度。持仓可能按账户或批次多行，因此本文允许持仓多对行情一，但要求右表行情唯一。若账户也必须唯一，应把账户字段纳入左表约束，不能为套示例而丢掉业务层次。

##### 2. 先识别SDK返回容器，再谈长表

QuantDash的 `klines.batch(..., to_dataframe=True)` 返回按代码索引的DataFrame字典，不是一个已经合并的DataFrame。逐个复制后补上代码，才能拼成长表。即使返回中已有symbol列，也要检查与字典键一致；不能无条件覆盖后让错误消失。日期统一为明确的交易日字符串，代码保持字符串及市场后缀，不用中文名称，也不用行号连接。

| 检查点 | 错误表现 | 应对动作 |
| --- | --- | --- |
| 返回容器 | 把字典当表，列语义错位 | 按代码逐表展开 |
| 键的完整性 | None日期、空代码 | 在merge前拒绝 |
| 键的唯一性 | 一日两条价格 | 输出冲突行，回查来源 |
| 连接基数 | 持仓合法多行却强制一对一 | 选择many_to_one |
| 覆盖 | 行数没变但价格全空 | 看未匹配清单及close空值 |

##### 3. 完整离线验收：让重键明确失败

下面模拟两只股票的批量结果，故意让第一只股票同日重复。程序先拒绝，再用明确的人工修订得到三行持仓、一行未匹配。真实任务不应照抄 `iloc[:1]` 自动清理，它只是把测试构造恢复成已知基准。重复值相同也要先诊断，因为重复可能来自窗口重叠、不同口径拼接或错误重试。

```python
import pandas as pd

KEY = ["symbol", "trade_date"]

def flatten(frames):
    parts = []
    for symbol, frame in frames.items():
        one = frame.copy()
        if "symbol" in one and not one["symbol"].eq(symbol).all():
            raise ValueError("字典键与行内代码不一致")
        one["symbol"] = symbol
        one["trade_date"] = pd.to_datetime(one["trade_date"], errors="raise").dt.strftime("%Y-%m-%d")
        if one[KEY].isna().any().any():
            raise ValueError("行情主键有空值")
        parts.append(one)
    if not parts:
        raise ValueError("批量结果为空")
    out = pd.concat(parts, ignore_index=True)
    if out.duplicated(KEY).any():
        raise ValueError("行情重键: " + out.loc[out.duplicated(KEY, keep=False), KEY].to_json())
    return out

def attach(holdings, prices):
    h = holdings.copy()
    h["trade_date"] = pd.to_datetime(h["trade_date"], errors="raise").dt.strftime("%Y-%m-%d")
    if h[KEY].isna().any().any():
        raise ValueError("持仓主键为空")
    out = h.merge(prices[KEY + ["close"]], on=KEY, how="left",
                  validate="many_to_one", indicator=True)
    missing = out.loc[out["_merge"] != "both", KEY].drop_duplicates()
    assert len(out) == len(h)
    return out, missing

# 人工批量响应，不含真实行情；保留两只股票的独立DataFrame。
frames = {
    "000001.SZ": pd.DataFrame({"trade_date": ["2024-01-02", "2024-01-02"], "close": [10.0, 10.0]}),
    "600519.SH": pd.DataFrame({"trade_date": ["2024-01-02"], "close": [100.0]}),
}
holdings = pd.DataFrame({"symbol": ["000001.SZ", "600519.SH", "600519.SH"],
                         "trade_date": ["2024-01-02", "2024-01-02", "2024-01-03"],
                         "quantity": [100, 200, 200]})
try:
    flatten(frames)
except ValueError as exc:
    print("预期拒绝:", exc)
else:
    raise AssertionError("未拒绝重复行情键")
# 人工样例已确认第一只重复行是测试构造；真实任务须回查来源后再形成修订。
frames["000001.SZ"] = frames["000001.SZ"].iloc[:1].copy()
joined, missing = attach(holdings, flatten(frames))
assert len(joined) == 3
assert joined["close"].isna().sum() == 1
assert len(missing) == 1
print(joined)
print("未匹配清单:\n", missing)
```

`validate="many_to_one"` 在右表重键时拒绝继续，`indicator=True` 则保留每行是否匹配的事实。只核对最终行数还不够：左连接通常会保留左表数量，右侧缺行情仍可能被隐藏在NaN中。行数和未匹配键必须同时检查。价格列里的业务缺值与未匹配要分别统计，不能只用一个空值数量替代连接验收。

##### 4. 把真实批量请求接入同一个检查口

安装 `quantdash`、`pandas` 并在自己的环境设置Key后，可使用下面入口。请求本身不保证每个代码都有完整历史，先比较请求集合和返回集合，再进入逐表主键检查。批量部分成功时，如果只遍历已有返回键，恰好会把缺标的漏掉。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    frames = qd.klines.batch(["000001.SZ", "600519.SH"], period="1d",
                             adjust="none", count=10, to_dataframe=True)
# frames是“代码 -> DataFrame”字典，不是已经展开的长表。
missing_symbols = set(["000001.SZ", "600519.SH"]) - set(frames)
if missing_symbols:
    raise ValueError(f"批量缺少标的: {sorted(missing_symbols)}")
# 接到上节：prices = flatten(frames)
```

若想固定研究日，应进一步限定起止毫秒并检查实际覆盖。`trade_date` 表示当地交易日，不是随意对UTC字符串截取前十位。对一个已知仅含A股日线的表统一日期是合理的，跨市场、分钟频率或字符串中混入时区时，应先按各自市场定义转换。

##### 5. 不要用去重和前向填充掩盖问题

`drop_duplicates` 会把多对多问题变成“看起来能跑”，但并未说明该保留哪一行。两行收盘价不同，取最后一行可能只是依赖文件读入顺序。应保存冲突键、输入文件身份、请求窗口及调整标签，确认是完全重复的传输记录还是实质冲突，再产生一份有理由的修订。

同样，持仓日期没有对应行情，不代表价格应自动沿用前一天。休市、停牌、权限不足和遗漏都需要不同解释。估值业务若允许沿用，需要单独保存价格来源日及陈旧天数；本文的连接示例只列缺项，不替业务决定填充规则。这样数量守恒和信息真实才能同时满足。

##### 6. FAQ

**Q：1. 持仓表同一只股票同一天多行，是不是一定错？**

**A：** 未必，不同账户或批次可能合法。只要每条持仓对应唯一行情，many_to_one可以成立；业务要求账户唯一时，还需另做左侧主键检查。

**Q：2. 为什么不能直接按股票名称连接？**

**A：** 名称可能变化、重复或缺失，也可能带不同简称。完整代码加正确时间维度更适合作键，名称用于展示，不承担身份匹配。

**Q：3. 合并后的行数正确，是否已经通过验收？**

**A：** 还需要查未匹配和字段空值。左连接可能保持行数同时没有得到有效价格，本文同时输出清单而非只打印shape。

##### 7. 小结

从返回容器到主键，再到基数约束和缺项清单，连接是一组可检验的合同。拒绝静默丢冲突，远比在膨胀结果上继续计算估值可靠。

##### 8. 参考

- [QuantDash SDK 0.1.0批量日线实现](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第155行｜用 Python 做多因子选股：从单一指标到因子打分体系

标题：Python多因子打分：六项价量特征、Rank IC与无泄漏分层

摘要：保留完整多因子流程与代码，修正收益间隔和分层未来信息泄漏，区分示例方向、人工权重及真实样本外证据。

正文：

**一句话回答：** 多因子研究把不同价量特征转换到统一方向和尺度，再按截面打分；检验必须固定信息日和未来收益窗口，不能用今天的分数解释已经发生的收益。

##### 1. 因子是待检验假设，不是收益承诺

动量、波动、反转、金额活跃度和均线关系描述不同侧面，把它们组合并不自动更稳健。相关因子可能重复计权，流动性过滤也会改变样本。先说明每个指标和方向，再计算横截面分数，最后用独立时间样本检验，才是完整研究链。

| 类别 | 示例定义 | 必须保留的疑问 |
| --- | --- | --- |
| 动量 | 20个交易间隔收益 | 延续关系是否样本外存在 |
| 反转 | 5个间隔收益取反 | 短期反弹只是假设 |
| 波动 | 20根收益标准差年化 | 252是演示交易日约定 |
| 活跃度 | 近5/近20平均金额 | 不是换手率或主力行为 |
| 均线 | MA5/MA20 | 与动量可能高度相关 |
| 价格位置 | 收盘/20根最高价 | 不等价于未来上涨空间 |

##### 2. 准备同日截面与历史字典

全股票池权限需要实际账户支持。金额>3e8是保留的原字段阈值，只有确认单位后才可解释为货币金额；按金额和代码稳定排序后最多取500只，这属于受限研究样本，不能冒充完整市场。为避免DataFrame转换把缺失amount补0，下列公共函数先读取原始列式数据，确认amount确实存在，再构造表并要求最近40个观测日一致。



```python
import math

def read_batch(client, symbols, **kwargs):
    kwargs.pop("to_dataframe", None)
    raw = client.klines.batch(symbols, to_dataframe=False, **kwargs)
    if set(symbols) - set(raw):
        raise ValueError("历史样本缺标的")
    frames = {}
    for sym, data in raw.items():
        if "amount" not in data or len({len(v) for v in data.values()}) != 1:
            raise ValueError("缺原始amount或列长不一致")
        frame = pd.DataFrame(data).sort_values("timestamp").reset_index(drop=True)
        if frame.empty or frame["timestamp"].duplicated().any():
            raise ValueError("历史为空或时间重复")
        for col in ["open", "high", "low", "close", "amount"]:
            frame[col] = pd.to_numeric(frame[col], errors="raise")
            if not frame[col].map(math.isfinite).all():
                raise ValueError("历史非有限数")
        if (frame[["open", "high", "low", "close"]] <= 0).any().any() or (frame["amount"] < 0).any():
            raise ValueError("历史价格或金额无效")
        frame["trade_date"] = pd.to_datetime(frame["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
        frame["symbol"] = sym
        frames[sym] = frame
    tails = {tuple(f["trade_date"].tail(40)) for f in frames.values()}
    if len(tails) != 1 or any(len(f)<40 for f in frames.values()):
        raise ValueError("最近40个观测日不一致或不足，不能当同日截面")
    return frames
```





```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

today_quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)

liquid = today_quotes[today_quotes["amount"] > 3e8].copy()
print(f"原金额字段阈值过滤后: {len(liquid)} 只")

liquid = liquid.sort_values(["amount", "symbol"], ascending=[False, True])
symbols = liquid["symbol"].tolist()

if len(symbols) > 500:
    symbols = symbols[:500]

klines = read_batch(qd,
    symbols,
    period="1d",
    count=60,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

print(f"成功获取 K 线: {len(klines)} 只")
```



##### 3. 先算20个交易间隔动量

20个间隔需要21个收盘，因此分母是iloc[-21]而不是[-20]。时间先排序，缺数或非正价格在公共入口拒绝；不足窗口的证券会减少因子覆盖，需要报告数量。



```python
import pandas as pd

def calc_momentum(klines: dict, period: int = 20) -> pd.DataFrame:
    records = []
    for sym, df in klines.items():
        df = df.sort_values("trade_date").reset_index(drop=True)
        if len(df) < period + 1:
            continue
        ret = df["close"].iloc[-1] / df["close"].iloc[-period - 1] - 1
        records.append({"symbol": sym, "momentum": ret})
    return pd.DataFrame(records).dropna()

mom_df = calc_momentum(klines, period=20)
print(f"动量因子覆盖: {len(mom_df)} 只")
print(mom_df.sort_values("momentum", ascending=False).head(10))
```



##### 4. 保留六项因子的完整实现

5日反转也使用6个收盘。年化波动仅为历史波动度量；volume_change字段在这里实际计算成交额均值之比，应按金额活跃度理解。没有流通股本输入，就没有生成真正的换手率。计算时保留精度，显示时再舍入，避免四位小数提前制造并列。



```python
import numpy as np
import pandas as pd

def calc_all_factors(klines: dict) -> pd.DataFrame:
    records = []

    for sym, df in klines.items():
        df = df.sort_values("trade_date").reset_index(drop=True)
        if len(df) < 30:
            continue

        df["ret"] = df["close"].pct_change(fill_method=None)

        momentum_20 = df["close"].iloc[-1] / df["close"].iloc[-21] - 1

        momentum_5 = df["close"].iloc[-1] / df["close"].iloc[-6] - 1

        volatility_20 = df["ret"].iloc[-20:].std() * np.sqrt(252)

        avg_amount_20 = df["amount"].iloc[-20:].mean()
        avg_amount_5 = df["amount"].iloc[-5:].mean()
        volume_change = avg_amount_5 / avg_amount_20 if avg_amount_20 > 0 else float("nan")

        ma5 = df["close"].rolling(5).mean().iloc[-1]
        ma20 = df["close"].rolling(20).mean().iloc[-1]
        ma_ratio = ma5 / ma20 if ma20 > 0 else 1.0

        highest_20 = df["high"].iloc[-20:].max()
        price_position = df["close"].iloc[-1] / highest_20 if highest_20 > 0 else 1.0

        records.append({
            "symbol": sym,
            "name": df["name"].iloc[0] if "name" in df.columns else sym,
            "close": df["close"].iloc[-1],
            "momentum_20d": momentum_20,
            "reversal_5d": round(-momentum_5, 4),
            "volatility_20d": volatility_20,
            "volume_change": volume_change,
            "ma_ratio": ma_ratio,
            "price_position": price_position,
        })

    return pd.DataFrame(records).dropna()

factors_df = calc_all_factors(klines)
print(f"因子表: {len(factors_df)} 只 × {len(factors_df.columns)} 列")
print(factors_df.head())
```



##### 5. 横截面排序标准化

rank(pct=True)把同一截面的相对次序映射到分位，默认升序时最大原值排名接近1，最小接近1/N，并列使用平均排名。它减轻极端数值尺度影响，却不是完全不受异常数据影响。缺因子不能通过mean跳过缺列，进入排名前应保证所需因子齐全。



```python
def normalize_factors(df: pd.DataFrame, factor_cols: list) -> pd.DataFrame:
    """将因子值转换成横截面排序百分位（0~1）"""
    df = df.copy()
    for col in factor_cols:
        df[f"{col}_rank"] = df[col].rank(pct=True)
    return df

factor_cols = [
    "momentum_20d",
    "reversal_5d",
    "volatility_20d",
    "volume_change",
    "ma_ratio",
    "price_position",
]

factors_df = normalize_factors(factors_df, factor_cols)

rank_cols = [f"{c}_rank" for c in factor_cols]
print(factors_df[["symbol", "name"] + rank_cols].head(10))
```



##### 6. 方向对齐后再组合

动量、反转、活跃度、均线比和价格位置设为越高分越高，波动取反向。这是一套示例偏好，不能由命名推出长期有效性。反向分位用1-rank，范围端点可能与正向略不同，应在相同截面约定下解释。



```python
factor_directions = {
    "momentum_20d": 1,
    "reversal_5d": 1,
    "volatility_20d": -1,
    "volume_change": 1,
    "ma_ratio": 1,
    "price_position": 1,
}

for col, direction in factor_directions.items():
    rank_col = f"{col}_rank"
    if direction == -1:
        factors_df[rank_col] = 1 - factors_df[rank_col]
```



##### 7. 等权得分和候选排名

Top20是研究候选而不是买入清单。把单因子与综合分的成分、行业和流动性分布并列观察，才能知道组合改变了什么；“更多因子”本身不证明分散或稳健。



```python
rank_cols = [f"{c}_rank" for c in factor_cols]

factors_df["composite_score"] = factors_df[rank_cols].mean(axis=1)

factors_df = factors_df.sort_values("composite_score", ascending=False)

print("=== 多因子综合排名 Top 20 ===")
print(
    factors_df[["symbol", "name", "close", "composite_score"] + rank_cols]
    .head(20)
    .to_string(index=False)
)

print(f"\n=== 综合排名 Bottom 10 ===")
print(
    factors_df[["symbol", "name", "close", "composite_score"]]
    .tail(10)
    .to_string(index=False)
)
```



##### 8. 单期Rank IC只是描述性检查

因子值取未来持有窗口开始前的时点，与之后5个间隔收益做Spearman相关。常数因子或过少样本会产生未定义结果，不应把它写为弱信号。0.03、0.05等经验阈值不代表统计显著性，更不能由单期IC就认定可用。需要多期IC序列、样本外划分与相关性/重叠窗口检查。



```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def calc_factor_ic(klines: dict, holding_days: int = 5) -> dict:
    """
    计算各因子与未来 N 天收益的 Rank IC
    """
    records = []

    for sym, df in klines.items():
        df = df.sort_values("trade_date").reset_index(drop=True)
        if len(df) < 40:
            continue

        df["ret"] = df["close"].pct_change(fill_method=None)

        momentum_20 = df["close"].iloc[-1 - holding_days] / df["close"].iloc[-21 - holding_days] - 1
        volatility_20 = df["ret"].iloc[-21 - holding_days:-1 - holding_days].std()
        ma5 = df["close"].rolling(5).mean().iloc[-1 - holding_days]
        ma20 = df["close"].rolling(20).mean().iloc[-1 - holding_days]
        ma_ratio = ma5 / ma20 if ma20 > 0 else 1

        future_ret = df["close"].iloc[-1] / df["close"].iloc[-1 - holding_days] - 1

        records.append({
            "symbol": sym,
            "momentum_20d": momentum_20,
            "volatility_20d": volatility_20,
            "ma_ratio": ma_ratio,
            "future_ret": future_ret,
        })

    ic_df = pd.DataFrame(records).dropna()
    if len(ic_df) < 3:
        raise ValueError("IC有效样本不足")

    factor_names = ["momentum_20d", "volatility_20d", "ma_ratio"]
    ic_results = {}
    for f in factor_names:
        rank_ic = ic_df[f].corr(ic_df["future_ret"], method="spearman")
        ic_results[f] = round(rank_ic, 4)

    return ic_results

ic = calc_factor_ic(klines, holding_days=5)
print("=== Rank IC（因子与未来 5 天收益的秩相关）===")
for factor_name, ic_val in ic.items():
    strength = "单期截面描述，不代表显著性"
    print(f"  {factor_name}: IC={ic_val:+.4f} ({strength})")
```



##### 9. 人工IC权重演示

下列0.06、0.03等只是教学输入，不是新测得的能力。绝对值归一化保留原组合路径，方向仍由前节规则决定，不能用绝对值隐藏方向冲突。真实权重必须只在训练期估计，冻结后用于验证期，不能一边看测试结果一边调权重。



```python
import pandas as pd

ic_values = {
    "momentum_20d": 0.06,
    "reversal_5d": 0.03,
    "volatility_20d": -0.04,
    "volume_change": 0.02,
    "ma_ratio": 0.05,
    "price_position": 0.01,
}

total_abs_ic = sum(abs(v) for v in ic_values.values())
if total_abs_ic == 0:
    raise ValueError("权重分母为零")
weights = {k: abs(v) / total_abs_ic for k, v in ic_values.items()}

print("=== 基于 IC 的因子权重 ===")
for name, w in weights.items():
    print(f"  {name}: {w:.2%}")

rank_cols = [f"{c}_rank" for c in ic_values.keys()]

factors_df["weighted_score"] = sum(
    factors_df[f"{name}_rank"] * w for name, w in weights.items()
)

factors_df = factors_df.sort_values("weighted_score", ascending=False)
print("\n=== IC 加权排名 Top 20 ===")
print(factors_df[["symbol", "name", "close", "weighted_score", "composite_score"]].head(20).to_string(index=False))
```



##### 10. 分层检验必须切断未来信息

将最后5个交易间隔留给结果观察，重算截断历史上的因子、分位和等权分，再按该时点分五组。今天完整历史算出的分数不能直接与过去五日收益配对。qcut若因并列边界无法五组会显式失败，不能按任意行顺序拆同分来制造五组效果。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

symbols_list = factors_df["symbol"].tolist()[:300]

klines_long = read_batch(qd,
    symbols_list,
    period="1d",
    count=60,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

# t为最后观测日前5个交易间隔；因子只使用t及以前数据。
training_frames = {sym: kdf.iloc[:-5].copy() for sym, kdf in klines_long.items()}
scored = calc_all_factors(training_frames)
scored = normalize_factors(scored, factor_cols)
for col, direction in factor_directions.items():
    if direction == -1:
        scored[f"{col}_rank"] = 1 - scored[f"{col}_rank"]
scored["composite_score"] = scored[[f"{col}_rank" for col in factor_cols]].mean(axis=1)
if len(scored) < 5:
    raise ValueError("五组分层样本不足")

scored["quintile"] = pd.qcut(scored["composite_score"], q=5, labels=[1, 2, 3, 4, 5])  # 并列边界无法五组时显式报错，不能强行拆同分

future_returns = {}
for sym, kdf in klines_long.items():
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    if len(kdf) >= 10:
        ret_5d = kdf["close"].iloc[-1] / kdf["close"].iloc[-6] - 1
        future_returns[sym] = ret_5d

scored["future_5d_ret"] = scored["symbol"].map(future_returns)
scored = scored.dropna(subset=["future_5d_ret"])

quintile_perf = scored.groupby("quintile").agg(
    avg_return=("future_5d_ret", "mean"),
    median_return=("future_5d_ret", "median"),
    count=("symbol", "count"),
).round(4)

print("=== 分层回测结果（按综合因子分 5 组）===")
print("组 1 = 因子最差，组 5 = 因子最好")
print(quintile_perf)

spread = quintile_perf.loc[5, "avg_return"] - quintile_perf.loc[1, "avg_return"]
print(f"\n组间观察收益差（不等于可交易多空组合）（Q5 - Q1）: {spread:.4f} ({spread * 100:.2f}%)")
```



组间均值差不是自动可交易的多空收益，A股卖空约束、权重、调仓与费用都未建模。只看分层单调不等于显著；股票数量、行业暴露、极端收益、退市缺失与持有窗口重叠都需披露。

##### 11. 从研究走向应用的限制

| 问题 | 必需的审查 |
| --- | --- |
| 信息时间 | 收盘价形成后才能算，次日交易另设成交模型 |
| 调仓成本 | 手续费、税费、冲击及实际可成交性 |
| 拥挤与相关 | 同类因子重复暴露，不假设独立 |
| 样本外 | 训练估计方向和权重，验证不得泄漏 |
| 失效与样本偏差 | 多期追踪、历史证券集合及退市覆盖 |

行业中性化、风险剥离和正交化可以进一步研究，但不是这份价量数据已经提供了行业/财务PIT资料。需要额外数据时说明来源和时点，不把它们伪装成SDK已有因子库。

##### 12. 小结

完整路径是股票池请求、明确样本过滤、历史列式验收、因子计算、标准化、方向对齐、组合、IC与分层检验。QuantDash承担数据入口，pandas承担研究变换。保存窗口、样本和权重版本，才能让候选排名具有可复查的含义，而不是一次分数排序就宣布因子有效。

##### 13. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第201行｜DataFrame 看起来能用，为什么 pandas 合并时行情变成两倍行数？

标题：行情表一合并就多一倍，是接口重复了还是连接方式错了？

摘要：围绕一条持仓应对应多少价格解释关系连接，用可失败的人工样例检查主键、缺项和合法多账户关系。

正文：

**一句话回答：** “两张表都能打开”并不说明它们能正确连接；要问的是，一条持仓究竟允许对应几条价格。

##### 1. 先看关系，再看DataFrame的形状

合并结果多了一倍，通常不是下载接口凭空返回了双倍成交，而是连接键在两侧都重复。一个左键匹配两个右键，关系连接就会生成两个结果；两边各两行则形成四个组合。把这个机制看清楚，就不会再靠随机去重“修好”估值结果。

对于日线价格，常见约定是完整证券代码和交易日唯一；对于持仓，账户、策略或分批建仓可以让同一个证券日出现多次。必须先确定业务基数，才能选择一对一、多个持仓对一个价格，或其他有意设计的关系。本文选择后者，要求价格表唯一，允许合法持仓多行。

##### 2. 为什么接口已经返回DataFrame，还要展开

批量日线不是单股票接口的简单加长版。QuantDash在 `to_dataframe=True` 时给出代码到DataFrame的映射。它保留每只股票的时间轴，不承诺自动构建所有交易日齐备的公共大表。正确做法是逐表校验代码、规范交易日，再合并成长表，同时核对请求代码有没有消失。

下面按排查顺序列出四个问题，避免一开始就讨论性能优化。

| 应问的问题 | 判断依据 |
| --- | --- |
| 证券身份一致吗 | 字典键与表内symbol是否冲突，是否保留市场后缀 |
| 时间含义一致吗 | 是交易日还是带时区的观测时刻，是否混入分钟频率 |
| 一键应有几行 | 行情唯一，持仓多行是否具有账户等合理原因 |
| 没连上怎么办 | 输出缺项，不默认补前收盘或删除持仓 |

##### 3. 用一个可失败的样例比对直觉

这个离线例子给 `000001.SZ` 故意放入两条同日日线。若程序默默选一行继续，测试就应判失败。对人工样例明确修正后，还留有一个不存在的交易日，检查三条持仓仍在、价格缺一条、未匹配键只有一个。所有数值只是关系演示，不是真实市场记录。

```python
import pandas as pd

KEY = ["symbol", "trade_date"]

def flatten(frames):
    parts = []
    for symbol, frame in frames.items():
        one = frame.copy()
        if "symbol" in one and not one["symbol"].eq(symbol).all():
            raise ValueError("字典键与行内代码不一致")
        one["symbol"] = symbol
        one["trade_date"] = pd.to_datetime(one["trade_date"], errors="raise").dt.strftime("%Y-%m-%d")
        if one[KEY].isna().any().any():
            raise ValueError("行情主键有空值")
        parts.append(one)
    if not parts:
        raise ValueError("批量结果为空")
    out = pd.concat(parts, ignore_index=True)
    if out.duplicated(KEY).any():
        raise ValueError("行情重键: " + out.loc[out.duplicated(KEY, keep=False), KEY].to_json())
    return out

def attach(holdings, prices):
    h = holdings.copy()
    h["trade_date"] = pd.to_datetime(h["trade_date"], errors="raise").dt.strftime("%Y-%m-%d")
    if h[KEY].isna().any().any():
        raise ValueError("持仓主键为空")
    out = h.merge(prices[KEY + ["close"]], on=KEY, how="left",
                  validate="many_to_one", indicator=True)
    missing = out.loc[out["_merge"] != "both", KEY].drop_duplicates()
    assert len(out) == len(h)
    return out, missing

# 人工批量响应，不含真实行情；保留两只股票的独立DataFrame。
frames = {
    "000001.SZ": pd.DataFrame({"trade_date": ["2024-01-02", "2024-01-02"], "close": [10.0, 10.0]}),
    "600519.SH": pd.DataFrame({"trade_date": ["2024-01-02"], "close": [100.0]}),
}
holdings = pd.DataFrame({"symbol": ["000001.SZ", "600519.SH", "600519.SH"],
                         "trade_date": ["2024-01-02", "2024-01-02", "2024-01-03"],
                         "quantity": [100, 200, 200]})
try:
    flatten(frames)
except ValueError as exc:
    print("预期拒绝:", exc)
else:
    raise AssertionError("未拒绝重复行情键")
# 人工样例已确认第一只重复行是测试构造；真实任务须回查来源后再形成修订。
frames["000001.SZ"] = frames["000001.SZ"].iloc[:1].copy()
joined, missing = attach(holdings, flatten(frames))
assert len(joined) == 3
assert joined["close"].isna().sum() == 1
assert len(missing) == 1
print(joined)
print("未匹配清单:\n", missing)
```

样例把右表唯一性检查放在连接之前，但仍保留 `validate` 作为合并阶段的约束。这并不多余：前者能给出具体冲突键，后者能防止后续改动绕开约定。缺项清单则回答另一个问题——有多少持仓根本没获得当日价格。连接正确与覆盖完整需要分别成立。

##### 4. 接上数据源时，把失败显式传出来

真实请求可以放在同一个处理函数前面。读者需具备相应标的权限，Key通过环境配置。这里的 `count=10` 只控制请求数量，不保证十个目标交易日都存在，也不保证批量每个标的都成功。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    frames = qd.klines.batch(["000001.SZ", "600519.SH"], period="1d",
                             adjust="none", count=10, to_dataframe=True)
# frames是“代码 -> DataFrame”字典，不是已经展开的长表。
missing_symbols = set(["000001.SZ", "600519.SH"]) - set(frames)
if missing_symbols:
    raise ValueError(f"批量缺少标的: {sorted(missing_symbols)}")
# 接到上节：prices = flatten(frames)
```

对固定日期估值，更合适的是登记一个明确的目标日或窗口，把返回的交易日集合与预期对照。展平不会替股票补齐停牌日，代码后缀也不能被数字化后丢掉前导零。不同市场的本地日期要先说明定义，不能以同一个UTC日期截断规则套用所有数据。

##### 5. 什么时候才允许去重

如果确认两条是同一响应被重复落盘，内容、口径和来源身份都一致，可以在显式修订步骤去掉传输重复并记录数量。如果两条价格不同，或一个不复权一个前复权，应先分开它们的业务键，不能用“保留最后一条”回避选择。文件行顺序不是价格权威性的证据。

未匹配也有类似边界。持仓继续存在，不等于日线必须存在；没有日线，不等于这只股票价值为零。估值规则可能允许使用前一有效报价，但那是额外业务决定，必须携带原价格日期和陈旧标记。本文故意不填NaN，让缺信息留在验收结果里。

匹配成功不代表价格有效，更不代表所有持仓都有当日行情；缺项仍需单独保留和解释。

##### 6. FAQ

**Q：1. 用inner join是不是就没有空价格了？**

**A：** 它会把未匹配持仓移除，空值减少可能只是资产被漏算。先输出未匹配清单，再按业务决定是否允许舍弃，不能靠连接方式美化数据。

**Q：2. 重复两行完全相同，能不能直接保留一条？**

**A：** 可以在确认原因后形成有记录的修订，但不应作为通用默认策略。重复可能预示窗口拼接或重试落盘出了问题。

**Q：3. 多个账户持有同一股票，如何避免错误报警？**

**A：** 区分持仓主键与行情主键。账户维度在左侧有业务意义，价格仍要求证券和交易日唯一，此时many_to_one正好表达这种关系。

##### 7. 小结

让每条持仓匹配多少价格，是一项数据合同。先核对身份与时间，再检查基数，最后解释缺项，才不会把合并成功误当成业务正确。

##### 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

### 第2篇 · 15:00

<!-- article:2026-12-18_1500_B_csdn -->
#### CSDN

来源：Sheet2 第205行｜五档盘口 API 的时间戳和行情快照不一致，多久才不能拼表？

标题：五档盘口与行情快照怎样拼表：双时间戳、缺档与阈值验收

摘要：保留两种行情和接收时刻，用人工错时与缺档响应验证合并条件，避免把时间差规则写成服务延迟承诺。

正文：

**一句话回答：** 盘口和快照需要同时检查证券身份、各自时间与结构，再按业务定义的时间差规则决定是否合并，不能因为相邻请求就称为同一时刻。

##### 1. 两个时间戳相差几秒意味着什么

一条快照最新价与另一条五档盘口可能来自不同观测时点。程序把它们放进同一行，不会把旧盘口变成新盘口。差多少秒还可以用，取决于任务：展示面板、流动性筛选与撮合研究要求不同，不存在一个可以仅凭接口名字推出的统一安全阈值。

还要区分服务端行情时间和本地接收时刻。两个服务端时间很接近，但两者都在几十秒前，依然可能不适合当下分析；两次请求耗时很短，也不说明行情刚更新。因此同时保存两个响应时间戳和两个接收时刻，不用单一“本次刷新时间”覆盖原信息。

##### 2. 合并合同包含结构检查

QuantDash的快照是列表，单标的盘口返回对象含买卖价格数组、数量数组和毫秒时间戳。先检查symbol一致，再检查买价从高到低、卖价从低到高、价量配对及缺项。本文针对要求完整五档的任务，少档时保留“不合并”状态；这不是断言少档必然是网络丢包。

| 检查维度 | 本例规则 | 保留的解释空间 |
| --- | --- | --- |
| 标的身份 | 完整代码一致 | 不用简称近似匹配 |
| 时间差 | 绝对差不超过3000ms | 演示阈值，不是官方SLA |
| 接收时年龄 | 各自不超过5000ms | 需可信本地时钟和会话背景 |
| 价量结构 | 每侧5组、方向正确 | 缺档不填数量、不推断成交 |
| 交叉盘口 | 买一不得高于卖一 | 异常保留诊断，不自行修价 |

##### 3. 完整离线验收错时和缺卖档

以下人工数据验证边界值：刚好3000ms可以进入本例合并条件，3001ms则拒绝；卖档不足也拒绝，原数组长度不被修补。负年龄表示时钟或未来时间问题，先标记排查，而不是把它当成超新报价。

```python
import math
from copy import deepcopy

def combine(quote, depth, quote_received_ms, depth_received_ms, max_gap_ms=3000, max_age_ms=5000):
    reasons = []
    if quote["symbol"] != depth["symbol"]:
        reasons.append("symbol_mismatch")
    tq, td = quote.get("timestamp"), depth.get("timestamp")
    if not all(isinstance(t, int) and not isinstance(t, bool) for t in [tq, td]):
        return {"status": "timestamp_unknown", "reasons": reasons}
    ages = [quote_received_ms - tq, depth_received_ms - td]
    if min(ages) < 0:
        reasons.append("clock_or_future_timestamp")
    if max(ages) > max_age_ms:
        reasons.append("stale_at_receive")
    if abs(tq - td) > max_gap_ms:
        reasons.append("timestamp_gap")
    for side, descending in [("bid", True), ("ask", False)]:
        prices, volumes = depth.get(side+"_prices", []), depth.get(side+"_volumes", [])
        if len(prices) != 5 or len(volumes) != 5:
            reasons.append(side+"_levels_incomplete"); continue
        if any(not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in prices):
            reasons.append(side+"_price_invalid"); continue
        if any(not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in volumes):
            reasons.append(side+"_volume_invalid")
        if any((a <= b if descending else a >= b) for a, b in zip(prices, prices[1:])):
            reasons.append(side+"_order_invalid")
    if not reasons and depth["bid_prices"][0] > depth["ask_prices"][0]:
        reasons.append("crossed_book")
    return {"status": "accepted" if not reasons else "not_joined", "reasons": reasons,
            "quote_timestamp": tq, "depth_timestamp": td, "gap_ms": abs(tq-td),
            "quote_received_ms": quote_received_ms, "depth_received_ms": depth_received_ms,
            "quote": quote.copy(), "depth": deepcopy(depth)}

# 人工响应；3000ms和5000ms是本地演示阈值，不是服务承诺。
q = {"symbol": "600000.SH", "timestamp": 100000, "last_price": 10.0}
d = {"symbol": "600000.SH", "timestamp": 97000,
     "bid_prices": [9.99, 9.98, 9.97, 9.96, 9.95], "bid_volumes": [10]*5,
     "ask_prices": [10.01, 10.02, 10.03, 10.04, 10.05], "ask_volumes": [10]*5}
assert combine(q, d, 100100, 100200)["status"] == "accepted"
old = deepcopy(d); old["timestamp"] = 96999
assert "timestamp_gap" in combine(q, old, 100100, 100200)["reasons"]
missing = deepcopy(d); missing["ask_prices"] = missing["ask_prices"][:4]
assert combine(q, missing, 100100, 100200)["status"] == "not_joined"
assert len(missing["ask_prices"]) == 4
print(combine(q, d, 100100, 100200))
```

`accepted` 只表示满足了这套本地合同，不表示两接口具有原子一致性。两个接收时间不同时，仍要保留各自年龄，不能用较晚响应给较早那条记录重新计时。输出携带原始对象，方便复查究竟因时间还是结构被排除。

##### 4. 实际调用分别登记接收时点

下面使用相邻调用，便于说明边界，不会把相邻等同于同步。请求需要读者自己具备快照与盘口权限。Key通过环境配置，行情时间不以请求完成时刻替换。

```python
import time
from quantdash import QuantDash
with QuantDash() as qd:
    quotes = qd.quotes.get(symbols=["600000.SH"])
    quote_received_ms = time.time_ns() // 1_000_000
    depth = qd.depth.get("600000.SH")
    depth_received_ms = time.time_ns() // 1_000_000
if len(quotes) != 1:
    raise ValueError("快照数量不符合单标的请求")
# 与上节组合：result = combine(quotes[0], depth, quote_received_ms, depth_received_ms)
# 接收时刻是本地墙钟，需保证时钟可信；请求耗时另用monotonic记录。
```

如果改为并发请求，仍需在各自返回时记录接收时间，不能等两者都结束后统一打点。请求耗时应用单调时钟记录，它适合测时间间隔，不能直接拿来与Unix毫秒行情时间相减。墙钟出现跳变时要标记该轮不可比较。

##### 5. 时间阈值怎样解释才可复查

应把阈值、任务用途、会话状态和排除数量一起写进报告。午休或收盘后，简单年龄阈值会把大量合法的最后报价标为旧；这不一定是故障，而是“不能用于此刻盘中任务”的资格判断。成交稀疏的股票也可能长时间不变，年龄大并不证明供应商出错。

五档是某时刻可见挂单，不代表完整委托簿、逐笔成交、队列位置或保证成交。不要把买量大于卖量解释成主力必然进场，也不要用这条合并记录计算声称精确的真实滑点。需要更细研究时，数据粒度和模型假设都要另行增加依据。

##### 6. FAQ

**Q：1. 两个时间戳一样就一定同步吗？**

**A：** 只能说明字段值相同。它们的生成机制、精度和刷新过程还需理解，不能由相同毫秒值推出事务级一致性。

**Q：2. 缺了一档能否补成上一档的价格和零数量？**

**A：** 不应凭空制造观测。可以保留原响应并输出缺项状态，是否允许部分档位进入其他任务由独立规则决定。

**Q：3. 阈值3000ms是不是接口延迟上限？**

**A：** 不是，它只是教程的应用参数。官方服务承诺需要真实合同，不能从本地代码配置推导出来。

##### 7. 小结

合并是一项带条件的决定。保留身份、行情时点、接收时点和缺档理由，比生成一条看似完整的“当前盘口”更利于后续解释。

##### 8. 参考

- [QuantDash SDK 0.1.0快照与盘口结构](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第159行｜一套代码跑遍 A 股、美股、港股：Python 跨市场量化实战

标题：Python跨市场日线研究：统一入口、动量比较与时间货币边界

摘要：完整保留跨市场取数和分析代码，修正持有期未生效、交易所分组及前向填充误读，区分本币收益拼接与真实组合。

正文：

**一句话回答：** A股、美股和港股可以共用QuantDash的代码与日线入口，但相同字段名不代表同一交易日、币种、信息时点或交易制度，策略复用仍需要市场层验收。

##### 1. 统一证券身份，保留市场差异

| 市场 | 格式 | 示例 |
| --- | --- | --- |
| 上交所 | CODE.SH | 600519.SH |
| 深交所 | CODE.SZ | 000858.SZ |
| 北交所 | CODE.BJ | 830799.BJ |
| 美股 | TICKER.US | AAPL.US / TSLA.US / MSFT.US |
| 港股 | CODE.HK | 00700.HK / 09988.HK |

代码是字符串，港股前导零不能丢。同一klines.get调用可以传不同市场代码，实际市场、标的和周期权限仍以自己的账户与响应为准。接口入口统一减少字段搬运，不意味着不需要跨市场适配，更不能推断所有市场都有相同分钟历史或整池覆盖。

##### 2. 单标的与批量日线

保留三个市场单标的250根示例和六只股票批量例子，明确forward调整。每个trade_date是相应市场本地日期，不能随意当成UTC日。count相同也不保证起止区间相同，需要另外检查首尾日期、缺项和价格口径。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = {
    "A股_茅台": "600519.SH",
    "美股_苹果": "AAPL.US",
    "港股_腾讯": "00700.HK",
}

for label, sym in symbols.items():
    df = qd.klines.get(
        sym,
        period="1d",
        count=250,
        adjust="forward",
        to_dataframe=True,
    )
    if df.empty:
        raise ValueError("当前标的无日线，先核覆盖与权限")
    df = df.sort_values("trade_date").reset_index(drop=True)
    print(f"\n{label} ({sym})")
    print(f"  数据量: {len(df)} 条")
    print(f"  起始日: {df['trade_date'].iloc[0]}")
    print(f"  最新日: {df['trade_date'].iloc[-1]}")
    print(f"  最新收盘价: {df['close'].iloc[-1]}")
```





```python
all_symbols = ["600519.SH", "000858.SZ", "AAPL.US", "MSFT.US", "00700.HK", "09988.HK"]

dfs = qd.klines.batch(
    all_symbols,
    period="1d",
    count=250,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

for sym, df in dfs.items():
    print(f"{sym}: {len(df)} 条")
missing = set(all_symbols)-set(dfs)
if missing:
    raise ValueError(f"批量缺标的: {sorted(missing)}")
```



##### 3. 相同动量规则的理想化比较

公共价格函数先拒绝空样本、重日、非正和非有限数。20间隔动量为正时，构造至少5个收益间隔的持有块，再把信号延后一条观测；hold_days因此实际生效，而不是只写在函数注释里。多个连续正动量块可以相连。



```python
import math

def validate_daily(frame):
    if frame.empty:
        raise ValueError("日线为空")
    out = frame.sort_values("trade_date").reset_index(drop=True).copy()
    if out["trade_date"].duplicated().any():
        raise ValueError("日线日期重复")
    for col in ["open", "high", "low", "close"]:
        out[col] = pd.to_numeric(out[col], errors="raise")
        if not out[col].map(math.isfinite).all() or (out[col] <= 0).any():
            raise ValueError("价格无效")
    return out
```





```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

def momentum_strategy(df: pd.DataFrame, lookback: int = 20, hold_days: int = 5) -> dict:
    """
    动量策略：如果过去 lookback 天收益为正，持有 hold_days 天。
    """
    df = validate_daily(df)
    if len(df) <= lookback:
        raise ValueError("动量样本不足")
    df["ret"] = df["close"].pct_change(fill_method=None)
    df.loc[0, "ret"] = 0.0
    df["momentum"] = df["close"].pct_change(lookback, fill_method=None)

    if hold_days <= 0 or lookback <= 0:
        raise ValueError("持有期和回看窗必须为正")
    signals, remaining = [], 0
    for value in df["momentum"]:
        if remaining > 0:
            signals.append(1); remaining -= 1
        elif pd.notna(value) and value > 0:
            signals.append(1); remaining = hold_days - 1
        else:
            signals.append(0)
    df["signal"] = signals
    df["position"] = df["signal"].shift(1).fillna(0)

    df["strategy_ret"] = df["position"] * df["ret"]
    df["equity"] = (1 + df["strategy_ret"]).cumprod()
    df["buyhold"] = (1 + df["ret"].fillna(0)).cumprod()

    total_ret = df["equity"].iloc[-1] - 1
    bh_ret = df["buyhold"].iloc[-1] - 1
    peak = df["equity"].cummax()
    max_dd = (df["equity"] / peak - 1).min()
    sharpe = (
        df["strategy_ret"].mean() / df["strategy_ret"].std() * np.sqrt(252)
        if df["strategy_ret"].std() > 0
        else 0
    )

    return {
        "start_date": str(df["trade_date"].iloc[0]),
        "end_date": str(df["trade_date"].iloc[-1]),
        "total_return": round(total_ret, 4),
        "buyhold_return": round(bh_ret, 4),
        "max_drawdown": round(max_dd, 4),
        "sharpe": round(sharpe, 2),
        "trade_days": len(df),
    }


test_symbols = {
    "贵州茅台": "600519.SH",
    "中国平安": "601318.SH",
    "比亚迪": "002594.SZ",
    "苹果": "AAPL.US",
    "微软": "MSFT.US",
    "特斯拉": "TSLA.US",
    "腾讯": "00700.HK",
    "美团": "03690.HK",
    "小米": "01810.HK",
}

all_syms = list(test_symbols.values())

klines = qd.klines.batch(
    all_syms,
    period="1d",
    count=500,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

results = []
for name, sym in test_symbols.items():
    if sym not in klines:
        continue
    metrics = momentum_strategy(klines[sym])
    metrics["name"] = name
    metrics["symbol"] = sym
    suffix = sym.rsplit(".", 1)[-1]
    metrics["market"] = "CN" if suffix in ("SH", "SZ", "BJ") else suffix
    results.append(metrics)

result_df = pd.DataFrame(results)
print(result_df[["name", "symbol", "market", "total_return", "buyhold_return", "max_drawdown", "sharpe"]].to_string(index=False))
```



这仍是收盘到收盘的理想化持仓收益，不保证信号出现后能以旧收盘成交。无手续费、汇率、卖空、停牌或涨跌停模型；252为统一统计缩放约定。记录start/end_date以说明500根在不同市场可能覆盖不同自然时间，未经固定窗口的结果不能当作某市场更适合动量的证据。

##### 4. 按市场描述结果，不做因果归因

沪深京归为CN，避免把三个交易所误当成三个国家市场。市场均值只是所选九个样本的汇总，不能外推所有证券，也不支持“美股趋势必然更强”等判断。样本选择、观察期和成本变化都可能改变结论。



```python
summary = result_df.groupby("market").agg(
    avg_return=("total_return", "mean"),
    avg_sharpe=("sharpe", "mean"),
    avg_drawdown=("max_drawdown", "mean"),
    count=("symbol", "count"),
).round(4)

print("\n=== 按市场汇总 ===")
print(summary)
```



##### 5. 多市场收益拼接与真正组合的区别

保留三个市场各五只证券及等权计算代码，但明确它实际是全部证券的本币收益拼接，没有实现“每市场动量TopN”。使用共同本地日期标签只是一个教学对照，不是共同可交易时点。它没有汇率，因此不应称为人民币、美元或其他基准货币的真实组合收益。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

portfolio_symbols = {
    "CN": ["600519.SH", "000858.SZ", "601318.SH", "002594.SZ", "000001.SZ"],
    "US": ["AAPL.US", "MSFT.US", "GOOGL.US", "AMZN.US", "TSLA.US"],
    "HK": ["00700.HK", "09988.HK", "03690.HK", "01810.HK", "02318.HK"],
}

all_syms = [s for group in portfolio_symbols.values() for s in group]

klines = qd.klines.batch(
    all_syms,
    period="1d",
    count=250,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

if set(all_syms)-set(klines):
    raise ValueError("组合请求缺标的，不能静默改权重")
returns_dict = {}
for sym, df in klines.items():
    df = validate_daily(df)
    df["ret"] = df["close"].pct_change(fill_method=None)
    returns_dict[sym] = df.set_index("trade_date")["ret"]

returns_df = pd.DataFrame(returns_dict).dropna()

if returns_df.empty:
    raise ValueError("没有共同本地日期标签，不能拼接收益")
n_assets = len(returns_df.columns)
equal_weight = 1.0 / n_assets

portfolio_ret = returns_df.mean(axis=1)
portfolio_equity = (1 + portfolio_ret).cumprod()

total_return = portfolio_equity.iloc[-1] - 1
max_dd = (portfolio_equity / portfolio_equity.cummax() - 1).min()
sharpe = portfolio_ret.mean() / portfolio_ret.std() * np.sqrt(252) if portfolio_ret.std() > 0 else 0

print(f"本币收益等权拼接（非统一货币可交易组合）")
print(f"  标的数量: {n_assets}")
print(f"  累计收益: {total_return:.2%}")
print(f"  最大回撤: {max_dd:.2%}")
print(f"  按252约定缩放的统计值: {sharpe:.2f}")

for market, syms in portfolio_symbols.items():
    cols = [s for s in syms if s in returns_df.columns]
    if not cols:
        continue
    market_ret = returns_df[cols].mean(axis=1)
    market_equity = (1 + market_ret).cumprod()
    print(f"\n  {market} 子组合:")
    print(f"    累计收益: {market_equity.iloc[-1] - 1:.2%}")
    print(f"    最大回撤: {(market_equity / market_equity.cummax() - 1).min():.2%}")
```



做真实组合需要先选基准货币，再按统一估值时点取得价格和对应汇率，保留未开市证券的来源价格日期、资金和调仓规则。异币种本地收益平均不能代替这一步。跨市场分散可能受相关性影响，但相关性会变化，不能从接口统一推出波动必然降低。

##### 6. 对标快照保留原观测时间

保留比亚迪/特斯拉、腾讯/Meta、阿里/亚马逊、宁德时代/松下的示例代码。共同输出timestamp，缺证券显示N/A，零前收盘拒绝除法。对标只是观察，不证明公司估值可比或存在可执行套利；不能由海外涨跌直接推导本地开盘方向。



```python
from quantdash import QuantDash

qd = QuantDash()

pairs = [
    ("比亚迪 A", "002594.SZ", "特斯拉", "TSLA.US"),
    ("腾讯", "00700.HK", "Meta", "META.US"),
    ("阿里巴巴 HK", "09988.HK", "亚马逊", "AMZN.US"),
    ("宁德时代", "300750.SZ", "松下", "PCRFY.US"),
]

all_symbols = []
for pair in pairs:
    all_symbols.extend([pair[1], pair[3]])

quotes = qd.quotes.get(symbols=all_symbols, to_dataframe=True)

if quotes.empty or quotes["symbol"].duplicated().any():
    raise ValueError("快照为空或重复")
if not quotes[["last_price", "prev_close"]].apply(lambda col: col.map(lambda x: math.isfinite(float(x)))).all().all() or (quotes[["last_price", "prev_close"]] <= 0).any().any():
    raise ValueError("前收盘不可作分母")
print(quotes[["symbol", "timestamp", "last_price", "prev_close"]])

for cn_name, cn_sym, us_name, us_sym in pairs:
    cn_row = quotes[quotes["symbol"] == cn_sym]
    us_row = quotes[quotes["symbol"] == us_sym]

    cn_chg = (
        (cn_row["last_price"].values[0] - cn_row["prev_close"].values[0])
        / cn_row["prev_close"].values[0]
        if not cn_row.empty
        else None
    )
    us_chg = (
        (us_row["last_price"].values[0] - us_row["prev_close"].values[0])
        / us_row["prev_close"].values[0]
        if not us_row.empty
        else None
    )

    cn_str = f"{cn_chg:+.2%}" if cn_chg is not None else "N/A"
    us_str = f"{us_chg:+.2%}" if us_chg is not None else "N/A"

    print(f"{cn_name}({cn_sym}) {cn_str}  vs  {us_name}({us_sym}) {us_str}")
```



同一响应内各证券仍可能异步。非交易时段“最新可用”不必然等于上一交易日收盘，可能有停牌、权限或覆盖原因，应按时间和会话核对，不替接口编造统一保证。

##### 7. 日历、货币与会话分开处理

下面保留价格表拼接，但只展示共同本地日期，去掉将ffill当作同步交易日的做法。需要估值时可在明确价格年龄和可得时间后前向沿用，不能把填充价格用于伪造交易机会。



```python
cn_df = klines["600519.SH"].set_index("trade_date")["close"].rename("maotai")
us_df = klines["AAPL.US"].set_index("trade_date")["close"].rename("aapl")

merged = pd.concat([cn_df, us_df], axis=1)

observed = merged.copy()
merged = observed.dropna()
print(f"共同本地日期标签（不是同时收盘）: {len(merged)} 天")
```



A股通常按Asia/Shanghai解释，港股按Asia/Hong_Kong，美股按America/New_York处理夏令时，不能全年固定EST。午休、提前收盘及节假日要用实际会话资料。本币收益可用于某些单标的描述，基准货币组合还必须考虑汇率。

##### 8. 可继续研究的问题

| 方向 | 额外需要的约束 |
| --- | --- |
| 跨市场动量传导 | 先后收盘可得时刻、非同步收益 |
| A/H波动比较 | 同公司身份、货币和观察窗口 |
| 相关性状态变化 | 足够样本、窗口与危机期定义 |
| 60/30/10全球配置 | 统一估值/汇率/调仓/成本及实际资产范围 |
| 行业轮动迁移 | 历史行业与成分信息的时间版本 |

##### 9. 小结

统一入口让数据组织更直接，却没有消除市场制度和时间差。先固定证券、窗口、调整口径，再分别验证信息可得、日历和币种，才能比较同一策略的有限样本结果。全文保留数据、策略、市场汇总、组合示意和对标模块，没有新增实测表现或收益承诺。

##### 10. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第205行｜五档盘口 API 的时间戳和行情快照不一致，多久才不能拼表？

标题：盘口和最新价差几秒还能放一起吗？先定义你的使用条件

摘要：从任务资格解释时间差、陈旧和缺档，提供人工边界测试与真实响应接线，避免把组合记录当原子市场快照。

正文：

**一句话回答：** “多久不能拼”应由你的任务定义，接口不会替你给出统一答案；时间差、报价年龄和五档结构至少要一起看。

##### 1. 相隔一秒和同一秒，不是全部问题

即便快照与盘口只差一秒，如果它们都已很旧，就不适合被标为当前市场状态；反过来，一个成交很稀疏的证券时间戳偏旧，也不必然说明接口故障。需要先说清楚这条数据要支持何种决策，才能解释阈值。看板展示可以容忍的差异，不能自动搬到高频成交研究。

同一进程里先后调用两个方法，也没有建立原子快照。它只说明请求安排相邻，不能重建两次响应之间发生了什么。正确输出应该保留两份观测，并附上为什么可以组合或为什么暂不组合的判定。

##### 2. 把“时间差小”拆成几个条件

服务端timestamp与本地收到响应的时间有不同职责。前者描述数据中的时点，后者用于记录本次采样，二者差值还依赖机器时钟是否可信。测请求耗时另用单调时钟，不把它与Unix毫秒混算。两个接口都要各自登记接收时间，等最后一个结束再统一写时间会掩盖先到响应的等待。

| 条件 | 不通过时怎样表述 |
| --- | --- |
| 完整证券代码一致 | 标的不同，不连接 |
| 两个行情时点足够接近 | 超过本任务阈值，不当同一组 |
| 每条在接收时仍可用 | 已陈旧或时钟待核 |
| 买卖数组方向和配对成立 | 结构不完整，保留原响应 |
| 买一卖一关系可解释 | 交叉等异常单独诊断 |

##### 3. 用反例检验合并条件

以下仅为人工示例，3000ms差和5000ms年龄是为了说明判断边界，不是官方延迟承诺。它既测试阈值边界，也测试少一个卖档，不会为了生成完整一行而填入价格或数量。

```python
import math
from copy import deepcopy

def combine(quote, depth, quote_received_ms, depth_received_ms, max_gap_ms=3000, max_age_ms=5000):
    reasons = []
    if quote["symbol"] != depth["symbol"]:
        reasons.append("symbol_mismatch")
    tq, td = quote.get("timestamp"), depth.get("timestamp")
    if not all(isinstance(t, int) and not isinstance(t, bool) for t in [tq, td]):
        return {"status": "timestamp_unknown", "reasons": reasons}
    ages = [quote_received_ms - tq, depth_received_ms - td]
    if min(ages) < 0:
        reasons.append("clock_or_future_timestamp")
    if max(ages) > max_age_ms:
        reasons.append("stale_at_receive")
    if abs(tq - td) > max_gap_ms:
        reasons.append("timestamp_gap")
    for side, descending in [("bid", True), ("ask", False)]:
        prices, volumes = depth.get(side+"_prices", []), depth.get(side+"_volumes", [])
        if len(prices) != 5 or len(volumes) != 5:
            reasons.append(side+"_levels_incomplete"); continue
        if any(not isinstance(x, (int, float)) or not math.isfinite(x) or x <= 0 for x in prices):
            reasons.append(side+"_price_invalid"); continue
        if any(not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in volumes):
            reasons.append(side+"_volume_invalid")
        if any((a <= b if descending else a >= b) for a, b in zip(prices, prices[1:])):
            reasons.append(side+"_order_invalid")
    if not reasons and depth["bid_prices"][0] > depth["ask_prices"][0]:
        reasons.append("crossed_book")
    return {"status": "accepted" if not reasons else "not_joined", "reasons": reasons,
            "quote_timestamp": tq, "depth_timestamp": td, "gap_ms": abs(tq-td),
            "quote_received_ms": quote_received_ms, "depth_received_ms": depth_received_ms,
            "quote": quote.copy(), "depth": deepcopy(depth)}

# 人工响应；3000ms和5000ms是本地演示阈值，不是服务承诺。
q = {"symbol": "600000.SH", "timestamp": 100000, "last_price": 10.0}
d = {"symbol": "600000.SH", "timestamp": 97000,
     "bid_prices": [9.99, 9.98, 9.97, 9.96, 9.95], "bid_volumes": [10]*5,
     "ask_prices": [10.01, 10.02, 10.03, 10.04, 10.05], "ask_volumes": [10]*5}
assert combine(q, d, 100100, 100200)["status"] == "accepted"
old = deepcopy(d); old["timestamp"] = 96999
assert "timestamp_gap" in combine(q, old, 100100, 100200)["reasons"]
missing = deepcopy(d); missing["ask_prices"] = missing["ask_prices"][:4]
assert combine(q, missing, 100100, 100200)["status"] == "not_joined"
assert len(missing["ask_prices"]) == 4
print(combine(q, d, 100100, 100200))
```

得到accepted时仍应叫“满足本任务条件的组合”，不应叫“交易所同一瞬间的完整订单簿”。本例严格要求五档，因为该任务的后续指标依赖五档；其他任务可以接受部分档位，但必须单独命名和验收，不能悄悄复用完整五档指标。

##### 4. 换成真实响应，哪些字段不能丢

QuantDash快照默认是列表，盘口按单标的返回带价量数组的对象。读者可使用自己的权限环境接入，分别保留证券、原timestamp和本地接收时刻，再调用上节函数。

```python
import time
from quantdash import QuantDash
with QuantDash() as qd:
    quotes = qd.quotes.get(symbols=["600000.SH"])
    quote_received_ms = time.time_ns() // 1_000_000
    depth = qd.depth.get("600000.SH")
    depth_received_ms = time.time_ns() // 1_000_000
if len(quotes) != 1:
    raise ValueError("快照数量不符合单标的请求")
# 与上节组合：result = combine(quotes[0], depth, quote_received_ms, depth_received_ms)
# 接收时刻是本地墙钟，需保证时钟可信；请求耗时另用monotonic记录。
```

并发调用可能减少等待，却不会消除市场异步。并发后仍要把每个响应的到达时间分开，异常和空返回也要保留。如果本地时钟跳变，年龄指标不可信，应让该轮退出时间资格判断，而不是把负数年龄剪成零。

##### 5. 缺档和陈旧不能直接变成市场故事

卖档少，不意味着有人撤单，更不意味着某种主力操作。可能存在可见价位本就较少、字段不完整、解析问题等不同情况；时间戳较旧也可能来自会话结束或不活跃交易。没有逐笔与更完整的证据，应把它们留作观测和排除理由。

报告可以列本轮通过多少、因错时排除多少、因缺档排除多少，并附阈值及会话定义。调整阈值后样本资格会变化，这属于敏感性分析，不是证明供应商延迟改善。五档数据不提供自己的委托排队信息，无法保证按显示价格成交。

两条时间相近不代表完全同步，更不代表本地阈值就是服务端延迟承诺。

##### 6. FAQ

**Q：1. 如果把请求改成并行，还要检查时间差吗？**

**A：** 要。并行只是缩短客户端等待，服务端两类观测仍可能不同时更新，必须检查各自timestamp。

**Q：2. 收盘后年龄都很大，应判定服务坏了吗？**

**A：** 不能。先看交易会话和任务目的，最后有效观测可能合法，只是不适合继续作为盘中即时输入。

**Q：3. 只需要前三档，可以忽略后两档吗？**

**A：** 可以设计三档任务，但要有独立指标名称、结构验收和限制，不能把部分深度称为完整五档结果。

##### 7. 小结

时间阈值是一种可解释的应用选择。让合并结果带着原观测和排除原因，才不会用表格整齐掩盖市场信息不同步。

##### 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-18_1300_C_csdn -->
#### CSDN

来源：Sheet2 第202行｜股票拆分前后成交量怎么比较？先把价格口径与数量口径分开

标题：拆分前后成交量怎样比较：保留原字段，用事件边界分段

摘要：用人工2:1情景区分连续价格与原始数量，说明因子能标记边界但不能自动证明成交量调整规则。

正文：

**一句话回答：** 价格复权和成交数量口径是两件事，因子能提示价格序列的变化边界，却不能直接证明成交量应乘哪一个倍数。

##### 1. 为什么“价格连续”仍会看到放量断点

假设一股拆成两股，拆分前价格100、成交100股，拆分后价格50、成交200股。两天价格乘数量都为一万元，原始股数却翻倍。若把历史价格调到连续口径，再把原始成交量放进同一个放量指标，就可能把制度性的数量变化误读为交易热度变化。这只是人工情景，不对应某只股票的真实拆分记录。

更复杂的是，行情中的volume未必就是本例的“股”：它可能具有市场和产品相关的单位。不能从数值大小或价格是否连续倒推单位，更不能把一个市场的惯例传播到全部代码。

##### 2. 数据层先保留原字段和标签

取日线时明确 `adjust`，保留 `volume` 原值、代码、时间、周期、请求调整标签和拉取信息。QuantDash客户端有 `klines.ex_factors` 返回 `timestamp` 与 `ex_factor`，可用来检查价格因子变化；该结构并不是现金分红明细，也未提供能直接证明成交数量单位的字段。缺少数量处理依据时，选择按事件前后分段，而不是自创“复权量”。

| 数据对象 | 能用于什么 | 不能直接推断什么 |
| --- | --- | --- |
| 原始volume | 在已知单位内比较数量 | 不能只因调价就认为同比例调量 |
| adjust标签 | 说明请求价格口径 | 不证明volume受到了同样变换 |
| ex_factor序列 | 标记因子变化和待核查边界 | 不等于拆股比例或现金分红金额明细 |
| 当地交易日 | 对齐研究窗口 | 不替代市场事件和单位资料 |

##### 3. 用人工样本揭示错误比较

下面把拆分前价格乘0.5以示意价格连续，成交量却始终保留原样。分段内比值不跨边界计算，因此事件第一日返回空值，避免把两种数量基准硬接起来。代码还给出因子变化检测器，第一条因子只作为观测基线，不能当作发生事件的证据。

```python
import pandas as pd

# 人工2:1拆分情景；日期、价格、数量都只是教学样本。
daily = pd.DataFrame({"trade_date": ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"],
                      "close": [100.0, 102.0, 51.0, 52.0],
                      "volume": [100, 100, 200, 200],
                      "segment": ["before", "before", "after", "after"]})
daily["adjust"] = "none"
daily["volume_unit"] = "synthetic_shares"
daily["continuous_price_demo"] = daily["close"] * [0.5, 0.5, 1.0, 1.0]
daily["within_segment_volume_ratio"] = daily.groupby("segment")["volume"].transform(
    lambda x: x / x.shift(1))
assert daily.loc[2, "volume"] / daily.loc[1, "volume"] == 2
assert daily.loc[2, "continuous_price_demo"] == daily.loc[1, "continuous_price_demo"]
assert pd.isna(daily.loc[2, "within_segment_volume_ratio"])
print(daily)

def factor_change_dates(factors):
    f = factors.copy().sort_values("timestamp")
    if f["timestamp"].duplicated().any():
        raise ValueError("因子时间重复")
    f["ex_factor"] = pd.to_numeric(f["ex_factor"], errors="raise")
    if f["ex_factor"].isna().any() or (f["ex_factor"] <= 0).any():
        raise ValueError("因子缺失或非正")
    # 第一个已见因子是基线，不当作刚发生事件。
    changed = f["ex_factor"].ne(f["ex_factor"].shift()) & f["ex_factor"].shift().notna()
    return f.loc[changed, ["timestamp", "ex_factor"]]

```

这组断言说明：连续价格与原始数量突变完全可以同时出现。它没有建立任何真实股票的拆分比例，也没有给出通用换算公式。如果拿不到事件或数量单位资料，最多把跨边界比较标为待核，不应为了让曲线好看而悄悄填入调整量。

##### 4. 真实接口如何接线

以下是有相应数据权限时的读者自测入口。代码不把获取因子等同于获得交易事件档案，也不自动将因子倍数应用到volume。对固定历史窗口，应补充毫秒起止并核对返回覆盖；因子变化需要窗口前的基线，只有窗口内第一条记录可能不足以判断首次变化。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    prices = qd.klines.get("600000.SH", period="1d", count=100,
                            adjust="none", to_dataframe=True)
    factors = qd.klines.ex_factors(["600000.SH"], to_dataframe=True)
# prices保留volume原列；factors使用timestamp/ex_factor，不能据此认定现金分红金额。
# 事件窗口与价格窗口需进一步核对，特别是窗口前一个有效因子。

```

如果日线与因子以不同时间锚点表示同一交易日，先按对应市场时区解释时间，再形成经过核对的事件标记，不要靠数组行号拼接。缺因子的日期不能默认因子为1，空结果也不能解释为窗口内绝无事件。

##### 5. 研究中保守的两种做法

数量口径未核实，可以先在明确边界两侧分别计算均量或放量比例，要求每段有足够预热样本；另一种是只比较单位、市场和事件状态一致的样本。两者都会减少可用区间，但保留了比较含义。若后来获得完整可靠的数量调整规则，再作为一个新的派生字段计算，并登记来源、规则版本和适用范围，不覆盖原volume。

窗口内停牌、零成交和数据缺失仍要分开。零不是缺，缺也不应填零。跨事件的分段处理只解决口径连续性，并不自动处理所有成交异常，更不说明放量会带来何种价格方向。

因子变化不代表成交数量已按同一规则调整，未知单位时本例仅适用于明确分段内的比较。

##### 6. FAQ

**Q：1. 前复权价连续，是不是意味着成交量也已经调整？**

**A：** 不能据此判断。请求中的价格调整标签与数量字段处理需要分别核实，未知时保留原值并标记限制。

**Q：2. 因子翻倍就一定是一拆二吗？**

**A：** 不一定。因子反映价格调整关系，其变化可能涉及不同事件组合，不能替代真实事件说明或数量单位资料。

**Q：3. 没有可信事件记录还能研究放量吗？**

**A：** 可以缩小到口径明确的同类样本，或把疑似边界分开计算并披露排除规则，不能把未知当作无事件。

##### 7. 小结

先保存原数量，再说明价格调整和事件边界。宁可少比较一段无法解释的数据，也不要用一个价格因子制造看似精确的数量口径。

##### 8. 参考

- [QuantDash SDK 0.1.0日线及因子接口](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第156行｜用 Python + backtrader 做专业级策略回测

标题：QuantDash接入backtrader：日线映射、订单回报、多标的与报告

摘要：完整保留事件驱动回测流程，修正入场价、未完成订单、参数搜索资金保存与收益统计口径，明确A股真实成交限制未自动建模。

正文：

**一句话回答：** QuantDash提供历史数据，backtrader组织事件、订单、仓位与分析器；框架不会自动补齐真实市场规则，数据时点、成交假设和订单状态仍要明确验收。

##### 1. 安装与两层职责

pandas适合快速检查信号和因子，事件驱动框架适合把订单与仓位变化组织起来。本例保留双均线、止盈止损、参数搜索、多标的与报告的完整路径，不声称已经做过真实回测或获得任何收益。安装命令由读者自行执行，Key通过环境变量提供。



```bash
pip install quantdash backtrader pandas matplotlib
```



##### 2. 先把日线映射为可靠输入

backtrader的PandasData需要时间索引和OHLCV映射。QuantDash的日线DataFrame提供交易日列，下面公共函数先拒绝空样本、重日、非有限数、非正价格和不合理包络。示例映射只支持1d，分钟线不能丢掉日内时间后沿用相同索引。将此公共函数与后续片段置于同一脚本。



```python
import math
import pandas as pd

def prepare_daily_frame(frame, period="1d"):
    if period != "1d":
        raise ValueError("本数据映射只验收日线，分钟线需独立时间索引")
    if frame.empty:
        raise ValueError("没有日线")
    out = frame.sort_values("trade_date").reset_index(drop=True).copy()
    if out["trade_date"].duplicated().any():
        raise ValueError("日线时间重复")
    for col in ["open", "high", "low", "close", "volume"]:
        out[col] = pd.to_numeric(out[col], errors="raise")
        if not out[col].map(math.isfinite).all():
            raise ValueError("数据含缺失或非有限数")
    if (out[["open", "high", "low", "close"]] <= 0).any().any() or (out["volume"] < 0).any():
        raise ValueError("价格/数量不合法")
    if ((out["high"] < out[["open", "close"]].max(axis=1)) | (out["low"] > out[["open", "close"]].min(axis=1)) | (out["high"] < out["low"])).any():
        raise ValueError("OHLC包络异常")
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    return out.set_index("trade_date")
```





```python
import pandas as pd
import backtrader as bt
from quantdash import QuantDash

def load_quantdash_data(symbol: str, count: int = 500, period: str = "1d") -> bt.feeds.PandasData:
    qd = QuantDash()

    df = qd.klines.get(
        symbol,
        period=period,
        count=count,
        adjust="forward",
        to_dataframe=True,
    )
    df = prepare_daily_frame(df, period)

    df = df.rename(columns={
        "open": "open",
        "high": "high",
        "low": "low",
        "close": "close",
        "volume": "volume",
    })

    data = bt.feeds.PandasData(
        dataname=df,
        open="open",
        high="high",
        low="low",
        close="close",
        volume="volume",
        openinterest=-1,
    )

    return data
```



价格使用forward作信号研究，但它不等于真实成交价格。严格撮合还需不复权价格、当时限价、停牌、可卖数量等资料，不能仅凭调整后的OHLC声称可真实成交。数量单位也需另核实，数据映射本身不会转换交易单位。

##### 3. 双均线信号与未完成订单

20/60均线交叉只生成订单意图。保存未完成order，收到Completed或失败状态后才放开下一次提交，避免每根bar重复下单。常规市场单按框架默认在后续bar处理，不应把当前收盘信号自动视作同价成交。



```python
import backtrader as bt

class DualMA(bt.Strategy):
    params = (
        ("short_period", 20),
        ("long_period", 60),
    )

    def __init__(self):
        self.order = None
        self.ma_short = bt.indicators.SimpleMovingAverage(
            self.data.close, period=self.params.short_period,
        )
        self.ma_long = bt.indicators.SimpleMovingAverage(
            self.data.close, period=self.params.long_period,
        )
        self.crossover = bt.indicators.CrossOver(self.ma_short, self.ma_long)

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status in [order.Partial, order.Completed] and order.isbuy():
            self.entry_price = order.executed.price
        if order.status == order.Partial:
            return
        if order.status in [order.Canceled, order.Margin, order.Rejected, order.Expired]:
            print("订单未完成:", order.getstatusname())
        self.order = None

    def next(self):
        if self.order is not None:
            return
        if not self.position:
            if self.crossover > 0:
                self.order = self.buy()
        elif self.crossover < 0:
            self.order = self.close()
```



##### 4. 数据、策略、费用和分析器组合

保留600519.SH、800根、初始100万元、演示单边费率0.001和风险无风险率参数。单标的每次100股只是基本整手示意，不包含最低佣金、印花税、涨跌停队列或所有实际交易规则。图表和分析器输出都需要读者执行后取得，这里不填造数值。



```python
import backtrader as bt
import pandas as pd
from quantdash import QuantDash

def load_quantdash_data(symbol: str, count: int = 500) -> bt.feeds.PandasData:
    qd = QuantDash()
    df = qd.klines.get(
        symbol, period="1d", count=count,
        adjust="forward", to_dataframe=True,
    )
    df = prepare_daily_frame(df)
    return bt.feeds.PandasData(
        dataname=df,
        open="open", high="high", low="low",
        close="close", volume="volume", openinterest=-1,
    )

class DualMA(bt.Strategy):
    params = (
        ("short_period", 20),
        ("long_period", 60),
    )

    def __init__(self):
        self.order = None
        self.ma_short = bt.indicators.SMA(self.data.close, period=self.p.short_period)
        self.ma_long = bt.indicators.SMA(self.data.close, period=self.p.long_period)
        self.crossover = bt.indicators.CrossOver(self.ma_short, self.ma_long)

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status in [order.Partial, order.Completed] and order.isbuy():
            self.entry_price = order.executed.price
        if order.status == order.Partial:
            return
        if order.status in [order.Canceled, order.Margin, order.Rejected, order.Expired]:
            print("订单未完成:", order.getstatusname())
        self.order = None

    def next(self):
        if self.order is not None:
            return
        if not self.position:
            if self.crossover > 0:
                self.order = self.buy()
        elif self.crossover < 0:
            self.order = self.close()


cerebro = bt.Cerebro()

data = load_quantdash_data("600519.SH", count=800)
cerebro.adddata(data)

cerebro.addstrategy(DualMA)
cerebro.addsizer(bt.sizers.FixedSize, stake=100)

cerebro.broker.setcash(1_000_000)
cerebro.broker.setcommission(commission=0.001)

cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe", riskfreerate=0.02)
cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")
cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")

print(f"初始资金: {cerebro.broker.getvalue():,.0f}")

results = cerebro.run()
strategy = results[0]

print(f"最终资金: {cerebro.broker.getvalue():,.0f}")
print(f"总收益率: {(cerebro.broker.getvalue() / 1_000_000 - 1) * 100:.2f}%")

sharpe = strategy.analyzers.sharpe.get_analysis()
dd = strategy.analyzers.drawdown.get_analysis()
trades = strategy.analyzers.trades.get_analysis()

print(f"夏普比率: {sharpe.get('sharperatio', 'N/A')}")
print(f"最大回撤: {dd.max.drawdown:.2f}%")
print("总订单交易记录:", trades.get("total", {}).get("total", 0))

cerebro.plot(style="candlestick")
```



##### 5. 止盈止损以实际成交回报为基准

入场价在notify_order中读取executed.price，不能下单时把信号收盘价写成成交价。5%止损和15%止盈仍保留为示例参数。next按bar收盘评价后发出订单，这是收盘规则，不是盘中触价立即成交的保护单；跳空和实际成交价格可能越过阈值。



```python
import backtrader as bt

class DualMAWithRisk(bt.Strategy):
    params = (
        ("short_period", 20),
        ("long_period", 60),
        ("stop_loss", 0.05),
        ("take_profit", 0.15),
    )

    def __init__(self):
        self.order = None
        self.ma_short = bt.indicators.SMA(self.data.close, period=self.p.short_period)
        self.ma_long = bt.indicators.SMA(self.data.close, period=self.p.long_period)
        self.crossover = bt.indicators.CrossOver(self.ma_short, self.ma_long)
        self.entry_price = None

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status in [order.Partial, order.Completed] and order.isbuy():
            self.entry_price = order.executed.price
        if order.status == order.Partial:
            return
        if order.status in [order.Canceled, order.Margin, order.Rejected, order.Expired]:
            print("订单未完成:", order.getstatusname())
        self.order = None

    def next(self):
        if self.order is not None:
            return
        if not self.position:
            if self.crossover > 0:
                self.order = self.buy()
        else:
            current = self.data.close[0]
            pnl_pct = (current - self.entry_price) / self.entry_price

            if pnl_pct <= -self.p.stop_loss:
                self.order = self.close()
                self.log(f"止损平仓 | 亏损 {pnl_pct:.2%}")
            elif pnl_pct >= self.p.take_profit:
                self.order = self.close()
                self.log(f"止盈平仓 | 盈利 {pnl_pct:.2%}")
            elif self.crossover < 0:
                self.order = self.close()
                self.log(f"信号平仓 | 盈亏 {pnl_pct:.2%}")

    def log(self, txt):
        dt = self.data.datetime.date(0)
        print(f"[{dt}] {txt}")
```



##### 6. 参数搜索与样本外

短窗10到30步长5、长窗40到80步长10组成网格。optreturn=False保留完整策略，单进程便于脚本复现，独立FinalValue分析器在每次运行结束保存资金，避免事后读共享broker状态。最高夏普仍可能过拟合，要按时间划分训练、验证并冻结参数，不能在测试集继续择优。



```python
import backtrader as bt

cerebro = bt.Cerebro()

data = load_quantdash_data("600519.SH", count=800)
cerebro.adddata(data)

cerebro.optstrategy(
    DualMA,
    short_period=range(10, 31, 5),
    long_period=range(40, 81, 10),
)

cerebro.broker.setcash(1_000_000)
cerebro.broker.setcommission(commission=0.001)
class FinalValue(bt.Analyzer):
    def stop(self):
        self.rets = {"value": self.strategy.broker.getvalue()}

cerebro.addanalyzer(FinalValue, _name="final_value")
cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe")

results = cerebro.run(optreturn=False, maxcpus=1)

param_results = []
for run in results:
    for strategy in run:
        sharpe_info = strategy.analyzers.sharpe.get_analysis()
        sr = sharpe_info.get("sharperatio", None)
        param_results.append({
            "short": strategy.params.short_period,
            "long": strategy.params.long_period,
            "sharpe": sr,
            "final_value": strategy.analyzers.final_value.get_analysis()["value"],
        })

import pandas as pd
param_df = pd.DataFrame(param_results).sort_values("sharpe", ascending=False, na_position="last")
print("=== 参数优化结果 ===")
print(param_df.head(10).to_string(index=False))
```



##### 7. 多证券动量再平衡

五只股票、20间隔动量、每20次策略调用调仓、Top2等权研究逻辑保留。新增2%现金缓冲和100股取整，降低理想满仓分配的资金不足问题；仍不保证订单可成交。待完成订单未清空时不再次调仓，所有数据当前日期一致才排名。不同数据起点、停牌及退市缺口仍需样本层处理。



```python
import backtrader as bt
import pandas as pd
from quantdash import QuantDash

def load_data(symbol: str, count: int = 500) -> bt.feeds.PandasData:
    qd = QuantDash()
    df = qd.klines.get(
        symbol, period="1d", count=count,
        adjust="forward", to_dataframe=True,
    )
    df = prepare_daily_frame(df)
    return bt.feeds.PandasData(
        dataname=df,
        open="open", high="high", low="low",
        close="close", volume="volume", openinterest=-1,
    )


class MultiStockMomentum(bt.Strategy):
    params = (("momentum_period", 20), ("rebalance_interval", 20),
              ("top_n", 2), ("cash_buffer", 0.02), ("lot", 100))
    def __init__(self):
        self.counter = 0
        self.pending = {}
        self.momentums = {d._name: bt.indicators.RateOfChange(d.close, period=self.p.momentum_period) for d in self.datas}
    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status == order.Partial:
            return
        self.pending.pop(order.data._name, None)
        if order.status != order.Completed:
            print("调仓订单未完成:", order.data._name, order.getstatusname())
    def next(self):
        self.counter += 1
        if self.pending or self.counter % self.p.rebalance_interval:
            return
        usable = [d for d in self.datas if len(d) > self.p.momentum_period
                  and d.datetime.date(0) == self.datetime.date(0)]
        if len(usable) != len(self.datas):
            return
        rankings = sorted(usable, key=lambda d: self.momentums[d._name][0], reverse=True)
        selected = {d._name for d in rankings[:self.p.top_n]}
        equity = self.broker.getvalue()
        # 先提交降低仓位的订单，再提交增加仓位；不代表真实成交顺序保证。
        targets = {}
        for d in self.datas:
            cash = equity*(1-self.p.cash_buffer)/self.p.top_n if d._name in selected else 0
            targets[d] = int(cash / d.close[0] / self.p.lot) * self.p.lot
        for reducing in [True, False]:
            for d, target in targets.items():
                current = self.getposition(d).size
                if target == current or (target < current) != reducing:
                    continue
                order = self.order_target_size(d, target=target)
                if order:
                    self.pending[d._name] = order


cerebro = bt.Cerebro()

symbols = {
    "maotai": "600519.SH",
    "pingan": "601318.SH",
    "byd": "002594.SZ",
    "catl": "300750.SZ",
    "wuliangye": "000858.SZ",
}

for name, sym in symbols.items():
    data = load_data(sym, count=500)
    data._name = name
    cerebro.adddata(data, name=name)

cerebro.addstrategy(MultiStockMomentum)
cerebro.broker.setcash(1_000_000)
cerebro.broker.setcommission(commission=0.001)

cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe")
cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")

print(f"初始资金: {cerebro.broker.getvalue():,.0f}")

results = cerebro.run()
st = results[0]

print(f"最终资金: {cerebro.broker.getvalue():,.0f}")
print(f"总收益率: {(cerebro.broker.getvalue() / 1_000_000 - 1) * 100:.2f}%")

sharpe = st.analyzers.sharpe.get_analysis()
dd = st.analyzers.drawdown.get_analysis()
print(f"夏普比率: {sharpe.get('sharperatio', 'N/A')}")
print(f"最大回撤: {dd.max.drawdown:.2f}%")
```



##### 8. 复用数据源类

QuantDashData.create封装取数与日线验收，不隐藏错误或改用其他来源。非1d会被拒绝，防止分钟数据全部压到交易日索引。多证券应用还应固定共同历史窗口、检查证券清单，不要只靠请求count假定完全对齐。



```python
import pandas as pd
import backtrader as bt
from quantdash import QuantDash


class QuantDashData(bt.feeds.PandasData):
    """QuantDash 数据源封装，直接传 symbol 即可"""

    @classmethod
    def create(
        cls,
        symbol: str,
        period: str = "1d",
        count: int = 500,
        adjust: str = "forward",
        api_key: str = None,
    ):
        qd = QuantDash(api_key=api_key) if api_key else QuantDash()

        df = qd.klines.get(
            symbol,
            period=period,
            count=count,
            adjust=adjust,
            to_dataframe=True,
        )
        df = prepare_daily_frame(df, period)

        return cls(
            dataname=df,
            open="open",
            high="high",
            low="low",
            close="close",
            volume="volume",
            openinterest=-1,
        )


cerebro = bt.Cerebro()
cerebro.adddata(QuantDashData.create("600519.SH", count=800))
cerebro.addstrategy(DualMA)
cerebro.addsizer(bt.sizers.FixedSize, stake=100)
cerebro.broker.setcash(1_000_000)
cerebro.run()
```



##### 9. 分开解释收益、回撤与交易数

Returns分析器的rtot是对数累计收益，使用expm1还原简单收益；回撤长度按bar数解释。胜率分母用已平仓交易，未平仓不能当作失败或成功交易塞进分母。没有完成交易时，统计可能没有对应字段，应保留N/A或零计数的实际含义。



```python
import backtrader as bt

cerebro = bt.Cerebro()

data = load_quantdash_data("600519.SH", count=800)
cerebro.adddata(data)
cerebro.addstrategy(DualMAWithRisk, stop_loss=0.05, take_profit=0.15)
cerebro.addsizer(bt.sizers.FixedSize, stake=100)

cerebro.broker.setcash(1_000_000)
cerebro.broker.setcommission(commission=0.001)

cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe", riskfreerate=0.02)
cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")
cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
cerebro.addanalyzer(bt.analyzers.Returns, _name="returns")
cerebro.addanalyzer(bt.analyzers.VWR, _name="vwr")

results = cerebro.run()
st = results[0]

print("=" * 50)
print("回测报告")
print("=" * 50)

returns = st.analyzers.returns.get_analysis()
import math
print(f"总简单收益率: {math.expm1(returns.get('rtot', 0)) * 100:.2f}%")
print(f"年化收益率: {returns.get('rnorm', 0) * 100:.2f}%")

sharpe = st.analyzers.sharpe.get_analysis()
print(f"夏普比率:   {sharpe.get('sharperatio', 'N/A')}")

vwr = st.analyzers.vwr.get_analysis()
print(f"变异加权收益: {vwr.get('vwr', 'N/A')}")

dd = st.analyzers.drawdown.get_analysis()
print(f"最大回撤:   {dd.max.drawdown:.2f}%")
print(f"最长回撤bar数: {dd.max.len}")

trades = st.analyzers.trades.get_analysis()
print(f"\n交易统计:")
print("  总交易记录:", trades.get("total", {}).get("total", 0))
if hasattr(trades, 'won') and hasattr(trades.won, 'total'):
    print(f"  盈利: {trades.won.total}")
    print(f"  亏损: {trades.lost.total}")
    closed = trades.get("total", {}).get("closed", 0)
    win_rate = trades.won.total / closed * 100 if closed > 0 else 0
    print(f"  胜率: {win_rate:.1f}%")
```



##### 10. pandas与框架的选择

| 维度 | pandas手写 | backtrader |
| --- | --- | --- |
| 起步 | 便于检查列式信号 | 需要理解data/strategy/broker/order |
| 仓位与订单 | 自行维护时间关系 | 有事件组织，但仍需订单状态逻辑 |
| 止损 | 自行定义路径与成交 | 可用策略或订单实现，非自动真实化 |
| 多标的 | 自己对齐与维护现金 | 可组织多数据流，日期仍需验收 |
| 费用 | 手动扣减 | 可配置，真实税费与冲击需扩展 |
| 参数与图表 | 自建循环和matplotlib | 提供网格与plot接口 |
| 实盘 | 需独立交易实现 | 需匹配broker适配及实际权限 |

从快速研究进入事件模拟时，要同时升级数据、成交和约束检查。默认引擎不是A股规则证明，也不会因使用框架就消除未来函数。T+1、整手、涨跌停、停牌、费用、滑点及信号可得时间必须按具体研究另行建模。

##### 11. 小结

数据层、策略层、订单回报和报告分别有明确职责。保留完整处理链、可失败输入和未完成订单信息，比给模板冠以“专业级”更重要。本文只进行了代码静态与逻辑复核，没有执行策略、联网行情或实盘操作。

##### 12. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第202行｜股票拆分前后成交量怎么比较？先把价格口径与数量口径分开

标题：拆分后的成交量翻倍，真能说明放量了吗？

摘要：用相同交易金额的人工情景说明数量可比性，区分因子证据与公司行为档案，给出分段研究办法。

正文：

**一句话回答：** 成交量突然翻倍未必是交易热情翻倍；在拆分等事件附近，先证明两边的数量单位和价格口径可以比较。

##### 1. 一笔相同规模的交易，会显示不同数量

用一个纯教学情景理解：拆分前100元成交100股，拆分后50元成交200股，交易金额都为一万元。如果只看股数同比，就会把经济规模相近的两次交易解释成翻倍放量。再把前面的价格调整到50元附近，图形会显得更连续，但连续的只是派生价格，不是全部字段都获得了同一含义。

这也是为什么不能拿调整后的收盘价反向推导成交量该乘什么系数。真实返回中数量单位可能依市场、标的或数据产品不同而不同，只有价格与数量相乘“差不多像金额”也不足以证明单位。本文选择保留观测、限制比较，而非构造一个无依据的统一量。

##### 2. 哪些信息已经知道，哪些仍然未知

日线请求可以明确 `adjust`；volume是收到的数量字段，应作为独立原始值保存。QuantDash的因子接口在客户端结构里返回时间和 `ex_factor`，这为寻找价格调整边界提供了线索，但它没有自动告诉你现金分红金额、拆分细节或数量调整是否已经处理。

| 判断目标 | 需要的依据 |
| --- | --- |
| 价格按什么口径展示 | 请求adjust和对应返回 |
| 数量是股、手还是其他单位 | 该市场及标的的明确字段说明 |
| 是否发生影响可比性的事件 | 可靠事件资料或经过核对的因子变化 |
| 是否能跨事件计算均量 | 数量口径及调整规则均已说明 |

如果最后一项还不成立，合理答案是暂时不做跨界比值。研究程序不应该把“缺少依据”转换成默认系数1。

##### 3. 先让示例诚实地暴露边界

下面完全采用人工数据，展示2:1情景中价格可以连续、原始量可以变化。段内数量比值只比较同一口径，边界的第一行没有可比前值，因此保留空值。附带的因子函数只找观察到的变化，不会把第一条记录误记为新事件。

```python
import pandas as pd

# 人工2:1拆分情景；日期、价格、数量都只是教学样本。
daily = pd.DataFrame({"trade_date": ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"],
                      "close": [100.0, 102.0, 51.0, 52.0],
                      "volume": [100, 100, 200, 200],
                      "segment": ["before", "before", "after", "after"]})
daily["adjust"] = "none"
daily["volume_unit"] = "synthetic_shares"
daily["continuous_price_demo"] = daily["close"] * [0.5, 0.5, 1.0, 1.0]
daily["within_segment_volume_ratio"] = daily.groupby("segment")["volume"].transform(
    lambda x: x / x.shift(1))
assert daily.loc[2, "volume"] / daily.loc[1, "volume"] == 2
assert daily.loc[2, "continuous_price_demo"] == daily.loc[1, "continuous_price_demo"]
assert pd.isna(daily.loc[2, "within_segment_volume_ratio"])
print(daily)

def factor_change_dates(factors):
    f = factors.copy().sort_values("timestamp")
    if f["timestamp"].duplicated().any():
        raise ValueError("因子时间重复")
    f["ex_factor"] = pd.to_numeric(f["ex_factor"], errors="raise")
    if f["ex_factor"].isna().any() or (f["ex_factor"] <= 0).any():
        raise ValueError("因子缺失或非正")
    # 第一个已见因子是基线，不当作刚发生事件。
    changed = f["ex_factor"].ne(f["ex_factor"].shift()) & f["ex_factor"].shift().notna()
    return f.loc[changed, ["timestamp", "ex_factor"]]

```

不要从示例日期寻找真实公司事件，它们只是便于排列的标签。断言也不代表接口数据实测；它们规定了本地验收应具有的行为。真实资料若不足，至少应保留“为什么没有计算这一格”的原因，而不是用零或前值掩盖它。

##### 4. 读取日线和因子，并不等于完成事件归因

读者可以在自己的权限环境中分别取得两类数据。它们保持各自原字段，再由本地程序按正确交易日解释时间并生成研究标记。下例刻意不把因子乘到volume上。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    prices = qd.klines.get("600000.SH", period="1d", count=100,
                            adjust="none", to_dataframe=True)
    factors = qd.klines.ex_factors(["600000.SH"], to_dataframe=True)
# prices保留volume原列；factors使用timestamp/ex_factor，不能据此认定现金分红金额。
# 事件窗口与价格窗口需进一步核对，特别是窗口前一个有效因子。

```

只看窗口内因子，可能缺少事件发生前基线；时间戳锚点不同也可能导致直接等值连接漏掉对应关系。应先确认两者时区、交易日与覆盖，再做日期级关联。没有拿到因子，不等于从未发生调整，接口非空也不代表事件资料齐全。

##### 5. 放量研究怎样继续推进

有一种可审查的退路：分段计算，并给每段重新预热均量窗口。另一个办法是限制到数量口径明确、事件状态一致的样本，减少可比性假设。两种做法都需要报告样本减少，不应把不同分段的均量再无条件接成一条连续统计量。

后续取得明确规则后，可以新增调整数量列，保留原始列和规则版本；不要覆盖volume，使以后无法追溯。成交为零、停牌和缺失记录还需独立标记，事件分段不会替它们给出解释。本文处理的是测量口径，不把放量解释成主力行为，也不推断价格方向。

##### 6. FAQ

**Q：1. 用不复权价格，是不是就不用考虑拆分了？**

**A：** 原始价格仍可能在事件附近产生制度性断点。它保留观测，但不会让跨事件数量自然可比，分析仍需事件和单位依据。

**Q：2. 能不能直接用成交额替代成交量？**

**A：** 换指标前也要核实金额字段的币种、单位和缺失情况。它可能更适合某个问题，但不应作为无条件替代，更不能对缺失金额造数。

**Q：3. 因子变化标记可以当作完整公司行为记录吗？**

**A：** 不可以。价格调整关系与具体事件档案不是同一对象，需要分开使用和说明证据范围。

##### 7. 小结

先承认哪些量可以比较，再定义指标。保留字段、标注边界、缩小样本范围，比给未知数量套一个看似合理的倍数更有解释力。

##### 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

### 第2篇 · 15:00

<!-- article:2026-12-18_1500_C_csdn -->
#### CSDN

来源：Sheet2 第206行｜五档盘口少了一个价位是缺包吗？用 tick_size 验证报价档距

标题：五档盘口跳价怎样验：Decimal步长检查与三类缺项状态

摘要：区分可见价位稀疏、价量数组缺项和步长未知，使用十进制检查并保留证券与价区适用条件。

正文：

**一句话回答：** 五档展示的是有挂单的价位，不保证相邻价位连续；先检查数组配对，再在步长确实适用时验证价差是否为tick_size整数倍。

##### 1. 跳过一个价位不等于少收到一档

买一10.00、买二9.98，中间9.99可能根本没有可见挂单。假定步长0.01且确实适用于该证券价区，两者相差两个tick，这是正常的价格网格关系，不能仅据此认定丢包。另一个情况是价格数组五个、数量数组四个，这才是结构不配对，需要先检查响应与解析。

还存在第三类：不知道步长或不知道其适用价区。此时不能把价差不等于0.01当成错误，也不能借本地默认值给所有市场盖章。尤其涉及跨市场或随价格区间变化的规则，单个扩展字段不足以替代完整规则说明。

##### 2. 三类问题使用不同状态

QuantDash盘口结构保留买卖两侧价格、数量与时间戳；证券元数据的扩展项声明了可选 `tick_size`。可选意味着可能缺失，不应以0.01补上。即使拿到一个正步长，也要确认它对应当前标的及价区后才进行网格判断。

| 观察到的情况 | 本例状态 | 不应得出的结论 |
| --- | --- | --- |
| 价格与数量长度不配对 | array_incomplete | 不能直接定位网络丢包 |
| 步长缺失或适用性未知 | step_unknown | 不能宣判价格坏了 |
| 正常相差多个tick | grid_aligned | 不证明中间有人撤单 |
| 非整数倍或单位疑问 | step_or_unit_review | 不自行修正报价 |
| 买价未递减或卖价未递增 | side_order_invalid | 不靠排序掩盖观测顺序 |

##### 3. 十进制比较，避免浮点余数误报

二进制浮点数无法精确表示很多小数价格，直接计算 `(10.00-9.98)%0.01` 容易留下微小余数。下面从字符串构建Decimal，用十进制价差检查整数倍。状态只描述当前规则下的验收，不会替真实规则作保证。

```python
from decimal import Decimal, InvalidOperation

def check_side(prices, volumes, tick_size, descending, step_applies=False):
    if len(prices) != len(volumes) or not prices:
        return {"status": "array_incomplete"}
    try:
        p = [Decimal(str(x)) for x in prices]
        v = [Decimal(str(x)) for x in volumes]
    except InvalidOperation:
        return {"status": "numeric_invalid"}
    if any(not x.is_finite() or x <= 0 for x in p) or any(not x.is_finite() or x < 0 for x in v):
        return {"status": "value_invalid"}
    gaps = [a-b if descending else b-a for a, b in zip(p, p[1:])]
    if any(x <= 0 for x in gaps):
        return {"status": "side_order_invalid"}
    if tick_size is None or not step_applies:
        return {"status": "step_unknown", "levels": len(p)}
    try:
        tick = Decimal(str(tick_size))
    except InvalidOperation:
        return {"status": "step_unknown"}
    if not tick.is_finite() or tick <= 0:
        return {"status": "step_unknown"}
    aligned = all(gap % tick == 0 for gap in gaps)
    return {"status": "grid_aligned" if aligned else "step_or_unit_review",
            "levels": len(p), "gap_in_ticks": [str(x/tick) for x in gaps]}

# 人工价位，0.01仅是这个场景已知适用的步长。
assert check_side([10.00, 9.98], [100, 200], "0.01", True, True)["status"] == "grid_aligned"
assert check_side([10.00, 9.995], [100, 200], "0.01", True, True)["status"] == "step_or_unit_review"
assert check_side([10.00, 9.98], [100, 200], None, True)["status"] == "step_unknown"
assert check_side([10.00, 9.98], [100], "0.01", True, True)["status"] == "array_incomplete"
print(check_side([10.00, 9.98], [100, 200], "0.01", True, True))
```

人工样例使用两个可见档位，是为了聚焦价差和数组关系，不宣称它就是完整五档。真实任务若要求五档齐全，还要另外核对可见档数。档位少、数组错配和相邻档位跨度大，是三个不同指标，不能都归到“缺档”。

##### 4. 分别读取盘口与证券元数据

有相应权限时，读者可以这样接线。盘口中的symbol与元数据必须一致；保留盘口timestamp，防止把过期步长或其他证券的资料误接进来。代码默认 `step_applies=False`，让尚未确认的适用性明确停留在未知状态。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    book = qd.depth.get("600000.SH")
    instrument = qd.instruments.get("600000.SH")
if book.get("symbol") != instrument.get("symbol"):
    raise ValueError("盘口与元数据证券不一致")
tick = instrument.get("ext", {}).get("tick_size")
# 只有另外核实该标的和当前价区适用固定步长后，才能把step_applies设为True。
result = check_side(book["bid_prices"], book["bid_volumes"], tick,
                    descending=True, step_applies=False)
print({"symbol": book["symbol"], "timestamp": book["timestamp"], "check": result})
```

拿到元数据不代表它包含完整分档步长表。港股跨价区、特殊证券和规则生效日期都可能需要更细资料；不能把600000.SH的演示步长套到00700.HK。若官方资料确认当前固定步长，可显式开启检查并记录依据与时间，而不是以接口能返回数据为充分条件。

##### 5. 保留原报价，诊断不做修价

发现非整数倍时，先核对价格单位、货币、证券身份、有效规则和解析精度。不要将9.995直接四舍五入成10.00让检查通过，也不要把多个tick的跨度补成不存在的挂单。修改会让后续流动性指标失去观测依据。

同一份盘口也不能解释逐笔成交或委托意图。可见挂单可能变化，数量单位和时点仍需核对；仅由稀疏价位推断“主力吸筹”没有足够证据。可靠输出应包括原数组、适用步长、判断状态和未确认原因，便于追溯。

##### 6. FAQ

**Q：1. 相差两个tick是不是缺了一档数据？**

**A：** 不一定，中间价位可能没有可见挂单。价格网格允许整数倍跳跃，档位连续性不能靠步长直接推出。

**Q：2. tick_size字段没有返回，能否按市场常识补一个？**

**A：** 不应在通用程序里默认补值。可以在确认具体证券规则后提供带依据的输入，否则保留未知。

**Q：3. 只有买档网格正确，能否称盘口完整有效？**

**A：** 还不能。卖档、价量配对、时间、跨侧关系和所需可见档数都需要各自检查，单侧网格只是一个条件。

##### 7. 小结

报价网格检查帮助识别口径疑点，不会凭空重建缺失订单。把价位跳跃、结构缺项和步长未知分开，才能减少误报并保留真实观测。

##### 8. 参考

- [QuantDash SDK 0.1.0盘口与证券结构](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第160行｜用 Python 做 A 股全市场扫描选股：从 5000+ 只股票中筛出值得关注的标的

标题：Python股票池扫描：涨额、量比、动量、均线与完整归档

摘要：完整保留扫描模块和调度示例，修正9.8%误当涨停、量比基准、20日间隔、空表和未定义函数问题。

正文：

**一句话回答：** 股票池请求只是扫描入口，候选筛选还需要时间、字段、历史基准和覆盖验收；涨幅、金额、动量和均线组合只是研究规则，不保证可以买入或获得收益。

##### 1. 全市场池与实际返回范围

保留CN_Stock与CN_ETF两个请求入口，实际可用市场池和标的以账户权限与返回为准，不沿用具体套餐或免费范围结论。“5000+”只是历史规模背景，不能作为今天必然返回数量。要证明覆盖，需要与经过核实的目标证券集合对照，而不是把len(DataFrame)称为完整市场。

先安装quantdash、pandas并在自己的环境设置Key。公共入口拒绝空、重代码、非有限量价和非目标日数据。完整日扫描另要求外部会话与日线就绪验收提供EXAMPLE_CLOSED_SESSION_DATE，设置标记本身不是就绪证明，来源需由应用保存。



```python
import math
import os
import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
SCAN_DATE = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")

def scan_quotes(client, **kwargs):
    q = client.quotes.get(**kwargs).copy()
    if q.empty or q["symbol"].duplicated().any():
        raise ValueError("股票池响应为空或代码重复")
    for col in ["last_price", "prev_close", "amount", "volume"]:
        q[col] = pd.to_numeric(q[col], errors="raise")
        if not q[col].map(math.isfinite).all():
            raise ValueError("快照缺失或非有限数")
    if (q[["last_price", "prev_close"]] <= 0).any().any() or (q[["amount", "volume"]] < 0).any().any():
        raise ValueError("快照价格/量额无效")
    dates = pd.to_datetime(q["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    if not dates.eq(SCAN_DATE).all():
        raise ValueError("快照并非同一目标日，先核会话和陈旧原因")
    return q.sort_values(["amount", "symbol"], ascending=[False, True])

def scan_history(client, symbols, **kwargs):
    if not symbols:
        return {}
    # 此标记由外部可信会话/数据就绪检查输入，不是SDK承诺。
    if os.environ.get("EXAMPLE_CLOSED_SESSION_DATE") != SCAN_DATE:
        raise ValueError("未确认目标日已收盘且日线就绪，本例不做完整日扫描")
    frames = client.klines.batch(symbols, **kwargs)
    if set(symbols)-set(frames):
        raise ValueError("候选历史缺标的")
    result = {}
    for sym, df in frames.items():
        d = df.sort_values("trade_date").reset_index(drop=True).copy()
        if d.empty or d["trade_date"].duplicated().any() or str(d["trade_date"].iloc[-1])[:10] != SCAN_DATE:
            raise ValueError("日线没有更新到目标日或存在重键")
        for field in ["close", "volume"]:
            d[field] = pd.to_numeric(d[field], errors="raise")
            if not d[field].map(math.isfinite).all():
                raise ValueError("历史数值无效")
        if (d["close"] <= 0).any() or (d["volume"] < 0).any():
            raise ValueError("历史价格/数量无效")
        result[sym] = d
    return result
```





```python
from quantdash import QuantDash

qd = QuantDash()

all_cn = scan_quotes(qd, universes="CN_Stock", to_dataframe=True)
print(f"A 股标的总数: {len(all_cn)}")
print(all_cn[["symbol", "last_price", "prev_close", "volume", "amount"]].head(10))
```





```python
all_etf = scan_quotes(qd, universes="CN_ETF", to_dataframe=True)
print(f"ETF 标的总数: {len(all_etf)}")
```



##### 2. 涨幅与金额筛选

涨幅2%至9.8%、amount>5e8沿用为演示条件。9.8%上界不是统一涨停识别，不覆盖不同板块、ST、特殊交易日或实际限价；不能据此判断必然买得到。金额阈值先按原字段解释，确认货币和单位后才可换成“亿元”。10万、100万等资金示例不构成通用流动性建议。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

df = scan_quotes(qd, universes="CN_Stock", to_dataframe=True)

df["change_pct"] = (df["last_price"] - df["prev_close"]) / df["prev_close"]

selected = df[
    (df["change_pct"] > 0.02)
    & (df["change_pct"] < 0.098)
    & (df["amount"] > 5e8)
].copy()

selected = selected.sort_values("change_pct", ascending=False)

print(f"符合条件的标的: {len(selected)} 只")
print(selected[["symbol", "last_price", "change_pct", "amount"]].head(20))
```



| 研究参数 | 示例值 | 不应误读为 |
| --- | --- | --- |
| 涨幅带 | 0.02–0.098 | 已排除所有涨停及不可成交证券 |
| 原金额门槛 | 5e8或3e8 | 自动确认单位、保证流动性 |
| 候选上限 | 200/500/300 | 完整市场无偏样本 |
| 放量倍数 | 2.0或1.5 | 主力进场或未来上涨证据 |

##### 3. 量价异动按同一日线口径比较

先筛涨幅>1%与原金额>3e8，再按稳定金额/代码次序最多取200只。21根日线中最新一根作为当前量，此前20根作为基准，避免当前量进入均值，也避免在单位未核实时混用快照量与日线量。本例按已收盘日线设计，盘中累计量不能直接当完整日量。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

df_today = scan_quotes(qd, universes="CN_Stock", to_dataframe=True)
df_today["change_pct"] = (df_today["last_price"] - df_today["prev_close"]) / df_today["prev_close"]

candidates = df_today[
    (df_today["change_pct"] > 0.01)
    & (df_today["amount"] > 3e8)
].copy()

symbols = candidates["symbol"].tolist()

if len(symbols) > 200:
    symbols = symbols[:200]

klines = scan_history(qd,
    symbols,
    period="1d",
    count=21,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

vol_ratio_list = []
for sym, kdf in klines.items():
    if len(kdf) < 21:
        continue
    avg_vol = kdf["volume"].iloc[-21:-1].mean()
    today_vol = [kdf["volume"].iloc[-1]]
    if len(today_vol) == 0 or avg_vol == 0:
        continue
    ratio = today_vol[0] / avg_vol
    vol_ratio_list.append({
        "symbol": sym,
        "vol_ratio": round(ratio, 2),
        "change_pct": candidates.loc[candidates["symbol"] == sym, "change_pct"].values[0],
        "amount": candidates.loc[candidates["symbol"] == sym, "amount"].values[0],
    })

vol_df = pd.DataFrame(vol_ratio_list, columns=["symbol", "vol_ratio", "change_pct", "amount"])
vol_df = vol_df[vol_df["vol_ratio"] > 2.0].sort_values("vol_ratio", ascending=False)

print(f"放量突破标的: {len(vol_df)} 只")
print(vol_df.head(20))
```



没有候选时返回带列结构的空表，不将空结果当程序故障，也不填入短名单凑数。放量只是一项数量观测，不能区分真实成交者身份或证明“放量出货”。

##### 4. 20个交易间隔动量

最多500只样本取21个收盘，分母明确为[-21]。不足样本不参与比较，并记录覆盖缩小。一个月尺度动量与学术长窗动量并非同一指标，不能直接继承其他窗口的有效性结论。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

df_today = scan_quotes(qd, universes="CN_Stock", to_dataframe=True)

liquid = df_today[df_today["amount"] > 3e8].copy()
symbols = liquid["symbol"].tolist()

if len(symbols) > 500:
    symbols = symbols[:500]

klines = scan_history(qd,
    symbols,
    period="1d",
    count=21,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

momentum_list = []
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    if len(kdf) < 21:
        continue
    ret_20d = kdf["close"].iloc[-1] / kdf["close"].iloc[-21] - 1
    momentum_list.append({
        "symbol": sym,
        "name": kdf["name"].iloc[0] if "name" in kdf.columns else sym,
        "momentum_20d": round(ret_20d, 4),
        "close": kdf["close"].iloc[-1],
    })

mom_df = pd.DataFrame(momentum_list, columns=["symbol", "name", "momentum_20d", "close"])
mom_df = mom_df.sort_values("momentum_20d", ascending=False)

print("=== 20 日动量 Top 20 ===")
print(mom_df.head(20).to_string(index=False))

print("\n=== 20 日动量 Bottom 10（反转候选？）===")
print(mom_df.tail(10).to_string(index=False))
```



##### 5. 均线关系筛选

80根历史用于5/10/20/60均线预热，四均线顺序是研究标签，不是价格必然延续。缩小候选集合之后，还需要另外的财务、行业或历史ST资料及其时点，不能声称当前价量接口已经做了所有基本面过滤。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

df_today = scan_quotes(qd, universes="CN_Stock", to_dataframe=True)
liquid = df_today[df_today["amount"] > 3e8].copy()
symbols = liquid["symbol"].tolist()[:500]

klines = scan_history(qd,
    symbols,
    period="1d",
    count=80,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)

bullish_list = []
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    if len(kdf) < 60:
        continue

    ma5 = kdf["close"].rolling(5).mean().iloc[-1]
    ma10 = kdf["close"].rolling(10).mean().iloc[-1]
    ma20 = kdf["close"].rolling(20).mean().iloc[-1]
    ma60 = kdf["close"].rolling(60).mean().iloc[-1]

    if ma5 > ma10 > ma20 > ma60:
        bullish_list.append({
            "symbol": sym,
            "name": kdf["name"].iloc[0] if "name" in kdf.columns else sym,
            "close": kdf["close"].iloc[-1],
            "ma5": round(ma5, 2),
            "ma10": round(ma10, 2),
            "ma20": round(ma20, 2),
            "ma60": round(ma60, 2),
        })

bull_df = pd.DataFrame(bullish_list, columns=["symbol", "name", "close", "ma5", "ma10", "ma20", "ma60"])
print(f"均线多头排列标的: {len(bull_df)} 只")
print(bull_df.head(20).to_string(index=False))
```



##### 6. 组合扫描封装为可调用函数

保留原金额>5e8、正涨幅但小于9.8%、最多300只、MA5>MA20>MA60、量比>1.5、20间隔涨幅>5%的组合。函数返回带完整列的结果，让后续归档和调度有真实入口，不引用不存在的run_composite_scan。所有阈值是可审查参数，不是已验证交易策略。



```python
def run_composite_scan():
    import pandas as pd
    from quantdash import QuantDash

    qd = QuantDash()

    df_today = scan_quotes(qd, universes="CN_Stock", to_dataframe=True)
    df_today["change_pct"] = (df_today["last_price"] - df_today["prev_close"]) / df_today["prev_close"]

    liquid = df_today[
        (df_today["amount"] > 5e8)
        & (df_today["change_pct"] > 0)
        & (df_today["change_pct"] < 0.098)
    ].copy()

    symbols = liquid["symbol"].tolist()[:300]

    klines = scan_history(qd,
        symbols,
        period="1d",
        count=80,
        adjust="forward",
        to_dataframe=True,
        show_progress=True,
    )

    results = []
    for sym, kdf in klines.items():
        kdf = kdf.sort_values("trade_date").reset_index(drop=True)
        if len(kdf) < 60:
            continue

        ma5 = kdf["close"].rolling(5).mean().iloc[-1]
        ma20 = kdf["close"].rolling(20).mean().iloc[-1]
        ma60 = kdf["close"].rolling(60).mean().iloc[-1]
        is_bullish = ma5 > ma20 > ma60

        avg_vol = kdf["volume"].iloc[-21:-1].mean()
        today_row = liquid[liquid["symbol"] == sym]
        if today_row.empty or avg_vol == 0:
            continue
        vol_ratio = kdf["volume"].iloc[-1] / avg_vol

        ret_20d = kdf["close"].iloc[-1] / kdf["close"].iloc[-21] - 1

        if is_bullish and vol_ratio > 1.5 and ret_20d > 0.05:
            results.append({
                "symbol": sym,
                "name": kdf["name"].iloc[0] if "name" in kdf.columns else sym,
                "close": kdf["close"].iloc[-1],
                "change_pct": round(today_row["change_pct"].values[0], 4),
                "vol_ratio": round(vol_ratio, 2),
                "momentum_20d": round(ret_20d, 4),
            })

    final = pd.DataFrame(results, columns=["symbol", "name", "close", "change_pct", "vol_ratio", "momentum_20d"]).sort_values("momentum_20d", ascending=False)
    print(f"组合条件选出: {len(final)} 只")
    print(final.to_string(index=False))
    return final

final = run_composite_scan()
```



##### 7. 归档筛选条件与原始覆盖

保存上海采样时刻、筛选描述、数量和候选明细。实际任务还应记录股票池返回范围、原始快照时间分布、被排除标的与历史缺项、代码版本、参数和文件摘要，方便以后按当时可得信息复核，不要只留下最终名单。



```python
import json
from datetime import datetime

output = {
    "scan_time": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
    "filter_desc": "bullish_ma + vol_ratio>1.5 + momentum_20d>5%",
    "count": len(final),
    "symbols": final.to_dict(orient="records"),
}

filename = f"scan_{datetime.now(ZoneInfo("Asia/Shanghai")).strftime('%Y%m%d_%H%M')}.json"
with open(filename, "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"已保存到 {filename}")
```



##### 8. 调度语法只作文本示例

完整日扫描配置示例改用15:10以与盘后假设一致，但这个时间仍不是数据就绪保证。星期一到星期五不等于实际交易日；收盘确认、休市、失败日志和单轮去重仍需外部规则。这里没有创建或修改任何任务。schedule示例调用本节真实定义的组合函数，长驻进程仍需自行维护。



```text
# 星期一到星期五15:10，仅配置语法示例，不等于交易日判断。
10 15 * * 1-5 cd /path/to/project && uv run python scan_stocks.py >> scan.log 2>&1
```





```python
import schedule
import time

def daily_scan():
    # 把上面的选股逻辑封装成函数
    print("开始全市场扫描...")
    run_composite_scan()
    print("扫描完成")

schedule.every().day.at("15:10").do(daily_scan)

while True:
    schedule.run_pending()
    time.sleep(60)
```



##### 9. 从候选到研究评价

| 问题 | 后续需要的工作 |
| --- | --- |
| 后续表现如何 | 按当时名单和可得时间做样本外检验 |
| 哪个条件贡献大 | 单条件与组合的多期IC/分层比较 |
| 基本面过滤是否完整 | 历史有效行业、ST、财务PIT资料 |
| 参数过拟合吗 | 滚动训练验证、冻结规则 |
| 能否执行 | 真实限价、停牌、费用、滑点与资金约束 |

##### 10. 小结

完整链路包括股票池、涨额筛选、量能、动量、均线、组合、归档和调度入口。保存失败与未知的覆盖，不为结果好看补名单。QuantDash负责请求数据，扫描程序负责规则与验收；二者都不能让一次候选筛选变成收益或可成交保证。

##### 11. 参考

- [QuantDash SDK 0.1.0股票池与历史批量入口](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第206行｜五档盘口少了一个价位是缺包吗？用 tick_size 验证报价档距

标题：买二比买一低两格，是盘口丢包了吗？

摘要：从五档可见价位的含义解释跳价，提供十进制网格验收并明确未知步长、结构缺项与真实规则的边界。

正文：

**一句话回答：** 看到10.00后直接出现9.98，不能立刻说接口漏了9.99；盘口是可见挂单价位，价格网格与连续档位是两个概念。

##### 1. 先问：你在等什么样的“五档”

如果预期的是五个连续价格格子，就会把空价位误认为缺包。实际可见买卖档位可能跨过没有挂单的价格。即使已确认步长0.01，10.00到9.98只说明跨了两个允许的价格单位，不说明中间一定存在委托，更不说明有人撤单。

真正需要优先排查的结构问题，是价格数组和数量数组不能一一对应。还有一种更容易忽略的情况：目前根本没有可靠的步长资料。把这些都标成“坏盘口”，不仅误报很多，也会失去下一步排查方向。

##### 2. 不知道步长时，停止下结论也是正确输出

客户端证券结构中的 `ext.tick_size` 是可选项；某个证券有，不代表全部证券都有，也不代表一个数能解释所有市场价区。需要的是针对当前证券、价格范围和规则时点的明确适用性。在这之前，未知状态比默认0.01更诚实。

| 你实际知道的事实 | 可以做的判断 |
| --- | --- |
| 数组长度不同 | 数据结构需要检查 |
| 同侧价格方向不对 | 保留顺序异常，不静默排序 |
| 已知适用步长且价差整数倍 | 与该网格一致，允许跳过价位 |
| 已知步长但价差非整数倍 | 先核单位与规则，不直接改值 |
| 没有可信步长 | 只报告结构与观测，网格未知 |

##### 3. 一个小数问题为什么会引发大量误报

用浮点余数检查0.01网格可能把表示误差当成异常。下面使用Decimal，从文本形式构造十进制数。两组人工对照分别相差0.02和0.005，另外测试缺步长与数组错配；这些价格并非真实盘口。

```python
from decimal import Decimal, InvalidOperation

def check_side(prices, volumes, tick_size, descending, step_applies=False):
    if len(prices) != len(volumes) or not prices:
        return {"status": "array_incomplete"}
    try:
        p = [Decimal(str(x)) for x in prices]
        v = [Decimal(str(x)) for x in volumes]
    except InvalidOperation:
        return {"status": "numeric_invalid"}
    if any(not x.is_finite() or x <= 0 for x in p) or any(not x.is_finite() or x < 0 for x in v):
        return {"status": "value_invalid"}
    gaps = [a-b if descending else b-a for a, b in zip(p, p[1:])]
    if any(x <= 0 for x in gaps):
        return {"status": "side_order_invalid"}
    if tick_size is None or not step_applies:
        return {"status": "step_unknown", "levels": len(p)}
    try:
        tick = Decimal(str(tick_size))
    except InvalidOperation:
        return {"status": "step_unknown"}
    if not tick.is_finite() or tick <= 0:
        return {"status": "step_unknown"}
    aligned = all(gap % tick == 0 for gap in gaps)
    return {"status": "grid_aligned" if aligned else "step_or_unit_review",
            "levels": len(p), "gap_in_ticks": [str(x/tick) for x in gaps]}

# 人工价位，0.01仅是这个场景已知适用的步长。
assert check_side([10.00, 9.98], [100, 200], "0.01", True, True)["status"] == "grid_aligned"
assert check_side([10.00, 9.995], [100, 200], "0.01", True, True)["status"] == "step_or_unit_review"
assert check_side([10.00, 9.98], [100, 200], None, True)["status"] == "step_unknown"
assert check_side([10.00, 9.98], [100], "0.01", True, True)["status"] == "array_incomplete"
print(check_side([10.00, 9.98], [100, 200], "0.01", True, True))
```

`grid_aligned`不是完整有效的同义词。它只说在已声明适用的步长下，相邻可见价格的差满足整数倍关系。时间是否陈旧、卖侧是否合理、是否有足够档位给后续指标使用，都需要另外验收。

##### 4. 接口接入时，不要提前打开“已确认”开关

QuantDash可以分别读取单标的盘口和证券资料。下面保留完整证券身份，并把步长适用开关留在False，等实际资料确认后再开启；这一步不能由“字段非空”自动替代。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    book = qd.depth.get("600000.SH")
    instrument = qd.instruments.get("600000.SH")
if book.get("symbol") != instrument.get("symbol"):
    raise ValueError("盘口与元数据证券不一致")
tick = instrument.get("ext", {}).get("tick_size")
# 只有另外核实该标的和当前价区适用固定步长后，才能把step_applies设为True。
result = check_side(book["bid_prices"], book["bid_volumes"], tick,
                    descending=True, step_applies=False)
print({"symbol": book["symbol"], "timestamp": book["timestamp"], "check": result})
```

盘口时间应一并留下，证券规则也应有有效范围。港股不同价区等情形可能需要分段步长规则，单个扩展字段不能被无限外推。不要因为教程使用A股代码，就认为同一判断可以无条件跑遍所有市场。

##### 5. 如何处理不通过的报价

保留原数组和错误类别，检查代码映射、价格单位、货币、解析小数及规则资料，再决定是否将该观测排除。不要把9.995四舍五入为一个方便的网格点，也不要在10.00和9.98之间补一条零数量委托；这会把校验器变成造数据程序。

同样不能把价位稀疏当作成交方向预测。五档只描述当时可见的价量，并没有逐笔、完整委托簿和自己的队列位置。若研究需要成交模拟或主力行为判断，必须增加相应资料，不是给网格检查起一个更强的名字。

##### 6. FAQ

**Q：1. 为什么网格检查允许跳过一个价格？**

**A：** 规则约束价格可落在哪些点，不要求每个点都有挂单。相邻可见档位可以相差多个tick。

**Q：2. 数量为零和数量缺失是一回事吗？**

**A：** 不是。缺失意味着未知，零是一个明确数值；具体接口如何表达空档需核对，不应让默认填零抹掉差异。

**Q：3. 能不能先把盘口排序后再检查方向？**

**A：** 那会隐藏响应或解析的顺序异常。应先检查并保留原顺序，只有明确的展示步骤才使用派生排序结果。

##### 7. 小结

先辨别缺的是挂单、数组元素，还是规则依据。价格步长是帮助解释数据的条件，不是把所有盘口修成连续五格的工具。

##### 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-18_1300_D_csdn -->
#### CSDN

来源：Sheet2 第203行｜没有逐笔成交，怎样用 5 分钟 OHLC 给止盈止损回测画出上下界？

标题：5分钟OHLC不能还原止盈止损顺序：两种撮合情景与成本检查

摘要：用同时触发和单触发人工bar建立有利/保守情景，显式处理T+1可卖、跳空、成本和无法判序计数。

正文：

**一句话回答：** 一根5分钟K线同时碰到止盈和止损时，OHLC无法告诉你先后顺序，应保留无法判序标记并报告有利、保守两种假设结果。

##### 1. 同一根bar，可能对应两条相反路径

开100、最高106、最低94、收101，既可能先跌到止损95再上涨，也可能先涨到止盈105再下跌。四个价格只说明区间，不说明经过顺序。如果回测总选盈利那条路径，策略可能看上去很好，却没有相应的成交证据。把bar进一步切成5分钟可以减少部分信息损失，但不能消灭单根内的路径歧义。

本文讨论已持有、在该bar允许卖出的仓位。A股当天买入通常受T+1约束，不能看到当日分钟线就假设买入后随时卖出。涨跌停、停牌、挂单量、排队和实际冲击也不会由OHLC自动体现。这里给出的区间是指定理想撮合规则下的敏感性范围，不是真实成交价格的严格上下界。

##### 2. 先固定撮合规则与不能卖的状态

需要按顺序判断：持仓是否可卖，开盘是否已越过阈值，然后才判断区间是否触碰止损、止盈。跳空不能假设成交在已经跨过去的止损价；本例按开盘价作演示假设。单触发按阈值成交也忽略队列和流动性，必须明确。若没有触发则继续持有，不能把收盘自动当出场价。

| 情况 | 演示处理 | 仍未知的部分 |
| --- | --- | --- |
| 当日不可卖 | 不出场 | 后续可卖日路径 |
| 开盘越过阈值 | 开盘价假设 | 实际可成交量与冲击 |
| 只触发一侧 | 阈值价假设 | 是否真实排队成交 |
| 两侧都触发 | 保留止损/止盈两情景 | 单根内先后顺序 |
| 均未触发 | 仓位继续 | 后面bar的结果 |

##### 3. 用三根人工bar检验路径歧义

完整例子包括同时触发、单独止损和单独止盈，另测不可卖状态。成本使用演示费率和固定出场滑点，不代表真实券商税费。这里没有把不同bar连成完整交易序列，也没有在多个独立事件间共享资金，所以不能把输出直接称为策略回测收益。

```python
import math

def exit_interval(bar, stop, target, can_sell=True):
    o, h, l, c = (float(bar[k]) for k in ("open", "high", "low", "close"))
    if not all(map(math.isfinite, [o, h, l, c, stop, target])):
        raise ValueError("非有限价格")
    if not (0 < l <= min(o, c) <= max(o, c) <= h) or not 0 < stop < target:
        raise ValueError("OHLC或阈值关系无效")
    if not can_sell:
        return {"status": "not_sellable", "low": None, "high": None, "ambiguous": False}
    # 已持有且可卖；跳空按开盘价，仍只是理想化成交假设。
    if o <= stop or o >= target:
        return {"status": "gap_exit", "low": o, "high": o, "ambiguous": False}
    hit_stop, hit_target = l <= stop, h >= target
    if hit_stop and hit_target:
        return {"status": "path_unknown", "low": stop, "high": target, "ambiguous": True}
    if hit_stop or hit_target:
        p = stop if hit_stop else target
        return {"status": "one_trigger", "low": p, "high": p, "ambiguous": False}
    return {"status": "still_holding", "low": None, "high": None, "ambiguous": False}

# 人工bar：同时触发、只止损、只止盈。
bars = [{"open": 100, "high": 106, "low": 94, "close": 101},
        {"open": 100, "high": 102, "low": 94, "close": 99},
        {"open": 100, "high": 106, "low": 98, "close": 104}]
results = [exit_interval(b, stop=95, target=105) for b in bars]
assert results[0]["ambiguous"] and results[0]["low"] == 95 and results[0]["high"] == 105
assert sum(r["ambiguous"] for r in results) == 1
assert exit_interval(bars[0], 95, 105, can_sell=False)["status"] == "not_sellable"
entry, fee_rate, slippage = 100, 0.001, 0.2
for r in results:
    if r["low"] is not None:
        # 固定入场100；出场扣固定滑点，买卖两侧均扣演示费率。
        r["return_low"] = ((r["low"] - slippage) * (1-fee_rate)) / (entry*(1+fee_rate)) - 1
        r["return_high"] = ((r["high"] - slippage) * (1-fee_rate)) / (entry*(1+fee_rate)) - 1
print(results)
```

同时触发时，`return_low` 和 `return_high` 之间的距离，直接显示选择先后顺序对结果的影响。计算完整回测时，要让每个情景独立维护仓位、现金和可卖数量，不能只把每笔最有利收益相加，因为出场时间改变会影响后续是否有资金入场。

##### 4. 接入有权限的5分钟历史价

QuantDash客户端的历史K线入口接受 `period="5m"` 和 `adjust="none"`。价格撮合研究通常需要原始价格与当时交易限制一致，不能混用调整后价格去比较真实限价。读者可在有对应历史分钟权限时按固定窗口取样；数量不代表完整年限，分钟覆盖也不能无条件推广到所有市场。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    frame = qd.klines.get("600000.SH", period="5m", adjust="none",
                            count=100, to_dataframe=True)
# 按timestamp排序并检查重复/缺失，另外输入持仓可卖状态和交易限制。
```

真实程序应检查时间戳顺序、OHLC包络、零或缺失字段，保存请求条件与原始返回。没有分钟记录的时段不应补造一根“无波动K线”；它可能是不交易、权限、截断或数据缺失，原因需要单独核实。

##### 5. 报告不能只剩一条收益曲线

至少同时披露双触发bar数、涉及的交易数、两种路径规则、不可卖或交易受限的排除数，以及成本参数。若双触发对结论影响很大，下一步需要更细粒度、来源可靠的数据和更准确的成交模型，而不是继续调参数把差距抹平。更细数据也未必有自己的委托队列信息，仍然不能承诺还原真实成交。

##### 6. FAQ

**Q：1. 收盘接近最高价，能否说明先止损再止盈？**

**A：** 不能。终点位置无法唯一决定经过路径，任何固定推断都应作为假设而不是事实。

**Q：2. 最不利情景是不是绝对最坏结果？**

**A：** 只是在本例可成交、费用及价格规则下更保守。真实流动性、跳空、拒单和连续跌停可能超出这个范围。

**Q：3. 增加滑点就能替代路径建模吗？**

**A：** 不行。滑点调整成交价格，路径决定先触发哪个退出条件，两个误差来源应分别处理和报告。

##### 7. 小结

缺少逐笔路径时，应把不确定性写进输出而非藏在撮合顺序里。先后两种情景、无法判序次数和交易约束，让分钟回测的结论边界可以被检查。

##### 8. 参考

- [QuantDash SDK 0.1.0历史K线参数](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第157行｜用 Python 做日内分时分析：VWAP、量价分布与盘中节奏

标题：Python日内分时分析：VWAP单位、时段量分布和无未来异动检测

摘要：完整保留分时获取、绘图、VWAP、量分布、波动与归档，修复金额缺列、零分母、会话边界和放量基准泄漏。

正文：

**一句话回答：** 分时分析能描述一天内的量价分布、VWAP和波动节奏，但单位、会话、完整性与信息时点必须先验收，不能由分钟bar推断主力身份或真实成交路径。

##### 1. 当日分时与历史分钟分开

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



##### 2. 获取、批量观察并画图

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



##### 3. VWAP的单位条件和用途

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

##### 4. 成交量分布与跨证券观察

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

##### 5. 滚动波动率是尺度约定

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



##### 6. 上午与下午收益的描述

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



##### 7. VWAP偏离的多证券排列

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



##### 8. 放量检测避免使用未来数据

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



##### 9. 归档当日分时与读取历史分钟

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



##### 10. 局限与小结

| 限制 | 处理要求 |
| --- | --- |
| 数据规模 | 100只、约240bar、250日约600万观测只是规模估算 |
| 噪声与短样本 | 多日样本、样本外和会话条件分别审查 |
| 会话边界 | 午休、集合竞价、收盘、部分bar需定义 |
| 成本和约束 | A股T+1、手续费、滑点及可成交性另建模 |
| 可观察范围 | 分时不是逐笔成交，不等于完整委托信息 |

从当日获取、图形、VWAP、时段占比、波动、动量、偏离到归档，各模块都能单独验收。细粒度数据增加的是观测维度，不会自动消除不确定性，也不产生收益承诺。本文代码未联网执行或回测实测。

##### 11. 参考

- [QuantDash SDK 0.1.0分时及历史K线](https://pypi.org/project/quantdash/0.1.0/)

---

### 第2篇 · 15:00

<!-- article:2026-12-18_1500_D_csdn -->
#### CSDN

来源：Sheet2 第207行｜全市场行情 API 返回的行情不是同一时刻，怎样验收一次盘中横截面？

标题：全市场行情不是原子快照：时间分布、陈旧样本与横截面资格

摘要：按每只timestamp和接收时刻判断横截面资格，用严格及宽松阈值人工对照说明覆盖与同步性是两件事。

正文：

**一句话回答：** 一次全市场请求返回的是一组观测，不是原子市场快照；应保存每只证券的时间戳与本地接收时刻，再按公开的资格规则构造盘中横截面。

##### 1. 同一HTTP响应不代表同一行情时点

市场里有活跃证券，也有成交稀疏、停牌或处于不同状态的证券。一次请求把它们装进同一个响应，不能使各自timestamp变成一样。若直接比较涨跌幅或成交额，可能把较新和较旧的观测混在一起，排名看似精确，实际比较对象却不同步。

“陈旧”首先是相对于本任务要求的资格判断，不自动等于数据源故障。没有成交、会话结束、停牌、字段缺失和网络延迟需要分别解释，不能只给所有被排除股票盖上“接口坏了”的标签。

##### 2. 定义资格，而非追求一行统一时间

QuantDash的 `quotes.get(universes="CN_Stock")` 以股票池请求快照，默认返回列表；每条有自己的timestamp。保留本地接收时点，年龄为接收时刻减行情时间，另统计时间分布。时钟未来偏差需要单独处理，不把负年龄剪成0后称为最新。

| 字段或指标 | 作用 | 边界 |
| --- | --- | --- |
| 每只timestamp | 保存观测时间 | 不擅自替换为接收时间 |
| received_ms | 记录采样到达时刻 | 依赖本地墙钟可信 |
| age_ms | 对照本任务的新鲜门槛 | 不是官方延迟SLA |
| 时间跨度 | 看同次返回的异步程度 | 不能单独证明完整覆盖 |
| 未知/陈旧计数 | 明确排除范围 | 不默认为停牌或无成交 |

阈值要和用途、会话、数量覆盖一同记录。全市场名称不代表每个账户都具备整池权限，也不保证实际返回恰好等于某个固定证券数量。

##### 3. 人工样例验证阈值如何改变资格

下面三条属于同一人工响应，分别是较新、较旧和没有时间。严格门槛只接纳一条，放宽后接纳两条，未知时间始终不进入新鲜集合。示例保留所有原始条目及排除理由，不会为显示覆盖率更高而删除失败行。

```python
import math
import pandas as pd

def qualify(quotes, received_ms, ttl_ms, future_tolerance_ms=1000):
    if ttl_ms < 0 or len({q["symbol"] for q in quotes}) != len(quotes):
        raise ValueError("阈值无效或证券重复")
    rows = []
    for q in quotes:
        t = q.get("timestamp")
        if not isinstance(t, (int, float)) or isinstance(t, bool) or not math.isfinite(t):
            age, state = None, "timestamp_missing"
        else:
            age = received_ms - t
            state = ("clock_review" if age < -future_tolerance_ms else
                     "fresh" if -future_tolerance_ms <= age <= ttl_ms else "stale")
        rows.append({"symbol": q["symbol"], "timestamp": t,
                     "received_ms": received_ms, "age_ms": age, "state": state})
    df = pd.DataFrame(rows)
    counts = df["state"].value_counts().to_dict() if not df.empty else {}
    valid_times = [q["timestamp"] for q in quotes if isinstance(q.get("timestamp"), (int, float))
                   and not isinstance(q["timestamp"], bool) and math.isfinite(q["timestamp"])]
    spread = max(valid_times)-min(valid_times) if valid_times else None
    return df, {"total_returned": len(quotes), "counts": counts, "timestamp_spread_ms": spread,
                "ttl_ms": ttl_ms, "received_ms": received_ms}

# 同一响应的人工报价：较新、偏旧、未知；不是真实行情。
quotes = [{"symbol": "600000.SH", "timestamp": 99000},
          {"symbol": "000001.SZ", "timestamp": 95000},
          {"symbol": "600519.SH", "timestamp": None}]
strict, s = qualify(quotes, received_ms=100000, ttl_ms=2000)
loose, l = qualify(quotes, received_ms=100000, ttl_ms=6000)
assert s["counts"]["fresh"] == 1 and l["counts"]["fresh"] == 2
assert s["counts"]["timestamp_missing"] == 1
assert len(strict) == 3
print(strict)
print(s, l)
```

代码还拒绝重复symbol，避免某个证券多条记录影响分布。只有时间资格通过仍不够：后续应检查正价格、前收盘、数量或金额单位及缺失情况。年龄合格并不能让无效的价格字段变正确。

##### 4. 有池权限时读取真实观测

下面是读者自测接线，Key从环境读取。本任务没有请求真实盘中行情，也没有把离线示例当作接口延迟测量。接收时间应紧接返回记录，测请求耗时可另用单调时钟；两个时间系统不可混减。

```python
import time
from quantdash import QuantDash
with QuantDash() as qd:
    raw = qd.quotes.get(universes="CN_Stock")
    received_ms = time.time_ns() // 1_000_000
# 与上节组合，阈值需由你的会话规则与用途确定。
# detail, report = qualify(raw, received_ms, ttl_ms=6000)
```

如果没有股票池权限，应记录真实拒绝或覆盖缺项，不把自选股列表重新命名成全市场结果。需要完整证券覆盖时，用经过核对的目标代码集合检查请求与响应差异，接口成功不替代集合验收。

##### 5. 输出一份可以解释的横截面

报告至少包含原始返回数、新鲜数、陈旧数、时间未知数、时钟待核数、阈值和时间跨度。排名时只使用满足资格且字段有效的子集，并同时显示排除规模。放宽阈值后的排名变化，是样本选择敏感性，不可包装成策略收益改善。

盘中阈值不能无条件用于午休与收盘后。应按实际会话定义调整资格标签，而不是让同一段代码把全市场每晚都报成故障。低成交证券被排除后还可能改变样本代表性，需要在结果中说明，不能声称剩余集合仍无偏覆盖所有股票。

##### 6. FAQ

**Q：1. 一次调用返回了全部代码，为什么还不能叫同步快照？**

**A：** 覆盖与时间一致性是两项条件。即使集合完整，各证券观测时点仍可能不同，需保留时间分布。

**Q：2. 把阈值设得很宽，是否更接近真实全市场？**

**A：** 它提高纳入数量，却可能混入更旧信息。应报告这种取舍，不能只比较通过率。

**Q：3. 可以用最新一只股票的时间替换全部时间吗？**

**A：** 不可以，那会制造不存在的同步性。可以另外记录本轮采样标识，原观测timestamp必须保留。

##### 7. 小结

可信横截面不是一张没有空格的表，而是一组有明确纳入条件的观测。把异步、未知与排除规模写清楚，后续比较才有可解释的基础。

##### 8. 参考

- [QuantDash SDK 0.1.0快照返回与时间字段](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-18_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第161行｜ETF 轮动策略：普通人也能理解的多资产量化入门

标题：Python ETF轮动：开盘执行、持仓记账、成本和参数比较

摘要：完整保留ETF轮动流程，区分收盘信号与次日开盘执行及收益区间，修正缺值、初始净值、共同评价期和Top2重算。

正文：

**一句话回答：** ETF轮动可以用少量标的练习完整研究链，但必须把收盘信号、次日开盘执行和收益区间分开，延后一行并不自动解决所有成交时点问题。

##### 1. 轮动假设与练习范围

在宽基、成长、红利、债券、货币、黄金或海外相关ETF中按相对强弱选择，只是一项待检验假设。近期强势可能延续，也可能反转；多类别也不保证相关性低。本文保留五只ETF示例、60间隔动量、单持仓、成本、指标、持仓解释、参数扫描和Top2扩展，不提供收益保证。

##### 2. 单标的、ETF池与权限

使用510300.SH日线及CN_ETF快照示例，具体标的和历史范围由实际权限决定。股票池名称不证明全部ETF都可用，数据入口也不替读者完成规模、跟踪指数或流动性筛选。Key只通过环境变量提供。



```python
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get(
    "510300.SH",
    period="1d",
    count=300,
    adjust="forward",
    to_dataframe=True,
)

print(df.tail())
```





```python
etfs = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
print(etfs.head())
```





```python
ETF_POOL = [
    "510300.SH",  # 沪深300 ETF 示例
    "510500.SH",  # 中证500 ETF 示例
    "159915.SZ",  # 创业板 ETF 示例
    "588000.SH",  # 科创50 ETF 示例
    "518880.SH",  # 黄金 ETF 示例
]
```



##### 3. 批量日线与开收盘共同矩阵

取1000根forward日线的请求保留。矩阵只在所有标的共同首尾区间内构造，区间内部有缺值就报错，不用ffill伪造可交易价格。收盘矩阵用于信号，开盘矩阵用于执行示意，最大120回看窗预热后设置统一评价起点，比较参数时不让各自从不同日期开始。



```python
from quantdash import QuantDash

qd = QuantDash()

dfs = qd.klines.batch(
    ETF_POOL,
    period="1d",
    count=1000,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)
```





```python
import numpy as np
import pandas as pd

def build_close_matrix(dfs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    series = []

    for symbol, df in dfs.items():
        if df.empty or df["trade_date"].duplicated().any():
            raise ValueError("ETF历史为空或重日期")
        one = df.sort_values("trade_date").set_index("trade_date")["close"]
        one.name = symbol
        series.append(one)

    close = pd.concat(series, axis=1).sort_index()
    start = max(x.first_valid_index() for x in series)
    end = min(x.last_valid_index() for x in series)
    close = close.loc[start:end]
    if close.empty or close.isna().any().any():
        raise ValueError("共同区间仍有缺价格，不前向填充或造零收益")
    if not np.isfinite(close.to_numpy(dtype=float)).all() or (close <= 0).any().any():
        raise ValueError("收盘价格无效")
    return close

close = build_close_matrix(dfs)
print(close.tail())
if set(ETF_POOL)-set(dfs):
    raise ValueError("ETF池缺标的，不能静默改变候选池")
open_prices = pd.DataFrame({symbol: df.set_index("trade_date")["open"] for symbol,df in dfs.items()}).reindex(index=close.index, columns=close.columns)
if open_prices.isna().any().any() or not np.isfinite(open_prices.to_numpy(dtype=float)).all() or (open_prices <= 0).any().any():
    raise ValueError("开盘价缺失或无效")
if len(close) < 125:
    raise ValueError("不足最大120回看窗与执行预热")
EVALUATION_START = close.index[122]
```



trade_date为A股当地日期。缺证券、重日期、非正或非有限价格都会停止。调整后开收盘用于理想化收益研究，不是历史实际委托价格；严格撮合需要不复权价与分红现金流等资料，不能用图形连续性证明可成交。

##### 4. 60间隔动量和空仓条件

close/close.shift(60)-1需要61个收盘。最大动量为正才选择，所有品种不为正时空仓；并列时按固定列顺序选择，应记录这是规则而非发现。预热阶段不产生有效信号，评价开始以前显式置零，统一从现金出发。



```python
lookback = 60

momentum = close / close.shift(lookback) - 1
selected = momentum.fillna(float("-inf")).idxmax(axis=1)
best_momentum = momentum.max(axis=1)

signal = pd.DataFrame(0, index=close.index, columns=close.columns)

for date in close.index:
    if pd.notna(best_momentum.loc[date]) and best_momentum.loc[date] > 0:
        symbol = selected.loc[date]
        signal.loc[date, symbol] = 1
```



##### 5. 收盘信号不能获得此前的开盘收益

close在t日形成信号，最早按本例在t+1开盘执行；t+1开盘到t+2开盘的收益，归到t+2这一行。所以执行目标是signal.shift(1)，而每行开盘到开盘收益对应的区间持仓是signal.shift(2)。不能用t日收盘信息拿到t到t+1整段日收益，并假装没有成交时间假设。



```python
signal.loc[signal.index < EVALUATION_START] = 0
ret = open_prices.pct_change(fill_method=None).fillna(0)
```





```python
execution_weights = signal.shift(1).fillna(0)
position = signal.shift(2).fillna(0)
```





```python
portfolio_ret = (position * ret).sum(axis=1)
equity = (1 + portfolio_ret).cumprod()
```



成本按当前开盘目标权重变化计收，手续费0.0003和滑点0.0002是演示比例。换出再换入的权重变化会计算两侧，不把换仓称为只交易一笔。先按旧持仓估值，再按当前净值扣成本是理想化权重模型，仍忽略整手、资金细节、停牌、涨跌停、不同ETF交易制度及动态冲击。



```python
fee = 0.0003
slippage = 0.0002

turnover = execution_weights.diff().abs().sum(axis=1).fillna(0)
cost = turnover * (fee + slippage)

portfolio_ret_after_cost = (1 + portfolio_ret) * (1 - cost) - 1
equity_after_cost = (1 + portfolio_ret_after_cost).cumprod()
```



##### 6. 指标从共同评价期计算

以初始净值1为基准，累计收益取终值减1，不让首日费用从分母中被抹掉；回撤峰值也包含初始1，首笔亏损不会被忽略。252是A股交易年近似约定，夏普使用零无风险基准，不能与采用其他频率或基准的结果直接比较。



```python
import numpy as np

def calc_metrics(equity: pd.Series, returns: pd.Series) -> dict:
    returns = returns.loc[returns.index >= EVALUATION_START]
    if returns.empty or not np.isfinite(returns).all():
        raise ValueError("评价期收益为空或不完整")
    equity = (1+returns).cumprod()
    total_return = equity.iloc[-1] - 1
    annual_return = (1 + total_return) ** (252 / len(equity)) - 1
    drawdown = equity / equity.cummax().clip(lower=1.0) - 1
    max_drawdown = drawdown.min()
    sharpe = 0 if returns.std() == 0 else returns.mean() / returns.std() * np.sqrt(252)

    return {
        "total_return": total_return,
        "annual_return": annual_return,
        "max_drawdown": max_drawdown,
        "sharpe": sharpe,
    }

metrics = calc_metrics(equity_after_cost, portfolio_ret_after_cost)
print(metrics)
```





```python
import matplotlib.pyplot as plt

equity_after_cost.plot(figsize=(10, 5), title="ETF Rotation Equity")
plt.tight_layout()
plt.savefig("etf_rotation_equity.png", dpi=160)
```



##### 7. 报告持仓与收益区间

输出上一开盘区间的实际模型持仓，同时另列当前开盘后的目标。这样能解释“今天换仓但本行收益仍来自旧仓”的现象。CASH表示零权重，不把idxmax在全零行返回的第一只ETF误报为持仓。没有实际执行代码，这里不给出净值、收益或图表实测结果。



```python
holding = position.idxmax(axis=1)
has_position = position.sum(axis=1) > 0
holding = holding.where(has_position, "CASH")

report = pd.DataFrame({
    "holding_over_previous_open_interval": holding,
    "target_after_current_open": execution_weights.idxmax(axis=1).where(execution_weights.sum(axis=1)>0, "CASH"),
    "portfolio_ret": portfolio_ret_after_cost,
    "equity": equity_after_cost,
})

print(report.tail(20))
```



##### 8. 20/40/60/120参数扫描

每个参数在同一评价起点运行，同一开盘执行/收益记账及成本合同保持一致。不要只挑最高夏普，应检查相邻参数、不同观察期和训练验证划分。若只有一个窗口表现好，首先考虑选择偏差和过拟合，而不是宣称找到了最佳参数。



```python
def run_rotation(close: pd.DataFrame, lookback: int) -> dict:
    momentum = close / close.shift(lookback) - 1
    selected = momentum.fillna(float("-inf")).idxmax(axis=1)
    best_momentum = momentum.max(axis=1)

    signal = pd.DataFrame(0, index=close.index, columns=close.columns)
    for date in close.index:
        if pd.notna(best_momentum.loc[date]) and best_momentum.loc[date] > 0:
            signal.loc[date, selected.loc[date]] = 1

    signal.loc[signal.index < EVALUATION_START] = 0
    ret = open_prices.pct_change(fill_method=None).fillna(0)
    execution_weights = signal.shift(1).fillna(0)
    position = signal.shift(2).fillna(0)
    portfolio_ret = (position * ret).sum(axis=1)

    turnover = execution_weights.diff().abs().sum(axis=1).fillna(0)
    cost = turnover * 0.0005
    portfolio_ret = (1 + portfolio_ret) * (1 - cost) - 1
    equity = (1 + portfolio_ret).cumprod()

    metrics = calc_metrics(equity, portfolio_ret)
    metrics["lookback"] = lookback
    return metrics

results = [run_rotation(close, lb) for lb in [20, 40, 60, 120]]
result_df = pd.DataFrame(results).sort_values("sharpe", ascending=False)
print(result_df)
```



##### 9. Top2和其他扩展

Top2仅在正动量品种中等权，少于两只则按实际数量分配。必须重新计算执行目标、区间持仓、换手和费用，不能只改信号却继续引用单持仓净值。



```python
top_n = 2
signal = pd.DataFrame(0, index=close.index, columns=close.columns)

for date in momentum.index:
    row = momentum.loc[date].dropna()
    row = row[row > 0].sort_values(ascending=False).head(top_n)
    if len(row) > 0:
        signal.loc[date, row.index] = 1 / len(row)
signal.loc[signal.index < EVALUATION_START] = 0
execution_weights_top = signal.shift(1).fillna(0)
position_top = signal.shift(2).fillna(0)
turnover_top = execution_weights_top.diff().abs().sum(axis=1).fillna(0)
net_top = (1+(position_top*ret).sum(axis=1))*(1-turnover_top*0.0005)-1
print(calc_metrics((1+net_top).cumprod(), net_top))
```



| 扩展 | 需要增加的规则 |
| --- | --- |
| 多持仓 | 同分、实际数量、权重和成本重算 |
| 波动率权重 | 只使用当时已知波动、零波动处理 |
| 趋势过滤 | 指标可得时点和执行延迟 |
| 周/月再平衡 | 实际交易日及下次可执行开盘 |
| 成交额过滤 | 单位与当时覆盖，不用当前池回填历史 |
| 债券/黄金等 | 真实类别、交易机制和历史可得范围 |

##### 10. 适合练习，也保留真实缺点

少量标的、清楚矩阵和容易解释的规则，适合学习多资产数据链。它同样会遇到趋势反转、频繁切换成本、池选择偏差和参数过拟合，过去有效不代表未来有效。今天手选的五只ETF也不是历史幸存者无偏样本，不能由这份池推断整个资产类别表现。

##### 11. 小结

选池、取数、对齐、信号、执行延迟、成本、指标和持仓报告缺一不可。QuantDash提供行情入口，本地模型定义可检验假设；先把每一行收益来自哪一段持仓解释清楚，再讨论任何性能结果。本文未执行联网取数、绘图或回测。

##### 12. 参考

- [QuantDash SDK 0.1.0 ETF与批量日线入口](https://pypi.org/project/quantdash/0.1.0/)

---
