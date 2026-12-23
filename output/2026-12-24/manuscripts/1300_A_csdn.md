# 拆股前后持仓估值对账：不复权价格、事件比例与实际份数分开核验

**一句话回答：** 账户持仓估值要用同币种的不复权价格乘当时实际份数，拆股比例和生效日另取可信记录；只见价格折半不能自动报亏损。

## 1. 先区分图表连续性和账户份数

后复权曲线适合某些历史比较，却不等于过去每一天实际成交的名义价格。把它与券商当前登记的份数相乘，会把不同口径凑成一个看似精确的余额。本文只估算多头持仓的价格乘数量，不计算税费、现金流、分红、汇兑或真实账户总收益。

同一天应保存价格日期、市场时区、币种、价格口径和数量依据。行情日期和账户交割日期可能不同，不能靠文件写入时间把两者视作同时生效。下面的100、50、10、20均为人工构造，不能当成某只股票发生过的公司行为。

## 2. 建立三个互不替代的输入表

| 输入 | 必需信息 | 缺失时处理 |
| --- | --- | --- |
| 市场价格 | 完整代码、交易日期、不复权收盘、币种依据 | 不能估值 |
| 事件资料 | 已核实的新旧份数比例、生效日、资料出处 | 标待核实 |
| 账户登记 | 当时实际数量及记录时点 | 转人工对账 |

复权因子还可能综合分红等调整；因子发生变化不构成拆股比例证明。报价字段也不证明券商已入账。实际程序应保留公告版本和账户记录定位，示例只用verified布尔值表示外部已经核过的输入，不能由模型自行填true。

## 3. 完整离线核对函数

代码把未知事件、数量不符和可估算三种结果分开。相同symbol并不足够，还要同币种、同价格口径，且输入日期包住给定生效日。日期均须为已验证的ISO日期，事件前后不能跨过其他未对账交易。

```python
from decimal import Decimal, InvalidOperation

def number(value, positive=False):
    if isinstance(value, bool):
        raise ValueError("boolean is not a price or quantity")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("invalid number") from exc
    if not result.is_finite() or (positive and result <= 0):
        raise ValueError("nonfinite or nonpositive number")
    return result

def compare_position(before, after, event):
    if event.get("verified") is not True:
        return {"status": "needs_event_evidence", "change": None}
    fields = ("symbol", "currency", "price_basis")
    if any(before.get(k) != after.get(k) for k in fields):
        raise ValueError("incomparable valuation bases")
    if before.get("price_basis") != "none":
        raise ValueError("actual position needs unadjusted prices")
    if not before["date"] < event["effective_date"] <= after["date"]:
        raise ValueError("dates do not bracket the supplied event")
    ratio = number(event["new_per_old"], positive=True)
    old_qty = number(before["quantity"])
    new_qty = number(after["quantity"])
    if old_qty < 0 or new_qty < 0:
        raise ValueError("example supports long positions only")
    expected = old_qty * ratio
    if new_qty != expected:
        return {"status": "needs_account_reconciliation",
                "expected_quantity": str(expected), "change": None}
    old_value = number(before["price"], True) * old_qty
    new_value = number(after["price"], True) * new_qty
    return {"status": "estimated_only", "before": str(old_value),
            "after": str(new_value), "change": str(new_value-old_value),
            "currency": before["currency"]}

# All symbols, dates, prices and evidence below are synthetic fixtures.
before = dict(symbol="DEMO.US", date="2026-01-05", currency="USD",
              price_basis="none", price="100", quantity="10")
after = dict(symbol="DEMO.US", date="2026-01-06", currency="USD",
             price_basis="none", price="50", quantity="20")
event = dict(verified=True, effective_date="2026-01-06", new_per_old="2")
assert compare_position(before, after, event)["change"] == "0"
assert compare_position(before, after, {"verified": False})["change"] is None
assert compare_position(before, {**after, "quantity": "10"}, event)["status"] == "needs_account_reconciliation"
```

人工例子若无现金流且比例为2，两个估值都为1000美元；这只是对账算术。数量仍为10时不会输出-50%的结论，而是要求检查账户登记。小数拆股、零碎股现金处理、增减仓都超出该简化函数，应增加独立现金和交易流水，不能修改比例让结果强行相等。

## 4. 行情读取与估值层的连接

安装quantdash并在运行环境配置QUANTDASH_API_KEY后，可单独执行以下查询；本篇未发起该网络调用。

```python
from quantdash import QuantDash
# Requires an authorized account; this is a separate network example.
qd = QuantDash()
prices = qd.klines.get("AAPL.US", period="1d", count=30,
                       adjust="none", to_dataframe=True)
print(prices[["symbol", "trade_date", "timestamp", "close"]])
```

这里明确period和adjust，避免依赖默认口径。trade_date是SDK按标的市场时区生成的日期标签，不代表账户交割时间。示例只读取30根，不承诺覆盖事件窗口；返回不足、标的缺失或权限失败必须先报告，不能用前复权数据顶替。币种和拆股资料仍由外部合同提供。

## 5. 上线前验收和差额解释

至少验证无事件证据、非有限价格、负数量、日期不包住事件及数量未调整等分支。真实对账再加入原始查询条件、账户记录版本和事件出处。差额只表示所选价格和登记数量的估算差，不能命名为已实现亏损。

若存在交易流水，先把份数变化拆成公司行为与主动交易；若有多币种现金，用已声明时点的外汇资料另作换算。任何一项缺证都保留原因，不把未知写成零。这套流程不代表QuantDash提供持仓账本、拆股公告或券商交割服务。

## 6. FAQ

**Q：1. 只有复权因子，能否先推拆股比例？**

**A：** 不能。它不包含足以区分拆股、分红等行为的完整账户事件合同，应补核公告。

**Q：2. 两边市值刚好相等能证明登记没问题吗？**

**A：** 不能。输入可能同时错配，且代码没有核对现金、交易流水和交割状态。相等只是所给假设下的算术结果。

**Q：3. 为什么不用最新价格重算过去余额？**

**A：** 历史估值要求当时价格与当时份数；用今天价格回答过去余额，会改变待核问题。

## 7. 小结

先把价格、公司行为和账户数量分别留证，再比较同币种估值。无法核对比例或实际份数时输出待确认，远比把图表变化直接当账户损益可靠。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
