# 股价跳了一下，为什么不能看到因子就标成“拆股”？

**一句话回答：** 你可以把同日因子当成核查线索，但它本身没有证明价格变化属于哪种公司行为。

## 1. 一个醒目的标签可能比数字更误导

图上看到价格从100变成50，旁边又有0.5，很容易顺手写下拆股。可是这一步已经从数值关联跳到原因解释。读者往往会记住那个事件名称，而忽略你并没有对应公告。

更稳妥的做法是先标“附近发现因子记录”。这句话保留了有用线索，又明确还需核查。另一处跳变没有匹配记录时，也不应标成“纯市场波动”，因为缺少线索并不排除其他原因。

## 2. 因子接口实际给了哪些字段

在核对的QuantDash版本中，ex_factors返回每个证券的因子条目，条目含timestamp和ex_factor。长表转换还会生成市场日期。它与日线价格一起使用，但没有替这篇分析提供拆股、分红金额或公告原因字段。

```python
import os
from quantdash import QuantDash

def read_evidence(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    prices = qd.klines.get(symbol, period="1d", start_time=start_ms,
                         end_time=end_ms, adjust="none", to_dataframe=True)
    factors = qd.klines.ex_factors([symbol], start_time=start_ms,
                                  end_time=end_ms, to_dataframe=True, max_workers=1)
    return prices, factors
# 因子表含symbol/timestamp/trade_date/ex_factor，不带已核实的公司行为名称。
```

调用前准备quantdash与环境密钥，并实际确认权限。两个查询各有返回范围和观察时间，不要用一边的完整性替另一边背书。若因子查询没有取得结果，把它与一个确实查得的空列表分开记录，才能知道下一步该排查什么。

## 3. 需要保留的是几种证据状态

|你手里有什么|报告怎样说|
|---|---|
|价格变化与附近因子|存在关联线索，待独立核实|
|价格变化、列表无匹配|本次没有关联证据|
|因子输入缺失|资料未取得，不能判断|
|公告另已核实|在另一层附事件类型与来源|

“附近”的范围也有影响。同一天和前后三个自然日会匹配不同记录，应先确定政策，不可为了找到关联临时扩大。公告日期、除权日期、因子标签和数据取得时间更不能互相替换。

## 4. 让程序只输出它有资格说的话

```python
from datetime import date
from math import isfinite

def navigate(prices, factors, threshold=0.2, window_days=0):
    if not isfinite(threshold) or threshold <= 0 or type(window_days) is not int or window_days < 0:
        raise ValueError("invalid_navigation_policy")
    rows = sorted(prices, key=lambda r:r["day"])
    if any(not isinstance(r.get("close"),(int,float)) or not isfinite(r["close"]) for r in rows):
        raise ValueError("nonfinite_close")
    if factors is not None and any(not isinstance(f.get("ex_factor"),(int,float)) or not isfinite(f["ex_factor"]) or f["ex_factor"] <= 0 for f in factors):
        raise ValueError("invalid_factor")
    if len({r["day"] for r in rows}) != len(rows):
        raise ValueError("duplicate_price_day")
    out = []
    for previous, current in zip(rows, rows[1:]):
        if previous["close"] <= 0 or current["close"] <= 0:
            raise ValueError("invalid_close")
        change = current["close"]/previous["close"]-1
        if abs(change) < threshold:
            continue
        day = date.fromisoformat(current["day"])
        nearby = [] if factors is None else [f for f in factors if
          abs((date.fromisoformat(f["day"])-day).days) <= window_days]
        out.append({"day":current["day"], "change":change,
                    "status":"factor_unavailable" if factors is None else
                             "nearby_factor" if nearby else "no_evidence",
                    "factor_records":nearby, "corporate_action_name":None})
    return out

# 合成跳变两次，仅第一天有同日因子；因子值不映射成事件类型。
prices = [dict(day=d,close=p) for d,p in
          [("2026-12-01",100),("2026-12-02",50),("2026-12-03",80)]]
factors = [{"day":"2026-12-02", "ex_factor":0.5}]
a = navigate(prices,factors)
b = navigate(prices,None)
assert [r["status"] for r in a] == ["nearby_factor", "no_evidence"]
assert all(r["corporate_action_name"] is None for r in a+b)
assert all(r["status"] == "factor_unavailable" for r in b)
print(a,b)
```

这个合成例子包含两次明显变化，只有一次有同日因子；另一组故意缺少整个因子输入。所有输出的corporate_action_name都为空。代码不是在演示真实除权数值，也没有运行实际数据，它只检查“关联不能自动命名”的本地规则。

## 5. 从导航到解释还隔着独立核实

后续若查到公告，应核对证券身份、事件生效日期、适用价格口径和资料版本，再把准确解释加到证据层。这样读者能区分图上的观察与后来的确认，也能在资料修订时追溯差异。

因子不支持直接推算账户收到了多少现金或持有多少新股。持仓收益需要自己的数量、现金流和费用记录，不能由一条价格线补出来。该方法也不保证所有历史日期都有因子或日线；少一条资料，应保留未知，而不是用一个看似合理的原因填上。

## 6. FAQ

**Q：1. 为什么名字留空还值得做？**

**A：** 因为它准确指出了需要核查的日期和输入，避免后面的人把猜测当成事实。

**Q：2. 能用因子判断这次下跌不算亏损吗？**

**A：** 不能。账户损益还取决于持仓、公司行为、现金流和费用，需要独立账本。

**Q：3. 阈值是不是官方异常定义？**

**A：** 不是。示例阈值仅用于筛出合成变化，真实研究应另定并说明用途。

## 7. 小结

把因子当成路标，而不是结论。观察、关联和事件确认分层保存，图表上的标签才不会比证据走得更远。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
