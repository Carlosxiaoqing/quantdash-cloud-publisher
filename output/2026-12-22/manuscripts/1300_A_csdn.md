# Python分钟数据验证：按日期分块，清除跨界标签与预热泄漏

**一句话回答：** 先保留时间和依赖区间，再按日期划分训练与验证；随机打乱五分钟记录会把高度重叠的窗口放到两边。

## 1. 为什么一列日期还不够

分钟特征经常用到前若干根，标签又可能使用未来若干根。即使一行的记录时间在训练段，标签也可能在验证段结束；只比较这一行的时间仍会越界。拆分单位应包含样本时点、最早特征依赖和最晚标签依赖。

例如以当天最后一个窗口预测下一交易日的变化，把当天整日放进训练集，依然可能读取下一日价格。正确处理不是把日期字符串删掉，而是检查每条标签的终点。预热数据用于计算验证特征，不用于重新训练、拟合标准化器或选择参数。

## 2. 固定接口输入与实际可用范围

安装 quantdash 并在环境中配置 QUANTDASH_API_KEY 后，可使用以下查询框架。这里显式指定不复权、五分钟和毫秒时间范围，避免 notebook 的默认参数改变实验。接口返回的行数和时间必须核对，不保证给定区间数据齐全，也不凭首尾两行判定每个交易日连续。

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

SDK将时间戳转换为市场时区下的 trade_date。该字段适合作为本地分组依据，但不是官方交易日历。某日没有数据时记录缺口，不生成虚构五分钟行。最后一根的闭合状态需要另外核实标签规则，不能仅因它已出现在响应中就用于训练。

## 3. 依赖范围和三个数据角色

|角色|允许操作|禁止混入|
|---|---|---|
|训练段|拟合模型及训练内变换|验证成绩反向选取训练记录|
|隔离段|排除跨界标签|当成额外训练样本|
|验证预热|计算因果特征|拟合均值、调参或作为评估行|
|评估段|用冻结参数产生预测|读取评估时点之后的特征|

窗口的含义应按真实交易行定义。例如过去12根与过去60个自然分钟在午休时不同。先从已经确认的可用行建立依赖，再将依赖映射到交易日块；不能用补零消掉停牌造成的不连续。

## 4. 完整的离线拆分示例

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

上例为了看清边界使用连续合成日期，不将其解释成真实交易日。embargo_days 是本地自然日演示参数；实际分钟系统应按经过核验的交易时段或有效行序号实施隔离。训练标签终点严格早于验证边界，验证末端标签超出块的记录也被剔除。跨日特征可读取过去的预热，但不能读取未来价格。

## 5. 如何验收而不夸大结果

核对训练和验证样本日不相交只是第一项。还应输出训练标签的最大终点、最早验证时点、各块丢弃数和预热来源。若一个多行事件窗口必须整体评估，应给它固定事件ID，并将整组分配到同一个块；不要逐行随机抽取。

隔离长度取决于标签跨度和特征定义，并不存在对所有策略都正确的一个常数。该示例不支持证明信号具有预测力；多次看验证成绩仍会造成选择偏差。最终保留段应在方案冻结后使用，缺数和权限不足先报告，不能用验证期未来行补齐训练。

## 6. FAQ

**Q：1. 分块之后还能随机排列训练行吗？**

**A：** 若模型只需要独立样本，可在训练块内部按其要求排列；块归属和依赖边界必须先固定，时间相关模型则还要保留顺序。

**Q：2. 验证特征使用训练末尾数据算泄漏吗？**

**A：** 只使用当时已知的过去数据可以作为预热。若同时用验证数据拟合标准化参数，或标签跨进评估段，就不是同一回事。

**Q：3. 为什么没有回测收益表？**

**A：** 这里验证的是拆分合同和依赖隔离，代码未执行行情查询，分块正确也不等于策略有效，不能据此编造收益。

## 7. 小结

把样本时间、特征起点和标签终点写清，才能判断是否跨块。查询范围、有效日期和剔除原因一起保存，比一个随机种子更能解释实验。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
