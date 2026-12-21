# 净值突然少了一块，可能只是缺了一只股票的价格

**一句话回答：** 一项持仓缺价时，整户价值不是剩余资产的简单求和；未知部分应留空，而不是自动当零。

## 1. 看见一条向下的线，先别解释涨跌

假设账本有三只股票，价格表当天只有两只。程序把空值跳过后，仍然能给出一个漂亮的数字。它看上去像估值，实际只算了部分资产。若昨天三只都有价格，今天两只，曲线就可能产生一次并不存在的损失。

最需要做的不是给图加说明，而是阻止错误数字进入“完整净值”字段。可以保留已知市值作为工作进度，但要同时告诉人缺了谁。这样补到价格以后，恢复的是估值覆盖，而不会被解释成突然盈利。

## 2. 哪些东西来自接口，哪些来自自己

市场日线可以通过QuantDash的klines.batch读取；股数、现金和持仓变化来自自己的账本。数据源提供价格并不等于替你维护账户。示例使用明确不复权口径，同一估值日逐只查找。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = qd.klines.batch(["600000.SH", "000001.SZ", "600519.SH"],
    period="1d", count=5, end_time=1797638400000,
    adjust="none", to_dataframe=True, max_workers=1)
for symbol, frame in frames.items():
    print(symbol, frame[["trade_date", "close"]].tail())
# 对目标日期做精确选择，不用每只股票各自最后一行冒充同日价格。
```

这段调用只是取价框架，并没有实际请求结果。若某只最后一条是更早日期，不能因为代码用了tail(1)就让它穿上今日价格的标签。观察日、证券代码和价格口径共同决定一条价格能否进入估值。

## 3. 我会给报表保留三种信息

第一种是已覆盖市值，回答目前能算出的部分有多少；第二种是完整权益，回答资产是否全部可估值；第三种是缺价清单，回答下一步查哪里。完整权益为空不意味着程序崩了，它可以是一个正确、有用的结果。

|输入状态|完整权益|解释|
|---|---|---|
|每个持仓有同日有效价|可计算|仍需账本口径正确|
|有持仓无价格|空|有未知资产|
|价格为非法值|空|先处理数据问题|
|没有目标日但有旧价|本例仍为空|未启用陈旧估值政策|

缺失数量与市值占比也不同：三只中缺一只，不等于只缺三分之一资产价值。未知市值不应拿来推一个精确的覆盖百分比。

## 4. 完整的离线例子把未知保留下来

```python
from decimal import Decimal

def value(holdings, prices, day, cash):
    covered, missing, detail = Decimal("0"), [], []
    for symbol, quantity in holdings.items():
        row = prices.get((symbol, day))
        p = None if row is None or row.get("close") is None else Decimal(str(row["close"]))
        if p is None or not p.is_finite() or p <= 0:
            missing.append(symbol)
            detail.append({"symbol": symbol, "market_value": None})
            continue
        amount = Decimal(str(quantity))*p
        covered += amount
        detail.append({"symbol": symbol, "market_value": str(amount)})
    return {"day": day, "covered_market_value": str(covered),
            "complete_equity": str(covered+Decimal(str(cash))) if not missing else None,
            "status": "complete" if not missing else "missing_price",
            "missing": sorted(missing), "detail": detail}

# 合成账本：只演示正股数、同币种、无交易的一日估值。
holdings = {"600000.SH": 100, "000001.SZ": 200, "600519.SH": 10}
prices = {(s,"2026-12-18"): {"close":p} for s,p in
          [("600000.SH",10), ("000001.SZ",20)]}
r = value(holdings, prices, "2026-12-18", cash=500)
assert r["covered_market_value"] == "5000"
assert r["complete_equity"] is None and r["missing"] == ["600519.SH"]
prices[("600519.SH", "2026-12-18")] = {"close":100}
assert value(holdings, prices, "2026-12-18",500)["complete_equity"] == "6500"
print(r)
```

代码中三只持仓只是演示账本，一项没有同日价格时，detail仍保留该项，complete_equity为None。补入第三项合成价后才允许得到完整数字。它没有联网、没有读取真实持仓，也不声称任何账户在该日期值多少。

## 5. 多一天数据不只是多做一次乘法

把这个函数放进多日循环以前，需先确定每天的股数、现金流和公司行动处理方式。今天持仓不能直接当成过去一直持有，复权价也不能自动解决账户账本。本文范围只有同币种、正股数和无交易的一日演示。

空洞应该在图上可见。若为了连续性前填昨日价格，必须明示暂估、来源日期和允许陈旧范围；否则覆盖修复和市场涨跌会混淆。未知不支持推断停牌、退市或资产无价值，完整估值也不支持推断未来收益。

## 6. FAQ

**Q：1. 报表空一格会不会显得失败？**

**A：** 这是明确表达数据不足。一个有缺失清单的空值，比把部分资产当全部的数字更可靠。

**Q：2. 补上价格后历史报告能直接覆盖吗？**

**A：** 应保存观察版本和修订说明，避免读者把数据补全当成市场变化。

**Q：3. 为什么不直接算收益率？**

**A：** 收益还需相邻完整估值、持仓变化、现金流及费用，缺少这些条件时给收益数会扩大误解。

## 7. 小结

先判断有没有资格计算完整价值，再做求和。让缺价在数据结构和图上都可见，纸面净值才不会被覆盖变化扭曲。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
