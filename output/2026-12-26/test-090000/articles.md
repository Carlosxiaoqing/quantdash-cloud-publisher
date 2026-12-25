# QuantDash 2026-12-26 文章合稿

时区：Asia/Shanghai；共11篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · test-090000

<!-- article:2026-12-26_test-090000_A_csdn -->
#### CSDN

来源：Sheet2 第312行｜自选股一天上涨，究竟是多数标的上涨还是少数大涨拉动？

标题：用 Python 给自选股做涨跌分布表：均值、中位数和剔除最高项

摘要：固定开盘前的自选名单，用同一时点的有效报价计算等权涨幅，再并列中位数、涨跌家数与剔除最高项的均值，识别少数样本的牵引。

正文：

**一句话回答：** 固定开盘前的自选名单，用同一时点的有效报价计算等权涨幅，再并列中位数、涨跌家数与剔除最高项的均值，识别少数样本的牵引。

##### 1. 先把统计分母写在表头

五只自选股只收回四条有效快照，其中一只涨百分之十，其余分别下跌百分之一、二、一。四条加总再除以四得到正百分之一点五。把第五只按平盘填进去会得到另一个均值，还会多报一只平盘股。应该同时保留计划数、有效数和缺少的代码。

| 输出|本例结果|解释 |
| --- | --- | --- |
| 等权均值|1.5%|每个有效样本权重相等 |
| 中位数|-1%|中间两项的平均 |
| 上涨下跌平盘|1、3、0|不含缺报 |
| 去掉 A|约 -1.33%|对最大项敏感 |

##### 2. 用 Python 复现关键步骤

函数按完整代码去重，以十进制字符串模拟最新价和昨收。先排除无效分母，再做横截面统计。并列最高时按排好序的代码只移除第一只，保留被移除者的身份。若只剩一条有效观测，剔除后不返回虚假的零收益。

```python
from statistics import mean, median
from decimal import Decimal as D

def breadth(pool, prices):
    delta, missing = {}, []
    for s in sorted(set(pool)):
        if s not in prices:
            missing.append(s)
            continue
        last, prev = map(D, prices[s])
        if not (last.is_finite() and prev.is_finite() and min(last, prev) > 0):
            missing.append(s)
            continue
        delta[s] = 100 * (last / prev - 1)
    if not delta:
        return {"missing": missing}
    largest = max(delta, key=delta.get)
    rest = [x for s, x in delta.items() if s != largest]
    x = list(delta.values())
    return dict(avg=mean(x), mid=median(x), up=sum(v > 0 for v in x),
                down=sum(v < 0 for v in x), flat=x.count(0), missing=missing,
                excluded=largest, without=mean(rest) if rest else None)

print(breadth("ABCDE", {"A": ("110", "100"), "B": ("99", "100"),
                        "C": ("98", "100"), "D": ("99", "100")}))
```

##### 3. 接到获权数据源

真实数据先用单标的核验字段，再以 symbols 传入固定名单。下方 list 只演示两个代码，实际应替换为当天冻结版本。把每行 last_price 和 prev_close 转为字符串传给函数之前，核对毫秒 timestamp 与交易日。整池调用需要另行授权，不能让它偷偷替换自选股范围。

```python
from quantdash import QuantDash

def read(scope):
    qd = QuantDash()
    if scope == "daily":
        return qd.klines.get("600519.SH", period="1d", count=1, adjust="none")
    if scope == "one":
        return qd.quotes.get(symbols=["600519.SH"])
    if scope == "list":
        return qd.quotes.get(symbols=["600519.SH", "000001.SZ"])
    if scope == "pool":
        return qd.quotes.get(universes="CN_Stock")
    raise ValueError(scope)
```

##### 4. 适用范围与排查顺序

这个指标不代表指数涨幅或账户盈亏。还要检查停牌股的旧报价、除权参考价和同一代码的重复记录。若不同来源的昨收定义不一致，就按来源分组统计。把时点落后的样本排除后应重新报告覆盖率。

##### 5. FAQ

**Q：1. 剔除最大项是不是在删掉真实信息？**

**A：** 完整均值必须保留。移除一项只做敏感性诊断，并在旁边标明代码及剩余样本量。

**Q：2. 为什么不用涨幅总和表示组合表现？**

**A：** 同一篮子增加样本会改变求和尺度。真实组合还涉及持仓数量、权重、成本和现金，等权结果只描述这个截面。

##### 6. 小结

验收时核对涨跌平三类之和等于有效数，再确认有效数和缺失数之和等于计划数。这样读者能复原每一个百分比的分母。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_test-090000_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第294行｜为何开发机能查行情，放进容器就提示证书错误？

标题：容器内查询股票行情报证书错误：把 TLS 握手和密钥验证分开

摘要：在出现错误的容器内用无凭证握手核对主机名、系统时间和信任链，再走相同获准网络路径测试带密钥的单标的请求。

正文：

**一句话回答：** 在出现错误的容器内用无凭证握手核对主机名、系统时间和信任链，再走相同获准网络路径测试带密钥的单标的请求。

