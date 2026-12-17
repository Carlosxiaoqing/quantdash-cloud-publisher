# 日线任务中途切源：先验拼接边界，再提交带来源戳的新版本

**一句话回答：** 中途切源时先把两段数据分别保留，核对同一标的、周期、复权和日期边界；只有重叠价格通过、目标日期齐全且键唯一，才提交新版本，并保留旧版本用于回滚。

## 1. 切的是任务后半段，不是把历史一笔抹掉

一次日线任务已经取得前半段数据，后半段请求失败。此时如果重新取一整段并覆盖旧文件，就无法解释哪些日期来自哪个入口，也难以定位指标变化发生在哪个拼缝。更稳妥的做法是保持失败任务的已完成段，把候选补段写到独立暂存区。

本文讨论普通A股已结束的不复权日线OHLC，示例标的为`600519.SH`。AKShare当前函数名需按实际版本确认，旧教程中的`stock_zh_a_hist`与新名称`stock_zh_a_hist_em`不能混作跨版本保证；固定QuantDash日线适配器明确支持的也只是窄范围日线，不包含量额等价或自动备用源。

原生SDK可用`klines.get(symbol, period="1d", adjust="none", start_time=..., end_time=...)`表达查询，但参数形式一致不意味着两份数据一定相同。取数层负责取候选数据，提交层仍需要独立验收。

## 2. 为候选段写明一份合同

| 检查项 | 规则 | 失败时的处理 |
| --- | --- | --- |
| 标的与周期 | 完整代码、`1d`固定 | 不拼接其他标的或分钟线 |
| 复权 | 两侧显式`none` | 不能把不同复权解释成误差 |
| 日期 | 可靠交易日清单、唯一键 | 不自动补缺日或猜交易日历 |
| 重叠区间 | OHLC逐字段按既定容差比较 | 差异报告保留，禁止覆盖 |
| 来源 | 每条保留来源戳与批次 | 不用一个文件名掩盖混源 |
| 提交 | 候选版本整体通过才替换 | 原版本保持可回滚 |

最好让补段向前覆盖一个小重叠窗口，而不是刚好从中断后的日期开始。重叠窗口能暴露日期错位、复权和字段映射问题；若两段没有任何重叠，缺少一项直接对账证据，应保持待核验，而不是因为拼起来连续就认为通过。

## 3. 离线实现一个不会偷偷覆盖的拼接器

下面的价格、日期和中断位置都是合成夹具。程序使用事先给定的目标交易日列表，不自行生成周一到周五。它返回新字典，原版本不被修改；例子验证两次执行幂等和重叠差异拒绝。

```python
from copy import deepcopy
from math import isclose, isfinite

FIELDS = ("open", "high", "low", "close")
CONTRACT = ("600519.SH", "1d", "none")

def index_segment(rows, expected_dates):
    indexed = {}
    for row in rows:
        key = (row["symbol"], row["trade_date"], row["period"], row["adjust"])
        if (key[0], key[2], key[3]) != CONTRACT:
            raise ValueError("标的/周期/复权不同")
        if key[1] not in expected_dates or key in indexed:
            raise ValueError("日期不在目标内或重复")
        for field in FIELDS:
            value = row.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("OHLC类型不合要求")
            if not isfinite(value) or value <= 0:
                raise ValueError("OHLC须为正有限数")
        if not row.get("source"):
            raise ValueError("缺少来源戳")
        indexed[key] = deepcopy(row)
    return indexed

def stage_and_commit(old_rows, completed, replacement, expected_dates):
    left = index_segment(completed, expected_dates)
    right = index_segment(replacement, expected_dates)
    overlap = set(left) & set(right)
    if not overlap:
        raise ValueError("没有重叠日期，不能证明拼缝一致")
    for key in overlap:
        if any(not isclose(left[key][f], right[key][f], rel_tol=1e-8, abs_tol=1e-6)
               for f in FIELDS):
            raise ValueError("重叠价格不一致，保留旧版本")
    candidate = {**right, **left}  # 重叠一致时保留已完成段的来源。
    if {key[1] for key in candidate} != set(expected_dates):
        raise ValueError("目标交易日未覆盖完整")
    result = index_segment(old_rows, expected_dates)
    # 同键、同价的重复执行不改变已有记录；差异不静默覆盖。
    for key, row in candidate.items():
        if key in result and any(result[key][f] != row[f] for f in FIELDS):
            raise ValueError("与已提交版本存在变化，需单独修订")
        result.setdefault(key, row)
    return sorted(result.values(), key=lambda row: row["trade_date"])

def bar(day, price, source):
    return {"symbol": CONTRACT[0], "trade_date": day, "period": "1d", "adjust": "none",
            "open": price, "high": price + 1, "low": price - 1,
            "close": price, "source": source}

days = ["2026-12-01", "2026-12-02", "2026-12-03"]
left = [bar(days[0], 100, "existing-channel"), bar(days[1], 101, "existing-channel")]
right = [bar(days[1], 101, "candidate-channel"), bar(days[2], 102, "candidate-channel")]
old = []
version = stage_and_commit(old, left, right, days)
assert old == [] and len(version) == 3
assert stage_and_commit(version, left, right, days) == version
bad = deepcopy(right)
bad[0]["close"] = 999
try:
    stage_and_commit(version, left, bad, days)
except ValueError as error:
    print("拒绝候选:", error)
else:
    raise AssertionError("差异候选不应提交")
assert len(version) == 3
```

来源戳不能因为同价就被丢掉。即使数值一致，两段的获取时刻、客户端版本和请求条件仍然可能不同。真实任务应再保存批次ID、脱敏错误、查询窗口与内容指纹，以便说明哪部分已经完成、哪部分需要重新审查。

## 4. 从内存示例走到真实落盘

真实落盘可以使用数据库事务或暂存文件加原子替换。先将候选及验收报告完整写入新版本，再更新当前版本指针；保留前一份完整数据，而不是边循环边覆盖目标行。失败时应能只撤销候选提交，不删除原任务的已完成段。

当查询日期变更，或前复权历史发生重算，需要另一个版本策略。本文显式使用不复权，也没有证明两个来源的量、额和所有市场范围等价。不能为了让拼缝通过而放大容差、将缺量补零或把不同交易日改成同一个日期。

## 5. FAQ：常见问题

**Q：1. 为什么补段要带一个重叠日期？**

**A：** 它提供直接对账点。只看两个日期区间首尾相接，无法发现价字段、标的或复权解释发生变化；没有重叠时需要其他可核验依据。

**Q：2. 多次重跑会不会不断追加相同交易日？**

**A：** 示例用明确复合键，已存在同键同价不重复增加，变化则拒绝自动覆盖。真实存储也应设置唯一约束并保留版本。

**Q：3. 这是不是自动备用源方案？**

**A：** 不是。它处理已决定切源后的提交边界，不自动判断该用哪个源，也不把无权限、参数错误或合法空结果当切换信号。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

## 6. 小结

先留住两个候选段，再验证拼缝、唯一性与完整日期，最后提交带来源戳的新版本。可回滚的边界应在写入之前建立，不能等指标变了才追查曾覆盖过什么。

## 7. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
- [已结束不复权日线兼容合同](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
