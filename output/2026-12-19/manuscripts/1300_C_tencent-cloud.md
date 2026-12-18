# akshare、efinance、Tushare与行情API怎么选：用工程验收代替排名

**一句话回答：** 数据源选型应按任务、字段、复权、时点、权限和维护成本逐项验收；开源工具与API可以组合，统一方法名不能替代实际质量验证。

## 1. 把“哪个最好”改成“当前任务需要什么”

临时画图、长期批量研究与盘中监控，对数据的要求并不相同。前者可能更关心试用成本和字段是否好理解，后者还需要可追溯的历史口径、错误分类与运行证据。先确定任务，再比较工具，比先选一个品牌后设法迁就接口更有效。

akshare、efinance、Tushare和QuantDash都可以进入候选清单，但不应从“开源”推断一定不稳定，也不能从“标准API”推断必定有服务保证。本文没有对四者做同条件在线压力测试，不给出速度、可用率、覆盖或价格排名。

| 候选方向 | 可优先考察的使用方式 | 作决定前必须核查 |
| --- | --- | --- |
| efinance | 针对其公开金融数据接口进行轻量探索 | 当前来源、许可、字段与可用接口 |
| akshare | 通过开源生态探索多类公开资料 | 每个接口的来源、口径和依赖版本 |
| Tushare | 按其平台数据分类与权限体系规划研究 | 当前token权限、限制与使用条件 |
| QuantDash | 用统一客户端组织行情、K线、盘口和元数据 | 对应市场权限、字段质量与实际覆盖 |

这张表是调查方向，不是当前服务能力的完整证明。第三方工具具体范围会变化，不能沿用过往印象生成最新套餐、价格或接口保证。研究需求若不涉及盘口，就没有必要因为某候选有盘口方法而提高它的权重。

## 2. 开源探索低门槛，长期流程仍要管理依赖

学习pandas时，选择一个能满足当前问题的公开接口，先完成读表、画图和缺值检查，通常比一开始建设复杂网关更合适。问题例如某只股票一年价格变化、某类公开指标能否获得，重点是理解输入与输出，而不是追求全市场生产流程。

不过，无论开源库还是商业API，上游来源、接口、字段与使用条款都可能变化。工程流程应固定版本和样本，保存原始返回，检查错误与更新，而不是把维护责任完全交给数据源名称。

| 工程问题 | 对研究的影响 | 可执行的验收动作 |
| --- | --- | --- |
| 来源或网页结构变化 | 字段可能缺失或含义变化 | 保存原始响应与最小回归样本 |
| 多种命名和代码规则 | 拼接可能串市场或标的 | 建立显式代码与字段映射 |
| 任务中途失败 | 输出只有部分标的 | 清单核对与逐标的状态 |
| 权限边界不清 | 空值被误判为没有行情 | 记录拒绝、限流、空返回的区别 |
| 快照时点不同 | 排行和比较失去同期含义 | 同时保存观测与获取时刻 |

不能把所有开源接口概括成“没有实时能力”，也不能认为API统一字段就消除了所有适配。每个具体接口都应按目标任务查证。公开数据可读取也不自动意味着可以任意再分发，长期产品化还需要核对许可与数据使用条件。

## 3. 权限体系要在最小样本里验证

Tushare等平台的token和权限机制应以当前说明与账户结果为准，本文不列积分门槛或套餐数值。QuantDash同样需要Key和对应权限，不存在由客户端初始化成功就推出所有数据可用的结论。

先挑一个目标代码、一段确定窗口和必需字段做验证，再逐步扩大规模。下面展示QuantDash的日线、快照和五档方法，三种结果结构并不相同。密钥通过QUANTDASH_API_KEY环境变量读取，示例没有执行账户查询。



```python
from quantdash import QuantDash
with QuantDash() as qd:
    daily = qd.klines.get("600519.SH",period="1d",count=300,
                          adjust="forward",to_dataframe=True)
    quotes = qd.quotes.get(symbols=["600519.SH","000001.SZ"],to_dataframe=True)
    depth = qd.depth.get("600519.SH")
    print("daily_rows",len(daily),"quote_rows",len(quotes))
    print("depth_symbol",depth.get("symbol"),"timestamp",depth.get("timestamp"))
```



