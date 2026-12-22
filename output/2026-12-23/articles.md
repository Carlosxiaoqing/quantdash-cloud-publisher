# QuantDash 2026-12-23 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-23_1300_A_csdn -->
#### CSDN

来源：Sheet2 第263行｜抓到同一标的两个快照时间戳相同却报不同价，哪条可以自动覆盖？

标题：行情快照同一时间戳出现不同价格：保留版本，不自动覆盖

摘要：用事件键、内容和本地观测序区分重复、修订冲突及迟来数据。

正文：

**一句话回答：** 相同symbol和毫秒timestamp只能建立关联；内容不同就保留冲突版本，不能仅凭后到顺序自动覆盖历史。

##### 1. 同一个键不等于同一个观察

轮询快照时，两次响应可能携带相同的事件时间，却有不同的价格或其他字段。如果存储使用主键冲突就更新，第一次看到的内容会消失，后续研究无法解释当时使用了哪个版本。简单改成保留第一次也不充分，因为第二版可能包含需要核查的变化。

先拆开三个概念：行情事件时间、本地接收次序、响应内容。事件键用于关联，接收次序描述程序何时看到，内容身份用于判定是否重复。三者共同保留，才能讨论后续版本政策；不能把本地现在的时刻写回timestamp来假装是一条新行情。

##### 2. 按实际字段读取，别先丢掉毫秒

配置quantdash及环境变量QUANTDASH_API_KEY后，可用下面的调用框架。Quotes.get默认返回列表，timestamp以毫秒表示，symbol是完整市场代码。这里只展示字段读取，没有执行行情请求或形成任何实测结果。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["600000.SH"])
for row in rows:
    print({k: row.get(k) for k in ["symbol", "timestamp", "last_price", "volume"]})
```

若轮询间隔为一秒，事件键仍应保留接口给出的毫秒值。先除以1000再转整数，会把本来不同的事件并到同一秒，制造人工冲突。价格比较还要明确字段集合与数值表示；完整响应变化和只看last_price变化，回答的是不同问题。

##### 3. 状态机把重复和迟到分开

|状态|判定|处理|
|---|---|---|
|new|首次看到事件键的内容|存入版本集合|
|duplicate|事件键与规范内容都相同|不新增内容版本，保留观察记录|
|conflict|事件键相同但内容不同|保留两版，等待政策|
|late=True|事件时间早于当前高水位|不让当前指针倒退|

迟到是独立标记，一条旧记录也可能重复或冲突。高水位只反映已见过的最大事件时间，不证明数据完整或最新。若时间戳异常跳到未来，还需单独校验；本文示例以外层已核实字段和时间单位为前提。

##### 4. 完整的版本保留代码

```python
import json
from copy import deepcopy

class Observations:
    def __init__(self):
        self.events, self.high_water, self.audit = {}, {}, []

    def add(self, payload, received_at):
        row = deepcopy(payload)
        key = (row["symbol"], row["timestamp"])
        content = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
        versions = self.events.setdefault(key, {})
        late = key[1] < self.high_water.get(key[0], key[1])
        state = "duplicate" if content in versions else "conflict" if versions else "new"
        versions.setdefault(content, row)
        self.high_water[key[0]] = max(key[1], self.high_water.get(key[0], key[1]))
        item = dict(sequence=len(self.audit)+1, received_at=received_at,
                    symbol=key[0], event_timestamp=key[1], state=state, late=late)
        self.audit.append(item)
        return item

# 合成输入，毫秒事件键与本地观测序是两种时间证据。
store = Observations()
a = {"symbol":"600000.SH", "timestamp":2000, "last_price":10}
x = store.add(a, "local-1")
y = store.add(dict(a), "local-2")
z = store.add({**a, "last_price":10.1}, "local-3")
w = store.add({**a, "timestamp":1000}, "local-4")
assert [x["state"], y["state"], z["state"]] == ["new", "duplicate", "conflict"]
assert w["late"] and len(store.events[("600000.SH",2000)]) == 2
assert store.high_water["600000.SH"] == 2000
print(store.audit)
```

这里用规范JSON内容直接判等，避免只比较价格遗漏其他字段。实际大规模存储可以用内容摘要辅助索引，但仍要保存输入与版本关系，不能把摘要当成上游真实性证明。示例只在内存中运行逻辑，未做磁盘持久化或并发事务；真实数据库需把版本写入和观察日志放在受控事务内。

##### 5. 需要自动选用时，再定义独立政策

可用于当前展示的版本不等于可以改写历史研究输入。若合同允许采用最新观察，应保存选择依据和版本号；若没有确认修订规则，冲突数据不进入依赖确定价格的计算。老记录到达时追加观察，不把最新事件指针改回过去。

本地检测不支持判断冲突来自交易所、服务修订、缓存还是程序变换，更不能据此评价某个接口线上质量。重启恢复时同时恢复版本集合和高水位，按授权保存必要字段，不保留密钥或凭证。

##### 6. FAQ

**Q：1. 同时间后到的一条一定更可靠吗？**

**A：** 没有这种保证。后到只是本地观察顺序，是否具有替代效力需要明确的修订合同。

**Q：2. 同价格就能去重吗？**

**A：** 要看定义。若成交量等字段变化，完整快照仍不同；应固定比较字段及规范化版本。

**Q：3. 迟到数据应该删掉吗？**

**A：** 可以不用于当前展示，但保留其观察与版本关系有助复查，不能靠删除掩盖顺序问题。

##### 7. 小结

把事件关联、内容版本和接收次序分别保存，重复不膨胀，冲突不消失，迟到也不会倒退当前指针。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-23_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第250行｜ADR 与港股本地股不能直接比一股价格：用可查的换算比例先做敞口核对

标题：ADR与港股每股价格比较：先核份额比例、币种和资料时点

摘要：把ADR价格换成每股本地股的同币种观察量，缺比例或汇率时不计算。

正文：

**一句话回答：** 先核实一份ADR代表多少本地股，再按有方向和日期的汇率转换；两个市场的一股价格不能直接相除。

##### 1. 同一经济主体不意味着一份对一股

ADR是一种证券表示，一份所对应的本地股数需要独立资料确认。若1份对应多股，直接拿美元报价与港币报价比较，会同时混入份额和币种差异。价格看起来便宜或昂贵，可能只是计量单位不同。

本文只建立经济敞口的观察口径，不讨论两地可否转换、交收安排或执行交易。双市场清单、比例、生效日期和外汇资料都属于外部输入，不能从股票代码名称相似推断，更不能用同名公司当前资料补过去。

##### 2. 数据读取与证券关系证明分开

QuantDash日线可作为已授权证券的历史价格候选。先在外部确认两份证券的对应关系，再将两个完整代码送入查询；不由接口响应自动建立双上市映射。下面函数展示参数路径，安装quantdash并配置环境密钥后才具备调用条件。

```python
import os
from quantdash import QuantDash

def fetch_pair(verified_pair, start_ms, end_ms):
    if not verified_pair.get("identity_verified"):
        raise ValueError("external_pair_identity_required")
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    return {role: qd.klines.get(verified_pair[role], period="1d",
            start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True)
            for role in ["adr_symbol", "local_symbol"]}
# verified_pair须来自独立核实资料；本文不提供真实双上市对应关系。
```

period、起止毫秒与adjust="none"显式设置，分别核对真实返回日期。纽约与香港的同一日期字符串也不等于同一观察瞬间，报告应保留各自市场日期和数据时间，不能把时差造成的价格变化解释成份额价差。

##### 3. 公式先写单位再写数字

|量|单位|角色|
|---|---|---|
|ADR价格P|USD/ADR|海外报价|
|换算率F|HKD/USD|资金币种转换|
|份额比例N|本地股/ADR|证券单位转换|
|P×F÷N|HKD/本地股|可与本地股价比较的观察量|

汇率方向反过来就要使用相反运算，不能仅把变量命名为rate。比例若有变更，按实际有效日期选择；还应保存何时获知该资料，防止历史研究读取未来才知道的安排。资料日期没有覆盖价格观察时点时，本地门禁应拒绝自动计算。

##### 4. 完整的合成换算例子

```python
from decimal import Decimal

def equivalent(adr_price, local_price, contract):
    if contract is None or any(contract.get(k) is None for k in
       ["local_shares_per_adr", "hkd_per_usd", "evidence_date"]):
        return {"status":"unknown", "hkd_per_local_share":None}
    if contract.get("adr_currency") != "USD" or contract.get("local_currency") != "HKD":
        raise ValueError("currency_contract_mismatch")
    p, q, n, fx = [Decimal(str(v)) for v in
        [adr_price, local_price, contract["local_shares_per_adr"], contract["hkd_per_usd"]]]
    if any(not x.is_finite() or x <= 0 for x in [p,q,n,fx]):
        raise ValueError("nonpositive_or_invalid_input")
    converted = p*fx/n
    return {"status":"illustrative_comparison", "hkd_per_local_share":str(converted),
            "local_hkd_per_share":str(q), "relative_difference":str(converted/q-1),
            "ratio_unit":"local_shares/ADR", "fx_unit":"HKD/USD",
            "evidence_date":contract["evidence_date"]}

# 虚构的1份ADR对应8股、汇率8HKD/USD；不是任何真实证券的安排。
c = dict(local_shares_per_adr=8, hkd_per_usd=8, evidence_date="example-only",
         adr_currency="USD", local_currency="HKD")
r = equivalent(200, 100, c)
assert r["hkd_per_local_share"] == "200"
assert equivalent(200,100,{**c,"local_shares_per_adr":None})["status"] == "unknown"
print(r)
```

代码示范1:8如何进入分母，并用缺比例输入验证未知状态。evidence_date保留资料身份，但函数并没有替你核实资料真假或有效范围；调用前应验证两份报价时点和外部合同适用性。结果relative_difference是观察差异，不是可获得的交易收益。

##### 5. 输出差异之前列出未覆盖条件

这里不支持从QuantDash股票端点取得ADR比例、外汇或可转换安排的结论，示例也没有执行真实查询。所读客户端没有为这篇分析提供完整双上市身份、外汇或转换权利证明。存储时将价格、比例资料、汇率资料和计算版本分别关联，未知字段保持为空。

即使比例和币种确认，交易时段、税费、托管费用、流动性、限制和信息时点仍可能不同。不能把两条日线计算出的差值称为套利机会，也不能把价格敞口比较当成买卖建议。

##### 6. FAQ

**Q：1. 名字相同就能建立ADR对应吗？**

**A：** 不能。需要证券层面的独立身份、份额比例及有效日期证据，简称不是稳定关系键。

**Q：2. 为什么要用不复权价？**

**A：** 它便于说明当前证券单位的价格观察，但仍需与比例和时点一致；不同复权表示不能直接混入同一个换算。

**Q：3. 没有比例时能假设1:1吗？**

**A：** 不能。缺比例就输出未知，避免把单位假设伪装成计算结果。

##### 7. 小结

价格比较先通过证券单位和币种两道门。关系、比例、汇率和观察时点都有证据后，才计算有限范围内的敞口差异。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-23_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第263行｜抓到同一标的两个快照时间戳相同却报不同价，哪条可以自动覆盖？

标题：两次快照时间一样、价格不一样，应该相信哪一次？

摘要：先保留两个版本及观察顺序，再决定展示或研究采用哪份输入。

正文：

**一句话回答：** 先不要选“后到的那条”；相同时间下的不同内容需要保留证据，接收顺序不是价格正确性的证明。

##### 1. 直接覆盖会让问题再也无法解释

假设第一次看到10，过一会儿看到10.1，但两条行情时间完全相同。若系统自动覆盖，昨天的报告可能使用10，今天重跑却得到10.1，数据文件上又找不到前一个版本。程序没有报错，研究依据却发生了变化。

我会先问两件事：时间有没有被本地截断，内容有没有经过不同变换？排除这些本地因素以后，也只能说观察到冲突，不能立即给上游原因下结论。保留两个版本的成本，通常比事后猜测变化来源小得多。

##### 2. 接口时间和电脑收到的时间不能互换

QuantDash快照提供symbol与毫秒timestamp等字段。下面的代码保留完整代码和接口时间，密钥从环境读取，不在示例中写具体值。它只是一条调用路径，当前没有联网执行。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["600000.SH"])
for row in rows:
    print({k: row.get(k) for k in ["symbol", "timestamp", "last_price", "volume"]})
```

一秒取一次数据不意味着可以把事件时间也降成秒。两条毫秒不同的记录可能被截成同一个整数，造成“同时间不同价”的假象。本地接收时刻另存，表示观察发生在何时，不能拿来替换行情字段，更不能叫作交易所时间。

##### 3. 比“覆盖还是丢弃”更有用的分类

|问题|记录方式|
|---|---|
|是不是同一事件位置|完整symbol加毫秒timestamp|
|是不是同一内容|固定字段与规范表示后判等|
|是不是比已见事件更旧|单独标记late|
|程序先后看到了什么|递增观测序和本地接收记录|

相同事件的相同内容可以不重复存一份大对象，但观察日志仍有价值。内容不同就形成版本集合。这样“晚到的旧记录”和“同键的新内容”不必被迫塞进同一个状态，也不会让前者把当前展示倒退。

##### 4. 一个不会悄悄抹掉版本的例子

```python
import json
from copy import deepcopy

class Observations:
    def __init__(self):
        self.events, self.high_water, self.audit = {}, {}, []

    def add(self, payload, received_at):
        row = deepcopy(payload)
        key = (row["symbol"], row["timestamp"])
        content = json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False)
        versions = self.events.setdefault(key, {})
        late = key[1] < self.high_water.get(key[0], key[1])
        state = "duplicate" if content in versions else "conflict" if versions else "new"
        versions.setdefault(content, row)
        self.high_water[key[0]] = max(key[1], self.high_water.get(key[0], key[1]))
        item = dict(sequence=len(self.audit)+1, received_at=received_at,
                    symbol=key[0], event_timestamp=key[1], state=state, late=late)
        self.audit.append(item)
        return item

# 合成输入，毫秒事件键与本地观测序是两种时间证据。
store = Observations()
a = {"symbol":"600000.SH", "timestamp":2000, "last_price":10}
x = store.add(a, "local-1")
y = store.add(dict(a), "local-2")
z = store.add({**a, "last_price":10.1}, "local-3")
w = store.add({**a, "timestamp":1000}, "local-4")
assert [x["state"], y["state"], z["state"]] == ["new", "duplicate", "conflict"]
assert w["late"] and len(store.events[("600000.SH",2000)]) == 2
assert store.high_water["600000.SH"] == 2000
print(store.audit)
```

