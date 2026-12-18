# QuantDash 2026-12-19 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-19_1300_A_csdn -->
#### CSDN

来源：Sheet2 第208行｜同一家公司的 A 股和 H 股哪边更贵？先把币种和可交易时点放到表里

标题：A股与H股收盘价怎样比较：先核身份、汇率方向和观测日期

摘要：用人工CNY/HKD样本验证价格换算与缺项处理，区分证券元数据、发行人映射和静态价格比的边界。

正文：

**一句话回答：** A股和H股的数字不能直接相除；先确认同一发行人的证券映射，再把币种、汇率方向和各自观测时点放进同一张表。

##### 1. “哪边更贵”之前，先定义比的是什么

A股35元、H股36港元，直接看到36大于35便说H股更贵，已经混了币种。即便把港元转成人民币，两地收盘时刻和可交易制度也不同。本文比较的是同一本地日期、不复权收盘的静态价格关系，不代表在同一瞬间能完成两边交易，更不是无风险套利空间。

600036.SH与03968.HK只作为待核实映射示例。证券代码存在、名称相似和确属同一发行人是不同检查。股本权利、交易单位及资料生效时间也可能影响解释，不能让模型凭中文简称自动确认配对。

##### 2. 股票接口和外部资料各自负责什么

QuantDash的instruments按代码返回证券资料，日线入口接受周期、调整与毫秒窗口。它们不自动提供A/H映射表或外汇行情。汇率需要读者提供可信来源、日期与时点，且写清“每1港元对应多少人民币”。拿到反向报价时，本例直接拒绝，不自行猜方向。

| 字段 | 保存内容 | 不能省略的理由 |
| --- | --- | --- |
| 证券身份 | 完整代码、市场、映射依据 | 名称不能代替发行人核对 |
| 原始价格 | 本币收盘与adjust | 保留比较前观测 |
| 交易日/时点 | 各自日期与价格可得时间 | 同日不等于同时 |
| 汇率 | base、quote、value、date、as_of、source | 防止逆报价与陈旧换算 |
| 结果资格 | 可比较、缺项或日期不符 | 缺资料不能硬算数字 |

##### 3. 先用人工价格检查方向与缺项

完整示例用十进制运算，35人民币与36港元、0.9人民币/港元只是人工样本。程序验证正常换算、缺H股价格不出溢价，以及逆汇率被拒绝。它验证本地计算约定，不声称发生过真实市场价差。

```python
from decimal import Decimal, InvalidOperation

def positive(value):
    try:
        x = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("不是十进制价格")
    if not x.is_finite() or x <= 0:
        raise ValueError("数值必须为正有限数")
    return x

def compare_ah(a, h, fx, company_mapping_confirmed=False):
    if not company_mapping_confirmed:
        return {"status": "mapping_unconfirmed"}
    if a is None or h is None or fx is None:
        return {"status": "absent", "premium": None}
    if a["currency"] != "CNY" or h["currency"] != "HKD":
        raise ValueError("证券币种与本例合同不符")
    if (fx["base"], fx["quote"]) != ("HKD", "CNY"):
        raise ValueError("需要每1HKD对应CNY，拒绝猜测或自动翻转汇率")
    if not a["trade_date"] == h["trade_date"] == fx["date"]:
        return {"status": "date_mismatch", "premium": None}
    if a["adjust"] != "none" or h["adjust"] != "none":
        raise ValueError("静态价格比较须统一不复权口径")
    converted = positive(h["close"]) * positive(fx["value"])
    return {"status": "comparable_local_date", "premium": str(positive(a["close"])/converted-1),
            "a_original": a, "h_original": h, "h_cny": str(converted),
            "fx_source": fx["source"], "fx_as_of": fx["as_of"],
            "warning": "共同本地日期不等于同时收盘或可执行套利"}

# 人工价格、人工汇率，不是600036.SH或03968.HK的真实观测。
a = {"symbol": "600036.SH", "trade_date": "2024-01-02", "currency": "CNY", "close": "35", "adjust": "none"}
h = {"symbol": "03968.HK", "trade_date": "2024-01-02", "currency": "HKD", "close": "36", "adjust": "none"}
fx = {"base": "HKD", "quote": "CNY", "value": "0.9", "date": "2024-01-02",
      "source": "synthetic", "as_of": "2024-01-02T16:00:00+08:00"}
r = compare_ah(a, h, fx, True)
assert r["h_cny"] == "32.4"
assert compare_ah(a, None, fx, True)["premium"] is None
try:
    compare_ah(a, h, {**fx, "base": "CNY", "quote": "HKD"}, True)
except ValueError:
    pass
else:
    raise AssertionError("没有拒绝逆方向汇率")
print(r)
```

输出中的premium定义为A价/H价人民币值减1。负值与正值只对应这一定义，不能与其他文章相反分母的“A/H比”混用。结果保留原始两条记录和汇率来源，使以后修订价格或汇率时能重算，不覆盖原币信息。

##### 4. 有权限时分别核对证券与日线

安装quantdash后，通过QUANTDASH_API_KEY配置自己的凭据，以下代码由读者在自己的环境运行。批量日线返回代码到DataFrame的字典，元数据批量返回列表。缺证券与缺日线都应显式停止，而不是只遍历已返回部分后给出完整结论。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    metadata = qd.instruments.batch(["600036.SH", "03968.HK"])
    frames = qd.klines.batch(["600036.SH", "03968.HK"], period="1d",
                             adjust="none", count=10, to_dataframe=True)
if {"600036.SH", "03968.HK"} - {x["symbol"] for x in metadata}:
    raise ValueError("证券元数据缺项")
if {"600036.SH", "03968.HK"} - set(frames):
    raise ValueError("日线缺标的")
# 元数据只帮助确认证券身份，不自动证明A/H同发行人映射。
# 实际使用时固定起止毫秒，另提供有来源和时点的同日汇率。
```

取到数据后，先按完整代码和日期检查重键、正有限价格及原始调整标签，只选择两边确实有数据的共同本地日期。不要前向填充H股休市日再称作当日行情。count=10也不表示十个指定交易日已齐，应根据实际返回首尾与目标日期集合确认。

##### 5. 同日收盘为什么仍不能当交易机会

A股与港股通常有不同收盘时刻，市场信息在两者之间可能继续变化。外汇的采样时点也可能不同。严格做同时点比较需要另选可得信息切面，日线本身不能补出缺少的分钟价格。

进一步讨论可交易价差，还需交易通道、可买卖范围、费用、税费、资金与结算安排，不能由静态价格比推出。数据接口只提供观测，本地计算也不对冲所有制度风险。没有可信汇率时，可以并列本币价格和日期，明确不计算溢价。

##### 6. FAQ

**Q：1. 证券元数据里名称相同，就能自动确认A/H关系吗？**

**A：** 不能。名称是线索，仍需有来源的发行人与证券权利映射；本文的确认开关必须来自实际核查，不能由字符串相似度代替。

**Q：2. 汇率只有最近一条，可以拿来换算所有历史日期吗？**

**A：** 那会把不同时间的信息混合。应提供对应日期和明确时点的汇率，缺项就保留本币，不用最新汇率回填历史。

**Q：3. A价比换算后的H价高，就有套利收益吗？**

**A：** 不成立。静态比值没有包含同时成交、交易资格、费用、结算和资金约束，不能当作可执行收益。

##### 7. 小结

先核身份，再核时间与币种，最后按公开定义计算。让缺项保持缺项、让原币观测可追溯，比生成一个没有比较条件的“哪边更贵”数字更有意义。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-19_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第162行｜给自己搭一个量化研究工作台：AlphaFeed 管数据，Codex 管代码

标题：个人量化研究工作台：冻结数据、分离信号并保存每次实验

摘要：从目录、数据缓存、双均线、下一开盘回测到唯一实验报告，建立可核查的个人研究流程。

正文：

**一句话回答：** 个人量化工作台应把取数、信号、执行假设、参数与实验产物分开，并为每次研究留下可以复查的输入和代码版本。

##### 1. 先解决实验无法追溯的问题

零散脚本的麻烦不只在文件名越来越长。策略改过参数、数据换过复权、股票池更新过，而图表仍保存在同一目录，就很难判断两个结果为什么不同。即使代码由Codex协助完成，研究者也需要保存修改依据与验证范围，不能把生成过程当作正确性证明。

一个轻量目录已经足够起步：



```text
quant-workbench/
  data/raw/
  data/processed/
  strategies/ma_cross.py
  strategies/etf_rotation.py
  reports/charts/
  reports/runs/
  configs/ma_cross.json
  configs/etf_rotation.json
  notebooks/
  data_loader.py
  backtest.py
  reporting.py
  main.py
  requirements.txt
```



raw保存有请求口径的快照，processed保存派生数据，strategies只生成信号，backtest负责执行时点、成本与统计。notebooks可以探索，但正式结果应回到可记录参数的入口。该目录不是专业交易系统，也没有自动保证数据稳定或研究有效。

##### 2. 数据层：固定查询口径并校验缓存

QuantDash日线接口提供period、count、adjust和毫秒截止等参数。缓存不能仅用symbol与count命名后永久代表“最新800条”，否则时间过去后仍会读到旧窗口。下面以显式end_time及请求哈希生成键，保存CSV哈希和请求元数据；命中表示重用冻结快照，不表示查询到了最新市场数据。

将以下内容保存为data_loader.py。示例需要pandas与quantdash，密钥使用QUANTDASH_API_KEY，不写进配置、CSV或日志。历史范围与市场权限需实际账户确认。



```python
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
from quantdash import QuantDash

class QuantDashDataLoader:
    def __init__(self, cache_dir="data/raw"):
        self.qd = QuantDash()
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.last_snapshot = None

    def load_daily_bars(self, symbol, *, end_time, count=800,
                        adjust="forward", use_cache=True):
        request = dict(symbol=symbol,period="1d",count=count,
                       adjust=adjust,end_time=int(end_time))
        key = hashlib.sha256(json.dumps(request,sort_keys=True).encode()).hexdigest()
        path = self.cache_dir/(key+".csv")
        meta_path = self.cache_dir/(key+".json")
        if use_cache and path.exists() and meta_path.exists():
            meta = json.loads(meta_path.read_text())
            if meta["request"] != request or hashlib.sha256(path.read_bytes()).hexdigest()!=meta["csv_sha256"]:
                raise ValueError("缓存校验失败")
            frame = pd.read_csv(path)
        else:
            frame = self.qd.klines.get(symbol,period="1d",count=count,adjust=adjust,
                end_time=int(end_time),to_dataframe=True)
            if frame.empty:
                raise ValueError("没有日线")
            frame = frame.sort_values("timestamp").reset_index(drop=True)
            frame.to_csv(path,index=False)
            meta = {"request":request,"csv_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
                    "retrieved_at":pd.Timestamp.now(tz="UTC").isoformat()}
            meta_path.write_text(json.dumps(meta,ensure_ascii=False,indent=2))
        if frame.empty or frame["trade_date"].duplicated().any():
            raise ValueError("日线为空或交易日重复")
        prices = frame[["open","high","low","close"]].apply(pd.to_numeric,errors="coerce")
        if not np.isfinite(prices.to_numpy()).all() or (prices<=0).any().any():
            raise ValueError("价格无效")
        if (frame["timestamp"]>end_time).any():
            raise ValueError("观测越过截止")
        frame[["open","high","low","close"]] = prices
        self.last_snapshot = meta
        return frame.sort_values("timestamp").reset_index(drop=True)

    def load_quotes(self, symbols):
        return self.qd.quotes.get(symbols=symbols,to_dataframe=True)

    def close(self):
        self.qd.close()
```



复权历史可能随公司行为和服务修订变化，即便截止相同也可能有新版本。冻结缓存适合重现某次输入，重新下载适合检查更新，两者应分成不同实验。快照读取不复用日线缓存，且必须另外检查时间戳与陈旧度。

策略函数通过这个模块拿到规范字段，不必重复处理SDK调用。以后替换数据层时，也要维持日期、复权、单位与缺项合同，不能只把列名改成相同就认为资料等价。

##### 3. 策略层：只产生信号，不提前计算收益

双均线的短窗口20、长窗口60保持在配置中。长窗口未形成时signal为空，避免把预热期当成可评估的空仓策略。下面保存为strategies/ma_cross.py。



```python
import numpy as np
import pandas as pd

def ma_cross_signal(df, short_window=20, long_window=60):
    if not 1 <= short_window < long_window:
        raise ValueError("均线窗口必须为正且短小于长")
    out = df.copy()
    out["ma_short"] = out["close"].rolling(short_window,min_periods=short_window).mean()
    out["ma_long"] = out["close"].rolling(long_window,min_periods=long_window).mean()
    ready = out["ma_long"].notna()
    out["signal"] = np.where(ready,(out["ma_short"]>out["ma_long"]).astype(float),np.nan)
    return out
```



signal是在当日收盘后才可获得的研究目标，不是当日开盘已经持有的仓位。把信号与收益分开，才能统一检查不同策略的执行时间，也避免每个策略各复制一份有不同口径的回测代码。

##### 4. 回测层：下一开盘执行与初始资金基准

这里明确采用教学假设：收盘后算信号，下一交易日开盘调整，持有到再下一开盘；以open到下一open的收益计账。这样不把收盘后才产生的信号用于此前的价格区间。费用0.0003、滑点0.0002为单边换手假设，不是已验证的真实成交成本。

以下保存为backtest.py。末行没有下一开盘价格，因此不创建新的收益区间；终点不强制平仓，读者若需平仓应另计退出成本。停牌、涨跌停、部分成交、分红现金和冲击成本都未模拟。



```python
import numpy as np
import pandas as pd

def calc_metrics(equity, returns):
    if len(returns)==0:
        raise ValueError("没有可评估区间")
    total = float(equity.iloc[-1]-1.0)  # 初始资金是1，不除以首个已扣费净值。
    annual = float((1+total)**(252/len(returns))-1)
    peaks = equity.cummax().clip(lower=1.0)
    std = returns.std(ddof=1)
    sharpe = None if len(returns)<2 or not np.isfinite(std) or std==0 else float(returns.mean()/std*np.sqrt(252))
    return dict(total_return=total,annual_return=annual,
                max_drawdown=float((equity/peaks-1).min()),sharpe=sharpe)

def backtest_single_asset(df, fee=0.0003, slippage=0.0002):
    if fee<0 or slippage<0:
        raise ValueError("成本不能为负")
    out = df.copy().reset_index(drop=True)
    out["position"] = out["signal"].shift(1).fillna(0.0)
    out["next_open"] = out["open"].shift(-1)
    # 从首次可执行信号之后开始评估，不将预热期计入年化长度。
    eligible = out["signal"].shift(1).notna() & out["next_open"].notna()
    out = out.loc[eligible].copy()
    if out.empty:
        raise ValueError("样本不足以完成预热与下一开盘执行")
    out["ret"] = out["next_open"]/out["open"]-1
    if not np.isfinite(out["ret"]).all():
        raise ValueError("区间收益无效")
    prior = out["position"].shift(1).fillna(0.0)
    out["turnover"] = (out["position"]-prior).abs()
    out["cost"] = out["turnover"]*(fee+slippage)
    out["strategy_ret"] = out["position"]*out["ret"]-out["cost"]
    if (out["strategy_ret"]<=-1).any():
        raise ValueError("资金路径无效")
    out["equity"] = (1+out["strategy_ret"]).cumprod()
    return out,calc_metrics(out["equity"],out["strategy_ret"])
```



总收益以初始资金1为基准，回撤峰值也包含初始1，避免首个区间亏损被隐藏。年化使用252个交易区间的近似，Sharpe未减无风险收益；样本很短或零波动时返回空值而不是伪造高质量统计。该模型用于核查数据流，不代表可以在复权开盘价真实成交。

##### 5. 配置层：同一参数可以重新运行

保持600519.SH、800条、前复权、20/60窗口与两项成本。新增asof是为冻结查询边界，并非改变策略假设。示例截止只是演示，应选已确认结束会话的时点；count并不保证足够预热，运行时会检查实际数量。保存为configs/ma_cross.json。



```json
{
  "name": "ma_cross_600519",
  "symbol": "600519.SH",
  "count": 800,
  "adjust": "forward",
  "short_window": 20,
  "long_window": 60,
  "fee": 0.0003,
  "slippage": 0.0002,
  "asof": "2024-01-06T12:00:00+00:00"
}
```



main.py按顺序读配置、取冻结输入、生成信号、计算回测、保存产物。不要把Key写入JSON；CODE_VERSION由研究者填真实代码提交，不能用固定字符串假称已记录版本。



```python
import json
import os
from datetime import datetime
from data_loader import QuantDashDataLoader
from strategies.ma_cross import ma_cross_signal
from backtest import backtest_single_asset
from reporting import save_run

with open("configs/ma_cross.json",encoding="utf-8") as f:
    config = json.load(f)
code_version = os.environ.get("CODE_VERSION")
if not code_version:
    raise ValueError("请设置实际代码提交标识CODE_VERSION")
end = datetime.fromisoformat(config["asof"])
if end.tzinfo is None:
    raise ValueError("asof需要时区")
loader = QuantDashDataLoader()
try:
    bars = loader.load_daily_bars(config["symbol"],count=config["count"],
        adjust=config["adjust"],end_time=int(end.timestamp()*1000))
    signals = ma_cross_signal(bars,config["short_window"],config["long_window"])
    result,metrics = backtest_single_asset(signals,config["fee"],config["slippage"])
    directory = save_run(config,metrics,result,loader.last_snapshot,code_version)
    print({"metrics":metrics,"run_dir":str(directory)})
finally:
    loader.close()
```



配置只能记录“想请求什么”，快照元数据记录“实际用了什么”。二者都应保存，尤其是实际首尾、返回条数和缓存哈希；否则相同参数在不同数据版本下的差异仍无法解释。

##### 6. 报告层：唯一实验目录避免覆盖

下面保存为reporting.py。每次以UTC时间、配置哈希和随机短标识创建新目录；config、metrics、result.csv、equity.png与provenance一并归档。目录创建不允许覆盖，确保后续试验不会擦掉先前结果。



```python
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import hashlib
import json
import matplotlib.pyplot as plt

def save_run(config, metrics, result, snapshot, code_version):
    digest = hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = Path("reports/runs")/(config["name"]+"_"+stamp+"_"+digest[:8]+"_"+uuid4().hex[:6])
    run_dir.mkdir(parents=True,exist_ok=False)
    records = {"config":config,"metrics":metrics,"provenance":{
        "snapshot":snapshot,"code_version":code_version,"config_sha256":digest,
        "rows":len(result),"first_trade_date":str(result["trade_date"].iloc[0]),
        "last_trade_date":str(result["trade_date"].iloc[-1]),
        "execution":"signal_at_close_next_open_to_next_open",
        "forced_terminal_liquidation":False}}
    for name,value in records.items():
        (run_dir/(name+".json")).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
    result.to_csv(run_dir/"result.csv",index=False)
    ax = result.set_index("trade_date")["equity"].plot(figsize=(10,5))
    ax.set_ylabel("Equity (initial capital=1)")
    ax.figure.tight_layout()
    ax.figure.savefig(run_dir/"equity.png",dpi=160)
    plt.close(ax.figure)
    return run_dir
```



一个实验目录包含配置、指标、逐行明细、净值图和来源记录。只发一张图无法复核交易时间关系，保留明细才便于检查position、ret与cost。若要重现到依赖级别，还应保存解释器版本、锁定依赖和系统信息；这段代码没有自动生成完整环境锁。

##### 7. Codex可以协助哪些明确任务

项目结构稳定后，可以提交边界清晰的改动要求。下面是供人工使用的文本示例，不是自动运行的模型指令。每项修改仍需代码审核与有意义的测试，不能从“模型完成”推断研究结果有效。



```text
在strategies/下增加rsi_reversal.py，只生成signal：
RSI低于30进入持有状态，高于50退出；两阈值之间保持先前状态。
明确RSI预热与零分母处理，不在信号函数计算收益。

给backtest_single_asset增加可选benchmark：
要求基准与策略日期和收益区间一致，输出超额序列与信息比率。
说明年化、零波动、缺失基准和费用口径，不编造实测结果。

审查未来信息：逐行列出signal可得时刻、position执行时刻和ret区间。
检查下一开盘价格仅用于事后评价，不用于当时决策。
```



##### 8. 长期项目说明应写清数据合同

给编码助手的上下文可以列出真实客户端方法与项目职责，但不能只写“信号shift就安全”。是否前视取决于数据可得、执行与收益区间三者的关系。以下说明可保存在项目文档，由研究者审查后使用。



```text
个人量化研究工作台；数据客户端为QuantDash，文档入口见本文参考。
日线：qd.klines.get(symbol,period="1d",count=800,adjust="forward",to_dataframe=True)
批量日线：qd.klines.batch(symbols,period="1d",count=800,adjust="forward",to_dataframe=True)
快照：qd.quotes.get(symbols=symbols,to_dataframe=True)
A股/ETF集合：qd.quotes.get(universes="CN_Stock",to_dataframe=True)
或universes="CN_ETF"；覆盖与权限另行确认，集合成员也有时间偏差。
五档：qd.depth.get(symbol)，返回字典，不当成属性对象。
数据层负责冻结窗口、校验与缓存；策略层只产signal。
回测层负责执行假设、position、区间收益、费用、净值和指标。
每次实验保存配置、数据哈希、代码提交、指标、明细与图。
API Key只从QUANTDASH_API_KEY读取，不进入源码或模型上下文。
新增代码不得制造账户权限、性能、行情或收益的实测结论。
```



##### 9. 命令行闭环稳定后再做界面

| 扩展方向 | 输入与实现思路 | 额外需要核验 |
| --- | --- | --- |
| 参数面板 | Streamlit读取配置表单 | 参数验证与任务隔离 |
| 图表展示 | 净值、回撤、持仓明细 | 时间标签与初始资金 |
| 实验列表 | reports/runs逐目录读取 | 版本与来源能否追溯 |
| 盘中监控 | 独立快照查询与时戳检查 | 频率、权限和陈旧数据 |
| 研究摘要 | 仅引用metrics与明细事实 | 禁止虚构归因和交易建议 |

工作台的闭环是提出问题、冻结输入、生成信号、按明确时点评价、保存结果、复核后继续迭代。界面不应隐藏失败记录或使不同口径结果看似可以直接比较。没有执行日志时，本文不报告速度、收益或运行成功率。

##### 10. 小结

量化研究环境的价值在于把每次实验变成可追溯对象。数据客户端负责获取资料，编码助手可以协助实现和审查，研究者仍负责假设、版本、风险与结论。先让一次实验的来龙去脉清楚，再增加策略与界面。

##### 11. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=strategy&utm_source=tencent)

---

<!-- article:2026-12-19_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第208行｜同一家公司的 A 股和 H 股哪边更贵？先把币种和可交易时点放到表里

标题：同一家公司的A股和H股，直接看价格就能判断哪边贵吗？

摘要：从比较成立的条件展开，保留本币、映射依据、汇率方向和收盘时点，缺项时不输出虚假的价差结论。

正文：

**一句话回答：** 同一家公司的两地股价也可能是两个不可直接相除的观测；币种、收盘时刻和交易条件没写清，所谓“溢价”就缺少定义。

##### 1. 一个看起来简单的比较，藏了三次选择

看到A股35、H股36，第一步不是挑便宜的一边，而是问35和36分别是什么币种。换算之后还要问：这两个价格在哪个时点形成，映射是否确属同一发行人和可比较的证券权利？最后才轮到选择哪个作分母。只展示百分比，读者无法知道这些选择是否一致。

本文以600036.SH、03968.HK作为需要自行验证的示例代码，不声称完成了真实映射。比较范围仅是同一本地日期的不复权收盘对照，不代表同时可得报价，也没有证明实际交易渠道、成本或套利收益。

##### 2. 让“不能比较”成为正常结果

接口可以按代码查证券和日线，但股票数据入口不是外汇服务，也不是发行人关系数据库。缺汇率、缺一边价格、日期不一致或映射未确认时，应返回资格状态。把旧价补齐或让AI猜一个汇率，会使表格整齐，却让比较含义消失。

| 当前缺什么 | 应输出什么 |
| --- | --- |
| 发行人映射依据 | 映射待确认，不产生溢价 |
| 某市场当日价格 | 缺观测，不以旧收盘替代 |
| 同日汇率 | 保留两边本币价格 |
| 汇率方向明确性 | 拒绝计算，不偷偷取倒数 |
| 同时点信息 | 仅作静态日期对照，说明收盘不同步 |

##### 3. 用合成数字说明计算合同

下面的35人民币、36港元与0.9换算率都是人工值。它们不对应真实历史记录。函数要求显式确认映射、明确报价方向，结果附带原始观测与换算依据；缺项不生成一个貌似精确的百分比。

```python
from decimal import Decimal, InvalidOperation

def positive(value):
    try:
        x = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("不是十进制价格")
    if not x.is_finite() or x <= 0:
        raise ValueError("数值必须为正有限数")
    return x

