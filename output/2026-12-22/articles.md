# QuantDash 2026-12-22 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-22_1300_A_csdn -->
#### CSDN

来源：Sheet2 第247行｜用 Python 给分钟交易想法做时间分块验证，别随机打乱时间序列

标题：Python分钟数据验证：按日期分块，清除跨界标签与预热泄漏

摘要：用时间块组织分钟样本，显式管理训练标签结束时间、验证预热及隔离段。

正文：

**一句话回答：** 先保留时间和依赖区间，再按日期划分训练与验证；随机打乱五分钟记录会把高度重叠的窗口放到两边。

##### 1. 为什么一列日期还不够

分钟特征经常用到前若干根，标签又可能使用未来若干根。即使一行的记录时间在训练段，标签也可能在验证段结束；只比较这一行的时间仍会越界。拆分单位应包含样本时点、最早特征依赖和最晚标签依赖。

例如以当天最后一个窗口预测下一交易日的变化，把当天整日放进训练集，依然可能读取下一日价格。正确处理不是把日期字符串删掉，而是检查每条标签的终点。预热数据用于计算验证特征，不用于重新训练、拟合标准化器或选择参数。

##### 2. 固定接口输入与实际可用范围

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

##### 3. 依赖范围和三个数据角色

|角色|允许操作|禁止混入|
|---|---|---|
|训练段|拟合模型及训练内变换|验证成绩反向选取训练记录|
|隔离段|排除跨界标签|当成额外训练样本|
|验证预热|计算因果特征|拟合均值、调参或作为评估行|
|评估段|用冻结参数产生预测|读取评估时点之后的特征|

窗口的含义应按真实交易行定义。例如过去12根与过去60个自然分钟在午休时不同。先从已经确认的可用行建立依赖，再将依赖映射到交易日块；不能用补零消掉停牌造成的不连续。

##### 4. 完整的离线拆分示例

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

##### 5. 如何验收而不夸大结果

核对训练和验证样本日不相交只是第一项。还应输出训练标签的最大终点、最早验证时点、各块丢弃数和预热来源。若一个多行事件窗口必须整体评估，应给它固定事件ID，并将整组分配到同一个块；不要逐行随机抽取。

隔离长度取决于标签跨度和特征定义，并不存在对所有策略都正确的一个常数。该示例不支持证明信号具有预测力；多次看验证成绩仍会造成选择偏差。最终保留段应在方案冻结后使用，缺数和权限不足先报告，不能用验证期未来行补齐训练。

##### 6. FAQ

**Q：1. 分块之后还能随机排列训练行吗？**

**A：** 若模型只需要独立样本，可在训练块内部按其要求排列；块归属和依赖边界必须先固定，时间相关模型则还要保留顺序。

**Q：2. 验证特征使用训练末尾数据算泄漏吗？**

**A：** 只使用当时已知的过去数据可以作为预热。若同时用验证数据拟合标准化参数，或标签跨进评估段，就不是同一回事。

**Q：3. 为什么没有回测收益表？**

**A：** 这里验证的是拆分合同和依赖隔离，代码未执行行情查询，分块正确也不等于策略有效，不能据此编造收益。

##### 7. 小结

把样本时间、特征起点和标签终点写清，才能判断是否跨块。查询范围、有效日期和剔除原因一起保存，比一个随机种子更能解释实验。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-22_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第234行｜同一只 A 股当日分时和历史 5 分钟线，如何在收盘后做交接而不重复记一根？

标题：当日分时交接历史五分钟线：先核口径，再按唯一键归档

摘要：区分当日分时和指定日期历史线，用口径门禁、日期核验及版本保留避免重复归档。

正文：

**一句话回答：** 两份数据只有在标的、周期、时间标签和复权口径均确认相容时才能交接；相同时间戳去重不能替代这些确认。

##### 1. 交接问题不是简单去重

盘中缓存记录观察过程，收盘后历史查询承担归档补全。最后一个时间戳在两边出现很常见，但相同时间戳不一定对应相同区间，也不保证价格没有修订。若直接 concat 后 keep="last"，看起来只剩一行，实际上可能把不同口径混进了一条曲线。

先把交接拆成两个问题：两端记录能否被比较，以及比较后选用哪个版本。前一个由接口合同和样本核验决定，后一个由归档政策决定。未经核实的响应应保留在待审区，不能靠重命名字段使它们看起来相同。

##### 2. 两种调用的参数并不对称

当前核对的SDK 0.1.0中，klines.intraday 接受 symbol、period、count 和 to_dataframe，指向当日分时；它不支持传入日期、start_time 或 adjust。历史 klines.get 则能显式传起止毫秒和 adjust。以下两个调用展示差异，历史日期是示例，不能将当日响应误记成这个历史日期。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
tz = ZoneInfo("Asia/Shanghai")
start = int(datetime(2026, 12, 18, tzinfo=tz).timestamp() * 1000)
end = int(datetime(2026, 12, 19, tzinfo=tz).timestamp() * 1000)
# intraday 只读调用当日；SDK 0.1.0 没有日期或 adjust 参数。
observed = qd.klines.intraday("600000.SH", period="5m", to_dataframe=True)
historical = qd.klines.get("600000.SH", period="5m", start_time=start,
                           end_time=end, adjust="none", to_dataframe=True)
print(observed[["timestamp", "close"]].tail())
print(historical[["timestamp", "close"]].tail())
```

把历史查询设为 adjust="none" 只能确定这一侧的请求参数，不能证明分时也是同一复权。应额外核实两端标签和价格口径；无法确认时停止自动合并。分钟权限和可查日期也以实际账户响应为准，这里不推导港美历史分钟覆盖。

##### 3. 唯一归档键和观察记录

|信息|归档用途|
|---|---|
|symbol、period|区分标的与粒度|
|adjust、标签方向、时区|确认同一根的含义|
|timestamp|定位该合同下的记录|
|expected_date|拒绝隔日混入|
|来源及观察版本|解释交接覆盖与价格变更|

键不能只用日期，否则整天只剩一根；也不能只用股票代码和时间戳，否则不同复权可能相互覆盖。若使用结束标签，还要确认午休、收盘边界如何编号。若使用开始标签，需另外判断该区间是否结束。归档前不凭固定五分钟加法跨越会话边界。

##### 4. 把重复、修订和跨日分开处理

```python
from copy import deepcopy

# 下列合同值只描述离线示例，不能替代接口口径核实。
contract = ("600000.SH", "5m", "none", "end", "Asia/Shanghai")
a = {"timestamp": 1000, "trade_date": "2026-12-18", "close": 10.0}
b = {"timestamp": 1000, "trade_date": "2026-12-18", "close": 10.1}
c = {"timestamp": 2000, "trade_date": "2026-12-19", "close": 10.2}

def handover(live, history, expected_date, live_contract, history_contract):
    archive, review = {}, []
    if live_contract is None or live_contract != history_contract:
        return [], [{"reason": "unverified_contract", "live": deepcopy(live),
                     "history": deepcopy(history)}]
    for source, rows in (("intraday", live), ("historical", history)):
        for row in rows:
            if row["trade_date"] != expected_date:
                review.append({"reason": "date_mismatch", "source": source,
                               "row": deepcopy(row)})
                continue
            key = (live_contract, row["timestamp"])
            if key in archive:
                archive[key]["observations"].append((source, deepcopy(row)))
                archive[key]["conflict"] |= archive[key]["chosen"] != row
            else:
                archive[key] = {"chosen": deepcopy(row),
                                "observations": [(source, deepcopy(row))],
                                "conflict": False}
            if source == "historical":
                archive[key]["chosen"] = deepcopy(row)
    return list(archive.values()), review

rows, review = handover([a, c], [b], "2026-12-18", contract, contract)
assert len(rows) == 1 and rows[0]["conflict"]
assert review[0]["reason"] == "date_mismatch"
assert not handover([a], [b], "2026-12-18", None, contract)[0]
print(rows, review)
```

合成例子中同一根有两次不同价格，归档只保留一个 chosen，同时 observations 保存两个观察版本并标记 conflict。历史优先是示例政策，不意味着历史响应永远正确。生产实现可将冲突送人工核查而不自动选用；至少不能悄悄丢掉冲突证据。跨日分时则单独进入 review，绝不改日期后塞回目标日。

##### 5. 收盘归档验收清单

先报告两端实际最早最晚时间、日期集合、重复键数、价格冲突数、拒绝数和口径核查状态，再报告成功写入根数。任务中断后重放应使用相同键，并保留此前版本；不能每次生成一个新的归档ID导致重复。

归档查询成功不证明最后一根已最终定稿，延迟修订仍须按版本政策处理。完整响应在授权允许范围内本地保存，派生展示只读取通过合同门禁的部分。此流程只解决交接一致性，不恢复逐笔成交，也不承诺历史完整或自动闭合判断。

##### 6. FAQ

**Q：1. 分时方法能补昨天吗？**

**A：** 所核对版本的 intraday 方法是当日接口且无日期参数。历史日期应使用具备相应权限的历史查询，不能给分时方法添加不存在的参数。

**Q：2. 历史返回更多行就直接覆盖吗？**

**A：** 先确认口径，再按键核对。更多行不等于更可靠，冲突行和跨日行都需要单独记录。

**Q：3. 怎样判断交接完成？**

**A：** 合同已确认、目标日期匹配、重复和冲突有去向、缺口已披露，并保存所选版本；单看程序没有异常不足以确认完成。

##### 7. 小结

先确认两端描述的是同一种五分钟记录，再建立包含口径的唯一键。重复写入、版本修订和跨日污染分别有记录，交接过程才可追溯。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-22_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第247行｜用 Python 给分钟交易想法做时间分块验证，别随机打乱时间序列

标题：分钟策略验证很漂亮，可能只是把相邻窗口拆到了两边

摘要：解释时间序列验证中最容易忽视的标签越界、验证预热和交易缺口。

正文：

**一句话回答：** 分钟数据的验证可信度取决于评估时刻能否只看到过去，而不是训练集和验证集是否各占某个百分比。

##### 1. 先问成绩来自怎样的拆分

如果相邻两行都使用过去一小时价格，它们的大部分输入相同。随机抽取会让模型在训练时接触与验证几乎一样的片段。更隐蔽的是标签：当天的记录可能要等到第二天才能知道答案。把记录日留在训练段，并不意味着答案也留在里面。

所以我会先给每条样本画三个点：观察时刻、特征所需的最早时刻、答案完成的最晚时刻。模型只负责拟合，边界由这三个点决定。任何模型选型之前，这个账都应能单独检查。

##### 2. 过去数据能不能给验证使用

可以使用过去，但必须分清用途。验证第一条记录需要过去12根价格，这12根可以来自评估段之前；它们只负责把特征算出来。模型权重、归一化统计和阈值都应由训练段决定，不能因为已经把验证数据加载到内存就一起重新拟合。

|检查问题|合格条件|
|---|---|
|训练答案何时可知|早于验证边界及隔离要求|
|验证特征读到哪里|不晚于该次预测时点|
|末尾答案是否完整|在指定评估范围内完成|
|缺失日期怎么办|单独记缺口，不把缺口变成分钟|

跨日窗口是否允许取决于定义。有的研究明确使用昨日尾盘，有的只允许日内窗口；两者都能实现，关键是不要默默切换。

##### 3. 从哪里拿到带时间的候选记录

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

##### 4. 把跨日依赖直接写进拆分器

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

##### 5. 真正需要保存的是边界说明

建议每个块记录来源查询参数、训练标签最晚结束点、评估首尾、预热行数、缺数数目及剔除原因。别人重新运行后，先比较这些信息，再比较分数。若输入范围变了，分数变化不能直接归因于模型参数。

时间分块不支持“成绩一定可靠”的推论。反复根据同一验证段改策略，仍然会把那段数据的信息带回设计。保留尚未用于调参的最终时段、约束可尝试的方案数量，以及解释没有样本的块，都是后续需要完成的研究工作。

##### 6. FAQ

**Q：1. 是不是只要按时间排序就行？**

**A：** 排序解决行顺序，不解决未来标签跨界。必须再检查特征与答案各自依赖的范围。

**Q：2. 缺几根能直接往前填吗？**

**A：** 填充会改变特征的时间含义。先确认是否允许携带旧值、最长陈旧时间及缺失原因，没有规则就保留缺口。

**Q：3. 隔离期应该选几天？**

**A：** 从标签最长跨度及窗口重叠程度推导，并用实际交易时间验证；示例的一天不构成通用参数推荐。

##### 7. 小结

一个可解释的验证方案会交代每条答案何时可知、每个窗口用了哪些过去记录，以及为何剔除部分样本。先守住这些条件，再讨论模型成绩。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=strategy&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-22_1500_A_csdn -->
#### CSDN

来源：Sheet2 第251行｜同一个 notebook 多次运行，怎样避免两段不同复权的历史拼成一条线？

标题：Notebook历史线防混接：把复权、粒度和数据版本放进对象合同

摘要：DataFrame变量名会变，数据合同不能丢；合并前比较身份并拒绝口径冲突。

正文：

**一句话回答：** 每次查询显式传adjust，并把证券、周期、截止与版本绑定在对象上；只有合同相同的数据才允许追加。

##### 1. 变量名为什么不够可靠

在长会话里，df今天代表不复权价格，下一次运行又代表后复权。列名仍是close，类型仍是DataFrame，concat不会提醒口径改变。图上出现一次大跳跃后再查，很难判断来自市场、复权还是执行顺序。

防错位置应在数据进入内存时，而不是画图前人工回忆。给每份结果一个明确合同，并让所有合并入口强制比较。变量可以重命名，但合同随数据流动。一个单独贴在图例上的字符串没有约束力，因为旧图例也可能被新变量复用。

##### 2. 两次查询都显式指定复权

下面使用QuantDash获取相同标的和研究截止下的两种表示。安装quantdash并在环境中设置QUANTDASH_API_KEY。示例不说明两个序列价格倍率，也不声称当前账户的复权数据完整。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
common = dict(period="1d", count=30, end_time=1797638400000, to_dataframe=True)
unadjusted = qd.klines.get("600000.SH", adjust="none", **common)
backward = qd.klines.get("600000.SH", adjust="backward", **common)
print(len(unadjusted), len(backward))
# 两个对象独立保存和绘图，不按变量名判断它们是否兼容。
```

源码核实get会将显式adjust传给接口。返回DataFrame包含价格和日期，但不自动携带本文设计的合同对象，因此调用方必须从真实请求参数绑定元数据。不能查询后随手把adjust列填成希望看到的口径。

##### 3. 合并身份和查询证据分层保存

|元数据|合并要求|
|---|---|
|symbol|相同完整代码|
|period|相同时间粒度|
|adjust|相同复权方式|
|cutoff_ms|相同研究截止|
|version|同一已确认观察版本|
|start/count|保留各段查询证据，可不同|

截止相同仍可能在两次取数间发生修订，所以本例额外要求同一版本。版本是本地保存的输入身份，不是服务自动颁发的修订号。要跨截止或版本追加，应显式核对重叠区并建立新版本，不能简单去掉字段让比较通过。

