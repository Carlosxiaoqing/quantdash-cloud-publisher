# 用 Python 给自选股做涨跌分布表：均值、中位数和剔除最高项

**一句话回答：** 固定开盘前的自选名单，用同一时点的有效报价计算等权涨幅，再并列中位数、涨跌家数与剔除最高项的均值，识别少数样本的牵引。

## 1. 先把统计分母写在表头

五只自选股只收回四条有效快照，其中一只涨百分之十，其余分别下跌百分之一、二、一。四条加总再除以四得到正百分之一点五。把第五只按平盘填进去会得到另一个均值，还会多报一只平盘股。应该同时保留计划数、有效数和缺少的代码。

| 输出|本例结果|解释 |
| --- | --- | --- |
| 等权均值|1.5%|每个有效样本权重相等 |
| 中位数|-1%|中间两项的平均 |
| 上涨下跌平盘|1、3、0|不含缺报 |
| 去掉 A|约 -1.33%|对最大项敏感 |

## 2. 用 Python 复现关键步骤

函数按完整代码去重，以十进制字符串模拟最新价和昨收。先排除无效分母，再做横截面统计。并列最高时按排好序的代码只移除第一只，保留被移除者的身份。若只剩一条有效观测，剔除后不返回虚假的零收益。

```python
from statistics import mean, median
from decimal import Decimal as D

def breadth(pool, prices):
    delta, missing = {}, []
    for s in sorted(set(pool)):
        if s not in prices:
            missing.append(s)
            continue
        last, prev = map(D, prices[s])
        if not (last.is_finite() and prev.is_finite() and min(last, prev) > 0):
            missing.append(s)
            continue
        delta[s] = 100 * (last / prev - 1)
    if not delta:
        return {"missing": missing}
    largest = max(delta, key=delta.get)
    rest = [x for s, x in delta.items() if s != largest]
    x = list(delta.values())
    return dict(avg=mean(x), mid=median(x), up=sum(v > 0 for v in x),
                down=sum(v < 0 for v in x), flat=x.count(0), missing=missing,
                excluded=largest, without=mean(rest) if rest else None)

print(breadth("ABCDE", {"A": ("110", "100"), "B": ("99", "100"),
                        "C": ("98", "100"), "D": ("99", "100")}))
```

## 3. 接到获权数据源

真实数据先用单标的核验字段，再以 symbols 传入固定名单。下方 list 只演示两个代码，实际应替换为当天冻结版本。把每行 last_price 和 prev_close 转为字符串传给函数之前，核对毫秒 timestamp 与交易日。整池调用需要另行授权，不能让它偷偷替换自选股范围。

```python
from quantdash import QuantDash

def read(scope):
    qd = QuantDash()
    if scope == "daily":
        return qd.klines.get("600519.SH", period="1d", count=1, adjust="none")
    if scope == "one":
        return qd.quotes.get(symbols=["600519.SH"])
    if scope == "list":
        return qd.quotes.get(symbols=["600519.SH", "000001.SZ"])
    if scope == "pool":
        return qd.quotes.get(universes="CN_Stock")
    raise ValueError(scope)
```

## 4. 适用范围与排查顺序

这个指标不代表指数涨幅或账户盈亏。还要检查停牌股的旧报价、除权参考价和同一代码的重复记录。若不同来源的昨收定义不一致，就按来源分组统计。把时点落后的样本排除后应重新报告覆盖率。

## 5. FAQ

**Q：1. 剔除最大项是不是在删掉真实信息？**

**A：** 完整均值必须保留。移除一项只做敏感性诊断，并在旁边标明代码及剩余样本量。

**Q：2. 为什么不用涨幅总和表示组合表现？**

**A：** 同一篮子增加样本会改变求和尺度。真实组合还涉及持仓数量、权重、成本和现金，等权结果只描述这个截面。

## 6. 小结

验收时核对涨跌平三类之和等于有效数，再确认有效数和缺失数之和等于计划数。这样读者能复原每一个百分比的分母。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
