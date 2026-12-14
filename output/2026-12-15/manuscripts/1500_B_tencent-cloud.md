# Python周度行情报告：日历周、ETF代理与自选样本复核

**一句话回答：** 周度数据报告应先固定目标周，再分别计算市场代理、自选样本和已定义事件，最后输出带口径与缺项的Markdown。最近5根不一定是一周，当前活跃样本也不等于历史板块指数；自动化应让这些差异更可见。

## 1. 一份周报告具体回答什么

报告分四部分：市场方向与量能、代码组样本差异、自选证券表现、以及明确规则触发的事件。它帮助记录可重复观察，不直接给出下周买卖决定，也不承诺十分钟或十秒完成。

依赖quantdash、pandas和numpy，凭据从QUANTDASH_API_KEY读取。下面代码按章节顺序组合为一个脚本；本篇没有运行行情查询、生成实际报告、创建cron或发送消息。

## 2. 固定已结束的观察周，再计算市场代理

周末运行时取刚结束交易阶段所在自然周，工作日运行则取上一周。日期范围以周一至周日表示，实际有几根交易bar由数据决定；假期不强行补成5根。若接口历史范围不足，应标注缺失而非继续使用最近几根假装完整。

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
from datetime import date, timedelta, datetime, timezone
from zoneinfo import ZoneInfo

qd = QuantDash()

def completed_week_bounds(today=None):
    today = today or datetime.now(ZoneInfo("Asia/Shanghai")).date()
    monday = today - timedelta(days=today.weekday())
    if today.weekday() < 5:
        monday -= timedelta(days=7)
    return monday, monday + timedelta(days=6)

week_start, week_end = completed_week_bounds()

def clean_history(frame):
    d = frame.sort_values("trade_date").reset_index(drop=True).copy()
    td = pd.to_datetime(d["trade_date"]).dt.date
    return d.loc[td <= week_end].reset_index(drop=True)

def select_week(frame, offset=0):
    lo = week_start - timedelta(days=7 * offset)
    hi = week_end - timedelta(days=7 * offset)
    td = pd.to_datetime(frame["trade_date"]).dt.date
    return frame.loc[(td >= lo) & (td <= hi)].copy()


# 主要指数 ETF（用 ETF 代替指数，能拿到成交额）
indices = {
    "沪深300ETF": "510300.SH",
    "中证500ETF": "510500.SH",
    "创业板ETF": "159915.SZ",
    "科创50ETF": "588000.SH",
}

print("=" * 60)
print(f"  A 股周复盘报告 | {date.today()}")
print("=" * 60)

print("\n📊 主要指数周度表现")
print("-" * 50)

market_summary = []
for name, symbol in indices.items():
    df = qd.klines.get(symbol, period="1d", count=80,
                        adjust="forward", to_dataframe=True)
    df = clean_history(df)
    if df.empty:
        continue

    # 取最近 5 个交易日（一周）
    week = select_week(df)
    if week.empty:
        continue
    prev_week = select_week(df, offset=1)

    week_open = week["open"].iloc[0]
    week_close = week["close"].iloc[-1]
    week_high = week["high"].max()
    week_low = week["low"].min()
    week_ret = (week_close - week_open) / week_open
    week_amount = week["amount"].sum()
    prev_amount = prev_week["amount"].sum() if not prev_week.empty else np.nan

    amount_change = (week_amount - prev_amount) / prev_amount if prev_amount > 0 else np.nan

    market_summary.append({"name": name, "symbol": symbol, "return": week_ret,
                           "high": week_high, "low": week_low,
                           "amount_change": amount_change, "bars": len(week)})
    print(f"  {name:<6}  周内开收: {week_ret*100:>+6.2f}%  "
          f"最高: {week_high:.3f}  最低: {week_low:.3f}  "
          f"成交额变化: {amount_change*100:>+5.1f}%")
```

代码以四只ETF代理观察相关指数方向，ETF并不是指数本身，还含跟踪误差、费用与交易特性。周内幅度定义为目标周首根开盘到末根收盘，不等于常见的上周末收盘到本周末收盘收益；打印和报表均应标明基准。

成交额变化比较目标周与前一个自然周的有效bar总额，若前周没有样本或金额为零，结果保留缺值，不填0伪装“无变化”。假期交易天数不同也会影响总额，可另外报告日均量，但不能悄悄更换指标。

clean_history明确剔除目标周之后的日线，让后面的均线与事件不使用未来的价格。count=80仅是取数设置，不保证极端长假或缺失时一定覆盖目标范围；正式使用应验证起止日期和预期交易日。

## 3. 代码组的当前活跃样本，不当成正式板块指数

```python
# 当前快照选取活跃样本，再查询目标周历史
all_quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
all_quotes["ext.change_pct"] = all_quotes["ext.change_pct"].astype(float)
all_quotes["amount"] = all_quotes["amount"].astype(float)
all_quotes["last_price"] = all_quotes["last_price"].astype(float)