四次合成观察依次覆盖首次、重复、冲突和迟到。相同键下保留两份内容，高水位仍是2000。代码中的local-1等仅是本地观测标签，不是实际接收时间；实际落地应采用可信时钟，并让观察序在恢复后继续。这里没有进行行情或数据库实测。

##### 5. 保存了冲突，不等于已经解决冲突

展示层可以有自己的选用政策，研究快照也可以冻结某个版本；两者都应指向明确内容。若需要“最新观察优先”，把它写成可追溯规则，而不是通过数据库默认覆盖完成。版本无法解释时，相关指标可以暂停计算。

这套方法不支持推断哪一家数据源有故障，也不保证快照时效。内容一致仅说明本地表示一致，不能证明行情没有变化。并发写入、异常未来时间、版本清理与存储许可还需要单独设计，不能把这个内存示例称为完整生产存储。

##### 6. FAQ

**Q：1. 我只关心屏幕上的最新价，还要存旧版吗？**

**A：** 可以只展示一个版本，但应保留选择依据和必要冲突记录，否则屏幕变化无法复查。

**Q：2. 收到更旧时间的记录代表异常吗？**

**A：** 只说明相对本地已见高水位较旧。原因可能多样，应记录迟到而非直接判断接口故障。

**Q：3. 摘要相同能不能证明真实？**

**A：** 内容摘要用于本地关联和变化检查，不能证明数据来源、覆盖或真实性。

##### 7. 小结

先让证据完整，再决定采用哪版。事件时间不替接收时间作证，后到也不替正确性作证。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-23_1500_A_csdn -->
#### CSDN

来源：Sheet2 第267行｜在分钟查询里用 count=100，为什么有时只能看见最后一段行情？

标题：分钟查询count=100不是全日：实际首尾、数量和空窗口一起验收

摘要：用范围检查区分达到请求数量、未达到数量和完全空窗，不以打印行数判全天完整。

正文：

**一句话回答：** 先定义所需时间窗，再核对返回的首尾和数量；count=100只限定请求候选，不能证明包含该日全部分钟。

##### 1. 输出看起来很长，也可能只是尾段

控制台打印一百行，滚动几屏以后很容易让人觉得“一天都在这里”。但某个合成窗口可能原有120个分钟位置，查询只留下后100个，前面的观察已经不在结果中。若后续统计仍标“全日”，缺口会被隐藏。

先把业务需要的起止时间写出来，再把实际返回范围放在旁边。记录数用于解释请求是否可能触顶，首尾用于展示覆盖位置；两者都不是官方会话或完整性证据，不能互相替代。

##### 2. 明确数量，不猜默认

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

##### 3. 三种输出状态的有限含义

|状态|事实|后续检查|
|---|---|---|
|possible_truncation|返回数达到请求数量|查范围是否被截，不能立即说已截断|
|not_limit_saturated|非空且少于请求数量|看实际时间、权限和缺口|
|empty_window|指定窗口内没有行|核对意图及响应，不填零|

达到100也可能正好只有100条，因此“可能截断”只是告警。少于100也可能是部分范围而非完整日，空窗更不等于证券当天无交易。需要会话与日历时，应引用独立核实资料，不把理论分钟格当市场事实。

##### 4. 完整的窗口检查示例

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

##### 5. 不要通过补行制造完整

若发现可能截断，可以按授权和接口合同重新规划查询范围，但应保留每次请求、数量与实际返回。本文不讨论上限分片或自动重试方案，也不承诺扩大count就一定覆盖整天。请求失败需要真实错误，不能被转成一个空列表。

研究报表应显示查询周期、复权、时间窗、实际首尾、有效条数和完整性未确认状态。午休、停牌、权限和数据缺失需要独立排查，不能凭缺一根自动归因。这里不支持由分钟结果推导全时段记录保证或收益结论。

##### 6. FAQ

**Q：1. 刚好100条是不是一定被截断？**

**A：** 不一定，只能提示请求数量可能成为边界，还要核对所需范围与实际响应。

**Q：2. 不到100条就算查全了吗？**

**A：** 不能。少数可能来自窄范围、权限、缺失或其他因素，数量不足不是完整证明。

**Q：3. intraday不写count是不是100？**

**A：** 所核对版本不会在客户端自动注入100；应按该方法的当日可用范围说明和实际响应核查。

##### 7. 小结

把请求范围和实际覆盖并排，让数量告警保持其有限含义。程序有一百行输出，不等于研究已经拥有完整的一天。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-23_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第254行｜在美股数据 API 看估值时，为什么不能拿当前市值配三年前的历史收盘？

标题：历史美股价格配当前股本会算错：时点市值需要当时份数

摘要：日线只承担历史价格输入，股本以外部有效区间和获知时间匹配，缺证时市值留空。

正文：

**一句话回答：** 历史市值必须用同一证券、同一价格口径下的当时股本；当前元数据不能直接复制到三年前。

##### 1. 数据摆在一起不代表时间相容

历史日K旁边显示一份当前基础信息，界面布局很容易让程序员顺手合并。若当前股本已变化，拿它乘三年前价格，得到的只是一个混合时点数字。即便代码类型正确、结果有小数，也没有形成历史市值。

至少要分开历史价格、当前展示信息、历史时点份数三层。当前信息可以帮助辨认用户正在查看什么，但不自动参与历史计算。股本资料需要证券身份、有效区间和获知时间，不能由价格跳变倒推。

##### 2. 接口提供价格，不代替时点资料

下面使用QuantDash日线get取显式不复权价格，真实执行前需配置密钥与相应历史权限。请求参数可表达范围，不保证整个区间或所有历史证券均有数据。

```python
import os
from quantdash import QuantDash

def read_price(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    return qd.klines.get(symbol, period="1d", start_time=start_ms,
        end_time=end_ms, adjust="none", count=1000, to_dataframe=True)
# 历史股本不在这里填入；由独立时点资料按证券身份和有效区间核实。
```

所读Instrument扩展可能含当前total_shares等字段，但没有为这项分析提供完整历史股本时间线。字段存在也不证明每次响应返回，更不能因字段名像股本就按历史日期前向填充。本文只把历史价格接入，股份资料从独立已核实输入取得。

##### 3. 生效时间和获知时间同时检查

|证据|需要匹配|
|---|---|
|价格|证券、市场日期、币种、复权|
|份数|对应证券与有效起止|
|known_at|研究时点是否已经可知|
|资料身份|来源、版本和核查记录|
|输出|金额币种及未知状态|

一份资料可能描述早期有效状态，却在更晚才被研究者取得。做事后整理和模拟当时可知是两种用途，后者应限制known_at。日期精度不足时不要装成毫秒精度；需日内判断则增加明确时区和时刻合同。

##### 4. 完整的两期合成例子

```python
from decimal import Decimal

def historical_cap(price, shares_records, knowledge_cutoff):
    day = price["day"]
    matches = [r for r in shares_records if r["symbol"] == price["symbol"]
       and r["effective_from"] <= day < r["effective_to"]
       and r["known_at"] <= knowledge_cutoff]
    if not matches:
        return {"day":day, "status":"historical_shares_unknown", "market_cap":None}
    if len(matches) != 1:
        raise ValueError("overlapping_share_records")
    r = matches[0]
    if r["currency"] != price["currency"]:
        raise ValueError("currency_mismatch")
    p, n = Decimal(str(price["close"])), Decimal(str(r["shares"]))
    if not p.is_finite() or not n.is_finite() or p <= 0 or n <= 0:
        raise ValueError("invalid_price_or_shares")
    return {"day":day, "status":"external_contract_matched", "market_cap":str(p*n),
            "currency":price["currency"], "share_evidence":r["evidence_id"]}

# 虚构证券的两期份数；不是实际拆股、股本或市值。
old = dict(symbol="TEST.US",day="2023-12-18",close=100,currency="USD")
new = dict(symbol="TEST.US",day="2026-12-18",close=50,currency="USD")
current = dict(symbol="TEST.US",shares=200,effective_from="2026-12-18",
               effective_to="2027-01-01",known_at="2026-12-18",currency="USD",evidence_id="example-new")
past = dict(symbol="TEST.US",shares=100,effective_from="2023-01-01",
            effective_to="2024-01-01",known_at="2023-12-18",currency="USD",evidence_id="example-old")
assert historical_cap(old,[current],"2023-12-18")["market_cap"] is None
assert historical_cap(old,[past,current],"2023-12-18")["market_cap"] == "10000"
assert historical_cap(new,[past,current],"2026-12-18")["market_cap"] == "10000"
print(historical_cap(old,[current],"2023-12-18"))
```

两期价格与股数全为虚构材料，展示“份数变了但市值可以相同”的计算结构，不代表实际公司行为。只有当前份数时，早期市值为空；补入合适的历史资料才可计算。候选区间重叠直接失败，防止随意选一条。调用方还需核实币种、份数定义和证券沿革，函数不能验证外部资料真伪。

##### 5. 不把估值空白修补成确定结论

缺早期份数时，保留历史价格和“历史份数未知”状态。不能将今天股本倒灌，也不能用当前市值除历史价格来制造“当时股本”。不同复权价格与股数混用会改变经济含义，必须一致选择。

本文不支持完整历史估值、退市覆盖或股本服务的承诺，更不是证券估值建议。市值只是价格与对应份数的观察乘积，不能替代价值判断。保留证据区间和缺项，能让后续补资料形成明确修订，而不是让错误数字一直流入分析。

##### 6. FAQ

**Q：1. 有total_shares字段为什么还不能算过去？**

**A：** 字段的当前值不是历史时间线，需要当时有效且符合研究知识截止的独立记录。

**Q：2. 复权价格能消除股本变化吗？**

**A：** 不能直接当作历史市值解决方案，调整价格与份数定义必须一起核实。

**Q：3. 缺历史资料时报告怎样写？**

**A：** 价格照常展示，历史市值留空并列出缺少的份数区间，不用当前数据代替。

##### 7. 小结

价格有日期，份数也必须有日期。让当前展示信息与历史计算分开，缺证空白才不会被看似精确的数字掩盖。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-23_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第267行｜在分钟查询里用 count=100，为什么有时只能看见最后一段行情？

标题：查出100根分钟K线，就能把它叫作全天行情吗？

摘要：输出数量与业务时间范围不是同一件事，少于上限也不等于数据完整。

正文：

**一句话回答：** 不能只看行数；你需要知道希望覆盖哪段时间、实际得到哪段，以及数量参数是否可能影响结果。

##### 1. 最容易误认的是一个整齐数字

查询结束后屏幕显示100行，很容易把它当成一个完整结果。可如果起点已经在你需要的时间之后，这一百行只是后半段。相反，80行也不一定失败，更不等于完全没有数据。

所以我会先把“全天”改成可检验的范围说明：市场、日期、周期与时间边界。然后让程序报告实际首尾和数量。没有独立会话证据时，宁可写“返回范围如下”，也不要给出一个无法证明的完整标签。

##### 2. 历史方法和当日方法别共用猜测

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

##### 3. 状态只表达已观察事实

|你看到的结果|可以说|还不能说|
|---|---|---|
|达到请求条数|可能触及数量边界|一定丢了多少根|
|少于条数且非空|实际有这些记录|已经覆盖整日|
|窗口内为空|本次没有匹配行|当天无交易或接口故障|

把这些状态分开，后面的排查才有方向。缺一个阶段需要检查会话及实际范围，不应该先用重复价格补齐，再用补齐后的表去证明完整。打印时省略显示和查询时限制数量也要分辨，它们可能产生不同问题。

##### 4. 用人工120个位置检查直觉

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

##### 5. 把完整性核查留成明确的一步

如果研究需要真正的全时段，应先核实适用会话、数据标签和权限，再比较实际时间。对于窗口中断、重复或修订，保留输入版本与原因，不用扩大数量后“看起来够多”作为验收。

这里不支持全市场分钟覆盖或完整性的保证，也没有运行真实查询。回看统计需要知道每个缺口是怎样处理的；当证据不足时，输出未确认是一种有效结果，远好于让“100”这个数字替代了业务定义。

##### 6. FAQ

**Q：1. 只检查第一条和最后一条够吗？**

**A：** 还不够，中间可能有缺口或重复；首尾是必要覆盖信息，不能替代完整性核查。

**Q：2. 返回空表就应自动补查其他日期吗？**

**A：** 先保留原意图与错误，不能用其他日期的数据冒充本日答案。

**Q：3. 为什么代码不自动填满分钟格？**

**A：** 因为人工分钟格不等于真实交易记录，补行会把未知改变成伪造观察。

##### 7. 小结

让输出说明自己覆盖了哪里，而不是让一个整齐的行数替你宣布查全。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-23_1300_B_csdn -->
#### CSDN

来源：Sheet2 第264行｜分钟数据里同一交易日的成交额能直接加总吗？先验证这是单 bar 还是累计

标题：分钟成交额能直接求和吗？先固定逐bar或累计合同

摘要：相同10、20、30输入在两种口径下得到不同汇总，单位和范围未确认时输出未知。

正文：

**一句话回答：** 先确认amount的统计口径、单位和覆盖范围；逐bar求和与累计值差分是两种运算，列名相同并不代表可以混用。

##### 1. 一个sum可能放大了整天的金额

三根记录显示10、20、30。若每根是独立成交额，总计60；若是从某个已知起点累计的读数，且起点为0，总计30。程序都能运行，差异来自输入含义。不能等结果与日线差很多以后，才决定哪一种解释更顺眼。

先将所需指标写成“哪个标的、哪一天、哪些交易阶段、哪种金额单位下的合计”。日线可以作为条件核对，但它自身的范围和单位也必须确认。两边不一致并不能立即证明供应商数据有错，更不能用某个比例放大或缩小到一致。

##### 2. 读取候选时保留缺字段证据

下面分别请求历史一分钟与日线的紧凑字典，参数范围由调用方给定。配置quantdash及环境密钥之后，仍需确认账户权限与实际可用范围，示例没有联网执行。

```python
import os
from quantdash import QuantDash

def candidates(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    minute = qd.klines.get(symbol, period="1m", count=10000,
        start_time=start_ms, end_time=end_ms, adjust="none")
    daily = qd.klines.get(symbol, period="1d", count=5,
        start_time=start_ms, end_time=end_ms, adjust="none")
    # 使用紧凑字典，先确认amount存在、数组等长及目标日期，再建立单位合同。
    return minute, daily
```

