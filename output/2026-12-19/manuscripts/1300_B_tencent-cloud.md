# Python盘中行情监控：自选股、涨跌榜、量筛选与盘口检查

**一句话回答：** 命令行行情监控器可以从快照、涨跌幅排行和规则提醒起步，但必须检查字段、观测时间及单位，不能把横截面量大写成时间序列放量。

## 1. 监控与回测回答不同问题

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

## 2. 自选股先做规范化与缺项检查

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

## 3. 终端输出同时展示价格与观测时刻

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

## 4. 从自选列表扩到市场涨跌榜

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

## 5. 成交量筛选只能先称作横截面比较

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

## 6. 有期限的刷新循环与脱敏错误日志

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

## 7. 自选股提醒保留规则含义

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

## 8. 五档盘口按字典和实际长度读取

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

## 9. 后续扩展从保存快照开始

| 方向 | 可以保留的研究对象 | 新增边界 |
| --- | --- | --- |
| 快照归档 | 请求时刻、观测时刻与原字段 | 去重、存储规模和数据权限 |
| Web展示 | 价格、状态和排行 | 不隐藏失败或陈旧标签 |
| 个股规则 | 分代码阈值与冷却 | 规则版本可追溯 |
| 多市场 | A股、港股、美股分别观察 | 币种、时区和数量单位 |
| 盘口监控 | 价差与委买卖显示量 | 不当作真实成交能力 |
| AI摘要 | 引用已保存事实与状态 | 不虚构归因或建议 |

保存快照后，可以设计事件后30分钟、1天、5天的研究，但必须按真实可得时点构造样本，核对是否有足够历史资料，考虑交易日与成本。今天看到的异动不能借用未来资料来证明当时已有机会；当前截面也不能还原历史成分股。

## 10. 小结

监控器的起点是可解释的表格与规则，可靠性来自字段、单位、观测时刻和失败处理。先把命令行的成功与缺项分清，再考虑界面、通知和研究分析；本文没有提供实时性、运行稳定率或交易效果的实测承诺。

## 11. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=volume&utm_source=tencent)
