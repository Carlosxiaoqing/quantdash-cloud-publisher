# 日线取数失败后换个入口，为什么不能直接覆盖整段历史？

**一句话回答：** 因为覆盖会同时抹掉来源和差异证据；中途切源应先形成候选版本，验收重叠日期与查询口径，再决定是否提交，而不是把“取到了”当成“可以替换”。

## 1. 失败发生在中间，问题也要从中间检查

一周日线已经取数了前半段，后半段失败。换一个入口后重新取到整周，看起来任务恢复了，但数据里究竟哪些日期变了，往往没人记录。如果之后一条均线发生差异，很难知道是市场数据调整、日期错位，还是混入了另一种复权。

这不是要求永远不能换源，而是让换源留下能解释的边界：完成段保留，补取段暂存，两个版本的重叠区间先比较。最后提交的是一份经过验收的候选数据，而不是新的网络响应本身。

下面只讨论已结束的普通A股不复权日线。QuantDash原生SDK有显式周期、复权和起止毫秒参数，固定兼容层也限定了窄范围OHLC；这些事实不能外推为成交量单位相同，更不能把它称作全库一键迁移。

## 2. 一条来源戳能帮你回答什么

来源戳至少应包含入口、客户端版本、请求批次和观察时间。它不是为了给不同供应方排名，而是让同一天的两个价格能够被定位。研究结果改变时，你应该能找出原先输入、候选输入及当时的验收记录。

| 要回答的问题 | 需要保留的内容 |
| --- | --- |
| 前半段采到了哪里 | 完成日期与已提交版本 |
| 补段从哪天开始 | 显式查询窗口和重叠窗口 |
| 两段是否同口径 | 标的、周期、复权和字段定义 |
| 什么变化阻止了提交 | 按日期、字段列出的价格差异 |
| 怎么撤回 | 前一完整版本与当前版本指针 |

不要把自然日连续当作交易日完整。应使用已有可靠交易日清单，并把期望日期集合交给验收器。否则周末、休市和缺失交易日会混成同一种“空白”，程序可能用错误规则补齐。

## 3. 用一个小例子说明“候选不碰旧版本”

这是纯本地、合成的日线片段；代码没有调用AKShare或QuantDash。它故意只保存收盘价，用较小的结构展示提交边界。真实OHLC任务应把相同检查扩展到四个价格字段，并核对它们的含义。

```python
from copy import deepcopy
from math import isclose, isfinite

identity = ("600519.SH", "1d", "none")
expected = {"2026-12-01", "2026-12-02", "2026-12-03"}

def keyed(rows):
    out = {}
    for item in rows:
        if (item["symbol"], item["period"], item["adjust"]) != identity:
            raise ValueError("查询口径不一致")
        day = item["date"]
        price = item["close"]
        if day not in expected or day in out:
            raise ValueError("日期超范围或重复")
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError("价格不是数值")
        if not isfinite(price) or price <= 0 or not item.get("source"):
            raise ValueError("价格或来源不合要求")
        out[day] = deepcopy(item)
    return out

def candidate(completed, supplement):
    a, b = keyed(completed), keyed(supplement)
    common = set(a) & set(b)
    if not common:
        raise ValueError("缺少可比较的拼缝")
    differences = [day for day in common
                   if not isclose(a[day]["close"], b[day]["close"], abs_tol=1e-6, rel_tol=1e-8)]
    if differences:
        raise ValueError("重叠差异:" + ",".join(sorted(differences)))
    joined = {**b, **a}
    if set(joined) != expected:
        raise ValueError("目标日期未齐")
    return [joined[day] for day in sorted(joined)]

def record(day, close, source):
    return {"symbol": identity[0], "period": identity[1], "adjust": identity[2],
            "date": day, "close": close, "source": source}

completed = [record("2026-12-01", 100, "channel-a"), record("2026-12-02", 101, "channel-a")]
extra = [record("2026-12-02", 101, "channel-b"), record("2026-12-03", 102, "channel-b")]
old_version = deepcopy(completed)
new_version = candidate(completed, extra)
assert old_version == completed and len(new_version) == 3
assert candidate(completed, extra) == new_version
wrong = deepcopy(extra)
wrong[0]["close"] = 99
try:
    candidate(completed, wrong)
except ValueError as error:
    print("候选未提交:", error)
else:
    raise AssertionError("不应接受变化的拼缝")
assert old_version == completed
```

这个程序没有把新结果写回`old_version`。因此，差异检查失败时，旧数据仍在。它也没有为了让两个来源一致而改变日期、填零或放宽复权条件。相同输入重复执行得到相同候选，避免一次中断后生成多个同日版本却无法辨别。

## 4. 真正提交时，边界应落在哪里

如果数据保存在数据库里，候选表验收通过后再进入事务，并使用唯一键约束；如果保存在文件里，先完整写入新文件及其校验信息，再更新当前版本指向。都应保留上一版，不能边读远端边改唯一的一份正式数据。

新旧价格真的不一致时，应让修订成为显式决定。价格变化可能有合法解释，拒绝自动覆盖不等于认定某个来源错误。尤其不同复权、不同目标日和字段映射差异，需要先恢复成相同语义才具备比较资格。

对于取数函数本身，也不要由文章替你做无条件自动切换。错误参数、无权限和合法空结果不应默认触发另一个供应方请求；这篇只为已经取得的候选段划定数据提交边界。

## 5. FAQ：常见问题

**Q：1. 已经取得整段新数据，还需要旧段吗？**

**A：** 需要，至少在候选验收和保留版本期限内。旧段是解释变化和回滚的依据，不应在新响应返回的瞬间就被删除。

**Q：2. 两边收盘价一致，就能把量额一起拼了吗？**

**A：** 不能。OHLC检查不证明成交量、成交额单位或历史覆盖一致；依赖这些字段的任务应另外验证，而不是把未知列补零。

**Q：3. 哪个日期应该作为拼缝？**

**A：** 选择双方真实返回、查询口径一致的一个或多个已结束交易日。没有共同日期时应增加对账依据，不能仅靠字符串上的首尾连续放行。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

## 6. 小结

把“取得候选”“验收拼缝”和“正式提交”分成三个动作。切源留下来源戳，旧版本不会被候选错误碰到，后续指标变化才有可追溯的解释。

## 7. 参考

- [日线适配器的明确边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
