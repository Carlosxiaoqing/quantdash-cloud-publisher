# 用Codex学习量化研究：从接口合同到均线回测、参数与成本

**一句话回答：** 用编码助手学习量化，可以先建立真实数据合同和最小回测，再逐步检查参数、组合与成本；代码生成降低实现负担，却不能代替研究审核。

## 1. 先交代数据方法、字段与时点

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

## 2. 最小回测先讲执行关系，再画净值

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

## 3. 参数扫描保存全表，避免只展示冠军

短窗口保留[5,10,20,30]，长窗口[40,60,120,250]，要求短小于长。不同长窗口预热不同，公平比较时应在统一评价区间上计算；不能让较长预热自动避开不利行情，然后直接比较全年指标。




```text
请扫描short=[5,10,20,30]与long=[40,60,120,250]，只接受short<long。
所有参数用同一冻结输入与共同可评价日期，完整输出收益、年化、回撤与Sharpe。
保留失败和不足样本，不只输出最佳组合；Sharpe为空的项不要伪造排序优势。
记录训练/验证窗口，不能在全样本选最优后把同样结果称为样本外表现。
```



参数稳定区间比孤立冠军更值得进一步核查，但相邻参数都好也不证明未来有效。17/43一组突出而周边差，或10/60、20/60、20/120较接近，都只能作为后续研究线索，不能直接推导收益保证。全表、固定窗口与版本记录有助于看清筛选过程。

可以让助手实现扫描，再要求逐行说明哪个输入进入哪个区间。研究者仍应核查指标和样本选择，不能把“模型自查过”当作独立验证。

## 4. 扩展股票池前先确定组合合同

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



## 5. 成本与滑点要进入执行区间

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

## 6. 从回测过渡到盘中观察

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

## 7. 可复用提示模板要让假设可见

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



## 8. AI不能替代的六项判断

策略逻辑是否有经济含义，需要研究者结合市场机制判断。收益是否集中在少数极端样本，需要保留分期和逐笔证据。参数是否过拟合，需要明确选择过程与样本外设计，而不是让模型换个参数继续调。

回撤是否可接受是资金与风险约束问题，不能由一句“最大回撤较小”代替。交易频率是否被成本侵蚀，需要真实的换手与费用模型。数据频率与执行频率是否匹配，则要从每个信号可得时刻一直检查到成交假设。

编码助手可以降低实现门槛，但不会取消这些责任。即便所有脚本语法通过，也不能证明样本选择、市场覆盖与执行条件成立。没有实际运行记录时，只能说给出了实现方案，不能说已经跑出某条收益曲线。

## 9. 小结

先让最小研究对象的输入、时点和产物可核查，再扩大参数与股票池。数据客户端提供读取合同，编码助手协助实现，研究者负责证据与风险；这条路径可以帮助学习，但不会把量化变成一键获得收益。

## 10. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=average&utm_source=tencent)
