# A股涨跌停价与tick校验：批量字段、Decimal舍入和特殊情形

**一句话回答：**先查询适用交易日的limit_up、limit_down与tick_size，再对齐行情日期；手算只能在明确板块规则和价格基准后用于复核，不能靠代码前缀或统一10%替代交易规则。

## 1. 难点不是乘法，而是交易日规则

常见历史情形包括主板10%、创业板和科创板20%、北交所30%，以及部分风险警示股票曾适用5%。这些数字只能帮助理解差异，不能视为对当前所有证券的规则保证：风险警示比例、上市初期、重新上市、特殊复牌及规则调整，须按对应交易所、证券类别和生效日期确认。只识别300或688前缀会漏掉其他代码范围，ST字样也不能跨市场一律套5%。

计算的价格基准通常是适用前收盘或除权除息参考价，不一定等于数据表里昨日未调整收盘。把今天的元数据拿去计算历史交易日，会产生时间错配。接口字段有助于减少手工维护，但未经来源与日期验证，不应直接称为已经核实的官方值。

## 2. 批量字段与历史数字演示

| 字段 | 用途 | 应核对事项 |
| --- | --- | --- |
| limit_up / limit_down | 适用日期的上下限 | 不能用缺失或0判断无限制 |
| tick_size | 最小报价单位 | 按品种与规则确认，不一律写死0.01 |
| total_shares / float_shares | 总股本、流通股本 | 用于市值等研究，不直接决定涨跌停价 |
| listing_date | 上市日期 | 帮助识别上市初期，不能单独推定全部规则 |

| 代码 | 假设基准价 | 上限示例 | 下限示例 | tick示例 |
| --- | --- | --- | --- | --- |
| 600519.SH | 1285.13 | 1413.64 | 1156.62 | 0.01 |
| 000001.SZ | 11.85 | 13.04 | 10.67 | 0.01 |
| 300750.SZ | 338.06 | 405.67 | 270.45 | 0.01 |

表内数字用于展示四舍五入与10%/20%假设，未指定适用交易日，也没有在本次获取真实报价。1285.13×1.1=1413.643，在0.01报价单位下得到1413.64；11.85×1.1=13.035，采用十进制半入规则得到13.04。不能据表向当前市场下单，更不能把字段存在误当作已经核对其时效。

## 3. 完整代码：读取、手算复核和封板空间

```python
from decimal import Decimal, ROUND_HALF_UP
import math
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def positive(value):
    try:
        number = float(value)
        return number if math.isfinite(number) and number > 0 else None
    except (TypeError, ValueError):
        return None

def limits_table(symbols):
    items = qd.instruments.batch(symbols)
    quotes = qd.quotes.get(symbols=symbols, to_dataframe=True)
    if quotes is None or not {"symbol", "prev_close"}.issubset(quotes.columns):
        raise ValueError("missing quote fields")
    if quotes.symbol.duplicated().any():
        raise ValueError("duplicate symbol in quote response")
    prev = dict(zip(quotes.symbol, quotes.prev_close))
    by_symbol = {item["symbol"]: item for item in items}
    rows = []
    for symbol in symbols:
        item = by_symbol.get(symbol, {})
        ext = item.get("ext") or {}
        up, down, tick = (positive(ext.get(k)) for k in
                          ["limit_up", "limit_down", "tick_size"])
        valid = up is not None and down is not None and tick is not None and up >= down
        rows.append({"symbol": symbol, "name": item.get("name", ""),
                     "prev_close": positive(prev.get(symbol)),
                     "limit_up": up, "limit_down": down, "tick_size": tick,
                     "listing_date": ext.get("listing_date"),
                     "total_shares": ext.get("total_shares"),
                     "float_shares": ext.get("float_shares"),
                     "check": "待核对适用交易日" if valid else "字段缺失或异常"})
    return pd.DataFrame(rows)

def round_to_tick(reference, ratio, tick="0.01"):
    # reference 必须是该交易日适用的价格基准，ratio 带正负号。
    base, rate, step = Decimal(str(reference)), Decimal(str(ratio)), Decimal(str(tick))
    if not all(x.is_finite() for x in (base, rate, step)):
        raise ValueError("non-finite value")
    if base <= 0 or step <= 0 or 1 + rate <= 0:
        raise ValueError("invalid reference, ratio or tick")
    units = (base * (1 + rate) / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return units * step

def infer_ratio(reference, limit_up):
    base, up = positive(reference), positive(limit_up)
    if base is None or up is None:
        return None
    return up / base - 1  # 仅诊断；舍入会导致偏离名义比例。

def limit_room(symbol, dates_verified=False):
    if not dates_verified:
        raise ValueError("verify quote and metadata target date before computing")
    item = qd.instruments.get(symbol)
    ext = item.get("ext") or {}
    q = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if q is None or q.empty:
        raise ValueError("quote unavailable")
    q = q.loc[q.symbol == symbol]
    if len(q) != 1:
        raise ValueError("quote symbol mismatch or duplicate")
    last, up, down = (positive(v) for v in
                       [q.iloc[0]["last_price"], ext.get("limit_up"), ext.get("limit_down")])
    if None in (last, up, down) or down > up or not down <= last <= up:
        raise ValueError("invalid values or inconsistent snapshot")
    return {"symbol": symbol, "last": last,
            "to_limit_up_pct": (up/last-1)*100,
            "to_limit_down_pct": (down/last-1)*100}

# 以下仅示意调用；未在本文运行：
# table = limits_table(["600519.SH", "000001.SZ", "300750.SZ"])
# universe = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
# 再将 universe.symbol 去重并按实际限额分批调用 limits_table。
# print(round_to_tick("11.85", "0.10"))  # 数学例子：13.04
```
示例把缺失字段保留为空，不按0继续除法。读取批量结果后仍需保存接口版本、请求时间与元数据对应交易日，并确认报价与边界属于同一交易时段。dates_verified是人工完成外部证据核验后的开关，不会替你核实日期；如果接口没有足够信息证明有效日期，应保持False。

