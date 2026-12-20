# 把交易流水和日线放在一起，为什么不能把收盘价写成自己的成交价？

**一句话回答：** 可以合表，但必须让真实成交和行情基准各守自己的列；价格接近不代表二者能互相替代。

## 1. 两笔成交不该被一个日收盘价抹平

同一天买入两次，成交记录可能有不同价格、数量和金额。后来拿到一根日K，并不意味着两笔交易都“应该”按收盘价计算。日K汇总市场观测，流水保存实际执行，它们不是同一份事实的不同格式。

如果旧文件由一个委托拆出多次成交，order_id相同也不必然重复。迁移分析表前，要知道成交标识如何定义，并保留原始列。这里没有读取账户，所有例子都是人工记录。

## 2. 合并前先约定谁能改谁

可以让日线给每笔成交附加market_close_ref，但不能覆盖fill_price或fill_amount。上海市场示例从带时区的执行时间得到日期；若换市场或会话，应重新核对规则。

| 需要回答 | 应使用 |
| --- | --- |
| 自己以什么价格成交 | 成交流水 |
| 当天日线收盘是多少 | 独立行情参考 |
| 同一委托成交几次 | 成交标识与数量 |
| 行情有没有对上 | 连接状态 |

价格表应保持代码日期唯一，连接方向则从流水向行情做左连接。否则行情缺一日可能删掉自己的交易，行情重复一日又可能把金额在汇总时翻倍。

## 3. 让程序先证明原金额没有被改

下面给两笔同日交易加一根日线。断言不仅看结果能否打印，还检查原列和行数保持不变；随后用空表和重复bar验证失败分支。所有价格均为合成。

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

## 4. 真实行情只填入参考这一侧

SDK按明确周期和不复权口径取数。数据不足或某日期缺失时保留未匹配状态，个人文件需要先按授权与实际格式读取，不能从字段名猜其业务含义。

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

这里未执行真实查询，认证由QUANTDASH_API_KEY提供。窗口里有数据，也不证明覆盖每笔成交日期；价格口径、币种和市场日期需继续核对，不使用最近一根bar补齐真实交易。

## 5. 附加基准之后仍不能省略解释

可以描述成交价相对收盘参考的差，但收盘是另一个时点，不包含订单当时条件。若没有盘口、费用及委托约束，不能从一列差值就判定成交好坏，更不能把它当作个人已实现收益。

本文不代表QuantDash能访问券商账户，也不提供下单功能。它仅展示分析副本的合同：保留真实流水，追加有来源的参考。未来更换行情版本时，重新计算副本并保留来源，而不改掉当时的成交记录。

## 6. FAQ

**Q：1. 两笔成交为什么可以共用一根bar？**

**A：** 因为日线参考是多笔交易共享的市场背景；真实价格和金额仍各自保留。

**Q：2. 怎样发现连接把金额翻倍？**

**A：** 先拒绝行情侧重复键，再验证多对一连接和原交易行数，不能只看合表是否成功。

**Q：3. 行情缺失时还能交付这张表吗？**

**A：** 可以保留完整流水并明确参考缺项，但不能冒称已经完成所有价格对照。

## 7. 小结

合表的价值是让两种事实对照，而不是让一种覆盖另一种。原交易字段稳定，参考列和缺项状态清楚，后续分析才有可信的起点。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
