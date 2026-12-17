# 收盘后量价异动扫描：五类规则、历史基线与完整Python脚本

**一句话回答：** 用同一观察日的日线量价建立五类候选规则，再保存请求范围、失败项与重叠信号；运行耗时和覆盖面必须实际测量，扫描标签不等于交易建议。

## 1. 从“全都看一遍”改为可复核的候选列表

收盘后的研究任务可以先用快照识别当前可见股票，再用历史日线比较量价。QuantDash在这里承担取数角色：`quotes.get(universes="CN_Stock")`与`klines.batch`提供两类入口，但接口存在不表示账号必然获准查询整池，也不保证某次返回覆盖了所有上市股票。观察报告应写“本次返回且通过检查的范围”，并保留缺失与被过滤数量。

使用已有授权环境，安装`quantdash`与`pandas`并配置`QUANTDASH_API_KEY`。不要在日志打印Key。下面各分步骤按顺序运行；第7节另给独立组合脚本。例子中的股票数量、5000万元过滤和量比阈值都是研究条件，不是经过本次实测优化的参数。



```python
import pandas as pd
import math

def validate_snapshot(frame):
    required = {"symbol", "last_price", "prev_close", "amount", "timestamp"}
    if not required.issubset(frame.columns) or frame.empty:
        raise ValueError("快照为空或缺少必要字段")
    if frame["symbol"].duplicated().any():
        raise ValueError("快照标的重复")
    result = frame.copy()
    for name in ["last_price", "prev_close", "amount"]:
        result[name] = pd.to_numeric(result[name], errors="raise")
    if not result[["last_price", "prev_close", "amount"]].apply(lambda col: col.map(math.isfinite)).all().all():
        raise ValueError("快照包含非有限数")
    dates = pd.to_datetime(result["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    if dates.nunique() != 1:
        raise ValueError("快照观察日期混合")
    result.attrs["as_of_date"] = dates.iloc[0]
    result = result[(result["last_price"] > 0) & (result["prev_close"] > 0)].copy()
    if result.empty:
        raise ValueError("没有通过价格检查的快照")
    return result

def daily_frame(frame):
    if frame is None or frame.empty:
        return None
    result = frame.sort_values("trade_date").reset_index(drop=True).copy()
    if result["trade_date"].duplicated().any():
        raise ValueError("日线日期重复")
    for name in ["open", "high", "low", "close", "volume"]:
        result[name] = pd.to_numeric(result[name], errors="raise")
    if not result[["open", "high", "low", "close", "volume"]].apply(lambda col: col.map(math.isfinite)).all().all():
        raise ValueError("日线存在缺值")
    if (result[["open", "high", "low", "close"]] <= 0).any().any() or (result["volume"] < 0).any():
        raise ValueError("日线价格或量不合要求")
    return result

from quantdash import QuantDash

qd = QuantDash()

# 全部 A 股当日行情
all_cn = validate_snapshot(qd.quotes.get(universes="CN_Stock", to_dataframe=True))
print(f"本次返回标的数: {len(all_cn)}")

# 计算涨跌幅
all_cn["change_pct"] = (all_cn["last_price"] - all_cn["prev_close"]) / all_cn["prev_close"]
```



快照先检查标的唯一性、价格分母和必要字段。涨跌幅按`last_price / prev_close - 1`自行算成小数，避免把扩展字段可能存在的百分数口径混进0.05等阈值。时间戳还应与收盘任务的目标日核对，休市快照不得被误写成“今天仍在更新”。

## 2. 放量：历史基线不能把今天也算进去

活跃过滤保留成交额大于`5e7`的记录。成交额计量必须符合该来源合同；这里不将不同市场或其他供应方的量额直接混算。量比使用同一日线序列中的当日成交量除以前20个观察的均量，请求至少21条，避免把当日放量本身计入分母。

日线不足21条、均量缺失或为0的标的不应进入比例比较。快照的量字段不用于与历史均量跨接口比较，避免在单位未独立核实前做手/股换算。以下阈值`2.5`只是候选规则。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

all_cn = validate_snapshot(qd.quotes.get(universes="CN_Stock", to_dataframe=True))
all_cn["change_pct"] = (all_cn["last_price"] - all_cn["prev_close"]) / all_cn["prev_close"]

# 过滤掉成交额太小的（低于 5000 万，流动性不够）
active = all_cn[all_cn["amount"] > 5e7].copy()
print(f"活跃标的: {len(active)} 只")

# 拉这些票最近 20 天的 K 线，计算历史均量
symbols = active["symbol"].tolist()

