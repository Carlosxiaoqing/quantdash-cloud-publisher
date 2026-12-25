# QuantDash 2026-12-26 文章合稿

时区：Asia/Shanghai；共11篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · test-080000

<!-- article:2026-12-26_test-080000_A_csdn -->
#### CSDN

来源：Sheet2 第308行｜到价提醒已经发了，为什么券商里看不到成交？

标题：Python 到价提醒的四段日志：从快照越线到券商成交回报

摘要：用两个有效报价可以计算向上穿越，但只有券商提供的委托编号和成交明细才能把这件事同账户里的交易关联起来。

正文：

**一句话回答：** 用两个有效报价可以计算向上穿越，但只有券商提供的委托编号和成交明细才能把这件事同账户里的交易关联起来。

##### 1. 把一条通知拆成四种记录

假设 10:00:01 看到 9.97，两秒后是 10.04，观察线为 10 元。程序把通知发送时间写回行情时间列，导出的表就像在 10 元完成了交易。改表时先把报价、规则、委托和成交分开。即便提醒系统只有前两张表也完全合理，后两张表缺席时绝不能自行填入价格。

| 记录|主键示例|能说明什么 |
| --- | --- | --- |
| 行情|代码和源时间|那次观测值 |
| 规则|规则版本和观测对|发生了穿越 |
| 委托|账户和委托编号|券商受理情况 |
| 成交|成交编号|成交价与数量 |

##### 2. 用 Python 复现关键步骤

下面用相对毫秒和十进制字符串模拟三次轮询。第一次判断应通知，第二次仍在上方要保持安静。再把顺序反过来，旧包只能触发基线重建。五秒是演示允许的间隔，不能跨收盘保留它。

```python
from decimal import Decimal

def cross(before, after, level, max_gap_ms):
    t0, p0 = before
    t1, p1 = after
    if not 0 < t1 - t0 <= max_gap_ms:
        return "rebuild"
    a, b, line = map(Decimal, (p0, p1, level))
    if min(a, b, line) <= 0:
        raise ValueError("bad price")
    return "notify" if a < line <= b else "quiet"

samples = [(1000, "9.97"), (3000, "10.04"), (4000, "10.06")]
for left, right in zip(samples, samples[1:]):
    print(cross(left, right, "10.00", 5000))
print(cross(samples[1], samples[0], "10.00", 5000))
```

##### 3. 接到获权数据源

在获权后端安装 quantdash 和 pandas，由进程读取 QUANTDASH_API_KEY。调用 snapshot 后按代码维护前一条观测，把毫秒 timestamp 和 str(last_price) 传入判断。prev_close 可解释日涨幅，不能替代上次采样价。SDK 0.1.0 的这条取数路径没有发单动作。

```python
from quantdash import QuantDash

def snapshot(symbol="600519.SH"):
    qd = QuantDash()
    df = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if df.empty:
        raise LookupError(symbol)
    part = df.loc[df["symbol"] == symbol, ["timestamp", "last_price", "prev_close"]]
    if len(part) != 1 or part.isna().any().any():
        raise ValueError("ambiguous or incomplete quote")
    return part.to_dict("records")[0]
```

##### 4. 适用范围与排查顺序

合成例只支持同一交易段、同一标的和同一规则。跳空时无法证实中间曾出现恰好 10 元的成交。通知重试用代码、方向、规则版本和触发时间做唯一键。若人工另行发单，按券商回报分别核对已报、部分成交、撤销与拒绝，别把消息送达回执写入成交量。

##### 5. FAQ

**Q：1. 程序启动就在 10 元以上呢？**

**A：** 没有前一个有效点时先记基线。若需要启动即报，给它独立的事件类型，统计时不要混入穿越次数。

**Q：2. 两次相同时间戳但价格不同怎么办？**

**A：** 保存冲突样本并检查数据源修订规则。仅按到达顺序覆盖会制造无法复核的穿越。

##### 6. 小结

验收时让三条模拟数据只产生一次提醒，再核对委托表仍为空。两个条件一起满足，才说明通知没有被误记成交易。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_test-080000_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第290行｜如何让行情接口在上游故障时明确显示最后一次成功数据？

标题：行情服务断网演练：让最后一次成功报价有明确的退出时间

摘要：把源时间、成功接收时间和失败状态分开存，按使用场景计算报价年龄，超过期限就撤下数值，预警在取数失败时直接暂停。

正文：

**一句话回答：** 把源时间、成功接收时间和失败状态分开存，按使用场景计算报价年龄，超过期限就撤下数值，预警在取数失败时直接暂停。

##### 1. 为什么缓存命中率升高，用户却一直看到旧价格

设想网关在超时后返回缓存，每次命中都更新响应里的时间。浏览器的时钟在走，报价的时钟却停了。排查时保留原始快照，另建一条尝试记录。失败只能更新错误类别和尝试时间，不准碰成功记录。多租户缓存键还要带授权范围，不能因为上游离线就扩大可见范围。

| 字段|写入时机|用途 |
| --- | --- | --- |
| timestamp|读取源报价|计算年龄 |
| received_at|校验成功|区分传输延迟 |
| last_error|本轮失败|展示原因 |
| stale|生成视图|提醒读者已降级 |

##### 2. 在隔离环境验证处理逻辑

