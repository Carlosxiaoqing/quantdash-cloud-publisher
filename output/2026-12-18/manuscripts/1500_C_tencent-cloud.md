# Python股票池扫描：涨额、量比、动量、均线与完整归档

**一句话回答：** 股票池请求只是扫描入口，候选筛选还需要时间、字段、历史基准和覆盖验收；涨幅、金额、动量和均线组合只是研究规则，不保证可以买入或获得收益。

## 1. 全市场池与实际返回范围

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



## 2. 涨幅与金额筛选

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

## 3. 量价异动按同一日线口径比较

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

## 4. 20个交易间隔动量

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



## 5. 均线关系筛选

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



## 6. 组合扫描封装为可调用函数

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



## 7. 归档筛选条件与原始覆盖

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



## 8. 调度语法只作文本示例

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



## 9. 从候选到研究评价

| 问题 | 后续需要的工作 |
| --- | --- |
| 后续表现如何 | 按当时名单和可得时间做样本外检验 |
| 哪个条件贡献大 | 单条件与组合的多期IC/分层比较 |
| 基本面过滤是否完整 | 历史有效行业、ST、财务PIT资料 |
| 参数过拟合吗 | 滚动训练验证、冻结规则 |
| 能否执行 | 真实限价、停牌、费用、滑点与资金约束 |

## 10. 小结

完整链路包括股票池、涨额筛选、量能、动量、均线、组合、归档和调度入口。保存失败与未知的覆盖，不为结果好看补名单。QuantDash负责请求数据，扫描程序负责规则与验收；二者都不能让一次候选筛选变成收益或可成交保证。

## 11. 参考

- [QuantDash SDK 0.1.0股票池与历史批量入口](https://pypi.org/project/quantdash/0.1.0/)
