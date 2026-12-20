# 今天能看到换手率，为什么仍不能补上十天前的股票筛选？

**一句话回答：** 一条今天的换手观测，只说明这次快照带有该字段；它不能替旧研究补出过去每天当时可用的因子。

## 1. 同名字段不一定回答同一个问题

迁移脚本时，最容易先找同名列：旧表有换手率，新快照也有，就认为替换完成。但历史筛选问的是那天已知什么，快照回答的是此次响应提供了什么。两者的时间意义不相同。

如果旧流程通过daily_basic准备因子，应该保留这条独立管道，再处理价格。这里不复述未经核实的第三方当前字段，也不承诺两家换手算法一致。需要防止的是新价格可以运行以后，旧因子的缺口被今天的一个值掩盖。

## 2. 一张结果表该让人看到什么

可以用不同列名保留历史因子与快照，而不是全叫turnover。SDK模型里turnover_rate是可选项；缺少它，不能解释成交易不活跃。

| 想回答的问题 | 应查看的资料 |
| --- | --- |
| 哪天的价格 | 日线实际日期及口径 |
| 因子当时是否可得 | 独立历史因子及可用时点 |
| 本次快照是什么 | timestamp和ext字典 |
| 能否继续筛选 | 必需输入是否逐日齐备 |

连接键相同仍不足以证明语义相同。特别是响应可能属于别的时点，不能统一写入电脑今天的日期，更不能把它写到窗口内每一天。

## 3. 用一个能暴露误填的例子检查

设十个观测日有价格，只有最后一天有快照，历史因子表为空。断言要求所有历史筛选仍报告缺因子；这些日期只是演示键，不是实际交易日历。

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

## 4. 换成SDK也不撤掉这个检查

实际行情可以继续送入同一个连接函数。快照使用原始dict格式，日期按市场时区生成；历史K线单独指定周期和复权。认证信息不进入任何结果列。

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

这一步没有补齐历史因子，也没有将快照升级为历史记录。服务返回不足十行或缺扩展项，就据实保存。日线权限、快照权限、字段定义与收盘状态应分别确认，不能为了演示表整齐而创造输入。

## 5. 迁移报告应准确说明还差什么

先证明价格读对了代码、日期与不复权口径，再确认因子是否存在定义清楚的逐日输入，最后才讨论筛选条件。带着缺项状态交付，才能让下一位维护者知道阻塞在哪里。

本方法不代表支持历史换手下载，也未验证账户当前覆盖。后来补齐资料，应形成新的验收时点与来源记录；旧报告不能因为后来加了一列，就被当成当时已经完成。

## 6. FAQ

**Q：1. 为什么不用最近快照向过去填充？**

**A：** 这会改变信息可得时点，可能让旧筛选使用后来才能知道的资料。

**Q：2. 今天的观测能作今天的因子吗？**

**A：** 也须核对定义、单位和最终可用时点，不能仅凭日期相同判断。

**Q：3. 没有历史因子，这段代码有什么价值？**

**A：** 它让迁移停在准确的缺项位置，并验证行情接入没有偷偷放宽研究前提。

## 7. 小结

先分清有同名字段与有满足时间合同的数据。今日观测可以保留，历史因子仍要由自己的来源和定义负责。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
