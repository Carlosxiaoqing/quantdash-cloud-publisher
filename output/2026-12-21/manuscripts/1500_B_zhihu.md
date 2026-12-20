# 旧股票函数已经能运行，为什么还要让它对某些字段报不支持？

**一句话回答：** 让旧代码继续运行不应以编造输入为代价；只支持确认过的字段，能避免一个默认值把研究前提悄悄改掉。

## 1. 看似顺利的迁移可能只是把缺口填平了

旧函数下游若只看列是否存在，兼容层填一个0就能让计算继续。但缺少盘后量、昨收定义或单位信息并没有因此解决，只是错误从显式报错变成了错误结果。

从Tushare流程迁移时，应先知道旧应用实际要求什么。这里采用一份明确的最小价格合同，不把它宣传成当下daily全部字段的等价实现，也不依赖同名来判断支持范围。

## 2. 名称与意义之间还有一次核查

K线模型中的可选prev_close，不能因为名字像就换成旧pre_close。0.1.0日线DataFrame还不复制这个可选数组；数据形态不同，能看到的字段也不同。

| 想继续做什么 | 应怎样回应 |
| --- | --- |
| 使用已核实的OHLC | 给出经过检查的价格副本 |
| 要求未经核对的昨收或涨跌幅 | 说明不支持的语义 |
| 消费量额 | 先明确单位，不靠猜比例 |
| 消费盘后成交量 | 保留缺项，不借普通volume冒充 |

一列目前被拒绝，只说明这次合同没有证据，不等于产品永远没有相关能力。后续扩大范围要有独立的资料和验收版本，而不是静默放宽。

## 3. 同一张人工表怎样保护两类旧程序

以下样本包含价格，还故意加了prev_close。只用OHLC的程序获得结果；要求额外列的程序收到明确错误。这样“多看见一个键”也不会让适配器自动承诺更多语义。

```python
import pandas as pd
import numpy as np
SUPPORTED={"symbol","trade_date","open","high","low","close"}
class UnsupportedFields(ValueError):pass
def legacy_view(frame,requested,period,adjust):
    if period!="1d" or adjust!="none":raise ValueError("price_basis_not_approved")
    missing_contract=set(requested)-SUPPORTED
    if missing_contract:raise UnsupportedFields("unsupported:"+",".join(sorted(missing_contract)))
    if not set(requested).issubset(frame.columns):raise ValueError("source_field_missing")
    if frame.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_source_key")
    prices=frame[["open","high","low","close"]].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or (prices<=0).any():raise ValueError("invalid_ohlc")
    if (frame["high"]<frame[["open","close","low"]].max(axis=1)).any():raise ValueError("invalid_high")
    if (frame["low"]>frame[["open","close","high"]].min(axis=1)).any():raise ValueError("invalid_low")
    return {"frame":frame[list(requested)].copy(),
            "contract":{"period":period,"adjust":adjust,"source":"synthetic_or_reviewed_quantdash",
                        "unsupported":["pre_close","pct_chg","vol","amount","after_hours_volume"]}}
fixture=pd.DataFrame([{"symbol":"SYN_A","trade_date":"2024-01-02","open":10.,"high":12.,"low":9.,"close":11.,"prev_close":10.}])
price_fields=["symbol","trade_date","open","high","low","close"]
price_user=legacy_view(fixture,price_fields,"1d","none")
assert price_user["frame"]["close"].iloc[0]==11
for field in ["pre_close","pct_chg","vol","amount","after_hours_volume"]:
    try:legacy_view(fixture,price_fields+[field],"1d","none");raise AssertionError("缺证字段本应拒绝")
    except UnsupportedFields as exc:assert field in str(exc)
print(price_user["frame"]);print(price_user["contract"])
```

## 4. 真实读取之后仍走最小视图

SDK只做明确的日线不复权请求，再把数据交给同一个范围检查。没有联网执行这段代码，Key由环境读取；返回多少行与当前账户是否可用应据实记录。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty:raise ValueError("empty_source")
view=legacy_view(bars,["symbol","trade_date","open","high","low","close"],"1d","none")
print(view["frame"].tail())
# 旧函数需要的其他列必须另有语义、单位与来源证据，不能填0伪装兼容。
```

身份、日期格式、排序和口径都需要相同的明示规则。把旧脚本里的函数名保持不变，并不能让不同价格定义自然等价；遇到未确认字段，应让调用方看到缺口。

## 5. 报错应帮助决定下一步，而不是遮住问题

有边界的错误可以告诉维护者：这条价格路径已可用，但另一个因子或盘后需求仍应留在原管道，或等新证据后另做适配。反之，一个填零后的完整表会使维护者误判迁移范围。

本文不支持全字段兼容承诺，也不把静态字段检查当作实测。没有核实的量额单位、覆盖与修订仍是待完成项。分阶段迁移能够交付真实可用的部分，同时让尚未解决的部分保持可见。

## 6. FAQ

**Q：1. 显式报不支持会不会太保守？**

**A：** 它准确表达当前证据边界，比提供一个可运行但含义不明的列更可追踪。

**Q：2. 为什么不给缺少的百分比自己算一个？**

**A：** 自算值可以另命名并注明公式，但不能未经定义核对就冒充旧接口同名字段。

**Q：3. 以后能逐步加入更多列吗？**

**A：** 可以，先补齐语义、单位和来源证据，再形成新的有验收的合同版本。

## 7. 小结

把可支持的部分做实，把缺证部分说清。迁移成功应由真实合同定义，而不是由是否还能跑完一段旧程序定义。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