用两个场景和一条模拟报价做演练。两秒时教学页应标旧值，提醒暂停。十九秒时提醒已超时；超过一百二十秒，两个场景都不再返回价格。把现在时间拨回到样本之前也应拒绝展示。阈值只为演示。

```python
def show(cache, now_ms, purpose, failed):
    ttl = {"lesson": 120_000, "alert": 5_000}[purpose]
    if cache is None:
        return {"state": "empty"}
    age = now_ms - cache["timestamp"]
    if not 0 <= age <= ttl:
        return {"state": "expired", "age": age}
    if failed and purpose == "alert":
        return {"state": "paused"}
    return dict(cache, age=age, stale=failed,
                label="上次成功" if failed else "本次读取")

point = dict(symbol="600519.SH", timestamp=1000,
             last_price="19.90", source="demo")
for t in (3000, 20000, 121001):
    for scene in ("lesson", "alert"):
        print(scene, show(point, t, scene, True))
```

##### 3. 服务端取数与异常处理

后端使用环境变量提供授权，调用示例函数后把代码和来源名称随结果存下。对 last_price 做有限正值检查，同时检查 timestamp 是否比同代码的已有记录新。即使这次正常收包，旧时间戳也不能让年龄归零。客户端收到降级标识后应取消闪烁和方向箭头。

```python
from quantdash import QuantDash

def snapshot(symbol="600519.SH"):
    qd = QuantDash()
    df = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if df.empty:
        raise LookupError(symbol)
    part = df.loc[df["symbol"] == symbol, ["timestamp", "last_price", "prev_close"]]
    if len(part) != 1 or part.isna().any().any():
        raise ValueError("ambiguous or incomplete quote")
    return part.to_dict("records")[0]
```

##### 4. 适用范围与排查顺序

年龄以毫秒计算，依赖两端时钟的可比性。市场休市要显示最近收盘所属日期，不能照搬盘中阈值。示例不支持跨进程一致性，真实读写用带版本条件的更新防止慢请求覆盖。鉴权失败要先撤销不再允许的访问，不能执行普通网络故障回退。

##### 5. FAQ

**Q：1. 首次启动就断网会怎样？**

**A：** 没有成功记录时返回 empty，保留错误时间和重试入口，页面不画价格为零的折线。

**Q：2. 服务恢复就解除暂停吗？**

**A：** 先等同一标的新鲜有效点。若提醒判断依赖前后两次采样，还要重建比较基线再开放触发。

##### 6. 小结

演练时同时盯住接口返回值和页面最终状态。过期后响应里不再包含价格，前端也要清空旧组件，才能避免静默展示过时数据。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_test-080000_A_zhihu -->
#### 知乎

来源：Sheet2 第308行｜到价提醒已经发了，为什么券商里看不到成交？

标题：收到股票到价消息，却找不到成交记录，该先查什么？

摘要：先找提醒所用的两次报价，再去券商查同一账户的委托流水。即使提醒判断正确，也可能从头到尾都没有委托。

正文：

**一句话回答：** 先找提醒所用的两次报价，再去券商查同一账户的委托流水。即使提醒判断正确，也可能从头到尾都没有委托。

##### 1. 通知里那个十元到底是什么

把观察线想成一把尺。第一次看尺子，价格在 9.97，第二次已经在 10.04。你确实看见它从线下到了线上，却没看见两次之间每一笔买卖。尤其容易误读的是手机弹窗只写了“到达 10 元”，看上去很像一个准确的成交价。把它改写为“上次 9.97，本次 10.04，跨过 10 元”，证据就清楚多了。

| 要问的问题|应查看的位置|不够用的证据 |
| --- | --- | --- |
| 越线了吗|两条带时间的快照|单个最新价 |
| 发单了吗|正确账户的委托回报|通知已读 |
| 买到多少|逐条成交回报|委托数量 |

##### 2. 哪些信息能从接口中得到

查行情只需要知道标的。示例函数在配置了个人环境变量的 Python 端读取快照，取回最新价、昨收和源时间。昨收回答的是相对前一交易日涨跌了多少。即使它低于目标，今天也可能早就越过目标很多次。这个函数既不连接券商账户，也不读取持仓。

```python
from quantdash import QuantDash

def snapshot(symbol="600519.SH"):
    qd = QuantDash()
    df = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if df.empty:
        raise LookupError(symbol)
    part = df.loc[df["symbol"] == symbol, ["timestamp", "last_price", "prev_close"]]
    if len(part) != 1 or part.isna().any().any():
        raise ValueError("ambiguous or incomplete quote")
    return part.to_dict("records")[0]
```

##### 3. 把判断放进一个小实验

可以把下面三次观察当成手机屏幕的三张截图。最后一次虽然价格更高，却没有再从线下走一遍。最后一行专门试一次时间倒流，看看延迟消息会不会骗过规则。数字全是构造的，时间从零开始计。

```python
from decimal import Decimal

def cross(before, after, level, max_gap_ms):
    t0, p0 = before
    t1, p1 = after
    if not 0 < t1 - t0 <= max_gap_ms:
        return "rebuild"
    a, b, line = map(Decimal, (p0, p1, level))
    if min(a, b, line) <= 0:
        raise ValueError("bad price")
    return "notify" if a < line <= b else "quiet"

samples = [(1000, "9.97"), (3000, "10.04"), (4000, "10.06")]
for left, right in zip(samples, samples[1:]):
    print(cross(left, right, "10.00", 5000))
print(cross(samples[1], samples[0], "10.00", 5000))
```