##### 4. 完整的对象与合并门禁

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Contract:
    symbol: str
    period: str
    adjust: str
    cutoff_ms: int
    version: str

@dataclass(frozen=True)
class Series:
    contract: Contract
    rows: tuple  # 每项为 (timestamp, close) 的不可变元组。

def append_series(left, right):
    if left.contract != right.contract:
        raise ValueError("incompatible_price_contract")
    data = dict(left.rows)
    if len(data) != len(left.rows):
        raise ValueError("duplicate_left_timestamp")
    for ts, price in right.rows:
        if ts in data and data[ts] != price:
            raise ValueError("conflicting_overlap")
        data[ts] = price
    return Series(left.contract, tuple(sorted(data.items())))

raw = Contract("600000.SH", "1d", "none", 2000, "snapshot-1")
adj = Contract("600000.SH", "1d", "backward", 2000, "snapshot-1")
a, b = Series(raw, ((1000, 10.0),)), Series(adj, ((2000, 50.0),))
# 合成价格。交换运行顺序仍应拒绝混合。
for x, y in [(a, b), (b, a)]:
    try:
        append_series(x, y)
    except ValueError as e:
        assert str(e) == "incompatible_price_contract"
    else:
        raise AssertionError("mixed_contract_accepted")
print(append_series(a, Series(raw, ((2000, 10.2),))))
```

例子用不可变数据类保存合同，价格行也转为嵌套元组，避免仅冻结最外层却留下可修改字典。两种复权无论先后都拒绝；同合同重叠行价格不同也拒绝，杜绝keep="last"悄悄覆盖。实际转换DataFrame时应逐行校验、排序并处理重复；示例timestamp只是合成键。

##### 5. 如何修改分析而不污染旧结果

建议notebook只负责展示，查询函数返回有合同的对象，计算函数接收对象并将合同写入结果。想看另一种复权就创建新对象和独立图，不覆盖缓存目录。任务重启时同时读数据和元信息，缺一份就拒绝恢复。

本地门禁不支持把一条复权曲线自动变成另一条，也不能用一个常数比率完成跨除权日转换。真正转换需要已核实的因子与基准。如果查询本身不足、数据修订或合同标签误写，类型封装仍可能失败；因此请求参数和原始响应身份必须可追溯，不能把封装当成数据真实性保证。

##### 6. FAQ

**Q：1. DataFrame.attrs能代替封装吗？**

**A：** 可以辅助记录，但有些变换可能丢失或不检查attrs。关键是所有合并入口强制比较，而不只是存一份字典。

**Q：2. 不同截止一定不能拼吗？**

**A：** 可以设计专门的核验流程，再建立新的完整版本；本文通用追加函数保守拒绝跨截止混接。

**Q：3. 同名列为什么不能直接对齐？**

**A：** 列名描述字段，不描述复权、范围及观察版本。相同close列可能有不同经济含义。

##### 7. 小结

把查询口径变成随数据同行的合同，在合并入口执行检查，才能让notebook重跑顺序不再决定价格序列含义。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-22_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第238行｜盘口转存只保留前两档够吗？如何把原五档和研究抽取结果分开

标题：盘口界面只看两档，存档仍要保留完整输入：分开原始层与展示层

摘要：先保存获授权的完整盘口，再派生两档视图，用输入摘要关联展示与数据版本。

正文：

**一句话回答：** 显示两档可以节省界面空间，但不应裁掉获授权存档中的其余档位；完整输入与派生视图用版本身份关联。

##### 1. 一次切片可能抹掉未来复查的依据

界面只容得下两行买卖盘，于是程序把价格和数量都切成[:2]，再把这个对象存到文件。过几天研究需要查看第三至第五档，发现当时的输入已经丢了。问题不在界面简洁，而在把展示对象当成数据对象。

设计两层即可避免：第一层保存所接收的完整盘口及时间，第二层只引用第一层生成展示。派生视图可以重新构建，输入层不能被UI修改。是否可以保存、保存多久、能否分享仍由数据授权决定，完整保存不是授权豁免。

##### 2. 批量接口的返回形态

QuantDash的depth.batch在所核对版本返回symbol到盘口字典的映射；单个盘口包含买卖价格数组、数量数组和毫秒timestamp。这里用两个代码说明输入形态，不代表真实数据已经获取，也不保证每个响应都有五档。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
books = qd.depth.batch(["600000.SH", "000001.SZ"], max_workers=1)
for symbol, book in books.items():
    print(symbol, book.get("timestamp"), len(book.get("bid_prices", [])))
# books 为 symbol -> 盘口字典；后续保存前还需核对授权和完整字段。
```

SDK按批处理请求不等于跨标的同一时刻快照。每只标的都必须保留自己的timestamp，不应用任务开始时间覆盖。接口叫五档也不代表任意深度，更不说明可以按任意历史时间恢复订单簿。

##### 3. 原始层与视图层各自保留什么

|层次|必要内容|能否随界面裁剪|
|---|---|---|
|输入层|完整响应字段、真实timestamp、来源和观察身份|不能|
|派生层|前两档、请求显示层数、实际可用层数|可以重建|
|关联信息|输入内容摘要与转换版本|不能缺少|

价格和数量的位置必须保持关联，不能单独排序。原输入两档就只展示两档，零档就显示为空，不复制上一档凑五档。数量为0、字段为None和完全缺档也不相同；视图应保留这些差别，不为了绘图方便统一补0。

##### 4. 完整的派生视图示例

```python
import json
import hashlib
from copy import deepcopy
from itertools import zip_longest

FIELDS = ["bid_prices", "bid_volumes", "ask_prices", "ask_volumes"]

def views(book, levels=2):
    if levels < 0:
        raise ValueError("negative_levels")
    raw = deepcopy(book)
    canonical = json.dumps(raw, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    result = {"symbol": raw["symbol"], "timestamp": raw["timestamp"],
              "input_sha256": digest, "levels_requested": levels}
    for side in ["bid", "ask"]:
        pairs = list(zip_longest(raw[side+"_prices"], raw[side+"_volumes"], fillvalue=None))
        result[side] = [dict(level=i+1, price=p, volume=v,
                            complete=p is not None and v is not None)
                        for i, (p, v) in enumerate(pairs[:levels])]
        result[side+"_observed_levels"] = len(pairs)
    return raw, result

# 5、2、0档都是合成样本；保留零量，不把它变成缺失。
for n in [5, 2, 0]:
    book = dict(symbol="600000.SH", timestamp=1000,
                bid_prices=[10-i/100 for i in range(n)], bid_volumes=[0]*n,
                ask_prices=[10.1+i/100 for i in range(n)], ask_volumes=[20]*n)
    before = deepcopy(book)
    raw, ui = views(book)
    assert book == before and raw == before
    assert len(ui["bid"]) == min(2, n) and len(raw["bid_prices"]) == n
    if ui["bid"]:
        ui["bid"][0]["volume"] = 999
        assert raw["bid_volumes"][0] == 0
    print(n, ui["input_sha256"], ui["bid_observed_levels"])
```

这里用规范JSON的SHA-256标识输入内容，不用它推断数据来自官方或没有缺项。deepcopy让UI修改不影响保存的输入。zip_longest保留价格数量不齐的位置，complete指出缺配对；请求两档不会反向裁剪raw。代码未进行真实存盘，也未执行合成断言。

##### 5. 落盘与重建时的验收

实际系统先在授权范围内持久保存完整输入和元数据，再发布引用该输入的视图；中断时不能让视图指向一份从未保存的内容。重建时核对摘要、字段和转换版本，发现摘要不符则拒绝使用。视图不应包含密钥、Cookie或其他凭证。

归档完整性只针对已经收到的数据，不支持声称真实市场五档绝对完整。多个标的异步返回、接口延迟和空档编码需要独立说明。这里没有历史盘口、交易执行或数据再分发保证；研究者也不能仅凭多存三档推断市场流动性结论。

##### 6. FAQ

**Q：1. 两档界面需要请求五次吗？**

**A：** 不需要按档位分别请求。使用实际响应派生两档视图，数量和权限以接口及账户为准。

**Q：2. 输入摘要能证明真实行情吗？**

**A：** 不能。它用于关联和检查本地内容是否变化，不证明上游真实性或覆盖完整。

**Q：3. 没有授权完整保存怎么办？**

**A：** 遵循授权允许的范围和期限，必要时只保留获准的派生记录，并明确未来复查能力受限。

##### 7. 小结

展示裁剪只发生在派生层，获准保存的输入保留完整字段和真实时间。两层分开后，界面调整不会悄悄改变研究依据。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-22_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第251行｜同一个 notebook 多次运行，怎样避免两段不同复权的历史拼成一条线？

标题：同一个notebook重跑后曲线断了，先查是不是混了复权口径

摘要：用不可变数据身份管理长会话中的价格对象，拒绝同列名下的不同含义。

正文：

**一句话回答：** 如果两个close列分别是不复权和后复权，它们不应被当成一条连续价格线；相同变量名无法证明兼容。

##### 1. 重跑顺序有时比代码本身更隐蔽

notebook允许先执行下面的单元，再回来改上面的参数。一个变量被赋值之后，旧单元可能还保留对它的解释。数据类型、索引和列名都对，图却已经不是想象中的那种价格表示。此时直接归因于SDK，会错过最需要检查的内存状态。

我的建议是给数据一个身份证：哪只证券、什么周期、哪种复权、哪个研究截止以及哪一份输入版本。后面的函数读身份证，而不是相信变量叫raw还是adjusted。两份数据能不能合并应是明确判断，不应靠绘图时有没有明显跳点来发现。

##### 2. 先把默认值从实验里拿走

QuantDash日线方法允许显式填写adjust。以下路径分别请求两种口径，真实运行前须准备环境密钥及权限。代码没有执行结果，不能从这里判断复权倍率或可查范围。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
common = dict(period="1d", count=30, end_time=1797638400000, to_dataframe=True)
unadjusted = qd.klines.get("600000.SH", adjust="none", **common)
backward = qd.klines.get("600000.SH", adjust="backward", **common)
print(len(unadjusted), len(backward))
# 两个对象独立保存和绘图，不按变量名判断它们是否兼容。
```

两种结果可以分别展示，用于研究价格表示的影响；这与把两段接成同一条线不同。数据加载时保存实际请求参数，避免后面拿到一个裸DataFrame就失去来源。SDK没有自动替本文建立本地合同，封装是调用方的责任。

##### 3. 先决定何种差异可以接受

|差异|普通追加如何处理|
|---|---|
|证券不同|拒绝|
|分钟与日线不同|拒绝|
|复权不同|拒绝|
|研究截止不同|进入专门核验流程|
|观察版本不同|先查修订和重叠区|
|只是范围分段|合同相同且重叠无冲突才可合并|

严格一些可能让操作多一步，但能让错误在画图之前暴露。尤其不要在报错后把复权字段直接改名，这相当于换标签，没有改变价格。对确有需求的转换，应生成一份新对象和转换证据。

##### 4. 一个会拒绝混合的最小实现

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Contract:
    symbol: str
    period: str
    adjust: str
    cutoff_ms: int
    version: str

@dataclass(frozen=True)
class Series:
    contract: Contract
    rows: tuple  # 每项为 (timestamp, close) 的不可变元组。

def append_series(left, right):
    if left.contract != right.contract:
        raise ValueError("incompatible_price_contract")
    data = dict(left.rows)
    if len(data) != len(left.rows):
        raise ValueError("duplicate_left_timestamp")
    for ts, price in right.rows:
        if ts in data and data[ts] != price:
            raise ValueError("conflicting_overlap")
        data[ts] = price
    return Series(left.contract, tuple(sorted(data.items())))

raw = Contract("600000.SH", "1d", "none", 2000, "snapshot-1")
adj = Contract("600000.SH", "1d", "backward", 2000, "snapshot-1")
a, b = Series(raw, ((1000, 10.0),)), Series(adj, ((2000, 50.0),))
# 合成价格。交换运行顺序仍应拒绝混合。
for x, y in [(a, b), (b, a)]:
    try:
        append_series(x, y)
    except ValueError as e:
        assert str(e) == "incompatible_price_contract"
    else:
        raise AssertionError("mixed_contract_accepted")
print(append_series(a, Series(raw, ((2000, 10.2),))))
```

合成例子中特意让两份对象在不同时间有价格，这样错误不会被时间戳冲突提前挡住，能真正检查复权门禁。交换输入顺序仍然拒绝，说明结果不依赖哪一个单元最后执行。同一合同出现不同重叠值时也失败，提醒使用者处理版本冲突。

##### 5. 让计算结果也带上这份身份

不仅价格缓存需要合同，移动均线、收益率、图和导出的表格也要关联输入。重开程序加载旧指标时，先比较合同；用户只改显示范围可以复用同一输入，改复权则重新核查依赖。不要把旧指标贴到新曲线上。

这套封装不支持证明行情正确，更不是复权转换算法。价格调整可能与因子和基准有关，不能在不核实的情况下除一个常数就称完成转换。先保留两份独立结果，再决定研究要使用哪一份，通常比修补一条已混合的曲线更可靠。

##### 6. FAQ

**Q：1. 我只要每次重启内核就行了吗？**

**A：** 重启能减少残留状态，但文件缓存和加载顺序仍可能混口径，数据身份与合并检查仍有价值。

**Q：2. 同一复权两次查询也会冲突吗？**

**A：** 可能出现范围、截止或数据修订差异。本文同时检查观察版本及重叠价格，不能只比adjust。

**Q：3. 画两张图是否就不用元数据？**

**A：** 仍需标注各自证券、复权和时间范围，否则独立图也可能被错误比较。

##### 7. 小结

让数据说明自己，而不是让变量名替它作证。明确的合同和拒绝路径可以把长会话里的口径混乱变成可定位的错误。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-22_1300_B_csdn -->
#### CSDN

来源：Sheet2 第248行｜如何用 Python 读取自选名单过去20个有效交易日，而不是误取20个自然日？

标题：Python读取最近20个有效行情日：逐股验收日期与样本不足

摘要：用count获取候选行，并核对截止日期、重复日期和可用收盘价，逐股标注窗口完整度。

正文：

**一句话回答：** 先请求20条日线候选，再逐股检查有效日期数；20个自然日、20条响应和20个合格行情日是不同的计数。

##### 1. 窗口先定义为返回的有效记录

“过去20日”如果没有说明是哪种日，会把三种问题混在一起：日历倒退20天、取20根K线、取20个满足质量要求的市场日期。节假日导致前者样本较少，缺价或重复日期又会让后两者不同。工程上应明确报告所用的是20个合格返回日，而非借此声称官方交易日完整。

本文的合格条件是日期不晚于研究截止、收盘价为有限正数、同一标的一日不重复。该条件只服务价格窗口，不代表所有行情业务都应拒绝零值，更不负责判断停牌或退市原因。若要比较五只股票，还需决定它们各自最近20日，还是共同日期交集。

