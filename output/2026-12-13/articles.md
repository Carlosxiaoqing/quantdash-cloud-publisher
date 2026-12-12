# QuantDash 2026-12-13 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-13_1300_A_csdn -->
#### CSDN

来源：Sheet2 第146行｜每天收盘怎么拿全 A 涨跌停 + 成交额排行？（最简方案）

标题：Python做收盘排行：全A成交额Top10与涨跌停候选核对

摘要：收盘统计可以复用一份CN_Stock快照：按amount排序得到成交额榜，按涨跌幅得到粗略候选，再用同交易日的limit_up/limit_down核对。统一9.8%门槛只适合近似筛查，不能代替全市场精确涨跌停名单。

正文：

**一句话回答：**收盘统计可以复用一份CN_Stock快照：按amount排序得到成交额榜，按涨跌幅得到粗略候选，再用同交易日的limit_up/limit_down核对。统一9.8%门槛只适合近似筛查，不能代替全市场精确涨跌停名单。

##### 1. 先确定快照日期与单位

收盘后发送请求，不自动说明返回数据已经完成当日结算。缓存、非交易日或数据更新延迟都可能让最后价格仍属于其他时点。先核对trade_date、trade_time等实际字段含义，再确认它是否对应完整收盘，不把电脑接收时间当行情时间。

| 字段 | 本文使用方式 |
| --- | --- |
| amount | 元；除1e8显示亿元 |
| ext.change_pct | 比例；乘100得到百分数 |
| last_price | 最新价格，不未经确认直接叫正式收盘价 |
| symbol | 唯一代码，简称ext.name只展示 |

历史演示曾有约5500多只返回，不是固定覆盖数量，也没有本次几秒完成的实测。标的池范围、账号权限和可读数量应单独核验。

##### 2. 一份快照同时生成排行与近似候选

```bash
python -m pip install quantdash pandas numpy
# 安全环境提供QUANTDASH_API_KEY，不显示真实凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import math
qd = QuantDash()

def date_label(value):
    text = str(value)
    if len(text) == 8 and text.isdigit():
        return pd.to_datetime(text, format="%Y%m%d").normalize()
    return pd.Timestamp(text).normalize()

def close_snapshot(target_day):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    required = ["symbol","ext.name","last_price","amount","ext.change_pct","trade_date"]
    if q is None or q.empty or not set(required).issubset(q.columns):
        raise ValueError("快照为空或缺少必要字段，需核对账号与接口契约")
    q = q.copy()
    if q["symbol"].isna().any() or q["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    q["trade_date"] = q["trade_date"].map(date_label)
    target = date_label(target_day)
    if not q["trade_date"].eq(target).all():
        raise ValueError("快照交易日与目标不一致，不当成当日收盘数据")
    for name in ["last_price","amount","ext.change_pct"]:
        q[name] = pd.to_numeric(q[name], errors="coerce")
    valid = np.isfinite(q["last_price"]) & (q["last_price"] > 0) & np.isfinite(q["amount"]) & (q["amount"] >= 0)
    audit = q.loc[~valid].copy()
    q = q.loc[valid].copy()
    q["chg_pct"] = q["ext.change_pct"]*100
    top = q.sort_values(["amount","symbol"], ascending=[False,True]).head(10).copy()
    top["成交额亿"] = top["amount"]/1e8
    up = q.loc[q["chg_pct"] >= 9.8].copy()
    down = q.loc[q["chg_pct"] <= -9.8].copy()
    return q, top, up, down, audit

# 目标日须已收盘并完成供应方更新；日期匹配本身不能证明时点已结算。
# q, top, up, down, audit = close_snapshot("2026-12-11")
# print(top[["symbol","ext.name","成交额亿","last_price"]].round(2))
# print("近似上涨候选",len(up),"近似下跌候选",len(down))
```

成交额榜先按原始金额排序，显示时再舍入；缺失成交额或不合法价格进入audit，不能混入排名。涨跌幅缺失的标的不会进入阈值候选，仍应单独审计，不能把它等同为没有涨跌。代码只确认日期一致，尚不负责交易日历和供应方完成时点判断。

##### 3. 精确价格核对与抽查范围

```python
def limit_check(symbol, last_price):
    ins = qd.instruments.get(symbol)
    ext = ins.get("ext", {})
    out = {"symbol":symbol,"name":ins.get("name"),"last_price":last_price}
    for field in ["limit_up","limit_down"]:
        value = ext.get(field)
        try:
            limit = float(value)
            valid = math.isfinite(limit) and limit > 0 and math.isfinite(float(last_price))
        except (TypeError,ValueError):
            valid = False
        out[field] = limit if valid else None
        out[field+"_matched"] = math.isclose(float(last_price),limit,rel_tol=0,abs_tol=1e-6) if valid else None
    return out

# 小范围核对，不把这10只以内的抽查称为全市场精确名单。
# candidates = pd.concat([up.head(5),down.head(5)]).drop_duplicates("symbol")
# checks = [limit_check(row["symbol"],row["last_price"]) for _,row in candidates.iterrows()]
# print(pd.DataFrame(checks))
```

±9.8%不是普适涨跌停线。常见规则中主板、风险警示、创业板科创板等比例不同，上市初期和其他特殊状态还可能不适用通常限制；具体以该交易日规则和元数据为准，不把历史10%/5%/20%直接写成永久规则。

只核对上涨候选前5只、下跌候选前5只，是帮助检查口径的抽样。要得到完整精确名单，不能先用9.8过滤掉低比例限制股票，应覆盖整个目标股票集合，再结合已验证的同日限制价与交易状态。缺失或0限制价记未知，不直接解释为没有涨跌幅限制。

##### 4. 相等、触及和封板不是同一件事

示例用绝对容差1e-6比较价格，关闭相对容差，避免价格越高允许误差越大。实际系统更适合依据确认的报价精度或最小价位转为整数比较，不能随意扩大容差制造命中。

last_price等于限制价，只能说明该观察价格处在限制价，不能证明存在买一封单、全天未开板或下一笔可成交。若研究封板，需要盘口与时间路径，不仅是一个收盘后快照。金额排名与限制价名单也不构成买卖建议。

##### 5. 常见问题（FAQ）

**Q：1. 一次应该返回多少股票？**

**A：** CN_Stock按服务契约返回账号当前可读范围，约5500只是历史规模示例。是否全覆盖、是否需要分页或分批，以真实接口约定与同日权威清单核对；ETF使用独立CN_ETF范围。

**Q：2. 怎样精确区分涨停、跌停和风险警示规则？**

**A：** 核对同交易日标的状态、limit_up/limit_down及最新价，必要时确认最小价位与无通常限制的情形。不能把统一涨幅阈值当规则识别，也不能凭限制价猜股票所有分类。

**Q：3. 全市场接口有固定套餐门槛吗？**

**A：** 标的池、快照与元数据访问能力及额度以当前账号授权和官方说明为准。本文不沿用历史套餐名、固定免费数量或升级建议。

##### 6. 小结

一份经核对的快照可以支持多个收盘统计，但每个输出都应标明范围与精度。把金额单位、日期、近似候选和精确抽查分开，才能避免用少量验证给整张全市场名单盖章。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第87行｜A股历史分钟线和当日分时数据怎么拿？（1m/5m/15m + Python 代码）

标题：A股历史分钟线与当日分时：period、intraday和时间核对

摘要：历史分钟K线使用klines.get并显式指定1m、5m等period；当日分时使用klines.intraday，多只使用intraday_batch。接口选对后仍需核对真实时间范围、原始价口径、空表与未完成K线，不能用固定根数推断一个交易日完整。

正文：

**一句话回答：**历史分钟K线使用klines.get并显式指定1m、5m等period；当日分时使用klines.intraday，多只使用intraday_batch。接口选对后仍需核对真实时间范围、原始价口径、空表与未完成K线，不能用固定根数推断一个交易日完整。

##### 1. 历史窗口与当天走势要分开

最近48根5分钟K线和某一天的全部分时不是同一请求。48×5等于240个标称分钟，但返回可能跨日期、包含特殊交易时段或有缺数，不保证恰好覆盖完整最近一天。当日分时语义聚焦当日，不能用来查询任意过去日期；非交易日、缓存和更新策略仍需检查实际返回日期。

| period或入口 | 用途与边界 |
| --- | --- |
| 1m | 分钟级研究，体量大，检查完成状态 |
| 5m/15m/30m | 明确聚合周期的分钟K线 |
| 60m | 小时级观察，端点按市场与服务定义 |
| 1d/1w/1M/1Q/1Y | 日、周、月、季、年；m和M不可混淆 |
| intraday | 当日分时窗口 |
| intraday_batch | 多代码到DataFrame的映射 |

##### 2. 按时间戳整理，完整展示三个读取入口

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境配置，不把密钥写进正文。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def minute_table(raw, timestamp_unit, target_day=None):
    if raw is None or raw.empty:
        raise ValueError("没有分钟观察，先核对交易日、权限和服务状态")
    fields = ["open","high","low","close","volume","amount"]
    d = raw[["timestamp"]+fields].copy()
    # 此参数必须匹配接口文档的时间戳单位，不能依据数值大小默猜。
    stamp = pd.to_numeric(d["timestamp"], errors="raise")
    d["time_cn"] = pd.to_datetime(stamp,unit=timestamp_unit,utc=True).dt.tz_convert("Asia/Shanghai")
    if d["time_cn"].isna().any() or d["time_cn"].duplicated().any():
        raise ValueError("分钟时间缺失或重复")
    d = d.sort_values("time_cn").reset_index(drop=True)
    for field in fields:
        d[field] = pd.to_numeric(d[field],errors="raise")
    if not np.isfinite(d[fields].to_numpy()).all():
        raise ValueError("非有限量价")
    if (d[["open","high","low","close"]] <= 0).any().any() or (d[["volume","amount"]] < 0).any().any():
        raise ValueError("量价范围异常")
    if ((d["high"] < d[["open","close"]].max(axis=1)) | (d["low"] > d[["open","close"]].min(axis=1))).any():
        raise ValueError("OHLC关系异常")
    if target_day is not None:
        target = pd.Timestamp(target_day).date()
        if not d["time_cn"].dt.date.eq(target).all():
            raise ValueError("并非目标交易日，不能当今日分时")
    return d

# 历史分钟：显式采用原始价。ms仅在字段契约确认是毫秒时使用。
k5_raw = qd.klines.get("600519.SH",period="5m",count=48,
                        adjust="none",to_dataframe=True)
k5 = minute_table(k5_raw,timestamp_unit="ms")
print(k5[["time_cn","open","high","low","close","volume"]].tail(3))
print("实际首末时间",k5["time_cn"].min(),k5["time_cn"].max())

# 当日分时接口不承担任意历史日期查询；返回日期仍要核对。
today_raw = qd.klines.intraday("600519.SH",to_dataframe=True)
if today_raw is None or today_raw.empty:
    print("分时为空，不推断为行情无波动")
else:
    today = minute_table(today_raw,timestamp_unit="ms")
    print("返回根数",len(today),"最后时间",today["time_cn"].iloc[-1])

codes = ["600519.SH","000001.SZ"]
batch = qd.klines.intraday_batch(codes,to_dataframe=True)
for symbol in codes:
    try:
        d = minute_table(batch.get(symbol),timestamp_unit="ms")
        print(symbol,len(d),d["time_cn"].min(),d["time_cn"].max())
    except Exception as error:
        print(symbol,type(error).__name__,str(error))
```

返回资料中的常见列包括symbol、name、timestamp、trade_date、trade_time和OHLCV、amount。分钟唯一键应使用完整时间，不以trade_date单独作键；时间戳单位与时区要按字段契约明确。示例使用已确认毫秒单位时的ms转换，不能把秒值照搬进去导致1970或越界日期。

在正式当日流程中，把已核实的目标交易日传给target_day，再检查末根是否完成及是否落在真实交易时段。仅有时间升序、唯一和正确价格关系，尚不能证明没有漏分钟。

##### 3. 与其他来源比较时保留可验证条件

| 需求 | 本文SDK路径 | 比较其他来源时要核对 |
| --- | --- | --- |
| 历史1m至60m | klines.get(period=...) | AkShare、Baostock等具体接口支持周期和保留深度，不按产品名一概判断 |
| 当日分时 | intraday | 是累计当日还是历史窗口、延迟和更新时点 |
| 多只读取 | intraday_batch | 返回字典、容量、失败与覆盖范围 |
| 港美分钟 | 同一SDK的对应市场能力 | 时区、交易日、字段可用性及账号权限 |

这里没有新做跨源稳定性或延迟测试，不使用“免费接口一定不稳”“某库必然实时”等结论。选型应基于具体入口与当前契约，而不是把所有分钟数据当作一种相同商品。

##### 4. 复权、体量与成交额限制

本例历史请求明确adjust="none"，intraday不凭空增加未提供的adjust参数。原始价格跨公司行动时可能产生机械跳变；做跨日分钟研究应使用经确认的调整规则或拆分事件段，不能直接拿事件因子随意累乘。当天没有价格调整事件，也不代表所有数据问题自动消失。

常见“约240多根一分钟”只是交易时段量级，集合竞价、端点、缺数和接口定义都会影响数量。count或已有start_time/end_time范围可用于控制体量，历史深度以账号当前可用范围为准，不把count大就等同历史更完整。

A股分钟amount可用于成交额研究，但必须核对单位；港美日线amount曾出现为0的材料限制，不能把0当真实零成交，也不能推断所有市场所有周期都相同。字段不支持时明确记缺失，不用无依据的值填充。

##### 5. 常见问题（FAQ）

**Q：1. 历史分钟线可以回溯多久？**

**A：** 由具体市场、周期、数据保留与当前账号权限决定。count控制返回观察数，不承诺固定可回溯年数；固定日期研究需另外核对首末时间、截断和缺失。

**Q：2. 分钟价格是否已经复权？**

**A：** 本文历史示例显式取none，分时入口按实际返回契约核对，不假定日线forward会自动传递到分钟。跨事件拼接须明确处理方法，不能猜测调整公式。

**Q：3. 分钟和批量读取有固定套餐要求吗？**

**A：** 访问范围、频率、历史深度及额度以当前账号与官方说明为准，不沿用旧套餐名、固定免费数量或升级建议。

##### 6. 小结

分钟研究的第一步是把入口与时间语义区分清楚。明确period、完整时间戳、实际首末观察和价格口径，再逐股保存失败记录，才能让后续日内统计建立在可复核的输入上。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第146行｜每天收盘怎么拿全 A 涨跌停 + 成交额排行？（最简方案）

标题：收盘后的全A涨跌停名单，为什么不能只筛涨幅9.8%？

摘要：因为涨幅限制因交易日规则和标的状态而异，统一9.8%会漏掉或混入不同类型股票。成交额排行可先用同一份快照完成，限制价名单则要结合完整股票范围、同日元数据与时点核验。

正文：

**一句话回答：**因为涨幅限制因交易日规则和标的状态而异，统一9.8%会漏掉或混入不同类型股票。成交额排行可先用同一份快照完成，限制价名单则要结合完整股票范围、同日元数据与时点核验。

##### 1. 先区分两张表要回答的问题

成交额排行只问目标时点哪些股票成交额更高；涨跌停名单还问价格是否符合该股票当日的限制规则。前者排序即可，后者不能用所有股票共享一个百分比来替代规则。

常见历史口径包括主板约10%、部分风险警示股票约5%、创业板科创板约20%，但规则会调整，也有上市初期等特殊情形。今天的判断应回到当日元数据，而不是把这些经验数写成永远有效的分类器。

##### 2. 用同一份输入，避免比较不同时间的快照

```bash
python -m pip install quantdash pandas numpy
# 安全环境提供QUANTDASH_API_KEY，不显示真实凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import math
qd = QuantDash()

def date_label(value):
    text = str(value)
    if len(text) == 8 and text.isdigit():
        return pd.to_datetime(text, format="%Y%m%d").normalize()
    return pd.Timestamp(text).normalize()

