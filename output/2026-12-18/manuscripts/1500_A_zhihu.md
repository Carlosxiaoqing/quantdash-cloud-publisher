# 历史分钟线拿到一万行就完整了吗？从分窗到合并逐项证明

**一句话回答：** 下载到“一万根”只是响应条数，不是历史区间完整的证明；要把窗口、上限和合并身份一起验收。

## 1. 为什么“很多行”会带来虚假的安全感

研究者常把一大段日期交给接口，返回上万行便认为下载完成。但如果服务按条数截取较近部分，较早记录仍然缺失。分成两段又可能引入新问题：两个含端点窗口都收进同一根bar，图表看起来正常，滚动指标却重复计算了一次。

因此需要分别问两件事：每个窗口有没有疑似截断，全部窗口合并时有没有重复或冲突。前者靠缩小可疑窗口和核对边界，后者靠明确定义观测身份。只在最终DataFrame上调用一次drop_duplicates，无法回答前一个问题。

## 2. 先说清楚算法能证明什么

本文的人工服务使用整数毫秒闭区间，达到cap时只返回较近记录。算法遇到触顶就二分，直到片内条数小于cap；不能再分仍触顶就报错。真实QuantDash客户端允许period、adjust、count和毫秒起止，但不能只凭参数名称假设所有服务端边界规则已经确认。读者接入前应以短窗核对端点和覆盖，不能把模拟定义当成接口实测。

| 层次 | 验收对象 | 不自动包含的保证 |
| --- | --- | --- |
| 单次请求 | 返回数、首尾时间、错误 | 账户拥有全部分钟历史 |
| 分片 | 当前窗是否触顶 | 非触顶就绝不缺数据 |
| 合并 | 四维键及同键内容一致 | 没有停牌、休市或供应缺口 |
| 研究样本 | 明确会话范围和排除规则 | 所有市场适用同一套日历 |

## 3. 先用很小的上限验证程序

例子只用五条人工记录和cap=2，方便观察截断。它还验证相邻片段完全重复时可合并、重复调用输出一致，以及缺失时刻不会自动被生成。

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

合并键不能只有timestamp，同一毫秒不同证券、周期或调整方式是不同观测。同键不同值也不应静默保留“最新一条”，应把冲突交给修订审查。这个设计让错误提前暴露，而不是混入后面的收益计算。

## 4. 怎样谨慎换成真实历史请求

下面给出固定A股日的接线，时间先绑定Asia/Shanghai再转毫秒。实际请求需要相应权限，历史分钟并不等于当日分时，也不代表港股、美股有同样覆盖。精确客户端版本对count的说明是最大10000，这不是数据可用年限或账户额度。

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

先用短窗观察实际首尾，再逐步扩大；请求异常应保存失败片段，不返回一个伪装成功的空列表。如果窗口恰好返回cap根，即使碰巧真的只有这么多，也选择继续拆分，因为额外核对比假定完整更容易审计。

## 5. 下载任务需要保留未完成项

每片保存请求条件、数量、范围、摘要和错误，有权限但缺数据、无权限、网络失败和确实没有交易，是不同状态。最终合并报告同时列唯一bar数、去掉的相同记录数、冲突键和未解释缺口。不要按一分钟步长生成全日网格再把所有缺口填零，这会把午休、停牌和漏数都变成同一种“平静”。

分片器也无法识别所有交易会话。需要完整覆盖时，另输入有依据的日历和会话定义，按市场解释时间戳。重试只针对已知失败片段，保留旧版本文件，避免每次重新下载时覆盖掉可追溯证据。

## 6. FAQ

**Q：1. 相邻窗口应不应该重叠？**

**A：** 可以按已核实的接口语义设计。本文递归用不重叠整数毫秒窗，另用合并器处理外部片段重叠；关键是边界规则明确而非凭感觉加减一天。

**Q：2. 如果一个窗口没有返回记录，能否标成休市？**

**A：** 不能仅据空响应判断。先排除请求失败、权限和覆盖范围，再结合实际会话与停牌资料解释。

**Q：3. 上限从10000改小会不会改变业务含义？**

**A：** 只要端点和分片覆盖相同，它改变请求安排而非目标样本。应使用幂等和覆盖检查证明这一点，而不只比较下载耗时。

## 7. 小结

可靠下载需要一份能说明成功和未完成的清单。窗口缩小解决截断疑虑，键与内容检查解决拼接冲突，真实覆盖则仍由数据合同和会话资料共同决定。

## 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
