# 历史换手因子与股票快照换手率：用日期键隔离两条管道

**一句话回答：** 历史换手因子和当前快照应分列、分日期、分来源保存；今日有扩展字段，不等于过去十天的因子已经齐备。

## 1. 先确认旧策略究竟消费什么

旧研究若依赖Tushare daily_basic形成的历史因子，替换K线函数只解决价格输入。两列都写着换手率，并不能证明其时间范围、分母、单位和可获得时间相同。拿今天的数值填满旧窗口，可能让历史筛选借用后来才看到的资料。

应保留旧策略真正消费的合同：因子定义、观测日期、来源版本及何时可用，再独立核对价格层。本文不声明daily_basic当前全部字段与新来源一一等价。没有历史因子，就让筛选明确停在输入不完整，而不是输出一个无法解释的排名。

## 2. 数据结构要保留三种身份

QuantDash 0.1.0模型将QuoteExt.turnover_rate声明为可选扩展项，并非逐日历史因子承诺。原始quotes字典中的ext与DataFrame的ext.前缀不同，例子使用前者。

| 输入 | 应核对的内容 | 缺项处理 |
| --- | --- | --- |
| 历史日K | 标的、实际日期、价格口径 | 检查窗口 |
| 历史因子 | 定义版本、日期、可用时点 | 不满足筛选条件 |
| 快照 | 响应timestamp、扩展项 | 不扩散到其他日期 |

缺失不是0，也不适合ffill或bfill。快照恰好落在窗口内，也仍只是那次观测；是否可作为同日因子，需要额外的定义与时点证据。

## 3. 十日价格与一日快照的人工夹具

以下数据均为人工构造，不是服务输出。连接采用唯一日期键，历史因子和快照使用不同列名。预期十行仍缺历史因子，最后一天出现快照值也不会放行筛选。

```python
import pandas as pd
import math
# 人工十个观测日，不是实际交易日历。
days=pd.bdate_range("2024-01-02",periods=10).strftime("%Y-%m-%d")
prices=pd.DataFrame({"symbol":["SYN_A"]*10,"trade_date":days,"close":[10+i/10 for i in range(10)]})
today=pd.DataFrame([{"symbol":"SYN_A","trade_date":days[-1],"turnover_snapshot":1.2}])
factors=pd.DataFrame(columns=["symbol","trade_date","turnover_factor"])
def attach_factors(price,historical,snapshot):
    keys=["symbol","trade_date"]
    if any(x.duplicated(keys).any() for x in [price,historical,snapshot]):
        raise ValueError("duplicate_keys")
    out=price.merge(historical,on=keys,how="left",validate="one_to_one")
    out=out.merge(snapshot,on=keys,how="left",validate="one_to_one")
    out["turnover_factor"]=pd.to_numeric(out["turnover_factor"],errors="coerce")
    out["factor_ready"]=out["turnover_factor"].map(lambda x:pd.notna(x) and math.isfinite(x))
    out["screen_status"]=out["factor_ready"].map({True:"eligible_to_evaluate",False:"missing_historical_factor"})
    return out
result=attach_factors(prices,factors,today)
assert len(result)==10 and not result["factor_ready"].any()
assert result["turnover_snapshot"].notna().sum()==1
assert result["turnover_factor"].isna().all()
print(result[["trade_date","turnover_factor","turnover_snapshot","screen_status"]])
```

## 4. 接入行情也沿用同一门槛

Key由QUANTDASH_API_KEY读取。日线显式不复权，行数以实际返回为准；快照日期从响应时间戳转到上海时区，不以电脑今天代替。

```python
from quantdash import QuantDash
import pandas as pd
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=10,adjust="none",to_dataframe=True)
    quotes=qd.quotes.get(symbols=["600519.SH"])
if bars.empty or len(quotes)!=1 or quotes[0].get("symbol")!="600519.SH":
    raise ValueError("sample_not_verified")
q=quotes[0]
date=pd.Timestamp(q["timestamp"],unit="ms",tz="UTC").tz_convert("Asia/Shanghai").strftime("%Y-%m-%d")
snapshot=pd.DataFrame([{"symbol":q["symbol"],"trade_date":date,
                        "turnover_snapshot":(q.get("ext") or {}).get("turnover_rate")}])
missing=pd.DataFrame(columns=["symbol","trade_date","turnover_factor"])
joined=attach_factors(bars[["symbol","trade_date","close"]],missing,snapshot)
print(joined[["trade_date","screen_status"]])
```

当前账户权限、字段返回与单位仍需独立确认。示例没有执行联网，也不访问券商或下单。最新日线是否已经结束，需要按研究规则核查，不能通过合并快照就认定收盘因子已最终确定。

## 5. 验收应看缺项是否仍然可见

依次核对价格行数、键唯一性、因子非空数量，再看筛选函数是否将缺项明确留在结果里。多出turnover_snapshot列只说明连接了观测，不表示历史研究输入齐全。

本文仅支持本地管道隔离，不支持用今天的字段回造历史换手因子。以后有了授权的历史数据，应另记来源、定义和可用时点后重新验收；不能静默覆写旧缺项报告，让它看起来从来没有失败过。

## 6. FAQ

**Q：1. 缺少turnover_rate时能填0吗？**

**A：** 不能，可选字段缺少不表示换手为零，应保留缺项及筛选未完成状态。

**Q：2. 按日期连接后为什么还不等价？**

**A：** 日期只是键，单位、分母、复权及何时可用仍需核对。

**Q：3. 价格返回十行就能继续筛选吗？**

**A：** 只有所有必需因子合同满足才能继续；十行OHLCV不是十行历史因子。

## 7. 小结

把价格、历史因子和快照分开，缺口才会显式留下。迁移行情读取，不应改写研究对过去信息的要求。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
