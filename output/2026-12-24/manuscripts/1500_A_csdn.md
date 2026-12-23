# 给AI压缩股票历史前，先生成可审计的覆盖摘要与证据切片

**一句话回答：** 先由宿主校验历史序列并输出覆盖、缺记和少量可回查切片，再让模型解读；压缩摘要必须声明不是完整原始序列。

## 1. 压缩前先确定究竟处理了哪段

把十年K线直接塞进对话，很容易遇到上下文截断。更隐蔽的情况是工具本来只取到较短一段，模型却沿用用户问题里的“十年”来描述覆盖。应先在工具端区分请求范围、实际返回范围和已计算范围，不把希望看到的历史写成已经看到的历史。

本文使用60个合成日期演示摘要合同，不承诺任何市场十年数据可用。真实可取区间需核当期授权和接口能力，不能从count参数或客户端方法存在推断。压缩本身是本地处理，也不是模型读取任意长序列的保证。

## 2. 定义覆盖摘要的输入和输出

| 字段 | 意义 | 来源 |
| --- | --- | --- |
| requested_first/last | 宿主要求的区间 | 业务合同 |
| expected_count | 期望交易会话数 | 外部核实日历 |
| observed_count | 本次有效唯一记录数 | 实际数据 |
| missing_dates | 期望中未出现日期 | 两者对比 |
| evidence_slice | 首尾少量记录 | 已校验输入 |
| derived_summary | 说明属于派生摘要 | 工具固定标记 |

只比较日历自然日会把周末当缺失，所以生产系统必须提供正确市场日历。示例日期刻意声明为合成，不套用于现实停市判断。重复日期先拒绝，不以“压缩”为名替数据冲突选择一个版本。

## 3. 60条与缺10条的完整例子

函数不会把少量证据切片冒充全历史，也不在缺数时补价格。排序、正有限值和日期唯一性先验收，随后只输出已声明的统计。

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

两份摘要的首尾可能相同，但中间覆盖明显不同；因此不能只给首尾日期和价格。示例把缺失清单保留，若实际清单很大可在工具外存完整清单并给定位，模型只拿数量与有限切片，不能悄悄省略后又写“无缺失”。断言未执行。

## 4. 真实接口接入仍检查实际结果

安装SDK并配置授权Key后，下面是独立查询示例。

```python
from quantdash import QuantDash
qd = QuantDash()
df = qd.klines.get("AAPL.US", period="1d", count=60,
                    adjust="none", to_dataframe=True)
records = df[["trade_date", "close"]].to_dict("records")
# The host supplies a verified expected-session list for the chosen interval.
print(len(records))
```

实际DataFrame的trade_date按市场时区生成，不等于服务器自然日。请求60根不保证恰好覆盖60个应有交易会话，目标截止日是否包含也需核实。本文不计算年化收益、最大回撤或复权总收益，因为这些指标还需更具体的缺数和口径政策。

## 5. 让模型知道它没看到什么

给模型的输入应写明派生摘要、计算规则版本、期望区间和观察区间，限制说明只引用已提供字段。不能因为有首尾价，就让模型总结中间每一次回撤；那需要额外工具计算并提供证据。

完整历史留在受控存储，保留请求参数、原始记录和处理版本，后续问题通过受限查询返回新的统计或切片。这样减少上下文负担的同时，也保留解释的可复核性。样本充分不代表历史质量全面合格，更不代表任何投资结论成立。

## 6. FAQ

**Q：1. 首尾日期都对，为什么还要缺记清单？**

**A：** 中间可能缺少关键交易会话，首尾相同也不说明完整性相同；需要期望日历才能定义缺记。

**Q：2. 摘要能替代后续所有计算吗？**

**A：** 不能。模型只能解读已计算字段，新问题应由工具重新计算或返回额外证据，不从切片猜全序列。

**Q：3. 示例的60条就是真实60个交易日吗？**

**A：** 不是。它是人工日历日期；真实场景要接入核实过的市场会话表。

## 7. 小结

工具侧压缩不是丢掉细节后假装完整，而是让已算、未算、已覆盖和缺失都有明确字段。先把范围说清，再让模型解释，才能避免长历史变成一句空泛的“全部看过”。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
