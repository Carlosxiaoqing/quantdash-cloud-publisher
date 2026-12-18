# 美股港股都上涨，为什么人民币账面仍可能下降？

**一句话回答：** 账户里“股票明明涨了，人民币怎么还亏”可能来自汇率；但解释之前，要先确认价格与汇率真的覆盖同一段时间。

## 1. 百分比相同，也未必是同一种账本

美元股票上涨5%与港币股票上涨2%，描述的是各自报价货币的价格变化。人民币投资者的价值还受货币折算影响。把两个数字简单平均，只回答了一个未必符合真实权重的本币问题，没有回答人民币账面问题。

本文仅适用于明确日期与价格口径下的简化折算，不是完整账户核算。本文不报告任何真实标的收益。AAPL.US与00700.HK只是展示多市场请求方式的代码，后面的价格和汇率都由人工设置。价格口径包括复权选择，但复权收益并不自动等同含分红再投、税费与交易费用的完整收益。

## 2. 第一张检查表应当是日期表

先获取同一明确请求窗口，再输出各代码实际返回的首尾日期。如果香港某日休市而美国开市，两个窗口可能并不完全重合。API参数一样，不能证明两组观测天生可比；任意前值填充又会制造并不存在的新价格。

```python
from datetime import datetime, timezone
from quantdash import QuantDash
start_ms = int(datetime(2024,1,2,tzinfo=timezone.utc).timestamp()*1000)
end_ms = int(datetime(2024,1,6,tzinfo=timezone.utc).timestamp()*1000)
with QuantDash() as qd:
    frames = qd.klines.batch(["AAPL.US", "00700.HK"], period="1d",
        start_time=start_ms, end_time=end_ms, count=100,
        adjust="backward", to_dataframe=True)
for symbol in ["AAPL.US", "00700.HK"]:
    frame = frames.get(symbol)
    if frame is None or frame.empty:
        print(symbol, "missing")
        continue
    frame = frame.sort_values("timestamp")
    if frame["trade_date"].duplicated().any():
        raise ValueError("交易日重复")
    print(symbol, frame[["trade_date", "close"]].iloc[[0,-1]].to_dict("records"))
# 实际首尾日期输出后，另取对应日期、同方向的外部汇率；不要按请求边界伪造观测。
```

QuantDash批量DataFrame在此版本按symbol放在字典里。拿不到某代码要单独标缺，不把剩余代码当作全量。实际首尾确认后才能匹配外部汇率；若目标是严格同期，应重新限制到共同有效观测，而不是改写日期标签。

## 3. 汇率不是一个可以省略的注释

这里的F表示每单位原币能兑换的人民币数。比如美元兑人民币数值由7变成6.5，意味着美元相对人民币走弱。若输入的是相反方向，必须先显式转换；“USD/CNY”这样的记法本身不足以防止不同系统的命名差异。

| 需要交代的内容 | 为什么影响结论 |
| --- | --- |
| 汇率方向与来源 | 反向输入会把升贬值解释颠倒 |
| 起止观测日与时点 | 非同日或非同时估值引入额外差异 |
| 本币价格口径 | 不复权与后复权不能混算 |
| 交叉项 | 简单收益换算存在乘积 |
| 缺项状态 | 没有外汇资料不能装作汇率不变 |

精确关系为1+r_cny=(1+r_local)×(1+r_fx)，因此r_cny包含本币项、外汇项和交叉项。本文的股票接口不提供外汇，外部资料必须独立核验。

## 4. 用虚构数字看清方向，而非推测行情

下面两只资产都在本币上涨，但原币对人民币下跌得更多，折算后出现负收益。函数还拒绝方向错误与日期不匹配，缺外汇时仅输出local_only。两资产人工起始日不同也会原样保留。

```python
from math import isfinite

def positive(x):
    x = float(x)
    if not isfinite(x) or x <= 0:
        raise ValueError("价格和汇率必须为有限正数")
    return x

def attribution(symbol, currency, start, end, fx=None):
    # start/end: 实际观测日与同口径价格，汇率为每单位原币可兑换人民币。
    if start["date"] >= end["date"]:
        raise ValueError("起止日期无效")
    local = positive(end["close"])/positive(start["close"])-1
    out = {"symbol": symbol, "currency": currency,
           "start_date": start["date"], "end_date": end["date"],
           "local_return": local, "cny_return": None, "status": "local_only"}
    if fx is None:
        return out
    if fx["base"] != currency or fx["quote"] != "CNY":
        raise ValueError("汇率方向必须为原币兑CNY")
    if (fx["start_date"], fx["end_date"]) != (start["date"], end["date"]):
        raise ValueError("汇率与价格观测日期不匹配")
    change = positive(fx["end"])/positive(fx["start"])-1
    out.update(fx_return=change, interaction=local*change,
               cny_return=(1+local)*(1+change)-1, status="converted",
               fx_source=fx["source"], fx_asof=fx["asof"])
    return out

# 全部为人工数字，日期差异也刻意保留，并非实际行情与汇率。
assets = [
    ("AAPL.US", "USD", {"date":"2024-01-02","close":100},
     {"date":"2024-01-05","close":105},
     {"base":"USD","quote":"CNY","start":7.0,"end":6.5,
      "start_date":"2024-01-02","end_date":"2024-01-05",
      "source":"synthetic","asof":"synthetic"}),
    ("00700.HK", "HKD", {"date":"2024-01-03","close":200},
     {"date":"2024-01-05","close":204},
     {"base":"HKD","quote":"CNY","start":0.90,"end":0.86,
      "start_date":"2024-01-03","end_date":"2024-01-05",
      "source":"synthetic","asof":"synthetic"})]
for args in assets:
    result = attribution(*args)
    assert result["local_return"] > 0 and result["cny_return"] < 0
    assert abs(result["cny_return"]-(result["local_return"]+
        result["fx_return"]+result["interaction"])) < 1e-12
    print(result)
assert attribution(*assets[0][:4])["cny_return"] is None
```

这些断言说明准备检查的计算关系，不是市场回测成绩。现实中外汇估值时点与股票收盘时点不同，日期相同仍需描述选择理由。若两只资产的观测区间不同，最好先分别说明，再判断能否纳入统一统计。

## 5. 从单只资产到组合，还差多少信息

固定持仓组合可以按期初人民币市值加权，但若中途调仓或发生资金流，简单加权就不够。费用、分红现金和税务也不能从一列复权收盘价中自动获得。研究报告应清楚说明自己是价格对照，还是完整账户核算。

保留每只资产的原币、价格日、汇率日、来源、计算口径和缺失状态，能让读者判断差异从哪里来。仅展示一个人民币收益数字，容易把日期错位和外汇假设一并藏起来。

## 6. FAQ

**Q：1. 外币股票上涨，人民币收益一定更低吗？**

**A：** 不一定，要看汇率方向与幅度。原币对人民币升值时可能放大，贬值时可能抵消甚至反转本币上涨。

**Q：2. 没有起点汇率，能先假定不变吗？**

**A：** 可以另外展示明确标记的假设场景，但不能称作实际人民币收益。正式观测应保留缺项，只报本币。

**Q：3. 两市场请求范围相同，为什么还输出两套日期？**

**A：** 休市、权限和实际返回数量可能不同。真实日期正是判断是否同期的必要依据，不能用参数替代结果检查。

## 7. 小结

本币涨跌、外汇折算与组合记账各有职责。先把日期和方向对齐，再解释乘积关系，才能避免把货币变化误说成选股效果。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=returns&utm_source=zhihu)