##### 2. 查询参数和真实范围一起保留

准备安装 quantdash，密钥从 QUANTDASH_API_KEY 读取。日期示例选择周末截止，是为了说明查询末端可以落在非交易日，不代表当天应该有日线。end_time 使用带上海时区的时刻转成毫秒，避免服务器默认时区改变研究边界。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

symbols = ["600000.SH", "000001.SZ", "600519.SH", "000002.SZ", "601318.SH"]
cutoff = datetime(2026, 12, 20, 23, 59, 59, tzinfo=ZoneInfo("Asia/Shanghai"))
qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = {s: qd.klines.get(s, period="1d", count=20,
          end_time=int(cutoff.timestamp()*1000), adjust="none",
          to_dataframe=True) for s in symbols}
print({s: len(df) for s, df in frames.items()})
```

即使请求 count=20，仍要逐个查看返回数据，不能对五只股票统一写“20日齐全”。服务不足、权限、历史可用长度或本地质量剔除都可能造成不足；原因没有证据时用 insufficient，而不是自动标停牌。

##### 3. 让结果携带完整度状态

```python
from datetime import date
from math import isfinite

def last_valid(rows, cutoff_day, need=20):
    unique, rejected = {}, []
    for r in rows:
        d = date.fromisoformat(r["trade_date"])
        price = r.get("close")
        if d > cutoff_day or not isinstance(price, (int, float)) or not isfinite(price) or price <= 0:
            rejected.append(r)
            continue
        if d in unique:
            raise ValueError("duplicate_trade_date")
        unique[d] = r
    selected = [unique[d] for d in sorted(unique)[-need:]]
    return {"status": "complete" if len(selected) == need else "insufficient",
            "observed_days": len(selected), "rows": selected,
            "last_day": selected[-1]["trade_date"] if selected else None,
            "rejected": rejected}

# 只用于验证筛选合同；这些合成日期不构成官方交易日历。
rows = [{"trade_date": f"2026-12-{i:02}", "close": 10+i/100} for i in range(1, 21)]
a = last_valid(rows, date(2026, 12, 20))
b = last_valid(rows[:-1], date(2026, 12, 20))
c = last_valid(rows + [{"trade_date": "2026-12-21", "close": 11}], date(2026, 12, 20))
assert a["observed_days"] == 20 and a["status"] == "complete"
assert b["status"] == "insufficient" and b["observed_days"] == 19
assert c["last_day"] <= "2026-12-20" and len(c["rejected"]) == 1
print(a["status"], b["status"], c["last_day"])
```

合成例子故意使用连续编号日期，只检查本地筛选功能；不能把它列为20个真实交易日。实际运行时使用响应中的 trade_date，重复日期报错，超出截止的行排除，不从未来补回。若响应少于20条，可以另行按受控范围查询更多历史候选，但每次请求和选择都要记录，不能无界重试。

##### 4. 自选表应该显示哪些列

|列|用途|
|---|---|
|symbol|保留完整证券代码|
|requested_count|说明想取多少候选|
|observed_days|通过质量检查的不同日期数|
|first_day / last_day|描述实际样本范围|
|status|complete或insufficient|
|rejected_count|揭示截止外行或缺价剔除|

complete只表示本地“20个合格返回日”条件满足，不表示从官方交易日历核对过无缺失。多标的横向比较应输出日期集合差异；同样都是20行，也可能来自不同的首尾范围。不要先做交集再悄悄称每只股票都具有完整窗口。

##### 5. 不足时宁可缺项，也不偷换窗口

研究截止最好选在目标日已结束且数据可用之后；当天仍在交易时出现的日线可能尚未定稿。end_time限制查询末端，不能自动证明行已闭合。只有日期字符串而没有数据观察时刻的缓存，也可能混入之后修订的信息。

发现19条后，报告指标为空和实际19条范围，或按明确的业务配置采用短窗并改标签。把最近一条重复一次、周末前向填充、借用下一交易日，都会制造与“20个有效日”不同的研究对象。这里不支持把样本充足解释成信号可靠或收益保证。

##### 6. FAQ

**Q：1. count=20为什么还要检查？**

**A：** 它是请求数量，不是每个标的完整返回20个可用交易日的服务保证，返回行也可能被本地质量规则排除。

**Q：2. 周末截止要改成周五吗？**

**A：** 可以保留用户截止时刻，并报告实际最后日期。若业务需要官方最近交易日，应另外引入核实的日历，而不是只减一天。

**Q：3. 五股都是20条就能直接横向比较吗？**

**A：** 还需核对各股日期集合、复权和数据观察范围；行数相同不代表同一时段。

##### 7. 小结

把候选数量、合格日期数和真实首尾范围分开保存，窗口不足就明确不足。这样报告的“20日”才有可核查的含义。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-22_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第235行｜用 A 股分钟线回看开盘时，为什么别把集合竞价和连续交易当成同一种记录？

标题：开盘第一根分钟线不能代替集合竞价记录：如何标注阶段边界

摘要：用分钟查询和带证据的时段配置区分聚合行情与竞价过程，未知标签不强行分类。

正文：

**一句话回答：** 分钟OHLC只描述聚合结果，不能还原竞价申报过程；第一根是否涉及竞价必须按接口标签与交易阶段分别核实。

##### 1. 为什么第一根价格容易被过度解释

一根记录有开高低收和成交量，并不意味着它揭示了形成开盘价时的所有订单、撤单或撮合过程。即便第一条价格和开盘价相同，也不能推出它是完整竞价序列。相反，响应从连续交易阶段才开始，也不能解释成竞价没有发生。

研究开盘时，应先确定需要的是聚合价格变化、竞价结果还是竞价过程。分钟线可以作为前一种研究的候选输入；后两者需要相应字段或其他获授权资料。缺少这些信息时，把推断留空比根据第一根的形状编故事更准确。

##### 2. 查询片段时固定日期和口径

以下框架使用QuantDash历史分钟方法，代码与日期只是演示参数。安装 quantdash 并配置 QUANTDASH_API_KEY 后才可在具有相应权限的环境运行。它请求了包含开盘附近的一个时间范围，并不保证该范围每一分钟都返回数据。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
start = int(datetime(2026, 12, 18, 9, 0, tzinfo=zone).timestamp()*1000)
end = int(datetime(2026, 12, 18, 10, 0, tzinfo=zone).timestamp()*1000)
qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frame = qd.klines.get("600000.SH", period="1m", start_time=start,
                      end_time=end, adjust="none", to_dataframe=True)
print(frame[["timestamp", "trade_date", "trade_time", "open", "close"]])
```

源码核对确认get支持period="1m"、毫秒范围和显式adjust；DataFrame含trade_time。它没有在这些列上附带已经核实的竞价阶段或竞价申报明细。因此不能从列名继续推导竞价成交和连续成交的具体归属。当前账户历史分钟覆盖需另验，不扩展到港美历史分钟。

##### 3. 会话与时间标签是两份合同

|合同项|应确认的问题|
|---|---|
|交易所和日期|适用哪一版规则，有无特殊安排|
|会话边界|竞价、连续交易分别从何时到何时|
|bar标签|表示开始还是结束，边界怎样归属|
|聚合范围|第一根包含哪些成交，是否含竞价结果|
|阶段字段|有没有独立证据，而非自行猜测|

本次无法直接读取指定规则页，故不把某个固定时间表当作已验证的现行事实。实际系统应保存规则版本与有效日期。没有核实的配置就让阶段为unknown，接口响应本身仍可保留；不能因为配置缺失删除价格，或把标签恰落在边界当成分类依据。

##### 4. 可复查的本地分类示例

```python
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

zone = ZoneInfo("Asia/Shanghai")
def local(t):
    return datetime.fromisoformat("2026-12-18T"+t).replace(tzinfo=zone)

# 合成的会话配置，必须由业务核实后替换；不是交易所时段声明。
rules = [(local("09:30:00"), local("11:30:00"), "continuous")]

def classify(label, label_kind, verified_rules):
    if label_kind not in {"start", "end"} or verified_rules is None:
        return "unknown"
    start = label if label_kind == "start" else label-timedelta(minutes=1)
    end = start+timedelta(minutes=1)
    hits = [name for a, b, name in verified_rules if a <= start and end <= b]
    return hits[0] if len(hits) == 1 else "unknown"

bars = [local("09:30:00"), local("09:31:00")]
assert [classify(t, "start", rules) for t in bars] == ["continuous"]*2
assert classify(bars[0], None, rules) == "unknown"
assert classify(bars[0], "end", rules) == "unknown"
print([{ "time": t.isoformat(), "phase": classify(t, "start", rules),
         "auction_detail": None} for t in bars])
```

这里使用自定义的示范区间，只展示分类器如何工作。label_kind="start"和"end"会得到不同区间；只有整个一分钟区间落在已确认阶段内才归类。两条合成记录不带竞价明细，输出中始终保留auction_detail=None。实际投入使用前必须替换并核实规则，同时校验特殊日期和完整交易会话。

##### 5. 怎样避免把缺失变成结论

记录最早返回时间、两条相邻记录的实际间隔、标签核查状态和规则版本；阶段不明时从需要明确阶段的统计中排除，但保留待核实计数。不要前向补出开盘前价格，也不要用第一根的open复制一条“竞价成交”。

如果策略想比较竞价与连续交易的量，首先要取得同量纲、同定义的独立数据。分钟OHLC无法逆推出逐笔路径；一根内高低的先后顺序也不可知。这个处理只支持研究输入分类，不支持识别资金意图、保证开盘信号或自动交易。

##### 6. FAQ

**Q：1. 第一根open等于开盘价，就证明包含竞价吗？**

**A：** 不能。数值相等可能由多种聚合方式产生，需要明确的接口统计合同。

**Q：2. 只有连续交易的bar能不能分析开盘后走势？**

**A：** 可以在明确范围内研究聚合价格，但应写清没有竞价过程信息，不把缺失阶段补成零。

**Q：3. 没有核实交易所规则怎么办？**

**A：** 阶段保持unknown，保存查询结果及核查缺口；待规则与接口标签都确认后重新分类，而非直接假设一个时段表。

##### 7. 小结

开盘研究需要把价格聚合、会话规则和竞价过程分开。带版本的时段配置与明确的unknown状态，能避免第一根分钟线承担它无法证明的结论。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-22_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第248行｜如何用 Python 读取自选名单过去20个有效交易日，而不是误取20个自然日？

标题：查股票“近20天”，为什么不能直接减去20个自然日？

摘要：从研究窗口的含义出发，区分自然日、接口行数与真正参与计算的有效日期。

正文：

**一句话回答：** 如果你需要20个有效行情日，就应检查最终留下的日期集合，而不能只看日期跨度或请求里的count。

##### 1. 先说清楚想回答什么

想知道最近一个月的大致走势，按自然日截取可以是合理需求；想用固定20个观测日比较波动，要求就不同。连续假期让一个月的实际样本变少，一只股票的缺失又可能让它比另一只少一天。问题来自窗口定义，不一定来自数据源。

另一个容易忽略的区别是“可查询的日子”和“官方应交易的日子”。拿到20条可用记录可以构成观察窗口，但不能据此反推期间没有缺失。要检查交易日覆盖，还需要独立的日历与上市状态信息。

##### 2. 逐只股票回答“够不够”

我的处理是让每只股票返回一个小报告：实际通过检查多少天，最早最晚是哪天，有没有被拒绝的日期。缺数的股票仍出现在报告中，指标留空；这样读者不会把消失的行误当成没有该标的。

|情况|报告应怎样写|
|---|---|
|20个合格日期|本地窗口完整|
|只有19个日期|样本不足，不凑满|
|截止之后还有行|排除并记录|
|同日有两行|先处理冲突，不重复计数|

有效价格的定义也要公开。本文只讨论正的有限收盘价；别把这个规则复制到成交量，因为零成交量和缺失是不同状态。

##### 3. 保留用户截止，不凭周末补数据

下面的查询框架使用QuantDash日线，截止时刻有明确时区，复权显式设为不复权。五个代码只是参数示例，不表示本次实际查到了它们的历史记录。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

symbols = ["600000.SH", "000001.SZ", "600519.SH", "000002.SZ", "601318.SH"]
cutoff = datetime(2026, 12, 20, 23, 59, 59, tzinfo=ZoneInfo("Asia/Shanghai"))
qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = {s: qd.klines.get(s, period="1d", count=20,
          end_time=int(cutoff.timestamp()*1000), adjust="none",
          to_dataframe=True) for s in symbols}
print({s: len(df) for s, df in frames.items()})
```

周末查询可以返回此前已有记录，实际末尾以响应为准。既不要求周末生成一根日线，也不先假定最近一个工作日就是交易日。若要纳入截止当天，必须另外确认数据完成时间，不能把尚在变化的日线当定稿。

##### 4. 用三种输入检查选择规则

```python
from datetime import date
from math import isfinite

def last_valid(rows, cutoff_day, need=20):
    unique, rejected = {}, []
    for r in rows:
        d = date.fromisoformat(r["trade_date"])
        price = r.get("close")
        if d > cutoff_day or not isinstance(price, (int, float)) or not isfinite(price) or price <= 0:
            rejected.append(r)
            continue
        if d in unique:
            raise ValueError("duplicate_trade_date")
        unique[d] = r
    selected = [unique[d] for d in sorted(unique)[-need:]]
    return {"status": "complete" if len(selected) == need else "insufficient",
            "observed_days": len(selected), "rows": selected,
            "last_day": selected[-1]["trade_date"] if selected else None,
            "rejected": rejected}