# 用代码前缀做简易分板块
def get_board(symbol):
    code = symbol.split(".")[0]
    if symbol.endswith(".BJ"):
        return "北交所"
    if code.startswith("688"):
        return "科创板"
    elif code.startswith("300") or code.startswith("301"):
        return "创业板"
    elif code.startswith("002"):
        return "深主板"
    elif code.startswith(("600", "601", "603", "605")):
        return "沪主板"
    elif code.startswith(("000", "001")):
        return "深主板"
    return "其他"

all_quotes["board"] = all_quotes["symbol"].apply(get_board)

# 从每个板块抽取前 20 只（按成交额），批量拉周 K 线看周涨幅
board_symbols = {}
for board in ["沪主板", "深主板", "创业板", "科创板", "北交所"]:
    bdf = all_quotes[all_quotes["board"] == board]
    top = bdf.nlargest(20, "amount")["symbol"].tolist()
    board_symbols[board] = top

all_syms = []
for syms in board_symbols.values():
    all_syms.extend(syms)

dfs = qd.klines.batch(sorted(set(all_syms)), period="1d", count=80,
                       adjust="forward", to_dataframe=True, show_progress=True)

print("\n📈 板块周度表现（按当前活跃样本均值）")
print("-" * 50)

board_results = {}
board_counts = {}
for board, syms in board_symbols.items():
    rets = []
    for s in syms:
        if s in dfs and len(dfs[s]) >= 2:
            kdf = clean_history(dfs[s])
            week = select_week(kdf)
            if week.empty:
                continue
            week_ret = (week["close"].iloc[-1] - week["open"].iloc[0]) / week["open"].iloc[0]
            rets.append(week_ret)

    avg_ret = np.mean(rets) if rets else np.nan
    board_counts[board] = len(rets)
    board_results[board] = avg_ret

for board, ret in sorted(board_results.items(), key=lambda x: x[1], reverse=True):
    if pd.isna(ret):
        print(f"  {board}: 数据不足")
        continue
    bar = "█" * int(max(0, ret * 200))
    neg_bar = "░" * int(max(0, -ret * 200))
    print(f"  {board:<6}  {ret*100:>+6.2f}%  {bar}{neg_bar}")
```

当前快照按成交额挑每组最多20只，再计算这些对象在目标周的均值。这有明确的当前样本选择条件：若目标周之后的活跃度改变，候选也可能变化。因此它是复盘样本，不是无前视的历史板块回测，也不代表全部行业成分。

代码前缀分组只是粗略市场板块归类，002不再单列为一个仍独立存在的“中小板”，并补充.BJ分组；正式分类应优先采用带时间的元数据。它不是行业分类、也不能称为“龙头”资格认证。

这里修正涨跌幅字段为ext.change_pct，并将无成功样本的均值保留NaN。条形图只作观察幅度的文字展示，不能让空组自动显示成0收益。请求证券、成功证券和缺项数量需要一起保留。

## 4. 自选列表的周内表现

```python
# 教学自选证券清单
my_watchlist = [
    ("600519.SH", "贵州茅台"),
    ("000001.SZ", "平安银行"),
    ("300750.SZ", "宁德时代"),
    ("601318.SH", "中国平安"),
    ("002594.SZ", "比亚迪"),
    ("000858.SZ", "五粮液"),
    ("600036.SH", "招商银行"),
    ("601012.SH", "隆基绿能"),
]

symbols = [s for s, _ in my_watchlist]
name_map = {s: n for s, n in my_watchlist}

# 批量拉最近 25 天数据（4 周 + 余量）
dfs = qd.klines.batch(symbols, period="1d", count=80,
                       adjust="forward", to_dataframe=True)

print("\n📋 自选股周度表现")
print("-" * 60)

