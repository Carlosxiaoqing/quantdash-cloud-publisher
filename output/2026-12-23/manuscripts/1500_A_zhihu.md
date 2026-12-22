# 查出100根分钟K线，就能把它叫作全天行情吗？

**一句话回答：** 不能只看行数；你需要知道希望覆盖哪段时间、实际得到哪段，以及数量参数是否可能影响结果。

## 1. 最容易误认的是一个整齐数字

查询结束后屏幕显示100行，很容易把它当成一个完整结果。可如果起点已经在你需要的时间之后，这一百行只是后半段。相反，80行也不一定失败，更不等于完全没有数据。

所以我会先把“全天”改成可检验的范围说明：市场、日期、周期与时间边界。然后让程序报告实际首尾和数量。没有独立会话证据时，宁可写“返回范围如下”，也不要给出一个无法证明的完整标签。

## 2. 历史方法和当日方法别共用猜测

以下用QuantDash历史分钟的显式count=100作为例子。真实环境需密钥与权限，示例没有取到任何当天结果。起止由调用者给出，最后仍由本地检查决定哪些记录属于目标范围。

```python
import os
from quantdash import QuantDash

def read_candidate(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    return qd.klines.get(symbol, period="1m", count=100,
        start_time=start_ms, end_time=end_ms, adjust="none")
# 对响应timestamp核对实际首尾；count不是完整交易日证明。
# intraday不传count时，0.1.0客户端不会自行注入100。
```

当日intraday是另一份合同。0.1.0源码在省略count时不塞入100，说明说的是当日可用数据；可用、当前已形成和完整交易日并非同一个承诺。不能为了方便写作给所有分钟查询安上相同默认数量。

## 3. 状态只表达已观察事实

|你看到的结果|可以说|还不能说|
|---|---|---|
|达到请求条数|可能触及数量边界|一定丢了多少根|
|少于条数且非空|实际有这些记录|已经覆盖整日|
|窗口内为空|本次没有匹配行|当天无交易或接口故障|

把这些状态分开，后面的排查才有方向。缺一个阶段需要检查会话及实际范围，不应该先用重复价格补齐，再用补齐后的表去证明完整。打印时省略显示和查询时限制数量也要分辨，它们可能产生不同问题。

## 4. 用人工120个位置检查直觉

```python
def inspect_window(timestamps, start_ms, end_ms, requested_limit):
    if type(requested_limit) is not int or requested_limit <= 0 or start_ms >= end_ms:
        raise ValueError("invalid_window_policy")
    if len(set(timestamps)) != len(timestamps):
        raise ValueError("duplicate_timestamp")
    selected = sorted(t for t in timestamps if start_ms <= t < end_ms)
    if not selected:
        status = "empty_window"
    elif len(selected) >= requested_limit:
        status = "possible_truncation"
    else:
        status = "not_limit_saturated"
    return {"status":status, "returned":len(selected),
            "first":selected[0] if selected else None,
            "last":selected[-1] if selected else None,
            "requested_start":start_ms, "requested_end_exclusive":end_ms,
            "full_session_confirmed":False}

# 120个人工分钟位置，不对应某个交易所真实会话。
start = 1000000
all_rows = [start+i*60000 for i in range(120)]
end = start+120*60000
limited = all_rows[-100:]
a = inspect_window(limited,start,end,100)
b = inspect_window(all_rows[:80],start,end,100)
c = inspect_window([],start,end,100)
assert a["status"] == "possible_truncation" and a["first"] > start
assert b["status"] == "not_limit_saturated" and b["returned"] == 80
assert c["status"] == "empty_window"
assert not any(x["full_session_confirmed"] for x in [a,b,c])
print(a,b,c)
```

这个例子没有使用任何交易所日历。第一组取后100个，会明确暴露起点变晚；80个位置仍被标为非空状态，空列表另有状态。它检查的是报表是否准确表达覆盖，不是证明真实市场应有120根。

## 5. 把完整性核查留成明确的一步

如果研究需要真正的全时段，应先核实适用会话、数据标签和权限，再比较实际时间。对于窗口中断、重复或修订，保留输入版本与原因，不用扩大数量后“看起来够多”作为验收。

这里不支持全市场分钟覆盖或完整性的保证，也没有运行真实查询。回看统计需要知道每个缺口是怎样处理的；当证据不足时，输出未确认是一种有效结果，远好于让“100”这个数字替代了业务定义。

## 6. FAQ

**Q：1. 只检查第一条和最后一条够吗？**

**A：** 还不够，中间可能有缺口或重复；首尾是必要覆盖信息，不能替代完整性核查。

**Q：2. 返回空表就应自动补查其他日期吗？**

**A：** 先保留原意图与错误，不能用其他日期的数据冒充本日答案。

**Q：3. 为什么代码不自动填满分钟格？**

**A：** 因为人工分钟格不等于真实交易记录，补行会把未知改变成伪造观察。

## 7. 小结

让输出说明自己覆盖了哪里，而不是让一个整齐的行数替你宣布查全。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