# 只用于验证筛选合同；这些合成日期不构成官方交易日历。
rows = [{"trade_date": f"2026-12-{i:02}", "close": 10+i/100} for i in range(1, 21)]
a = last_valid(rows, date(2026, 12, 20))
b = last_valid(rows[:-1], date(2026, 12, 20))
c = last_valid(rows + [{"trade_date": "2026-12-21", "close": 11}], date(2026, 12, 20))
assert a["observed_days"] == 20 and a["status"] == "complete"
assert b["status"] == "insufficient" and b["observed_days"] == 19
assert c["last_day"] <= "2026-12-20" and len(c["rejected"]) == 1
print(a["status"], b["status"], c["last_day"])
```

这里不调用任何日历或行情服务，日期只是合成的输入。真正值得检查的是三件事：少一条时状态会变、未来行不会入选、最后日期始终不超过用户截止。重复日期会显式失败，防止一日两条把样本数撑到20。

##### 5. 补历史和补未来有本质区别

如果缺的是早期候选，可按预先约定扩大向过去的查询范围，再从合格日期中取最后20个。需要保存扩展范围和原因，并设置请求上限。向未来借一天则改变了研究当时可知的信息，不能为了表格好看这样做。

比较多只股票时还应声明是否取共同日期。各自最近20个有效日能反映各自观察序列；共同日期能控制横截面时间，但可能导致数量不足。两种方案都不支持隐去缺口或把所有“完整”理解成同一时间窗，更不能仅凭窗口齐全声称交易想法有效。

##### 6. FAQ

**Q：1. 少一天会不会就是停牌？**

**A：** 仅凭缺行无法判断。权限、查询范围和本地过滤都可能影响数量，应保留未知原因。

**Q：2. 补成和别的股票一样长好吗？**

**A：** 只有明确的缺失处理政策才可决定如何计算，并应改写窗口说明；机械复制旧价格会产生新的统计口径。

**Q：3. 最少要保存什么才方便复查？**

**A：** 代码、复权、请求截止、真实日期集合、剔除原因和最终窗口状态，不能只留下最终指标。

##### 7. 小结

需要固定观测数时，真正的验收对象是每只股票的有效日期集合。把不足、截止和缺口显示出来，比一个整齐的“20”更有价值。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-22_1500_B_csdn -->
#### CSDN

来源：Sheet2 第252行｜做个只用自己历史样本的纸面持仓净值，缺价怎么留出可观察空洞？

标题：Python纸面持仓估值：缺一只股票价格，完整净值就保留未知

摘要：区分已覆盖市值与完整权益，按目标日期取价，不让求和跳过缺项制造虚假跌幅。

正文：

**一句话回答：** 缺价资产不能从完整净值中消失；可以展示已覆盖市值，但完整权益应为未知并列出缺失代码。

##### 1. 求和成功不代表估值完成

持仓三只股票，当天一只没有价格。若将持仓和价格合并后直接sum，许多处理路径会跳过空值，剩下两只的市值被当成整户净值。图表突然下跌，实际上反映的是覆盖变化，而不是资产价格变化。

先定义两个指标：covered_market_value只合计有合格价格的持仓；complete_equity只有全部资产可估值时才计算。两者同时存在并不矛盾，前者帮助观察已知部分，后者防止用户把部分当成全部。不能把缺价资产记为零，因为缺失不是价值归零。

##### 2. 价格来源与账本分开

以下用QuantDash批量日线作为市场价候选，显式不复权。真实调用前配置环境密钥并确认数据权限。返回字典按代码分开，每只都要选择同一目标trade_date，缺少目标日不能拿更早末行替代而不标记。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = qd.klines.batch(["600000.SH", "000001.SZ", "600519.SH"],
    period="1d", count=5, end_time=1797638400000,
    adjust="none", to_dataframe=True, max_workers=1)
for symbol, frame in frames.items():
    print(symbol, frame[["trade_date", "close"]].tail())
# 对目标日期做精确选择，不用每只股票各自最后一行冒充同日价格。
```

持仓股数、现金、交易、拆股和分红不由这次K线查询提供，需由用户自己的账本记录。这里不支持官方持仓查询或自动对账。选择不复权价格只是本例估值口径，并不自动保证股数与除权处理一致。

##### 3. 让输出结构阻止错误消费

|输出|含义|允许下游用途|
|---|---|---|
|covered_market_value|可定价持仓市值之和|覆盖观察|
|complete_equity|全持仓市值加现金，缺项即None|完整日估值|
|missing|缺失或非法价格的代码|排查清单|
|status|complete/missing_price|图表与报表门禁|

不能为了画连续曲线将complete_equity填0。若下游要求收益率，应同时检查相邻两日完整性与现金流；缺一日就保留空洞，别让绘图库自动连接后误导读者。覆盖比例的分母也要谨慎：缺失资产市值未知，不能据此计算精确的市值覆盖百分比。

##### 4. 完整的单日估值代码

```python
from decimal import Decimal

def value(holdings, prices, day, cash):
    covered, missing, detail = Decimal("0"), [], []
    for symbol, quantity in holdings.items():
        row = prices.get((symbol, day))
        p = None if row is None or row.get("close") is None else Decimal(str(row["close"]))
        if p is None or not p.is_finite() or p <= 0:
            missing.append(symbol)
            detail.append({"symbol": symbol, "market_value": None})
            continue
        amount = Decimal(str(quantity))*p
        covered += amount
        detail.append({"symbol": symbol, "market_value": str(amount)})
    return {"day": day, "covered_market_value": str(covered),
            "complete_equity": str(covered+Decimal(str(cash))) if not missing else None,
            "status": "complete" if not missing else "missing_price",
            "missing": sorted(missing), "detail": detail}

# 合成账本：只演示正股数、同币种、无交易的一日估值。
holdings = {"600000.SH": 100, "000001.SZ": 200, "600519.SH": 10}
prices = {(s,"2026-12-18"): {"close":p} for s,p in
          [("600000.SH",10), ("000001.SZ",20)]}
r = value(holdings, prices, "2026-12-18", cash=500)
assert r["covered_market_value"] == "5000"
assert r["complete_equity"] is None and r["missing"] == ["600519.SH"]
prices[("600519.SH", "2026-12-18")] = {"close":100}
assert value(holdings, prices, "2026-12-18",500)["complete_equity"] == "6500"
print(r)
```

三个仓位和价格全为合成数字。前两只覆盖市值是5000，第三只未知时完整权益为None；补齐同日合成价格后才得到6500。Decimal只用于本地十进制计算，不恢复上游已解析浮点的精度。示例限制为正股数、同币种、无交易的一天，调用方需预先验证股数与现金。

##### 5. 多日净值需要额外的合同

若持仓发生变化，应按账本有效时刻使用对应股数，不可把今天持仓倒灌整个历史区间。现金分红、送转和费用也需要独立记录；用后复权价格乘当前股数会改变估值含义，不能随意混用。外币资产还需要同时点汇率和币种合同，本例不处理。

缺价原因可能来自查询范围、权限、缺数或其他情况，不应自动标成停牌、退市或零价值。缓存补价需要单列来源日和陈旧时长，并获得业务允许，不能静默前向填充。这里仅演示数据完整性门禁，不做真实交易账本或收益承诺。

##### 6. FAQ

**Q：1. 覆盖市值还能显示吗？**

**A：** 可以，但必须标清只是已知部分，并与完整权益分列；不能把它画成账户净值。

**Q：2. 用昨日价格暂估行不行？**

**A：** 需要显式的估值政策和陈旧标记。本文不采用前填，缺目标日就保留未知。

**Q：3. 日线复权价格是否适合直接乘股数？**

**A：** 要与账本的股数调整、分红和估值目的相匹配，不能只因曲线平滑就选复权价。

##### 7. 小结

让完整权益的计算依赖全部资产可定价，而不是依赖求和函数能跑完。缺价留下可观察空洞，才能区分市场变化和数据覆盖变化。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-22_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第239行｜五档盘口少一档数量：怎样对齐价格和数量，又不把缺值填成零？

标题：五档价格数量不齐时别用zip截断：按位置保留缺配对档位

摘要：盘口数组按索引配对，缺项显示为空且要求复核，完整另一侧不受影响。

正文：

**一句话回答：** 同侧价格与数量必须保留位置关系；长度不齐时留下缺配对标记，不能用zip静默丢行，也不能把未知数量填成零。

##### 1. 少一个数量会怎样改变观察

普通zip取最短数组长度。买价三项、买量两项时，第三个价格会从展示中消失。报表看似只有两档，却没有任何提示说明第三个价格曾经出现。更危险的补救是把缺量填成0，这会将未知解释成确知没有挂量。

正确的数据模型应同时表示“这一侧观察到几个位置”“每个位置有哪些字段”“哪些位置需要复核”。价格数量必须一起移动，不能分别排序后重新zip。另一侧数据完整时可以独立展示，但整个快照仍需带复核状态。

##### 2. 核对批量返回再建立局部门禁

QuantDash的depth.batch在所读版本返回证券代码到MarketDepth的映射，字段包括四个价格数量数组和timestamp。以下代码只打印长度以便核对，不表示线上接口出现过数组错误，也不构成一次实际请求。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
books = qd.depth.batch(["600000.SH", "000001.SZ"], max_workers=1)
for symbol, book in books.items():
    print(symbol, {k: len(book.get(k, [])) for k in
          ["bid_prices", "bid_volumes", "ask_prices", "ask_volumes"]})
```

SDK并没有替本文补齐缺配对元素。调用方应检查单标的返回是否存在、四个字段是否为数组、时间戳是否符合毫秒合同。本文完整例子假定字段已经进入数组类型，只处理位置配对与数值门禁，不把未做的外层schema校验冒充已完成。

##### 3. 三种状态不可折叠

|位置状态|数据表示|展示处理|
|---|---|---|
|complete|价格与数量存在且满足本地数值规则|按输入次序显示|
|missing_pair|一项缺失或None|保留档位，空字段不计算|
|invalid_value|两项存在但数值非法|保留证据并标复核|

数量为零是一条明确观测，本例保留为0；缺数量则为None。单位未核实时只显示接口数值，不自行乘100或标“手”。完整配对也不意味着该位置可立即成交，本文只讨论数据结构的完整性。

##### 4. 完整的位置对齐代码

```python
from itertools import zip_longest
from copy import deepcopy
from math import isfinite

MISSING = object()
def align(prices, volumes):
    result = []
    for i, (p, v) in enumerate(zip_longest(prices, volumes, fillvalue=MISSING), 1):
        missing_p, missing_v = p is MISSING or p is None, v is MISSING or v is None
        finite_p = not missing_p and isinstance(p, (float, int)) and isfinite(p) and p > 0
        finite_v = not missing_v and isinstance(v, (float, int)) and isfinite(v) and v >= 0
        status = "missing_pair" if missing_p or missing_v else "complete" if finite_p and finite_v else "invalid_value"
        result.append({"level": i, "price": None if p is MISSING else p,
                       "volume": None if v is MISSING else v, "status": status})
    return result

def inspect(book):
    raw = deepcopy(book)
    sides = {s: align(raw[s+"_prices"], raw[s+"_volumes"]) for s in ["bid", "ask"]}
    return {"symbol": raw["symbol"], "timestamp": raw["timestamp"], "sides": sides,
            "review_required": any(x["status"] != "complete" for a in sides.values() for x in a)}

# 买侧少一项数量，卖侧完整；零量仍作为明确零量保留。
book = dict(symbol="600000.SH", timestamp=1000,
            bid_prices=[10, 9.99, 9.98], bid_volumes=[20, 0],
            ask_prices=[10.01, 10.02], ask_volumes=[30, 40])
result = inspect(book)
assert len(result["sides"]["bid"]) == 3
assert result["sides"]["bid"][2]["volume"] is None
assert result["sides"]["bid"][1]["volume"] == 0
assert all(x["status"] == "complete" for x in result["sides"]["ask"])
assert result["review_required"]
print(result)
```

MISSING哨兵区分数组较短与已有位置，但统一对外输出空字段以便序列化，同时status保留异常。实际审计还可加上原数组长度和缺失来源。第三个买价不丢，第二个买量0不被误判缺失，卖侧两项保持完整；本例完全是合成材料。

##### 5. 后续计算必须尊重复核状态

如果策略要计算某档买卖量比，应先要求所需位置完整且分母满足条件；不能只过滤空量，再把第三档价格挪到第二档。若要显示“完整档数”，应同时显示观察位置总数，避免三项中一项待审被误读成只观测两档。

报错时保存输入身份和时间，不擅自交换、插值或重复上一档。没有证据时不能断言是接口故障，因为也可能是本地变换、缓存或类型处理造成。此检查不支持恢复历史盘口、推断订单意图或解释数量单位，保存和分享仍以授权为前提。

##### 6. FAQ

**Q：1. 缺数量为什么不填0？**

**A：** 0表达确定的零量，缺失表达未知。两者在统计和告警中应有不同处理。

**Q：2. 能否直接丢弃整个快照？**

**A：** 依业务需求可以，但应保存拒绝原因。只读展示可保留完整另一侧，任何依赖缺项的计算则不得放行。

**Q：3. 价格数组能先排序吗？**

**A：** 若排序必须把同位置的完整记录一起移动，并有明确档位合同；不能只排序价格留下数量。

##### 7. 小结

保留位置、保留未知、保留另一侧的独立状态。先让缺配对可见，再决定哪些统计可以使用，才能避免展示代码改写观察结果。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-22_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第252行｜做个只用自己历史样本的纸面持仓净值，缺价怎么留出可观察空洞？

标题：净值突然少了一块，可能只是缺了一只股票的价格

摘要：从纸面估值的完整性出发，说明为什么部分市值不能冒充完整净值。

正文：

**一句话回答：** 一项持仓缺价时，整户价值不是剩余资产的简单求和；未知部分应留空，而不是自动当零。

##### 1. 看见一条向下的线，先别解释涨跌

假设账本有三只股票，价格表当天只有两只。程序把空值跳过后，仍然能给出一个漂亮的数字。它看上去像估值，实际只算了部分资产。若昨天三只都有价格，今天两只，曲线就可能产生一次并不存在的损失。

最需要做的不是给图加说明，而是阻止错误数字进入“完整净值”字段。可以保留已知市值作为工作进度，但要同时告诉人缺了谁。这样补到价格以后，恢复的是估值覆盖，而不会被解释成突然盈利。

##### 2. 哪些东西来自接口，哪些来自自己

市场日线可以通过QuantDash的klines.batch读取；股数、现金和持仓变化来自自己的账本。数据源提供价格并不等于替你维护账户。示例使用明确不复权口径，同一估值日逐只查找。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = qd.klines.batch(["600000.SH", "000001.SZ", "600519.SH"],
    period="1d", count=5, end_time=1797638400000,
    adjust="none", to_dataframe=True, max_workers=1)
for symbol, frame in frames.items():
    print(symbol, frame[["trade_date", "close"]].tail())
# 对目标日期做精确选择，不用每只股票各自最后一行冒充同日价格。
```

这段调用只是取价框架，并没有实际请求结果。若某只最后一条是更早日期，不能因为代码用了tail(1)就让它穿上今日价格的标签。观察日、证券代码和价格口径共同决定一条价格能否进入估值。

##### 3. 我会给报表保留三种信息

第一种是已覆盖市值，回答目前能算出的部分有多少；第二种是完整权益，回答资产是否全部可估值；第三种是缺价清单，回答下一步查哪里。完整权益为空不意味着程序崩了，它可以是一个正确、有用的结果。

|输入状态|完整权益|解释|
|---|---|---|
|每个持仓有同日有效价|可计算|仍需账本口径正确|
|有持仓无价格|空|有未知资产|
|价格为非法值|空|先处理数据问题|
|没有目标日但有旧价|本例仍为空|未启用陈旧估值政策|

缺失数量与市值占比也不同：三只中缺一只，不等于只缺三分之一资产价值。未知市值不应拿来推一个精确的覆盖百分比。

##### 4. 完整的离线例子把未知保留下来

