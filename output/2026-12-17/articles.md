# QuantDash 2026-12-17 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-17_1300_A_csdn -->
#### CSDN

来源：Sheet2 第192行｜免费股票 API 能支撑哪些自用任务？把 A 股接口权限逐项验一遍

标题：股票API的免费范围怎么验：把权限、数据返回和任务需求分开记录

摘要：用请求清单和离线响应分类建立股票接口验收表，区分未核实、认证失败、权限不足与真实可用，不把SDK方法存在当成免费额度或全市场覆盖。

正文：

**一句话回答：** 先确定自己要完成的任务，再分别核实官方当前说明、请求是否获准、返回数据是否满足要求；“免费”“不用Key”和“有这个SDK方法”是三件事。

##### 1. 先写任务清单，不从套餐口号推能力

一个收盘后查看两只股票的脚本，与全市场扫描、分钟线回放、五档盘口不是同一需求。先把市场、研究名单、周期、复权、历史区间、调用频率和必要字段落成一行配置，再谈哪部分能使用。否则第一次拿到几行价格，很容易被误解为后续所有任务都已验证。

本文以沪深各一只股票组成的显式名单为例，研究日线固定为`period="1d"`、`adjust="none"`。这只是一组请求条件，不保证账号能访问，也不把两个标的扩展为沪深京全市场。收费与匿名访问范围必须另查当前服务说明；没有可核实的说明，就保留“待确认”，不能凭演示改成“免费可用”。

QuantDash Python SDK 0.1.0存在`quotes.get`和`klines.get`入口，但它的默认服务客户端在未提供Key且环境中没有Key时，会先在本地拒绝初始化。因此，用`QuantDash()`不传参数，并不能证明请求没有认证信息：客户端可能读取`QUANTDASH_API_KEY`。

##### 2. 将能力分成三列证据

| 验收项目 | 说明资料确认了什么 | 自己的请求还要确认什么 |
| --- | --- | --- |
| 单股日线 | 方法签名支持周期、数量、起止毫秒和复权参数 | 指定股票、日期是否返回完整有效数据 |
| 显式名单快照 | `symbols`可接收字符串或列表 | 每只请求股票是否出现、时间戳是否合适 |
| 整池查询 | SDK存在`universes`参数 | 账号权限、实际返回范围、缺失项 |
| 匿名或免费范围 | 必须有当前服务条款或说明 | 请求不能偷偷带入Key，不能混用已授权会话 |
| 分钟、盘口、其他市场 | 需要逐项单独核实 | 不能由A股日线成功推导 |

三列可以分别是“资料已确认／账号尚未执行／任务不适用”。不要只放一个绿色“支持”按钮。方法存在属于客户端契约；权限属于服务器判断；字段完整性又是数据验收。把这三层拆开，记录才可以供下一次维护复核。

##### 3. 先构造请求，离线检查是否夹带认证

下面只生成URL和本地请求对象，不访问服务。示例使用SDK实现中出现的API域名与路径，给出毫秒窗口的明确算法。日期是已结束的历史日期，不是当前行情；`count`只是请求数量，不能用它承诺必然返回同样多的有效交易日。

```python
from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode
from urllib.request import Request
from zoneinfo import ZoneInfo

SH = ZoneInfo("Asia/Shanghai")
BASE = "https://api.quantdash.net"
SYMBOLS = ["600519.SH", "000001.SZ"]

def day_bounds(text):
    day = date.fromisoformat(text)
    start = datetime.combine(day, time.min, tzinfo=SH)
    stop = start + timedelta(days=1)
    return int(start.timestamp() * 1000), int(stop.timestamp() * 1000) - 1

start_ms, end_ms = day_bounds("2026-12-01")
requests = [
    Request(BASE + "/v1/quotes?" + urlencode({"symbols": ",".join(SYMBOLS)})),
    Request(BASE + "/v1/klines?" + urlencode({
        "symbol": SYMBOLS[0], "period": "1d", "count": 1,
        "start_time": start_ms, "end_time": end_ms, "adjust": "none",
    })),
]
for request in requests:
    headers = {name.lower() for name, value in request.header_items()}
    assert "x-api-key" not in headers
    assert "authorization" not in headers
    assert "cookie" not in headers
    print(request.full_url)
# 本例不调用 urlopen，也不宣称这些匿名请求会成功。
```

真正测试匿名访问时，不能拿浏览器里已登录的请求作证，也不应输出认证头、Cookie或环境变量内容。需要授权Key的独立实验应使用另一份配置并明确标注。这样，匿名失败不会误伤已授权任务，已授权成功也不会被包装成无Key成功。

##### 4. 用合成响应验证状态分类

以下完整程序只处理手写响应，不调用行情接口。认证错误、权限不足、限流、服务错误、成功但空数据应当是不同状态；任何一种错误都不能通过返回一张全零表“修好”。

```python
from dataclasses import dataclass

@dataclass
class Check:
    name: str
    state: str
    accepted: bool
    detail: str

def classify(name, status, payload, shape):
    if status == 401:
        return Check(name, "authentication_failed", False, "核对认证方式")
    if status == 403:
        return Check(name, "permission_denied", False, "请求范围未获准")
    if status == 429:
        return Check(name, "rate_limited", False, "按服务端规则等待")
    if status != 200:
        return Check(name, "request_failed", False, "保留HTTP状态")
    if not isinstance(payload, dict) or "data" not in payload:
        return Check(name, "contract_error", False, "缺少data")
    data = payload["data"]
    if not isinstance(data, shape):
        return Check(name, "contract_error", False, "返回结构不匹配")
    if not data:
        return Check(name, "empty", False, "成功响应没有有效数据")
    return Check(name, "needs_field_review", False, "还要核标的、日期、字段")

cases = [
    ("快照认证", 401, {"message": "synthetic"}, list),
    ("日线权限", 403, {"message": "synthetic"}, dict),
    ("空快照", 200, {"data": []}, list),
    ("有记录但未验收", 200, {"data": [{"symbol": "600519.SH"}]}, list),
]
for args in cases:
    result = classify(*args)
    print(result.name, result.state, result.accepted, result.detail)
assert all(not classify(*args).accepted for args in cases)
```

即使收到200和非空`data`，本例仍不给“通过”。快照至少需要核对请求集合与返回集合、`timestamp`及必要价格字段；日线还要检查目标日期是否真的存在、OHLC有限、日期唯一、复权条件固定。只有这些条件满足，某个具体任务的“账号已验证”列才有证据。

##### 5. 怎样填写最终验收记录

建议逐条保存测试时间、请求条件、资料版本、HTTP状态、标的缺失清单、字段问题和最终结论。敏感请求头不入记录。一次通过只绑定这一组条件；改市场、加标的、换复权或扩大时间范围，都要增加新记录。

免费额度和更新频率尤其不能由SDK默认值推断。SDK里的超时、重试、分块数量是客户端实现，不是服务端配额；一次短请求的耗时也不能转化为延迟保证。遇到限制时，应按实际错误停止或等待，而不是不断调并发尝试越过限制。

##### 6. FAQ：常见问题

**Q：1. 构造出无Key请求，就能说接口免费吗？**

**A：** 不能。请求构造只证明没有主动加认证头；是否允许访问、允许哪些范围及使用条件，仍需要当前官方说明与实际响应。本文没有把构造示例标成成功调用。

**Q：2. 单股不复权日线成功后，整池和分钟线能直接勾选支持吗？**

**A：** 不能。每个市场、周期、查询范围都对应不同的验收条件。两只股票的结果只证明这两只在相应日期与请求参数下被检验过。

**Q：3. 为什么200也可能验收失败？**

**A：** 网络成功不代表任务完成。返回可能为空、漏标的、缺目标日或包含无法解释的字段。失败清单保留实际原因，才能区分访问能力与数据质量。

##### 7. 小结

先定义任务，再区分资料证据、账号响应和数据验收。没有执行的项目保持待确认，没有核实的免费能力不写成承诺，这比一张没有条件的“接口支持表”更适合维护个人研究脚本。

##### 8. 参考

