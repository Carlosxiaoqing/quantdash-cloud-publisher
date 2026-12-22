# 分钟查询count=100不是全日：实际首尾、数量和空窗口一起验收

**一句话回答：** 先定义所需时间窗，再核对返回的首尾和数量；count=100只限定请求候选，不能证明包含该日全部分钟。

## 1. 输出看起来很长，也可能只是尾段

控制台打印一百行，滚动几屏以后很容易让人觉得“一天都在这里”。但某个合成窗口可能原有120个分钟位置，查询只留下后100个，前面的观察已经不在结果中。若后续统计仍标“全日”，缺口会被隐藏。

先把业务需要的起止时间写出来，再把实际返回范围放在旁边。记录数用于解释请求是否可能触顶，首尾用于展示覆盖位置；两者都不是官方会话或完整性证据，不能互相替代。

## 2. 明确数量，不猜默认

QuantDash的历史get支持显式count及毫秒起止。下面保留100作为待检查条件，代码没有真实执行，安装quantdash并配置环境密钥仍不等于当前账户有完整历史分钟权限。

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

需要纠正一个常见误解：所核对0.1.0的intraday在count省略时不由客户端填100，说明描述为当日可用数据。它不是“默认100”的同义词，也不意味着收盘后的全日最终数据一定齐全。不同方法应分别读参数合同，不能把历史方法的数量习惯复制过去。

## 3. 三种输出状态的有限含义

|状态|事实|后续检查|
|---|---|---|
|possible_truncation|返回数达到请求数量|查范围是否被截，不能立即说已截断|
|not_limit_saturated|非空且少于请求数量|看实际时间、权限和缺口|
|empty_window|指定窗口内没有行|核对意图及响应，不填零|

达到100也可能正好只有100条，因此“可能截断”只是告警。少于100也可能是部分范围而非完整日，空窗更不等于证券当天无交易。需要会话与日历时，应引用独立核实资料，不把理论分钟格当市场事实。

## 4. 完整的窗口检查示例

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

第一组明确从120个人工位置中取后100个，检查会显示首行晚于请求起点。第二组只有80个仍是非空，不能与无数据合并；第三组才是真正的空窗。示例保留full_session_confirmed=False，说明它没有凭数量或首尾替你完成会话验证。

## 5. 不要通过补行制造完整

若发现可能截断，可以按授权和接口合同重新规划查询范围，但应保留每次请求、数量与实际返回。本文不讨论上限分片或自动重试方案，也不承诺扩大count就一定覆盖整天。请求失败需要真实错误，不能被转成一个空列表。

研究报表应显示查询周期、复权、时间窗、实际首尾、有效条数和完整性未确认状态。午休、停牌、权限和数据缺失需要独立排查，不能凭缺一根自动归因。这里不支持由分钟结果推导全时段记录保证或收益结论。

## 6. FAQ

**Q：1. 刚好100条是不是一定被截断？**

**A：** 不一定，只能提示请求数量可能成为边界，还要核对所需范围与实际响应。

**Q：2. 不到100条就算查全了吗？**

**A：** 不能。少数可能来自窄范围、权限、缺失或其他因素，数量不足不是完整证明。

**Q：3. intraday不写count是不是100？**

**A：** 所核对版本不会在客户端自动注入100；应按该方法的当日可用范围说明和实际响应核查。

## 7. 小结

把请求范围和实际覆盖并排，让数量告警保持其有限含义。程序有一百行输出，不等于研究已经拥有完整的一天。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