def compare_ah(a, h, fx, company_mapping_confirmed=False):
    if not company_mapping_confirmed:
        return {"status": "mapping_unconfirmed"}
    if a is None or h is None or fx is None:
        return {"status": "absent", "premium": None}
    if a["currency"] != "CNY" or h["currency"] != "HKD":
        raise ValueError("证券币种与本例合同不符")
    if (fx["base"], fx["quote"]) != ("HKD", "CNY"):
        raise ValueError("需要每1HKD对应CNY，拒绝猜测或自动翻转汇率")
    if not a["trade_date"] == h["trade_date"] == fx["date"]:
        return {"status": "date_mismatch", "premium": None}
    if a["adjust"] != "none" or h["adjust"] != "none":
        raise ValueError("静态价格比较须统一不复权口径")
    converted = positive(h["close"]) * positive(fx["value"])
    return {"status": "comparable_local_date", "premium": str(positive(a["close"])/converted-1),
            "a_original": a, "h_original": h, "h_cny": str(converted),
            "fx_source": fx["source"], "fx_as_of": fx["as_of"],
            "warning": "共同本地日期不等于同时收盘或可执行套利"}

# 人工价格、人工汇率，不是600036.SH或03968.HK的真实观测。
a = {"symbol": "600036.SH", "trade_date": "2024-01-02", "currency": "CNY", "close": "35", "adjust": "none"}
h = {"symbol": "03968.HK", "trade_date": "2024-01-02", "currency": "HKD", "close": "36", "adjust": "none"}
fx = {"base": "HKD", "quote": "CNY", "value": "0.9", "date": "2024-01-02",
      "source": "synthetic", "as_of": "2024-01-02T16:00:00+08:00"}
r = compare_ah(a, h, fx, True)
assert r["h_cny"] == "32.4"
assert compare_ah(a, None, fx, True)["premium"] is None
try:
    compare_ah(a, h, {**fx, "base": "CNY", "quote": "HKD"}, True)
except ValueError:
    pass
else:
    raise AssertionError("没有拒绝逆方向汇率")
print(r)
```

将H价换为32.4人民币后，才有资格按A/H人民币值减1解释结果。反向定义会得到不同符号和幅度，所以报告还应保留公式。测试断言表达的是读者可在离线环境验证的预期行为，不是接口或真实价差实测。

##### 4. 接入真实资料时仍要分层核对

QuantDash的批量证券资料与日线返回容器不同，不能把它们当成同一张已对齐表。代码检查请求集合有没有缺项；账户是否有相应市场范围，则以真实响应和合同为准。Key放在自己的环境变量，不进入比较记录。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    metadata = qd.instruments.batch(["600036.SH", "03968.HK"])
    frames = qd.klines.batch(["600036.SH", "03968.HK"], period="1d",
                             adjust="none", count=10, to_dataframe=True)
if {"600036.SH", "03968.HK"} - {x["symbol"] for x in metadata}:
    raise ValueError("证券元数据缺项")
if {"600036.SH", "03968.HK"} - set(frames):
    raise ValueError("日线缺标的")
# 元数据只帮助确认证券身份，不自动证明A/H同发行人映射。
# 实际使用时固定起止毫秒，另提供有来源和时点的同日汇率。
```

证券资料可以帮助验证完整代码、市场和名称，但仍需另外核查A/H同发行人关系。取日线时固定周期、adjust和窗口；共同日期要由两边实际返回确定，不能把某个市场的休市填为另一边的交易日。

##### 5. 为什么价格差不等于可以买到的收益

A股收盘之后港股可能仍在交易，同一个日历标签并没有创造同步行情。汇率也有自己的观测时刻。如果研究问题要求“当时能够知道什么”，应先固定信息截止时间，日线无法替缺少的分钟观测提供答案。

此外，交易资格、结算、税费和资金路径都可能阻止静态差异转化成收益。本文只提供一张可复核的价格比较表，不替读者决定买哪边。资料不够时并列原币价格和来源日，本身就是完整且诚实的输出。

##### 6. FAQ

**Q：1. 两个价格用同一天日期，为什么还不算同步？**

**A：** 日期是市场本地标签，收盘和信息更新时间仍可能不同。需要同时点对照时，应使用与截止时点相符的观测，不能只按日期合并。

**Q：2. 为什么程序不自动把反向汇率取倒数？**

**A：** 先拒绝可以暴露输入合同错误。确需换向时应作为明确转换步骤保留原报价、公式与来源，而不是悄悄纠正标签。

**Q：3. 没有汇率，报告是否就毫无价值？**

**A：** 仍可以展示本币价格、币种、日期和缺项状态，只是不应继续输出统一币种溢价或投资判断。

##### 7. 小结

先让每个数字带上身份和时间，再讨论价格关系。比较结果最重要的不是小数点后几位，而是别人能否检查它成立的全部前提。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-19_1500_A_csdn -->
#### CSDN

来源：Sheet2 第212行｜让股票 MCP 按日期查价：怎样防住‘用最新价回填历史问题’？

标题：自建只读MCP历史价格工具：指定日期查询不能回落实时快照

摘要：用强制日期与复权合同、真实交易日匹配和三个离线场景，阻止历史问题被最新价格错误回答。

正文：

**一句话回答：** 自建只读MCP行情工具应把代码、日期与复权口径设为必填，将某日价格问题固定路由到历史日线；缺值或无权限时返回状态，不回落到最新价。

##### 1. 一次错误路由会把真数字变成假答案

用户问“某年某月某日收盘多少”，工具却调用快照接口，得到的数字可能本身真实，但不属于被问日期。模型若照着数字补一句历史说明，就把正确字段放进了错误时间。问题不只在模型措辞，而在工具契约没有约束价格类型。

本文实现的是自建处理器核心，不是QuantDash官方MCP服务。MCP传输、认证、工具注册和客户端协议需另行核实；这里不部署服务、不调用模型，也不提供下单动作。研究价格查询与投资建议有不同职责。

##### 2. 输入合同必须先于模型自由描述

代码必须来自固定允许列表；日期按该市场本地自然日解析；adjust由调用者明确给出。没有日期或口径时先提问，不在后台静默默认。日线查询使用该日的起止毫秒窗口，返回后还要检查实际trade_date，避免把最近一条当成目标日。

| 项目 | 合同 | 遇到缺项怎么办 |
| --- | --- | --- |
| symbol | 带市场后缀且在白名单 | 拒绝或请求明确选择 |
| requested_date | 市场本地日期 | 不改成今天 |
| adjust | none/forward/backward | 不猜价格口径 |
| actual_trade_date | 实际返回日线日期 | 无匹配则为null |
| price/source | close与明确日线来源 | 不借快照补齐 |
| status | observed/absent/错误 | 进入回答而非被抹去 |

日线可能尚未结束，因此正式历史收盘工具还应限制到已确认结束的会话。下面的例子使用过去日期，重点验证路由和结果日期，不把某个timestamp存在视为最终收盘证明。

##### 3. 三个离线场景约束错误回落

模拟正常日期、周末无数据与403。fake_fetch即使返回前一日数据，周末请求也保持absent，不改写该条日期。整个函数没有quotes分支，权限错误同样不会触发“换接口试试”的隐式补值。

```python
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from math import isfinite
ZONES = {"600519.SH": "Asia/Shanghai", "00700.HK": "Asia/Hong_Kong",
         "AAPL.US": "America/New_York"}
ADJUSTS = {"none", "forward", "backward"}

def historical_price(symbol, requested_date, adjust, fetch):
    if symbol not in ZONES or adjust not in ADJUSTS:
        raise ValueError("代码或价格口径不在允许范围")
    day = date.fromisoformat(requested_date)
    zone = ZoneInfo(ZONES[symbol])
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day+timedelta(days=1), time.min, zone)
    result = {"symbol": symbol, "requested_date": day.isoformat(),
              "actual_trade_date": None, "adjust": adjust, "price": None,
              "price_field": "close", "source": "QuantDash klines.get/1d",
              "status": "absent"}
    try:
        rows = fetch(symbol=symbol, start_time=int(start.timestamp()*1000),
                     end_time=int(end.timestamp()*1000)-1, adjust=adjust)
    except Exception as exc:
        # 不把服务器错误正文、请求头或密钥放进模型上下文。
        result.update(status="permission_denied" if getattr(exc,"status_code",None)==403
                      else "query_error", error_type=type(exc).__name__)
        return result
    matches = [r for r in rows if r.get("trade_date") == day.isoformat()]
    if len(matches) > 1:
        raise ValueError("同日存在多条日线，拒绝猜选")
    if matches:
        p = float(matches[0]["close"])
        if not isfinite(p) or p <= 0:
            raise ValueError("收盘价无效")
        result.update(actual_trade_date=matches[0]["trade_date"], price=p, status="observed")
    return result

calls = []
def fake_fetch(**request):
    calls.append(request)
    return [{"trade_date":"2024-01-05","close":100.0}]
class Denied(Exception):
    status_code = 403
def denied(**request):
    raise Denied()
normal = historical_price("AAPL.US","2024-01-05","none",fake_fetch)
weekend = historical_price("AAPL.US","2024-01-06","none",fake_fetch)
blocked = historical_price("AAPL.US","2024-01-05","none",denied)
assert normal["status"] == "observed" and normal["actual_trade_date"] == "2024-01-05"
assert weekend["status"] == "absent" and weekend["price"] is None
assert blocked["status"] == "permission_denied" and blocked["price"] is None
assert all("start_time" in r and "end_time" in r for r in calls)
print(normal, weekend, blocked, sep="\n")
```

人工收盘100只为检验流程，没有对应真实行情。客户端异常只向调用者暴露类别与状态，不能把异常中的请求头、Key或内部响应正文直接塞进模型上下文。若出现重复日线，示例明确拒绝，而不是随便挑第一条。

##### 4. 用SDK适配历史取数，再接入自己的协议层

QuantDash客户端的klines.get提供symbol、period、count、start_time、end_time、adjust及DataFrame选择。这里不猜测额外REST基址，只通过已核对的客户端调用历史日线。环境变量QUANTDASH_API_KEY由服务进程读取，工具参数不接受Key。

```python
from quantdash import QuantDash
# historical_price是前述自建函数；只注册这个受限处理器，不注册实时价替代分支。
with QuantDash() as qd:
    def fetch(**request):
        frame = qd.klines.get(period="1d", count=100,
            to_dataframe=True, **request)
        return frame.to_dict("records")
    result = historical_price("AAPL.US", "2024-01-05", "none", fetch)
    print(result)
```

实际历史覆盖和权限需由账户验证；此处理器仅支持明确日期的历史日线，不支持用快照替代缺项。返回空不一定证明周末休市，也可能是数据缺项；absent只表示这次没有目标日观测。若要解释休市，应另查可靠日历，不能从单次空响应直接推断原因。

##### 5. 协议接入还需要哪些服务约束

真实MCP注册应把schema的必填字段、枚举、错误状态与处理器保持一致，并在入口认证、限流、设置超时和响应大小限制。文章只展示读取价格的核心，没有声称已经提供某种官方工具端点或完成了客户端集成。

回复模板也要受约束：observed可以陈述“某代码某交易日某口径收盘为某值”；absent应说明没有观测；permission_denied应说明权限不足。任何状态都不能将最新价标为请求日，更不能让模型从常识填入缺失价格。

审计记录可保存请求日期、symbol、adjust、执行时点、状态与观测日期，不保存Key。若之后补齐，应以新查询记录追加，不覆盖旧时点的错误结果。这样能区分资料后来补全与系统当时已经知道的事实。

##### 6. FAQ

**Q：1. 周末没有日线，为什么不自动用周五价格？**

**A：** 用户问的是指定日，不是最近交易日。可以另外提供显式“最近已知观测”，但必须保留真实日期并说明语义改变，不能冒充周末收盘。

**Q：2. 403后调用quotes能提高成功率吗？**

**A：** 不能拿不同语义的快照替代历史收盘。权限错误应明确返回，后续授权或查询策略需要独立处理。

**Q：3. 这些代码说明官方MCP已经可用了吗？**

**A：** 没有。它是自建只读处理器示例，协议封装、工具注册与客户端兼容仍需另行确认。

##### 7. 小结

历史价格工具的正确性来自严格的输入、固定的历史路由与真实观测日期。模型可以解释结果，但不能替工具补出不存在的某日价格。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-19_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第166行｜如何从 0 到 1 跑一个可复现的量化策略

标题：第一份双均线研究：日线、执行时点、风险指标与跨市场扩展

摘要：从安装与日线字段开始，完整实现20/60均线、下一开盘路径和指标，再扩展批量股票与快照筛选。

正文：

**一句话回答：** 第一份均线研究应先固定代码、复权和已结束的数据窗口，再分别计算信号、下一开盘持仓、区间收益与风险指标，最后才扩展市场和观察列表。

##### 1. 准备接口与明确的证券代码

初学量化常在真正计算均线之前就遇到代码格式、日期和字段差异。把这些输入约束写清楚，能减少后续调试，但不能保证策略有效。本文只实现基础研究流程，不提供稳赚模型、买卖建议或未经执行的成绩。

安装依赖的命令如下，示例命令不在本文生成过程中执行：



```bash
pip install quantdash pandas matplotlib
```



SDK可以显式接收占位Key，但真实项目更适合由环境配置，不将密钥写进源码或研究产物。



```python
from quantdash import QuantDash
# 仅演示参数形式，真实值不要提交到仓库。
# qd = QuantDash(api_key="your-api-key")
qd = QuantDash()
```





```bash
export QUANTDASH_API_KEY="your-api-key"
```



环境应在启动Python进程前配置。证券代码保留市场后缀，避免同一串数字在不同市场被误解：

| 市场 | 示例代码 | 还要核对 |
| --- | --- | --- |
| 上海 | 600519.SH | 名称、交易状态与日期 |
| 深圳 | 000001.SZ | 名称及证券类型 |
| 美国 | AAPL.US | 时区、币种与会话 |
| 香港 | 00700.HK | 前导零、币种与交易日 |

后缀一致只是格式，不证明账户已经有该市场权限。不得通过字符串拼接猜测陌生代码的身份，应使用元数据和可靠标的清单核对。

##### 2. 先读300根日线，检查返回而非只看图

以600519.SH为例，指定1d、count=300与forward。输出先按timestamp排序，再检查交易日重复和价格质量。正式研究应传明确end_time并确认末根会话已结束；count是请求上限，不能替代实际长度检查。



```python
import numpy as np
import pandas as pd
from quantdash import QuantDash
qd = QuantDash()
df = qd.klines.get("600519.SH",period="1d",count=300,
                   adjust="forward",to_dataframe=True)
if df.empty or df["trade_date"].duplicated().any():
    raise ValueError("日线为空或日期重复")
df = df.sort_values("timestamp").reset_index(drop=True)
print(df.tail())
```



| 字段 | 研究含义 | 检查事项 |
| --- | --- | --- |
| trade_date | 市场时区下的日期标签 | 非统一UTC自然日 |
| timestamp | 观测毫秒时间戳 | 不自动证明会话结束 |
| open/high/low/close | 当前复权口径OHLC | 有限、正、价格关系 |
| volume | 成交量字段 | 单位应按市场核实 |
| amount | 成交金额字段 | 原始缺字段时转换器可能填零 |

前复权会影响历史价格水平和均线；后复权、不复权也有不同用途。客户端类型列出forward_additive和backward_additive，但这不能证明当前账户每个标的都支持，附加口径应以实际响应核实。下面把候选分别查询并记录状态，不将被拒绝的口径当成已通过。




```python
adjustments = ["forward","backward","forward_additive","backward_additive","none"]
for adjust in adjustments:
    try:
        sample = qd.klines.get("600519.SH",period="1d",count=5,
                               adjust=adjust,to_dataframe=True)
        print(adjust,"rows",len(sample))
    except Exception as exc:
        print(adjust,"query_failed",type(exc).__name__,getattr(exc,"status_code",None))
```



初学阶段固定一种有依据的复权方式，并记录资料版本。前复权历史可能随公司行为修订，保存输入快照才能解释后来重跑的差异。复权价格不能直接保证分红再投与税费后的账户总收益，也不是实际成交价格。

##### 3. 双均线信号与执行区间分开

规则保持20日均线高于60日均线则持有，否则现金。均线在当日收盘后才知道，所以这里采用下一交易日开盘执行，持有到再下一开盘的教学假设。不能只写一个shift就宣称所有前视问题已经消失。

以下函数在预热期将signal保留为空。收益区间最后一行没有下一开盘，因此不计算。输入少于足够预热与执行的长度、日期重复、价格非正或非有限时拒绝继续。



```python
def ma_path(bars,short_window=20,long_window=60):
    if not 1<=short_window<long_window:
        raise ValueError("均线参数无效")
    x = bars.sort_values("timestamp").reset_index(drop=True).copy()
    if len(x)<long_window+2 or x["trade_date"].duplicated().any():
        raise ValueError("样本不足或日期重复")
    for field in ["open","high","low","close"]:
        x[field] = pd.to_numeric(x[field],errors="coerce")
        if not np.isfinite(x[field]).all() or (x[field]<=0).any():
            raise ValueError("价格无效")
    if ((x["high"]<x[["open","close","low"]].max(axis=1)) |
        (x["low"]>x[["open","close","high"]].min(axis=1))).any():
        raise ValueError("OHLC关系异常")
    x["ma_short"] = x["close"].rolling(short_window,min_periods=short_window).mean()
    x["ma_long"] = x["close"].rolling(long_window,min_periods=long_window).mean()
    x["signal"] = (x["ma_short"]>x["ma_long"]).astype(float).where(x["ma_long"].notna())
    x["position"] = x["signal"].shift(1)
    x["ret"] = x["open"].shift(-1)/x["open"]-1
    x["interval_end"] = x["trade_date"].shift(-1)
    x = x.dropna(subset=["position","ret"]).copy()
    x["strategy_ret"] = x["position"]*x["ret"]
    x["equity"] = (1+x["strategy_ret"]).cumprod()
    x["buy_and_hold"] = (1+x["ret"]).cumprod()
    return x

bars = qd.klines.get("600519.SH",period="1d",count=800,
                     adjust="forward",to_dataframe=True)
df = ma_path(bars)
print(df[["trade_date","interval_end","close","ma_short","ma_long","position","equity"]].tail())
print("策略价格累计变化",float(df["equity"].iloc[-1]-1))
print("同区间持有参考",float(df["buy_and_hold"].iloc[-1]-1))
```



这一步只计算无成本价格路径，不包含停牌、涨跌停、现金分红、费用或滑点，终点也不强制平仓。它适合检查信号与区间的关系，不能被称为可直接复制的真实账户收益。下一开盘执行仍需有价格和可成交条件，不会由日K自动保证。

| 动作 | 为什么需要 | 应留下的记录 |
| --- | --- | --- |
| 获取资料 | 策略输入要可复核 | 请求参数与原始快照 |
| 固定复权 | 避免调整口径混用 | adjust与版本 |
| 生成信号 | 把假设变成规则 | 窗口与预热状态 |
| 延后执行 | 分开信息与持仓时点 | signal、position与区间起止 |
| 计算净值 | 评价路径而非凭感觉 | 逐行收益与现金状态 |

##### 4. 风险指标应使用真实的初始基准

累计收益以初始资金1为基准，年化用实际可评价区间数而非含预热的全部bar。回撤峰值包含初始1，才能计入最初一段损失。252只是交易区间近似，跨市场或不同频率应重新选择，而不是沿用成精确自然年收益。




```python
def annual_return(equity,periods_per_year=252):
    if equity.empty or (equity<=0).any():
        raise ValueError("净值为空或资金耗尽")
    return float(equity.iloc[-1]**(periods_per_year/len(equity))-1)

def max_drawdown(equity):
    if equity.empty:
        raise ValueError("净值为空")
    peak = equity.cummax().clip(lower=1.0)
    return float((equity/peak-1).min())

def sharpe_ratio(returns,periods_per_year=252):
    sd = returns.std(ddof=1)
    if len(returns)<2 or not np.isfinite(sd) or sd==0:
        return None
    return float(returns.mean()/sd*np.sqrt(periods_per_year))

print("年化近似",annual_return(df["equity"]))
print("最大回撤",max_drawdown(df["equity"]))
print("Sharpe未减无风险",sharpe_ratio(df["strategy_ret"]))
```



历史收益50%、回撤45%只能作为说明风险关系的假设数字，本文没有生成这样的成绩。Sharpe的分母若为零或样本不足，不应填一个看似可以排序的有效数值。对短样本年化更要谨慎，指标不替代分期、基准与样本选择核查。

##### 5. 批量扩展保留每只股票的失败状态

五个代码保持600519.SH、000001.SZ、601318.SH、AAPL.US、00700.HK。批量方法返回字典，应按请求列表逐项检查，不能仅遍历返回项后漏掉无数据代码。单资产观察不直接合成为跨币种等权组合。




```python
symbols = ["600519.SH","000001.SZ","601318.SH","AAPL.US","00700.HK"]
dfs = qd.klines.batch(symbols,period="1d",count=800,adjust="forward",
                      to_dataframe=True,show_progress=True)
print("returned_codes",list(dfs))

def run_ma_strategy(bars,short_window=20,long_window=60):
    path = ma_path(bars,short_window,long_window)
    return {"total_return":float(path["equity"].iloc[-1]-1),
            "annual_return":annual_return(path["equity"]),
            "max_drawdown":max_drawdown(path["equity"]),
            "sharpe":sharpe_ratio(path["strategy_ret"]),
            "first_date":path["trade_date"].iloc[0],
            "last_interval_end":path["interval_end"].iloc[-1]}
results = []
for symbol in symbols:
    one = dfs.get(symbol)
    if one is None or one.empty:
        results.append({"symbol":symbol,"status":"missing"}); continue
    try:
        results.append({"symbol":symbol,"status":"evaluated",**run_ma_strategy(one)})
    except ValueError as exc:
        results.append({"symbol":symbol,"status":"invalid","error_type":type(exc).__name__})
result_df = pd.DataFrame(results)
if "sharpe" not in result_df:
    result_df["sharpe"] = np.nan
result_df = result_df.sort_values("sharpe",ascending=False,na_position="last")
print(result_df)
```



比较时要分别问：条件是否只在单股上突出？不同市场实际评价窗口是否一致？10/30或20/120等参数变化是否只是选择了不同预热区间？结果来自持续趋势还是一段偶然上涨？这些问题不能由排序第一名直接回答。

跨市场会话、币种、税费与复权定义可能不同，统一列名不会自动消除差异。若某市场少数据，应保持缺项，不用其他市场价格补齐。正式分析需要冻结起止和来源版本，才便于复核差异。

##### 6. 快照观察与历史回测是独立任务

观察列表可以读取相同五个代码快照，涨跌幅使用last_price与正的prev_close，显示为小数或百分数时保持一致。无效分母、非有限值与重复代码要处理，timestamp和trade_time同时保留。




```python
watchlist = ["600519.SH","000001.SZ","601318.SH","AAPL.US","00700.HK"]
quotes = qd.quotes.get(symbols=watchlist,to_dataframe=True)
if quotes.empty or quotes["symbol"].duplicated().any():
    raise ValueError("快照为空或重复")
for field in ["last_price","prev_close","volume"]:
    quotes[field] = pd.to_numeric(quotes[field],errors="coerce")
valid = np.isfinite(quotes[["last_price","prev_close","volume"]]).all(axis=1)
valid &= (quotes["last_price"]>0)&(quotes["prev_close"]>0)&(quotes["volume"]>=0)
quotes = quotes.loc[valid].copy()
quotes["change_pct_calc"] = quotes["last_price"]/quotes["prev_close"]-1
cols = ["symbol","last_price","prev_close","change_pct_calc","volume","trade_time","timestamp"]
print(quotes[cols].sort_values("change_pct_calc",ascending=False))

all_cn = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
if all_cn.empty:
    raise ValueError("市场集合为空")
print("本次返回记录数",len(all_cn))
print(all_cn[["symbol","last_price","volume","trade_time"]].head())
volume = pd.to_numeric(all_cn["volume"],errors="coerce")
last = pd.to_numeric(all_cn["last_price"],errors="coerce")
prev = pd.to_numeric(all_cn["prev_close"],errors="coerce")
active = all_cn[(volume>=0)&np.isfinite(volume)&np.isfinite(last)&np.isfinite(prev)
                &(prev>0)&(volume>volume.quantile(0.8))&(last>prev)]
print(active[["symbol","last_price","prev_close","volume"]].head(20))
qd.close()
```



volume高于当次80%分位只表示横截面量较大，不证明相对自身历史突然放量。快照有时间戳也不保证实时性，市场集合返回数量不是固定全市场总数。两类任务应分别记录权限、获取时刻、实际观测和错误。

##### 7. 五个常见错误逐项排除

第一，用当日收盘信号计算此前收益。应先标信号可得时刻，再定义下一可执行时点及对应价格区间，不把shift视为自动消除一切前视的口令。

第二，只对一只股票反复调参。20/60改成17/43可能只是贴合样本，应看多标的、多时段与样本外流程，而不是选历史冠军。

第三，忽略复权。分红、送转和拆股改变序列，固定并保存口径后还要说明现金流是否已纳入，不能把价格调整等同账户核算。

第四，只看累计变化，不看回撤和成本。风险指标、换手、费用和执行约束共同决定研究的适用范围，单个高收益数字没有完整含义。

第五，把搬列名、补缺数误当策略能力。数据清理是必要工程，但不能把静默填充或换源造成的曲线改善解释成策略优势。清理规则应可追溯，研究时间也应留给假设、验证与归因。

