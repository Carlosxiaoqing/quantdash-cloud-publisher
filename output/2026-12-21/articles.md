# QuantDash 2026-12-21 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-21_1300_A_csdn -->
#### CSDN

来源：Sheet2 第231行｜Tushare 的 daily_basic 不能换成 K 线：怎么把历史换手率与今天的扩展字段隔离？

标题：历史换手因子与股票快照换手率：用日期键隔离两条管道

摘要：十日价格、一日快照与空因子表演示输入门槛，避免将当前扩展字段倒填历史。

正文：

**一句话回答：** 历史换手因子和当前快照应分列、分日期、分来源保存；今日有扩展字段，不等于过去十天的因子已经齐备。

##### 1. 先确认旧策略究竟消费什么

旧研究若依赖Tushare daily_basic形成的历史因子，替换K线函数只解决价格输入。两列都写着换手率，并不能证明其时间范围、分母、单位和可获得时间相同。拿今天的数值填满旧窗口，可能让历史筛选借用后来才看到的资料。

应保留旧策略真正消费的合同：因子定义、观测日期、来源版本及何时可用，再独立核对价格层。本文不声明daily_basic当前全部字段与新来源一一等价。没有历史因子，就让筛选明确停在输入不完整，而不是输出一个无法解释的排名。

##### 2. 数据结构要保留三种身份

QuantDash 0.1.0模型将QuoteExt.turnover_rate声明为可选扩展项，并非逐日历史因子承诺。原始quotes字典中的ext与DataFrame的ext.前缀不同，例子使用前者。

| 输入 | 应核对的内容 | 缺项处理 |
| --- | --- | --- |
| 历史日K | 标的、实际日期、价格口径 | 检查窗口 |
| 历史因子 | 定义版本、日期、可用时点 | 不满足筛选条件 |
| 快照 | 响应timestamp、扩展项 | 不扩散到其他日期 |

缺失不是0，也不适合ffill或bfill。快照恰好落在窗口内，也仍只是那次观测；是否可作为同日因子，需要额外的定义与时点证据。

##### 3. 十日价格与一日快照的人工夹具

以下数据均为人工构造，不是服务输出。连接采用唯一日期键，历史因子和快照使用不同列名。预期十行仍缺历史因子，最后一天出现快照值也不会放行筛选。

```python
import pandas as pd
import math
# 人工十个观测日，不是实际交易日历。
days=pd.bdate_range("2024-01-02",periods=10).strftime("%Y-%m-%d")
prices=pd.DataFrame({"symbol":["SYN_A"]*10,"trade_date":days,"close":[10+i/10 for i in range(10)]})
today=pd.DataFrame([{"symbol":"SYN_A","trade_date":days[-1],"turnover_snapshot":1.2}])
factors=pd.DataFrame(columns=["symbol","trade_date","turnover_factor"])
def attach_factors(price,historical,snapshot):
    keys=["symbol","trade_date"]
    if any(x.duplicated(keys).any() for x in [price,historical,snapshot]):
        raise ValueError("duplicate_keys")
    out=price.merge(historical,on=keys,how="left",validate="one_to_one")
    out=out.merge(snapshot,on=keys,how="left",validate="one_to_one")
    out["turnover_factor"]=pd.to_numeric(out["turnover_factor"],errors="coerce")
    out["factor_ready"]=out["turnover_factor"].map(lambda x:pd.notna(x) and math.isfinite(x))
    out["screen_status"]=out["factor_ready"].map({True:"eligible_to_evaluate",False:"missing_historical_factor"})
    return out
result=attach_factors(prices,factors,today)
assert len(result)==10 and not result["factor_ready"].any()
assert result["turnover_snapshot"].notna().sum()==1
assert result["turnover_factor"].isna().all()
print(result[["trade_date","turnover_factor","turnover_snapshot","screen_status"]])
```

##### 4. 接入行情也沿用同一门槛

Key由QUANTDASH_API_KEY读取。日线显式不复权，行数以实际返回为准；快照日期从响应时间戳转到上海时区，不以电脑今天代替。

```python
from quantdash import QuantDash
import pandas as pd
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=10,adjust="none",to_dataframe=True)
    quotes=qd.quotes.get(symbols=["600519.SH"])
if bars.empty or len(quotes)!=1 or quotes[0].get("symbol")!="600519.SH":
    raise ValueError("sample_not_verified")
q=quotes[0]
date=pd.Timestamp(q["timestamp"],unit="ms",tz="UTC").tz_convert("Asia/Shanghai").strftime("%Y-%m-%d")
snapshot=pd.DataFrame([{"symbol":q["symbol"],"trade_date":date,
                        "turnover_snapshot":(q.get("ext") or {}).get("turnover_rate")}])
missing=pd.DataFrame(columns=["symbol","trade_date","turnover_factor"])
joined=attach_factors(bars[["symbol","trade_date","close"]],missing,snapshot)
print(joined[["trade_date","screen_status"]])
```

当前账户权限、字段返回与单位仍需独立确认。示例没有执行联网，也不访问券商或下单。最新日线是否已经结束，需要按研究规则核查，不能通过合并快照就认定收盘因子已最终确定。

##### 5. 验收应看缺项是否仍然可见

依次核对价格行数、键唯一性、因子非空数量，再看筛选函数是否将缺项明确留在结果里。多出turnover_snapshot列只说明连接了观测，不表示历史研究输入齐全。

本文仅支持本地管道隔离，不支持用今天的字段回造历史换手因子。以后有了授权的历史数据，应另记来源、定义和可用时点后重新验收；不能静默覆写旧缺项报告，让它看起来从来没有失败过。

##### 6. FAQ

**Q：1. 缺少turnover_rate时能填0吗？**

**A：** 不能，可选字段缺少不表示换手为零，应保留缺项及筛选未完成状态。

**Q：2. 按日期连接后为什么还不等价？**

**A：** 日期只是键，单位、分母、复权及何时可用仍需核对。

**Q：3. 价格返回十行就能继续筛选吗？**

**A：** 只有所有必需因子合同满足才能继续；十行OHLCV不是十行历史因子。

##### 7. 小结

把价格、历史因子和快照分开，缺口才会显式留下。迁移行情读取，不应改写研究对过去信息的要求。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-21_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第218行｜双源股票 API 账单容易膨胀：迁移期间怎样给旧源和新源设各自的停止条件？

标题：股票数据迁移双跑怎样停：按字段验收，给两个来源分别设预算

摘要：用两周人工账本区分字段验收与来源预算，合格部分退出旧源影子读取，异常局部复核。

正文：

**一句话回答：** 双跑应有有限窗口、逐字段验收和每个来源独立预算；一个字段有疑点，只保留该范围的对照，不让整套旧源无限续跑。

##### 1. 长期双跑为什么会失去终点

迁移开始时，旧源与新源各读一遍有助于发现口径差异。但如果只写“再观察一阵”，全量双跑会变成默认运行状态。没有结束标准，就无法区分仍在排查的问题与早已完成的验证。

先列出必须验证的股票、字段、复权和窗口。通过的项应形成验收记录，剩余异常项另建清单。本文不比较供应商当前价格、免费额度或真实账单，也不以接口返回一次成功证明长期稳定。

##### 2. 验收合同与费用计数是两条线

价格比较必须先对齐日期、代码与复权。下面的0.01只是人工差异阈值，不是市场最小报价刻度，也不能代表复权算法误差的普遍容忍度。若调整口径不同，应先标为不可直接比较。

| 状态 | 本地处理 |
| --- | --- |
| 足够窗口且字段一致 | 停止该项旧源影子读取 |
| 某代码某字段异常 | 仅该键保留复核计划 |
| 旧源预算不足 | 暂停旧源对应读取，保留未完成项 |
| 新源预算不足 | 暂停新源对应读取，不自动加读旧源 |

逻辑调用次数不是精确账单。SDK重试、批量拆分和名称元数据都可能改变底层请求数；真实计费要依据自己的合约和供应商记录，不能按字段数乘出一个貌似准确的费用。

##### 3. 两周人工记录如何产生停止清单

示例仅使用观测序号，不模拟真实交易日历。四个股票/字段键中三个合格，最后一个保留异常。两个来源各自检查下一轮是否超出应用上限；这不是实际调度器，也没有发起双源请求。

```python
from collections import defaultdict
from decimal import Decimal
# 两周人工观测序号；不代表真实交易日或当前收费方案。
rows=[]
for day in range(1,15):
    for symbol in ["SYN_A","SYN_B"]:
        for field in ["open","close"]:
            rows.append({"day":day,"symbol":symbol,"field":field,"adjust":"none",
                         "old_ok":True,"new_ok":True,
                         "delta":"0.03" if (day==14 and symbol=="SYN_B" and field=="close") else "0.001"})
def shadow_plan(records,window=10,tolerance=Decimal("0.01")):
    groups=defaultdict(list)
    for row in records:groups[(row["symbol"],row["field"],row["adjust"])].append(row)
    output=[]
    for key,group in groups.items():
        group=sorted(group,key=lambda r:r["day"])
        if len({r["day"] for r in group})!=len(group):raise ValueError("duplicate_day")
        sample=group[-window:]
        passed=len(sample)==window and all(r["old_ok"] and r["new_ok"] and abs(Decimal(r["delta"]))<=tolerance for r in sample)
        output.append({"key":key,"stop_old_shadow":passed,
                       "reason":"window_passed" if passed else "scoped_review_required"})
    return output
# 应用自己的逻辑调用上限，不是供应商配额。一次请求可能返回多个字段。
budgets={"old":{"used":29,"cap":30},"new":{"used":28,"cap":40}}
def may_request(provider,next_calls):
    b=budgets[provider]
    return next_calls>=0 and b["used"]+next_calls<=b["cap"]
plan=shadow_plan(rows)
assert sum(r["stop_old_shadow"] for r in plan)==3
assert next(r for r in plan if r["key"][:2]==("SYN_B","close"))["stop_old_shadow"] is False
assert not may_request("old",2) and may_request("new",2)
print(plan);print({k:may_request(k,2) for k in budgets})
```

##### 4. QuantDash日线作为一侧输入

0.1.0客户端可表达日线周期与显式adjust，返回DataFrame里有OHLC及日期。Key由QUANTDASH_API_KEY读取；下面代码仅展示新源一个逻辑调用，未执行联网。

```python
from quantdash import QuantDash
# 只展示新源一次逻辑读取；旧源由自己的授权适配器提供，不自动双跑。
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty or bars["trade_date"].duplicated().any():raise ValueError("incomplete_or_duplicate")
print({"logical_calls":1,"returned_rows":len(bars),
       "actual_start":bars["trade_date"].min(),"actual_end":bars["trade_date"].max()})
```

若要同旧文件比较，应先记录旧文件的授权、定义与实际日期，再选同键数据。请求20根不保证覆盖某两周；不能为补齐观察窗而生成缺失bar。to_dataframe的名称解析也可能带来额外元数据读取，不宜把logical_calls直接当服务端账单。

##### 5. 到期但未通过，应保留未完成而非悄悄延期

有限窗口到期后仍有差异，可以把对应代码、字段、资料版本和疑点带入单独调查。暂停双跑不等于承认某一方错误；旧源退出也不意味着其他市场已经验收。

本文仅支持本地验收与预算决策，不支持自动采购、账单读取或无限故障重试。两个来源任何一边达到应用限制，都应先停止该边并报告，不能通过把压力转移给另一边来绕开预算。

##### 6. FAQ

**Q：1. 一次请求返回多个字段，应该算多次吗？**

**A：** 本地先按实际逻辑调用记账，字段验收另记；底层请求和供应商计费仍需单独对照。

**Q：2. 一个复权问题会让所有股票继续双跑吗？**

**A：** 应将问题缩到具体键和窗口，已经通过的项目保留验收结果，不默认重新扩大范围。

**Q：3. 达到预算后能自动改用另一源吗？**

**A：** 不能由本例自动决定。另一源也有独立限制和数据口径，切换需要自己的明确规则。

##### 7. 小结

让双跑以验收清单结束，而不是以感觉结束。字段问题局部留痕，来源预算各自负责，退出旧源后仍能解释留下了什么证据。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-21_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第231行｜Tushare 的 daily_basic 不能换成 K 线：怎么把历史换手率与今天的扩展字段隔离？

标题：今天能看到换手率，为什么仍不能补上十天前的股票筛选？

摘要：从时间含义解释历史因子与当前扩展项的区别，给出完整隔离和SDK接入示例。

正文：

**一句话回答：** 一条今天的换手观测，只说明这次快照带有该字段；它不能替旧研究补出过去每天当时可用的因子。

##### 1. 同名字段不一定回答同一个问题

迁移脚本时，最容易先找同名列：旧表有换手率，新快照也有，就认为替换完成。但历史筛选问的是那天已知什么，快照回答的是此次响应提供了什么。两者的时间意义不相同。

如果旧流程通过daily_basic准备因子，应该保留这条独立管道，再处理价格。这里不复述未经核实的第三方当前字段，也不承诺两家换手算法一致。需要防止的是新价格可以运行以后，旧因子的缺口被今天的一个值掩盖。

##### 2. 一张结果表该让人看到什么

可以用不同列名保留历史因子与快照，而不是全叫turnover。SDK模型里turnover_rate是可选项；缺少它，不能解释成交易不活跃。

| 想回答的问题 | 应查看的资料 |
| --- | --- |
| 哪天的价格 | 日线实际日期及口径 |
| 因子当时是否可得 | 独立历史因子及可用时点 |
| 本次快照是什么 | timestamp和ext字典 |
| 能否继续筛选 | 必需输入是否逐日齐备 |

连接键相同仍不足以证明语义相同。特别是响应可能属于别的时点，不能统一写入电脑今天的日期，更不能把它写到窗口内每一天。

##### 3. 用一个能暴露误填的例子检查

设十个观测日有价格，只有最后一天有快照，历史因子表为空。断言要求所有历史筛选仍报告缺因子；这些日期只是演示键，不是实际交易日历。

```python
import pandas as pd
import math
# 人工十个观测日，不是实际交易日历。
days=pd.bdate_range("2024-01-02",periods=10).strftime("%Y-%m-%d")
prices=pd.DataFrame({"symbol":["SYN_A"]*10,"trade_date":days,"close":[10+i/10 for i in range(10)]})
today=pd.DataFrame([{"symbol":"SYN_A","trade_date":days[-1],"turnover_snapshot":1.2}])
factors=pd.DataFrame(columns=["symbol","trade_date","turnover_factor"])
def attach_factors(price,historical,snapshot):
    keys=["symbol","trade_date"]
    if any(x.duplicated(keys).any() for x in [price,historical,snapshot]):
        raise ValueError("duplicate_keys")
    out=price.merge(historical,on=keys,how="left",validate="one_to_one")
    out=out.merge(snapshot,on=keys,how="left",validate="one_to_one")
    out["turnover_factor"]=pd.to_numeric(out["turnover_factor"],errors="coerce")
    out["factor_ready"]=out["turnover_factor"].map(lambda x:pd.notna(x) and math.isfinite(x))
    out["screen_status"]=out["factor_ready"].map({True:"eligible_to_evaluate",False:"missing_historical_factor"})
    return out
result=attach_factors(prices,factors,today)
assert len(result)==10 and not result["factor_ready"].any()
assert result["turnover_snapshot"].notna().sum()==1
assert result["turnover_factor"].isna().all()
print(result[["trade_date","turnover_factor","turnover_snapshot","screen_status"]])
```

##### 4. 换成SDK也不撤掉这个检查

实际行情可以继续送入同一个连接函数。快照使用原始dict格式，日期按市场时区生成；历史K线单独指定周期和复权。认证信息不进入任何结果列。

```python
from quantdash import QuantDash
import pandas as pd
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=10,adjust="none",to_dataframe=True)
    quotes=qd.quotes.get(symbols=["600519.SH"])
if bars.empty or len(quotes)!=1 or quotes[0].get("symbol")!="600519.SH":
    raise ValueError("sample_not_verified")
q=quotes[0]
date=pd.Timestamp(q["timestamp"],unit="ms",tz="UTC").tz_convert("Asia/Shanghai").strftime("%Y-%m-%d")
snapshot=pd.DataFrame([{"symbol":q["symbol"],"trade_date":date,
                        "turnover_snapshot":(q.get("ext") or {}).get("turnover_rate")}])
missing=pd.DataFrame(columns=["symbol","trade_date","turnover_factor"])
joined=attach_factors(bars[["symbol","trade_date","close"]],missing,snapshot)
print(joined[["trade_date","screen_status"]])
```

