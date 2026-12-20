# Tushare日线迁移的最小兼容层：OHLC可用，缺证列明确拒绝

**一句话回答：** 兼容层应按旧应用实际需要的合同逐列核对，只映射有证据的价格字段；名称接近而语义或单位未核实的列，宁可明确报不支持。

## 1. 函数返回了一张表，不等于旧合同成立

迁移旧Tushare日线函数时，很容易先把列名补齐，让后面的脚本继续运行。问题在于，pre_close、pct_chg、量额和盘后字段可能各有定义，填一个零或按相邻close随便推导，会让缺失变成无声的假兼容。

应先检查旧应用真正消费哪些列，而非追求复刻所有返回字段。本文不承诺实现Tushare当前daily完整契约；示例只接纳明确核过的OHLC最小集合，其他需求保留拒绝原因。

## 2. 支持范围必须能从代码看出来

QuantDash原始紧凑K线模型允许可选prev_close，但0.1.0的DataFrame转换不会复制它。即使某份字典带有这个键，也不能未经语义核查就改名为旧合同的pre_close。

| 旧应用需求 | 本例处理 |
| --- | --- |
| 明确日线OHLC | 校验键与价格后提供副本 |
| pre_close、pct_chg | 语义未等价验证，拒绝 |
| vol、amount | 单位合同未核实，不猜换算 |
| 盘后成交量 | 不用普通volume代替 |

这不是宣称这些字段永远不可获得，而是本轮兼容范围没有足够依据。范围以后扩大，应增加独立证据、转换规则和新验收，而不是悄悄改掉旧接口的默认行为。

## 3. 同一个夹具让两种调用方得到不同结果

人工样本提供OHLC及一个名为prev_close的输入。只需要价格的调用方成功，要求盘后量或其他缺证列的调用方明确失败；这个可选输入不会让不支持范围自动扩张。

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

## 4. SDK读取层保持真实口径

下面只准备不复权日线价格，Key由QUANTDASH_API_KEY读取，实际窗口与权限以响应为准。它没有联网执行，也没有从第三方抓取未授权数据。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty:raise ValueError("empty_source")
view=legacy_view(bars,["symbol","trade_date","open","high","low","close"],"1d","none")
print(view["frame"].tail())
# 旧函数需要的其他列必须另有语义、单位与来源证据，不能填0伪装兼容。
```

如果旧函数依赖日期格式或排序，还要在应用合同里明确处理。不能只因两源股票代码长得相同，就省略身份核对；同样不能把另一种复权价格送入只验过none的分支。

## 5. 明确失败比虚构全字段兼容更可维护

错误里保留需要的字段集合和不支持原因，调用方就能决定是缩小需求、保留原因子管道，还是补充证据后开发新适配。不要通过全表填0、全局rename或自动换算让旧策略误以为资料完整。

本文仅支持有边界的本地价格视图，不代表完整替代所有Tushare功能。真实数据修订、覆盖、量额单位和盘后定义仍需各自确认；静态合同检查也不是当前账户或整套策略的运行实测。

## 6. FAQ

**Q：1. 原始响应有prev_close，就能叫旧pre_close吗？**

**A：** 不能直接认定，复权和日期含义需核对；DataFrame与原始字典的字段还可能不同。

**Q：2. 量额先除以一个常数能继续吗？**

**A：** 没有明确单位证据就不应换算，数值看似合理也不代表合同等价。

**Q：3. 旧应用只用OHLC也要拒绝所有迁移吗？**

**A：** 不必，可以明确支持已核实的最小范围，并让超出范围的调用方单独报错。

## 7. 小结

兼容的目标是让旧需求得到真实输入，而不是让所有列名看起来齐全。支持与拒绝都有明确理由，迁移才可逐步扩展。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
