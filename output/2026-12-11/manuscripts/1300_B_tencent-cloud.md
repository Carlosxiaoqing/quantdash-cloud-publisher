# Python做股价历史分位筛选：250日排名、并列价格与批量覆盖检查

**一句话回答：**本文把当前收盘在近N个价格观察中的弱经验分位定义为`窗口内价格≤当前价的条数/N×100`。固定N和截止日期后，用批量日线筛出≤20%的低位置候选；它既不是估值分位，也不能证明便宜、止跌或未来有收益。

## 1. 历史分位与跌了多少不是一回事

最大值回撤只比较当前价和最高价的幅度，价格分位则利用窗口内每个观察的相对排序。即使两只股票距离最高点的跌幅相同，价格停留在高位、低位的时间分布也可能不同，所以分位可以补充另一种描述，却不是普遍“信息更多或一定更好”的风险指标。

必须把不等式方向写对：代码数的是历史价格不高于当前价的比例，不是当前价不高于历史价格的比例。前者越小表示当前价在窗口里越靠下；把两边说反，选股方向就会反转。

| 参数或定义 | 示例设置 | 注意事项 |
| --- | --- | --- |
| n | 250，可对照60/120/500 | 必须有完整N条有效观察，不悄悄缩短 |
| 分位 | 弱经验CDF，包含当前价 | 相同价格都计入≤，与其他并列处理不同 |
| 低位置阈值 | ≤20 | 位置筛选，不等于低估 |
| 高位置阈值 | ≥80 | 不等于已触及前高或一定将回落 |
| adjust | forward | 同口径比较，注意复权快照可变 |
| batch_size | 150 | 分批选择，不保证避免限频 |

## 2. 定义足够明确的价格分位函数

```bash
python -m pip install quantdash pandas numpy
# API凭证从安全环境的 QUANTDASH_API_KEY读取。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()


def price_percentile(close, n=250):
    if not isinstance(n, int) or n < 1:
        raise ValueError("n须为正整数")
    values = pd.to_numeric(close, errors="coerce").astype(float)
    if len(values) < n:
        raise ValueError(f"不足{n}条观察，不与完整窗口股票混排")
    window = values.iloc[-n:]
    if not np.isfinite(window).all() or (window <= 0).any():
        raise ValueError("窗口内存在缺失或非正价格")
    current = float(window.iloc[-1])
    return float((window <= current).mean() * 100)
```

由于当前价也在分母中，250日窗口的唯一最低价对应0.4%，不是0%。若250个价格完全相同，所有价格都≤当前价，这个定义得到100%，而不是50%或0%；如果要对并列值使用中位秩，需要明确改变指标约定，不能仍沿用同一历史结果。

这也不是`(当前价-最小值)/(最大值-最小值)`的区间归一化。一个是排序频次，一个是幅度距离，后者在全常数窗口还会遇到分母0。不同指标应分别命名。

## 3. 单批计算，缺数据和不足窗口单列

```python
def percentile_screen(symbols, target_date, count=250, n=250, thr=20.0):
    if count < n or not (0 <= thr <= 100):
        raise ValueError("count须覆盖n，阈值须在0至100")
    symbols = list(dict.fromkeys(symbols))
    bt = qd.klines.batch(symbols, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    target = pd.Timestamp(target_date)
    rows, audit = [], []
    for symbol in symbols:
        try:
            frame = bt.get(symbol)
            if frame is None or frame.empty:
                raise ValueError("接口未返回该标的")
            d = frame[["trade_date", "close"]].copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("交易日期缺失或重复")
            d = d.loc[d["trade_date"] <= target].sort_values("trade_date")
            if d.empty or d["trade_date"].iloc[-1].normalize() != target.normalize():
                raise ValueError("缺少指定已收盘日，不使用陈旧价格")
            pct = price_percentile(d["close"], n)
            rows.append({"symbol": symbol, "date": str(target.date()),
                         "window": n, "pct": pct, "low_zone": pct <= thr})
            audit.append({"symbol": symbol, "status": "valid", "available_rows": len(d)})
        except (ValueError, KeyError, TypeError) as error:
            audit.append({"symbol": symbol, "status": "unavailable", "error": str(error)})
    columns = ["symbol", "date", "window", "pct", "low_zone"]
    result = pd.DataFrame(rows, columns=columns)
    hits = result.loc[result["low_zone"].eq(True)].sort_values("pct")
    return hits.reset_index(drop=True), pd.DataFrame(audit)

# 仅作调用形式示例，没有执行此日期的扫描。
hits, audit = percentile_screen(["600519.SH", "000001.SZ"], "2026-12-10")
print(hits.to_string(index=False))
print(audit.to_string(index=False))
```