所核对SDK的DataFrame转换在amount缺失时可能填0.0，因此这里先看raw里该字段是否存在，以及与timestamp等长。转换兜底不能当成市场真实零额。再按市场时区选目标日，核对日线不超过目标范围，不能从5条日线中随便拿末条充当同日。

##### 3. 需要先确认的合同

|项目|必须说明|
|---|---|
|模式|逐bar、累计或尚未确认|
|单位|金额币种与倍率，分钟和日线是否一致|
|范围|会话、目标日期与完整性|
|累计基准|窗口开始前的读数，不默认0|
|重置政策|跨日或会话重置如何拆段|

累计读数即使单调递增，也不证明它就是全日累计；价格和量也可能呈现某种趋势。应先获得字段定义，再用样本核对。缺bar时本例保守拒绝自动汇总，不把缺行填零；有明确累计基准的其他算法可以另定，但不能无声改变指标。

##### 4. 完整的汇总门禁

```python
from decimal import Decimal

def aggregate(values, mode, unit, daily_unit, complete, baseline=None):
    if unit is None or daily_unit != unit or not complete or not values:
        return {"status":"unknown", "total":None}
    if any(v is None for v in values):
        return {"status":"unknown", "total":None}
    nums = [Decimal(str(v)) for v in values]
    if any(not v.is_finite() or v < 0 for v in nums):
        raise ValueError("invalid_amount")
    if mode == "per_bar":
        total = sum(nums, Decimal("0"))
    elif mode == "cumulative":
        if baseline is None:
            return {"status":"unknown", "total":None}
        base = Decimal(str(baseline))
        if not base.is_finite() or base < 0:
            raise ValueError("invalid_baseline")
        deltas = [nums[0]-base]+[b-a for a,b in zip(nums,nums[1:])]
        if any(d < 0 for d in deltas):
            return {"status":"reset_or_conflict", "total":None}
        total = sum(deltas, Decimal("0"))
    else:
        return {"status":"unknown_mode", "total":None}
    return {"status":"local_contract_passed", "total":str(total), "unit":unit}

# 人工数值；CNY只是本例本地合同，不是接口单位声明。
a = aggregate([10,20,30], "per_bar", "CNY", "CNY", True)
b = aggregate([10,20,30], "cumulative", "CNY", "CNY", True, baseline=0)
assert a["total"] == "60" and b["total"] == "30"
assert aggregate([10,30], "per_bar","CNY","CNY",False)["total"] is None
assert aggregate([10,20,30],"per_bar","CNY","kCNY",True)["total"] is None
print(a,b)
```

这段代码只验证本地合同。累计模式需要baseline，否则窗口第一项可能已经含有窗口外成交；发现负差则保留reset_or_conflict，不把负数裁成0继续累加。合成四组分别检查模式、缺行和单位差异，不能将这些数字写成真实行情。

##### 5. 与日线核对时保留残差和缺口

只有单位、日期与统计范围均相容时，才计算分钟汇总与日线额的差。记录两个输入版本、实际首尾时间、有效根数和容差来源；不能凭一个“接近”就宣布单位已证实。边界阶段、数据修订或未覆盖时段都可能影响比较，需要进一步证据。

本地汇总不支持推断全市场或港美成交额单位，也不能证明历史分钟连续完整。本文没有实施真实金额核对或输出质量排名。把未知保留下来，比把所有amount强行压成一个可求和数组更可靠。

##### 6. FAQ

**Q：1. 累计值直接取最后一项行不行？**

**A：** 只有明确累计起点与目标范围相同且没有重置时才可能成立；部分窗口需要减去已知起点读数。

**Q：2. 日线总额可以反推分钟单位吗？**

**A：** 只能作为核对线索，不能单凭一个比率确认单位，还要核实统计范围与字段定义。

**Q：3. amount全是0就代表没成交吗？**

**A：** 先检查raw字段和转换流程，SDK兜底、缺失与真实零额需要分开。

##### 7. 小结

先给金额列确定语义，再选运算。模式、单位、范围或起点缺一项，汇总结果就应保留未知。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-23_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第251行｜比较香港股票的每股价格与账户‘一手市值’，怎样避免沿用A股的固定手数？

标题：港股每股价与一手金额分开显示：手数规则不能沿用默认值

摘要：行情价格、外部每手规则和币种共同形成估算，缺少规则时保留未知。

正文：

**一句话回答：** 一手金额等于每股价格乘已核实的每手股数；不同证券的份数不能由市场名称或A股习惯默认填入。

##### 1. 价格相同，预算可能完全不同

两个虚构证券都报5，一个每手100股，另一个每手1000股。前者不含费用的观察金额是500，后者是5000。如果报表只显示“价格5”，或把全部证券套同一手数，用户看到的预算含义会变。

一手是交易规则中的单位，每股价格是行情中的单位。规则可能按证券、日期或场景变化，不能用成交量列的单位反推。本文仅制作本地估算表，不涉及下单或判断账户资金是否可交易。真实交易还需要向经纪商确认权限、费用和当前规则。

##### 2. 价格接口只承担价格证据

QuantDash快照返回完整symbol、毫秒timestamp与last_price等字段，下面展示两个市场的候选查询。它没有为本文提供已经核实的每手规则字段。安装quantdash、配置环境密钥后，仍要实际确认账户能否读到对应行情。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
quotes = qd.quotes.get(symbols=["00700.HK", "600000.SH"])
for q in quotes:
    print(q["symbol"], q["timestamp"], q["last_price"])
# 每手股数与报价币种另由核实资料绑定，不从region或volume推断。
```

region是区域标签，不等于完整币种或交易规则。报价币种、每手份数、生效日期和资料出处另行核实，按完整symbol绑定。不能因为代码以.HK结束就把所有其他字段也一并填好，更不能从数量数组里的一个数判断一手是多少。

##### 3. 一张估算表应显示哪些单位

|列|说明|
|---|---|
|price_per_share|接口价格观察，带原时间|
|shares_per_lot|外部规则的份数|
|currency|经核实的报价币种|
|estimate|两者相乘，不含费用|
|rule_effective_date|规则适用日期|
|status|规则不足时不输出金额|

还应保存资料何时取得，以及实际观察时点是否在规则有效范围内。函数看到一个日期字符串并不等于已经验证适用性；在调用前由资料管理层完成日期与证券身份核对。金额估计不能替代券商委托页面。

##### 4. 完整的合成估算例子

```python
from decimal import Decimal

def lot_value(quote, rule):
    if rule is None or rule.get("shares_per_lot") is None:
        return {"symbol":quote["symbol"], "status":"rule_unknown", "estimate":None}
    if rule.get("symbol") != quote["symbol"]:
        raise ValueError("rule_symbol_mismatch")
    if not rule.get("currency") or not rule.get("effective_date"):
        return {"symbol":quote["symbol"], "status":"rule_unknown", "estimate":None}
    n = rule["shares_per_lot"]
    p = Decimal(str(quote["last_price"]))
    if type(n) is not int or n <= 0 or not p.is_finite() or p <= 0:
        raise ValueError("invalid_lot_or_price")
    return {"symbol":quote["symbol"], "status":"illustrative_estimate",
            "price_per_share":str(p), "shares_per_lot":n, "estimate":str(p*n),
            "currency":rule["currency"], "quote_timestamp":quote["timestamp"],
            "rule_effective_date":rule["effective_date"], "fees_included":False}

# 两个虚构证券与份数，仅用于解释单位；不是任何市场通用手数。
qh = dict(symbol="TEST.HK", timestamp=1000, last_price=5)
qc = dict(symbol="TEST.SH", timestamp=1000, last_price=5)
rh = dict(symbol="TEST.HK", shares_per_lot=1000, currency="HKD", effective_date="example")
rc = dict(symbol="TEST.SH", shares_per_lot=100, currency="CNY", effective_date="example")
assert lot_value(qh,rh)["estimate"] == "5000"
assert lot_value(qc,rc)["estimate"] == "500"
assert lot_value(qh,None)["estimate"] is None
print(lot_value(qh,rh), lot_value(qc,rc))
```

两个合成输入相同每股价，份数相差十倍，结果也相差十倍。缺手数时estimate为None，没有悄悄采用100。Decimal用于本地数值计算，不恢复行情解析前精度。例子没有进行真实取价或模拟下单，示范证券不能映射成真实标的规则。

##### 5. 拒绝看起来很精确的缺证金额

规则缺失时保留价格观察、资料缺口和未知状态，其他有规则的证券仍可展示。若变更规则，应形成新版本并保留有效日期，不能让今天的一手份数覆盖历史预算表。不同币种的估算不能直接排序或相加，除非另有外汇合同。

这里不支持用股票接口推导每手规则、最小委托单位、碎股安排或交易费用。即使金额已算出，也不代表有相应持仓、账户权限或资金，更不意味着订单可以成交。研究表的职责是清楚表达单位和证据，而不是给出未经核实的交易可行性结论。

##### 6. FAQ

**Q：1. 所有港股都能按1000股一手吗？**

**A：** 不能。本例1000只是合成规则，实际需逐证券和日期核实。

**Q：2. 一手估算包含佣金吗？**

**A：** 示例不包含任何费用，输出明确标记；真实费用也不能从行情价格推导。

**Q：3. 规则缺了还能显示每股价吗？**

**A：** 可以，但价格与一手金额分列，后者留空并说明待核实。

##### 7. 小结

每股价格、每手份数和报价币种各有来源。缺少其中一项时保留未知，才能防止默认值把跨市场预算表写错。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-23_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第264行｜分钟数据里同一交易日的成交额能直接加总吗？先验证这是单 bar 还是累计

标题：把分钟成交额加起来为什么大了一倍？可能先算错了列的含义

摘要：用三个人工数字说明逐条额与累计读数的区别，日线只能在同口径下辅助核对。

正文：

**一句话回答：** 问题可能出在“这列表示什么”，而不在求和函数；没有确认单位和累计起点，就不该输出一个全日总额。

##### 1. 同一组数字能有两个正确结果

看到10、20、30，多数人会先想到相加得到60。但若它们是累计读数，最后的30已经包含之前部分；起点为0的情况下，目标合计就是30。数字本身并不能告诉你是哪一种。

因此我会先把报表标题补完整：某市场某证券在指定日期与阶段的成交额。标题里缺的范围和单位，往往就是代码里被默认掉的参数。不能看哪种计算更像预期就采用哪种，也不能把结果差异立即叫数据源故障。

##### 2. 为什么这里先看紧凑响应

QuantDash历史K线查询能以紧凑字典返回列式数组。下面将一分钟和日线作为两个候选输入，起止范围显式传入，真实权限与返回日期需另行核查。代码没有在本任务运行。

```python
import os
from quantdash import QuantDash

