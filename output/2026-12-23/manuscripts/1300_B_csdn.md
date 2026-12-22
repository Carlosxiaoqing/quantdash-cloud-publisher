# 分钟成交额能直接求和吗？先固定逐bar或累计合同

**一句话回答：** 先确认amount的统计口径、单位和覆盖范围；逐bar求和与累计值差分是两种运算，列名相同并不代表可以混用。

## 1. 一个sum可能放大了整天的金额

三根记录显示10、20、30。若每根是独立成交额，总计60；若是从某个已知起点累计的读数，且起点为0，总计30。程序都能运行，差异来自输入含义。不能等结果与日线差很多以后，才决定哪一种解释更顺眼。

先将所需指标写成“哪个标的、哪一天、哪些交易阶段、哪种金额单位下的合计”。日线可以作为条件核对，但它自身的范围和单位也必须确认。两边不一致并不能立即证明供应商数据有错，更不能用某个比例放大或缩小到一致。

## 2. 读取候选时保留缺字段证据

下面分别请求历史一分钟与日线的紧凑字典，参数范围由调用方给定。配置quantdash及环境密钥之后，仍需确认账户权限与实际可用范围，示例没有联网执行。

```python
import os
from quantdash import QuantDash

def candidates(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    minute = qd.klines.get(symbol, period="1m", count=10000,
        start_time=start_ms, end_time=end_ms, adjust="none")
    daily = qd.klines.get(symbol, period="1d", count=5,
        start_time=start_ms, end_time=end_ms, adjust="none")
    # 使用紧凑字典，先确认amount存在、数组等长及目标日期，再建立单位合同。
    return minute, daily
```

所核对SDK的DataFrame转换在amount缺失时可能填0.0，因此这里先看raw里该字段是否存在，以及与timestamp等长。转换兜底不能当成市场真实零额。再按市场时区选目标日，核对日线不超过目标范围，不能从5条日线中随便拿末条充当同日。

## 3. 需要先确认的合同

|项目|必须说明|
|---|---|
|模式|逐bar、累计或尚未确认|
|单位|金额币种与倍率，分钟和日线是否一致|
|范围|会话、目标日期与完整性|
|累计基准|窗口开始前的读数，不默认0|
|重置政策|跨日或会话重置如何拆段|

累计读数即使单调递增，也不证明它就是全日累计；价格和量也可能呈现某种趋势。应先获得字段定义，再用样本核对。缺bar时本例保守拒绝自动汇总，不把缺行填零；有明确累计基准的其他算法可以另定，但不能无声改变指标。

## 4. 完整的汇总门禁

```python
from decimal import Decimal

def aggregate(values, mode, unit, daily_unit, complete, baseline=None):
    if unit is None or daily_unit != unit or not complete or not values:
        return {"status":"unknown", "total":None}
    if any(v is None for v in values):
        return {"status":"unknown", "total":None}
    nums = [Decimal(str(v)) for v in values]
    if any(not v.is_finite() or v < 0 for v in nums):
        raise ValueError("invalid_amount")
    if mode == "per_bar":
        total = sum(nums, Decimal("0"))
    elif mode == "cumulative":
        if baseline is None:
            return {"status":"unknown", "total":None}
        base = Decimal(str(baseline))
        if not base.is_finite() or base < 0:
            raise ValueError("invalid_baseline")
        deltas = [nums[0]-base]+[b-a for a,b in zip(nums,nums[1:])]
        if any(d < 0 for d in deltas):
            return {"status":"reset_or_conflict", "total":None}
        total = sum(deltas, Decimal("0"))
    else:
        return {"status":"unknown_mode", "total":None}
    return {"status":"local_contract_passed", "total":str(total), "unit":unit}

# 人工数值；CNY只是本例本地合同，不是接口单位声明。
a = aggregate([10,20,30], "per_bar", "CNY", "CNY", True)
b = aggregate([10,20,30], "cumulative", "CNY", "CNY", True, baseline=0)
assert a["total"] == "60" and b["total"] == "30"
assert aggregate([10,30], "per_bar","CNY","CNY",False)["total"] is None
assert aggregate([10,20,30],"per_bar","CNY","kCNY",True)["total"] is None
print(a,b)
```

这段代码只验证本地合同。累计模式需要baseline，否则窗口第一项可能已经含有窗口外成交；发现负差则保留reset_or_conflict，不把负数裁成0继续累加。合成四组分别检查模式、缺行和单位差异，不能将这些数字写成真实行情。

## 5. 与日线核对时保留残差和缺口

只有单位、日期与统计范围均相容时，才计算分钟汇总与日线额的差。记录两个输入版本、实际首尾时间、有效根数和容差来源；不能凭一个“接近”就宣布单位已证实。边界阶段、数据修订或未覆盖时段都可能影响比较，需要进一步证据。

本地汇总不支持推断全市场或港美成交额单位，也不能证明历史分钟连续完整。本文没有实施真实金额核对或输出质量排名。把未知保留下来，比把所有amount强行压成一个可求和数组更可靠。

## 6. FAQ

**Q：1. 累计值直接取最后一项行不行？**

**A：** 只有明确累计起点与目标范围相同且没有重置时才可能成立；部分窗口需要减去已知起点读数。

**Q：2. 日线总额可以反推分钟单位吗？**

**A：** 只能作为核对线索，不能单凭一个比率确认单位，还要核实统计范围与字段定义。

**Q：3. amount全是0就代表没成交吗？**

**A：** 先检查raw字段和转换流程，SDK兜底、缺失与真实零额需要分开。

## 7. 小结

先给金额列确定语义，再选运算。模式、单位、范围或起点缺一项，汇总结果就应保留未知。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