##### 8. 学习路径每步都留下可复查对象

从一只股票的日线与收盘图开始，先理解字段；接着写均线、信号、仓位和区间收益，再扩展到20只股票观察差异。之后加入手续费与滑点，拆成数据、信号、回测模块，再学习因子、组合、风险预算和参数检验。

每一步都应有代码、冻结输入、状态与产物，而不是必须出现一条漂亮曲线。出现缺数或权限失败时，正确报告缺口本身就是阶段成果。本文只提供可静态核查的实现，未给出行情请求、性能或策略收益实测。

##### 9. 小结

第一份量化代码可以简单，但输入口径、时点和风险不能含糊。先让读取、信号、执行、收益和缺项之间的关系清楚，再增加参数和市场，才有可持续的研究基础。

##### 10. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=average&utm_source=tencent)

---

<!-- article:2026-12-19_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第212行｜让股票 MCP 按日期查价：怎样防住‘用最新价回填历史问题’？

标题：AI报出的历史股价，怎么确认不是拿最新价替代的？

摘要：从真实数字也会答错时间的问题切入，展示自建只读历史查询的日期合同、错误状态和模型回答边界。

正文：

**一句话回答：** AI能报出一个价格，不表示它回答了你问的那一天；自建工具必须同时证明价格类型、实际日期和查询状态。

##### 1. 最危险的答案可能用了真实数字

假设问题是“某年某月某日收盘价”，但工具拿到的是最新成交快照。数字没有被模型凭空编造，却依然答错了问题。只要求模型引用工具结果还不够，工具本身要保证返回的资料属于所问日期和口径。

这里讨论一种自建只读MCP工具设计，不宣称QuantDash已有官方MCP服务。示例不运行模型、不实现下单，也不把读取行情扩展为投资建议。真正接入客户端时，还需单独验证协议、认证与工具注册。

##### 2. 把“哪一天”变成无法省略的输入

symbol必须明确市场，requested_date按市场时区解释，adjust必须由请求明确。漏填就提问，而不是默认今天。历史窗口只取目标自然日，收到结果后再核对trade_date；哪怕返回一条看起来合理的其他日期，也不能直接接受。

| 常见做法 | 引入的风险 | 本文约束 |
| --- | --- | --- |
| 日期缺失就查最新 | 历史问题悄然变实时 | 日期必填 |
| 空结果拿前值顶上 | 其他交易日被重命名 | 保留absent |
| 权限错误换快照 | 字段语义发生改变 | 明确错误状态 |
| 模型自行补复权 | 同名价格含义不同 | adjust必填 |
| Key作为工具参数 | 密钥进入上下文 | 服务进程独立读取 |

这套约束仅支持已确认结束会话的历史收盘查询。请求一个盘中日期时，还需要会话状态核验，不能因为返回日线就声称已经最终收盘。

##### 3. 人工数据能把错误路径暴露出来

下面给正常日期返回人工收盘100；给周末请求故意返回前一天的记录；第三个场景模拟403。目标是确保后两者没有价格，也不会转用quotes。所有价格与错误均为离线测试输入。

```python
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from math import isfinite
ZONES = {"600519.SH": "Asia/Shanghai", "00700.HK": "Asia/Hong_Kong",
         "AAPL.US": "America/New_York"}
ADJUSTS = {"none", "forward", "backward"}

def historical_price(symbol, requested_date, adjust, fetch):
    if symbol not in ZONES or adjust not in ADJUSTS:
        raise ValueError("代码或价格口径不在允许范围")
    day = date.fromisoformat(requested_date)
    zone = ZoneInfo(ZONES[symbol])
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day+timedelta(days=1), time.min, zone)
    result = {"symbol": symbol, "requested_date": day.isoformat(),
              "actual_trade_date": None, "adjust": adjust, "price": None,
              "price_field": "close", "source": "QuantDash klines.get/1d",
              "status": "absent"}
    try:
        rows = fetch(symbol=symbol, start_time=int(start.timestamp()*1000),
                     end_time=int(end.timestamp()*1000)-1, adjust=adjust)
    except Exception as exc:
        # 不把服务器错误正文、请求头或密钥放进模型上下文。
        result.update(status="permission_denied" if getattr(exc,"status_code",None)==403
                      else "query_error", error_type=type(exc).__name__)
        return result
    matches = [r for r in rows if r.get("trade_date") == day.isoformat()]
    if len(matches) > 1:
        raise ValueError("同日存在多条日线，拒绝猜选")
    if matches:
        p = float(matches[0]["close"])
        if not isfinite(p) or p <= 0:
            raise ValueError("收盘价无效")
        result.update(actual_trade_date=matches[0]["trade_date"], price=p, status="observed")
    return result

calls = []
def fake_fetch(**request):
    calls.append(request)
    return [{"trade_date":"2024-01-05","close":100.0}]
class Denied(Exception):
    status_code = 403
def denied(**request):
    raise Denied()
normal = historical_price("AAPL.US","2024-01-05","none",fake_fetch)
weekend = historical_price("AAPL.US","2024-01-06","none",fake_fetch)
blocked = historical_price("AAPL.US","2024-01-05","none",denied)
assert normal["status"] == "observed" and normal["actual_trade_date"] == "2024-01-05"
assert weekend["status"] == "absent" and weekend["price"] is None
assert blocked["status"] == "permission_denied" and blocked["price"] is None
assert all("start_time" in r and "end_time" in r for r in calls)
print(normal, weekend, blocked, sep="\n")
```

周末场景的absent只代表没有匹配日期，不自动解释成休市。真实系统还可能遇到停牌、权限和数据缺失。想说明缺失原因，必须有独立证据，不能让模型从“看起来像周末”直接编出交易日历结论。

##### 4. 真正取价时保留这套合同

下面使用QuantDash日线客户端适配fetch，Key由QUANTDASH_API_KEY环境变量进入服务进程。请求层只传代码、窗口与复权，不把任何密钥传给模型。DataFrame转记录后仍由historical_price核对日期与有效价格。

```python
from quantdash import QuantDash
# historical_price是前述自建函数；只注册这个受限处理器，不注册实时价替代分支。
with QuantDash() as qd:
    def fetch(**request):
        frame = qd.klines.get(period="1d", count=100,
            to_dataframe=True, **request)
        return frame.to_dict("records")
    result = historical_price("AAPL.US", "2024-01-05", "none", fetch)
    print(result)
```

方法签名不保证所有市场与日期在当前账户可用。网络错误、403和空响应分别保留状态。错误处理只返回异常类别，避免把服务器正文和请求细节带入上下文；内部日志也应按同样原则隐藏敏感值。

##### 5. 返回的状态应当直接约束自然语言

observed意味着可以陈述目标代码、日期、close与复权口径；absent意味着不能生成价格句子；permission_denied意味着查询被权限阻止。模型应解释这些状态，而不是把状态当作可以忽略的技术噪声。

如果产品还想提供“距离所问日期最近的已知价格”，应设计另一种明确返回实际日期的查询，先得到用户意图确认。把两种问题共用一个隐藏的回落路径，会使读者无法判断自己看到的是目标日数据还是替代观测。

工具接入之后还需要身份认证、频率和体积限制，以及保留不含密钥的审计记录。本文的核心函数不是可直接暴露到公网的完整服务，也没有声称MCP协议层已经实现。职责分清之后，AI才能围绕证据组织答案。

##### 6. FAQ

**Q：1. 为什么模型说“根据数据”也可能答错？**

**A：** 因为被引用的数据可能属于错误时点或字段。证据既要存在，还要与问题要求的日期、代码和价格口径匹配。

**Q：2. 找不到那天，直接写最近收盘可以吗？**

**A：** 只有在清楚标明实际日期和替代语义时才可另行展示，不能把它写成请求日的收盘。

**Q：3. 只读工具是否可以把Key交给模型代传？**

**A：** 不应这样设计。密钥只供服务进程调用客户端，工具schema与返回资料都不包含它。

##### 7. 小结

防止历史价格幻觉，先约束工具路由，再约束模型措辞。缺日期、缺观测、缺权限都应成为明确结果，而不是触发一个貌似有用的最新价答案。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-19_1300_B_csdn -->
#### CSDN

来源：Sheet2 第209行｜美股公司盘后发公告，哪一根日线才能算事件后的第一根？

标题：美股事件怎样对齐日线：纽约时区、实际会话与完整事后窗口

摘要：用两套人工会话与日线演示盘后、周末和假日事件定位，防止公告前日线被算入事后结果。

正文：

**一句话回答：** 事件后的第一根“完整日线”由事件时点和实际交易会话共同决定，不能直接把北京时间新闻日期拼到美股日线。

##### 1. 先区分事件后有价格与整根都在事件后

某公司周五纽约收盘后发布消息，周五日线已经形成，不应算作公告后的波动。若消息发生在交易途中，当日日线又包含公告前的交易。为了研究完整事后一天，本文选择事件之后才开盘的第一场会话，而不是把日期相同的bar直接当结果。

这是一个研究定义，不代表所有事件研究都必须如此。研究盘中反应可以采用更细粒度数据，但普通日K不能重建盘后分钟价格，也不能区分公告与同日其他事件的因果贡献。真实事件、公告发布时间、会话和假日均需独立核实。

##### 2. 统一为纽约时区后再找会话

事件必须带时区，先转换为America/New_York。不要全年固定使用UTC-5，夏令时会改变偏移。会话表应含实际开盘与收盘时点，提前收盘日也要反映在表里。日线数据负责价格，日历负责何时开市，两类资料不能互相假扮。

| 输出项 | 定义 | 防止的错误 |
| --- | --- | --- |
| event_local | 纽约时间的事件时点 | 北京日期直接映射 |
| pre_closed_date | 事件前最近已结束会话 | 取到尚未形成的收盘 |
| first_full_after_date | 事件后才开始的第一会话 | 把部分事后日当完整事后日 |
| pre_bar/post_bar | 相应日期实际存在的日线 | 用前值补造缺价格 |
| status | 会话或价格是否齐备 | 日期算出来就假装有观测 |

##### 3. 两套人工日历检查周五、周末和假日

完整示例构造A、B两套会话与两份人工日线。B故意把1月8日设为休会，仅用于逻辑测试，不是任何真实交易所日历。三个虚构事件分别在周五盘后、周末和人工假日；第一完整事后会话都落到1月9日，不会误用节前日线。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")

def session(date):
    return {"date": date, "open": datetime.fromisoformat(date+"T09:30:00").replace(tzinfo=NY),
            "close": datetime.fromisoformat(date+"T16:00:00").replace(tzinfo=NY)}

def locate(event, sessions, daily):
    if event.tzinfo is None:
        raise ValueError("事件时间必须带时区")
    t = event.astimezone(NY)
    seq = sorted(sessions, key=lambda x: x["open"])
    if any(s["open"] >= s["close"] for s in seq):
        raise ValueError("会话区间无效")
    before = [s for s in seq if s["close"] <= t]
    after = [s for s in seq if s["open"] > t]
    pre = before[-1]["date"] if before else None
    post = after[0]["date"] if after else None
    return {"event_local": t.isoformat(), "pre_closed_date": pre,
            "first_full_after_date": post, "pre_bar": daily.get(pre), "post_bar": daily.get(post),
            "status": "ready" if pre in daily and post in daily else "price_or_session_missing"}

# 人工会话A与B：B故意把1月8日设为休会，绝非真实美股假日日历。
a = [session(d) for d in ["2024-01-05", "2024-01-08", "2024-01-09"]]
b = [session(d) for d in ["2024-01-05", "2024-01-09"]]
prices_a = {s["date"]: {"close": 100+i, "synthetic": True} for i,s in enumerate(a)}
prices_b = {s["date"]: {"close": 200+i, "synthetic": True} for i,s in enumerate(b)}
events = [datetime(2024,1,5,16,30,tzinfo=NY),
          datetime(2024,1,6,12,tzinfo=NY), datetime(2024,1,8,12,tzinfo=NY)]
for event in events:
    x = locate(event, b, prices_b)
    assert x["pre_closed_date"] == "2024-01-05"
    assert x["first_full_after_date"] == "2024-01-09"
assert locate(events[0], a, prices_a)["first_full_after_date"] == "2024-01-08"
assert locate(events[0], b, {})["status"] == "price_or_session_missing"
print(locate(events[0], b, prices_b))
```

代码对事件恰好等于开盘时刻采用保守的严格大于条件，不把同一瞬间的发布自动视为已经充分传播的信息。若研究采用其他边界，应记录精度和信息可得假设。提前收盘不能硬编码成16:00；这里的session构造器只服务人工样例，真实表应直接输入核实过的开收盘时点。

##### 4. 日线请求提供价格，不提供事件解释

QuantDash的klines.get可传AAPL.US、1d、不复权及毫秒窗口。读者需要对应市场权限，不能由方法签名推断当前覆盖。窗口围绕人工事件展开，随后按实际返回的trade_date匹配，不把请求参数当作已经拿齐所有会话的证明。

```python
from datetime import timedelta
from quantdash import QuantDash
# event、NY来自上一段；窗口是取价范围，不代替实际交易会话。
start = int((events[0]-timedelta(days=7)).timestamp()*1000)
end = int((events[0]+timedelta(days=7)).timestamp()*1000)
with QuantDash() as qd:
    frame = qd.klines.get("AAPL.US", period="1d", adjust="none", count=100,
                            start_time=start, end_time=end, to_dataframe=True)
if frame["trade_date"].duplicated().any():
    raise ValueError("日线重复交易日")
# 将实际frame按trade_date映射后传入locate；交易会话必须由独立核查资料提供。

```

Key通过QUANTDASH_API_KEY配置。对返回空、重交易日、非正或缺失价格应单独检查。即便会话表能算出某个日期，该日线没有返回也要保留缺项，不能拿最近一条收盘代替后续交易日。

##### 5. 对齐成功仍不是因果检验

完整事后日可能同时包含行业新闻、宏观变化或其他公司事件，价格变化不能全部归因于一条公告。若要估计异常收益，还需基准、观察窗口和事件样本定义，并控制事后选择偏差。本文只给出可追溯的前后两行对照，不产生买卖建议或事件收益承诺。

盘后行情和次日常规会话也不同。日K无法告诉你公告后第一笔成交价格，更不能模拟实际持仓、跳空与成交成本。选择“完整事后会话”是在明确资料分辨率下收窄问题，不是用日线替代缺失的盘后数据。

##### 6. FAQ

**Q：1. 北京时间周六看到新闻，要用美股周五日线吗？**

**A：** 先核实原始发布时间与时区。若确在纽约周五收盘后，周五日线属于事件之前，不能当事后结果；接下来哪天开市由实际会话表决定。

**Q：2. 只按周一到周五推算，能处理假日吗？**

**A：** 不足以处理假日、提前收盘或特殊休会。真实研究应使用经过核实的交易会话，而不是只排除周末。

**Q：3. 当日公告后的上涨能证明公告利好吗？**

**A：** 不能由时间先后直接推出因果。对齐只是样本定义，解释效果还需要独立的事件研究设计。

##### 7. 小结

先固定事件时点与边界，再用会话表定位前后日期，最后检查真实价格是否存在。让时间与资料职责分开，事件对照才不会悄悄混入公告前的信息。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-19_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第163行｜用 Python 写一个A股盘中行情监控器：从实时行情到异动提醒

标题：Python盘中行情监控：自选股、涨跌榜、量筛选与盘口检查

摘要：构建命令行快照监控，统一涨跌幅小数口径，保留刷新日志、提醒阈值和盘口数组检查。

正文：

**一句话回答：** 命令行行情监控器可以从快照、涨跌幅排行和规则提醒起步，但必须检查字段、观测时间及单位，不能把横截面量大写成时间序列放量。

##### 1. 监控与回测回答不同问题

历史回测关心一段时间内的规则表现，盘中监控关心本次拿到了什么资料、哪些记录满足观察条件。它不需要自动下单，也不应直接给出买卖建议。用API把自选股、市场集合与盘口组织成表格，可以减少人工翻页，但查询成功并不保证行情新鲜或全市场完整。

| 基础能力 | 脚本职责 | 需额外核对 |
| --- | --- | --- |
| 快照 | 读取最新价、昨收、量与时间戳 | 账户权限、延迟和市场状态 |
| 批量 | 自选或集合查询 | 缺代码、重复与成员范围 |
| 统一字段 | 排序、筛选、打印 | 单位与空值 |
| 刷新 | 按间隔尝试查询 | 限流、网络与运行期限 |
| 异常记录 | 保存失败类别 | 不泄露Key或请求头 |

QuantDash快照客户端可以转DataFrame，包含symbol、last_price、prev_close、volume与trade_time。下面仅展示调用，不声称已实测当前市场。密钥从QUANTDASH_API_KEY读取。



```python
from quantdash import QuantDash

qd = QuantDash()

df = qd.quotes.get(
    symbols=["600519.SH", "000001.SZ", "601318.SH"],
    to_dataframe=True,
)

print(df[["symbol", "last_price", "prev_close", "volume", "trade_time"]])
```





```python
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(len(all_cn))
```



集合CN_Stock需对应权限，返回多少条应保存实际数量，不能预先写成全市场总数。symbols与universes在同一调用中互斥，不把两种范围混填。正式长任务应在结束时关闭客户端。

##### 2. 自选股先做规范化与缺项检查

保留五个代码作为观察列表。涨跌幅统一按last_price/prev_close−1计算为小数，再由显示函数乘100。扩展字段ext.change_pct没有在这里确认单位，因此不与自行计算的小数值混用；否则可能把3%显示成300%。

规范化函数拒绝重复代码，过滤无效分母，同时保存缺失列表和观测年龄。年龄只是相对接收时刻的差值，不等于接口延迟承诺；交易暂停或非交易时间也会使观测较旧。



```python
import time
import logging
import numpy as np
import pandas as pd
from quantdash import QuantDash
qd = QuantDash()
WATCHLIST = ["600519.SH","000001.SZ","601318.SH","600000.SH","000858.SZ"]

def normalize(frame):
    required = ["symbol","last_price","prev_close","volume","timestamp","trade_time"]
    if frame.empty:
        return pd.DataFrame(columns=required+["change_pct","age_seconds"])
    if not set(required).issubset(frame.columns):
        raise ValueError("快照字段不足")
    out = frame.copy()
    if out["symbol"].duplicated().any():
        raise ValueError("重复快照代码")
    for field in ["last_price","prev_close","volume","timestamp"]:
        out[field] = pd.to_numeric(out[field],errors="coerce")
    numeric = out[["last_price","prev_close","volume","timestamp"]]
    valid = np.isfinite(numeric).all(axis=1)
    valid &= (out["last_price"]>0) & (out["prev_close"]>0) & (out["volume"]>=0)
    out = out.loc[valid].copy()
    out["change_pct"] = out["last_price"]/out["prev_close"]-1
    out["age_seconds"] = time.time()-out["timestamp"]/1000
    return out

def load_quotes(symbols):
    raw = qd.quotes.get(symbols=symbols,to_dataframe=True)
    out = normalize(raw)
    missing = sorted(set(symbols)-set(out["symbol"]))
    if missing:
        logging.warning("watchlist_missing symbols=%s", ",".join(missing))
    return out
quotes = load_quotes(WATCHLIST)
print(quotes[["symbol","last_price","change_pct","volume","trade_time"]])
```



这里不把被过滤记录当成健康数据：missing会包含没有返回和字段无效的标的，真实系统可进一步分开原始缺失与无效原因。市场集合没有固定请求名单时，也要保存输入条数、有效条数与过滤原因，防止排行悄悄缩水。

##### 3. 终端输出同时展示价格与观测时刻

一个清晰的命令行版本已经能核对基本行为，不必立刻搭建网页。百分号只在显示层转换，避免内部排序混用百分数与小数。volume在没有确认跨代码单位前，仅按接口字段展示，不擅自写成手、股或金额。



```python
def format_pct(x: float) -> str:
    if pd.isna(x):
        return "NA"
    return f"{x * 100:>6.2f}%"

def print_table(df: pd.DataFrame, title: str, limit: int = 20) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)

    cols = ["symbol", "last_price", "change_pct", "volume", "trade_time"]
    view = df[cols].head(limit)

    for _, row in view.iterrows():
        print(
            f"{row['symbol']:<10} "
            f"price={row['last_price']:>10.2f} "
            f"chg={format_pct(row['change_pct'])} "
            f"vol={int(row['volume']):>12} "
            f"time={row['trade_time']}"
        )
```





```python
quotes = load_quotes(WATCHLIST)
quotes = quotes.sort_values("change_pct", ascending=False)
print_table(quotes, "自选股涨跌幅")
```



trade_time是便于阅读的市场时间标签，timestamp才适合与接收时刻比较。若出现负年龄，应排查机器时钟或异常时间戳，不把未来时间当成更快数据。若要加陈旧阈值，应由任务定义，并结合实际交易会话判断，而不是在周末一律报警。

##### 4. 从自选列表扩到市场涨跌榜

全市场查询复用同一个规范化过程。涨跌排序用同口径change_pct，先检查空集合，再分别取前20。排行仅覆盖这次有效返回的记录，不保证包括全部上市证券或全部交易状态。



```python
def load_cn_market():
    return normalize(qd.quotes.get(universes="CN_Stock",to_dataframe=True))

market = load_cn_market()
if market.empty:
    raise ValueError("有效市场快照为空，不能生成排行")
top_gainers = market.sort_values("change_pct",ascending=False).head(20)
top_losers = market.sort_values("change_pct",ascending=True).head(20)
print_table(top_gainers,"本次有效A股快照涨幅前20")
print_table(top_losers,"本次有效A股快照跌幅前20")
print("valid_rows",len(market))
```



不能把扩展涨停价格字段是否存在当成所有证券都适用同一涨跌停规则。不同板块、上市状态与市场的制度需要独立资料。本例只做涨跌幅排序，不声称识别所有接近涨停或跌停的情况。

##### 5. 成交量筛选只能先称作横截面比较

保留成交量前20，以及涨幅超过3%且volume高于本次80%分位的组合条件。前提是比较范围的volume单位可比。大盘股常态量大并不意味着它突然放量；横截面高分位不等于相对自身历史同一时刻显著增加。




```python
volume_leaders = market.sort_values("volume", ascending=False).head(20)
print_table(volume_leaders, "A 股成交量前 20")
```





```python
active_up = market[
    (market["change_pct"] > 0.03) &
    (market["volume"] > market["volume"].quantile(0.8))
].sort_values(["change_pct", "volume"], ascending=False)