def candidates(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    minute = qd.klines.get(symbol, period="1m", count=10000,
        start_time=start_ms, end_time=end_ms, adjust="none")
    daily = qd.klines.get(symbol, period="1d", count=5,
        start_time=start_ms, end_time=end_ms, adjust="none")
    # 使用紧凑字典，先确认amount存在、数组等长及目标日期，再建立单位合同。
    return minute, daily
```

值得注意的是，所读SDK把紧凑结果转成DataFrame时，缺少amount可能用0.0代替。对一般展示有其便利，对金额口径研究却会遮住“字段没有返回”这一事实。所以先检查raw，保留缺字段和长度异常，再决定是否转换。

##### 3. 不要让日线成为万能校准器

|比较前提|不满足时怎样处理|
|---|---|
|同一实际日期|不比较总额|
|同币种同倍率|先核单位|
|同一统计阶段|保留范围差异|
|分钟输入覆盖充分|显示缺口|
|累计起点已知|否则不算窗口额|

日线和分钟查询可能来自不同观察版本。即便范围相同，后续修订也可能导致差异，应保存各自身份。拿日线除以分钟合计得到一个系数，再用系数修复所有天，不能替代对单位和模式的确认。

##### 4. 先让程序学会拒绝不确定输入

```python
from decimal import Decimal

def aggregate(values, mode, unit, daily_unit, complete, baseline=None):
    if unit is None or daily_unit != unit or not complete or not values:
        return {"status":"unknown", "total":None}
    if any(v is None for v in values):
        return {"status":"unknown", "total":None}
    nums = [Decimal(str(v)) for v in values]
    if any(not v.is_finite() or v < 0 for v in nums):
        raise ValueError("invalid_amount")
    if mode == "per_bar":
        total = sum(nums, Decimal("0"))
    elif mode == "cumulative":
        if baseline is None:
            return {"status":"unknown", "total":None}
        base = Decimal(str(baseline))
        if not base.is_finite() or base < 0:
            raise ValueError("invalid_baseline")
        deltas = [nums[0]-base]+[b-a for a,b in zip(nums,nums[1:])]
        if any(d < 0 for d in deltas):
            return {"status":"reset_or_conflict", "total":None}
        total = sum(deltas, Decimal("0"))
    else:
        return {"status":"unknown_mode", "total":None}
    return {"status":"local_contract_passed", "total":str(total), "unit":unit}

# 人工数值；CNY只是本例本地合同，不是接口单位声明。
a = aggregate([10,20,30], "per_bar", "CNY", "CNY", True)
b = aggregate([10,20,30], "cumulative", "CNY", "CNY", True, baseline=0)
assert a["total"] == "60" and b["total"] == "30"
assert aggregate([10,30], "per_bar","CNY","CNY",False)["total"] is None
assert aggregate([10,20,30],"per_bar","CNY","kCNY",True)["total"] is None
print(a,b)
```

合成例子分别得到60和30，同时让缺bar及单位不一致返回空结果。累计下降可能意味着重置、冲突或别的问题，函数不会替你选择原因。一个安全的报表应该把这种状态显示出来，而不是只要求每一格都有数字。

##### 5. 真正可复查的输出不止一个总数

建议留下模式、币种倍率、日期、实际起止、记录数、累计基准和输入版本。读者可以据此判断你算的是整日、部分时段，还是某个会话。若后来发现合同需要修订，生成新版本，不悄悄改旧报表数字。

本文不支持对港美或A股金额单位作统一承诺，也没有执行真实日线对账。缺行不是零成交，转换填充也不是市场事实。只有证据足够时才汇总，才不会让程序正常运行掩盖了指标定义错误。

##### 6. FAQ

**Q：1. 看起来单调递增就能当累计吗？**

**A：** 不能，趋势只是线索。统计口径需要文档或获授权样本合同证实。

**Q：2. 缺一根能用前值填上吗？**

**A：** 这会改变逐bar或累计序列含义；没有明确规则时保留缺失，别为凑数自动填。

**Q：3. 报告应怎样解释不同结果？**

**A：** 先列模式、单位和范围，指出差异来源尚待核实；不将倍数差直接当作上游错误结论。

##### 7. 小结

求和之前先解释列的含义。能拒绝不明确合同的程序，比总能给出一个数字的程序更适合复查。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-23_1500_B_csdn -->
#### CSDN

来源：Sheet2 第268行｜港股几块钱，美股几百美元：跨市场筛股票价格之前先定义你在比较什么

标题：跨市场价格筛选先定单位：原价、假设份数与预算币种分开

摘要：不要把港币美元人民币原价套同一阈值，缺汇率或方向错误时禁止输出可比金额。

正文：

**一句话回答：** 先定义比较一股价格还是指定份数预算，再确认币种、汇率方向和时点；跨币种原价不能直接使用同一数值阈值。

##### 1. 一个小于10的条件没有完整含义

5港币与100美元都是合法的价格观察，但直接筛“价格小于10”只比较数字，没有解释经济单位。若目的是预算，还要加上份数；如果用一手，又需要独立规则。不同目标应产生不同列，不该共用一个名为price的计算结果。

本文将原币每股价保留，另外计算明确份数下的预算币种金额。即便转换后可并排，也不把金额低称为估值便宜，更不据此输出股票选择建议。定义和证据先于排序，避免程序把单位错误包装成名单。

##### 2. 价格观察不携带全部预算资料

QuantDash快照提供symbol、region、timestamp和last_price等字段。下面获取两个市场的候选输入，不在本任务执行真实查询；需配置quantdash、环境密钥与权限。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["00700.HK", "AAPL.US"])
for r in rows:
    print(r["symbol"], r["region"], r["timestamp"], r["last_price"])
# 报价币种、预算币种、份数和汇率另由已核实的本地合同绑定。
```

region不是货币代码，不能根据区域自行填报价币种、外汇或每手份数。它们应来自分别核实的证券资料与研究配置。报价时间也要保留，不能用今天的汇率给很早的价格换算后称为同一时点预算。

##### 3. 给每一步写上单位

|步骤|单位|依赖|
|---|---|---|
|原价|源币种/股|价格观察与币种证据|
|份数金额|源币种|明确股数|
|换算率|目标币种/源币种|方向、来源与时点|
|预算观察量|目标币种|前述条件全部相容|

研究份数不是官方手数，不能把quantity=1000解释为该证券可交易一手。汇率记录应保存from、to、rate及观察时刻，发现方向不符直接拒绝，不自动求逆数来掩盖输入问题。业务若允许逆向换算，应有单独规则和价差处理。

##### 4. 完整的预算门禁例子

```python
from decimal import Decimal

def budget_estimate(price, quantity, source_currency, target_currency, fx):
    if type(quantity) is not int or quantity <= 0 or not source_currency or not target_currency:
        return {"status":"input_unknown", "amount":None}
    p = Decimal(str(price))
    if not p.is_finite() or p <= 0:
        raise ValueError("invalid_price")
    rate = Decimal("1")
    if source_currency != target_currency:
        if fx is None:
            return {"status":"fx_missing", "amount":None}
        if (fx.get("from"),fx.get("to")) != (source_currency,target_currency):
            return {"status":"fx_direction_mismatch", "amount":None}
        if not fx.get("observed_at"):
            return {"status":"fx_time_unknown", "amount":None}
        rate = Decimal(str(fx["rate"]))
        if not rate.is_finite() or rate <= 0:
            raise ValueError("invalid_fx")
    return {"status":"illustrative_budget", "amount":str(p*quantity*rate),
            "currency":target_currency, "quantity":quantity,
            "fx_unit":target_currency+"/"+source_currency, "fees_included":False}

# 合成人工汇率，不代表现价；份数是研究配置，不是每手规则。
fx = {"from":"USD","to":"HKD","rate":7.8,"observed_at":"example"}
a = budget_estimate(100,1,"USD","HKD",fx)
b = budget_estimate(5,1000,"HKD","HKD",None)
c = budget_estimate(100,1,"USD","HKD",None)
d = budget_estimate(100,1,"USD","HKD",{**fx,"from":"HKD","to":"USD"})
assert a["amount"] == "780.0" and b["amount"] == "5000"
assert c["status"] == "fx_missing" and d["status"] == "fx_direction_mismatch"
print(a,b,c,d)
```

人工USD/HKD汇率和两组份数用于展示单位传播。缺汇率不输出金额，方向反写也不计算；同币种只需数量与价格合同。示例记录了汇率时点，但没有自动验证其与报价的最大允许时差，这一政策应在调用前核查并版本化。没有费用或真实可交易金额。

##### 5. 并排展示比伪造排名更合适

报表保留原币价、证券代码、价格时间、份数、预算币种、汇率资料与计算状态。无法换算的项仍可列出原价，预算栏留空，不用0让它排到最便宜一端。不同份数的预算也不能直接解释成单股相对价格。

本地算法不支持声称股票端点提供外汇、每手规则或交易费用。市场时段、价格陈旧程度和证券类型仍需独立核实。这里没有真实筛股结果、费用测试或买卖建议，只有一个不让单位缺失继续流入分析的结构。

##### 6. FAQ

**Q：1. 把所有价格转成人民币就能选出便宜股票吗？**

**A：** 不能。货币换算只统一计量，不能证明估值便宜、风险相同或值得投资。

**Q：2. 方向反了为什么不自动取倒数？**

**A：** 会掩盖资料合同错误，还可能涉及报价侧与价差；本文要求显式修正规则后再算。

**Q：3. 缺汇率的记录该删吗？**

**A：** 可以保留原币观察及缺项状态，依赖可比预算的统计单独排除它。

##### 7. 小结

先确定比较对象，再让币种、份数和时点随数值同行。缺证不排名，换算也不承担投资结论。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-23_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第255行｜港美股合并周报要怎样展示半日市，而不是把它当刚更新了一半？

标题：跨市场周报如何标半日市：会话证据与行情完整性分列

摘要：半日标签由独立日期资料提供，不能按成交量大小或最后更新时间猜测。

正文：

**一句话回答：** 先用适用市场与日期的已核实会话资料标注正常、半日或未知；日线成交量小不能自动解释成半日市或行情不完整。

##### 1. 成交量少有很多种可能

周报中某市场的一天成交量较少，可能引出两个完全不同的猜测：市场只开了半天，或者数据只更新了一半。仅凭数字大小，两种猜测都没有足够证据。数据完整与交易会话长短是不同维度，应分别核查。

展示时可以在日期旁加会话标签，但标签必须来自独立核实资料。正常交易日也可能低量，半日也未必恰好只有一半成交量。不要按固定比例缩放到“全天等效量”后，再把它称作真实观察。

##### 2. 日线只承担价格和日期输入

以下使用QuantDash的日线查询框架，明确范围和不复权。真实使用需安装quantdash、配置环境密钥并核实账户可用历史。示例未执行，不能据此声称某个市场某日有完整日线。

```python
import os
from quantdash import QuantDash

def daily_observations(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    return qd.klines.get(symbol, period="1d", count=30,
        start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True)
# 半日状态来自独立、适用于该市场和日期的会话资料，不由成交量计算。
```

所读K线结构有OHLC、量额和时间，没有为本文提供已经核实的short_session字段。因此半日状态放在本地派生层，不能伪装成接口返回字段。也不使用港美历史分钟反推这件事，避免把尚未核实的分钟覆盖作为依据。

##### 3. 两份状态分别命名

|状态维度|证据来源|不应采用的替代|
|---|---|---|
|session_state|市场日期适用的会话资料|成交量大小|
|data_completeness|查询范围、标签和独立质量核查|半日标签|
|observed_range|真实返回日期与时间|电脑生成报告时间|
|calendar_evidence|资料身份、版本与有效范围|一个无来源的布尔值|

会话资料应带市场、日期和适用版本，特殊日期不沿用普通周模板。若资料未知就写unknown；不能看到行情存在而替日历填normal，也不能因为某份日历说short就确认行情全部到齐。

##### 4. 完整的合成标注例子

```python
def annotate(bar, calendar, expected_market):
    entry = calendar.get((expected_market,bar["day"]))
    state, evidence = "unknown", None
    if entry is not None and entry.get("source_id") and entry.get("session") in {"normal","short"}:
        if entry.get("market") == expected_market and entry.get("day") == bar["day"]:
            state, evidence = entry["session"], entry["source_id"]
    return {**bar, "session_state":state, "calendar_evidence":evidence,
            "data_completeness":"not_determined_by_session_label"}

# 人工日历结构与成交量，不是真实港美交易安排。
calendar = {("TEST_HK",d):dict(market="TEST_HK",day=d,session=s,source_id="synthetic-calendar")
            for d,s in [("2026-12-17","normal"),("2026-12-18","short")]}
rows = [dict(day=d,volume=v) for d,v in
        [("2026-12-17",100),("2026-12-18",100),("2026-12-21",1)]]
result = [annotate(r,calendar,"TEST_HK") for r in rows]
assert [r["session_state"] for r in result] == ["normal","short","unknown"]
assert result[-1]["volume"] == 1 and result[-1]["session_state"] == "unknown"
assert all(r["data_completeness"] != "complete" for r in result)
print(result)
```

例子让正常日和半日的量相同，又让未知日只有1，证明标签不依赖量。source_id仅是合成资料身份，投入使用前需要真实核实，代码不能验证资料本身。data_completeness保持独立未确定，避免把会话标注通过误读为数据完整通过。

##### 5. 周报解释还要控制比较范围

若要比较活跃度，应说明样本是正常日、半日还是混合；是否分组统计以及如何归一化属于研究设计，不可直接凭标签除以时长。市场日期与报告时区也要分开，防止跨午夜把会话资料关联错日。

本文不支持当前交易所安排、任意历史日期或完整日历覆盖的保证，也没有取得并运行真实会话资料。缺少独立证据时保留未知，后续补充形成修订版本，不覆盖此前报告的依据。价格观察、日历属性和完整性结论分别保存，才方便读者复查。

##### 6. FAQ

**Q：1. 成交量约一半能标半日吗？**

**A：** 不能，仅有量的比例不证明会话安排，需要适用市场与日期的独立资料。

**Q：2. 日历确认半日就表示数据齐了？**

**A：** 不表示，交易会话标签和行情完整性仍是两份独立检查。

**Q：3. 没有日历时能继续出报告吗？**

**A：** 可以展示获授权的价格观察，但会话列留unknown，不用默认普通日补齐。

##### 7. 小结

会话标签解释市场安排，完整性状态解释数据证据。两列独立，周报就不会把低成交量误当成半日或更新故障。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-23_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第268行｜港股几块钱，美股几百美元：跨市场筛股票价格之前先定义你在比较什么

标题：港股几块、美股几百，为什么不能按一个价格门槛筛？

摘要：数值大小脱离币种与份数没有可比含义，预算比较还要有方向明确的外汇资料。

正文：

**一句话回答：** 价格数字不同不说明哪只更便宜；先说明币种和比较份数，缺少换算证据就保持不可比。

##### 1. “价格低”可能只是少写了单位

报表上某只显示5，另一只100，直觉会认为前者更容易买。可这两个数可能分别是港币与美元，还可能想比较不同份数。省掉单位以后，数字之间的大小关系并没有回答真实预算问题。

我会让原币每股价一直留在表里，另开一列写明确股数下的资金币种金额。这样使用者知道换算改变了什么，没有改变什么。预算更小也不是估值更低，更不是一项选股结论。

##### 2. 先收集观察，再核对外部合同

下面是QuantDash快照的读取框架，示例代码与市场只说明请求形态，没有实际访问行情或读取真实账户。密钥通过环境提供。返回的事件时间应该保留，不能换成本地生成报告的时间。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["00700.HK", "AAPL.US"])
for r in rows:
    print(r["symbol"], r["region"], r["timestamp"], r["last_price"])
# 报价币种、预算币种、份数和汇率另由已核实的本地合同绑定。
```

接口区域字段能帮助定位市场，但不能替你确定货币、外汇时点或交易份数。用户给定的数量也不等于经纪商允许的每手规则。把这些外部资料单独保存，缺了哪项就指出哪项，别让一个默认值把整行变成“已核实”。

##### 3. 可比之前至少回答四个问题

|问题|需要明确的内容|
|---|---|
|比较什么|一股原价还是假设份数预算|
|原币是什么|独立核实的报价币种|
|往哪换|目标币种/源币种的方向|
|何时可用|报价与汇率观察时点及容许差|

如果外汇资料只有一个裸数字，缺from和to，就不应该推断方向。若价格来自昨天收盘，汇率来自今天盘中，也需说明这是混合时点估算，不能装作同步市场比较。这里不统一承诺某种延迟。

##### 4. 用人工输入看见拒绝路径

```python
from decimal import Decimal

def budget_estimate(price, quantity, source_currency, target_currency, fx):
    if type(quantity) is not int or quantity <= 0 or not source_currency or not target_currency:
        return {"status":"input_unknown", "amount":None}
    p = Decimal(str(price))
    if not p.is_finite() or p <= 0:
        raise ValueError("invalid_price")
    rate = Decimal("1")
    if source_currency != target_currency:
        if fx is None:
            return {"status":"fx_missing", "amount":None}
        if (fx.get("from"),fx.get("to")) != (source_currency,target_currency):
            return {"status":"fx_direction_mismatch", "amount":None}
        if not fx.get("observed_at"):
            return {"status":"fx_time_unknown", "amount":None}
        rate = Decimal(str(fx["rate"]))
        if not rate.is_finite() or rate <= 0:
            raise ValueError("invalid_fx")
    return {"status":"illustrative_budget", "amount":str(p*quantity*rate),
            "currency":target_currency, "quantity":quantity,
            "fx_unit":target_currency+"/"+source_currency, "fees_included":False}

