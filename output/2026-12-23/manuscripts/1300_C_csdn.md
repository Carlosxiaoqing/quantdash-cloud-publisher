# 历史因子只做价格跳变导航：有记录也不自动命名拆股

**一句话回答：** 因子记录可以提示价格跳变附近值得核查，但不能单凭因子值判断拆股、分红类型或金额。

## 1. 先把异常观察与事件解释分开

一条不复权价格曲线突然下降，可能引起研究者注意。把这一天直接标“拆股”，却是在数据观察之外增加了原因判断。即使同日有除权因子，因子也不等于完整公司行为说明。

建议建立导航表，只回答价格何时发生明显变化、附近有没有因子记录、还缺哪些证据。事件类型和公告内容留空，等独立资料核实后再形成新的解释版本。这样既能辅助排查，也不会把统计关联写成确定原因。

## 2. 读取真实可表达的两类输入

QuantDash的日线get可以显式不复权，ex_factors接受证券列表和起止毫秒。所核对版本因子原始映射包含timestamp和ex_factor；to_dataframe=True得到长表及trade_date。下面是调用框架，真实执行需密钥、权限和可用范围，本文没有执行。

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

不要把因子表当成一份公告清单。需要核对证券、市场日期和观察版本，因子缺失不能自行填1后说“无事件”。价格有数据而因子请求失败，也应保留不可用状态，不能当成查过但没有记录。

## 3. 导航结果的合同

|结果|能说明什么|不能说明什么|
|---|---|---|
|nearby_factor|配置范围内发现因子记录|事件原因已确认|
|no_evidence|本次已取得列表没有匹配项|公司没有任何行为|
|factor_unavailable|没有取得可核查因子输入|可当作空列表继续解释|

附近可以定义为同日或若干自然日，但必须固定窗口并显示。窗口放宽会增加关联机会，不会增强因果证明。用于历史研究时还要记录何时取得因子，不能把事后修订资料误称当时已知信息。

## 4. 完整的离线导航例子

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

阈值0.2只为合成演示，不是异常行情标准。默认window_days=0采用同日匹配，第一处跳变有因子，第二处没有；因子整体不可用时状态单独区分。两次跳变都不自动填事件名称，0.5也没有被翻译为任何公司行为。真实输入还应先校验有限数值、日期唯一和资料范围。

## 5. 把后续核实做成单独证据层

可为每条导航记录附上公告链接、公告日期、生效日期、解释者与确认状态。没有读到独立资料就保持名称为空；核实后引用准确事件与适用证券，不用因子数值代替文字证据。不要让展示层根据颜色或比率自动生成拆股标签。

此流程不支持推算分红金额、复权算法全貌或持仓回报，也不能保证查询覆盖所有历史证券。相邻价格可能跨缺失日期，变化率只表示两个已得观察之间的变化。导航用于找到要检查的位置，不是用于证明事件发生或评价策略收益。

## 6. FAQ

**Q：1. 因子0.5不就是一拆二吗？**

**A：** 不能这样断言。需要核实因子定义及独立事件资料，数值相同不代表行为类型相同。

**Q：2. 没有匹配因子就能排除公司行为吗？**

**A：** 不能。可能存在范围、权限、缺失或其他证据缺口，应只说本次未找到关联记录。

**Q：3. 为什么不用复权价找跳变？**

**A：** 本题关注可见价格跳变与因子线索，显式不复权避免将调整后的表示与事件解释混在一起，仍不保证所有变化都有原因证据。

## 7. 小结

价格与因子分别保存，关联只作导航，事件解释独立核实。让“未找到”与“未取得”也有清晰位置，结论才不会越过证据。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