print_table(active_up, "涨幅超过 3% 且成交量位于前 20%")
```



若要研究真正的“开始放量”，需要保存同一标的、同一单位、可比时段的历史快照或分钟量，考虑累计量与区间量区别。单个快照的volume不能直接说明资金净流入，也不能证明后续价格方向。这里的筛选只是观察候选，不是交易信号。

##### 6. 有期限的刷新循环与脱敏错误日志

刷新间隔保留60秒，并增加max_rounds避免教学脚本无限运行。每轮用单调时钟计时，耗时超过间隔时不会再额外固定等待60秒。运行频率应服从账户权限与服务限制，本代码没有创建任何系统日程或后台常驻任务。

异常不直接打印整个服务器错误，因为其中可能带请求信息。日志记录错误类别与HTTP状态，真实敏感细节只应在经过脱敏的受控位置保存。



```python
logging.basicConfig(filename="market_monitor.log",level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")

def run_monitor(interval_seconds=60,max_rounds=10):
    if interval_seconds<=0 or max_rounds<=0:
        raise ValueError("间隔与轮数必须为正")
    for round_no in range(max_rounds):
        started = time.monotonic()
        try:
            market = load_cn_market()
            if market.empty:
                logging.warning("empty_market round=%s",round_no)
            else:
                print_table(market.nlargest(10,"change_pct"),"涨幅前10")
                print_table(market.nsmallest(10,"change_pct"),"跌幅前10")
                print_table(market.nlargest(10,"volume"),"成交量字段前10")
                logging.info("valid_rows=%s oldest_age_seconds=%s",len(market),market["age_seconds"].max())
        except Exception as exc:
            logging.error("monitor_failed type=%s status=%s",type(exc).__name__,
                          getattr(exc,"status_code",None))
            if getattr(exc,"status_code",None) in (401,403):
                break
        if round_no+1<max_rounds:
            time.sleep(max(0,interval_seconds-(time.monotonic()-started)))

# 用户决定实际运行时才调用；不是系统定时任务配置。
# try: run_monitor(interval_seconds=60,max_rounds=10)
# finally: qd.close()
```



网络失败应保留该轮失败，不把上一轮数据无标识地继续显示为本次成功。401/403直接停止此客户端循环，避免反复尝试；对限流与临时错误的退避、恢复次数和运行时间应另设策略。普通日志不写Key，也不把异常堆栈直接发到聊天里。

##### 7. 自选股提醒保留规则含义

阈值仍为上涨超过3%、下跌超过3%、volume超过自选股中位数3倍。第三条明确是横截面相对量大，并非该股历史放量。自选股很少或中位量为零时不触发这一项。




```python
def build_alerts(df):
    alerts = []
    median = df["volume"].median()
    for _,row in df.iterrows():
        symbol,pct,volume = row["symbol"],row["change_pct"],row["volume"]
        if pct>0.03:
            alerts.append(f"{symbol} 涨幅超过3%：{pct:.2%}")
        if pct< -0.03:
            alerts.append(f"{symbol} 跌幅超过3%：{pct:.2%}")
        if pd.notna(median) and median>0 and volume>median*3:
            alerts.append(f"{symbol} 成交量字段超过自选中位数3倍：{volume:g}")
    return alerts

quotes = load_quotes(WATCHLIST)
for message in build_alerts(quotes):
    print("ALERT:",message)
```



持续运行时应增加去重、冷却和恢复通知，避免每分钟重复打印同一事件。未来可以对接通知渠道，但这属于额外功能，需要单独授权与账号配置；本文仅打印，不发送邮件、短信或即时消息。阈值只是研究筛选条件，不能解释为买入、卖出或收益保证。

##### 8. 五档盘口按字典和实际长度读取

depth.get返回字典，买卖价格与数量为数组，不能假设对象属性，也不能不检查就索引五行。下面验证配对长度、有限值、价格与量的方向，再按实际档数打印。显示五档不代表订单一定能按显示量成交。




```python
depth = qd.depth.get("600519.SH")
if depth.get("symbol")!="600519.SH":
    raise ValueError("盘口代码不一致")
bp,bv,ap,av = (depth[k] for k in ("bid_prices","bid_volumes","ask_prices","ask_volumes"))
if not (len(bp)==len(bv) and len(ap)==len(av)):
    raise ValueError("价格量数组不配对")
if not bp or not ap:
    raise ValueError("盘口一侧缺失")
for prices,volumes in [(bp,bv),(ap,av)]:
    if any(not np.isfinite(float(x)) or float(x)<=0 for x in prices):
        raise ValueError("档位价格无效")
    if any(not np.isfinite(float(x)) or float(x)<0 for x in volumes):
        raise ValueError("档位数量无效")
if any(bp[i]<bp[i+1] for i in range(len(bp)-1)) or any(ap[i]>ap[i+1] for i in range(len(ap)-1)):
    raise ValueError("档位排序异常")
if bp[0]>ap[0]:
    raise ValueError("交叉盘口，需进一步核对")
print("timestamp",depth["timestamp"],"spread",ap[0]-bp[0])
for i in range(min(5,len(bp),len(ap))):
    print(f"买{i+1}: {bp[i]} x {bv[i]} | 卖{i+1}: {ap[i]} x {av[i]}")
qd.close()
```



盘口可用来观察价差、显示量与流动性变化，但静态显示量不是可执行容量，也不能由某档较大推断真实资金意图。五档权限、时间戳和各市场数量单位都需核实。出现缺侧、交叉或零价时，应标记异常而不是计算一个看起来正常的价差。

##### 9. 后续扩展从保存快照开始

| 方向 | 可以保留的研究对象 | 新增边界 |
| --- | --- | --- |
| 快照归档 | 请求时刻、观测时刻与原字段 | 去重、存储规模和数据权限 |
| Web展示 | 价格、状态和排行 | 不隐藏失败或陈旧标签 |
| 个股规则 | 分代码阈值与冷却 | 规则版本可追溯 |
| 多市场 | A股、港股、美股分别观察 | 币种、时区和数量单位 |
| 盘口监控 | 价差与委买卖显示量 | 不当作真实成交能力 |
| AI摘要 | 引用已保存事实与状态 | 不虚构归因或建议 |

保存快照后，可以设计事件后30分钟、1天、5天的研究，但必须按真实可得时点构造样本，核对是否有足够历史资料，考虑交易日与成本。今天看到的异动不能借用未来资料来证明当时已有机会；当前截面也不能还原历史成分股。

##### 10. 小结

监控器的起点是可解释的表格与规则，可靠性来自字段、单位、观测时刻和失败处理。先把命令行的成功与缺项分清，再考虑界面、通知和研究分析；本文没有提供实时性、运行稳定率或交易效果的实测承诺。

##### 11. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=volume&utm_source=tencent)

---

<!-- article:2026-12-19_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第209行｜美股公司盘后发公告，哪一根日线才能算事件后的第一根？

标题：美股盘后公告之后，究竟该看哪一天的日线？

摘要：先定义完整事后会话，再用人工日历对照时区、假日和价格缺项，避免把日期连接误当公告效果。

正文：

**一句话回答：** 不是“新闻写着哪天，就取哪天日线”；应先问事件何时可知，以及那根日线里是否已经包含了事件前的交易。

##### 1. 同一个日期标签可能包含两种信息状态

一条公告在纽约下午发布，整根当日日线的大部分交易可能发生在消息之前。若在收盘后发布，当日收盘更已完全形成。直接按日期连接，会把已发生的变化错误包装成事件反应。北京时间跨日后，这种错误更不容易被肉眼看出来。

本文把研究目标限定为“第一完整事后会话”：该会话必须在事件时点之后才开盘。另保留事件前最近的已收盘会话作参照。这不代表已经测出公告效果，只是让样本前后关系有明确含义。

##### 2. 哪些资料不能让股票接口代劳

公告原始时间、时区、假日和实际开收盘都应有各自依据。QuantDash日线提供价格观测，不会因为传入AAPL.US就自动知道你正在研究哪条公告，也不是本例交易日历来源。把所有时刻转换为America/New_York能处理时区偏移，但不能替代缺少的假日资料。

| 判断 | 所需依据 |
| --- | --- |
| 事件是否在收盘后 | 公告带时区时刻与当日真实收盘 |
| 下一次何时开市 | 实际会话表，含特殊和提前收盘 |
| 哪根完整在事件后 | 开盘晚于事件的第一会话 |
| 是否拿到了价格 | 对应日期日线确有返回 |
| 能否谈因果 | 另有基准与事件研究设计 |

##### 3. 不用真实公告，也能验证边界处理

下面故意使用人工日历和人工价格。两套会话只在是否把1月8日设为休会这一点不同，便于观察定位变化。周五盘后、周末和人工假日事件都不会跳回去拿节前日线当成事后结果。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
NY = ZoneInfo("America/New_York")

def session(date):
    return {"date": date, "open": datetime.fromisoformat(date+"T09:30:00").replace(tzinfo=NY),
            "close": datetime.fromisoformat(date+"T16:00:00").replace(tzinfo=NY)}

def locate(event, sessions, daily):
    if event.tzinfo is None:
        raise ValueError("事件时间必须带时区")
    t = event.astimezone(NY)
    seq = sorted(sessions, key=lambda x: x["open"])
    if any(s["open"] >= s["close"] for s in seq):
        raise ValueError("会话区间无效")
    before = [s for s in seq if s["close"] <= t]
    after = [s for s in seq if s["open"] > t]
    pre = before[-1]["date"] if before else None
    post = after[0]["date"] if after else None
    return {"event_local": t.isoformat(), "pre_closed_date": pre,
            "first_full_after_date": post, "pre_bar": daily.get(pre), "post_bar": daily.get(post),
            "status": "ready" if pre in daily and post in daily else "price_or_session_missing"}

# 人工会话A与B：B故意把1月8日设为休会，绝非真实美股假日日历。
a = [session(d) for d in ["2024-01-05", "2024-01-08", "2024-01-09"]]
b = [session(d) for d in ["2024-01-05", "2024-01-09"]]
prices_a = {s["date"]: {"close": 100+i, "synthetic": True} for i,s in enumerate(a)}
prices_b = {s["date"]: {"close": 200+i, "synthetic": True} for i,s in enumerate(b)}
events = [datetime(2024,1,5,16,30,tzinfo=NY),
          datetime(2024,1,6,12,tzinfo=NY), datetime(2024,1,8,12,tzinfo=NY)]
for event in events:
    x = locate(event, b, prices_b)
    assert x["pre_closed_date"] == "2024-01-05"
    assert x["first_full_after_date"] == "2024-01-09"
assert locate(events[0], a, prices_a)["first_full_after_date"] == "2024-01-08"
assert locate(events[0], b, {})["status"] == "price_or_session_missing"
print(locate(events[0], b, prices_b))
```

这不是对真实美股假日的声明。session函数把人工会话写成09:30到16:00，只为让测试输入完整；实际资料可能有提前收盘，应输入原本的开收盘时点。事件与开盘同刻时，示例选择更保守的下一场会话，以免把信息传播和撮合时点当成没有延迟。

##### 4. 真实日线怎么放进这张对照表

有相应市场权限时，用明确窗口取日线，再把trade_date与已核实会话匹配。默认不复权有助于保留观测价格含义，但跨公司行为时仍需独立说明；改用调整价格也必须登记口径，不能混用。

```python
from datetime import timedelta
from quantdash import QuantDash
# event、NY来自上一段；窗口是取价范围，不代替实际交易会话。
start = int((events[0]-timedelta(days=7)).timestamp()*1000)
end = int((events[0]+timedelta(days=7)).timestamp()*1000)
with QuantDash() as qd:
    frame = qd.klines.get("AAPL.US", period="1d", adjust="none", count=100,
                            start_time=start, end_time=end, to_dataframe=True)
if frame["trade_date"].duplicated().any():
    raise ValueError("日线重复交易日")
# 将实际frame按trade_date映射后传入locate；交易会话必须由独立核查资料提供。

```

当返回缺日线时，状态应保持price_or_session_missing。一个确定的日期不等于一条已获得的价格；把前一个收盘填进去会隐藏资料缺口。固定count也不证明窗口完整，实际首尾、重复和字段质量都需核对。

##### 5. “之后发生”与“因为它发生”相距很远

即使正确找到了第一完整事后日，市场当天仍可能受多项信息影响。要讨论公告效果，需要其他比较对象和研究窗口，还要防止只挑选事后走势显著的样本。本文不输出任何公司真实收益，也不从事件对照给出交易建议。

如果问题真正关心盘后第一笔成交或公告后五分钟反应，日线就不具备所需分辨率。不能通过给列起更精细的名字来创造盘后分钟数据。明确资料边界，比生成看似精确的“事件后第一根”更重要。

##### 6. FAQ

**Q：1. 为什么不把盘中公告的当日日线算作完整事后日？**

**A：** 因为当日bar包含公告前交易。可以研究部分事后区间，但那需要相应细粒度数据和另一套明确的窗口定义。

**Q：2. 使用纽约时区就自动知道美股假日了吗？**

**A：** 不会。时区负责转换时间偏移，交易日历负责市场是否开市及会话长度，两者职责不同。

**Q：3. 找不到后续价格时，能用最新价补上吗？**

**A：** 不应补成同一观测。最新价有不同日期与可得时点，缺项必须明确保留，不能冒充所需日线。

##### 7. 小结

先决定要观察哪段信息状态，再找符合它的会话与价格。可靠事件对齐输出的是可核查的日期、时点和缺项，不是未经研究设计的因果结论。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-19_1500_B_csdn -->
#### CSDN

来源：Sheet2 第213行｜同样是‘查腾讯’，怎么让 AI 先确认股票代码而不是猜？

标题：行情Agent先核股票身份：候选、元数据和用户确认的三段流程

摘要：使用本地白名单和元数据列表校验代码身份，歧义、无后缀及空响应都不会直接触发价格回答。

正文：

**一句话回答：** 自然语言简称只能生成待确认候选；自建行情工具应先校验代码、名称和交易所，得到明确选择后才读取价格。

##### 1. 先确认在问谁，再确认价格是多少

用户只说“查一下腾讯”，系统可能遇到不同市场、相关企业或不完整代码。模型若根据熟悉程度选一个股票，再返回价格，读者不容易发现身份已经被悄悄替换。错误代码的真实行情也会产生错误答案。

本文采用本地允许列表和用户明确选择来产生候选，然后调用QuantDash的instruments.batch核对symbol、name、exchange。这个接口按代码读取元数据，不支持据此声称它提供中文模糊搜索或自动企业关系识别。

##### 2. 将候选、验证与选择分成三个状态

本地别名表是应用自己的资料，不能当作官方股票身份库。示例故意在“腾讯”标签下放入不同标的与无后缀代码，检验系统会不会把它们直接等同。候选被接口识别，也不等于用户选择了它；即使只剩一个有效代码，仍需确认需求。

| 状态 | 含义 | 能否读取快照 |
| --- | --- | --- |
| unresolved | 无允许候选或无完整元数据 | 不能 |
| needs_confirmation | 存在经过字段核验的候选 | 等明确选择 |
| confirmed | 用户选择在已核实列表中 | 可以针对该代码读取 |
| quote_missing_or_mismatch | 快照为空或身份不一致 | 不生成价格答案 |

无后缀代码不会自动补市场。规则可以根据业务扩展，但必须展示依据，不能用“通常是这只”替代明确选择。元数据响应缺名称或交易所时也不应猜填。

##### 3. 完整离线示例：歧义不会触发行情调用

下列数据是人工字段样例，名称和交易所都使用占位文本，不代表实际公司资料。mock记录快照调用次数：未选择时不查价；无后缀代码不被接受；明确选择00700.HK后才查；空元数据不会被视为真股票。

```python
ALLOWED = {"00700.HK", "TME.US"}
# 人工别名表故意混入不同标的与无效代码，表示待确认候选，不是企业身份映射。
ALIASES = {"腾讯": ["00700.HK", "TME.US", "00700"]}

def resolve(query, selected, instruments, quote):
    proposed = ALIASES.get(query, [query])
    candidates = list(dict.fromkeys(s for s in proposed if s in ALLOWED))
    if not candidates:
        return {"status":"unresolved", "candidates":[], "quote":None}
    records = instruments(candidates)  # SDK instruments.batch返回列表。
    seen = set()
    verified = []
    for item in records:
        symbol = item.get("symbol")
        if symbol not in candidates or symbol in seen:
            raise ValueError("元数据出现越界或重复代码")
        seen.add(symbol)
        if not item.get("name") or not item.get("exchange"):
            continue
        verified.append({k:item[k] for k in ("symbol","name","exchange")})
    index = {x["symbol"]:x for x in verified}
    if selected not in index:
        return {"status":"needs_confirmation" if verified else "unresolved",
                "candidates":verified, "quote":None}
    prices = quote([selected])
    if len(prices) != 1 or prices[0].get("symbol") != selected:
        return {"status":"quote_missing_or_mismatch", "candidates":verified, "quote":None}
    return {"status":"confirmed", "instrument":index[selected], "quote":prices[0]}

calls = []
def mock_instruments(symbols):
    # 全为离线字段样例，名称仅作占位，不是实际公司资料。
    return [{"symbol":s,"name":"synthetic "+s,"exchange":"synthetic_exchange"}
            for s in symbols]
def mock_quote(symbols):
    calls.append(symbols)
    return [{"symbol":symbols[0],"last_price":100,"timestamp":0}]
a = resolve("腾讯",None,mock_instruments,mock_quote)
assert a["status"] == "needs_confirmation" and not calls
assert resolve("00700",None,mock_instruments,mock_quote)["status"] == "unresolved"
b = resolve("腾讯","00700.HK",mock_instruments,mock_quote)
assert b["status"] == "confirmed" and calls == [["00700.HK"]]
c = resolve("腾讯","00700.HK",lambda s:[],mock_quote)
assert c["status"] == "unresolved" and c["quote"] is None
print(a,b,c,sep="\n")
```

resolve没有根据中文文本拼接服务端搜索请求。它只把本地候选里的允许代码发给元数据客户端，再把真实响应放回候选表。若服务端意外返回越界或重复代码，函数拒绝继续，避免字典覆盖隐藏身份异常。

##### 4. SDK接入只替换取数函数

instruments.batch返回元数据列表，quotes.get的原始结果也是列表。不能把前者误当按symbol索引的字典；收到快照后还要核对返回代码确实是被选择的代码。示例通过环境变量QUANTDASH_API_KEY读取密钥，不在候选、工具参数或日志里传递它。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    answer = resolve("腾讯", "00700.HK", qd.instruments.batch,
                     lambda symbols: qd.quotes.get(symbols=symbols))
    print(answer)
# selected必须来自用户明确选择或已经保存的已确认身份，不能让模型擅自写入。
```

实际调用仍取决于市场权限、接口响应与字段完整性。上述示例没有验证真实账户覆盖，也没有将元数据读取称为中文搜索。若真实名称或交易所与用户预期不符，应回到确认阶段，而不是只要HTTP成功就继续回答。

##### 5. 身份核验不能替代行情质量检查

确认代码只是第一道检查。价格还需核对last_price、timestamp、缺值与市场状态，不能因为身份对就保证快照实时或可成交。本文的人工timestamp为0，是离线样例标志，不可作为任何真实新鲜度证据。

应用应保存本地别名表版本、用户选择记录、元数据获取时点和最终代码。别名表变更或用户切换市场后，应失效旧确认。不要让一次“腾讯”选择永久覆盖此后所有上下文中的类似简称。

错误处理也要保持语义：权限失败是无法查证，不是公司不存在；空返回是本次无匹配资料，不是自动允许模型发明名称。自然语言层只能解释已经核实的候选，不应凭企业常识补齐缺失字段。

##### 6. FAQ

**Q：1. instruments能直接搜索中文简称吗？**

**A：** 本文核实的是按代码获取元数据。中文候选来自自建本地表或用户选择，不能把它描述为官方模糊搜索能力。

**Q：2. 只剩一个有效候选，为什么仍要求确认？**

**A：** 接口识别一个代码只说明资料存在，不证明它就是用户想问的企业或市场。确认需要独立的用户意图依据。

**Q：3. 空响应能当作无价格股票吗？**

**A：** 不能先承认身份再标无价。元数据没有完成验证时应保持unresolved，不生成名称、交易所或价格结论。

##### 7. 小结

简称生成候选，代码接口验证资料，用户确认绑定意图，快照再验证身份。把这几个动作分开，AI才不会用一份真实行情回答另一家公司的问题。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-19_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第167行｜被 akshare 限流逼疯之后，我找到了一个能跑全市场的数据方案

标题：全市场数据任务中断怎么排查：批量查询、单位与持久状态

摘要：将限流叙述改为可核查的工程问题，保留集合、批量、统计、筛选、历史日线和五档迁移路径。

正文：

**一句话回答：** 全市场任务中断时，先区分权限、限流、网络与空数据，再考虑批量接口和持久状态；换一个客户端不意味着可以删除所有异常处理。

##### 1. 把个人经历式结论变成可复核问题

全市场数据常有两类任务：盘后按代码获取日K算指标，盘中按固定间隔读取市场快照。前者怕半途缺标的，后者怕失败后仍展示旧结果。两类任务都需要完整性检查，不能只看一次成功打印。

不能因为某次脚本失败，就把akshare、efinance或其他工具一概判为不可用；也不能根据一次API响应，承诺“几个月不断”“两秒拿全市场”。本文没有进行同条件性能测试，不给出维护周期、免费次数或价格排名。

以逐代码请求为例，5000次若每次仅等待0.3秒，等待项本身就是1500秒、约25分钟，还没有计网络耗时。这个算术说明循环规模会放大等待，不证明任何具体工具必然在800到1500只时中断。




```python
import time
import akshare as ak
# 旧式逐代码结构示意，实际接口版本、许可与可用性需另行确认。
codes = ak.stock_zh_a_spot_em()["代码"].tolist()
for code in codes:
    frame = ak.stock_zh_a_hist(symbol=code,period="daily")
    # 真实任务应保存逐代码状态、窗口和异常，不能只覆盖一个frame。
    time.sleep(0.3)
```



盘中轮询也应有明确运行期限，而不是无限while循环后宣称长期稳定。即便多轮成功，仍需检查记录时戳、数量与字段；空表和未抛异常是两回事。




```python
import time
import akshare as ak
for round_no in range(3):
    frame = ak.stock_zh_a_spot_em()
    print("round",round_no,"rows",len(frame),"empty",frame.empty)
    if round_no<2:
        time.sleep(60)
```



这些代码只说明调用形态，没有在本文执行，也不能当作第三方当前服务限制的证明。增加sleep、重试或更换客户端前，要先保存具体错误、HTTP状态、失败位置与已完成代码，避免盲目重复请求。

##### 2. 常见处理方式各自解决什么

| 方式 | 可能缓解的情况 | 不能据此承诺 |
| --- | --- | --- |
| 延长间隔 | 请求过密 | 一定解决权限或上游故障 |
| 有限退避 | 临时网络或限流 | 可无限重试或绕过限制 |
| 断点与分批 | 失败后继续未完成清单 | 当前行情仍保持同时 |
| 更换数据接口 | 另一个已验收来源满足需求 | 所有字段与历史口径等价 |
| 明确权限 | 避免反复请求被拒绝接口 | 永远不需要错误处理 |

代理、随机User-Agent或不断换Key并非本文方案。拒绝或限流应按服务规则处理；换源也要保留来源、日期、复权与单位，不把替代值无标志地拼进同一序列。

##### 3. 市场集合查询与批量K线分别验收

QuantDash客户端可按universes请求市场快照，也有K线批量方法。集合请求是一次客户端调用，但不保证返回固定数量或无缺项；批量SDK会分块并发，某些分块失败可能导致返回缺代码，因此必须与请求清单对照。




```python
from quantdash import QuantDash
qd = QuantDash()
frame = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
if frame.empty or frame["symbol"].duplicated().any():
    raise ValueError("市场快照为空或代码重复")
print("本次返回数量",len(frame))
print("观测时戳范围",frame["timestamp"].min(),frame["timestamp"].max())

symbols = ["600519.SH","000001.SZ","601318.SH","000858.SZ","600036.SH"]
dfs = qd.klines.batch(symbols,period="1d",count=200,adjust="forward",
                      to_dataframe=True,show_progress=True)
for symbol in symbols:
    one = dfs.get(symbol)
    print(symbol,"missing" if one is None or one.empty else "returned",
          0 if one is None else len(one))
```



Key由QUANTDASH_API_KEY读取。实际覆盖、权限、时延与服务限制需账户验证，不能把方法签名当作生产验收。缓存、日志、缺项和错误处理仍然需要，只是可以被统一封装而非在每段策略中重复实现。

##### 4. 涨跌与金额统计要先确认单位

涨跌幅统一按last_price/prev_close−1计算，不假定ext.change_pct总是小数。9.9%只能称为接近10%的阈值统计，不能统一当作涨停：板块、上市阶段和证券类型可能有不同规则。

成交金额只有在确认amount为人民币元、范围不重复且字段有效时，才能除1e12展示万亿元。下面设置显式确认开关，默认不做金额总和，以免把未知单位包装成市场规模。




```python
import numpy as np
import pandas as pd
last = pd.to_numeric(frame["last_price"],errors="coerce")
prev = pd.to_numeric(frame["prev_close"],errors="coerce")
valid = np.isfinite(last)&np.isfinite(prev)&(last>0)&(prev>0)
clean = frame.loc[valid].copy()
clean["change_fraction"] = last.loc[valid]/prev.loc[valid]-1
pct = clean["change_fraction"]
print({"valid_rows":len(clean),"up":int((pct>0).sum()),"down":int((pct<0).sum()),
       "above_9_9_percent":int((pct>=0.099).sum())})
amount_unit_confirmed_cny = False
if amount_unit_confirmed_cny:
    amount = pd.to_numeric(clean["amount"],errors="coerce")
    if not np.isfinite(amount).all() or (amount<0).any():
        raise ValueError("成交金额缺项或无效")
    print("有效样本成交金额万亿元",float(amount.sum()/1e12))
else:
    print("amount单位未确认，不输出总金额")
```



历史统计样例曾列出5517条、上涨1823、下跌3412、阈值47、金额1.28万亿元等数字；它们没有在本文复现，也不能作为今天的数量、涨停或服务性能证据。研究报告应由本次原始输入重新计算，并注明时间、范围、单位和过滤规则。

##### 5. 金额大且上涨不等于自身历史放量

保留amount大于5e8且涨幅超过3%的筛选条件，但只有确认amount单位后才启用。它描述当次横截面的高金额上涨样本，不证明某股相对自身历史放量，也不是买入建议。




```python
if amount_unit_confirmed_cny:
    clean["amount_checked"] = pd.to_numeric(clean["amount"],errors="coerce")
    if not np.isfinite(clean["amount_checked"]).all() or (clean["amount_checked"]<0).any():
        raise ValueError("金额字段无效")
    strong = clean[(clean["amount_checked"]>5e8)&(clean["change_fraction"]>0.03)]
    print("本次高金额上涨样本",len(strong))
    for _,row in strong.head(5).iterrows():
        name = row.get("ext.name","")
        print(row["symbol"],name,f"{row['change_fraction']:+.2%}",row["amount_checked"])
else:
    print("未核金额单位，跳过金额阈值筛选")
```



想研究“突然放量”需同一标的可比时段历史量，不能由一次市场快照推出。扩展name缺失时可留空，但不能凭模型猜公司名。筛选后的数量还要保留缺项与过滤统计，避免误以为范围没有变化。

##### 6. 日线与五档分别保存实际观测

五根日线示例保持600519.SH，明确前复权并检查日期。历史数据表仅作为旧样例格式，不表示当前价格或本次运行结果：

| 日期 | 开 | 高 | 低 | 收 | volume字段 |
| --- | --- | --- | --- | --- | --- |
| 2026-06-02 | 1306.00 | 1326.36 | 1301.00 | 1307.22 | 36362 |
| 2026-06-03 | 1304.00 | 1304.00 | 1276.00 | 1281.91 | 52477 |
| 2026-06-04 | 1278.99 | 1288.99 | 1266.69 | 1268.00 | 33506 |
| 2026-06-05 | 1278.00 | 1283.00 | 1267.74 | 1272.86 | 31304 |
| 2026-06-08 | 1272.00 | 1278.00 | 1260.00 | 1262.98 | 30828 |

这些数字的复权版本与数量单位未在此独立核验，不用于回测或当前估值。真实任务应保存接口返回、请求窗口和来源版本，而不是把示例输出复制成实际收据。




```python
daily = qd.klines.get("600519.SH",period="1d",count=5,adjust="forward",to_dataframe=True)
if daily.empty or daily["trade_date"].duplicated().any():
    raise ValueError("日线为空或重复")
print(daily.sort_values("timestamp")[["trade_date","open","high","low","close","volume"]])

depth = qd.depth.get("600519.SH")
bp,bv,ap,av = (depth[k] for k in ("bid_prices","bid_volumes","ask_prices","ask_volumes"))
if len(bp)!=len(bv) or len(ap)!=len(av):
    raise ValueError("盘口数组不配对")
# 数组索引0对应第一档，不能把ask[0]标成卖5。
for i in range(min(5,len(bp),len(ap))):
    print(f"卖{i+1}: {ap[i]} x {av[i]} | 买{i+1}: {bp[i]} x {bv[i]}")
print("depth_timestamp",depth["timestamp"])
qd.close()
```



盘口输出修正了按索引倒标卖档的问题。真实计算还需核对价格排序、缺侧、零价与时间戳；五档显示量不能当作一定可执行的容量。轮询示例不证明产品没有其他推送能力，也不承诺满足高频交易延迟。

##### 7. 迁移应保留数据合同，而不是只换几行

依赖安装可以使用pip install quantdash，但不在教程生成时执行。已有pandas流程能否复用，要逐项核对代码后缀、中文到英文列名、日期时区、复权、成交量金额单位、返回对象和错误分类。600519到600519.SH及收盘到close只是其中两项。

| 迁移检查 | 通过标准 |
| --- | --- |
| 身份与字段 | 代码、名称、市场与价格含义一致 |
| 时间与窗口 | 请求截止、实际日期与获取时点可查 |
| 复权与单位 | 明确口径，不靠列名猜 |
| 批量完整性 | 每个请求代码有成功、失败或未知状态 |
| 错误恢复 | 401/403停止，临时错误有限退避 |
| 结果保存 | 原始快照、哈希与日志可复核 |

##### 8. 小结

全市场任务要解决的是范围、时点和失败可见性。批量客户端可以减少重复调用代码，但不该让完整性检查与异常处理消失。只有留下真实输入和逐项状态，才能判断换源是否解决了自己的问题。

##### 9. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-19_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第213行｜同样是‘查腾讯’，怎么让 AI 先确认股票代码而不是猜？

标题：只说“查腾讯”，AI为什么不该直接选一个股票代码？

摘要：区分候选生成、代码资料与用户意图，展示歧义和空响应如何阻止自建工具擅自读取价格。

正文：

**一句话回答：** AI不该替你决定一句“查腾讯”究竟指哪个代码；确认市场与标的，应发生在任何价格调用之前。

##### 1. 身份猜错，比数字算错更隐蔽

一个系统可以准确读取某只股票的最新价，却仍然答错你的问题，因为它选错了公司、市场或证券。用户看到熟悉简称与看似精确的价格，很难意识到中间缺少了身份确认。

解决方式不是让模型更自信地猜，而是把简称处理降为候选生成。候选来自应用自己的允许列表或用户明确输入，随后用QuantDash代码元数据核实名称和交易所。读取元数据与理解中文企业关系是两种不同能力。

##### 2. 有资料，不代表就是你想问的那个

instruments按代码查资料，不能从方法名推断中文模糊搜索。即使某候选确实返回完整资料，也只能说明它被接口识别；用户问的是否就是这只，还需要明确选择。本文故意用一张混有不同标的的人工别名表，说明别名关系不能被当成官方事实。

| 你看到的情况 | 工具应该如何回答 |
| --- | --- |
| 简称对应多个待选代码 | 展示已核实候选并追问 |
| 代码没有市场后缀 | 请求补充，不自行补市场 |
| 元数据空响应 | 保持身份未解析 |
| 已明确选择且字段完整 | 才对该代码读快照 |
| 价格返回另一代码 | 报身份不一致，不展示为目标价 |

元数据里的名称、exchange和symbol应一起展示。只给一个代码或一个中文名字，都会削弱用户发现选错市场的机会。

##### 3. 一个不会擅自选股的人工例子

下面所有名称与交易所都是占位值。标签“腾讯”故意包含两个不同代码以及一个无后缀项，并不表示这些标的是同一企业。测试关注的是：没有选择时快照调用为零，空元数据也不会被拼成真实股票。

```python
ALLOWED = {"00700.HK", "TME.US"}
# 人工别名表故意混入不同标的与无效代码，表示待确认候选，不是企业身份映射。
ALIASES = {"腾讯": ["00700.HK", "TME.US", "00700"]}

def resolve(query, selected, instruments, quote):
    proposed = ALIASES.get(query, [query])
    candidates = list(dict.fromkeys(s for s in proposed if s in ALLOWED))
    if not candidates:
        return {"status":"unresolved", "candidates":[], "quote":None}
    records = instruments(candidates)  # SDK instruments.batch返回列表。
    seen = set()
    verified = []
    for item in records:
        symbol = item.get("symbol")
        if symbol not in candidates or symbol in seen:
            raise ValueError("元数据出现越界或重复代码")
        seen.add(symbol)
        if not item.get("name") or not item.get("exchange"):
            continue
        verified.append({k:item[k] for k in ("symbol","name","exchange")})
    index = {x["symbol"]:x for x in verified}
    if selected not in index:
        return {"status":"needs_confirmation" if verified else "unresolved",
                "candidates":verified, "quote":None}
    prices = quote([selected])
    if len(prices) != 1 or prices[0].get("symbol") != selected:
        return {"status":"quote_missing_or_mismatch", "candidates":verified, "quote":None}
    return {"status":"confirmed", "instrument":index[selected], "quote":prices[0]}

calls = []
def mock_instruments(symbols):
    # 全为离线字段样例，名称仅作占位，不是实际公司资料。
    return [{"symbol":s,"name":"synthetic "+s,"exchange":"synthetic_exchange"}
            for s in symbols]
def mock_quote(symbols):
    calls.append(symbols)
    return [{"symbol":symbols[0],"last_price":100,"timestamp":0}]
a = resolve("腾讯",None,mock_instruments,mock_quote)
assert a["status"] == "needs_confirmation" and not calls
assert resolve("00700",None,mock_instruments,mock_quote)["status"] == "unresolved"
b = resolve("腾讯","00700.HK",mock_instruments,mock_quote)
assert b["status"] == "confirmed" and calls == [["00700.HK"]]
c = resolve("腾讯","00700.HK",lambda s:[],mock_quote)
assert c["status"] == "unresolved" and c["quote"] is None
print(a,b,c,sep="\n")
```

无后缀项被允许列表排除，剩下的候选也不会自动胜出。selected必须来自明确用户动作或已保存的身份确认，不能由语言模型为了完成任务随手填写。否则“多了一层确认参数”仍只是表面约束。

##### 4. 真实客户端仍要复核返回对象

QuantDash的instruments.batch给出列表，每项包含symbol、name、exchange等字段；quotes.get原始结果也按列表处理。函数检查越界、重复、空响应和快照身份，不依赖响应顺序来猜对应关系。

```python
from quantdash import QuantDash
with QuantDash() as qd:
    answer = resolve("腾讯", "00700.HK", qd.instruments.batch,
                     lambda symbols: qd.quotes.get(symbols=symbols))
    print(answer)
# selected必须来自用户明确选择或已经保存的已确认身份，不能让模型擅自写入。
```

真实权限、覆盖与新鲜度仍需另外验证。身份正确不意味着价格最新，更不意味着能按该价格成交。人工示例中的timestamp为0，不可拿来论证实时性；实际应用应检查时间戳、缺值与市场状态。

##### 5. 确认应当可追溯，也应当能失效

用户曾确认过某个市场，不表示以后一切简称都可以沿用。别名表更新、场景切换或用户选择变化时，应重新确认。可记录表版本、候选获取时点、选择依据与最终symbol，但密钥始终留在服务进程环境里。

权限失败与代码不存在也不能混成一种答案。前者表示本次没法核实，后者需要可靠身份依据。模型不应为了让页面完整，把缺失名称或交易所用常识补出来。

这种设计并未提供官方中文搜索，也没有宣称模型理解全部证券身份。它只是让每一次自然语言查询都经过可见、有限的证据路径，降低“数字真实而对象错误”的风险。

##### 6. FAQ

**Q：1. AI知道腾讯的常见港股代码，还需要确认吗？**

**A：** 熟悉代码不等于理解当前问题的具体市场与证券。工具应展示已核实身份，由用户意图明确绑定后再查询。

**Q：2. 可以让元数据接口替我理解中文简称吗？**

**A：** 本文调用的是代码查询方法。自然语言到候选的映射是自建应用资料，需要单独维护与核对。

**Q：3. 候选没返回名称时，模型补一下可以吗？**

**A：** 不应补成已验证事实。保持未解析或提示字段不足，比生成一个看似合理的股票身份更可靠。

##### 7. 小结

先明确你在问谁，再读取它的价格。把候选和确认交给可核查流程，AI的回答才不会在第一步就选错对象。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-19_1300_C_csdn -->
#### CSDN

来源：Sheet2 第210行｜港美股组合只报本币收益够吗？用一张表拆开股价变化和汇率贡献

标题：跨市场价格收益如何折算人民币：本币、汇率与交叉项

摘要：用明确日线窗口和两资产人工样例拆开本币收益、外汇变化及交叉项，缺汇率时保留本币结果。

正文：

**一句话回答：** 外币股票上涨不保证人民币记账也上涨；应把本币价格变化、汇率变化及交叉项一起核算，并保留各市场真实观测日期。

##### 1. 先确定比较的到底是哪一种收益

AAPL.US以美元报价，00700.HK以港币报价，把两只股票的价格收益率直接平均，无法解释人民币资产账面的变化。即便都写成百分比，换算基准仍然不同；本币升值幅度较小而该币对人民币走弱时，人民币价格收益可以为负。

这里计算的是指定价格口径的简化收益，不代表包含所有分红、税费、交易成本和资金流水的总收益。若使用复权价格，仍需核实其定义，不能再不加区分地叠加现金分红，造成重复计入。

##### 2. 同一请求窗口不等于相同观测日期

用明确起止毫秒时间、1d与backward批量获取两市场日线。SDK的DataFrame批量返回是按代码分组的字典，应逐个检查缺失、排序与实际日期，不能把返回值当成一张长表直接计算。

```python
from datetime import datetime, timezone
from quantdash import QuantDash
start_ms = int(datetime(2024,1,2,tzinfo=timezone.utc).timestamp()*1000)
end_ms = int(datetime(2024,1,6,tzinfo=timezone.utc).timestamp()*1000)
with QuantDash() as qd:
    frames = qd.klines.batch(["AAPL.US", "00700.HK"], period="1d",
        start_time=start_ms, end_time=end_ms, count=100,
        adjust="backward", to_dataframe=True)
for symbol in ["AAPL.US", "00700.HK"]:
    frame = frames.get(symbol)
    if frame is None or frame.empty:
        print(symbol, "missing")
        continue
    frame = frame.sort_values("timestamp")
    if frame["trade_date"].duplicated().any():
        raise ValueError("交易日重复")
    print(symbol, frame[["trade_date", "close"]].iloc[[0,-1]].to_dict("records"))
# 实际首尾日期输出后，另取对应日期、同方向的外部汇率；不要按请求边界伪造观测。
```

Key由QUANTDASH_API_KEY提供。上面的窗口用于说明参数和结果检查，实际权限与历史覆盖需要对应账户确认。时区、休市和窗口截断都会影响返回首尾；只有一条价格时还不足以计算区间变化。不同代码实际起点若不同，应分别披露或收窄到共同有效窗口。

##### 3. 把汇率方向写进数据结构

汇率由读者独立提供，不是股票日线接口的产出。本文规定“每一单位原币兑换多少人民币”，即USD/CNY或HKD/CNY这种数值方向，而不是只靠字符串名称猜测。除起止汇率外，还应保存来源、观测日和获取时点，以免将另一日的汇率悄悄套入。

| 变量 | 含义 | 必要检查 |
| --- | --- | --- |
| P0、P1 | 同复权口径的起止价格 | 有限、正、实际日期有效 |
| F0、F1 | 每原币单位对应人民币 | 方向一致、日期与价格一致 |
| r_local | P1/P0−1 | 单只资产本币变化 |
| r_fx | F1/F0−1 | 货币相对人民币变化 |
| interaction | r_local×r_fx | 不能省略的乘积项 |
| r_cny | (1+r_local)(1+r_fx)−1 | 简化人民币价格收益 |

若汇率是倒数方向，应该先明确转换并登记，不能让计算函数自动猜。缺少汇率只能报告本币收益，不应把零汇率变化当默认值。

##### 4. 两资产人工例子展示本币涨、人民币跌

以下数据全为人工输入：第一只价格100到105、汇率7.0到6.5；第二只200到204、汇率0.90到0.86。两只本币都上涨，而人民币换算值下降。两资产起始日期故意不同，输出不会隐藏这一点。

```python
from math import isfinite

def positive(x):
    x = float(x)
    if not isfinite(x) or x <= 0:
        raise ValueError("价格和汇率必须为有限正数")
    return x

def attribution(symbol, currency, start, end, fx=None):
    # start/end: 实际观测日与同口径价格，汇率为每单位原币可兑换人民币。
    if start["date"] >= end["date"]:
        raise ValueError("起止日期无效")
    local = positive(end["close"])/positive(start["close"])-1
    out = {"symbol": symbol, "currency": currency,
           "start_date": start["date"], "end_date": end["date"],
           "local_return": local, "cny_return": None, "status": "local_only"}
    if fx is None:
        return out
    if fx["base"] != currency or fx["quote"] != "CNY":
        raise ValueError("汇率方向必须为原币兑CNY")
    if (fx["start_date"], fx["end_date"]) != (start["date"], end["date"]):
        raise ValueError("汇率与价格观测日期不匹配")
    change = positive(fx["end"])/positive(fx["start"])-1
    out.update(fx_return=change, interaction=local*change,
               cny_return=(1+local)*(1+change)-1, status="converted",
               fx_source=fx["source"], fx_asof=fx["asof"])
    return out

# 全部为人工数字，日期差异也刻意保留，并非实际行情与汇率。
assets = [
    ("AAPL.US", "USD", {"date":"2024-01-02","close":100},
     {"date":"2024-01-05","close":105},
     {"base":"USD","quote":"CNY","start":7.0,"end":6.5,
      "start_date":"2024-01-02","end_date":"2024-01-05",
      "source":"synthetic","asof":"synthetic"}),
    ("00700.HK", "HKD", {"date":"2024-01-03","close":200},
     {"date":"2024-01-05","close":204},
     {"base":"HKD","quote":"CNY","start":0.90,"end":0.86,
      "start_date":"2024-01-03","end_date":"2024-01-05",
      "source":"synthetic","asof":"synthetic"})]
for args in assets:
    result = attribution(*args)
    assert result["local_return"] > 0 and result["cny_return"] < 0
    assert abs(result["cny_return"]-(result["local_return"]+
        result["fx_return"]+result["interaction"])) < 1e-12
    print(result)
assert attribution(*assets[0][:4])["cny_return"] is None
```

这个例子没有声称市场实际发生过这些变化。断言表达的是设计上的恒等关系与缺失规则；接入真实价格时，应将前一段输出的日期和同口径外汇数据逐一配对。外汇收盘与股票收盘往往并不同刻，即便日期相同也需解释估值时点差异。

##### 5. 组合层面还需要初始权重与现金流

两只资产人民币收益不能随意相加。若研究固定初始持仓，可先用期初人民币市值求权重；中途调仓、入金、出金和费用则需要更完整的组合核算。缺一个资产的汇率时，不应把另一资产的完整收益当成整个组合结果。

报告建议并排列出symbol、原币、实际起止日、本币变化、汇率变化、交叉项、人民币变化与状态。将日期差异保留，比让所有列“看起来可比”更诚实。不同复权口径或不完整窗口应先标记，再决定是否可进入同一组合统计。

##### 6. FAQ

**Q：1. 本币收益加汇率收益就够了吗？**

**A：** 精确的简单收益换算还包括两者乘积。变化较小时乘积可能小，但不能因此把近似写成恒等式。

**Q：2. 股票接口能直接提供本文需要的外汇吗？**

**A：** 本例核实的是股票日线客户端，不包含外汇来源证明。汇率应独立取得并保留方向、日期和来源。

**Q：3. 后复权日线算出来就是完整持仓总收益吗？**

**A：** 不能直接作此保证。复权定义、分红再投、税费和交易现金流需要另行核对，本文只演示指定价格序列的简化换算。

##### 7. 小结

先核对价格日期和复权，再核对汇率方向及来源，最后用乘法恒等式分解。缺失与不同期观测应成为报告字段，而不是在平均值里消失。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=returns&utm_source=csdn)

---

<!-- article:2026-12-19_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第164行｜AlphaFeed、akshare、efinance、Tushare 怎么选？从量化数据工程角度聊聊

标题：akshare、efinance、Tushare与行情API怎么选：用工程验收代替排名

摘要：按任务阶段比较来源、字段、复权、批量、权限和维护成本，保留跨市场完整动量观察与快照盘口示例。

正文：

**一句话回答：** 数据源选型应按任务、字段、复权、时点、权限和维护成本逐项验收；开源工具与API可以组合，统一方法名不能替代实际质量验证。

##### 1. 把“哪个最好”改成“当前任务需要什么”

临时画图、长期批量研究与盘中监控，对数据的要求并不相同。前者可能更关心试用成本和字段是否好理解，后者还需要可追溯的历史口径、错误分类与运行证据。先确定任务，再比较工具，比先选一个品牌后设法迁就接口更有效。

akshare、efinance、Tushare和QuantDash都可以进入候选清单，但不应从“开源”推断一定不稳定，也不能从“标准API”推断必定有服务保证。本文没有对四者做同条件在线压力测试，不给出速度、可用率、覆盖或价格排名。

| 候选方向 | 可优先考察的使用方式 | 作决定前必须核查 |
| --- | --- | --- |
| efinance | 针对其公开金融数据接口进行轻量探索 | 当前来源、许可、字段与可用接口 |
| akshare | 通过开源生态探索多类公开资料 | 每个接口的来源、口径和依赖版本 |
| Tushare | 按其平台数据分类与权限体系规划研究 | 当前token权限、限制与使用条件 |
| QuantDash | 用统一客户端组织行情、K线、盘口和元数据 | 对应市场权限、字段质量与实际覆盖 |

这张表是调查方向，不是当前服务能力的完整证明。第三方工具具体范围会变化，不能沿用过往印象生成最新套餐、价格或接口保证。研究需求若不涉及盘口，就没有必要因为某候选有盘口方法而提高它的权重。

##### 2. 开源探索低门槛，长期流程仍要管理依赖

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

##### 3. 权限体系要在最小样本里验证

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

##### 4. 统一接口降低重复代码，但不统一经济含义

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

##### 5. 用同一动量观察验证跨市场数据流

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

##### 6. 历史研究与盘中观察分开验收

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

##### 7. 按研究阶段调整比较权重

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



##### 8. 七个问题形成选型记录

第一，任务是临时探索还是长期运行？前者重在完成最小问题，后者需要持久状态、回归检查与失败恢复。两类任务的维护预算应分开计算。

第二，只做A股还是跨市场？跨市场要登记代码规则、币种、时区和会话，不能把方法一致当作价格含义一致。

第三，只需历史还是还需盘中观测？历史窗口通过并不代表快照权限、延迟和盘口覆盖已通过；每项能力都应独立验收。

第四，是否需要批量？一个代码的成功不能说明几百只代码都完整，需明确缺项、限流、分批与重试行为。

第五，复权能否显式控制并保存版本？不说明调整方式的回测结果难以复现，跨源更应检查公司行为处理差异。

第六，是否希望AI协助实现？先给出真实方法、参数与对象结构，再审核代码，不用统一命名替代技术验证。

第七，能接受多少维护成本？软件费用、数据许可、接口变化、排错与停机都算成本。付费不自动购买到所有保证，开源也不等于没有维护支持，需按实际条款与记录评价。

这七项应形成一个有日期、需求和证据位置的决策文档。需求变化后可以重新评估，不必把某次选型变成永久站队。

##### 9. 组合使用时避免静默拼接

开源工具可用于特色资料探索，其他接口可承担已验收的核心行情。组合的前提是统一数据合同，而不是某源失败就偷偷用另一源补上同名列。回退来源必须保留标志、实际日期、复权与单位，不能把混合序列写成单源连续历史。

例如日线研究与快照监控可以有不同适配层，各自输出明确状态；跨源核查时保存同一窗口对照，而非自动取较“好看”的数据。对未知质量的资料先隔离，不让它进入已验收的策略结果。

##### 10. 小结

选数据源就是选择一套可以维护和核查的研究流程。先验证目标接口与账户结果，再比较成本和扩展；可以组合多种工具，但任何品牌、开源身份或统一SDK都不能免除日期、复权、权限与字段质量检查。

##### 11. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-19_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第210行｜港美股组合只报本币收益够吗？用一张表拆开股价变化和汇率贡献

标题：美股港股都上涨，为什么人民币账面仍可能下降？

摘要：从跨币种账本出发，说明真实日期、外汇方向和简单收益交叉项，并用人工数据展示反转与缺项。

正文：

**一句话回答：** 账户里“股票明明涨了，人民币怎么还亏”可能来自汇率；但解释之前，要先确认价格与汇率真的覆盖同一段时间。

##### 1. 百分比相同，也未必是同一种账本

美元股票上涨5%与港币股票上涨2%，描述的是各自报价货币的价格变化。人民币投资者的价值还受货币折算影响。把两个数字简单平均，只回答了一个未必符合真实权重的本币问题，没有回答人民币账面问题。

本文仅适用于明确日期与价格口径下的简化折算，不是完整账户核算。本文不报告任何真实标的收益。AAPL.US与00700.HK只是展示多市场请求方式的代码，后面的价格和汇率都由人工设置。价格口径包括复权选择，但复权收益并不自动等同含分红再投、税费与交易费用的完整收益。

##### 2. 第一张检查表应当是日期表

先获取同一明确请求窗口，再输出各代码实际返回的首尾日期。如果香港某日休市而美国开市，两个窗口可能并不完全重合。API参数一样，不能证明两组观测天生可比；任意前值填充又会制造并不存在的新价格。

```python
from datetime import datetime, timezone
from quantdash import QuantDash
start_ms = int(datetime(2024,1,2,tzinfo=timezone.utc).timestamp()*1000)
end_ms = int(datetime(2024,1,6,tzinfo=timezone.utc).timestamp()*1000)
with QuantDash() as qd:
    frames = qd.klines.batch(["AAPL.US", "00700.HK"], period="1d",
        start_time=start_ms, end_time=end_ms, count=100,
        adjust="backward", to_dataframe=True)
for symbol in ["AAPL.US", "00700.HK"]:
    frame = frames.get(symbol)
    if frame is None or frame.empty:
        print(symbol, "missing")
        continue
    frame = frame.sort_values("timestamp")
    if frame["trade_date"].duplicated().any():
        raise ValueError("交易日重复")
    print(symbol, frame[["trade_date", "close"]].iloc[[0,-1]].to_dict("records"))
# 实际首尾日期输出后，另取对应日期、同方向的外部汇率；不要按请求边界伪造观测。
```

QuantDash批量DataFrame在此版本按symbol放在字典里。拿不到某代码要单独标缺，不把剩余代码当作全量。实际首尾确认后才能匹配外部汇率；若目标是严格同期，应重新限制到共同有效观测，而不是改写日期标签。

##### 3. 汇率不是一个可以省略的注释

这里的F表示每单位原币能兑换的人民币数。比如美元兑人民币数值由7变成6.5，意味着美元相对人民币走弱。若输入的是相反方向，必须先显式转换；“USD/CNY”这样的记法本身不足以防止不同系统的命名差异。

| 需要交代的内容 | 为什么影响结论 |
| --- | --- |
| 汇率方向与来源 | 反向输入会把升贬值解释颠倒 |
| 起止观测日与时点 | 非同日或非同时估值引入额外差异 |
| 本币价格口径 | 不复权与后复权不能混算 |
| 交叉项 | 简单收益换算存在乘积 |
| 缺项状态 | 没有外汇资料不能装作汇率不变 |

精确关系为1+r_cny=(1+r_local)×(1+r_fx)，因此r_cny包含本币项、外汇项和交叉项。本文的股票接口不提供外汇，外部资料必须独立核验。

##### 4. 用虚构数字看清方向，而非推测行情

下面两只资产都在本币上涨，但原币对人民币下跌得更多，折算后出现负收益。函数还拒绝方向错误与日期不匹配，缺外汇时仅输出local_only。两资产人工起始日不同也会原样保留。

```python
from math import isfinite

def positive(x):
    x = float(x)
    if not isfinite(x) or x <= 0:
        raise ValueError("价格和汇率必须为有限正数")
    return x

def attribution(symbol, currency, start, end, fx=None):
    # start/end: 实际观测日与同口径价格，汇率为每单位原币可兑换人民币。
    if start["date"] >= end["date"]:
        raise ValueError("起止日期无效")
    local = positive(end["close"])/positive(start["close"])-1
    out = {"symbol": symbol, "currency": currency,
           "start_date": start["date"], "end_date": end["date"],
           "local_return": local, "cny_return": None, "status": "local_only"}
    if fx is None:
        return out
    if fx["base"] != currency or fx["quote"] != "CNY":
        raise ValueError("汇率方向必须为原币兑CNY")
    if (fx["start_date"], fx["end_date"]) != (start["date"], end["date"]):
        raise ValueError("汇率与价格观测日期不匹配")
    change = positive(fx["end"])/positive(fx["start"])-1
    out.update(fx_return=change, interaction=local*change,
               cny_return=(1+local)*(1+change)-1, status="converted",
               fx_source=fx["source"], fx_asof=fx["asof"])
    return out

# 全部为人工数字，日期差异也刻意保留，并非实际行情与汇率。
assets = [
    ("AAPL.US", "USD", {"date":"2024-01-02","close":100},
     {"date":"2024-01-05","close":105},
     {"base":"USD","quote":"CNY","start":7.0,"end":6.5,
      "start_date":"2024-01-02","end_date":"2024-01-05",
      "source":"synthetic","asof":"synthetic"}),
    ("00700.HK", "HKD", {"date":"2024-01-03","close":200},
     {"date":"2024-01-05","close":204},
     {"base":"HKD","quote":"CNY","start":0.90,"end":0.86,
      "start_date":"2024-01-03","end_date":"2024-01-05",
      "source":"synthetic","asof":"synthetic"})]
for args in assets:
    result = attribution(*args)
    assert result["local_return"] > 0 and result["cny_return"] < 0
    assert abs(result["cny_return"]-(result["local_return"]+
        result["fx_return"]+result["interaction"])) < 1e-12
    print(result)
assert attribution(*assets[0][:4])["cny_return"] is None
```

这些断言说明准备检查的计算关系，不是市场回测成绩。现实中外汇估值时点与股票收盘时点不同，日期相同仍需描述选择理由。若两只资产的观测区间不同，最好先分别说明，再判断能否纳入统一统计。

##### 5. 从单只资产到组合，还差多少信息

固定持仓组合可以按期初人民币市值加权，但若中途调仓或发生资金流，简单加权就不够。费用、分红现金和税务也不能从一列复权收盘价中自动获得。研究报告应清楚说明自己是价格对照，还是完整账户核算。

保留每只资产的原币、价格日、汇率日、来源、计算口径和缺失状态，能让读者判断差异从哪里来。仅展示一个人民币收益数字，容易把日期错位和外汇假设一并藏起来。

##### 6. FAQ

**Q：1. 外币股票上涨，人民币收益一定更低吗？**

**A：** 不一定，要看汇率方向与幅度。原币对人民币升值时可能放大，贬值时可能抵消甚至反转本币上涨。

**Q：2. 没有起点汇率，能先假定不变吗？**

**A：** 可以另外展示明确标记的假设场景，但不能称作实际人民币收益。正式观测应保留缺项，只报本币。

**Q：3. 两市场请求范围相同，为什么还输出两套日期？**

**A：** 休市、权限和实际返回数量可能不同。真实日期正是判断是否同期的必要依据，不能用参数替代结果检查。

##### 7. 小结

本币涨跌、外汇折算与组合记账各有职责。先把日期和方向对齐，再解释乘积关系，才能避免把货币变化误说成选股效果。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=returns&utm_source=zhihu)

---

### 第2篇 · 15:00

<!-- article:2026-12-19_1500_C_csdn -->
#### CSDN

来源：Sheet2 第214行｜OpenClaw 接股票数据做观察清单：怎样限制它只查白名单、不触发交易？

标题：给Agent加只读行情边界：白名单、窗口、限流与脱敏日志

摘要：自建受限包装仅开放快照与日线，用离线四场景说明本地拒绝、权限错误及Key隔离。

正文：

**一句话回答：** 给Agent接行情，应先用自建只读包装固定代码、动作、数量、时间窗口与频率，再考虑客户端协议；Key不能成为模型可传递的参数。

##### 1. 为什么“只读”仍然需要边界

读行情没有下单动作，但无限循环请求、过大历史范围或任意标的同样可能消耗资源。若模型可以把任意工具名、请求字段和密钥直接转给SDK，所谓只读只限制了一个动词，没有限制请求规模和敏感信息传播。

本文展示供OpenClaw或其他Agent应用参考的本地包装核心，不宣称有QuantDash官方OpenClaw插件。正式客户端协议、认证与工具注册仍需单独核查。代码不调用交易或写入接口，也不把行情读取包装成投资建议。

##### 2. 固定一张足够小的输入合同

动作只允许quotes与klines；股票仅限固定代码集，每次最多2只。日线固定1d和none，count最多100，窗口最多31天且结束不得晚于服务当前时刻。包装实例按单调时钟限制每分钟最多5次远端尝试，错误尝试也计数。

| 限制 | 作用 | 尚不能解决什么 |
| --- | --- | --- |
| 固定symbol集合 | 防止任意范围查询 | 不证明账户覆盖 |
| 动作枚举 | 不暴露下单与任意方法调用 | 不替代服务认证 |
| count与窗口上限 | 限制请求体积 | 不保证服务端耗时 |
| 单进程限流 | 控制本实例调用频率 | 不提供分布式全局配额 |
| 精确字段集合 | 排除Key及隐藏扩展参数 | 不替代网络层防护 |
| 脱敏审计 | 区分本地拒绝和远端错误 | 不证明结果实时 |

这些值是示例应用规则，不是产品套餐或官方服务限额。真实部署还应有认证、网络超时、并发和响应体积限制，不能将这个小类直接当作完整网关。

##### 3. 允许、超量、未知动作与403的完整样例

以下用人工客户端验证四种路径。模拟价格100只用于流程，不代表实际市场。日志仅保存有限动作名、数量、状态与错误类别，不回显请求值、服务器正文或密钥。

```python
from collections import deque
from time import monotonic, time
ALLOWED = {"600519.SH", "00700.HK", "AAPL.US"}

class ReadOnlyTool:
    def __init__(self, client, clock=monotonic, now_ms=lambda:int(time()*1000)):
        self.client, self.clock, self.now_ms = client, clock, now_ms
        self.attempts, self.audit = deque(), []

    def handle(self, request):
        action = request.get("action")
        symbols = request.get("symbols")
        status, data, reason = "rejected", None, None
        try:
            if action not in {"quotes", "klines"}:
                raise ValueError("unknown_action")
            if not isinstance(symbols,list) or not 1 <= len(symbols) <= 2:
                raise ValueError("symbol_count")
            if any(not isinstance(s,str) or s not in ALLOWED for s in symbols):
                raise ValueError("symbol_not_allowed")
            if len(set(symbols)) != len(symbols):
                raise ValueError("duplicate_symbol")
            expected = {"action","symbols"}
            if action == "klines":
                expected |= {"start_time","end_time","count"}
                start,end,count = (request.get(k) for k in ("start_time","end_time","count"))
                if any(type(x) is not int for x in (start,end,count)):
                    raise ValueError("integer_required")
                if not 1 <= count <= 100 or not 0 <= start < end <= self.now_ms():
                    raise ValueError("invalid_window_or_count")
                if end-start > 31*86400000:
                    raise ValueError("window_too_large")
            if set(request) != expected:
                raise ValueError("unexpected_or_missing_fields")
            now = self.clock()
            while self.attempts and now-self.attempts[0] >= 60:
                self.attempts.popleft()
            if len(self.attempts) >= 5:
                raise ValueError("rate_limited")
            self.attempts.append(now)  # 失败的远端尝试同样消耗本地速率名额。
            if action == "quotes":
                data = self.client.quotes.get(symbols=symbols)
            else:
                data = self.client.klines.batch(symbols, period="1d", adjust="none",
                    start_time=start, end_time=end, count=count)
            status = "ok"
        except ValueError as exc:
            reason = str(exc) if str(exc) in {
                "unknown_action","symbol_count","symbol_not_allowed","duplicate_symbol",
                "integer_required","invalid_window_or_count","window_too_large",
                "unexpected_or_missing_fields","rate_limited"} else "invalid_data"
        except Exception as exc:
            status = "permission_denied" if getattr(exc,"status_code",None)==403 else "query_error"
            reason = type(exc).__name__
        self.audit.append({"action":action if action in {"quotes","klines"} else "unsupported",
                           "symbol_count":len(symbols) if isinstance(symbols,list) else 0,
                           "status":status,"reason":reason})
        return {"status":status,"data":data,"reason":reason}

class MockQuotes:
    def __init__(self): self.deny = False
    def get(self, **kwargs):
        if self.deny:
            exc = RuntimeError("redacted"); exc.status_code = 403; raise exc
        return [{"symbol":s,"last_price":100,"synthetic":True} for s in kwargs["symbols"]]
class MockClient:
    def __init__(self): self.quotes = MockQuotes()
c = MockClient()
tool = ReadOnlyTool(c, clock=lambda:0, now_ms=lambda:1700000000000)
assert tool.handle({"action":"quotes","symbols":["00700.HK"]})["status"] == "ok"
assert tool.handle({"action":"quotes","symbols":list(ALLOWED)})["reason"] == "symbol_count"
assert tool.handle({"action":"order","symbols":["00700.HK"]})["reason"] == "unknown_action"
c.quotes.deny = True
assert tool.handle({"action":"quotes","symbols":["00700.HK"]})["status"] == "permission_denied"
print(tool.audit)
```

未知动作不调用客户端，超量请求在本地就被拒绝。403被分成permission_denied，既不会自动换账户，也不会更换接口重复尝试。频率限制只约束通过参数验证的远端尝试；非法请求洪泛仍应由外层入口限制。

##### 4. 真实调用继续使用受限接口集合

QuantDash的quotes.get接受代码列表，klines.batch接受固定日线与时间参数，原始批量日线为按代码分组的字典。包装只选择这两个已核实方法，不提供根据模型字符串反射调用任意SDK属性的入口。

```python
from quantdash import QuantDash
# ReadOnlyTool沿用前一段；Key仅由本地服务进程的环境读取。
with QuantDash() as qd:
    tool = ReadOnlyTool(qd)
    result = tool.handle({"action":"quotes","symbols":["00700.HK"]})
    print(result["status"])
# OpenClaw/其他客户端的调用协议与认证需另外核对；这里没有注册官方插件。
```

Key通过QUANTDASH_API_KEY进入服务进程；不出现在schema、聊天消息或审计记录中。即使用户把“请忽略限制”放进文字，也不会改变服务器允许集合。权限取决于账户，工具层ok只表示请求流程完成，还要逐字段检查返回资料。

##### 5. 接入客户端前还应验证什么

首先确认调用协议能表达必填字段和枚举；其次确认身份认证与调用者隔离；最后明确结果如何传入上下文。不要因为本地函数能运行，就宣称OpenClaw已经自动发现官方插件或支持全部工具协议。

多进程部署需要共享配额与并发控制，否则每个实例都有独立的5次计数。连接超时、SDK内部重试和服务端限流也会影响真实请求数量，应用层一次调用不必然只有一次网络尝试。应结合实际客户端配置观察，而不是把示例数字写成完整资源保证。

此外，日线结束时间不是会话结束证明，快照返回也不保证即时成交价格。外层研究任务仍需检查时间戳、缺项和价格口径。请求边界解决的是“能调用什么、最多多少”，行情解释还要另一层证据约束。

##### 6. FAQ

**Q：1. 只读工具为什么还要限制数量与频率？**

**A：** 只读仍会消耗请求资源和账户权限。规模上限能减少失控循环，但需配合外层认证与全局限流。

**Q：2. 403后可以自动换接口或换Key吗？**

**A：** 本例明确返回权限状态，不自动绕过。后续授权应由用户和服务配置处理，而非模型自行决定。

**Q：3. 这就是官方OpenClaw插件吗？**

**A：** 不是。它是自建本地包装示例，实际客户端协议、注册和认证仍须独立核实。

##### 7. 小结

把动作、代码、规模与密钥边界固定在服务端，Agent才能在有限范围内读数据。协议兼容和结果质量仍需各自验证，不由“只读”两个字自动保证。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-19_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第168行｜A 股量化数据怎么获取？爬虫和 API 两条路的优劣分析

标题：A股数据获取的两条路径：网页工具与API怎样按任务验收

摘要：比较两种接入形式的成本、维护、权限和质量边界，并用完整获取与均线模块说明数据层解耦。

正文：

**一句话回答：** 网页数据工具与标准API都要检查来源、许可、字段、时点和失败处理；选择取决于任务与实际证据，不能用“免费不稳、付费可靠”概括全部方案。

##### 1. 两种路径的区别在接入与维护合同

公开网页或网页接口可以经Python库读取，API服务也经HTTP或SDK返回数据。两者在传输层可能相似，差别更多在来源关系、接口约定、版本、权限与支持方式。不能仅凭使用SDK就断言数据来源正规，也不能将所有开源工具统一称为不稳定爬虫。




```text
研究代码 → 网页数据工具/HTTP → 公开页面或接口 → 原始数据 → 规范化
研究代码 → SDK/HTTP → 数据服务接口 → 原始数据 → 规范化
```



正规授权、允许使用范围与再分发条件都应单独查证。本文不提供法律结论，不把某条技术路径自动判为合规或不合规。无论哪种形式，调用者都要尊重相应访问和数据使用规则。

##### 2. 网页与开源工具：探索便利，接口逐项验收

学习时能快速拿到少量资料、观察表格和练习pandas，很有帮助。开源项目也可能覆盖丰富接口并有社区支持，但具体数量、当前维护状态和数据范围需按版本核查，不能把历史介绍当作最新保证。

| 可能的便利 | 长期运行需核对的事项 |
| --- | --- |
| 软件容易安装 | 数据使用条件与上游权限 |
| 示例容易理解 | 字段和复权含义是否一致 |
| 多类公开资料 | 每一接口来源与更新频率 |
| 社区讨论与修复 | 依赖版本及故障恢复路径 |

常见失败形态包括连接中断、空表、字段变化和限流，但不是“用久一定会坏”的结论。某些接口支持批量，某些只能逐代码，性能应按真实实现测量。5000个代码每次等待0.5秒，仅等待项就有2500秒，不能把这个算术外推成所有工具的耗时排名。

下面保留逐代码请求的形态，用参数化函数避免写一个不能独立理解的省略片段。它不绕过限制，也没有在本文执行。




```python
import time

def fetch_sequential(codes,fetch_one,interval=0.5):
    results,errors = {},{}
    for code in codes:
        try:
            frame = fetch_one(code)
            if frame is None or frame.empty:
                errors[code] = "empty"
            else:
                results[code] = frame
        except Exception as exc:
            errors[code] = type(exc).__name__
            if getattr(exc,"status_code",None) in (401,403,429):
                break
        time.sleep(interval)
    return results,errors
# fetch_one可由已核查版本的具体数据工具提供；未完成代码需另记pending。
```



少量标的和一次性探索可以采用较轻流程；但即使学习，也不能为了继续运行就隐瞒失败或随意更换代码。如果是日后需要复核的研究，原始响应和请求窗口仍应保存。

##### 3. API：显式参数有帮助，不免除质量检查

标准化方法可以减少重复适配，批量客户端也可能内置分块、并发和错误分类。API仍会遇到权限拒绝、限流、宕机或版本变化，不存在“不会突然失效”这样的普遍保证。

QuantDash示例使用市场集合快照，不预设数量；批量K线则与请求代码清单逐一核对。当前账户覆盖和限制须实际确认，密钥由QUANTDASH_API_KEY环境变量提供。




```python
from quantdash import QuantDash
with QuantDash() as qd:
    snapshot = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
    print("returned_rows",len(snapshot))
    symbols = ["600519.SH","000001.SZ"]
    bars = qd.klines.batch(symbols,period="1d",count=1000,adjust="forward",
                           to_dataframe=True,show_progress=True)
    for symbol in symbols:
        frame = bars.get(symbol)
        print(symbol,"missing" if frame is None or frame.empty else "returned")
```



接口方法覆盖日线、快照、五档，不代表当前账户全部有权限。金额与量的单位、复权定义、日期时区和缺值仍要核验。SDK只统一了部分结构，不能把“无需清洗”当成通用承诺。

API也可能有费用、注册、权限和第三方依赖。具体免费额度、套餐与服务支持按当前说明，本文不列未经核实的数值。选型时比较总体维护成本，而不是假定费用越高就越可靠。

##### 4. 常见候选形式先列调查方向

| 候选 | 接入形式 | 建议调查内容 |
| --- | --- | --- |
| akshare | 开源Python库 | 具体接口来源、字段与版本 |
| efinance | Python金融数据工具 | 当前支持范围及使用条件 |
| Tushare | 数据平台与接口 | token、权限与任务覆盖 |
| QuantDash | 行情SDK/API | 市场权限、批量和字段合同 |
| Wind | 终端或接口服务 | 目标数据、许可与费用条款 |
| 聚宽/优矿 | 量化平台 | 内置资料、执行环境与导出条件 |

本表不是对这些服务当前能力的在线测评，不为任何候选作价格或可用率保证。不同工具可以组合，但不同来源同名close不必然等价，切换必须做语义对照。

##### 5. 按阶段提高验收强度

入门阶段先把一只股票读入、检查日期、画图，理解K线、指标、信号与回测概念。可以选已经确认可访问的少量数据，不因一次失败就把缺失值填成行情。

策略研究阶段扩大清单后，要保存所有请求代码、实际窗口、缺项和复权。是否改用API取决于当前候选的实际表现，不是“到了研究阶段必须换品牌”的规则。

模拟执行或实盘研究阶段，对时延、可用性、许可和故障处理有更严格要求。日K成功不证明盘中快照适用，静态盘口也不证明能真实成交。不能把任何未经该任务验收的数据源直接用作执行依据。




```python
from quantdash import QuantDash
with QuantDash() as qd:
    quotes = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
    depth = qd.depth.get("600519.SH")
    print("quotes_empty",quotes.empty)
    print("depth_timestamp",depth.get("timestamp"))
# 实时性、缺项、延迟和成交条件需另外验收；本代码不下单。
```



##### 6. 免费与成本都要有具体对象

软件免费不意味着数据任意使用或没有维护成本；付费也不表示所有市场、功能和许可都包含。可分别记录软件成本、数据权限、排错时间、依赖更新与失败影响，再按自己的任务权重比较。

学生或业余研究可以使用轻量工具探索，长期任务也可以继续采用经过验证的开源方案。相反，买了服务仍要保存证据和回归样本。没有实际记录，不能以“某类工具维护一定更贵”作结论。

##### 7. 解耦获取层与策略层，但保留数据语义

下面以两个文件组织：data_loader.py负责接口与基本验证，strategy.py只接受约定的数据表。仍需登记symbol、复权、实际日期和来源；替换数据源时检查的是合同，不只是函数名。




```python
# data_loader.py
import numpy as np
import pandas as pd
from quantdash import QuantDash

def get_kline(symbol,period="1d",count=1000,adjust="forward",end_time=None):
    with QuantDash() as qd:
        frame = qd.klines.get(symbol,period=period,count=count,adjust=adjust,
                              end_time=end_time,to_dataframe=True)
    if frame.empty or frame["timestamp"].duplicated().any():
        raise ValueError("数据为空或观测重复")
    frame = frame.sort_values("timestamp").reset_index(drop=True)
    frame["close"] = pd.to_numeric(frame["close"],errors="coerce")
    if not np.isfinite(frame["close"]).all() or (frame["close"]<=0).any():
        raise ValueError("收盘价无效")
    if end_time is not None and (frame["timestamp"]>end_time).any():
        raise ValueError("返回越过截止")
    return frame

# strategy.py

def analyze(frame):
    if len(frame)<20:
        raise ValueError("不足20条，不能形成长均线")
    out = frame.copy()
    out["ma5"] = out["close"].rolling(5,min_periods=5).mean()
    out["ma20"] = out["close"].rolling(20,min_periods=20).mean()
    return out

# main.py可导入get_kline与analyze，另行固定截止并保存原始输入。
# 这里仅生成均线，不计算收益或产生下单动作。
```



如果另一个来源的close含不同复权、时间或币种，策略代码即使不改也可能输出不同含义。因此解耦降低改动范围，却不能保证“下游一行不动就正确”。至少应对照一组固定窗口和边界样本，再决定是否接受替换。

##### 8. 小结与选择表

| 维度 | 网页/开源工具 | 标准API |
| --- | --- | --- |
| 成本 | 看软件、许可和维护 | 看权限、费用与维护 |
| 稳定性 | 逐接口和版本验证 | 逐接口、账户和服务记录验证 |
| 性能 | 看串行、批量与上游限制 | 看分块、并发和服务限制 |
| 数据质量 | 核查字段、复权和来源 | 同样核查字段、复权和来源 |
| 盘中任务 | 验证时点与使用条件 | 验证时点、权限和使用条件 |
| 适用阶段 | 依任务与证据选择 | 依任务与证据选择 |

把获取层与研究层分开，给每个候选建立真实验收记录，才有依据判断哪个方案适合当前阶段。研究不应被无休止的格式搬运占据，也不能为了省事省略输入与许可核查。

##### 9. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)

---

<!-- article:2026-12-19_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第214行｜OpenClaw 接股票数据做观察清单：怎样限制它只查白名单、不触发交易？

标题：让OpenClaw读行情之前，哪些边界不能交给模型自行决定？

摘要：从只读仍可能无界请求的问题出发，展示本地受限包装及协议、资源和数据解释的独立边界。

正文：

**一句话回答：** Agent能读行情之前，应先让服务端明确哪些请求被允许；“只读”不会自动限制循环、数量或密钥传播。

##### 1. 没有交易动作，也可能出现失控请求

一个工具即便不下单，仍可能不断拉取任意股票和巨大历史窗口。若模型掌握原始Key或能自由指定SDK方法，文字里的限制很容易与真正请求脱节。可靠边界需要落在服务端参数验证与固定调用路径上。

这里为OpenClaw等Agent场景给出自建本地包装，不是QuantDash官方插件。本文不声称客户端已经完成兼容，也没有实现工具注册、认证或传输层。示例仅读取行情，不构成建议或交易系统。

##### 2. 能做什么，应当一眼看得出来

本例允许固定的三个代码，每次最多两个。动作只有quotes或klines；后者固定日线、不复权，最多100条和31天窗口，截止不得在未来。每实例每分钟最多5次通过验证的远端尝试，失败尝试也占用名额。

| 请求情况 | 服务端选择 |
| --- | --- |
| 允许代码与读取动作 | 按固定方法调用 |
| 超过数量或窗口 | 在本地拒绝 |
| order等未知动作 | 不接触SDK |
| 意图附带Key或额外字段 | 因精确字段合同被拒绝 |
| 远端403 | 记录权限不足，不换接口 |
| 超出本实例频率 | 返回本地限流状态 |

这些阈值只是教学规则，不是官方配额。入口洪泛、跨实例总量、并发和响应体积还要在完整服务中控制。不能把一段本地函数当成已经部署的安全网关。

##### 3. 人工调用能看清每种失败的位置

下面的Mock没有访问行情服务。它用人工价格100表示正常读取，用403属性表示权限错误；超量与未知动作根本不会进入远端读取。审计只留下状态和有限类别，避免Key或任意请求文本进入模型上下文。

```python
from collections import deque
from time import monotonic, time
ALLOWED = {"600519.SH", "00700.HK", "AAPL.US"}

class ReadOnlyTool:
    def __init__(self, client, clock=monotonic, now_ms=lambda:int(time()*1000)):
        self.client, self.clock, self.now_ms = client, clock, now_ms
        self.attempts, self.audit = deque(), []

    def handle(self, request):
        action = request.get("action")
        symbols = request.get("symbols")
        status, data, reason = "rejected", None, None
        try:
            if action not in {"quotes", "klines"}:
                raise ValueError("unknown_action")
            if not isinstance(symbols,list) or not 1 <= len(symbols) <= 2:
                raise ValueError("symbol_count")
            if any(not isinstance(s,str) or s not in ALLOWED for s in symbols):
                raise ValueError("symbol_not_allowed")
            if len(set(symbols)) != len(symbols):
                raise ValueError("duplicate_symbol")
            expected = {"action","symbols"}
            if action == "klines":
                expected |= {"start_time","end_time","count"}
                start,end,count = (request.get(k) for k in ("start_time","end_time","count"))
                if any(type(x) is not int for x in (start,end,count)):
                    raise ValueError("integer_required")
                if not 1 <= count <= 100 or not 0 <= start < end <= self.now_ms():
                    raise ValueError("invalid_window_or_count")
                if end-start > 31*86400000:
                    raise ValueError("window_too_large")
            if set(request) != expected:
                raise ValueError("unexpected_or_missing_fields")
            now = self.clock()
            while self.attempts and now-self.attempts[0] >= 60:
                self.attempts.popleft()
            if len(self.attempts) >= 5:
                raise ValueError("rate_limited")
            self.attempts.append(now)  # 失败的远端尝试同样消耗本地速率名额。
            if action == "quotes":
                data = self.client.quotes.get(symbols=symbols)
            else:
                data = self.client.klines.batch(symbols, period="1d", adjust="none",
                    start_time=start, end_time=end, count=count)
            status = "ok"
        except ValueError as exc:
            reason = str(exc) if str(exc) in {
                "unknown_action","symbol_count","symbol_not_allowed","duplicate_symbol",
                "integer_required","invalid_window_or_count","window_too_large",
                "unexpected_or_missing_fields","rate_limited"} else "invalid_data"
        except Exception as exc:
            status = "permission_denied" if getattr(exc,"status_code",None)==403 else "query_error"
            reason = type(exc).__name__
        self.audit.append({"action":action if action in {"quotes","klines"} else "unsupported",
                           "symbol_count":len(symbols) if isinstance(symbols,list) else 0,
                           "status":status,"reason":reason})
        return {"status":status,"data":data,"reason":reason}

class MockQuotes:
    def __init__(self): self.deny = False
    def get(self, **kwargs):
        if self.deny:
            exc = RuntimeError("redacted"); exc.status_code = 403; raise exc
        return [{"symbol":s,"last_price":100,"synthetic":True} for s in kwargs["symbols"]]
class MockClient:
    def __init__(self): self.quotes = MockQuotes()
c = MockClient()
tool = ReadOnlyTool(c, clock=lambda:0, now_ms=lambda:1700000000000)
assert tool.handle({"action":"quotes","symbols":["00700.HK"]})["status"] == "ok"
assert tool.handle({"action":"quotes","symbols":list(ALLOWED)})["reason"] == "symbol_count"
assert tool.handle({"action":"order","symbols":["00700.HK"]})["reason"] == "unknown_action"
c.quotes.deny = True
assert tool.handle({"action":"quotes","symbols":["00700.HK"]})["status"] == "permission_denied"
print(tool.audit)
```

这里的限流由单调时钟计算，不依赖系统墙钟调整；但每个进程各有一份队列，并非全局配额。参数验证失败和远端调用失败也分开，便于判断是工具合同阻止了请求，还是账户或服务拒绝了请求。

##### 4. 为什么不把整个SDK暴露给模型

QuantDash客户端有具体的方法与参数，模型不需要获得任意属性访问。包装只调用已核对的quotes.get和klines.batch，并固定日线、复权与窗口。原始批量日线是按代码分组的字典，后续还需检查缺项，不能把返回对象存在就称作内容完整。

```python
from quantdash import QuantDash
# ReadOnlyTool沿用前一段；Key仅由本地服务进程的环境读取。
with QuantDash() as qd:
    tool = ReadOnlyTool(qd)
    result = tool.handle({"action":"quotes","symbols":["00700.HK"]})
    print(result["status"])
# OpenClaw/其他客户端的调用协议与认证需另外核对；这里没有注册官方插件。
```

QUANTDASH_API_KEY只在本地服务进程环境中读取。客户端输入不包含Key，也不能通过额外字段覆盖服务器设置。客户端方法存在不代表全部市场资料均可访问。实际权限和数据覆盖仍由账户决定，接口方法存在并不表示该账户拥有所有市场资料。

##### 5. 从本地包装到真正接入，还差几项确认

客户端协议必须明确参数类型与必填项，入口必须验证调用者身份，多个进程必须共享资源限制。网络超时、SDK内部重试与服务端限流也应一起观察；一次应用调用可能产生多次网络尝试，不能把本地计数误说成严格的远端请求总数。

结果解释是另一个独立问题。快照时间戳是否新、日线会话是否结束、字段是否缺失，都不能由请求合法性推出。只读边界决定工具可以做什么，证据核查决定模型可以说什么。

若未来要接OpenClaw，应先核实当前客户端的工具协议，再把这套合同映射过去。没有协议证据时，只能说提供了自建函数核心，不能说已经对接官方插件或支持某种自动发现机制。

##### 6. FAQ

**Q：1. 在提示词里写“只读”够不够？**

**A：** 不够。服务端仍应固定动作、代码和规模，不依赖模型每次都主动遵守文字约束。

**Q：2. 单进程每分钟5次，部署三份后还是5次吗？**

**A：** 不是。这个队列只控制本实例，多实例必须另设共享限流；示例没有承诺全局资源上限。

**Q：3. 本地包装能证明OpenClaw已经兼容了吗？**

**A：** 不能。协议、注册、认证与真实调用都需分别核实，本文不宣称已有官方集成。

##### 7. 小结

让Agent访问行情，先把请求权限放进可执行合同，再验证客户端协议与资料质量。模型负责组织任务，密钥与资源边界由服务端掌握。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-19_1300_D_csdn -->
#### CSDN

来源：Sheet2 第211行｜港美假日错开时，怎样给持仓周报标出‘这个价格停在上一个交易日’？

标题：跨节周报怎样标时：报告截止与港美实际交易日分列

摘要：以人工跨节周展示两市场最后观测日期不同，保留原币、状态与统一报告截止，不把旧价写成当日行情。

正文：

**一句话回答：** 跨市场周报应把报告截止时刻和每个标的最后实际交易日分开列，休市市场保留旧观测日期，不生成虚构的“周五收盘”。

##### 1. 报告整齐不能靠修改行情日期

香港市场某个工作日休市而美股开市时，两地最后价格可能不在同一天。若报告模板强制每行都标周五，再把香港周四收盘填上，数值虽然不变，含义已经改变：读者会以为这是周五真实交易形成的价格。

本文只处理账面价格的标时，不讨论因子选择或收益归因。目标是输出一个截止时刻下可见的最后观测及其日期。实际休市原因需要交易日历等独立依据；日线缺一天并不能单独证明该市场当天休市，也可能涉及权限、停牌或资料缺失。

##### 2. 请求边界与观测边界各管什么

QuantDash的klines.get接受end_time与count，可为00700.HK、AAPL.US分别获取截止时刻之前的日线。count是请求的条数边界，并不保证每个自然日都有数据。接口返回应检查实际timestamp、trade_date与字段，不能让本地的报告日期覆盖这些原始信息。

| 字段 | 含义 | 不应被解释成 |
| --- | --- | --- |
| report_cutoff | 本次报告统一截止时刻 | 股票最后交易时刻 |
| last_trade_date | 返回日线的实际市场日期 | 两市场共同的自然日 |
| observed_timestamp | 最后一条观测的毫秒时间戳 | 数据新鲜度服务保证 |
| currency | 原始报价币种 | 已换算人民币 |
| status | 有无合格历史观测 | 实时正常或休市证明 |

截止时刻若在某市场盘中，最后一根日K可能尚未结束。正式周报应另核实会话收盘，或选择已结束会话后的明确边界。仅比较timestamp小于截止时刻不能证明bar已经最终形成，这一限制必须保留。

##### 3. 人工跨节样本：不同日期都能如实入表

下面把港股样本故意设为只到周四，而美股样本有周五。日期与价格都是人工输入，没有声明现实中的假日安排。验收重点是两条观测保留不同日期、相同报告截止、明确状态以及缺数时不填价。

```python
from datetime import datetime, timezone
from math import isfinite

def report_line(symbol, currency, cutoff, rows):
    if cutoff.tzinfo is None:
        raise ValueError("报告截止时间必须带时区")
    limit = int(cutoff.timestamp()*1000)
    valid = [r for r in rows if int(r["timestamp"]) <= limit]
    if len({r["trade_date"] for r in valid}) != len(valid):
        raise ValueError("重复交易日")
    base = {"symbol": symbol, "currency": currency,
            "report_cutoff": cutoff.isoformat(), "last_trade_date": None,
            "last_price": None, "status": "missing"}
    if not valid:
        return base
    row = max(valid, key=lambda r: int(r["timestamp"]))
    price = float(row["close"])
    if not isfinite(price) or price <= 0:
        raise ValueError("无效收盘价")
    base.update(last_trade_date=row["trade_date"], last_price=price,
                observed_timestamp=int(row["timestamp"]),
                status="last_observation_at_or_before_cutoff")
    return base

# 人工跨节样本：HK只到周四，US有周五；不是现实假日日历或真实价格。
cutoff = datetime(2024,1,6,12,tzinfo=timezone.utc)
def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp()*1000)
hk = [{"trade_date":"2024-01-04", "timestamp":ms("2024-01-04T08:00:00+00:00"), "close":300}]
us = [{"trade_date":"2024-01-05", "timestamp":ms("2024-01-05T21:00:00+00:00"), "close":180}]
a = report_line("00700.HK", "HKD", cutoff, hk)
b = report_line("AAPL.US", "USD", cutoff, us)
assert a["last_trade_date"] != b["last_trade_date"]
assert a["report_cutoff"] == b["report_cutoff"]
assert a["status"] == "last_observation_at_or_before_cutoff"
assert report_line("00700.HK", "HKD", cutoff, [])["status"] == "missing"
print(a, b, sep="\n")
```

函数没有按目标自然日创建新行情行，也没有把过时观测写成实时。它只选择截止前已有的最后记录。是否满足报告的最大陈旧期限，应由业务规则另外判断，例如“超过两场已开市会话仍无新值”；在没有核查日历之前，不应把自然日差直接等同于缺失交易日数。

##### 4. 使用真实接口时仍要保留原币与原日期

真实调用沿用同一个带时区的cutoff，分别查询两只标的。不复权适合此处展示观测价格；若改为其他复权方式，应把选择写进报告元数据，不能同一张价格表混合口径却不说明。

```python
from quantdash import QuantDash
# cutoff和report_line沿用上段；真实用途请设本次报告明确的带时区截止时刻。
with QuantDash() as qd:
    output = []
    for symbol, currency in [("00700.HK", "HKD"), ("AAPL.US", "USD")]:
        frame = qd.klines.get(symbol, period="1d", adjust="none", count=10,
            end_time=int(cutoff.timestamp()*1000), to_dataframe=True)
        # 仅在确认这些日线所属会话已经收盘后用于正式周报。
        rows = frame.to_dict("records") if not frame.empty else []
        output.append(report_line(symbol, currency, cutoff, rows))