##### 4. 适用范围与排查顺序

这套解释仅适用于观察型提醒。如果另有委托服务，沿着通知编号找对应操作记录，再用账户及委托号向券商核对。委托可能排队、撤回或只成交一部分。缺少委托证据时先查清原状态，避免为了试验再下同一笔单。

##### 5. FAQ

**Q：1. 屏幕曾显示正好十元，为什么还不能确定成交？**

**A：** 那是市场的一次价格观测。你的订单是否在场、排在哪里、成交多少，需要账户级证据。

**Q：2. 先收到弹窗，后看到更低的价格，提醒错了吗？**

**A：** 把推送到达时间和报价时间分开看。即使价格后来回落，较早的那次穿越仍可能真实发生。

##### 6. 小结

给提醒加上观测区间，给交易保留券商流水。以后拿到一张截图，先看它回答的是哪个问题，再决定去哪里查下一步。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## B组

### 第1篇 · test-080000

<!-- article:2026-12-26_test-080000_B_csdn -->
#### CSDN

来源：Sheet2 第309行｜让 AI 帮我查“平安”，怎样防止选错股票？

标题：给股票问答加一道确认：用 Python 拦住“平安”的歧义查询

摘要：把用户提供的候选代码逐个查成标的卡片，确认市场、类型和完整代码之后再读报价，模型只能在本轮候选中选择。

正文：

**一句话回答：** 把用户提供的候选代码逐个查成标的卡片，确认市场、类型和完整代码之后再读报价，模型只能在本轮候选中选择。

##### 1. 先定义问答程序允许进入的状态

“平安今天怎么样”很容易在检索的第一步就跑偏。若直接取名称中含有平安的第一项，即使价格和收益算法都正确，最后也可能回答了另一家公司。把候选集合的版本存进本轮会话，确认动作带上这个版本，切换自选清单后旧按钮立即失效。

| 状态|输入|允许输出 |
| --- | --- | --- |
| ask|简称和候选列表|候选卡片 |
| review|代码越界或品种不符|要求核对 |
| snapshot|用户确认的完整代码|对应快照及缺失清单 |

##### 2. 用 Python 复现关键步骤

本地示例使用两条手写元数据，交易所缩写只用于演示。首次调用应返回两个选择；第二次显式确认银行；第三次变更后缀必须退回核对。真实服务还应验证确认来自用户交互事件，不能把模型自己生成的 confirmed 字段当授权。

```python
options = {
    "000001.SZ": ("平安银行", "CN", "stock", "SZ"),
    "601318.SH": ("中国平安", "CN", "stock", "SH"),
}
def decide(text, candidates, confirmed=None):
    matches = {s: v for s, v in candidates.items() if text and text in v[0]}
    if confirmed is None:
        return "ask", sorted(matches.items())
    if confirmed not in matches or matches[confirmed][1:3] != ("CN", "stock"):
        return "review", []
    return "snapshot", [confirmed]

print(decide("平安", options))
print(decide("平安", options, "000001.SZ"))
print(decide("平安", options, "000001.SH"))
```

##### 3. 接到获权数据源

在后端设置 QUANTDASH_API_KEY。先以空确认列表调用 inspect_codes，核对返回的 name、region、type、exchange，随后将经确认的单个代码交给同一版本的候选集合。SDK 的 instruments.get 按标识读取元数据，这里没有假设它能做任意中文模糊搜索。

```python
from quantdash import QuantDash

def inspect_codes(codes, confirmed):
    qd = QuantDash()
    options = {}
    for code in dict.fromkeys(codes):
        item = qd.instruments.get(code)
        if item["symbol"] != code:
            raise ValueError("identity mismatch")
        options[code] = (item["name"], item["region"], item["type"], item["exchange"])
    if not confirmed:
        return options
    wanted = set(confirmed)
    if not wanted <= options.keys():
        raise ValueError("unknown selection")
    rows = qd.quotes.get(symbols=sorted(wanted))
    seen = {r["symbol"] for r in rows}
    if seen - wanted or len(seen) != len(rows):
        raise ValueError("unexpected response")
    return rows, sorted(wanted - seen)
```

##### 4. 适用范围与排查顺序

示例只支持预先提供的候选，并且决策层限定境内股票。元数据请求失败就停止该轮，不要删掉失败项后自动认定剩下的唯一候选。报价缺行与昨收为零都应中止收益计算，二者分别记录为缺数和分母无效。

##### 5. FAQ

**Q：1. 能把用户上次的选择当默认值吗？**

**A：** 可以显示最近一次选择供确认。市场、品种或候选集改变时让旧选择失效，避免跨对话误用。

**Q：2. 为什么按代码核对报价，不按返回顺序取首行？**

**A：** 接口可能只返回部分结果。按位置对应会把第二只股票的价格填进第一只的空位。

##### 6. 小结

给问答系统写测试时，把错误后缀和过期确认放到正常用例前面。最重要的断言是这些分支没有产生任何收益数字。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_test-080000_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第291行｜如何给每天生成的股票研究报告附上机器可读的数据清单？

