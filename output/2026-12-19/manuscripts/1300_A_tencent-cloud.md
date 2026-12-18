# 个人量化研究工作台：冻结数据、分离信号并保存每次实验

**一句话回答：** 个人量化工作台应把取数、信号、执行假设、参数与实验产物分开，并为每次研究留下可以复查的输入和代码版本。

## 1. 先解决实验无法追溯的问题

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

## 2. 数据层：固定查询口径并校验缓存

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

## 3. 策略层：只产生信号，不提前计算收益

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

## 4. 回测层：下一开盘执行与初始资金基准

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

## 5. 配置层：同一参数可以重新运行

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

## 6. 报告层：唯一实验目录避免覆盖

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

## 7. Codex可以协助哪些明确任务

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



## 8. 长期项目说明应写清数据合同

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



## 9. 命令行闭环稳定后再做界面

| 扩展方向 | 输入与实现思路 | 额外需要核验 |
| --- | --- | --- |
| 参数面板 | Streamlit读取配置表单 | 参数验证与任务隔离 |
| 图表展示 | 净值、回撤、持仓明细 | 时间标签与初始资金 |
| 实验列表 | reports/runs逐目录读取 | 版本与来源能否追溯 |
| 盘中监控 | 独立快照查询与时戳检查 | 频率、权限和陈旧数据 |
| 研究摘要 | 仅引用metrics与明细事实 | 禁止虚构归因和交易建议 |

工作台的闭环是提出问题、冻结输入、生成信号、按明确时点评价、保存结果、复核后继续迭代。界面不应隐藏失败记录或使不同口径结果看似可以直接比较。没有执行日志时，本文不报告速度、收益或运行成功率。

## 10. 小结

量化研究环境的价值在于把每次实验变成可追溯对象。数据客户端负责获取资料，编码助手可以协助实现和审查，研究者仍负责假设、版本、风险与结论。先让一次实验的来龙去脉清楚，再增加策略与界面。

## 11. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=strategy&utm_source=tencent)