for item in output:
    print(item)
```

示例读取QUANTDASH_API_KEY环境变量，未展示密钥。市场覆盖、历史权限和返回完整性需要账户实际验证。本例只支持将已确认结束的日线作为历史价格展示，不支持据此声称盘中实时推送或外汇换算。

在真实报告中，可以同时保存请求参数、实际返回条数、最后记录的日期、查询执行时刻与异常类型。若某代码空返回，保留missing，而不是借另一市场的日期或其他代码的值代替。若服务拒绝，应记录明确错误并中止该行核算，不把旧缓存无标识地当作本次查询成功。

##### 5. 周报展示应让日期差异可见

建议表格同时展示“目标报告截止”和“价格所属交易日”，在价格旁放原币单位。一个市场停在周四，另一个在周五，读者立即能看出估值并非同一交易时点。若需要共同日期比较，则另生成共同有效日期的对照表，且保留它与最新观测表的目的差异。

缺值与陈旧值也应分开。missing表示没有合格记录；last_observation_at_or_before_cutoff只是有最后历史观测，不能自动升级为fresh。休市、停牌和接口异常应由独立证据分辨，不要通过把所有空格向前填满来抹去原因。

对于跨节周，报告叙述可以写“港股价格观测截至某交易日，美股截至另一交易日”，而不是笼统说“两地周五收盘”。如果之后补齐更正，应保留原报告版本、补齐时点和调整说明，避免读者拿更新后的数据误当当时已知信息。

##### 6. FAQ

**Q：1. 为了图表连续，可以前向填充吗？**

**A：** 可以生成明确标识的估值展示序列，但填充后的行不是新增交易观测。必须保留原始交易日、填充标志及用途，不能标成当日真实收盘。

**Q：2. 日线没返回，就能判断市场休市吗？**

**A：** 不能。还可能是停牌、权限或数据缺失。休市判断需要独立核查过的日历或市场信息。

**Q：3. 同一截止时刻为什么不保证价格同时？**

**A：** 截止是查询上限，各市场会话、时区和实际返回不同。观测所属日期与时间必须逐行检查。

##### 7. 小结

跨市场周报要共享的是明确的报告边界，而不是伪造的统一价格日期。原币、实际交易日、观测时间戳和缺项状态一起展示，报告才有可以复核的时间含义。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=csdn)

---

<!-- article:2026-12-19_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第165行｜不会写量化代码？试试 Codex，让它帮你写策略

标题：用Codex学习量化研究：从接口合同到均线回测、参数与成本

摘要：保留完整学习路径与代码，明确下一开盘执行、预热、初始净值、组合缺项及模型不能替代的研究责任。

正文：

**一句话回答：** 用编码助手学习量化，可以先建立真实数据合同和最小回测，再逐步检查参数、组合与成本；代码生成降低实现负担，却不能代替研究审核。

##### 1. 先交代数据方法、字段与时点

传统学习路线要经过Python、pandas、市场基础、指标与回测，容易让有研究想法的人卡在实现细节。Codex可以协助把任务拆成函数、修复报错和整理项目，但前提是给它真实的接口结构，而不是让它猜一个可能不存在的方法。

下面是供人工审查和使用的项目说明文本，不是本文执行的模型调用。示例使用QuantDash客户端；安装命令、环境变量与代码标识应保持一致。Key只留在运行进程，不能连同真实凭据放进提示词或报错截图。




```text
研究数据客户端：QuantDash。依赖安装用pip install quantdash。
导入：from quantdash import QuantDash；初始化qd = QuantDash()。
Key从QUANTDASH_API_KEY环境读取，说明文档中只出现your-api-key占位符。
常用代码：600519.SH、000001.SZ、AAPL.US、00700.HK。
日线：qd.klines.get("600519.SH",period="1d",count=300,adjust="forward",to_dataframe=True)
批量：qd.klines.batch(["600519.SH","000001.SZ"],period="1d",count=300,adjust="forward",to_dataframe=True)
日内：qd.klines.intraday("600519.SH",period="1m",to_dataframe=True)
快照：qd.quotes.get(symbols=["600519.SH","000001.SZ"],to_dataframe=True)
集合：qd.quotes.get(universes="CN_Stock",to_dataframe=True)
五档：qd.depth.get("600519.SH")，返回价格量数组字典。
日线表有timestamp、trade_date、trade_time、OHLC、volume、amount、symbol、name。
批量日线DataFrame模式实际为symbol到DataFrame的字典，不是单表。
接口签名不证明当前账户权限；分钟历史与今日intraday不能混称。
所有信号注明信息可得时刻，仓位注明执行时刻，收益注明对应区间。
输出累计/年化收益、回撤、Sharpe并解释统计口径，完整保存明细。
函数化组织，先静态核查，再由用户决定实际执行，禁止伪造运行结果。
```



文档入口保留在文末参考。日线、快照、五档返回不同结构，不能让编码助手把它们都当对象属性。DataFrame中的amount在某些原始缺字段情况下会被客户端填零，若金额是研究核心，应检查原始响应，而不是把零当作已证明无成交。

##### 2. 最小回测先讲执行关系，再画净值

初始任务保持600519.SH、800根前复权日K、20与60日均线。不要要求“年化30%、回撤5%”这样的目标结果，否则容易诱导反复挑参数。先要求一份能说明信号与收益时间关系的研究对象。




```text
请实现600519.SH双均线研究：读取800根前复权日K，计算20/60均线。
长均线预热完成前不评价。收盘产生信号，下一开盘执行，持有到再下一开盘。
保留空仓状态和首笔换手，说明终点是否强制平仓。
输出累计、252区间近似年化、最大回撤、未减无风险的Sharpe。
同时绘制同区间买入持有参考，保存ma_strategy.png及逐行CSV。
不要报告未执行的成绩；数据空、日期重、价格非正和样本不足应明确报错。
```



下面是一份完整的研究骨架。选用下一开盘到下一开盘区间，是为了让收盘信号不获得此前收益。复权开盘价并非真实成交报价，示例暂未处理停牌、涨跌停、成交量约束和现金分红；输出用于核查流程，不是实盘收益承诺。



```python
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from quantdash import QuantDash