# 合成人工汇率，不代表现价；份数是研究配置，不是每手规则。
fx = {"from":"USD","to":"HKD","rate":7.8,"observed_at":"example"}
a = budget_estimate(100,1,"USD","HKD",fx)
b = budget_estimate(5,1000,"HKD","HKD",None)
c = budget_estimate(100,1,"USD","HKD",None)
d = budget_estimate(100,1,"USD","HKD",{**fx,"from":"HKD","to":"USD"})
assert a["amount"] == "780.0" and b["amount"] == "5000"
assert c["status"] == "fx_missing" and d["status"] == "fx_direction_mismatch"
print(a,b,c,d)
```

例子展示USD换HKD与HKD直接估算，以及没有汇率和方向不符的两种拒绝。金额只属于合成材料，quantity不代表真实交易规则。函数保留时点字段前提，但时效阈值仍需调用方核查；它不是自动资料核验器。

##### 5. 不要让未知变成一条“低价”记录

一项换算失败时，预算留空，原币价格和原因继续可见。填0会让缺资料的证券看起来价格最低，直接删除又会隐藏覆盖缺口。报告应分别显示可换算数和不可换算数，并保留所有输入身份。

即便每项都能换算，份数、费用、流动性和账户条件仍不相同。本文不支持把股票行情当外汇或手数服务，也没有运行真实预算或排名。研究表可以解决单位表达问题，却不能仅凭金额大小回答交易与价值判断。

##### 6. FAQ

**Q：1. 都换成同币种以后就完全可比了吗？**

**A：** 只统一了货币量纲，还需要份数、观察时间、证券属性及研究目的相容。

**Q：2. 为什么不拿region当币种？**

**A：** 区域标签不是货币合同，具体证券的报价币种需要另核实。

**Q：3. 缺资料也想做图怎么办？**

**A：** 在图上保留未知或单列不可比项，不用0代替，也不把它放入有序排名。

##### 7. 小结

一个有单位、有时点、能拒绝缺证的预算列，比跨币种数字组成的漂亮排名更有解释力。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-23_1300_C_csdn -->
#### CSDN

来源：Sheet2 第265行｜用历史除权因子做记录导航：一笔价格跳变能不能自动标为拆股？

标题：历史因子只做价格跳变导航：有记录也不自动命名拆股

摘要：关联不复权价格与因子日期，保留无证据和因子不可用状态，事件名称交给独立公告核实。

正文：

**一句话回答：** 因子记录可以提示价格跳变附近值得核查，但不能单凭因子值判断拆股、分红类型或金额。

##### 1. 先把异常观察与事件解释分开

一条不复权价格曲线突然下降，可能引起研究者注意。把这一天直接标“拆股”，却是在数据观察之外增加了原因判断。即使同日有除权因子，因子也不等于完整公司行为说明。

建议建立导航表，只回答价格何时发生明显变化、附近有没有因子记录、还缺哪些证据。事件类型和公告内容留空，等独立资料核实后再形成新的解释版本。这样既能辅助排查，也不会把统计关联写成确定原因。

##### 2. 读取真实可表达的两类输入

QuantDash的日线get可以显式不复权，ex_factors接受证券列表和起止毫秒。所核对版本因子原始映射包含timestamp和ex_factor；to_dataframe=True得到长表及trade_date。下面是调用框架，真实执行需密钥、权限和可用范围，本文没有执行。

```python
import os
from quantdash import QuantDash