```python
from decimal import Decimal

def value(holdings, prices, day, cash):
    covered, missing, detail = Decimal("0"), [], []
    for symbol, quantity in holdings.items():
        row = prices.get((symbol, day))
        p = None if row is None or row.get("close") is None else Decimal(str(row["close"]))
        if p is None or not p.is_finite() or p <= 0:
            missing.append(symbol)
            detail.append({"symbol": symbol, "market_value": None})
            continue
        amount = Decimal(str(quantity))*p
        covered += amount
        detail.append({"symbol": symbol, "market_value": str(amount)})
    return {"day": day, "covered_market_value": str(covered),
            "complete_equity": str(covered+Decimal(str(cash))) if not missing else None,
            "status": "complete" if not missing else "missing_price",
            "missing": sorted(missing), "detail": detail}

# 合成账本：只演示正股数、同币种、无交易的一日估值。
holdings = {"600000.SH": 100, "000001.SZ": 200, "600519.SH": 10}
prices = {(s,"2026-12-18"): {"close":p} for s,p in
          [("600000.SH",10), ("000001.SZ",20)]}
r = value(holdings, prices, "2026-12-18", cash=500)
assert r["covered_market_value"] == "5000"
assert r["complete_equity"] is None and r["missing"] == ["600519.SH"]
prices[("600519.SH", "2026-12-18")] = {"close":100}
assert value(holdings, prices, "2026-12-18",500)["complete_equity"] == "6500"
print(r)
```

代码中三只持仓只是演示账本，一项没有同日价格时，detail仍保留该项，complete_equity为None。补入第三项合成价后才允许得到完整数字。它没有联网、没有读取真实持仓，也不声称任何账户在该日期值多少。

##### 5. 多一天数据不只是多做一次乘法

把这个函数放进多日循环以前，需先确定每天的股数、现金流和公司行动处理方式。今天持仓不能直接当成过去一直持有，复权价也不能自动解决账户账本。本文范围只有同币种、正股数和无交易的一日演示。

空洞应该在图上可见。若为了连续性前填昨日价格，必须明示暂估、来源日期和允许陈旧范围；否则覆盖修复和市场涨跌会混淆。未知不支持推断停牌、退市或资产无价值，完整估值也不支持推断未来收益。

##### 6. FAQ

**Q：1. 报表空一格会不会显得失败？**

**A：** 这是明确表达数据不足。一个有缺失清单的空值，比把部分资产当全部的数字更可靠。

**Q：2. 补上价格后历史报告能直接覆盖吗？**

**A：** 应保存观察版本和修订说明，避免读者把数据补全当成市场变化。

**Q：3. 为什么不直接算收益率？**

**A：** 收益还需相邻完整估值、持仓变化、现金流及费用，缺少这些条件时给收益数会扩大误解。

##### 7. 小结

先判断有没有资格计算完整价值，再做求和。让缺价在数据结构和图上都可见，纸面净值才不会被覆盖变化扭曲。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-22_1300_C_csdn -->
#### CSDN

来源：Sheet2 第249行｜Python 跟踪自选股回撤时，怎样标明价格高点来自窗口外还是窗口内？

标题：Python回撤报告保留峰点来源：展示窗与高点回看窗分开

摘要：同一段可见价格也会因高点范围不同产生不同回撤，输出峰点日期与窗口内外标记。

正文：

**一句话回答：** 计算回撤的高点窗口应独立于图表展示窗；每个时点都输出当时已知峰值及其日期，避免重开程序后悄悄重置。

##### 1. 问题出在看见了什么，不在公式

程序昨天读了一年的价格，今天只加载近20天，图上的价格完全一样，回撤却变了。常见原因是高点被截断，新的最高价只是短窗口内最高价。两个结果可以各自算对，但它们回答的不是同一个问题。

给报告明确两组范围：峰值回看从哪天开始，图表从哪天展示。回撤的峰值在回看范围内按时间累积，只有展示过滤在最后进行。若先过滤再cummax，窗口外的峰值就永久丢失。即便保存了峰值状态，也要说明它从哪个范围、哪种价格口径得来。

##### 2. 取两份数据前先固定共同条件

以下查询框架用于同一标的不复权日线，时间按上海时区转换为毫秒。start_time不同，symbol、period、end_time和adjust应一致。示例不声称返回范围完整，也不保证较长查询覆盖全部上市历史。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
z = ZoneInfo("Asia/Shanghai")
def ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=z).timestamp()*1000)
common = dict(period="1d", end_time=ms("2026-12-19"), adjust="none", to_dataframe=True)
anchor = qd.klines.get("600000.SH", start_time=ms("2026-09-01"), **common)
view = qd.klines.get("600000.SH", start_time=ms("2026-12-01"), **common)
print({"anchor_rows": len(anchor), "view_rows": len(view)})
```

两个独立查询有不同观察时点，可能遇到数据修订。严谨报告应核对重叠区价格是否一致；不一致时保存两个版本并停止混合。更便于复查的做法是保留同一份长范围输入，再在本地派生展示窗，独立短窗查询只用于一致性核对。

##### 3. 输出列让峰值可以解释

|字段|含义|
|---|---|
|drawdown|当日价格相对截至当日峰值的比例减一|
|peak_day|峰值首次出现的日期|
|peak_price|所用价格口径下的峰值|
|peak_inside_view|峰点是否在当前可见窗内|
|anchor_start|回看起点，不能省略|

当价格重新创出新高，峰点会进入视窗；同价是否更新日期需固定政策，本文保留最早日期。若要展示比例百分数，应再乘100并标注单位。不要将0.05这种比例直接加上百分号。

##### 4. 完整的因果峰值示例

```python
from datetime import date
from math import isfinite

def report(history, view_start, view_end):
    rows = sorted(history, key=lambda r: r["day"])
    if len({r["day"] for r in rows}) != len(rows):
        raise ValueError("duplicate_day")
    peak = None
    output = []
    for r in rows:
        d, p = date.fromisoformat(r["day"]), r["close"]
        if not isinstance(p, (int, float)) or not isfinite(p) or p <= 0:
            raise ValueError("invalid_close")
        if d > view_end:
            continue
        if peak is None or p > peak[1]:
            peak = (d, p)  # 同价峰值保留最早日期。
        if view_start <= d:
            output.append({"day": d.isoformat(), "close": p,
                           "drawdown": p/peak[1]-1,
                           "peak_day": peak[0].isoformat(), "peak_price": peak[1],
                           "peak_inside_view": view_start <= peak[0] <= view_end})
    return output

# 两条合成曲线拥有相同可见片段，但窗口外的峰值不同。
visible = [{"day": "2026-12-17", "close": 90}, {"day": "2026-12-18", "close": 95}]
a = report([{"day": "2026-11-30", "close": 100}]+visible,
           date(2026,12,17), date(2026,12,18))
b = report([{"day": "2026-11-30", "close": 120}]+visible,
           date(2026,12,17), date(2026,12,18))
assert a[-1]["drawdown"] != b[-1]["drawdown"]
assert not a[-1]["peak_inside_view"] and not b[-1]["peak_inside_view"]
print(a, b)
```

两个例子的可见价格都是90和95，差别只有视窗之前的峰点。结果自然不同，报告也同时保留100或120的峰价。算法按日期推进，不用后一天的高点计算前一天回撤；未来行被排除，重复日期和非法价格显式拒绝。这里检查的是窗口定义，不是再讨论一个全区间最大回撤统计。

##### 5. 缓存与展示范围变更的验收

缓存对象应绑定symbol、period、adjust、回看起点、截止和观察版本，避免复用同名变量时继承旧峰值。若缩短展示窗，可以复用已确认的长范围；若改变复权或回看起点，必须重算并生成新的报告身份。

不足历史只能称“已取得回看范围内的高点”，不能写“历史最高”。缺失日期不自动补价，已取得价格的峰值不代表缺失区间没有更高价格。不支持凭此判断买卖时机或还原持仓收益；持仓成本、现金流、分红和费用是另外的账本。

##### 6. FAQ

**Q：1. 图表只显示20日为什么还要更早价格？**

**A：** 如果定义是相对更长回看范围的峰值，显示窗之前的数据就是计算依赖，不能因图表隐藏就删除。

**Q：2. 峰值持久化之后就不用重算了吗？**

**A：** 需确认输入范围和复权未变，且价格没有修订。否则旧状态可能不再对应当前报告。

**Q：3. 两个报告不同哪个错了？**

**A：** 先比较峰值范围、价格口径和数据版本。范围不同可能都算对，但不能用相同标题当成可直接比较的指标。

##### 7. 小结

让峰点日期、峰价、回看起点和视窗内外标记一起出现。这样回撤变化有据可查，展示范围不会悄悄改写计算范围。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=drawdown&utm_source=csdn)

---

<!-- article:2026-12-22_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第236行｜检查 A 股 1 分钟线最后一根够不够完整，怎样防止半根 bar 触发模型？

标题：最后一根分钟线能进模型吗？用闭合门禁保留open、closed与unknown

摘要：时间标签、会话和时钟都确认之后才判断bar闭合，未核实的末行不进入信号。

正文：

**一句话回答：** 响应中出现一根bar不代表它已闭合；只有标签规则、会话边界与时钟可信时，才按明确的确认政策放行。

##### 1. “最后一行”不是完成标记

盘中查询会不断更新，一条新记录可能刚开始形成，也可能用区间结束时刻作标签。直接取tail(1)会把两种语义混为一谈。即使两次价格相同，也可能只是暂时没有变化，不能用“连续两次没变”证明已最终完成。

适合模型的数据至少要经过两层判断：该时间区间是否应当结束，以及服务数据是否满足你定义的确认政策。前者是本地时间逻辑，后者还涉及延迟、修订与接口合同。本文给出保守的区间门禁，不把它称为服务端最终定稿保证。

##### 2. 先核实接口实际提供了什么

所核对SDK的klines.intraday接受period、count和to_dataframe，可请求1m或5m等客户端支持的分钟粒度。它不支持历史日期和adjust参数；文档字符串描述盘中更新，但没有给这份DataFrame增加已核实的closed列。安装quantdash并配置环境密钥后，可按下面方式观察时间列。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frame = qd.klines.intraday("600000.SH", period="1m", to_dataframe=True)
print(frame[["timestamp", "trade_date", "trade_time", "close"]].tail())
# timestamp 的区间标签和闭合状态必须另核实，不在这里自动取末行。
```

本文主例关注一分钟输入，离线边界例子用五分钟以便看清“区间内”和“区间外”。更换周期必须同时改门禁的minutes值；不能接口查1m而门禁仍按5m算。账户权限、标签含义和更新时间需要独立核查，不从方法名字推断。

##### 3. 三态比一个布尔值更安全

|状态|含义|下游处理|
|---|---|---|
|open|可信区间仍未结束或确认宽限未过|不进入依赖闭合线的模型|
|closed|满足已核实的本地时间规则|继续数据质量与修订政策检查|
|unknown|标签、时钟或会话不足|待核实，禁止默认为真|

本地时钟是否可信需用部署环境的同步状态和允许误差判断，不能由函数自己设True当作证据。宽限秒数是业务参数，不是接口延迟承诺。午休和收盘需要明确会话边界，不能仅用“时间戳加一分钟”跨会话拼接。

##### 4. 完整的保守门禁示例

```python
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

zone = ZoneInfo("Asia/Shanghai")
def t(hm):
    return datetime.fromisoformat("2026-12-18T"+hm).replace(tzinfo=zone)

def state(label, now, minutes, label_kind, verified_sessions,
          clock_ok, grace_seconds=10):
    if not clock_ok or label_kind not in {"start", "end"} or not verified_sessions:
        return "unknown"
    if label.tzinfo is None or now.tzinfo is None or minutes <= 0:
        return "unknown"
    begin = label if label_kind == "start" else label-timedelta(minutes=minutes)
    finish = begin+timedelta(minutes=minutes)
    if not any(a <= begin and finish <= b for a, b in verified_sessions):
        return "unknown"
    if begin > now:
        return "unknown"
    return "closed" if now >= finish+timedelta(seconds=grace_seconds) else "open"

# 下面是经调用方确认的合成会话，不能直接当作现行交易所规则。
sessions = [(t("09:30:00"), t("11:30:00"))]
last_label = t("10:00:00")
a = state(last_label, t("10:03:00"), 5, "start", sessions, True)
b = state(last_label, t("10:05:11"), 5, "start", sessions, True)
c = state(last_label, t("10:05:11"), 5, "start", sessions, False)
assert (a, b, c) == ("open", "closed", "unknown")
assert state(last_label, t("10:05:11"), 5, None, sessions, True) == "unknown"
print(a, b, c)
```

合成例子第一种仍在五分钟区间内，第二种越过结束加宽限，第三种故意把时钟置为不可信。只有第二种在本地时间合同下为closed。标签不明或区间跨出确认会话时一律unknown，不自动修剪到最近会话。这里没有真实行情、时钟同步或交易所规则实测。

##### 5. 生产接入还需要保存哪些证据

每次判定保存symbol、period、响应时间戳、接收时刻、标签规则版本、会话规则版本、宽限值和拒绝原因。模型输入记录对应这些证据，而不只保存一列close。若后来历史归档修订该根，应按输入版本处理，不无声替换已经评估的特征。

closed只是本文门禁的结果，不支持宣称“绝无未来修订”。如果关键标签未核实，正确行为是停用依赖闭合状态的计算，并保留价格观察用于查看；可以继续处理其他已确认数据。不能为了让信号不断档，把unknown降级成open后再按固定等待自动放行。

##### 6. FAQ

**Q：1. 等一分钟是不是一定够？**

**A：** 不一定。开始标签、结束标签及服务延迟不同，必须先明确合同；等待时长也不能证明最终定稿。

**Q：2. 一行没有变化能作为closed吗？**

**A：** 不能单独作为依据。价格稳定和区间完成是不同事实。

**Q：3. 规则尚未拿到还能保留行情吗？**

**A：** 可以保留获授权的观察数据和unknown标记，但需要闭合线的模型不能消费这些记录。

##### 7. 小结

把闭合判断从取末行代码中独立出来，显式保留未知原因。只有数据、时间与会话规则都足够时，模型输入才具有可解释的边界。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-22_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第249行｜Python 跟踪自选股回撤时，怎样标明价格高点来自窗口外还是窗口内？

标题：价格曲线没变，回撤为什么变了？先检查高点有没有被截掉

摘要：区分图表看见的范围与回撤依赖的范围，用峰点来源解释报告差异。

正文：

**一句话回答：** 相同的近20日曲线不一定对应相同回撤，因为真正的参照高点可能在图表之外。

##### 1. 两张一样的图可以得到不同答案

设可见区只有90和95这两个合成价格。此前高点是100时，95距离峰值是一个比例；此前高点是120时，距离又不同。图没画出过去，不等于过去对计算没有影响。若报告不带峰值来源，读者容易把差异误解为程序随机波动。

因此“近20日回撤”最好拆开说：是只在20日内寻找峰值，还是展示20日、峰值回看更长范围？这两个定义都可以研究，不能同一个按钮今天按前者、明天按后者。

##### 2. 最有用的说明是峰点在哪里

我会在每一行旁边保留峰价和峰点日期，再显示峰点是否落在图上。图外高点不必硬画进来，可以在说明中列出。这样读者知道曲线下方的回撤并不是只由可见片段产生。