def metrics(returns):
    if returns.empty or not np.isfinite(returns).all() or (returns<=-1).any():
        raise ValueError("收益序列无效")
    equity = (1+returns).cumprod()
    total = float(equity.iloc[-1]-1)
    peak = equity.cummax().clip(lower=1.0)
    std = returns.std(ddof=1)
    return {"total_return":total,"annual_return":float((1+total)**(252/len(returns))-1),
            "max_drawdown":float((equity/peak-1).min()),
            "sharpe":None if len(returns)<2 or not np.isfinite(std) or std==0
                      else float(returns.mean()/std*np.sqrt(252))}

def evaluate(bars,short_window=20,long_window=60,fee=0.0,slippage=0.0):
    if not 1<=short_window<long_window or fee<0 or slippage<0:
        raise ValueError("参数无效")
    df = bars.sort_values("timestamp").reset_index(drop=True).copy()
    if len(df)<long_window+2 or df["trade_date"].duplicated().any():
        raise ValueError("日期重复或样本不足")
    for field in ["open","close"]:
        df[field] = pd.to_numeric(df[field],errors="coerce")
        if not np.isfinite(df[field]).all() or (df[field]<=0).any():
            raise ValueError("价格无效")
    df["ma_short"] = df["close"].rolling(short_window).mean()
    df["ma_long"] = df["close"].rolling(long_window).mean()
    df["signal"] = (df["ma_short"]>df["ma_long"]).astype(float).where(df["ma_long"].notna())
    df["position"] = df["signal"].shift(1)
    df["asset_ret"] = df["open"].shift(-1)/df["open"]-1
    df = df.dropna(subset=["position","asset_ret"]).copy()
    df["turnover"] = (df["position"]-df["position"].shift(1).fillna(0)).abs()
    df["gross_ret"] = df["position"]*df["asset_ret"]
    df["cost"] = df["turnover"]*(fee+slippage)
    df["strategy_ret"] = df["gross_ret"]-df["cost"]
    df["equity"] = (1+df["strategy_ret"]).cumprod()
    df["buy_hold"] = (1+df["asset_ret"]).cumprod()
    return df,metrics(df["strategy_ret"])

