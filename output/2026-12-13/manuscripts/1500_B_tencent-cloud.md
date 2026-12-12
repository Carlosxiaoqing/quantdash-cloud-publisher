# Python自建股票指数：固定成分、基期市值权重与等权买入持有对照

**一句话回答：**先对齐成分股价格，再用明确基准日的价格与股本确定初始市值权重，把各股归一化价格相对数加权到1000点；同时计算期初等权买入持有序列，并明确当前股本快照不能冒充历史时点可得权重。

## 1. 先写清楚这是哪一种指数

自选股、行业篮子或持仓组合可以用一条自定义指数跟踪，但“加权”需要给出具体编制规则。基点1000只是尺度，换成100不会改变相对涨跌。流通股本与总股本反映不同范围，两种权重不能混称；自由流通调整、成分筛选、分级靠档、除数维护等官方指数规则，也不是几行求和可以复制的。

本文固定五只成分，用同一口径前复权价格计算相对走势。股本接口如果只返回当前快照，用它回看历史就带有事后信息，只能标记为回溯描述，不能声称是当时可实施的回测。需要历史可交易指数时，必须取得当期股本、历史成分与公告生效信息，本文没有这些数据，也不伪造。

## 2. 元数据、复权与基期输入

| 元数据 | 含义 | 用法与限制 |
| --- | --- | --- |
| float_shares | 流通股数 | 需明确股本口径和快照日期 |
| total_shares | 总股数 | 可研究总市值权重，但不是自由流通股本 |
| listing_date | 上市日期 | 核对成分在样本期是否存在 |
| tick_size | 最小报价单位 | 不直接构成指数权重 |

市值量纲是未复权价格×对应股本。不能把每只股票缩放因子不同的前复权价格直接乘当前真实股数，再把总和称为真实历史流通市值。更透明的近似是用基期不复权价格和明确股本快照确定初始权重，再用前复权价格除以各自基期价格形成相对数。这样保留价格相对变化，但是否代表含分红再投资的总收益指数，还取决于调整定义，不能一概宣称。

## 3. 完整代码：取数、对齐、权重和两条序列

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
SYMBOLS = ["600519.SH", "000001.SZ", "601398.SH", "600036.SH", "000858.SZ"]

def load_snapshot(symbols):
    items = qd.instruments.batch(symbols)
    mapping = {it["symbol"]: it for it in items}
    shares = {}
    for symbol in symbols:
        value = (mapping.get(symbol, {}).get("ext") or {}).get("float_shares")
        number = float(value) if value is not None else np.nan
        if not np.isfinite(number) or number <= 0:
            raise ValueError("missing or invalid float_shares: " + symbol)
        shares[symbol] = number
    batch = qd.klines.batch(symbols, period="1d", count=250,
                            adjust="forward", to_dataframe=True)
    closes = {}
    for symbol in symbols:
        d = batch.get(symbol)
        if d is None or d.empty:
            raise ValueError("component bars unavailable: " + symbol)
        d = d.copy()
        d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
        if d.trade_date.duplicated().any():
            raise ValueError("duplicate date: " + symbol)
        s = pd.to_numeric(d.set_index("trade_date").close, errors="coerce").sort_index()
        if not np.isfinite(s).all() or (s <= 0).any():
            raise ValueError("invalid close: " + symbol)
        closes[symbol] = s
    panel = pd.DataFrame(closes).sort_index()
    excluded_dates = panel.index[panel.isna().any(axis=1)]
    px = panel.dropna()
    if px.empty:
        raise ValueError("no common observation dates")
    return px, pd.Series(shares), excluded_dates

