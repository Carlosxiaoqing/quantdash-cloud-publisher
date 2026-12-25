# 日线分区迟到时如何放行研究任务：按依赖清单判断就绪

**一句话回答：** 按交易日、数据版本和代码维护分区清单，让下游只检查自己的依赖，并把文件缺失、未提交和零行结果分别记录。

## 1. 从整批等待改成按任务验收

三只标的中，一只正常落盘，一只成功返回空表，另一只还没收到结果。如果只看批处理进程是否退出，单股图表会一直等，而依赖两只股票的价差分析反倒可能读到半张表。调度器需要读取生产者最后发布的清单，不能直接数目录里的文件。

| 检查项|有效条件|失败时处理 |
| --- | --- | --- |
| 分区身份|日期和版本均一致|隔离上一轮文件 |
| 完成标记|提交成功|继续等待 |
| 有效行数|满足下游窗口|核对停牌与缺口 |
| 依赖关系|必需代码齐备|只阻塞有关任务 |

## 2. 在隔离环境验证处理逻辑

离线清单用四元组表示日期、版本、提交标记和行数。运行后 chart 可以启动，spread 报 B 为空，basket 报 C 缺失。可将 B 改成上一版本的三十行，验证旧文件不会冒充当天就绪。生产环境还应按不同任务设最小历史长度。

```python
def evaluate(needs, manifest, day, revision):
    blocked = {}
    for code in sorted(needs):
        row = manifest.get(code)
        if row is None:
            problem = "missing"
        elif row[:2] != (day, revision):
            problem = "wrong partition"
        elif row[2] != "committed":
            problem = "unfinished"
        elif row[3] <= 0:
            problem = "empty"
        else:
            continue
        blocked[code] = problem
    return blocked

version = ("2026-12-24", "v3")
files = {"A": (*version, "committed", 30), "B": (*version, "committed", 0)}
tasks = {"chart": {"A"}, "spread": {"A", "B"}, "basket": {"A", "C"}}
for job, needs in tasks.items():
    print(job, evaluate(needs, files, *version) or "ready")
```

## 3. 服务端取数与异常处理

获权服务按代码批量查不复权日线。SDK 0.1.0 的表格转换按代码给出表，先以请求集合核对键，再验每张表的目标交易日和时间戳唯一性。示例将缺失与空表汇总提醒，生成清单时要回到 frames 分别判断。逻辑任务数、实际分块请求、重试和成功写入量各计一次独立指标。

```python
from quantdash import QuantDash

def history():
    names = ["600519.SH", "000001.SZ"]
    frames = QuantDash().klines.batch(names, period="1d", count=30,
                                      adjust="none", to_dataframe=True)
    missing = [s for s in names if s not in frames or frames[s].empty]
    return frames, missing
```

## 4. 适用范围与排查顺序

文件存在不代表写入完成。先在不可变版本目录写数据、校验摘要，再原子发布清单。跨存储系统要用可验证的版本指针。迟到分区到达后只唤醒阻塞的消费者，已完成任务按任务名和清单版本做幂等保护，避免覆盖早期报告。

## 5. FAQ

**Q：1. 停牌日允许空表算成功吗？**

**A：** 只有任务显式允许且有停牌依据时才标为可接受缺口。要求计算完整交易窗口的作业仍要按自己的条件决定。

**Q：2. 历史够三十行但最后一天太早呢？**

**A：** 记录最新有效日期和期望日期的差。条数是窗口条件，末端日期是新鲜度条件，两者都要验证。

## 6. 小结

让阻塞原因直接指向代码和具体分区。运维看到 missing 去查生产进度，看到 empty 去查数据含义，而正常图表无需陪同等待。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