这一步没有补齐历史因子，也没有将快照升级为历史记录。服务返回不足十行或缺扩展项，就据实保存。日线权限、快照权限、字段定义与收盘状态应分别确认，不能为了演示表整齐而创造输入。

##### 5. 迁移报告应准确说明还差什么

先证明价格读对了代码、日期与不复权口径，再确认因子是否存在定义清楚的逐日输入，最后才讨论筛选条件。带着缺项状态交付，才能让下一位维护者知道阻塞在哪里。

本方法不代表支持历史换手下载，也未验证账户当前覆盖。后来补齐资料，应形成新的验收时点与来源记录；旧报告不能因为后来加了一列，就被当成当时已经完成。

##### 6. FAQ

**Q：1. 为什么不用最近快照向过去填充？**

**A：** 这会改变信息可得时点，可能让旧筛选使用后来才能知道的资料。

**Q：2. 今天的观测能作今天的因子吗？**

**A：** 也须核对定义、单位和最终可用时点，不能仅凭日期相同判断。

**Q：3. 没有历史因子，这段代码有什么价值？**

**A：** 它让迁移停在准确的缺项位置，并验证行情接入没有偷偷放宽研究前提。

##### 7. 小结

先分清有同名字段与有满足时间合同的数据。今日观测可以保留，历史因子仍要由自己的来源和定义负责。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-21_1500_A_csdn -->
#### CSDN

来源：Sheet2 第235行｜券商导出的成交记录和 QuantDash 日线能放在一张表吗？先分真实成交与行情基准

标题：成交CSV与行情日线合并：保留真实成交，只附加收盘参考

摘要：两笔人工成交对接一根日K，验证行数和原金额不变，缺行情时仍保留流水。

正文：

**一句话回答：** 成交事实保持原样，日线只附加独立市场参考；同一天两笔成交连一根bar，应是多对一左连接，而不是用收盘价重算成交金额。

##### 1. 同一张表里可以有两种事实

券商成交记录描述自己的实际执行，行情日线描述某证券某日的市场汇总。二者可以放在同一张分析表中，但字段责任不能合并。把close改名为成交价，会使自己的流水看起来整齐，却抹掉两笔不同成交的差异。

迁移前应保留输入文件和字段定义，明确trade_id与order_id。一个委托可以分多次成交，所以不能只按order_id去重；同时也不能把每条日K当作新的个人交易。本文只讨论本地文件连接，不访问真实券商账户。

##### 2. 用独立列名与连接约束保护流水

示例局限于上海时区的同市场成交，先从带时区的执行时间得到市场日期。跨市场、夜盘或特殊会话需要另外定义日期，不能全部按电脑本地时区处理。

| 列 | 事实来源 | 合并原则 |
| --- | --- | --- |
| fill_price、fill_amount | 成交CSV | 不覆写、不按行情重算 |
| trade_id、order_id | 交易流水 | 区分委托与成交 |
| market_close_ref | 日线 | 仅追加参考 |
| market_status | 本地连接结果 | 缺行情也保留交易行 |

日K侧代码和日期必须唯一。重复价格键应先报错，不能让连接复制成交行；缺参考则保留missing_reference，不通过内连接把真实交易删掉。

##### 3. 同日两笔成交的一对多误区

人工样本同一委托有两笔成交，价格和金额各异。正确连接保留两行，并给它们同一个收盘参考。空行情表仍保留流水；重复日K直接拒绝。

```python
import pandas as pd
from copy import deepcopy
# 人工两笔成交，同一order_id可以有不同trade_id。
trades=pd.DataFrame([{"trade_id":"SYN_T1","order_id":"SYN_O1","symbol":"600519.SH",
                      "executed_at":"2024-01-02T10:00:00+08:00","qty":"10","fill_price":"10.10","fill_amount":"101.00"},
                     {"trade_id":"SYN_T2","order_id":"SYN_O1","symbol":"600519.SH",
                      "executed_at":"2024-01-02T14:00:00+08:00","qty":"20","fill_price":"10.30","fill_amount":"206.00"}])
market=pd.DataFrame([{"symbol":"600519.SH","trade_date":"2024-01-02","close":10.20}])
def add_reference(fills,bars):
    if fills["trade_id"].duplicated().any():raise ValueError("duplicate_trade_id")
    if bars.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_daily_reference")
    if "market_close_ref" in fills:raise ValueError("reference_already_present")
    before=fills.copy(deep=True);out=fills.copy(deep=True)
    out["trade_date"]=pd.to_datetime(out["executed_at"],utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    ref=bars[["symbol","trade_date","close"]].rename(columns={"close":"market_close_ref"})
    out=out.merge(ref,on=["symbol","trade_date"],how="left",validate="many_to_one",sort=False)
    out["market_status"]=out["market_close_ref"].notna().map({True:"reference_attached",False:"missing_reference"})
    assert len(out)==len(before)
    assert out[before.columns].equals(before.reset_index(drop=True))
    return out
result=add_reference(trades,market)
assert len(result)==2 and result["market_close_ref"].tolist()==[10.20,10.20]
assert result["fill_amount"].tolist()==["101.00","206.00"]
missing=add_reference(trades,market.iloc[:0]);assert len(missing)==2
assert missing["market_status"].eq("missing_reference").all()
try:add_reference(trades,pd.concat([market,market]));raise AssertionError("重复日K应拒绝")
except ValueError:pass
print(result)
```

##### 4. 行情读取只准备参考表

日线显式不复权，使用实际返回的日期和close，Key从QUANTDASH_API_KEY读取。代码没有执行联网，也没有读取任何个人CSV；真实字段转换需按自己的文件合同完成。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty:raise ValueError("reference_window_empty")
reference=bars[["symbol","trade_date","close"]].copy()
print(reference.tail())
# 自己有权使用的成交CSV按真实格式单独读取，并保留trade_id和原金额文本。
# result=add_reference(authorized_trades,reference)  # 不用市场价覆盖实际成交。
```

如果日线窗口不含某笔成交日期，就保留缺参考。不能拿最近一日收盘补作成交日价格，或者用前复权价格直接与未经相同调整的实际流水比较。流水金额若包含其他业务规则，也应保留其定义，而非擅自重算。

##### 5. 参考价差不是成交质量结论

成交价与收盘价的差值可以作为一种带时点标签的描述，但收盘发生在成交之后，且没有当时盘口、委托约束和费用。它不能直接证明某笔执行好坏，也不是实际已实现收益。

本文仅支持保留事实的本地附加表，不提供券商读取和下单服务。正式验收还应检查币种、日期和缺行，并保留原字段与连接版本。改变参考数据时重新生成分析副本，不改写原交易流水。

##### 6. FAQ

**Q：1. 同一个order_id出现两次要去重吗？**

**A：** 不一定，可能是两笔真实分次成交，应依据唯一成交标识和文件定义处理。

**Q：2. 没有对应日K能删除交易行吗？**

**A：** 不应，为保留真实流水采用左连接，并单独标记缺少参考。

**Q：3. 收盘价更权威，可以替换fill_price吗？**

**A：** 不能，它们描述不同时间与事实；市场参考不改变实际成交。

##### 7. 小结

连接可以增加解释，不能改写事实。成交留在自己的字段里，行情留在参考字段里，行数和金额才有可审计的保护。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-21_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第222行｜pandas 回测算出无穷大收益，怎样从 QuantDash 数据行定位到分母？

标题：pandas收益出现无穷大：按标的保存分母、前值日期与错误状态

摘要：人工双标的、零价与缺值夹具展示分组前值，拒绝无效配对，不靠裁剪修饰收益。

正文：

**一句话回答：** 先保留原始行和前值来源，按symbol分组配对；只有当前价与前一观测价均有限且为正才计算比值，其余保留明确错误状态。

##### 1. 无穷大先是输入问题，不是极端收益

回测表出现inf时，直接把收益裁剪到某个区间，会把零分母、缺值填充或跨标的配对藏进看似平滑的结果。一旦把错误行删除，又可能失去定位这次计算究竟引用了哪根bar的线索。

应先锁定价格口径，再按代码和日期排序，把当前值与前值日期一起保存。这里仅计算相邻已观测bar的价格变化，不保证它们一定相邻交易日，更不把它当个人账户投资回报。

##### 2. 前值应带来源键，不只带数字

长表里的shift如果没有groupby，后一只股票可能沿用前一只的收盘价。即使分组正确，零值、缺值和历史缺bar也需要分别说明。不能用fillna(0)把“不知道”变成可计算的价格。

| 检查 | 保留状态 |
| --- | --- |
| 当前价缺失、非有限或非正 | invalid_current |
| 每个标的第一根观测 | no_previous_bar |
| 有前一行但前价无效 | invalid_previous |
| 两端有限正数 | pair_ready，继续算比值 |

前一观测不是接口原生prev_close，也不保证等于上一交易日收盘。存在日期间隔时，应配合独立交易日历判断；未核清间隔前，不把bar_return命名成固定一天收益。

##### 3. 把零价与缺值都放进人工样本

SYN_A依次含零价、缺价和恢复后的价格，SYN_B有自己的两根观测。预期只有两组有效配对，所有错误行仍留在报告中；代码没有执行真实数据读取。

```python
import pandas as pd
import numpy as np
rows=[("SYN_A","2024-01-02",10),("SYN_A","2024-01-03",0),
      ("SYN_A","2024-01-04",12),("SYN_A","2024-01-05",None),
      ("SYN_A","2024-01-08",13),("SYN_A","2024-01-09",14),
      ("SYN_B","2024-01-02",20),("SYN_B","2024-01-03",22)]
source=pd.DataFrame(rows,columns=["symbol","trade_date","close"])
def checked_returns(data):
    f=data.copy();f["trade_date"]=pd.to_datetime(f["trade_date"],format="%Y-%m-%d",errors="raise").dt.strftime("%Y-%m-%d")
    if f.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_bar")
    f=f.sort_values(["symbol","trade_date"]).reset_index(drop=True)
    f["close_raw"]=f["close"];f["close"]=pd.to_numeric(f["close"],errors="coerce")
    group=f.groupby("symbol",sort=False)
    f["prev_close_observed"]=group["close"].shift(1)
    f["prev_trade_date"]=group["trade_date"].shift(1)
    current=np.isfinite(f["close"]) & f["close"].gt(0)
    previous=np.isfinite(f["prev_close_observed"]) & f["prev_close_observed"].gt(0)
    f["state"]=np.select([~current,f["prev_trade_date"].isna(),~previous],
                         ["invalid_current","no_previous_bar","invalid_previous"],default="pair_ready")
    f["bar_return"]=np.nan
    good=current & previous
    f.loc[good,"bar_return"]=f.loc[good,"close"]/f.loc[good,"prev_close_observed"]-1
    if not np.isfinite(f.loc[good,"bar_return"]).all():raise ValueError("arithmetic_overflow")
    return f
out=checked_returns(source)
assert out["bar_return"].notna().sum()==2
assert out.loc[out["trade_date"]=="2024-01-04","state"].eq("invalid_previous").all()
assert out.loc[(out["symbol"]=="SYN_A")&(out["trade_date"]=="2024-01-08"),"state"].iloc[0]=="invalid_previous"
assert np.isfinite(out["bar_return"].dropna()).all()
print(out[["symbol","trade_date","close_raw","prev_trade_date","prev_close_observed","state","bar_return"]])
```

##### 4. 批量SDK结果按实际字典展开

QuantDash 0.1.0的批量DataFrame转换实际返回代码到DataFrame的字典。下面逐个核对代码身份，缺失或空表记录状态，不创造零价行。Key来自QUANTDASH_API_KEY，例子未联网运行。

```python
from quantdash import QuantDash
import pandas as pd
symbols=["600519.SH","000001.SZ"]
with QuantDash(max_retries=0) as qd:
    result=qd.klines.batch(symbols,period="1d",count=10,adjust="none",to_dataframe=True)
frames=[];status={}
for symbol in symbols:
    frame=result.get(symbol)
    if frame is None or frame.empty:
        status[symbol]="missing_or_empty";continue
    if not frame["symbol"].eq(symbol).all():raise ValueError("symbol_identity_mismatch")
    frames.append(frame[["symbol","trade_date","close"]]);status[symbol]="observed"
if not frames:raise ValueError("no_observations")
report=checked_returns(pd.concat(frames,ignore_index=True))
print(status);print(report.tail())
```

period与adjust显式固定，只能约束请求口径；返回窗口、代码权限和历史覆盖仍需核对。把多个代码拼成长表后再统一计算，也必须保留分组，否则会把数据组织变化误当成价格变化。

##### 5. 有效算式之外仍要追查异常原因

数值为正不等于业务上正确；价格修订、复权不一致和证券身份问题仍可能需要进一步核查。对于错误行，应保留源文件/请求参数、原始close_raw、当前键和前值键，再回到数据层调查，而不是给出零收益维持曲线连续。

本文不支持用裁剪来“修好”坏输入，也不把缺行判断成0收益。一次有限数检查通过，只说明本次算式有可用分母；策略费用、交易可执行性和未来信息仍需单独审查。

##### 6. FAQ

**Q：1. 把inf换成0不就能继续了吗？**

**A：** 这样会抹掉无效分母，把未确认的数据写成零收益，应该保留错误并追查输入。

**Q：2. 分组shift得到的就是昨收吗？**

**A：** 它只是前一条返回观测的收盘，是否相邻交易日以及复权口径仍需核查。

**Q：3. 为什么保留close_raw？**

**A：** 便于定位转换前输入以及对应来源行，数值转换失败时尤其不能只剩一个NaN。

##### 7. 小结

先给每个分母一个来源，再给每行一个状态。只有有效配对进入算式，异常输入才不会被漂亮的收益曲线吞掉。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=returns&utm_source=tencent)

---

<!-- article:2026-12-21_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第235行｜券商导出的成交记录和 QuantDash 日线能放在一张表吗？先分真实成交与行情基准

标题：把交易流水和日线放在一起，为什么不能把收盘价写成自己的成交价？

摘要：从同日两笔成交解释价格来源与连接方向，完整演示缺参考和重复bar的处理。

正文：

**一句话回答：** 可以合表，但必须让真实成交和行情基准各守自己的列；价格接近不代表二者能互相替代。

##### 1. 两笔成交不该被一个日收盘价抹平

同一天买入两次，成交记录可能有不同价格、数量和金额。后来拿到一根日K，并不意味着两笔交易都“应该”按收盘价计算。日K汇总市场观测，流水保存实际执行，它们不是同一份事实的不同格式。

如果旧文件由一个委托拆出多次成交，order_id相同也不必然重复。迁移分析表前，要知道成交标识如何定义，并保留原始列。这里没有读取账户，所有例子都是人工记录。

##### 2. 合并前先约定谁能改谁

可以让日线给每笔成交附加market_close_ref，但不能覆盖fill_price或fill_amount。上海市场示例从带时区的执行时间得到日期；若换市场或会话，应重新核对规则。

| 需要回答 | 应使用 |
| --- | --- |
| 自己以什么价格成交 | 成交流水 |
| 当天日线收盘是多少 | 独立行情参考 |
| 同一委托成交几次 | 成交标识与数量 |
| 行情有没有对上 | 连接状态 |

价格表应保持代码日期唯一，连接方向则从流水向行情做左连接。否则行情缺一日可能删掉自己的交易，行情重复一日又可能把金额在汇总时翻倍。

##### 3. 让程序先证明原金额没有被改

下面给两笔同日交易加一根日线。断言不仅看结果能否打印，还检查原列和行数保持不变；随后用空表和重复bar验证失败分支。所有价格均为合成。

```python
import pandas as pd
from copy import deepcopy
# 人工两笔成交，同一order_id可以有不同trade_id。
trades=pd.DataFrame([{"trade_id":"SYN_T1","order_id":"SYN_O1","symbol":"600519.SH",
                      "executed_at":"2024-01-02T10:00:00+08:00","qty":"10","fill_price":"10.10","fill_amount":"101.00"},
                     {"trade_id":"SYN_T2","order_id":"SYN_O1","symbol":"600519.SH",
                      "executed_at":"2024-01-02T14:00:00+08:00","qty":"20","fill_price":"10.30","fill_amount":"206.00"}])
