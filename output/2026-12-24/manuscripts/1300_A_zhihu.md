# 拆股后价格减半，账户就亏了一半吗？先把价格口径和份数放回同一时点

**一句话回答：** 不能只看价格的变化率；同样重要的是那一天登记了多少份，以及图上的价格有没有复权。事件和份数不清楚时，应暂停损益结论。

## 1. 这道算术题隐藏了两个时间问题

假设某个合成标的每份100美元、持有10份；下一观察日每份50美元、登记20份，价格乘数量都为1000。但这不能用来证明真实市场发生了拆股，更不能证明券商已完成处理。它只说明：拿一个价格变化率代替账户价值变化，会漏掉数量维度。

另一个常见混淆是把当前股本、当前持仓数量拿去配历史复权曲线。曲线为了连续而调整过，账户记录却按实际份数记账，两边的对象已经不同。复盘之前先问清楚，是解释市场价格、历史研究收益，还是核账户某天余额。

## 2. 哪些信息可以从行情取得，哪些需要自己保留

QuantDash日线查询可显式指定不复权，并返回价格和时间字段；真实可用范围仍由账户权限决定。拆股比例、公告生效规则、券商份数和现金替代处理不能从一个收盘价推出来。

| 要回答的问题 | 需要的依据 | 不能替代它的东西 |
| --- | --- | --- |
| 当天市场名义价格 | 不复权行情 | 连续化复权曲线 |
| 一份变几份 | 已核实事件资料 | 复权因子变化 |
| 我登记了几份 | 账户当时记录 | 公司总股本 |
| 实际盈亏多少 | 现金流、交易、税费等账目 | 两个时点价格差 |

## 3. 把“待确认”写进程序返回值

以下离线例子不用网络，也不需要真实Key。它要求调用者先提供外部确认过的事件，不让函数凭价格跳变自动填一个拆股比例。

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

请注意verified不是安全证明，只是演示输入合同。实际系统必须把它替换成可以追溯的人工审核或可靠来源校验，记录谁核对了哪份资料。断言仅用于展示预期分支，本文没有执行这些断言，也没有据此验证任何股票账户。

## 4. 用日线时，把不复权写在调用里

下面是独立的真实接口接入示例，需要安装SDK并配置环境变量；它不会返回个人持仓。

```python
from quantdash import QuantDash
# Requires an authorized account; this is a separate network example.
qd = QuantDash()
prices = qd.klines.get("AAPL.US", period="1d", count=30,
                       adjust="none", to_dataframe=True)
print(prices[["symbol", "trade_date", "timestamp", "close"]])
```

不要因为有30根数据，就认定事件前后日期已经覆盖。先核实际trade_date，缺少目标日期不能悄悄移到另一天。也不要将美元和港币的两个估值直接相减；币种必须有外部依据，若要统一计价还需明确外汇日期。

## 5. 什么情况下应该停止解释

数量对不上时可能是登记延后、期间交易、零碎股结算或资料读取错误，当前代码无法判别。它返回待对账，而不是选一个听起来合理的原因。类似地，价格来源不足、日期错位、其他公司行为混在窗口里，都应回到资料层排查。

这类估算不代表持仓收益率，也不支持自动修改账户记录。一个能承认“不知道当时份数”的工具，比生成一段肯定的亏损分析更有用。保留未知不会丢失后续核对机会，强填比例却会把错误结论带进整份复盘。

## 6. FAQ

**Q：1. 我看到价格刚好减半，为什么仍不能写拆股？**

**A：** 相同比例只是观察，不是事件资料。还需要核对公告、生效范围和标的身份。

**Q：2. 份数已经翻倍，还要看币种吗？**

**A：** 要。跨市场持仓或显示币种转换会改变估值口径，代码要求同币种才能相减。

**Q：3. 这能自动算出券商最终盈亏吗？**

**A：** 不能。演示没有现金、税费、主动交易或券商入账数据，只核给定价格与份数的估算关系。

## 7. 小结

拆股讨论中的关键不是挑一条更平滑的曲线，而是让价格日期、调整口径和实际份数对应。缺少其中一项，就把问题留在待核清单，别急着把价格跌幅叫作账户亏损。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