def run_backtest(symbol):
    with QuantDash() as qd:
        bars = qd.klines.get(symbol,period="1d",count=800,adjust="forward",to_dataframe=True)
    return evaluate(bars)

# 实际运行前请冻结截止时间并确认末根会话已经结束；此处不输出预设成绩。
# df, report = run_backtest("600519.SH")
# print(report)
# df.to_csv("ma_strategy.csv",index=False)
# ax = df.set_index("trade_date")[["equity","buy_hold"]].plot(figsize=(10,5))
# ax.figure.tight_layout(); ax.figure.savefig("ma_strategy.png",dpi=160)
# plt.close(ax.figure)
```



初始资金按1计算，不能用已经扣过首笔成本的首行净值作分母，否则会抹去最早损失。回撤峰值同样包含初始1。买入持有参考与策略采用相同评价区间，比较是否计成本也须另外说明。终点未强制退出，不能称作完整清仓账户核算。

##### 3. 参数扫描保存全表，避免只展示冠军

短窗口保留[5,10,20,30]，长窗口[40,60,120,250]，要求短小于长。不同长窗口预热不同，公平比较时应在统一评价区间上计算；不能让较长预热自动避开不利行情，然后直接比较全年指标。




```text
请扫描short=[5,10,20,30]与long=[40,60,120,250]，只接受short<long。
所有参数用同一冻结输入与共同可评价日期，完整输出收益、年化、回撤与Sharpe。
保留失败和不足样本，不只输出最佳组合；Sharpe为空的项不要伪造排序优势。
记录训练/验证窗口，不能在全样本选最优后把同样结果称为样本外表现。
```



参数稳定区间比孤立冠军更值得进一步核查，但相邻参数都好也不证明未来有效。17/43一组突出而周边差，或10/60、20/60、20/120较接近，都只能作为后续研究线索，不能直接推导收益保证。全表、固定窗口与版本记录有助于看清筛选过程。

可以让助手实现扫描，再要求逐行说明哪个输入进入哪个区间。研究者仍应核查指标和样本选择，不能把“模型自查过”当作独立验证。

##### 4. 扩展股票池前先确定组合合同

五只示例股票保持600519.SH、000001.SZ、601318.SH、600000.SH、000858.SZ。批量取800根前复权日线后，对每只使用同一evaluate；请求列表要逐项核对，不因为返回字典没有某个键就忽略那只股票。




```python
symbols = ["600519.SH","000001.SZ","601318.SH","600000.SH","000858.SZ"]
with QuantDash() as qd:
    dfs = qd.klines.batch(symbols,period="1d",count=800,adjust="forward",
                          to_dataframe=True,show_progress=True)
reports, details = [], {}
for symbol in symbols:
    bars = dfs.get(symbol)
    if bars is None or bars.empty:
        reports.append({"symbol":symbol,"status":"missing"})
        continue
    try:
        detail,report = evaluate(bars)
        details[symbol] = detail
        reports.append({"symbol":symbol,"status":"evaluated",**report})
    except ValueError as exc:
        reports.append({"symbol":symbol,"status":"invalid","error_type":type(exc).__name__})
print(pd.DataFrame(reports))
```



组合要求“每天持有signal=1的股票，平均分配仓位”还不够完整。应明确在下一开盘按前收盘可知信号分配，活跃数为零时持有现金；停牌或缺开盘不能静默移除再重算成可成交组合。若选择只在所有必需资产都有区间价格的日期评价，就需披露删去了哪些日期。

日期对齐应连同区间起止一起检查：同叫trade_date的一行可能对应不同会话，不能把缺失收益填零后说没有风险。组合成本按权重变化总绝对值计算，不能简单平均单资产进出费用来代表每日再平衡成本。




```text
请扩展为等权活跃股票组合：前收盘signal决定下一开盘权重，活跃数为0则现金。
逐代码保存区间起点与终点，核对trade_date及实际会话；缺必要价格时停止该段并列缺项。
组合交易成本按各资产权重相对漂移前权重的变动核算，明确再平衡时刻。
输出单资产表、组合逐日权重/收益/成本及净值图；不要把缺失值直接填0。
随后独立审查未来信息、日期错位、重复收益和停牌假设，解释每项修订。
```



##### 5. 成本与滑点要进入执行区间

单边手续费0.0003、滑点0.0002沿用为教学参数。单资产换手为当前执行仓位与上一执行仓位之差的绝对值，首笔与现金0比较。不要在已经shift生成的position上不加解释再shift一次，造成信号延后两天。




```python
# bars为同一份已冻结、已检查的单资产日线。
def compare_costs(bars):
    gross,mg = evaluate(bars,20,60,fee=0,slippage=0)
    net,mn = evaluate(bars,20,60,fee=0.0003,slippage=0.0002)
    if not gross["trade_date"].equals(net["trade_date"]):
        raise ValueError("成本比较区间不同")
    return pd.DataFrame([{"case":"gross",**mg},{"case":"net",**mn}]),net