- [QuantDash SDK 0.1.0发布页](https://pypi.org/project/quantdash/0.1.0/)
- [日线兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

<!-- article:2026-12-17_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第146行｜每天收盘后 5 分钟，用 Python 扫出A股全市场量价异动

标题：收盘后量价异动扫描：五类规则、历史基线与完整Python脚本

摘要：用快照与批量日线建立五类量价候选，修正历史均量含当日、5天窗口与字符串排序等问题，完整保留分步代码和组合脚本，明确数据覆盖与耗时边界。

正文：

**一句话回答：** 用同一观察日的日线量价建立五类候选规则，再保存请求范围、失败项与重叠信号；运行耗时和覆盖面必须实际测量，扫描标签不等于交易建议。

##### 1. 从“全都看一遍”改为可复核的候选列表

收盘后的研究任务可以先用快照识别当前可见股票，再用历史日线比较量价。QuantDash在这里承担取数角色：`quotes.get(universes="CN_Stock")`与`klines.batch`提供两类入口，但接口存在不表示账号必然获准查询整池，也不保证某次返回覆盖了所有上市股票。观察报告应写“本次返回且通过检查的范围”，并保留缺失与被过滤数量。

使用已有授权环境，安装`quantdash`与`pandas`并配置`QUANTDASH_API_KEY`。不要在日志打印Key。下面各分步骤按顺序运行；第7节另给独立组合脚本。例子中的股票数量、5000万元过滤和量比阈值都是研究条件，不是经过本次实测优化的参数。



```python
import pandas as pd
import math

def validate_snapshot(frame):
    required = {"symbol", "last_price", "prev_close", "amount", "timestamp"}
    if not required.issubset(frame.columns) or frame.empty:
        raise ValueError("快照为空或缺少必要字段")
    if frame["symbol"].duplicated().any():
        raise ValueError("快照标的重复")
    result = frame.copy()
    for name in ["last_price", "prev_close", "amount"]:
        result[name] = pd.to_numeric(result[name], errors="raise")
    if not result[["last_price", "prev_close", "amount"]].apply(lambda col: col.map(math.isfinite)).all().all():
        raise ValueError("快照包含非有限数")
    dates = pd.to_datetime(result["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    if dates.nunique() != 1:
        raise ValueError("快照观察日期混合")
    result.attrs["as_of_date"] = dates.iloc[0]
    result = result[(result["last_price"] > 0) & (result["prev_close"] > 0)].copy()
    if result.empty:
        raise ValueError("没有通过价格检查的快照")
    return result

def daily_frame(frame):
    if frame is None or frame.empty:
        return None
    result = frame.sort_values("trade_date").reset_index(drop=True).copy()
    if result["trade_date"].duplicated().any():
        raise ValueError("日线日期重复")
    for name in ["open", "high", "low", "close", "volume"]:
        result[name] = pd.to_numeric(result[name], errors="raise")
    if not result[["open", "high", "low", "close", "volume"]].apply(lambda col: col.map(math.isfinite)).all().all():
        raise ValueError("日线存在缺值")
    if (result[["open", "high", "low", "close"]] <= 0).any().any() or (result["volume"] < 0).any():
        raise ValueError("日线价格或量不合要求")
    return result

from quantdash import QuantDash

qd = QuantDash()

# 全部 A 股当日行情
all_cn = validate_snapshot(qd.quotes.get(universes="CN_Stock", to_dataframe=True))
print(f"本次返回标的数: {len(all_cn)}")

# 计算涨跌幅
all_cn["change_pct"] = (all_cn["last_price"] - all_cn["prev_close"]) / all_cn["prev_close"]
```



快照先检查标的唯一性、价格分母和必要字段。涨跌幅按`last_price / prev_close - 1`自行算成小数，避免把扩展字段可能存在的百分数口径混进0.05等阈值。时间戳还应与收盘任务的目标日核对，休市快照不得被误写成“今天仍在更新”。

##### 2. 放量：历史基线不能把今天也算进去

活跃过滤保留成交额大于`5e7`的记录。成交额计量必须符合该来源合同；这里不将不同市场或其他供应方的量额直接混算。量比使用同一日线序列中的当日成交量除以前20个观察的均量，请求至少21条，避免把当日放量本身计入分母。

日线不足21条、均量缺失或为0的标的不应进入比例比较。快照的量字段不用于与历史均量跨接口比较，避免在单位未独立核实前做手/股换算。以下阈值`2.5`只是候选规则。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

all_cn = validate_snapshot(qd.quotes.get(universes="CN_Stock", to_dataframe=True))
all_cn["change_pct"] = (all_cn["last_price"] - all_cn["prev_close"]) / all_cn["prev_close"]

# 过滤掉成交额太小的（低于 5000 万，流动性不够）
active = all_cn[all_cn["amount"] > 5e7].copy()
print(f"活跃标的: {len(active)} 只")

# 拉这些票最近 20 天的 K 线，计算历史均量
symbols = active["symbol"].tolist()

# 批量组织请求；耗时、失败与覆盖须实际记录。
klines = qd.klines.batch(
    symbols, period="1d", count=21,
    adjust="none", to_dataframe=True, show_progress=True,
)
klines = {sym: daily_frame(frame) for sym, frame in klines.items()}
latest_dates = {str(frame["trade_date"].iloc[-1]) for frame in klines.values() if frame is not None}
if latest_dates != {all_cn.attrs["as_of_date"]}:
    raise ValueError("不同标的日线截止日不一致")

# 计算每只票的 20 日均量
avg_volumes = {}
for sym, kdf in klines.items():
    if kdf is not None and len(kdf) >= 21:
        avg_volumes[sym] = kdf["volume"].iloc[-21:-1].mean()

daily_today_volume = {sym: kdf["volume"].iloc[-1] for sym, kdf in klines.items()
    if kdf is not None and len(kdf) >= 21}
active["volume"] = active["symbol"].map(daily_today_volume)
active["avg_vol_20d"] = active["symbol"].map(avg_volumes)
active = active.dropna(subset=["avg_vol_20d", "volume"])
active = active[active["avg_vol_20d"] > 0].copy()
active["vol_ratio"] = active["volume"] / active["avg_vol_20d"]

# 筛选放量票：今日成交量 > 2.5 倍 20 日均量
volume_surge = active[active["vol_ratio"] > 2.5].sort_values("vol_ratio", ascending=False)

print(f"\n=== 放量异动（量比 > 2.5x）: {len(volume_surge)} 只 ===")
print(volume_surge[["symbol", "last_price", "change_pct", "vol_ratio", "amount"]]
      .head(20).to_string(index=False))
```



##### 3. 先缩量再放量：明确5天和10天窗口

这一组条件需要当前观察、此前5个观察和再之前10个观察，所以最少16条。用`[-6:-1]`取得此前5天，`[-16:-6]`取得再之前10天；不会把只有4天的窗口叫作5天。比较条件为近期均量低于基准0.7倍、当前量高于基准2倍，报告中另计算相对近期均量的放大倍数。

这只是量的形状标签，不能据此认定有新资金或已形成底部。成交量说明交易活跃程度，不提供资金身份与未来方向的证明。



```python
# 找"缩量后放量"的票
bottom_volume = []

for sym, kdf in klines.items():
    if kdf is None or len(kdf) < 16:
        continue

    kdf = kdf.sort_values("trade_date").reset_index(drop=True)

    # 最近 5 天之前的 10 天均量（"缩量期"基准）
    base_vol = kdf["volume"].iloc[-16:-6].mean()
    # 最近 5 天均量（"缩量期"）
    quiet_vol = kdf["volume"].iloc[-6:-1].mean()
    # 今天成交量
    today_vol = kdf["volume"].iloc[-1]

    if base_vol == 0 or quiet_vol == 0:
        continue

    # 条件：最近 5 天缩量（< 基准的 0.7 倍），今天放量（> 基准的 2 倍）
    if quiet_vol < base_vol * 0.7 and today_vol > base_vol * 2:
        bottom_volume.append({
            "symbol": sym,
            "缩量期均量": int(quiet_vol),
            "今日成交量": int(today_vol),
            "放量倍数": round(today_vol / quiet_vol, 1),
        })

bv_df = pd.DataFrame(bottom_volume, columns=["symbol", "缩量期均量", "今日成交量", "放量倍数"]).sort_values("放量倍数", ascending=False)
print(f"\n=== 缩量后突然放量: {len(bv_df)} 只 ===")
print(bv_df.head(15).to_string(index=False))
```



##### 4. 涨幅区间与量比联合筛选

保留涨幅大于5%、小于9.5%、量比大于1.5的组合，作为一个明确定义的研究区间。这个区间不叫“未涨停”：不同板块、风险警示和历史制度不同，9.5%不能统一表示距涨停还有多少空间。要验证涨跌停状态，必须另接可靠的逐日价格限制数据。



```python
# 5%–9.5%涨幅区间与放量（不作涨停识别）
in_gain_band = active[
    (active["change_pct"] > 0.05) &
    (active["change_pct"] < 0.095) &
    (active["vol_ratio"] > 1.5)
].sort_values("change_pct", ascending=False)

print(f"\n=== 涨幅区间与放量（5%–9.5%，量比>1.5x）: {len(in_gain_band)} 只 ===")
print(in_gain_band[["symbol", "last_price", "change_pct", "vol_ratio"]]
      .head(15).to_string(index=False))
```



##### 5. 连续下跌后的正收益观察

检查此前5个收益中至少4个为负、复合累计跌幅小于-5%、当前收益大于1%。累计收益使用连乘而不是把日收益直接相加。结果可以指出价格路径发生变化，却不能给出“已经企稳”或适合买入的结论。空候选使用预定义列，避免没有信号时排序报错。



```python
# 找连跌后企稳的票
reversal_candidates = []

for sym, kdf in klines.items():
    if kdf is None or len(kdf) < 10:
        continue

    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    kdf["ret"] = kdf["close"].pct_change()

    # 最近 5 天中有 4 天以上下跌
    recent_5 = kdf["ret"].tail(6).iloc[:-1]  # 倒数第 6 到倒数第 2 天
    down_days = (recent_5 < 0).sum()
    cum_drop = (1 + recent_5).prod() - 1

    # 今天翻红
    today_ret = kdf["ret"].iloc[-1]

    if down_days >= 4 and cum_drop < -0.05 and today_ret > 0.01:
        reversal_candidates.append({
            "symbol": sym,
            "连跌天数": down_days,
            "累计跌幅": f"{cum_drop:.1%}",
            "今日涨幅": f"{today_ret:+.1%}",
        })

rv_df = pd.DataFrame(reversal_candidates, columns=["symbol", "连跌天数", "累计跌幅", "今日涨幅"]).sort_values("连跌天数", ascending=False)
print(f"\n=== 连跌后翻红: {len(rv_df)} 只 ===")
print(rv_df.head(15).to_string(index=False))
```



##### 6. 当前高点与前20个观察比较

需要21条数据才有“当前＋此前20条”。最高价突破并且收盘保持在前高的98%以上，与只要求收盘超过前高是两条不同规则。下面展示前一种；组合脚本采用更明确的收盘突破条件，两类标签在报告中应区分，不能混成同一个统计口径。

突破幅度保留数值再排序，不能把`+9.0%`等格式化字符串拿来作数值排名。日线不复权可以避免量的跨接口问题，但除权等事件仍会影响价格形态，需要额外标记和排除或采用经核实的调整方案。



```python
# 突破 20 日新高
breakout = []

for sym, kdf in klines.items():
    if kdf is None or len(kdf) < 21:
        continue

    kdf = kdf.sort_values("trade_date").reset_index(drop=True)

    prev_high = kdf["high"].iloc[-21:-1].max()  # 之前20个已结束观察的最高价
    today_high = kdf["high"].iloc[-1]
    today_close = kdf["close"].iloc[-1]

    # 今天的最高价突破了之前20个观察的最高，且收盘价在高位（不是冲高回落）
    if today_high > prev_high and today_close > prev_high * 0.98:
        breakout.append({
            "symbol": sym,
            "前高": prev_high,
            "今日最高": today_high,
            "收盘价": today_close,
            "突破幅度": today_close / prev_high - 1,
        })

bo_df = pd.DataFrame(breakout, columns=["symbol", "前高", "今日最高", "收盘价", "突破幅度"]).sort_values("突破幅度", ascending=False)
print(f"\n=== 突破 20 日新高: {len(bo_df)} 只 ===")
print(bo_df.head(15).to_string(index=False))
```



##### 7. 独立的每日扫描脚本

把取数、相同截止日检查、量比与候选输出组合到一个函数。函数会给出多种标签，信号合计允许同股重复出现；它表示标签条数，不是去重后的股票数。请求、数据检查异常应显式停止并保存错误，而不是把失败变成“今日无信号”。



```python
# daily_scan.py
"""每日收盘后量价异动扫描"""

import pandas as pd
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash()

import pandas as pd
import math

def validate_snapshot(frame):
    required = {"symbol", "last_price", "prev_close", "amount", "timestamp"}
    if not required.issubset(frame.columns) or frame.empty:
        raise ValueError("快照为空或缺少必要字段")
    if frame["symbol"].duplicated().any():
        raise ValueError("快照标的重复")
    result = frame.copy()
    for name in ["last_price", "prev_close", "amount"]:
        result[name] = pd.to_numeric(result[name], errors="raise")
    if not result[["last_price", "prev_close", "amount"]].apply(lambda col: col.map(math.isfinite)).all().all():
        raise ValueError("快照包含非有限数")
    dates = pd.to_datetime(result["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    if dates.nunique() != 1:
        raise ValueError("快照观察日期混合")
    result.attrs["as_of_date"] = dates.iloc[0]
    result = result[(result["last_price"] > 0) & (result["prev_close"] > 0)].copy()
    if result.empty:
        raise ValueError("没有通过价格检查的快照")
    return result

def daily_frame(frame):
    if frame is None or frame.empty:
        return None
    result = frame.sort_values("trade_date").reset_index(drop=True).copy()
    if result["trade_date"].duplicated().any():
        raise ValueError("日线日期重复")
    for name in ["open", "high", "low", "close", "volume"]:
        result[name] = pd.to_numeric(result[name], errors="raise")
    if not result[["open", "high", "low", "close", "volume"]].apply(lambda col: col.map(math.isfinite)).all().all():
        raise ValueError("日线存在缺值")
    if (result[["open", "high", "low", "close"]] <= 0).any().any() or (result["volume"] < 0).any():
        raise ValueError("日线价格或量不合要求")
    return result


def daily_scan():
    today = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d")
    print(f"{'='*60}")
    print(f"  A 股量价异动扫描  {today}")
    print(f"{'='*60}\n")

    # 全市场行情
    print("正在拉取全市场行情...")
    all_cn = validate_snapshot(qd.quotes.get(universes="CN_Stock", to_dataframe=True))
    all_cn["change_pct"] = (all_cn["last_price"] - all_cn["prev_close"]) / all_cn["prev_close"]
    active = all_cn[all_cn["amount"] > 5e7].copy()
    print(f"活跃标的: {len(active)} 只\n")

    # 批量拉 K 线
    print("正在拉取历史 K 线（用于对比）...")
    symbols = active["symbol"].tolist()
    klines = qd.klines.batch(
        symbols, period="1d", count=21,
        adjust="none", to_dataframe=True, show_progress=True,
    )
    klines = {sym: daily_frame(frame) for sym, frame in klines.items()}
    latest_dates = {str(frame["trade_date"].iloc[-1]) for frame in klines.values() if frame is not None}
    if latest_dates != {all_cn.attrs["as_of_date"]}:
        raise ValueError("不同标的日线截止日不一致")

    # 计算量比
    avg_volumes = {}
    for sym, kdf in klines.items():
        if kdf is not None and len(kdf) >= 21:
            avg_volumes[sym] = kdf["volume"].iloc[-21:-1].mean()

        daily_today_volume = {sym: kdf["volume"].iloc[-1] for sym, kdf in klines.items()
        if kdf is not None and len(kdf) >= 21}
    active["volume"] = active["symbol"].map(daily_today_volume)
    active["avg_vol_20d"] = active["symbol"].map(avg_volumes)
    active = active.dropna(subset=["avg_vol_20d", "volume"])
    active = active[active["avg_vol_20d"] > 0].copy()
    active["vol_ratio"] = active["volume"] / active["avg_vol_20d"]

    # ---- 异动 1: 放量 ----
    surge = active[active["vol_ratio"] > 2.5].sort_values("vol_ratio", ascending=False)
    print(f"\n📊 放量异动（量比 > 2.5x）: {len(surge)} 只")
    if len(surge) > 0:
        print(surge[["symbol", "change_pct", "vol_ratio"]].head(10).to_string(index=False))

    # ---- 异动 2: 涨幅区间 ----
    hot = active[
        (active["change_pct"] > 0.05) &
        (active["change_pct"] < 0.095) &
        (active["vol_ratio"] > 1.5)
    ].sort_values("change_pct", ascending=False)
    print(f"\n🔥 涨幅区间且放量: {len(hot)} 只")
    if len(hot) > 0:
        print(hot[["symbol", "change_pct", "vol_ratio"]].head(10).to_string(index=False))

    # ---- 异动 3: 突破 20 日新高 ----
    breakout_list = []
    for sym, kdf in klines.items():
        if kdf is None or len(kdf) < 21:
            continue
        kdf = kdf.sort_values("trade_date").reset_index(drop=True)
        prev_high = kdf["high"].iloc[-21:-1].max()
        today_close = kdf["close"].iloc[-1]
        if today_close > prev_high:
            breakout_list.append({"symbol": sym, "突破幅度": today_close / prev_high - 1})

    bo_df = pd.DataFrame(breakout_list, columns=["symbol", "突破幅度"]).sort_values("突破幅度", ascending=False)
    print(f"\n📈 突破 20 日新高: {len(bo_df)} 只")
    if len(bo_df) > 0:
        print(bo_df.head(10).to_string(index=False))

    # ---- 异动 4: 连跌后翻红 ----
    reversal_list = []
    for sym, kdf in klines.items():
        if kdf is None or len(kdf) < 10:
            continue
        kdf = kdf.sort_values("trade_date").reset_index(drop=True)
        kdf["ret"] = kdf["close"].pct_change()
        recent = kdf["ret"].tail(6).iloc[:-1]
        if (recent < 0).sum() >= 4 and (1 + recent).prod() - 1 < -0.05 and kdf["ret"].iloc[-1] > 0.01:
            reversal_list.append({
                "symbol": sym,
                "连跌天数": (recent < 0).sum(),
                "今日涨幅": kdf["ret"].iloc[-1],
            })

    rv_df = pd.DataFrame(reversal_list, columns=["symbol", "连跌天数", "今日涨幅"]).sort_values("今日涨幅", ascending=False)
    print(f"\n🔄 连跌后翻红: {len(rv_df)} 只")
    if len(rv_df) > 0:
        print(rv_df.head(10).to_string(index=False))

    # 找"缩量后放量"的票
    bottom_volume = []

    for sym, kdf in klines.items():
        if kdf is None or len(kdf) < 16:
            continue

        kdf = kdf.sort_values("trade_date").reset_index(drop=True)

        # 最近 5 天之前的 10 天均量（"缩量期"基准）
        base_vol = kdf["volume"].iloc[-16:-6].mean()
        # 最近 5 天均量（"缩量期"）
        quiet_vol = kdf["volume"].iloc[-6:-1].mean()
        # 今天成交量
        today_vol = kdf["volume"].iloc[-1]

        if base_vol == 0 or quiet_vol == 0:
            continue

        # 条件：最近 5 天缩量（< 基准的 0.7 倍），今天放量（> 基准的 2 倍）
        if quiet_vol < base_vol * 0.7 and today_vol > base_vol * 2:
            bottom_volume.append({
                "symbol": sym,
                "缩量期均量": int(quiet_vol),
                "今日成交量": int(today_vol),
                "放量倍数": round(today_vol / quiet_vol, 1),
            })

    bv_df = pd.DataFrame(bottom_volume, columns=["symbol", "缩量期均量", "今日成交量", "放量倍数"]).sort_values("放量倍数", ascending=False)
    print(f"\n=== 缩量后突然放量: {len(bv_df)} 只 ===")
    print(bv_df.head(15).to_string(index=False))

    # 汇总
    total = len(surge) + len(hot) + len(bo_df) + len(rv_df) + len(bv_df)
    print(f"\n{'='*60}")
    print(f"  共发现 {total} 条异动信号（存在重叠）")
    print(f"{'='*60}")


if __name__ == "__main__":
    daily_scan()
```



下面是用户自建调度的cron格式示例，不是脚本自动创建任务；服务器时区、可靠交易日历与数据完成时间需要另行配置。工作日15:05并不保证每天都交易，也不保证所有来源此时已完成更新。



```text
5 15 * * 1-5 cd /path/to/project && python daily_scan.py >> scan.log 2>&1
```



##### 8. 耗时、范围和结果如何验收

| 阶段 | 应记录的量 | 不能预先承诺的事 |
| --- | --- | --- |
| 快照 | 请求耗时、标的数、有效日期与缺失字段 | 固定2秒或全市场绝无遗漏 |
| 活跃过滤 | 输入数、过滤数、成交额单位合同 | 固定留下2000只 |
| 历史查询 | 请求名单、分块与失败、有效21条覆盖 | 30–60秒或5分钟必然跑完 |
| 计算 | 各规则耗时、样本分母、排除原因 | 某阈值必有收益 |
| 输出 | 标签数、去重股票数、来源和时间 | 候选数量固定在20–50只 |

SDK的分块100、默认并发5属于客户端实现。不要把它们当作服务端配额，也不能因为使用并发就忽略限流。先用小范围验证，再在实际授权范围内测量耗时分布；没有新的执行记录，就不写“几秒处理完全部股票”。

结果用于缩小人工研究范围和检验既有假设。行业解释、公司事件、公司行为和执行条件要有独立资料，扫描器不会由成交量推断资金动机，也不把标签直接转成买卖指令。

##### 9. 补充排查

**1. 没有任何候选时是否代表程序失败？**

不一定。先核对取数与有效样本是否成功，零候选可以是合法结果。空表应保留列结构、日期与有效分母，不与请求失败混报。

**2. 为什么量比不用快照成交量除以日线均量？**

两个入口的量单位和观察完成状态没有单独证明一致。这里统一在同一日线序列内比较，并要求足够历史；未知单位不自动换算。

**3. 这套扫描是否承诺5分钟或未来收益？**

不承诺。总耗时取决于授权范围、网络、服务器和错误处理；规则只是观察标签，任何统计结论都需独立数据验证。

##### 10. 小结

快照确定本次观察范围，日线建立一致基线，五类候选规则分别说明窗口与分母。保留完整错误、截止日和去重统计，比追求一个没有条件的“全市场五分钟”口号更有复核价值。

##### 11. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第192行｜免费股票 API 能支撑哪些自用任务？把 A 股接口权限逐项验一遍

标题：股票接口“能用”到什么程度，为什么一张免费清单说明不了？

摘要：从两只股票的个人任务出发，解释资料说明、认证、权限和数据验收之间的差别，用离线证据卡片避免把一次响应扩展成免费全市场承诺。

正文：

**一句话回答：** 能不能完成你的任务，要看一组明确条件下的真实返回；免费标签和SDK里有这个方法，都不能替代一次可复核的验收。

##### 1. 先问清自己到底想完成什么

设想你想每天收盘后查看沪深各一只股票的价格。第一天拿到几条数据，第二天便把脚本改成全市场扫描，再顺手加入分钟回放。如果第三天报权限错误，很难知道是接口突然变化，还是之前根本没有验证过这些需求。

问题出在把“一个样本有结果”扩展成了“整个产品都能这样用”。自用脚本也应列出研究名单、市场、周期、日期范围、复权和调用节奏。写不清这些条件，就无法判断免费范围是否刚好满足需求，更无法复现过去的成功。

下面讨论的是验收方法。具体免费项目、是否允许匿名、次数与权限，以当前官方说明和账号实际授权为准；这里不宣布某个市场或接口免费。示例中的数据是手工编写的，不是新取到的行情。

##### 2. 最容易混淆的三个“支持”

第一种是客户端支持。QuantDash SDK 0.1.0里有`quotes.get(symbols=...)`、`klines.get(...)`，它能帮助组织请求。但默认服务客户端初始化时会从环境读取Key，没有可用Key还会先拒绝运行。所以，代码里没有写`api_key=`，不代表一次无Key请求成功。

第二种是账号获准。一个接口可以存在，账号仍可能得到401或403；前者与认证有关，后者表示当前请求被拒绝。把二者都叫“数据源挂了”，排查方向就错了；换一个股票后成功，也不足以解释原股票为什么没返回。

第三种是任务成立。成功响应还可能漏掉一只股票、只有前一天的日线、缺少价格字段。研究脚本需要的是这一层通过，而不是终端没有报错。一张验收表最好保留三个独立结论，允许它们暂时不同。

| 看到的事实 | 可以写下的结论 | 还不能推出 |
| --- | --- | --- |
| SDK有快照方法 | 客户端有这个入口 | 免费、匿名、所有账号获准 |
| 两只股票返回200 | 本次请求完成网络响应 | 全市场覆盖、无缺数 |
| 日期和字段核验通过 | 这组条件满足当前任务 | 其他周期和市场也通过 |
| 没有执行查询 | 待验证 | 默认支持或默认不支持 |

##### 3. 用证据卡片代替凭印象打勾

先把两个待验收任务写成普通数据：一个是两只股票的显式快照，一个是指定股票的已结束日线，后者明确不复权。这里没有整池，也没有历史全市场截面。未执行项初始就是`not_run`，它不会因为代码能够导入而自动变成成功。

```python
from dataclasses import dataclass, asdict
import json

@dataclass
class Evidence:
    task: str
    scope: dict
    documentation: str = "needs_current_confirmation"
    request_state: str = "not_run"
    data_state: str = "not_checked"
    detail: str = ""

cards = [
    Evidence("两只A股快照", {
        "symbols": ["600519.SH", "000001.SZ"],
        "required": ["symbol", "last_price", "timestamp"],
    }),
    Evidence("一只A股历史日线", {
        "symbol": "600519.SH", "period": "1d",
        "date": "2026-12-01", "adjust": "none",
        "required": ["timestamp", "open", "high", "low", "close"],
    }),
]

def record(card, status=None, has_target=False, shape_ok=False):
    if status is None:
        card.request_state = "not_run"
        card.data_state = "not_checked"
    elif status in (401, 403):
        card.request_state = "authentication_failed" if status == 401 else "denied"
        card.data_state = "not_checked"
    elif status != 200:
        card.request_state = "request_failed"
        card.data_state = "not_checked"
    else:
        card.request_state = "http_ok"
        card.data_state = "accepted" if has_target and shape_ok else "rejected"
    return asdict(card)

print(json.dumps(record(cards[0]), ensure_ascii=False, indent=2))
# 以下状态由合成条件生成，不是接口实测。
print(json.dumps(record(cards[1], 200, False, True), ensure_ascii=False, indent=2))
assert cards[0].request_state == "not_run"
assert cards[1].data_state == "rejected"
```

第一张卡片没有被执行，结论仍为空白。第二张卡片即使模拟200，因为目标日期不存在，仍然被数据验收拒绝。这种写法有点啰嗦，却能防止历史结果被后面的新需求悄悄继承。

##### 4. 为什么“不用Key”也必须单独证明

在自己的电脑上试代码时，环境变量、浏览器Cookie、代理附加头都可能让你误判请求身份。若要核验匿名能力，应使用可审查的独立请求配置，并确认没有Key、Authorization或Cookie；不要把敏感字段打印出来证明“我确实配过”。

另一种情况是：官方服务与本地模拟服务使用不同配置。SDK允许自定义服务地址，并不意味着官方API允许匿名。这种为了测试而设置的本地例外，不能被写进产品的免费能力表。

与其尝试证明所有接口都不需认证，不如让每一项记录都回答两个问题：当时使用了哪种认证方式，当前授权究竟允许了什么范围。没有答案就写“尚未核实”，不是缺点，而是保留下一次调查的入口。

##### 5. 数据通过以后，也别把边界丢掉

对于快照，逐只对照请求名单，确认`symbol`没有缺失或重复，再检查毫秒时间戳。对于历史日线，把上海时区的目标日窗口写清，核对返回日期、OHLC、唯一性和请求复权方式。不要仅用“返回了1行”替代这些判断。

如果以后加入整池、分钟、盘口、港股或美股，需要新增验收卡片。不要把原来两只A股的绿色结果复制过去。刷新频率、客户端重试次数和请求耗时也分别属于不同概念，不能根据一个默认参数向读者承诺免费次数或服务时效。

##### 6. FAQ：常见问题

**Q：1. 我只查两只股票，为什么还需要记录这些条件？**

**A：** 因为同一个函数换日期、换复权、换股票后，成功条件已经变化。个人脚本不必搭复杂系统，但至少保留那组真正验证过的条件和日期。

**Q：2. 认证失败意味着这项任务不能用吗？**

**A：** 它只说明当前认证请求没有通过。应先区分配置缺失、认证方式和访问权限，再讨论任务支持；不把失败直接归因为数据能力不存在。

**Q：3. 数据校验通过了，免费范围是不是也确定了？**

**A：** 没有。账号可能使用了已有授权，测试本身并不证明费用条件。免费或匿名范围必须有单独的当前说明与清晰身份条件，不能从数据形状反推。

##### 7. 小结

可维护的“能用”是一组证据：需求有范围、请求有身份、返回有核验、结论有日期。先把两只股票的小任务证明清楚，再扩展其他需求，比一开始列出一张没有条件的免费全功能清单更可靠。

##### 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
- [固定日线适配器支持范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

### 第2篇 · 15:00

<!-- article:2026-12-17_1500_A_csdn -->
#### CSDN

来源：Sheet2 第196行｜AKShare 日线采集中途切源，怎么给两条数据留可回滚的边界？

标题：日线任务中途切源：先验拼接边界，再提交带来源戳的新版本

摘要：对采集中断后的两段日线分别暂存，用标的、日期与不复权口径检查重叠区间和拼缝，合成验证重复执行、差异拒绝及旧版本保留，避免切源直接覆盖。

正文：

**一句话回答：** 中途切源时先把两段数据分别保留，核对同一标的、周期、复权和日期边界；只有重叠价格通过、目标日期齐全且键唯一，才提交新版本，并保留旧版本用于回滚。

##### 1. 切的是任务后半段，不是把历史一笔抹掉

一次日线任务已经取得前半段数据，后半段请求失败。此时如果重新取一整段并覆盖旧文件，就无法解释哪些日期来自哪个入口，也难以定位指标变化发生在哪个拼缝。更稳妥的做法是保持失败任务的已完成段，把候选补段写到独立暂存区。

本文讨论普通A股已结束的不复权日线OHLC，示例标的为`600519.SH`。AKShare当前函数名需按实际版本确认，旧教程中的`stock_zh_a_hist`与新名称`stock_zh_a_hist_em`不能混作跨版本保证；固定QuantDash日线适配器明确支持的也只是窄范围日线，不包含量额等价或自动备用源。

原生SDK可用`klines.get(symbol, period="1d", adjust="none", start_time=..., end_time=...)`表达查询，但参数形式一致不意味着两份数据一定相同。取数层负责取候选数据，提交层仍需要独立验收。

##### 2. 为候选段写明一份合同

| 检查项 | 规则 | 失败时的处理 |
| --- | --- | --- |
| 标的与周期 | 完整代码、`1d`固定 | 不拼接其他标的或分钟线 |
| 复权 | 两侧显式`none` | 不能把不同复权解释成误差 |
| 日期 | 可靠交易日清单、唯一键 | 不自动补缺日或猜交易日历 |
| 重叠区间 | OHLC逐字段按既定容差比较 | 差异报告保留，禁止覆盖 |
| 来源 | 每条保留来源戳与批次 | 不用一个文件名掩盖混源 |
| 提交 | 候选版本整体通过才替换 | 原版本保持可回滚 |

最好让补段向前覆盖一个小重叠窗口，而不是刚好从中断后的日期开始。重叠窗口能暴露日期错位、复权和字段映射问题；若两段没有任何重叠，缺少一项直接对账证据，应保持待核验，而不是因为拼起来连续就认为通过。

##### 3. 离线实现一个不会偷偷覆盖的拼接器

下面的价格、日期和中断位置都是合成夹具。程序使用事先给定的目标交易日列表，不自行生成周一到周五。它返回新字典，原版本不被修改；例子验证两次执行幂等和重叠差异拒绝。

```python
from copy import deepcopy
from math import isclose, isfinite

FIELDS = ("open", "high", "low", "close")
CONTRACT = ("600519.SH", "1d", "none")

def index_segment(rows, expected_dates):
    indexed = {}
    for row in rows:
        key = (row["symbol"], row["trade_date"], row["period"], row["adjust"])
        if (key[0], key[2], key[3]) != CONTRACT:
            raise ValueError("标的/周期/复权不同")
        if key[1] not in expected_dates or key in indexed:
            raise ValueError("日期不在目标内或重复")
        for field in FIELDS:
            value = row.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("OHLC类型不合要求")
            if not isfinite(value) or value <= 0:
                raise ValueError("OHLC须为正有限数")
        if not row.get("source"):
            raise ValueError("缺少来源戳")
        indexed[key] = deepcopy(row)
    return indexed

def stage_and_commit(old_rows, completed, replacement, expected_dates):
    left = index_segment(completed, expected_dates)
    right = index_segment(replacement, expected_dates)
    overlap = set(left) & set(right)
    if not overlap:
        raise ValueError("没有重叠日期，不能证明拼缝一致")
    for key in overlap:
        if any(not isclose(left[key][f], right[key][f], rel_tol=1e-8, abs_tol=1e-6)
               for f in FIELDS):
            raise ValueError("重叠价格不一致，保留旧版本")
    candidate = {**right, **left}  # 重叠一致时保留已完成段的来源。
    if {key[1] for key in candidate} != set(expected_dates):
        raise ValueError("目标交易日未覆盖完整")
    result = index_segment(old_rows, expected_dates)
    # 同键、同价的重复执行不改变已有记录；差异不静默覆盖。
    for key, row in candidate.items():
        if key in result and any(result[key][f] != row[f] for f in FIELDS):
            raise ValueError("与已提交版本存在变化，需单独修订")
        result.setdefault(key, row)
    return sorted(result.values(), key=lambda row: row["trade_date"])

def bar(day, price, source):
    return {"symbol": CONTRACT[0], "trade_date": day, "period": "1d", "adjust": "none",
            "open": price, "high": price + 1, "low": price - 1,
            "close": price, "source": source}

days = ["2026-12-01", "2026-12-02", "2026-12-03"]
left = [bar(days[0], 100, "existing-channel"), bar(days[1], 101, "existing-channel")]
right = [bar(days[1], 101, "candidate-channel"), bar(days[2], 102, "candidate-channel")]
old = []
version = stage_and_commit(old, left, right, days)
assert old == [] and len(version) == 3
assert stage_and_commit(version, left, right, days) == version
bad = deepcopy(right)
bad[0]["close"] = 999
try:
    stage_and_commit(version, left, bad, days)
except ValueError as error:
    print("拒绝候选:", error)
else:
    raise AssertionError("差异候选不应提交")
assert len(version) == 3
```

来源戳不能因为同价就被丢掉。即使数值一致，两段的获取时刻、客户端版本和请求条件仍然可能不同。真实任务应再保存批次ID、脱敏错误、查询窗口与内容指纹，以便说明哪部分已经完成、哪部分需要重新审查。

##### 4. 从内存示例走到真实落盘

真实落盘可以使用数据库事务或暂存文件加原子替换。先将候选及验收报告完整写入新版本，再更新当前版本指针；保留前一份完整数据，而不是边循环边覆盖目标行。失败时应能只撤销候选提交，不删除原任务的已完成段。

当查询日期变更，或前复权历史发生重算，需要另一个版本策略。本文显式使用不复权，也没有证明两个来源的量、额和所有市场范围等价。不能为了让拼缝通过而放大容差、将缺量补零或把不同交易日改成同一个日期。

##### 5. FAQ：常见问题

**Q：1. 为什么补段要带一个重叠日期？**

**A：** 它提供直接对账点。只看两个日期区间首尾相接，无法发现价字段、标的或复权解释发生变化；没有重叠时需要其他可核验依据。

**Q：2. 多次重跑会不会不断追加相同交易日？**

**A：** 示例用明确复合键，已存在同键同价不重复增加，变化则拒绝自动覆盖。真实存储也应设置唯一约束并保留版本。

**Q：3. 这是不是自动备用源方案？**

**A：** 不是。它处理已决定切源后的提交边界，不自动判断该用哪个源，也不把无权限、参数错误或合法空结果当切换信号。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

##### 6. 小结

先留住两个候选段，再验证拼缝、唯一性与完整日期，最后提交带来源戳的新版本。可回滚的边界应在写入之前建立，不能等指标变了才追查曾覆盖过什么。

##### 7. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
- [已结束不复权日线兼容合同](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

<!-- article:2026-12-17_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第150行｜A 股、美股、港股到底谁影响谁？用 Python 做一次跨市场相关性分析

标题：跨市场相关性怎么对齐：收益、交易日、隔夜可得时刻与完整报告

摘要：保留六标的批量日线、相关矩阵、滞后探索、滚动相关及涨跌条件统计，修正先裁价格再求收益和按行shift冒充隔夜的问题，提供明确会话可得时刻配对。

正文：

**一句话回答：** 先在各市场自己的交易序列上计算收益，再明确日期、时区与数据可得时刻的匹配规则；相关、滞后和条件统计只能描述样本，不能直接证明谁导致谁。

##### 1. 把跨市场直觉变成明确问题

“隔夜美股涨，A股就会涨”缺少可检验条件：哪一个标的、哪个样本期、多大变化、目标市场哪个收益区间？“港股科技与A股科技相关”也要回答关系是否持续、在什么时段失效，以及代表标的是否真的匹配研究对象。

这篇保留相关矩阵、前后移位、60观察滚动相关、涨跌超过1%的条件统计和Markdown报告。没有执行新的行情实验，也不引用一张看似精确的相关矩阵当实际结果。所有结果由读者在明确授权与数据版本下独立计算。

| 常见说法 | 必须补充的研究条件 |
| --- | --- |
| 美股上涨有利于A股 | 来源/目标标的、信息可得时刻、收益区间 |
| 港股可以预判A股 | 是否样本外成立、是否只是共同因素 |
| 跨市场关系越来越强 | 样本区间、滚动窗口和缺失日处理 |
| 一个相关系数足够 | 有效配对数量、波动阶段和稳健性 |

##### 2. 研究名单与统一接口的边界

名单保留沪深300ETF、中证500ETF、创业板ETF、两个美股ETF及一只港股标识。ETF或单股只是研究代理，不等于整个市场，也不能不加说明地将港股单家公司与美股宽基视作同类指数。具体可访问范围需要账户实际授权确认。



```python
SYMBOLS = {
    "hs300": "510300.SH",   # 沪深300 ETF 示例
    "zz500": "510500.SH",   # 中证500 ETF 示例
    "cyb": "159915.SZ",     # 创业板 ETF 示例
    "nasdaq": "QQQ.US",     # 纳斯达克100 ETF 示例
    "sp500": "SPY.US",      # 标普500 ETF 示例
    "tencent": "00700.HK",  # 腾讯控股示例
}
```





```bash
pip install quantdash pandas tabulate
```





```bash
export QUANTDASH_API_KEY="your-api-key"
```



SDK统一了请求入口与基础字段，但没有消除市场交易日、时区、复权和信息可得时刻的差别。下面保留800条、日线、前复权批量查询；请求数量不等于严格三年，必须保存每个标的实际首尾日期与缺失情况。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

SYMBOLS = {
    "hs300": "510300.SH",
    "zz500": "510500.SH",
    "cyb": "159915.SZ",
    "nasdaq": "QQQ.US",
    "sp500": "SPY.US",
    "tencent": "00700.HK",
}

dfs = qd.klines.batch(
    list(SYMBOLS.values()),
    period="1d",
    count=800,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)
```



##### 3. 价格矩阵用于展示，收益矩阵另行构建

先按各市场交易日整理价格，可以直接看到休市造成的空白。它有助于观察数据范围，但不能先把价格裁成日期交集再计算收益，否则某些行对应跨多日累计，另一些仍是单交易日收益，比较窗口已被混合。



```python
def build_close_matrix(dfs: dict[str, pd.DataFrame], name_map: dict[str, str]) -> pd.DataFrame:
    reverse_map = {symbol: name for name, symbol in name_map.items()}
    series = []

    for symbol, df in dfs.items():
        if symbol not in reverse_map or df is None or df.empty:
            raise ValueError("缺少请求标的数据或返回意外标的")
        name = reverse_map[symbol]
        one = df.sort_values("trade_date").copy()
        one["trade_date"] = pd.to_datetime(one["trade_date"])
        if one["trade_date"].duplicated().any():
            raise ValueError("单市场交易日期重复")
        s = one.set_index("trade_date")["close"]
        s.name = name
        series.append(s)

    close = pd.concat(series, axis=1).sort_index()
    return close


close = build_close_matrix(dfs, SYMBOLS)
print(close.tail())
```



正确的第一步是在每个市场自己的完整交易序列上计算相邻交易观察收益，再按研究规则对齐。下面将共同有效日期作为描述性比较样本，并保留未对齐矩阵用于之后按可得时刻匹配。即使这样，不同市场同一日期的收盘也并非同一时刻，不能据此立即作预测。



```python
def build_return_matrix(mapping, names):
    series = []
    for name, symbol in names.items():
        if symbol not in mapping or mapping[symbol] is None:
            raise ValueError("缺少请求标的:" + symbol)
        one = mapping[symbol].copy().sort_values("trade_date")
        if one.empty or one["trade_date"].duplicated().any():
            raise ValueError("空序列或重复交易日")
        one["trade_date"] = pd.to_datetime(one["trade_date"])
        close = pd.to_numeric(one.set_index("trade_date")["close"], errors="raise")
        if close.isna().any() or (close <= 0).any():
            raise ValueError("价格不合要求")
        # 先在每个市场自己的原始交易序列上计算，不先裁成交集价格。
        series.append(close.pct_change(fill_method=None).rename(name))
    return pd.concat(series, axis=1).sort_index()

ret_unaligned = build_return_matrix(dfs, SYMBOLS)
ret = ret_unaligned.dropna()
if ret.empty:
    raise ValueError("没有共同有效收益观察")
```



前填可以用于展示连续净值，但会将某市场休市日变成零收益。若将前填版本作为敏感性分析，应与主统计分开并说明性质，不能在报告里悄悄替代真实收益序列。下面只展示这种差别，不把它作为主相关输入。



```python
close_ffill = close.ffill().dropna()
ret_ffill = close_ffill.pct_change(fill_method=None).dropna()
```



##### 4. 收益率相关矩阵与有效样本

相关系数是样本内线性关系度量，不证明因果、预测可用或未来稳定。常数序列、短样本和缺失配对可能得到空值；报告应保留，而不是把无法计算的值填成0。也要输出参与相关计算的观察数，避免把20个样本与500个样本视作同样可靠。



```python
corr = ret.corr()
print(corr.round(3))
```





```python
pair_counts = ret.notna().astype(int).T.dot(ret.notna().astype(int))
print(pair_counts)
```



例如某个合成演示系数为0.25，只能说明这个示意数值所表达的线性关系大小，不代表本次纳斯达克与创业板的真实相关性。文章不公布未执行的实际矩阵，也不把同市场相关通常较高写成每个样本都成立的事实。

##### 5. 前后移位只是探索，不自动等于隔夜

保留前后5个共同样本行的移位相关函数。这里的`lag=1`表示来源列移动一行，不是一个固定自然日，更不是已经核实的隔夜可得信息。节假日、夏令时和不同交易日历会让这几个概念分开。

负移位还可能将未来信息放到当前观察旁边，只能用于描述性探索，不能直接送入策略。结果表必须写清正负方向和观察单位。



```python
lead_lag = pd.DataFrame({
    "nasdaq_prev_shared_row_vs_hs300": ret["nasdaq"].shift(1).corr(ret["hs300"]),
    "nasdaq_prev_shared_row_vs_cyb": ret["nasdaq"].shift(1).corr(ret["cyb"]),
    "sp500_prev_shared_row_vs_hs300": ret["sp500"].shift(1).corr(ret["hs300"]),
    "sp500_prev_shared_row_vs_zz500": ret["sp500"].shift(1).corr(ret["zz500"]),
}, index=["corr"])

print(lead_lag.T.round(3))
```





```python
def lag_corr(source: pd.Series, target: pd.Series, max_lag=5) -> pd.DataFrame:
    rows = []
    for lag in range(-max_lag, max_lag + 1):
        rows.append({
            "lag": lag,
            "corr": source.shift(lag).corr(target),
        })
    return pd.DataFrame(rows)


lag_table = lag_corr(ret["nasdaq"], ret["cyb"], max_lag=5)
print(lag_table)
```



##### 6. 用明确可得时刻研究隔夜配对

若问题是“目标市场决策时刻以前最新已知的美国收益”，需要来源可得时刻与目标决策时刻。日K的时间标签不能自动当成真实收盘或公布时刻；下例要求独立核实的会话文件，缺资料时不作这个条件统计。

`us-source-availability.csv`需含`trade_date,available_at`，`cn-target-sessions.csv`需含`trade_date,decision_at`，时刻都包含时区。向后匹配且不允许同刻，保证来源严格早于目标决策。配对还保留距可得时间的小时数，便于审查假期陈旧信息；是否排除过旧信息应有事先规则。



```python
from pathlib import Path

def align_available_returns(source_returns, target_returns, source_events, target_sessions):
    # events: trade_date,available_at；sessions: trade_date,decision_at。
    # 时刻来自独立核实的交易日历及数据可得合同，不能用日K标签猜收盘时刻。
    events = source_events.copy()
    sessions = target_sessions.copy()
    for frame in (events, sessions):
        frame["trade_date"] = pd.to_datetime(frame["trade_date"]).dt.strftime("%Y-%m-%d")
        if frame["trade_date"].duplicated().any():
            raise ValueError("会话日期重复")
    events["available_at"] = pd.to_datetime(events["available_at"], utc=True)
    sessions["decision_at"] = pd.to_datetime(sessions["decision_at"], utc=True)
    source = source_returns.dropna().copy()
    source.index = pd.to_datetime(source.index).strftime("%Y-%m-%d")
    target = target_returns.dropna().copy()
    target.index = pd.to_datetime(target.index).strftime("%Y-%m-%d")
    events["source_return"] = events["trade_date"].map(source)
    sessions["target_return"] = sessions["trade_date"].map(target)
    events = events.dropna(subset=["source_return", "available_at"]).sort_values("available_at")
    sessions = sessions.dropna(subset=["target_return", "decision_at"]).sort_values("decision_at")
    joined = pd.merge_asof(sessions, events, left_on="decision_at", right_on="available_at",
                           direction="backward", allow_exact_matches=False,
                           suffixes=("_target", "_source"))
    joined["availability_age_hours"] = (joined["decision_at"] - joined["available_at"]).dt.total_seconds() / 3600
    return joined

source_events = pd.read_csv(Path("us-source-availability.csv"))
target_sessions = pd.read_csv(Path("cn-target-sessions.csv"))
pairs = align_available_returns(ret_unaligned["nasdaq"], ret_unaligned["cyb"],
                                 source_events, target_sessions)
pairs = pairs.dropna(subset=["source_return", "target_return"])
if pairs.empty:
    raise ValueError("没有可得时刻合格的配对")
```



##### 7. 60个共同有效观察的滚动相关

保留60观察滚动窗口，并明确它不是固定60个自然日。样本不足时输出不足提示，不能对空序列调用最后一项。比较平均、最高和最低时，也应保留有效窗口数；极值只是探索，不宜据此挑选表现最好的一个阶段作为结论。



```python
rolling_corr = ret["nasdaq"].rolling(60).corr(ret["cyb"])

print(rolling_corr.dropna().tail())
valid_rolling = rolling_corr.dropna()
print("最近60个共同有效观察相关性:", valid_rolling.iloc[-1] if len(valid_rolling) else "不足60个观察")
print("历史平均相关性:", rolling_corr.mean())
print("历史最高相关性:", rolling_corr.max())
print("历史最低相关性:", rolling_corr.min())
```





```python
rolling_corr.to_csv("nasdaq_cyb_rolling_corr.csv", encoding="utf-8-sig")
```



##### 8. 上涨超过1%的条件统计与同范围基准

条件样本使用第6节的可得时刻配对，而不是再用机械`shift(1)`冒充隔夜。计算样本数、上涨比例、均值和中位数，并与完全相同的已配对范围作基准比较。条件样本很少时，均值容易被少数极端观察改变，不能只展示一个胜率。

这里的目标收益仍为目标市场相邻收盘收益，含决策时刻以前已反映的跳空部分；它只是关联描述。若研究可交易收益，需要另定义决策后入场和退出价格，不能从这份统计直接下单。



```python
condition = pairs["source_return"] > 0.01
sample = pairs.loc[condition, "target_return"]
stats = {"sample_size": len(sample), "win_rate": (sample > 0).mean(),
         "avg_return": sample.mean(), "median_return": sample.median()}
print(stats)
```





```python
base_sample = pairs["target_return"]
baseline = {"sample_size": len(base_sample), "win_rate": (base_sample > 0).mean(),
            "avg_return": base_sample.mean(), "median_return": base_sample.median()}
print("条件样本:", stats)
print("相同配对范围基准:", baseline)
```



##### 9. 下跌条件与非对称性

来源收益低于-1%的配对另外统计，并保留最差观察。涨、跌两组必须使用同样的窗口、缺失和可得规则。是否存在非对称影响，取决于实际结果；不能预先写“美股下跌一定更影响A股”。重复试阈值和多个市场也会带来数据窥探，后续验证需要保留独立区间。



```python
condition_down = pairs["source_return"] < -0.01
sample_down = pairs.loc[condition_down, "target_return"]
down_stats = {"sample_size": len(sample_down), "win_rate": (sample_down > 0).mean(),
              "avg_return": sample_down.mean(), "median_return": sample_down.median(),
              "worst_return": sample_down.min()}
print(down_stats)
```



##### 10. 输出完整Markdown报告

下面保留矩阵、正负条件统计和数据来源，输出的是代码运行后的真实值。无样本的比例显示`N/A`，不凭空生成一张精确报表。报告还应附样本首尾、市场代理、复权、日历和数据版本，避免同名文件代表不同研究合同。



```python
def format_pct(x):
    return f"{x:.2%}" if pd.notna(x) else "N/A"


report_lines = []
report_lines.append("# 跨市场相关性分析报告")
report_lines.append("")
report_lines.append("## 收益率相关性矩阵")
report_lines.append("")
report_lines.append(corr.round(3).to_markdown())
report_lines.append("")
report_lines.append("## 按可得时刻匹配的纳斯达克上一已知观察涨超 1% 后，创业板表现")
report_lines.append("")
report_lines.append(f"- 样本数量：{stats['sample_size']}")
report_lines.append(f"- 上涨概率：{format_pct(stats['win_rate'])}")
report_lines.append(f"- 平均收益：{format_pct(stats['avg_return'])}")
report_lines.append(f"- 中位数收益：{format_pct(stats['median_return'])}")
report_lines.append("")
report_lines.append("## 按可得时刻匹配的纳斯达克上一已知观察跌超 1% 后，创业板表现")
report_lines.append("")
report_lines.append(f"- 样本数量：{down_stats['sample_size']}")
report_lines.append(f"- 上涨概率：{format_pct(down_stats['win_rate'])}")
report_lines.append(f"- 平均收益：{format_pct(down_stats['avg_return'])}")
report_lines.append(f"- 最差收益：{format_pct(down_stats['worst_return'])}")
report_lines.append("")
report_lines.append("数据来源：QuantDash")

with open("cross_market_report.md", "w", encoding="utf-8") as f:
    f.write("\n".join(report_lines))
```



##### 11. 从统计到交易，仍缺哪些条件

| 研究环节 | 当前得到的内容 | 后续仍需证明 |
| --- | --- | --- |
| 相关矩阵 | 共同观察的描述性关系 | 时段与样本外稳定性 |
| 前后移位 | 不同行偏移的探索 | 信息在当时是否可得 |
| 条件统计 | 明确配对范围的分布 | 决策后收益与费用 |
| 实际交易 | 本文没有模拟 | 成交、滑点、约束、风险与公司行为 |

开盘价可能已经反映隔夜信息，不能把收盘到收盘的统计均值都算成开盘后能取得的收益。参数和阈值反复挑选也可能只是对历史拟合，模型要保留真实试验数量与独立验证，不作买卖或收益保证。

##### 12. 补充排查

**1. 为什么不能先对齐价格再算pct_change？**

对齐时可能删除某市场的正常交易日，收益就从单交易日变成跨数日，而另一市场区间不同。先在各自序列算，再明确配对规则，才能解释观察单位。

**2. shift一行为什么不就是前一天美股？**

行由当前样本索引定义，节假日可能删去多个日期。真正隔夜研究需要可靠日历与可得时刻，不能只靠行号或显示日期判断。

**3. 正相关可以解释谁影响谁吗？**

不能单凭相关系数。共同驱动、样本选择与反向影响都可能存在，描述性关系与因果结论需要不同证据。

##### 13. 小结

统一取数入口只是开始。先处理本地交易序列、复权、缺失日与可得时刻，再看相关、滚动与条件分布；结果带上明确边界，跨市场直觉才变成可以复核的研究问题。

##### 14. 参考

- [QuantDash SDK 0.1.0批量日线与时间参数](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第196行｜AKShare 日线采集中途切源，怎么给两条数据留可回滚的边界？

标题：日线取数失败后换个入口，为什么不能直接覆盖整段历史？

摘要：从任务前后两段的拼缝解释数据切源风险，通过独立暂存、重叠对账和不可变候选版本演示如何保留来源、阻止差异覆盖与重复写入。

正文：

**一句话回答：** 因为覆盖会同时抹掉来源和差异证据；中途切源应先形成候选版本，验收重叠日期与查询口径，再决定是否提交，而不是把“取到了”当成“可以替换”。

##### 1. 失败发生在中间，问题也要从中间检查

一周日线已经取数了前半段，后半段失败。换一个入口后重新取到整周，看起来任务恢复了，但数据里究竟哪些日期变了，往往没人记录。如果之后一条均线发生差异，很难知道是市场数据调整、日期错位，还是混入了另一种复权。

这不是要求永远不能换源，而是让换源留下能解释的边界：完成段保留，补取段暂存，两个版本的重叠区间先比较。最后提交的是一份经过验收的候选数据，而不是新的网络响应本身。

下面只讨论已结束的普通A股不复权日线。QuantDash原生SDK有显式周期、复权和起止毫秒参数，固定兼容层也限定了窄范围OHLC；这些事实不能外推为成交量单位相同，更不能把它称作全库一键迁移。

##### 2. 一条来源戳能帮你回答什么

来源戳至少应包含入口、客户端版本、请求批次和观察时间。它不是为了给不同供应方排名，而是让同一天的两个价格能够被定位。研究结果改变时，你应该能找出原先输入、候选输入及当时的验收记录。

| 要回答的问题 | 需要保留的内容 |
| --- | --- |
| 前半段采到了哪里 | 完成日期与已提交版本 |
| 补段从哪天开始 | 显式查询窗口和重叠窗口 |
| 两段是否同口径 | 标的、周期、复权和字段定义 |
| 什么变化阻止了提交 | 按日期、字段列出的价格差异 |
| 怎么撤回 | 前一完整版本与当前版本指针 |

不要把自然日连续当作交易日完整。应使用已有可靠交易日清单，并把期望日期集合交给验收器。否则周末、休市和缺失交易日会混成同一种“空白”，程序可能用错误规则补齐。

##### 3. 用一个小例子说明“候选不碰旧版本”

这是纯本地、合成的日线片段；代码没有调用AKShare或QuantDash。它故意只保存收盘价，用较小的结构展示提交边界。真实OHLC任务应把相同检查扩展到四个价格字段，并核对它们的含义。

```python
from copy import deepcopy
from math import isclose, isfinite

identity = ("600519.SH", "1d", "none")
expected = {"2026-12-01", "2026-12-02", "2026-12-03"}

def keyed(rows):
    out = {}
    for item in rows:
        if (item["symbol"], item["period"], item["adjust"]) != identity:
            raise ValueError("查询口径不一致")
        day = item["date"]
        price = item["close"]
        if day not in expected or day in out:
            raise ValueError("日期超范围或重复")
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError("价格不是数值")
        if not isfinite(price) or price <= 0 or not item.get("source"):
            raise ValueError("价格或来源不合要求")
        out[day] = deepcopy(item)
    return out

def candidate(completed, supplement):
    a, b = keyed(completed), keyed(supplement)
    common = set(a) & set(b)
    if not common:
        raise ValueError("缺少可比较的拼缝")
    differences = [day for day in common
                   if not isclose(a[day]["close"], b[day]["close"], abs_tol=1e-6, rel_tol=1e-8)]
    if differences:
        raise ValueError("重叠差异:" + ",".join(sorted(differences)))
    joined = {**b, **a}
    if set(joined) != expected:
        raise ValueError("目标日期未齐")
    return [joined[day] for day in sorted(joined)]

def record(day, close, source):
    return {"symbol": identity[0], "period": identity[1], "adjust": identity[2],
            "date": day, "close": close, "source": source}

completed = [record("2026-12-01", 100, "channel-a"), record("2026-12-02", 101, "channel-a")]
extra = [record("2026-12-02", 101, "channel-b"), record("2026-12-03", 102, "channel-b")]
old_version = deepcopy(completed)
new_version = candidate(completed, extra)
assert old_version == completed and len(new_version) == 3
assert candidate(completed, extra) == new_version
wrong = deepcopy(extra)
wrong[0]["close"] = 99
try:
    candidate(completed, wrong)
except ValueError as error:
    print("候选未提交:", error)
else:
    raise AssertionError("不应接受变化的拼缝")
assert old_version == completed
```

这个程序没有把新结果写回`old_version`。因此，差异检查失败时，旧数据仍在。它也没有为了让两个来源一致而改变日期、填零或放宽复权条件。相同输入重复执行得到相同候选，避免一次中断后生成多个同日版本却无法辨别。

##### 4. 真正提交时，边界应落在哪里

如果数据保存在数据库里，候选表验收通过后再进入事务，并使用唯一键约束；如果保存在文件里，先完整写入新文件及其校验信息，再更新当前版本指向。都应保留上一版，不能边读远端边改唯一的一份正式数据。

新旧价格真的不一致时，应让修订成为显式决定。价格变化可能有合法解释，拒绝自动覆盖不等于认定某个来源错误。尤其不同复权、不同目标日和字段映射差异，需要先恢复成相同语义才具备比较资格。

对于取数函数本身，也不要由文章替你做无条件自动切换。错误参数、无权限和合法空结果不应默认触发另一个供应方请求；这篇只为已经取得的候选段划定数据提交边界。

##### 5. FAQ：常见问题

**Q：1. 已经取得整段新数据，还需要旧段吗？**

**A：** 需要，至少在候选验收和保留版本期限内。旧段是解释变化和回滚的依据，不应在新响应返回的瞬间就被删除。

**Q：2. 两边收盘价一致，就能把量额一起拼了吗？**

**A：** 不能。OHLC检查不证明成交量、成交额单位或历史覆盖一致；依赖这些字段的任务应另外验证，而不是把未知列补零。

**Q：3. 哪个日期应该作为拼缝？**

**A：** 选择双方真实返回、查询口径一致的一个或多个已结束交易日。没有共同日期时应增加对账依据，不能仅靠字符串上的首尾连续放行。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

##### 6. 小结

把“取得候选”“验收拼缝”和“正式提交”分成三个动作。切源留下来源戳，旧版本不会被候选错误碰到，后续指标变化才有可追溯的解释。

##### 7. 参考

- [日线适配器的明确边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-17_1300_B_csdn -->
#### CSDN

来源：Sheet2 第193行｜行情接口返回 200 但少了一只股票：怎样让自选股列表不悄悄漏票？

标题：行情批量请求返回200后：用逐标的对账找出缺失、重复与错位

摘要：对显式股票名单与快照返回进行集合及逐行核对，保留遗漏、重复、意外标的和字段问题；用合成响应验证HTTP成功不等于研究名单覆盖。

正文：

**一句话回答：** 批量快照返回200以后，要用`symbol`把请求名单与返回记录逐一对账；记录总数、排列顺序和接口没有报错，都不能证明每一只股票已经覆盖。

##### 1. “三条进、三条出”仍然可能漏股票

假设研究名单中有沪、深、京三只股票，响应却包含沪股一条和深股两条。返回长度仍是3，京股已经缺失。如果把响应按位置拼回名单，深股价格还可能被写到京股那一行，随后所有筛选条件都会建立在错配数据上。

因此，对账主键必须是带市场后缀的`symbol`，不能是行号。本文仅演示一个显式研究名单，不使用整池接口，不假定任意账号拥有这些标的的权限；沪深京样本代码也只是标识格式与本地夹具，不构成这三个市场已在本次联网验证的证明。

QuantDash SDK 0.1.0的`quotes.get(symbols=...)`返回字典列表，记录中有`symbol`与毫秒`timestamp`。它也支持DataFrame转换，但转换本身并不完成研究名单覆盖验收。为保留重复和原始结构，下面先处理字典列表，再生成逐标的报告。

##### 2. 覆盖率之前先定义有效记录

| 现象 | 应记录的状态 | 不应采取的动作 |
| --- | --- | --- |
| 请求标的未出现在响应 | `missing` | 不补零价，不猜停牌 |
| 同一标的有多条记录 | `duplicate` | 不静默只留最后一条 |
| 响应多出未请求标的 | `unexpected` | 不扩大研究名单 |
| 价格或时间戳不合要求 | `invalid_fields` | 不因字段存在就放行 |
| HTTP403 | `permission_denied` | 不伪装为空行情表 |
| 原始列表顺序改变 | 正常按主键关联 | 不再用`zip`按位置配对 |

覆盖率的分母是去重后的请求标的数。分子应是“唯一出现且通过字段检查”的标的数，而不是响应长度。用户不应因重复请求同一股票而获得更高的覆盖率，也不应把一次失败请求并入成功响应统计。

##### 3. 一段完整的离线对账程序

以下数据全部为合成夹具，不是交易价格或账户权限实测。示例保留一个缺标的、一个重复标的和一个意外标的，最后再用乱序但完整的响应验证主键关联与顺序无关。

```python
from collections import defaultdict
from math import isfinite

WATCH = ["600519.SH", "000001.SZ", "920002.BJ"]

def valid_number(value):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and isfinite(value))

def reconcile(requested, rows):
    if not requested or len(requested) != len(set(requested)):
        raise ValueError("研究名单必须非空且无重复")
    if not isinstance(rows, list):
        raise ValueError("快照响应应为字典列表")
    indexed = defaultdict(list)
    malformed = []
    for number, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get("symbol"), str):
            malformed.append(number)
            continue
        indexed[row["symbol"]].append(row)
    report, accepted = [], {}
    for symbol in requested:
        matches = indexed.get(symbol, [])
        if not matches:
            report.append({"symbol": symbol, "state": "missing"})
            continue
        if len(matches) != 1:
            report.append({"symbol": symbol, "state": "duplicate", "rows": len(matches)})
            continue
        row = matches[0]
        ts = row.get("timestamp")
        fields_ok = (valid_number(row.get("last_price"))
                     and row["last_price"] > 0
                     and isinstance(ts, int) and not isinstance(ts, bool) and ts > 0)
        if not fields_ok:
            report.append({"symbol": symbol, "state": "invalid_fields"})
            continue
        accepted[symbol] = row
        report.append({"symbol": symbol, "state": "accepted"})
    unexpected = sorted(set(indexed) - set(requested))
    return {
        "report": report, "accepted": accepted, "unexpected": unexpected,
        "malformed_row_numbers": malformed,
        "coverage": len(accepted) / len(requested),
        "complete": len(accepted) == len(requested) and not unexpected and not malformed,
    }

synthetic = [
    {"symbol": WATCH[0], "last_price": 100.0, "timestamp": 1796112000000},
    {"symbol": WATCH[1], "last_price": 10.0, "timestamp": 1796112000000},
    {"symbol": WATCH[1], "last_price": 10.1, "timestamp": 1796112000001},
    {"symbol": "AAPL.US", "last_price": 200.0, "timestamp": 1796112000000},
]
result = reconcile(WATCH, synthetic)
assert result["coverage"] == 1 / 3
assert [x["state"] for x in result["report"]] == ["accepted", "duplicate", "missing"]
assert result["unexpected"] == ["AAPL.US"]
print(result["report"])

complete = [
    {"symbol": symbol, "last_price": 20.0, "timestamp": 1796112000000}
    for symbol in reversed(WATCH)
]
assert reconcile(WATCH, complete)["complete"]
```

这段程序把重复标的整个隔离，而不是猜测哪一条更可信。若业务确实允许同一响应中出现不同会话或时点的记录，应先形成明确的选择规则并增加身份字段，而不是在这段快照验收里临时按最大时间戳去重。

`accepted`仅表示本段代码的结构与基本字段通过，不表示实时报价新鲜、单位一致或可交易。数据时效与交易状态需要下一层独立条件，避免一个单词吞掉所有验证范围。

##### 4. 接到真实入口时保留错误边界

在用户已有权限的运行环境中，可以将`qd.quotes.get(symbols=WATCH)`返回值交给`reconcile`。SDK 0.1.0的显式名单不超过20个时使用GET，更多标的使用POST，这是客户端行为，不是账号额度说明；也不要根据POST路径推导服务端一定接受任意大名单。

真实调用层应保留HTTP状态和脱敏错误类别。401、403、429分别记录，网络异常也应与合法空列表分开。不要写一个宽泛的`except: return []`：它会让“请求根本失败”变成“名单里没有股票”。

如果某次成功响应仍缺股票，只报告缺失事实及请求条件。停牌、退市、权限过滤或上游异常都可能需要额外证据，不能仅凭缺一行就替用户选一个原因。名单也不应自动缩小，否则下一次覆盖率的分母悄悄变化，看起来总能达到100%。

##### 5. 存什么，下一次才能复查

建议保存请求名单版本、请求时间、返回标的集合、重复清单、缺失清单、意外标的和校验规则版本。价格原始记录与验收结果分别保留；有问题的响应不覆盖上一份已通过的研究输入，但展示时必须注明旧数据的观察时间。

小名单可以要求全部通过再计算指标；较大的研究池若允许部分运行，应把实际覆盖数和未覆盖标的显式带到最终结果。不能一边跳过缺失，一边把输出标题写成“全市场排名”。

##### 6. FAQ：常见问题

**Q：1. 响应顺序与名单不同，是接口错误吗？**

**A：** 顺序变化本身不构成遗漏证据。按完整`symbol`关联后检查唯一性与字段，不能让列表位置承担身份含义。

**Q：2. 为什么不把缺记录的股票价格填0？**

**A：** 零价会制造不存在的跌幅、估值或排序结果。缺记录应保留为未验收状态，后续筛选明确排除，并输出失败清单。

**Q：3. 有100%覆盖率就能证明全市场无遗漏吗？**

**A：** 只能证明这份显式名单在当前验收规则下被覆盖。研究名单本身的完整性、上市范围以及整池权限不在这个结论内。

该报告只验收明确研究名单中的身份与字段，不代表全市场完整覆盖或报价时效已经通过核验。

##### 7. 小结

让请求名单成为稳定分母，以完整标的身份逐行对账，再分别处理重复、缺失、异常结构与HTTP错误。这样得到的覆盖率才可以解释，也不会因为“200成功”而掩盖漏票。

##### 8. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第147行｜量化数据的 batch 接口有多好用？从 1 只到 500 只，批量拉数据的正确姿势

标题：从单股到批量研究：K线、分时、盘口与失败对账的完整用法

摘要：保留六类批量实战与200股研究入口，核对各资源真实返回类型、分块与失败行为；修正字符串排序、空表和省略名单，不把进度完成当作数据完整。

正文：

**一句话回答：** batch减少重复请求组织代码，但使用者仍要核对请求与返回名单、字段和失败范围；分块、并发与重试是可配置的客户端机制，不是几秒完成或全部成功的保证。

##### 1. 串行循环的问题不只是等待

逐只请求500个标的，并在每次之后固定等待0.5秒，仅等待就需要250秒，还没有计算网络时间。但把循环变成并发不代表错误处理可以消失。尤其不能写`except: pass`，否则失败股票会从结果里无声消失，接下来的统计分母也会改变。

下面将串行例子写成接收取数函数的完整教学函数，明确返回失败类别。真实请求参数与权限由调用者配置；失败原因不明时，不把所有错误都当成可以重试。



```python
import time

def serial_fetch(symbols, get_one):
    results, failures = {}, []
    for symbol in symbols:
        try:
            results[symbol] = get_one(symbol)
        except Exception as error:
            failures.append({"symbol": symbol, "error_type": type(error).__name__})
        time.sleep(0.5)
    return results, failures
```



##### 2. 基本日线批量调用与覆盖检查

安装`quantdash`、`pandas`，在已有授权环境配置`QUANTDASH_API_KEY`。SDK 0.1.0的`klines.batch(..., to_dataframe=True)`实际返回“标的→DataFrame”字典，虽然某些类型注解容易让人误以为是单张表，处理时应以真实返回合同为准。

本例保留5个显式样本、日线250条与前复权参数；250是请求数量，不等于正好一年，也不保证每只股票返回250个交易日。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH"]

# 一行搞定
dfs = qd.klines.batch(
    symbols,
    period="1d",
    count=250,
    adjust="forward",
    to_dataframe=True,
)

def require_coverage(requested, mapping):
    missing = sorted(set(requested) - set(mapping))
    extras = sorted(set(mapping) - set(requested))
    if missing or extras:
        raise ValueError(f"批量覆盖未通过: missing={missing}, unexpected={extras}")
    return mapping

require_coverage(symbols, dfs)
# 返回字典：{symbol: DataFrame}
for sym, df in dfs.items():
    print(f"{sym}: {len(df)} 条数据")
```



##### 3. 分块、线程、重试分别在做什么

| 参数或阶段 | SDK 0.1.0实现 | 实际使用边界 |
| --- | --- | --- |
| K线分块 | 默认100个标的一块 | 服务可能限制更低，应显式调整 |
| 并发 | 默认最大5线程 | 并发不会扩大账户授权与配额 |
| 进度 | 可选tqdm，按块推进 | 不等于每股数据验收都通过 |
| HTTP重试 | 客户端默认最多3次重试 | 依实际异常类别，非所有错误重试 |
| K线多块失败 | 合并成功块，内部保留错误集合 | 公开返回值没有完整错误报告，仍须名单对账 |
| 单块失败 | 请求异常可直接抛出 | 不可一概声称所有batch都部分成功 |

源码中的K线`_run_batch`与通用批量工具并非同一错误策略。不要把K线多块行为推广到盘口和标的信息，也不要因进度显示100%便认定500只都在结果里。500只分5块不等于耗时必然等于1块，网络、排队、重试和序列化都会影响总耗时。



```python
dfs = qd.klines.batch(
    symbols,
    period="1d",
    count=500,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,  # 显示 tqdm 进度条
)
```



##### 4. 实战一：20只日线的收益与波动对比

保留20只研究标的、250条请求、区间收益、日收益波动年化和成交额均值四项信息。先检查数据非空和日期唯一；收益保留数字再排序，不对格式化的`+9.0%`字符串作大小比较。年化波动的252是假设的年交易日数量，样本短或日期缺失时不能把输出当稳定估计。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

symbols = [
    "600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH",
    "000858.SZ", "600036.SH", "000333.SZ", "601012.SH", "600276.SH",
    "600900.SH", "601398.SH", "600030.SH", "000651.SZ", "002415.SZ",
    "600887.SH", "601166.SH", "000568.SZ", "600809.SH", "002304.SZ",
]

dfs = qd.klines.batch(
    symbols, period="1d", count=250,
    adjust="forward", to_dataframe=True, show_progress=True,
)

results = []
for sym, df in dfs.items():
    if df is None or len(df) < 2:
        continue
    df = df.sort_values("trade_date").reset_index(drop=True)
    ret = df["close"].iloc[-1] / df["close"].iloc[0] - 1
    vol = df["close"].pct_change().std() * (252 ** 0.5)
    avg_amount = df["amount"].mean()

    results.append({
        "代码": sym,
        "区间收益": ret,
        "年化波动": f"{vol:.1%}",
        "日均成交额(亿)": f"{avg_amount / 1e8:.1f}",
    })

result_df = pd.DataFrame(results, columns=["代码", "区间收益", "年化波动", "日均成交额(亿)"]).sort_values("区间收益", ascending=False)
print(result_df.to_string(index=False))
```



这里的股票名单是示例研究范围，不是历史指数成分或完整市场。成交额只在本来源且单位已确认的情况下换算成亿元；跨来源或跨市场不能看到同名`amount`就默认单位相同。数据请求成功后还要记录每股日期范围、行数、重复日期和缺失值。

##### 5. 实战二：日内分时的上午占比

日内入口与历史分钟入口不能混淆。`intraday_batch`针对当日日内数据，例子保留三个标的，并明确以09:30至11:30为上午窗口。先按市场当地时间解释`trade_time`，不能把整个带日期的字符串与裸时间比较；跨市场时段也不能照搬A股午休规则。



```python
import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ"]

# 批量拉日内 1 分钟线
dfs = qd.klines.intraday_batch(symbols, to_dataframe=True)

for sym, df in dfs.items():
    if df is None or df.empty:
        print(sym, "无有效日内数据"); continue
    times = pd.to_datetime(df["trade_time"]).dt.strftime("%H:%M:%S")
    morning_vol = df.loc[(times >= "09:30:00") & (times <= "11:30:00"), "volume"].sum()
    total_vol = df["volume"].sum()
    pct = morning_vol / total_vol if total_vol > 0 else 0
    print(f"{sym}: 上午成交占比 {pct:.1%}  总 {len(df)} 根分钟线")
```



上午成交量占比只在同一日内序列和可比单位下计算。盘中执行时，全天量还未完成，比例应标注“截至观察时刻”，不能与完整收盘日直接比较。总量为0时要保留这一状态，不把输出0%解释成从未交易。

##### 6. 实战三：盘口价差与四五档缺失

盘口返回字典，使用键访问价格数组。先检查是否有买一和卖一，中价大于0才定义相对价差。价差bps为`(ask1-bid1)/mid*10000`，它不是实际冲击成本，更不能用当下盘口替代历史回测的历史盘口。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ"]

# 批量查盘口
depths = qd.depth.batch(symbols)

print(f"{'标的':<12} {'买一':>10} {'卖一':>10} {'价差(bps)':>10}")
print("-" * 45)
for sym, d in depths.items():
    if not d.get("bid_prices") or not d.get("ask_prices"):
        print(sym, "盘口缺档"); continue
    bid1 = d["bid_prices"][0]
    ask1 = d["ask_prices"][0]
    mid = (bid1 + ask1) / 2
    spread_bps = (ask1 - bid1) / mid * 10000 if mid > 0 else 0
    print(f"{sym:<12} {bid1:>10.2f} {ask1:>10.2f} {spread_bps:>10.1f}")
```



##### 7. 实战四：标的信息和跨市场范围

标的信息批量返回列表，与K线字典不同；扩展字段可以不存在或为空。示例保留A股、美股与港股标识，仅演示参数与数据组织，不证明当前账户对每个市场和标的均有权限。

标的信息中的上市时间等字段如果需要作为历史筛选条件，应验证当时可得版本，不能把当前元数据无条件回填历史。



```python
from quantdash import QuantDash

qd = QuantDash()

# 查一批标的的基本信息
symbols = ["600519.SH", "000001.SZ", "AAPL.US", "00700.HK"]
insts = qd.instruments.batch(symbols)

for inst in insts:
    ext = inst.get("ext") or {}
    print(f"{inst['symbol']:>12s}  {inst['name']:<8s}  "
          f"地区={inst['region']}  类型={inst['type']}  "
          f"上市={ext.get('listing_date', 'N/A')}")
```



##### 8. 实战五：复权因子不是事件计数

`ex_factors(..., to_dataframe=True)`返回包含标的、时间和因子的长表。下面统计的是返回的因子记录数，不能直接把每一条称作一次除权除息事件；接口粒度、重复值和有效日期还需要额外解释。因子重建价格也必须按官方定义核实方向与基准。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "000858.SZ", "002594.SZ"]

df = qd.klines.ex_factors(symbols, to_dataframe=True)

# 每只票有多少条因子记录
for sym in symbols:
    sub = df[df["symbol"] == sym]
    print(f"{sym}: {len(sub)} 条因子记录")
```



##### 9. 实战六：200只研究股票的批量教学回测

200股研究通过明确名单文件输入，要求恰好200个不同标识。下面保留500条历史、MA20/MA60、信号后一观察持仓、累计收益与最大回撤。它是日收益乘持仓的教学基准，没有模拟具体订单、涨跌停、T+1、费用和滑点，不能称作可成交或真实实盘收益。

真实研究要对返回字典做覆盖核对，不足100条的数据会被跳过，跳过清单也应与结果一起保存。最终输出比较的是这份名单实际可得的样本，不是无遗漏的200只，更不是一项新的策略实测。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

# 假设你有一个 200 只票的股票池
from pathlib import Path
stock_pool = [x.strip() for x in Path("research-symbols.txt").read_text().splitlines() if x.strip()]
if len(stock_pool) != 200 or len(set(stock_pool)) != 200:
    raise ValueError("须提供200个不同研究标的，不把10个示例冒充200个")

# 一次性拉取所有数据
print("正在拉取数据...")
dfs = qd.klines.batch(
    stock_pool,
    period="1d",
    count=500,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)
print(f"拉取完成: {len(dfs)} 只票")

# 对每只票跑双均线策略
def backtest_ma(df: pd.DataFrame) -> dict:
    df = df.sort_values("trade_date").reset_index(drop=True)
    df["ma20"] = df["close"].rolling(20).mean()
    df["ma60"] = df["close"].rolling(60).mean()
    df["signal"] = (df["ma20"] > df["ma60"]).astype(int)
    df["position"] = df["signal"].shift(1).fillna(0)
    df["ret"] = df["close"].pct_change(fill_method=None).fillna(0)
    df["strat_ret"] = df["position"] * df["ret"]

    equity = (1 + df["strat_ret"]).cumprod()
    return {
        "total_return": equity.iloc[-1] - 1,
        "max_drawdown": (equity / equity.cummax() - 1).min(),
    }

results = []
for sym, df in dfs.items():
    if df is None or len(df) < 100:
        continue
    r = backtest_ma(df)
    r["symbol"] = sym
    results.append(r)

rdf = pd.DataFrame(results, columns=["total_return", "max_drawdown", "symbol"]).sort_values("total_return", ascending=False)

print(f"\n=== {len(rdf)} 只票回测完成 ===")
print(f"盈利的: {(rdf['total_return'] > 0).sum()} 只")
print(f"亏损的: {(rdf['total_return'] <= 0).sum()} 只")
print(f"平均收益: {rdf['total_return'].mean():+.2%}")
print(f"\n表现最好的 5 只:")
print(rdf.head()[["symbol", "total_return", "max_drawdown"]].to_string(index=False))
print(f"\n表现最差的 5 只:")
print(rdf.tail()[["symbol", "total_return", "max_drawdown"]].to_string(index=False))
```



##### 10. 手写循环与batch如何合理比较

调用方式简化的收益是真实的：不必在每项业务逻辑里重复写分块与线程组织。但业务层的完整性检查、敏感错误脱敏、失败名单和重跑策略依然由你负责。下面保留一个显式串行函数入口与同参数batch对照，不能从代码行数推断可靠性。



```python
def retry_selected(symbols, get_one):
    results, failures = serial_fetch(symbols, get_one)
    # 只展示显式选择后的第二次尝试；实际权限/参数错误不自动重试。
    return results, failures
```





```python
dfs = qd.klines.batch(
    symbols, period="1d", count=500,
    adjust="forward", to_dataframe=True, show_progress=True,
)
```



| 比较维度 | 手写循环 | SDK batch |
| --- | --- | --- |
| 请求组织 | 自行循环、限速和分组 | 已有分块与线程参数 |
| 完整性 | 自己核名单与字段 | 同样需要核名单与字段 |
| 失败归因 | 可以逐请求保存，但需设计 | 不同资源的公开错误合同不同 |
| 速度 | 必须同网络同账号同范围实测 | 同样必须实测，不写固定秒数 |
| 可复现 | 保存输入与版本 | 保存输入、SDK版本及参数 |

与其他数据工具比较时，也应在相同账号、网络、时段、市场和名单下测量，不能把别人的配额规则概括成“不支持并发”，更不能凭手写sleep的总时长断定其他产品必然更慢。

##### 11. 补充排查

**1. 哪些入口支持批量，返回类型都一样吗？**

K线、当日日内、盘口、标的信息和复权因子都有对应入口，快照本身支持多标的。返回可能是标的字典、列表或长表，应分别核实，不能套同一个迭代方式。

**2. 进度条已经完成，为什么仍然有股票缺失？**

进度表示块已处理，不表示每股通过验收。特别是K线多块实现可能只合并成功数据，应将请求集合与返回集合对账，不能把缺失默认为没有交易。

**3. 并发调大就能突破调用限制吗？**

不能。客户端并发与服务权限、限流独立。先按照真实规则缩小范围或等待，不将重试和并发当作绕过限制的工具。

##### 12. 小结

从1只扩展到500只，真正需要扩展的是范围、失败和数据验收的记录能力。batch可以承担重复的请求组织，但不会替你证明完整覆盖、稳定耗时或策略收益。

##### 13. 参考

- [QuantDash SDK 0.1.0发布页](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第193行｜行情接口返回 200 但少了一只股票：怎样让自选股列表不悄悄漏票？

标题：三只股票返回三条行情，为什么仍然可能漏掉其中一只？

摘要：以重复和乱序响应解释列表长度为什么不能证明名单覆盖，建立按股票身份逐项核对的报告，并分开记录权限错误、缺记录与字段不合格。

正文：

**一句话回答：** 因为三条记录可能属于两只股票；确认名单覆盖，要逐只按完整股票代码对账，而不是比较列表长度。

##### 1. 从一个很容易忽略的错配说起

你的列表有沪、深、京三只股票，程序请求后也收到三条记录，于是认为全部成功。实际上，其中一只出现了两次，另一只没有返回。如果再把两个列表按位置拼起来，一条正确的价格就会被配到错误的股票上。

这种错误往往不会报异常，甚至比网络失败更难被察觉。网络失败让人停下来排查，错配却可能直接进入排行榜。真正需要证明的是“这份名单中的每个成员，都对应一条符合条件的记录”，而不是“接口给了我一些数据”。

QuantDash SDK 0.1.0的显式名单快照接口提供`symbol`字段，足够作为这一层的关联身份。这里使用三个合成标的标签示范结构检查，并不宣称三个市场在本次已实际取数，也不把这份名单叫作全市场。

##### 2. 一个结论应当附带两个清单

第一份是没有通过验收的请求成员，包括未返回、重复返回和字段不合格。第二份是意外出现的标的，它们并不因为有价格就应该被加入你的研究池。名单的定义权不能由一次响应悄悄接管。

| 项目 | 应如何处理 | 对最终结论的影响 |
| --- | --- | --- |
| 返回顺序变化 | 按`symbol`重新关联 | 不必判失败 |
| 同股出现两次 | 保留两份原始记录并隔离 | 该股暂不算通过 |
| 请求成员缺失 | 列入缺失名单 | 覆盖分母保持原名单 |
| 多出其他股票 | 单独报告意外成员 | 不能扩大候选池 |
| 时间或价格字段不合要求 | 报字段错误 | 不得补0后继续算 |

对于只看几只自选股的任务，最容易解释的规则是“全部通过才更新观察表”。如果你愿意接受部分覆盖，也要把缺失清单带到最终展示，避免剩下两只股票的排序被读成原来三只的完整结果。

##### 3. 把验收写成可解释的数据

下面是可以独立阅读的离线例子。记录中的价格与时间戳全部为手写数据，用来演示身份错位，不代表真实行情。程序不调用网络，也不会把缺失股票改成0价。

```python
from collections import Counter
from math import isfinite

names = ["600519.SH", "000001.SZ", "920002.BJ"]
response = [
    {"symbol": names[1], "last_price": 10.0, "timestamp": 1796112000000},
    {"symbol": names[0], "last_price": 100.0, "timestamp": 1796112000000},
    {"symbol": names[1], "last_price": 10.2, "timestamp": 1796112000001},
]

def evaluate(wanted, records):
    if not wanted or len(set(wanted)) != len(wanted):
        raise ValueError("研究名单为空或重复")
    if any(not isinstance(r, dict) or not isinstance(r.get("symbol"), str)
           for r in records):
        raise ValueError("响应中有无法识别的记录")
    counts = Counter(r["symbol"] for r in records)
    accepted, problems = {}, []
    for symbol in wanted:
        number = counts[symbol]
        if number != 1:
            problems.append((symbol, "missing" if number == 0 else "duplicate"))
            continue
        row = next(r for r in records if r["symbol"] == symbol)
        value, ts = row.get("last_price"), row.get("timestamp")
        valid = (isinstance(value, (int, float)) and not isinstance(value, bool)
                 and isfinite(value) and value > 0
                 and isinstance(ts, int) and not isinstance(ts, bool) and ts > 0)
        if not valid:
            problems.append((symbol, "invalid_fields"))
        else:
            accepted[symbol] = row
    extras = sorted(set(counts) - set(wanted))
    return {"accepted": accepted, "problems": problems, "extras": extras,
            "coverage": len(accepted) / len(wanted)}

out = evaluate(names, response)
assert len(response) == len(names) == 3
assert out["coverage"] == 1 / 3
assert out["problems"] == [(names[1], "duplicate"), (names[2], "missing")]
print("通过的标的:", sorted(out["accepted"]))
print("尚未通过:", out["problems"])
```

一个重要细节是，重复记录没有被“最后一条覆盖前一条”。如果你不知道它们为什么重复，按时间戳挑一条也未必正确。先保留异常，才有机会判断是取数重试、会话混用，还是供应方返回了不同状态。

##### 4. 少了一只，并不自动等于它停牌

缺记录是观察，停牌是原因判断。原因还可能涉及请求格式、标的权限、标识映射或上游数据问题。缺少额外证据时，报告“未返回”比给出一个听起来合理的原因更准确。

HTTP错误也应在进入数据验收前单独记录。403不是一张合法的空快照表，401也不等于当天没有交易。若把各种异常统一转成空列表，读者最后看到的都是“没有结果”，排查请求身份与排查数据内容就混在一起。

接入实际SDK时，可以在已有授权的环境中，把`qd.quotes.get(symbols=names)`的返回交给同一套验收函数。调用是否成功、账号是否覆盖研究名单，仍以真实运行结果为准。接口里支持名单参数，不是免费范围或全部标的可访问的证明。

##### 5. 记录覆盖率，也要保留失败的分母

假设请求了30只股票，只有28只通过。不要先把缺失的两只从名单删掉，再宣布28/28。应保存原始名单版本、当次返回集合、验收规则和28/30，同时把两只的具体状态展示出来。

若任务继续使用上一份已通过数据，应清楚标注旧观察时间，不把缓存结果混作本次响应。若直接停止更新，也保留失败清单，避免下一次任务把相同问题重新解释成“今天刚发生”。这份记录比一行总数更有维护价值。

##### 6. FAQ：常见问题

**Q：1. 只查两只股票，也要这么麻烦吗？**

**A：** 小名单更适合要求逐只通过。代码可以很短，但标的身份、唯一性与缺失状态最好不要省，否则一次错误关联就会影响一半结果。

**Q：2. 能不能自动重试没返回的股票？**

**A：** 先保留原始失败事实，再根据实际错误类别和服务规则决定。不能把无权限、参数错误或合法空结果都当成瞬时网络故障，反复请求也不替代解释。

**Q：3. 覆盖100%之后还有什么需要核查？**

**A：** 这里仍没有证明报价新鲜、单位口径正确或研究名单具备市场代表性。每一层检查应写清自己的边界，避免把一个通过标记当作所有条件成立。

##### 7. 小结

用股票身份关联，保留固定请求分母，把遗漏和重复显式交给读者。这样即使接口返回200，观察表也不会在没有提示的情况下漏掉成员。

##### 8. 参考

- [QuantDash SDK 0.1.0接口实现](https://pypi.org/project/quantdash/0.1.0/)

---

### 第2篇 · 15:00

<!-- article:2026-12-17_1500_B_csdn -->
#### CSDN

来源：Sheet2 第197行｜换掉 Tushare 日线后，怎么保住原来的财务因子和行业筛选？

标题：只替换日线数据层：把财务因子、行业和行情按生效时间分开连接

摘要：以两标的合成财务和行业表演示局部行情迁移，保留既有渠道与时点信息，按可得时间连接日线，不把OHLC替代扩展为财务、行业或全量兼容。

正文：

**一句话回答：** 只替换普通日线的取数入口，保留原财务与行业渠道，并按标的、交易日和当时可得时间连接；不能因为行情函数换了，就把其他数据依赖一并删掉。

##### 1. 先拆出三个独立的数据合同

一个选股程序可能同时需要收盘价、财务因子和行业归属。它们在代码中被写在同一个函数里，不代表来自同一个接口，也不代表可以用一份行情表替代。迁移前先列出每个筛选条件依赖的字段、来源及可得时间，才能确定真正需要改动的部分。

本文把普通日OHLC改由QuantDash原生`klines`入口取得，财务与行业继续使用已有渠道导出的表。示例不调用财务服务，也不宣称QuantDash提供与Tushare财务、行业相同的API；更没有绕过原渠道的认证、积分或使用条件。

| 数据分支 | 需要保留的信息 | 替换日线后是否应改变 |
| --- | --- | --- |
| 日线OHLC | 标的、交易日、周期、复权、来源 | 允许改取数层，仍需验收 |
| 财务因子 | 报告期、公告可得时间、因子值 | 不因行情迁移自动更改 |
| 行业归属 | 生效时间、来源、缺失状态 | 保留既有历史归属逻辑 |
| 筛选计算 | 字段依赖、空值与截止时刻 | 只改输入适配，不猜测新值 |

##### 2. 日期相同不等于当时已经知道

财报的报告期通常早于公布时间。若按报告期直接连接到日线，可能把尚未公布的值提前放入历史筛选；行业归属也可能变化，今天的行业名称不能不加说明地回填过去。

因此，连接条件至少要包含“截至观察时刻已经可得”。这里使用合成表中的`available_at`和`effective_at`展示原则。真实任务应核对原渠道字段语义及时间精度；如果只有日期而没有时刻，需要制定保守的可得规则，不能默认当天开盘前已经知道。

##### 3. 一个完整的离线连接例子

下面只有两只股票、一个历史观察日和手写输入。财务表中特意放入一条观察时刻之后才可得的记录；行业表也没有替第二只股票编造行业。合成数据仅用于检查连接逻辑。

```python
import pandas as pd

cutoff = pd.Timestamp("2026-12-01T15:05:00+08:00")
quotes = pd.DataFrame([
    {"symbol": "600519.SH", "trade_date": "2026-12-01", "close": 100.0,
     "price_source": "candidate-daily", "adjust": "none"},
    {"symbol": "000001.SZ", "trade_date": "2026-12-01", "close": 10.0,
     "price_source": "candidate-daily", "adjust": "none"},
])
factors = pd.DataFrame([
    {"symbol": "600519.SH", "available_at": "2026-11-01T09:00:00+08:00", "factor": 0.12},
    {"symbol": "600519.SH", "available_at": "2026-12-02T09:00:00+08:00", "factor": 0.30},
    {"symbol": "000001.SZ", "available_at": "2026-11-15T09:00:00+08:00", "factor": 0.08},
])
industries = pd.DataFrame([
    {"symbol": "600519.SH", "effective_at": "2026-01-01T00:00:00+08:00", "industry": "合成行业甲"},
])

def latest_known(frame, time_column, value_columns, at):
    rows = frame.copy()
    rows[time_column] = pd.to_datetime(rows[time_column], utc=True)
    eligible = rows[rows[time_column] <= at.tz_convert("UTC")].copy()
    if eligible.duplicated(["symbol", time_column]).any():
        raise ValueError("同股同生效时刻多条，不能静默选择")
    return (eligible.sort_values(time_column).drop_duplicates("symbol", keep="last")
            [["symbol", time_column] + value_columns])

def attach(daily):
    if daily.duplicated(["symbol", "trade_date"]).any():
        raise ValueError("行情主键重复")
    known_factors = latest_known(factors, "available_at", ["factor"], cutoff)
    known_industry = latest_known(industries, "effective_at", ["industry"], cutoff)
    joined = daily.merge(known_factors, on="symbol", how="left", validate="one_to_one")
    joined = joined.merge(known_industry, on="symbol", how="left", validate="one_to_one")
    joined["industry_state"] = joined["industry"].notna().map({True: "known", False: "missing"})
    return joined

out = attach(quotes)
assert out.loc[out["symbol"] == "600519.SH", "factor"].iloc[0] == 0.12
assert out.loc[out["symbol"] == "000001.SZ", "industry_state"].iloc[0] == "missing"
changed = quotes.copy()
changed["close"] *= 1.01
changed["price_source"] = "another-validated-daily"
other = attach(changed)
for field in ("factor", "industry", "available_at", "effective_at"):
    assert out[field].equals(other[field])
print(out.to_string(index=False))
```

最后一组检查只替换价格及价格来源，财务因子、行业和可得时刻不应变化。它不是证明新旧价格相同，而是证明迁移没有越过预定的数据边界。原渠道缺少行业时，程序保留缺失，不会根据股票名称或常识猜一项填回去。

##### 4. 如何接入实际日线

已有授权的环境可以通过`qd.klines.get(symbol, period="1d", adjust="none", start_time=..., end_time=..., to_dataframe=True)`取普通日线，再生成经过日期和字段验收的`daily`表。请求窗口是Unix毫秒，观察日按上海时区解释；不能把快照的最新价冒充某个历史交易日的收盘价。

如果使用固定兼容层，必须遵守它只支持已结束不复权日线和有限OHLC字段的范围。换手率、市值、成交量单位以及财务字段都不能因为有了`close`就自动具备；不在合同内的字段应继续来自经过核实的原分支。

对多日历史回放，不能一次按最终截止时刻选一条财务记录后广播给所有日期。应为每个观察日分别采用当时已知版本，或构建严格的时点连接。本文只有一个观察时刻，范围特意限定在此。

##### 5. FAQ：常见问题

**Q：1. 财务筛选函数和行情取数写在一起，迁移前必须重写策略吗？**

**A：** 先拆输入适配层，保持纯计算函数的字段合同。只要依赖和边界明确，可以局部替换日线；没有必要把所有数据渠道一起改动。

**Q：2. 行业为空，可以直接按今天的行业补吗？**

**A：** 不能默默回填。今天的归属不一定代表观察日归属。保留缺失及其来源，按任务规则排除或单独展示，避免引入未来信息。

**Q：3. 使用另一个行情入口，会免除原财务服务的权限要求吗？**

**A：** 不会。保留原渠道就仍需遵守其权限与使用规则，行情替换不构成全库兼容或财务数据授权。

##### 6. 小结

真正可控的局部迁移，是价格来源可以改变，其他数据分支的意义和当时可得时间仍然可解释。先拆依赖，再按时点连接，最后验证“只改变了应该改变的字段”。

##### 7. 参考

- [QuantDash SDK 0.1.0日线参数](https://pypi.org/project/quantdash/0.1.0/)
- [日线适配器有限字段范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

<!-- article:2026-12-17_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第151行｜大盘到底强不强？用 Python 做一个市场温度计

标题：市场温度计怎么计算：广度、成交额与有效样本的完整报告

摘要：保留市场广度、正负阈值、成交额排行、MA20及跨市场看板扩展，修正涨幅单位、NaN被算平盘和无历史输出0等问题，报告各层真实分母。

正文：

**一句话回答：** 市场温度计应分别描述快照有效样本和历史均线样本，报告广度、强弱分布、成交额集中与覆盖缺口；它是观察工具，不是市场预测或自动交易信号。

##### 1. 指数涨跌之外，还需要哪些观察

指数可以被少数权重标的显著影响，不能单独代表所有股票的状态。研究者可以同时观察上涨、下跌和平盘数量，涨跌超过3%与5%的分布、成交额前列，以及一部分活跃样本处于20日均线以上的比例。

这些指标回答不同问题，必须保留各自分母。尤其用成交额前300只取得历史后算均线，得到的是这批可见且历史足够的活跃样本，不是全市场均线覆盖。把两种比例混写在同一个“市场强度”数字里，会丢掉最重要的范围信息。

| 可能看到的组合 | 可以描述的现象 | 不应直接推出 |
| --- | --- | --- |
| 指数涨、有效多数也涨 | 本观察范围内同步上涨 | 明天继续上涨 |
| 指数涨、上涨比例低 | 权重与广度可能分化 | 资金真实流向已证明 |
| 指数波动小、强势数量增加 | 横截面分布发生变化 | 某类股票应该买入 |

##### 2. 获取快照并规范涨跌幅

准备已有授权、`quantdash`、`pandas`与Markdown表格输出所需`tabulate`。Key通过环境配置，不进入脚本或日志。下面提供一个快照规范函数：涨跌幅用价格与昨收推导为小数，避免未知扩展字段单位与0.03、0.05阈值相混。

缺失、非法或零昨收记录应列入排除名单，不能被当成平盘。可选名称字段没有返回时显示“未提供”，不猜公司名称。



```bash
pip install quantdash pandas tabulate
export QUANTDASH_API_KEY="your-api-key"
```





```python
import math
import pandas as pd

def normalise_quotes(frame):
    required = {"symbol", "last_price", "prev_close", "amount", "timestamp"}
    if frame.empty or not required.issubset(frame.columns):
        raise ValueError("快照为空或缺少必要字段")
    if frame["symbol"].duplicated().any():
        raise ValueError("标的重复")
    out = frame.copy()
    for name in ("last_price", "prev_close", "amount"):
        out[name] = pd.to_numeric(out[name], errors="raise")
    ok = out[["last_price", "prev_close", "amount"]].apply(lambda col: col.map(math.isfinite)).all(axis=1)
    ok &= (out["last_price"] > 0) & (out["prev_close"] > 0) & (out["amount"] >= 0)
    quote_dates = pd.to_datetime(out["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    out["trade_date"] = quote_dates
    ok &= quote_dates == quote_dates.max()
    rejected = out.loc[~ok, "symbol"].tolist()
    out = out.loc[ok].copy()
    if out.empty:
        raise ValueError("无有效观察，不能生成平盘或零温度结论")
    out["change_fraction"] = out["last_price"] / out["prev_close"] - 1
    if "ext.name" not in out:
        out["ext.name"] = "未提供"
    out.attrs["rejected_symbols"] = rejected
    out.attrs["returned_count"] = len(frame)
    return out

def pct_or_na(value):
    return "N/A" if value is None or pd.isna(value) else f"{value:.1%}"

import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

quotes = normalise_quotes(qd.quotes.get(universes=["CN_Stock"], to_dataframe=True))

print(len(quotes))
print(quotes[["symbol", "last_price", "prev_close", "volume", "amount", "ext.name", "change_fraction"]].head())
```



`CN_Stock`、`CN_ETF`、`US_Stock`和`HK_Stock`是接口示例中的标的池标识；实际范围与权限以当前账号及返回为准。调用整池不自动证明所有上市股票都在结果里，报告用“本次返回/有效数量”表达，不先承诺固定全市场总数。

##### 3. 上涨、下跌、平盘与有效分母

先规范数据，再按正、负、零计算数量。因为无效行已被独立排除，`total-up-down`才可以解释为有效平盘；如果直接对含NaN的列比较，缺失值会被误算成平盘。



```python
def calc_basic_breadth(quotes):
    df = quotes.copy()
    change_pct = df["change_fraction"]

    total = len(df)
    up = int((change_pct > 0).sum())
    down = int((change_pct < 0).sum())
    flat = total - up - down

    return {
        "total": total,
        "up": up,
        "down": down,
        "flat": flat,
        "up_ratio": up / total if total else 0,
        "down_ratio": down / total if total else 0,
    }
```





```python
breadth = calc_basic_breadth(quotes)

print(f"全市场标的数: {breadth['total']}")
print(f"上涨家数: {breadth['up']} ({breadth['up_ratio']:.1%})")
print(f"下跌家数: {breadth['down']} ({breadth['down_ratio']:.1%})")
print(f"平盘家数: {breadth['flat']}")
```



指数与上涨比例可以互相补充，但不能由某次指数涨0.5%、上涨比例25%的示意组合反推真实行业资金。这里的数字只是解释指标的数学关系，具体观察值应由程序在明确日期生成。

##### 4. 3%和5%的分布阈值

保留正负3%与5%四个阈值，数据一律使用小数。它们用于描述本范围的涨跌幅分布，不代表交易动机、风险偏好或未来“赚钱效应”已经被证明。若改阈值，需要记录变更，否则历史报告不可直接比较。



```python
def calc_strength_distribution(quotes):
    df = quotes.copy()
    change_pct = df["change_fraction"]

    return {
        "rise_gt_3pct": int((change_pct >= 0.03).sum()),
        "rise_gt_5pct": int((change_pct >= 0.05).sum()),
        "fall_gt_3pct": int((change_pct <= -0.03).sum()),
        "fall_gt_5pct": int((change_pct <= -0.05).sum()),
    }
```



##### 5. 成交额前列：集中度不是资金净流入

按同一来源的原始成交额排序，保留前20条作进一步观察。成交额体现成交规模，不等于净流入，也不能据此推断买方身份、行业逻辑或某只股票值得交易。若要关联行业，应使用独立核实的数据与生效时点。

跨市场时计价货币、覆盖和字段单位不应混成一个榜单；此处每次只在一个标的池内部排序，不对尚未证实的量额作跨来源换算。



```python
top_amount = quotes.sort_values("amount", ascending=False).head(20)

print(
    top_amount[[
        "symbol",
        "ext.name",
        "last_price",
        "change_fraction",
        "amount",
    ]]
)
```



##### 6. 前300活跃样本的20日均线上方比例

保留成交额前300的研究范围、60条日线请求和前复权参数。这个接口返回标的字典，部分失败或历史不足都可能减少实际分母；不能把没有历史的股票算作均线下方，也不能在有效样本为0时输出“0%所以很冷”。

计算均线使用历史序列自己的最后收盘与同口径MA20，不把原始快照价格直接拿来与调整价格均线比较。真实报告还应核对各股日线与快照的目标日一致，不能把盘中未完成日线当收盘结论。



```python
active_symbols = (
    quotes.sort_values("amount", ascending=False)
    .head(300)["symbol"]
    .tolist()
)

dfs = qd.klines.batch(
    active_symbols,
    period="1d",
    count=60,
    adjust="forward",
    to_dataframe=True,
    show_progress=True,
)
```





```python
def calc_above_ma20_ratio(dfs, expected_date=None):
    total, above, skipped = 0, 0, []
    for symbol, frame in dfs.items():
        if frame is None or len(frame) < 20:
            skipped.append(symbol); continue
        one = frame.sort_values("trade_date").copy()
        if one["trade_date"].duplicated().any():
            raise ValueError("历史日线重复日期")
        if expected_date is not None and str(one["trade_date"].iloc[-1])[:10] != str(expected_date)[:10]:
            skipped.append(symbol); continue
        close = pd.to_numeric(one["close"], errors="raise")
        if close.isna().any() or (close <= 0).any():
            skipped.append(symbol); continue
        ma20 = close.rolling(20).mean().iloc[-1]
        if pd.isna(ma20):
            skipped.append(symbol); continue
        total += 1
        above += int(close.iloc[-1] > ma20)
    return {"ratio": above / total if total else None,
            "valid": total, "above": above, "skipped": skipped}
```





```python
ma_report = calc_above_ma20_ratio(dfs, expected_date=quotes["trade_date"].max())
above_ma20_ratio = ma_report["ratio"]
print(f"活跃股票中站上20日线比例: {pct_or_na(above_ma20_ratio)}")
```



| 历史有效样本MA20上方比例 | 本地演示标签 |
| --- | --- |
| 70%以上 | 较高 |
| 50%–70% | 中高 |
| 30%–50% | 中低 |
| 30%以下 | 较低 |
| 无有效历史 | 数据不足，不生成强弱结论 |

这些区间是待校准的本地描述规则，不是通用市场定律。60个请求观察不等于所有股票都有60个有效交易日；MA20上方比例的有效数、被跳过数量和具体名单要进入报告。

##### 7. 完整的Markdown温度报告

下面整合规范快照、广度分布、活跃样本历史、MA20和成交额前10展示。标签条件保留为原研究情景：上涨比例65%、MA比例60%为一组较高条件，50%与45%为另一组，低上涨比例35%或弱股超过500为偏冷情景。这些绝对阈值没有跨市场校准，所以非A股范围只展示指标，不沿用状态标签。

单次报告必须保存生成时间、观察范围和各层分母。接口失败不要输出一个空报告并写“今日平盘”，数据不足也不要生成可操作的强弱判断。



```python
import math
import pandas as pd

def normalise_quotes(frame):
    required = {"symbol", "last_price", "prev_close", "amount", "timestamp"}
    if frame.empty or not required.issubset(frame.columns):
        raise ValueError("快照为空或缺少必要字段")
    if frame["symbol"].duplicated().any():
        raise ValueError("标的重复")
    out = frame.copy()
    for name in ("last_price", "prev_close", "amount"):
        out[name] = pd.to_numeric(out[name], errors="raise")
    ok = out[["last_price", "prev_close", "amount"]].apply(lambda col: col.map(math.isfinite)).all(axis=1)
    ok &= (out["last_price"] > 0) & (out["prev_close"] > 0) & (out["amount"] >= 0)
    quote_dates = pd.to_datetime(out["timestamp"], unit="ms", utc=True).dt.tz_convert("Asia/Shanghai").dt.strftime("%Y-%m-%d")
    out["trade_date"] = quote_dates
    ok &= quote_dates == quote_dates.max()
    rejected = out.loc[~ok, "symbol"].tolist()
    out = out.loc[ok].copy()
    if out.empty:
        raise ValueError("无有效观察，不能生成平盘或零温度结论")
    out["change_fraction"] = out["last_price"] / out["prev_close"] - 1
    if "ext.name" not in out:
        out["ext.name"] = "未提供"
    out.attrs["rejected_symbols"] = rejected
    out.attrs["returned_count"] = len(frame)
    return out

def pct_or_na(value):
    return "N/A" if value is None or pd.isna(value) else f"{value:.1%}"

import pandas as pd
from datetime import datetime
from quantdash import QuantDash


def calc_basic_breadth(quotes):
    change_pct = quotes["change_fraction"]
    total = len(quotes)
    up = int((change_pct > 0).sum())
    down = int((change_pct < 0).sum())
    flat = total - up - down
    return total, up, down, flat


def calc_strength_distribution(quotes):
    change_pct = quotes["change_fraction"]
    return {
        "rise_gt_3pct": int((change_pct >= 0.03).sum()),
        "rise_gt_5pct": int((change_pct >= 0.05).sum()),
        "fall_gt_3pct": int((change_pct <= -0.03).sum()),
        "fall_gt_5pct": int((change_pct <= -0.05).sum()),
    }


def calc_above_ma20_ratio(dfs, expected_date=None):
    total, above, skipped = 0, 0, []
    for symbol, frame in dfs.items():
        if frame is None or len(frame) < 20:
            skipped.append(symbol); continue
        one = frame.sort_values("trade_date").copy()
        if one["trade_date"].duplicated().any():
            raise ValueError("历史日线重复日期")
        if expected_date is not None and str(one["trade_date"].iloc[-1])[:10] != str(expected_date)[:10]:
            skipped.append(symbol); continue
        close = pd.to_numeric(one["close"], errors="raise")
        if close.isna().any() or (close <= 0).any():
            skipped.append(symbol); continue
        ma20 = close.rolling(20).mean().iloc[-1]
        if pd.isna(ma20):
            skipped.append(symbol); continue
        total += 1
        above += int(close.iloc[-1] > ma20)
    return {"ratio": above / total if total else None,
            "valid": total, "above": above, "skipped": skipped}


def market_temperature_label(up_ratio, above_ma20_ratio, weak_count):
    if above_ma20_ratio is None:
        return "历史数据不足"
    if up_ratio >= 0.65 and above_ma20_ratio >= 0.6:
        return "偏热"
    if up_ratio >= 0.5 and above_ma20_ratio >= 0.45:
        return "偏强"
    if up_ratio <= 0.35 or weak_count > 500:
        return "偏冷"
    return "震荡"


def build_market_report(universe="CN_Stock"):
    qd = QuantDash()

    quotes = normalise_quotes(qd.quotes.get(universes=[universe], to_dataframe=True))
    quotes = quotes.dropna(subset=["change_fraction", "amount"])

    total, up, down, flat = calc_basic_breadth(quotes)
    dist = calc_strength_distribution(quotes)

    active_symbols = (
        quotes.sort_values("amount", ascending=False)
        .head(300)["symbol"]
        .tolist()
    )
    dfs = qd.klines.batch(
        active_symbols,
        period="1d",
        count=60,
        adjust="forward",
        to_dataframe=True,
        show_progress=True,
    )
    ma_report = calc_above_ma20_ratio(dfs, expected_date=quotes["trade_date"].max())
    above_ma20_ratio = ma_report["ratio"]

    up_ratio = up / total if total else 0
    label = market_temperature_label(
        up_ratio,
        above_ma20_ratio,
        dist["fall_gt_3pct"],
    )

    if universe != "CN_Stock":
        label = "其他市场阈值未校准，仅展示观察值"
    missing_history = sorted(set(active_symbols) - set(dfs))
    top_amount = quotes.sort_values("amount", ascending=False).head(10)

    lines = []
    lines.append(f"# 市场温度计 {datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")
    lines.append(f"- 标的池：{universe}")
    lines.append(f"- 快照返回/有效：{quotes.attrs.get('returned_count')} / {len(quotes)}")
    lines.append(f"- MA请求/返回/有效：{len(active_symbols)} / {len(dfs)} / {ma_report['valid']}")
    lines.append(f"- 缺历史标的：{missing_history}")
    lines.append(f"- 历史不足或无效：{ma_report['skipped']}")
    lines.append(f"- 市场状态：{label}")
    lines.append(f"- 上涨家数：{up} / {total} ({up_ratio:.1%})")
    lines.append(f"- 下跌家数：{down} / {total} ({down / total:.1%})")
    lines.append(f"- 平盘家数：{flat}")
    lines.append(f"- 涨幅超过 3%：{dist['rise_gt_3pct']}")
    lines.append(f"- 涨幅超过 5%：{dist['rise_gt_5pct']}")
    lines.append(f"- 跌幅超过 3%：{dist['fall_gt_3pct']}")
    lines.append(f"- 跌幅超过 5%：{dist['fall_gt_5pct']}")
    lines.append(f"- 活跃股票站上 20 日线比例：{pct_or_na(above_ma20_ratio)}")
    lines.append("")
    lines.append("## 成交额 Top 10")
    lines.append("")
    lines.append(top_amount[["symbol", "ext.name", "last_price", "change_fraction", "amount"]].to_markdown(index=False))
    lines.append("")
    lines.append("数据来源：QuantDash (https://quantdash.net/)")

    return "\n".join(lines)


if __name__ == "__main__":
    report = build_market_report("CN_Stock")
    print(report)

    with open("market-temperature.md", "w", encoding="utf-8") as f:
        f.write(report)
```



##### 8. 读报告时看变化，也看覆盖变化

| 报告项目 | 正确的观察重点 |
| --- | --- |
| 上下平数量 | 本次有效快照中的分布与被排除数量 |
| 正负3%/5% | 阈值固定前提下的横截面变化 |
| MA20比例 | 该活跃名单的有效历史分母 |
| 成交额前10/20 | 排序范围与来源单位，非净流入 |
| 温度标签 | 本地摘要规则，非预测与买卖信号 |

如果今天有效覆盖少了一半，比例变化可能来自样本改变，而不只是市场变化。长期记录应同时保存原始总数、有效总数、被排除名单和历史覆盖，不要只留下一个“偏热/偏冷”的词。

##### 9. 扩展到ETF、美股和港股

入口可以替换池标识，具体账号是否可访问需另行验证。不同市场时区、交易日、涨幅分布、价格规则和成交结构不同，不能把A股阈值直接复制过去。本模板对这些范围停用未校准状态标签，保留原始指标和范围说明。



```python
report = build_market_report("CN_ETF")
```





```python
report = build_market_report("US_Stock")
```





```python
report = build_market_report("HK_Stock")
```



##### 10. 看板扩展与持续记录

后续可以使用Streamlit显示数量和状态，Plotly画分布，把每日快照摘要保存CSV，并为已定义的异常状态做展示提醒。5分钟刷新只是一个本地调度示例，仍需遵守真实账户规则和时段，不构成官方时效或服务保证。

如果把需求交给编程工具，应让它保留有效分母、失败清单和数据不足状态，而不是只美化状态颜色。下面是需求文字示例，不会在本任务中调用任何模型或创建新日程。



```text
将现有市场观察脚本整理成看板：
1. 展示快照返回数、有效数与被排除名单。
2. 展示上涨、下跌、平盘和正负3%/5%数量。
3. 展示成交额Top20，明确原始单位与标的池。
4. 单列MA请求数、返回数、有效数及不足原因。
5. 非校准市场只展示指标；数据不足时不生成强弱标签。
6. 保留观察时刻、原始记录和错误，不改变取数授权。
```



##### 11. 补充排查

**1. 为什么不直接使用ext.change_pct？**

字段名不能替代单位合同。本例直接从价格与昨收推导小数，保证3%写成0.03；若采用扩展字段，先核实实际单位与缺失规则。

**2. 活跃300只均线上方比例可以叫全市场趋势比例吗？**

不可以。它仅代表该活跃名单里有足够历史的有效样本，应把请求、返回和有效数量一起报告。分母改变时不能只比较百分比。

**3. 温度偏冷是否意味着应该减仓？**

本文不作这类决定。标签只是本地观察摘要，不证明未来收益；数据、阈值、策略风险和执行约束属于不同层次，不能被一个颜色替代。

##### 12. 小结

市场温度计的价值是把观察条件和分布记录下来，而不是替代判断。规范字段、守住有效分母、展示覆盖缺口，再长期积累同口径报告，才能解释市场内部结构的变化。

##### 13. 参考

- [QuantDash SDK 0.1.0快照及批量日线](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第197行｜换掉 Tushare 日线后，怎么保住原来的财务因子和行业筛选？

标题：换行情接口时，为什么财务因子和行业筛选最好先别动？

摘要：从选股依赖拆分出发，说明日线局部迁移不等于替换财务与行业来源，用时点可得规则和合成反例检查价格变化是否越过数据边界。

正文：

**一句话回答：** 行情、财务和行业是不同的数据依赖；换掉日线入口，只应改变经过验收的价格输入，原财务和行业渠道及其当时可得时间需要独立保留。

##### 1. 你换的是一个输入，不是整个研究系统

一段筛选代码可能同时用到收盘价、财务因子和行业标签。它们一起进入筛选，不等于一个日线接口就能提供全部内容。遇到行情权限或维护问题时，先把三种依赖写清，比直接换掉全部导入语句更有意义。

例如，价格条件是“收盘价高于均线”，财务条件来自已有因子表，行业排除来自历史归属表。你需要证明的是新日线能满足价格计算的字段和日期要求；财务与行业依旧使用原来源，不能靠名字相似就认定已经被新服务接管。

本文把QuantDash作为普通日线候选入口，不介绍新的财务或行业API，也不保证与其他服务全量兼容。原渠道如果需要授权，换行情后仍应遵守相应条件。

##### 2. 比列名更重要的是“当时是否已知道”

一份财务数据可以属于某个报告期，但更晚才公布。历史筛选如果按报告期提前连接，就会用到当时未知的信息。行业表同理：今天所见的分类不一定适合直接贴到一年前。

因此，要保留财务的可得时间和行业的生效时间，不能只剩一个数值或标签。若只有日期没有具体时刻，应在业务上制定保守规则，不应自动当成当天开盘前已知。下面只演示一个观察时刻，不能直接推广为多年历史回放。

| 输入 | 迁移中要问的问题 |
| --- | --- |
| 日线 | 标的、目标日期和复权是否一致？ |
| 财务 | 值什么时候对当时的研究者可见？ |
| 行业 | 这条归属在观察日是否已经生效？ |
| 缺失项 | 能否继续计算，还是应明确排除？ |

##### 3. 用两只股票验证局部替换

以下程序只使用合成列表。它在每只股票内选择截止时刻以前已知的最新值，拒绝同一时刻多版本；第二只股票故意没有行业，不会从别处猜一个补上。

```python
from datetime import datetime

AT = datetime.fromisoformat("2026-12-01T15:05:00+08:00")
facts = [
    {"symbol": "600519.SH", "known": "2026-11-01T09:00:00+08:00", "factor": 0.12},
    {"symbol": "600519.SH", "known": "2026-12-02T09:00:00+08:00", "factor": 0.30},
    {"symbol": "000001.SZ", "known": "2026-11-15T09:00:00+08:00", "factor": 0.08},
]
sectors = [{"symbol": "600519.SH", "known": "2026-01-01T00:00:00+08:00", "industry": "合成行业甲"}]

def visible(records, symbol, field):
    candidates = [(datetime.fromisoformat(r["known"]), r[field])
                  for r in records if r["symbol"] == symbol
                  and datetime.fromisoformat(r["known"]) <= AT]
    if not candidates:
        return {"value": None, "known": None, "state": "missing"}
    stamps = [item[0] for item in candidates]
    if len(set(stamps)) != len(stamps):
        raise ValueError("同一可得时刻出现多版本")
    stamp, value = max(candidates, key=lambda item: item[0])
    return {"value": value, "known": stamp.isoformat(), "state": "known"}

def combine(prices):
    if len({r["symbol"] for r in prices}) != len(prices):
        raise ValueError("单日行情标的重复")
    return [{**price,
             "factor_input": visible(facts, price["symbol"], "factor"),
             "industry_input": visible(sectors, price["symbol"], "industry")}
            for price in prices]

before = [{"symbol": "600519.SH", "trade_date": "2026-12-01", "close": 100.0},
          {"symbol": "000001.SZ", "trade_date": "2026-12-01", "close": 10.0}]
after = [{**r, "close": r["close"] * 1.01} for r in before]
a, b = combine(before), combine(after)
assert a[0]["factor_input"]["value"] == 0.12
assert a[1]["industry_input"]["state"] == "missing"
for left, right in zip(a, b):
    assert left["factor_input"] == right["factor_input"]
    assert left["industry_input"] == right["industry_input"]
print(b)
```

这个例子并没有证明新价格正确，只证明价格字段发生变化时，其他两个分支仍由相同时间规则决定。价格正确性需要另做标的、日期、OHLC和复权验收。把两种证明分开，局部迁移才不会变成不受控的全系统更改。

##### 4. 真实接入前还需要核什么

QuantDash SDK的`klines.get`允许明确`period="1d"`、`adjust="none"`和毫秒起止窗口。实际取数后，要确认目标交易日出现、日期唯一、价格字段有效；最新快照并不是历史日线的替代品。

固定日线适配器只输出限定的OHLC列，也不应让程序期待它自动提供换手率、市值或财务指标。字段不在合同里，就继续使用已核实的原分支或报告缺项。补0可能让筛选正常运行，却同时改变了研究含义。

当你回放多个日期，应针对每个日期重新选择当时已知的版本。不能使用最后一天可得的因子统一回填全部历史；行业缺失也不能被今天的分类静默覆盖。来源、时点规则和缺失状态应跟随最终结果保存。

##### 5. FAQ：常见问题

**Q：1. 只换日线，会不会保留很多旧代码？**

**A：** 会，但这未必是坏事。只要旧分支仍有明确用途并符合使用条件，就应先保留，再按真实依赖决定是否调整，而不是为了整齐一次性替换。

**Q：2. 财务字段与收盘价都能转成DataFrame，为什么还要分表？**

**A：** 表格形式相同不表示时间含义相同。分别保留来源与可得时间，连接时才看得见哪一个值在观察日可使用。

**Q：3. 不提供某个行业，是否可以用模型猜测？**

**A：** 对需要可复核的历史筛选，不应把猜测当数据。明确缺失、排除或单独展示，比产生一个无法追溯的行业值更可靠。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

##### 6. 小结

日线局部迁移的验收目标，不只是新接口没有报错，还包括其他依赖没有被意外改变。保留财务和行业来源，守住当时可得的边界，再让价格输入独立接受核验。

##### 7. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
- [日线兼容边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-17_1300_C_csdn -->
#### CSDN

来源：Sheet2 第194行｜盘中轮询股票 API，怎么区分请求快和这条报价真的新？

标题：报价价格没变，数据也没变吗：分开记录RTT、行情龄与时间戳推进

摘要：用毫秒时间戳与单调时钟分别衡量网络请求耗时和报价新旧，建立同价推进、同价不动、陈旧与未来时间的离线验收，避免把刷新描述当延迟保证。

正文：

**一句话回答：** 请求快不等于报价新，价格没变也不等于快照停止更新；应把请求RTT、报价时间戳及其相对观察时刻的年龄分开记录。

##### 1. 三个时钟问题，不能合成一个“延迟”

一次请求30毫秒返回，里面的报价可能已经停留数分钟。反过来，两次价格相同，但第二次的行情时间戳向前推进，可能只是这段时间价格没有变化。只看价格或只测网络耗时，都不能完整描述观察状态。

QuantDash SDK 0.1.0的快照记录含`timestamp`，源码转换时按毫秒解释。它是接口提供的记录时间标签，不应被自动解释成逐笔交易所事件时刻或完整链路耗时。客户端可以检查标签是否推进，却不能仅凭它承诺更细的数据来源延迟。

| 指标 | 取值方法 | 可以回答的问题 |
| --- | --- | --- |
| 请求RTT | 请求前后`perf_counter`差值 | 这次客户端调用用了多久 |
| 记录年龄 | 观察墙钟毫秒减报价`timestamp` | 按这两个时钟看，记录距观察有多久 |
| 时间戳推进 | 当前标签与同股上一标签比较 | 记录标签前进、重复还是回退 |
| 价格变化 | 当前价格与上一价格比较 | 价格数值是否改变 |

墙钟可能被校时，单调时钟不能与Unix行情时间直接相减。RTT使用单调时钟；行情龄使用同一时标的Unix毫秒。服务端和本地机器若存在钟差，所谓“年龄”也只能是带钟差的不确定估计。

##### 2. 明确本地验收阈值

下面把`max_age_ms`设为10秒、未来容差设为1秒，二者都是演示用本地规则，不是产品SLA，也不表示服务一定以某个周期刷新。正式任务应结合所需时效、交易时段和机器校时情况，自行定义阈值并记录版本。

交易日和交易时段应来自你已有的可靠日历。工作日不一定交易，午休和收盘后也不适合一直用盘中推进规则判断故障。例子把`in_session`作为明确输入，拒绝用一个简单“周一到周五”判断替代交易日历。

##### 3. 完整的离线状态检查

程序对每只股票保留独立上次时间戳，不会将A股票的记录拿来比较B股票。以下价格、时间和时段全部为合成输入；它演示判定规则，不表示真实接口性能。

```python
from math import isfinite
from time import perf_counter

class QuoteClock:
    def __init__(self, max_age_ms=10_000, future_tolerance_ms=1_000):
        self.max_age_ms = max_age_ms
        self.future_tolerance_ms = future_tolerance_ms
        self.previous = {}

    def inspect(self, row, observed_ms, rtt_ms, in_session):
        symbol, ts = row.get("symbol"), row.get("timestamp")
        price = row.get("last_price")
        if not isinstance(symbol, str) or not symbol:
            raise ValueError("缺少标的身份")
        if isinstance(ts, bool) or not isinstance(ts, int) or ts <= 0:
            return {"symbol": symbol, "state": "bad_timestamp"}
        if (isinstance(price, bool) or not isinstance(price, (int, float))
                or not isfinite(price) or price <= 0):
            return {"symbol": symbol, "state": "bad_price"}
        age = observed_ms - ts
        old = self.previous.get(symbol)
        motion = "first" if old is None else (
            "advanced" if ts > old[0] else "unchanged" if ts == old[0] else "regressed")
        same_price = old is not None and price == old[1]
        if age < -self.future_tolerance_ms:
            state = "future_clock_or_contract"
        elif motion == "regressed":
            state = "timestamp_regressed"
        elif not in_session:
            state = "outside_session_review"
        elif age > self.max_age_ms:
            state = "stale_by_local_rule"
        else:
            state = "within_local_age_rule"
        # 回退和未来记录不推进可信基准；原始响应应另行留档。
        if state not in ("future_clock_or_contract", "timestamp_regressed"):
            self.previous[symbol] = (ts, price)
        return {"symbol": symbol, "state": state, "age_ms": age,
                "rtt_ms": rtt_ms, "motion": motion, "same_price": same_price}

def timed_call(fetch):
    start = perf_counter()
    rows = fetch()
    return rows, (perf_counter() - start) * 1000

monitor = QuoteClock()
t0 = 1796112000000
symbol = "600519.SH"
first = {"symbol": symbol, "last_price": 100.0, "timestamp": t0}
second = {**first, "timestamp": t0 + 3000}
r1 = monitor.inspect(first, t0 + 500, 20.0, True)
r2 = monitor.inspect(second, t0 + 3500, 18.0, True)
r3 = monitor.inspect(second, t0 + 20_000, 15.0, True)
r4 = monitor.inspect(second, t0 + 20_000, 15.0, False)
assert r2["same_price"] and r2["motion"] == "advanced"
assert r3["state"] == "stale_by_local_rule" and r3["rtt_ms"] == 15.0
assert r4["state"] == "outside_session_review"
for result in (r1, r2, r3, r4):
    print(result)
```

这里第二条记录价格未变，但时间戳推进；第三次请求设定为更快，却仍因报价年龄超阈值被标记。第四次把同样记录放到休市情境，得到的是“时段外待解释”，而不是自动宣布行情服务故障。

##### 4. 连接真实调用时该记录什么

已有授权环境可以把`qd.quotes.get(symbols=[symbol])`包装成`timed_call`的函数参数。若SDK开启重试，测到的RTT还包含重试等待；要分析单次网络尝试，应单独设计采样，不能把应用调用RTT偷换成纯网络往返。

记录请求开始和结束墙钟、单调耗时、服务返回的原始毫秒值、交易时段判断来源及本地阈值。展示时可以转换为上海时间，但原始整数仍应保留，避免字符串转时区时丢失精度或误用服务器默认时区。

遇到明显异常的年龄，先检查时间单位、机器校时和数据契约，再看标签是否反复回退。不能把10位秒值静默乘1000“修正”，因为那是在猜另一份契约；应把单位异常明确列入排查记录。

##### 5. 刷新频率与观察结果怎么解释

刷新频率描述、接口快照标签的推进、客户端轮询间隔和端到端时效是不同量。即使资料给出某个近似刷新周期，也不代表每次轮询必有新值，更不能把它转写为所有市场和时段的服务保证。

一次合成夹具也不证明真实服务达到15毫秒。本例的`rtt_ms`是手动给定，目的只是验证程序不会把“快”误当“新”。实际统计应保留采样分布、成功与失败次数和时段，不能只挑一个最小值发布。

##### 6. FAQ：常见问题

**Q：1. 两次价格一样，是不是取到了缓存？**

**A：** 仅凭价格无法判断。应检查同股时间戳是否推进，并结合记录年龄、时段和客户端缓存设置；同价可以是正常市场状态。

**Q：2. 报价时间比本机时间还晚，直接把年龄设0可以吗？**

**A：** 不建议。先保留负年龄及其幅度，核对钟差、单位和来源。强行改0会把时钟异常伪装成非常新鲜的数据。

**Q：3. 收盘后的记录为什么不继续要求每几秒更新？**

**A：** 盘中变化规则不适合直接应用于休市。是否应更新及更新到什么时间，需要独立时段契约；工作日判断也不能替代交易日历。

##### 7. 小结

用单调时钟测调用耗时，用Unix毫秒检查记录年龄，再按同一标的判断标签推进。保留时段与钟差边界，才能对“快”“新”和“同价”作出有限而准确的解释。

##### 8. 参考

- [QuantDash SDK 0.1.0快照与时间字段](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第148行｜你的策略回测很赚钱，实盘为什么亏？7 个陷阱逐个拆解

标题：回测与执行为何不同：七类偏差及现金持仓教学模板

摘要：完整检查信号时点、成本、滑点、历史名单、成交限制、过拟合和复权版本，保留代码对照并增加现金持仓账本，避免把shift、当前股票池和统一涨幅阈值当成实盘修正。

正文：

**一句话回答：** 回测结果需要同时经过信号可得时间、费用、成交约束、历史名单与样本外检验；修正一行`shift`并不能把理想化收益自动变成可成交结果。

##### 1. 收盘信号与同日收益不能互相偷看

看见年化30%、夏普2.5或回撤8%的假设情景，并不能解释后来一次实盘结果。这里不声称发生过“实盘亏12%”，也不展示新的收益实测。文章保留七类偏差的检查路径，读者应使用明确授权、日期固定的数据独立复核。

下面的前几段是同一DataFrame上的计算对照：当天收盘形成信号，再乘当天收盘到收盘收益，会将本来尚未知的信息带入持仓。信号移后一观察可以消除这种明显同周期偷看，但它仍只是收益归因模型，不等于按第二天开盘真实成交。



```python
# 用收盘价计算信号，又用同一天的收盘价假设成交
df["signal"] = (df["ma20"] > df["ma60"]).astype(int)
df["position"] = df["signal"]  # 今天信号今天就用
df["ret"] = df["close"].pct_change()
df["strategy_ret"] = df["position"] * df["ret"]
```





```python
df["position"] = df["signal"].shift(1).fillna(0)  # 今天的信号，明天才执行
```





```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get("600519.SH", period="1d", count=1000, adjust="forward", to_dataframe=True)
df = df.sort_values("trade_date").reset_index(drop=True)

df["ma20"] = df["close"].rolling(20).mean()
df["ma60"] = df["close"].rolling(60).mean()
df["signal"] = (df["ma20"] > df["ma60"]).astype(int)
df["ret"] = df["close"].pct_change().fillna(0)

# 作弊版：当天信号当天用
df["cheat_ret"] = df["signal"] * df["ret"]
cheat_equity = (1 + df["cheat_ret"]).cumprod()

# 延后一观察的归因模型，仍不是实际成交模型
df["position"] = df["signal"].shift(1).fillna(0)
df["honest_ret"] = df["position"] * df["ret"]
honest_equity = (1 + df["honest_ret"]).cumprod()

print(f"作弊版累计收益: {cheat_equity.iloc[-1] - 1:+.2%}")
print(f"延后一观察归因收益: {honest_equity.iloc[-1] - 1:+.2%}")
print(f"差距: {(cheat_equity.iloc[-1] - honest_equity.iloc[-1]) / honest_equity.iloc[-1] * 100:.1f}%")
```



比较结果只说明该数据与假设下两种计算方式不同，不能预先说收益一定减少20%–40%。完整执行还要从上一持仓状态出发，处理次日价格、现金、股数及无法成交的情况，不能把想持有的仓位直接当作已经买到。

##### 2. 交易成本：费率必须有时点和方向

佣金、最低费用、卖出相关税费等规则可能随日期和账户条件变化，不能把一张旧费率表写成当前事实。以下`0.0015`保留为单边情景参数，买入、卖出都按模型设定扣减，不代表真实税率或一轮交易的统一固定价格。

费用由仓位变化触发，初始首次建仓也应计入。把绝对仓位差乘费率是简化近似，金额、整手、最低收费和现金约束仍需在更细的执行账本里处理。



```python
import pandas as pd
import numpy as np

# 接上面的代码
cost_per_trade = 0.0015  # 单边成本
df["trade"] = df["position"].diff().abs().fillna(df["position"].abs())  # 1 = 发生交易
df["cost"] = df["trade"] * cost_per_trade

df["net_ret"] = df["honest_ret"] - df["cost"]
net_equity = (1 + df["net_ret"]).cumprod()

total_trades = df["trade"].sum()
total_cost = df["cost"].sum()

print(f"总交易次数: {total_trades:.0f}")
print(f"总交易成本: {total_cost:.2%}")
print(f"扣成本前收益: {honest_equity.iloc[-1] - 1:+.2%}")
print(f"扣成本后收益: {net_equity.iloc[-1] - 1:+.2%}")
```



##### 3. 盘口价差不是历史滑点证据

当前盘口可以帮助描述当下买卖报价，但不能拿今天的一档价差给数年前每次交易指定滑点。SDK的盘口结果是字典，必须用键访问；缺档、零价和交叉报价应单独报告，不能假设数组永远有五档。

下面只展示已有权限下如何查看当前价差，再保留固定0.1%滑点的压力情景。盘口数量单位不在此处推断；价差只是报价差异，不等于你的成交价或冲击成本。



```python
from quantdash import QuantDash

qd = QuantDash()

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "601318.SH"]

for sym in symbols:
    depth = qd.depth.get(sym)
    if not depth.get("bid_prices") or not depth.get("ask_prices"):
        print(sym, "盘口缺档"); continue
    bid1 = depth["bid_prices"][0]
    ask1 = depth["ask_prices"][0]
    mid = (bid1 + ask1) / 2
    spread_bps = (ask1 - bid1) / mid * 10000 if mid > 0 else float("nan")

    print(f"{sym}: 买一={bid1:.2f} 卖一={ask1:.2f} 价差={spread_bps:.1f}bps")
```





```python
slippage = 0.001  # 假设单边滑点 0.1%
df["net_ret_with_slippage"] = df["honest_ret"] - df["trade"] * (cost_per_trade + slippage)
slippage_equity = (1 + df["net_ret_with_slippage"]).cumprod()

print(f"加滑点后收益: {slippage_equity.iloc[-1] - 1:+.2%}")
```



##### 4. 幸存者偏差：扩大今天的名单仍不是历史名单

使用今天的指数成分研究过去，会漏掉当时存在而后来被移出的股票。把它换成今天的全市场列表，同样可能漏掉退市、上市时点和历史可交易性；“全市场”三个字没有消除时间穿越。

当前快照只用于展示当前返回范围。真正的历史研究需要可靠的点时证券主表、上市退市和成分生效信息，并记录缺失覆盖。没有这些资料，应将范围限制列为未解决项，不能把策略结果叫作已经去除了幸存者偏差。



```python
from quantdash import QuantDash

qd = QuantDash()

# 当前快照只能用于当前观察；它不能证明历史点时股票池
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"当前全市场 A 股数量: {len(all_cn)}")

# 历史研究另需包含退市/上市/成分变化的点时名单，不回填当前快照
```



##### 5. 涨跌停与无法成交要变成真实状态

不能对所有A股、所有年份统一使用9.5%收益阈值判涨停。板块、风险警示、制度变更、无涨跌幅限制时段与价格最小单位都会影响规则；日线大涨也不能证明你当时排不到或排得到订单。

下面要求独立核实的逐日可买、可卖标记。它们不是SDK凭日收益自动给出的事实，更不是由快照推断的历史盘口。如果缺标记，程序明确阻断，不在模型中悄悄假设全部可成交。卖出受限时也不能把持仓直接清零。



```python
import pandas as pd

def attach_execution_flags(raw_bars, verified_flags):
    raw = raw_bars.copy()
    flags = verified_flags.copy()
    for frame in (raw, flags):
        frame["trade_date"] = frame["trade_date"].astype(str)
        if frame["trade_date"].duplicated().any():
            raise ValueError("日期重复")
    out = raw.merge(flags[["trade_date", "can_buy", "can_sell"]],
                    on="trade_date", how="left", validate="one_to_one")
    if out[["can_buy", "can_sell"]].isna().any().any():
        raise ValueError("缺少逐日可成交状态，不猜涨跌停规则")
    for name in ("can_buy", "can_sell"):
        if not out[name].isin([True, False]).all():
            raise ValueError("执行标记必须为明确布尔值")
    return out
# verified_flags需来自独立核实的历史交易约束，不能由统一9.5%收益阈值生成。
```



##### 6. 过拟合：训练期选参数，测试期只评一次

保留短均线5至30、步长5，长均线30至80、步长10的参数扫描，并按时间切60%训练、40%测试。不能反复查看测试结果再挑新参数，否则测试期也成为训练素材。需要记录尝试组数，不只展示最漂亮的一条。

测试指标使用过去数据作滚动预热是允许的，前提是每个信号仅依赖当时以前的观察。下面在完整时序上计算因果滚动，再按区间评分，避免测试段重新从零冷启动造成另一种不可解释差异。这里仍是理想化收益基准，不含完整成交约束。



```python
import pandas as pd
from quantdash import QuantDash

with QuantDash() as qd:
    full = qd.klines.get("600519.SH", period="1d", count=2000,
                         adjust="forward", to_dataframe=True)
full = full.sort_values("trade_date").reset_index(drop=True)
if len(full) < 200 or full["trade_date"].duplicated().any():
    raise ValueError("样本不足或日期重复")
split = int(len(full) * 0.6)

def score(frame, begin, end, short, long):
    close = pd.to_numeric(frame["close"], errors="raise")
    signal = (close.rolling(short).mean() > close.rolling(long).mean()).astype(int)
    position = signal.shift(1).fillna(0)
    returns = close.pct_change(fill_method=None).fillna(0)
    selected = (position * returns).iloc[begin:end]
    return (1 + selected).prod() - 1

trials = []
for short in range(5, 31, 5):
    for long in range(30, 81, 10):
        if short >= long:
            continue
        trials.append({"short": short, "long": long,
                       "train_return": score(full, 0, split, short, long)})
best = max(trials, key=lambda row: row["train_return"])
# 测试段只评估训练段选定的一组参数；此前数据仅用于向后滚动预热。
out_of_sample = score(full, split, len(full), best["short"], best["long"])
print("尝试参数组数:", len(trials), "训练最优:", best)
print("独立测试段收益（未含执行约束和费用）:", out_of_sample)
```



##### 7. 复权版本：同日比较，保留查询时点

前复权序列可能因公司行为重新计算，保存过的研究价格不应被下一次请求静默覆盖。比较前复权与不复权时先按交易日期对齐，不能假定两个响应同一行对应同一天；相同请求数量也不证明日期相同。

不复权也不是自动正确的总回报数据：分红、拆分与持仓股数变化仍需模型处理。保存原始查询条件、复权方式、观察时间与内容指纹，才有资格解释之后的变化。



```python
import pandas as pd
from quantdash import QuantDash
with QuantDash() as qd:
    forward = qd.klines.get("600519.SH", period="1d", count=500,
                            adjust="forward", to_dataframe=True)
    unadjusted = qd.klines.get("600519.SH", period="1d", count=500,
                               adjust="none", to_dataframe=True)
for frame in (forward, unadjusted):
    frame["trade_date"] = frame["trade_date"].astype(str)
    if frame.empty or frame["trade_date"].duplicated().any():
        raise ValueError("样本为空或日期不唯一")
if set(forward["trade_date"]) != set(unadjusted["trade_date"]):
    raise ValueError("不同复权返回日期不一致")
aligned = forward[["trade_date", "close"]].merge(
    unadjusted[["trade_date", "close"]], on="trade_date", validate="one_to_one",
    suffixes=("_forward", "_none")).sort_values("trade_date")
first = aligned.iloc[0]
print(first["trade_date"], first["close_forward"], first["close_none"])
# 保存请求条件和当前数据指纹；本次差异不证明三个月前使用过什么版本。
```



##### 8. 带现金与持仓账本的完整教学模板

以下整合信号延迟、次日开盘执行、买卖方向费用、情景滑点与不可成交持仓状态。信号用调整价格计算，执行用原始价格，两个日期集合必须一致；历史约束文件在运行前由研究者独立取得并核实。主函数依赖第5节的`attach_execution_flags`，把该函数一并保存即可运行。

它仍没有完整模拟分红送转、退市结算、撮合优先级、盘口深度与动态冲击。因此输出叫作“明确执行假设下的教学结果”，不叫“去作弊后的真实收益”。没有执行记录，也不提供本次年化、夏普或胜率。



```python
import math
import pandas as pd
from pathlib import Path
from quantdash import QuantDash

BUY_COST = 0.0015    # 教学情景每次买入费率，不是当前税率。
SELL_COST = 0.0015   # 教学情景每次卖出费率。
SLIPPAGE = 0.001     # 固定情景滑点，不能视为盘口实测。

def run_execution(adjusted, raw, flags, initial_cash=1_000_000):
    for frame in (adjusted, raw):
        if frame.empty or frame["trade_date"].duplicated().any():
            raise ValueError("数据为空或交易日期重复")
    a = adjusted[["trade_date", "close"]].copy()
    a["trade_date"] = a["trade_date"].astype(str)
    a = a.sort_values("trade_date")
    signal = (a["close"].rolling(20).mean() > a["close"].rolling(60).mean())
    a["desired"] = signal.shift(1).fillna(False).astype(bool)
    r = raw.copy()
    r["trade_date"] = r["trade_date"].astype(str)
    if set(a["trade_date"]) != set(r["trade_date"]):
        raise ValueError("信号与执行价格日期不一致")
    execution = attach_execution_flags(r, flags)
    data = execution.merge(a[["trade_date", "desired"]], on="trade_date",
                           validate="one_to_one").sort_values("trade_date")
    cash, shares = float(initial_cash), 0
    equity, records = [cash], []
    for row in data.itertuples(index=False):
        open_price, close = float(row.open), float(row.close)
        if not all(math.isfinite(x) and x > 0 for x in (open_price, close)):
            raise ValueError("执行价格不合要求")
        side, quantity, cost = "none", 0, 0.0
        # 当日只处理上一日已形成信号；受限时保留真实现金/持仓状态。
        if row.desired and shares == 0 and row.can_buy:
            fill = open_price * (1 + SLIPPAGE)
            quantity = int(cash / (fill * (1 + BUY_COST)) // 100) * 100
            cost = quantity * fill * BUY_COST
            cash -= quantity * fill + cost
            shares += quantity
            side = "buy" if quantity else "none"
        elif not row.desired and shares and row.can_sell:
            fill = open_price * (1 - SLIPPAGE)
            quantity = shares
            cost = quantity * fill * SELL_COST
            cash += quantity * fill - cost
            shares = 0
            side = "sell"
        mark = cash + shares * close
        equity.append(mark)
        records.append({"date": row.trade_date, "side": side, "quantity": quantity,
                        "cash": cash, "shares": shares, "fee": cost, "equity": mark})
    curve = pd.Series(equity, dtype=float)
    daily = curve.pct_change(fill_method=None).dropna()
    metrics = {"total_return": curve.iloc[-1] / initial_cash - 1,
               "max_drawdown": (curve / curve.cummax() - 1).min(),
               "sharpe_252": daily.mean() / daily.std() * math.sqrt(252)
                    if len(daily) > 1 and daily.std() > 0 else None,
               "fees": sum(item["fee"] for item in records)}
    return pd.DataFrame(records), metrics

if __name__ == "__main__":
    # 文件必须含trade_date/can_buy/can_sell，标记来源需独立核实。
    flags = pd.read_csv(Path("verified-execution-flags.csv"))
    with QuantDash() as qd:
        adjusted = qd.klines.get("600519.SH", period="1d", count=1000,
                                adjust="forward", to_dataframe=True)
        raw = qd.klines.get("600519.SH", period="1d", count=1000,
                           adjust="none", to_dataframe=True)
    ledger, metrics = run_execution(adjusted, raw, flags)
    ledger.to_csv("execution-ledger.csv", index=False)
    print("明确执行假设下的教学结果:", metrics)
```



##### 9. 七类问题的复核顺序

| 偏差 | 最先检查的证据 | 修正的实际边界 |
| --- | --- | --- |
| 同周期信号偷看 | 信号可得时刻与收益区间 | shift只是第一步，执行另核 |
| 费用遗漏 | 交易方向、金额、日期和费率 | 不用统一旧税率代替账户成本 |
| 滑点忽略 | 历史报价、订单和成交条件 | 当下盘口不能回填历史 |
| 幸存者偏差 | 点时名单及上市退市 | 当前大名单仍不能替代 |
| 不可成交 | 当日可买可卖与队列约束 | 不将拒绝订单变成持仓 |
| 过拟合 | 参数尝试和时间切分记录 | 样本外也需要持续独立保留 |
| 复权变化 | 版本、公司行为、日期对齐 | 原始价也需处理权益变化 |

影响大小依策略而异，不宜先给五星排名或保证每项修正都会降低收益。若某次修正提高了表现，也不能因此跳过其余偏差。模型可信度来自假设可追溯，而不是收益越低越真实。

##### 10. 补充排查

**1. 把信号shift一天，是否就可以按次日开盘收益计算？**

还不够。收盘到收盘的收益含不同持仓区间，真实次日开盘进入应维护现金、股数和成交价。应明确信号与收益区间，不能靠变量名“honest”保证正确。

**2. 历史交易约束缺失时，可以先假定全部成交吗？**

可以另做明确标注的理想化上界情景，但不能把它称作完成实盘约束验证。本文完整模板选择缺数据即停止，保留这一未完成项。

**3. 扣完费用且测试期盈利，能说明策略值得实盘吗？**

不能自动得出。还需评估样本范围、公司行为、成交模型、稳健性与风险，本篇只提供技术复核框架，不给交易指令或收益保证。

##### 11. 小结

先分清信号、订单、成交和持仓，再核费用、名单、样本外与数据版本。七类偏差需要真实证据逐项解决，任何单行修正都不应被包装成实盘准确性的证明。

##### 12. 参考

- [QuantDash SDK 0.1.0日线、盘口与返回结构](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第194行｜盘中轮询股票 API，怎么区分请求快和这条报价真的新？

标题：报价没动，是市场没动，还是你看到的那条记录已经旧了？

摘要：将价格变化、记录时间推进和客户端等待拆开解释，用四种合成观察说明同价与陈旧并不等价，也不把轮询频率说成服务端时效保证。

正文：

**一句话回答：** 价格相同不能证明记录没更新，接口很快返回也不能证明价格足够新；你需要同时看标的身份、记录时间、观察时刻与交易时段。

##### 1. 屏幕上的同一个数字，可能对应不同情况

第一种情况是价格仍然相同，但报价标签已经前进；第二种情况是价格和标签都没动；第三种情况是你请求得很快，收到的却是较早那条记录。这三种现象在只展示“最新价”的小工具里，看上去完全一样。

因此，不妨让观察表多显示三个信息：这次调用等待多久、记录标注什么时间、同股标签是否比上一轮更新。这样即使暂时不知道原因，也能准确说清自己观察到了什么，不必立刻猜测缓存或服务中断。

QuantDash SDK 0.1.0把快照的`timestamp`按毫秒处理。这里使用这个已核实的字段契约，讨论客户端如何解释记录；它不证明所有市场有同样的刷新节奏，也不把标签定义成逐笔成交的交易所事件时间。

##### 2. 为什么“响应30毫秒”不是“行情只晚30毫秒”

客户端调用耗时包含传输、处理以及可能的重试等待。行情本身还带有取数和更新时间。你用秒表测的是一次应用调用，用报价标签计算的是相对本机墙钟的记录年龄，二者没有理由必须相等。

而且本机墙钟可能有误差。若服务标签比本机时间晚，得到负年龄，不能把它改成0并展示“零延迟”；应把钟差和时间单位列为待查。计算调用耗时应使用单调时钟，它不适合直接拿来减Unix时间戳。

| 观察组合 | 能说什么 | 不能直接断定什么 |
| --- | --- | --- |
| 同价、标签推进 | 记录标签已更新 | 这段期间没有任何交易 |
| 同价、标签不动 | 两次观察标签相同 | 服务故障或一定命中缓存 |
| 响应很快、记录很旧 | 调用快而数据年龄大 | 满足实时任务要求 |
| 休市后标签不动 | 需要按时段解释 | 盘中更新承诺被违反 |

##### 3. 用四个离线观察练习判断

下面的时间和价格是合成值，不是接口性能结果。程序不取行情，只把同一个股票的连续观察转换为可解释标签。15秒阈值是示例的本地规则，不是服务标准。

```python
from datetime import datetime
from zoneinfo import ZoneInfo

class Observer:
    def __init__(self):
        self.last = {}

    def add(self, symbol, timestamp_ms, price, now_ms, session, rtt_ms):
        if (not isinstance(timestamp_ms, int) or isinstance(timestamp_ms, bool)
                or timestamp_ms <= 0):
            raise ValueError("时间标签必须为毫秒整数")
        previous = self.last.get(symbol)
        age = now_ms - timestamp_ms
        if previous is None:
            progress = "首条"
        elif timestamp_ms > previous[0]:
            progress = "前进"
        elif timestamp_ms == previous[0]:
            progress = "相同"
        else:
            progress = "回退"
        if age < -1000:
            verdict = "核对钟差或契约"
        elif progress == "回退":
            verdict = "时间标签回退"
        elif not session:
            verdict = "时段外单独解释"
        elif age > 15000:
            verdict = "超过本地年龄阈值"
        else:
            verdict = "在本地年龄阈值内"
        if age >= -1000 and progress != "回退":
            self.last[symbol] = (timestamp_ms, price)
        return {"symbol": symbol, "price": price, "tag_progress": progress,
                "same_price": previous is not None and previous[1] == price,
                "age_ms": age, "call_rtt_ms": rtt_ms, "verdict": verdict,
                "tag_time": datetime.fromtimestamp(timestamp_ms / 1000,
                    ZoneInfo("Asia/Shanghai")).isoformat()}

observer = Observer()
t = 1796112000000
cases = [(t, t + 1000, True, 80), (t + 3000, t + 4000, True, 60),
         (t + 3000, t + 30000, True, 20), (t + 3000, t + 30000, False, 20)]
results = [observer.add("600519.SH", tag, 100.0, now, session, rtt)
           for tag, now, session, rtt in cases]
assert results[1]["same_price"] and results[1]["tag_progress"] == "前进"
assert results[2]["verdict"] == "超过本地年龄阈值"
assert results[3]["verdict"] == "时段外单独解释"
for result in results:
    print(result)
```

第三行设定的调用比前两行快，但记录更旧。这个反例恰好说明，展示一个请求耗时数字无法替代数据验收。第二行同价却推进了标签，也说明价格不动本身不是缓存故障的证据。

##### 4. 轮询间隔不是供应方刷新间隔

你的程序每秒请求一次，只能说明客户端的采样安排。资料中的近似刷新描述即使存在，也不自动成为端到端时效承诺；并且更新节奏、账号权限、市场时段与响应内容仍需分别核实。

如果希望观察真实运行，应保存一段连续记录，同时记录失败和没有推进的次数，而不是只截取最快的一次。别忘了SDK可能有重试，应用测到的耗时会包含这些等待；也别让本地缓存返回被误标成新的网络请求。

正式的盘中规则还需要可靠交易日历和开闭市判断。午休或节假日不应机械套用“几秒不动即故障”。示例故意把时段作为输入，表示它必须由调用者提供可信依据，不能靠电脑上的星期数字猜测。

##### 5. FAQ：常见问题

**Q：1. 时间戳推进，是否证明价格来自刚发生的一笔交易？**

**A：** 不足以证明。它首先是接口提供的时间标签，是否对应交易所事件、取数批次或其他时点，需要另查字段定义；不要自行升级其含义。

**Q：2. 本地时间不准时，还能计算行情年龄吗？**

**A：** 可以得到一个带钟差的观察值，但结论要保留这一限制。出现明显负年龄或跳变时，先排查时钟与单位，不强行裁成漂亮的0。

**Q：3. 文章里的15秒可以直接当报警阈值吗？**

**A：** 它只是合成示例的选择。实际阈值取决于任务需要、时段、时钟可信度和数据说明，不构成产品保证，也不是一次性能实测。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

##### 6. 小结

观察表应该允许你说“调用很快，但这条记录按本地时钟看比较旧”，也应该允许“价格没变，但标签更新了”。把这两句话说清，比直接给数据贴“实时”标签更有用。

##### 7. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

### 第2篇 · 15:00

<!-- article:2026-12-17_1500_C_csdn -->
#### CSDN

来源：Sheet2 第198行｜从 Tushare 的按日期取截面迁移：怎样还原同一天的 30 只 A 股收盘价？

标题：把逐股日线还原成同日截面：30只研究名单的目标日验收

摘要：将固定研究名单按明确毫秒窗口批量查询日线，逐股核对目标交易日、重复日期与缺失记录，输出有效截面和失败清单，不用最新快照或前值填充代替历史收盘。

正文：

**一句话回答：** 固定30只研究股票的名单，用相同日线、复权与目标日窗口请求，再逐股验收该交易日是否恰好一条；缺日和缺标的不前填，失败清单与有效截面一起输出。

##### 1. 按标的取历史，不等于按日期取完整市场

从按日期取多股数据的工作方式迁移时，最容易遗漏的是目标交易日。某只股票只返回前一日数据，如果直接取最后一行，就会把不同日期的价格混成看似完整的截面。

这里的分母是一份用户自有、固定版本的30只股票研究名单。它不代表当时指数成分，也不是全部上市股票；用今天的`CN_Stock`快照不能得到历史点时股票池，更不能把最新价当成历史收盘价。

QuantDash SDK 0.1.0的`klines.batch`支持周期、数量、起止毫秒与复权参数。本文采用原始列式字典返回，直接核对`timestamp`和`close`数组，避免把DataFrame转换中的显示便利误作日期验收。

##### 2. 把目标日变成明确的毫秒窗口

以已结束的`2026-12-01`为例，上海时区当天00:00到次日00:00减1毫秒构成请求窗口。这个窗口不是“保证交易”的声明；目标日是否交易，应来自可靠日历，某股是否有数据还要实际核对。

请求显式设`period="1d"`、`adjust="none"`，避免客户端默认复权进入比较。`count`只能约束请求数量，不能让缺失日期自动出现；返回数量少于预期时要保留真实状态。

| 问题 | 状态 | 处理 |
| --- | --- | --- |
| 字典没有请求标的 | `missing_symbol` | 进入失败清单 |
| 标的存在但没有目标日 | `missing_target_date` | 不取上一日代替 |
| 目标日出现两条 | `duplicate_target_date` | 不静默保留最后一条 |
| 数组长度或价格非法 | `invalid_contract` | 不进入截面计算 |
| 其他日期也被返回 | 独立记录范围问题 | 不靠切最后一行掩盖 |

##### 3. 完整验收器与合成样例

以下程序只使用手写响应演示沪、深、京三个标识；它不会发请求，也不证明账户覆盖这三个市场。真实30只名单沿用同一个函数，不扩大成历史全市场接口。

```python
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from math import isfinite

TZ = ZoneInfo("Asia/Shanghai")

def bounds(target):
    day = date.fromisoformat(target)
    start = datetime.combine(day, time.min, tzinfo=TZ)
    return int(start.timestamp() * 1000), int((start + timedelta(days=1)).timestamp() * 1000) - 1

def validate_snapshot(symbols, raw, target):
    if len(set(symbols)) != len(symbols) or not symbols:
        raise ValueError("研究名单为空或重复")
    accepted, failed = [], []
    start, stop = bounds(target)
    for symbol in symbols:
        if symbol not in raw:
            failed.append({"symbol": symbol, "state": "missing_symbol"})
            continue
        data = raw[symbol]
        ts, close = data.get("timestamp"), data.get("close")
        if not isinstance(ts, list) or not isinstance(close, list) or len(ts) != len(close):
            failed.append({"symbol": symbol, "state": "invalid_contract"})
            continue
        if any(isinstance(x, bool) or not isinstance(x, int) or x <= 0 for x in ts):
            failed.append({"symbol": symbol, "state": "invalid_timestamp"})
            continue
        positions = [i for i, stamp in enumerate(ts)
                     if datetime.fromtimestamp(stamp / 1000, TZ).date().isoformat() == target]
        if len(positions) != 1:
            failed.append({"symbol": symbol, "state": "missing_target_date" if not positions
                           else "duplicate_target_date"})
            continue
        if any(not start <= stamp <= stop for stamp in ts):
            failed.append({"symbol": symbol, "state": "outside_requested_window"})
            continue
        value = close[positions[0]]
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not isfinite(value) or value <= 0):
            failed.append({"symbol": symbol, "state": "invalid_close"})
            continue
        accepted.append({"symbol": symbol, "trade_date": target, "close": value,
                         "period": "1d", "adjust": "none"})
    return accepted, failed

target = "2026-12-01"
start, stop = bounds(target)
watch = ["600519.SH", "000001.SZ", "920002.BJ"]
fixture = {
    watch[0]: {"timestamp": [start + 3600000], "close": [100.0]},
    watch[1]: {"timestamp": [start - 86400000], "close": [10.0]},
}
good, bad = validate_snapshot(watch, fixture, target)
assert len(good) == 1 and len(bad) == 2
assert {x["state"] for x in bad} == {"missing_target_date", "missing_symbol"}
duplicated = {watch[0]: {"timestamp": [start, start + 1], "close": [100.0, 100.0]}}
assert validate_snapshot([watch[0]], duplicated, target)[1][0]["state"] == "duplicate_target_date"
print(good, bad)
```

如果返回其他日期，这个版本采用严格拒绝整股的策略。业务也可以在保留完整范围异常报告后只提取目标日，但必须是明确规则，不能把切片之后的干净表当成服务器没有返回过异常日期。

##### 4. 接到30只名单的查询层

准备一个UTF-8文件，每行一个完整股票标识，来源与版本由研究者自己维护。下面是独立入口函数；它不内置一个虚构的30只历史成分名单，调用前必须具备相应账户权限。

```python
from pathlib import Path
import json
from quantdash import QuantDash

def fetch_research_day(path, target):
    symbols = [s.strip() for s in Path(path).read_text(encoding="utf-8").splitlines() if s.strip()]
    if len(symbols) != 30 or len(set(symbols)) != 30:
        raise ValueError("需提供30个不同的明确研究标的")
    start, stop = bounds(target)
    with QuantDash(max_retries=0) as qd:
        raw = qd.klines.batch(symbols, period="1d", count=2,
                             start_time=start, end_time=stop, adjust="none",
                             to_dataframe=False, max_workers=1, batch_size=30)
    accepted, failed = validate_snapshot(symbols, raw, target)
    result = {"target": target, "requested": len(symbols), "accepted": accepted,
              "failed": failed, "scope": "fixed_research_list"}
    Path("research-day-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    return result
# 在已有授权且已提供研究名单的环境中，再显式调用fetch_research_day。
```

批量调用整体失败时，保留真实请求错误，不把它改成30只都“没交易”。本例关闭自动重试以保持请求归因清楚；真正调度应遵守服务端规则，并对已保存失败作单独处理，不能扩大并发碰碰运气。

##### 5. FAQ：常见问题

**Q：1. 返回上一交易日价格，为什么不前值填充？**

**A：** 因为问题是目标日真实收盘截面，前填会把缺数据改写成当天价格不变。若业务需要估值延用，应输出另一种有明确标签的数据产品。

**Q：2. 30只全部通过，能证明历史全市场可查吗？**

**A：** 不能。结论只绑定这份固定研究名单、日期和参数，名单的历史代表性及账户其他范围都没有被证明。

**Q：3. 为什么请求2条而不是默认100条？**

**A：** 这里目标是明确单日，仍额外核对实际日期与唯一性。数量不是日期保证，任何返回多日或重复的情况都按合同处理，而不是靠最后一行掩盖。

##### 6. 小结

同日截面的核心不是批量返回了多少行，而是原名单中的每只股票是否恰好提供目标交易日的数据。明确窗口、不填缺日、保存失败清单，才能安全替换按日期筛选的输入。

##### 7. 参考

- [QuantDash SDK 0.1.0批量日线与毫秒窗口](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第152行｜散户为什么总是亏钱？我用 Python 模拟了 5 种典型操作，答案很残酷

标题：五种交易行为如何模拟：完整代码、复利、费用与样本边界

摘要：保留追随、换股、单股与等权、恢复等待和随机选择五类代码及复盘入口，修正每日重复交易费和持有期收益求和，按范围解释输出而不伪造散户亏损结论。

正文：

**一句话回答：** 可以用明确规则模拟追随、换股、集中持有、恢复等待与随机选择，但不同样本和执行假设不能被拼成一张“所有散户行为必然亏损”的证明。

##### 1. 先界定这是什么实验

“七亏两平一赚”不是本次样本统计，也不能作为个人投资者必然亏损的事实前提。本篇讨论五种可编程的行为模型：三次同向观察后调整持仓、五次观察后低增长换股、单股与五股等权比较、等待恢复买入收盘价，以及随机持有十个观察。

这些模型不是对所有投资者动机的判断，随机选股也不能代表所有消息决策。文章没有运行新的历史取数或回测，不预先宣布哪种模型在绝大多数区间更差。每一项都保留自己的范围、基准与限制，实际结果由明确授权下的独立运行产生。

##### 2. 数据、起始资金与基准

保留指数代理`000300.SH`、日线2000条、前复权请求和100万元名义起始资金。接口是否覆盖该标的与历史区间需要核实；2000条不等于固定年数，也不能凭请求数量宣称十年回测。

归一化净值从1开始，乘100万元仅转换金额，不改变收益率。样本应按交易日期排序、去重并验证价格正且有限；首次收益设0只表示没有前一观察可比，不意味着那天价格不变。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get(
    "000300.SH", period="1d", count=2000,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)
df["ret"] = df["close"].pct_change(fill_method=None).fillna(0)

# 基准：买入持有
df["buyhold"] = (1 + df["ret"]).cumprod()
bh_final = df["buyhold"].iloc[-1]

print(f"=== 基准：买入持有 ===")
print(f"  最终净值: {bh_final:.4f}")
print(f"  累计收益: {bh_final - 1:+.2%}")
print(f"  最大回撤: {(df['buyhold'] / df['buyhold'].cummax() - 1).min():.2%}")
print()
```



##### 3. 模型一：三次同向观察后的持仓

保留“此前连续3次正收益进入、连续3次负收益退出”的规则。当天使用的条件仅来自此前观察，净值序列保留完整日期长度，不让前3天从图上消失。情景费率0.0015只在仓位变化时扣减，不代表当前账户佣金或税费。

这是日收益乘仓位的理想化归因模型，尚未建立真实次日开盘的订单和股数账本，不应该叫作实盘可成交收益。它回答的是固定规则与相同样本基准如何不同，不能由此推断参与者“贪婪”或“恐惧”。



```python
import pandas as pd
import numpy as np

def simulate_chase_and_panic(df):
    returns = df["ret"].reset_index(drop=True)
    position, previous_position, wealth = 0, 0, 1.0
    equity = []
    for i, ret in enumerate(returns):
        if i >= 3:
            known = returns.iloc[i-3:i]
            if (known > 0).all():
                position = 1
            elif (known < 0).all():
                position = 0
        cost = abs(position - previous_position) * 0.0015
        wealth *= 1 + position * ret - cost
        equity.append(wealth)
        previous_position = position
    return pd.Series(equity, index=df["trade_date"], dtype=float)

eq1 = simulate_chase_and_panic(df)
print("追随三次同向观察的教学模型:", eq1.iloc[-1] - 1)
print("同范围最大回撤:", (eq1 / eq1.cummax().clip(lower=1) - 1).min())
```



##### 4. 模型二：五个观察不足1%就换股

保留八只研究股票、2000条前复权历史、耐心窗口5与增长阈值1%。股票集合是当前明确研究范围，不是历史点时指数成分；参与共同有效日期前先在各自完整序列计算收益，不能先对价格交集再混合不同时间跨度。

换股时才承担0.002的情景成本，持仓每天不会重复扣一次换股费。例子保留随机种子42以便复核，选到的新股票从下一观察开始参与，不能反过来吃到触发换股当天才观察到的收益。末尾已决定但还未进入下一观察的操作，也不应计为已成交。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

stock_pool = ["600519.SH", "000001.SZ", "601318.SH", "300750.SZ",
              "002594.SZ", "000858.SZ", "600036.SH", "000333.SZ"]

klines = qd.klines.batch(
    stock_pool, period="1d", count=2000,
    adjust="forward", to_dataframe=True,
)

# 准备收益率矩阵
returns_dict = {}
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").set_index("trade_date")
    returns_dict[sym] = kdf["close"].pct_change(fill_method=None)

returns_df = pd.DataFrame(returns_dict).dropna()

def simulate_frequent_switch(returns_df: pd.DataFrame, patience_days: int = 5) -> pd.Series:
    rng = np.random.default_rng(42)
    symbols = returns_df.columns.tolist()
    if len(symbols) < 2 or returns_df.empty:
        raise ValueError("换股实验至少需要两股和有效观察")
    current_stock = rng.choice(symbols)
    hold_days = 0
    equity = [1.0]
    next_cost = 0.002

    for i in range(len(returns_df)):
        ret = returns_df[current_stock].iloc[i]
        equity.append(equity[-1] * (1 + ret - next_cost))
        next_cost = 0.0  # 持有不重复收费，下一次真实换股才设置情景费用。

        hold_days += 1

        if hold_days >= patience_days:
            cum_ret = equity[-1] / equity[-patience_days - 1] - 1 if len(equity) > patience_days else 0
            if cum_ret < 0.01:  # 5天涨不到1%就换
                other_stocks = [s for s in symbols if s != current_stock]
                current_stock = rng.choice(other_stocks)
                next_cost = 0.002
                hold_days = 0

    return pd.Series(equity, dtype=float)

eq2 = simulate_frequent_switch(returns_df, patience_days=5)
eq_hold = (1 + returns_df.mean(axis=1)).cumprod()  # 基准：等权持有所有

print(f"模式二：频繁换股（5天不涨就换）")
print(f"  最终净值: {eq2.iloc[-1]:.4f}")
print(f"  累计收益: {eq2.iloc[-1] - 1:+.2%}")
print(f"  等权持有: {eq_hold.iloc[-1] - 1:+.2%}")
print()
```



这项模型的收益与八股共同范围的基准比较，不应直接拿另一份指数的不同日期结果来下结论。源数据缺失导致共同范围改变时，应该报告排除日期和名单；不要因为曲线有数值就忽略样本选择。

##### 5. 模型三：单股与五股每日等权

保留五只股票、每股单独净值与回撤，以及每日等权收益的组合基准。每天对收益取平均，实际代表理想化每日再平衡，不能叫“买入后不再调整”的持有；若评估真实再平衡成本，还需加入相应交易和现金规则。

分散不保证收益更高或回撤必然最低。相关资产仍可能一起下跌，应以同范围实际曲线比较。回撤50%需要随后上涨100%才恢复，是算术关系，不是某只股票真实经历，也不提供固定仓位建议。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

stock_pool = ["600519.SH", "000001.SZ", "601318.SH", "300750.SZ", "002594.SZ"]

klines = qd.klines.batch(
    stock_pool, period="1d", count=2000,
    adjust="forward", to_dataframe=True,
)

returns_dict = {}
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").set_index("trade_date")
    returns_dict[sym] = kdf["close"].pct_change(fill_method=None)
returns_df = pd.DataFrame(returns_dict).dropna()

print("模式三：全仓单吊 vs 分散持有")
print()

for sym in stock_pool:
    single_eq = (1 + returns_df[sym]).cumprod()
    max_dd = (single_eq / single_eq.cummax() - 1).min()
    print(f"  全仓 {sym}: 收益{single_eq.iloc[-1]-1:+.2%}  最大回撤{max_dd:.2%}")

# 等权分散
equal_ret = returns_df.mean(axis=1)
equal_eq = (1 + equal_ret).cumprod()
equal_dd = (equal_eq / equal_eq.cummax() - 1).min()
print(f"\n  五股每日等权再平衡基准（未计成本）: 收益{equal_eq.iloc[-1]-1:+.2%}  最大回撤{equal_dd:.2%}")
```



##### 6. 模型四：恢复到买入收盘价需要多少观察

每5个观察采样一个买入点，往后查找第一次收盘价不低于进入价的位置。返回的是交易观察数，不能直接当自然日；没有恢复的样本属于截至样本末端仍未观察到事件，即右删失，不代表永远不会恢复。

恢复后的平均等待只对已恢复样本成立，不能代表全部买入点。应同时保存未恢复数量、各点可观察剩余长度、样本截止日期与最低相对价格。价格回到原值也没有计入费用、分红或机会成本。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

df = qd.klines.get(
    "000001.SZ", period="1d", count=5000,
    adjust="forward", to_dataframe=True,
)
df = df.sort_values("trade_date").reset_index(drop=True)

# 模拟：在每一交易观察买入，计算需要多少交易观察才能回本
recovery_days = []

for buy_idx in range(0, len(df) - 1, 5):  # 每5交易观察采样一次
    buy_price = df["close"].iloc[buy_idx]
    recovered = False

    for future_idx in range(buy_idx + 1, len(df)):
        if df["close"].iloc[future_idx] >= buy_price:
            days = future_idx - buy_idx
            recovery_days.append({
                "buy_date": df["trade_date"].iloc[buy_idx],
                "buy_price": buy_price,
                "recovery_days": days,
                "max_drawdown": (df["close"].iloc[buy_idx:future_idx+1].min() / buy_price - 1),
            })
            recovered = True
            break

    if not recovered:
        recovery_days.append({
            "buy_date": df["trade_date"].iloc[buy_idx],
            "buy_price": buy_price,
            "recovery_days": None,
            "max_drawdown": (df["close"].iloc[buy_idx:].min() / buy_price - 1),
        })

rec_df = pd.DataFrame(recovery_days)

recovered = rec_df[rec_df["recovery_days"].notna()]
not_recovered = rec_df[rec_df["recovery_days"].isna()]

print(f"模式四：死扛不止损（000001.SZ）")
print(f"  采样买入点: {len(rec_df)} 个")
print(f"  样本截止前达到买入收盘价比例: {(len(recovered)/len(rec_df) if len(rec_df) else float("nan")):.1%}")
print(f"  样本截止时仍未观察到恢复: {len(not_recovered)} 个买入点")
print()
if len(recovered) > 0:
    print(f"  回本交易观察数统计（已回本的）:")
    print(f"    平均: {recovered['recovery_days'].mean():.0f} 交易观察")
    print(f"    中位数: {recovered['recovery_days'].median():.0f} 交易观察")
    print(f"    最长: {recovered['recovery_days'].max():.0f} 交易观察")
    print(f"    90分位: {recovered['recovery_days'].quantile(0.9):.0f} 交易观察")
print()
print(f"  套牢期间最大浮亏:")
print(f"    平均: {rec_df['max_drawdown'].mean():.1%}")
print(f"    最惨: {rec_df['max_drawdown'].min():.1%}")
```



如果要分析自然日，可以用真实交易日期相减，不能简单把20个交易观察叫作20天。比较不同买入时点还要注意，越靠近样本末端，观察恢复的机会越短；未经删失分析的平均数不宜做强结论。

##### 7. 模型五：零信息随机选择的分布

保留15只研究股票、十观察持有、1000次模拟和0.003每段情景成本。随机是一个零信息对照，不等同于真实消息的质量，也不能通过它判定所有“听消息”行为的期望。固定随机种子只是复现随机抽样，不证明统计结论。

持有期收益必须使用`prod(1+r)-1`，不能把多个日收益直接相加。只计完整十观察段，尾部不足一段的部分应明确排除；模拟收益仍受样本股票、共同日期、再平衡与成本假设影响。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

stock_pool = [
    "600519.SH", "000001.SZ", "601318.SH", "300750.SZ", "002594.SZ",
    "000858.SZ", "600036.SH", "000333.SZ", "601012.SH", "600276.SH",
    "002415.SZ", "300059.SZ", "600809.SH", "000651.SZ", "300124.SZ",
]

klines = qd.klines.batch(
    stock_pool, period="1d", count=2000,
    adjust="forward", to_dataframe=True,
)

returns_dict = {}
for sym, kdf in klines.items():
    kdf = kdf.sort_values("trade_date").set_index("trade_date")
    returns_dict[sym] = kdf["close"].pct_change(fill_method=None)
returns_df = pd.DataFrame(returns_dict).dropna()

def simulate_random_tips(returns_df, hold_days=10, n_simulations=1000):
    """模拟 1000 次零信息随机选择操作，看平均结果"""
    symbols = returns_df.columns.tolist()
    final_returns = []
    rng = np.random.default_rng(42)

    for _ in range(n_simulations):
        equity = 1.0
        i = 0
        while i + hold_days <= len(returns_df):
            stock = rng.choice(symbols)
            period_ret = (1 + returns_df[stock].iloc[i:i+hold_days]).prod() - 1
            cost = 0.003  # 买卖各一次
            equity *= (1 + period_ret - cost)
            i += hold_days
        final_returns.append(equity - 1)

    return final_returns

rng = np.random.default_rng(42)
sim_results = simulate_random_tips(returns_df, hold_days=10, n_simulations=1000)
sim_series = pd.Series(sim_results)

# 同期基准
buyhold_ret = (1 + returns_df.mean(axis=1)).cumprod().iloc[-1] - 1

print(f"模式五：零信息随机对照（1000 次模拟）")
print(f"  平均收益:   {sim_series.mean():+.2%}")
print(f"  中位数收益: {sim_series.median():+.2%}")
print(f"  胜率:       {(sim_series > 0).mean():.1%}")
print(f"  最好情况:   {sim_series.max():+.2%}")
print(f"  最差情况:   {sim_series.min():+.2%}")
print(f"  等权持有基准: {buyhold_ret:+.2%}")
print()
print(f"  正收益模拟路径: {(sim_series > 0).sum()}/1000")
print(f"  跑赢基准的: {(sim_series > buyhold_ret).sum()}/1000")
```



均值、中位数、最好最差和正收益比例都可以作为分布描述，但不能只挑一个碰巧最好的路径讲故事。与等权基准比较时应使用完全相同范围与费用假设；一份有随机换仓费、另一份无再平衡费用的结果，差异不只来自选股方法。

##### 8. 五项结果如何放在同一报告

不是每个实验都输出可串联的策略曲线。恢复等待是时长分析，随机模型输出的是1000次分布，不能把它们和单次收益不加区分地排序。下面明确范围与空项，缺少定义的指标保持空白。



```python
def curve_metrics(curve):
    values = pd.Series(curve, dtype=float)
    if values.empty:
        return {"return": None, "drawdown": None}
    peak = values.cummax().clip(lower=1)
    return {"return": values.iloc[-1] - 1, "drawdown": (values / peak - 1).min()}

comparison = [
    {"experiment": "三观察同向", "scope": "指数代理", **curve_metrics(eq1)},
    {"experiment": "五观察低增长换股", "scope": "八股共同有效日期", **curve_metrics(eq2)},
    {"experiment": "每日等权", "scope": "五股共同有效日期", **curve_metrics(equal_eq)},
    {"experiment": "恢复等待", "scope": "单股采样，含右删失", "return": None, "drawdown": None},
    {"experiment": "随机十观察持有", "scope": "十五股随机分布", "return": sim_series.mean(), "drawdown": None},
]
print(pd.DataFrame(comparison).to_string(index=False))
print("注意：范围、频率和分析对象不同，不按此表作策略优劣排名。")
```



| 实验 | 可以比较的内容 | 需要保留的限制 |
| --- | --- | --- |
| 三观察同向 | 同指数与同日期的规则归因 | 并非真实订单执行 |
| 五观察换股 | 同八股范围、同费用的对照 | 随机路径与换股成本 |
| 五股等权 | 同五股范围的风险分布 | 每日再平衡假设 |
| 恢复等待 | 已恢复与删失状态、等待分布 | 观察长度不相同 |
| 随机选择 | 多次模拟分布及同范围基准 | 不等同真实消息策略 |

##### 9. 用已有交易记录做事后对照

可以把自己的已授权记录作为输入，但收盘价区间收益不是实际成交收益：成交价、数量、费用和现金流缺一不可。两个示例日期只是格式夹具，若不在交易日或请求区间没有唯一记录，应明确报告，而不是静默跳过或找最近一天代替。

比较“卖出时”和“延至本次样本末端”属于事后反事实，不代表当时应该做什么。观察截止必须预先固定，不能看到后续价格才挑最有利的卖点，也不能仅凭某次后续涨幅评价一次交易决定正确与否。



```python
# 把你过去的交易记录整理成列表
my_trades = [
    {"symbol": "600519.SH", "buy_date": "2024-01-15", "sell_date": "2024-03-10"},
    {"symbol": "300750.SZ", "buy_date": "2024-02-20", "sell_date": "2024-04-05"},

]

# 拉数据，算每笔交易的实际收益，再算如果不卖会怎样
from quantdash import QuantDash
qd = QuantDash()

for trade in my_trades:
    df = qd.klines.get(
        trade["symbol"], period="1d", count=500,
        adjust="forward", to_dataframe=True,
    )
    df = df.sort_values("trade_date").reset_index(drop=True)
    df["trade_date"] = df["trade_date"].astype(str)

    buy_row = df[df["trade_date"] == trade["buy_date"]]
    sell_row = df[df["trade_date"] == trade["sell_date"]]
    latest = df.iloc[-1]

    if len(buy_row) != 1 or len(sell_row) != 1:
        print(trade["symbol"], "日期未唯一命中，不能生成成交结论")
        continue

    actual_ret = sell_row["close"].values[0] / buy_row["close"].values[0] - 1
    if_held_ret = latest["close"] / buy_row["close"].values[0] - 1

    print(f"{trade['symbol']}: 收盘价区间代理{actual_ret:+.2%}  延至本次样本末端{if_held_ret:+.2%}  "
          f"{'事后差额为正' if if_held_ret > actual_ret else '事后差额非正'}")
```



真实复盘应额外读取成交账本和现金流，用相同日期、复权与持仓变化解释结果；若采用公司行为调整序列，保留版本与时点，不能把不同版本价格混作同一笔实际交易。

##### 10. 怎样设计更可复核的后续实验

不要由示例直接生成“每股不超过30%”或“亏8%必须卖”等行动规则。可以把持有期、换股阈值、集中度和费用作为预先声明的研究参数，做敏感性与样本外分析；每次变更记录试验数量，不只保留最满意的曲线。

起始资金相同也不保证不同实验可比。股票范围、日期、成本、执行模型、基准与公司行为必须一致，才能把差异归因到研究的行为规则。若条件不同，报告应写不同，不要用一个统一收益排名掩盖。

##### 11. 补充排查

**1. 随机模型亏损，是否证明所有消息交易都亏损？**

不能。随机只是明确定义的零信息对照，真实消息机制、可得时间和样本选择未被这个模型表示。结论只能限于这组条件。

**2. 为什么换股成本不每天扣？**

交易费用应对应实际模型中的交易事件，持有不等于每日又买卖一次。若设置每日费用，必须是另一种有明确依据的费用合同，不能冒充换股成本。

**3. 没等到回本，能直接记作永久失败吗？**

不能。样本在某个时点结束，之后发生什么未知。未观察到恢复应保留删失状态，而不是将其等待时间填0或当作永远无法恢复。

##### 12. 小结

五种行为模型可以帮助你把模糊操作写成可检验规则，但不能替你断言所有人的盈亏原因。固定范围、正确复利、交易事件费用与删失说明，才是比较结果之前必须完成的工作。

##### 13. 参考

- [QuantDash SDK 0.1.0历史日线与批量接口](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第198行｜从 Tushare 的按日期取截面迁移：怎样还原同一天的 30 只 A 股收盘价？

标题：把30只股票的最后一行拼起来，为什么不一定是同一天的收盘价？

摘要：解释逐标的历史查询与按日截面的区别，用合成缺日、重复日及错日期记录建立验收条件，保留固定研究名单分母，不用当前股票池代替历史范围。

正文：

**一句话回答：** 每只股票“最后一行”的日期可能不同；同日截面需要逐只证明目标交易日存在且唯一，不能靠取尾行或前值填充拼出表面完整的名单。

##### 1. 表格齐了，观察时点却没有齐

原来的脚本按某一天得到一批股票数据，换成逐股历史后，很容易对每只股票调用`tail(1)`。其中一只没有目标日记录，便会带着前一天的收盘价进入同一张表。最终30行都在，日期混合的问题却被藏了起来。

这个错误会让排序、横向比较和行业汇总失去共同观察时点。若再前填，缺记录还会变成“当天价格没有变化”。因此，应先承认一个事实：批量查询是请求组织方式，不是历史截面正确性的保证。

这里讨论的是你明确定义的30只股票研究名单，不把当前`CN_Stock`快照叫作历史全市场，也不声称它等于某个指数在当时的成分。名单来源和版本应该保留在最终报告中。

##### 2. 三个条件比“返回30条”更重要

第一，标的身份与原名单一一对应，缺成员不能从分母中消失。第二，每只股票在目标交易日恰好一条有效记录。第三，周期、复权和日期解释必须统一，而不是让默认参数替你决定。

QuantDash SDK 0.1.0的`klines.batch`有`period`、`start_time`、`end_time`、`adjust`与原始字典返回选项。请求可以显式设置`1d`和`none`，时间使用毫秒；真正是否返回了目标日，仍要检查实际内容。

| 看见的情况 | 本例给出的结论 |
| --- | --- |
| 没有请求股票的条目 | 缺标的 |
| 有该股，但日期是前一天 | 缺目标日 |
| 同一天出现两条 | 日期不唯一 |
| 只有一条目标日，但价格非法 | 字段不合格 |
| 一条正确目标日记录 | 该股在本地规则下通过 |

##### 3. 一个读者可以核对的离线小实验

示例中的三只股票、价格和日期是合成数据，重点是复核日期规则。完整30只名单使用同一方法，不需要改变验收定义。这里故意不访问网络，也不会生成虚构的接口执行结果。

```python
from datetime import datetime
from zoneinfo import ZoneInfo
from math import isfinite

SH = ZoneInfo("Asia/Shanghai")
DAY = "2026-12-01"

def local_date(stamp):
    if isinstance(stamp, bool) or not isinstance(stamp, int) or stamp <= 0:
        raise ValueError("毫秒时间戳不合要求")
    return datetime.fromtimestamp(stamp / 1000, SH).date().isoformat()

def extract_one(symbol, payload, target):
    if payload is None:
        return None, "missing_symbol"
    times, prices = payload.get("timestamp"), payload.get("close")
    if not isinstance(times, list) or not isinstance(prices, list) or len(times) != len(prices):
        return None, "invalid_arrays"
    dates = [local_date(value) for value in times]
    matches = [i for i, value in enumerate(dates) if value == target]
    if len(matches) != 1:
        return None, "missing_target" if not matches else "duplicate_target"
    if any(value != target for value in dates):
        return None, "outside_single_day_query"
    price = prices[matches[0]]
    if (not isinstance(price, (int, float)) or isinstance(price, bool)
            or not isfinite(price) or price <= 0):
        return None, "invalid_price"
    return {"symbol": symbol, "date": target, "close": price}, None

stamp = int(datetime(2026, 12, 1, 15, tzinfo=SH).timestamp() * 1000)
watch = ["600519.SH", "000001.SZ", "920002.BJ"]
raw = {watch[0]: {"timestamp": [stamp], "close": [100]},
       watch[1]: {"timestamp": [stamp - 86400000], "close": [10]}}
rows, failures = [], []
for symbol in watch:
    row, reason = extract_one(symbol, raw.get(symbol), DAY)
    if reason:
        failures.append({"symbol": symbol, "reason": reason})
    else:
        rows.append(row)
assert len(rows) == 1 and len(failures) == 2
bad = {"timestamp": [stamp, stamp], "close": [100, 101]}
assert extract_one(watch[0], bad, DAY)[1] == "duplicate_target"
print("原始名单数:", len(watch), "通过:", rows, "未通过:", failures)
```

这里不会因为第二只股票有旧价格，就把旧价格拿来充数；第三只完全没有返回，也仍在失败名单里。不同失败保留不同原因，下一次排查才知道应该找请求范围、字段还是目标日期。

##### 4. 真正取30只时怎样保持同一观察日

先保存一份去重后的完整代码文件，精确到市场后缀，并记录它只是研究名单。目标日应来自可靠交易日历，且是已经结束的日期。按上海时区构造当天00:00到次日00:00减1毫秒窗口，再对同一组参数调用`klines.batch`。

拿到数据后，不论返回数量看起来多齐全，都使用逐股验收器。批量请求失败应保留实际错误，不能改成“这些股票当天都没有行情”。若部分股票通过而你仍选择继续研究，应将实际覆盖数和失败清单同时展示。

SDK能组织批量请求，不代表账号一定能查这些股票或这个区间，也不代表历史名单天然正确。不要把当前股票池当过去的点时范围，尤其不要在研究退市、成分变化时忽略这一层偏差。

##### 5. FAQ：常见问题

**Q：1. 缺一天但前一天价格可用，为什么不能先补上？**

**A：** 可以另做明确标注的估值延用表，但那不是目标日真实收盘截面。两种数据产品要分开，不能让前填结果保留原来的名称。

**Q：2. 多传一个count就能保证目标日吗？**

**A：** 不能。数量参数不能替代窗口和日期验收，最后一条也不保证属于目标日。原始时间戳和唯一性仍应保留检查。

**Q：3. 30只全通过后，能直接当历史市场样本吗？**

**A：** 只能当这份名单的有效截面。它是否具备代表性、是否使用未来成分以及是否漏掉退市股票，需要另一个研究范围证明。

##### 6. 小结

名单有30个成员，不代表表里30个尾行属于同一天。把日期验收放在拼表之前，明确什么缺失、什么重复，才不会让“完整表格”掩盖不一致的观察时点。

##### 7. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-17_1300_D_csdn -->
#### CSDN

来源：Sheet2 第195行｜零成交和缺字段不是一回事：给 A 股行情表加一列数据可信度

标题：零成交、缺字段和旧快照：给行情输入加一份可解释的质量报告

摘要：保留原始字段，用明确状态区分缺失、空值、非法数、零值和时间过旧；对快照核心字段与可选扩展字段分别验收，不用统一补零掩盖问题。

正文：

**一句话回答：** 先确认标的与时间，再分别解析字段的缺失、空值、非法值和有效零值；质量报告保留原值和原因，不把零成交当停牌，也不对未知单位自动换算。

##### 1. 同样显示0，背后可能是四种输入

行情表中的`0`可能是真实返回的零成交，也可能是`None`被填零、字段没返回被补零，或一个无法解析的字符串在清洗时变成0。后面三种情况一旦混进筛选器，程序就无法区分市场观察与数据处理产物。

本文以QuantDash快照字段为输入，使用`volume`、`last_price`、`timestamp`以及可选的`ext.turnover_rate`。SDK 0.1.0的模型把换手率放在可选扩展中；转DataFrame时使用`ext.`前缀，且空的可选扩展值不一定生成列。因此，检查一整列是否存在和检查某一行是否缺值都很必要。

成交量字段的存在并不能证明所有市场计量单位一致。本文只检查有限数值、符号与缺失状态，不把股换成手，也不将原始量额与其他来源直接比较。零成交本身不足以证明停牌，相关状态还需要独立资料。

##### 2. 先确定每个字段的角色

| 字段 | 在本例中的规则 | 缺少时如何处理 |
| --- | --- | --- |
| `symbol` | 非空、与预期标的一致 | 整条不能用于该标的 |
| `timestamp` | 正整数毫秒，年龄不过本地阈值 | 时间可信度未通过 |
| `last_price` | 有限且严格大于0 | 不进入价格计算 |
| `volume` | 有限且不小于0 | 不能做成交量判断 |
| `ext.turnover_rate` | 可选有限非负值 | 报可选字段缺失，不编造0 |

字段规则不能一概而论。价格为0与成交量为0在本地合同下有不同含义；换手率缺失也不一定需要拒绝只依赖价格的任务。最好根据任务的必需字段生成通过结论，而不是所有列共用一条`dropna`或`fillna(0)`。

##### 3. 完整的离线解析示例

以下程序使用一个唯一哨兵区分“键不存在”与“键存在但为null”，还拒绝Python布尔值，因为`True`虽然可被当成整数1，却不是合法的价格或成交量。示例只处理合成记录，不访问接口。

```python
import math

MISSING = object()

def parse_number(value, allow_zero):
    if value is MISSING:
        return {"state": "missing", "value": None}
    if value is None:
        return {"state": "null", "value": None}
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return {"state": "invalid_type", "value": None}
    if not math.isfinite(value):
        return {"state": "not_finite", "value": None}
    if value < 0 or (value == 0 and not allow_zero):
        return {"state": "outside_local_contract", "value": None}
    return {"state": "valid_zero" if value == 0 else "valid", "value": value}

def inspect(row, expected, observed_ms, max_age_ms=15000):
    issues = []
    if row.get("symbol") != expected:
        issues.append("symbol_mismatch")
    ts = row.get("timestamp")
    if isinstance(ts, bool) or not isinstance(ts, int) or ts <= 0:
        time_state = "invalid_timestamp"
    else:
        age = observed_ms - ts
        time_state = ("future_clock" if age < -1000 else
                      "stale" if age > max_age_ms else "within_age_rule")
    if time_state != "within_age_rule":
        issues.append(time_state)
    ext = row.get("ext", MISSING)
    turnover = ext.get("turnover_rate", MISSING) if isinstance(ext, dict) else MISSING
    fields = {
        "last_price": parse_number(row.get("last_price", MISSING), False),
        "volume": parse_number(row.get("volume", MISSING), True),
        "turnover_rate": parse_number(turnover, True),
    }
    valid_states = {"valid", "valid_zero"}
    for name in ("last_price", "volume"):
        if fields[name]["state"] not in valid_states:
            issues.append(name + ":" + fields[name]["state"])
    return {"raw": dict(row), "fields": fields, "time_state": time_state,
            "required_fields_ok": not issues, "issues": issues}

t = 1796112000000
base = {"symbol": "600519.SH", "timestamp": t, "last_price": 100.0, "volume": 0}
zero = inspect(base, base["symbol"], t + 1000)
missing = inspect({k: v for k, v in base.items() if k != "volume"}, base["symbol"], t + 1000)
stale = inspect(base, base["symbol"], t + 30000)
bad = inspect({**base, "volume": float("nan")}, base["symbol"], t + 1000)
assert zero["required_fields_ok"] and zero["fields"]["volume"]["state"] == "valid_zero"
assert zero["fields"]["turnover_rate"]["state"] == "missing"
assert not missing["required_fields_ok"] and not stale["required_fields_ok"]
assert bad["fields"]["volume"]["state"] == "not_finite"
for result in (zero, missing, stale, bad):
    print(result["time_state"], result["fields"], result["issues"])
```

报告有意保留`raw`，便于复查。展示时可以把“缺字段”显示成短横线，但存储时不能把它写回数值0。对于非有限值，后续导出JSON也应采用合法的空值及独立错误状态，不能将`NaN`当作跨系统通用数字。

##### 4. 把质量要求交给具体任务

一个只按价格变化展示的观察表，可以允许换手率为空；一个以换手率筛选的程序则不能。可以从同一份字段报告派生两份任务结论，避免为了方便展示而删除其他任务需要的缺失证据。

类似地，休市时的旧快照与盘中超龄记录应在更上一层区分。本例使用的是明确传入的观察时间与本地阈值，没有声称已接入交易日历。15秒仅为演示规则，不是官方更新保证，也不能从记录超龄直接归因为供应商异常。

连接真实SDK时，建议先保留字典列表的原始`ext`，再决定是否转成表。若直接使用DataFrame，应使用`ext.turnover_rate`这一实际展开列名，并处理整列不存在的情况；不能假设所有市场都提供相同扩展字段。

##### 5. FAQ：常见问题

**Q：1. 成交量为0时，这条记录应该删掉吗？**

**A：** 不应仅因0就删除。先验证标的、时间和数值合同，再依据具体任务解释。它不自动说明停牌，也不代表无效字段。

**Q：2. 为什么字符串“0”和数字0不一起接受？**

**A：** 本例采用明确的数值合同，字符串单独报类型问题。若实际来源契约允许数字字符串，可以增加显式转换步骤，但保留转换前原值，并拒绝空串和任意猜测。

**Q：3. 缺少换手率，会不会连价格观察也失败？**

**A：** 取决于任务依赖。可选字段缺失应显示出来，但不能替不依赖它的任务制造假故障；依赖换手率的筛选则必须等待有效值，不能补零通过。

##### 6. 小结

数据可信度不是给整张表贴一个分数，而是保留每个字段的原始状态、时间条件及任务依赖。零值可以合法，缺失需要解释；将二者分开，才能避免清洗过程制造行情事实。

##### 7. 参考

- [QuantDash SDK 0.1.0字段模型与DataFrame转换](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-17_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第149行｜2026 年用 Python 获取 A 股实时行情数据，最稳的方案是什么？

标题：Python实时行情入口怎么选：四条路径与可复核的轮询验收

摘要：保留四类入口及完整轮询、盘口代码，区分日线与快照、显式名单与整池、客户端重试与服务保证，不发布未核实的费用、封禁概率或时延排名。

正文：

**一句话回答：** 选择实时行情入口应先核对所需范围、时间字段、权限、错误合同和维护成本；“正式API”或“社区工具”都不能单独证明某个账号、网络与时段下最稳定。

##### 1. 把“最稳”拆成可验证的要求

监控脚本需要的不只是拿到最新价，还包括标的完整、时间可解释、错误能被定位、调用节奏符合服务规则。临时查询、长期观察、全市场筛选和盘口研究的范围不同，不应被一个方案名称统一代替。

本文保留AKShare、efinance、Tushare与原生SDK四条路径的代码形态，讨论如何比较；没有声称四者都在本次实测，也不发布无依据的封禁概率、当前费用或SLA排名。具体函数与权限以实际安装版本及其说明为准，不把一类数据工具概括成必然不稳定。

##### 2. AKShare：先核函数与实际来源

既有脚本可能使用`stock_zh_a_spot_em`取快照，并从中文列中选取所需字段。列名是否中文不是质量优劣的证据，真正需要的是固定字段映射、数值口径和异常行为。若依赖上游网页或接口，来源变化可能影响程序，应该记录实际错误再定位，不由一次失败推断所有云服务器都会被限制。



```python
import akshare as ak

# 获取全部 A 股实时行情
df = ak.stock_zh_a_spot_em()
print(df[["代码", "名称", "最新价", "涨跌幅", "成交量"]].head(10))
```





```python
# akshare 返回的列名
# ['序号', '代码', '名称', '最新价', '涨跌幅', '涨跌额', '成交量', '成交额', ...]
# 用中文做列名，一旦有空格或特殊字符就很麻烦
```



##### 3. efinance：调用简短也需要相同验收

另一类既有用法是通过股票资源调用实时查询方法。即使接入代码更短，返回范围、字段与刷新说明仍要独立核对。多个库若依赖相同来源，也不能因为使用了两个不同包名，就认为已经具备独立备用源。

下面只保留常见调用形式；使用前核对本地版本与该工具当前文档，不把本文示例当作新运行结果。



```python
import efinance as ef

# 获取实时行情
df = ef.stock.get_realtime_quotes()
print(df.head())
```



##### 4. Tushare：日线与盘中快照不能混作同类

`pro.daily(trade_date=...)`表达指定交易日的日线查询，不应作为“盘中实时行情”的成功证据。与实时任务比较时，应先确认正在比较的是同一类接口、同一时间条件，而不是把盘后结果与盘中报价混列。

认证方式、具体可用接口、频率和费用条件需查询当前说明，本文不重述未核实的积分或价格数字，也不据此评价其是否适合所有个人用户。



```python
import tushare as ts

ts.set_token("your-token")
pro = ts.pro_api()

# 获取当天行情
df = pro.daily(trade_date="20260623")
print(df.head())
```



##### 5. QuantDash：显式名单、整池与跨市场分别核实

SDK 0.1.0提供统一的快照入口，显式`symbols`与`universes`互斥。默认服务客户端会使用配置Key，不能因调用`QuantDash()`就推断无Key；当前免费、整池和其他市场范围需要另核账户权限。先用自己明确的少量名单验证覆盖与字段，再决定是否扩展。



```python
from quantdash import QuantDash

qd = QuantDash()

# 指定股票的实时行情
quotes = qd.quotes.get(
    symbols=["600519.SH", "000001.SZ", "300750.SZ"],
    to_dataframe=True,
)
print(quotes[["symbol", "last_price", "prev_close", "volume", "amount"]])
```





```python
# 获取全部 A 股实时行情（需核对当前账户范围）
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print(f"总共 {len(all_cn)} 只 A 股")

# 获取全部 ETF
all_etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
```



统一字段有助于数据工程，但同名不代表单位、交易时段或权限一致。下面保留跨市场参数写法，展示的是客户端支持这种标识组织方式，不是所有市场已在同一账号下通过了新验收。



```python
# 一次拿三个市场的行情
quotes = qd.quotes.get(
    symbols=["600519.SH", "AAPL.US", "00700.HK"],
    to_dataframe=True,
)
```





```python
# SDK 0.1.0客户端按异常类型决定重试：
# 连接/超时、服务端错误与限流类可进入重试；认证/参数等错误不能混作同一种。
# 默认最多3次重试属于客户端配置，不是可用性或SLA保证。
```



##### 6. 每30秒观察一次：完整循环要有结束条件

轮询不能只有`while True`加`sleep`。应有可靠时段判断、明确迭代或取消条件、失败状态、名单核对与请求耗时记录。30秒是示例安排，不是官方建议频率；它必须符合实际授权和任务时效需求。

下面先保留既有渠道的有限次数观察例子，再给原生SDK观察函数。两者都不吞掉失败，也不把缺记录默默删出名单。



```python
import time
import akshare as ak

def inspect_existing_channel(watchlist, iterations=3):
    for turn in range(iterations):
        try:
            frame = ak.stock_zh_a_spot_em()
            selected = frame[frame["代码"].astype(str).isin(watchlist)].copy()
            missing = sorted(set(watchlist) - set(selected["代码"].astype(str)))
            print(selected[["代码", "名称", "最新价", "涨跌幅"]].to_string(index=False))
            print("未返回名单:", missing)
        except Exception as error:
            print("请求失败类别:", type(error).__name__)
            raise
        if turn + 1 < iterations:
            time.sleep(30)
# 仅在已有使用条件和交易时段判断下显式调用。
```





```python
from quantdash import QuantDash
from time import sleep, perf_counter
import pandas as pd

def monitor(watchlist, in_session, iterations=3, interval=30):
    if not watchlist or len(watchlist) != len(set(watchlist)):
        raise ValueError("观察名单为空或重复")
    with QuantDash(max_retries=0, timeout=15.0) as qd:
        for turn in range(iterations):
            if not in_session():
                print("不在已确认的观察时段，停止轮询")
                break
            begin = perf_counter()
            frame = qd.quotes.get(symbols=watchlist, to_dataframe=True)
            elapsed = perf_counter() - begin
            if frame.empty or frame["symbol"].duplicated().any():
                raise ValueError("快照为空或标的重复")
            missing = sorted(set(watchlist) - set(frame["symbol"]))
            unexpected = sorted(set(frame["symbol"]) - set(watchlist))
            if missing or unexpected:
                raise ValueError(f"名单不一致: missing={missing}, unexpected={unexpected}")
            frame = frame.copy()
            for field in ("last_price", "prev_close", "volume", "timestamp"):
                frame[field] = pd.to_numeric(frame[field], errors="raise")
            if (frame["prev_close"] <= 0).any():
                raise ValueError("昨收无效，不计算涨跌幅")
            frame["change_fraction"] = frame["last_price"] / frame["prev_close"] - 1
            print(frame[["symbol", "last_price", "change_fraction", "volume", "timestamp"]].to_string(index=False))
            print("本次应用调用耗时秒:", elapsed)
            if turn + 1 < iterations:
                sleep(max(0, interval - elapsed))
# in_session由可靠日历/时段服务提供，不能只按工作日判断。
```



`in_session`需要可靠交易日历与开闭市判断，工作日不一定交易。休市时应解释记录的实际观察时间；不应每30秒拿到相同值就宣布服务异常。RTT是应用调用耗时，报价年龄应另用毫秒标签与校准墙钟核对。

##### 7. 五档盘口：返回结构、缺档和数量单位

盘口属于另一个请求范围，不能由快照成功推断权限已满足。SDK返回字典，不是带属性的对象；价量数组需要等长，实际档数可以少于五，空档也应如实展示。

下例保留价格与原始数量，不自行给数量加“手”单位。单位必须来自对应市场字段说明，不能跨市场统一换算。盘口报价也不证明你的实际订单会在这些价格和数量成交。



```python
from quantdash import QuantDash
with QuantDash() as qd:
    depth = qd.depth.get("600519.SH")
    asks = list(zip(depth.get("ask_prices", []), depth.get("ask_volumes", [])))
    bids = list(zip(depth.get("bid_prices", []), depth.get("bid_volumes", [])))
    if len(depth.get("ask_prices", [])) != len(depth.get("ask_volumes", [])):
        raise ValueError("卖盘价量长度不一致")
    if len(depth.get("bid_prices", [])) != len(depth.get("bid_volumes", [])):
        raise ValueError("买盘价量长度不一致")
    for level, (price, quantity) in reversed(list(enumerate(asks, 1))):
        print("卖", level, price, "原始数量", quantity)
    print("---")
    for level, (price, quantity) in enumerate(bids, 1):
        print("买", level, price, "原始数量", quantity)
```



##### 8. 比较成本时，使用同一份验收清单

| 维度 | 需要记录的证据 | 不宜先下的结论 |
| --- | --- | --- |
| 函数与字段 | 安装版本、调用参数、列映射 | 接口简短就更可靠 |
| 范围 | 显式名单、实际返回、缺失项 | 返回一个样本就覆盖全部 |
| 时效 | 观察时刻、记录标签、失败分布 | 某次RTT等于全链路延迟 |
| 维护成本 | 排障耗时和变更频率 | 所有开源工具必然更贵 |
| 权限费用 | 当前官方条件及账号实际授权 | 免费范围、套餐和额度永久不变 |
| 运行网络 | 同一网络与时段的实际记录 | 一个云IP失败代表所有环境失败 |

例如假设3次排障、每次1小时的算术情景，可以用来说明时间成本的计算方式，但不是任何产品的真实维护结论。费用、稳定性和范围应在相同条件下评估，缺资料的单元格写“待核实”，不靠推测填满比较表。

##### 9. 建议的选择流程

先明确只需盘后日线还是盘中快照，再列出标的、字段和时效。对现有渠道执行一个小范围验收，若满足任务就保留；若发现具体限制，再评估另一个已授权入口，而不是因为“API”或“爬虫”标签就预先选择赢家。

正式运行前配置超时、停止条件、敏感日志脱敏与缺失报告；需要跨市场或盘口时，增加独立验收记录。SDK重试可以减少重复业务代码，但不能承诺一天不失败，更不能代替限流规则和错误处理。

```bash
pip install quantdash pandas
export QUANTDASH_API_KEY="your-api-key"
```

Key通过环境管理，示例中的占位值不是可用密钥。不要打印Key检查配置，也不将它提交到仓库。检查变量是否存在即可；认证失败时保留错误类别，避免将敏感请求头写进日志。

##### 10. 补充排查

**1. 正式API是否意味着永远不会失败？**

不是。网络、认证、范围、限流和服务变更都可能影响请求。应核实实际条款并保留运行证据，不能由SDK存在推出SLA。

**2. 某个日线接口能用，是否就适合盘中监控？**

不足以判断。日线和盘中快照的观察时点与字段含义不同，应按实时任务的时间和覆盖条件另行验收。

**3. 轮询更勤，行情就一定更新得更快吗？**

不一定。客户端采样频率与服务更新频率是两件事，过密调用还可能触发限制。先确认必要时效与账户规则，不将重复请求当成提升数据能力的方法。

##### 11. 小结

实时行情选型应围绕明确任务和真实证据。保留已有渠道能满足的部分，逐项检查新范围，让字段、时效、费用和错误都可解释，才是适合长期维护的接口选择过程。

##### 12. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)

---

### 第2篇 · 15:00

<!-- article:2026-12-17_1500_D_csdn -->
#### CSDN

来源：Sheet2 第199行｜AKShare 接口能返回却多了一行旧数据：迁移时怎样验出陈旧回填？

标题：日线接口没报错也要验收：目标日、重复键与历史内容指纹

摘要：用明确目标交易日和不复权口径验收候选日线，分别识别最后一行陈旧、重复日期、顺序变化和旧行改写；只输出差异，不让网络成功触发正式数据覆盖。

正文：

**一句话回答：** 先核目标交易日、唯一日期与统一口径，再对已保存的同键历史行比较内容指纹；请求没有异常、最后一行不为空，都不能代替这三层检查。

##### 1. 数据陈旧并不总是表现为请求失败

一段日线取数可能返回成功，却仍停在昨天；也可能把同一天重复返回两次，或悄悄改变一条旧记录。若程序只检查“有数据”，这些变化会直接落进正式行情库，随后表现为策略重复运行或指标无解释变化。

要排查这类问题，必须把“期望最后日期”明确写成输入。它应来自可靠交易日历和当前任务截止条件，而不是简单取本机今天，也不是把周一到周五都认作交易日。例子固定一个已结束历史区间，不访问网络，不把合成差异当作任何供应方的真实问题。

##### 2. 先把两侧变成相同语义

AKShare的具体日线函数名称与参数应按实际版本核对，旧名称不能被当成永远可调用的别名。QuantDash原生日线使用`period="1d"`、毫秒窗口和显式`adjust="none"`；若使用固定兼容层，也只在其已结束普通A股不复权OHLC范围内比较。

单位、复权、交易日不同的两行，不具备直接比较资格。尤其不能看到数值变化就认定“旧行被错误改写”；必须先证明同一个标的、同一个交易日和同一价格口径。量额没有被本例核实，不进入指纹，也不通过填零加入比较。

| 检查 | 能识别什么 | 不能推出什么 |
| --- | --- | --- |
| 目标日存在 | 请求是否包含预期最后交易日 | 所有历史日期都完整 |
| 日期唯一 | 重复返回或重复合并 | 供应方一定有故障 |
| 排序单独记录 | 输入是否倒序或乱序 | 倒序一定表示内容错误 |
| 同键OHLC指纹 | 历史内容是否变化 | 哪一方数据必然正确 |

##### 3. 完整的本地差异检查器

下面把价格规范成有限十进制文本，避免直接哈希字典字符串受到键顺序影响。代码拒绝重复日期，再排序作比较；同时保留原始顺序标记，不把“排序后看起来正常”误认为输入没有异常。

```python
import hashlib
import json
from decimal import Decimal, InvalidOperation

PRICE_FIELDS = ("open", "high", "low", "close")
IDENTITY = {"symbol": "600519.SH", "period": "1d", "adjust": "none"}
TARGET = ["2026-12-01", "2026-12-02", "2026-12-03"]

def price_text(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("价格不合要求")
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("价格无法解析") from None
    if not number.is_finite() or number <= 0:
        raise ValueError("价格必须正且有限")
    return format(number.normalize(), "f")

def fingerprint(row):
    record = {**IDENTITY, "date": row["date"],
              **{field: price_text(row[field]) for field in PRICE_FIELDS}}
    text = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()

def audit(previous, candidate):
    def indexed(rows):
        out = {}
        order = [row["date"] for row in rows]
        for row in rows:
            if any(row.get(k) != v for k, v in IDENTITY.items()):
                raise ValueError("标的/周期/复权不是同一合同")
            if row["date"] not in TARGET or row["date"] in out:
                raise ValueError("日期越界或重复")
            out[row["date"]] = {"raw": dict(row), "sha256": fingerprint(row)}
        return out, order == sorted(order)
    old, old_ordered = indexed(previous)
    new, new_ordered = indexed(candidate)
    changed = [day for day in old.keys() & new.keys()
               if old[day]["sha256"] != new[day]["sha256"]]
    missing = sorted(set(TARGET) - set(new))
    return {"missing": missing, "target_last_present": TARGET[-1] in new,
            "changed_existing_dates": sorted(changed),
            "input_was_ordered": new_ordered, "previous_was_ordered": old_ordered,
            "accepted": not missing and not changed,
            "candidate_fingerprints": {day: value["sha256"] for day, value in new.items()}}

def row(day, price):
    return {**IDENTITY, "date": day, "open": price,
            "high": price + 1, "low": price - 1, "close": price}

saved = [row(TARGET[0], 100), row(TARGET[1], 101)]
stale = audit(saved, saved)
assert not stale["accepted"] and not stale["target_last_present"]
full = saved + [row(TARGET[-1], 102)]
reverse = audit(saved, list(reversed(full)))
assert reverse["accepted"] and not reverse["input_was_ordered"]
changed = [dict(x) for x in full]
changed[0]["close"] = 99
assert audit(saved, changed)["changed_existing_dates"] == [TARGET[0]]
try:
    audit(saved, full + [full[-1]])
except ValueError as error:
    print("重复日期被隔离:", error)
else:
    raise AssertionError("重复键不应通过")
assert saved == [row(TARGET[0], 100), row(TARGET[1], 101)]
print(stale)
print(reverse)
```

有两个刻意区分的结果：倒序输入在排序后内容可能仍通过，但报告保留“原输入未排序”；目标日缺失则不能因为前面日期有价格而通过。是否拒绝全部乱序输入，可以由任务另设严格政策，不能把顺序和内容一致性混为一个概念。

##### 4. 指纹变化只是差异入口

同键指纹不同后，应列出具体字段差值，再判断是否有合法修订、复权或解析因素。哈希不能告诉你变化大小，也不能自动决定采用新值。示例采用精确规范值比较，如果任务允许数值容差，应在指纹前固定舍入合同，并保留原始数值。

真实落盘时保留旧版本与候选报告，仅在审查通过后执行显式修订。不要在发现变化时一边写日志一边覆盖，因为那样日志生成失败就可能同时失去旧值。重新运行同一份候选，也应得到相同差异报告，而不是先把旧值覆盖后假装“第二次已经一致”。

##### 5. FAQ：常见问题

**Q：1. 最后一行不是空值，为什么还要验证日期？**

**A：** 因为那一行可能仍属于前一个交易日。任务的期望日期需要独立给出，不能由返回内容自行定义成功条件。

**Q：2. 指纹变了是不是数据源在造假？**

**A：** 不能这样归因。它只表明规范化后的字段有变化。先排查相同标的、日期、复权和解析合同，再依据实际证据解释修订原因。

**Q：3. 两侧量额也有变化，能沿用这套OHLC结论吗？**

**A：** 不能。需要先核对量额单位、覆盖与字段含义。本例刻意不把未核实列加入比较，也不会填零制造看似完整的行情记录。

本例仅适用于文中明确的输入与本地规则，不代表其他范围已经通过验证。

##### 6. 小结

将网络成功、目标日完整、日期唯一和历史内容一致分别检查，保留原始顺序与同键差异。先让异常成为可复核的报告，再讨论是否提交新版本，才能避免陈旧回填直接进入正式数据。

##### 7. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
- [不复权日线与异常处理合同](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

<!-- article:2026-12-17_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第153行｜回测了 A 股 10 年的"追涨停"策略，结果可能和你想的不一样

标题：涨停后的价格表现如何研究：历史规则、T+1与有限资金账本

摘要：完整保留事件识别、1/2/5观察收益、开盘溢价、连板与成交额分组，纠正统一涨幅、首板定义、止损截断和事件连乘资本曲线等问题，不冒充十年真实回测。

正文：

**一句话回答：** 先用可靠逐日限制识别事件，再分别计算事件分布和有限资金执行；样本请求5000条不等于十年验证，重叠事件、T+1和无法成交都不能被一条收益连乘省略。

##### 1. 研究问题与现成结论分开

可以研究涨停后第二、第三和第五个观察的价格表现、次日开盘溢价以及连板分组，但这不意味着已经得出了长期正负期望。本文没有执行新的历史回测，不公布“胜率40%–50%”或“连板率10%–20%”等未核实结果，也不把精选存续股票的结果称作完整A股十年证据。

保留不复权日线、20只示例研究股票与5000条请求。实际首尾日期、缺失、上市退市和账户范围必须记录；5000只是请求参数，不能证明每只股票都有5000个交易日，更不能凭股票代码补齐缺失制度信息。

##### 2. 历史涨停定义不能统一用9.5%

不同板块、风险警示、制度变更及无价格限制交易日，需要各自历史规则。用日收益大于9.5%会把不同制度混在一起，也可能在除权附近误判。下面要求独立核实的逐日上限与最小价位，按半个最小价位容差识别收盘位于上限的观察。

历史限制文件还带可买、可卖标记供之后的执行情景使用；这些字段不是本文臆造出来的SDK历史接口，而是运行者需独立取得、说明来源的外部输入。没有可靠限制的日期只能记未知，不能当成未涨停。



```python
import pandas as pd
from pathlib import Path

LIMITS = pd.read_csv(Path("verified-historical-limits.csv"))
# 文件需含symbol,trade_date,limit_up,tick_size,can_buy,can_sell。
# 来源应独立核实到当时板块、风险警示、制度与无涨跌幅限制情形。

def attach_limits(symbol, frame):
    one = frame.drop(columns=["limit_up", "tick_size", "can_buy", "can_sell", "limit_known", "is_limit_up", "first_board"], errors="ignore").copy()
    one["trade_date"] = one["trade_date"].astype(str)
    if one.empty or one["trade_date"].duplicated().any():
        raise ValueError("日线为空或日期重复")
    selected = LIMITS[LIMITS["symbol"] == symbol].copy()
    selected["trade_date"] = selected["trade_date"].astype(str)
    if selected["trade_date"].duplicated().any():
        raise ValueError("历史限制日期重复")
    one = one.merge(selected.drop(columns="symbol"), on="trade_date", how="left",
                    validate="one_to_one").sort_values("trade_date").reset_index(drop=True)
    known = one["limit_up"].notna() & (one["limit_up"] > 0) & one["tick_size"].notna() & (one["tick_size"] > 0)
    for field in ("can_buy", "can_sell"):
        one[field] = one[field].map({True: True, False: False})
    one["limit_known"] = known
    one["is_limit_up"] = known & ((one["close"] - one["limit_up"]).abs() <= one["tick_size"] / 2)
    previous_by_calendar = dict(zip(selected.sort_values("trade_date")["trade_date"],
                                    selected.sort_values("trade_date")["trade_date"].shift(1)))
    expected_previous = one["trade_date"].map(previous_by_calendar)
    adjacent = one["trade_date"].shift(1) == expected_previous
    previous_known = known.shift(1).fillna(False) & adjacent
    previous_up = one["is_limit_up"].shift(1).fillna(False)
    one["first_board"] = known & one["is_limit_up"] & previous_known & ~previous_up
    return one

import pandas as pd
from quantdash import QuantDash

qd = QuantDash()

symbols = [
    "000001.SZ", "600519.SH", "000858.SZ", "601318.SH",
    "002594.SZ", "300750.SZ", "600036.SH", "000333.SZ",
    "601012.SH", "600276.SH", "000568.SZ", "601888.SH",
    "002415.SZ", "300059.SZ", "600809.SH", "000651.SZ",
    "002304.SZ", "300124.SZ", "002475.SZ", "600887.SH",
]

klines = qd.klines.batch(
    symbols, period="1d", count=5000,
    adjust="none",   # 用不复权数据，否则涨跌幅会被复权扭曲
    to_dataframe=True, show_progress=True,
)

klines = {sym: attach_limits(sym, frame) for sym, frame in klines.items()}
print("实际样本范围:", {s: [str(f["trade_date"].min()), str(f["trade_date"].max())]
                         for s, f in klines.items()})
all_limit_ups = []

for sym, df in klines.items():
    df = attach_limits(sym, df)
    df["ret"] = df["close"].pct_change(fill_method=None)

    for i in range(1, len(df)):
        if bool(df["is_limit_up"].iloc[i]):
            all_limit_ups.append({
                "symbol": sym,
                "date": df["trade_date"].iloc[i],
                "close": df["close"].iloc[i],
                "idx": i,
            })

print(f"共找到 {len(all_limit_ups)} 次涨停")
print(f"本次返回 {len(klines)} 只标的，范围待另核")
```



##### 3. 事件后的区间表现与T+1

保留次日开盘为参考进入价，以及事件后第1、第2、第5个观察的收盘价比值。第1项是入场当天开盘到收盘的价格区间，在A股普通股票T+1条件下不能直接解释为当天买入卖出的可实现收益；最早普通卖出日还要到下一交易观察，并受实际交易约束影响。

事件窗口重叠时，这些记录是条件样本，不是独立连续交易。下例只统计价格表现，没有假设每条事件都能投入全部资金；连板状态也按下一观察已核实限制判断，未知单列。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

symbols = [
    "000001.SZ", "600519.SH", "000858.SZ", "601318.SH",
    "002594.SZ", "300750.SZ", "600036.SH", "000333.SZ",
    "601012.SH", "600276.SH", "000568.SZ", "601888.SH",
    "002415.SZ", "300059.SZ", "600809.SH", "000651.SZ",
]

klines = qd.klines.batch(
    symbols, period="1d", count=5000,
    adjust="none", to_dataframe=True, show_progress=True,
)

results = []

for sym, df in klines.items():
    df = attach_limits(sym, df)
    df["ret"] = df["close"].pct_change(fill_method=None)

    for i in range(1, len(df) - 5):
        if not bool(df["is_limit_up"].iloc[i]):
            continue

        # 涨停次日买入（用次日开盘价）
        if i + 1 >= len(df):
            continue
        buy_price = df["open"].iloc[i + 1]
        if buy_price <= 0:
            continue

        # 入场日开收区间观察，不能当A股买入当天卖出的收益
        ret_1d = df["close"].iloc[i + 1] / buy_price - 1

        # 第3日收益
        ret_2d = df["close"].iloc[i + 2] / buy_price - 1 if i + 2 < len(df) else None

        # 第5日收益
        ret_5d = df["close"].iloc[i + 5] / buy_price - 1 if i + 5 < len(df) else None

        # 是否连板（次日也涨停）
        next_ret = df["ret"].iloc[i + 1]
        is_连板 = bool(df["is_limit_up"].iloc[i + 1]) if df["limit_known"].iloc[i + 1] else None

        results.append({
            "symbol": sym,
            "date": df["trade_date"].iloc[i],
            "ret_1d": ret_1d,
            "ret_2d": ret_2d,
            "ret_5d": ret_5d,
            "is_连板": is_连板,
            "first_board": bool(df["first_board"].iloc[i]),
            "open_pct": (buy_price / df["close"].iloc[i] - 1),  # 次日开盘溢价
        })

rdf = pd.DataFrame(results, columns=["symbol", "date", "ret_1d", "ret_2d", "ret_5d", "is_连板", "first_board", "open_pct"])

print(f"=== 涨停次日表现统计（{len(rdf)} 次涨停样本）===")
print()

for label, col in [("入场日开收观察（非T+0交易）", "ret_1d"), ("进入后第2观察收盘", "ret_2d"), ("进入后第5观察收盘", "ret_5d")]:
    valid = rdf[col].dropna()
    print(f"  {label}:")
    print(f"    平均收益: {valid.mean():+.2%}")
    print(f"    中位数:   {valid.median():+.2%}")
    print(f"    胜率:     {(valid > 0).mean():.1%}")
    print(f"    最大赚:   {valid.max():+.2%}")
    print(f"    最大亏:   {valid.min():+.2%}")
    print()
```



均值、中位数、正值比例和极端值都可以描述样本，但不能预先写出多半亏损或某类板更值得买的结论。若只保留未来5个观察完整的事件，样本末端会被截断，应明确记录筛选范围，而不是把没有未来窗口的事件当作失败。

##### 4. 次日开盘溢价的含义

相对事件日收盘的高开幅度可以说明参考进入价的位置，不等于入场瞬间已经亏损。若以前收为共同基准，次日开盘为1.03、收盘为1.02，则开盘到收盘为`1.02/1.03-1`，约-0.97%，并不是简单相减得到一个精确-1%。

下面保留低开超过2%、低开0–2%、高开0–2%、2–5%、5–10%和10%以上六个演示区间。范围之外和缺失也要报告；分布不能替代真实成交价、排队顺序与费用。



```python
print("=== 涨停次日开盘溢价分布 ===")
print(f"  平均开盘溢价: {rdf['open_pct'].mean():+.2%}")
print(f"  中位数溢价:   {rdf['open_pct'].median():+.2%}")
print()

bins = [(-1, -0.02), (-0.02, 0), (0, 0.02), (0.02, 0.05), (0.05, 0.10), (0.10, 1)]
labels = ["低开>2%", "低开0-2%", "高开0-2%", "高开2-5%", "高开5-10%", "高开>10%"]

for (lo, hi), label in zip(bins, labels):
    pct = ((rdf["open_pct"] >= lo) & (rdf["open_pct"] < hi)).mean()
    print(f"  {label}: {pct:.1%}")
```



##### 5. 连板条件统计与首板定义

连板率的分母只包括次日限制已知的样本，不能把未知状态自动当作未连板。比例倒数不是独立试验的等待保证；事件互相重叠、样本集中在同一行情阶段时，独立性通常不成立。

首板还必须核对前一个观察确实是可靠历史日历中的上一交易日；缺前日资料时保持未知，不能用次日开盘幅度代替。次日开盘包含事件发生之后的信息，用它定义事件自身类型还会引入不合适的事后条件。



```python
known_next = rdf[rdf["is_连板"].notna()].copy()
连板率 = known_next["is_连板"].astype(bool).mean() if len(known_next) else float("nan")
print("次日限制已知样本数:", len(known_next), "条件连板率:", 连板率)
if pd.notna(连板率) and 连板率 > 0:
    print("比例倒数（非独立试验等待保证）:", 1 / 连板率)
连板组 = known_next[known_next["is_连板"].astype(bool)]
非连板组 = known_next[~known_next["is_连板"].astype(bool)]
```





```python
print(f"  连板组 (n={len(连板组)}):")
print(f"    入场日价格区间观察: {连板组['ret_1d'].mean():+.2%}")
print(f"  非连板组 (n={len(非连板组)}):")
print(f"    入场日价格区间观察: {非连板组['ret_1d'].mean():+.2%}")
```



##### 6. 成交额与量比的分组研究

保留事件成交额与此前20观察均值的比值。两者都在同一历史日线系列内比较，单位仍需核实；此前基准为0或缺失时报告未知，不把比值强行写成1。代码中的`vol_ratio`实际按成交额计算，报告应称成交额相对倍数，不能混作成交量比。

分位分组遇到大量相同值时允许减少组数，输出真实区间，不硬套低、中、高三组。倍数区间保留1.5和3作为研究参数，最后一档用无穷上界，避免大于100的异常值悄悄掉出分组。样本少于5个的组不做强比较。



```python
import pandas as pd
import numpy as np
from quantdash import QuantDash

qd = QuantDash()

# 假设已经有 rdf（上面的结果 DataFrame）

# 维度1: 成交额大小
# 需要在构建 results 时加入成交额字段，这里补充
symbols = list(set(rdf["symbol"].tolist()))
klines = qd.klines.batch(
    symbols, period="1d", count=5000,
    adjust="none", to_dataframe=True,
)

enriched = []
for _, row in rdf.iterrows():
    sym = row["symbol"]
    if sym not in klines:
        continue
    kdf = klines[sym]
    kdf = kdf.sort_values("trade_date").reset_index(drop=True)
    match = kdf[kdf["trade_date"] == row["date"]]
    if match.empty:
        continue

    amount = match["amount"].values[0]
    volume = match["volume"].values[0]
    prev_amount = kdf[kdf["trade_date"] < row["date"]]["amount"].tail(20).mean()
    vol_ratio = amount / prev_amount if prev_amount > 0 else float("nan")

    enriched.append({
        **row.to_dict(),
        "amount": amount,
        "vol_ratio": vol_ratio,
    })

edf = pd.DataFrame(enriched)
if edf.empty:
    print("没有可分组事件；不生成组间结论")
else:
    print("=== 按成交额分组的涨停次日表现 ===")
    edf["amount_group"] = pd.qcut(edf["amount"], q=3, duplicates="drop")

    for group in edf["amount_group"].dropna().unique():
        g = edf[edf["amount_group"] == group]
        print(f"  {group} (n={len(g)}): 次日均值{g['ret_1d'].mean():+.2%}  胜率{(g['ret_1d']>0).mean():.0%}")

    print()
    print("=== 按量比分组的涨停次日表现 ===")
    edf["vol_group"] = pd.cut(edf["vol_ratio"], bins=[0, 1.5, 3, float("inf")], labels=["量比<1.5", "量比1.5-3", "量比>3"])

    for group in ["量比<1.5", "量比1.5-3", "量比>3"]:
        g = edf[edf["vol_group"] == group]
        if len(g) < 5:
            continue
        print(f"  {group} (n={len(g)}): 次日均值{g['ret_1d'].mean():+.2%}  胜率{(g['ret_1d']>0).mean():.0%}")
```



所谓缩量类型相对更好、巨量类型相对更差，必须由这个固定范围的真实结果支持；不能先写成经验事实再寻找符合的图。增加分组还会减少样本，并引入多重比较，后续需要保留独立验证区间。

##### 7. 止损：数学截断不等于可成交规则

把每个负收益截到-3%或-5%，只是改写收益分布的代数操作。它没有证明价格触发后的订单会成交，也没有处理跳空、跌停、买入当日不能卖出、费用与日内路径。下面保留这种敏感性示例，但明确不将其称作止损策略，也不把这些重叠事件连乘成资本收益。



```python
import pandas as pd

# 纯数学敏感性展示，不是可成交止损；尤其不能在A股买入当天卖出。
reference = rdf["ret_1d"].dropna()
scenarios = {
    "原入场日区间观察": reference,
    "数学截断-3%（不可当真实止损）": reference.clip(lower=-0.03),
    "数学截断-5%（不可当真实止损）": reference.clip(lower=-0.05),
}
for name, values in scenarios.items():
    print(name, {"count": len(values), "mean": values.mean(), "worst": values.min()})
# 不把重叠事件的这些收益逐条连乘成资本曲线。
```



真正研究止损，应预先说明可交易日期、触发时点、报价来源、成交假设与卖出失败后的持仓。只用日线高低价也可能无法唯一还原日内先后顺序。缺少这些证据时，应保留未完成项，而不是声称严格止损一定改善结果。

##### 8. 有限资金、单持仓与可成交约束的曲线

以下是一个有完整现金状态的教学账本：同日多个候选按标的排序，只允许空仓在开盘进入一只，持有5个观察后在收盘尝试退出；最短也需要下一交易观察才能退出。退出受限则保留持仓，不将不可能卖出改成现金。

日历来自独立可靠文件，而不是用某只股票恰好返回的日期猜下一交易日。缺目标日估值会停止，不能静默前填。费用0.0015每边只是情景参数，没有宣称当前税率；还没有完整模拟撮合、滑点、分红送转和所有特殊制度，因此输出仍不是实盘可实现结果。



```python
import math
import pandas as pd

def capital_curve(events, histories, calendar, holding_observations=5,
                  initial_cash=1_000_000, buy_cost=0.0015, sell_cost=0.0015):
    dates = sorted(set(str(x) for x in calendar))
    if len(dates) != len(calendar) or holding_observations < 2:
        raise ValueError("日历重复或持有期不满足至少下一交易观察退出")
    daily = {}
    for symbol, frame in histories.items():
        one = attach_limits(symbol, frame)
        daily[symbol] = one.set_index("trade_date")
    schedule = {}
    for row in events.itertuples(index=False):
        if row.date not in dates or dates.index(row.date) + 1 >= len(dates):
            continue
        entry_day = dates[dates.index(row.date) + 1]
        schedule.setdefault(entry_day, []).append(row.symbol)
    cash, position, ledger = float(initial_cash), None, []
    for number, day in enumerate(dates):
        # 只在开盘处理空仓入场；当日收盘退出后不倒回开盘买另一只。
        if position is None:
            for symbol in sorted(set(schedule.get(day, []))):
                frame = daily.get(symbol)
                if frame is None or day not in frame.index:
                    continue
                row = frame.loc[day]
                if pd.isna(row["can_buy"]) or not bool(row["can_buy"]):
                    continue
                price = float(row["open"])
                if not math.isfinite(price) or price <= 0:
                    raise ValueError("开盘价不合要求")
                quantity = int(cash / (price * (1 + buy_cost)) // 100) * 100
                if not quantity:
                    continue
                cash -= quantity * price * (1 + buy_cost)
                position = {"symbol": symbol, "quantity": quantity, "entry": number}
                break
        mark = cash
        if position is not None:
            frame = daily[position["symbol"]]
            if day not in frame.index:
                raise ValueError("持仓缺少目标日估值，不能静默前填")
            row = frame.loc[day]
            close = float(row["close"])
            if not math.isfinite(close) or close <= 0:
                raise ValueError("估值价格不合要求")
            age = number - position["entry"]
            if (age >= holding_observations - 1 and age >= 1
                    and pd.notna(row["can_sell"]) and bool(row["can_sell"])):
                cash += position["quantity"] * close * (1 - sell_cost)
                position = None
                mark = cash
            else:
                mark = cash + position["quantity"] * close
        ledger.append({"date": day, "cash": cash, "equity": mark,
                       "holding": None if position is None else position["symbol"]})
    result = pd.DataFrame(ledger)
    curve = pd.concat([pd.Series([initial_cash]), result["equity"]], ignore_index=True)
    metrics = {"total_return": curve.iloc[-1] / initial_cash - 1,
               "max_drawdown": (curve / curve.cummax() - 1).min(),
               "open_position_at_end": position is not None}
    return result, metrics

# calendar来自独立可靠交易日历；histories为同范围不复权日线。
# 有限资金只持有一只，按标的排序选同日候选；没有将所有重叠事件全仓连乘。
```



把全部事件收益按日期排序后逐条全仓连乘，会让同一天多只股票占用同一笔资金，也会让不同持有期事件互相重叠。上面的账本明确资金和时间限制，交易次数也不等于事件条数。两种结果不可放在同一个标题下声称是同一策略。

##### 9. 更细分的条件怎么定义

下面保留首板子集统计，使用第2节预先定义的历史状态。板块同时涨停数量、首次触及时刻、当时市值和日内路径，都需要额外点时资料；不因为有日线OHLC，就假设这些字段可以直接得到。



```python
# 示例：只看"首板"（前一天不是涨停的涨停）
```





```python
print(f"首板次日表现 (n={len(首板)}):")
print(f"  平均收益: {首板['ret_1d'].mean():+.2%}")
print(f"  胜率:     {(首板['ret_1d'] > 0).mean():.0%}")
```



新增一个条件，就记录一次试验、实际样本数和未覆盖日期。不能从许多事后组合中只挑一个表现好看的小子集，然后说已经找到稳定正期望。统计探索与未来独立验证必须分开。

##### 10. 一份完整研究报告应该留下什么

| 模块 | 必须留下的记录 | 不可省略的边界 |
| --- | --- | --- |
| 样本 | 股票名单、实际首尾、缺失与存续范围 | 不冒充历史全市场或十年 |
| 事件 | 历史上限、最小价位、未知限制 | 非统一9.5%标签 |
| 条件分布 | 各持有窗口、样本数、未知/截断 | 非独立可串联交易 |
| 分组 | 参数、分位实际区间、尝试次数 | 不从小组外推必然收益 |
| 执行 | 日历、资金、持仓、拒绝成交与费用 | 仍有撮合与公司行为限制 |
| 结论 | 对已运行范围的有限描述 | 无新实测就不报胜率/期望 |

研究路径仍然是提出假设、明确事件和执行规则、核实数据、输出统计，再评估尚未解决的偏差。不要把“看到涨停就追”或“某组一定亏损”作为文章替读者预先下好的交易结论。

##### 11. 补充排查

**1. 请求5000条，是不是等于完成十年回测？**

不是。实际返回范围、停牌、上市时间和账户历史覆盖都需核实。报告真实首尾日期和有效观察数，不能由count直接写年限。

**2. 为什么不能当天开盘买入、收盘卖出作为A股默认规则？**

普通股票涉及T+1及实际交易约束，当日开收差只能先作价格区间观察。执行模型需要明确最早可卖日和失败后如何保留持仓。

**3. 止损截断后曲线更好，能说明应该采用这个阈值吗？**

不能。数学截断没有模拟成交，事后挑选阈值还可能过拟合。需要独立执行证据和样本外检验，不能由代数结果推出行动建议。

##### 12. 小结

涨停事件研究的关键是定义真实历史规则、控制资金和时间，并把未知留在报告里。完整统计代码只是起点，不能替代历史限制、可成交性和独立验证，更不提供一项未经执行的长期收益结论。

##### 13. 参考

- [QuantDash SDK 0.1.0不复权日线与批量入口](https://pypi.org/project/quantdash/0.1.0/)

---
