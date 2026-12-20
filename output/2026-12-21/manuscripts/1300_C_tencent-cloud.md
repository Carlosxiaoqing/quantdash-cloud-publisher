# 备份ETF价格时，怎样把分红现金与再投资份额留在独立账本？

**一句话回答：** ETF行情负责价格，个人账本负责分红到账与再投资份额；两者可以对齐展示，却不能由一条调整价格自动推导个人收益。

## 1. 换行情接口不会补齐个人现金流

备份ETF研究数据时，如果只留一列调整后收盘价，很容易把基金价格变化、自己的分红到账与再投份额混为一件事。对价格研究而言，调整序列可能有明确用途；对个人账户而言，还要知道是否选择再投、何时成交、多少份额及发生了哪些费用。

这些账户事实不属于一根OHLCV记录。迁移行情层时应先保留自己的原始账本，不能因为新接口返回一段更完整的价格，就认定以前缺少的现金流也已恢复。

## 2. 三种输入分别保存身份

本例使用同一人工币种，日末先应用当天已确认的账本事件，再用市场价格估值。真实系统若事件存在更细时间顺序，应保存时间戳及成交依据，不能只凭日期猜执行次序。

| 输入 | 本例用途 | 不代表 |
| --- | --- | --- |
| 不复权价格 | 市场价格参考 | 个人成交价 |
| 分红到账现金 | 账户现金增加 | 官方基金分红数据库 |
| 再投成交与份额 | 现金减少、份额增加 | API自动执行再投资 |

股票拆分等公司行动也是独立的份额/事件合同，不能用它替代ETF个人现金分红。本例没有外部入金和出金，若存在，需要另作现金流调整，不能继续直接用终值比初值。

## 3. 一笔分红与一笔再投的人工演示

四天价格与两笔事件都是合成数据。D1价格指数下降，但现金到账使账户指数上升；D2再投将现金转成份额。代码保留两条曲线，不让它们共享一个含糊的收益名称。

```python
from decimal import Decimal as D
import pandas as pd
import matplotlib.pyplot as plt
# 人工ETF价格与个人账本；同一假设币种，不含费用和税。
prices=[("D0","10"),("D1","9.9"),("D2","10"),("D3","10.2")]
events=[{"day":"D1","kind":"dividend","cash":"20"},
        {"day":"D2","kind":"reinvest","cash":"20","price":"10"}]
if len({x[0] for x in prices})!=len(prices):raise ValueError("duplicate_price_key")
if not {e["day"] for e in events}.issubset({x[0] for x in prices}):raise ValueError("unmatched_event_day")
shares,cash=D("100"),D("0")
rows=[]
for day,value in prices:
    price=D(value)
    if not price.is_finite() or price<=0:raise ValueError("invalid_price")
    for event in [e for e in events if e["day"]==day]:
        amount=D(event["cash"])
        if not amount.is_finite() or amount<=0:raise ValueError("invalid_event_cash")
        if event["kind"]=="dividend":cash+=amount
        elif event["kind"]=="reinvest":
            execution=D(event["price"])
            if not execution.is_finite() or execution<=0 or cash<amount:raise ValueError("invalid_reinvestment")
            cash-=amount;shares+=amount/execution
        else:raise ValueError("unknown_event")
    rows.append({"day":day,"price":price,"shares":shares,"cash":cash,"nav":shares*price+cash})
initial=rows[0]["nav"];first=rows[0]["price"]
for r in rows:r.update(price_index=r["price"]/first*100,account_index=r["nav"]/initial*100)
assert rows[1]["cash"]==D("20") and rows[2]["shares"]==D("102")
assert rows[1]["price_index"]==D("99") and rows[1]["account_index"]==D("101")
view=pd.DataFrame([{k:float(v) if isinstance(v,D) else v for k,v in r.items()} for r in rows])
view.plot(x="day",y=["price_index","account_index"]);plt.ylabel("synthetic index, start=100")
plt.show()
```

## 4. SDK只接入市场价格这一侧

0.1.0客户端允许显式日线与adjust参数。示例ETF代码只是请求身份，不证明当前账户、日期或全部ETF都已覆盖。Key由QUANTDASH_API_KEY读取，下面未联网运行。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    market=qd.klines.get("510300.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if market.empty or market["trade_date"].duplicated().any():raise ValueError("market_window_invalid")
print(market[["symbol","trade_date","close"]].tail())
# 只取市场参考价；个人分红到账、成交和新增份额从自己的授权账本读取。
```

应记录实际返回日期、价格口径和来源版本，再同个人账本按明确日期对齐。缺bar时保留未估值状态，不把上一根价格无条件当今天的成交价；更不能将DataFrame里的close直接填入个人再投的execution列。

## 5. 两条结果线各自能说明什么

价格指数衡量示例价格相对起点的变化；账户指数使用已给定的份额和现金，且假设无外部资金、费用及税。它不是对真实ETF投资回报的承诺，更不替代个人对账。图形只是展示，不是字段正确性的证明。

本文仅支持本地账本分层，不提供分红到账、净值或券商账户接口。真实分红权利、支付日、再投成交与拆分记录都需独立授权来源；不能通过复权方向名字相同来推定两家服务处理这些事件的方式一致。

## 6. FAQ

**Q：1. 调整价已经考虑分红，还要保存现金吗？**

**A：** 价格调整定义与自己的实际到账不同，个人账本仍应独立保存，避免重复或遗漏。

**Q：2. 多出的份额能从close反推吗？**

**A：** 不能，需要自己的实际再投成交与份额记录；行情价格只作估值参考。

**Q：3. 有外部入金也能直接比较这条账户指数吗？**

**A：** 不可以，本例只适用无外部现金流的人工条件，应另选明示的现金流调整方法。

## 7. 小结

价格归价格，现金与份额归账本。把两条来源合并展示而不混写事实，ETF数据迁移才不会把缺失的账户记录伪装成已经补齐。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