##### 1. 从失败的位置决定检查顺序

开发机通过并不能证明精简镜像也装了同一套根证书。更隐蔽的差异在出口：宿主机由公司代理签发内网证书，容器使用独立的信任库。先记录镜像版本、解释器与实际出口策略，再对照报错阶段。TLS 没有完成时，改股票代码或更换密钥都解决不了握手失败。

| 现象|先核对|保留的证据 |
| --- | --- | --- |
| 域名解析失败|容器 DNS|异常类别 |
| 证书未生效|UTC 与有效期|可信时间偏差 |
| 未知签发者|CA 包与授权代理|校验错误号 |
| HTTP 拒绝|凭证及权限|脱敏状态码 |

##### 2. 在隔离环境验证处理逻辑

这段诊断只为允许直连的环境设计，不带 API Key，也不发送 HTTP 请求。若必须经代理，使用运维批准的代理连接诊断工具在相同路径检查，不能为了比对而绕开代理。默认 CA 路径存在只是线索，握手结果才说明当前目标能否通过校验。

```python
import socket
import ssl
from datetime import datetime, timezone

host = "api.quantdash.net"
print("UTC", datetime.now(timezone.utc).isoformat())
paths = ssl.get_default_verify_paths()
print("default CA available", bool(paths.cafile), bool(paths.capath))
ctx = ssl.create_default_context()
try:
    with socket.create_connection((host, 443), timeout=5) as raw:
        with ctx.wrap_socket(raw, server_hostname=host) as sock:
            print(sock.version(), sock.getpeercert().get("notAfter"))
except ssl.SSLCertVerificationError as exc:
    print("TLS verification failed", exc.verify_code, exc.verify_message)
except OSError as exc:
    print("transport", type(exc).__name__)
```

##### 3. 服务端取数与异常处理

握手通过后在获权后端执行下方单次调用。SDK 的短列表可走 GET /v1/quotes，参数为 symbols=600519.SH，凭证通过 X-API-Key 请求头发送。把密钥作为运行期机密注入 QUANTDASH_API_KEY，避免放入镜像层。不要把完整请求、代理地址或带凭证的异常内容写进工单。

```python
from quantdash import QuantDash

def sample():
    qd = QuantDash()
    return qd.quotes.get(symbols=["600519.SH"])
```

##### 4. 适用范围与排查顺序

标准库成功不代表业务客户端使用了相同证书集合。核对依赖锁文件与客户端信任设置，必要时用经过审查的基础镜像安装系统根证书，并按组织规定导入可信企业根。重建后既要验证正确主机成功，也要用本地错误主机名测试确认校验仍然生效。

##### 5. FAQ

**Q：1. 为什么不用关闭验证临时排障？**

**A：** 那会失去对服务端身份的检查，带密钥调用尤其危险。无凭证握手已经能提供校验错误和证书期限线索。

**Q：2. 打包时成功，启动后失败呢？**

**A：** 构建与运行时可能采用不同阶段的基础镜像，也可能在启动时挂载了新的证书目录。检查最终运行容器里的解释器和挂载。

##### 6. 小结

把无凭证握手与授权查询作为两个独立检查项。前者失败先修环境，后者失败再按状态码排查服务层，避免把两类问题混成一次重装。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_test-090000_A_zhihu -->
#### 知乎

来源：Sheet2 第312行｜自选股一天上涨，究竟是多数标的上涨还是少数大涨拉动？

标题：自选股平均涨了，怎么打开列表看见的却大多是绿的？

摘要：平均涨幅反映变化的大小，涨跌家数反映方向的分布。一只涨得足够多的股票，完全可以盖过另外三只的小幅下跌。

正文：

**一句话回答：** 平均涨幅反映变化的大小，涨跌家数反映方向的分布。一只涨得足够多的股票，完全可以盖过另外三只的小幅下跌。

##### 1. 把四个数字从小到大排一遍

想象你的五只自选股里有一只暂时没有报价。剩下四只的涨跌幅依次为负二、负一、负一、正十，单位都是百分点。看队伍中间，两只都跌了百分之一。看总和，正十把负四盖了过去。你眼睛看到的大多数股票和软件算出的平均值可以同时成立。

| 想知道的事|优先看|容易漏掉的条件 |
| --- | --- | --- |
| 多数股票涨了吗|涨跌数量|有没有缺报 |
| 中间位置如何|中位数|平盘也占位置 |
| 谁影响最大|移除最大项再算|必须保留完整值 |

##### 2. 哪些信息能从接口中得到

如果你能在获权环境查询，先用 one 看一只股票的最新价、昨收和时间，再选择 list 读取两只。名单是你自己给出的，与服务端定义的整个市场池并非同一个研究对象。代码保留两种入口，方便检查范围；没有市场池权限时不要调用 pool。

```python
from quantdash import QuantDash

def read(scope):
    qd = QuantDash()
    if scope == "daily":
        return qd.klines.get("600519.SH", period="1d", count=1, adjust="none")
    if scope == "one":
        return qd.quotes.get(symbols=["600519.SH"])
    if scope == "list":
        return qd.quotes.get(symbols=["600519.SH", "000001.SZ"])
    if scope == "pool":
        return qd.quotes.get(universes="CN_Stock")
    raise ValueError(scope)
```