# 批量组织请求；耗时、失败与覆盖须实际记录。
klines = qd.klines.batch(
    symbols, period="1d", count=21,
    adjust="none", to_dataframe=True, show_progress=True,
)
klines = {sym: daily_frame(frame) for sym, frame in klines.items()}
latest_dates = {str(frame["trade_date"].iloc[-1]) for frame in klines.values() if frame is not None}
if latest_dates != {all_cn.attrs["as_of_date"]}:
    raise ValueError("不同标的日线截止日不一致")

# 计算每只票的 20 日均量
avg_volumes = {}
for sym, kdf in klines.items():
    if kdf is not None and len(kdf) >= 21:
        avg_volumes[sym] = kdf["volume"].iloc[-21:-1].mean()

daily_today_volume = {sym: kdf["volume"].iloc[-1] for sym, kdf in klines.items()
    if kdf is not None and len(kdf) >= 21}
active["volume"] = active["symbol"].map(daily_today_volume)
active["avg_vol_20d"] = active["symbol"].map(avg_volumes)
active = active.dropna(subset=["avg_vol_20d", "volume"])
active = active[active["avg_vol_20d"] > 0].copy()
active["vol_ratio"] = active["volume"] / active["avg_vol_20d"]

# 筛选放量票：今日成交量 > 2.5 倍 20 日均量
volume_surge = active[active["vol_ratio"] > 2.5].sort_values("vol_ratio", ascending=False)

print(f"\n=== 放量异动（量比 > 2.5x）: {len(volume_surge)} 只 ===")
print(volume_surge[["symbol", "last_price", "change_pct", "vol_ratio", "amount"]]
      .head(20).to_string(index=False))
```



## 3. 先缩量再放量：明确5天和10天窗口

这一组条件需要当前观察、此前5个观察和再之前10个观察，所以最少16条。用`[-6:-1]`取得此前5天，`[-16:-6]`取得再之前10天；不会把只有4天的窗口叫作5天。比较条件为近期均量低于基准0.7倍、当前量高于基准2倍，报告中另计算相对近期均量的放大倍数。

这只是量的形状标签，不能据此认定有新资金或已形成底部。成交量说明交易活跃程度，不提供资金身份与未来方向的证明。



```python
# 找"缩量后放量"的票
bottom_volume = []

for sym, kdf in klines.items():
    if kdf is None or len(kdf) < 16:
        continue

    kdf = kdf.sort_values("trade_date").reset_index(drop=True)

    # 最近 5 天之前的 10 天均量（"缩量期"基准）
    base_vol = kdf["volume"].iloc[-16:-6].mean()
    # 最近 5 天均量（"缩量期"）
    quiet_vol = kdf["volume"].iloc[-6:-1].mean()
    # 今天成交量
    today_vol = kdf["volume"].iloc[-1]

    if base_vol == 0 or quiet_vol == 0:
        continue

    # 条件：最近 5 天缩量（< 基准的 0.7 倍），今天放量（> 基准的 2 倍）
    if quiet_vol < base_vol * 0.7 and today_vol > base_vol * 2:
        bottom_volume.append({
            "symbol": sym,
            "缩量期均量": int(quiet_vol),
            "今日成交量": int(today_vol),
            "放量倍数": round(today_vol / quiet_vol, 1),
        })

bv_df = pd.DataFrame(bottom_volume, columns=["symbol", "缩量期均量", "今日成交量", "放量倍数"]).sort_values("放量倍数", ascending=False)
print(f"\n=== 缩量后突然放量: {len(bv_df)} 只 ===")
print(bv_df.head(15).to_string(index=False))
```



## 4. 涨幅区间与量比联合筛选

保留涨幅大于5%、小于9.5%、量比大于1.5的组合，作为一个明确定义的研究区间。这个区间不叫“未涨停”：不同板块、风险警示和历史制度不同，9.5%不能统一表示距涨停还有多少空间。要验证涨跌停状态，必须另接可靠的逐日价格限制数据。



```python
# 5%–9.5%涨幅区间与放量（不作涨停识别）
in_gain_band = active[
    (active["change_pct"] > 0.05) &
    (active["change_pct"] < 0.095) &
    (active["vol_ratio"] > 1.5)
].sort_values("change_pct", ascending=False)

print(f"\n=== 涨幅区间与放量（5%–9.5%，量比>1.5x）: {len(in_gain_band)} 只 ===")
print(in_gain_band[["symbol", "last_price", "change_pct", "vol_ratio"]]
      .head(15).to_string(index=False))