|变化|是否需要重新计算|
|---|---|
|只改图表可见起点|长范围输入有效时只改展示|
|更换峰值回看起点|需要重算定义|
|改成另一种复权|需要重取或核对整段口径|
|输入价格被修订|需要保存版本并核查|

同价高点出现多次，也应选定日期政策。本文记第一次，以免几天同价让峰点来源反复跳动；若需要最近峰点，可以改政策，但要在报告中明确。

##### 3. 查询时别让两份范围各用默认参数

下面用QuantDash日线表达长回看与短展示的差别，显式传相同复权和末端。配置好环境密钥后才可真实调用；当前示例只是调用路径，没有行情结果。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
z = ZoneInfo("Asia/Shanghai")
def ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=z).timestamp()*1000)
common = dict(period="1d", end_time=ms("2026-12-19"), adjust="none", to_dataframe=True)
anchor = qd.klines.get("600000.SH", start_time=ms("2026-09-01"), **common)
view = qd.klines.get("600000.SH", start_time=ms("2026-12-01"), **common)
print({"anchor_rows": len(anchor), "view_rows": len(view)})
```

实际使用可从长范围响应直接截取短窗，从而确保重叠区是同一版本。若分别查询，需比较共同日期和价格。账户能返回多长历史、是否缺行以及是否修订，都要看实际证据，不把查询参数当作完整性证明。

##### 4. 把峰值来源放进结果结构

```python
from datetime import date
from math import isfinite

def report(history, view_start, view_end):
    rows = sorted(history, key=lambda r: r["day"])
    if len({r["day"] for r in rows}) != len(rows):
        raise ValueError("duplicate_day")
    peak = None
    output = []
    for r in rows:
        d, p = date.fromisoformat(r["day"]), r["close"]
        if not isinstance(p, (int, float)) or not isfinite(p) or p <= 0:
            raise ValueError("invalid_close")
        if d > view_end:
            continue
        if peak is None or p > peak[1]:
            peak = (d, p)  # 同价峰值保留最早日期。
        if view_start <= d:
            output.append({"day": d.isoformat(), "close": p,
                           "drawdown": p/peak[1]-1,
                           "peak_day": peak[0].isoformat(), "peak_price": peak[1],
                           "peak_inside_view": view_start <= peak[0] <= view_end})
    return output

# 两条合成曲线拥有相同可见片段，但窗口外的峰值不同。
visible = [{"day": "2026-12-17", "close": 90}, {"day": "2026-12-18", "close": 95}]
a = report([{"day": "2026-11-30", "close": 100}]+visible,
           date(2026,12,17), date(2026,12,18))
b = report([{"day": "2026-11-30", "close": 120}]+visible,
           date(2026,12,17), date(2026,12,18))
assert a[-1]["drawdown"] != b[-1]["drawdown"]
assert not a[-1]["peak_inside_view"] and not b[-1]["peak_inside_view"]
print(a, b)
```

这段离线代码逐日更新参照高点，保留最早同价峰点，之后才选择可见范围。两个合成输入共享可见片段，只有图外高点不同；输出中数值与文字依据会一同变化。重复日期直接拒绝，避免同一日期的两版价格无声覆盖。

##### 5. 别把回看范围叫成全部历史

有限查询下能说的是“这段已取得数据内的高点”。如果缺了早期或中间记录，就不能保证真正最高价已经出现。这个限制应放在报告元信息里，而不是靠使用者猜测。

回撤也不是账户收益。不同复权方式会改变价格表示，持仓现金流、费用和股数又影响净值。本文只处理价格相对已知峰值的窗口口径，不支持从一张回撤图推导交易建议。将时间依赖保存清楚，才能避免下次重开会话又从图表第一天重新算起。

##### 6. FAQ

**Q：1. 只想算窗口内回撤可以吗？**

**A：** 可以。把回看起点与展示起点设成同一天，并明确这是局部窗口定义，别与更长历史口径混用。

**Q：2. 为什么峰点日期没有每天更新？**

**A：** 本文同价保留首次出现日，只有更高价格才更新；这是一项显式的本地政策。

**Q：3. 输入不全时怎样写结果？**

**A：** 保留计算所用范围和缺失说明，只称已取得样本内的峰点，不冒充全历史最高。

##### 7. 小结

回撤需要解释参照物。峰价从何时开始寻找、哪一天出现、是否在当前图内，比单独一个百分比更能说明问题。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=drawdown&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-22_1500_C_csdn -->
#### CSDN

来源：Sheet2 第253行｜用 Python 复盘日内信号前后两根 K 线，怎样写可重现的事件窗口？

标题：Python分钟事件窗口：固定时区、左右端点与实际匹配行

摘要：把事件时刻和窗口合同一起保存，午休或空边界不移动事件、不凑两根。

正文：

**一句话回答：** 先规定事件时刻与时间标签，再用本地左闭右开区间筛选；没有匹配行就保留缺口，不能偷偷向前后挪事件。

##### 1. “十点左右”无法成为可重现输入

复盘笔记只写十点左右，两个人可能分别取09:59或10:01作为中心。再加上接口包含端点方式、时区和bar标签不同，得到的窗口就会变化。事件窗口必须有明确身份：证券、事件时刻、时区、周期、标签语义和左右规则。

还要区分两种需求：墙钟前后两分钟，或按可用交易记录取前后两根。午休时这两者差别很大。本文采用墙钟区间，目标是暴露缺口，不将下午第一条移到上午事件旁边充数。若业务需要交易根窗口，应另建版本并说明跨会话规则。

##### 2. 查询稍宽范围，再本地确定端点

下面通过QuantDash的历史一分钟方法获取候选范围。end_time和start_time按带上海时区的时刻转换为毫秒；本地筛选决定最终是否包含边界，避免依赖尚未核实的服务端包含规则。

```python
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
event = datetime(2026, 12, 18, 10, 0, tzinfo=zone)
qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frame = qd.klines.get("600000.SH", period="1m",
    start_time=int((event-timedelta(minutes=10)).timestamp()*1000),
    end_time=int((event+timedelta(minutes=11)).timestamp()*1000),
    adjust="none", to_dataframe=True)
print(frame[["timestamp", "trade_time", "close"]])
```

真实调用前应安装quantdash、配置环境密钥及确认账户分钟权限。这里的代码只是输入路径，没有实际行情输出；当前示例只讨论A股参数，不依据方法存在就推断港美历史分钟可用。时间标签如果尚未确认，复盘可以显示响应，但不能解释成已确定的事件前后区间。

##### 3. 窗口结果携带可复查合同

|字段|用途|
|---|---|
|event、timezone|还原用户给定时刻|
|left_inclusive|左端包含|
|right_exclusive|右端不包含|
|exact_match|是否存在事件标签|
|rows|实际选中的记录|
|missing_labels|按本地期望网格未出现的位置|

missing_labels只是墙钟网格差异，不代表这些分钟理应成交，也不构成接口缺陷证据。若事件发生在休市期间，空窗口可能是合理结果。事件时间本身也可能是用户估计，需保留来源与精度，而不是替用户编一个毫秒级真实发生时间。

##### 4. 完整的三类边界示例

```python
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

zone = ZoneInfo("Asia/Shanghai")
def at(hm):
    return datetime.fromisoformat("2026-12-18T"+hm).replace(tzinfo=zone)

def window(rows, event, radius=2):
    if event.tzinfo is None:
        raise ValueError("event_timezone_required")
    if len({r["time"] for r in rows}) != len(rows):
        raise ValueError("duplicate_label")
    left, right = event-timedelta(minutes=radius), event+timedelta(minutes=radius)
    selected = sorted([r for r in rows if left <= r["time"] < right], key=lambda r:r["time"])
    expected = [left+timedelta(minutes=i) for i in range(radius*2)]
    actual = {r["time"] for r in selected}
    return {"event": event.isoformat(), "timezone": str(event.tzinfo),
            "left_inclusive": left.isoformat(), "right_exclusive": right.isoformat(),
            "exact_match": event in actual, "rows": selected,
            "missing_labels": [t.isoformat() for t in expected if t not in actual]}

# 合成标签。这里已假定标签合同确认，不代表实际交易时段。
rows = [{"time": at(hm), "close": i+10} for i,hm in enumerate(
        ["09:58:00", "09:59:00", "10:00:00", "10:01:00", "10:02:00"])]
a = window(rows, at("10:00:00"))
b = window([{ "time": at("11:29:00"), "close":10},
            { "time": at("13:00:00"), "close":11}], at("11:30:00"))
c = window([], at("10:00:00"))
assert len(a["rows"]) == 4 and a["exact_match"]
assert not b["exact_match"] and len(b["rows"]) == 1
assert not c["rows"] and len(c["missing_labels"]) == 4
print(a, b, c)
```

合成第一组包含右端10:02，但最终区间排除它；第二组用稀疏标签展示中间没有记录时不跨到下午凑满；第三组全空仍保留四个期望位置。这里的日期及时段不是官方日历。生产接入需要核对所有记录时区、周期和bar标签，再交给这个选择器。

##### 5. 两根的含义要在图上保持一致

如果标题写“前后两根”，正文应明确到底是墙钟两分钟还是实际存在的交易bar。本例一分周期以事件标签为中心，取前两分钟和事件起的两个分钟位置，右端不包含；若事件正好落在一根内部，必须先定义如何锚定，不能随手floor后丢掉实际事件时刻。

研究观察可以使用事件之后的数据，在线信号却不能在事件时就消费未来bar。回放结果应带观察版本、真实匹配时间和缺项说明，不支持从窗口截图推断信息因果关系、成交路径或投资建议。

##### 6. FAQ

**Q：1. 午休事件为什么没有四根？**

**A：** 本文按墙钟时间取窗口，不跨午休寻找更多交易行。没有记录就显示缺口。

**Q：2. 接口已经传时间范围，为什么本地还过滤？**

**A：** 本地明确左右端点，并核对实际返回行，避免服务端范围语义不明或多返回边界影响复现。

**Q：3. 事件不是整分钟怎么办？**

**A：** 保留实际事件时刻，另行定义标签锚定或窗口政策，并输出实际匹配标签，不能静默改写事件时间。

##### 7. 小结

窗口由可保存的合同定义，而不是由“差不多”决定。时区、端点、实际行和缺口一起输出，复盘才可被别人重复。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-22_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第240行｜从股票代码表识别北交所样本，行情中的 .BJ 和证券类型如何交叉核对？

标题：北交所样本识别别只看数字前缀：代码后缀与元数据交叉核对

摘要：保留输入代码，联合symbol、exchange、region与type复核，不一致就待审而不自动改码。

正文：

**一句话回答：** 把.BJ后缀当作候选条件，再用已核实的交易所映射、区域和证券类型交叉检查；仅凭数字前缀不能完成分类。

##### 1. 数字看起来像，不代表证券身份已确定

从代码表筛选样本时，常见做法是判断开头几位数字。这样容易把历史格式、录入错误或其他证券混入统计。更危险的是发现不符合预期就自动改后缀，程序可能把用户想查询的证券变成另一个标识。

保留输入，分别记录代码后缀判断和元数据判断，再比较它们。冲突是一项有用结果，应进入复核清单。本文讨论本地研究样本识别，不提供历史所有代码映射，也不以数字规则推断某只股票当前一定存在或账户一定有权限。

##### 2. 先读元数据，再按授权观察行情

QuantDash的instruments.get传入列表时返回元数据列表，字段模型含symbol、code、exchange、region和type。quotes.get按代码列表读取行情。下面的920047.BJ及沪深代码只是查询参数例子，代码没有实际执行，也不声称当前有这些返回。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
symbols = ["920047.BJ", "600000.SH", "000001.SZ"]
metadata = qd.instruments.get(symbols)
quotes = qd.quotes.get(symbols=symbols)
print([{k:r.get(k) for k in ["symbol", "code", "exchange", "region", "type"]}
       for r in metadata])
print([{k:r.get(k) for k in ["symbol", "timestamp", "last_price"]} for r in quotes])
```

关联必须按完整symbol，不能按两个列表相同位置zip，因为缺项会让后续全部错位。元数据缺失和行情缺失分别记录；有元数据不等于有行情权限，有行情也不自动补全交易所或证券类型。

##### 3. 哪些证据足以进入北交所股票样本

|检查|处理|
|---|---|
|输入完整代码以.BJ结束|成为候选，不直接定性|
|返回symbol与输入一致|防止关联到其他证券|
|exchange映射已确认|与后缀交叉核对|
|region为CN，type为stock|限定本题研究范围|
|字段缺失或冲突|review，保留输入不改码|

所核对SDK把exchange定义为字符串，没有给本文提供完整取值映射。因此不能猜一个字符串当成线上北交所代码。应从有证据的文档和授权样本确认并记录映射版本；没有映射时即使后缀正确也保持review。

##### 4. 完整的分类与冲突示例

```python
def classify(symbol, metadata, bj_exchange_values):
    suffix_bj = symbol.endswith(".BJ")
    if metadata is None:
        return {"symbol":symbol, "status":"review", "reason":"missing_metadata"}
    if metadata.get("symbol") != symbol:
        return {"symbol":symbol, "status":"review", "reason":"symbol_mismatch"}
    if bj_exchange_values is None:
        return {"symbol":symbol, "status":"review", "reason":"unverified_exchange_mapping"}
    keys = ("exchange", "region", "type")
    if any(metadata.get(k) is None for k in keys):
        return {"symbol":symbol, "status":"review", "reason":"missing_field"}
    exchange_bj = metadata["exchange"] in bj_exchange_values
    if suffix_bj != exchange_bj:
        return {"symbol":symbol, "status":"review", "reason":"suffix_exchange_conflict"}
    if suffix_bj and (metadata["region"] != "CN" or metadata["type"] != "stock"):
        return {"symbol":symbol, "status":"review", "reason":"region_or_type_conflict"}
    return {"symbol":symbol, "status":"bj_stock" if suffix_bj else "other"}

# TEST_BJ为合成枚举，不能直接作为线上exchange实际值。
allowed = {"TEST_BJ"}
metadata = {"symbol":"920047.BJ", "exchange":"TEST_BJ", "region":"CN", "type":"stock"}
assert classify("920047.BJ", metadata, allowed)["status"] == "bj_stock"
assert classify("920047.BJ", None, allowed)["reason"] == "missing_metadata"
assert classify("920047.BJ", metadata, None)["status"] == "review"
wrong = {**metadata, "symbol":"920047.SH"}
assert classify("920047.SH", wrong, allowed)["reason"] == "suffix_exchange_conflict"
print(classify("920047.BJ", metadata, allowed))
```

离线例子特意使用TEST_BJ，说明它不是产品枚举。正确样本、缺元数据、映射未核实和错误后缀分别有结果。代码从不把920047.SH改成.BJ，只报告后缀与合成交易所映射冲突；真实环境需要先装入实际已核实的映射。数字前缀完全不参与决定。

##### 5. 报表保留拒绝路径比强行归类更重要

建议分别列出候选数、元数据确认数、行情有返回数、冲突数和未知数。分类后再按实际需要统计，而不是让unknown自动落入“其他市场”。元数据观察时刻与行情时间也需保留，不能把今天的分类直接当成所有历史日期的身份。