##### 3. 把判断放进一个小实验

用一份虚构的五只股票名单试算。字母 E 故意不给价格。把 A 的 110 改成 103，观察哪些结果翻了方向，哪些没有改变。你会发现，即使家数和中位数相同，平均数也可以从正变负。

```python
from statistics import mean, median
from decimal import Decimal as D

def breadth(pool, prices):
    delta, missing = {}, []
    for s in sorted(set(pool)):
        if s not in prices:
            missing.append(s)
            continue
        last, prev = map(D, prices[s])
        if not (last.is_finite() and prev.is_finite() and min(last, prev) > 0):
            missing.append(s)
            continue
        delta[s] = 100 * (last / prev - 1)
    if not delta:
        return {"missing": missing}
    largest = max(delta, key=delta.get)
    rest = [x for s, x in delta.items() if s != largest]
    x = list(delta.values())
    return dict(avg=mean(x), mid=median(x), up=sum(v > 0 for v in x),
                down=sum(v < 0 for v in x), flat=x.count(0), missing=missing,
                excluded=largest, without=mean(rest) if rest else None)

print(breadth("ABCDE", {"A": ("110", "100"), "B": ("99", "100"),
                        "C": ("98", "100"), "D": ("99", "100")}))
```

##### 4. 适用范围与排查顺序

这组算术仅适用于同一比较基准和有效样本。如果失联的那一只后来恢复了，前后两次平均数的成员已经不同。可以同时列一列共同的四只和恢复后的五只，把样本变化与价格变化拆开。别据此推断大盘，也不要把等权数字当成实有持仓收益。

##### 5. FAQ

**Q：1. 最大的那一只正好是我的重仓股呢？**

**A：** 那就另外按期初实际权重算贡献。这里删去它是为了看榜单是否依赖单个样本，无法代替持仓分析。

**Q：2. 缺报价的股票为什么不算作没涨没跌？**

**A：** 平盘需要观察到可比较的价格。没有收到数据只说明暂时不知道，可能是停牌、权限或连接问题。

##### 6. 小结

下次看自选列表，可以先读“计划五只，有效四只，一涨三跌”，然后再读平均涨幅。短短一行就能避免把均值误读成多数。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## B组

### 第1篇 · test-090000

<!-- article:2026-12-26_test-090000_B_csdn -->
#### CSDN

来源：Sheet2 第313行｜自选股拖进 CSV 后 000001 成了 1，哪些代码可以安全修复？

标题：CSV 股票代码丢失前导零：用字段约束生成候选，再校验市场

摘要：先按文本读入并保存原值，只对已知六位股票代码且交易所明确的记录补零，经过元数据核对和人工确认再取行情。

正文：

**一句话回答：** 先按文本读入并保存原值，只对已知六位股票代码且交易所明确的记录补零，经过元数据核对和人工确认再取行情。

##### 1. 给自动修复划定一个足够窄的范围

从 Excel 复制后，单元格可能显示六位，导出的 CSV 却只剩一位。若先用浮点读入，之后连 1 和 1.0 的差别都抹掉了。导入程序应保留文件、行号与原始字符串。交易所和品种来自可信的导出约定，不能根据价格或名称相似度反推。

| 输入|已知条件|动作 |
| --- | --- | --- |
| 000001|深圳股票六位|保留原值 |
| 1|深圳股票六位|生成 000001.SZ 候选 |
| 1.0|数值转换过程不明|转人工 |
| 00001|香港证券|交给对应市场规则 |

##### 2. 用 Python 复现关键步骤

示例用 csv.DictReader 默认的文本读取方式，显式判断 ASCII 数字和长度。前两条会指向同一个候选，原始行却必须分别保留。第三条缺少市场，第四条存在小数点，第五条属于其他规则，都不能进入自动补位。

```python
import csv
from io import StringIO

def normalize(text):
    for row in csv.DictReader(StringIO(text)):
        value = row["code"].strip()
        suffix = row["exchange"].strip()
        explicit = row["schema"] == "cn_stock_6"
        digits = value.isascii() and value.isdigit()
        if explicit and suffix in {"SH", "SZ"} and digits and 1 <= len(value) <= 6:
            yield value, value.zfill(6) + "." + suffix, "candidate"
        else:
            yield value, None, "manual"

sample = """code,exchange,schema
000001,SZ,cn_stock_6
1,SZ,cn_stock_6
1,,
1.0,SZ,cn_stock_6
00001,HK,hk_stock
"""
for item in normalize(sample):
    print(item)
```

##### 3. 接到获权数据源

把去重后的候选交给配置了密钥的后端。用空的 confirmed 先查元数据，对照地区 CN、品种 stock、交易所与导入文件的对应关系。确认后再传回选中集合，按完整 symbol 回填报价。若一条报价缺失，在两条原始行上都保留缺失原因。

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