```



## 5. 连续下跌后的正收益观察

检查此前5个收益中至少4个为负、复合累计跌幅小于-5%、当前收益大于1%。累计收益使用连乘而不是把日收益直接相加。结果可以指出价格路径发生变化，却不能给出“已经企稳”或适合买入的结论。空候选使用预定义列，避免没有信号时排序报错。



```python
# 找连跌后企稳的票
reversal_candidates = []

for sym, kdf in klines.items():
    if kdf is None or len(kdf) < 10:
        continue

    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    kdf["ret"] = kdf["close"].pct_change()

    # 最近 5 天中有 4 天以上下跌
    recent_5 = kdf["ret"].tail(6).iloc[:-1]  # 倒数第 6 到倒数第 2 天
    down_days = (recent_5 < 0).sum()
    cum_drop = (1 + recent_5).prod() - 1

    # 今天翻红
    today_ret = kdf["ret"].iloc[-1]

    if down_days >= 4 and cum_drop < -0.05 and today_ret > 0.01:
        reversal_candidates.append({
            "symbol": sym,
            "连跌天数": down_days,
            "累计跌幅": f"{cum_drop:.1%}",
            "今日涨幅": f"{today_ret:+.1%}",
        })

rv_df = pd.DataFrame(reversal_candidates, columns=["symbol", "连跌天数", "累计跌幅", "今日涨幅"]).sort_values("连跌天数", ascending=False)
print(f"\n=== 连跌后翻红: {len(rv_df)} 只 ===")
print(rv_df.head(15).to_string(index=False))
```



## 6. 当前高点与前20个观察比较

需要21条数据才有“当前＋此前20条”。最高价突破并且收盘保持在前高的98%以上，与只要求收盘超过前高是两条不同规则。下面展示前一种；组合脚本采用更明确的收盘突破条件，两类标签在报告中应区分，不能混成同一个统计口径。

突破幅度保留数值再排序，不能把`+9.0%`等格式化字符串拿来作数值排名。日线不复权可以避免量的跨接口问题，但除权等事件仍会影响价格形态，需要额外标记和排除或采用经核实的调整方案。



```python
# 突破 20 日新高
breakout = []

for sym, kdf in klines.items():
    if kdf is None or len(kdf) < 21:
        continue

    kdf = kdf.sort_values("trade_date").reset_index(drop=True)

    prev_high = kdf["high"].iloc[-21:-1].max()  # 之前20个已结束观察的最高价
    today_high = kdf["high"].iloc[-1]
    today_close = kdf["close"].iloc[-1]

    # 今天的最高价突破了之前20个观察的最高，且收盘价在高位（不是冲高回落）
    if today_high > prev_high and today_close > prev_high * 0.98:
        breakout.append({
            "symbol": sym,
            "前高": prev_high,
            "今日最高": today_high,
            "收盘价": today_close,
            "突破幅度": today_close / prev_high - 1,
        })

bo_df = pd.DataFrame(breakout, columns=["symbol", "前高", "今日最高", "收盘价", "突破幅度"]).sort_values("突破幅度", ascending=False)
print(f"\n=== 突破 20 日新高: {len(bo_df)} 只 ===")
print(bo_df.head(15).to_string(index=False))
```



## 7. 独立的每日扫描脚本

把取数、相同截止日检查、量比与候选输出组合到一个函数。函数会给出多种标签，信号合计允许同股重复出现；它表示标签条数，不是去重后的股票数。请求、数据检查异常应显式停止并保存错误，而不是把失败变成“今日无信号”。



```python
# daily_scan.py
"""每日收盘后量价异动扫描"""

import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash()

import pandas as pd
import math