本文不支持全部历史证券覆盖、历史改码关系或自动纠错。证券类型字符串的存在也不证明所有扩展字段齐全。缺项原因没有证据就留未知，后续核实只更新新的分类版本，原输入和此前判定保持可追溯。

##### 6. FAQ

**Q：1. 看到.BJ还要查元数据吗？**

**A：** 若报表要求确认普通股票身份，应核对区域、类型及交易所。后缀只是候选依据。

**Q：2. exchange应该填什么值？**

**A：** 按实际文档和获授权返回核实，不照抄本文的TEST_BJ；映射未确认时保持待审。

**Q：3. 错误后缀能否自动纠正？**

**A：** 本文不纠正。先保留输入和冲突原因，再由明确的校验流程确认目标证券，避免查询对象被悄悄改变。

##### 7. 小结

用完整标识关联元数据与行情，保留分类依据和冲突。让未知有去向，比用前缀规则给所有输入硬贴市场标签更可靠。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-22_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第253行｜用 Python 复盘日内信号前后两根 K 线，怎样写可重现的事件窗口？

标题：同一条日内信号，为什么别人截出来的K线和你不一样？

摘要：事件复盘要先定义钟表时间还是交易根数，并保留真实匹配与空窗口。

正文：

**一句话回答：** 先把事件时间和截取规则写成数据，再看K线；没有记录的边界应如实为空，而不是把中心移动到最近一根。

##### 1. 复盘截图缺的通常是规则

一句“信号出现在十点附近”对交流很方便，对程序却不够。十点是上海时区还是机器时区，标签代表区间开始还是结束，截取时是否包含十点后的第二分钟，这些细节都会改变图上内容。截图本身无法补回这些信息。

我会先写清事件由谁提供、精度到哪一级，保留事件原始时刻，再定义匹配政策。整分钟事件可以精确找标签，非整分钟则需要明确锚定；两者不要共享一个看似精确的时间字段却隐藏了转换。

##### 2. 你需要的是两分钟，还是两条记录

这是最关键的选择。午休附近，墙钟两分钟可能只有一条甚至没有记录；前后两条交易记录却可能跨到下午。它们都能被程序实现，但研究含义不一样。本文坚持墙钟窗口，只显示真实落在范围内的记录。

|约定|本文选择|
|---|---|
|事件时区|显式Asia/Shanghai|
|窗口区间|左端包含、右端排除|
|缺少标签|记录缺失，不凑数|
|找不到中心|exact_match为False|
|跨会话|不自动改为交易根窗口|

期望分钟网格不是交易日历。空位可能来自会话安排、数据权限或其他因素，只能提示需要核对，不能一律叫缺失成交。

##### 3. 接口只负责候选数据，窗口由本地裁定

下面用QuantDash查询一段明确的一分钟候选范围。代码没有执行联网查询，日期与代码为演示参数，权限和真实可用范围仍要实际确认。

```python
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
event = datetime(2026, 12, 18, 10, 0, tzinfo=zone)
qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frame = qd.klines.get("600000.SH", period="1m",
    start_time=int((event-timedelta(minutes=10)).timestamp()*1000),
    end_time=int((event+timedelta(minutes=11)).timestamp()*1000),
    adjust="none", to_dataframe=True)
print(frame[["timestamp", "trade_time", "close"]])
```

返回后检查timestamp、市场日期和标签合同。即使查询范围已经传给接口，也要在本地执行最终端点规则，并保存实际最早最晚时间。这里不支持把历史查询能力扩展解释为所有市场分钟覆盖，或把接口数据当成事件发生时间的证明。

##### 4. 把实际匹配直接放进结果

```python
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

zone = ZoneInfo("Asia/Shanghai")
def at(hm):
    return datetime.fromisoformat("2026-12-18T"+hm).replace(tzinfo=zone)

def window(rows, event, radius=2):
    if event.tzinfo is None:
        raise ValueError("event_timezone_required")
    if len({r["time"] for r in rows}) != len(rows):
        raise ValueError("duplicate_label")
    left, right = event-timedelta(minutes=radius), event+timedelta(minutes=radius)
    selected = sorted([r for r in rows if left <= r["time"] < right], key=lambda r:r["time"])
    expected = [left+timedelta(minutes=i) for i in range(radius*2)]
    actual = {r["time"] for r in selected}
    return {"event": event.isoformat(), "timezone": str(event.tzinfo),
            "left_inclusive": left.isoformat(), "right_exclusive": right.isoformat(),
            "exact_match": event in actual, "rows": selected,
            "missing_labels": [t.isoformat() for t in expected if t not in actual]}

# 合成标签。这里已假定标签合同确认，不代表实际交易时段。
rows = [{"time": at(hm), "close": i+10} for i,hm in enumerate(
        ["09:58:00", "09:59:00", "10:00:00", "10:01:00", "10:02:00"])]
a = window(rows, at("10:00:00"))
b = window([{ "time": at("11:29:00"), "close":10},
            { "time": at("13:00:00"), "close":11}], at("11:30:00"))
c = window([], at("10:00:00"))
assert len(a["rows"]) == 4 and a["exact_match"]
assert not b["exact_match"] and len(b["rows"]) == 1
assert not c["rows"] and len(c["missing_labels"]) == 4
print(a, b, c)
```

示例用合成时间验证三件事：右端确实被排除，稀疏区间不会向下午找替代，空输入仍有完整的窗口说明。若落地数据含重复标签，应先处理版本冲突，不能让字典覆盖后看上去只有一条。代码未运行，断言是供读者检查合同的示范。

##### 5. 复盘可以看未来，在线预测不可以

事后观察信号之后的两分钟是正常研究需求，但不能在同一报告中冒充信号发出时已经知道的特征。应区分决策时点输入与事件后观察，训练标签也需要单独管理。

最后保存输入版本、事件来源精度、窗口政策、实际行和未匹配位置。别人拿到这些资料，才能判断差异来自数据版本还是截取规则。研究窗口不支持证明事件导致了价格变化，更不能据此还原一根内的成交先后或给出交易结论。

##### 6. FAQ

**Q：1. 直接找最近时间戳不就行了吗？**

**A：** 那是另一项匹配政策，可能移动事件中心，必须输出偏移和容许范围，不能当精确匹配。

**Q：2. 图上的空白需要补齐吗？**

**A：** 按本文墙钟定义保留空白，先查会话和数据条件；补旧值会改变观察对象。

**Q：3. 没有公开事件来源能写吗？**

**A：** 可以研究用户自定信号，但要注明事件来自本地记录，不能伪称公告或新闻的真实发生时刻。

##### 7. 小结

让复盘先回答“怎样截取”，再回答“看到了什么”。真实空白和未匹配状态也是结果的一部分。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-22_1300_D_csdn -->
#### CSDN

来源：Sheet2 第250行｜Python 算个股因子排名，怎样让并列与缺失不会被代码顺序改变？

标题：Python因子排名可重现：同日特征、并列政策和缺值一起固定

摘要：排名由分值和明确的同分政策决定，输入顺序不应改变结果，缺失不参与候选。

正文：

**一句话回答：** 先确认每个分值来自同一研究日，再显式选择全部保留并列或固定名额；用完整代码作确定性次序，不让输入顺序决定名单。

##### 1. 稳定排序不能替你决定业务政策

Python排序稳定意味着相等键保留输入次序，并不意味着输入次序有研究意义。API返回顺序、并发完成顺序或文件顺序变化时，同分边界就可能换人。若只写sort_values后head(10)，读者不知道第十名同分的人为何被排除。

将问题拆为三步：哪些记录有资格参与、同分如何编号、边界如何选择。本文使用竞争排名：两个第一之后下一名为第三；选择名单则单独决定。全保留并列可能超过名额，固定名额需要一个非经济性的确定次序，不能把代码顺序解释成更优信号。

##### 2. 先从同日数据构建特征

QuantDash的klines.batch可显式请求日线、截止与复权，所核对实现以symbol映射到DataFrame。下面只展示少量候选数据的读取。实际特征计算应确认每股都有指定日期，不可各自拿末行后当同一天横向排名。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = qd.klines.batch(["600000.SH", "000001.SZ", "600519.SH"],
    period="1d", count=2, end_time=1797638400000,
    adjust="none", to_dataframe=True, max_workers=1)
# frames 是 symbol -> DataFrame；先核对共同研究日再计算特征。
for symbol, frame in frames.items():
    print(symbol, frame[["trade_date", "close"]].tail())
```

示例end_time是毫秒参数，不代表此次已执行或拿到这些股票。响应缺项、缺当日、收盘价无效时进入excluded。排名函数不是SDK内置能力；任何量价特征的定义、预热长度、复权和样本范围都需由研究者另行固定。

##### 3. 输入与输出合同

|项目|本文规定|
|---|---|
|有效日期|严格等于expected_day|
|分值|有限数，None/NaN不参与|
|同分名次|竞争排名，共享名次|
|all_ties|边界同分全部纳入|
|fixed_count|按symbol次序截取固定名额|
|重复代码|拒绝，防止同股重复占位|

证券代码应是已确认的完整标识，包括市场后缀。不能用简称作次序，因为简称可能重名或变化；也不能用随机数打散同分而不保存种子与政策。若分值四舍五入后展示，要说明排名使用未舍入值还是展示值，否则肉眼同分可能名次不同。

##### 4. 完整的确定性排名示例

```python
from math import isfinite

def ranking(rows, expected_day, limit, tie_policy):
    if limit < 1 or tie_policy not in {"all_ties", "fixed_count"}:
        raise ValueError("bad_policy")
    if len({r["symbol"] for r in rows}) != len(rows):
        raise ValueError("duplicate_symbol")
    valid, excluded = [], []
    for r in rows:
        value = r.get("score")
        if r["day"] != expected_day or not isinstance(value, (int, float)) or not isfinite(value):
            excluded.append(r["symbol"])
        else:
            valid.append(r)
    ordered = sorted(valid, key=lambda r: (-r["score"], r["symbol"]))
    ranks = {r["score"]: 1+sum(x["score"] > r["score"] for x in ordered) for r in ordered}
    if tie_policy == "fixed_count":
        selected = ordered[:limit]
    else:
        cutoff = ordered[min(limit, len(ordered))-1]["score"] if ordered else None
        selected = [r for r in ordered if r["score"] >= cutoff]
    return [{**r, "rank": ranks[r["score"]]} for r in selected], sorted(excluded)

# 合成分值；不代表行情因子或推荐名单。
rows = [dict(symbol=s, day="2026-12-18", score=v) for s,v in
        [("600000.SH", 2.0), ("000001.SZ", 2.0), ("600519.SH", None)]]
a = ranking(rows, "2026-12-18", 1, "fixed_count")
b = ranking(list(reversed(rows)), "2026-12-18", 1, "fixed_count")
assert a == b and a[0][0]["symbol"] == "000001.SZ"
assert len(ranking(rows, "2026-12-18", 1, "all_ties")[0]) == 2
print(a)
```

在合成材料中两只股票同分，固定名额政策按代码决定输出，反转输入依然一致；全部并列政策则输出两只。缺值明确列到排除名单，绝不先填成0。若真实因子允许负分，0本来可能比负分高，因此缺失填0会改变研究结果。

##### 5. 验收从名单和排除原因开始

对多种输入排列应得到相同结果；同分边界、全缺值、重复代码、日期不一致和名额大于有效数都要检查。报告同时列出有效数、排除数、同分政策、名次算法和研究日期，便于解释人数为何超出或少于目标。

本文不支持以排名高低给出收益承诺或买卖建议。自选池本身会带来选择偏差，使用今天名单研究过去也可能产生幸存者偏差。确定性只保证相同输入和规则产生同一结果，不能证明分值定义正确、数据完整或策略具有预测力。

##### 6. FAQ

**Q：1. 并列一定要全部保留吗？**

**A：** 取决于研究设计。固定名额和全部保留都可行，但需要事先声明，不能看结果临时改。

**Q：2. 为什么缺失不能当0？**

**A：** 0可能是合法分值，会参与排序并超过负分。缺失表达未知，应该独立排除或使用另有依据的处理政策。

**Q：3. 同分按代码截取有投资含义吗？**

**A：** 没有。它只是为了确定性设置的次序，不能将其解释成优劣判断。

##### 7. 小结

把资格、名次和边界选择拆开，输入顺序就不会替你决定名单。稳定结果是研究的基础条件，而不是策略有效性的证据。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-22_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第237行｜五档买卖盘的价差为什么会成负数？在本地先做交叉盘口检查

标题：盘口负价差先做交叉检查：普通、锁住、交叉与缺边分开

摘要：同一响应取买卖首档，保留时间戳和有效性，负价差不解释成可执行机会。

正文：

**一句话回答：** 卖一减买一为负时只说明观察到交叉盘口，不能证明存在可执行套利；先确认同一快照、档位顺序和两边有效性。

##### 1. 价差符号不能代替交易判断

看板常把价差画成一个数字，负数时再用醒目颜色提示。问题是这个数字可能来自两个不同时间的缓存，也可能来自缺边补零，甚至来自错误排序。即使来自同一个响应，也不能据此断定订单可以在两个价格立即成交。

应先分辨四类观察状态：正常正价差、买卖同价、买一高于卖一、至少一边缺少可用首档。分类只描述输入，不能自动归因于竞价、链路延迟、交易机制或数据错误；一次响应没有足够证据说明原因。

##### 2. 接口调用只取同一个快照

QuantDash的depth.get读取单个标的盘口，所核对返回结构包含买卖价格数组、数量数组及毫秒timestamp。SDK示例按索引表示档位；在具体账户数据接入时还应核对首档及方向，不应先重新排序价格后让数量沿用旧顺序。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
snapshot = qd.depth.get("600000.SH")
print({k: snapshot.get(k) for k in
       ["symbol", "timestamp", "bid_prices", "bid_volumes", "ask_prices", "ask_volumes"]})
```

打印字段是教学观察方式，正式日志还需遵循数据使用授权。代码不包含密钥值，凭证只从环境读取。本文没有执行真实盘口请求，不声称某个账户五档齐全或更新频率达标。数组长度和数量单位都应由实际合同确认。

##### 3. 先确定可用首档的含义

|类别|本地条件|说明|
|---|---|---|
|normal|ask1大于bid1|正价差观察|
|locked|ask1等于bid1|同价观察，不代表成交保证|
|crossed|ask1小于bid1|交叉观察，需复核|
|missing_side|首档不完整或无有效量|不计算数值|
|unknown|档位顺序未确认|不做符号分类|

这里把正价格、正数量且两数组长度相等定义为可用首档。这是保守的本地门禁，并非对所有市场空档编码的官方声明。数量为零不等于字段缺失，两者都要保留；如果服务另有空档约定，应核实后形成独立版本。

##### 4. 完整的四类分类器

