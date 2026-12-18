# 第一份双均线研究：日线、执行时点、风险指标与跨市场扩展

**一句话回答：** 第一份均线研究应先固定代码、复权和已结束的数据窗口，再分别计算信号、下一开盘持仓、区间收益与风险指标，最后才扩展市场和观察列表。

## 1. 准备接口与明确的证券代码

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

## 2. 先读300根日线，检查返回而非只看图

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

## 3. 双均线信号与执行区间分开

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

## 4. 风险指标应使用真实的初始基准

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

## 5. 批量扩展保留每只股票的失败状态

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

## 6. 快照观察与历史回测是独立任务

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

## 7. 五个常见错误逐项排除

第一，用当日收盘信号计算此前收益。应先标信号可得时刻，再定义下一可执行时点及对应价格区间，不把shift视为自动消除一切前视的口令。

第二，只对一只股票反复调参。20/60改成17/43可能只是贴合样本，应看多标的、多时段与样本外流程，而不是选历史冠军。

第三，忽略复权。分红、送转和拆股改变序列，固定并保存口径后还要说明现金流是否已纳入，不能把价格调整等同账户核算。

第四，只看累计变化，不看回撤和成本。风险指标、换手、费用和执行约束共同决定研究的适用范围，单个高收益数字没有完整含义。

第五，把搬列名、补缺数误当策略能力。数据清理是必要工程，但不能把静默填充或换源造成的曲线改善解释成策略优势。清理规则应可追溯，研究时间也应留给假设、验证与归因。

## 8. 学习路径每步都留下可复查对象

从一只股票的日线与收盘图开始，先理解字段；接着写均线、信号、仓位和区间收益，再扩展到20只股票观察差异。之后加入手续费与滑点，拆成数据、信号、回测模块，再学习因子、组合、风险预算和参数检验。

每一步都应有代码、冻结输入、状态与产物，而不是必须出现一条漂亮曲线。出现缺数或权限失败时，正确报告缺口本身就是阶段成果。本文只提供可静态核查的实现，未给出行情请求、性能或策略收益实测。

## 9. 小结

第一份量化代码可以简单，但输入口径、时点和风险不能含糊。先让读取、信号、执行、收益和缺项之间的关系清楚，再增加参数和市场，才有可持续的研究基础。

## 10. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=average&utm_source=tencent)
