# 最后一根分钟线能进模型吗？用闭合门禁保留open、closed与unknown

**一句话回答：** 响应中出现一根bar不代表它已闭合；只有标签规则、会话边界与时钟可信时，才按明确的确认政策放行。

## 1. “最后一行”不是完成标记

盘中查询会不断更新，一条新记录可能刚开始形成，也可能用区间结束时刻作标签。直接取tail(1)会把两种语义混为一谈。即使两次价格相同，也可能只是暂时没有变化，不能用“连续两次没变”证明已最终完成。

适合模型的数据至少要经过两层判断：该时间区间是否应当结束，以及服务数据是否满足你定义的确认政策。前者是本地时间逻辑，后者还涉及延迟、修订与接口合同。本文给出保守的区间门禁，不把它称为服务端最终定稿保证。

## 2. 先核实接口实际提供了什么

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

## 3. 三态比一个布尔值更安全

|状态|含义|下游处理|
|---|---|---|
|open|可信区间仍未结束或确认宽限未过|不进入依赖闭合线的模型|
|closed|满足已核实的本地时间规则|继续数据质量与修订政策检查|
|unknown|标签、时钟或会话不足|待核实，禁止默认为真|

本地时钟是否可信需用部署环境的同步状态和允许误差判断，不能由函数自己设True当作证据。宽限秒数是业务参数，不是接口延迟承诺。午休和收盘需要明确会话边界，不能仅用“时间戳加一分钟”跨会话拼接。

## 4. 完整的保守门禁示例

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

## 5. 生产接入还需要保存哪些证据

每次判定保存symbol、period、响应时间戳、接收时刻、标签规则版本、会话规则版本、宽限值和拒绝原因。模型输入记录对应这些证据，而不只保存一列close。若后来历史归档修订该根，应按输入版本处理，不无声替换已经评估的特征。

closed只是本文门禁的结果，不支持宣称“绝无未来修订”。如果关键标签未核实，正确行为是停用依赖闭合状态的计算，并保留价格观察用于查看；可以继续处理其他已确认数据。不能为了让信号不断档，把unknown降级成open后再按固定等待自动放行。

## 6. FAQ

**Q：1. 等一分钟是不是一定够？**

**A：** 不一定。开始标签、结束标签及服务延迟不同，必须先明确合同；等待时长也不能证明最终定稿。

**Q：2. 一行没有变化能作为closed吗？**

**A：** 不能单独作为依据。价格稳定和区间完成是不同事实。

**Q：3. 规则尚未拿到还能保留行情吗？**

**A：** 可以保留获授权的观察数据和unknown标记，但需要闭合线的模型不能消费这些记录。

## 7. 小结

把闭合判断从取末行代码中独立出来，显式保留未知原因。只有数据、时间与会话规则都足够时，模型输入才具有可解释的边界。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