def close_snapshot(target_day):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    required = ["symbol","ext.name","last_price","amount","ext.change_pct","trade_date"]
    if q is None or q.empty or not set(required).issubset(q.columns):
        raise ValueError("快照为空或缺少必要字段，需核对账号与接口契约")
    q = q.copy()
    if q["symbol"].isna().any() or q["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    q["trade_date"] = q["trade_date"].map(date_label)
    target = date_label(target_day)
    if not q["trade_date"].eq(target).all():
        raise ValueError("快照交易日与目标不一致，不当成当日收盘数据")
    for name in ["last_price","amount","ext.change_pct"]:
        q[name] = pd.to_numeric(q[name], errors="coerce")
    valid = np.isfinite(q["last_price"]) & (q["last_price"] > 0) & np.isfinite(q["amount"]) & (q["amount"] >= 0)
    audit = q.loc[~valid].copy()
    q = q.loc[valid].copy()
    q["chg_pct"] = q["ext.change_pct"]*100
    top = q.sort_values(["amount","symbol"], ascending=[False,True]).head(10).copy()
    top["成交额亿"] = top["amount"]/1e8
    up = q.loc[q["chg_pct"] >= 9.8].copy()
    down = q.loc[q["chg_pct"] <= -9.8].copy()
    return q, top, up, down, audit

# 目标日须已收盘并完成供应方更新；日期匹配本身不能证明时点已结算。
# q, top, up, down, audit = close_snapshot("2026-12-11")
# print(top[["symbol","ext.name","成交额亿","last_price"]].round(2))
# print("近似上涨候选",len(up),"近似下跌候选",len(down))
```

amount按元读取，亿元只是显示单位；ext.change_pct按输入契约是比例，因此0.098对应9.8%。若数据接口改过单位，必须先核对契约，不能靠数值大小猜。Top10使用未舍入金额，避免显示精度改变排序。

快照刚刚返回，也可能是陈旧数据。日期一致只是第一项检查，还需要确认trade_time与供应方收盘更新规则。假日或盘后未完成更新时，不应直接把last_price命名为当天正式收盘。

##### 3. 用限制价做小样本对照，别扩大成全量结论

```python
def limit_check(symbol, last_price):
    ins = qd.instruments.get(symbol)
    ext = ins.get("ext", {})
    out = {"symbol":symbol,"name":ins.get("name"),"last_price":last_price}
    for field in ["limit_up","limit_down"]:
        value = ext.get(field)
        try:
            limit = float(value)
            valid = math.isfinite(limit) and limit > 0 and math.isfinite(float(last_price))
        except (TypeError,ValueError):
            valid = False
        out[field] = limit if valid else None
        out[field+"_matched"] = math.isclose(float(last_price),limit,rel_tol=0,abs_tol=1e-6) if valid else None
    return out

# 小范围核对，不把这10只以内的抽查称为全市场精确名单。
# candidates = pd.concat([up.head(5),down.head(5)]).drop_duplicates("symbol")
# checks = [limit_check(row["symbol"],row["last_price"]) for _,row in candidates.iterrows()]
# print(pd.DataFrame(checks))
```

抽查从两个近似候选集合各取前5，只验证这些股票的限制价格关系。它无法找回第一轮已被漏掉的低比例限制股票，所以不能据此宣布全A精确名单已经完成。完整版本应对目标集合全覆盖读取并匹配元数据，同时记录失败与未知。

| 看见的结果 | 可得出的有限含义 |
| --- | --- |
| 涨幅≥9.8% | 进入本例近似上涨候选 |
| last等于有效limit_up | 当前观察在涨停价 |
| 限制价缺失或为0 | 需核对契约/状态，暂不分类 |
| 价格日期与元数据时点不同 | 不能直接作精确对照 |
| 当前价在限制价 | 不证明全天封住或可立即成交 |

##### 4. “全市场一次返回”仍有数据范围边界

CN_Stock减少逐只行情轮询，但一次调用不等于覆盖和完整性已经验证。历史约5500多只是规模记录，账号、市场定义和上市变化都可能影响返回。缺代码、重复代码、金额异常或涨跌幅缺失，都应保留审计记录。

这里的容差是显式的1e-6，实际应用需要与报价精度匹配。若要检查封单，得增加盘口与连续观察；若要分析未来收益，则需要另一套持有、成本与风险研究。不要让一张复盘名单承担它没有回答的问题。

##### 5. 常见问题（FAQ）

**Q：1. 所谓全A应该有多少条？**

**A：** 取决于日期、板块范围、账号与服务覆盖。约5500是历史量级，不能据此验收当前全覆盖；先同权威名单比较代码集合，再谈完整率，ETF也应另取CN_ETF。

**Q：2. 风险警示和不同板块要自己写死百分比吗？**

**A：** 优先用同日有效限制价和标的状态，规则解释按当时交易所规定核对。固定百分比只能做可见局限的粗筛，不能作为未来所有日期的精确标准。

**Q：3. 是不是拿到Key就能无限拉全市场？**

**A：** 不是。可用范围、频率与额度以当前账号授权和官方说明为准，不在这里承诺免费数量、特定套餐或无限调用能力。

##### 6. 小结

先让统计对象、时点和误差范围可见，再讨论结果。金额榜与限制价核对可以共享输入，却不能共享一个“已经准确”的标签；保留未确认项，往往比一张看起来齐全的名单更便于复盘。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-13_1500_A_csdn -->
#### CSDN

来源：Sheet2 第154行｜如何用 Python 计算 A 股涨停价/跌停价与最小变动价位？（含创业板科创板20%）

标题：A股涨跌停价与tick校验：批量字段、Decimal舍入和特殊情形

摘要：先查询适用交易日的limit_up、limit_down与tick_size，再对齐行情日期；手算只能在明确板块规则和价格基准后用于复核，不能靠代码前缀或统一10%替代交易规则。

正文：

**一句话回答：**先查询适用交易日的limit_up、limit_down与tick_size，再对齐行情日期；手算只能在明确板块规则和价格基准后用于复核，不能靠代码前缀或统一10%替代交易规则。

##### 1. 难点不是乘法，而是交易日规则

常见历史情形包括主板10%、创业板和科创板20%、北交所30%，以及部分风险警示股票曾适用5%。这些数字只能帮助理解差异，不能视为对当前所有证券的规则保证：风险警示比例、上市初期、重新上市、特殊复牌及规则调整，须按对应交易所、证券类别和生效日期确认。只识别300或688前缀会漏掉其他代码范围，ST字样也不能跨市场一律套5%。

计算的价格基准通常是适用前收盘或除权除息参考价，不一定等于数据表里昨日未调整收盘。把今天的元数据拿去计算历史交易日，会产生时间错配。接口字段有助于减少手工维护，但未经来源与日期验证，不应直接称为已经核实的官方值。

##### 2. 批量字段与历史数字演示

| 字段 | 用途 | 应核对事项 |
| --- | --- | --- |
| limit_up / limit_down | 适用日期的上下限 | 不能用缺失或0判断无限制 |
| tick_size | 最小报价单位 | 按品种与规则确认，不一律写死0.01 |
| total_shares / float_shares | 总股本、流通股本 | 用于市值等研究，不直接决定涨跌停价 |
| listing_date | 上市日期 | 帮助识别上市初期，不能单独推定全部规则 |

| 代码 | 假设基准价 | 上限示例 | 下限示例 | tick示例 |
| --- | --- | --- | --- | --- |
| 600519.SH | 1285.13 | 1413.64 | 1156.62 | 0.01 |
| 000001.SZ | 11.85 | 13.04 | 10.67 | 0.01 |
| 300750.SZ | 338.06 | 405.67 | 270.45 | 0.01 |

表内数字用于展示四舍五入与10%/20%假设，未指定适用交易日，也没有在本次获取真实报价。1285.13×1.1=1413.643，在0.01报价单位下得到1413.64；11.85×1.1=13.035，采用十进制半入规则得到13.04。不能据表向当前市场下单，更不能把字段存在误当作已经核对其时效。

##### 3. 完整代码：读取、手算复核和封板空间

```python
from decimal import Decimal, ROUND_HALF_UP
import math
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def positive(value):
    try:
        number = float(value)
        return number if math.isfinite(number) and number > 0 else None
    except (TypeError, ValueError):
        return None

def limits_table(symbols):
    items = qd.instruments.batch(symbols)
    quotes = qd.quotes.get(symbols=symbols, to_dataframe=True)
    if quotes is None or not {"symbol", "prev_close"}.issubset(quotes.columns):
        raise ValueError("missing quote fields")
    if quotes.symbol.duplicated().any():
        raise ValueError("duplicate symbol in quote response")
    prev = dict(zip(quotes.symbol, quotes.prev_close))
    by_symbol = {item["symbol"]: item for item in items}
    rows = []
    for symbol in symbols:
        item = by_symbol.get(symbol, {})
        ext = item.get("ext") or {}
        up, down, tick = (positive(ext.get(k)) for k in
                          ["limit_up", "limit_down", "tick_size"])
        valid = up is not None and down is not None and tick is not None and up >= down
        rows.append({"symbol": symbol, "name": item.get("name", ""),
                     "prev_close": positive(prev.get(symbol)),
                     "limit_up": up, "limit_down": down, "tick_size": tick,
                     "listing_date": ext.get("listing_date"),
                     "total_shares": ext.get("total_shares"),
                     "float_shares": ext.get("float_shares"),
                     "check": "待核对适用交易日" if valid else "字段缺失或异常"})
    return pd.DataFrame(rows)

def round_to_tick(reference, ratio, tick="0.01"):
    # reference 必须是该交易日适用的价格基准，ratio 带正负号。
    base, rate, step = Decimal(str(reference)), Decimal(str(ratio)), Decimal(str(tick))
    if not all(x.is_finite() for x in (base, rate, step)):
        raise ValueError("non-finite value")
    if base <= 0 or step <= 0 or 1 + rate <= 0:
        raise ValueError("invalid reference, ratio or tick")
    units = (base * (1 + rate) / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return units * step

def infer_ratio(reference, limit_up):
    base, up = positive(reference), positive(limit_up)
    if base is None or up is None:
        return None
    return up / base - 1  # 仅诊断；舍入会导致偏离名义比例。

def limit_room(symbol, dates_verified=False):
    if not dates_verified:
        raise ValueError("verify quote and metadata target date before computing")
    item = qd.instruments.get(symbol)
    ext = item.get("ext") or {}
    q = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if q is None or q.empty:
        raise ValueError("quote unavailable")
    q = q.loc[q.symbol == symbol]
    if len(q) != 1:
        raise ValueError("quote symbol mismatch or duplicate")
    last, up, down = (positive(v) for v in
                       [q.iloc[0]["last_price"], ext.get("limit_up"), ext.get("limit_down")])
    if None in (last, up, down) or down > up or not down <= last <= up:
        raise ValueError("invalid values or inconsistent snapshot")
    return {"symbol": symbol, "last": last,
            "to_limit_up_pct": (up/last-1)*100,
            "to_limit_down_pct": (down/last-1)*100}

# 以下仅示意调用；未在本文运行：
# table = limits_table(["600519.SH", "000001.SZ", "300750.SZ"])
# universe = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
# 再将 universe.symbol 去重并按实际限额分批调用 limits_table。
# print(round_to_tick("11.85", "0.10"))  # 数学例子：13.04
```
示例把缺失字段保留为空，不按0继续除法。读取批量结果后仍需保存接口版本、请求时间与元数据对应交易日，并确认报价与边界属于同一交易时段。dates_verified是人工完成外部证据核验后的开关，不会替你核实日期；如果接口没有足够信息证明有效日期，应保持False。

##### 4. 解释百分比和舍入的真实含义

to_limit_up_pct以当前价为分母，表示从当前价走到上限的相对变化；to_limit_down_pct按同一分母计算，正常情况下为非正数。它们不是相对昨收涨跌幅，更不是涨停封单强度。当前价到达上限，只说明报价触及价格边界，不能证明持续封板或存在可成交卖量。

Python内置round可能采用银行家舍入，二进制浮点也可能把半分附近推到另一侧。Decimal从字符串构造，再用ROUND_HALF_UP按tick折算，可以表达这里的数学例子；最终仍以适用交易规则的舍入方法与权威价格为准，不能承诺所有品种统一半入。若tick为0.05，应先除以tick取整数再乘回，不能仅把小数保留两位。

##### 5. 全市场与历史复盘的边界

全市场先读取CN_Stock标的池，去重并保存快照，再按实际限额分批查询元数据。批量结果需要按请求代码核对遗漏，重复项也应审计；请求失败不能记成当日无限涨跌幅。字段为None、0或上下限倒置均应中止该标的计算，必要时查交易所或券商资料。

infer_ratio只是用上限除以参考价反推近似比例，tick舍入后不一定恰好为0.10或0.20，不能据它推断全部证券状态。除权日与新股特殊期间尤其需要独立校验。费用和全市场访问能力由账户授权决定，示例未测试现行套餐。

##### 6. 常见问题（FAQ）

**Q：1. 昨收乘1.1为什么会与软件差一分钱？**

**A：** 先确认使用的是正确价格基准，再检查tick、舍入方式及字段适用日。浮点round与交易规则的十进制取整可能不同，差价也可能来自除权参考价或规则不适用。

**Q：2. 创业板、科创板、北交所如何确定比例？**

**A：** 常见制度示例是20%、20%、30%，但应确认当日证券状态与最新适用规则；主板和风险警示股票也不能只凭名称套固定比例。优先查明有效日的上下限字段。

**Q：3. 可以批量取得全市场上下限吗？**

**A：** 可在账号支持相关接口时，用CN_Stock取得代码列表后分批调用instruments.batch。保存漏项、错误和日期证据；当前元数据不能自动代替历史日涨跌停价。

**Q：4. 接口是否免费？**

**A：** 单只、批量、全市场和历史能力是否包含，取决于实际账户权限与服务条款。这里没有核验实时费用，不承诺某一档套餐必然可用。

##### 7. 小结

涨跌停价验收应同时锁定证券、日期、价格基准、比例与tick。API读取减少手工劳动，Decimal复核帮助查错，但缺失字段、历史错配和特殊交易规则都必须显式处理。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第95行｜如何用 Python 把 A 股行情批量导出到 Excel/CSV？（多股票多 Sheet）

标题：Python批量导出股票行情：多Sheet工作簿、CSV长表和失败清单

摘要：先用klines.batch取得统一周期与复权口径的多股行情，校验并按日期排序，再用ExcelWriter生成多Sheet或用UTF-8 BOM导出CSV；空结果、名称冲突和部分失败必须保留下来，文件生成不代表数据完整。

正文：

**一句话回答：**先用klines.batch取得统一周期与复权口径的多股行情，校验并按日期排序，再用ExcelWriter生成多Sheet或用UTF-8 BOM导出CSV；空结果、名称冲突和部分失败必须保留下来，文件生成不代表数据完整。

##### 1. 把交付格式与研究数据分开

Excel适合少量股票逐页查看，CSV便于交换和导入工具，长期增量存储则更适合数据库或Parquet。手工逐只下载容易混入不同复权方式与日期范围，批量取数的价值是先固定参数，再统一落地，而不是把缺失数据也包装成一份看似完整的报表。

本文示例取三只股票各60根前复权日线。返回数量可能因上市时间、停牌或服务范围不足而少于60，所以导出前还要检查实际日期范围、请求数量与成功数量。symbol、name等列可随结果保留；timestamp与trade_time如需写Excel，应先按文档确认单位和时区，不能把带时区对象直接交给不支持它的格式。

##### 2. 取数参数与依赖准备

| 参数 | 例值 | 导出前需固定的含义 |
| --- | --- | --- |
| symbols | 三只带市场后缀的代码 | 保存请求列表和漏项 |
| period | 1d，也可分别请求5m或60m | 不同周期分文件或目录 |
| count | 60或250 | 是期望根数，不是完整性保证 |
| adjust | forward | 对复权口径、提取日期和用途作记录 |
| to_dataframe | True | 便于pandas检查及写入 |

安装示意如下，只有决定在自己的环境执行时才运行，本文未安装任何包。SDK及各依赖的实际版本应固定并记录，避免升级后字段变化。

```bash
python -m pip install pandas openpyxl quantdash
```
前复权便于连续价格研究，但不是所有任务都应使用前复权：核对实际成交价可能需要不复权数据。导出时应明确选择，避免同一工作簿混入不同口径。

##### 3. 可复核的Excel和CSV实现

```python
import re
from pathlib import Path
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def clean_bars(batch, symbols):
    good, issues = {}, []
    for sym in symbols:
        frame = batch.get(sym)
        try:
            if frame is None or frame.empty:
                raise ValueError("empty response")
            d = frame.copy()
            required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
            if not required.issubset(d.columns):
                raise ValueError("missing columns")
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d.trade_date.duplicated().any():
                raise ValueError("duplicate date")
            cols = ["open", "high", "low", "close", "volume", "amount"]
            d[cols] = d[cols].apply(pd.to_numeric, errors="coerce")
            if not np.isfinite(d[cols].to_numpy()).all():
                raise ValueError("invalid numeric value")
            if (d[["open", "high", "low", "close"]] <= 0).any().any():
                raise ValueError("invalid price")
            if (d[["volume", "amount"]] < 0).any().any():
                raise ValueError("negative volume or amount")
            if "symbol" in d and not d.symbol.eq(sym).all():
                raise ValueError("symbol mismatch")
            d["symbol"] = sym
            good[sym] = d.sort_values("trade_date").reset_index(drop=True)
        except (ValueError, TypeError, KeyError) as exc:
            issues.append({"symbol": sym, "error": str(exc)})
    return good, issues

def unique_name(value, used, max_length=31):
    base = re.sub(r"[^A-Za-z0-9_-]", "_", str(value)).strip("_") or "stock"
    stem = base[:max_length]
    candidate, n = stem, 1
    while candidate.casefold() in used:
        suffix = "_" + str(n)
        candidate = stem[:max_length-len(suffix)] + suffix
        n += 1
    used.add(candidate.casefold())
    return candidate

def export_excel(good, issues, path):
    if not good:
        raise ValueError("no valid bars; do not create an empty success workbook")
    target = Path(path)
    if target.exists():
        raise FileExistsError(target)
    used = {"export_issues"}
    with pd.ExcelWriter(target, engine="openpyxl") as writer:
        for sym, d in good.items():
            if len(d) > 1048575:
                raise ValueError("Excel row limit exceeded with header")
            d.to_excel(writer, sheet_name=unique_name(sym, used), index=False)
        if issues:
            pd.DataFrame(issues).to_excel(writer, sheet_name="export_issues", index=False)
    return str(target)

def export_csv(good, out_dir):
    if not good:
        raise ValueError("nothing to export")
    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=False)
    used, tables = set(), []
    for sym, d in good.items():
        name = unique_name(sym, used, max_length=80)
        d.to_csv(folder / (name + ".csv"), index=False, encoding="utf-8-sig")
        tables.append(d)
    big = pd.concat(tables, ignore_index=True)
    big.to_csv(folder / "all_stocks_long.csv", index=False, encoding="utf-8-sig")
    return str(folder)

# 主动运行前核对权限、目标目录与依赖；本文未执行：
# symbols = ["600519.SH", "000001.SZ", "601398.SH"]
# bt = qd.klines.batch(symbols, period="1d", count=60,
#                      adjust="forward", to_dataframe=True)
# good, issues = clean_bars(bt, symbols)
# export_excel(good, issues, "stocks_daily.xlsx")
# export_csv(good, "csv_daily")
```
clean_bars会将问题记录与有效表分开，export_excel把失败清单写到专门Sheet；CSV路径则应另外保存同一issues清单，例如写成JSON归档。示例没有执行SDK请求或写出真实行情文件。实际部署还应在异常时保留不完整产物标记，必要时采用临时文件与原子重命名，不能将中途失败的工作簿报为完成。

##### 4. 名称、编码与空结果边界

Excel的Sheet名最多31字符，不允许冒号、反斜杠、斜杠、问号、星号和方括号；点号本身允许，不能说代码中的点必然报错。这里使用更保守的字符集合，同时处理截断后重名与大小写重名，不只是replace点号。CSV文件名同样避免路径字符，并给冲突加后缀。

UTF-8-SIG为CSV加BOM，常能帮助Excel识别中文，但不同区域设置的分隔符、日期推断和长数字显示还需导入向导核对。不要把股票代码转为整数而丢掉前导0；symbol带市场后缀更利于区分。CSV是文本数据，若存在外部自由文本以等号等开头，还应根据下游用途处理电子表格公式解释问题。

空批次不能直接pd.concat空列表，也不应创建没有可见Sheet的成功工作簿。Excel每页最多1,048,576行，表头也占一行；大批量分钟线可能更快触及限制。代码对已有目标拒绝覆盖，防止无意覆盖上一份交付。

##### 5. 分批、多个周期和长期存储

几百只股票可从100至200的小批次试起，但具体上限与请求间隔只能按账号限制配置。不要假设SDK必然对429和超时执行了可靠重试，应核对所用版本行为，保留失败批次并采用有界重试。批量成功不等于每只证券都返回完整历史。

多个周期分别调用klines.batch，并写到如daily和minute不同目录，同时记录period、adjust、请求时间及实际日期范围。多Sheet数量过大时会影响打开速度与查阅，长表CSV保留symbol更便于BI导入；持续更新则使用带唯一键的SQLite或列式存储，避免每天反复复制整个Excel。权限和费用同样应在实际账户确认，本文不作套餐保证。

##### 6. 常见问题（FAQ）

**Q：1. CSV里的中文显示乱码怎么办？**

**A：** 可用encoding="utf-8-sig"保存，再在Excel导入时明确编码、分隔符与列类型。BOM通常能改善识别，但代码列前导0和日期自动转换还需额外核对。

**Q：2. 一个Excel可以放几百个Sheet吗？**

**A：** 即使可以创建，性能和使用体验也可能很差。少量逐票查看使用多Sheet，更大范围优先分文件CSV、含symbol的长表或数据库，并保留失败项。

**Q：3. 日线和分钟线能一起导出吗？**

**A：** 可以分别用不同period获取，按周期写入不同工作簿或目录；日期与时间戳解析也分开核验，不把不同频率混为相同粒度。

**Q：4. 批量导出需要付费吗？**

**A：** 本地pandas写文件与远端数据权限是两件事。需确认账号允许的标的数量、历史深度、周期和请求频率，本文没有测试现行收费方案。

##### 7. 小结

先交付可解释的数据范围，再选择Excel或CSV。统一参数、名称去重、编码、空结果和失败清单一起做好，小规模报表才方便查看，大规模数据也能转向更合适的存储。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第154行｜如何用 Python 计算 A 股涨停价/跌停价与最小变动价位？（含创业板科创板20%）

标题：涨跌停价差一分钱怎么办？用Python把价格基准、规则和tick逐项核对

摘要：核对涨跌停价时，先看该证券该交易日的限制和参考价，再看最小报价单位与舍入；元数据中的上下限可以辅助查询，但还需确认有效日期，不能把所有股票简单套成昨收乘1.1。

正文：

**一句话回答：**核对涨跌停价时，先看该证券该交易日的限制和参考价，再看最小报价单位与舍入；元数据中的上下限可以辅助查询，但还需确认有效日期，不能把所有股票简单套成昨收乘1.1。

##### 1. 先回答“按什么价格、哪一天的规则”

看到差一分钱，往往先怀疑Python的小数处理；真正应从价格基准查起。除权除息日的参考价可能与上一交易日未复权收盘不同，复权历史K线也不是可以直接拿来报单的价格。与此同时，同一证券的限制可能随上市阶段或规则修订变化，今天查到的元数据不能无条件用到几年前。

为了理解板块差别，可用主板10%、创业板和科创板20%、北交所30%这些常见制度情形作为例子。部分风险警示证券历史上使用过5%，这并不意味着当前所有ST都是5%。新股前若干交易日、特殊恢复交易等情况，应阅读对应交易所当时适用的安排，不能从股票简称和代码前缀直接下结论。

##### 2. 字段怎样帮助检查，而不是替代检查

建议把证券代码、名称、参考价、上限、下限和tick一起保存，上市日期与股本字段也留在审计表里。limit_up、limit_down负责价格范围；tick_size告诉你最小报价单位；listing_date帮助识别是否可能在上市初期；total_shares和float_shares主要用于股本、市值分析，不参与简单乘法定价。

| 代码 | 假设基准价 | 上限示例 | 下限示例 | tick示例 |
| --- | --- | --- | --- | --- |
| 600519.SH | 1285.13 | 1413.64 | 1156.62 | 0.01 |
| 000001.SZ | 11.85 | 13.04 | 10.67 | 0.01 |
| 300750.SZ | 338.06 | 405.67 | 270.45 | 0.01 |

这是便于讲解的无日期数字例子，不是当前报价或此次实测。第一行在假设10%时，1413.643按0.01单位变为1413.64；第二行的13.035则揭示半分处舍入的重要性。最后一行用20%的假设得到405.67与270.45，不能据此保证该股票任意交易日都适用该范围。

##### 3. 给查询、手算和空间计算分别设门槛

```python
from decimal import Decimal, ROUND_HALF_UP
import math
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def positive(value):
    try:
        number = float(value)
        return number if math.isfinite(number) and number > 0 else None
    except (TypeError, ValueError):
        return None

def limits_table(symbols):
    items = qd.instruments.batch(symbols)
    quotes = qd.quotes.get(symbols=symbols, to_dataframe=True)
    if quotes is None or not {"symbol", "prev_close"}.issubset(quotes.columns):
        raise ValueError("missing quote fields")
    if quotes.symbol.duplicated().any():
        raise ValueError("duplicate symbol in quote response")
    prev = dict(zip(quotes.symbol, quotes.prev_close))
    by_symbol = {item["symbol"]: item for item in items}
    rows = []
    for symbol in symbols:
        item = by_symbol.get(symbol, {})
        ext = item.get("ext") or {}
        up, down, tick = (positive(ext.get(k)) for k in
                          ["limit_up", "limit_down", "tick_size"])
        valid = up is not None and down is not None and tick is not None and up >= down
        rows.append({"symbol": symbol, "name": item.get("name", ""),
                     "prev_close": positive(prev.get(symbol)),
                     "limit_up": up, "limit_down": down, "tick_size": tick,
                     "listing_date": ext.get("listing_date"),
                     "total_shares": ext.get("total_shares"),
                     "float_shares": ext.get("float_shares"),
                     "check": "待核对适用交易日" if valid else "字段缺失或异常"})
    return pd.DataFrame(rows)

def round_to_tick(reference, ratio, tick="0.01"):
    # reference 必须是该交易日适用的价格基准，ratio 带正负号。
    base, rate, step = Decimal(str(reference)), Decimal(str(ratio)), Decimal(str(tick))
    if not all(x.is_finite() for x in (base, rate, step)):
        raise ValueError("non-finite value")
    if base <= 0 or step <= 0 or 1 + rate <= 0:
        raise ValueError("invalid reference, ratio or tick")
    units = (base * (1 + rate) / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return units * step

def infer_ratio(reference, limit_up):
    base, up = positive(reference), positive(limit_up)
    if base is None or up is None:
        return None
    return up / base - 1  # 仅诊断；舍入会导致偏离名义比例。

def limit_room(symbol, dates_verified=False):
    if not dates_verified:
        raise ValueError("verify quote and metadata target date before computing")
    item = qd.instruments.get(symbol)
    ext = item.get("ext") or {}
    q = qd.quotes.get(symbols=[symbol], to_dataframe=True)
    if q is None or q.empty:
        raise ValueError("quote unavailable")
    q = q.loc[q.symbol == symbol]
    if len(q) != 1:
        raise ValueError("quote symbol mismatch or duplicate")
    last, up, down = (positive(v) for v in
                       [q.iloc[0]["last_price"], ext.get("limit_up"), ext.get("limit_down")])
    if None in (last, up, down) or down > up or not down <= last <= up:
        raise ValueError("invalid values or inconsistent snapshot")
    return {"symbol": symbol, "last": last,
            "to_limit_up_pct": (up/last-1)*100,
            "to_limit_down_pct": (down/last-1)*100}

# 以下仅示意调用；未在本文运行：
# table = limits_table(["600519.SH", "000001.SZ", "300750.SZ"])
# universe = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
# 再将 universe.symbol 去重并按实际限额分批调用 limits_table。
# print(round_to_tick("11.85", "0.10"))  # 数学例子：13.04
```
这里保留了单只与批量两种接口，以及可选的全市场入口；没有实际运行。查询结果的check列即使显示待核对，也没有完成日期验收。只有取得证据确认报价和元数据同日、同品种、同口径后，才能把dates_verified设为True；缺乏日期依据时继续保留阻断。

##### 4. 为什么不用一个round解决所有情况

把price/tick四舍五入再乘tick，表达的是“整数报价单位”思路，但Python的round不是所有交易规则所说的四舍五入，二进制浮点还会放大半分边界的不确定。示例采用Decimal字符串输入与ROUND_HALF_UP，明确演示半入规则；其他品种若规则不同，应换成相应方法，不把这个函数当成全市场权威定价器。

infer_ratio返回上限相对参考价的变化率，只能粗略辅助检查。限价经过tick取整，推出来的比例会偏离名义值，直接保留两位小数可能掩盖错误。上下限字段缺失或为0，既可能是数据不全，也可能涉及特殊规则，不能在不知道原因时解释为当日不设涨跌停。

##### 5. “距涨停还有多少”也有前提

代码中的上行空间是(up/last−1)×100，下行空间是(down/last−1)×100。它们相对当前价衡量，后者通常为负，不是股票从昨收已经涨跌了多少。报价若超出元数据范围，应先检查日期、延迟和规则，不急着给出负上行空间这样的误导结果。价格触板也不等于封板，更不能证明买单能成交。

要全市场分析，可先取CN_Stock代码，分批读取instruments，并对请求和返回清单逐一核对。权限、批量上限及历史可用性以当前账号为准；历史研究应找对应日期资料。上市、停牌恢复、除权和规则调整的核验成本不能由一句“接口已经处理好”省掉。

##### 6. 常见问题（FAQ）

**Q：1. 乘10%得到的数字为什么和行情终端不同？**

**A：** 可能是参考价不一致，也可能是tick、取整规则、适用比例或日期错误。先核对这些条件，再看浮点与Decimal，不能把所有差异都归咎于小数。

**Q：2. 是不是记住主板10%、创业板科创板20%、北交所30%即可？**

**A：** 这些是理解制度的常见例子，不是覆盖所有日期和证券状态的查询表。风险警示、新上市及特殊交易安排需另行确认，代码前缀不能替代规则证据。

**Q：3. 全市场可以一起查询吗？**

**A：** 在账号具备相应权限时，可以由行情股票池生成去重列表，再按额度分批读元数据。仍需记录缺项、时间和错误，不能把当前批次当历史日完整快照。

**Q：4. 是否一定要购买付费服务？**

**A：** 要看实际需要的元数据范围、行情时效、历史深度和批量权限。本文没有测试当前套餐，也不替服务方承诺免费或收费边界。

##### 7. 小结

将“取到字段”和“确认有效”分成两个步骤，价格差异才有可靠排查路径。先锁定规则与日期，再核对参考价、tick和舍入，最后才计算到上下限的空间。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-13_1300_B_csdn -->
#### CSDN

来源：Sheet2 第148行｜A股分钟级和 Level-2 数据，个人有正规 API 能买吗？多少钱？

标题：分钟线和Level-2怎么区分：Python五档盘口与可见委比示例

摘要：分钟线描述一段时间的聚合量价，Level-2涉及更细的委托、成交或深度产品，二者不是同一种数据。这里的SDK提供分钟、快照与五档盘口，不把五档或高频轮询包装成交易所逐笔与完整队列。

正文：

**一句话回答：**分钟线描述一段时间的聚合量价，Level-2涉及更细的委托、成交或深度产品，二者不是同一种数据。这里的SDK提供分钟、快照与五档盘口，不把五档或高频轮询包装成交易所逐笔与完整队列。

##### 1. 四种信息层次分别能回答什么

| 数据层次 | 能看到的有限信息 | 不能据此恢复 |
| --- | --- | --- |
| quotes快照 | 最新价、涨跌幅等某时点状态 | 两次更新之间的全部事件 |
| 分钟K线 | 周期内开高低收及量额聚合 | 每一笔成交顺序和委托队列 |
| depth五档 | 买卖最多各五档的可见价量 | 十档、逐笔委托、队列明细 |
| 授权Level-2产品 | 具体合同约定的更深/逐笔数据 | 不超出对应市场产品规范和许可 |

“分钟级”是采样周期，“Level-2”是行情产品和信息深度，频率相近也不能互换。某个快照历史描述约3秒刷新，不代表端到端延迟恰好3秒，更不等于连续逐笔推送。

##### 2. 先取分钟与五档，正确处理可见档位

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境提供，不输出真实凭证。
```

```python
from quantdash import QuantDash
import numpy as np
qd = QuantDash()

k5 = qd.klines.get("600519.SH",period="5m",count=48,
                    adjust="none",to_dataframe=True)
if k5 is None or k5.empty:
    print("历史分钟为空，核对权限与日期")
else:
    print(k5.tail(3)[["trade_time","open","high","low","close","volume"]])
today = qd.klines.intraday("600519.SH",to_dataframe=True)
print("分时返回数",0 if today is None else len(today))
# 还需按实际时间戳排序、确认返回交易日及末根是否完成。

def visible_book(depth):
    result = {}
    totals = {}
    for side in ["bid","ask"]:
        prices = np.asarray(depth[side+"_prices"],dtype=float)
        volumes = np.asarray(depth[side+"_volumes"],dtype=float)
        if len(prices) != len(volumes) or len(prices) > 5:
            raise ValueError("本例五档结构与实际响应不一致")
        if not np.isfinite(prices).all() or not np.isfinite(volumes).all():
            raise ValueError("盘口存在非有限值")
        if (prices < 0).any() or (volumes < 0).any() or ((prices == 0)&(volumes > 0)).any():
            raise ValueError("盘口价量异常")
        mask = prices > 0
        result[side] = list(zip(prices[mask].tolist(),volumes[mask].tolist()))
        totals[side] = float(volumes[mask].sum())
    denominator = totals["bid"]+totals["ask"]
    result["visible_imbalance"] = (totals["bid"]-totals["ask"])/denominator if denominator > 0 else None
    return result

book = visible_book(qd.depth.get("600519.SH"))
print("可见买档",book["bid"],"可见卖档",book["ask"])
ratio = book["visible_imbalance"]
print("可见档位委比", "不可定义" if ratio is None else f"{ratio:+.2%}")
```

分钟5m48根是约240标称分钟的数量级，不能确认完整一天；intraday返回也需检查日期、时区和未完成K线。深度数组必须把同一侧价格和数量按位置配对，不能排序价格后忘记同步数量。

委比只使用本次可见有效档位，买卖数量单位应相同。无挂单时分母为0，不能填成0后说多空平衡；挂单随撤单或新增快速变化，静态委比也不是实际成交方向或预测概率。

##### 3. 个人渠道与成本按产品拆开核对

历史/当日分钟、实时快照和五档可通过对应行情接口申请使用，具体可得范围、延迟与容量以当前权限为准。Level-2则应寻找具有相应交易所授权、且许可覆盖用途的数据方或券商终端；不能笼统说个人一概买不到，也不能凭终端能看就认为程序可以导出或转售。

| 需求 | 本篇路径 | 成本与权利核对点 |
| --- | --- | --- |
| 历史分钟 | klines.get周期参数 | 深度、更新、回溯与调用额度 |
| 当日走势 | intraday | 日期语义、交易时段和缓存 |
| 五档 | depth.get | 可见档数、快照时点与数量单位 |
| 逐笔/十档/队列 | 授权范围内的专门产品 | 终端/账户/数据使用许可、导出和展示范围 |

收费可能与产品、终端或授权用途有关，本文没有当前报价。选择前先列研究真正需要的事件与时序，不能以“多数个人够用”替代需求验证。

##### 4. 封板与交易路径的限制

最新价等于同日limit_up，加上买一可见挂单，可以描述某一时点的价格和盘口，但不能证明全天未开板、挂单可成交，或你的委托排队位置。若研究队列和逐笔撤单，需要五档快照以外的证据。

分钟线跨除权日拼接要明确价格调整；当日无事件也不等于数据没有漏数。两次快照之差可能同时混入成交、撤单与新委托，不能直接当成交量。是否需要更细数据，应由具体研究问题和授权范围决定，而不是为了追求标签升级。

##### 5. 常见问题（FAQ）

**Q：1. QuantDash是否提供Level-2，价格多少？**

**A：** 本篇功能边界是分钟、快照和五档，不包含交易所逐笔、十档或完整委托队列。Level-2需另向具备相应用途授权的渠道确认产品与报价，不在这里推测费用。

**Q：2. 封板研究一定要Level-2吗？**

**A：** 取决于要验证的结论。某时点价格及可见买一挂单可由五档与限制价描述，完整排队结构、逐笔事件和可成交判断则不能由此保证；不把数据层次直接变成交易建议。

**Q：3. 分钟数据有固定的免费范围吗？**

**A：** 历史长度、标的、频率和批量能力以当前账号权限及官方说明为准。不保留旧套餐名、免费数量或升级号召，也不从一次成功推断无限可用。

##### 6. 小结

先定义问题所需的信息粒度，再选择能合法取得的字段与时间范围。把分钟聚合、五档可见量和逐笔队列分开，正确保留空档与未知，就不会让一个简单盘口指标承担它没有提供的市场信息。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第89行｜A股数据 API 免费还是付费？（个人预算年 1000 内怎么选）

标题：个人年预算1000元怎样选A股数据：需求清单与总成本核算

摘要：先列所需数据类型、历史与实时范围、调用规模和授权用途，再把订阅、许可、存储与维护时间一起纳入预算。年1000元是一项预算约束，不足以推断某套餐必然够用；行情、财务与交易通道也不能按同一个价格包比较。

正文：

**一句话回答：**先列所需数据类型、历史与实时范围、调用规模和授权用途，再把订阅、许可、存储与维护时间一起纳入预算。年1000元是一项预算约束，不足以推断某套餐必然够用；行情、财务与交易通道也不能按同一个价格包比较。

##### 1. 免费与付费不是质量和权利的二分法

免费接口可能满足特定日频研究，也可能需要较多维护；收费接口同样需要验证覆盖、时间戳、修订政策、错误与限频。不能笼统说免费必不稳、付费就有SLA或商业用途自动获准。

所谓零订阅费不等于零总成本，维护工时乘时间价值、存储网络和授权限制都应核算。反过来，不能未经记录就认定维护费一定超过某个套餐；这需要自己的运行经验与实际报价，而不是推广口号。

##### 2. 按需求建立可比较的候选表

| 需求与预算情形 | 可评估路径 | 必查条件 |
| --- | --- | --- |
| 零订阅预算、日频历史 | Baostock、AkShare等具体入口 | 历史深度、字段与使用规则 |
| 财务或另类资料为主 | Tushare Pro、AkShare或其他授权来源 | 接口权益、公告可知时间、修订 |
| 实时快照或五档 | 对应行情API，如本文SDK | 更新语义、容量、数据许可 |
| 全市场批量或跨市场 | 具备相应能力的接口组合 | 池范围、频率、币种和时区 |
| 多类数据与机构服务要求 | Wind、Choice、通联等具体产品 | 合同覆盖、服务承诺及费用 |

这里不把任何候选说成预算内必然可买。不同产品的权益与价格会变化，积分制也不等于所有财务接口均无条件可用。

##### 3. 用小范围读取检查字段，不把成功一次叫稳定

```bash
python -m pip install quantdash pandas
# QUANTDASH_API_KEY在安全环境中配置。
```

```python
from quantdash import QuantDash
import pandas as pd
qd = QuantDash()
kl = qd.klines.get("600519.SH",period="1d",count=250,
                    adjust="forward",to_dataframe=True)
q = qd.quotes.get(symbols=["600519.SH","000001.SZ"],to_dataframe=True)
if kl is None or kl.empty:
    print("日线为空，需要核对标的、范围、日期与权限")
else:
    print("日线行数",len(kl),"字段",list(kl.columns))
required = ["symbol","last_price","ext.change_pct"]
if q is None or q.empty or not set(required).issubset(q.columns):
    print("快照不具备本例所需字段，不当作已验收")
else:
    print(q[required].to_dict("records"))

def inspect_full_market():
    try:
        full = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
        return {"status":"returned","rows":0 if full is None else len(full)}
    except Exception as error:
        # 不能把所有网络、服务或参数错误都解释为权限不足。
        return {"status":"error_needs_classification","error_type":type(error).__name__}
# 仅在账号许可该范围时调用，并根据真实契约分类错误。
# print(inspect_full_market())

def annual_total(subscription, license_fee, storage_network, maintenance_hours, hour_value):
    costs = [subscription, license_fee, storage_network, maintenance_hours, hour_value]
    if any(x < 0 for x in costs):
        raise ValueError("成本输入不能为负")
    return subscription + license_fee + storage_network + maintenance_hours*hour_value
# 使用自己的真实报价和维护估计代入；本文没有填写供应商当前价格。
```

单股250根日线和两股快照只检验这组输入，不证明全市场权限、历史完整性或长期可用性。完整验收还需排序、缺数、单位、截止时点与独立对照。全市场异常按真实类型分类，不能捕获任意异常后统一输出“需要升级”。

代码不包含当前价格查询，也没有运行。本篇没有某个现行套餐、固定免费额度或订阅报价的依据；它展示的是可复核需求的流程，不是购买动作。

##### 4. 行情与财务的缺口要单独记账

本篇QuantDash定位是行情层：K线、快照、五档、分钟、事件与标的资料。财务报表、龙虎榜、北向、公告研报情绪、历史指数成分等不因此自动包含；如果核心问题是这些资料，不能把行情预算当已经买齐。

组合多个来源可以补范围，但需分别核对授权、代码和时点。跨源价格或财报直接拼接可能有复权基准、单位与可知日期冲突，不能因为都返回DataFrame就当作兼容。把预计调用量、必要字段和可接受延迟固定后，再比较真实年成本；保留试验记录比反复问“免费够不够”更有帮助。

##### 5. 常见问题（FAQ）

**Q：1. 个人年1000元能覆盖全部需求吗？**

**A：** 无法仅凭预算数字保证。要用所需市场、字段、历史、频率与商业用途向具体产品核对报价，并计入维护和存储；若还需要财务或另类数据，应单独评估。

**Q：2. 免费权益能否扫描全市场？**

**A：** 取决于当前账号是否被授权读取该池及其额度。少量symbols调用成功不推导universes可用，本文不保留固定免费数量或历史套餐门槛。

**Q：3. Tushare积分与行情API能组合吗？**

**A：** 技术上可在各自合法授权范围内组合，但需处理代码、日期、字段和修订差异。组合不等于默认低价或权限互通，具体接口权益与费用仍分别核对。

##### 6. 小结

预算应围绕可量化需求和真实成本展开，而不是先选一个付费标签。把行情、财务、授权和维护拆开，再用有限样本验收字段与时点，才能知道预算换来了哪些能力，又仍缺少哪些证据。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第148行｜A股分钟级和 Level-2 数据，个人有正规 API 能买吗？多少钱？

标题：个人需要分钟数据，为什么不一定是在找Level-2？

摘要：想看走势、最新价格和前五档，与想研究逐笔委托和排队是不同需求。分钟K线是时间聚合，五档是可见盘口快照；无论轮询多快，都不能凭它们完整重建交易所逐笔或队列产品。

正文：

**一句话回答：**想看走势、最新价格和前五档，与想研究逐笔委托和排队是不同需求。分钟K线是时间聚合，五档是可见盘口快照；无论轮询多快，都不能凭它们完整重建交易所逐笔或队列产品。

##### 1. 先写研究问题，再选数据名字

如果问题是5分钟内价格如何变化，可以从分钟K线开始；如果问题是当前买卖前几档有多少挂单，五档快照可以提供部分信息；如果要知道每笔委托及队列先后，就需要不同的信息产品。不能把“更实时”与“更深层”当同一个维度。

这里使用的QuantDash入口包括klines、intraday、quotes和depth。它的五档不被扩写成十档或逐笔。Level-2具体包含哪些内容，仍要看市场、产品规范、终端与许可，不是一个脱离合同的统一包。

##### 2. 用代码看见可见盘口，也保留不知道的部分

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境提供，不输出真实凭证。
```

```python
from quantdash import QuantDash
import numpy as np
qd = QuantDash()

k5 = qd.klines.get("600519.SH",period="5m",count=48,
                    adjust="none",to_dataframe=True)
if k5 is None or k5.empty:
    print("历史分钟为空，核对权限与日期")
else:
    print(k5.tail(3)[["trade_time","open","high","low","close","volume"]])
today = qd.klines.intraday("600519.SH",to_dataframe=True)
print("分时返回数",0 if today is None else len(today))
# 还需按实际时间戳排序、确认返回交易日及末根是否完成。

def visible_book(depth):
    result = {}
    totals = {}
    for side in ["bid","ask"]:
        prices = np.asarray(depth[side+"_prices"],dtype=float)
        volumes = np.asarray(depth[side+"_volumes"],dtype=float)
        if len(prices) != len(volumes) or len(prices) > 5:
            raise ValueError("本例五档结构与实际响应不一致")
        if not np.isfinite(prices).all() or not np.isfinite(volumes).all():
            raise ValueError("盘口存在非有限值")
        if (prices < 0).any() or (volumes < 0).any() or ((prices == 0)&(volumes > 0)).any():
            raise ValueError("盘口价量异常")
        mask = prices > 0
        result[side] = list(zip(prices[mask].tolist(),volumes[mask].tolist()))
        totals[side] = float(volumes[mask].sum())
    denominator = totals["bid"]+totals["ask"]
    result["visible_imbalance"] = (totals["bid"]-totals["ask"])/denominator if denominator > 0 else None
    return result

book = visible_book(qd.depth.get("600519.SH"))
print("可见买档",book["bid"],"可见卖档",book["ask"])
ratio = book["visible_imbalance"]
print("可见档位委比", "不可定义" if ratio is None else f"{ratio:+.2%}")
```

示例保留了5m48根、当天分时与五档三个入口，核心是看清返回对象。48根不意味着完整最近一天，分时根数也不固定；实际起止日期、缺分钟与末根完成状态需要另查。

深度里可能有零价空档，没有有效挂单时委比不可定义。即使得到+80%的可见委比，也只是这一刻前几档数量偏向某侧，不等于80%上涨概率，且不能把挂单数量未经核对就改成股、手或金额。

##### 3. 为什么五档不能替代队列和逐笔

| 观察 | 可以说明 | 不能说明 |
| --- | --- | --- |
| 买一挂单较大 | 当前可见一档数量较多 | 委托是否会撤、你的队列位置 |
| 最新价等于涨停价 | 同口径时点价格在限制价 | 全天封住、下一笔一定成交 |
| 分钟成交量 | 该周期聚合后的量 | 每笔成交时间与先后 |
| 快照发生变化 | 两时点状态不同 | 变化全部来自成交 |

快照刷新曾有约3秒的历史描述，但刷新周期、网络传输、缓存与终端显示共同影响体验。不能用这句话保证当前端到端时延，也不能靠加快轮询获得不存在的逐笔事件。

##### 4. 个人可用和价格必须逐项确认

分钟与五档的具体历史长度、标的、容量和使用方式，应按账号当前范围核对。Level-2可从相应授权渠道询问，但个人能否获得、能否程序导出及如何计费，不能一概而论；终端展示权也不自动包含再分发权。

对照AkShare等其他入口时，也要看具体接口和授权，不以是否收费直接判断稳定性。跨除权日的原始分钟价格需要明确调整方案，跨市场还要另核对时区与交易时段。先做字段需求清单和小样本验收，再决定是否需要更细数据，不能凭“大家都够用”替别人作结论。

##### 5. 常见问题（FAQ）

**Q：1. 这里能拿交易所逐笔和十档吗？**

**A：** 本文所用SDK范围不包括这些Level-2内容。需要时应寻找许可覆盖实际用途的专门产品，并核对字段、导出方式与报价，不从五档接口猜出额外能力。

**Q：2. 看封单是不是五档就能完全解决？**

**A：** 五档可以展示某一时点可见买卖量，配合同日限制价可描述价格位置；但不能证明全天封板、排队结构或实际成交机会。要支持哪种结论，决定了还缺什么数据。

**Q：3. 个人分钟查询需要支付多少？**

**A：** 本篇没有当前价格或固定免费数量的依据。可读范围、历史深度与额度以账号及官方说明为准，任何价格判断都不应由历史套餐名称直接推导。

##### 6. 小结

数据不是越细就自动越适合，而是要与问题的信息要求一致。把可见状态、时间聚合和事件序列明确区分，并记录权限和样本限制，才能避免买错数据或过度解读一个快照。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-13_1500_B_csdn -->
#### CSDN

来源：Sheet2 第156行｜如何用 Python 计算已实现波动率（Realized Volatility）？用分钟线更准

标题：Python计算已实现波动率：按交易日累加分钟收益，分离隔夜与缺失

摘要：对每个完整交易日的分钟对数收益求平方和，先得到日度已实现方差，再对有效日取均值并按交易日数年化；先分日、校验时刻表，避免用总收益条数推算天数，把隔夜和缺失混在一起。

正文：

**一句话回答：**对每个完整交易日的分钟对数收益求平方和，先得到日度已实现方差，再对有效日取均值并按交易日数年化；先分日、校验时刻表，避免用总收益条数推算天数，把隔夜和缺失混在一起。

##### 1. RV、历史波动率与信息频率

日收盘收益标准差只利用每日一个结束价格，盘中来回震荡可能在收盘时互相抵消。已实现方差把更细粒度的收益平方累加，反映给定采样下的价格路径；平方根才是已实现波动率。日收益接近0不等于没有日内风险，但也不能说分钟频率在任何情况下都更准确，买卖价跳动等微观结构噪声会影响高频估计。

日频历史波动率通常是样本日收益标准差乘√252；隐含波动率则是结合期权价格与模型反推的量。RV属于事后观测，不是未来波动保证。比较时必须讲清是否包含隔夜、使用何种窗口及年化系数。

##### 2. 数据字段、采样与完整日

| 字段或参数 | 用途 | 本文检查 |
| --- | --- | --- |
| trade_date | 按交易日分组 | 按明确格式转为日期，不能用自然日凑数 |
| trade_time | 分钟标签 | 按供应商约定解析，再对照完整交易时刻表 |
| close | 对数收益输入 | 有限且正；重复时间拒绝 |
| period | 5m，也可15m/30m/60m | 频率变化需换时刻表和解释口径 |
| count | 示例240根 | 请求数量，未保证约5日全部完整 |

常规四小时交易下5分钟约48根，15分钟约16根，这只是理解数量级的示意。接口对开盘、集合竞价、午间、收盘及端点标签的约定必须实际确认。不能因为有48行就认定没有缺一根、多一根或重复标签。下面要求传入经核对的expected_times，而非擅自构造一个交易日历。

##### 3. 完整实现：日RV、20日序列与日频对照

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def realized_daily(frame, expected_times, trading_days=252):
    # expected_times: 按供应商5分钟收盘标签定义的完整交易时刻列表。
    if len(expected_times) < 2 or len(set(expected_times)) != len(expected_times):
        raise ValueError("invalid expected time grid")
    if trading_days <= 0:
        raise ValueError("trading_days must be positive")
    if frame is None or frame.empty:
        raise ValueError("no minute bars")
    d = frame.copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise").dt.normalize()
    # 本函数约定 trade_time 是 HH:MM 或 HH:MM:SS 字符串；其他格式先显式转换。
    d["clock"] = pd.to_datetime(d["trade_time"], format="%H:%M:%S", errors="coerce").dt.strftime("%H:%M")
    short = d.clock.isna()
    d.loc[short, "clock"] = pd.to_datetime(d.loc[short, "trade_time"],
                                          format="%H:%M", errors="raise").dt.strftime("%H:%M")
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(d.close).all() or (d.close <= 0).any():
        raise ValueError("non-positive or missing close")
    if d.duplicated(["trade_date", "clock"]).any():
        raise ValueError("duplicate minute bar")
    rows, excluded = [], []
    for date, group in d.groupby("trade_date", sort=True):
        g = group.sort_values("clock")
        if set(g.clock) != set(expected_times):
            excluded.append({"trade_date": str(date.date()), "bars": len(g),
                             "reason": "incomplete or unexpected time grid"})
            continue
        r = np.log(g.close / g.close.shift()).dropna()
        variance = float((r*r).sum())
        rows.append({"trade_date": date, "bars": len(g), "returns": len(r),
                     "rv_variance": variance, "rv": np.sqrt(variance)})
    daily = pd.DataFrame(rows)
    if daily.empty:
        raise ValueError("no complete trading day; do not annualize")
    daily = daily.set_index("trade_date").sort_index()
    daily["annualized_20d"] = np.sqrt(daily.rv_variance.rolling(20, min_periods=20).mean()*trading_days)
    annualized = float(np.sqrt(daily.rv_variance.mean()*trading_days))
    return daily, pd.DataFrame(excluded), annualized

def daily_historical_vol(frame, trading_days=252):
    if frame is None or frame.empty:
        raise ValueError("daily bars unavailable")
    d = frame.copy().sort_values("trade_date")
    if d.trade_date.duplicated().any():
        raise ValueError("duplicate daily date")
    close = pd.to_numeric(d.close, errors="coerce")
    if not np.isfinite(close).all() or (close <= 0).any():
        raise ValueError("invalid daily close")
    r = np.log(close / close.shift()).dropna()
    if len(r) < 2:
        raise ValueError("too few daily returns")
    return float(r.std(ddof=1)*np.sqrt(trading_days))

# 取数示例未执行。240是请求根数，不能保证恰好5个完整日。
# minute = qd.klines.get("600519.SH", period="5m", count=240,
#                        adjust="forward", to_dataframe=True)
# daily_bars = qd.klines.get("600519.SH", period="1d", count=60,
#                            adjust="forward", to_dataframe=True)
# 完成交易时刻表和样本日期核对后，调用 realized_daily(minute, expected_times)。
```
函数按每一日内部close-to-close计算，48根收盘标签通常形成47个收益，排除了前一日最后价格到当日第一根的跨夜跨开盘段。因此它是指定收盘网格内的日内RV，不覆盖开盘至第一根收盘的首段；若要覆盖首段，可在确认第一根open口径后另加log(first_close/first_open)平方。午间相邻两个收盘价之间的变化仍在序列中，需在报告里声明。

##### 4. 年化不能靠len(r)/48猜天数

记一天的平方和为Vd，本文样本年化为sqrt(mean(Vd)×T)，T默认252，实际应按研究市场约定；日度RV则是sqrt(Vd)，20日序列使用20个有效观测日的方差均值后开根。若中间有不完整日被排除，20个有效日可能跨越更多交易日，应单独报告排除表，不能称为连续20个交易日窗口。

跨日直接shift会把隔夜跳空并入第一条收益，总条数除以48也无法辨别首尾残日。若研究目标是全天风险，应以同口径的前收盘到开盘收益单独记录隔夜方差，再明确组合方式；不能把隔夜排除说成全天风险变小。数据缺口、停牌和异常成交也可能使RV偏大或偏小，不应只归因于采样频率。

##### 5. 对比与解释，不制造当次结果

例如annualized_vol=0.1423，只能解释为14.23%的年化量级，不是贵州茅台当前波动率或本次代码结果。这里没有运行240根分钟线查询，也没有核验该数值。几天样本的年化量不稳定，应报告样本日期、有效日和被排除日，并研究更长滚动区间。

日频例子保留60根日线，默认可用于演示标准差公式，但与约五天分钟窗口并非同窗口可比。正式比较应先对齐日期与隔夜定义，使用相同可用范围，再讨论差异。前复权减少除权机械缺口，仍要保留快照，核对服务是否对所选分钟历史提供一致调整。分钟频率、历史深度与费用以账号权限为准。

##### 6. 常见问题（FAQ）

**Q：1. RV、历史波动率和隐含波动率分别是什么？**

**A：** RV来自细粒度收益平方和，历史波动率常指日收益标准差，隐含波动率来自期权定价模型。它们的时间尺度、隔夜覆盖与统计定义可能不同，不能只比较一个百分数。

**Q：2. 为什么算出的RV异常大？**

**A：** 先查价格单位、异常值、复权、重复或缺失标签，再核对是否混入隔夜跳变以及高频噪声。5m或15m可作敏感性比较，但降低频率不保证自动正确。

**Q：3. 能生成滚动日度序列吗？**

**A：** 可以，每日先输出方差和平方根，再对日方差做20个有效日滚动均值与年化。要同时保存剔除日期，否则不能声称是无间断20日估计。

**Q：4. 分钟数据是否要付费？**

**A：** 取决于当前账号开放的周期、历史长度和请求量。本文未验证现行套餐，只有本地公式与静态语法检查，不保证免费权限。

##### 7. 小结

RV的关键是定义清楚采样区间，而不只是写出平方和。按日核验网格、说明首段与隔夜是否覆盖、使用实际有效日数，才能把分钟RV与日频指标放到可比较的框架里。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第97行｜如何用 Python 自建一个股票指数？（流通市值加权 vs 等权，自选股篮子）

标题：Python自建股票指数：固定成分、基期市值权重与等权买入持有对照

摘要：先对齐成分股价格，再用明确基准日的价格与股本确定初始市值权重，把各股归一化价格相对数加权到1000点；同时计算期初等权买入持有序列，并明确当前股本快照不能冒充历史时点可得权重。

正文：

**一句话回答：**先对齐成分股价格，再用明确基准日的价格与股本确定初始市值权重，把各股归一化价格相对数加权到1000点；同时计算期初等权买入持有序列，并明确当前股本快照不能冒充历史时点可得权重。

##### 1. 先写清楚这是哪一种指数

自选股、行业篮子或持仓组合可以用一条自定义指数跟踪，但“加权”需要给出具体编制规则。基点1000只是尺度，换成100不会改变相对涨跌。流通股本与总股本反映不同范围，两种权重不能混称；自由流通调整、成分筛选、分级靠档、除数维护等官方指数规则，也不是几行求和可以复制的。

本文固定五只成分，用同一口径前复权价格计算相对走势。股本接口如果只返回当前快照，用它回看历史就带有事后信息，只能标记为回溯描述，不能声称是当时可实施的回测。需要历史可交易指数时，必须取得当期股本、历史成分与公告生效信息，本文没有这些数据，也不伪造。

##### 2. 元数据、复权与基期输入

| 元数据 | 含义 | 用法与限制 |
| --- | --- | --- |
| float_shares | 流通股数 | 需明确股本口径和快照日期 |
| total_shares | 总股数 | 可研究总市值权重，但不是自由流通股本 |
| listing_date | 上市日期 | 核对成分在样本期是否存在 |
| tick_size | 最小报价单位 | 不直接构成指数权重 |

市值量纲是未复权价格×对应股本。不能把每只股票缩放因子不同的前复权价格直接乘当前真实股数，再把总和称为真实历史流通市值。更透明的近似是用基期不复权价格和明确股本快照确定初始权重，再用前复权价格除以各自基期价格形成相对数。这样保留价格相对变化，但是否代表含分红再投资的总收益指数，还取决于调整定义，不能一概宣称。

##### 3. 完整代码：取数、对齐、权重和两条序列

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
SYMBOLS = ["600519.SH", "000001.SZ", "601398.SH", "600036.SH", "000858.SZ"]

def load_snapshot(symbols):
    items = qd.instruments.batch(symbols)
    mapping = {it["symbol"]: it for it in items}
    shares = {}
    for symbol in symbols:
        value = (mapping.get(symbol, {}).get("ext") or {}).get("float_shares")
        number = float(value) if value is not None else np.nan
        if not np.isfinite(number) or number <= 0:
            raise ValueError("missing or invalid float_shares: " + symbol)
        shares[symbol] = number
    batch = qd.klines.batch(symbols, period="1d", count=250,
                            adjust="forward", to_dataframe=True)
    closes = {}
    for symbol in symbols:
        d = batch.get(symbol)
        if d is None or d.empty:
            raise ValueError("component bars unavailable: " + symbol)
        d = d.copy()
        d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
        if d.trade_date.duplicated().any():
            raise ValueError("duplicate date: " + symbol)
        s = pd.to_numeric(d.set_index("trade_date").close, errors="coerce").sort_index()
        if not np.isfinite(s).all() or (s <= 0).any():
            raise ValueError("invalid close: " + symbol)
        closes[symbol] = s
    panel = pd.DataFrame(closes).sort_index()
    excluded_dates = panel.index[panel.isna().any(axis=1)]
    px = panel.dropna()
    if px.empty:
        raise ValueError("no common observation dates")
    return px, pd.Series(shares), excluded_dates

def build_index(px, shares, base_raw_close, base=1000.0):
    # base_raw_close: px首日同日期的不复权收盘；shares须具备明确快照日期。
    if not np.isfinite(base) or base <= 0 or px.empty:
        raise ValueError("invalid base")
    shares = pd.Series(shares).reindex(px.columns)
    raw = pd.Series(base_raw_close).reindex(px.columns)
    check = pd.DataFrame({"shares": shares, "raw_close": raw})
    if not np.isfinite(check.to_numpy()).all() or (check <= 0).any().any():
        raise ValueError("incomplete base capitalization inputs")
    cap = shares * raw
    weights = cap / cap.sum()
    relatives = px.div(px.iloc[0])
    # 期初固定权重、随后随价格漂移，不是每日重新等权。
    cap_snapshot = relatives.mul(weights).sum(axis=1) * base
    equal_buy_hold = relatives.mean(axis=1) * base
    return pd.DataFrame({"cap_snapshot_weighted": cap_snapshot,
                         "equal_buy_hold": equal_buy_hold}), weights

# 未执行；先记录share_snapshot_as_of，并查证px首日的不复权价格：
# px, shares, excluded = load_snapshot(SYMBOLS)
# raw_at_base = ...  # 必须按同一个基准日逐成分提供真实资料，不能填当前报价
# idx, weights = build_index(px, shares, raw_at_base, base=1000.0)
```
base_raw_close为必需的外部核验输入，示例没有填入臆造价格。若股本是当前快照而非基日快照，输出必须写明“当前股本快照加权的历史描述”。不要把当前报价拿来填基期价格，也不要把未提供的股本默认为0，静默删除成分对结果的影响可能很大。

##### 4. 三种看似相近但不同的权重逻辑

固定股本下的未复权市值加权可写成sum(Pt×Q)除以基期总市值再乘基点，前提是股本、公司行动和除数处理一致。本文使用基期权重乘归一化价格相对数，是便于说明的固定起始配置。等权对照是每只股票初始同权、随后权重漂移的买入持有组合，并非每天卖出涨得多的股票、买入跌得多的股票实现每日再平衡。

例如某一历史演示里两条序列出现969.78和923.50，只能说明在那组假设下市值配置与等权配置表现不同；没有成分贡献分解，不能据此断言“小盘股整体一定更差”。这里未运行查询，也没有对应当前组合净值。若大权重成分主导，可检查weights、做贡献分解或研究权重上限，但加上限后要明确再平衡规则及成本。

##### 5. 缺失日、动态成分与落地约束

dropna保留所有成分共同有观测的日期，代价是丢掉任意一只缺失的日子。函数返回excluded_dates，不能把缩短的序列当完整交易日轨迹。前值填充可以用于有依据的停牌估值政策，不能填补上市前或退市后不存在的价格，也不能暗示停牌期能成交。

增发、回购、除权和成分进出会改变权重或除数；动态指数必须按日期维护成分表、生效时间与调整方法。选用今天存续的股票回看还可能有幸存者偏差。批量日线、元数据历史范围与费用以实际账号为准，示例只提供静态方法，不保证现行套餐或所有股本字段都可用。

##### 6. 常见问题（FAQ）

**Q：1. 流通市值权重和总市值权重该选哪种？**

**A：** 取决于想观察可流通范围还是公司总规模。选择float_shares或total_shares只是输入的一部分，还需确保股数日期、单位与价格基准一致；自由流通调整另有规则。

**Q：2. 指数几乎跟着一只大盘股走怎么办？**

**A：** 先检查基期权重和各成分贡献。可以加入期初等权对照或研究权重上限，但不要把期初等权买入持有误称为每日再平衡等权指数。

**Q：3. 新股加入、退市剔除能处理吗？**

**A：** 可以扩展为带日期的成分与除数维护体系，先约定进入退出时点、公告信息可得性、停牌估值和再平衡成本。当前函数是固定成分教学版本，没有自动完成这些工作。

**Q：4. 构建指数需要付费数据吗？**

**A：** 本地归一化计算不等于相关历史资料免费。需要核实元数据、历史股本、日线深度和批量权限，本文未验证收费与可用范围。

##### 7. 小结

自建指数首先是一套明确的编制约定。锁定成分、基期价格、股本时点、复权及缺失处理，再区分市值起始配置与等权买入持有，才能解释指数究竟跟踪了什么。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第156行｜如何用 Python 计算已实现波动率（Realized Volatility）？用分钟线更准

标题：分钟线算波动率更准吗？Python实现日内RV并讲清隔夜、窗口和年化

摘要：分钟收益平方和能补充日收盘价没有展示的路径信息，但结果取决于采样、噪声与区间；按日检查完整数据，分别说明日内、隔夜和年化口径，比简单把240根数据当五天更重要。

正文：

**一句话回答：**分钟收益平方和能补充日收盘价没有展示的路径信息，但结果取决于采样、噪声与区间；按日检查完整数据，分别说明日内、隔夜和年化口径，比简单把240根数据当五天更重要。

##### 1. 先区分三个常被混叫的波动率

一只股票盘中大涨大跌后回到昨收，单日收盘收益接近0，却有明显日内风险。日频历史波动率利用一串日收益的标准差；已实现波动率利用更高频率下每段收益的平方和；隐含波动率则是从期权价格结合模型推导。三者观察角度不同，RV不会因为频率高就自动成为未来风险的真值。

尤其在一分钟等较细频率下，微观结构噪声、买卖报价跳动和异常成交可能放大估计。5分钟或15分钟是可以研究的折中，而不是无条件更优的频率。需要在同一日期范围检查采样敏感性，并对隔夜是否计入给出明确说明。

##### 2. 用完整日而非条数估算样本长度

日度方差定义为同一交易日内若干对数收益的平方和；对完整日的方差取平均再乘年交易日数，最后开根得到年化。日RV是当日方差开根，不能把这两个单位混称。年化系数252是约定，不是所有年份都恰有252个交易日。

5分钟数据在常规四小时交易中约48根，15分钟约16根，但240根请求未必覆盖恰好五个完整日，起止日可能只有半天。还必须按接口确认trade_date、trade_time和close的含义，核对开盘与收盘标签、集合竞价及午间安排。本文让调用者提供已核验的完整时刻列表；只数行数会漏过同数量的缺失加重复。

##### 3. 把计算路径写成可审计函数

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def realized_daily(frame, expected_times, trading_days=252):
    # expected_times: 按供应商5分钟收盘标签定义的完整交易时刻列表。
    if len(expected_times) < 2 or len(set(expected_times)) != len(expected_times):
        raise ValueError("invalid expected time grid")
    if trading_days <= 0:
        raise ValueError("trading_days must be positive")
    if frame is None or frame.empty:
        raise ValueError("no minute bars")
    d = frame.copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise").dt.normalize()
    # 本函数约定 trade_time 是 HH:MM 或 HH:MM:SS 字符串；其他格式先显式转换。
    d["clock"] = pd.to_datetime(d["trade_time"], format="%H:%M:%S", errors="coerce").dt.strftime("%H:%M")
    short = d.clock.isna()
    d.loc[short, "clock"] = pd.to_datetime(d.loc[short, "trade_time"],
                                          format="%H:%M", errors="raise").dt.strftime("%H:%M")
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(d.close).all() or (d.close <= 0).any():
        raise ValueError("non-positive or missing close")
    if d.duplicated(["trade_date", "clock"]).any():
        raise ValueError("duplicate minute bar")
    rows, excluded = [], []
    for date, group in d.groupby("trade_date", sort=True):
        g = group.sort_values("clock")
        if set(g.clock) != set(expected_times):
            excluded.append({"trade_date": str(date.date()), "bars": len(g),
                             "reason": "incomplete or unexpected time grid"})
            continue
        r = np.log(g.close / g.close.shift()).dropna()
        variance = float((r*r).sum())
        rows.append({"trade_date": date, "bars": len(g), "returns": len(r),
                     "rv_variance": variance, "rv": np.sqrt(variance)})
    daily = pd.DataFrame(rows)
    if daily.empty:
        raise ValueError("no complete trading day; do not annualize")
    daily = daily.set_index("trade_date").sort_index()
    daily["annualized_20d"] = np.sqrt(daily.rv_variance.rolling(20, min_periods=20).mean()*trading_days)
    annualized = float(np.sqrt(daily.rv_variance.mean()*trading_days))
    return daily, pd.DataFrame(excluded), annualized

def daily_historical_vol(frame, trading_days=252):
    if frame is None or frame.empty:
        raise ValueError("daily bars unavailable")
    d = frame.copy().sort_values("trade_date")
    if d.trade_date.duplicated().any():
        raise ValueError("duplicate daily date")
    close = pd.to_numeric(d.close, errors="coerce")
    if not np.isfinite(close).all() or (close <= 0).any():
        raise ValueError("invalid daily close")
    r = np.log(close / close.shift()).dropna()
    if len(r) < 2:
        raise ValueError("too few daily returns")
    return float(r.std(ddof=1)*np.sqrt(trading_days))

# 取数示例未执行。240是请求根数，不能保证恰好5个完整日。
# minute = qd.klines.get("600519.SH", period="5m", count=240,
#                        adjust="forward", to_dataframe=True)
# daily_bars = qd.klines.get("600519.SH", period="1d", count=60,
#                            adjust="forward", to_dataframe=True)
# 完成交易时刻表和样本日期核对后，调用 realized_daily(minute, expected_times)。
```
主流程保留了5m、count=240的取数和1d、count=60的日频比较示意，均没有在本次运行。若日期或时间标签不是例中的字符串格式，应按服务约定显式转换。所有价格须为正且有限，不要用0填充缺失后再取对数。

##### 4. 被排除的区间也要说明

这份实现只计算同日收盘网格之间的变化，首根没有同日上一根，因此不会把前一天最后收盘到当日第一根收盘混入。48根通常只产生47条收益，开盘至第一根收盘的部分同样没有覆盖；需要完整日内段时，先核验第一根open，再单独补入该段对数收益平方。午休前后相邻收盘仍相连，描述口径时也应写明。

隔夜风险不能通过删除一条跨日收益就视为不存在。如果目标是从前收盘到当日收盘的全天风险，应独立取同口径前收盘和开盘，区分隔夜与日内两部分。除权造成的机械跳空、停牌恢复和市场事件也应分别调查。异常大数不一定全由隔夜导致，小数也不代表数据正确。

##### 5. 怎样读输出并与日频比较

输出daily保留每个有效日的根数、收益数、方差与RV，excluded保留不完整网格日期，annualized来自有效日方差均值。20日滚动列需要20个有效观测；若中间剔除了交易日，时间跨度就会变长，所以不能宣称连续20个交易日。

若示意结果为0.1423，显示时可写14.23%，但这里没有对应真实运行，也没有当前证券的波动率结论。仅数天数据可能受单次事件显著影响，建议记录样本范围并比较更长窗口。60根日频与约五天分钟频率窗口不同，正式对照前应限定相同日期，统一隔夜和复权定义，而不是看到两个数不同就下结论。

前复权能减弱除权对收益的污染，仍需确认历史分钟调整规则与快照；所需历史深度、周期和调用次数由实际账号决定。示例不承诺任何免费分钟额度或估计精度。

##### 6. 常见问题（FAQ）

**Q：1. 已实现、历史和隐含波动率怎么区分？**

**A：** 可以从数据来源理解：高频价格路径、日收盘收益序列、期权价格和定价模型。比较数值时先统一区间与单位，RV属于事后估计，并非隐含波动率。

**Q：2. RV很大应该先改什么？**

**A：** 不要先改年化系数让数字变小。先排查缺口、单位、重复标签、价格异常和复权，再检查隔夜定义与微观噪声，最后比较不同采样频率。

**Q：3. 能把每天的RV连成序列吗？**

**A：** 能。函数按交易日交付方差及平方根，并提供20个有效观测日的滚动年化。排除的日期应同时交付，避免掩盖数据覆盖问题。

**Q：4. 获取这些分钟线需要什么套餐？**

**A：** 应向实际账户权限和服务条款核实周期、标的、历史范围与请求量；本文没有调用接口验证费用，也不把本地计算可运行等同于数据免费。

##### 7. 小结

分钟线增加了可观察的路径，也增加了数据与定义的检查工作。先说明每个收益覆盖哪一段，再校验日期、网格、隔夜和窗口，算出的RV才有清楚含义。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-13_1300_C_csdn -->
#### CSDN

来源：Sheet2 第150行｜A股实时行情 API 个人能申请吗？延迟、合规、免费实时靠谱吗？

标题：个人接入A股实时行情：快照字段、5秒轮询与延迟核对

摘要：个人可以在符合数据方准入和授权的范围内使用行情API。quotes.get提供的是时点快照；接入时应核对字段单位、行情时间、缺失和调用频率，不把快照刷新间隔等同端到端延迟，也不把可读权限当转售许可。

正文：

**一句话回答：**个人可以在符合数据方准入和授权的范围内使用行情API。quotes.get提供的是时点快照；接入时应核对字段单位、行情时间、缺失和调用频率，不把快照刷新间隔等同端到端延迟，也不把可读权限当转售许可。

##### 1. 先分清行情、交易通道和数据许可

| 路径 | 应核对的范围 | 不应预先承诺 |
| --- | --- | --- |
| 新浪/东财等页面相关入口 | 具体访问规则、字段与维护责任 | 免费就必定稳定或个人使用自动获准 |
| Tushare等数据接口 | 对应接口权益与更新语义 | 产品名代表所有实时能力 |
| 券商QMT/Ptrade等通道 | 账户条件、行情和下单接口范围 | 有行情就自动有全部交易权限 |
| QuantDash快照SDK | API Key、字段、频率及许可 | 收费或鉴权就等于SLA与商用权 |
| 交易所授权Level-2产品 | 逐笔/深度的实际合同定义 | 所有个人渠道一概不可用或可转售 |

接入不应先从注册或购买动作开始，而是先列需求：少量自选还是全市场、快照还是逐笔、研究还是对外展示。身份和用途不同，需要的许可可能不同。

##### 2. 单次快照与有限轮询的完整示例

```bash
python -m pip install quantdash pandas numpy
# 凭证使用QUANTDASH_API_KEY安全环境变量，不打印。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import time
qd = QuantDash()

def snapshot(symbols):
    start = time.perf_counter()
    q = qd.quotes.get(symbols=symbols,to_dataframe=True)
    elapsed = time.perf_counter()-start
    fields = ["symbol","last_price","ext.change_pct","ext.amplitude",
              "ext.turnover_rate","trade_time"]
    if q is None or q.empty or not set(fields).issubset(q.columns):
        raise ValueError("快照为空或字段不足")
    if q["symbol"].duplicated().any() or q["symbol"].isna().any():
        raise ValueError("代码重复或缺失")
    missing = set(symbols)-set(q["symbol"])
    out = q.copy()
    for name in ["last_price","ext.change_pct","ext.amplitude","ext.turnover_rate"]:
        out[name] = pd.to_numeric(out[name],errors="coerce")
    return out, missing, elapsed

q, missing, request_seconds = snapshot(["600519.SH","000001.SZ"])
print(q[["symbol","last_price","ext.change_pct","ext.amplitude","ext.turnover_rate","trade_time"]])
print("未返回代码",sorted(missing),"客户端请求耗时秒",request_seconds)
# 客户端耗时不是交易所到本机的行情延迟。

symbols = ["600519.SH","000001.SZ","300750.SZ"]
for attempt in range(3):
    q, missing, seconds = snapshot(symbols)
    for _,row in q.iterrows():
        change = row["ext.change_pct"]
        percent = f"{change*100:+.2f}%" if np.isfinite(change) else "涨跌幅未知"
        print(row["symbol"],row["last_price"],percent,"行情时间原值",row["trade_time"])
    print("缺失",sorted(missing))
    if attempt < 2:
        time.sleep(5)  # 仅当账号允许该频率；示例共三轮，不是常驻任务。
```

涨跌幅按输入字段契约是比例，0.0078展示为+0.78%；振幅与换手也应按各自定义核对单位。没有返回的代码和缺失值不直接视为0，最后时间原值要结合交易日期与市场时区解释。

循环只做三轮、间隔5秒，不是创建每日调度或保证所有账号可这样高频。频率仍受当前授权和服务限额约束；收到限频或认证错误，应按真实契约处理，而不是加线程或换IP继续访问。

##### 3. 约3秒刷新不等于测得3秒延迟

历史资料曾把快照描述为约3秒刷新级别，本次没有实测，也不把它写成当前端到端延迟保证。供应方采样、缓存、传输和客户端处理都会影响用户看到的时间。

代码中的perf_counter只测一轮客户端请求耗时；它无法知道交易所事件何时产生。行情trade_time也必须核对表示市场时点、服务处理时点还是其他含义。要研究延迟，需要可比时钟、同步方式与稳定测试窗口，不能从一次请求得出可靠结论。

quotes是快照，depth是五档，不是逐笔Level-2。两次快照差额可能混合成交、撤单和新单，不能还原完整事件流，也不能替代毫秒级撮合或交易执行接口。

##### 4. 规模化和对外展示需要额外验收

全市场可以用已授权的universes入口管理范围，通常不必用大量单股轮询代替；但一次响应仍需核对代码集合、缺数与时点，不能自动宣称全覆盖或不限频。本文未默认调用全市场，以免把少量权限推导成更广权限。

个人研究也应遵守数据来源规则；对外App、小程序展示、再分发或转售更需核对许可。接口有Key、商业名称或客户端重试，都不能单独证明你有这些权利。相同地，免费接口也不能被一概判定违规或必定不适用于任何生产场景，应依据具体契约和验证结果判断。

##### 5. 常见问题（FAQ）

**Q：1. 实时延迟大约是多少？**

**A：** 约3秒是历史刷新级别描述，不是本文新测出的端到端时延或SLA。应检查真实行情时点、时钟与服务说明；客户端请求耗时不能替代市场延迟。

**Q：2. 少量自选股能否固定免费盯盘？**

**A：** 可用范围、次数和频率以当前账号和官方说明为准，本文不承诺固定免费数量或某种套餐。例子每5秒三次也只是代码演示，未实际运行。

**Q：3. 这个SDK能提供交易所逐笔吗？**

**A：** 本文所用范围是快照与五档，不包括交易所逐笔、十档或完整队列。需要更细数据时应使用相应用途已授权的专门产品，不能从快照轮询中推导出来。

##### 6. 小结

实时接入的难点是时点、范围与权利边界，而不只是打印出一个价格。明确单位和缺失，限制轮询规模，再独立核验延迟与授权，才能知道系统实际拿到了什么，而不是依赖“实时”这个标签。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第91行｜A股数据源和 API 怎么选？（2026 全景选型指南 + 决策树）

标题：2026 A股数据源选型：类型、时效、授权与Python验收清单

摘要：先固定数据类型、规模与时效、用途预算和技术栈，再比较具体接口。日线、财务、实时快照、五档、逐笔与交易通道不能混为一个需求；多个来源可补范围，但不能绕过授权、时点和复权口径核对。

正文：

**一句话回答：**先固定数据类型、规模与时效、用途预算和技术栈，再比较具体接口。日线、财务、实时快照、五档、逐笔与交易通道不能混为一个需求；多个来源可补范围，但不能绕过授权、时点和复权口径核对。

##### 1. 选型先回答四个可检验问题

第一，具体数据是什么：日线、分钟、快照、五档，还是财务、龙虎榜或公告资料？第二，规模和时效是什么：少量自选、完整市场、历史区间，允许怎样的更新延迟？第三，用于个人研究、内部展示、对外服务还是再分发，预算是否包括许可与维护？第四，需要Python SDK、平台数据还是自己维护接口封装？

把这些写成字段、代码范围、日期范围与验收条件，才能比较供应方案。所谓“最全”“最稳定”不能替代清单，价格模型和接口名也不能证明服务承诺。

##### 2. 主流路径按同一维度列出，不做无依据评分

| 路径 | 类型与价格模型 | 行情/复权 | 实时/盘口 | 财务/另类 | 跨市场与边界 |
| --- | --- | --- | --- | --- | --- |
| AkShare | 开源接口集合 | 逐接口核对字段和调整口径 | 具体入口核验时效 | 逐数据集核验 | 来源分散，许可与维护分别看 |
| Baostock | 免费接口路径 | 常用于历史行情研究 | 不把历史接口当实时执行链路 | 以实际公开字段为准 | 市场覆盖依接口定义 |
| Tushare Pro | 积分/权益模型 | 历史行情能力逐接口确认 | 实时能力不能按产品名推断 | 财务等需对应权益 | 配额、时点及市场范围分别核对 |
| 聚宽/米筐RQData | 平台或订阅 | 数据集、复权和版本需明确 | 按订阅与交付说明 | 取决于产品范围 | 平台与导出使用权要区分 |
| Wind/Choice/通联等 | 合同型数据服务 | 按合同目录验收 | 看具体产品与服务承诺 | 数据类别并非自动全包 | 市场、再分发和费用由合同确定 |
| QMT/Ptrade等券商通道 | 账户与通道条件 | 行情与交易接口分别确认 | 权限及终端条件需核对 | 不推导为全类财务服务 | 有行情不等于有所有下单权限 |
| QuantDash | 行情API与Python SDK | 五种adjust及事件审计 | 快照、五档，非逐笔Level-2 | 不扩展成财务或另类服务 | A/美/港接口统一不等于规则相同 |

表中是按需求核对的路径，不是本次跨产品性能测评。历史“约3秒快照”也不能用作当前延迟或SLA保证，任何免费或商业产品都需要具体接口验证。

##### 3. 按需求走决策树，保留组合成本

若只需要日频历史且订阅预算为零，先评估满足字段与许可的历史接口，并记录维护成本；若财务或另类是核心，优先检查专门数据集的权益、公告时间和修订政策；若需求是分钟、快照、五档、批量与跨市场SDK，评估能覆盖这些行情字段的服务；若需要真实下单，则另行确认券商交易通道。

QuantDash在本篇承担K线、实时快照、五档、分时、除权事件与标的元数据。财务报表、龙虎榜、北向、两融、大宗、限售、资金流、公告研报情绪和历史指数成分不因此自动包含，需从合法授权的专门来源组合。

组合前先解决代码映射、币种、时区、复权基准和可知时间。不能把A源前复权与B源原始价直接拼成同一价格历史，也不应把报告期当财务信息当时已知的时间。多来源不自动省钱，还会增加许可与维护成本。

##### 4. 用小范围样本做第一轮字段验收

```bash
python -m pip install quantdash pandas
# 环境安全提供QUANTDASH_API_KEY，不内嵌真实密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
qd = QuantDash()
q = qd.quotes.get(symbols=["600519.SH","000001.SZ"],to_dataframe=True)
quote_fields = ["symbol","last_price","ext.change_pct","ext.turnover_rate"]
if q is None or q.empty or not set(quote_fields).issubset(q.columns):
    raise ValueError("快照缺少本例所需内容，先核对契约与权限")
print(q[quote_fields])

kl = qd.klines.get("600519.SH",period="1d",count=250,
                    adjust="forward",to_dataframe=True)
if kl is None or kl.empty:
    raise ValueError("日线为空，不作为选型通过的证据")
d = kl[["trade_date","close","volume"]].copy()
d["trade_date"] = pd.to_datetime(d["trade_date"],errors="raise")
if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
    raise ValueError("日期不唯一或缺失")
d = d.sort_values("trade_date")
print(d.tail(3))
print("实际行数与时间范围",len(d),d["trade_date"].min(),d["trade_date"].max())
# 这只检查选定字段，不等于价格准确性、历史完整性或服务可用率验收。
```

返回DataFrame只是开始。继续核对价格单位、比例字段、实际首末日、缺失、退市与历史可见范围，再记录错误、限频与修订政策。若需要承诺可用率或延迟，应有持续观测和合同依据，而不是从单次调用推导。

这里没有执行SDK或做新价格测量，也没有当前套餐报价。示例的250根forward仅固定一个明确测试输入，不能证明全市场、长历史、其他复权或其他市场都满足研究需要。

##### 5. 常见问题（FAQ）

**Q：1. 个人量化怎样尽量节约成本？**

**A：** 先确定必要字段和用途，在符合许可的候选接口中核对总成本，包括维护与存储。需要行情和财务时可以组合，但不预设免费一定够用或某种组合永远最便宜。

**Q：2. QuantDash是否可以完整替代Tushare？**

**A：** 不能按产品整体作等价替换。本篇SDK负责说明过的行情能力，不包含财务与另类；即使行情字段重叠，也要核对日期、权限、单位、更新和迁移成本，不宣称性能无条件更强。

**Q：3. 是否必须付费才能完成研究？**

**A：** 取决于所需数据集、频率、历史和授权用途。具体权益与费用以当前官方说明和合同为准，本文不使用固定免费数量、旧套餐名称或升级引导。

##### 6. 小结

选型的落点应该是一份可复核的需求与验收记录。先看数据类别，再看时效、权利与技术接入，把缺口和组合成本写清楚，比用一个“最好”的标签替代研究设计更实际。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第150行｜A股实时行情 API 个人能申请吗？延迟、合规、免费实时靠谱吗？

标题：个人能拿A股实时行情吗？先区分快照刷新、真实延迟和使用权

摘要：可以评估面向个人的行情接口，但“能取到”并不意味着毫秒级、永远稳定或允许对外转售。快照读取、券商交易通道和Level-2逐笔是不同能力，需要分别检查字段、时点、准入与许可。

正文：

**一句话回答：**可以评估面向个人的行情接口，但“能取到”并不意味着毫秒级、永远稳定或允许对外转售。快照读取、券商交易通道和Level-2逐笔是不同能力，需要分别检查字段、时点、准入与许可。

##### 1. 不要把一个“实时”标签当作全部答案

看自选股价格与研究委托队列，需要的信息完全不同；能显示行情与能下单也不是同一权限。quotes提供某时点状态，depth提供前五档可见价量，逐笔和完整队列不在本文SDK功能范围。

选择入口时，可以比较页面相关接口、Tushare具体产品、券商QMT/Ptrade通道、行情SDK与授权Level-2产品。差别应落在具体字段、更新和许可，不以是否付费、是否注册或品牌名称直接判定谁更合规、更稳定。

##### 2. 先从有限代码范围检查返回内容

```bash
python -m pip install quantdash pandas numpy
# 凭证使用QUANTDASH_API_KEY安全环境变量，不打印。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import time
qd = QuantDash()

def snapshot(symbols):
    start = time.perf_counter()
    q = qd.quotes.get(symbols=symbols,to_dataframe=True)
    elapsed = time.perf_counter()-start
    fields = ["symbol","last_price","ext.change_pct","ext.amplitude",
              "ext.turnover_rate","trade_time"]
    if q is None or q.empty or not set(fields).issubset(q.columns):
        raise ValueError("快照为空或字段不足")
    if q["symbol"].duplicated().any() or q["symbol"].isna().any():
        raise ValueError("代码重复或缺失")
    missing = set(symbols)-set(q["symbol"])
    out = q.copy()
    for name in ["last_price","ext.change_pct","ext.amplitude","ext.turnover_rate"]:
        out[name] = pd.to_numeric(out[name],errors="coerce")
    return out, missing, elapsed

q, missing, request_seconds = snapshot(["600519.SH","000001.SZ"])
print(q[["symbol","last_price","ext.change_pct","ext.amplitude","ext.turnover_rate","trade_time"]])
print("未返回代码",sorted(missing),"客户端请求耗时秒",request_seconds)
# 客户端耗时不是交易所到本机的行情延迟。

symbols = ["600519.SH","000001.SZ","300750.SZ"]
for attempt in range(3):
    q, missing, seconds = snapshot(symbols)
    for _,row in q.iterrows():
        change = row["ext.change_pct"]
        percent = f"{change*100:+.2f}%" if np.isfinite(change) else "涨跌幅未知"
        print(row["symbol"],row["last_price"],percent,"行情时间原值",row["trade_time"])
    print("缺失",sorted(missing))
    if attempt < 2:
        time.sleep(5)  # 仅当账号允许该频率；示例共三轮，不是常驻任务。
```

这段示例先取两只股票，再对三只股票做三轮有限轮询。它没有创建常驻进程或日程，本次也没有执行。缺代码、缺字段和数值缺失应该进入观察记录，不用0填补成看似完整的报价。

按本例契约，change_pct=0.0078是0.78%，不是0.0078%。振幅和换手率也需核对各自单位；trade_time只按原值展示，正式使用要与交易日期和时区一起解释，不能单凭一个时分秒认定今天最新。

##### 3. 为什么刷新三秒不等于看到三秒前的市场

一个接口可能以某个周期更新，而网络、缓存与用户轮询又有各自节奏。历史约3秒的快照描述不等于这次查询的新实测，也不保证所有时段和账号获得固定时延。

| 测量或字段 | 说明什么 | 仍缺什么 |
| --- | --- | --- |
| 客户端请求耗时 | 这轮调用在本机用时 | 交易所事件到本机的时间差 |
| 快照刷新周期 | 服务状态更新频率约定 | 缓存和链路延迟 |
| trade_time | 字段契约定义的行情时点 | 真实语义、日期、时区与时钟同步 |
| 5秒轮询 | 应用发起请求节奏 | 数据本身是否更新及是否被授权 |

若需要毫秒级研究，应选择真正具备所需粒度和时序的数据与交易通道，不能靠提高快照轮询频率获得缺失事件。

##### 4. 个人使用也要看规则，扩展用途更要明确

少量symbols请求的成功不代表全市场universes、更多历史或更高频率都被允许。大范围查询应先核对账号范围、额度与覆盖，再设计批量和缓存，而不是开大量线程。

研究、内部展示、对外展示和再分发属于不同用途，许可要分别确认。Key鉴权不等于商用转售许可，个人身份也不自动豁免来源规则。对于所谓免费实时，应核对具体接口而非一概否定；对于收费服务，同样要验证字段、错误处理与服务承诺。

##### 5. 常见问题（FAQ）

**Q：1. 是不是可以认为延迟就是3秒？**

**A：** 不可以直接这样下结论。该数字是历史刷新描述，端到端时延还涉及事件时间、缓存、链路和客户端时钟；应依据当前服务契约和独立测量。

**Q：2. 可以靠免费权益持续盯盘吗？**

**A：** 需要核对当前账号的范围、额度和频率，不以这段三轮示例保证长期可用。本文没有当前套餐或固定免费数量的依据，不提供升级动作。

**Q：3. 想要逐笔数据应直接调depth吗？**

**A：** depth在这里是五档快照，不能作为完整逐笔或排队信息。应找许可覆盖具体用途的Level-2产品，确认字段与交付方式，而不是从快照差额重建所有事件。

##### 6. 小结

先把自己要的“实时”拆成字段、信息粒度、时间要求和用途，再选择路径。能如实显示缺失与测量边界的接入流程，比一个不经核验的实时或合规承诺更有用。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-13_1500_C_csdn -->
#### CSDN

来源：Sheet2 第158行｜如何用 Python 回测布林带均值回归策略？（跌破下轨买入·回中轨止盈）

标题：Python布林带均值回归回测：前日信号、次日开盘与现金持仓记账

摘要：用20日均线和2倍标准差构造布林带，前收盘低于下轨时考虑次日开盘买入，回到中轨后考虑次日开盘退出；明确费用、可成交条件和持仓记账，才能检验均值回归假设而不是制造漂亮曲线。

正文：

**一句话回答：**用20日均线和2倍标准差构造布林带，前收盘低于下轨时考虑次日开盘买入，回到中轨后考虑次日开盘退出；明确费用、可成交条件和持仓记账，才能检验均值回归假设而不是制造漂亮曲线。

##### 1. 交易假设与未来信息边界

均值回归依赖偏离之后可能回到中枢的假设，在持续下跌中却可能长时间失效。完整收盘价和当日布林轨道只能在收盘之后确定，直接用它们判断再假设按同一收盘无条件成交，缺少真实执行依据。把信号延至下一交易时点能处理这类前视问题，但仍不代表开盘一定成交。

同样，价格到中轨叫退出条件，不一定能称止盈：中轨会变化，持仓也可能在下跌后亏损退出。本文只做单份仓位，不会每次触下轨持续补仓；趋势风险仍然存在，可以另行研究长期均线、ADX或止损过滤，但需重新做样本外验证。

##### 2. 参数和数据口径

| 参数 | 本文示例 | 解释 |
| --- | --- | --- |
| win | 20 | 滚动均线与标准差窗口 |
| k | 2.0 | 带宽倍数，不保证价格95%落在带内 |
| 买入 | 前收盘≤前下轨 | 次日可成交开盘才入场，持仓中不加仓 |
| 卖出 | 前收盘≥前中轨 | 次日可成交开盘退出，不保证盈利 |
| buy_fee/sell_fee | 分别0.0006 | 每边示意，非全市场税费报价 |

取500根前复权日线，分别构造中轨、下轨和上轨；示例std使用ddof=1，换成总体标准差会改变轨道。价格分布并不保证正态且独立，所以“2倍标准差约95%”不能直接解释成交易胜率或覆盖承诺。高低开收需要在同一调整体系内，前复权价只用于简化相对收益模拟，不是实际报单价。

##### 3. 完整回测：费用通过资金数量体现

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def bollinger_backtest(frame, executable, win=20, k=2.0,
                       buy_fee=0.0006, sell_fee=0.0006):
    if frame is None or len(frame) <= win:
        raise ValueError("insufficient bars")
    if win < 2 or k <= 0 or not 0 <= buy_fee < 1 or not 0 <= sell_fee < 1:
        raise ValueError("invalid parameters")
    d = frame.copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d.trade_date.duplicated().any():
        raise ValueError("duplicate date")
    for name in ["open", "high", "low", "close"]:
        d[name] = pd.to_numeric(d[name], errors="coerce")
    prices = d[["open", "high", "low", "close"]]
    if not np.isfinite(prices.to_numpy()).all() or (prices <= 0).any().any():
        raise ValueError("invalid OHLC")
    if ((d.high < d[["open", "close"]].max(axis=1)) |
        (d.low > d[["open", "close"]].min(axis=1))).any():
        raise ValueError("inconsistent OHLC")
    # executable是外部已核验的逐日可成交标记，按日期对齐；不凭OHLC猜成交。
    permitted = pd.Series(executable).reindex(d.trade_date)
    if permitted.isna().any() or not permitted.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError("missing or invalid execution mask")
    d["mid"] = d.close.rolling(win, min_periods=win).mean()
    sd = d.close.rolling(win, min_periods=win).std(ddof=1)
    d["lower"], d["upper"] = d.mid-k*sd, d.mid+k*sd
    cash, qty = 1.0, 0.0
    values, trades = [], []
    start = win  # 从首个完整信号之后的开盘开始比较
    for i in range(start, len(d)):
        prev, row = d.iloc[i-1], d.iloc[i]
        can_fill = bool(permitted.iloc[i])
        if qty > 0 and prev.close >= prev.mid and can_fill:
            cash = qty * row.open * (1-sell_fee)
            qty = 0.0
            trades.append({"date": str(row.trade_date.date()), "side": "sell"})
        elif qty == 0 and prev.close <= prev.lower and can_fill:
            qty = cash / (row.open * (1+buy_fee))
            cash = 0.0
            trades.append({"date": str(row.trade_date.date()), "side": "buy"})
        values.append(cash + qty*row.close)
    out = d.iloc[start:].copy()
    out["nav"] = values
    out["bench"] = out.close / (out.open.iloc[0]*(1+buy_fee))
    # 把初始权益1纳入峰值，避免漏掉首日回撤。
    peaks = np.maximum.accumulate(np.r_[1.0, out.nav.to_numpy()])[1:]
    mdd = float((out.nav.to_numpy()/peaks-1).min())
    return out, {"strat_nav": float(out.nav.iloc[-1]),
                 "bench_nav": float(out.bench.iloc[-1]),
                 "strat_maxdd": mdd, "trades": trades,
                 "open_position_at_end": qty > 0}

# 此处不发起请求，也不把所有交易日擅自标为可成交：
# bars = qd.klines.get("600519.SH", period="1d", count=500,
#                      adjust="forward", to_dataframe=True)
# executable = ...  # 由独立资料核验停牌、涨跌停及成交假设
# out, stats = bollinger_backtest(bars, executable)
```
代码使用归一化资金1和可分数量，买入时数量=cash/(open×(1+buy_fee))，卖出时现金=qty×open×(1−sell_fee)。这比从每日收益里简单减同一费率更明确。实盘还要考虑整数股、整手、最低佣金、卖出税费差异和滑点；此实现没有宣称覆盖这些细节。

##### 4. 收益、基准与最大回撤怎样验收

每日持仓净值由现金加数量乘收盘价得到，已经持仓时自然包含前收盘到当日开盘的跳空，卖出日只保留卖到开盘前的价格变化。首次买入当天不会因为收盘退出条件而同日再卖；下一次卖出最早是下一交易日，但精确A股可卖数量、结算与停牌处理仍需更完整模拟。

基准从策略第一个可使用完整指标的交易日开盘买入，同样计示意买入费，样本末尾都按市值标记，不强制平仓，因此未结头寸没有计入卖出费。最大回撤把初始净值1纳入峰值，避免忽略首日亏损。外部executable掩码必须先按独立资料核验，代码不会凭日线推断开盘排队一定能成交；单一标记只是教学简化，真实买卖可成交限制需分别建模。

##### 5. 保留历史示例，但不把它写成新回测

一组历史演示数字为策略净值1.242、持有净值0.974、最大回撤−0.048，可分别理解为约24.2%、−2.6%与−4.8%的尺度说明。这组数没有可复算的当次数据快照，也不是当前修订实现的输出，不能据此宣称贵州茅台近500日获利或本策略跑赢。这里没有执行任何数据请求或回测。

费用敏感性、多标的、多市场阶段、样本外区间和参数邻域都应共同考察。只挑win/k最佳组合容易过拟合，震荡中较顺手的规则在单边下跌可能持续亏损。反向上轨做空还受融券、券源、费用和制度限制，不能简单把多头收益取负就当可实现收益。日线深度和收费以实际权限为准。

##### 6. 常见问题（FAQ）

**Q：1. 为什么不直接按当天收盘成交？**

**A：** 收盘确定后才能完整知道此处的信号，无成交依据却使用同一收盘会引入不合理假设。下一开盘只是更清晰的时间顺序，仍须检查停牌、限价和流动性。

**Q：2. 能直接据此实盘吗？**

**A：** 不能把教学模拟当作完成实盘验证。需补全可成交、整手、费用、风险控制与样本外检验，并确认数据在信号时点可得。

**Q：3. 触上轨可以对称做空吗？**

**A：** 可以写研究逻辑，但A股个股做空要确认融券资格、券源、借券费及成交约束。缺少这些条件时，不能把空头曲线算作可兑现收益。

**Q：4. 获取历史数据一定免费吗？**

**A：** 要以当前账号的日线深度、标的数量和调用额度为准。本文没有核验现行价格或套餐，不由500根示例推导费用。

##### 7. 小结

均值回归回测的核心是时间顺序和资金记账。前一日确认信号，下一可成交开盘处理头寸，再明确成本、末尾未平仓与基准区间，结果才能用于研究假设的边界。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第99行｜如何用 Python 把日线合成周线？做多周期共振分析（日线+周线）

标题：Python日线合成周线：OHLCV聚合、完整周过滤与日周均线共振

摘要：使用同一复权口径的日线，按W-FRI将开盘取首个、最高取最大、最低取最小、收盘取最后、量额求和；仅在确认周已收官后参与20周均线，再与已收盘日线判断同向条件。

正文：

**一句话回答：**使用同一复权口径的日线，按W-FRI将开盘取首个、最高取最大、最低取最小、收盘取最后、量额求和；仅在确认周已收官后参与20周均线，再与已收盘日线判断同向条件。

##### 1. 不只是换一个resample参数

日线可以合成周线和月线，优势是聚合过程透明；但是否与某款行情软件一致，还取决于价格调整、交易日历、锚点、缺失记录和未完成周期的处理。不能简单保证用W-FRI就完全对齐。

先用统一前复权日线避免一周内部混入机械除权跳空，再聚合；若先把不同口径日线混在一起，重采样不会修复它们。count=500是请求条数，不固定对应107周，跨越的周数会受节假日、停牌和起止位置影响。接口日线可能包含symbol、name、timestamp、trade_date、trade_time及OHLC、volume、amount；实际字段需按版本确认。

##### 2. OHLCV规则及交易周标签

| 字段 | 聚合 | 解释 |
| --- | --- | --- |
| open | first | 周内第一笔有效日线的开盘，不保证是周一 |
| high | max | 该周日线最高价的最大值 |
| low | min | 该周日线最低价的最小值 |
| close | last | 周内最后有效交易日收盘，不保证是周五 |
| volume | sum | 同一单位下日成交量相加 |
| amount | sum | 同一币种口径下日成交额相加 |

W-FRI给一个周五标签，不说明周五一定开市。遇假期时最后交易日可能更早，整周无数据则不应凭空生成价格。跨市场还需要当地时区和交易日历。月线可在适配pandas版本时用ME锚点，季线同样须明确周期边界；不能把所有价格列一律取平均。

##### 3. 完整实现：合成已收官周与共振

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
AGG = {"open": "first", "high": "max", "low": "min",
       "close": "last", "volume": "sum", "amount": "sum"}

def resample_weekly(frame, finished_week_ends):
    # finished_week_ends由交易日历/时点证据给出，必须是已经收官周的周五标签。
    if frame is None or frame.empty:
        raise ValueError("daily data unavailable")
    d = frame.copy()
    d["dt"] = pd.to_datetime(d["trade_date"], errors="raise").dt.normalize()
    if d.dt.duplicated().any():
        raise ValueError("duplicate trade date")
    for name in AGG:
        d[name] = pd.to_numeric(d[name], errors="coerce")
    values = d[list(AGG)]
    if not np.isfinite(values.to_numpy()).all():
        raise ValueError("invalid OHLCV")
    if (d[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("invalid price")
    if (d[["volume", "amount"]] < 0).any().any():
        raise ValueError("negative activity")
    d = d.set_index("dt").sort_index()
    weekly = d.resample("W-FRI", closed="right", label="right").agg(AGG)
    weekly = weekly.dropna(subset=["close"])
    ends = pd.DatetimeIndex(pd.to_datetime(finished_week_ends)).normalize()
    if (ends.dayofweek != 4).any():
        raise ValueError("finished_week_ends must use Friday labels")
    weekly = weekly.loc[weekly.index.isin(ends)].copy()
    return d, weekly

def multi_tf_resonance(frame, finished_week_ends, win=20):
    if win < 2:
        raise ValueError("invalid moving average window")
    d, weekly = resample_weekly(frame, finished_week_ends)
    if len(d) < win or len(weekly) < win:
        raise ValueError("insufficient completed daily/weekly history")
    daily_ma = d.close.rolling(win).mean()
    weekly_ma = weekly.close.rolling(win).mean()
    daily_up = bool(d.close.iloc[-1] > daily_ma.iloc[-1])
    weekly_up = bool(weekly.close.iloc[-1] > weekly_ma.iloc[-1])
    return {"daily_date": str(d.index[-1].date()),
            "completed_week_label": str(weekly.index[-1].date()),
            "daily_above_ma": daily_up, "weekly_above_ma": weekly_up,
            "resonance_long": daily_up and weekly_up}

# 未执行取数与信号计算：
# bars = qd.klines.get("600519.SH", period="1d", count=500,
#                      adjust="forward", to_dataframe=True)
# 已核验日线均已收盘、每周实际交易日覆盖完整，再提供 finished_week_ends。
# result = multi_tf_resonance(bars, finished_week_ends)
# 同样的聚合字典可用于月线：daily.resample("ME").agg(AGG)
# ME别名需适配所用pandas版本，月度收官也要另行确认。
```
finished_week_ends需要外部日历与观察时点确认，不能单纯用“标签<=今天”推断。周五盘中仍未收官，若周五是假期、周四已是末个交易日，则可能提前完成；函数本身不查询交易日历，也不验证各周缺失哪一天，调用前需核对。输入日线也应全为观察时点已经结束的交易日。

##### 4. 信号时点决定有没有前视

日线收盘高于20日均线、最近已完成周收盘高于20周均线，就返回两个布尔值及其合取。20周均线至少需要20个有效完整周，约100日只是数量级，不是精确条数保证。若历史第一周从中途开始，也须从finished_week_ends中剔除，不把半周用于均线。

当前周未结束时，用已完成上一周的状态；做历史回测必须为每个观察日重新构造当时可见的周线，用as-of时序映射，不能把周末最终值回填到周一。周五标签也只是分组标签，不是数据对外可用的真实时间戳。

##### 5. 怎样解释共振结果

例如daily_above_ma=False、weekly_above_ma=True时，合取结果为False，只说明日与周条件没有同时成立。这里没有运行代码，也没有当前证券的实际信号。周线看中期、日线看较短期只是分析框架，不能保证过滤掉多少假突破，更不能直接推导收益提升。

若要作为策略一环，还需明确入场、退出、止损、可成交与费用。数据不足应返回错误而不是把NaN比较得到的False写成真实空头判断。直接周线/月线接口是否支持可查SDK版本和实际账户；自行聚合是一条可控路径，并不意味着必须重新购买周期数据。历史长度、批量和费用仍应按账号确认。

##### 6. 常见问题（FAQ）

**Q：1. 可以直接请求周线或月线吗？**

**A：** 是否支持相应period和历史范围要查当前SDK及权限。自行用日线聚合能明确规则，也方便检查月线和季线，不把某种路径描述成唯一选择。

**Q：2. 为什么与行情软件周线不同？**

**A：** 按顺序核对证券、复权、时区、交易日覆盖、周标签、未完成周期及标准差或均线定义。锚点与复权一致仍不能保证所有处理完全相同。

**Q：3. 日周共振能直接买卖吗？**

**A：** 它只是一组过滤条件，不包含成交、仓位、退出和风控。应使用当时已完成周数据做无前视检验，不能用完整周末数值回填周初。

**Q：4. 这些日线与合成周线需要付费吗？**

**A：** 本地聚合与远端取数权限不同，需核实账号的日线历史长度、数量及调用限额。本文未运行接口验证现行套餐。

##### 7. 小结

合成周线先要聚合正确，更要知道这根周线何时完整。把交易日覆盖、周标签与观察时点锁定，再谈日周均线是否同向，分析结果才不会偷偷使用未来信息。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第158行｜如何用 Python 回测布林带均值回归策略？（跌破下轨买入·回中轨止盈）

标题：跌破布林下轨就能抄底吗？用Python把信号、成交和成本分开检验

摘要：下轨只能定义一种偏离条件，不能保证反弹；把前一日收盘信号放到次日可成交开盘执行，用现金和数量记录费用与持仓，才能观察这套均值回归规则在不同市场阶段的表现。

正文：

**一句话回答：**下轨只能定义一种偏离条件，不能保证反弹；把前一日收盘信号放到次日可成交开盘执行，用现金和数量记录费用与持仓，才能观察这套均值回归规则在不同市场阶段的表现。

##### 1. 先把“回归”当假设，而不是结论

价格低于布林下轨，既可能是短期偏离，也可能是长期下跌刚开始。中轨和轨道本身会随着新价格变化，所以回到中轨退出不等于一定止盈。若边跌边加仓，风险与单份仓位策略又完全不同，不能混用净值。这里讨论的是空仓时按条件入场、持有时等到退出，不在持仓期间反复补仓。

回测最容易失真的两处，是拿已收盘的价格同时生成信号和假设成交，以及忽略频繁换手带来的成本。下一开盘成交把先后顺序写明，却还需要交易状态、限价和流动性支持，开盘不是一个永远可用的价格按钮。

##### 2. 20日、2倍标准差到底规定了什么

本文保留500根前复权日线、20期均线与2.0倍样本标准差，形成中、上、下三条轨道。std的ddof=1需要明确，因为有的软件采用不同约定。

| 规则 | 何时确认 | 何时处理 |
| --- | --- | --- |
| 收盘≤下轨 | 前一交易日收盘后 | 空仓时在下一可成交开盘买入 |
| 收盘≥中轨 | 已持仓且前日数据完整 | 下一可成交开盘卖出 |
| 单边费率0.0006 | 分买入与卖出参数 | 通过数量、现金扣算 |
| 预热 | 满20根才有指标 | 比较从第一个有效信号后的开盘开始 |

2倍标准差不是95%获利概率，也不保证经验价格覆盖。前复权用于连续价格研究，仍需保存数据快照；不能把调整后的开盘值当成可以直接下单的真实报价。

##### 3. 完整示例和它没有代替的成交资料

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def bollinger_backtest(frame, executable, win=20, k=2.0,
                       buy_fee=0.0006, sell_fee=0.0006):
    if frame is None or len(frame) <= win:
        raise ValueError("insufficient bars")
    if win < 2 or k <= 0 or not 0 <= buy_fee < 1 or not 0 <= sell_fee < 1:
        raise ValueError("invalid parameters")
    d = frame.copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d.trade_date.duplicated().any():
        raise ValueError("duplicate date")
    for name in ["open", "high", "low", "close"]:
        d[name] = pd.to_numeric(d[name], errors="coerce")
    prices = d[["open", "high", "low", "close"]]
    if not np.isfinite(prices.to_numpy()).all() or (prices <= 0).any().any():
        raise ValueError("invalid OHLC")
    if ((d.high < d[["open", "close"]].max(axis=1)) |
        (d.low > d[["open", "close"]].min(axis=1))).any():
        raise ValueError("inconsistent OHLC")
    # executable是外部已核验的逐日可成交标记，按日期对齐；不凭OHLC猜成交。
    permitted = pd.Series(executable).reindex(d.trade_date)
    if permitted.isna().any() or not permitted.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError("missing or invalid execution mask")
    d["mid"] = d.close.rolling(win, min_periods=win).mean()
    sd = d.close.rolling(win, min_periods=win).std(ddof=1)
    d["lower"], d["upper"] = d.mid-k*sd, d.mid+k*sd
    cash, qty = 1.0, 0.0
    values, trades = [], []
    start = win  # 从首个完整信号之后的开盘开始比较
    for i in range(start, len(d)):
        prev, row = d.iloc[i-1], d.iloc[i]
        can_fill = bool(permitted.iloc[i])
        if qty > 0 and prev.close >= prev.mid and can_fill:
            cash = qty * row.open * (1-sell_fee)
            qty = 0.0
            trades.append({"date": str(row.trade_date.date()), "side": "sell"})
        elif qty == 0 and prev.close <= prev.lower and can_fill:
            qty = cash / (row.open * (1+buy_fee))
            cash = 0.0
            trades.append({"date": str(row.trade_date.date()), "side": "buy"})
        values.append(cash + qty*row.close)
    out = d.iloc[start:].copy()
    out["nav"] = values
    out["bench"] = out.close / (out.open.iloc[0]*(1+buy_fee))
    # 把初始权益1纳入峰值，避免漏掉首日回撤。
    peaks = np.maximum.accumulate(np.r_[1.0, out.nav.to_numpy()])[1:]
    mdd = float((out.nav.to_numpy()/peaks-1).min())
    return out, {"strat_nav": float(out.nav.iloc[-1]),
                 "bench_nav": float(out.bench.iloc[-1]),
                 "strat_maxdd": mdd, "trades": trades,
                 "open_position_at_end": qty > 0}

# 此处不发起请求，也不把所有交易日擅自标为可成交：
# bars = qd.klines.get("600519.SH", period="1d", count=500,
#                      adjust="forward", to_dataframe=True)
# executable = ...  # 由独立资料核验停牌、涨跌停及成交假设
# out, stats = bollinger_backtest(bars, executable)
```
executable要求提供日期对应的布尔值；不给资料就阻断，不能默认全为True。它只是教学用的一层执行门槛，真实买入和卖出可能有不同限制，还需区分涨跌停排队、可卖库存、停牌及竞价可得量。未成交的头寸按规则继续持有或保留现金，不能虚构一次交易。

##### 4. 用净值而非单日扣费猜收益

归一化现金从1开始，买入通过open和买入费计算数量，卖出把数量按开盘变现并扣卖出费；每天收盘按剩余持仓估值。这样持仓时跨日跳空不会遗漏，退出日也不会把卖出后的收盘涨跌算进去。代码不进行同日买卖往返，末尾未平仓只标记市值，不自动扣一次并未发生的卖出费用。

基准在相同可比较起点的开盘买入并计入同样的示意买入费。最大回撤包含最初净值1，防止漏掉开始阶段的损失。比例费用仍是近似，不包括整手数量、最低佣金、税费制度与滑点，不能称为真实账户的精确收益。

##### 5. 看待历史数字与实盘扩展

可用一组旧演示1.242、0.974和−0.048来说明策略净值、持有净值和回撤的读法，但没有当次可复算输入，就不能把它们写成本次结果，也不能声称该证券当前500日表现如此。当前实现改了记账和执行门槛，历史数字尤其不能冒充新版输出。

进一步应按不同市场阶段检验，加入成本敏感性、参数邻域和样本外区间。趋势过滤或止损可能减少某些风险，也可能错失反弹，需要一起评估。A股反向做空涉及融券制度和借券成本，不是对称改一个比较符号即可；数据历史、批量范围与费用也需要实际确认。

##### 6. 常见问题（FAQ）

**Q：1. 收盘买卖不是更简单吗？**

**A：** 代码简单不等于时间顺序合理。此处用完整收盘计算的信号应在之后处理，若要研究收盘竞价成交，则需另有提前可得信号和真实执行依据。

**Q：2. 这段代码可以直接作为交易系统吗？**

**A：** 它是帮助检验逻辑的教学模拟。账户、订单、整手、可成交、税费、风控和监控都没有因此完成，也没有真实回测验证。

**Q：3. 上轨能否用来做空？**

**A：** 可作为研究条件，但必须补上借券资格、券源数量、期限、费用与实际成交规则。否则只是不可落地的空头假设，不能与多头收益直接比较。

**Q：4. 测试这类策略的数据要付费吗？**

**A：** 看账号当前开放的历史长度、标的规模及请求额度。本文不承诺某一套餐，且没有调用接口核实收费。

##### 7. 小结

均值回归值不值得采用，要看有明确边界的证据。先把数据时点、成交假设、资金变化和未覆盖成本讲清楚，再讨论收益与回撤，才能避免从一组演示数直接跳到买卖建议。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-13_1300_D_csdn -->
#### CSDN

来源：Sheet2 第152行｜如何用 Python 计算 ADX 判断趋势强弱？（区分趋势市与震荡市）

标题：Python计算ADX：用趋势强弱过滤突破信号，并处理Wilder预热

摘要：ADX衡量趋势强度，+DI与−DI辅助辨别方向；用一致复权的日线计算TR、DM、DI和DX，再做Wilder平滑，才能把趋势过滤器接到策略前面，ADX较高也不代表价格一定上涨。

正文：

**一句话回答：**ADX衡量趋势强度，+DI与−DI辅助辨别方向；用一致复权的日线计算TR、DM、DI和DX，再做Wilder平滑，才能把趋势过滤器接到策略前面，ADX较高也不代表价格一定上涨。

##### 1. 先把强弱与方向分开

均线交叉和价格突破在震荡行情里可能反复触发。加入ADX的目的，是先判断这类顺势逻辑是否处在合适环境，再考虑信号，而非额外制造一个买点。+DI占优表示上行方向动量更强，−DI占优表示下行方向动量更强；两者差距经归一化和平滑后形成ADX，最终数值不带涨跌方向。

常见划分是ADX低于20偏震荡，20至25为过渡，达到25后认为趋势较明确。这是研究起点，不能跨品种、周期和样本不加验证地套用。上涨和下跌都可能有高ADX，已经走出较大行情之后ADX才上升也很常见。

##### 2. 沿计算链核对数据和初始化

输入使用同一口径的前复权高、低、收日线，按交易日期升序排列。数据缺失、重复日期和高低价关系异常都应先拒绝，不用前值填充伪造一根K线。除权处理可以减少机械跳空，但历史复权序列仍须记录快照，不能直接等同当时可成交的价格。

| 环节 | 定义与检查重点 |
| --- | --- |
| TR | 当日高低差、高价对昨收差绝对值、低价对昨收差绝对值的最大值 |
| +DM/−DM | 高价上移与低价下移竞争；只有较大且为正的一边保留，相等时都记0 |
| ATR | TR的Wilder均值，用于归一化方向动量 |
| +DI/−DI | 各自平滑DM除以ATR，再乘100 |
| DX | 两个DI差值的绝对值除以DI之和，再乘100 |
| ADX | DX的第二层Wilder平滑，只表达强弱 |

递推系数1/n与Wilder一致，但直接调用ewm(alpha=1/n, adjust=False)通常从第一个观测值起算，不等于先用n期算术均值初始化。要与某款软件逐点对齐，还需相同的首期处理、预热长度和缺失值规则。下面显式使用均值种子，并让第一行没有昨收的TR/DM保持缺失；n=14时ADX通常要到第28根数据才开始有效。

##### 3. 完整实现：日线、DI、ADX和状态输出

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()  # 由受控环境提供凭据，不写入代码

def wilder_mean(series, n):
    if n < 2:
        raise ValueError("n must be at least 2")
    s = pd.to_numeric(series, errors="coerce").astype(float)
    out = pd.Series(np.nan, index=s.index)
    start = s.first_valid_index()
    if start is None:
        return out
    k = s.index.get_loc(start)
    if s.iloc[k:].isna().any():
        raise ValueError("internal missing value; repair the input first")
    if len(s) < k + n:
        return out
    seed = k + n - 1
    out.iloc[seed] = s.iloc[k:k+n].mean()
    for i in range(seed + 1, len(s)):
        out.iloc[i] = (out.iloc[i-1] * (n-1) + s.iloc[i]) / n
    return out

def adx_table(frame, n=14):
    required = {"trade_date", "high", "low", "close"}
    if frame is None or not required.issubset(frame.columns):
        raise ValueError("missing daily bars or fields")
    d = frame.copy().sort_values("trade_date").reset_index(drop=True)
    if d["trade_date"].duplicated().any():
        raise ValueError("duplicate trade dates")
    for col in ["high", "low", "close"]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
    v = d[["high", "low", "close"]]
    if not np.isfinite(v.to_numpy()).all() or (v <= 0).any().any():
        raise ValueError("invalid OHLC")
    if ((d.high < d.low) | (d.close > d.high) | (d.close < d.low)).any():
        raise ValueError("inconsistent OHLC")
    up, down = d.high.diff(), -d.low.diff()
    plus_dm = up.where((up > down) & (up > 0), 0.0)
    minus_dm = down.where((down > up) & (down > 0), 0.0)
    tr = pd.concat([d.high-d.low, (d.high-d.close.shift()).abs(),
                    (d.low-d.close.shift()).abs()], axis=1).max(axis=1)
    tr.iloc[0] = plus_dm.iloc[0] = minus_dm.iloc[0] = np.nan
    atr = wilder_mean(tr, n)
    p = 100 * wilder_mean(plus_dm, n) / atr.replace(0, np.nan)
    m = 100 * wilder_mean(minus_dm, n) / atr.replace(0, np.nan)
    total = p + m
    dx = 100 * (p-m).abs() / total.replace(0, np.nan)
    # 完全无方向动量且 ATR 有效时，约定 DX=0；ATR=0 仍为不可判断。
    dx = dx.mask((total == 0) & (atr > 0), 0.0)
    d["plus_di"], d["minus_di"] = p, m
    d["adx"] = wilder_mean(dx, n)
    return d

def adx_state(symbol, count=250, n=14):
    bars = qd.klines.get(symbol, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    if bars is None or bars.empty:
        return {"symbol": symbol, "state": "无数据"}
    last = adx_table(bars, n).iloc[-1]
    values = last[["plus_di", "minus_di", "adx"]].astype(float)
    if not np.isfinite(values).all():
        return {"symbol": symbol, "state": "预热不足或零波幅"}
    a, p, m = last.adx, last.plus_di, last.minus_di
    state = "强趋势" if a >= 25 else ("过渡" if a >= 20 else "震荡")
    direction = "偏多" if p > m else ("偏空" if m > p else "无方向优势")
    return {"symbol": symbol, "trade_date": str(last.trade_date),
            "adx": round(a, 1), "plus_di": round(p, 1),
            "minus_di": round(m, 1), "state": state, "direction": direction}

# 手动核对数据日期和权限后，才在自己的研究环境调用：
# print(adx_state("000001.SZ"))
# print(adx_state("600519.SH"))
```
代码保留了获取250根前复权日线及逐标的查询两部分，但示例调用已注释。此处只检查语法与计算路径，没有取得当前市场数据。对于全平价格导致ATR为0的情况，结果不可判断；如果有效区间内部出现缺失，函数会报错，提醒检查输入，而不是把无效ADX归入震荡。日期字符串也必须按接口约定标准化；跨格式混排时应先转换为明确的日期类型再排序。

##### 4. 理解输出，避免把演示数值当行情

例如一组假设输出中，ADX=35.7、+DI=24.9、−DI=11.7，对应强趋势且方向偏多；另一组ADX=14.2、+DI=20.6、−DI=26.4，则是弱趋势环境下方向偏空。这些数字只演示解释方法，不代表平安银行或贵州茅台目前的指标，更不是本次运行结果。显示值可以四舍五入，筛选应使用未舍入值。

把过滤器接入回测时，应在当日完整收盘数据可用后生成信号，下一可交易时点再考虑成交；还要处理停牌、涨跌停、滑点和费用。不能用当日完整高低收在同一根尚未结束的K线上成交。震荡时停用突破策略，也不意味着均值回归必然有效。

##### 5. 阈值、复权和滞后是三道边界

ADX经过两层平滑，适合确认已有趋势而非预测拐点。周期改小会更敏感，也可能增加假信号；周期改大可能漏掉行情前段。阈值应在样本外验证，避免反复调参数只追求历史曲线。

与软件数值不同，先检查交易日期、复权方式、OHLC、种子和预热范围，再看平滑系数；不要只换成rolling均值来凑数。日线权限、历史深度、调用次数和批量规模都要按实际账户确认，本文不宣称某个免费套餐一定包含全部能力。

##### 6. 常见问题（FAQ）

**Q：1. ADX到多少才算有趋势？**

**A：** 20和25是常见经验分界，低于20常被视作震荡，20至25观察，25以上偏趋势。实际采用前应按研究周期验证，并与数据有效性一起判断。

**Q：2. 高ADX能说明是上涨吗？**

**A：** 不能。多空方向需要另外比较+DI和−DI，强下跌同样会让ADX升高；两者相等时应明确返回无方向优势。

**Q：3. 怎样与均线或突破策略结合？**

**A：** 可先检查ADX是否达到约定阈值，再决定是否启用顺势信号。把过滤规则、信号时点和下一时点成交规则写进回测，加入交易成本，并比较加入前后的样本外表现。

**Q：4. 计算ADX需要什么数据权限或费用？**

**A：** 计算本身在本地完成；取日线所需权限、可用历史及调用限额以当前账户和服务约定为准。先用可获取的小样本核对，不把示例当作套餐承诺。

##### 7. 小结

把行情清洗、Wilder初始化与零分母处理固定下来，ADX才是可解释的状态指标。它帮助分辨趋势环境，方向仍由DI辅助，交易是否可行还取决于时间、流动性与风险约束。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第93行｜如何用 Python 做 RSI 超卖选股？（全市场筛 RSI<30 的抄底候选）

标题：Python全市场RSI超卖筛选：批量日线、Wilder口径与异常清单

摘要：用股票池确定范围，批量读取前复权日线，按Wilder规则计算RSI(14)，筛出未舍入数值低于30的候选；同时保留停牌、数据不足和失败记录，超卖名单只能用于后续研究，不能直接当买入指令。

正文：

**一句话回答：**用股票池确定范围，批量读取前复权日线，按Wilder规则计算RSI(14)，筛出未舍入数值低于30的候选；同时保留停牌、数据不足和失败记录，超卖名单只能用于后续研究，不能直接当买入指令。

##### 1. 先明确筛选清单的意义

RSI衡量一定时期上涨与下跌变动的相对强弱，不是估值指标。全市场筛选的四项工作分别是拿到完整标的池、对齐日线复权、固定平滑定义和控制批量取数。仅把一只股票的RSI复制到循环里，并不能说明结果已覆盖全市场。

下跌趋势中RSI可能长期低位钝化，RSI<30不保证反弹。技术研究还应结合价格结构、成交量、均线或ADX等趋势信息，预设风险预算；高RSI也不能独立作为卖出保证。这个示例不下单，不承诺任何收益。

##### 2. 参数与Wilder边界处理

| 项目 | 本文设置 | 含义和限制 |
| --- | --- | --- |
| 周期n | 14 | 常见参数，也可研究6或12，输出列不再硬写rsi14 |
| 超卖线 | 30；更严格时可研究20 | 使用last<thr，恰好等于阈值不入选 |
| 超买线 | 常用70，或研究80 | 需要独立改为last>70，不能反转空表 |
| 取数长度 | 默认120根 | n+5仅是最低门槛，稳定对齐应提供更多预热 |
| 平滑 | 首n个涨跌变化的均值，再按1/n递推 | 与直接ewm首值初始化可能有短期差异 |
| 分批 | 示例150个代码 | 仅示意，实际大小与间隔按账户限额设置 |

平均损失为0但存在平均收益时，RSI应为100；只有损失时为0；收益和损失都为0时，本文约定为中性50并说明口径。若仅把分母0换成NaN，会漏掉持续上涨的边界，也容易在后续比较时悄悄丢掉数据。

##### 3. 完整流程：指标函数、分批筛选与失败记录

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
COLUMNS = ["symbol", "trade_date", "close", "rsi", "oversold"]

def wilder_rsi(close, n=14):
    s = pd.to_numeric(close, errors="coerce").astype(float)
    if n < 2 or not np.isfinite(s).all() or (s <= 0).any():
        raise ValueError("invalid period or close")
    delta = s.diff()
    gain, loss = delta.clip(lower=0), (-delta).clip(lower=0)
    ag = pd.Series(np.nan, index=s.index)
    al = ag.copy()
    if len(s) <= n:
        return ag
    ag.iloc[n], al.iloc[n] = gain.iloc[1:n+1].mean(), loss.iloc[1:n+1].mean()
    for i in range(n+1, len(s)):
        ag.iloc[i] = (ag.iloc[i-1]*(n-1) + gain.iloc[i]) / n
        al.iloc[i] = (al.iloc[i-1]*(n-1) + loss.iloc[i]) / n
    out = 100 - 100 / (1 + ag / al.replace(0, np.nan))
    out = out.mask((ag > 0) & (al == 0), 100.0)
    out = out.mask((ag == 0) & (al > 0), 0.0)
    return out.mask((ag == 0) & (al == 0), 50.0)

def rsi_oversold_screen(symbols, expected_date, count=120, n=14, thr=30.0):
    if not 0 <= thr <= 100:
        raise ValueError("threshold outside RSI range")
    batch = qd.klines.batch(symbols, period="1d", count=count,
                            adjust="forward", to_dataframe=True)
    hits, issues = [], []
    for sym in symbols:
        frame = batch.get(sym)
        try:
            if frame is None or len(frame) < n+5:
                raise ValueError("missing bars or insufficient warmup")
            d = frame.copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            d = d.sort_values("trade_date").reset_index(drop=True)
            if d.trade_date.duplicated().any():
                raise ValueError("duplicate date")
            if d.trade_date.iloc[-1].date() != pd.Timestamp(expected_date).date():
                raise ValueError("stale or unexpected final trading date")
            last = float(wilder_rsi(d.close, n).iloc[-1])
            if not np.isfinite(last):
                raise ValueError("RSI is not ready")
            hits.append({"symbol": sym, "trade_date": str(d.trade_date.iloc[-1].date()),
                         "close": float(d.close.iloc[-1]), "rsi": last,
                         "oversold": last < thr})
        except (KeyError, ValueError, TypeError) as exc:
            issues.append({"symbol": sym, "error": str(exc)})
    rows = pd.DataFrame(hits, columns=COLUMNS)
    result = rows.loc[rows.oversold.astype(bool)].sort_values("rsi")
    return result, issues

def run_full_market(expected_date, thr=30.0, batch_size=150):
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    pool = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    if pool is None or pool.empty or "symbol" not in pool:
        raise ValueError("universe is unavailable")
    symbols = pool.symbol.dropna().drop_duplicates().tolist()
    chunks, issues = [], []
    for i in range(0, len(symbols), batch_size):
        part, failures = rsi_oversold_screen(symbols[i:i+batch_size], expected_date, thr=thr)
        chunks.append(part)
        issues.extend(failures)
    hits = pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame(columns=COLUMNS)
    return hits.sort_values("rsi"), pd.DataFrame(issues)

# 收盘后确认目标交易日，再主动运行；本示例未调用：
# hits, skipped = run_full_market(expected_date="YYYY-MM-DD")
```
取数失败与单只数据无效是两类事件：上面的批量接口请求若整体报错，会中断并保留真实错误，不能伪装成没有超卖标的；单只标的校验失败则进入issues清单。生产研究还需要按服务约定加入有上限的重试、请求间隔与断点记录，150只分组本身不构成防限频保证。交易日字段若是整数或其他格式，应按接口明确格式解析，禁止猜测时间戳单位。

##### 4. 怎样检查结果完整性

结果至少检查股票池总数、成功计算数量、无数据数量、过期数量及接口错误数量，而不是只看命中名单长短。输出保留交易日期和原始RSI浮点值，展示时才保留一位小数；否则29.96显示30.0可能被误解为没有满足条件。股票池应去重并保存当次快照，复盘不能拿今天的成分股替代历史池而忽略退市和新上市股票。

停牌股最后一根有效K线可能早于目标日，函数会将其列为过期。上市时间短、可取历史不足或长期缺失也会进入异常清单。expected_date必须是已完成的目标交易日，不直接用自然日替代交易日历。日内未结束的日线不适合与完整收盘样本混用。

例如一个八只股票的演示集合里，如果有某只RSI约26，只能说明它满足阈值，不能据此宣称全市场扫描成功；这里没有执行这类扫描，也没有真实的命中数量或股票推荐。

##### 5. 数据、费用和解释范围

前复权有助于减少除权缺口对涨跌差分的污染，但历史快照和调整口径仍应记录，不能把复权价格直接当成交报价。与行情软件不一致时，除平滑系数外还要检查种子、可用历史、缺失处理和交易日期。

全市场universe、批量接口、日线深度与并发限额是否开放，需要以当前账号授权为准。不要从示例批大小推断免费额度，也不要因为没有返回某只股票就认为其不存在。超买筛选可以复用同一指标，把比较改成大于70，并单独命名输出，仍要保留日期与错误。

##### 6. 常见问题（FAQ）

**Q：1. 为何RSI和常用行情软件有细小差别？**

**A：** 逐项比对复权日线、期数、首个均值种子、预热长度以及软件的缺失处理。rolling简单均值与Wilder递推本来就不同，直接ewm的初始值也可能留下差异。

**Q：2. RSI低于30可以马上买入吗？**

**A：** 不应这样理解。它只标识近期相对弱势，下跌趋势里可能反复低于30。需另行验证信号和风险控制，并按可交易时点处理停牌、涨跌停和成本。

**Q：3. 能否同时做RSI大于70的提示？**

**A：** 可以，保留同一指标和有效性检查，改用last>70筛选；提示不等于必须减仓，需结合研究规则和持仓约束。

**Q：4. 全市场运行是否一定需要某种付费套餐？**

**A：** 不能从代码判断。先确认账户的universe、日线、批量数量及历史深度权限，再估算调用量和预算；本文没有实际验证现行价格或套餐。

##### 7. 小结

一份可信的RSI清单要同时交付命中项和未覆盖项。固定Wilder初始化、零损失边界、目标交易日及分批记录，才能把RSI<30作为可复核的候选条件，而不是把超卖误写成必涨。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-13_1500_D_csdn -->
#### CSDN

来源：Sheet2 第160行｜如何用 Python 筛选创 52 周新高的股票？（全市场新高突破选股）

标题：Python筛选52周新高：排除当日、固定250日窗口并保留未覆盖清单

摘要：把最新已收盘价格与此前250根日线的最高价比较，并用同日成交额过滤；全市场股票池只是当前范围，足够历史、统一复权、固定目标日和批量错误记录，才让“52周新高”这个名称与实际计算一致。

正文：

**一句话回答：**把最新已收盘价格与此前250根日线的最高价比较，并用同日成交额过滤；全市场股票池只是当前范围，足够历史、统一复权、固定目标日和批量错误记录，才让“52周新高”这个名称与实际计算一致。

##### 1. 先固定“新高”的严格定义

这里的比较是最新收盘≥此前250根日线high的最大值，不包含当日high；相等算触及，若要求严格突破，应改为大于。它和“盘中最高价创新高”“最高收盘价创新高”是三种不同筛选。52周约250个交易日只是惯用近似，本文精确定义为250根有效日线；若要自然日期往前52周，应使用带日期边界的区间。

窗口必须真的拥有前250根加当前1根。只拿60根的新股就称52周新高，或者把260根请求全部历史都取最大，都会造成名称与计算不一致。260是请求根数，不是给非交易日留空行；接口日线通常按已存在交易记录返回，还需核对缺失记录和停牌处理。

##### 2. 股票池与字段先留快照

| 快照列 | 常见含义 | 注意事项 |
| --- | --- | --- |
| symbol | 带市场后缀的代码 | 去重并保存请求范围 |
| ext.name | 名称 | 若版本字段不同需映射，不假定name在顶层 |
| last_price | 观察时点最新价 | 不直接混入收盘日线筛选 |
| amount | 快照成交额 | 本实现筛选采用目标日线的amount |
| ext.change_pct | 涨跌幅小数 | 0.03展示为3%，按文档核对单位 |
| ext.turnover_rate | 换手率小数 | 不与百分数字符串混用 |

全市场可能是数千只标的，但5561行18列之类形状只是历史演示，不能当当前固定规模。本次没有请求股票池。CN_Stock范围也需按服务说明确认，不应从名称推断任何时点都覆盖所有上市、退市或特殊证券。

##### 3. 完整实现：固定历史窗口与分批任务

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()
COLUMNS = ["symbol", "trade_date", "close", "hist_high", "amount", "is_new_high"]

def week52_high_screen(symbols, expected_date, lookback=250, near=0.0, min_amount=5e7):
    if lookback < 1 or not 0 <= near < 1 or min_amount < 0:
        raise ValueError("invalid screen parameters")
    batch = qd.klines.batch(symbols, period="1d", count=max(260, lookback+1),
                            adjust="forward", to_dataframe=True)
    rows, issues = [], []
    for sym in symbols:
        try:
            frame = batch.get(sym)
            if frame is None or len(frame) < lookback+1:
                raise ValueError("not enough history for the declared lookback")
            d = frame.copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            d = d.sort_values("trade_date").reset_index(drop=True)
            if d.trade_date.duplicated().any():
                raise ValueError("duplicate date")
            if d.trade_date.iloc[-1].date() != pd.Timestamp(expected_date).date():
                raise ValueError("last date does not match completed target day")
            for col in ["high", "close", "amount"]:
                d[col] = pd.to_numeric(d[col], errors="coerce")
            v = d[["high", "close", "amount"]].tail(lookback+1)
            if not np.isfinite(v.to_numpy()).all():
                raise ValueError("missing or infinite value")
            if (v[["high", "close"]] <= 0).any().any() or (v.amount < 0).any():
                raise ValueError("invalid price or amount")
            if (v.close > v.high).any():
                raise ValueError("close above high")
            previous_high = float(d.high.iloc[-lookback-1:-1].max())
            last = d.iloc[-1]
            rows.append({"symbol": sym, "trade_date": str(last.trade_date.date()),
                         "close": float(last.close), "hist_high": previous_high,
                         "amount": float(last.amount),
                         "is_new_high": bool(last.close >= previous_high*(1-near))})
        except (ValueError, KeyError, TypeError) as exc:
            issues.append({"symbol": sym, "error": str(exc)})
    table = pd.DataFrame(rows, columns=COLUMNS)
    hit = table.loc[table.is_new_high.astype(bool) & (table.amount >= min_amount)]
    return hit.sort_values("amount", ascending=False), issues

def run_full_market(expected_date, min_amount=5e7, near=0.0, batch_size=150):
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    pool = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    if pool is None or pool.empty or "symbol" not in pool:
        raise ValueError("universe unavailable")
    symbols = pool.symbol.dropna().drop_duplicates().tolist()
    pieces, issues = [], []
    for i in range(0, len(symbols), batch_size):
        hits, errors = week52_high_screen(symbols[i:i+batch_size], expected_date,
                                          near=near, min_amount=min_amount)
        pieces.append(hits)
        issues.extend(errors)
    result = pd.concat(pieces, ignore_index=True) if pieces else pd.DataFrame(columns=COLUMNS)
    return result.sort_values("amount", ascending=False), pd.DataFrame(issues)

# 示例未运行：
# pool = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
# print(pool[["symbol", "ext.name", "last_price", "amount"]].head())
# hits, errors = run_full_market(expected_date="YYYY-MM-DD")
```
批量请求整体异常不会被记录成零命中；应保存真实错误并中断该批次，单只数据问题则进入issues。空结果仍保留列结构，避免空concat报错，也不会把没拿到数据说成市场没有新高股票。目标日必须是已经结束的交易日，整数日期或特殊时间格式需要按接口明确解析。

##### 4. near与流动性过滤怎样解释

near=0使用close≥hist_high；near=0.02时，下限变成历史高点的98%，也会包含已经突破高点的股票。若只想看“尚未突破但接近”，应额外加close<hist_high，不把near名单误称纯突破前清单。比较用未舍入值，展示时再处理小数。

min_amount=5e7是5000万元示意门槛，必须先确认amount确实以元计，不能把手、股或千元混入。成交额达标不保证下一开盘能成交，也不代表突破后必涨。可以在研究中加入风险约束、基本面或止损，但不能直接从筛选结果生成买入承诺。

##### 5. 当前筛选与历史回测不是一回事

前复权便于减少除权断层对价格比较的影响，但需要记录调整口径和快照；新高规则依赖历史数据是否完整。当前池不含已退市证券可能形成幸存者偏差，跳过不足250根的新股只保证窗口足够，不能消除退市样本缺失。回测必须另外获取当时的股票池与信息可得时点。

按100至200个代码试批，150只是示例，不保证不会触发限频。实际限额、重试和并发行为要确认SDK版本与账号设置，并保存批次检查点；缓存增量数据可减少重复读取。不能承诺内置429重试一定存在或一定成功。若改为半年，应明确lookback如125，而非只改count后仍比较250根。全市场、历史深度及费用需实际核验。

##### 6. 常见问题（FAQ）

**Q：1. 为什么与行情软件的新高名单不同？**

**A：** 不只看复权，还要比对新高是收盘还是最高价、窗口是否含当日、250根还是自然52周、相等是否算突破，以及目标日与缺失数据。统一定义后再逐股定位。

**Q：2. 可以筛接近新高但还没突破吗？**

**A：** near=0.02允许价格达到历史高点98%以上，但默认也包括已突破项。若只要接近未突破，请同时要求close<hist_high，并保留未舍入价格比较。

**Q：3. 全市场会很慢或被限频吗？**

**A：** 有可能。批量接口与150分批能组织工作，不能保证额度或速度；按实际限额设置间隔和有界重试，记录失败，缓存日线做增量更新。

**Q：4. 全市场股票池与历史日线是否免费？**

**A：** 取决于实际账户的范围、历史深度和调用限制。这里未验证现行服务价格，也不把少量示例的可用性推广到全市场。

##### 7. 小结

可信的新高清单应把定义写死：此前多少根、比较什么价格、何时可得、哪些股票未覆盖。固定窗口和交易日，保留错误与流动性单位，才能把强势候选与可交易收益清楚区分。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-13_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第101行｜如何用 Python 做 ATR 移动止损（吊灯止损）回测？控回撤的正确姿势

标题：Python实现ATR吊灯止损：单调抬线、金叉入场与次日退出回测

摘要：以持仓期峰值减K倍ATR形成候选止损，再与旧止损取最大值保证只上移；用已知均线交叉入场，日线触及已有止损后在下一可成交开盘退出，并同时评估收益、回撤和执行限制。

正文：

**一句话回答：**以持仓期峰值减K倍ATR形成候选止损，再与旧止损取最大值保证只上移；用已知均线交叉入场，日线触及已有止损后在下一可成交开盘退出，并同时评估收益、回撤和执行限制。

##### 1. 波动适配不等于回撤保证

固定百分比止损对高波动标的可能太紧，对低波动标的可能太松。ATR用真实波幅度量价格尺度，K倍ATR提供随波动调整的距离。它不是预测指标，也不能确保任何样本的最大回撤变小。震荡行情里频繁触线可能增加费用、错过反弹，收益和回撤都应一并报告。

吊灯止损若只算peak−K×ATR，ATR上升时线仍可能下降；要落实“只上移”，必须保存旧线并取max(old_stop, candidate)。持仓峰值也只能从真实入场之后累积，不能把买入前的高点当成已经获得的利润保护。

##### 2. ATR、入场与费用参数

| 参数 | 示例 | 定义和边界 |
| --- | --- | --- |
| atr_n | 14 | TR均值种子后按Wilder系数1/n递推 |
| k | 3.0，常研究2至4 | 越大初始距离通常更宽，但不保证回撤单调变化 |
| fast/slow | 20/60 | 从前一状态到后一状态真实金叉入场，死叉退出 |
| 出场方式 | 下一可成交开盘 | 日线确认触线，非承诺按止损线成交 |
| buy_fee/sell_fee | 各0.0006 | 单边教学比例，不等同真实税费清单 |

TR是高低差与高低对昨收差绝对值的最大者。简单rolling均值ATR与经典Wilder初始化递推不是同一序列，本文明确采用后者，并保留预热不足为缺失。只要快线高于慢线就入场属于多头状态条件，不是每次都发生金叉；这里用连续两日的比较确定交叉。

##### 3. 完整实现：止损生命周期与净值

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

def atr_wilder(d, n=14):
    if n < 2:
        raise ValueError("ATR period too small")
    prev = d.close.shift()
    tr = pd.concat([d.high-d.low, (d.high-prev).abs(),
                    (d.low-prev).abs()], axis=1).max(axis=1)
    tr.iloc[0] = np.nan
    out = pd.Series(np.nan, index=d.index)
    if len(d) > n:
        out.iloc[n] = tr.iloc[1:n+1].mean()
        for i in range(n+1, len(d)):
            out.iloc[i] = (out.iloc[i-1]*(n-1)+tr.iloc[i])/n
    return out

def backtest_trailing(frame, executable, atr_n=14, k=3.0,
                       fast=20, slow=60, buy_fee=0.0006, sell_fee=0.0006):
    if not 1 < fast < slow or atr_n < 2 or k <= 0:
        raise ValueError("invalid period or multiplier")
    if not 0 <= buy_fee < 1 or not 0 <= sell_fee < 1:
        raise ValueError("invalid fee")
    if frame is None or len(frame) <= max(slow, atr_n)+1:
        raise ValueError("insufficient history")
    d = frame.copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d.trade_date.duplicated().any():
        raise ValueError("duplicate date")
    cols = ["open", "high", "low", "close"]
    d[cols] = d[cols].apply(pd.to_numeric, errors="coerce")
    if not np.isfinite(d[cols].to_numpy()).all() or (d[cols] <= 0).any().any():
        raise ValueError("invalid OHLC")
    if ((d.high < d[["open", "close"]].max(axis=1)) |
        (d.low > d[["open", "close"]].min(axis=1))).any():
        raise ValueError("OHLC bounds inconsistent")
    allowed = pd.Series(executable).reindex(d.trade_date)
    if allowed.isna().any() or not allowed.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError("execution mask not verified")
    d["atr"] = atr_wilder(d, atr_n)
    d["ma_f"], d["ma_s"] = d.close.rolling(fast).mean(), d.close.rolling(slow).mean()
    cash, qty, peak, stop = 1.0, 0.0, None, None
    pending_breach = False
    start = max(slow, atr_n)+1
    values, stops, trades = [], [], []
    for i in range(start, len(d)):
        row, prev, before = d.iloc[i], d.iloc[i-1], d.iloc[i-2]
        cross_up = before.ma_f <= before.ma_s and prev.ma_f > prev.ma_s
        cross_down = before.ma_f >= before.ma_s and prev.ma_f < prev.ma_s
        just_exited = False
        # stop是今日开盘前已知的线；前一天触线标记不会因无法成交而丢失。
        if qty > 0 and (pending_breach or cross_down or row.open <= stop):
            if bool(allowed.iloc[i]):
                cash = qty*row.open*(1-sell_fee)
                qty, peak, stop = 0.0, None, None
                pending_breach, just_exited = False, True
                trades.append({"date": str(row.trade_date.date()), "side": "sell"})
            else:
                pending_breach = True
        if qty == 0 and not just_exited and cross_up and bool(allowed.iloc[i]):
            qty = cash/(row.open*(1+buy_fee))
            cash, peak = 0.0, float(row.open)
            stop = peak-k*prev.atr
            pending_breach = False
            trades.append({"date": str(row.trade_date.date()), "side": "buy"})
        if qty > 0:
            # 先检查今日开始时已有的线，不能拿今日最高价抬线后回查今日最低价。
            pending_breach = pending_breach or row.low <= stop
            peak = max(peak, float(row.high))
            stop = max(stop, peak-k*row.atr)  # 收盘后更新，次日生效，只上移
        values.append(cash+qty*row.close)
        stops.append(stop if stop is not None else np.nan)
    out = d.iloc[start:].copy()
    out["nav"], out["next_stop"] = values, stops
    out["bench"] = out.close/(out.open.iloc[0]*(1+buy_fee))
    def drawdown(series):
        v = series.to_numpy()
        peaks = np.maximum.accumulate(np.r_[1.0, v])[1:]
        return float((v/peaks-1).min())
    stats = {"strat_nav": float(out.nav.iloc[-1]), "bench_nav": float(out.bench.iloc[-1]),
             "strat_maxdd": drawdown(out.nav), "bench_maxdd": drawdown(out.bench),
             "trades": trades, "open_position_at_end": qty > 0}
    return out, stats

# 未执行；这是日线收盘确认触线后、下一可成交开盘退出的教学版本：
# bars = qd.klines.get("600519.SH", period="1d", count=500,
#                      adjust="forward", to_dataframe=True)
# executable = ...  # 独立验证逐日可成交条件，不能擅自全部填True
# out, stats = backtest_trailing(bars, executable, k=3.0)
```
代码使用前一日已经结束的数据生成均线信号，在当日开盘处理。止损线于收盘更新后供次日使用，先检查当日开始时已有的旧线，再利用当日最高价和ATR抬高下一日的线。因此没有用同一日尚不知先后的high抬线，再拿当日low倒推已经触发。

##### 4. 延迟触线退出与跳空如何理解

这是日线收盘确认、下一可成交开盘退出的策略：盘中跌破旧线，不模拟当时立刻成交，而是保留pending_breach。若第二天开盘仍不能成交，触线状态继续保留；价格即使反弹也不会抹掉尚未执行的退出决定。若开盘直接跳到止损线下，且具备可成交条件，就用该开盘近似，而不是按更有利的止损价填单。

这种延迟模型可能比实时止损承担更大盘中和隔夜风险，不可将“避免日线高低先后歧义”说成真实订单风控已完成。开盘价可得也不保证排队成交，executable需要独立证据，真实买卖方向的可成交、库存及限制还应分开建模。此处没有同日买入再卖出，数量可分、费用比例化，未包含整手、最低佣金或完整税费。前复权高低开收用于相对收益研究，不是报单价格。

##### 5. 读历史演示，也承认未运行项

一组旧演示给出策略净值0.820、基准0.976、最大回撤−0.215与−0.279。它表达的尺度是策略收益更低、回撤绝对值较小：21.5%小于27.9%，但数值上−0.215大于−0.279，比较符号不能写反。这些不是本次修订代码的结果，没有当次快照、成交资料与运行证据，不能宣称当前500日表现，也不能据此断言止损普遍有效。

代码将基准与策略比较区间对齐到指标可用之后，基准计示意买入费，末尾都按未强制平仓市值估值。回撤峰值包含初始权益1。需要进一步检查交易明细、参数邻域、样本外和不同市场阶段；ATR周期、K和均线都可能过拟合。把入场换成突破或其他条件可以研究，但应独立验证，不自动继承任何旧绩效。账号数据历史深度与费用须另行确认。

##### 6. 常见问题（FAQ）

**Q：1. ATR止损比固定比例好在哪里？**

**A：** 它用波动尺度定义距离，便于对不同波动状态做统一描述，但不保证表现优于固定比例。需比较相同区间、成本和执行约束下的收益与风险。

**Q：2. K设多少合适？**

**A：** 2至4是常见研究范围，3只是示意。更大可能减少触线也可能扩大损失，更小可能更频繁退出，不能保证回撤必然单调改善；要做参数稳健性与样本外检验。

**Q：3. 只使用移动止损，可以换掉均线入场吗？**

**A：** 可以把它作为独立出场模块，接入其他已验证的入场规则。仍需清楚说明峰值从何时开始、旧线何时生效及触线后如何成交。

**Q：4. 运行示例一定要付费吗？**

**A：** 本地ATR与回测计算不等于远端数据权限。历史长度、单只或多只范围、调用量和收费应按实际账户确认，本文未核验现行套餐。

##### 7. 小结

ATR吊灯止损是一条带有状态和生效时间的纪律。保存旧线、只用持仓后峰值、承认触线后的成交延迟，再把收益与回撤放在一起看，才能看清它的适用范围和代价。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