这段规则仅适用于有可靠列定义的沪深股票。长度正确不能证明上市身份，证券类别也可能与股票清单不一致。出现同一候选对应矛盾名称时，先隔离整组。保存映射表时显式写入文本格式，防止用户重新打开表格后再次丢零。

##### 5. FAQ

**Q：1. 能直接对整列用 zfill 吗？**

**A：** 它只处理字符串长度，无法验证代码所属市场，还可能保留符号或空格。先把格式和证券身份分开验。

**Q：2. 候选代码重复要删掉一条吗？**

**A：** 查询时可以合并，审计时保留所有原始行。若原表含不同账户或来源，删除会破坏各自的对应关系。

##### 6. 小结

把修复结果分为原值、候选、已确认和未返回四栏，比覆盖代码列更容易追查。下次换数据源时也能重跑映射，不必猜上一轮补了几个零。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_test-090000_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第295行｜监控程序一直显示在线，怎样发现它其实没完成过一轮扫描？

标题：行情扫描进程一直在线，如何发现它从没跑完过一轮？

摘要：分别记录进程心跳、成功取数和完成计算的时刻，再把轮次编号带到产物中，才能发现只更新心跳却一直交不出结果的任务。

正文：

**一句话回答：** 分别记录进程心跳、成功取数和完成计算的时刻，再把轮次编号带到产物中，才能发现只更新心跳却一直交不出结果的任务。

##### 1. 把监控点放到真正完成的位置

一个服务的定时线程每五秒更新存活时间，计算线程却可能在第一次读取后就等锁。若两个线程共用一个 last_ok，运维看到的一直是绿色。给每个任务分配单调递增的轮次，在取数通过业务校验后记一次，在计算结果可靠写入后再记一次。失败路径只更新失败计数。

| 信号|更新时间|可能遗漏的故障 |
| --- | --- | --- |
| beat|进程报告存活|工作线程卡死 |
| received|数据通过检查|后续计算异常 |
| computed|整轮输出完成|产物尚未被消费 |

##### 2. 在隔离环境验证处理逻辑

这里用进程内单调秒模拟四个时刻组合。第一行心跳过旧，第二行从未收到有效输入，第三行输入新鲜但结果已超期，最后一行三者都在允许范围。刻意用 None 表示从未成功，避免服务刚启动就把当前时间当成成功时刻。

```python
def diagnose(now, beat, received, computed):
    def old(stamp, threshold):
        return stamp is None or stamp > now or now - stamp > threshold
    if old(beat, 15):
        return "worker"
    if old(received, 45):
        return "feed"
    if old(computed, 90):
        return "calculate"
    return "healthy"

for stamps in [(70, 80, 80), (99, None, None),
               (99, 96, 5), (98, 95, 94)]:
    print(stamps, diagnose(100, *stamps))
```

##### 3. 服务端取数与异常处理

后端示例尝试读取一个授权标的。对 last_price、prev_close 及毫秒 timestamp 完成有效性检查后才能登记本次接收。多标的任务应校验本轮预期集合，单条成功不能替代整轮完成。源时间另存，避免不断读到同一份旧报价却仍然显示新鲜。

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

演示阈值仅适用于这个模拟节奏。按空闲期、正常扫描的高分位耗时和可接受延迟设上线门槛，启动宽限要有截止时间。跨主机不能直接比较进程单调时钟，改由监控端记录接收时刻并核对轮次。停市时将行情新鲜度与进程健康分开。

##### 5. FAQ

**Q：1. 如果没有股票触发提醒，这轮算完成吗？**

**A：** 有效名单全部计算完且写出零命中记录就算完成。命中数量和任务是否成功必须分成两列。

**Q：2. 为什么先报取数，再报计算？**

**A：** 下游可能因上游故障而一起过期。先标出最早的断点，保留其他信号，便于恢复后确认积压是否消退。

##### 6. 小结

让值班人员能直接回答最后完成的轮次、卡住的阶段和距今时长。再用暂停工作线程、模拟超时和阻塞写入分别验证告警是否落在对的位置。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_test-090000_B_zhihu -->
#### 知乎

来源：Sheet2 第313行｜自选股拖进 CSV 后 000001 成了 1，哪些代码可以安全修复？

标题：股票代码 000001 在 Excel 里变成 1，还能知道它原来是哪只吗？

摘要：单看一个数字无法恢复市场和品种。只有当原表明确说明交易所、证券类型和固定长度时，补回前导零才有可核对的依据。

正文：

**一句话回答：** 单看一个数字无法恢复市场和品种。只有当原表明确说明交易所、证券类型和固定长度时，补回前导零才有可核对的依据。

##### 1. 为什么一眼就能猜到的答案也可能错

你记得这是一张深圳股票清单，别人收到的却是一份混合市场文件。同一个数字可能来自不同宽度的编号，还可能是表格的序号。先用纯文本方式查看 CSV 里的字符，如果那里仍是六位，问题只在打开方式；如果文件里已经是 1，就要回到导出规则找证据。

