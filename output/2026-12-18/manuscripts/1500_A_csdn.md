# A股历史分钟线如何分片：触顶缩窗、边界去重与冲突检查

**一句话回答：** 大窗口返回一万根不等于区间完整，触及数量上限时应缩窗再验；跨片用代码、周期、调整方式和时间戳组成唯一键，完全重复可合并，内容冲突必须停下。

## 1. 条数很多，仍可能漏掉较早分钟

历史分钟请求同时受时间边界和数量参数影响。你要的是一个区间，服务端可能只返回其中符合数量约束的一部分。看见一万行只能证明拿到一万行，不能证明最早一分钟也在。另一方面，相邻窗口可能把共同端点都取回来，直接拼接就会重复。

QuantDash SDK的 `klines.get` 接受毫秒起止、周期、调整方式和count，精确版本说明中给出count上限10000。客户端签名不是账户分钟权限和实际年限的保证，端点包含规则及返回截断行为仍应在自己的接口合同中核对。下面算法对本地结果按含端点窗口验收；人工服务明确具有该语义，真实服务需要先验证再接入。

## 2. 先定义片段身份和失败条件

每次请求记录代码、period、adjust、起止毫秒和实际数量。只用时间戳去重可能把不同证券或价格口径合并，因此唯一键是四项组合。若同键内容完全相同，可以视为相同观测的重复传输；若价格不同，就保存冲突并停止，不能靠先来后到选权威值。

| 观察 | 程序动作 |
| --- | --- |
| 返回数小于cap | 接受当前请求结果，另做覆盖核验 |
| 返回数恰等于或大于cap | 怀疑截断，二分缩小窗口 |
| 最小毫秒窗仍触顶 | 报错，检查合同，不无限重试 |
| 相邻片段同键同值 | 只保留一条观测 |
| 同键不同值或越界 | 保留诊断并停止 |

小于cap只是没有触顶，不自动证明缺失时段都能解释。最终覆盖仍需要交易日历、交易会话和实际资料，不能由分页器自行补造分钟。

## 3. 离线复现端点重叠、触顶和幂等

人工服务故意只返回窗口内最后几条，让大窗产生截断。递归拆成左右不重叠的整数毫秒窗，左侧含mid、右侧从mid+1开始。另用两份重叠列表检查完全重复的合并，重复运行得到同样结果。

```python
import json

KEYS = ("symbol", "period", "adjust", "timestamp")

def merge_pages(pages):
    seen = {}
    for page in pages:
        for row in page:
            key = tuple(row[k] for k in KEYS)
            if key in seen and seen[key] != row:
                raise ValueError(f"同键内容冲突: {key}")
            seen[key] = row.copy()
    return sorted(seen.values(), key=lambda r: tuple(r[k] for k in KEYS))

def split_fetch(fetch, start, end, cap=10000):
    if start > end or cap <= 0:
        raise ValueError("窗口或cap无效")
    rows = fetch(start, end, cap)
    for r in rows:
        if not start <= r["timestamp"] <= end:
            raise ValueError("响应越过当前窗口")
    if len(rows) < cap:
        return rows
    # 恰好触顶也视为可能截断；一个毫秒内仍触顶则停止，不能无限重试。
    if start == end:
        raise ValueError("最小窗口仍触顶，需核查返回合同")
    mid = (start + end) // 2
    return merge_pages([split_fetch(fetch, start, mid, cap),
                        split_fetch(fetch, mid + 1, end, cap)])

# 人工服务：含两端点，达到cap后仅给最靠后的记录。
base = [{"symbol": "600000.SH", "period": "1m", "adjust": "none",
         "timestamp": t, "close": 10 + t / 1000} for t in [0, 1, 3, 4, 7]]
def simulated(start, end, cap):
    return [r.copy() for r in base if start <= r["timestamp"] <= end][-cap:]

result = split_fetch(simulated, 0, 7, cap=2)
assert len(result) == 5
assert {r["timestamp"] for r in result} == {0, 1, 3, 4, 7}
assert len(merge_pages([base[:3], base[2:]])) == 5
assert result == split_fetch(simulated, 0, 7, cap=2)
assert 2 not in {r["timestamp"] for r in result}  # 不补造缺失时刻。
print(json.dumps(result, ensure_ascii=False, indent=2))
```

