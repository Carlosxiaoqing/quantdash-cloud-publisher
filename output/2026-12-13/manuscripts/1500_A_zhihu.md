# 涨跌停价差一分钱怎么办？用Python把价格基准、规则和tick逐项核对

**一句话回答：**核对涨跌停价时，先看该证券该交易日的限制和参考价，再看最小报价单位与舍入；元数据中的上下限可以辅助查询，但还需确认有效日期，不能把所有股票简单套成昨收乘1.1。

## 1. 先回答“按什么价格、哪一天的规则”

看到差一分钱，往往先怀疑Python的小数处理；真正应从价格基准查起。除权除息日的参考价可能与上一交易日未复权收盘不同，复权历史K线也不是可以直接拿来报单的价格。与此同时，同一证券的限制可能随上市阶段或规则修订变化，今天查到的元数据不能无条件用到几年前。

为了理解板块差别，可用主板10%、创业板和科创板20%、北交所30%这些常见制度情形作为例子。部分风险警示证券历史上使用过5%，这并不意味着当前所有ST都是5%。新股前若干交易日、特殊恢复交易等情况，应阅读对应交易所当时适用的安排，不能从股票简称和代码前缀直接下结论。

## 2. 字段怎样帮助检查，而不是替代检查

建议把证券代码、名称、参考价、上限、下限和tick一起保存，上市日期与股本字段也留在审计表里。limit_up、limit_down负责价格范围；tick_size告诉你最小报价单位；listing_date帮助识别是否可能在上市初期；total_shares和float_shares主要用于股本、市值分析，不参与简单乘法定价。

| 代码 | 假设基准价 | 上限示例 | 下限示例 | tick示例 |
| --- | --- | --- | --- | --- |
| 600519.SH | 1285.13 | 1413.64 | 1156.62 | 0.01 |
| 000001.SZ | 11.85 | 13.04 | 10.67 | 0.01 |
| 300750.SZ | 338.06 | 405.67 | 270.45 | 0.01 |

这是便于讲解的无日期数字例子，不是当前报价或此次实测。第一行在假设10%时，1413.643按0.01单位变为1413.64；第二行的13.035则揭示半分处舍入的重要性。最后一行用20%的假设得到405.67与270.45，不能据此保证该股票任意交易日都适用该范围。

## 3. 给查询、手算和空间计算分别设门槛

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
这里保留了单只与批量两种接口，以及可选的全市场入口；没有实际运行。查询结果的check列即使显示待核对，也没有完成日期验收。只有取得证据确认报价和元数据同日、同品种、同口径后，才能把dates_verified设为True；缺乏日期依据时继续保留阻断。

## 4. 为什么不用一个round解决所有情况

把price/tick四舍五入再乘tick，表达的是“整数报价单位”思路，但Python的round不是所有交易规则所说的四舍五入，二进制浮点还会放大半分边界的不确定。示例采用Decimal字符串输入与ROUND_HALF_UP，明确演示半入规则；其他品种若规则不同，应换成相应方法，不把这个函数当成全市场权威定价器。

infer_ratio返回上限相对参考价的变化率，只能粗略辅助检查。限价经过tick取整，推出来的比例会偏离名义值，直接保留两位小数可能掩盖错误。上下限字段缺失或为0，既可能是数据不全，也可能涉及特殊规则，不能在不知道原因时解释为当日不设涨跌停。

## 5. “距涨停还有多少”也有前提

代码中的上行空间是(up/last−1)×100，下行空间是(down/last−1)×100。它们相对当前价衡量，后者通常为负，不是股票从昨收已经涨跌了多少。报价若超出元数据范围，应先检查日期、延迟和规则，不急着给出负上行空间这样的误导结果。价格触板也不等于封板，更不能证明买单能成交。

要全市场分析，可先取CN_Stock代码，分批读取instruments，并对请求和返回清单逐一核对。权限、批量上限及历史可用性以当前账号为准；历史研究应找对应日期资料。上市、停牌恢复、除权和规则调整的核验成本不能由一句“接口已经处理好”省掉。

## 6. 常见问题（FAQ）

**Q：1. 乘10%得到的数字为什么和行情终端不同？**

**A：** 可能是参考价不一致，也可能是tick、取整规则、适用比例或日期错误。先核对这些条件，再看浮点与Decimal，不能把所有差异都归咎于小数。

**Q：2. 是不是记住主板10%、创业板科创板20%、北交所30%即可？**

**A：** 这些是理解制度的常见例子，不是覆盖所有日期和证券状态的查询表。风险警示、新上市及特殊交易安排需另行确认，代码前缀不能替代规则证据。

**Q：3. 全市场可以一起查询吗？**

**A：** 在账号具备相应权限时，可以由行情股票池生成去重列表，再按额度分批读元数据。仍需记录缺项、时间和错误，不能把当前批次当历史日完整快照。

**Q：4. 是否一定要购买付费服务？**

**A：** 要看实际需要的元数据范围、行情时效、历史深度和批量权限。本文没有测试当前套餐，也不替服务方承诺免费或收费边界。

## 7. 小结

将“取到字段”和“确认有效”分成两个步骤，价格差异才有可靠排查路径。先锁定规则与日期，再核对参考价、tick和舍入，最后才计算到上下限的空间。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