标题：给每日股票研究报告配一份 JSON 清单，定位两次运行的差异

摘要：把非敏感查询参数、输入指纹、规则版本与输出指纹分开存，复算时先比输入，再比配置，最后检查报告渲染。

正文：

**一句话回答：** 把非敏感查询参数、输入指纹、规则版本与输出指纹分开存，复算时先比输入，再比配置，最后检查报告渲染。

##### 1. 一次筛选变化为何牵动整份报告

周一的研究表有两行，周二复算只剩一行。若归档时只留了报告 PDF 的摘要值，最多知道文件变了，页眉时间不同也会触发这个结果。把计算数据的指纹与文件指纹拆开，前者锁定实际参与计算的内容，后者负责检查交付物有没有被替换。

| 清单部分|记录项|复查动作 |
| --- | --- | --- |
| query|代码周期条数复权|确认取数请求 |
| input_sha|规范化行序列|检查数据修订 |
| rule|过滤门槛|解释样本变化 |
| revision|代码版本|恢复算法实现 |

##### 2. 在隔离环境验证处理逻辑

用两条构造的记录比较 80 和 100 两个门槛。预期只有 rule 和 output_sha 改变。再把第一条记录改为 95，检查 input_sha 如何变化。示例采用整数避免浮点表示差异，毫秒数只是演示顺序，成交量沿用同一输入单位。

```python
import hashlib
import json

def fingerprint(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True,
                      allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()

def run(rows, minimum):
    data = sorted(rows, key=lambda r: r["timestamp"])
    params = dict(symbol="600519.SH", period="1d", adjust="none", count=30)
    chosen = [r for r in data if r["volume"] >= minimum]
    return dict(schema=1, source="demo", sdk_method="klines.get",
                query=params, rule={"min_volume": minimum},
                revision="demo-v1", rows=len(data),
                input_sha=fingerprint(data), output_sha=fingerprint(chosen))

raw = [dict(timestamp=1000, volume=90), dict(timestamp=2000, volume=120)]
a, b = run(raw, 80), run(raw, 100)
print([key for key in a if a[key] != b[key]])
print(json.dumps(b, ensure_ascii=False, indent=2))
```

##### 3. 服务端取数与异常处理

获权服务端从环境读取密钥，取回不复权日线。真实清单应将 demo 改为实际来源、记录客户端版本和取数时刻，用实际发布提交号代替示例代号。转成字典列表前要统一缺失值和数值序列化，amount 为零时还要核对原始数据是否真的提供该字段。

```python
from quantdash import QuantDash

def bars(symbol="600519.SH"):
    qd = QuantDash()
    data = qd.klines.get(symbol, period="1d", count=30,
                         adjust="none", to_dataframe=True)
    if data.empty or data["timestamp"].duplicated().any():
        raise ValueError("check timestamps")
    fields = ["timestamp", "open", "high", "low", "close", "volume", "amount"]
    return data[fields].sort_values("timestamp").copy()
```

##### 4. 适用范围与排查顺序

摘要不代表数据本身，更不能用它恢复已被覆盖的历史版本。保留受权限约束的输入快照，先落临时文件再原子切换清单。过滤条件仅允许白名单字段，不能归档密钥、请求头和带凭证的调试地址。跨语言计算还应固定编码和小数表示。

##### 5. FAQ

**Q：1. 两次输入相同但 PDF 不同怎么办？**

**A：** 先比较计算结果的指纹。若相同，再查字体、时区、生成时间和模板版本，避免重复拉取行情。

**Q：2. 把当前时间放在输入指纹内好吗？**

**A：** 只有时间本身参加了筛选才纳入计算合同。普通执行时间单独记录，否则每次都会产生无意义的变化。

##### 6. 小结

一次复算应当能回答三件事：当时看到了哪些行，用了哪条规则，又交付了哪个文件。让三个答案都能从清单中的独立字段找到。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_test-080000_B_zhihu -->
#### 知乎

来源：Sheet2 第309行｜让 AI 帮我查“平安”，怎样防止选错股票？

标题：问 AI “平安涨了多少”，怎样看出它查的是哪家公司？

摘要：让回答先列出你给的候选和市场，再由你点名要看的那一个。只给出精确到两位小数的涨幅，仍然无法证明股票选对了。

正文：

**一句话回答：** 让回答先列出你给的候选和市场，再由你点名要看的那一个。只给出精确到两位小数的涨幅，仍然无法证明股票选对了。

##### 1. 一个简称藏着两个选择

假设你的清单里同时有平安银行和中国平安。今天关注的是银行，昨天刚讨论过保险。此时把昨天的对话当作默认代码，很可能得到一段听上去流畅、对象却错了的解释。一次有用的追问应同时展示公司名称、完整代码和证券类型，让你可以明确否定所有候选。

| 看到的文字|可能缺失的信息|下一句该问什么 |
| --- | --- | --- |
| 平安|公司全称|银行还是保险公司 |
| 000001|交易市场|完整代码带什么后缀 |
| 涨了多少|比较基准|相对昨收还是某天收盘 |

##### 2. 哪些信息能从接口中得到

让查询程序在可信环境读取个人密钥，先把两枚候选代码交给元数据函数，确认时再传回选中的那枚。返回的代码、地区和证券类型都能拿来交叉检查。假如报价列表里没有它，函数会在第二个返回值列出缺项，下一句应说明现在缺报价。