def validate_snapshot(frame):
    required = {"symbol", "last_price", "prev_close", "amount", "timestamp"}
    if not required.issubset(frame.columns) or frame.empty:
        raise ValueError("快照为空或缺少必要字段")
    if frame["symbol"].duplicated().any():
        raise ValueError("快照标的重复")
    result = frame.copy()
    for name in ["last_price", "prev_close", "amount"]:
        result[name] = pd.to_numeric(result[name], errors="raise")
    if not result[["last_price", "prev_close", "amount"]].apply(lambda col: col.map(math.isfinite)).all().all():
        raise ValueError("快照包含非有限数")
    dates = pd.to_datetime(result["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    if dates.nunique() != 1:
        raise ValueError("快照观察日期混合")
    result.attrs["as_of_date"] = dates.iloc[0]
    result = result[(result["last_price"] > 0) & (result["prev_close"] > 0)].copy()
    if result.empty:
        raise ValueError("没有通过价格检查的快照")
    return result

def daily_frame(frame):
    if frame is None or frame.empty:
        return None
    result = frame.sort_values("trade_date").reset_index(drop=True).copy()
    if result["trade_date"].duplicated().any():
        raise ValueError("日线日期重复")
    for name in ["open", "high", "low", "close", "volume"]:
        result[name] = pd.to_numeric(result[name], errors="raise")
    if not result[["open", "high", "low", "close", "volume"]].apply(lambda col: col.map(math.isfinite)).all().all():
        raise ValueError("日线存在缺值")
    if (result[["open", "high", "low", "close"]] <= 0).any().any() or (result["volume"] < 0).any():
        raise ValueError("日线价格或量不合要求")
    return result


def daily_scan():
    today = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")
    print(f"{'='*60}")
    print(f"  A 股量价异动扫描  {today}")
    print(f"{'='*60}\n")

    # 全市场行情
    print("正在拉取全市场行情...")
    all_cn = validate_snapshot(qd.quotes.get(universes="CN_Stock", to_dataframe=True))
    all_cn["change_pct"] = (all_cn["last_price"] - all_cn["prev_close"]) / all_cn["prev_close"]
    active = all_cn[all_cn["amount"] > 5e7].copy()
    print(f"活跃标的: {len(active)} 只\n")

    # 批量拉 K 线
    print("正在拉取历史 K 线（用于对比）...")
    symbols = active["symbol"].tolist()
    klines = qd.klines.batch(
        symbols, period="1d", count=21,
        adjust="none", to_dataframe=True, show_progress=True,
    )
    klines = {sym: daily_frame(frame) for sym, frame in klines.items()}
    latest_dates = {str(frame["trade_date"].iloc[-1]) for frame in klines.values() if frame is not None}
    if latest_dates != {all_cn.attrs["as_of_date"]}:
        raise ValueError("不同标的日线截止日不一致")

    # 计算量比
    avg_volumes = {}
    for sym, kdf in klines.items():
        if kdf is not None and len(kdf) >= 21:
            avg_volumes[sym] = kdf["volume"].iloc[-21:-1].mean()

        daily_today_volume = {sym: kdf["volume"].iloc[-1] for sym, kdf in klines.items()
        if kdf is not None and len(kdf) >= 21}
    active["volume"] = active["symbol"].map(daily_today_volume)
    active["avg_vol_20d"] = active["symbol"].map(avg_volumes)
    active = active.dropna(subset=["avg_vol_20d", "volume"])
    active = active[active["avg_vol_20d"] > 0].copy()
    active["vol_ratio"] = active["volume"] / active["avg_vol_20d"]

    # ---- 异动 1: 放量 ----
    surge = active[active["vol_ratio"] > 2.5].sort_values("vol_ratio", ascending=False)
    print(f"\n📊 放量异动（量比 > 2.5x）: {len(surge)} 只")
    if len(surge) > 0:
        print(surge[["symbol", "change_pct", "vol_ratio"]].head(10).to_string(index=False))

    # ---- 异动 2: 涨幅区间 ----
    hot = active[
        (active["change_pct"] > 0.05) &
        (active["change_pct"] < 0.095) &
        (active["vol_ratio"] > 1.5)
    ].sort_values("change_pct", ascending=False)
    print(f"\n🔥 涨幅区间且放量: {len(hot)} 只")
    if len(hot) > 0:
        print(hot[["symbol", "change_pct", "vol_ratio"]].head(10).to_string(index=False))

    # ---- 异动 3: 突破 20 日新高 ----
    breakout_list = []
    for sym, kdf in klines.items():
        if kdf is None or len(kdf) < 21:
            continue
        kdf = kdf.sort_values("trade_date").reset_index(drop=True)
        prev_high = kdf["high"].iloc[-21:-1].max()
        today_close = kdf["close"].iloc[-1]
        if today_close > prev_high:
            breakout_list.append({"symbol": sym, "突破幅度": today_close / prev_high - 1})

    bo_df = pd.DataFrame(breakout_list, columns=["symbol", "突破幅度"]).sort_values("突破幅度", ascending=False)
    print(f"\n📈 突破 20 日新高: {len(bo_df)} 只")
    if len(bo_df) > 0:
        print(bo_df.head(10).to_string(index=False))

    # ---- 异动 4: 连跌后翻红 ----
    reversal_list = []
    for sym, kdf in klines.items():
        if kdf is None or len(kdf) < 10:
            continue
        kdf = kdf.sort_values("trade_date").reset_index(drop=True)
        kdf["ret"] = kdf["close"].pct_change()
        recent = kdf["ret"].tail(6).iloc[:-1]
        if (recent < 0).sum() >= 4 and (1 + recent).prod() - 1 < -0.05 and kdf["ret"].iloc[-1] > 0.01:
            reversal_list.append({
                "symbol": sym,
                "连跌天数": (recent < 0).sum(),
                "今日涨幅": kdf["ret"].iloc[-1],
            })

    rv_df = pd.DataFrame(reversal_list, columns=["symbol", "连跌天数", "今日涨幅"]).sort_values("今日涨幅", ascending=False)
    print(f"\n🔄 连跌后翻红: {len(rv_df)} 只")
    if len(rv_df) > 0:
        print(rv_df.head(10).to_string(index=False))

    # 找"缩量后放量"的票
    bottom_volume = []

    for sym, kdf in klines.items():
        if kdf is None or len(kdf) < 16:
            continue

        kdf = kdf.sort_values("trade_date").reset_index(drop=True)

        # 最近 5 天之前的 10 天均量（"缩量期"基准）
        base_vol = kdf["volume"].iloc[-16:-6].mean()
        # 最近 5 天均量（"缩量期"）
        quiet_vol = kdf["volume"].iloc[-6:-1].mean()
        # 今天成交量
        today_vol = kdf["volume"].iloc[-1]

        if base_vol == 0 or quiet_vol == 0:
            continue

        # 条件：最近 5 天缩量（< 基准的 0.7 倍），今天放量（> 基准的 2 倍）
        if quiet_vol < base_vol * 0.7 and today_vol > base_vol * 2:
            bottom_volume.append({
                "symbol": sym,
                "缩量期均量": int(quiet_vol),
                "今日成交量": int(today_vol),
                "放量倍数": round(today_vol / quiet_vol, 1),
            })

    bv_df = pd.DataFrame(bottom_volume, columns=["symbol", "缩量期均量", "今日成交量", "放量倍数"]).sort_values("放量倍数", ascending=False)
    print(f"\n=== 缩量后突然放量: {len(bv_df)} 只 ===")
    print(bv_df.head(15).to_string(index=False))

    # 汇总
    total = len(surge) + len(hot) + len(bo_df) + len(rv_df) + len(bv_df)
    print(f"\n{'='*60}")
    print(f"  共发现 {total} 条异动信号（存在重叠）")
    print(f"{'='*60}")


if __name__ == "__main__":
    daily_scan()
```



下面是用户自建调度的cron格式示例，不是脚本自动创建任务；服务器时区、可靠交易日历与数据完成时间需要另行配置。工作日15:05并不保证每天都交易，也不保证所有来源此时已完成更新。



```text
5 15 * * 1-5 cd /path/to/project && python daily_scan.py >> scan.log 2>&1
```



## 8. 耗时、范围和结果如何验收

| 阶段 | 应记录的量 | 不能预先承诺的事 |
| --- | --- | --- |
| 快照 | 请求耗时、标的数、有效日期与缺失字段 | 固定2秒或全市场绝无遗漏 |
| 活跃过滤 | 输入数、过滤数、成交额单位合同 | 固定留下2000只 |
| 历史查询 | 请求名单、分块与失败、有效21条覆盖 | 30–60秒或5分钟必然跑完 |
| 计算 | 各规则耗时、样本分母、排除原因 | 某阈值必有收益 |
| 输出 | 标签数、去重股票数、来源和时间 | 候选数量固定在20–50只 |

SDK的分块100、默认并发5属于客户端实现。不要把它们当作服务端配额，也不能因为使用并发就忽略限流。先用小范围验证，再在实际授权范围内测量耗时分布；没有新的执行记录，就不写“几秒处理完全部股票”。

结果用于缩小人工研究范围和检验既有假设。行业解释、公司事件、公司行为和执行条件要有独立资料，扫描器不会由成交量推断资金动机，也不把标签直接转成买卖指令。

## 9. 补充排查

**1. 没有任何候选时是否代表程序失败？**

不一定。先核对取数与有效样本是否成功，零候选可以是合法结果。空表应保留列结构、日期与有效分母，不与请求失败混报。

**2. 为什么量比不用快照成交量除以日线均量？**

两个入口的量单位和观察完成状态没有单独证明一致。这里统一在同一日线序列内比较，并要求足够历史；未知单位不自动换算。

**3. 这套扫描是否承诺5分钟或未来收益？**

不承诺。总耗时取决于授权范围、网络、服务器和错误处理；规则只是观察标签，任何统计结论都需独立数据验证。

## 10. 小结

快照确定本次观察范围，日线建立一致基线，五类候选规则分别说明窗口与分母。保留完整错误、截止日和去重统计，比追求一个没有条件的“全市场五分钟”口号更有复核价值。

## 11. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
