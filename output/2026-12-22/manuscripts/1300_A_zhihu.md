# 分钟策略验证很漂亮，可能只是把相邻窗口拆到了两边

**一句话回答：** 分钟数据的验证可信度取决于评估时刻能否只看到过去，而不是训练集和验证集是否各占某个百分比。

## 1. 先问成绩来自怎样的拆分

如果相邻两行都使用过去一小时价格，它们的大部分输入相同。随机抽取会让模型在训练时接触与验证几乎一样的片段。更隐蔽的是标签：当天的记录可能要等到第二天才能知道答案。把记录日留在训练段，并不意味着答案也留在里面。

所以我会先给每条样本画三个点：观察时刻、特征所需的最早时刻、答案完成的最晚时刻。模型只负责拟合，边界由这三个点决定。任何模型选型之前，这个账都应能单独检查。

## 2. 过去数据能不能给验证使用

可以使用过去，但必须分清用途。验证第一条记录需要过去12根价格，这12根可以来自评估段之前；它们只负责把特征算出来。模型权重、归一化统计和阈值都应由训练段决定，不能因为已经把验证数据加载到内存就一起重新拟合。

|检查问题|合格条件|
|---|---|
|训练答案何时可知|早于验证边界及隔离要求|
|验证特征读到哪里|不晚于该次预测时点|
|末尾答案是否完整|在指定评估范围内完成|
|缺失日期怎么办|单独记缺口，不把缺口变成分钟|

跨日窗口是否允许取决于定义。有的研究明确使用昨日尾盘，有的只允许日内窗口；两者都能实现，关键是不要默默切换。

## 3. 从哪里拿到带时间的候选记录

QuantDash 的 klines.get 可显式传 period="5m"、起止毫秒和复权口径。下面保留了从接口到日期字段的路径，真实执行前还要确认账户分钟权限及范围。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
tz = ZoneInfo("Asia/Shanghai")
start = int(datetime(2026, 12, 1, tzinfo=tz).timestamp() * 1000)
end = int(datetime(2026, 12, 11, tzinfo=tz).timestamp() * 1000)
frame = qd.klines.get("600000.SH", period="5m", start_time=start,
                      end_time=end, adjust="none", to_dataframe=True)
frame = frame.sort_values("timestamp")
print(frame[["timestamp", "trade_date", "close"]].tail())
```

查到的 trade_date 只表示返回记录的市场日期。它不会替你证明所有交易日都有数据，也不会解释为什么某段缺失。接口时间标签和最后一根是否闭合尚未确认时，应先将相关记录排除出模型输入。

## 4. 把跨日依赖直接写进拆分器

```python
from datetime import date, timedelta

# 合成日期和依赖区间；不是交易日历，也不是行情结果。
days = [date(2026, 12, 1) + timedelta(days=i) for i in range(8)]
samples = [dict(day=days[i], feature_start=days[i-1],
                label_end=days[i+1]) for i in range(1, 7)]

def split(samples, train_days, valid_days, embargo_days=1):
    train_set, valid_set = set(train_days), set(valid_days)
    boundary = min(valid_set)
    train = [s for s in samples if s["day"] in train_set
             and s["label_end"] < boundary - timedelta(days=embargo_days)]
    valid = [s for s in samples if s["day"] in valid_set
             and s["label_end"] <= max(valid_set)]
    warmup = [d for d in days if d < boundary and
              any(s["feature_start"] <= d < s["day"] for s in valid)]
    assert not ({s["day"] for s in train} & valid_set)
    assert all(s["label_end"] < boundary for s in train)
    assert all(s["feature_start"] < s["day"] for s in valid)
    return train, valid, warmup

train, valid, warmup = split(samples, days[:4], days[4:])
print({"train": train, "valid": valid, "warmup": warmup})
```

代码中的八个连续日期是合成材料，目的是观察标签跨界，而非模拟交易所日历。评估段之前的可用日期单列为 warmup，不进入训练拟合。自然日隔离只是易读示例，落地时应换成业务确认的交易行或会话规则，并保留同一事件的完整窗口。

## 5. 真正需要保存的是边界说明

建议每个块记录来源查询参数、训练标签最晚结束点、评估首尾、预热行数、缺数数目及剔除原因。别人重新运行后，先比较这些信息，再比较分数。若输入范围变了，分数变化不能直接归因于模型参数。

时间分块不支持“成绩一定可靠”的推论。反复根据同一验证段改策略，仍然会把那段数据的信息带回设计。保留尚未用于调参的最终时段、约束可尝试的方案数量，以及解释没有样本的块，都是后续需要完成的研究工作。

## 6. FAQ

**Q：1. 是不是只要按时间排序就行？**

**A：** 排序解决行顺序，不解决未来标签跨界。必须再检查特征与答案各自依赖的范围。

**Q：2. 缺几根能直接往前填吗？**

**A：** 填充会改变特征的时间含义。先确认是否允许携带旧值、最长陈旧时间及缺失原因，没有规则就保留缺口。

**Q：3. 隔离期应该选几天？**

**A：** 从标签最长跨度及窗口重叠程度推导，并用实际交易时间验证；示例的一天不构成通用参数推荐。

## 7. 小结

一个可解释的验证方案会交代每条答案何时可知、每个窗口用了哪些过去记录，以及为何剔除部分样本。先守住这些条件，再讨论模型成绩。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=strategy&utm_source=zhihu)