## 4. 解释百分比和舍入的真实含义

to_limit_up_pct以当前价为分母，表示从当前价走到上限的相对变化；to_limit_down_pct按同一分母计算，正常情况下为非正数。它们不是相对昨收涨跌幅，更不是涨停封单强度。当前价到达上限，只说明报价触及价格边界，不能证明持续封板或存在可成交卖量。

Python内置round可能采用银行家舍入，二进制浮点也可能把半分附近推到另一侧。Decimal从字符串构造，再用ROUND_HALF_UP按tick折算，可以表达这里的数学例子；最终仍以适用交易规则的舍入方法与权威价格为准，不能承诺所有品种统一半入。若tick为0.05，应先除以tick取整数再乘回，不能仅把小数保留两位。

## 5. 全市场与历史复盘的边界

全市场先读取CN_Stock标的池，去重并保存快照，再按实际限额分批查询元数据。批量结果需要按请求代码核对遗漏，重复项也应审计；请求失败不能记成当日无限涨跌幅。字段为None、0或上下限倒置均应中止该标的计算，必要时查交易所或券商资料。

infer_ratio只是用上限除以参考价反推近似比例，tick舍入后不一定恰好为0.10或0.20，不能据它推断全部证券状态。除权日与新股特殊期间尤其需要独立校验。费用和全市场访问能力由账户授权决定，示例未测试现行套餐。

## 6. 常见问题（FAQ）

**Q：1. 昨收乘1.1为什么会与软件差一分钱？**

**A：** 先确认使用的是正确价格基准，再检查tick、舍入方式及字段适用日。浮点round与交易规则的十进制取整可能不同，差价也可能来自除权参考价或规则不适用。

**Q：2. 创业板、科创板、北交所如何确定比例？**

**A：** 常见制度示例是20%、20%、30%，但应确认当日证券状态与最新适用规则；主板和风险警示股票也不能只凭名称套固定比例。优先查明有效日的上下限字段。

**Q：3. 可以批量取得全市场上下限吗？**

**A：** 可在账号支持相关接口时，用CN_Stock取得代码列表后分批调用instruments.batch。保存漏项、错误和日期证据；当前元数据不能自动代替历史日涨跌停价。

**Q：4. 接口是否免费？**

**A：** 单只、批量、全市场和历史能力是否包含，取决于实际账户权限与服务条款。这里没有核验实时费用，不承诺某一档套餐必然可用。

## 7. 小结

涨跌停价验收应同时锁定证券、日期、价格基准、比例与tick。API读取减少手工劳动，Decimal复核帮助查错，但缺失字段、历史错配和特殊交易规则都必须显式处理。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