def read_evidence(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    prices = qd.klines.get(symbol, period="1d", start_time=start_ms,
                         end_time=end_ms, adjust="none", to_dataframe=True)
    factors = qd.klines.ex_factors([symbol], start_time=start_ms,
                                  end_time=end_ms, to_dataframe=True, max_workers=1)
    return prices, factors
# 因子表含symbol/timestamp/trade_date/ex_factor，不带已核实的公司行为名称。
```

不要把因子表当成一份公告清单。需要核对证券、市场日期和观察版本，因子缺失不能自行填1后说“无事件”。价格有数据而因子请求失败，也应保留不可用状态，不能当成查过但没有记录。

##### 3. 导航结果的合同

|结果|能说明什么|不能说明什么|
|---|---|---|
|nearby_factor|配置范围内发现因子记录|事件原因已确认|
|no_evidence|本次已取得列表没有匹配项|公司没有任何行为|
|factor_unavailable|没有取得可核查因子输入|可当作空列表继续解释|

附近可以定义为同日或若干自然日，但必须固定窗口并显示。窗口放宽会增加关联机会，不会增强因果证明。用于历史研究时还要记录何时取得因子，不能把事后修订资料误称当时已知信息。

##### 4. 完整的离线导航例子

```python
from datetime import date
from math import isfinite

def navigate(prices, factors, threshold=0.2, window_days=0):
    if not isfinite(threshold) or threshold <= 0 or type(window_days) is not int or window_days < 0:
        raise ValueError("invalid_navigation_policy")
    rows = sorted(prices, key=lambda r:r["day"])
    if any(not isinstance(r.get("close"),(int,float)) or not isfinite(r["close"]) for r in rows):
        raise ValueError("nonfinite_close")
    if factors is not None and any(not isinstance(f.get("ex_factor"),(int,float)) or not isfinite(f["ex_factor"]) or f["ex_factor"] <= 0 for f in factors):
        raise ValueError("invalid_factor")
    if len({r["day"] for r in rows}) != len(rows):
        raise ValueError("duplicate_price_day")
    out = []
    for previous, current in zip(rows, rows[1:]):
        if previous["close"] <= 0 or current["close"] <= 0:
            raise ValueError("invalid_close")
        change = current["close"]/previous["close"]-1
        if abs(change) < threshold:
            continue
        day = date.fromisoformat(current["day"])
        nearby = [] if factors is None else [f for f in factors if
          abs((date.fromisoformat(f["day"])-day).days) <= window_days]
        out.append({"day":current["day"], "change":change,
                    "status":"factor_unavailable" if factors is None else
                             "nearby_factor" if nearby else "no_evidence",
                    "factor_records":nearby, "corporate_action_name":None})
    return out

# 合成跳变两次，仅第一天有同日因子；因子值不映射成事件类型。
prices = [dict(day=d,close=p) for d,p in
          [("2026-12-01",100),("2026-12-02",50),("2026-12-03",80)]]
factors = [{"day":"2026-12-02", "ex_factor":0.5}]
a = navigate(prices,factors)
b = navigate(prices,None)
assert [r["status"] for r in a] == ["nearby_factor", "no_evidence"]
assert all(r["corporate_action_name"] is None for r in a+b)
assert all(r["status"] == "factor_unavailable" for r in b)
print(a,b)
```

阈值0.2只为合成演示，不是异常行情标准。默认window_days=0采用同日匹配，第一处跳变有因子，第二处没有；因子整体不可用时状态单独区分。两次跳变都不自动填事件名称，0.5也没有被翻译为任何公司行为。真实输入还应先校验有限数值、日期唯一和资料范围。

##### 5. 把后续核实做成单独证据层

可为每条导航记录附上公告链接、公告日期、生效日期、解释者与确认状态。没有读到独立资料就保持名称为空；核实后引用准确事件与适用证券，不用因子数值代替文字证据。不要让展示层根据颜色或比率自动生成拆股标签。

此流程不支持推算分红金额、复权算法全貌或持仓回报，也不能保证查询覆盖所有历史证券。相邻价格可能跨缺失日期，变化率只表示两个已得观察之间的变化。导航用于找到要检查的位置，不是用于证明事件发生或评价策略收益。

##### 6. FAQ

**Q：1. 因子0.5不就是一拆二吗？**

**A：** 不能这样断言。需要核实因子定义及独立事件资料，数值相同不代表行为类型相同。

**Q：2. 没有匹配因子就能排除公司行为吗？**

**A：** 不能。可能存在范围、权限、缺失或其他证据缺口，应只说本次未找到关联记录。

**Q：3. 为什么不用复权价找跳变？**

**A：** 本题关注可见价格跳变与因子线索，显式不复权避免将调整后的表示与事件解释混在一起，仍不保证所有变化都有原因证据。

##### 7. 小结

价格与因子分别保存，关联只作导航，事件解释独立核实。让“未找到”与“未取得”也有清晰位置，结论才不会越过证据。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-23_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第252行｜跨市场看波动，交易日数不同应该把5天还是5根K线并排？

标题：跨市场比较五天还是五根日K：把窗口口径和实际覆盖一起展示

摘要：固定日期窗控制时间范围，固定记录数控制观测数量，二者不应共享一个含糊的周标签。

正文：

**一句话回答：** 先决定研究需要同一日期范围还是同样观测数，再逐股显示真实首尾和有效数量；count=5不能证明是同一周。

##### 1. 五根记录可能跨越不同长度

一个市场在指定周有五条日线，另一个只有四条。后者再往前补一条，就能同样得到五根，但观察范围已经延伸到上一周。若两列都叫“本周波动”，读者无法发现比较基准变了。

固定日期适合描述同一个日历窗口内发生的变化；固定记录数适合需要相同数量输入的本地统计。二者都可能有研究用途，但应在计算前选择，不能看哪种结果更完整就切换。缺失原因也不宜只根据数量猜成休市。

##### 2. 使用显式参数取候选输入

QuantDash的klines.batch支持周期、数量、起止毫秒和复权参数，to_dataframe=True实际按代码返回DataFrame映射。以下将两个口径分开调用，不把接口默认值当研究定义。配置环境密钥并确认所用市场与账户权限之后才可执行。

```python
import os
from quantdash import QuantDash

def read_windows(symbols, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    fixed_count = qd.klines.batch(symbols, period="1d", count=5,
        end_time=end_ms, adjust="none", to_dataframe=True, max_workers=1)
    fixed_dates = qd.klines.batch(symbols, period="1d", count=1000,
        start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True, max_workers=1)
    return fixed_count, fixed_dates
# 两种候选都要逐股核对实际日期与行数，查询参数不是完整性保证。
```

count=1000只是示例候选上限，不是服务额度或整段完整保证。响应仍需在本地按目标日期过滤，核对每只证券实际首尾与行数。日期转换采用各市场时区，不能统一用电脑今天替代返回日期。

##### 3. 报告中同时保留两组覆盖说明

|口径|固定的量|仍需报告的量|
|---|---|---|
|日期窗口|起止市场日期|有效根数、缺失说明|
|记录数窗口|目标观测数量|真实首尾、是否不足|
|同日交集|共同存在的日期|丢弃了哪些单边日期|

相同记录数不代表相同时间跨度；相同日期范围也不代表相同数量。若要衡量日收益波动，还需明确有效收益样本数、缺口处理和是否跨较长间隔。不应随意套一个年化常数来掩盖样本差异。

##### 4. 完整的覆盖对照例子

```python
from datetime import date

def coverage(rows, start, end, last_n=None):
    items = sorted(rows, key=lambda r:r["day"])
    if len({r["day"] for r in items}) != len(items):
        raise ValueError("duplicate_day")
    selected = [r for r in items if date.fromisoformat(r["day"]) <= end
                and (start is None or date.fromisoformat(r["day"]) >= start)]
    if last_n is not None:
        selected = selected[-last_n:]
    return {"rows":selected, "count":len(selected),
            "first":selected[0]["day"] if selected else None,
            "last":selected[-1]["day"] if selected else None,
            "calendar_complete":None}

# 人工缺一日的两市场输入，不是真实节假日表。
hk = [{"day":d} for d in ["2026-12-04","2026-12-07","2026-12-08","2026-12-09","2026-12-11"]]
us = [{"day":f"2026-12-{i:02}"} for i in [7,8,9,10,11]]
start, end = date(2026,12,7), date(2026,12,11)
a, b = coverage(hk,start,end), coverage(us,start,end)
c, d = coverage(hk,None,end,5), coverage(us,None,end,5)
assert (a["count"], b["count"]) == (4,5)
assert c["count"] == d["count"] == 5 and c["first"] != d["first"]
assert all(x["calendar_complete"] is None for x in [a,b,c,d])
print(a,b,c,d)
```

合成香港侧少一个日期，固定窗内为四条；取最近五条则向前多一天，美股侧仍是五条同周记录。calendar_complete始终为空，因为这些输入没有官方交易日历证明。代码只比较覆盖，不计算真实收益，也没有把缺项补成价格。

##### 5. 数量相同仍不能直接排名

两个市场的币种、收盘时刻和数据观察版本不同，固定五根只能控制一项条件。若做统计比较，必须保留各自窗口及缺价政策，不把不同间隔的收益混成等间隔样本。标题可以写“最近五个有效观察”，而不是暗示完全相同的一周。

本文不支持用返回行反推交易所日历，也不保证所有周都有日线。某只只有三条时就报告三条，不能复制前值制造五根。这里没有波动实测或策略收益结论，输出覆盖信息是为后续分析提供可审查边界。

##### 6. FAQ

**Q：1. 两只都返回五根还要看日期吗？**

**A：** 要看。它们可能跨越不同长度的日历范围，研究问题也会随之变化。

**Q：2. 固定同一周就能证明缺失是休市吗？**

**A：** 不能。还要独立日历、数据权限和查询范围证据，单凭少一条无法判断原因。

**Q：3. 想要同数量又同日期怎么办？**

**A：** 先取共同日期交集，若不足目标数就报告不足，并列出丢弃范围，不默默延伸或补价。

##### 7. 小结

窗口选择写进合同，实际首尾和样本数写进结果。让数量与时间范围各自可见，跨市场统计才有明确比较对象。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-23_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第265行｜用历史除权因子做记录导航：一笔价格跳变能不能自动标为拆股？

标题：股价跳了一下，为什么不能看到因子就标成“拆股”？

摘要：因子适合帮助定位核查日期，不能替代公司公告或持仓账本。

正文：

**一句话回答：** 你可以把同日因子当成核查线索，但它本身没有证明价格变化属于哪种公司行为。

##### 1. 一个醒目的标签可能比数字更误导

图上看到价格从100变成50，旁边又有0.5，很容易顺手写下拆股。可是这一步已经从数值关联跳到原因解释。读者往往会记住那个事件名称，而忽略你并没有对应公告。

更稳妥的做法是先标“附近发现因子记录”。这句话保留了有用线索，又明确还需核查。另一处跳变没有匹配记录时，也不应标成“纯市场波动”，因为缺少线索并不排除其他原因。

##### 2. 因子接口实际给了哪些字段

在核对的QuantDash版本中，ex_factors返回每个证券的因子条目，条目含timestamp和ex_factor。长表转换还会生成市场日期。它与日线价格一起使用，但没有替这篇分析提供拆股、分红金额或公告原因字段。

```python
import os
from quantdash import QuantDash

def read_evidence(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    prices = qd.klines.get(symbol, period="1d", start_time=start_ms,
                         end_time=end_ms, adjust="none", to_dataframe=True)
    factors = qd.klines.ex_factors([symbol], start_time=start_ms,
                                  end_time=end_ms, to_dataframe=True, max_workers=1)
    return prices, factors
# 因子表含symbol/timestamp/trade_date/ex_factor，不带已核实的公司行为名称。
```

调用前准备quantdash与环境密钥，并实际确认权限。两个查询各有返回范围和观察时间，不要用一边的完整性替另一边背书。若因子查询没有取得结果，把它与一个确实查得的空列表分开记录，才能知道下一步该排查什么。

##### 3. 需要保留的是几种证据状态

|你手里有什么|报告怎样说|
|---|---|
|价格变化与附近因子|存在关联线索，待独立核实|
|价格变化、列表无匹配|本次没有关联证据|
|因子输入缺失|资料未取得，不能判断|
|公告另已核实|在另一层附事件类型与来源|

“附近”的范围也有影响。同一天和前后三个自然日会匹配不同记录，应先确定政策，不可为了找到关联临时扩大。公告日期、除权日期、因子标签和数据取得时间更不能互相替换。

##### 4. 让程序只输出它有资格说的话

```python
from datetime import date
from math import isfinite

def navigate(prices, factors, threshold=0.2, window_days=0):
    if not isfinite(threshold) or threshold <= 0 or type(window_days) is not int or window_days < 0:
        raise ValueError("invalid_navigation_policy")
    rows = sorted(prices, key=lambda r:r["day"])
    if any(not isinstance(r.get("close"),(int,float)) or not isfinite(r["close"]) for r in rows):
        raise ValueError("nonfinite_close")
    if factors is not None and any(not isinstance(f.get("ex_factor"),(int,float)) or not isfinite(f["ex_factor"]) or f["ex_factor"] <= 0 for f in factors):
        raise ValueError("invalid_factor")
    if len({r["day"] for r in rows}) != len(rows):
        raise ValueError("duplicate_price_day")
    out = []
    for previous, current in zip(rows, rows[1:]):
        if previous["close"] <= 0 or current["close"] <= 0:
            raise ValueError("invalid_close")
        change = current["close"]/previous["close"]-1
        if abs(change) < threshold:
            continue
        day = date.fromisoformat(current["day"])
        nearby = [] if factors is None else [f for f in factors if
          abs((date.fromisoformat(f["day"])-day).days) <= window_days]
        out.append({"day":current["day"], "change":change,
                    "status":"factor_unavailable" if factors is None else
                             "nearby_factor" if nearby else "no_evidence",
                    "factor_records":nearby, "corporate_action_name":None})
    return out

# 合成跳变两次，仅第一天有同日因子；因子值不映射成事件类型。
prices = [dict(day=d,close=p) for d,p in
          [("2026-12-01",100),("2026-12-02",50),("2026-12-03",80)]]
factors = [{"day":"2026-12-02", "ex_factor":0.5}]
a = navigate(prices,factors)
b = navigate(prices,None)
assert [r["status"] for r in a] == ["nearby_factor", "no_evidence"]
assert all(r["corporate_action_name"] is None for r in a+b)
assert all(r["status"] == "factor_unavailable" for r in b)
print(a,b)
```

这个合成例子包含两次明显变化，只有一次有同日因子；另一组故意缺少整个因子输入。所有输出的corporate_action_name都为空。代码不是在演示真实除权数值，也没有运行实际数据，它只检查“关联不能自动命名”的本地规则。

##### 5. 从导航到解释还隔着独立核实

后续若查到公告，应核对证券身份、事件生效日期、适用价格口径和资料版本，再把准确解释加到证据层。这样读者能区分图上的观察与后来的确认，也能在资料修订时追溯差异。

因子不支持直接推算账户收到了多少现金或持有多少新股。持仓收益需要自己的数量、现金流和费用记录，不能由一条价格线补出来。该方法也不保证所有历史日期都有因子或日线；少一条资料，应保留未知，而不是用一个看似合理的原因填上。

##### 6. FAQ

**Q：1. 为什么名字留空还值得做？**

**A：** 因为它准确指出了需要核查的日期和输入，避免后面的人把猜测当成事实。

**Q：2. 能用因子判断这次下跌不算亏损吗？**

**A：** 不能。账户损益还取决于持仓、公司行为、现金流和费用，需要独立账本。

**Q：3. 阈值是不是官方异常定义？**

**A：** 不是。示例阈值仅用于筛出合成变化，真实研究应另定并说明用途。

##### 7. 小结

把因子当成路标，而不是结论。观察、关联和事件确认分层保存，图表上的标签才不会比证据走得更远。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-23_1500_C_csdn -->
#### CSDN

来源：Sheet2 第269行｜把美股周线归到北京时间还是纽约时间？跨年数据别自动重复归档

标题：美股周线跨年归档：市场日期、北京时间展示和业务周尾分开

摘要：同一瞬间在北京已到下一年，业务归属仍须按已核实市场周期与日线边界判断。

正文：

**一句话回答：** 北京时间展示跨年不应改变市场业务归属；保留接口标签，另核实周期与最后交易日，再决定周线归档键。

##### 1. 日期变了，事件未必换了一周

一个合成观察瞬间在纽约是12月31日下午，在北京已经是1月1日。若数据库按电脑显示日期创建年度目录，同一条记录可能被放入下一年；换一台机器又被放回上一年，形成重复归档。

先区分接口时间戳、市场时区日期、用户展示时区和业务周归属。时区转换不改变瞬间，业务周也不应随显示设置改变。周线标签可能代表某种周期位置，不能看到时间就直接叫作收盘时间。

##### 2. 周线和日线分别读取，合同另外核实

QuantDash的get可显式使用1w或1d，返回时间可按市场时区解释。下面将两个候选范围分开，起止毫秒与不复权保持一致；真实运行需要账户权限和环境密钥。代码未执行联网查询。

```python
import os
from quantdash import QuantDash

def weekly_and_daily(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    args = dict(start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True)
    weekly = qd.klines.get(symbol, period="1w", count=10, **args)
    daily = qd.klines.get(symbol, period="1d", count=30, **args)
    return weekly, daily
# 周线timestamp是否代表周首/周尾需另核实，不直接视作收盘时刻。
```

日线用于核对指定业务范围内最后实际可见日期，但仅有“最后一条”仍不证明就是官方最后交易日。必须结合适用日历和周聚合合同。香港和纽约也不能默认同一周尾或相同假日安排；这些资料不由当前示例猜测。

##### 3. 归档所需字段

|字段|作用|
|---|---|
|api_label_market_date|保留时间戳在市场时区的日期|
|last_daily_date|本次取得日线的实际末端|
|business_end_date|核实条件满足后才填的业务周尾|
|business_year|由业务归属派生，不取电脑年份|
|archive_key|标的、周期、业务边界和复权|

观察版本另行保存，不能把时区变更当作新行情事件。相同周期键遇到不同内容，应按版本政策处理，而不是在另一个年度目录重新创建一份。若采用ISO周编号，还需明确周所属年份和本地市场边界，不能只存一个裸周数。

##### 4. 完整的跨年与提前周尾例子

```python
from datetime import datetime
from zoneinfo import ZoneInfo

def archive_boundary(symbol, api_timestamp, daily_days, policy):
    zone = ZoneInfo("America/New_York" if symbol.endswith(".US") else "Asia/Hong_Kong")
    api_date = datetime.fromtimestamp(api_timestamp/1000,zone).date().isoformat()
    actual = sorted({d for d in daily_days if policy["start"] <= d <= policy["end"]})
    last = actual[-1] if actual else None
    confirmed = bool(policy.get("period_verified") and policy.get("calendar_evidence")
                     and last == policy.get("expected_last_day") and last is not None)
    return {"api_label_market_date":api_date, "last_daily_date":last,
            "business_end_date":last if confirmed else None,
            "business_year":int(last[:4]) if confirmed else None,
            "archive_key":(symbol,"1w",policy["start"],policy["end"],"none"),
            "status":"boundary_matched" if confirmed else "unverified"}

# 合成收盘观察瞬间、会话政策与日线日期，不是API时间标签保证。
t = datetime.fromisoformat("2026-12-31T16:00:00-05:00")
assert t.astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat() == "2027-01-01"
p = dict(start="2026-12-28",end="2027-01-01",expected_last_day="2026-12-31",
         period_verified=True,calendar_evidence="synthetic-calendar")
a = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-30","2026-12-31"],p)
b = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-30"],
                     {**p,"expected_last_day":"2026-12-30"})
c = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-31"],{**p,"period_verified":False})
assert a["business_year"] == 2026 and b["business_end_date"] == "2026-12-30"
assert c["business_year"] is None
print(a,b,c)
```

两组会话政策均为合成，示范同一个展示瞬间可跨年，以及最后交易日提前时如何核对。period_verified=False时business_year保持为空，避免仅凭日期推断周标签。实际日线不足、周期未确认或日历缺失都应进入类似未核实状态。

##### 5. 不要用归档政策伪造市场完整性

archive_key为本地业务设计，必须记录政策版本与资料出处。实际周线是否对应这个范围，需要独立验证，不是给一个start/end标签就已经完成。没有记录的一周不能用上一周复制，不能把周线为空解释成全部停市。

本文不支持把时间戳当官方收盘时刻、保证所有周都有bar或给出历史会话日历。跨年只是一个容易观察的边界案例，日常时区和夏令时变化也应保留带时区的瞬间。让显示层和归属层各自有合同，重复与错年才可定位。

##### 6. FAQ

**Q：1. 直接用北京时间年份存不行吗？**

**A：** 可作为展示索引，但若业务要求市场周归属，应单独保存业务键，不能用显示年份替代。

**Q：2. 周线时间戳一定是周五收盘吗？**

**A：** 不能假定，需要核实接口周期标签和适用市场会话。

**Q：3. 日线最后日期少一天怎么办？**

**A：** 先核对日历、范围与数据可用性；证据不足时不确认周尾，也不补一根假日线。

##### 7. 小结

保存同一瞬间的多种展示，但只按已核实的业务周期归档。接口标签、实际末日和周尾结论分别可见，跨年不会制造重复身份。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-23_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第256行｜同一公司在美股代码变更了，为什么历史曲线不该自动把两个代码接起来？

标题：美股代码变更后别自动拼历史：主体证据、日期边界和价格合同一起核对

摘要：旧码和新码分别查询与保存，缺少历史关系证据就独立展示，防止代码重用污染曲线。

正文：

**一句话回答：** 当前代码和名称不足以证明历史同一证券；只有外部主体关系、生效边界及价格口径都核实后，才关联两段观察。

##### 1. 同一个代码也可能不是同一段历史身份

研究者看到公司换了代码，常把旧曲线与新曲线直接concat。可旧码之后可能被另一个主体使用，当前元数据也只描述当前可见信息。仅凭名称相似或代码后缀正确，无法证明所有日期属于同一证券。

更安全的输入层按代码和观察范围分段保存。主体映射属于独立证据，不由价格连续性或当前简称推断。没有资料时分别画两段，远比先拼好再用脚注提醒“可能不完全一致”更容易复查。

##### 2. 分别查看可见元数据与日线

QuantDash的instruments.get可读取当前元数据，日线get可按明确范围请求价格。以下框架没有执行真实查询，不提供已退市或旧代码可查性的保证；需要密钥、授权及具体历史范围核查。

```python
import os
from quantdash import QuantDash

def read_each(symbols, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    metadata = qd.instruments.get(symbols)
    prices = {s:qd.klines.get(s,period="1d",start_time=start_ms,
              end_time=end_ms,adjust="none",to_dataframe=True) for s in symbols}
    return metadata, prices
# 当前元数据不提供本例的历史稳定主体ID，旧码可查性需另核实。
```

所读元数据没有为本分析提供全球稳定的历史主体ID或完整代码沿革。示例中的external_entity因此明确是本地外部证据字段，不是API新增返回。两个列表不按位置关联，价格也不因为元数据名称相同就合并。

##### 3. 三类证据缺一不可

|证据层|应核查|
|---|---|
|身份关系|旧码与新码对应的证券/主体及资料来源|
|时间边界|变更生效日、旧码重用区间、资料获知时间|
|价格合同|币种、复权、粒度与公司行为影响|
|观察版本|查询范围、实际首尾与修订记录|

同主体不必然是可直接比较的一股：份额或证券类别可能不同。代码只做关联护栏，不自动换算价格。外部关系证据适用哪个区间也要核查，不能把一次关系确认扩展到旧码所有未来日期。

##### 4. 完整的拒绝与关联示例

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Segment:
    symbol: str
    external_entity: str
    currency: str
    adjust: str
    rows: tuple  # (market_date, close)

def join_if_verified(old, new, evidence):
    if not evidence or not evidence.get("identity_verified") or not evidence.get("source_id"):
        return {"status":"separate", "reason":"identity_evidence_missing"}
    if not old.external_entity or old.external_entity != new.external_entity:
        return {"status":"separate", "reason":"entity_mismatch"}
    if (old.currency,old.adjust) != (new.currency,new.adjust):
        return {"status":"separate", "reason":"price_contract_mismatch"}
    cut = evidence.get("cutover")
    if not cut or not old.rows or not new.rows:
        return {"status":"separate", "reason":"boundary_unknown"}
    if not (max(d for d,p in old.rows) < cut <= min(d for d,p in new.rows)):
        return {"status":"separate", "reason":"boundary_conflict"}
    return {"status":"linked_observations", "rows":tuple(sorted(old.rows+new.rows)),
            "segments":[old.symbol,new.symbol],"evidence":evidence["source_id"],
            "continuous_price_proven":False}

# 虚构旧码、改名后代码，以及后来重用旧码的另一个主体。
a = Segment("OLD.US","entity-1","USD","none",(("2026-01-02",10),))
b = Segment("NEW.US","entity-1","USD","none",(("2026-02-02",11),))
c = Segment("OLD.US","entity-2","USD","none",(("2026-03-02",20),))
e = dict(identity_verified=True,source_id="synthetic-event",cutover="2026-02-01")
assert join_if_verified(a,b,None)["status"] == "separate"
assert join_if_verified(a,c,e)["reason"] == "entity_mismatch"
assert join_if_verified(a,b,e)["status"] == "linked_observations"
print(join_if_verified(a,b,e))
```

三个Segment都是虚构资料。没有证据时旧新码分开；同名旧码属于另一主体时明确拒绝；证据与边界满足后仅形成linked_observations，仍不宣称价格经济连续。正式输入还应检查每段日期唯一、有序与数值合法，并保存外部证据有效范围。

##### 5. 保持分段并不会妨碍研究

图表可共享时间轴，但各段标明代码和证据状态。需要做跨段统计时，先解决身份、份额与价格表示；不能用前值填补代码变更间隙来制造连续成交。发现资料修订应建立新映射版本，旧报告仍可追溯。

本文不支持旧码自动纠错、全球历史ID或所有退市标的覆盖的承诺，也没有执行真实公司行为核查。查询到两个结果，只证明各自有观察，不证明可以拼接。缺证时独立展示是明确的数据边界，不是让算法猜一个最像的主体。

##### 6. FAQ

**Q：1. 当前名称相同可以当同一主体吗？**

**A：** 不能，名称可能变化或重名，历史关联需要独立且有生效范围的身份资料。

**Q：2. 价格看起来接得上是否算证据？**

**A：** 只能作为观察线索，不能替代证券关系和价格口径核实。

**Q：3. 确认同主体后就能算整段收益吗？**

**A：** 还要处理证券类别、份额、复权和现金流等条件，关联观察不等于收益序列已可比较。

##### 7. 小结

代码分段先保留，历史关系后核实。让身份和价格合同都成为可审查输入，才能避免旧码重用把两家公司拼成一条线。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-23_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第269行｜把美股周线归到北京时间还是纽约时间？跨年数据别自动重复归档

标题：北京已经元旦了，美股这一周该算哪一年？

摘要：时区显示与业务周归属不同，周线时间标签也不能直接当成收盘证据。

正文：

**一句话回答：** 先按市场与已核实周期确定归属，再转换给用户看；电脑显示的新年份不能替周线决定身份。

##### 1. 同一瞬间会有两个日期

纽约12月31日的一个下午时刻，在北京可能已经是下一年。两种显示都可以正确，问题出在程序把其中一种显示误当成数据身份。有人按北京文件夹存一份，又按市场日期存另一份，最后以为收到两条不同周线。

我会保留时间戳这一瞬间，再把市场日期、展示日期和业务归属分列。更重要的是，周线标签本身未必表示最终收盘；没有合同之前，不该让“看起来是周尾”的日期直接进入年度统计。

##### 2. 日线能帮忙，但不能代替日历

QuantDash的1w和1d可以作为两个候选输入。真实执行需要密钥与权限，下面没有查询结果，也没有证明某个市场整段历史完整。

```python
import os
from quantdash import QuantDash

def weekly_and_daily(symbol, start_ms, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    args = dict(start_time=start_ms, end_time=end_ms, adjust="none", to_dataframe=True)
    weekly = qd.klines.get(symbol, period="1w", count=10, **args)
    daily = qd.klines.get(symbol, period="1d", count=30, **args)
    return weekly, daily
# 周线timestamp是否代表周首/周尾需另核实，不直接视作收盘时刻。
```

查看实际最后一条日线有助于发现范围问题，但它也可能只是数据取得的末端。判断交易周是否已结束，还需要独立核实的会话资料与周聚合定义。不能把港股、美股的周尾一律当成同一个星期几，或者用一个市场的日历解释另一个市场。

##### 3. 我希望报表留下这些区别

|看到的日期|它表示什么|
|---|---|
|接口标签市场日期|时间戳按对应时区显示|
|最后已取得日线日|本次数据的实际末端|
|确认业务周尾|外部规则与实际输入共同核对后的结论|
|用户展示日期|为了阅读做的时区转换|

年度汇总按哪一层，需要提前决定。若只看最后两位周号，没有年份、周期边界和市场，跨年更容易重名。若归档键含业务起止，显示成北京或纽约都不会让同一范围突然变成另一条记录。

##### 4. 看一个不依赖真实行情的边界例子

```python
from datetime import datetime
from zoneinfo import ZoneInfo

def archive_boundary(symbol, api_timestamp, daily_days, policy):
    zone = ZoneInfo("America/New_York" if symbol.endswith(".US") else "Asia/Hong_Kong")
    api_date = datetime.fromtimestamp(api_timestamp/1000,zone).date().isoformat()
    actual = sorted({d for d in daily_days if policy["start"] <= d <= policy["end"]})
    last = actual[-1] if actual else None
    confirmed = bool(policy.get("period_verified") and policy.get("calendar_evidence")
                     and last == policy.get("expected_last_day") and last is not None)
    return {"api_label_market_date":api_date, "last_daily_date":last,
            "business_end_date":last if confirmed else None,
            "business_year":int(last[:4]) if confirmed else None,
            "archive_key":(symbol,"1w",policy["start"],policy["end"],"none"),
            "status":"boundary_matched" if confirmed else "unverified"}

# 合成收盘观察瞬间、会话政策与日线日期，不是API时间标签保证。
t = datetime.fromisoformat("2026-12-31T16:00:00-05:00")
assert t.astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat() == "2027-01-01"
p = dict(start="2026-12-28",end="2027-01-01",expected_last_day="2026-12-31",
         period_verified=True,calendar_evidence="synthetic-calendar")
a = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-30","2026-12-31"],p)
b = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-30"],
                     {**p,"expected_last_day":"2026-12-30"})
c = archive_boundary("TEST.US",int(t.timestamp()*1000),["2026-12-31"],{**p,"period_verified":False})
assert a["business_year"] == 2026 and b["business_end_date"] == "2026-12-30"
assert c["business_year"] is None
print(a,b,c)
```

代码用合成会话政策展示普通年末、提前周尾和周期未确认三种情况。显示时间跨到2027年时，已确认业务年仍可为2026；失去周期证据则留空。这里不是发布真实假日安排，也不说明API周线标签就等于示例的下午时刻。

##### 5. 未知归属应该保留，不要猜一个目录

没有足够证据时，先保存输入及观察版本，业务归属待确认。若后来核实周期，应形成关联或修订，而不是把旧记录复制到新目录同时保留两份有效数据。相同键的新内容也要按版本处理，不能让不同显示日期掩盖修订。

本文不支持完整交易日历、每周必有bar或时间戳就是收盘时刻的承诺。夏令时、特殊会话和数据缺口需要各自核查。把显示时间与研究身份分开，是避免错年和重复归档的基础，而不是跨市场结果可以直接相加的许可。

##### 6. FAQ

**Q：1. 既然timestamp唯一，为何还要业务键？**

**A：** 时间戳帮助定位瞬间，业务键表达证券、周期、范围和口径；周线标签尚需核实其含义。

**Q：2. 一年最后一周归属能自行定义吗？**

**A：** 可以有明确研究政策，但要标注并保持一致，不能把本地政策冒充接口或交易所规则。

**Q：3. 没有周线能用日线随手补一条吗？**

**A：** 那是另一项聚合算法，需要完整会话与OHLC合同，不能悄悄冒充接口周线。

##### 7. 小结

日期显示服务阅读，业务归属服务研究。让它们独立保存，跨年就不再自动制造另一份历史。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-23_1300_D_csdn -->
#### CSDN

来源：Sheet2 第266行｜港股或美股当前分时查询为什么先做当日验权，不直接承诺某一天历史分钟？

标题：港美当日分时与历史分钟分开：先验意图、权限和实际日期

摘要：方法接受港美代码不等于任意日期可回放，旧日期意图不得自动改查当日行情。

正文：

**一句话回答：** 先验证当前账户实际权限与返回日期；当日分时方法没有日期参数，不能拿今天的响应回答某个历史日的问题。

##### 1. 能传入代码不等于完成了能力核实

一个函数接受00700.HK或AAPL.US字符串，只说明客户端可以构造请求。是否有账户权限、该市场当前是否有数据、返回属于哪一天，还需要真实响应与文档合同。更不能因为看见当日分时就推导任意日期历史分钟也可查。

工具应该先保存查询意图：用户要哪个市场、哪一天、哪个周期。若意图是旧日期，而选用的方法只有当日范围，应直接拒绝这条路，不把日期删掉继续查询。否则返回虽然有数字，却回答了另一个问题。

##### 2. 按核实版本调用真实存在的方法

所读QuantDash 0.1.0的klines.intraday接受symbol、period、count与to_dataframe，没有历史日期、起止时间或adjust参数。方法说明是当日可用分钟数据，不能扩写成所有账户港美覆盖保证。下面仅展示错误分类和调用路径，需先配置quantdash与环境密钥。

```python
import os
from quantdash import QuantDash

def observe_today(symbol):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    try:
        data = qd.klines.intraday(symbol, period="1m")
        return {"http_status":200, "data":data}
    except Exception as exc:
        return {"http_status":getattr(exc,"status_code",None), "data":None,
                "error_type":type(exc).__name__}
# 无日期、start_time或adjust参数；不输出可能含敏感信息的完整异常。
```

403只能说明这次请求遭到权限拒绝，不能自动推出市场永久不支持；未知错误也不该被吞成空行情。用HTTP状态和错误类型记录即可，不把凭证或完整环境写进日志。历史查询是另一份能力合同，本例不对港美历史分钟作保证。

##### 3. 三道本地检查各司其职

|检查|回答的问题|不回答的问题|
|---|---|---|
|意图日期|是否适合当日方法|账户能否读行情|
|响应权限|本次是否获准|所有证券与所有时间覆盖|
|实际市场日期|收到的数据属于哪些日|是否全时段完整、已闭合|

香港与纽约有不同时区，不能统一用上海日期判断美股会话。expected_current_day应来自已确认的业务时间政策，返回timestamp转换后的日期仍需核对；客户端本地日期不替服务端“当日”定义作证。跨午夜会话需要更完整的会话合同，不能只用日期相等处理全部场景。

##### 4. 完整的意图和日期护栏

```python
from datetime import datetime, date
from zoneinfo import ZoneInfo

ZONES = {"HK":"Asia/Hong_Kong", "US":"America/New_York"}
def assess(symbol, requested_day, expected_current_day, http_status, data):
    region = symbol.rsplit(".",1)[-1]
    if region not in ZONES:
        return {"status":"unsupported_local_scope"}
    if requested_day != expected_current_day:
        return {"status":"historical_intent_rejected"}
    if http_status == 403:
        return {"status":"permission_denied", "actual_dates":[]}
    if http_status != 200 or data is None:
        return {"status":"unknown", "actual_dates":[]}
    days = sorted({datetime.fromtimestamp(ts/1000,ZoneInfo(ZONES[region])).date()
                   for ts in data.get("timestamp",[])})
    return {"status":"candidate_date_matched" if days == [requested_day] else "date_unverified",
            "actual_dates":[d.isoformat() for d in days]}

# 合成响应，只验证意图与返回日期；没有执行真实港美查询。
day = date(2026,12,18)
ts = int(datetime.fromisoformat("2026-12-18T10:00:00+08:00").timestamp()*1000)
a = assess("00700.HK",day,day,200,{"timestamp":[ts]})
b = assess("AAPL.US",day,day,403,None)
c = assess("00700.HK",date(2026,12,17),day,200,{"timestamp":[ts]})
assert a["status"] == "candidate_date_matched"
assert b["status"] == "permission_denied"
assert c["status"] == "historical_intent_rejected"
print(a,b,c)
```

第一组只表示合成返回日期匹配，不等于完整性或真实权限通过。第二组明确拒绝权限，第三组在旧日期意图上停止，不自动查询替代报价。实际系统应在网络请求前先执行意图门禁；这里把分类集中展示，便于逐项观察状态。

##### 5. 把未经核实的部分留在结果中

报告可列出请求意图、调用方法、HTTP状态、数据实际日期、首尾时间和核查范围。尚未验证的市场覆盖写成未验证，不用代码示例当套餐证明。空数据也可能来自时段、权限或范围，需要独立排查，不能立即标为休市。

本文不支持任意港美历史分钟回放、全会话覆盖或实时延迟承诺，也没有执行实际验权。要做历史分钟研究，应重新核实相应历史接口的市场、日期和账户条件；不能通过切换方法后隐藏条件，给用户一个看似成功的错误答案。

##### 6. FAQ

**Q：1. 当日方法能传昨天日期吗？**

**A：** 所核对签名没有该参数。旧日期应走另经核实的历史能力，不能给当日方法虚构日期参数。

**Q：2. 港股请求403是否就换美股试？**

**A：** 先保留原意图与权限错误。其他市场是独立请求，不能用它的成功填补原市场答案。

**Q：3. 日期匹配就算数据完整吗？**

**A：** 不算，还需范围、会话、字段及闭合等检查，本例仅验证日期归属。

##### 7. 小结

方法、权限和日期分别核查，旧日期不降级为今天。回答范围与用户意图一致，比分时表里有数字更重要。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-23_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第253行｜跨市场存股票日线时，为什么不该用 region 代替完整市场标识？

标题：跨市场日线存储别用region作主键：完整代码、口径与元数据分层

摘要：区域标签用于分析汇总，证券身份与价格观察仍按完整代码和日期保留。

正文：

**一句话回答：** region适合分组，不足以标识证券；存储键应保留完整symbol及价格口径，exchange和type作为有时点的元数据关联。

##### 1. 区域聚合不该发生在输入层

把CN、US、HK当成数据身份，会让同区域的不同证券互相覆盖。即使保留数字裸码，同一串字符在不同交易所也可能指向不同对象。再将ETF和股票都归到“某地区”，资产类型也会失去区别。

应先保存最细的输入身份，再在查询或报表层做region汇总。聚合结果可以只显示地区，但必须能追溯到参与的证券代码与观察。不能为了表格整齐，先把原始层压成三行再希望以后恢复细节。

##### 2. 用实际接口字段建立关联

QuantDash的instruments.get传列表时返回元数据列表，包含symbol、region、exchange、type等字段；日线batch按证券返回数据。下面固定周期和复权，展示两层读取关系。真实执行还需要环境密钥、账户权限和日期范围检查。

```python
import os
from quantdash import QuantDash

def metadata_and_prices(symbols, end_ms):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    metadata = qd.instruments.get(symbols)
    prices = qd.klines.batch(symbols, period="1d", count=5,
        end_time=end_ms, adjust="none", to_dataframe=True, max_workers=1)
    return metadata, prices
# 按完整symbol关联，列表位置、region与简称都不替代证券身份。
```

必须按symbol关联，不依赖列表顺序，缺一项时不能让其他证券错位。exchange在所读模型中是字符串，其具体值需要实际证据；本文的合成TEST_SH等不会当作产品枚举。当前元数据也不是证券历史身份档案，观察时点应另存。

##### 3. 键、属性与分组各有职责

|信息|角色|是否可替代主键|
|---|---|---|
|完整symbol|当前输入证券标识|作为身份组成部分|
|日期、period、adjust|价格观察口径|需要共同保留|
|exchange、type|市场与资产属性|不能靠猜补齐|
|region|分析分组标签|不能独立标识证券|
|观察版本|修订追溯|跨版本需有政策|

示例键不包含版本，因此同键重复直接拒绝，实际存储应有版本表或显式冲突机制。不能同键最后写入就覆盖。type未知时价格仍可在未分类层保留，但不自动算进股票统计。

##### 4. 完整的存储和地区汇总示例

```python
from copy import deepcopy
from collections import defaultdict

def store_rows(observations, metadata):
    stored = {}
    for item in observations:
        row = deepcopy(item)
        key = (row["symbol"], row["day"], row["period"], row["adjust"])
        meta = metadata.get(row["symbol"])
        valid = meta is not None and meta.get("symbol") == row["symbol"]
        row["region"] = meta.get("region") if valid else None
        row["exchange"] = meta.get("exchange") if valid else None
        row["security_type"] = meta.get("type") if valid else None
        row["metadata_status"] = "known" if valid and all(
            row[k] is not None for k in ["region","exchange","security_type"]) else "unknown"
        if key in stored:
            raise ValueError("duplicate_key_requires_version_policy")
        stored[key] = row
    groups = defaultdict(list)
    for row in stored.values():
        groups[row["region"] or "unknown"].append(row["symbol"])
    return stored, dict(groups)

# 虚构代码X的裸码相同、地区相同但后缀不同；第三行缺证券类型。
obs = [dict(symbol=s, day="2026-12-18", period="1d", adjust="none", close=10)
       for s in ["X.SH","X.SZ","Y.HK"]]
meta = {s:dict(symbol=s,region=r,exchange=e,type=t) for s,r,e,t in
        [("X.SH","CN","TEST_SH","stock"),("X.SZ","CN","TEST_SZ","stock"),
         ("Y.HK","HK","TEST_HK",None)]}
rows, groups = store_rows(obs,meta)
assert len(rows) == 3 and len(groups["CN"]) == 2
assert rows[("Y.HK","2026-12-18","1d","none")]["metadata_status"] == "unknown"
print(groups)
```

三条人工记录全部保留，同裸码、同地区、不同后缀也不会覆盖。第三条缺type，metadata_status为unknown，地区仍可作为已知属性展示，证券类型统计则应将它留在未知组。groups保留成员代码，能够追溯CN两项来自谁，而不是只存一个数字2。

##### 5. 数据库之外还需元数据版本

如果同一代码之后换了公司、交易所或证券类型，当前symbol不足以证明跨全部历史是同一对象。应将外部身份沿革、生效区间和获知时间单独管理，不用今天的属性覆盖早期记录。数据库主键不能解决所有历史身份问题。

本文不支持从region推导交易时段、手数、币种或可下单规则，也不承诺各资产字段齐全相同。汇总时披露未知属性、缺日期及冲突记录，按授权保存输入和元数据，才能避免“统一接口”被误解成“所有证券完全同质”。

##### 6. FAQ

**Q：1. 用裸码加region够了吗？**

**A：** 未必。同区域内也有不同交易所和类型，完整代码及口径应保留，历史身份还要另核实。

**Q：2. type缺失就删除价格吗？**

**A：** 可保留价格与未知标签，避免数据丢失；依赖确认类型的统计应排除或单列。

**Q：3. region能否用来做报表总计？**

**A：** 可以作为分析维度，但聚合前应保留细项并说明币种、类型和口径，不能直接把不同单位相加。

##### 7. 小结

输入先保留证券与观察身份，汇总随后进行。地区、交易所和类型的已知与未知都可追溯，跨市场存储才不会被简单标签压平。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

### 第2篇 · 15:00

<!-- article:2026-12-23_1500_D_csdn -->
#### CSDN

来源：Sheet2 第270行｜美股盘前信号能不能和港股收盘报告合并？要先看报价来自哪一个时段

标题：美股快照能写成盘前信号吗？先核行情时间、时段证据与覆盖

摘要：亚洲报告中的美股数值可能来自较早观察，时间落入某个区间也不等于盘前成交已获证明。

正文：

**一句话回答：** 快照有价格不代表它是盘前成交；保留市场时间与陈旧程度，时段或覆盖证据不足时不添加盘前标签。

##### 1. 同一张报告未必看到同一时段

亚洲时段生成报告时，港股可能有较新的观察，美股快照却可能来自更早的市场时点。如果只显示“最新价”，读者容易以为两边都在同一轮实时交易。报告生成时间并不能替代每条行情自己的timestamp。

应先明确报告比较的是价格观察，还是某一交易阶段的信号。后者还需要阶段定义、接口覆盖和实际字段证据。不能看到AAPL.US有数字，就自动把它写成盘前；周末与特殊会话也不适合靠固定时差猜测。

##### 2. 实际字段能说明到哪一步

QuantDash快照的所读结构含symbol、region、timestamp及价格等字段。以下查询框架保留接口时间，真实运行前需安装quantdash、配置环境密钥和确认账户权限。本任务没有执行这段代码。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
rows = qd.quotes.get(symbols=["AAPL.US", "00700.HK"])
for r in rows:
    print(r["symbol"], r["timestamp"], r["last_price"])
# 只读取快照与时间，不从region或存在数值推断盘前成交。
```

timestamp按毫秒读取，再按纽约或香港时区显示。这个步骤只解释时间，不证明该观察来自逐笔成交、盘前或盘后服务。模型字段及客户端转换没有为本文提供已经核实的盘前成交标志，不能从时间戳直接增加这个含义。

##### 3. 时间窗口与行情语义分列

|输出|含义|限制|
|---|---|---|
|event_market_time|接口时间转换为市场时区|不是自动确认交易阶段|
|age_seconds|相对报告时刻的时差|不是服务延迟承诺|
|timestamp_window|已核实区间的时间关联|仍非成交语义证明|
|premarket_trade_confirmed|本例始终False|缺少独立覆盖及成交证据|

外部时段资料应有市场、日期、时区和版本，不以一个每天固定小时区间替代所有会话。陈旧阈值也属于本地展示规则，超过阈值不等于接口失败；负时差则提示时间合同或时钟需要核查。

##### 4. 完整的两市场时间检查

```python
from datetime import datetime
from zoneinfo import ZoneInfo

ZONES = {"US":"America/New_York", "HK":"Asia/Hong_Kong"}
def inspect_quote(quote, report_time, verified_intervals=None, max_age_seconds=1800):
    if report_time.tzinfo is None or max_age_seconds < 0:
        raise ValueError("invalid_report_time_or_age_policy")
    zone = ZoneInfo(ZONES[quote["symbol"].rsplit(".",1)[-1]])
    event = datetime.fromtimestamp(quote["timestamp"]/1000,zone)
    age = (report_time-event).total_seconds()
    windows = [label for a,b,label,proof in (verified_intervals or []) if proof and a <= event < b]
    return {"symbol":quote["symbol"], "event_market_time":event.isoformat(),
            "report_time":report_time.isoformat(), "age_seconds":age,
            "time_status":"future_time" if age < 0 else "older_snapshot" if age > max_age_seconds else "within_local_age_limit",
            "timestamp_window":windows[0] if len(windows)==1 else "unknown",
            "premarket_trade_confirmed":False}

# 人工时间点与价格，无真实行情；阈值是本地演示参数。
now = datetime.fromisoformat("2026-12-18T10:00:00+08:00")
def ms(s):
    return int(datetime.fromisoformat(s).timestamp()*1000)
a = inspect_quote(dict(symbol="AAPL.US",timestamp=ms("2026-12-17T16:00:00-05:00")),now)
b = inspect_quote(dict(symbol="00700.HK",timestamp=ms("2026-12-18T09:59:00+08:00")),now)
assert a["time_status"] == "older_snapshot" and b["time_status"] == "within_local_age_limit"
assert a["timestamp_window"] == b["timestamp_window"] == "unknown"
assert not a["premarket_trade_confirmed"] and not b["premarket_trade_confirmed"]
print(a,b)
```

两个合成时间放进同一个报告，纽约观察较旧、香港观察较近，但都没有被命名为盘前。verified_intervals可用于已经核实的时间关联，不能靠调用方随手填一个标签就证明行情覆盖。例子没有真实价格，也没有对任何实际交易日时段作声明。

##### 5. 避免把未知标签传播到信号

展示可写“某市场时间的快照”或“时间归属待确认”，并保留报告时刻、数据时刻和资料版本。若下游明确需要盘前成交，应要求独立的覆盖与字段合同，不满足就拒绝消费，而不是用旧常规快照补位。

本文不支持盘前盘后覆盖、固定更新延迟或实时交易能力保证，也不把两个市场报告合并视为可直接比较的信号。价格、时段和观察时点各有证据，汇总时不删除这些差别，才能让读者知道自己实际看到了什么。

##### 6. FAQ

**Q：1. 时间在盘前区间内就算盘前成交吗？**

**A：** 还需要接口覆盖及字段语义证明，时间关联不能替代成交类型证据。

**Q：2. 陈旧快照是否就没有研究价值？**

**A：** 可在明确时点下展示，但不能冒充当前阶段输入；是否可用取决于研究问题和本地规则。

**Q：3. 为何不直接写最新价？**

**A：** “最新”容易让人误解同步时效，应同时显示数据时刻与报告时刻，必要时标明较早观察。

##### 7. 小结

让快照时间先可见，让时段标签依证据出现。缺少盘前语义就不生成盘前信号，跨市场报告才不会混淆观察阶段。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-23_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第257行｜港股有行情，为什么我的港股通观察表还要标‘通道状态待确认’？

标题：港股有行情不等于港股通可交易：市场观察与通道日历分开

摘要：行情快照、通道交易日、交收日期和账户标的资格分别核实，缺失不互相补位。

正文：

**一句话回答：** 港股快照成功只证明这次取得了行情观察；港股通日期、交收安排、标的及账户权限还需要各自独立证据。

##### 1. 两个状态常被一个绿色图标混淆

看板更新成功，程序便把“港股通可交易”也标成绿色。这个推断越过了多个条件：有市场行情、通道日期安排、交收日条件、标的资格和账户权限不是同一件事。一个条件有证据，不能替另一个填空。

报告应先拆开市场观察状态和通道资料状态。即使通道日期已确认，也不意味着行情账户有读取权限；即使价格存在，也不意味着经纪商允许当前账户下单。本文只做状态表达，不进行交易可行性判断。

##### 2. 行情调用只负责这一条证据

下面的QuantDash快照函数读取指定港股的授权响应，真实执行前需安装quantdash并配置环境密钥。它没有执行任何委托，也没有在本任务访问真实行情。错误只记录状态与类型，不输出完整凭证信息。

```python
import os
from quantdash import QuantDash

def observe_hk(symbol):
    qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
    try:
        return {"http_status":200, "quotes":qd.quotes.get(symbols=[symbol])}
    except Exception as exc:
        return {"http_status":getattr(exc,"status_code",None), "quotes":[],
                "error_type":type(exc).__name__}
# 只观察行情响应；通道交易与交收日期来自独立核实资料。
```

symbol和timestamp可用于确认返回对象与观察时点，但需要另核实日期与时效，不能拿一条旧快照当作今天市场状态。所读快照结构没有为本文提供港股通账户或通道状态字段，不从region="HK"增加这些结论。

##### 3. 独立资料按用途分别绑定

|维度|资料与状态|
|---|---|
|行情读取|有观察、权限拒绝或未知|
|通道交易日期|外部交易日历的适用日期与证据|
|交收日期|独立交收安排及版本|
|标的资格|适用标的清单及生效范围，本文未核实|
|账户权限|经纪商确认，本文未核实|

本例日历字段是自建结构，不假装交易所文件原本就使用这些字段。应将核实资料转成带source_id、日期和状态的记录，并保留资料本体与版本。本次没有取得指定公开日历正文，因此不声明任何真实日期的通道安排。

##### 4. 完整的两种缺项夹具

```python
def report(symbol, day, quote_result, calendars):
    quotes = [q for q in quote_result.get("quotes",[]) if q.get("symbol") == symbol]
    market = "permission_denied" if quote_result.get("http_status") == 403 else (
             "quote_observed" if quote_result.get("http_status") == 200 and quotes else "unknown")
    states = {}
    evidence = {}
    for kind in ["trading", "settlement"]:
        entry = calendars.get((kind,day))
        valid = entry is not None and entry.get("day") == day and entry.get("source_id")
        states[kind] = entry["state"] if valid and entry.get("state") in {"yes","no"} else "unknown"
        evidence[kind] = entry.get("source_id") if valid else None
    return {"symbol":symbol, "day":day, "market_data_state":market,
            "quote_timestamp":quotes[0].get("timestamp") if quotes else None,
            "channel_date_states":states, "calendar_evidence":evidence,
            "account_order_permission":None, "symbol_channel_eligibility":None}

# 人工日历结构与响应字段片段，不含真实价格或真实通道日安排。
day = "2026-12-18"
a = report("00700.HK",day,{"http_status":200,"quotes":[{"symbol":"00700.HK","timestamp":1000}]},{})
c = {(k,day):dict(day=day,state="yes",source_id="synthetic-"+k)
     for k in ["trading","settlement"]}
b = report("00700.HK",day,{"http_status":403,"quotes":[]},c)
assert a["market_data_state"] == "quote_observed"
assert set(a["channel_date_states"].values()) == {"unknown"}
assert b["market_data_state"] == "permission_denied"
assert set(b["channel_date_states"].values()) == {"yes"}
assert a["account_order_permission"] is b["account_order_permission"] is None
print(a,b)
```

第一组有合成行情字段片段、无通道资料，日期状态仍未知；第二组有两种合成日历、行情权限拒绝，两边也不互补。交易日期和交收日期分别保存，代码不根据一个yes自动推断可交易；账户权限与标的资格始终留空。夹具不含真实价格或现行安排。

##### 5. 让未知保持它原来的含义

通道资料缺失时，可以继续展示获准的快照，但旁边明确“日期状态待确认”。资料说yes时也不将行情权限拒绝改成可用。若要给出交易相关结论，需要另行核实适用规则、日期、账户和标的，不能由这张研究表代替经纪商确认。

本文不支持任何账户、标的或当天可下单的保证，也不提供真实通道状态服务实测。交易与交收日历之间如何共同影响业务，还需依据对应规则解释，不能简单用两个布尔值与运算发布结论。状态分层能减少误读，不会自动补齐缺少的业务能力。

##### 6. FAQ

**Q：1. 拿到港股价格就说明港股通开通了吗？**

**A：** 不能，行情读取与通道账户权限是独立条件，需向相应资料和经纪商分别核实。

**Q：2. 日历资料齐全却拿不到行情怎么办？**

**A：** 保留日历证据和行情权限错误，不能用日期状态替代价格或读取权限。

**Q：3. 表里为什么没有can_trade=True？**

**A：** 这份分析没有完整交易权限、标的资格与通道规则证据，不能给出可下单结论。

##### 7. 小结

行情、交易日期、交收安排与账户资格分层记录。缺证不互相填补，研究表才不会把一次更新成功变成未经核实的交易许可。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---