market=pd.DataFrame([{"symbol":"600519.SH","trade_date":"2024-01-02","close":10.20}])
def add_reference(fills,bars):
    if fills["trade_id"].duplicated().any():raise ValueError("duplicate_trade_id")
    if bars.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_daily_reference")
    if "market_close_ref" in fills:raise ValueError("reference_already_present")
    before=fills.copy(deep=True);out=fills.copy(deep=True)
    out["trade_date"]=pd.to_datetime(out["executed_at"],utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    ref=bars[["symbol","trade_date","close"]].rename(columns={"close":"market_close_ref"})
    out=out.merge(ref,on=["symbol","trade_date"],how="left",validate="many_to_one",sort=False)
    out["market_status"]=out["market_close_ref"].notna().map({True:"reference_attached",False:"missing_reference"})
    assert len(out)==len(before)
    assert out[before.columns].equals(before.reset_index(drop=True))
    return out
result=add_reference(trades,market)
assert len(result)==2 and result["market_close_ref"].tolist()==[10.20,10.20]
assert result["fill_amount"].tolist()==["101.00","206.00"]
missing=add_reference(trades,market.iloc[:0]);assert len(missing)==2
assert missing["market_status"].eq("missing_reference").all()
try:add_reference(trades,pd.concat([market,market]));raise AssertionError("重复日K应拒绝")
except ValueError:pass
print(result)
```

##### 4. 真实行情只填入参考这一侧

SDK按明确周期和不复权口径取数。数据不足或某日期缺失时保留未匹配状态，个人文件需要先按授权与实际格式读取，不能从字段名猜其业务含义。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty:raise ValueError("reference_window_empty")
reference=bars[["symbol","trade_date","close"]].copy()
print(reference.tail())
# 自己有权使用的成交CSV按真实格式单独读取，并保留trade_id和原金额文本。
# result=add_reference(authorized_trades,reference)  # 不用市场价覆盖实际成交。
```

这里未执行真实查询，认证由QUANTDASH_API_KEY提供。窗口里有数据，也不证明覆盖每笔成交日期；价格口径、币种和市场日期需继续核对，不使用最近一根bar补齐真实交易。

##### 5. 附加基准之后仍不能省略解释

可以描述成交价相对收盘参考的差，但收盘是另一个时点，不包含订单当时条件。若没有盘口、费用及委托约束，不能从一列差值就判定成交好坏，更不能把它当作个人已实现收益。

本文不代表QuantDash能访问券商账户，也不提供下单功能。它仅展示分析副本的合同：保留真实流水，追加有来源的参考。未来更换行情版本时，重新计算副本并保留来源，而不改掉当时的成交记录。

##### 6. FAQ

**Q：1. 两笔成交为什么可以共用一根bar？**

**A：** 因为日线参考是多笔交易共享的市场背景；真实价格和金额仍各自保留。

**Q：2. 怎样发现连接把金额翻倍？**

**A：** 先拒绝行情侧重复键，再验证多对一连接和原交易行数，不能只看合表是否成功。

**Q：3. 行情缺失时还能交付这张表吗？**

**A：** 可以保留完整流水并明确参考缺项，但不能冒称已经完成所有价格对照。

##### 7. 小结

合表的价值是让两种事实对照，而不是让一种覆盖另一种。原交易字段稳定，参考列和缺项状态清楚，后续分析才有可信的起点。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-21_1300_B_csdn -->
#### CSDN

来源：Sheet2 第232行｜从公开网页的收盘价 CSV 换成 QuantDash 日线，如何把价差归类为能解释和待复核？

标题：旧收盘价CSV迁移到日线API：先对键，再分类OHLC残差

摘要：用舍入一致、日期偏移和持续偏差三种人工夹具建立价差复核表，保留外连接缺行。

正文：

**一句话回答：** 先对齐代码、日期和价格口径，再记录OHLC差异；小误差、错位与持续偏差只形成有证据的候选解释，不能据此宣布某一源更准。

##### 1. 从肉眼抽看改成可复核的比较

多年CSV经常只留下日期和收盘价，却没有下载时点、是否复权及显示精度。迁移时挑几行看起来接近，很难发现一段整体错位，或者复权口径不同产生的持续残差。

先盘点旧文件能证明什么：代码、日期定义、价格类型、授权及导出规则。证据缺少就列为待复核。比较方法不能替旧文件补写这些事实，也不应为了对齐而把新价格覆盖回旧CSV。

##### 2. 分类前先固定键和口径

示例只比较日线且显式不复权。旧文件若保存了调整价，应暂停直接比较，先确认口径；不能给残差设置一个很大的阈值来“验收”。

| 现象 | 可记录的证据 | 不能立刻推出 |
| --- | --- | --- |
| 小数差很小 | 符合已知舍入量级 | 一定由舍入造成 |
| 日期边缘缺一行，中段不合 | 日期偏移线索 | 应自动平移 |
| 多日差值近似固定 | 持续残差候选 | 哪一源绝对错误 |

外连接保留两边独有行，避免内连接只留下恰好匹配的部分。字段唯一性也要先检查，否则一条旧记录与多条新记录连接会放大样本。

##### 3. 三种两周人工夹具

下面使用十个人工工作日键，不是实际市场日历。三组试验分别加入一笔0.004差异、整体偏移一格和OHLC持续偏差。舍入上限只有在旧文件确实采用相应规则时才能传入。

```python
import pandas as pd
import numpy as np
COLS=["open","high","low","close"]
days=pd.bdate_range("2024-01-02",periods=11).strftime("%Y-%m-%d")
base=pd.DataFrame([{"symbol":"SYN_A","trade_date":d,"open":10+i,"high":12+i,
                    "low":9+i,"close":11+i} for i,d in enumerate(days[:10])])
def compare(old,new,rounding_bound=None):
    keys=["symbol","trade_date"]
    for f in [old,new]:
        if f.duplicated(keys).any():raise ValueError("duplicate_keys")
        if not np.isfinite(f[COLS].to_numpy(dtype=float)).all():raise ValueError("invalid_price")
    out=old.merge(new,on=keys,how="outer",validate="one_to_one",suffixes=("_old","_new"),indicator=True)
    out["kind"]=out["_merge"].astype(str).map({"left_only":"only_old","right_only":"only_new","both":"unclassified"})
    both=out["_merge"]=="both"
    out["max_abs_delta"]=np.nan
    for idx in out.index[both]:
        delta=max(abs(float(out.loc[idx,c+"_old"])-float(out.loc[idx,c+"_new"])) for c in COLS)
        out.loc[idx,"max_abs_delta"]=delta
        out.loc[idx,"kind"]=("equal" if delta==0 else "rounding_consistent_candidate"
                             if rounding_bound is not None and delta<=rounding_bound+1e-9 else "review_price_basis")
    return out
small=base.copy();small.loc[1,"close"]+=0.004
r=compare(small,base,rounding_bound=0.005)
assert (r["kind"]=="rounding_consistent_candidate").sum()==1
shifted=base.copy();shifted["trade_date"]=days[1:11]
s=compare(shifted,base)
assert set(s["kind"]) >= {"only_old","only_new","review_price_basis"}
biased=base.copy();biased[COLS]=biased[COLS]+0.2
b=compare(biased,base)
assert (b["kind"]=="review_price_basis").all()
print(r[["trade_date","kind","max_abs_delta"]]);print(s[["trade_date","kind"]])
print(b[["trade_date","max_abs_delta"]])
```

##### 4. 新源读取与旧文件验收分开

下面SDK调用只提供一侧数据。Key从QUANTDASH_API_KEY读取，返回实际窗口不必恰好等于旧CSV的两周；例子没有执行联网或读取用户文件。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    new=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if new.empty:raise ValueError("empty_window")
new=new[["symbol","trade_date","open","high","low","close"]].copy()
# old需来自自己有权使用且已核对日期/复权/精度合同的CSV。
# old=pd.read_csv("old-prices.csv",dtype={"symbol":"string","trade_date":"string"})
# report=compare(old,new,rounding_bound=None)  # 精度证据不足，不自动解释成舍入。
print(new.tail())
```

价格字段应保持数值，日期保留为明确格式的键。若比较美股或其他市场，还需额外核对市场日期定义和币种；不能把本例A股窗口的处理直接当作所有市场的验收结果。

##### 5. 保留残差，不替两家裁判

一个字段小误差可能符合舍入，也可能是报价修订恰好落在同一量级。固定偏差也需结合复权、日期和文件生成规则解释。报告应保留两个数值、残差、来源版本和待核原因，不只给一个通过布尔值。

本文仅支持OHLC样本对照，不证明成交量、成交额、延迟或权限相同。日期偏移候选必须人工核实后形成显式修订，禁止通过自动平移把错误藏掉；未经解释的差异仍是未完成项。

##### 6. FAQ

**Q：1. 两位小数的旧价可以统一用0.005吗？**

**A：** 只有确认旧数据按最近值舍入且单位相同才有这个量级依据；它仍是候选解释而非真因证明。

**Q：2. 为什么不用内连接后直接算平均误差？**

**A：** 这会丢掉两边独有日期，整体错位可能被剩余样本掩盖。

**Q：3. OHLC都一致就能验收全部接口吗？**

**A：** 不能，量额、覆盖、可用时点和其他市场需分别测试。

##### 7. 小结

价差报告应展示证据与剩余疑点。对齐键、保存两侧数值、谨慎解释残差，迁移结果才可继续复核。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-21_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第219行｜迁移股票名称表时别把全称当主键：怎样保留公司改名记录供历史回看？

标题：股票名称表迁移：代码作键，改名事件与当前展示分开存

摘要：用同名两股和一股两名的合成事件表说明历史展示、获知时点与当前元数据的边界。

正文：

**一句话回答：** 以明确代码维持记录身份，当前名称只作展示；历史名称需要单独的出处、生效日和获知时点，不能由今天的name反写过去。

##### 1. 一张当前名称表不等于名称历史

若行情、研究标签和文件目录都靠公司全称连接，改名会使旧记录看起来失去对应关系。相反，两只不同证券的简称相同，又可能被误合成同一条。这类问题与价格读取是否成功无关，是主键和时间合同的问题。

先让K线继续按代码与日期索引，展示名放在附加表中。代码本身也不保证永远对应同一法律实体；历史代码变更、合并与跨市场映射需要其他证据，不能通过同名或近似名称推断。

##### 2. 把历史事件与当前观测分层

QuantDash instruments.get单代码返回字典，可核对symbol、name、exchange。模型并没有承诺完整名称沿革、旧代码重用或更名生效公告。读取当前名字时，只能记录这次观测。

| 资料 | 应保留的时间 | 用途 |
| --- | --- | --- |
| 当前名称快照 | observed_at | 当前展示 |
| 有出处的改名事件 | effective和recorded | 有条件的历史回看 |
| 已交付历史报表 | asof及输入版本 | 重现当时展示 |

生效日回答名字何时开始适用，获知日回答研究者何时拥有这条资料。只按生效日期连接，有可能让历史研究提前知道后来才补入的消息。

##### 3. 两只同名股票与一股改名的夹具

下面是人工事件，不对应真实公司公告。新甲在合成表中既是A的新名字，也是B一直使用的名字；查询按代码完成，不靠名字聚合。一次历史报表被复制保留，后续事件不覆写它。

```python
from datetime import date
from copy import deepcopy
# 合成改名事件：生效日期与研究者获知日期分开。
events=[{"symbol":"SYN_A","effective":"2020-01-01","recorded":"2020-01-01","name":"甲公司","source":"synthetic-v1"},
        {"symbol":"SYN_A","effective":"2024-01-05","recorded":"2024-01-06","name":"新甲","source":"synthetic-v2"},
        {"symbol":"SYN_B","effective":"2020-01-01","recorded":"2020-01-01","name":"新甲","source":"synthetic-other"}]
def name_asof(symbol,day,knowledge_day,history):
    keys=[(r["symbol"],r["effective"],r["recorded"]) for r in history]
    if len(keys)!=len(set(keys)):raise ValueError("ambiguous_name_event")
    selected=[r for r in history if r["symbol"]==symbol
              and date.fromisoformat(r["effective"])<=date.fromisoformat(day)
              and date.fromisoformat(r["recorded"])<=date.fromisoformat(knowledge_day)]
    if not selected:return None
    return max(selected,key=lambda r:(r["effective"],r["recorded"]))["name"]
assert name_asof("SYN_A","2024-01-05","2024-01-05",events)=="甲公司"
assert name_asof("SYN_A","2024-01-05","2024-01-06",events)=="新甲"
assert name_asof("SYN_B","2024-01-05","2024-01-06",events)=="新甲"
# 生成过的历史展示是独立快照，后来获知改名不覆写它。
report={"symbol":"SYN_A","asof":"2024-01-04","name":"甲公司"}
frozen=deepcopy(report)
current={"SYN_A":"新甲","SYN_B":"新甲"}
assert report==frozen and len(current)==2
print(report);print({s:name_asof(s,"2024-01-05","2024-01-06",events) for s in current})
```

##### 4. SDK接入只追加当前快照

认证从QUANTDASH_API_KEY读取。下段核对一个代码的当前资料，缺名称或交易所即保留未完成，不用后缀或模糊搜索猜出名称。它未执行真实查询。

```python
from quantdash import QuantDash
from datetime import datetime,timezone
with QuantDash(max_retries=0) as qd:
    item=qd.instruments.get("600519.SH")
if item.get("symbol")!="600519.SH" or not item.get("name") or not item.get("exchange"):
    raise ValueError("current_metadata_incomplete")
observation={"symbol":item["symbol"],"name":item["name"],"exchange":item["exchange"],
             "observed_at":datetime.now(timezone.utc).isoformat(),"kind":"current_metadata_snapshot"}
print(observation)
# 不自动添加effective字段；当前元数据不是更名公告或完整名称历史。
```

当前快照可供新报表显示，但不能直接当成过去的事件表。若要更新历史名称，需要另外提供可使用的公告或资料，以及准确日期；存储时间也不应冒充事件的生效时间。

##### 5. 回看与纠错都需要版本

同一事件可能在以后被更正。可以追加带新记录时间的版本，再决定哪份资料在某次研究中可见，保留此前报表和输入清单。对没有历史证据的日期，应该显示名称未确认或仅显示代码，而不是默认套用今天的名字。

本文仅支持本地事件选择与当前元数据分层，不代表提供完整历史名称服务。跨市场发行人身份、退市及代码重用等场景还需要单独的证券身份合同。名称表迁移成功，只能说明已核过的范围可以重现。

##### 6. FAQ

**Q：1. 同简称能证明是同一家公司吗？**

**A：** 不能。至少保持证券代码和市场身份，不通过名字合并价格记录。

**Q：2. observed_at可以直接作改名生效日吗？**

**A：** 不可以，它只是你读取资料的时点；生效日必须有独立出处。

**Q：3. 历史报表需要随当前名字一起更新吗？**

**A：** 应先保留当时版本，新的展示需求可以形成新报表，而不是覆写用于复现的历史交付。

##### 7. 小结

把代码身份、当前展示与历史事件分开。名字可以变化，过去的报表和当时可见的资料应仍能被准确解释。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-21_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第232行｜从公开网页的收盘价 CSV 换成 QuantDash 日线，如何把价差归类为能解释和待复核？

标题：旧CSV和新日线价格不一样，怎样分清小数差、日期错位与口径问题？

摘要：以三组离线残差实验说明为什么小误差不能自动解释、日期不能静默平移。

正文：

**一句话回答：** 先问两条价格是否属于同一标的、同一天和同一口径，再讨论差多少；差异的形状提供线索，不替代来源说明。

##### 1. 看起来只差一点，并不代表问题很小

换掉旧网页CSV后，最自然的做法是随手抽几天收盘价。数值接近时就放心，差得多时又想选一个“更准”的来源。但价格比较之前，旧文件究竟保存了什么往往还没有被确认。

文件可能在不同时间导出、采用不同复权或日期标记。这里不评价供应商精度，而是给出一份能把疑点留下的对照表。旧文件授权和导出规则不明确时，要先承认它是待核材料，而不是由新接口替它补齐出处。

##### 2. 三种差异应留下不同证据

同一天同一代码才能进入价格对照。外连接还能保留单边日期，重复键则应直接拒绝。价格口径未对齐时，不适合用一个宽松误差阈值强行判为相同。

| 看见什么 | 下一步查什么 |
| --- | --- |
| 只有一个细小小数差 | 旧文件舍入规则、修订情况 |
| 两端缺行且中间整段不合 | 日期含义、时区与错位 |
| 很多日期出现近似偏差 | 复权、币种、资料版本 |

即使误差符合两位显示的量级，也不能说原因已经确定。报告里应使用“候选”这样的状态，把事实与解释分开。

##### 3. 先让人工错误暴露出来

同一段价格用三份修改副本测试：一个值改变0.004、日期整体错一格、所有OHLC加上固定差值。下面只是人工观测键，不是对真实交易日和服务准确率的测量。

```python
import pandas as pd
import numpy as np
COLS=["open","high","low","close"]
days=pd.bdate_range("2024-01-02",periods=11).strftime("%Y-%m-%d")
base=pd.DataFrame([{"symbol":"SYN_A","trade_date":d,"open":10+i,"high":12+i,
                    "low":9+i,"close":11+i} for i,d in enumerate(days[:10])])
def compare(old,new,rounding_bound=None):
    keys=["symbol","trade_date"]
    for f in [old,new]:
        if f.duplicated(keys).any():raise ValueError("duplicate_keys")
        if not np.isfinite(f[COLS].to_numpy(dtype=float)).all():raise ValueError("invalid_price")
    out=old.merge(new,on=keys,how="outer",validate="one_to_one",suffixes=("_old","_new"),indicator=True)
    out["kind"]=out["_merge"].astype(str).map({"left_only":"only_old","right_only":"only_new","both":"unclassified"})
    both=out["_merge"]=="both"
    out["max_abs_delta"]=np.nan
    for idx in out.index[both]:
        delta=max(abs(float(out.loc[idx,c+"_old"])-float(out.loc[idx,c+"_new"])) for c in COLS)
        out.loc[idx,"max_abs_delta"]=delta
        out.loc[idx,"kind"]=("equal" if delta==0 else "rounding_consistent_candidate"
                             if rounding_bound is not None and delta<=rounding_bound+1e-9 else "review_price_basis")
    return out
small=base.copy();small.loc[1,"close"]+=0.004
r=compare(small,base,rounding_bound=0.005)
assert (r["kind"]=="rounding_consistent_candidate").sum()==1
shifted=base.copy();shifted["trade_date"]=days[1:11]
s=compare(shifted,base)
assert set(s["kind"]) >= {"only_old","only_new","review_price_basis"}
biased=base.copy();biased[COLS]=biased[COLS]+0.2
b=compare(biased,base)
assert (b["kind"]=="review_price_basis").all()
print(r[["trade_date","kind","max_abs_delta"]]);print(s[["trade_date","kind"]])
print(b[["trade_date","max_abs_delta"]])
```

##### 4. 真实日线只作为另一侧资料

显式period和adjust可以使新侧口径清楚。旧CSV则应先确认自己的定义，再提供给比较函数。缺少精度证据时保持rounding_bound=None，宁可保留待复核。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    new=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if new.empty:raise ValueError("empty_window")
new=new[["symbol","trade_date","open","high","low","close"]].copy()
# old需来自自己有权使用且已核对日期/复权/精度合同的CSV。
# old=pd.read_csv("old-prices.csv",dtype={"symbol":"string","trade_date":"string"})
# report=compare(old,new,rounding_bound=None)  # 精度证据不足，不自动解释成舍入。
print(new.tail())
```

认证由环境变量QUANTDASH_API_KEY提供，不把它存进CSV。当前账户能否读取所选窗口仍需独立确认，示例未调用真实服务，也没有为两边缺失日期补造价格。

##### 5. 一致的部分与尚未解释的部分一起交付

与其只展示平均误差，不如保留逐日两侧OHLC、键匹配情况和最大绝对差，再把可能原因列成复核清单。平均值会压低局部问题的可见性，也解释不了为何日期对不上。

这套方法不代表全接口质量验收。OHLC匹配不能证明量额、覆盖和实时性；发现日期偏移也不能自动移行修复。每一次修订都应说明依据并保留旧对照，避免比较程序自己制造“已经一致”的结论。

##### 6. FAQ

**Q：1. 小差异能直接忽略吗？**

**A：** 只有符合你预先规定且有依据的合同才可接受；未解释的小差异仍应留在记录中。

**Q：2. 找到错一格的样子能自动挪日期吗？**

**A：** 不能，先核日期定义与来源，再单独做有记录的修订。

**Q：3. 为什么保留单边缺行？**

**A：** 因为缺少哪些日期本身就是迁移证据，删掉会让比较只看到好看的部分。

##### 7. 小结

把价差变成可追踪的记录，比选一个看起来更可信的数字更有用。解释可以逐步补齐，两侧事实应始终保留。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-21_1500_B_csdn -->
#### CSDN

来源：Sheet2 第236行｜把 Tushare 日线包装成旧函数后，哪些列宁愿显式报不支持？

标题：Tushare日线迁移的最小兼容层：OHLC可用，缺证列明确拒绝

摘要：用同一夹具验证价格调用方通过、盘后量或昨收语义需求报错，避免填零兼容。

正文：

**一句话回答：** 兼容层应按旧应用实际需要的合同逐列核对，只映射有证据的价格字段；名称接近而语义或单位未核实的列，宁可明确报不支持。

##### 1. 函数返回了一张表，不等于旧合同成立

迁移旧Tushare日线函数时，很容易先把列名补齐，让后面的脚本继续运行。问题在于，pre_close、pct_chg、量额和盘后字段可能各有定义，填一个零或按相邻close随便推导，会让缺失变成无声的假兼容。

应先检查旧应用真正消费哪些列，而非追求复刻所有返回字段。本文不承诺实现Tushare当前daily完整契约；示例只接纳明确核过的OHLC最小集合，其他需求保留拒绝原因。

##### 2. 支持范围必须能从代码看出来

QuantDash原始紧凑K线模型允许可选prev_close，但0.1.0的DataFrame转换不会复制它。即使某份字典带有这个键，也不能未经语义核查就改名为旧合同的pre_close。

| 旧应用需求 | 本例处理 |
| --- | --- |
| 明确日线OHLC | 校验键与价格后提供副本 |
| pre_close、pct_chg | 语义未等价验证，拒绝 |
| vol、amount | 单位合同未核实，不猜换算 |
| 盘后成交量 | 不用普通volume代替 |

这不是宣称这些字段永远不可获得，而是本轮兼容范围没有足够依据。范围以后扩大，应增加独立证据、转换规则和新验收，而不是悄悄改掉旧接口的默认行为。

##### 3. 同一个夹具让两种调用方得到不同结果

人工样本提供OHLC及一个名为prev_close的输入。只需要价格的调用方成功，要求盘后量或其他缺证列的调用方明确失败；这个可选输入不会让不支持范围自动扩张。

```python
import pandas as pd
import numpy as np
SUPPORTED={"symbol","trade_date","open","high","low","close"}
class UnsupportedFields(ValueError):pass
def legacy_view(frame,requested,period,adjust):
    if period!="1d" or adjust!="none":raise ValueError("price_basis_not_approved")
    missing_contract=set(requested)-SUPPORTED
    if missing_contract:raise UnsupportedFields("unsupported:"+",".join(sorted(missing_contract)))
    if not set(requested).issubset(frame.columns):raise ValueError("source_field_missing")
    if frame.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_source_key")
    prices=frame[["open","high","low","close"]].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or (prices<=0).any():raise ValueError("invalid_ohlc")
    if (frame["high"]<frame[["open","close","low"]].max(axis=1)).any():raise ValueError("invalid_high")
    if (frame["low"]>frame[["open","close","high"]].min(axis=1)).any():raise ValueError("invalid_low")
    return {"frame":frame[list(requested)].copy(),
            "contract":{"period":period,"adjust":adjust,"source":"synthetic_or_reviewed_quantdash",
                        "unsupported":["pre_close","pct_chg","vol","amount","after_hours_volume"]}}
fixture=pd.DataFrame([{"symbol":"SYN_A","trade_date":"2024-01-02","open":10.,"high":12.,"low":9.,"close":11.,"prev_close":10.}])
price_fields=["symbol","trade_date","open","high","low","close"]
price_user=legacy_view(fixture,price_fields,"1d","none")
assert price_user["frame"]["close"].iloc[0]==11
for field in ["pre_close","pct_chg","vol","amount","after_hours_volume"]:
    try:legacy_view(fixture,price_fields+[field],"1d","none");raise AssertionError("缺证字段本应拒绝")
    except UnsupportedFields as exc:assert field in str(exc)
print(price_user["frame"]);print(price_user["contract"])
```

##### 4. SDK读取层保持真实口径

下面只准备不复权日线价格，Key由QUANTDASH_API_KEY读取，实际窗口与权限以响应为准。它没有联网执行，也没有从第三方抓取未授权数据。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty:raise ValueError("empty_source")
view=legacy_view(bars,["symbol","trade_date","open","high","low","close"],"1d","none")
print(view["frame"].tail())
# 旧函数需要的其他列必须另有语义、单位与来源证据，不能填0伪装兼容。
```

如果旧函数依赖日期格式或排序，还要在应用合同里明确处理。不能只因两源股票代码长得相同，就省略身份核对；同样不能把另一种复权价格送入只验过none的分支。

##### 5. 明确失败比虚构全字段兼容更可维护

错误里保留需要的字段集合和不支持原因，调用方就能决定是缩小需求、保留原因子管道，还是补充证据后开发新适配。不要通过全表填0、全局rename或自动换算让旧策略误以为资料完整。

本文仅支持有边界的本地价格视图，不代表完整替代所有Tushare功能。真实数据修订、覆盖、量额单位和盘后定义仍需各自确认；静态合同检查也不是当前账户或整套策略的运行实测。

##### 6. FAQ

**Q：1. 原始响应有prev_close，就能叫旧pre_close吗？**

**A：** 不能直接认定，复权和日期含义需核对；DataFrame与原始字典的字段还可能不同。

**Q：2. 量额先除以一个常数能继续吗？**

**A：** 没有明确单位证据就不应换算，数值看似合理也不代表合同等价。

**Q：3. 旧应用只用OHLC也要拒绝所有迁移吗？**

**A：** 不必，可以明确支持已核实的最小范围，并让超出范围的调用方单独报错。

##### 7. 小结

兼容的目标是让旧需求得到真实输入，而不是让所有列名看起来齐全。支持与拒绝都有明确理由，迁移才可逐步扩展。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-21_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第223行｜同一段 Python 代码先看涨跌再看未来：怎样给特征做一次未来数据扰动测试？

标题：给行情特征做未来扰动：三根后续bar能否改变过去的值？

摘要：用固定人工快照比较尾随均线、错误居中窗口和全表标准化，保留完整前缀及预热缺值。

正文：

**一句话回答：** 固定同一份历史快照，只改变截止日之后的输入，再比较过去特征是否逐点不变；前缀变化说明存在未来依赖线索，但单项通过不是整套策略免责。

##### 1. 图形合理不等于特征只用了过去

滚动指标画出来很平滑，仍可能把后面的数据带进早先值。常见例子包括居中窗口，以及先用整张表计算均值标准差再回填每个日期。回测表看似完整，信息可得时间却已经被改写。

未来扰动测试只回答一个窄问题：改变未来输入会不会改变过去输出。它不看收益是否好看，也不需要真实极端行情；应先固定原始快照，使其他因素保持不变。

##### 2. 比较时必须把输入变化控制住

截止日之前的价格、键、参数与索引都应完全相同，仅让未来三根人工值显著变化。不要一边重新抓数据，一边用新旧结果比较，否则历史修订和复权变化会混入，无法区分是代码依赖还是输入版本改变。

| 算法 | 本例预期 | 原因 |
| --- | --- | --- |
| 尾随3根均线 | 历史前缀不变 | 每点只用当前及过去 |
| 居中3根均线 | 边界前缀变化 | 包含后续一根 |
| 全表标准化 | 多处前缀变化 | 均值标准差使用未来 |

预热期NaN也属于输出合同，应比较缺值位置，不先删掉它们。给差异设置容忍度时，也要区分浮点实现误差与实质依赖，不能用宽容忍阈值掩盖明显变化。

##### 3. 只改未来三根的离线对照

十二个人工观测键并非实际交易日历。代码验证过去输入未改，再将三种函数的历史前缀分别比较。错误函数故意保留作对照，不应用在正式策略中。

```python
import pandas as pd
# 人工十二根bar，所有价格仅用于依赖方向演示。
frame=pd.DataFrame({"trade_date":pd.date_range("2024-01-01",periods=12),
                    "close":[10.,11.,12.,11.,13.,12.,14.,13.,15.,14.,16.,15.]})
cutoff=frame.loc[8,"trade_date"]
changed=frame.copy(deep=True)
future=changed["trade_date"]>cutoff
assert future.sum()==3
changed.loc[future,"close"]*=1000
assert changed.loc[~future].equals(frame.loc[~future])
def trailing(f):return f["close"].rolling(3,min_periods=3).mean()
def centered(f):return f["close"].rolling(3,min_periods=3,center=True).mean()
def whole_sample_scale(f):
    x=f["close"];return (x-x.mean())/x.std(ddof=0)
def prefix_unchanged(function,before,after,through):
    a=function(before).loc[before["trade_date"]<=through]
    b=function(after).loc[after["trade_date"]<=through]
    return a.equals(b)  # 同一索引、相同缺值位置与数值；不先删NaN。
checks={"trailing_ma":prefix_unchanged(trailing,frame,changed,cutoff),
        "centered_ma":prefix_unchanged(centered,frame,changed,cutoff),
        "whole_sample_z":prefix_unchanged(whole_sample_scale,frame,changed,cutoff)}
assert checks=={"trailing_ma":True,"centered_ma":False,"whole_sample_z":False}
print(checks)
# 通过不代表收盘信号可以按同一收盘价成交，信号可用时间仍要另验。
```

##### 4. 真实样本先固定，再进入同一检查

SDK负责提供显式口径的日线，Key从QUANTDASH_API_KEY读取。下面只展示固定样本的准备步骤，没有执行联网或回测。实际数据应另记来源、请求参数和内容身份。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    frozen=qd.klines.get("600519.SH",period="1d",count=60,adjust="none",to_dataframe=True)
if frozen.empty or frozen["trade_date"].duplicated().any():raise ValueError("invalid_snapshot")
frozen=frozen.sort_values("timestamp").reset_index(drop=True)
frozen["trade_date"]=pd.to_datetime(frozen["trade_date"])
# 先保存自己的固定样本与参数；比较时只复制该快照，不再次拉取新版本混入修订。
print(frozen[["symbol","trade_date","close"]].tail())
```

是否采用调整价应由研究问题决定；本例用none减少口径歧义，不证明其他调整没有修订。后续扰动必须在同一快照副本上进行，不能把不同下载时点的两张表当作只改变了未来。

##### 5. 通过一项后还要检查可用时间和全流程

尾随均线在这个夹具中前缀不变，只能说明这次依赖方向检查没有发现问题。信号若用收盘后才能得到的字段，仍不能按同一收盘价假设成交；全样本选股、未来标签、训练划分和证券池也可能带来其他信息问题。

本文仅支持对单项特征做本地扰动审查，不提供完整策略无偏保证。应将未通过的函数、最早变化日期、输入版本和参数一起记录，再定位依赖位置；修复后形成新验收，而不覆盖旧失败记录。

##### 6. FAQ

**Q：1. 前缀不变就能证明策略没有未来信息吗？**

**A：** 不能，这只检查当前函数和样本，数据可用时间、证券池、训练流程及成交模型仍需单独审查。

**Q：2. 为什么不删掉均线开始的NaN再比较？**

**A：** 预热缺值位置本身也是合同，删掉可能遮住索引或窗口对齐问题。

**Q：3. 两次下载结果不同能用此测试判错吗？**

**A：** 先固定同一快照，否则资料修订与口径变化会混入，不能单独归因给函数。

##### 7. 小结

让未来输入只能影响它之后的结果，是一项可检查的要求。保存固定样本、对照错误函数并记录前缀差异，能把看似合理的图形变成更具体的证据。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-21_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第236行｜把 Tushare 日线包装成旧函数后，哪些列宁愿显式报不支持？

标题：旧股票函数已经能运行，为什么还要让它对某些字段报不支持？

摘要：解释最小兼容合同如何保留缺口，完整演示价格需求通过和未核字段拒绝。

正文：

**一句话回答：** 让旧代码继续运行不应以编造输入为代价；只支持确认过的字段，能避免一个默认值把研究前提悄悄改掉。

##### 1. 看似顺利的迁移可能只是把缺口填平了

旧函数下游若只看列是否存在，兼容层填一个0就能让计算继续。但缺少盘后量、昨收定义或单位信息并没有因此解决，只是错误从显式报错变成了错误结果。

从Tushare流程迁移时，应先知道旧应用实际要求什么。这里采用一份明确的最小价格合同，不把它宣传成当下daily全部字段的等价实现，也不依赖同名来判断支持范围。

##### 2. 名称与意义之间还有一次核查

K线模型中的可选prev_close，不能因为名字像就换成旧pre_close。0.1.0日线DataFrame还不复制这个可选数组；数据形态不同，能看到的字段也不同。

| 想继续做什么 | 应怎样回应 |
| --- | --- |
| 使用已核实的OHLC | 给出经过检查的价格副本 |
| 要求未经核对的昨收或涨跌幅 | 说明不支持的语义 |
| 消费量额 | 先明确单位，不靠猜比例 |
| 消费盘后成交量 | 保留缺项，不借普通volume冒充 |

一列目前被拒绝，只说明这次合同没有证据，不等于产品永远没有相关能力。后续扩大范围要有独立的资料和验收版本，而不是静默放宽。

##### 3. 同一张人工表怎样保护两类旧程序

以下样本包含价格，还故意加了prev_close。只用OHLC的程序获得结果；要求额外列的程序收到明确错误。这样“多看见一个键”也不会让适配器自动承诺更多语义。

```python
import pandas as pd
import numpy as np
SUPPORTED={"symbol","trade_date","open","high","low","close"}
class UnsupportedFields(ValueError):pass
def legacy_view(frame,requested,period,adjust):
    if period!="1d" or adjust!="none":raise ValueError("price_basis_not_approved")
    missing_contract=set(requested)-SUPPORTED
    if missing_contract:raise UnsupportedFields("unsupported:"+",".join(sorted(missing_contract)))
    if not set(requested).issubset(frame.columns):raise ValueError("source_field_missing")
    if frame.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_source_key")
    prices=frame[["open","high","low","close"]].to_numpy(dtype=float)
    if not np.isfinite(prices).all() or (prices<=0).any():raise ValueError("invalid_ohlc")
    if (frame["high"]<frame[["open","close","low"]].max(axis=1)).any():raise ValueError("invalid_high")
    if (frame["low"]>frame[["open","close","high"]].min(axis=1)).any():raise ValueError("invalid_low")
    return {"frame":frame[list(requested)].copy(),
            "contract":{"period":period,"adjust":adjust,"source":"synthetic_or_reviewed_quantdash",
                        "unsupported":["pre_close","pct_chg","vol","amount","after_hours_volume"]}}
fixture=pd.DataFrame([{"symbol":"SYN_A","trade_date":"2024-01-02","open":10.,"high":12.,"low":9.,"close":11.,"prev_close":10.}])
price_fields=["symbol","trade_date","open","high","low","close"]
price_user=legacy_view(fixture,price_fields,"1d","none")
assert price_user["frame"]["close"].iloc[0]==11
for field in ["pre_close","pct_chg","vol","amount","after_hours_volume"]:
    try:legacy_view(fixture,price_fields+[field],"1d","none");raise AssertionError("缺证字段本应拒绝")
    except UnsupportedFields as exc:assert field in str(exc)
print(price_user["frame"]);print(price_user["contract"])
```

##### 4. 真实读取之后仍走最小视图

SDK只做明确的日线不复权请求，再把数据交给同一个范围检查。没有联网执行这段代码，Key由环境读取；返回多少行与当前账户是否可用应据实记录。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if bars.empty:raise ValueError("empty_source")
view=legacy_view(bars,["symbol","trade_date","open","high","low","close"],"1d","none")
print(view["frame"].tail())
# 旧函数需要的其他列必须另有语义、单位与来源证据，不能填0伪装兼容。
```

身份、日期格式、排序和口径都需要相同的明示规则。把旧脚本里的函数名保持不变，并不能让不同价格定义自然等价；遇到未确认字段，应让调用方看到缺口。

##### 5. 报错应帮助决定下一步，而不是遮住问题

有边界的错误可以告诉维护者：这条价格路径已可用，但另一个因子或盘后需求仍应留在原管道，或等新证据后另做适配。反之，一个填零后的完整表会使维护者误判迁移范围。

本文不支持全字段兼容承诺，也不把静态字段检查当作实测。没有核实的量额单位、覆盖与修订仍是待完成项。分阶段迁移能够交付真实可用的部分，同时让尚未解决的部分保持可见。

##### 6. FAQ

**Q：1. 显式报不支持会不会太保守？**

**A：** 它准确表达当前证据边界，比提供一个可运行但含义不明的列更可追踪。

**Q：2. 为什么不给缺少的百分比自己算一个？**

**A：** 自算值可以另命名并注明公式，但不能未经定义核对就冒充旧接口同名字段。

**Q：3. 以后能逐步加入更多列吗？**

**A：** 可以，先补齐语义、单位和来源证据，再形成新的有验收的合同版本。

##### 7. 小结

把可支持的部分做实，把缺证部分说清。迁移成功应由真实合同定义，而不是由是否还能跑完一段旧程序定义。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-21_1300_C_csdn -->
#### CSDN

来源：Sheet2 第233行｜从 yfinance 切美股周线以前，先确认你的脚本要原价还是调整价

标题：美股周线迁移：为原价展示和调整价研究建立两份合同

摘要：人工变价历史展示两种价格序列的差异，显式固定周线和adjust，记录旧库实际参数。

正文：

**一句话回答：** 迁移周线前，先把原价展示与调整价研究分流，记录旧库版本和实际参数；两边都叫close，不代表可以互换。

##### 1. 默认设置变化会改变研究问题

从yfinance旧报表切换读取层时，风险不只是函数名不同。旧脚本可能显式配置过调整参数，也可能依赖某个版本的默认选择。只记住“以前下载的是周线”，不足以确定原价还是调整价。

本文不声明yfinance当前默认值，而是要求从本地版本、脚本和实际调用记录恢复合同。周线原价可以用于价格展示，但本人持仓成本仍来自独立账本；发生拆分或份额变化时，不能仅用周收盘价重新定义成本。

##### 2. 给每条数据流加上用途标签

QuantDash 0.1.0的周期枚举含1w，adjust可显式传none、forward等值。这只证明客户端可表达请求，不保证某账户在某市场、日期均有完整资料。

| 用途 | 本文选择 | 额外要求 |
| --- | --- | --- |
| 原价行情展示 | 1w、none | 日期、币种一致 |
| 调整价格研究 | 1w、forward | 调整定义及窗口版本明确 |
| 本人持仓成本 | 独立成交与份额账本 | 不从周线推导 |

研究选择forward是此例自己的合同，不表示所有研究只能用这种调整。两家同名调整也不保证算法相同；涉及分红、拆分和修订的等价性必须另外核实。

##### 3. 人工变价序列让口径差异可见

两条四周人工价格刻意不同。W3原价变化为负50%，另一条人工调整序列变化为0；这只是说明输入改变会改变算式，不是实际拆分事件或任何供应商计算结果。

```python
import pandas as pd
import math
# 人工变价历史；不是AAPL真实走势，也不代表任何供应商的复权公式。
raw=pd.DataFrame({"week":["W1","W2","W3","W4"],"close":[100.,102.,51.,52.]})
adjusted=pd.DataFrame({"week":["W1","W2","W3","W4"],"close":[50.,51.,51.,52.]})
bundle={"display":{"basis":"raw","adjust":"none","currency":"USD","frame":raw},
        "research":{"basis":"adjusted","adjust":"forward","currency":"USD","frame":adjusted}}
def select(purpose,streams):
    wanted={"display":("raw","none"),"research":("adjusted","forward")}[purpose]
    item=streams[purpose]
    if (item["basis"],item["adjust"])!=wanted:raise ValueError("basis_mismatch")
    if item["currency"]!="USD" or item["frame"]["week"].duplicated().any():raise ValueError("contract_mismatch")
    frame=item["frame"].copy()
    if not frame["close"].map(lambda x:pd.notna(x) and math.isfinite(x)).all() or (frame["close"]<=0).any():raise ValueError("invalid_close")
    frame["price_change"]=frame["close"]/frame["close"].shift(1)-1
    return frame
shown=select("display",bundle);study=select("research",bundle)
assert shown.loc[2,"price_change"]==-0.5 and study.loc[2,"price_change"]==0
bad={**bundle,"display":bundle["research"]}
try:select("display",bad);raise AssertionError("口径本应拒绝")
except ValueError as e:assert str(e)=="basis_mismatch"
print(shown);print(study)
```

##### 4. 真实读取时把参数写进记录

Key由QUANTDASH_API_KEY读取。下面打印安装版本，并分别请求两种显式口径；没有执行真实查询，返回根数、实际日期与权限须运行者核对。

```python
from quantdash import QuantDash
from importlib.metadata import version,PackageNotFoundError
print({"quantdash_version":version("quantdash")})
try:old_version=version("yfinance")
except PackageNotFoundError:old_version="not_installed"
print({"legacy_library_version":old_version})
# 旧脚本参数还需从自己的配置/调用记录核对，不能凭库版本猜auto_adjust等设置。
with QuantDash(max_retries=0) as qd:
    display=qd.klines.get("AAPL.US",period="1w",count=12,adjust="none",to_dataframe=True)
    research=qd.klines.get("AAPL.US",period="1w",count=12,adjust="forward",to_dataframe=True)
for name,frame in [("display",display),("research",research)]:
    if frame.empty or frame["trade_date"].duplicated().any():raise ValueError(name+"_window_invalid")
    print(name,frame[["timestamp","trade_date","close"]].tail())
```

导入数据后还应保存source、period、adjust、币种和观测时间，不要仅把两个DataFrame命名成old和new。若旧库已经不在环境里，不能把not_installed当作旧版本号，应从已有环境清单恢复；没有证据就保留未完成。

##### 5. 价格变化不能冒充完整投资回报

周线相邻价格比值没有包含个人现金流、交易费用、税务或实际份额变化。即使用调整价，也不能不加核对就称为个人总回报。当前周若未结束，还需避免把暂时观测与完整周比较。

本文仅支持口径分流与样本检查，不证明供应商算法等价，也不保证所有美股周线可用。对于旧结果，应保留输入版本，口径修订后形成新结果，而不是用新价格覆写过去的验证。

##### 6. FAQ

**Q：1. 可以把旧auto_adjust值直接改名为adjust吗？**

**A：** 不应盲目映射，先核对旧版本参数含义，再明确选择新合同。

**Q：2. 原价展示就能算出持仓成本吗？**

**A：** 不能。真实成本和拆分后的份额需要个人账本，行情价格只是独立参考。

**Q：3. 调整后周变化为0意味着没有损益吗？**

**A：** 示例只展示人工价格序列的比值，不包括实际持仓和现金流，不能推出个人损益。

##### 7. 小结

先决定每条价格流服务什么用途，再选择API参数。用途、版本与价格定义一起留下，比一个无标签close列更可复现。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-21_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第220行｜选数据源备份个人 ETF 数据时，怎样保留分红份额与股票拆分以外的独立输入？

标题：备份ETF价格时，怎样把分红现金与再投资份额留在独立账本？

摘要：用人工ETF价格和两笔个人事件绘制价格指数与账户指数，区分市场行情和账户事实。

正文：

**一句话回答：** ETF行情负责价格，个人账本负责分红到账与再投资份额；两者可以对齐展示，却不能由一条调整价格自动推导个人收益。

##### 1. 换行情接口不会补齐个人现金流

备份ETF研究数据时，如果只留一列调整后收盘价，很容易把基金价格变化、自己的分红到账与再投份额混为一件事。对价格研究而言，调整序列可能有明确用途；对个人账户而言，还要知道是否选择再投、何时成交、多少份额及发生了哪些费用。

这些账户事实不属于一根OHLCV记录。迁移行情层时应先保留自己的原始账本，不能因为新接口返回一段更完整的价格，就认定以前缺少的现金流也已恢复。

##### 2. 三种输入分别保存身份

本例使用同一人工币种，日末先应用当天已确认的账本事件，再用市场价格估值。真实系统若事件存在更细时间顺序，应保存时间戳及成交依据，不能只凭日期猜执行次序。

| 输入 | 本例用途 | 不代表 |
| --- | --- | --- |
| 不复权价格 | 市场价格参考 | 个人成交价 |
| 分红到账现金 | 账户现金增加 | 官方基金分红数据库 |
| 再投成交与份额 | 现金减少、份额增加 | API自动执行再投资 |

股票拆分等公司行动也是独立的份额/事件合同，不能用它替代ETF个人现金分红。本例没有外部入金和出金，若存在，需要另作现金流调整，不能继续直接用终值比初值。

##### 3. 一笔分红与一笔再投的人工演示

四天价格与两笔事件都是合成数据。D1价格指数下降，但现金到账使账户指数上升；D2再投将现金转成份额。代码保留两条曲线，不让它们共享一个含糊的收益名称。

```python
from decimal import Decimal as D
import pandas as pd
import matplotlib.pyplot as plt
# 人工ETF价格与个人账本；同一假设币种，不含费用和税。
prices=[("D0","10"),("D1","9.9"),("D2","10"),("D3","10.2")]
events=[{"day":"D1","kind":"dividend","cash":"20"},
        {"day":"D2","kind":"reinvest","cash":"20","price":"10"}]
if len({x[0] for x in prices})!=len(prices):raise ValueError("duplicate_price_key")
if not {e["day"] for e in events}.issubset({x[0] for x in prices}):raise ValueError("unmatched_event_day")
shares,cash=D("100"),D("0")
rows=[]
for day,value in prices:
    price=D(value)
    if not price.is_finite() or price<=0:raise ValueError("invalid_price")
    for event in [e for e in events if e["day"]==day]:
        amount=D(event["cash"])
        if not amount.is_finite() or amount<=0:raise ValueError("invalid_event_cash")
        if event["kind"]=="dividend":cash+=amount
        elif event["kind"]=="reinvest":
            execution=D(event["price"])
            if not execution.is_finite() or execution<=0 or cash<amount:raise ValueError("invalid_reinvestment")
            cash-=amount;shares+=amount/execution
        else:raise ValueError("unknown_event")
    rows.append({"day":day,"price":price,"shares":shares,"cash":cash,"nav":shares*price+cash})
initial=rows[0]["nav"];first=rows[0]["price"]
for r in rows:r.update(price_index=r["price"]/first*100,account_index=r["nav"]/initial*100)
assert rows[1]["cash"]==D("20") and rows[2]["shares"]==D("102")
assert rows[1]["price_index"]==D("99") and rows[1]["account_index"]==D("101")
view=pd.DataFrame([{k:float(v) if isinstance(v,D) else v for k,v in r.items()} for r in rows])
view.plot(x="day",y=["price_index","account_index"]);plt.ylabel("synthetic index, start=100")
plt.show()
```

##### 4. SDK只接入市场价格这一侧

0.1.0客户端允许显式日线与adjust参数。示例ETF代码只是请求身份，不证明当前账户、日期或全部ETF都已覆盖。Key由QUANTDASH_API_KEY读取，下面未联网运行。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    market=qd.klines.get("510300.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if market.empty or market["trade_date"].duplicated().any():raise ValueError("market_window_invalid")
print(market[["symbol","trade_date","close"]].tail())
# 只取市场参考价；个人分红到账、成交和新增份额从自己的授权账本读取。
```

应记录实际返回日期、价格口径和来源版本，再同个人账本按明确日期对齐。缺bar时保留未估值状态，不把上一根价格无条件当今天的成交价；更不能将DataFrame里的close直接填入个人再投的execution列。

##### 5. 两条结果线各自能说明什么

价格指数衡量示例价格相对起点的变化；账户指数使用已给定的份额和现金，且假设无外部资金、费用及税。它不是对真实ETF投资回报的承诺，更不替代个人对账。图形只是展示，不是字段正确性的证明。

本文仅支持本地账本分层，不提供分红到账、净值或券商账户接口。真实分红权利、支付日、再投成交与拆分记录都需独立授权来源；不能通过复权方向名字相同来推定两家服务处理这些事件的方式一致。

##### 6. FAQ

**Q：1. 调整价已经考虑分红，还要保存现金吗？**

**A：** 价格调整定义与自己的实际到账不同，个人账本仍应独立保存，避免重复或遗漏。

**Q：2. 多出的份额能从close反推吗？**

**A：** 不能，需要自己的实际再投成交与份额记录；行情价格只作估值参考。

**Q：3. 有外部入金也能直接比较这条账户指数吗？**

**A：** 不可以，本例只适用无外部现金流的人工条件，应另选明示的现金流调整方法。

##### 7. 小结

价格归价格，现金与份额归账本。把两条来源合并展示而不混写事实，ETF数据迁移才不会把缺失的账户记录伪装成已经补齐。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-21_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第233行｜从 yfinance 切美股周线以前，先确认你的脚本要原价还是调整价

标题：换美股周线接口前，为什么要先问自己看的到底是哪种价格？

摘要：从周报变化与持仓成本的误用切入，完整演示原价和调整价分流及拒绝错配。

正文：

**一句话回答：** 原价、调整价与个人成本回答不同问题；先固定用途和旧脚本参数，再迁移周线，才能解释新旧报表为何不同。

##### 1. 两个周报都写收盘价，仍可能不可比

旧yfinance脚本生成一张周报，新SDK也能返回周线，表头都是close。可是一旦两张表使用的调整方式不同，相同的收益公式会给出不同答案。此时先改公式去追旧结果，反而可能把输入差异藏起来。

应先找旧环境版本和调用设置。这里不猜第三方当前默认，也不把曾经运行成功当成口径证据。本人持仓成本还属于另一份事实：成交与份额记录不能被行情周报覆盖。

##### 2. 用“拿来做什么”决定输入合同

原价展示可以明确选择none，价格研究则另选写清楚的调整口径。QuantDash客户端支持1w及显式adjust，但参数可传不等于账户覆盖已经实测。

| 问题 | 应先确定 |
| --- | --- |
| 当时市场显示的价格 | 原价、市场日期、币种 |
| 某种调整后的价格变化 | 调整定义、窗口与数据版本 |
| 自己到底花了多少钱 | 实际成交、费用和份额变动 |

本文为研究示例选择forward，其他研究可以有自己的明示合同。不要因新旧参数名字相近，就推断分红或拆分算法完全一致。

##### 3. 一段人工历史怎样得出两个变化值

下面用两份人工序列区分用途。W3同一位置的比值不同，原因是输入不同；程序也会拒绝把调整流交给原价展示。日期标签W1到W4只是演示，不对应真实行情。

```python
import pandas as pd
import math
# 人工变价历史；不是AAPL真实走势，也不代表任何供应商的复权公式。
raw=pd.DataFrame({"week":["W1","W2","W3","W4"],"close":[100.,102.,51.,52.]})
adjusted=pd.DataFrame({"week":["W1","W2","W3","W4"],"close":[50.,51.,51.,52.]})
bundle={"display":{"basis":"raw","adjust":"none","currency":"USD","frame":raw},
        "research":{"basis":"adjusted","adjust":"forward","currency":"USD","frame":adjusted}}
def select(purpose,streams):
    wanted={"display":("raw","none"),"research":("adjusted","forward")}[purpose]
    item=streams[purpose]
    if (item["basis"],item["adjust"])!=wanted:raise ValueError("basis_mismatch")
    if item["currency"]!="USD" or item["frame"]["week"].duplicated().any():raise ValueError("contract_mismatch")
    frame=item["frame"].copy()
    if not frame["close"].map(lambda x:pd.notna(x) and math.isfinite(x)).all() or (frame["close"]<=0).any():raise ValueError("invalid_close")
    frame["price_change"]=frame["close"]/frame["close"].shift(1)-1
    return frame
shown=select("display",bundle);study=select("research",bundle)
assert shown.loc[2,"price_change"]==-0.5 and study.loc[2,"price_change"]==0
bad={**bundle,"display":bundle["research"]}
try:select("display",bad);raise AssertionError("口径本应拒绝")
except ValueError as e:assert str(e)=="basis_mismatch"
print(shown);print(study)
```

##### 4. 实际迁移时要记录环境与参数

先核对安装版本，再保留旧脚本实际设置。新侧将period与adjust显式传入，两次读取仍须分别检查窗口，而非假定返回12个完整周。

```python
from quantdash import QuantDash
from importlib.metadata import version,PackageNotFoundError
print({"quantdash_version":version("quantdash")})
try:old_version=version("yfinance")
except PackageNotFoundError:old_version="not_installed"
print({"legacy_library_version":old_version})
# 旧脚本参数还需从自己的配置/调用记录核对，不能凭库版本猜auto_adjust等设置。
with QuantDash(max_retries=0) as qd:
    display=qd.klines.get("AAPL.US",period="1w",count=12,adjust="none",to_dataframe=True)
    research=qd.klines.get("AAPL.US",period="1w",count=12,adjust="forward",to_dataframe=True)
for name,frame in [("display",display),("research",research)]:
    if frame.empty or frame["trade_date"].duplicated().any():raise ValueError(name+"_window_invalid")
    print(name,frame[["timestamp","trade_date","close"]].tail())
```

认证值从环境读取，结果里只记录公开参数。若旧库不在当前环境，输出not_installed是在报告证据缺口，不是推定某个历史版本。这里没有跑网络，也没有验证当前美股覆盖。

##### 5. 看见平滑序列后仍需防止另一种误解

调整价序列用于某种价格研究，不会自动变成自己的投资收益。个人分红到账、再投份额、费用和税务若参与问题，必须来自独立记录。周线相邻变化还需注明是否含当前未结束周。

这套分流不代表所有供应商算法等价，也不代替账户权限核查。保存旧输入与旧结果以后，新口径应形成新版本，才能让读者知道改变来自数据定义，而不是代码在无声地变动。

##### 6. FAQ

**Q：1. 为什么不直接相信库的默认选择？**

**A：** 默认可能随版本或旧脚本设置不同，明确记录才便于复现。

**Q：2. 把展示和研究拆开会重复吗？**

**A：** 它们服务不同合同；重复的是必要的身份信息，不能为了省列而混用价格。

**Q：3. 四周人工数据证明新源更准确吗？**

**A：** 没有。它只演示口径错配的后果，不是供应商准确度或真实收益测试。

##### 7. 小结

迁移周线之前先辨认价格的用途。原价、调整价和个人成本各有来源，清楚的标签才能让同一条公式给出可解释的结果。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-21_1500_C_csdn -->
#### CSDN

来源：Sheet2 第237行｜离开第二个在线数据源后，迁移股票脚本怎样保留可复用的验收材料？

标题：停用第二个行情源后，怎样保存可复用的迁移验收包？

摘要：合成输入、独立黄金输出和公开配置分别绑定，区分无关列、数据变更和代码回归。

正文：

**一句话回答：** 保留有权使用的合同说明、合成夹具、独立黄金输出与版本记录；离线合同通过和在线数据对照必须是两个状态。

##### 1. 不长期双跑，也不丢掉验收依据

迁移结束后继续付两个来源的成本未必适合个人需求，但直接删除旧环境又会让后续修改缺少参照。可复用的材料不是一堆旧账号配置，而是能说明旧应用消费了什么、什么输出算正确，以及哪些部分尚未在线核实。

只保留自己有权留存的说明和代码，市场数据及服务访问条件另行遵守。本文以人工数据建立本地价格合同，不将它说成某家供应商全部接口的副本，更不需要把旧凭证或真实行情一起分享。

##### 2. 将三类变化从“测试失败”中拆开

公开配置决定周期和复权；输入夹具描述传给适配器的事实；实现版本描述程序如何处理；黄金输出则应独立写出预期，不由待测程序重新生成。否则程序错了，预期也跟着错。

| 变化 | 本例状态 |
| --- | --- |
| 周期或复权配置变动 | config_changed |
| 关键价格/键发生改变 | required_data_changed |
| 输入不变但close错读open | code_regression |
| 只增加无关列 | nonessential_payload_change |

SHA-256只是公开内容标识，不证明来源真实或算法正确；Key、Cookie与整份环境不参与摘要。必要列与全部原始payload分别记录，才能避免一个无关备注变化把价格合同误判为失败。

##### 3. 三个字段情境加两种控制变量

代码包含保留必要列、增加无关列和错误收盘映射，还分别改变配置和关键数据。黄金价格以独立字面量保存，错误实现故意读取open，预期应被识别。没有执行这些人工断言。

```python
import pandas as pd
import hashlib,json
from copy import deepcopy
CONFIG={"contract":"local-price-v1","period":"1d","adjust":"none"}
FIXTURE=[{"symbol":"SYN_A","trade_date":"2024-01-02","open":9.,"close":10.},
         {"symbol":"SYN_A","trade_date":"2024-01-03","open":10.,"close":11.}]
GOLDEN=[{"symbol":"SYN_A","trade_date":"2024-01-02","close":10.},
        {"symbol":"SYN_A","trade_date":"2024-01-03","close":11.}]
REQUIRED=["symbol","trade_date","open","close"]
def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def required_view(data):return [{k:r[k] for k in REQUIRED} for r in data]
def correct(data):
    f=pd.DataFrame(data)
    if f.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_key")
    return f[["symbol","trade_date","close"]].to_dict("records")
def wrong_close(data):
    f=pd.DataFrame(data);f["close"]=f["open"]
    return f[["symbol","trade_date","close"]].to_dict("records")
def assess(data,config,implementation):
    if fingerprint(config)!=fingerprint(CONFIG):return "config_changed"
    if fingerprint(required_view(data))!=fingerprint(required_view(FIXTURE)):return "required_data_changed"
    if implementation(data)!=GOLDEN:return "code_regression"
    return "nonessential_payload_change" if fingerprint(data)!=fingerprint(FIXTURE) else "offline_contract_passed"
extra=deepcopy(FIXTURE)
for r in extra:r["unused_note"]="synthetic-extra"
changed=deepcopy(FIXTURE);changed[0]["close"]=12.
assert assess(FIXTURE,CONFIG,correct)=="offline_contract_passed"
assert assess(extra,CONFIG,correct)=="nonessential_payload_change"
assert assess(changed,CONFIG,correct)=="required_data_changed"
assert assess(FIXTURE,{**CONFIG,"adjust":"forward"},correct)=="config_changed"
assert assess(FIXTURE,CONFIG,wrong_close)=="code_regression"
manifest={"synthetic":True,"config_sha256":fingerprint(CONFIG),"fixture_sha256":fingerprint(FIXTURE),
          "golden_sha256":fingerprint(GOLDEN),"implementation_version":"example-v1","online_verification":"not_run"}
print(manifest)
```

##### 4. 新SDK结果是另一项在线验收

批量DataFrame实际是字典，代码按键查看结果结构。认证从QUANTDASH_API_KEY读取；下段没有联网执行，不代表当前账户覆盖已经验证。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    frames=qd.klines.batch(["600519.SH","000001.SZ"],period="1d",count=5,adjust="none",to_dataframe=True)
summary={s:{"rows":len(f),"columns":list(f.columns)} for s,f in frames.items()}
print(summary)
# 在线数据不是人工黄金样本；需按真实范围、权限和日期另做对照，不能拿它替换FIXTURE。
```

合成夹具不能替在线数据做准确度判定。应另行定义授权样本、日期、字段及容忍范围，记录真实缺行和错误；不能把新的真实响应写回FIXTURE，再宣称旧测试继续通过。

##### 5. 验收材料应独立于供应商在线状态

建议将合同说明、输入、黄金输出、配置、实现版本和未运行范围一起版本化。停用第二源以后仍能验证自己的适配器是否悄悄改列，但无法凭离线通过证明今天两源价格相同。

本文仅支持本地兼容合同回归，不是生产行情一致性证明。未来扩大字段范围或修改价格定义，应显式升级合同及黄金材料，保留旧版本；不要通过更新预期把一项真实回归变成“已经修复”。

##### 6. FAQ

**Q：1. 黄金样本能从当前程序自动导出吗？**

**A：** 不能只依赖待测实现，应独立确认预期，否则相同错误会同时进入结果与预期。

**Q：2. 加无关列为什么还要记录payload变化？**

**A：** 价格合同可保持通过，但原始载荷确实变了，分别标记有助于定位变动来源。

**Q：3. 停用旧源后离线通过就够了吗？**

**A：** 它足以检查这一小段自有合同，在线覆盖和数据一致性仍是独立未完成范围。

##### 7. 小结

迁移验收包的价值在于分清变化来自哪里。合成事实、独立预期和明确未运行项，比长期依赖另一在线源更容易形成可复用的本地证据。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-21_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第224行｜从 JSON K 线导入 pandas，为什么要先验列长度再取第 N 根？

标题：紧凑JSON行情进pandas：先验数组形状，再保留逐行缺值

摘要：人工缺close与短volume对照说明列式K线的行对齐，出现可选数组也必须验长度。

正文：

**一句话回答：** 列式K线先按timestamp核对各数组长度与顺序，再按同一位置组行；某个close缺值应留在原行，短数组应拒绝，不能逐列删空后zip。

##### 1. 逐列清理会把缺值变成错行

紧凑JSON用一组timestamp和多组价格、数量数组表达同一批bar。若对每列分别过滤None，第二根close缺失会使第三根价格顶到第二根时间上。zip还可能按最短数组截断，让尾部记录无声消失。

这比显式NaN更危险，因为表里每个数字看起来都合法，错的是它们的对应关系。应先把形状当作合同检查，再讨论哪一行价格可用于研究；不能先“清干净”各列再尝试拼回时间。

##### 2. 模型字段和实际转换边界

QuantDash 0.1.0的CompactKlineData声明timestamp、OHLC、volume、amount数组，prev_close为可选数组。可选指可以不出现，不表示出现后可以任意长度。下面的检查器按这份窄合同要求必要列，不擅自给缺amount补零。

| 检查阶段 | 失败时处理 |
| --- | --- |
| 必要数组存在 | 缺项拒绝 |
| 数组长度一致 | 短列拒绝，不截断 |
| timestamp整数、唯一、有序 | 键不明拒绝 |
| 按位置组行 | 保留单行缺值状态 |

SDK自身DataFrame转换对缺amount有兜底实现，但不能把该兜底当作服务真实返回零成交额。直接审查原始dict能更清楚地区分缺字段与零值。

##### 3. 两种人为损坏输入有不同结果

第2根close为None时保留三行，标记该行missing_value，第3根价格仍配第3个时间。volume缩短或可选prev_close短列则直接报错。样本故意损坏，用于检验解析器，不是在指称真实API返回损坏数据。

```python
import pandas as pd
from copy import deepcopy
REQUIRED=["timestamp","open","high","low","close","volume","amount"]
def compact_frame(data,symbol):
    if not set(REQUIRED).issubset(data):raise ValueError("missing_required_array")
    n=len(data["timestamp"])
    for key in REQUIRED+[k for k in ["prev_close"] if k in data]:
        if not isinstance(data[key],list) or len(data[key])!=n:raise ValueError("array_length_mismatch:"+key)
    ts=data["timestamp"]
    if any(type(x) is not int for x in ts) or len(set(ts))!=n:raise ValueError("invalid_timestamp")
    if ts!=sorted(ts):raise ValueError("timestamp_not_sorted")
    # 按同一位置组行，None保留；不单独过滤某个数组。
    frame=pd.DataFrame({key:data[key] for key in REQUIRED})
    if "prev_close" in data:frame["prev_close"]=data["prev_close"]
    frame.insert(0,"symbol",symbol)
    frame["row_state"]=frame[REQUIRED].isna().any(axis=1).map({True:"missing_value",False:"shape_ready"})
    return frame
# 人为损坏输入，不是声称API会产生这些响应。
fixture={"timestamp":[1000,2000,3000],"open":[10.,11.,12.],"high":[12.,13.,14.],
         "low":[9.,10.,11.],"close":[11.,None,13.],"volume":[100,200,300],"amount":[1000.,2000.,3000.]}
f=compact_frame(fixture,"SYN_A")
assert len(f)==3 and pd.isna(f.loc[1,"close"])
assert f.loc[2,"timestamp"]==3000 and f.loc[2,"close"]==13.
assert f["row_state"].tolist()==["shape_ready","missing_value","shape_ready"]
short=deepcopy(fixture);short["volume"]=[100,300]
try:compact_frame(short,"SYN_A");raise AssertionError("短数组必须拒绝")
except ValueError as e:assert str(e)=="array_length_mismatch:volume"
bad_optional=deepcopy(fixture);bad_optional["prev_close"]=[9.]
try:compact_frame(bad_optional,"SYN_A");raise AssertionError("可选数组出现时也需等长")
except ValueError:pass
print(f)
```

##### 4. 读取原始形式后再做窄合同验收

to_dataframe=False取得原始紧凑对象，再交给本地检查器。Key由QUANTDASH_API_KEY读取；下段没有执行联网，当前账户与实际窗口仍需确认。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    raw=qd.klines.get("600519.SH",period="1d",count=5,adjust="none",to_dataframe=False)
checked=compact_frame(raw,"600519.SH")
if checked.empty:raise ValueError("empty_window")
# 时间戳单位为毫秒。排序/数组形状通过以后，还需做价格与业务语义校验。
checked["market_time"]=pd.to_datetime(checked["timestamp"],unit="ms",utc=True).dt.tz_convert("Asia/Shanghai")
print(checked[["symbol","market_time","close","row_state"]])
```

timestamp是毫秒，示例按上海时区展示；人工1000等时间戳仅用于对齐演示，不是A股交易时点。实际市场日期、价格有效性、OHLC边界和量额单位属于后续独立检查，shape_ready不等于业务验收已通过。

##### 5. 取第N根之前，先明确是哪个排序版本

当形状和时间键通过后，才适合用iloc定位。若确需排序，应该整张表按时间一起排序，不能只对timestamp数组排序。缺价格行也应携带键和原因进入后续状态，不以dropna悄悄改变第N根的含义。

本文仅支持紧凑结构解析，不保证资料完整或价格正确。返回空窗口、可选列缺少、服务异常和字段类型变化都应保留真实结果；不能为了得到DataFrame就自动截断、补零或猜测行对应关系。

##### 6. FAQ

**Q：1. 为什么zip能运行反而危险？**

**A：** 它可能按最短数组截断，且无法知道逐列删空后哪些值已经错位。

**Q：2. 可选prev_close能不检查吗？**

**A：** 缺少可以保持缺少，出现时仍需按同一timestamp序列检查长度与语义。

**Q：3. shape_ready可以直接算指标吗？**

**A：** 还不能，价格有限性、正值、OHLC关系、时区及业务口径仍需继续核验。

##### 7. 小结

先保住行的身份，再处理行的缺值。结构失败要响亮，字段缺失要可见，数字才不会在一次清理中换了属于自己的时间。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-21_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第237行｜离开第二个在线数据源后，迁移股票脚本怎样保留可复用的验收材料？

标题：不再保留第二个行情账号，旧股票程序还怎样做回归验收？

摘要：用合成黄金样本保护旧应用合同，区分配置、输入和实现变化，保留在线未验证状态。

正文：

**一句话回答：** 可以保留自己的合同与合成验收材料，而不是保留另一份在线依赖；但它只能回答程序是否遵守合同，不能证明今天行情彼此一致。

##### 1. 验收依据不一定要是一条长期在线接口

迁移结束后，个人可能希望停止双源运行。真正应留下的是旧应用实际需要的字段、价格口径和可接受输出，而不是让后续开发一直依靠旧账号还能登录。失去在线来源，不应等于失去程序回归检查。

先确认说明和代码是否有权留存，真实数据与认证材料则按各自条件处理。下面只用人工夹具，不保存行情下载，也不把某个供应商的完整能力复制成本地承诺。

##### 2. 失败之后先问是哪一层变了

一份有用的材料应分开记录配置、输入、实现和独立预期。配置改了，不能直接怪程序；关键价格改了，不能叫纯代码回归；输入相同却把open当close，才是这次要暴露的实现问题。

| 观察 | 对维护者的意义 |
| --- | --- |
| config不同 | 先核价格合同 |
| 必要输入不同 | 核资料变更 |
| 只有额外无关列 | 标记载荷变化，价格预期可不变 |
| 相同条件输出错 | 定位实现回归 |

黄金输出应独立确认，不从当前函数再算一遍。摘要只绑定公开配置和人工内容，既不是数据真实性证明，也不应混入Key等凭证。

##### 3. 用错误函数证明夹具确实有区分力

人工表里open与close不同，便于抓到错列；添加一个不用的备注列，不应改变价格输出。还加入配置和数据变化作为对照，避免把所有失败都混成一个状态。

```python
import pandas as pd
import hashlib,json
from copy import deepcopy
CONFIG={"contract":"local-price-v1","period":"1d","adjust":"none"}
FIXTURE=[{"symbol":"SYN_A","trade_date":"2024-01-02","open":9.,"close":10.},
         {"symbol":"SYN_A","trade_date":"2024-01-03","open":10.,"close":11.}]
GOLDEN=[{"symbol":"SYN_A","trade_date":"2024-01-02","close":10.},
        {"symbol":"SYN_A","trade_date":"2024-01-03","close":11.}]
REQUIRED=["symbol","trade_date","open","close"]
def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def required_view(data):return [{k:r[k] for k in REQUIRED} for r in data]
def correct(data):
    f=pd.DataFrame(data)
    if f.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_key")
    return f[["symbol","trade_date","close"]].to_dict("records")
def wrong_close(data):
    f=pd.DataFrame(data);f["close"]=f["open"]
    return f[["symbol","trade_date","close"]].to_dict("records")
def assess(data,config,implementation):
    if fingerprint(config)!=fingerprint(CONFIG):return "config_changed"
    if fingerprint(required_view(data))!=fingerprint(required_view(FIXTURE)):return "required_data_changed"
    if implementation(data)!=GOLDEN:return "code_regression"
    return "nonessential_payload_change" if fingerprint(data)!=fingerprint(FIXTURE) else "offline_contract_passed"
extra=deepcopy(FIXTURE)
for r in extra:r["unused_note"]="synthetic-extra"
changed=deepcopy(FIXTURE);changed[0]["close"]=12.
assert assess(FIXTURE,CONFIG,correct)=="offline_contract_passed"
assert assess(extra,CONFIG,correct)=="nonessential_payload_change"
assert assess(changed,CONFIG,correct)=="required_data_changed"
assert assess(FIXTURE,{**CONFIG,"adjust":"forward"},correct)=="config_changed"
assert assess(FIXTURE,CONFIG,wrong_close)=="code_regression"
manifest={"synthetic":True,"config_sha256":fingerprint(CONFIG),"fixture_sha256":fingerprint(FIXTURE),
          "golden_sha256":fingerprint(GOLDEN),"implementation_version":"example-v1","online_verification":"not_run"}
print(manifest)
```

##### 4. 上线资料仍需另记一次验收

QuantDash批量读取的一侧可以按真实字典形态检查结构与行数，但这不是对人工黄金价的在线复现。环境变量提供认证，实际窗口和权限由真实响应说明。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    frames=qd.klines.batch(["600519.SH","000001.SZ"],period="1d",count=5,adjust="none",to_dataframe=True)
summary={s:{"rows":len(f),"columns":list(f.columns)} for s,f in frames.items()}
print(summary)
# 在线数据不是人工黄金样本；需按真实范围、权限和日期另做对照，不能拿它替换FIXTURE。
```

这里没有运行请求，也没有建立一个会自动替换旧样本的流程。在线对照应使用明确授权的有限范围，并把失败、缺行与未执行的项留在报告中。离线合同通过，不能替在线数据写通过。

##### 5. 保留旧版本比每次重写预期更重要

把合同、夹具、独立预期与实现版本一起留存，后来即使改变列名或价格定义，也能说明过去和现在分别验收了什么。需要升级时，形成新版本而非覆写旧黄金值。

本方法不代表完整迁移或所有市场正确，只支持自有应用的一段边界清楚的合同检查。它也不要求共享真实行情或旧凭证；可复现应依赖公开的人工事实与明确规则，而非别人能否接入你的账号。

##### 6. FAQ

**Q：1. 人工样本为什么比随手留一份真行情更适合分享？**

**A：** 它能控制错误场景，也避免把真实行情许可与个人认证混入示例。实际共享仍按自己的材料权利处理。

**Q：2. 所有变化都该让测试直接失败吗？**

**A：** 应先分类，关键数据和合同变化与无关列新增的意义不同，不能只留一个模糊红灯。

**Q：3. 什么时候可以改黄金输出？**

**A：** 在需求合同确实改变并独立核对新预期后，升级版本，保留旧材料与变更原因。

##### 7. 小结

把程序合同留住，比把第二个账号留住更能解释回归。离线材料和在线证据分开，后续会话才知道哪些已经完成、哪些仍需核查。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-21_1300_D_csdn -->
#### CSDN

来源：Sheet2 第234行｜故障恢复后 AKShare 重又能读，何时才把主源切回来？

标题：AKShare恢复后何时切回：连续影子验收与一次性来源决策

摘要：模拟失败、短暂恢复和连续合格，保留切换记录，避免一次成功引发反复切源。

正文：

**一句话回答：** 旧渠道恢复可读以后，先在有限授权窗口做同口径影子对照；达到预设连续合格条件再切回，并保留每次结果的实际来源。

##### 1. 恢复可连接不等于恢复可比较

旧渠道故障时改用另一条行情路径，之后一次成功响应很容易让脚本立刻切回。可连接性只能说明某次请求完成，不能证明字段、日期、复权和缺行都与研究合同相符。反复在两源之间切换，也会让旧结果难以重现。

这里讨论本地选择策略，不宣称AKShare或QuantDash自带自动容灾。旧渠道读取必须在自己的授权与频率规则内，故障恢复不是重新加大请求量的理由。影子验证也不应无期限运行。

##### 2. 把网络恢复、数据合格与决策分开

可先固定一个代码、有限日线窗口与显式不复权，再核对同日期的OHLC。连接失败、口径不一致和价格残差超出阈值，都会使当前样本不合格，但应在真实日志中保留不同原因。

| 阶段 | 能证明 | 仍不能证明 |
| --- | --- | --- |
| 一次请求成功 | 当次可读取 | 稳定恢复 |
| 连续合同通过 | 样本窗口可比较 | 所有市场等价 |
| 显式切回事件 | 新请求使用所选源 | 历史结果已被重算 |

连续次数是应用选择，下面用3说明状态，不代表服务SLA。跨日计数时还应明确每个样本的时间和唯一性，不能把同一缓存响应重复三次当成三次独立恢复证据。

##### 3. 四段恢复过程的人工夹具

人工序列依次经历失败、一次成功、再次失败和连续合格。比较函数检查键与价格，状态机只作选择记录；没有任何网络请求、真实定时器或切源操作。

```python
from dataclasses import dataclass,field
import math
OHLC=("open","high","low","close")
def comparable(old,new):
    if any(old[k]!=new[k] for k in ["symbol","trade_date","adjust"]):return False
    for key in OHLC:
        a,b=old.get(key),new.get(key)
        if not isinstance(a,(int,float)) or not isinstance(b,(int,float)):return False
        if not math.isfinite(a) or not math.isfinite(b) or a<=0 or b<=0:return False
        if abs(a-b)>0.001:return False  # 人工应用阈值，不是服务精度承诺。
    return True
@dataclass
class Gate:
    required:int=3
    streak:int=0
    primary:str="quantdash"
    switches:int=0
    audit:list=field(default_factory=list)
    def observe(self,day,transport_ok,price_match):
        eligible=transport_ok and price_match
        if self.primary=="quantdash":
            self.streak=self.streak+1 if eligible else 0
            if self.streak>=self.required:
                self.primary="legacy";self.switches+=1
        self.audit.append({"day":day,"eligible":eligible,"streak":self.streak,"selected_source":self.primary})
        return self.primary
sample={"symbol":"SYN_A","trade_date":"2024-01-02","adjust":"none",
        "open":10.,"high":12.,"low":9.,"close":11.}
assert comparable(sample,dict(sample))
wrong={**sample,"adjust":"forward"};assert not comparable(wrong,sample)
g=Gate()
# 失败、短暂成功、再次失败、连续合格，随后继续观测。
for day,ok in enumerate([False,True,False,True,True,True,True],1):
    g.observe(day,ok,comparable(sample,sample))
assert [r["selected_source"] for r in g.audit[:5]]==["quantdash"]*5
assert g.switches==1 and g.primary=="legacy"
print(g.audit)
```

##### 4. 用实际日线准备对照的一侧

Key由QUANTDASH_API_KEY读取，示例只展示QuantDash这一侧，实际窗口、字段与日期仍要验收。它没有调用旧渠道，也没有执行联网。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    shadow=qd.klines.get("600519.SH",period="1d",count=10,adjust="none",to_dataframe=True)
if shadow.empty or shadow["trade_date"].duplicated().any():raise ValueError("shadow_window_invalid")
print(shadow[["symbol","trade_date","open","high","low","close"]].tail())
# 旧渠道只用自己已有且获授权的读取层，按相同标的/日期/口径另行准备样本。
```

真实比较时，旧样本与新样本应各留来源和版本；相同日期仍可能存在修订，不要静默挑一个替另一个。失败时保存原有主源状态与未完成原因，不自动让请求数量膨胀。

##### 5. 切回以后要能解释此前结果

应把source、切换时间、所用合同及通过的样本范围写进运行记录。已经生成的研究结果保留其当时来源；若要按另一源重算，形成新的输出版本。这样切回动作不会把过去的故障痕迹抹掉。

本文仅支持本地状态决策，不提供全市场恢复保证。切回后的持续监控与新的故障策略属于另一项明确配置；例子只允许一次决策，不能被当成会自动反复切源的生产系统。

##### 6. FAQ

**Q：1. 一次成功为什么还要继续观察？**

**A：** 网络能读与数据满足合同是不同证据，单次响应不能覆盖波动和口径差异。

**Q：2. 3次合格是官方恢复标准吗？**

**A：** 不是，它是人工示例阈值，实际应按任务、预算和允许频率制定。

**Q：3. 切回后旧结果要更新吗？**

**A：** 先保留原来源和输出；需要重算时另建版本，避免历史研究失去可追踪性。

##### 7. 小结

先验证，再明确决策，最后保留来源。旧渠道恢复不应让研究在两套价格之间无声反复变化。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-21_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第221行｜用 pandas 做每月再平衡，怎样找真正能成交的下一条记录？

标题：月末再平衡的下一条记录：把信号、委托与可观察日分开

摘要：用月末周末、下一日缺bar和正常样本演示候选日定位，保留缺口复核与未成交状态。

正文：

**一句话回答：** 月底目标应记录信号何时可用、委托何时拟定和后续实际观测日；找到下一根日线，只得到模拟候选，不得到真实成交证据。

##### 1. 自然日月底不等于可以用当天收盘成交

月度策略可能在最后一个有效观测结束后才算出目标，日历月底又可能落在周末。若代码直接用“月末收盘价”同时生成信号和计算成交，就把先后顺序抹平了。

先保存信号依据的最后日期与可用时间，再记录委托拟定时点，最后才从后续资料找候选观测。即使某天有open，也不能推断自己的订单能在该价成交；日线没有提供排队、流动性与实际委托回报。

##### 2. 三列日期之外还要一列状态

信号日是输入标签，可用时间是计算至少何时才能发生；委托拟定日是模拟选择；candidate_day则是资料里实际找到的后续日期。不能把其中任意一列复制给其他列来补齐表格。

| 情况 | 应记录 | 不应推断 |
| --- | --- | --- |
| 期望下一日有bar | 模拟候选 | 一定成交 |
| 下一日缺bar、后来才出现 | 缺口待查 | 一定停牌或可直接延后成交 |
| 尚无后续bar | 未完成 | 复制信号日收盘 |

期望交易日必须来自独立核对的日历，本例只用人工设置。这里按日粒度演示，假设拟定日早于候选日开盘；如果涉及同日盘内时间，必须采用更细的委托与可用时间合同，不能靠日期比较处理。

##### 3. 三个状态放在同一人工表里

月底为自然周末的情境中，A出现期望后续bar，B晚一天才有记录，C只有信号日。代码为B保留缺口复核，不把缺行自动解释成停牌，也不把任何候选标为真实成交。

```python
import pandas as pd
import math
# 人工样本：自然月末为周末，A有下一根，B晚一根，C无后续bar。
bars=pd.DataFrame([("SYN_A","2024-06-28",100.),("SYN_A","2024-07-01",101.),
                   ("SYN_B","2024-06-28",20.),("SYN_B","2024-07-02",21.),
                   ("SYN_C","2024-06-28",30.)],columns=["symbol","trade_date","open"])
signals=[{"symbol":s,"signal_day":"2024-06-28","signal_available_at":"2024-06-28T15:10:00+08:00",
          "planned_order_day":"2024-06-30","expected_next_day":"2024-07-01"} for s in ["SYN_A","SYN_B","SYN_C"]]
def next_observation(signal,market):
    if market.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_bar")
    cutoff=pd.Timestamp(signal["signal_day"]).date()
    planned=pd.Timestamp(signal["planned_order_day"]).date()
    if pd.Timestamp(signal["signal_available_at"]).date()>planned:raise ValueError("order_before_signal_available")
    group=market.loc[market["symbol"]==signal["symbol"]].sort_values("trade_date")
    candidates=group.loc[(pd.to_datetime(group["trade_date"]).dt.date>cutoff)&
                         (pd.to_datetime(group["trade_date"]).dt.date>=planned)]
    out={**signal,"candidate_day":None,"candidate_open":None,"status":"no_future_bar","actual_fill":False}
    if candidates.empty:return out
    row=candidates.iloc[0];price=float(row["open"])
    if not math.isfinite(price) or price<=0:raise ValueError("invalid_candidate_open")
    out.update(candidate_day=row["trade_date"],candidate_open=price,
               status="candidate_only" if row["trade_date"]==signal["expected_next_day"] else "gap_review_required")
    return out
result=[next_observation(s,bars) for s in signals]
assert [r["status"] for r in result]==["candidate_only","gap_review_required","no_future_bar"]
assert all(not r["actual_fill"] for r in result)
assert result[0]["candidate_day"]!="2024-06-28"
print(pd.DataFrame(result))
```

##### 4. 行情读取不承担委托状态

QuantDash日线DataFrame可提供日期与OHLC，显式none使价格口径明确。Key由QUANTDASH_API_KEY读取，下段未实际联网；返回60根不保证覆盖某个完整月或所有后续日期。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    market=qd.klines.get("600519.SH",period="1d",count=60,adjust="none",to_dataframe=True)
if market.empty or market["trade_date"].duplicated().any():raise ValueError("window_not_verified")
print(market[["symbol","trade_date","open","close"]].sort_values("trade_date").tail())
# 信号可用时间、委托拟定日和外部交易日历须另行提供，日线不证明订单成交。
```

日线timestamp不能未经核对就当作订单成交时间。外部日历、信号计算结束、成交假设和订单回报都应由各自资料负责。若后续资料尚未结束，模拟还应保留等待，而不是偷偷使用未来才会出现的数据。

##### 5. 把模拟填价与真实执行分开验收

可以在另一个明确的模拟模型中规定如何使用候选open，以及价差、费用和无法交易时的处理；这些都是模型假设，不能写成服务替你确认了成交。对缺口状态应先决定是否有足够证据继续，而不是自动跳到下一行。

本文仅支持本地候选定位，不执行下单，不提供全市场交易日历或订单成交证明。一次日期顺序检查通过，也不代表再平衡策略没有幸存者偏差、费用遗漏或其他未来信息问题。

##### 6. FAQ

**Q：1. 月末是周末，能直接找下一工作日吗？**

**A：** 工作日不一定是交易日，应使用已核对日历并检查实际bar，缺资料就保留未完成。

**Q：2. 下一根有开盘价就能算真实成交吗？**

**A：** 不能，候选价格不是订单回报，成交还受具体委托与市场条件影响。

**Q：3. B晚一天有bar为什么不直接延后？**

**A：** 缺口原因尚未确认，延后是另一项模拟规则，不能由缺一行自动推出。

##### 7. 小结

日期定位应保留因果顺序和未完成状态。先知道信号何时可用，再讨论候选价格，实际成交仍要由订单证据回答。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

### 第2篇 · 15:00

<!-- article:2026-12-21_1500_D_csdn -->
#### CSDN

来源：Sheet2 第238行｜将 Baostock 的调整标记换成 QuantDash，不要把 adjustflag 数字直接带过去

标题：Baostock调整标记迁移：先核业务含义，再显式选择adjust

摘要：人工旧值合同覆盖未知枚举、原价和调整价，记录映射依据与版本，禁止静默默认。

正文：

**一句话回答：** 先核对现用旧配置对应的价格业务定义，再映射到明确的none、forward或backward；未知数字值必须拒绝，不能让SDK默认替你作决定。

##### 1. 替换参数名并不能替换价格合同

旧Baostock脚本可能在配置文件中保存数字adjustflag。迁移时若将这个数字直接塞进新SDK的adjust，或者遇到不认识的值就用默认设置，函数可能仍然返回数据，但价格含义已经失去追踪。

应从自己现用版本的正式说明和实际调用记录解释旧值，再写出“业务上要哪种价格”。本文不提供未经核实的Baostock数字编码表，也不把人工夹具代号当作官方值。关键是把翻译过程显式化，而不是凭记忆替换。

##### 2. 分两步映射，留一份审计记录

QuantDash 0.1.0模型明确包含none、forward、backward等字符串枚举。旧值进入时，先获得有证据的业务含义，再选择新请求值；不使用get(old_value,默认复权)这样的兜底。

| 层次 | 需要记录 |
| --- | --- |
| 旧配置 | 实际值、库版本、出处 |
| 业务定义 | 原价或明确调整方向 |
| 新请求 | 显式adjust与周期 |
| 映射审计 | 合同版本及核对依据 |

同名“前复权”也不保证两家算法、分红处理和修订规则相同。这里只翻译业务选择，数值等价性要另取有权使用的样本核查，不能由枚举映射直接写通过。

##### 3. 三类夹具都必须有明确结果

示例使用RAW_DEMO和ADJ_DEMO人工代号，分别代表已经给定的原价与调整价业务定义。未知数字串被拒绝。evidence字段只要求记录齐全，不会自动证明来源真实，正式使用必须核对真实材料。

```python
import json
# 人工旧值代号，不是Baostock官方数字编码；真实映射须核对现用版本。
REVIEWED={"RAW_DEMO":{"meaning":"unadjusted","evidence":"synthetic-contract-r1"},
          "ADJ_DEMO":{"meaning":"forward_adjusted","evidence":"synthetic-contract-r1"}}
TARGET={"unadjusted":"none","forward_adjusted":"forward","backward_adjusted":"backward"}
def translate(legacy_value,reviewed,mapping_version):
    if not mapping_version:raise ValueError("missing_mapping_version")
    if legacy_value not in reviewed:raise ValueError("unknown_legacy_adjustment")
    row=reviewed[legacy_value]
    if not row.get("evidence") or row.get("meaning") not in TARGET:raise ValueError("unreviewed_business_meaning")
    return {"legacy_value":legacy_value,"meaning":row["meaning"],"adjust":TARGET[row["meaning"]],
            "mapping_version":mapping_version,"evidence":row["evidence"]}
raw=translate("RAW_DEMO",REVIEWED,"demo-v1")
adj=translate("ADJ_DEMO",REVIEWED,"demo-v1")
assert raw["adjust"]=="none" and adj["adjust"]=="forward"
# 数字串不自动解释，也不回落到SDK默认值。
for unknown in ["2","UNKNOWN"]:
    try:translate(unknown,REVIEWED,"demo-v1");raise AssertionError("未知旧值应拒绝")
    except ValueError as e:assert str(e)=="unknown_legacy_adjustment"
bad={"X":{"meaning":"unknown_formula","evidence":"synthetic"}}
try:translate("X",bad,"demo-v1");raise AssertionError("未知业务定义应拒绝")
except ValueError:pass
print(json.dumps([raw,adj],ensure_ascii=False,indent=2))
```

##### 4. 把审核后的选择写进真实请求

下段仅展示明确选择不复权的一次请求，而不是自动采用上面的人工映射。Key来自QUANTDASH_API_KEY；未执行联网，也没有验证当前覆盖。

```python
from quantdash import QuantDash
# 已明确本次业务选择为不复权；不要把未经审核的旧数字值直接传给adjust。
request={"symbol":"600519.SH","period":"1d","count":20,"adjust":"none"}
with QuantDash(max_retries=0) as qd:
    bars=qd.klines.get(**request,to_dataframe=True)
if bars.empty or bars["trade_date"].duplicated().any():raise ValueError("window_not_verified")
print({"request":request,"rows":len(bars),"actual_dates":[bars["trade_date"].min(),bars["trade_date"].max()]})
```

应将请求参数与实际返回日期一起保留。不要只保存最后的DataFrame，因为后续看见价格差异时，还需要知道当时到底选择了哪种口径；空窗或重复日期不能靠换一个默认值反复试到“有数据”。

##### 5. 迁移验收不能止于参数被接受

接口接受一个字符串，只说明该请求的形式可以表达。后续仍要检查标的身份、日期、价格定义与研究用途。若已有旧结果，保留旧输入，再对新口径形成单独输出，避免一条配置更新把历史报告全部覆写。

本文仅支持显式调整合同和本地映射守卫，不承诺全套Baostock功能兼容，也未证明两家调整数值相同。缺少旧版本依据时，应报告映射未完成，而不是把猜测写成一个看起来专业的对照表。

##### 6. FAQ

**Q：1. 知道旧值是数字，为什么不能直接传？**

**A：** 两个接口的枚举合同不同，数值形式不等于同样含义；先恢复业务定义。

**Q：2. 未知值退回none是不是更安全？**

**A：** 也不应静默决定，原价同样是一种价格选择，必须显式拒绝并等待依据。

**Q：3. 选了forward是否证明旧研究可以复现？**

**A：** 不证明，算法、资料版本和窗口仍需对照，映射只是先说明想请求什么。

##### 7. 小结

让每一次价格选择有定义、有出处、有版本。旧数字可以被翻译，未知含义不能被默认值掩盖。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-21_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第225行｜将小时区间行情导入 Excel 后价格被改了，怎样验证导回 Python 仍是原值？

标题：A股小时行情往返Excel：分别核对代码、时间身份与价格文本

摘要：以合成亚分价格验证前导零、误改时区和小数截断，保留可重读的文本副本与独立对账。

正文：

**一句话回答：** 导出前固定完整标的、毫秒时间戳和价格文本，导回后逐项对账；显示两位小数不能证明数值未改，换时区显示也不一定改变同一瞬间。

##### 1. Excel里看起来一样，程序里可能已经不同

小时数据导入表格时，证券代码可能被拆成数字，价格可能被重新舍入，带时区时间也可能被当作普通钟面文本。只看表格能否打开，无法证明导回后的每根bar仍是原来的身份和值。

应保留一份导出前的固定副本，并定义如何比较。完整000001.SZ通常应作文本；若另拆纯数字代码列，更不能丢前导零。本文只讨论A股样例，不把港美历史60分纳入已验证覆盖范围。

##### 2. 三个合同不要合成一个格式检查

完整标的和毫秒时间戳组成观测身份，显示时区是表示方式，价格文本是数值保留载体。Excel不擅长直接保存带时区对象，可以导出ISO文本与独立毫秒标识。

| 核对项 | 应保留 | 失败示例 |
| --- | --- | --- |
| 标的 | 完整文本代码 | 000001变1 |
| 时间身份 | 毫秒字符串与含时区ISO | 钟面不变却改时区 |
| 价格 | 导出前数值文本 | 10.1234变10.12 |
| 行范围 | 稳定row_id与行数 | 丢行或重复行 |

row_id只用于这份副本的对账，不是服务原生bar编号。若用同一瞬间的UTC显示替代上海显示，身份未必改变；是否允许展示时区变化可另设规则，不应误判为价格或时间值损坏。

##### 3. 故意损坏再验证对账能否发现

样本使用人工亚分价格，不能据此推断市场报价刻度。第一行故意丢零、截价和误改时区；另一个对照只换时区表示，仍是同一瞬间，预期不报身份错误。Excel函数完整给出，但本任务没有运行导出。

```python
import pandas as pd
from decimal import Decimal,InvalidOperation
# 人工亚分价格，不代表真实市场tick或任何实际报价。
original=pd.DataFrame([{"row_id":"R1","symbol":"000001.SZ","timestamp_ms":"1704162600000",
                        "market_time_iso":"2024-01-02T10:30:00+08:00","close_text":"10.1234"},
                       {"row_id":"R2","symbol":"000001.SZ","timestamp_ms":"1704166200000",
                        "market_time_iso":"2024-01-02T11:30:00+08:00","close_text":"10.1235"}])
def audit(before,after):
    columns=list(before.columns)
    if not set(columns).issubset(after.columns):raise ValueError("missing_export_column")
    if before["row_id"].duplicated().any() or after["row_id"].duplicated().any():raise ValueError("duplicate_row_id")
    merged=before.merge(after,on="row_id",how="outer",suffixes=("_old","_new"),indicator=True,validate="one_to_one")
    problems=[]
    for _,r in merged.iterrows():
        if r["_merge"]!="both":problems.append((r["row_id"],"row_missing_or_added"));continue
        if r["symbol_old"]!=r["symbol_new"]:problems.append((r["row_id"],"symbol_changed"))
        if r["timestamp_ms_old"]!=r["timestamp_ms_new"]:problems.append((r["row_id"],"timestamp_token_changed"))
        try:
            text=r["close_text_new"]
            if not isinstance(text,str):problems.append((r["row_id"],"price_text_contract_broken"))
            price=Decimal(str(text));expected=Decimal(r["close_text_old"])
            if not price.is_finite() or price!=expected:problems.append((r["row_id"],"price_value_changed"))
        except InvalidOperation:problems.append((r["row_id"],"invalid_price_text"))
        try:
            t=pd.Timestamp(r["market_time_iso_new"])
            if t.tzinfo is None:raise ValueError("naive_time")
            if t.value//1000000!=int(r["timestamp_ms_new"]):problems.append((r["row_id"],"time_instant_mismatch"))
        except (ValueError,TypeError):problems.append((r["row_id"],"invalid_time"))
    return problems
assert audit(original,original.copy())==[]
bad=original.copy();bad.loc[0,"symbol"]="1.SZ";bad.loc[0,"close_text"]="10.12"
bad.loc[0,"market_time_iso"]="2024-01-02T10:30:00+00:00"  # 保留钟面却换时区，瞬间已变。
issues=audit(original,bad)
assert {x[1] for x in issues} >= {"symbol_changed","price_value_changed","time_instant_mismatch"}
# 换一种时区显示但保留同一瞬间，不应误报时间身份损坏。
same=original.copy();same.loc[0,"market_time_iso"]="2024-01-02T02:30:00+00:00"
assert audit(original,same)==[]
def excel_roundtrip(frame,path):
    with pd.ExcelWriter(path,engine="openpyxl") as writer:
        frame.to_excel(writer,index=False,sheet_name="bars")
        for row in writer.sheets["bars"].iter_rows(min_row=2):
            for cell in row:cell.number_format="@"
    return pd.read_excel(path,sheet_name="bars",dtype=str,keep_default_na=False)
# 需要pandas/openpyxl及写入权限；演示未执行落盘。
# returned=excel_roundtrip(original,"hourly-text.xlsx")
# print(audit(original,returned))
print(issues)
```

##### 4. SDK输入边界也要明确

0.1.0周期枚举含60m，示例只表达A股代码的有限请求，不代表当前账户和全部历史区间已验证。Key从QUANTDASH_API_KEY读取，下面未联网执行。

```python
from quantdash import QuantDash
import pandas as pd
with QuantDash(max_retries=0) as qd:
    raw=qd.klines.get("000001.SZ",period="60m",count=5,adjust="none",to_dataframe=False)
if not raw["timestamp"] or len(raw["timestamp"])!=len(raw["close"]):raise ValueError("invalid_window_shape")
rows=[]
for i,(ts,price) in enumerate(zip(raw["timestamp"],raw["close"])):
    time=pd.Timestamp(ts,unit="ms",tz="UTC").tz_convert("Asia/Shanghai")
    rows.append({"row_id":f"R{i}","symbol":"000001.SZ","timestamp_ms":str(ts),
                 "market_time_iso":time.isoformat(),"close_text":str(price)})
export=pd.DataFrame(rows)
print(export)
# 以程序收到的值为保留起点；str(price)不能恢复JSON转浮点前已丢失的精度。
```

JSON进入SDK后可能已成为Python浮点，转字符串只能固定此时收到的值，不能恢复更早丢失的小数。若任务需要更严格十进制合同，应从解析入口保存原始数值标记并独立设计流程，而不是指望一次Excel文本格式修复全部精度问题。

##### 5. 展示格式不是业务验收结果

文本导出便于保留内容，但Excel中直接进行数值公式计算时还需显式转换，并保留转换副本。对账应拒绝缺行、重复标识与价格变化；原始数据和导出文件均应保留版本，避免改完表再覆盖参照。

本文仅支持本地往返核对，不保证所有Excel软件或导入设置相同，也不证明小时数据的bar时间究竟代表区间起点还是终点。实际日期、覆盖、OHLC和单位仍需按真实响应与文档核查，不能由“导回一样”推断市场数据必然正确。

##### 6. FAQ

**Q：1. 设置显示两位小数会一定改变真实值吗？**

**A：** 不一定，显示格式与存储值不同，所以必须按导回后的数值或文本合同实际对账。

**Q：2. 时间换成UTC就一定损坏了吗？**

**A：** 不一定，同一瞬间可有不同表示；保留钟面却换时区才可能改变瞬间，需要同毫秒标识核对。

**Q：3. SDK浮点转字符串能恢复全部小数吗？**

**A：** 不能，它只能固定当前收到的表示，解析前已丢失的信息不会被导出格式恢复。

##### 7. 小结

让代码、时间和价格各有可核对的合同。表格可以改变展示，观测身份与数值是否变化，应由导回后的逐项证据回答。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=tencent)

---