```python
from decimal import Decimal

def top(side_prices, side_volumes):
    if not side_prices or not side_volumes:
        return None
    if len(side_prices) != len(side_volumes):
        return None
    price, volume = side_prices[0], side_volumes[0]
    if price is None or volume is None:
        return None
    p, v = Decimal(str(price)), Decimal(str(volume))
    return (p, v) if p.is_finite() and v.is_finite() and p > 0 and v > 0 else None

def spread_state(book, order_verified):
    if not order_verified:
        return {"state": "unknown", "timestamp": book["timestamp"]}
    bid = top(book.get("bid_prices", []), book.get("bid_volumes", []))
    ask = top(book.get("ask_prices", []), book.get("ask_volumes", []))
    if bid is None or ask is None:
        return {"state": "missing_side", "timestamp": book["timestamp"], "spread": None}
    spread = ask[0]-bid[0]
    state = "normal" if spread > 0 else "locked" if spread == 0 else "crossed"
    return {"state": state, "timestamp": book["timestamp"], "spread": str(spread)}

# 单响应、各一档的合成输入；不表示真实盘口。
base = {"symbol": "600000.SH", "timestamp": 1000,
        "bid_prices": [10], "bid_volumes": [20], "ask_volumes": [30]}
books = [{**base, "ask_prices": [p]} for p in (10.1, 10, 9.9)]
books.append({**base, "ask_prices": [], "ask_volumes": []})
results = [spread_state(b, True) for b in books]
assert [r["state"] for r in results] == ["normal", "locked", "crossed", "missing_side"]
print(results)
```

Decimal在这里用于对已读入数字的十进制展示进行运算，不会恢复网络JSON解析前可能丢失的精度。示例无阈值容差，正式系统应依据已核实tick_size决定是否需要规范化；不能随意四舍五入让交叉变正常。买卖来自book同一个对象，timestamp随结果一起返回。

##### 5. 告警应该告诉人检查什么

交叉时保存标的、时间、完整响应身份、两边首档、门禁政策和当前状态。后续观察可以作为新的版本对比，不能覆盖之前证据后声称异常从未发生。如果两个缓存时间不同，先标时间不一致，不把它送进上述四类的正常分类。

缺边不自动认定停牌，负价差也不支持直接自动下单。可用性还受到延迟、账户、交易规则、订单执行和费用影响，本文没有验证这些条件。用途限于本地研究与数据质量排查，盘口数组也不等于任意深度或历史订单簿服务。

##### 6. FAQ

**Q：1. 负价差能否显示为零避免误报？**

**A：** 不能静默改值。保留crossed状态和实际差值，显示层可以提示待核查，但不篡改输入。

**Q：2. 没有卖一时减零行不行？**

**A：** 不行。缺边应输出缺失状态和空价差，零会制造错误符号。

**Q：3. 同一响应是否证明两边可立即成交？**

**A：** 不能。它有助于消除本地拼接不同响应的问题，但执行可能性仍需独立证据。

##### 7. 小结

价差是观察值，状态是解释边界。先把同快照、首档和缺失检查做好，再讨论异常原因，不能把交叉读成交易机会。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

### 第2篇 · 15:00

<!-- article:2026-12-22_1500_D_csdn -->
#### CSDN

来源：Sheet2 第254行｜Python 多场景回测报告想省时间，怎样单次取数后让不同假设真正用同一份输入？

标题：多场景报告只取一次行情：用冻结输入隔离成本假设与数据变化

摘要：先固定历史输入，再比较两种本地成本假设，输入摘要一致才有资格横向比较。

正文：

**一句话回答：** 把取数从场景函数中移出，冻结带口径的输入；各情境只改变假设，并在结果中保存同一份输入摘要。

##### 1. 每次重取会混入第二个变量

比较两种手续费时，如果每次都重新请求价格，结果差异可能同时来自成本和行情版本。即使请求参数相同，数据也可能被修订，账户返回范围或缺失状态也可能不同。报告只写“参数A优于B”，便会把输入变化误解释成参数效果。

建立三个阶段：准备并验收输入、冻结研究快照、运行多个场景。场景函数不持有客户端，不自行补数据；缺少必要行直接失败，回到输入阶段处理并生成新版本。这样每次改变数据都会留下明确边界。

##### 2. 显式取数并确认共同范围

下面使用QuantDash批量日线，固定截止、周期和不复权。调用返回symbol到DataFrame的映射，应逐标的核对日期、重复与质量，不把一张表的最后一行当成所有股票共同末端。真实执行前需配置环境密钥与权限。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
# 此调用只放在输入准备阶段，不能在每个场景函数里重复调用。
frames = qd.klines.batch(["600000.SH", "000001.SZ"], period="1d", count=20,
    end_time=1797638400000, adjust="none", to_dataframe=True, max_workers=1)
for symbol, frame in frames.items():
    print(symbol, frame[["timestamp", "trade_date", "close"]].tail())
```

“单次取数”在这里指一次受控的输入准备阶段，不保证只有一个HTTP请求。批量方法可能分块，DataFrame名称解析也可能触发元数据请求，SDK重试和服务计费更不能由这一行代码推导。本文没有进行联网查询。

##### 3. 输入身份包含参数和内容

|层面|需要保存|
|---|---|
|查询合同|标的、粒度、复权、截止、范围|
|实际内容|排序后的时间和价格、缺项清单|
|观察版本|本地快照身份及准备时间|
|场景假设|成本、执行时刻、股数等明确配置|
|结果关联|输入摘要与场景配置|

只比较查询参数不够，因为相同参数可能取得不同版本；只比较价格摘要也不够，因为同样的数值可能有不同口径。冻结嵌套元组而不只是最外层对象，防止一个场景修改后影响后一个。摘要用于内容关联，不证明真实性或完整性。

##### 4. 完整的冻结输入与双场景示例

```python
import json
import hashlib
from dataclasses import dataclass
from decimal import Decimal

@dataclass(frozen=True)
class Input:
    contract: tuple
    rows: tuple

def identity(data):
    text = json.dumps({"contract":data.contract, "rows":data.rows},
                      sort_keys=True, separators=(",",":"), allow_nan=False)
    return hashlib.sha256(text.encode()).hexdigest()

def scenario(data, cost_bps):
    if cost_bps < 0:
        raise ValueError("negative_cost")
    # 仅合成单股、固定股数、期初买入期末卖出的纸面情境。
    prices = [Decimal(str(r[2])) for r in data.rows]
    if len(prices) < 2 or any(not p.is_finite() or p <= 0 for p in prices):
        raise ValueError("bad_prices")
    qty, rate = Decimal("100"), Decimal(str(cost_bps))/Decimal("10000")
    gross = (prices[-1]-prices[0])*qty
    cost = (prices[0]+prices[-1])*qty*rate
    return {"input_sha256":identity(data), "cost_bps":cost_bps,
            "gross_pnl":str(gross), "assumed_cost":str(cost), "net_pnl":str(gross-cost)}

# 行结构是(timestamp, symbol, close)，合成样本仅单股，不能混股首尾计算。
data = Input(("600000.SH", "1d", "none", 2000, "example-v1"),
             ((1000,"600000.SH",10), (2000,"600000.SH",11)))
before = identity(data)
results = [scenario(data, x) for x in (5, 20)]
assert all(r["input_sha256"] == before for r in results)
try:
    data.rows[0][2] = 999
except TypeError:
    pass
else:
    raise AssertionError("mutable_input")
assert identity(data) == before
print(results)
```

代码使用两条单股合成价格，100股、首日买入末日卖出，成本按双边成交额乘一个假设费率。5和20基点都只是情境，不是某市场或服务收费标准。结果毛损益相同、假设成本不同，且引用相同输入摘要。尝试修改嵌套价格必须失败，顺序不应改变其他场景。

##### 5. 从示例到真正研究还缺什么

多股时不能把所有价格混在一个列表取首尾；必须按证券建立持仓与交易账本，再按日期估值。现金、分红、税费、最小费用、滑点、成交限制和缺价都需要独立合同。这个示例不支持声称已经完成真实历史回测，也不是SDK回测服务。

若要改变研究截止、复权或输入质量，应重新准备快照，并把新一组场景与旧组分开。输入共享只能控制一个实验变量，不能证明手续费设定合理、交易可以成交或结果具有预测能力。保存被拒绝场景和错误原因，不能只留下最漂亮的一组输出。

##### 6. FAQ

**Q：1. 用同一个DataFrame引用就算冻结吗？**

**A：** 不算。场景可能原地修改它。应使用不可变结构、深复制隔离或受控只读接口，并核对执行前后身份。

**Q：2. 参数相同的两次查询可以视为同一输入吗？**

**A：** 应比较实际内容与观察版本，不能仅凭查询参数认定相同。

**Q：3. 怎样减少比较中的干扰？**

**A：** 场景函数只接收已验收输入和明确假设，不在内部取数、补数或改数据；结果保存输入摘要与全部配置。

##### 7. 小结

先固定研究数据，再改变情境假设。让取数、计算和结果关联各有清晰合同，才能知道报告差异究竟来自哪里。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-22_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第241行｜行情池有股票也有 ETF，怎样在报表中保留证券类型却不重复统计同一输入？

标题：股票与ETF行情池合并：按证券代码计数，保留池来源与类型冲突

摘要：多池报表不按简称去重，重复观测与唯一证券分开统计，冲突保留而不强制归类。

正文：

**一句话回答：** 以完整symbol标识证券，保留每次来自哪个查询池；名称相同不合并，代码跨池出现则保留观测并复核证券类型。

##### 1. 把简称当键会制造两种错误

股票和ETF可能有相似或相同简称。按名称分组会把两只证券合成一行；反过来，同一代码从两个池出现，如果每行都计数，会把一只证券算成两只。报表必须区分证券身份、查询来源和观察次数，三者不能共用一列“数量”。

完整证券代码适合作为本地合并键，名称只是显示字段。查询池表示本次从哪里获得候选，不必然等于证券最终类型。若一个代码同时出现在股票和ETF候选里，应进入复核，而不是由最后一次请求覆盖前一次分类。

##### 2. 按实际可用清单读取候选池

QuantDash的quotes.get接受universes或symbols，两者不能同时传，默认返回行情列表。CN_Stock、CN_ETF在本题作为候选池标识；执行前必须确认实际清单和账户授权，方法支持字符串不等于这些池对当前账户必然可用。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)

def fetch_pools(verified_universe_ids):
    # 标识来自已核实且获授权的池清单；不能默认当前账户可用。
    requested = {"CN_Stock": "stock", "CN_ETF": "etf"}
    if not set(requested).issubset(verified_universe_ids):
        raise ValueError("universe_not_verified")
    observations = []
    for pool in requested:
        rows = qd.quotes.get(universes=[pool])
        observations.extend({"pool":pool, "quote":row} for row in rows)
    return observations

# 取得实际可用池清单后才调用fetch_pools；本文不伪造核实结果。
```

两次查询顺序执行，不构成跨池同一时刻快照。每个quote的timestamp随观测保留，不能统一替换成任务时间。本文没有执行真实池请求，不声称股票与ETF字段完整度、数量单位、更新频率或覆盖完全相同。

##### 3. 统计分母先说清楚

|统计项|计数依据|
|---|---|
|响应观测数|每次返回的观察记录|
|唯一证券数|不同完整symbol|
|单池候选数|该pool内唯一symbol|
|确认类型数|池预期与元数据一致且无冲突|
|待复核数|跨池矛盾、未知池或缺元数据|

元数据可用instruments.get按完整代码查询，并据symbol关联，不按列表位置。模型中type包含stock与etf，但某次响应是否有对应字段仍要检查。简称与行情ext.type缺失时不猜类型，更不能把None当成股票。

##### 4. 完整的来源保留与去重示例

```python
from collections import defaultdict
from copy import deepcopy

EXPECTED = {"CN_Stock":"stock", "CN_ETF":"etf"}
def merge(observations, metadata):
    grouped = defaultdict(list)
    for item in observations:
        grouped[item["quote"]["symbol"]].append(deepcopy(item))
    result = []
    for symbol in sorted(grouped):
        items = grouped[symbol]
        pools = sorted({x["pool"] for x in items})
        types = {EXPECTED[p] for p in pools if p in EXPECTED}
        meta = metadata.get(symbol)
        reasons = []
        if len(types) != 1 or any(p not in EXPECTED for p in pools):
            reasons.append("pool_type_conflict")
        if meta is None or meta.get("symbol") != symbol or meta.get("type") not in types:
            reasons.append("metadata_missing_or_conflict")
        result.append({"symbol":symbol, "pools":pools,
                       "security_type":next(iter(types)) if len(types)==1 and not reasons else None,
                       "status":"review" if reasons else "confirmed",
                       "reasons":reasons, "observations":items})
    return result

# 不同证券同简称，仍是两行；同代码误入两池，仍只有一行但需复核。
obs = [{"pool":p, "quote":{"symbol":s, "timestamp":1000, "ext":{"name":"同名样本"}}}
       for p,s in [("CN_Stock","600000.SH"), ("CN_ETF","510000.SH")]]
meta = {s:{"symbol":s,"type":t} for s,t in [("600000.SH","stock"),("510000.SH","etf")]}
a = merge(obs, meta)
b = merge(obs+[dict(pool="CN_ETF", quote=obs[0]["quote"])], meta)
assert len(a) == 2 and all(x["status"] == "confirmed" for x in a)
assert len(b) == 2 and b[1]["status"] == "review"
assert len(b[1]["observations"]) == 2
print(a, b)
```

合成第一组不同代码共用“同名样本”，仍输出两行。第二组把股票代码又放入ETF池，不多算证券，但保留两条观察和pool_type_conflict。代码仅合并身份，不为冲突证券选择最新价格；如果需要价格，必须另行定义观察时间、质量和优先级政策，不能用执行顺序代替。

##### 5. 让未确认项继续留在报表里

输出应保留所有证券和对应observations，确认分类和待复核分开展示。若同一池同一代码重复返回，唯一证券数不增加，但观察数应反映重复，并核对时间和版本。需要跨日比较时保存元数据观察时刻，不把今天的类型强加到所有过去日期。

这里不支持全市场覆盖、自动纠错或字段一致性保证；池权限不足时记录该池失败，而不把另一个池的结果冒充完整合集。数据保存与分享遵守授权，分类报表也不构成选股建议。身份清楚以后，价格、量和类型统计才能各自使用正确分母。

##### 6. FAQ

**Q：1. 同简称是不是同一证券？**

**A：** 不是。身份应使用完整代码，简称可以重复或变化，只适合展示。

**Q：2. 代码跨池出现就直接删一条吗？**

**A：** 证券层面可按代码只计一次，但保留各来源观测和冲突原因，不能无声丢掉证据。

**Q：3. CN_ETF可以直接认定当前账户可用吗？**

**A：** 不能。先核实可用池和授权，查询失败就记录真实缺口，不把客户端接受字符串当作可用性证明。

##### 7. 小结

证券按代码计数，观察按来源和时间保存，类型按证据确认。把这三层分开，才能既避免重复又不掩盖池之间的冲突。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---