```python
from quantdash import QuantDash

def inspect_codes(codes, confirmed):
    qd = QuantDash()
    options = {}
    for code in dict.fromkeys(codes):
        item = qd.instruments.get(code)
        if item["symbol"] != code:
            raise ValueError("identity mismatch")
        options[code] = (item["name"], item["region"], item["type"], item["exchange"])
    if not confirmed:
        return options
    wanted = set(confirmed)
    if not wanted <= options.keys():
        raise ValueError("unknown selection")
    rows = qd.quotes.get(symbols=sorted(wanted))
    seen = {r["symbol"] for r in rows}
    if seen - wanted or len(seen) != len(rows):
        raise ValueError("unexpected response")
    return rows, sorted(wanted - seen)
```

##### 3. 把判断放进一个小实验

试着把第三次选择改成一个从未列出的代码。合理的行为是回到确认页，不能因为数字相似而自动纠正。这个小实验用的是合成候选，匹配只在字面上完成，没有接入证券目录。

```python
options = {
    "000001.SZ": ("平安银行", "CN", "stock", "SZ"),
    "601318.SH": ("中国平安", "CN", "stock", "SH"),
}
def decide(text, candidates, confirmed=None):
    matches = {s: v for s, v in candidates.items() if text and text in v[0]}
    if confirmed is None:
        return "ask", sorted(matches.items())
    if confirmed not in matches or matches[confirmed][1:3] != ("CN", "stock"):
        return "review", []
    return "snapshot", [confirmed]

print(decide("平安", options))
print(decide("平安", options, "000001.SZ"))
print(decide("平安", options, "000001.SH"))
```

##### 4. 适用范围与排查顺序

简称的字面命中不代表公司身份已经确定。同一家公司还可能在不同市场挂牌，币种与交易时间各不相同。若问题问的是今天相对昨收的变化，还得核实快照所属交易日、昨收有效性以及取数时间，才能谈百分比。

##### 5. FAQ

**Q：1. 清单只剩一只也必须追问吗？**

**A：** 如果你只说简称，清单可能漏了真正想查的对象。让系统复述候选并提供“都不是”的出口，代价很小。

**Q：2. 确认以后能直接拿最新价当收盘价吗？**

**A：** 盘中观测只反映那一刻。要回答某日收盘，应另行核对已经结束的交易日和日线口径。

##### 6. 小结

下次检查股票问答，先遮住涨幅，看剩余文字能否唯一指向你想问的证券。连对象都找不回来的答案，数字再精细也难以复核。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## C组

### 第1篇 · test-080000

<!-- article:2026-12-26_test-080000_C_csdn -->
#### CSDN

来源：Sheet2 第310行｜同一只股票因子没变，为什么盘前综合分数变了？

标题：盘前评分复核：用 CSV 找出横截面排名漂移的原因

摘要：把原始因子、对手集合、并列处理和权重分栏输出，同一标的即使两项原值不动，也可能仅因样本新增而改变综合分。

正文：

**一句话回答：** 把原始因子、对手集合、并列处理和权重分栏输出，同一标的即使两项原值不动，也可能仅因样本新增而改变综合分。

##### 1. 给分数增加一个可解释的分母

定义相对位置为胜出的对手数加半个平局数，再除以对手总数。这样三个标的时分母为二，加入一个就变成三。两个因子都按越大越高处理，增长项占六成，流动性占四成。这个定义便于逐项对账，换用包含自身的百分位函数时要同步修改预期。

| 变量|初始池|增加 D 后 |
| --- | --- | --- |
| A 的原值|5 和 8|5 和 8 |
| 增长项位置|1/2|1/3 |
| 流动性位置|1/2|2/3 |
| 综合得分|0.5|约 0.4667 |

##### 2. 用 Python 复现关键步骤

先把下面的 CSV 字符串换成手工能核对的四行。D 的增长强于 A，流动性却弱于 A。两项分数方向相反，权重不等使最终结果略降。如果把 D 改成 A 的完全复制品，平局计半就能保持两项位置不变。

```python
from io import StringIO
import csv
from statistics import mean

def evaluate(text, target):
    rows = list(csv.DictReader(StringIO(text)))
    if len(rows) < 2 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("invalid pool")
    row = next(r for r in rows if r["id"] == target)
    def position(field):
        other = [float(r[field]) for r in rows if r["id"] != target]
        x = float(row[field])
        return mean(1 if x > y else 0.5 if x == y else 0 for y in other)
    p, q = position("growth"), position("liquidity")
    return row, len(rows), p, q, 0.6 * p + 0.4 * q

base = "id,growth,liquidity\nA,5,8\nB,3,9\nC,7,4\n"
print(evaluate(base, "A"))
print(evaluate(base + "D,9,7\n", "A"))
```

##### 3. 接到获权数据源

若要把实验接入获权盘前任务，可先按快照成交额截取候选，保存每只代码的时间戳，再请求二十一根前复权日线。以首尾有效收盘价计算二十段变化时，须先确认交易日一致、首价为正且当日未完成的日线已剔除。量纲统一后再映射到 CSV 字段。

