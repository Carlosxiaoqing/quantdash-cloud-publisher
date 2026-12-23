# 两个股票数据源价格不同：先核可比条件，再让AI描述差异

**一句话回答：** 先核同一标的、日期、周期、复权和计价单位，再报告可复现的数值差；差异本身不能证明哪一方造假或更可靠。

## 1. 先回答比较的是否是同一个量

同一个代码在两个页面上显示不同数值，可能涉及时间标签、复权基准、货币、报价单位或修订版本。尚未核对这些条件，就让AI解释“谁错了”，会把一个数据对齐问题改写成供应商评价。

本文只展示本地对比合同。两份价格均为人工夹具，不涉及真实厂商质量结论。对比对象的证券身份也要先确认；跨数据源代码格式转换不能仅靠名称相似，同名公司或更名记录可能需要独立映射证据。

## 2. 将可比性变成可检查字段

| 前提 | 示例要求 | 不足时状态 |
| --- | --- | --- |
| 标的身份 | 共同、已核实的完整标识 | 不可比较 |
| 日期和周期 | 同市场日期、同1d口径 | 条件不一致 |
| 复权 | 两侧同为none或已核实同口径 | 不能直接相减 |
| 币种与单位 | 价格按同一货币/份数计量 | 补资料 |
| 资料时点 | 保留各来源和版本 | 原因未知 |

即使两侧都写“前复权”，基准或修订时点也可能不同。下面为了简化只比较已经核过的输入，basis_verified应对应实际证据记录，不是让模型自行判断“应该一样”。

## 3. 先拒绝不可比，再计算差值

完整离线示例分别覆盖复权不一致、单位缺失和对齐后的数值差。输出永远没有自动的厂商诚信结论。

```python
from decimal import Decimal, InvalidOperation

def compare(a, b):
    required = ["canonical_symbol", "period", "adjust", "trade_date", "currency", "price_unit"]
    missing = [k for k in required if not a.get(k) or not b.get(k)]
    if missing:
        return {"status": "incomparable", "missing": missing, "cause": None}
    mismatch = [k for k in required if a[k] != b[k]]
    if mismatch:
        return {"status": "incomparable", "mismatch": mismatch, "cause": None}
    if a.get("basis_verified") is not True or b.get("basis_verified") is not True:
        return {"status": "unverified_basis", "cause": None}
    try:
        if isinstance(a["close"], bool) or isinstance(b["close"], bool):
            raise ValueError("boolean close")
        x, y = Decimal(str(a["close"])), Decimal(str(b["close"]))
        if not x.is_finite() or not y.is_finite() or min(x,y) <= 0:
            raise ValueError("invalid close")
    except (KeyError, InvalidOperation, ValueError):
        return {"status": "invalid_value", "cause": None}
    return {"status": "observed_difference", "source_a": a["source"],
            "source_b": b["source"], "a_close": str(x), "b_close": str(y),
            "b_minus_a": str(y-x), "cause": None, "vendor_verdict": None}

base = dict(canonical_symbol="DEMO.US", period="1d", adjust="none",
            trade_date="2026-01-05", currency="USD", price_unit="USD_per_share",
            basis_verified=True, close="100", source="synthetic_A")
other = {**base, "source":"synthetic_B", "close":"101"}
assert compare(base, {**other, "adjust":"forward"})["status"] == "incomparable"
assert compare(base, {**other, "price_unit":None})["status"] == "incomparable"
result = compare(base, other)
assert result["b_minus_a"] == "1" and result["vendor_verdict"] is None
```

100和101的差为1，只说明所给同口径夹具存在差异。它不说明哪个更接近交易所数据，也不能推断是实时性、误差还是修订。实际需要把差异样本交给可核实的对照资料，保留核查过程后才有资格讨论原因。

## 4. SDK读取要显式保留查询口径

真实授权环境中，可用以下日线读取方式保留实际交易日期。

```python
from quantdash import QuantDash
qd = QuantDash()
df = qd.klines.get("AAPL.US", period="1d", count=10,
                    adjust="none", to_dataframe=True)
print(df[["symbol", "trade_date", "timestamp", "close"]])
# Currency and units require a separately verified comparison contract.
```

不要只保存close列再把period、adjust和请求时段丢掉；这些元数据通常需要包装层随结果写入。SDK字段名本身不能证明所有市场单位，当前价格文档和对照来源的单位仍需核实。本文未执行联网请求，不把接口存在等同两侧比较已完成。

## 5. AI负责解释记录，而非替证据作裁决

给模型的结构化材料应包含可比/不可比状态、原条件、差额以及cause=null。生成说明时要求引用这些字段，不能自动改成“某源不可信”。数值展示由宿主直接渲染；自由文本如果越出证据范围，应退回修订。

要形成稳定性或准确性评价，需要更长样本、统一时钟、独立基准、修订政策与统计方法。一处价差不代表长期可靠性。也不应借对比数据源给出个股交易建议；这里解决的是数据合同和说明边界。

## 6. FAQ

**Q：1. 单位都写价格，还需要核什么？**

**A：** 要核按每股、每手还是其他计价单位，及具体币种和数值缩放；中文标签相同不保证量纲一致。

**Q：2. 差为0能证明两家完全一致吗？**

**A：** 只能说明这一个对齐观察在所用精度下相等，不证明其他日期、字段和修订版本一致。

**Q：3. AI列几个可能原因是否可以？**

**A：** 可以明确列作待核假设，但不能写成已确认因果，更不能据此评价供应商诚信。

## 7. 小结

比较之前先建立可比性，比较之后仍保留原因未知。让每个差值带上条件和出处，能把AI的说明留在证据范围内。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