watchlist_summary = []
for symbol in symbols:
    if symbol not in dfs or len(dfs[symbol]) < 5:
        continue

    kdf = clean_history(dfs[symbol])
    week = select_week(kdf)
    if week.empty:
        continue
    name = name_map.get(symbol, symbol)

    week_ret = (week["close"].iloc[-1] - week["open"].iloc[0]) / week["open"].iloc[0]
    week_high = week["high"].max()
    week_low = week["low"].min()
    week_vol_avg = week["volume"].mean()

    # 对比上周量能
    prev_week = select_week(kdf, offset=1)
    vol_change = ""
    if not prev_week.empty:
        prev_vol_avg = prev_week["volume"].mean()
        if prev_vol_avg > 0:
            vc = (week_vol_avg - prev_vol_avg) / prev_vol_avg
            vol_change = f"{vc*100:>+5.0f}%"

    # MA20 位置
    if len(kdf) >= 20:
        ma20 = kdf["close"].rolling(20).mean().iloc[-1]
        above_ma20 = "✅" if week["close"].iloc[-1] > ma20 else "❌"
    else:
        above_ma20 = "—"

    watchlist_summary.append({
        "symbol": symbol, "name": name,
        "week_ret": week_ret, "above_ma20": above_ma20,
        "vol_change": vol_change,
    })

    print(f"  {name:<6} {symbol}  "
          f"周内开收: {week_ret*100:>+6.2f}%  "
          f"站上MA20: {above_ma20}  "
          f"量能变化: {vol_change}")
```

自选名单仅是八只证券的教学样本，不描述作者持仓，也不提供投资推荐。每个对象先截到目标周末，再从目标周取开收、最高最低、均量与MA20位置；不足20根时不判断均线，使用“—”表达数据不足。

周量能变化与前一个自然周日均量比较，和市场代理部分的成交额总量不是同一个指标。价格幅度、金额变化和成交股数变化分开命名，不因为都叫“周表现”就直接放在同一量纲排名。

## 5. 四类规则事件只描述已定义条件

```python
print("\n🔔 关键信号")
print("-" * 60)

signals = []

for symbol in symbols:
    if symbol not in dfs or len(dfs[symbol]) < 20:
        continue

    kdf = clean_history(dfs[symbol])
    name = name_map.get(symbol, symbol)
    close = kdf["close"].values
    volume = kdf["volume"].values
    high = kdf["high"].values

    # 信号 1：目标周末收盘突破此前20根日线高点
    high_20 = high[-21:-1].max() if len(high) >= 21 else np.nan
    if close[-1] > high_20:
        signals.append(f"  🔺 {name}({symbol}) 突破 20 日新高")

    # 信号 2：MA5 金叉 MA20（本周发生）
    ma5_arr = pd.Series(close).rolling(5).mean().values
    ma20_arr = pd.Series(close).rolling(20).mean().values
    for i in range(1, len(kdf)):
        day = pd.Timestamp(kdf.loc[i, "trade_date"]).date()
        if not week_start <= day <= week_end:
            continue
        if ma5_arr[i-1] <= ma20_arr[i-1] and ma5_arr[i] > ma20_arr[i]:
            signals.append(f"  {name}({symbol}) {day} MA5金叉MA20")
        elif ma5_arr[i-1] >= ma20_arr[i-1] and ma5_arr[i] < ma20_arr[i]:
            signals.append(f"  {name}({symbol}) {day} MA5死叉MA20")

    # 信号 3：周成交量异常放大
    td = pd.to_datetime(kdf["trade_date"]).dt.date
    prior = kdf[(td >= week_start - timedelta(days=14)) & (td < week_start)]
    week = select_week(kdf)
    if not prior.empty and not week.empty:
        avg_vol_prev = prior["volume"].mean()
        avg_vol_week = week["volume"].mean()
        if avg_vol_prev > 0 and avg_vol_week > avg_vol_prev * 2:
            signals.append(f"  {name}({symbol}) 目标周均量为此前两周有效bar均量的"
                           f"{avg_vol_week / avg_vol_prev:.1f}倍")

    # 信号 4：连续下跌后止稳
    if len(close) >= 8:
        prev_5 = [close[i] < close[i-1] for i in range(-6, -1)]
        if sum(prev_5) >= 4 and close[-1] > close[-2]:
            signals.append(f"  🔄 {name}({symbol}) 连续收低后末日回升")

if signals:
    for s in signals:
        print(s)
else:
    print("  本周自选股无特殊信号")