def build_index(px, shares, base_raw_close, base=1000.0):
    # base_raw_close: px首日同日期的不复权收盘；shares须具备明确快照日期。
    if not np.isfinite(base) or base <= 0 or px.empty:
        raise ValueError("invalid base")
    shares = pd.Series(shares).reindex(px.columns)
    raw = pd.Series(base_raw_close).reindex(px.columns)
    check = pd.DataFrame({"shares": shares, "raw_close": raw})
    if not np.isfinite(check.to_numpy()).all() or (check <= 0).any().any():
        raise ValueError("incomplete base capitalization inputs")
    cap = shares * raw
    weights = cap / cap.sum()
    relatives = px.div(px.iloc[0])
    # 期初固定权重、随后随价格漂移，不是每日重新等权。
    cap_snapshot = relatives.mul(weights).sum(axis=1) * base
    equal_buy_hold = relatives.mean(axis=1) * base
    return pd.DataFrame({"cap_snapshot_weighted": cap_snapshot,
                         "equal_buy_hold": equal_buy_hold}), weights

# 未执行；先记录share_snapshot_as_of，并查证px首日的不复权价格：
# px, shares, excluded = load_snapshot(SYMBOLS)
# raw_at_base = ...  # 必须按同一个基准日逐成分提供真实资料，不能填当前报价
# idx, weights = build_index(px, shares, raw_at_base, base=1000.0)
```
base_raw_close为必需的外部核验输入，示例没有填入臆造价格。若股本是当前快照而非基日快照，输出必须写明“当前股本快照加权的历史描述”。不要把当前报价拿来填基期价格，也不要把未提供的股本默认为0，静默删除成分对结果的影响可能很大。

## 4. 三种看似相近但不同的权重逻辑

固定股本下的未复权市值加权可写成sum(Pt×Q)除以基期总市值再乘基点，前提是股本、公司行动和除数处理一致。本文使用基期权重乘归一化价格相对数，是便于说明的固定起始配置。等权对照是每只股票初始同权、随后权重漂移的买入持有组合，并非每天卖出涨得多的股票、买入跌得多的股票实现每日再平衡。

例如某一历史演示里两条序列出现969.78和923.50，只能说明在那组假设下市值配置与等权配置表现不同；没有成分贡献分解，不能据此断言“小盘股整体一定更差”。这里未运行查询，也没有对应当前组合净值。若大权重成分主导，可检查weights、做贡献分解或研究权重上限，但加上限后要明确再平衡规则及成本。

## 5. 缺失日、动态成分与落地约束

dropna保留所有成分共同有观测的日期，代价是丢掉任意一只缺失的日子。函数返回excluded_dates，不能把缩短的序列当完整交易日轨迹。前值填充可以用于有依据的停牌估值政策，不能填补上市前或退市后不存在的价格，也不能暗示停牌期能成交。

增发、回购、除权和成分进出会改变权重或除数；动态指数必须按日期维护成分表、生效时间与调整方法。选用今天存续的股票回看还可能有幸存者偏差。批量日线、元数据历史范围与费用以实际账号为准，示例只提供静态方法，不保证现行套餐或所有股本字段都可用。

## 6. 常见问题（FAQ）

**Q：1. 流通市值权重和总市值权重该选哪种？**

**A：** 取决于想观察可流通范围还是公司总规模。选择float_shares或total_shares只是输入的一部分，还需确保股数日期、单位与价格基准一致；自由流通调整另有规则。

**Q：2. 指数几乎跟着一只大盘股走怎么办？**

**A：** 先检查基期权重和各成分贡献。可以加入期初等权对照或研究权重上限，但不要把期初等权买入持有误称为每日再平衡等权指数。

**Q：3. 新股加入、退市剔除能处理吗？**

**A：** 可以扩展为带日期的成分与除数维护体系，先约定进入退出时点、公告信息可得性、停牌估值和再平衡成本。当前函数是固定成分教学版本，没有自动完成这些工作。

**Q：4. 构建指数需要付费数据吗？**

**A：** 本地归一化计算不等于相关历史资料免费。需要核实元数据、历史股本、日线深度和批量权限，本文未验证收费与可用范围。

## 7. 小结

自建指数首先是一套明确的编制约定。锁定成分、基期价格、股本时点、复权及缺失处理，再区分市值起始配置与等权买入持有，才能解释指数究竟跟踪了什么。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
