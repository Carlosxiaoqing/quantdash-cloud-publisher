# 股票池不该只有一份代码列表：快照更新、差异记录与历史范围校验

**一句话回答：** 可以用标的池快照减少手工维护当前代码列表，但还要记录池的日期、返回范围与变化；当前快照不能替代历史成分，新股、停牌、退市和缺数也不能仅靠一次行数统计判定。

## 1. 先检查硬编码列表漏掉了什么

很多选股程序从一段代码列表开始，例如五只自选股扩成几十只，再不断追加代码。问题不在列表这种形式，而在列表缺少来源与更新时间。只知道它“以前能跑”，无法知道最近新增、改名、停牌或退出研究范围的标的是谁。

比起直接声称漏了几百只股票，更可靠的做法是先量化差异：当前代码集合与上次保存的集合分别有多少项，新增与消失的代码能否找到原因，消失项是退市、无当日行情、权限变化还是接口失败。没有这些证据，不能把返回数量变化直接解释为上市数量变化。

| 变化 | 需要核对 | 不能直接做的动作 |
| --- | --- | --- |
| 新出现的代码 | 上市时间、市场、权限或覆盖变化 | 直接假定可用于长窗口指标 |
| 原列表代码消失 | 停牌、退市、请求范围、服务错误 | 立即删除所有历史记录 |
| 名称发生变化 | 名称字段和当日证券状态 | 只靠名称字符串推断全部交易限制 |
| 最新数据日期变旧 | 交易日历与行情时间 | 将停牌前价格当今日实时行情 |

## 2. 标的池查询负责访问范围，应用负责验收

QuantDash原生SDK接受`quotes.get(universes="CN_Stock", to_dataframe=True)`；官方示例还列出`CN_ETF`、`US_Stock`、`HK_Stock`等池名称。实际账号是否有权限、返回是否包含研究需要的全部标的、时间戳是否足够新，应在每轮核对，不写成“永远最新”“零维护”或“100%覆盖”。

指定`symbols`查询自选股，与指定`universes`查询股票池，是两种不同范围，调用时二选一。以下只演示当前快照的读取、字段校验和集合留档；CSV的保存属于应用代码，并非SDK自带的历史股票池服务。

```python
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
from quantdash import QuantDash

SH = ZoneInfo("Asia/Shanghai")
OUT = Path("pool-snapshots")
OUT.mkdir(exist_ok=True)

with QuantDash(timeout=15.0, max_retries=1) as qd:
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
required = {"symbol", "timestamp", "last_price", "prev_close", "amount"}
if snapshot.empty or not required.issubset(snapshot.columns):
    raise RuntimeError("当前快照为空或缺字段，不覆盖旧快照")
if snapshot["symbol"].isna().any() or snapshot["symbol"].duplicated().any():
    raise ValueError("标的代码为空或重复")
snapshot = snapshot.copy()
snapshot["symbol"] = snapshot["symbol"].astype("string")
snapshot["quote_time"] = pd.to_datetime(
    snapshot["timestamp"], unit="ms", utc=True
).dt.tz_convert(SH)
if snapshot["quote_time"].isna().any():
    raise ValueError("行情时间无效")
observed_at = datetime.now(SH)
stamp = observed_at.strftime("%Y%m%d-%H%M%S")
path = OUT / f"CN_Stock-{stamp}.csv"
snapshot.to_csv(path, index=False, encoding="utf-8-sig")
metadata = {"observed_at": observed_at.isoformat(), "universe": "CN_Stock",
            "rows": len(snapshot), "unique_symbols": snapshot["symbol"].nunique(),
            "min_quote_time": snapshot["quote_time"].min().isoformat(),
            "max_quote_time": snapshot["quote_time"].max().isoformat()}
(OUT / f"CN_Stock-{stamp}.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
print(metadata)
```

读取成功后，也应检查时间分布。有的标的可能处于停牌或不同交易状态，最早时间与最晚时间不同不能简单用均值掩盖。研究若要求当日有效行情，应明确剔除规则并保存剔除数量；不应在未经说明的情况下把返回池称为当日可交易全集。