```python
from quantdash import QuantDash

def collect(limit):
    if limit <= 0:
        raise ValueError("positive limit needed")
    qd = QuantDash()
    rows = qd.quotes.get(universes="CN_Stock")
    ranked = sorted(rows, key=lambda x: (-x["amount"], x["symbol"]))
    chosen = [r["symbol"] for r in ranked[:limit]]
    if not chosen or len(set(chosen)) != len(chosen):
        raise ValueError("empty or duplicate universe")
    frames = qd.klines.batch(chosen, period="1d", count=21,
                             adjust="forward", to_dataframe=True)
    gaps = [s for s in chosen if s not in frames or len(frames[s]) != 21]
    return [(r["symbol"], r["timestamp"]) for r in ranked[:limit]], frames, gaps
```

##### 4. 适用范围与排查顺序

这里自写的权重不代表任何现成筛选工具的内部公式。未验证账户能读取整池或足量历史。缺行时同时输出截取前名单、缺失名单、用于评分的交集；不能把没有历史的标的记成负增长。默认仅考虑最近一年内获权样本。

##### 5. FAQ

**Q：1. 为什么分数不等于排名？**

**A：** 排名忽略差距，分数还受多个维度与权重共同作用。同一个综合分附近可能挤着很多标的。

**Q：2. 预筛也要存版本吗？**

**A：** 要。即使历史计算完全一致，改一次成交额门槛就可能换掉一批比较对象，导致整列分数移动。

##### 6. 小结

将成员表也当作输入保存。查分数变化时用旧成员跑新数据，再用新成员跑同一份数据，分别估计行情变化和换样本的影响。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_test-080000_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第292行｜HTTP 长连接对股票轮询是否有帮助？设计一组可重复的对照测试

标题：股票快照轮询要不要复用连接？用 Python 拆开建连、读取与关闭

摘要：在相同标的、频率和请求预算下比较连接建立次数及端到端耗时，同时记录连接被回收的情况，才能判断客户端复用带来了多少节省。

正文：

**一句话回答：** 在相同标的、频率和请求预算下比较连接建立次数及端到端耗时，同时记录连接被回收的情况，才能判断客户端复用带来了多少节省。

##### 1. 先约定一次请求从哪里开始计时

服务每隔十秒查一次行情，容器里却常出现短连接。只看客户端对象的数量容易误判：同一个对象也可能在代理超时后重新握手。把计时点放在建立连接前、完成 TLS 后和读完整个响应体后。关闭时间单独记录，避免把公共清理成本算进读取阶段。

| 观测值|包含内容|需要留意 |
| --- | --- | --- |
| setup|解析与 TCP 及 TLS|不能拆成纯握手时间 |
| read|发送起到完整读回|包含服务端排队 |
| new|连接建立事实|对象复用不等于连接复用 |
| close|主动释放耗时|远端关闭另记 |

##### 2. 在隔离环境验证处理逻辑

先用模拟数据检查汇总。第二组第一次同样支付建连成本，后两次为零，读取本身并没有明显缩短。把最后一行改成重新连接，可以观察短样本对单次故障有多敏感。下面所有数字均为构造，不能用来评价供应商。

```python
from statistics import median
# 模拟采样，单位为毫秒。第三列为是否真正发生新连接
records = {"fresh": [(75, 28, True), (81, 29, True), (74, 31, True)],
           "reuse": [(73, 30, True), (0, 33, False), (0, 29, False)]}
for name, values in records.items():
    total = [setup + read for setup, read, new in values]
    print(name, sum(new for _, _, new in values),
          median(total), median(t[1] for t in values))
```

##### 3. 服务端取数与异常处理

这个获权后端实验直接请求 GET /v1/quotes，symbols 只给一个完整代码。用同一密钥、同一台机器、相同次数分别调用 trial(False) 和 trial(True)，耗尽预算前停止。标准库客户端便于看到连接生命周期，未套用 SDK 的分批和重试。先确认账户允许测试频率，勿打印请求头。

```python
import http.client as http
import os
import time

def trial(reuse, interval=10):
    client = http.HTTPSConnection("api.quantdash.net", timeout=5)
    key = os.environ["QUANTDASH_API_KEY"]
    clock = time.perf_counter
    try:
        for n in range(3):
            if n:
                time.sleep(interval)
            if not reuse:
                client.close()
                client = http.HTTPSConnection("api.quantdash.net", timeout=5)
            start = clock()
            new = client.sock is None
            if new:
                client.connect()
            ready = clock()
            client.request("GET", "/v1/quotes?symbols=600519.SH",
                           headers={"X-API-Key": key})
            response = client.getresponse()
            response.read()
            done = clock()
            if not reuse:
                client.close()
            print(new, response.status, response.will_close,
                  ready-start, done-ready, clock()-done)  # 秒
            if response.status != 200:
                break
    finally:
        client.close()
```

##### 4. 适用范围与排查顺序

这个对照仅适用于直连或路径一致的环境。两组交替安排并留足冷却间隔，不并发压测。响应指示关闭时下一轮需重新建连，读超时或状态异常直接结束并另记失败，不能悄悄重试凑满成功样本。状态码通过后仍应在业务层验证返回代码与时间戳。

##### 5. FAQ

**Q：1. 零建连时间说明完全没有网络成本吗？**

**A：** 只是沿用已有连接。发送、排队和传输仍然存在，连接空闲过久也可能在下一次读写时报错。