不足250条的股票不会被自动改为60日窗口再参与同一张250日排名。请求count250只是尽量取得所需容量，截止日筛选后可能不足，必须如实列入不可用记录。空结果也有固定列，避免在没有命中或全部失败时调用sort_values产生误导性的程序错误。

排序与阈值判断使用未经四舍五入的值；展示时可以另外取一位小数，不能先舍入后把20.04误判进≤20%的集合。最后一根若尚未收盘，就不应作为本例已收盘截面；target_date需要外部根据市场日历和行情状态确认。

## 4. 全市场按150只分批，窗口长度同步传递

```python
def run_full_market(target_date, n=250, thr=20.0):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    if "symbol" not in q:
        raise ValueError("标的池缺少symbol")
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    hit_parts, audit_parts = [], []
    for i in range(0, len(symbols), 150):
        chunk = symbols[i:i + 150]
        # n改为500时count也必须增大，不能仍停在默认250。
        hits, audit = percentile_screen(chunk, target_date, count=n, n=n, thr=thr)
        hit_parts.append(hits)
        audit_parts.append(audit)
    hit_columns = ["symbol", "date", "window", "pct", "low_zone"]
    combined = (pd.concat(hit_parts, ignore_index=True) if hit_parts
                else pd.DataFrame(columns=hit_columns))
    coverage = (pd.concat(audit_parts, ignore_index=True) if audit_parts
                else pd.DataFrame(columns=["symbol", "status"]))
    return combined.sort_values("pct").reset_index(drop=True), coverage

# full_hits, coverage = run_full_market("2026-12-10", n=250, thr=20.0)
# print(full_hits.head(20).to_string(index=False))
# print(coverage["status"].value_counts())
```

150只是分批容量示例，不是保证不触发限频的值。应遵循实际接口响应、账号额度和退避要求；若一批请求本身抛异常，上面函数会停止，需要保留已完成批次后按服务规则处理，不能把部分返回冒充全市场完成。

“全市场”也限于本次标的池实际覆盖范围。用今天仍上市的股票研究过去，会引入幸存者偏差；个股停牌与记录缺口还可能让250条价格不覆盖同样的市场交易天数。这些问题不能通过单纯扩大count自动消除。

## 5. 历史演示与解释限制

一组10只股票的历史演示曾记录分位约0.4%到95.6%，用于说明低到高的排序结果。本文没有复算这组数据，没有完整样本与时间清单，也没有执行全市场扫描，所以它不是当前分位范围或这次代码的真实输出。

低价格分位只表示这段价格分布中的位置。公司基本面持续变差时，价格可以不断创新低并长期处在低分位；这与PE/PB等估值分位不是一回事。估值分位需要独立、可比且点时正确的基本面数据，亏损导致的PE等异常也不能机械排序。

60日、250日和500日回答的是不同窗口的问题，不能混用后比较高低。前复权减少公司行动造成的错位，但历史复权快照可能随着后续公司行动变化，重现研究时应记录取数时点和口径。低位置候选可以作为进一步检查基本面和趋势的名单，不是入场、止损或收益承诺。

## 6. 常见问题（FAQ）

**Q：1. 分位与从最高点跌了多少有什么区别？**

**A：** 回撤描述幅度距离，分位描述窗口中多少价格观察不高于当前价。它们使用的信息和尺度不同，价格分位不能替代最大回撤，也不能单独判断风险小。

**Q：2. 为什么不直接计算PE等估值分位？**

**A：** 本例只用行情价格。估值研究还需要基本面口径、披露时点和异常值处理；不能凭价格表生成没有来源的PE字段，或把价格低误称估值低。

**Q：3. ≤20%的股票是否可以买？**

**A：** 不能由此决定。长期下跌同样会形成低分位，需有独立投资研究、交易规则和风险评估；这里输出的是位置候选，不是买入建议。

**Q：4. 全市场批量计算需要付费吗？**

**A：** 标的池、历史长度和批量接口范围以当前QuantDash账号及官方说明为准。先核对字段、窗口和权限，不承诺具体免费数量、套餐名称或全市场运行速度。

## 7. 小结

历史分位筛选的关键不是一行比较，而是把不等式、并列处理、窗口长度、截止日期与缺数据规则统一。保留覆盖审计，让低分位只承担价格位置描述的作用，才不会把“位置低”误写成“价值便宜”。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