```

第一类用目标周末收盘比较之前20根日线最高价，少于21根不退化成较短窗口。第二类遍历目标周实际日期，记录MA5与MA20发生的交叉，不把固定最后5个bar当作完整自然周。

第三类比较目标周日均量与之前两自然周有效bar均量，假期和缺失需另外解释。第四类仅表示最近5个日变化中至少4次收低后末日回升；日线无法证明“尾盘止稳”或未来反转，因此不使用这些更强结论。

这些事件不是四套已经验证有效的策略。若将条件用于交易，还要定义信号形成时点、下一可执行成交、停牌涨跌停、费用与历史成分；报告存在一条信号，不意味着可以成交或获得收益。

## 6. 输出时复用同一批数据

```python
def generate_weekly_report():
    """复用已取得的目标周样本，生成Markdown；不在输出时重新取数。"""
    lines = [f"# A股数据周观察 | {week_start} 至 {week_end}",
             f"生成时间UTC：{datetime.now(timezone.utc).isoformat()}",
             "价格幅度口径为目标周首个有效bar开盘至最后有效bar收盘。",
             "## 主要ETF代理", "| 对象 | 有效bar | 开收幅度 | 最高 | 最低 | 成交额变化 |",
             "| --- | --- | --- | --- | --- | --- |"]
    for item in market_summary:
        amount = (f"{item['amount_change']:+.1%}"
                  if pd.notna(item["amount_change"]) else "数据不足")
        lines.append(f"| {item['name']} | {item['bars']} | {item['return']:+.2%} | "
                     f"{item['high']:.3f} | {item['low']:.3f} | {amount} |")
    lines += ["## 当前活跃样本的目标周表现", "| 代码组 | 成功样本 | 平均开收幅度 |",
              "| --- | --- | --- |"]
    for board, ret in board_results.items():
        value = f"{ret:+.2%}" if pd.notna(ret) else "数据不足"
        lines.append(f"| {board} | {board_counts[board]} | {value} |")
    lines += ["## 自选样本", "| 名称 | 代码 | 开收幅度 | MA20位置 | 均量变化 |",
              "| --- | --- | --- | --- | --- |"]
    for item in watchlist_summary:
        lines.append(f"| {item['name']} | {item['symbol']} | {item['week_ret']:+.2%} | "
                     f"{item['above_ma20']} | {item['vol_change']} |")
    lines.append("## 条件事件")
    lines.extend(f"- {item.strip()}" for item in signals)
    if not signals:
        lines.append("未发现已定义事件；不等于没有风险。")
    report = "\n".join(lines)
    filename = f"weekly_review_{week_end:%Y%m%d}.md"
    with open(filename, "w", encoding="utf-8") as file:
        file.write(report)
    print(f"报告已保存到 {filename}")
    return report

report = generate_weekly_report()
```

报告包含ETF代理、代码组样本、自选与事件四个模块，不只在终端打印板块结果却在文件里遗漏。生成函数复用前面已取数据，避免输出阶段再次请求导致同一报告前后使用不同快照。文件日期采用目标周末，而不是随意用运行日作为观察区间。

仍应保存实际数据取得时点、输入版本和失败名单；文件生成时间不是所有行情的事件时间。正式报告可另存原始表与校验摘要，以便以后分清是指标修改、名单变化还是上游数据被更正。

## 7. 调度表达式仅作示例

```text
0 10 * * 6 cd /your/path && uv run python weekly_review.py
```

这是周六10点的传统cron文本，需要服务器时区、环境和依赖条件配合。它不是本次任务实际安装的日程，也没有建立推送。若扩展到外部消息，应由使用者另行授权并定义错误、重复发送和凭据管理规则。

交易周取样、行情入库延迟、节假日及半日交易，不会被“每周六运行”自动解决。脚本应明确数据不足时停止还是带缺项生成，不能把失败轮次当成一份完整周报。

## 8. 手工与自动观察的分工

| 维度 | 人工观察 | 程序报告 | 仍需保留的检查 |
| --- | --- | --- | --- |
| 耗时 | 随样本与问题变化 | 随请求与计算变化 | 不宣称固定加速倍数 |
| 覆盖 | 可深入个别对象 | 执行固定名单和规则 | 名单不是全市场无偏样本 |
| 一致性 | 依赖记录纪律 | 同版本可重复 | 参数变化需留版本 |
| 积累 | 需要主动归档 | 可保存Markdown和原始表 | 不能只留最终结论 |
| 选择偏差 | 可能受主观影响 | 同样含设计与样本偏差 | 人工复核不可省略 |

QuantDash在这里承担日线、当前快照和批量历史三个取数入口，剩下是本地表格与规则逻辑。接口一致性减少组织工作，但网络耗时、权限与字段正确性仍需实际测量；不由几行调用推导“几秒保证完成”。

## 9. 小结

先固定日历周，再写清ETF代理、当前样本和自选范围，用一致输入输出四类观察。让缺项、时间和方法边界保留下来，周报才是一份可复查的研究记录，而不是自动生成的下周判断。

## 10. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