| 手头证据|还能判断什么|下一步 |
| --- | --- | --- |
| 文本仍是六位|显示被改了|按文本重新导入 |
| 只剩一位但有列说明|可以提出候选|查看证券名称与市场 |
| 只有一列数字|信息不足|请提供原清单 |

##### 2. 哪些信息能从接口中得到

候选出现之后，先用元数据把名称、地区、品种和交易所摆到一起，不要急着看涨跌。后端函数只接收你提供的代码。第一次给空的确认列表，核对完再提交确实属于你的那些代码。即便证券身份已确认，行情也有可能暂时缺报。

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

下面模拟五行导出。第一行和第二行最终给出同一候选，但两者保留的原始文字不同。把第二行的交易所删除，程序会主动停下来。这个试验可以用来检查导入工具是否真的遵守你提供的列说明。

```python
import csv
from io import StringIO

def normalize(text):
    for row in csv.DictReader(StringIO(text)):
        value = row["code"].strip()
        suffix = row["exchange"].strip()
        explicit = row["schema"] == "cn_stock_6"
        digits = value.isascii() and value.isdigit()
        if explicit and suffix in {"SH", "SZ"} and digits and 1 <= len(value) <= 6:
            yield value, value.zfill(6) + "." + suffix, "candidate"
        else:
            yield value, None, "manual"

sample = """code,exchange,schema
000001,SZ,cn_stock_6
1,SZ,cn_stock_6
1,,
1.0,SZ,cn_stock_6
00001,HK,hk_stock
"""
for item in normalize(sample):
    print(item)
```

##### 4. 适用范围与排查顺序

查得到一个真实证券不代表它就是原表里的那一个。导入文件若来自多家券商，先按来源分别恢复列规则，再合并经确认的记录。出现名称不符、代码后缀不明、科学计数法或小数时，优先找导出前的文件。

##### 5. FAQ

**Q：1. 改一下 Excel 显示格式不就好了吗？**

**A：** 显示六个位置可以让数字看起来完整，却不会补回遗失的市场信息。另存为文本后再检查文件内容更可靠。

**Q：2. 我记得这只股票的价格，能据此认出来吗？**

**A：** 价格会变化，多个标的也可能同价。找历史对账单上的完整代码和证券名称，证据强得多。

##### 6. 小结

能恢复多少取决于文件还保留了什么。留一份未经修改的导出和一张修复对照表，遇到无法确认的行就暂停，比把整列变成漂亮的六位数更有用。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=zhihu)

---

## C组

### 第1篇 · test-090000

<!-- article:2026-12-26_test-090000_C_csdn -->
#### CSDN

来源：Sheet2 第314行｜AKShare 迁移前，如何在同一个 notebook 里保留两个入口？

标题：在 Jupyter 里并排保留 AKShare 和 QuantDash：只替换一个日线调用

摘要：用两个模块别名保存原函数和候选函数，限制到一个已结束的日线区间，外连接比较公共字段，最后重启内核验证切换能撤回。

正文：

**一句话回答：** 用两个模块别名保存原函数和候选函数，限制到一个已结束的日线区间，外连接比较公共字段，最后重启内核验证切换能撤回。

##### 1. 先排除笔记本里的隐式状态

上一个单元把 ak 指向替代模块，下一个单元还在调用原库的其他函数，这种错误往往要到内核重启才暴露。先在副本中搜索所有导入、别名赋值和 stock_zh_a_hist 调用。若已有 quantdash-migrate scan 的静态报告，把它当作候选清单，再检查动态别名和没有执行过的单元。

| 位置|保留的绑定|验收 |
| --- | --- | --- |
| 原模块|original|其他入口继续可用 |
| 候选模块|adapter|只查单股日线 |
| 对齐结果|日期外连接|保留单边缺行 |

##### 2. 用 Python 复现关键步骤

在安装并获权使用两端依赖的研究环境中定义函数，调用方显式传入最近一年内已结束的起止日期，格式为 YYYYMMDD。先以数个交易日运行。检查 _merge 的 left_only 与 right_only，再比较 both 行的四个价格。这里固定单股，换成多个代码时必须将代码也加入联接键。

```python
import akshare as original
from quantdash_akshare import daily as adapter

def compare(start, end):
    params = dict(symbol="000001", period="daily", start_date=start,
                  end_date=end, adjust="")
    old = original.stock_zh_a_hist
    alternative = adapter.stock_zh_a_hist_em
    left = old(**params)
    right = alternative(**params)
    assert original.stock_zh_a_hist is old
    fields = ["日期", "开盘", "收盘", "最高", "最低"]
    import pandas as pd
    def standard(frame):
        out = frame[fields].copy()
        out["日期"] = pd.to_datetime(out["日期"], errors="raise").dt.date
        if out.isna().any().any() or out["日期"].duplicated().any():
            raise ValueError("invalid daily rows")
        return out
    return standard(left).merge(standard(right), on="日期", how="outer",
                                suffixes=("_old", "_candidate"),
                                indicator=True, validate="one_to_one")
```

##### 3. 接到获权数据源