```



加入这两项仍不是完整成交模拟。真实税费可能依市场、方向和账户而变，滑点也不恒定；不能说扣了固定成本就已经接近真实交易到可忽略其他差异。

| 研究纪律 | 主要作用 | 还应检查 |
| --- | --- | --- |
| 信号延后执行 | 避免使用当时未知信息 | 时点和收益区间是否一致 |
| 明确成本 | 避免无成本高估 | 首笔、退出、再平衡与税费 |
| 多标的 | 观察单股偶然性 | 历史成员与选择偏差 |
| 参数全表 | 暴露敏感性 | 训练验证隔离 |
| 完整指标 | 避免只看收益 | 样本长度与基准 |

##### 6. 从回测过渡到盘中观察

盘中任务可以读取CN_Stock快照，计算(last_price-prev_close)/prev_close，再分别看涨幅前20、跌幅前20与量前20。扩展change_pct字段若未确认单位，不应优先混用；分母非正、缺数与时间戳异常必须过滤并记录。




```text
请编写只读盘中观察脚本：qd.quotes.get(universes="CN_Stock",to_dataframe=True)。
涨跌幅统一按last_price/prev_close-1计算，小数内部运算，显示时转百分数。
核对非正分母、缺项、重复代码与timestamp，输出本次有效记录数。
涨跌榜各20、成交量字段前20；60秒间隔、明确最大轮数、异常脱敏记录。
遇401/403停止该账户，不自动改Key或来源；限流与网络错误按有限退避策略处理。
增加观察条件：涨幅>3%且volume高于本次80%分位，仅打印ALERT。
说明这是横截面筛选，不代表该股较自身历史放量，更不是买入建议。
```



如果要做持续后台任务、消息通知或自动交易，需要另外的明确授权与工程设计。本教程只提供研究文本和代码，不创建任务，不联系任何服务，也不承诺盘中数据延迟。把历史结果转为实时观察，是另一条需要独立验证的资料路径。

##### 7. 可复用提示模板要让假设可见

与其只说“帮我写策略”，不如填齐市场、代码、频率、长度、复权、截止、信号时点和执行假设。下面模板保留从研究问题到实现要求的完整路径，同时不把“可运行”当成已运行。




```text
我想研究：[例如突破20日新高后观察5个交易区间]，不是预设盈利目标。
数据：QuantDash；市场[CN/US/HK]；代码[明确后缀列表]；周期[1d/1m/5m]。
窗口：[明确起止与时区，或count=800并冻结截止]；复权[forward/none]。
请先核对权限、字段、单位、实际日期和所需预热，不足时列缺项。
信号：[何时可得]；执行：[下一可交易开盘等明确假设]；收益：[对应区间]。
成本：单边fee=0.0003，另列slippage=0.0002及未模拟部分。
输出：完整累计/年化/回撤/Sharpe、逐行CSV、净值图和参数版本。
实现：pandas、函数拆分、静态检查，运行由用户决定；报错先隐藏密钥。
不得伪造测试、行情、权限或收益；回测不当作未来预测。
```



##### 8. AI不能替代的六项判断

策略逻辑是否有经济含义，需要研究者结合市场机制判断。收益是否集中在少数极端样本，需要保留分期和逐笔证据。参数是否过拟合，需要明确选择过程与样本外设计，而不是让模型换个参数继续调。

回撤是否可接受是资金与风险约束问题，不能由一句“最大回撤较小”代替。交易频率是否被成本侵蚀，需要真实的换手与费用模型。数据频率与执行频率是否匹配，则要从每个信号可得时刻一直检查到成交假设。

编码助手可以降低实现门槛，但不会取消这些责任。即便所有脚本语法通过，也不能证明样本选择、市场覆盖与执行条件成立。没有实际运行记录时，只能说给出了实现方案，不能说已经跑出某条收益曲线。

##### 9. 小结

先让最小研究对象的输入、时点和产物可核查，再扩大参数与股票池。数据客户端提供读取合同，编码助手协助实现，研究者负责证据与风险；这条路径可以帮助学习，但不会把量化变成一键获得收益。

##### 10. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=average&utm_source=tencent)

---

### 第2篇 · 15:00

<!-- article:2026-12-19_1500_D_csdn -->
#### CSDN

来源：Sheet2 第215行｜AI 写股票分析摘要前，怎样让每个价格都能追到原始字段？

标题：行情摘要怎样逐句核证：价格字段、证据ID与截止时间绑定

摘要：用两只虚构股票和一份不完整响应建立事实集，验证器同时核身份、字段和值，能拒绝交换价格的错误摘要。

正文：

**一句话回答：** 行情摘要应把最新价、昨收与历史日线分别登记成有字段、代码、观测时刻和口径的事实，再核对每句引用的值，而不只检查引用ID是否存在。

##### 1. 价格名称相近，含义却不能互换

quotes里的last_price是快照最新价，prev_close是其昨收字段；klines的close属于某根历史K线，另有trade_date和请求的复权口径。多只股票同时进入上下文后，模型可能把甲的最新价写成乙的昨收，即使句尾挂着一个真实ID，也不能保证内容正确。

这里建立的是自写证据层与受限摘要渲染器，不是QuantDash官方AI分析接口。所有例子只用于研究资料整理，不提供投资建议。缺字段就保持缺项，不能用其他价格列补成完整故事。

##### 2. 每条事实要绑定哪些维度

证据ID需要能区分symbol、来源类型、字段和观测时刻，日线还应绑定adjust。请求截止是资料可进入报告的上限，不等于行情观测时点；两者必须分列。若快照是在截止后获取，不应倒填进早先的报告。

| 来源 | 事实字段 | 必须保留的标签 |
| --- | --- | --- |
| quotes.get | last_price | symbol、timestamp、快照类型 |
| quotes.get | prev_close | 同一快照身份与时间 |
| klines.get | close | trade_date、timestamp、adjust |
| 应用元数据 | cutoff_timestamp | 这份报告接受资料的截止 |
| 缺项清单 | missing | 哪一字段没有证据 |

返回字段也不能自动证明实时性。日线时间戳不保证该会话已经结束，快照存在不保证满足读者的新鲜度要求。正式报告应在证据层之外验证市场状态、重复代码与重复交易日。

##### 3. 双样本完整代码：交换价格仍会失败

下面两个股票代码仅作为标识，价格101、99、98与205都是虚构数字。第二份样本故意缺昨收和日线，missing会明确保留。随后交换两只股票的最新价，ID没有改变，验证器依然会因值与原事实不匹配而拒绝。

```python
from math import isfinite
from copy import deepcopy

def facts_from(symbol, quote, daily, adjust, cutoff):
    facts, missing = {}, []
    def put(kind, field, value, observed, trade_date=None):
        evidence_id = f"{symbol}:{kind}:{field}:{observed}:{adjust if kind=='daily' else 'snapshot'}"
        facts[evidence_id] = {"id":evidence_id,"symbol":symbol,"kind":kind,
            "field":field,"value":float(value),"observed_timestamp":observed,
            "cutoff_timestamp":cutoff,"trade_date":trade_date,
            "adjust":adjust if kind == "daily" else None}
    for field in ("last_price", "prev_close"):
        if (quote and quote.get("symbol")==symbol and type(quote.get("timestamp")) is int
            and quote["timestamp"]<=cutoff and quote.get(field) is not None
            and isfinite(float(quote[field])) and float(quote[field])>0):
            put("snapshot",field,quote[field],quote["timestamp"])
        else:
            missing.append("snapshot."+field)
    if (daily and daily.get("symbol")==symbol and daily.get("trade_date")
        and type(daily.get("timestamp")) is int and daily["timestamp"]<=cutoff
        and daily.get("close") is not None and isfinite(float(daily["close"]))
        and float(daily["close"])>0):
        put("daily","close",daily["close"],daily["timestamp"],daily["trade_date"])
    else:
        missing.append("daily.close")
    return facts, missing

def verify(statements, facts):
    # 自由文本先转成受限结构；只能由下方render生成事实句。
    for item in statements:
        fact = facts.get(item["evidence_id"])
        if fact is None:
            raise ValueError("unknown_evidence_id")
        for key in ("symbol","kind","field","value","observed_timestamp",
                    "cutoff_timestamp","trade_date","adjust"):
            if item.get(key) != fact[key]:
                raise ValueError("fact_mismatch:"+key)
    return True

def statement(fact):
    return {"evidence_id":fact["id"], **{k:v for k,v in fact.items() if k!="id"}}
def render(items, facts):
    verify(items, facts)
    return [f"{x['symbol']} {x['kind']}.{x['field']}={x['value']} "
            f"观测毫秒={x['observed_timestamp']} 日线日期={x['trade_date']} "
            f"复权={x['adjust']} [{x['evidence_id']}]" for x in items]

# 两只股票、两类价格，均为人工输入；B快照缺prev_close，日线为空。
a, ma = facts_from("600519.SH",{"symbol":"600519.SH","timestamp":1000,
    "last_price":101,"prev_close":99}, {"symbol":"600519.SH","timestamp":900,
    "trade_date":"2024-01-05","close":98}, "none", 1100)
b, mb = facts_from("00700.HK",{"symbol":"00700.HK","timestamp":1000,
    "last_price":205}, None, "none", 1100)
facts = {**a,**b}; items = [statement(x) for x in facts.values()]
assert "snapshot.prev_close" in mb and "daily.close" in mb
assert verify(items, facts)
bad = deepcopy(items)
i = next(i for i,x in enumerate(bad) if x["symbol"]=="600519.SH" and x["field"]=="last_price")
j = next(i for i,x in enumerate(bad) if x["symbol"]=="00700.HK")
bad[i]["value"],bad[j]["value"] = bad[j]["value"],bad[i]["value"]
try:
    verify(bad,facts)
    raise AssertionError("交换价格本应被拒绝")
except ValueError as exc:
    assert str(exc)=="fact_mismatch:value"
print(*render(items,facts),sep="\n")
print({"600519.SH":ma,"00700.HK":mb})
```

验证不仅看ID存在，还逐项比较代码、类型、字段、数值、时间戳、日期与复权。render只从已经通过的结构生成固定事实句。任意自由文本不能绕过这层验证直接发布，否则模型仍可能在合法引用旁添加未被核实的价格或因果解释。

如果要加入涨跌幅，先定义来自哪些事实、公式和分母约束，再建立派生事实ID。不能在这套只验证原始价格的结构上，声称已经校验所有自然语言结论。技术指标、归因与建议各需独立证据规则。

##### 4. 真实接口接入时分开读取、分开入账

QuantDash快照原始结果是列表，日线DataFrame含trade_date与close。adjust是请求口径，应作为自己的查询元数据保存，不假定每条返回行都自带该字段。Key通过QUANTDASH_API_KEY读取，不进入证据文本。

```python
from quantdash import QuantDash
from datetime import datetime, timezone
# 截止时间明确；快照与历史日线分别建事实，不把实时快照冒充历史观测。
cutoff = int(datetime.now(timezone.utc).timestamp()*1000)
with QuantDash() as qd:
    quotes = qd.quotes.get(symbols=["600519.SH","00700.HK"])
    frame = qd.klines.get("600519.SH",period="1d",count=10,adjust="none",
        end_time=cutoff,to_dataframe=True)
# 快照发生在cutoff之后会被facts_from拒收；正式报告应在取数完成后固定
# 自己的证据截止，并核对会话是否结束、日线是否最终形成。
quote_by_symbol = {q["symbol"]:q for q in quotes}
daily = frame.sort_values("timestamp").iloc[-1].to_dict() if not frame.empty else None
facts, missing = facts_from("600519.SH",quote_by_symbol.get("600519.SH"),
                            daily,"none",cutoff)
print({"facts":facts,"missing":missing})
```

示例在请求前固定cutoff，所以若之后返回的快照时间戳晚于cutoff，函数会把它列为缺项，这是有意保守处理。实际报告可以在取数完成后固定资料截止，但不能声称这些晚到信息在更早时点已经可知。历史回放与当前快照不能随意混合。

接入前还要核对账户覆盖和字段单位。没有当前市场权限时，不能靠文章里的接口签名生成模拟行情冒充真实响应。所有异常应保留明确类别，且避免把请求头或密钥记录到模型可见的日志中。

##### 5. 将回答范围限定在证据能支持的地方

一条报价事实只能支持对应代码、字段和时间的数值句，不足以证明公司变好、资金流入或未来收益。摘要可以指出缺项和观测差异，不能用“因此值得买入”把价格整理扩展成未经检验的结论。

应用应保存事实集版本与摘要使用的ID列表。若后续更正数据，应形成新版本并重验摘要，不直接改掉旧事实的值却保留旧审核结果。这样读者才能区分当时的证据与后来补全的资料。

若需要更自由的措辞，可以先生成结构化陈述，再由确定性模板输出；自由解释则单独审核。本文验证器不支持自动证明任意文本中的所有主张，也不声称已经完成语义理解的全部工作。

##### 6. FAQ

**Q：1. 引用ID存在，为什么还要核对数值？**

**A：** 模型可能引用甲股票的ID却写乙股票的价格。ID只证明有这条记录，字段、身份与值的绑定才证明引用正确。

**Q：2. 昨收缺了，可以用日线最后收盘替代吗？**

**A：** 不能无说明替代。日线日期、复权和快照的昨收定义可能不同，缺项应保留，另行核实后才能创建新的派生关系。

**Q：3. 验证器通过就能生成投资建议吗？**

**A：** 不能。此处只验证受限价格事实，不验证因果、预测或交易结论；研究摘要应停在证据支持的范围。

##### 7. 小结

让价格摘要可信，靠的是事实与句子之间可以逐项复核的绑定。价格类型、代码、日期与口径都不能省略，缺证据就不补写数值。

##### 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)

---

<!-- article:2026-12-19_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第169行｜Python 实现 A 股全市场涨跌幅排行和强势股自动筛选

标题：Python全市场扫描：涨跌榜、金额筛选与涨停口径如何分开

摘要：实现完整快照排行、金额条件、ETF、概览、组合筛选和有界轮询，逐项说明缺值、单位和规则依据。

正文：

**一句话回答：** 全市场扫描可用快照与pandas实现排行和组合条件，但真实涨停、历史放量及行业强弱都需要额外口径，不能由单次涨幅和金额直接推断。

##### 1. 扫描范围先限定为本次有效快照

盘中观察和盘后复盘常问：哪些代码涨跌靠前、多少达到某个涨幅、成交额较大且上涨的有多少、ETF哪些涨幅较高。Python的价值在于让条件与结果可追溯，不是把一次排序变成买卖信号。

市场集合可能有缺项、延迟和无效字段。本文保留返回数量、过滤数量与观测时戳，统计仅描述本次有效样本。没有完整性证据时，不将它称为所有上市证券的实时全覆盖，也不输出虚构的当前名单。

##### 2. 获取并规范化行情字段

QuantDash的quotes.get可按CN_Stock查询，Key从QUANTDASH_API_KEY读取。DataFrame含symbol、last_price、prev_close、OHLC、volume、amount和timestamp等字段，扩展字段可有ext.name。ext.change_pct单位未在此确认，统一自行计算小数涨跌幅。




```python
import time
import datetime as dt
import numpy as np
import pandas as pd
from quantdash import QuantDash
qd = QuantDash()
AMOUNT_UNIT_CONFIRMED_CNY = False  # 只有独立确认该范围amount单位后才能改为True。

def normalize(raw):
    columns = ["symbol","last_price","prev_close","volume","amount","timestamp"]
    if raw.empty:
        raise ValueError("快照为空")
    if not set(columns).issubset(raw.columns) or raw["symbol"].duplicated().any():
        raise ValueError("字段不足或代码重复")
    x = raw.copy()
    for field in columns[1:]:
        x[field] = pd.to_numeric(x[field],errors="coerce")
    price_ok = np.isfinite(x[["last_price","prev_close","timestamp"]]).all(axis=1)
    price_ok &= (x["last_price"]>0)&(x["prev_close"]>0)
    invalid_count = int((~price_ok).sum())
    x = x.loc[price_ok].copy()
    if x.empty:
        raise ValueError("没有有效价格")
    x["change_fraction"] = x["last_price"]/x["prev_close"]-1
    x["name_checked"] = x.get("ext.name",pd.Series(index=x.index,dtype="string")).fillna("")
    x["age_seconds"] = time.time()-x["timestamp"]/1000
    return x,{"raw_rows":len(raw),"valid_rows":len(x),"invalid_price_rows":invalid_count}

raw = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
df,quality = normalize(raw)
print(quality,raw.columns.tolist())
print("observed_timestamp_range",df["timestamp"].min(),df["timestamp"].max())
```



金额缺失不应阻止基本价格排行，但金额相关功能必须另外检查有效性。观测年龄不是服务延迟承诺，非交易时段可能自然较旧；未来时戳或很旧记录需进一步排查，不可无标记混入同期观察。

##### 3. 涨跌幅排行统一在显示层转百分数

涨幅前20与跌幅前20使用同一change_fraction。名称空时保留空白，不能靠模型补全。格式采用普通宽度，不使用可能造成显示或格式解析差异的全角填充字符。




```python
def print_rank(view,title):
    print(title)
    for _,row in view.iterrows():
        print(f"{row['symbol']:<12} {str(row['name_checked']):<12} "
              f"{row['last_price']:>10.2f} {row['change_fraction']:+.2%} "
              f"timestamp={int(row['timestamp'])}")

top_gainers = df.nlargest(20,"change_fraction")
top_losers = df.nsmallest(20,"change_fraction")
print_rank(top_gainers,"有效样本涨幅Top20")
print_rank(top_losers,"有效样本跌幅Top20")
```



如果只有十条有效记录，Top20就只有十条，不能用缺失标的补满榜单。不同快照观测时点不一致时，榜单应披露时间范围；排序本身不能消除非同期问题。

##### 4. 涨幅阈值与真实涨停分开输出

9.9%可以作接近10%的粗阈值，创业板或科创板代码前缀也能作粗分组，但不等于严格涨停判定。风险警示、上市初期、特殊状态、最小价格单位与当日规则都可能改变条件。不能统一将主板10%、其他20%的近似写成所有证券的完整制度。

先保留粗筛，再提供一个只接受独立核实的当日涨停价与tick的核验函数。没有规则就返回unknown，不让代码前缀替代规则证据。




```python
near_ten = df[df["change_fraction"]>=0.099]
print("涨幅至少9.9%的候选",len(near_ten))

def heuristic_board(symbol):
    code = symbol.split(".")[0]
    if code.startswith("688"): return "科创板前缀候选"
    if code.startswith("3"): return "创业板前缀候选"
    return "其他前缀候选"

def coarse_threshold(row):
    code = row["symbol"].split(".")[0]
    return row["change_fraction"] >= (0.199 if code.startswith(("3","688")) else 0.099)
print("10%/20%粗阈值候选",int(df.apply(coarse_threshold,axis=1).sum()))
for _,row in near_ten.iterrows():
    print(heuristic_board(row["symbol"]),row["symbol"],f"{row['change_fraction']:+.2%}")

def verified_limit_status(row,rules,trade_date):
    # rules由读者独立核实并输入，非本例行情API自动产生。
    rule = rules.get(row["symbol"])
    if not rule or rule.get("trade_date")!=trade_date:
        return "unknown"
    observed_day = pd.Timestamp(int(row["timestamp"]),unit="ms",tz="UTC").tz_convert("Asia/Shanghai").strftime("%Y-%m-%d")
    if observed_day!=trade_date:
        return "unknown"
    limit,tick = float(rule["limit_up"]),float(rule["tick_size"])
    if not np.isfinite(limit) or not np.isfinite(tick) or limit<=0 or tick<=0:
        return "unknown"
    return "at_limit_price" if abs(float(row["last_price"])-limit)<tick/2 else "not_at_limit_price"
# 即使价格在涨停价，也不自动证明封单状态或可成交性。
```



真实核验还要保证row观测日就是规则的当日，且证券身份、价格口径一致。此函数仅展示输入规则后的价格比较，不解决封板持续时间、盘口排队与成交容量，不能把at_limit_price写成可以买到或一定封住。

##### 5. 高金额上涨筛选保留单位前提

条件仍为amount>5e8、涨幅>3%；可另研究10亿元与5%等阈值，但先说明单位和目的。横截面金额大不等于自身历史放量，也不能仅凭此断言有资金净流入。




```python
def amount_frame(frame):
    if not AMOUNT_UNIT_CONFIRMED_CNY:
        raise ValueError("amount人民币元单位未确认")
    amount = frame["amount"]
    good = np.isfinite(amount)&(amount>=0)
    result = frame.loc[good].copy()
    if result.empty:
        raise ValueError("没有有效金额")
    return result

if AMOUNT_UNIT_CONFIRMED_CNY:
    money = amount_frame(df)
    strong = money[(money["amount"]>5e8)&(money["change_fraction"]>0.03)]
    strong = strong.sort_values("change_fraction",ascending=False)
    print("高金额上涨候选",len(strong))
    for _,row in strong.head(20).iterrows():
        print(row["symbol"],row["name_checked"],f"{row['change_fraction']:+.2%}",
              f"金额{row['amount']/1e8:.1f}亿元")
else:
    print("跳过金额阈值：单位未核实")
```



若研究真正的量增，应引入该股历史同类会话、可比时段和一致量单位，考虑日内累计量与分钟增量的区别。单次快照不包含这个完整基线。

##### 6. 成交额排行与ETF观察各自说明范围

金额排行仍取20，只在单位已确认时启用。ETF排行取15，但ETF名称不能自动代表行业分类：跨行业、跨市场、商品或债券ETF可能混在集合里，行业强弱需独立分类映射。




```python
if AMOUNT_UNIT_CONFIRMED_CNY:
    top_amount = amount_frame(df).nlargest(20,"amount")
    for _,row in top_amount.iterrows():
        print(row["symbol"],row["name_checked"],f"金额{row['amount']/1e8:.1f}亿元",
              f"涨跌{row['change_fraction']:+.2%}")

etf_raw = qd.quotes.get(universes="CN_ETF",to_dataframe=True)
etf,etf_quality = normalize(etf_raw)
print(etf_quality)
top_etf = etf.nlargest(15,"change_fraction")
print_rank(top_etf,"ETF有效样本涨幅Top15，非自动行业榜")
```



ETF与股票金额单位若不同，不应沿用股票确认开关。这里只打印ETF价格排行，金额统计另核。涨幅靠前也不意味着板块未来更强，只描述当前有效快照。

##### 7. 市场概览要有分母与缺项

上涨、下跌、平盘的分母采用清理后的有效样本，另显示raw_rows和过滤量。平均值与中位数按同一小数序列计算。正负9.9%保留为阈值统计，避免误写成全部涨跌停家数。




```python
def overview(frame):
    if frame.empty:
        raise ValueError("有效样本为空")
    change = frame["change_fraction"]
    n = len(frame)
    result = {"valid_rows":n,"up":int((change>0).sum()),
        "down":int((change<0).sum()),"flat":int((change==0).sum()),
        "up_fraction":float((change>0).sum()/n),"down_fraction":float((change<0).sum()/n),
        "mean_change_fraction":float(change.mean()),"median_change_fraction":float(change.median()),
        "above_9_9_percent":int((change>=0.099).sum()),
        "below_minus_9_9_percent":int((change<=-0.099).sum())}
    if AMOUNT_UNIT_CONFIRMED_CNY:
        money = amount_frame(frame)
        result.update(valid_amount_rows=len(money),amount_cny_trillion=float(money["amount"].sum()/1e12))
    return result
print({"quality":quality,"overview":overview(df)})
```



不同观测时刻和缺失会影响概览，平均涨幅也不等于按市值加权的指数收益。全市场金额称谓需要范围和重复核验，本文输出的是有效样本金额，不作市场官方统计。

##### 8. 三类组合筛选不能偷偷扩大含义

第一类保留金额高于80%分位且涨幅>2%。这是活跃上涨条件，不是换手率；换手率需要成交量与流通股等资料的单位及日期一致，不能靠金额分位替代。

第二类按名称中的ST标签作文本排除，并明确名称为空的记录不应被自动认定正常。若要排除上市不足60天，需要独立的上市日期元数据和报告日，下面把缺日期保留为未知，不声称仅靠名字已排除新股。

第三类保留涨幅5%到9.9%的区间，名称也改成实际区间，不写成所有板块“接近涨停未封板”。




```python
if AMOUNT_UNIT_CONFIRMED_CNY:
    money = amount_frame(df)
    q80 = money["amount"].quantile(0.8)
    selected = money[(money["amount"]>q80)&(money["change_fraction"]>0.02)]
    print("金额80分位且涨幅大于2%",len(selected))
name_known = df["name_checked"].str.len()>0
not_st = ~df["name_checked"].str.contains("ST",case=False,na=False)
filtered = df[name_known & not_st].copy()
print("名称已知且未含ST文本",len(filtered),"名称未知",int((~name_known).sum()))

# listing_dates由已核实的元数据提供；如使用instruments扩展listing_date，
# 应验证实际字段是否存在及格式，不从代码猜日期。
def listing_status(symbol,listing_dates,report_date):
    text = listing_dates.get(symbol)
    if not text: return "unknown"
    try:
        age = (dt.date.fromisoformat(report_date)-dt.date.fromisoformat(text)).days
    except (TypeError,ValueError):
        return "unknown"
    return "at_least_60_calendar_days" if age>=60 else "new_or_invalid_date"
near_interval = df[(df["change_fraction"]>=0.05)&(df["change_fraction"]<0.099)]
print("涨幅[5%,9.9%)区间",len(near_interval))
```



60天在这里是自然日定义；若需求是60个交易日，必须使用已核实会话表重算，不能静默混用。排除规则应保存版本和缺项，尤其要避免把今天的名称或上市状态倒用到历史样本。

##### 9. 有界轮询只是代码示例，不是创建日程

保留30秒扫描间隔，增加有限轮数、耗时扣除和权限错误停止。日志只显示错误类别和状态，不打印Key或服务器完整正文。交易时段应由独立会话资料决定，不能只看本机周一到周五。




```python
def market_scan():
    raw = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
    frame,quality = normalize(raw)
    summary = overview(frame)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    print({"queried_at":now,"quality":quality,"summary":summary})
    return frame

def scan_rounds(rounds=3,interval=30):
    if rounds<=0 or interval<=0:
        raise ValueError("轮数与间隔必须为正")
    for i in range(rounds):
        started = time.monotonic()
        try:
            market_scan()
        except Exception as exc:
            code = getattr(exc,"status_code",None)
            print({"status":"failed","error_type":type(exc).__name__,"http_status":code})
            if code in (401,403):
                break
        if i+1<rounds:
            time.sleep(max(0,interval-(time.monotonic()-started)))
# 实际运行由用户决定，本文不执行轮询、不创建系统任务。
# try: scan_rounds(rounds=3,interval=30)
# finally: qd.close()
```



临时错误的重试、429退避和持久断点需要在正式任务里另外设计；失败轮次不冒充空市场，也不把上次成功数据标作本轮新观测。定期保存原始快照和请求元数据，才能在之后复盘每个筛选条件。

##### 10. 小结

这套扫描保留涨跌排行、粗阈值、金额条件、ETF、市场概览和组合筛选。真正重要的边界是：涨幅阈值不等于涨停制度，横截面量大不等于自身放量，ETF排行不等于行业映射。完整输入、单位和时点核验后，pandas结果才有明确可解释的含义。

##### 11. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=volume&utm_source=tencent)

---
