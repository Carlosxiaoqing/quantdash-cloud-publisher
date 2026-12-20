# 成交CSV与行情日线合并：保留真实成交，只附加收盘参考

**一句话回答：** 成交事实保持原样，日线只附加独立市场参考；同一天两笔成交连一根bar，应是多对一左连接，而不是用收盘价重算成交金额。

## 1. 同一张表里可以有两种事实

券商成交记录描述自己的实际执行，行情日线描述某证券某日的市场汇总。二者可以放在同一张分析表中，但字段责任不能合并。把close改名为成交价，会使自己的流水看起来整齐，却抹掉两笔不同成交的差异。

迁移前应保留输入文件和字段定义，明确trade_id与order_id。一个委托可以分多次成交，所以不能只按order_id去重；同时也不能把每条日K当作新的个人交易。本文只讨论本地文件连接，不访问真实券商账户。

## 2. 用独立列名与连接约束保护流水

示例局限于上海时区的同市场成交，先从带时区的执行时间得到市场日期。跨市场、夜盘或特殊会话需要另外定义日期，不能全部按电脑本地时区处理。

| 列 | 事实来源 | 合并原则 |
| --- | --- | --- |
| fill_price、fill_amount | 成交CSV | 不覆写、不按行情重算 |
| trade_id、order_id | 交易流水 | 区分委托与成交 |
| market_close_ref | 日线 | 仅追加参考 |
| market_status | 本地连接结果 | 缺行情也保留交易行 |

日K侧代码和日期必须唯一。重复价格键应先报错，不能让连接复制成交行；缺参考则保留missing_reference，不通过内连接把真实交易删掉。

## 3. 同日两笔成交的一对多误区

人工样本同一委托有两笔成交，价格和金额各异。正确连接保留两行，并给它们同一个收盘参考。空行情表仍保留流水；重复日K直接拒绝。

```python
import pandas as pd
from copy import deepcopy
# 人工两笔成交，同一order_id可以有不同trade_id。
trades=pd.DataFrame([{"trade_id":"SYN_T1","order_id":"SYN_O1","symbol":"600519.SH",
                      "executed_at":"2024-01-02T10:00:00+08:00","qty":"10","fill_price":"10.10","fill_amount":"101.00"},
                     {"trade_id":"SYN_T2","order_id":"SYN_O1","symbol":"600519.SH",
                      "executed_at":"2024-01-02T14:00:00+08:00","qty":"20","fill_price":"10.30","fill_amount":"206.00"}])
market=pd.DataFrame([{"symbol":"600519.SH","trade_date":"2024-01-02","close":10.20}])
def add_reference(fills,bars):
    if fills["trade_id"].duplicated().any():raise ValueError("duplicate_trade_id")
    if bars.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_daily_reference")
    if "market_close_ref" in fills:raise ValueError("reference_already_present")
    before=fills.copy(deep=True);out=fills.copy(deep=True)
    out["trade_date"]=pd.to_datetime(out["executed_at"],utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    ref=bars[["symbol","trade_date","close"]].rename(columns={"close":"market_close_ref"})
    out=out.merge(ref,on=["symbol","trade_date"],how="left",validate="many_to_one",sort=False)
    out["market_status"]=out["market_close_ref"].notna().map({True:"reference_attached",False:"missing_reference"})
    assert len(out)==len(before)
    assert out[before.columns].equals(before.reset_index(drop=True))
    return out
result=add_reference(trades,market)
assert len(result)==2 and result["market_close_ref"].tolist()==[10.20,10.20]
assert result["fill_amount"].tolist()==["101.00","206.00"]
missing=add_reference(trades,market.iloc[:0]);assert len(missing)==2
assert missing["market_status"].eq("missing_reference").all()
try:add_reference(trades,pd.concat([market,market]));raise AssertionError("重复日K应拒绝")
except ValueError:pass
print(result)
```

## 4. 行情读取只准备参考表

日线显式不复权，使用实际返回的日期和close，Key从QUANTDASH_API_KEY读取。代码没有执行联网，也没有读取任何个人CSV；真实字段转换需按自己的文件合同完成。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty:raise ValueError("reference_window_empty")
reference=bars[["symbol","trade_date","close"]].copy()
print(reference.tail())
# 自己有权使用的成交CSV按真实格式单独读取，并保留trade_id和原金额文本。
# result=add_reference(authorized_trades,reference)  # 不用市场价覆盖实际成交。
```

如果日线窗口不含某笔成交日期，就保留缺参考。不能拿最近一日收盘补作成交日价格，或者用前复权价格直接与未经相同调整的实际流水比较。流水金额若包含其他业务规则，也应保留其定义，而非擅自重算。

## 5. 参考价差不是成交质量结论

成交价与收盘价的差值可以作为一种带时点标签的描述，但收盘发生在成交之后，且没有当时盘口、委托约束和费用。它不能直接证明某笔执行好坏，也不是实际已实现收益。

本文仅支持保留事实的本地附加表，不提供券商读取和下单服务。正式验收还应检查币种、日期和缺行，并保留原字段与连接版本。改变参考数据时重新生成分析副本，不改写原交易流水。

## 6. FAQ

**Q：1. 同一个order_id出现两次要去重吗？**

**A：** 不一定，可能是两笔真实分次成交，应依据唯一成交标识和文件定义处理。

**Q：2. 没有对应日K能删除交易行吗？**

**A：** 不应，为保留真实流水采用左连接，并单独标记缺少参考。

**Q：3. 收盘价更权威，可以替换fill_price吗？**

**A：** 不能，它们描述不同时间与事实；市场参考不改变实际成交。

## 7. 小结

连接可以增加解释，不能改写事实。成交留在自己的字段里，行情留在参考字段里，行数和金额才有可审计的保护。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
