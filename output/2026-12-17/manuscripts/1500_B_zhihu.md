# 换行情接口时，为什么财务因子和行业筛选最好先别动？

**一句话回答：** 行情、财务和行业是不同的数据依赖；换掉日线入口，只应改变经过验收的价格输入，原财务和行业渠道及其当时可得时间需要独立保留。

## 1. 你换的是一个输入，不是整个研究系统

一段筛选代码可能同时用到收盘价、财务因子和行业标签。它们一起进入筛选，不等于一个日线接口就能提供全部内容。遇到行情权限或维护问题时，先把三种依赖写清，比直接换掉全部导入语句更有意义。

例如，价格条件是“收盘价高于均线”，财务条件来自已有因子表，行业排除来自历史归属表。你需要证明的是新日线能满足价格计算的字段和日期要求；财务与行业依旧使用原来源，不能靠名字相似就认定已经被新服务接管。

本文把QuantDash作为普通日线候选入口，不介绍新的财务或行业API，也不保证与其他服务全量兼容。原渠道如果需要授权，换行情后仍应遵守相应条件。

## 2. 比列名更重要的是“当时是否已知道”

一份财务数据可以属于某个报告期，但更晚才公布。历史筛选如果按报告期提前连接，就会用到当时未知的信息。行业表同理：今天所见的分类不一定适合直接贴到一年前。

因此，要保留财务的可得时间和行业的生效时间，不能只剩一个数值或标签。若只有日期没有具体时刻，应在业务上制定保守规则，不应自动当成当天开盘前已知。下面只演示一个观察时刻，不能直接推广为多年历史回放。

| 输入 | 迁移中要问的问题 |
| --- | --- |
| 日线 | 标的、目标日期和复权是否一致？ |
| 财务 | 值什么时候对当时的研究者可见？ |
| 行业 | 这条归属在观察日是否已经生效？ |
| 缺失项 | 能否继续计算，还是应明确排除？ |

## 3. 用两只股票验证局部替换

以下程序只使用合成列表。它在每只股票内选择截止时刻以前已知的最新值，拒绝同一时刻多版本；第二只股票故意没有行业，不会从别处猜一个补上。

```python
from datetime import datetime

AT = datetime.fromisoformat("2026-12-01T15:05:00+08:00")
facts = [
    {"symbol": "600519.SH", "known": "2026-11-01T09:00:00+08:00", "factor": 0.12},
    {"symbol": "600519.SH", "known": "2026-12-02T09:00:00+08:00", "factor": 0.30},
    {"symbol": "000001.SZ", "known": "2026-11-15T09:00:00+08:00", "factor": 0.08},
]
sectors = [{"symbol": "600519.SH", "known": "2026-01-01T00:00:00+08:00", "industry": "合成行业甲"}]

def visible(records, symbol, field):
    candidates = [(datetime.fromisoformat(r["known"]), r[field])
                  for r in records if r["symbol"] == symbol
                  and datetime.fromisoformat(r["known"]) <= AT]
    if not candidates:
        return {"value": None, "known": None, "state": "missing"}
    stamps = [item[0] for item in candidates]
    if len(set(stamps)) != len(stamps):
        raise ValueError("同一可得时刻出现多版本")
    stamp, value = max(candidates, key=lambda item: item[0])
    return {"value": value, "known": stamp.isoformat(), "state": "known"}

def combine(prices):
    if len({r["symbol"] for r in prices}) != len(prices):
        raise ValueError("单日行情标的重复")
    return [{**price,
             "factor_input": visible(facts, price["symbol"], "factor"),
             "industry_input": visible(sectors, price["symbol"], "industry")}
            for price in prices]

before = [{"symbol": "600519.SH", "trade_date": "2026-12-01", "close": 100.0},
          {"symbol": "000001.SZ", "trade_date": "2026-12-01", "close": 10.0}]
after = [{**r, "close": r["close"] * 1.01} for r in before]
a, b = combine(before), combine(after)
assert a[0]["factor_input"]["value"] == 0.12
assert a[1]["industry_input"]["state"] == "missing"
for left, right in zip(a, b):
    assert left["factor_input"] == right["factor_input"]
    assert left["industry_input"] == right["industry_input"]
print(b)
```

这个例子并没有证明新价格正确，只证明价格字段发生变化时，其他两个分支仍由相同时间规则决定。价格正确性需要另做标的、日期、OHLC和复权验收。把两种证明分开，局部迁移才不会变成不受控的全系统更改。

## 4. 真实接入前还需要核什么

QuantDash SDK的`klines.get`允许明确`period="1d"`、`adjust="none"`和毫秒起止窗口。实际取数后，要确认目标交易日出现、日期唯一、价格字段有效；最新快照并不是历史日线的替代品。

固定日线适配器只输出限定的OHLC列，也不应让程序期待它自动提供换手率、市值或财务指标。字段不在合同里，就继续使用已核实的原分支或报告缺项。补0可能让筛选正常运行，却同时改变了研究含义。

当你回放多个日期，应针对每个日期重新选择当时已知的版本。不能使用最后一天可得的因子统一回填全部历史；行业缺失也不能被今天的分类静默覆盖。来源、时点规则和缺失状态应跟随最终结果保存。

## 5. FAQ：常见问题

**Q：1. 只换日线，会不会保留很多旧代码？**

**A：** 会，但这未必是坏事。只要旧分支仍有明确用途并符合使用条件，就应先保留，再按真实依赖决定是否调整，而不是为了整齐一次性替换。

**Q：2. 财务字段与收盘价都能转成DataFrame，为什么还要分表？**

**A：** 表格形式相同不表示时间含义相同。分别保留来源与可得时间，连接时才看得见哪一个值在观察日可使用。

**Q：3. 不提供某个行业，是否可以用模型猜测？**

**A：** 对需要可复核的历史筛选，不应把猜测当数据。明确缺失、排除或单独展示，比产生一个无法追溯的行业值更可靠。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

## 6. 小结

日线局部迁移的验收目标，不只是新接口没有报错，还包括其他依赖没有被意外改变。保留财务和行业来源，守住当时可得的边界，再让价格输入独立接受核验。

## 7. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
- [日线兼容边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
