# Python多因子打分：六项价量特征、Rank IC与无泄漏分层

**一句话回答：** 多因子研究把不同价量特征转换到统一方向和尺度，再按截面打分；检验必须固定信息日和未来收益窗口，不能用今天的分数解释已经发生的收益。

## 1. 因子是待检验假设，不是收益承诺

动量、波动、反转、金额活跃度和均线关系描述不同侧面，把它们组合并不自动更稳健。相关因子可能重复计权，流动性过滤也会改变样本。先说明每个指标和方向，再计算横截面分数，最后用独立时间样本检验，才是完整研究链。

| 类别 | 示例定义 | 必须保留的疑问 |
| --- | --- | --- |
| 动量 | 20个交易间隔收益 | 延续关系是否样本外存在 |
| 反转 | 5个间隔收益取反 | 短期反弹只是假设 |
| 波动 | 20根收益标准差年化 | 252是演示交易日约定 |
| 活跃度 | 近5/近20平均金额 | 不是换手率或主力行为 |
| 均线 | MA5/MA20 | 与动量可能高度相关 |
| 价格位置 | 收盘/20根最高价 | 不等价于未来上涨空间 |

## 2. 准备同日截面与历史字典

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



## 3. 先算20个交易间隔动量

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



## 4. 保留六项因子的完整实现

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



## 5. 横截面排序标准化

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



## 6. 方向对齐后再组合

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



## 7. 等权得分和候选排名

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



## 8. 单期Rank IC只是描述性检查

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



## 9. 人工IC权重演示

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



## 10. 分层检验必须切断未来信息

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

## 11. 从研究走向应用的限制

| 问题 | 必需的审查 |
| --- | --- |
| 信息时间 | 收盘价形成后才能算，次日交易另设成交模型 |
| 调仓成本 | 手续费、税费、冲击及实际可成交性 |
| 拥挤与相关 | 同类因子重复暴露，不假设独立 |
| 样本外 | 训练估计方向和权重，验证不得泄漏 |
| 失效与样本偏差 | 多期追踪、历史证券集合及退市覆盖 |

行业中性化、风险剥离和正交化可以进一步研究，但不是这份价量数据已经提供了行业/财务PIT资料。需要额外数据时说明来源和时点，不把它们伪装成SDK已有因子库。

## 12. 小结

完整路径是股票池请求、明确样本过滤、历史列式验收、因子计算、标准化、方向对齐、组合、IC与分层检验。QuantDash承担数据入口，pandas承担研究变换。保存窗口、样本和权重版本，才能让候选排名具有可复查的含义，而不是一次分数排序就宣布因子有效。

## 13. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
