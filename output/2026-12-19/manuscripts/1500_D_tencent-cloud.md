# Python全市场扫描：涨跌榜、金额筛选与涨停口径如何分开

**一句话回答：** 全市场扫描可用快照与pandas实现排行和组合条件，但真实涨停、历史放量及行业强弱都需要额外口径，不能由单次涨幅和金额直接推断。

## 1. 扫描范围先限定为本次有效快照

盘中观察和盘后复盘常问：哪些代码涨跌靠前、多少达到某个涨幅、成交额较大且上涨的有多少、ETF哪些涨幅较高。Python的价值在于让条件与结果可追溯，不是把一次排序变成买卖信号。

市场集合可能有缺项、延迟和无效字段。本文保留返回数量、过滤数量与观测时戳，统计仅描述本次有效样本。没有完整性证据时，不将它称为所有上市证券的实时全覆盖，也不输出虚构的当前名单。

## 2. 获取并规范化行情字段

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

## 3. 涨跌幅排行统一在显示层转百分数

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

## 4. 涨幅阈值与真实涨停分开输出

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

## 5. 高金额上涨筛选保留单位前提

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

## 6. 成交额排行与ETF观察各自说明范围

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

## 7. 市场概览要有分母与缺项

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

## 8. 三类组合筛选不能偷偷扩大含义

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

## 9. 有界轮询只是代码示例，不是创建日程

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

## 10. 小结

这套扫描保留涨跌排行、粗阈值、金额条件、ETF、市场概览和组合筛选。真正重要的边界是：涨幅阈值不等于涨停制度，横截面量大不等于自身放量，ETF排行不等于行业映射。完整输入、单位和时点核验后，pandas结果才有明确可解释的含义。

## 11. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=volume&utm_source=tencent)