**Q：2. 怎样避免看起来更快却拿到旧数据？**

**A：** 另存源时间与本地收包时间，比较新鲜度分布。读取少量过时缓存不能作为同等结果的性能优势。

##### 6. 小结

先看实际新建连接的次数，再看同等有效响应的延迟分布。若两组都频繁重新握手，排查空闲回收设置通常比增加连接池容量更有价值。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_test-080000_C_zhihu -->
#### 知乎

来源：Sheet2 第310行｜同一只股票因子没变，为什么盘前综合分数变了？

标题：股票本身没变，为什么在盘前榜单上反而掉分？

摘要：一个相对分数同时描述自己和同场比较的人。只要进入榜单的成员变了，即使股票的两个指标都没动，分数也可以下降。

正文：

**一句话回答：** 一个相对分数同时描述自己和同场比较的人。只要进入榜单的成员变了，即使股票的两个指标都没动，分数也可以下降。

##### 1. 算一遍新成员对老成员的影响

假设 A 在增长上胜过 B、输给 C，在流动性上恰好相反。两个维度都赢了一半。再加入增长更高但流动性稍弱的 D，A 现在的成绩是一胜两负和两胜一负。因为第一个维度更受重视，两个方向没有抵消。你不需要假设行情突然发生了变化，就能解释这个小幅下降。

| 比较对象|A 的增长项|A 的流动性项 |
| --- | --- | --- |
| B|胜|负 |
| C|负|胜 |
| 新增的 D|负|胜 |

##### 2. 哪些信息能从接口中得到

带着这个疑问去看数据来源，值得保留的是参加比较的代码及快照时刻。示例在有相应权限时按成交额收窄范围，再查二十一根前复权日线。它只准备报价与历史，增长和流动性怎样定义、停牌要不要参加，仍要由研究者明说。离线例子与接口可分开阅读。

```python
from quantdash import QuantDash

def collect(limit):
    if limit <= 0:
        raise ValueError("positive limit needed")
    qd = QuantDash()
    rows = qd.quotes.get(universes="CN_Stock")
    ranked = sorted(rows, key=lambda x: (-x["amount"], x["symbol"]))
    chosen = [r["symbol"] for r in ranked[:limit]]
    if not chosen or len(set(chosen)) != len(chosen):
        raise ValueError("empty or duplicate universe")
    frames = qd.klines.batch(chosen, period="1d", count=21,
                             adjust="forward", to_dataframe=True)
    gaps = [s for s in chosen if s not in frames or len(frames[s]) != 21]
    return [(r["symbol"], r["timestamp"]) for r in ranked[:limit]], frames, gaps
```

##### 3. 把判断放进一个小实验

下面是一个可以替换名单的离线算例。运行时先看每次打印的原始行，再看人数、两项胜率和最后的加权值。把 0.6 与 0.4 互换，会发现同一个新成员还能让 A 加分。并列的同行各算半胜，自己排除在外。

```python
from io import StringIO
import csv
from statistics import mean

def evaluate(text, target):
    rows = list(csv.DictReader(StringIO(text)))
    if len(rows) < 2 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("invalid pool")
    row = next(r for r in rows if r["id"] == target)
    def position(field):
        other = [float(r[field]) for r in rows if r["id"] != target]
        x = float(row[field])
        return mean(1 if x > y else 0.5 if x == y else 0 for y in other)
    p, q = position("growth"), position("liquidity")
    return row, len(rows), p, q, 0.6 * p + 0.4 * q

base = "id,growth,liquidity\nA,5,8\nB,3,9\nC,7,4\n"
print(evaluate(base, "A"))
print(evaluate(base + "D,9,7\n", "A"))
```

##### 4. 适用范围与排查顺序

综合分不代表预期回报。特别要留意样本是不是在盘前临时减少了：有时是新成员进入，有时是旧成员历史不足被排除。把没有足够记录的股票单列出来，复核相同交易日、相同价格口径和相同名单后再比较。

##### 5. FAQ

**Q：1. 能不能每天固定一批股票？**

**A：** 可以做固定名单的对照组，同时保留真实动态榜单。前者适合解释变化，后者回答当天有哪些标的符合条件。

**Q：2. 新成员明明没有排第一，为何也有影响？**

**A：** 只要它在某一项比 A 强或弱，胜场和总场次就可能一起变，影响与它的最终名次无必然关系。

##### 6. 小结

遇到掉分先找三张小表：自己的原值、当日比较名单、每个维度的相对位置。只有第一张表发生变化，才需要沿着因子原始数据继续查。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## D组

### 第1篇 · test-080000

<!-- article:2026-12-26_test-080000_D_csdn -->
#### CSDN

来源：Sheet2 第311行｜买分钟数据前，如何证明你要的是历史分钟线还是今天的分时？

标题：历史五分钟线和当日分时怎么验收？用两个交易日上午做对照

摘要：把上个交易日上午的回放与今天上午的跟踪拆成两个用例，分别核对查询入口、时间戳归属和缺口，不能凭返回四十八行判定历史可用。

正文：

**一句话回答：** 把上个交易日上午的回放与今天上午的跟踪拆成两个用例，分别核对查询入口、时间戳归属和缺口，不能凭返回四十八行判定历史可用。

##### 1. 先把与需求不符的结果列出来