## 3. 场景一：用当前池做条件筛选

下面延续涨幅超过5%、成交额超过1亿元的示例条件。成交额按已确认单位为元的输入合同解释。涨幅由最新价与昨收计算为小数形式，避免混淆`5`与`0.05`。缺失或非有限数值单列，不用零填充。

```python
for c in ("last_price", "prev_close", "amount"):
    snapshot[c] = pd.to_numeric(snapshot[c], errors="coerce")
valid = snapshot[["last_price", "prev_close", "amount"]].notna().all(axis=1)
valid &= ~snapshot[["last_price", "prev_close", "amount"]].isin(
    [float("inf"), -float("inf")]).any(axis=1)
valid &= snapshot["last_price"].gt(0) & snapshot["prev_close"].gt(0)
valid &= snapshot["amount"].ge(0)
usable = snapshot.loc[valid].copy()
usable["change_fraction"] = usable["last_price"] / usable["prev_close"] - 1
hot = usable.loc[usable["change_fraction"].gt(0.05) & usable["amount"].gt(1e8)].copy()
print("未通过数值校验", int((~valid).sum()), "条件匹配", len(hot))
print(hot[["symbol", "last_price", "change_fraction", "amount"]].head(10).to_string(index=False))
```

这个结果的含义是“本轮有效返回范围内的条件匹配”。如果有部分标的因为停牌或时间陈旧而剔除，必须在比例计算中注明分母。自动获取了当前列表，也不能据此消除选股规则自身的样本偏差。

## 4. 场景二：构建历史收益率矩阵

当前快照可作为当次研究的入口，例如先以成交额大于5000万元筛出活跃标的，再批量读取20根日线。矩阵必须按日期对齐，缺失值不自动当作零收益。对退市、上市不足窗口和跨日缺数，应保留原因。

```python
from quantdash import QuantDash

symbols = usable.loc[usable["amount"].gt(5e7), "symbol"].tolist()
with QuantDash(timeout=15.0, max_retries=1) as qd:
    histories = qd.klines.batch(
        symbols, period="1d", count=20, adjust="forward",
        to_dataframe=True, show_progress=True, max_workers=2,
    ) if symbols else {}
series, rejected = {}, []
for symbol in symbols:
    frame = histories.get(symbol)
    if frame is None or frame.empty:
        rejected.append({"symbol": symbol, "reason": "missing_history"})
        continue
    try:
        f = frame[["timestamp", "close"]].copy()
        f["date"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True).dt.tz_convert(
            "Asia/Shanghai").dt.date
        f["close"] = pd.to_numeric(f["close"], errors="raise")
        if f["date"].duplicated().any() or f["close"].isna().any() or f["close"].le(0).any():
            raise ValueError("日期重复或价格无效")
        if f["close"].isin([float("inf"), -float("inf")]).any():
            raise ValueError("价格非有限")
        series[symbol] = f.sort_values("date").set_index("date")["close"].pct_change(fill_method=None)
    except (ValueError, KeyError, TypeError):
        rejected.append({"symbol": symbol, "reason": "invalid_history"})
returns = pd.DataFrame(series).sort_index()
returns.to_csv(OUT / f"returns-{stamp}.csv", encoding="utf-8-sig")
print("返回序列", len(series), "历史缺失或异常", len(rejected))
print(returns.notna().sum().describe())
```

20根价格最多给出19个相邻收益率；若研究需要20个收益率，应请求至少21根且满足实际日期要求。这里使用当前池做当次观察，不是恢复三年前的全市场。用今天仍存在的股票回测过去，仍可能有幸存者偏差。

## 5. 场景三：把涨停统计建立在真实价格边界上

用涨幅大于9.8%来统计涨停，会混淆不同板块、ST、特殊上市阶段与价格取整规则。若只是统计“大涨超过某阈值”，可以明确这样命名；若要识别涨停附近价格，应提供对应证券、当日有效的实际边界及最小报价单位。

下面从经过核实的本地`limits.csv`读取`symbol/limit_up/limit_down/tick_size`。这个文件需要你的有效数据依据，代码不会自动生成涨跌停规则。未匹配边界的股票不进入涨停统计。