读者应检查实际首尾日期、字段缺项和服务错误，不把print条数当作完整验收。如果快照或盘口无权限，应报告该能力未通过，而不是在后台换其他来源并继续标记为同一数据源成功。

## 4. 统一接口降低重复代码，但不统一经济含义

同一个klines.get方法可按代码请求不同市场，参数结构保持一致。A股600519.SH、美股AAPL.US、港股00700.HK仍有各自币种、时区、会话与公司行为，不能因为列名都叫close就直接比较绝对价格或组合收益。




```python
from quantdash import QuantDash
with QuantDash() as qd:
    cn = qd.klines.get("600519.SH",period="1d",count=100,adjust="forward",to_dataframe=True)
    us = qd.klines.get("AAPL.US",period="1d",count=100,adjust="forward",to_dataframe=True)
    hk = qd.klines.get("00700.HK",period="1d",count=100,adjust="forward",to_dataframe=True)
    for symbol,frame in [("600519.SH",cn),("AAPL.US",us),("00700.HK",hk)]:
        print(symbol,frame[["trade_date","close"]].tail(1).to_dict("records"))

def load_daily_bars(qd,symbol,count=800,end_time=None):
    return qd.klines.get(symbol,period="1d",count=count,adjust="forward",
                         end_time=end_time,to_dataframe=True)
```



抽象函数应把请求截止与复权写出来，不能隐藏默认口径。不同数据源返回相同列名时，仍要比较单位、时点与调整方法；字段映射只是格式适配，不是语义等价的证明。

## 5. 用同一动量观察验证跨市场数据流

保留一个简单条件：最近20个观测区间价格收益为正，且收盘高于60日均线。五个代码分别读取120条前复权日线。这只是观察条件，不是已经完成成本、执行和统计检验的策略。

批量DataFrame在该SDK版本中是symbol到DataFrame的字典。应按完整请求列表循环，缺代码、少于60条、重复交易日或无效价格均列状态，而不是只遍历返回键后假装所有代码都已处理。



```python
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from quantdash import QuantDash
symbols = ["600519.SH","000001.SZ","AAPL.US","MSFT.US","00700.HK"]
cutoff = int(datetime(2024,1,6,12,tzinfo=timezone.utc).timestamp()*1000)
with QuantDash() as qd:
    dfs = qd.klines.batch(symbols,period="1d",count=120,adjust="forward",
        end_time=cutoff,to_dataframe=True,show_progress=True)
rows = []
for symbol in symbols:
    df = dfs.get(symbol)
    item = {"symbol":symbol,"status":"missing","selected":None,"ret20":None}
    if df is None or df.empty:
        rows.append(item); continue
    df = df.sort_values("timestamp").reset_index(drop=True)
    close = pd.to_numeric(df["close"],errors="coerce")
    if (len(df)<60 or df["trade_date"].duplicated().any()
        or not np.isfinite(close).all() or (close<=0).any()
        or (df["timestamp"]>cutoff).any()):
        item["status"] = "invalid_or_insufficient"
        rows.append(item); continue
    df["close"] = close
    df["ret20"] = close/close.shift(20)-1
    df["ma60"] = close.rolling(60,min_periods=60).mean()
    last = df.iloc[-1]
    item.update(status="observed",trade_date=last["trade_date"],close=float(last["close"]),
        ret20=float(last["ret20"]),above_ma60=bool(last["close"]>last["ma60"]),
        selected=bool(last["ret20"]>0 and last["close"]>last["ma60"]),
        requested_cutoff=cutoff,adjust="forward")
    rows.append(item)
result = pd.DataFrame(rows).sort_values("ret20",ascending=False,na_position="last")
print(result)
```



即便各行都observed，也要看它们最后trade_date是否相同以及会话是否结束。跨市场20个观测区间不等于相同自然日跨度，前复权变化还受资料版本影响。这里不直接做跨币种等权收益，也不报告虚构的筛选名单或回测成绩。

## 6. 历史研究与盘中观察分开验收

历史任务关心窗口、复权和可重复输入，盘中任务还要核对观测年龄、交易状态与刷新失败。不能以某个日线接口可用来证明实时快照和五档同样有权限；也不能笼统断言其他候选工具一定缺少这些能力。

下面保留快照、自选集合与盘口的三个例子。盘口价格量数组先配对，再按实际长度展示，不盲目索引五行。