数据表里恰好四十八行，最后一行属于今天下午。如果要复现上一交易日开盘后的走势，这张表可能一行也用不上。先按市场交易日历找两个相邻交易日，再指定同一代码、五分钟周期和上午交易段。节假日前后不要直接用自然日减一。

| 用例|候选调用|不通过的条件 |
| --- | --- | --- |
| 上个交易日上午|get 配合明确时间范围|结果只覆盖今天 |
| 当日上午|intraday|源日期不符 |
| 时点对比|统一复权和标签|起点与终点混用 |

##### 2. 用 Python 复现关键步骤

下面只测试日期分组，合成时间戳一前一后，两个日期各应得到一个标签。窗口两端先都保留，方便辨认 09:30 是起始标签还是集合竞价标记。正式验收再按供应方规则构造应有标签，做缺项和额外项的集合差。

```python
from datetime import datetime
from zoneinfo import ZoneInfo

def morning(times, day):
    local = [datetime.fromtimestamp(t / 1000, ZoneInfo("Asia/Shanghai"))
             for t in times]
    labels = [t.strftime("%H:%M:%S") for t in local
              if t.date().isoformat() == day and 930 <= t.hour*100+t.minute <= 1130]
    if len(set(labels)) != len(labels):
        raise ValueError("duplicate")
    return sorted(labels)

def ms(text):
    return int(datetime.fromisoformat(text + "+08:00").timestamp()*1000)

sample = [ms("2026-12-23T09:35"), ms("2026-12-24T09:40")]
for date in ("2026-12-23", "2026-12-24"):
    print(date, morning(sample, date))
```

##### 3. 接到获权数据源

获权后端可用 SDK 0.1.0 的两个入口各取一次样本。get 的 count 是最近条数，若不涵盖目标日，改用以毫秒表示的 start_time、end_time 限定范围，避免与 count 混用。intraday 面向当日，未提供任意历史日选择器。空表先记录，非空才读取 timestamp 列。

```python
from quantdash import QuantDash

def windows(symbol="600519.SH"):
    kd = QuantDash().klines
    recent = kd.get(symbol, period="5m", count=48, adjust="none", to_dataframe=True)
    today = kd.intraday(symbol, period="5m", to_dataframe=True)
    return recent, today
```

##### 4. 适用范围与排查顺序

下列判断仅适用于示例 A 股时段。当前账户的历史分钟权限、最早日期和实际更新延迟未验证。只在获权且最近一年内核查；午休、停牌和未完成的最后一根分别标注。当日分时价格口径没有核清前不要直接与不复权历史做价差。

##### 5. FAQ

**Q：1. 当日接口今天返回空，能判断没权限吗？**

**A：** 不能。先确认开市时间和市场状态，再核对响应错误及账户范围；成功空结果与明确拒绝要分开记录。

**Q：2. 五分钟间隔一致就能拼接吗？**

**A：** 先查边界标签、时区、是否含集合竞价和成交量单位。两套序列可以相差整根时间而看上去同样整齐。

##### 6. 小结

验收表至少保存请求种类、目标交易日、首尾标签和缺失列表。这样才能说清支持的是当日观察、历史回放，还是其中一部分。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_test-080000_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第293行｜怎样让一批行情迟到的分区不拖住所有研究任务？

标题：日线分区迟到时如何放行研究任务：按依赖清单判断就绪

摘要：按交易日、数据版本和代码维护分区清单，让下游只检查自己的依赖，并把文件缺失、未提交和零行结果分别记录。

正文：

**一句话回答：** 按交易日、数据版本和代码维护分区清单，让下游只检查自己的依赖，并把文件缺失、未提交和零行结果分别记录。

##### 1. 从整批等待改成按任务验收

三只标的中，一只正常落盘，一只成功返回空表，另一只还没收到结果。如果只看批处理进程是否退出，单股图表会一直等，而依赖两只股票的价差分析反倒可能读到半张表。调度器需要读取生产者最后发布的清单，不能直接数目录里的文件。

| 检查项|有效条件|失败时处理 |
| --- | --- | --- |
| 分区身份|日期和版本均一致|隔离上一轮文件 |
| 完成标记|提交成功|继续等待 |
| 有效行数|满足下游窗口|核对停牌与缺口 |
| 依赖关系|必需代码齐备|只阻塞有关任务 |

##### 2. 在隔离环境验证处理逻辑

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

##### 3. 服务端取数与异常处理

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

##### 4. 适用范围与排查顺序

文件存在不代表写入完成。先在不可变版本目录写数据、校验摘要，再原子发布清单。跨存储系统要用可验证的版本指针。迟到分区到达后只唤醒阻塞的消费者，已完成任务按任务名和清单版本做幂等保护，避免覆盖早期报告。

##### 5. FAQ

**Q：1. 停牌日允许空表算成功吗？**

**A：** 只有任务显式允许且有停牌依据时才标为可接受缺口。要求计算完整交易窗口的作业仍要按自己的条件决定。

**Q：2. 历史够三十行但最后一天太早呢？**

**A：** 记录最新有效日期和期望日期的差。条数是窗口条件，末端日期是新鲜度条件，两者都要验证。

##### 6. 小结

让阻塞原因直接指向代码和具体分区。运维看到 missing 去查生产进度，看到 empty 去查数据含义，而正常图表无需陪同等待。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---
