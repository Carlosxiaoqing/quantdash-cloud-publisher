# 跨市场价格收益如何折算人民币：本币、汇率与交叉项

**一句话回答：** 外币股票上涨不保证人民币记账也上涨；应把本币价格变化、汇率变化及交叉项一起核算，并保留各市场真实观测日期。

## 1. 先确定比较的到底是哪一种收益

AAPL.US以美元报价，00700.HK以港币报价，把两只股票的价格收益率直接平均，无法解释人民币资产账面的变化。即便都写成百分比，换算基准仍然不同；本币升值幅度较小而该币对人民币走弱时，人民币价格收益可以为负。

这里计算的是指定价格口径的简化收益，不代表包含所有分红、税费、交易成本和资金流水的总收益。若使用复权价格，仍需核实其定义，不能再不加区分地叠加现金分红，造成重复计入。

## 2. 同一请求窗口不等于相同观测日期

用明确起止毫秒时间、1d与backward批量获取两市场日线。SDK的DataFrame批量返回是按代码分组的字典，应逐个检查缺失、排序与实际日期，不能把返回值当成一张长表直接计算。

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

Key由QUANTDASH_API_KEY提供。上面的窗口用于说明参数和结果检查，实际权限与历史覆盖需要对应账户确认。时区、休市和窗口截断都会影响返回首尾；只有一条价格时还不足以计算区间变化。不同代码实际起点若不同，应分别披露或收窄到共同有效窗口。

## 3. 把汇率方向写进数据结构

汇率由读者独立提供，不是股票日线接口的产出。本文规定“每一单位原币兑换多少人民币”，即USD/CNY或HKD/CNY这种数值方向，而不是只靠字符串名称猜测。除起止汇率外，还应保存来源、观测日和获取时点，以免将另一日的汇率悄悄套入。

| 变量 | 含义 | 必要检查 |
| --- | --- | --- |
| P0、P1 | 同复权口径的起止价格 | 有限、正、实际日期有效 |
| F0、F1 | 每原币单位对应人民币 | 方向一致、日期与价格一致 |
| r_local | P1/P0−1 | 单只资产本币变化 |
| r_fx | F1/F0−1 | 货币相对人民币变化 |
| interaction | r_local×r_fx | 不能省略的乘积项 |
| r_cny | (1+r_local)(1+r_fx)−1 | 简化人民币价格收益 |

若汇率是倒数方向，应该先明确转换并登记，不能让计算函数自动猜。缺少汇率只能报告本币收益，不应把零汇率变化当默认值。

## 4. 两资产人工例子展示本币涨、人民币跌

以下数据全为人工输入：第一只价格100到105、汇率7.0到6.5；第二只200到204、汇率0.90到0.86。两只本币都上涨，而人民币换算值下降。两资产起始日期故意不同，输出不会隐藏这一点。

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

这个例子没有声称市场实际发生过这些变化。断言表达的是设计上的恒等关系与缺失规则；接入真实价格时，应将前一段输出的日期和同口径外汇数据逐一配对。外汇收盘与股票收盘往往并不同刻，即便日期相同也需解释估值时点差异。

## 5. 组合层面还需要初始权重与现金流

两只资产人民币收益不能随意相加。若研究固定初始持仓，可先用期初人民币市值求权重；中途调仓、入金、出金和费用则需要更完整的组合核算。缺一个资产的汇率时，不应把另一资产的完整收益当成整个组合结果。

报告建议并排列出symbol、原币、实际起止日、本币变化、汇率变化、交叉项、人民币变化与状态。将日期差异保留，比让所有列“看起来可比”更诚实。不同复权口径或不完整窗口应先标记，再决定是否可进入同一组合统计。

## 6. FAQ

**Q：1. 本币收益加汇率收益就够了吗？**

**A：** 精确的简单收益换算还包括两者乘积。变化较小时乘积可能小，但不能因此把近似写成恒等式。

**Q：2. 股票接口能直接提供本文需要的外汇吗？**

**A：** 本例核实的是股票日线客户端，不包含外汇来源证明。汇率应独立取得并保留方向、日期和来源。

**Q：3. 后复权日线算出来就是完整持仓总收益吗？**

**A：** 不能直接作此保证。复权定义、分红再投、税费和交易现金流需要另行核对，本文只演示指定价格序列的简化换算。

## 7. 小结

先核对价格日期和复权，再核对汇率方向及来源，最后用乘法恒等式分解。缺失与不同期观测应成为报告字段，而不是在平均值里消失。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=returns&utm_source=csdn)