```python
from quantdash import QuantDash
with QuantDash() as qd:
    quotes = qd.quotes.get(symbols=["600519.SH","000001.SZ","601318.SH"],to_dataframe=True)
    if not quotes.empty:
        print(quotes[["symbol","last_price","prev_close","volume","trade_time"]])
    all_cn = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
    print("returned_universe_rows",len(all_cn))
    depth = qd.depth.get("600519.SH")
    bp,bv,ap,av = (depth[k] for k in ("bid_prices","bid_volumes","ask_prices","ask_volumes"))
    if len(bp)!=len(bv) or len(ap)!=len(av):
        raise ValueError("盘口数组不配对")
    for i in range(min(5,len(bp),len(ap))):
        print(f"买{i+1}: {bp[i]} x {bv[i]} | 卖{i+1}: {ap[i]} x {av[i]}")
```



静态盘口不是成交承诺，volume也不自动等于资金流。不同市场量的单位需单独核查。真正验收时，应保留请求时点、观测时戳、返回代码、字段质量和错误分类，不能只留一张成功截图。

## 7. 按研究阶段调整比较权重

| 阶段 | 优先比较的内容 | 可交付的证据 |
| --- | --- | --- |
| Python学习 | 一个任务是否容易完成 | 完整输入输出与字段解释 |
| 策略原型 | 日期、复权和DataFrame使用 | 小样本代码及边界 |
| 批量研究 | 缺代码处理、分页或批量限制 | 请求清单、逐项状态与快照 |
| 盘中观察 | 快照、盘口、陈旧度与错误 | 时间戳和失败轮次 |
| 自动运行 | 重试、缓存、权限与版本 | 持久日志和依赖记录 |
| AI协助编码 | 接口合同是否清楚 | 逐方法核验和人工审核 |

Codex能围绕明确客户端合同生成代码，但统一接口不会保证模型输出总是正确。可以把日线、快照和批量方法作为文本上下文，同时要求核对返回类型与执行时点；不要把Key或真实账户凭据放进说明。




```text
数据客户端QuantDash：日线用qd.klines.get，快照用qd.quotes.get，
批量日线用qd.klines.batch，返回按symbol分组的数据表字典。
请保留symbol、时区、复权、实际首尾与缺项状态。
只生成研究代码，不伪造权限、延迟、收益或实测结论。
写完后分别审核字段单位、时间可得性与执行区间。
```



## 8. 七个问题形成选型记录

第一，任务是临时探索还是长期运行？前者重在完成最小问题，后者需要持久状态、回归检查与失败恢复。两类任务的维护预算应分开计算。

第二，只做A股还是跨市场？跨市场要登记代码规则、币种、时区和会话，不能把方法一致当作价格含义一致。

第三，只需历史还是还需盘中观测？历史窗口通过并不代表快照权限、延迟和盘口覆盖已通过；每项能力都应独立验收。

第四，是否需要批量？一个代码的成功不能说明几百只代码都完整，需明确缺项、限流、分批与重试行为。

第五，复权能否显式控制并保存版本？不说明调整方式的回测结果难以复现，跨源更应检查公司行为处理差异。

第六，是否希望AI协助实现？先给出真实方法、参数与对象结构，再审核代码，不用统一命名替代技术验证。

第七，能接受多少维护成本？软件费用、数据许可、接口变化、排错与停机都算成本。付费不自动购买到所有保证，开源也不等于没有维护支持，需按实际条款与记录评价。

这七项应形成一个有日期、需求和证据位置的决策文档。需求变化后可以重新评估，不必把某次选型变成永久站队。

## 9. 组合使用时避免静默拼接

开源工具可用于特色资料探索，其他接口可承担已验收的核心行情。组合的前提是统一数据合同，而不是某源失败就偷偷用另一源补上同名列。回退来源必须保留标志、实际日期、复权与单位，不能把混合序列写成单源连续历史。

例如日线研究与快照监控可以有不同适配层，各自输出明确状态；跨源核查时保存同一窗口对照，而非自动取较“好看”的数据。对未知质量的资料先隔离，不让它进入已验收的策略结果。

## 10. 小结

选数据源就是选择一套可以维护和核查的研究流程。先验证目标接口与账户结果，再比较成本和扩展；可以组合多种工具，但任何品牌、开源身份或统一SDK都不能免除日期、复权、权限与字段质量检查。

## 11. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
