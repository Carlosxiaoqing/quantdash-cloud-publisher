# AI真的看完十年K线了吗？先看工具实际交给它的覆盖摘要

**一句话回答：** 不能因为问题里写着十年，就认为模型拿到了十年；先看工具实际返回多少、缺哪些会话，以及传给模型的是序列还是派生摘要。

## 1. “看完了”首先是一项可核对的范围声明

十年行情可以有很多记录，加入多个标的和字段后更容易超出对话容量。如果助手仍给出流畅的长期评价，读者往往无法察觉前半段数据已被截掉。另一种情况是接口只返回最近一小段，助手却把请求范围重复成结论。

这两个问题都要先解决范围，而不是先讨论哪一个压缩算法最好。本文只用60条人工日期数据说明如何让摘要承认自身边界，没有验证任何账户可以取得十年历史，也没有让真实模型阅读这些样本。

## 2. 一份诚实摘要应该包含什么

至少告诉读者：期望哪段、收到哪段、其中多少个有效观察、缺了多少、算过哪些字段。还要明确少量价格只是证据切片，不是整条曲线。

| 常见说法 | 缺少的证据 | 更可核对的字段 |
| --- | --- | --- |
| 已看全部历史 | 实际返回范围 | observed_first/last |
| 数据完整 | 期望会话与缺记 | expected_count/missing_dates |
| 长期一路上涨 | 中间路径统计 | 另算路径指标 |
| 模型读过60条 | 实际输入结构 | derived_summary/full_history_sent |

这里的缺记必须相对一份独立核实的日历，否则周末、节假日和停市都可能被误记为数据丢失。

## 3. 两个外观相似、覆盖不同的样本

下面合成序列一份有60条，另一份删掉中间10条。即使首尾相同，摘要也必须显示50和10，而不是用首尾跨度掩盖中间缺口。

```python
from datetime import date, timedelta
from decimal import Decimal

def summarize(rows, expected_dates, symbol, adjust):
    expected = [date.fromisoformat(x) for x in expected_dates]
    if not expected or len(expected) != len(set(expected)):
        raise ValueError("invalid expected calendar")
    expected = sorted(expected)
    by_date = {}
    for row in rows:
        day = date.fromisoformat(row["trade_date"])
        if day not in expected or day in by_date:
            raise ValueError("unexpected or duplicate date")
        raw = row["close"]
        if isinstance(raw, bool):
            raise ValueError("boolean price")
        value = Decimal(str(raw))
        if not value.is_finite() or value <= 0:
            raise ValueError("invalid close")
        by_date[day] = value
    missing = [d.isoformat() for d in expected if d not in by_date]
    days = sorted(by_date)
    slices = [{"trade_date":d.isoformat(), "close":str(by_date[d])}
              for d in dict.fromkeys(days[:3]+days[-3:])]
    return {"symbol":symbol, "period":"1d", "adjust":adjust,
            "expected_count":len(expected), "observed_count":len(days),
            "missing_count":len(missing), "missing_dates":missing,
            "requested_first":expected[0].isoformat(),
            "requested_last":expected[-1].isoformat(),
            "observed_first":days[0].isoformat() if days else None,
            "observed_last":days[-1].isoformat() if days else None,
            "first_close":str(by_date[days[0]]) if days else None,
            "last_close":str(by_date[days[-1]]) if days else None,
            "evidence_slice":slices, "full_history_sent":False,
            "derived_summary":True}

# Synthetic calendar dates, not a real exchange calendar.
calendar = [(date(2026,1,1)+timedelta(days=i)).isoformat() for i in range(60)]
full = [{"trade_date":d,"close":str(100+i)} for i,d in enumerate(calendar)]
gapped = [r for i,r in enumerate(full) if i not in set(range(10,20))]
a = summarize(full, calendar, "DEMO.US", "none")
b = summarize(gapped, calendar, "DEMO.US", "none")
assert a["observed_count"] == 60 and a["missing_count"] == 0
assert b["observed_count"] == 50 and b["missing_count"] == 10
assert len(b["evidence_slice"]) <= 6 and not b["full_history_sent"]
```

程序里没有调用任何行情服务；示例也不代表一种缺失修复方法。它刻意保留未知，不前向填充或把缺数视为零。若业务对坏行采取部分接收，还需把被排除行数和原因公开，不能让有效数量看起来像完整数量。

## 4. 把真实读取和本地解释分开

有授权时可以另接SDK日线调用。

```python
from quantdash import QuantDash
qd = QuantDash()
df = qd.klines.get("AAPL.US", period="1d", count=60,
                    adjust="none", to_dataframe=True)
records = df[["trade_date", "close"]].to_dict("records")
# The host supplies a verified expected-session list for the chosen interval.
print(len(records))
```

请求条数只是条件，实际市场日期、可访问范围和当前账户权限仍应检查。显式不复权能固定一个参数，却不自动解决公司行为或长期收益解释。要回答更复杂问题，工具必须额外计算明确指标，不能让模型从六条首尾切片猜中间波动。

## 5. 减少上下文，不意味着减少可追溯性

可以让完整记录留在存储，模型只看到固定统计及证据定位。用户追问某一段时，再由受限工具返回对应窗口，而不是让助手凭上一轮的概括补写。这类分工更容易区分实际计算和语言总结。

摘要本身也要有版本和口径记录，处理规则变了不能仍沿用旧解释。它不代表每条行情都已核实，更不保证推断正确。把“我只看到摘要”写入工具合同，有助于避免一个技术节省变成覆盖承诺。

## 6. FAQ

**Q：1. 压缩成几个数，模型会不会遗漏重要波动？**

**A：** 可能，所以只能让它回答那些统计真正支持的问题；想讨论回撤或阶段波动，应补相应的工具结果。

**Q：2. 把日期跨度写成十年能算覆盖十年吗？**

**A：** 不能。跨度不等于有效记录和应有会话都齐，实际覆盖需要单独核对。

**Q：3. 模型要求更多数据就直接全发吗？**

**A：** 不应自动扩大。先核授权、具体问题和所需窗口，再返回必要证据，避免又走回无界长输入。

## 7. 小结

先追问“材料是什么”，再判断解释有没有依据。一个明确承认压缩与缺口的摘要，比一段声称读完全部历史的流畅总结更可验证。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