需要追查候选值时，下面是独立 SDK 对照入口。请把参数换成与样本一致的完整代码，再按上海交易日截取两端共同区间。示例取最近三十根，不能保证涵盖任意日期。原生表即使有量额，也不应把它们填进首版六列适配器的缺项中。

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

固定版本只支持已结束的单只 A 股不复权日线，跨度最多 366 个自然日。六列为日期、代码和开收高低。扩展 history 的行为未验证。原库版本若列名不同就显式映射，禁止在没有确认单位和复权方向的情况下自动比较。

##### 5. FAQ

**Q：1. 如何演练回退？**

**A：** 保留原模块导入，只把目标单元的调用切回 old。重启后按顺序执行所有单元，对照其他函数的来源模块及关键输出。

**Q：2. 两端日期都一致还需要比较什么？**

**A：** 按同一价格精度检查四价差异，记录容差和应用理由。空表不能因为没有差值就标成通过。

##### 6. 小结

一次迁移只让一个调用点发生变化。把公共列的差异表、两个包版本和重启后的运行顺序一起交付，回退时才有可用的参照。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [AKShare 适配器首版兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_test-090000_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第296行｜如何给浏览器版 pandas 配置缓存，让更新后不混用新旧运行包？

标题：浏览器版 pandas 更新后导入失败：用版本清单隔离新旧运行资源

摘要：给解释器、数据包和加载脚本绑定同一份版本清单，让旧标签页继续按旧清单取资源，新页面验证完整后再切换版本。

正文：

**一句话回答：** 给解释器、数据包和加载脚本绑定同一份版本清单，让旧标签页继续按旧清单取资源，新页面验证完整后再切换版本。

##### 1. 一个容易复现的混装场景

用户昨天打开练习页，还没有导入 pandas。今天部署后，他点运行，旧解释器才开始加载挂在固定地址上的新包。开发者在新窗口却始终看不到报错。复现时要保留旧窗口，并在升级后首次触发延迟导入。记录运行时版本与资源摘要，不要只截取最后一行异常。

| 对象|建议缓存策略|原因 |
| --- | --- | --- |
| 入口页面|重新验证|发现新清单 |
| 带内容摘要的资源|不可变长缓存|旧地址继续有效 |
| 服务工作线程|按版本分区|避免跨版本回退 |
| 用户行情|按授权单独处理|不进入公共静态缓存 |

##### 2. 在隔离环境验证处理逻辑

用 Python 字典模拟文件存储。两个版本的二进制内容都用短字节串代替。先发布旧版，再发新版，旧清单仍能解析旧包。试着删除旧版 pandas 的键，应该明确报缺失，而不是去新清单找同名资源。摘要只能校验内容，清单本身要由可信部署流程提供。

```python
import hashlib

def digest(content):
    return hashlib.sha256(content).hexdigest()

def publish(store, assets):
    manifest = {}
    for name, data in assets.items():
        key = digest(data)
        store[key] = data
        manifest[name] = key
    return manifest

def resolve(store, version):
    result = {}
    for name, key in version.items():
        data = store[key]
        if digest(data) != key:
            raise ValueError(name)
        result[name] = data
    return result

store = {}
old = publish(store, {"wasm": b"r1", "pandas": b"p1"})
new = publish(store, {"wasm": b"r2", "pandas": b"p2"})
print(resolve(store, old), resolve(store, new))
```

##### 3. 服务端取数与异常处理

行情数据和浏览器运行包的缓存策略要分开。量研台练习可先用模拟表验证导入与绘图；下方是有个人授权的可信 Python 后端独立读取日线的方式。不要把密钥打进网页静态包，也不要把图表已经显示的范围当成 SDK 新请求的结果。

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

这个实验不代表某个在线站点的实际部署。上线前核对解释器 ABI、轮子平台、依赖版本和跨域响应头。清单最后发布，旧资源保留到活跃会话退出或给出明确的刷新说明。离线缓存不完整时显示需要联网修复，避免新旧资源拼装。

##### 5. FAQ

**Q：1. 强制全部用户刷新可以解决吗？**

**A：** 会打断还没保存的计算。先允许导出本地内容，再提示切换，旧版本支持期内尽量保证已打开页面可用。

**Q：2. 为什么开发机总是正常？**

**A：** 开发服务常禁用缓存，且每次都从入口重载。保留旧标签页、开启普通缓存并延后第一次导入，才更接近故障条件。

##### 6. 小结

发布验收要保留两条路径：新窗口能加载新版本，旧窗口也能完成尚未发生的首次导入。两者通过后再清理过期资源。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-26_test-090000_C_zhihu -->
#### 知乎

来源：Sheet2 第314行｜AKShare 迁移前，如何在同一个 notebook 里保留两个入口？

标题：想试一个新行情入口，为什么最好别把 notebook 里的 ak 全换掉？

摘要：可以先把同一只股票的日线交给两个独立函数，保留原库的其他入口。检验迁移是否可靠，关键在于重启后还能比较，也还能切回去。

正文：

**一句话回答：** 可以先把同一只股票的日线交给两个独立函数，保留原库的其他入口。检验迁移是否可靠，关键在于重启后还能比较，也还能切回去。

##### 1. 一份笔记本里可能藏着三个版本的函数

你今天改了第一格的 import，却只运行了最后一格，内存里的旧对象仍在工作。旁边另一个函数可能早就通过 from import 保存了独立引用。屏幕上两张图很接近，连是不是从两个入口读出来的都无法确定。先列出入口，再把取数写成独立函数，问题会缩小很多。

| 想确认的事|最小动作|保留什么 |
| --- | --- | --- |
| 有没有改到别的地方|检查原库绑定|导入单元 |
| 两个来源是否相同|按日核对四价|差异清单 |
| 能否撤回|重启后只跑原路径|旧结果 |

##### 2. 哪些信息能从接口中得到

不妨先认识底层客户端：日线请求里的 none 明确使用不复权价格，返回表还可能包含成交量和金额。这和兼容层向老脚本承诺的六个字段是两件事。示例按条数取样，用它交叉核对时要先确认目标日期确实在样本中。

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

##### 3. 把判断放进一个小实验

如果准备亲手比较，可装好两套依赖并核对授权，传给 compare 两个已经过去的日期，例如同一周的周一和周五。第一遍只看哪些日期只在一边出现，第二遍再看共同日期的开收高低。函数只定义步骤，不自动请求行情。

```python
import akshare as original
from quantdash_akshare import daily as adapter

def compare(start, end):
    params = dict(symbol="000001", period="daily", start_date=start,
                  end_date=end, adjust="")
    old = original.stock_zh_a_hist
    alternative = adapter.stock_zh_a_hist_em
    left = old(**params)
    right = alternative(**params)
    assert original.stock_zh_a_hist is old
    fields = ["日期", "开盘", "收盘", "最高", "最低"]
    import pandas as pd
    def standard(frame):
        out = frame[fields].copy()
        out["日期"] = pd.to_datetime(out["日期"], errors="raise").dt.date
        if out.isna().any().any() or out["日期"].duplicated().any():
            raise ValueError("invalid daily rows")
        return out
    return standard(left).merge(standard(right), on="日期", how="outer",
                                suffixes=("_old", "_candidate"),
                                indicator=True, validate="one_to_one")
```

##### 4. 适用范围与排查顺序

首版适配器仅适用于已经结束的单股日线，不复权，日期跨度不超过 366 天。比较时把日期统一到上海市场，代码保留六位。旧研究若依赖复权收益或成交量，先保留原入口，不能假设另一个名叫 history 的扩展就能无缝接手。

##### 5. FAQ

**Q：1. 有扫描工具是不是可以直接批量替换？**

**A：** 扫描报告能帮助找到写在源文件里的调用。动态导入、其他单元保存的函数和未运行的分支，仍需自己清点。

**Q：2. 为什么要专门做一次回退？**

**A：** 这能暴露脚本是否悄悄依赖新表的列名或内存状态。删掉候选调用后，原分析应该可以从空内核重新完成。

##### 6. 小结

先在一小段历史上证明两个入口能独立运行，再决定哪些单元值得迁移。发现差异时，能留下原来的分析路径比一次替换多少行更重要。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [AKShare 适配器首版兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## D组

### 第1篇 · test-090000

<!-- article:2026-12-26_test-090000_D_csdn -->
#### CSDN

来源：Sheet2 第315行｜同一张图上跑策略和直接查 SDK，为什么拿到的行数不同？

标题：图表和 Python SDK 的日线行数不同：先打印两边独有的交易日

摘要：先冻结图表传入的实际数据，再把独立查询按上海交易日对齐。分别列出单边日期和共同区间，才能判断差异来自加载范围还是价格。

正文：

**一句话回答：** 先冻结图表传入的实际数据，再把独立查询按上海交易日对齐。分别列出单边日期和共同区间，才能判断差异来自加载范围还是价格。

##### 1. 两份同样长的序列也会错一整天

图上显示最近三十天，策略拿到的却可能还有预热段。另一边按条数发起请求，取数时当天的最后一根又可能刚刚出现。把两列直接按位置相减，看起来每天价格都变了。第一步应在指标计算之前保存数据副本，记录加载起止时刻以及是否包含尚未收完的日线。

| 维度|图表侧|查询侧 |
| --- | --- | --- |
| 来源|传入策略的实际表|独立 API 请求 |
| 范围|加载和预热区间|条数或起止时间 |
| 复权|记录当前选择|显式指定 none |
| 末根|是否完整|核实交易状态 |

##### 2. 用 Python 复现关键步骤

下面只依赖 pandas，四条模拟日线分成两个三行切片。第一天只在左边，最后一天只在右边，中间两天共享。把右侧某个共同日期的收盘价改掉，日期差集应保持不变，共同表则会显示差异。这能把行缺失与数值变更分离。

```python
import pandas as pd

def reconcile(left, right):
    def index(frame):
        df = frame.copy()
        dates = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df["day"] = dates.dt.tz_convert("Asia/Shanghai").dt.date
        if df.day.isna().any() or df.day.duplicated().any():
            raise ValueError("expected one daily bar per session")
        return df.set_index("day")["close"]
    a, b = index(left), index(right)
    common = a.index.intersection(b.index)
    return {"chart_only": list(a.index.difference(b.index)),
            "query_only": list(b.index.difference(a.index)),
            "paired": pd.concat([a.loc[common], b.loc[common]], axis=1,
                                keys=["chart", "query"])}

t = 1797897600000
example = pd.DataFrame({"timestamp": [t + i*86400000 for i in range(4)],
                        "close": [12, 13, 14, 15]})
print(reconcile(example.iloc[:3], example.iloc[1:]))
```

##### 3. 接到获权数据源

真实接入时先在量研台用模拟行情检查输入形状，确认图表侧 timestamp 已归一到毫秒，再将另一侧换成后端获权调用 bars 的结果。若实际字段是日期字符串，应按市场本地日期解析，不能把它直接强转为整数。count=30 指查询条数，不承诺和可见区域同长。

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

当前函数只支持单一标的日线。分钟数据按日期做唯一键会被当成重复。遇到空交集时先查标的、市场与单位；存在交集时再查停牌、复权方向、数据修订和指标预热丢行。量额单位不明就暂缓比较量额。

##### 5. FAQ

**Q：1. 为什么不直接把两边都截成最后二十行？**

**A：** 末日可能不同。先找共同且完整的交易日，再从共同索引中取最后二十个才有可比性。

**Q：2. 价格相等是否足以证明同一来源？**

**A：** 只能说所选行和所查字段相符。两次独立请求可能偶然给出相同结果，追溯来源还需要参数和时间记录。

##### 6. 小结

保留差集和共同表比保存两张图更有用。下一次回放时，可以先知道哪一天进入或离开窗口，再决定是否需要检查计算公式。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-26_test-090000_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第297行｜股票 API 里价格到底要用 Decimal 还是 float？

标题：股票 API 的价格怎样选类型：用 Decimal、浮点和整数价位做对照

摘要：阈值和价位合法性按明确的十进制规则或整数档位判断，向量研究可用浮点，展示舍入单独处理并保留原始输入。

正文：

**一句话回答：** 阈值和价位合法性按明确的十进制规则或整数档位判断，向量研究可用浮点，展示舍入单独处理并保留原始输入。

##### 1. 先想清楚程序要回答哪类问题

仪表盘显示 10.01 元，原始计算值却是 10.005。用户设了一条严格大于 10.005 的线。如果用已经格式化过的价格做触发，规则就被悄悄改了。建议把源值、判断值和展示值分开，日志里记下最小变动单位与采用的舍入模式。

| 场景|候选表示|注意事项 |
| --- | --- | --- |
| 研究矩阵|float|指定误差容限 |
| 价格档位|整数|先核对最小单位 |
| 十进制边界|Decimal|用可靠的十进制字符串构造 |
| 展示|格式化字符串|不要回流参与判断 |

##### 2. 在隔离环境验证处理逻辑

以下模拟同时演示累计、严格大于、价格档位和四舍五入。不同 Python 版本对浮点求和做过优化，不能把某个 sum 输出写死。单独看 0.1 加 0.2 的比较更能说明边界风险。档位假定为 0.05，10.05 对应 201 档，换成 10.03 就应报错。

```python
from decimal import Decimal as D, ROUND_HALF_UP, localcontext
from math import fsum

def ticks(price, step):
    if not price.is_finite() or step <= 0 or price % step != 0:
        raise ValueError("invalid tick")
    return int(price / step)

with localcontext() as ctx:
    ctx.prec = 28
    samples = ["0.10"] * 10
    values = [float(x) for x in samples]
    print(sum(values), fsum(values), sum(map(D, samples)))
    print(0.1 + 0.2 > 0.3, D("0.1") + D("0.2") > D("0.3"))
    print(ticks(D("10.05"), D("0.05")))
    print(D("10.005").quantize(D("0.01"), rounding=ROUND_HALF_UP))
```

##### 3. 服务端取数与异常处理

获权后端可从快照读取 last_price、prev_close 和 timestamp。SDK 0.1.0 的报价模型使用浮点价格。若源数据已经解析成 float，再用 Decimal(str(value)) 只能保留当前可见的十进制表示。严格核算场景需确认上游精度及数据合同，不能凭空补回原始尾数。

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

模拟步长不代表所有市场的最小价格单位。按品种、价格区间和生效日期核实，输入过大时还要调整上下文精度。quantize 到两位小数只能控制位数，不能证明五分一档合法，必须另做整除校验。

##### 5. FAQ

**Q：1. 为什么不统一用 Decimal？**

**A：** 大量向量计算需要考虑支持程度和性能。先界定容许误差，在必须严格判断的边界处做明确转换，避免整表隐式变为对象类型。

**Q：2. 容差能解决所有触发问题吗？**

**A：** 容差会改变规则的有效范围。先确认业务要求是严格越线、触线还是允许若干档误差，再实现相应比较。

##### 6. 小结

把恰好等于、上下各一档和非法半档写入回归用例。数值类型只是手段，值得长期保存的是输入精度与决策规则。

##### 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---