```python
limits = pd.read_csv("limits.csv", dtype={"symbol": "string"})
need = {"symbol", "limit_up", "limit_down", "tick_size"}
if not need.issubset(limits.columns) or limits["symbol"].duplicated().any():
    raise ValueError("涨跌停边界表结构错误")
for c in ("limit_up", "limit_down", "tick_size"):
    limits[c] = pd.to_numeric(limits[c], errors="raise")
    if limits[c].isna().any() or limits[c].le(0).any() or limits[c].isin([float("inf")]).any():
        raise ValueError("边界或报价单位无效")
joined = usable.merge(limits, on="symbol", how="left", validate="one_to_one")
known = joined.dropna(subset=["limit_up", "limit_down", "tick_size"]).copy()
known["near_up"] = (known["last_price"] - known["limit_up"]).abs() <= known["tick_size"] / 2
known["near_down"] = (known["last_price"] - known["limit_down"]).abs() <= known["tick_size"] / 2
print("边界覆盖", len(known), "未覆盖", len(joined) - len(known))
print("价格接近涨停", int(known["near_up"].sum()), "价格接近跌停", int(known["near_down"].sum()))
```

最后价格接近涨停不等于盘口封板，更不代表可按该价格成交。若要研究封单，还需要独立的盘口和时间校验。统计比例时只对有有效边界的范围解释，不能将“已知边界中的比例”写成全市场涨停率。

## 6. 场景四：按交易所和板块汇总成交活跃度

代码后缀可以辅助区分交易所，但行业或完整板块分类需要单独依据。北交所不应只用`8`前缀猜测；创业板、科创板也存在不同代码段。演示分类保留“其他/待核”项，不把粗分结果叫完整行业分类。

```python
f = usable.copy()
f["board"] = "其他/待核"
f.loc[f["symbol"].str.endswith(".BJ", na=False), "board"] = "北交所"
f.loc[f["symbol"].str.match(r"^(300|301)[0-9]{3}\.SZ$", na=False), "board"] = "创业板"
f.loc[f["symbol"].str.match(r"^(688|689)[0-9]{3}\.SH$", na=False), "board"] = "科创板"
f.loc[f["symbol"].str.match(r"^(600|601|603|605)[0-9]{3}\.SH$", na=False), "board"] = "沪市主板"
f.loc[f["symbol"].str.match(r"^(000|001|002|003)[0-9]{3}\.SZ$", na=False), "board"] = "深市主板"
stats = f.groupby("board", dropna=False).agg(
    标的数=("symbol", "nunique"), 上涨数=("change_fraction", lambda s: int(s.gt(0).sum())),
    平均涨幅=("change_fraction", "mean"), 成交额合计=("amount", "sum"),
).reset_index()
stats["上涨占比"] = stats["上涨数"] / stats["标的数"]
print(stats.to_string(index=False))
```

成交额合计表示成交活跃程度，不是净资金流入。每笔成交都有买方和卖方，仅从成交额及涨跌比例不能直接得到“资金正在流入某板块”。行业资金流研究还需要明确方法和额外数据，不能改一个表头便得出结论。

## 7. 当前列表仍需每日留痕

服务端池查询可以替代一部分手工添加代码，但仍需要保存快照、观察时间、库版本和异常。将本轮与上轮代码做集合差异，新增与消失项先进入待核列表；如果接口临时只返回一部分，不能覆盖掉唯一的旧快照。

使用当前列表做历史研究时，必须另行取得当时的成分、上市日期、退市记录或相应的历史可得性约束。日积月累的当前快照能帮助未来研究，但不能自动恢复此前从未存过的历史全集。

## 8. 小结

股票池查询降低的是获取当前研究范围的重复工作，不是取消范围验证。四个场景分别需要数值单位、历史时间对齐、证券级价格边界和可解释的分类。把覆盖与缺失说明写清楚，才不会把“接口返回了一张表”误写为“已完整扫描市场”。本文没有新的市场数量、执行耗时或全覆盖实测。

## 9. 参考

- [QuantDash Python SDK](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