测试cap=2只是让小样本也能触顶，不是接口限额。样例没有2、5、6这些时间点，结果保持缺失，不填平为假bar。真实请求若一日有缺口，应输出缺口及原因状态：休市、午休、停牌和请求失败各有不同含义。

## 4. 明确上海时间后接入实际请求

A股示例选择 `600000.SH` 的固定历史日，使用带时区datetime转为整数毫秒。程序需要读者具备对应历史分钟权限；不对当前实际可取年限作承诺，也不把此例推广到港美历史分钟。下面沿用上一节函数，真实拉取调用默认注释，避免把教程当作已执行结果。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

zone = ZoneInfo("Asia/Shanghai")
start = int(datetime(2024, 1, 2, 9, 30, tzinfo=zone).timestamp() * 1000)
end = int(datetime(2024, 1, 2, 15, 0, tzinfo=zone).timestamp() * 1000)
with QuantDash() as qd:
    def fetch(a, b, cap):
        data = qd.klines.get("600000.SH", period="1m", adjust="none",
                             count=cap, start_time=a, end_time=b)
        fields = list(data)
        if len({len(data[f]) for f in fields}) != 1:
            raise ValueError("响应列长不一致")
        return [{**dict(zip(fields, values)), "symbol": "600000.SH",
                 "period": "1m", "adjust": "none"}
                for values in zip(*(data[f] for f in fields))]
    # 有权限时自行执行；先确认时间端点、覆盖和count规则。
    # rows = split_fetch(fetch, start, end, cap=10000)
```

第一次自测可以从很短区间开始，人工核对首尾时间和相邻窗公共端点，再放大窗口。对请求失败，应保留该片未完成状态，不能用空列表冒充无数据；重试应针对明确未完成的片段，不能每次重跑都从头覆盖所有历史文件。

## 5. 分片归档还需要一份清单

清单登记每个窗口、尝试次数、返回范围、数量、内容摘要和错误。合并之后再统计唯一键数量、冲突数及覆盖缺口。文件写入用独立临时文件并在验收通过后替换目标，避免进程中断留下半份历史样本。这里的分片是读者本地程序行为，SDK没有因此提供历史不可变版本服务。

一万根上限也不是存储年限，更不是免费额度。分钟频率、市场、标的权限和账户限频需独立核实。遇到无权限，应报告真实拒绝，不能换成当日分时数据伪装成历史分钟。

窗口没有触顶不代表历史覆盖完整，真实端点与会话还需核对，不能从模拟服务推导账户权限。

## 6. FAQ

**Q：1. 返回9999根就能证明没有截断吗？**

**A：** 只能说没有触及本次cap。覆盖可能受其他条件影响，仍需核对请求区间、会话和实际返回边界。

**Q：2. 为什么同键数据不同不能保留最后一次？**

**A：** 后一次可能是修订，也可能混入了不同口径或错误响应。需要保存两份证据并解释选择，时间顺序不是自动裁决规则。

**Q：3. 用更高并发能解决缺页吗？**

**A：** 并发只改变请求安排，不能证明覆盖。先把窗口、触顶和缺项验收做对，再按实际限频设置并发与重试。

## 7. 小结

数量上限触发缩窗，唯一键保障合并，冲突与缺口保留为可见结果。分页成功只是拿齐已确认窗口的观测，不是为所有缺失时刻创造数据。

## 8. 参考

- [QuantDash SDK 0.1.0历史K线实现](https://pypi.org/project/quantdash/0.1.0/)
