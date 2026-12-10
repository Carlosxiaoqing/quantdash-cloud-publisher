# QuantDash 2026-12-11 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-11_1300_A_csdn -->
#### CSDN

来源：Sheet2 第87行｜如何用 Python 按日期区间获取 A 股 K 线？

标题：Python按日期区间取A股K线：毫秒时间戳、count上限与分段校验

摘要：完整说明毫秒日期区间、时区、count截断、单段与按年裁剪取数，保留历史20/666行记录并限定完整性。

正文：

**一句话回答：**`klines.get`可以同时接收毫秒级`start_time`、`end_time`与限制返回根数的`count`。按日期取日线时，先将北京时间日期边界转为Unix毫秒，明确给出容量，再排序并用`trade_date`过滤；取回若干行并不等于证明整个区间没有漏数，还要核对交易日历、停牌与接口限制。

##### 1. 日期区间解决什么问题

“最近120根”与“2026年上半年”不是同一个请求。前者围绕接口当前可用的最近记录，后者要有固定起止边界，适合复现历史回测或事件窗口。用不断加大的count猜测日期范围容易多取、少取，也不利于审计。

日期参数并不会自动取消条数上限。历史接口演示中，只给区间、不传count时曾只返回约100根，而且是靠近区间末尾的部分。这是必须防范的截断现象，不应当作当前所有版本都固定100根的承诺。显式传count、检查响应范围，比依赖默认值可靠。

##### 2. 时间戳必须有单位，也必须有时区

```bash
python -m pip install quantdash pandas
# 在运行环境安全配置 QUANTDASH_API_KEY，不在代码中写入真实值。
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
TZ = "Asia/Shanghai"


def local_day(value):
    t = pd.Timestamp(value)
    t = t.tz_localize(TZ) if t.tzinfo is None else t.tz_convert(TZ)
    return t.normalize()


def to_ms(value):
    t = pd.Timestamp(value)
    t = t.tz_localize(TZ) if t.tzinfo is None else t.tz_convert(TZ)
    return int(t.timestamp() * 1000)

start = to_ms("2026-09-01")
end_after_last_day = to_ms(local_day("2026-09-30") + pd.Timedelta(days=1))
```

Unix时间戳表示绝对时刻，没有“中国时间戳”与“UTC时间戳”两种不同起点；差别在于你把哪个当地日期和时刻映射到这个绝对时刻。不要依赖无时区日期的隐含解释，更不要把秒值直接当毫秒传入。

如果结束日期是9月30日，把它转为当天00:00并不天然代表覆盖当天全部日内数据。这里请求到下一天00:00，再用日线的交易日期收紧到9月30日；这是一种取数留余量的做法，并不擅自宣布服务端边界一定是闭区间或半开区间。

| 参数 | 作用 | 本文约定 |
| --- | --- | --- |
| start_time | 请求开始时刻 | 有时区日期转Unix毫秒 |
| end_time | 请求结束时刻 | 日线查询留到末日次日零点，再按交易日过滤 |
| count | 单次返回根数上限 | 示例1000，实际服务限制另核对 |
| period | K线周期 | 本文核心为1d，分钟线另分小段 |
| adjust | 价格调整口径 | 显式forward，也存在none/backward等选择 |
| trade_date | 最终日线日期筛选依据 | 核对响应定义，排序、查重、不猜完整性 |

##### 3. 单段请求与日期过滤

```python
def daily_slice(symbol, start_date, end_date, count=1000):
    first = local_day(start_date)
    last = local_day(end_date)
    if first > last or count < 1:
        raise ValueError("日期顺序或count不合法")
    raw = qd.klines.get(
        symbol, period="1d", start_time=to_ms(first),
        end_time=to_ms(last + pd.Timedelta(days=1)),
        count=count, adjust="forward", to_dataframe=True)
    if raw is None or raw.empty:
        return pd.DataFrame(), {"returned": 0, "possibly_truncated": False}
    if "trade_date" not in raw:
        raise ValueError("响应缺少trade_date")
    out = raw.copy()
    dates = pd.to_datetime(out["trade_date"], errors="raise")
    if dates.isna().any():
        raise ValueError("交易日期缺失")
    # 此处适用于日线日期标签，而不是将分钟线timestamp当作交易日期。
    if dates.dt.tz is not None:
        dates = dates.dt.tz_convert(TZ).dt.tz_localize(None)
    out["trade_date"] = dates.dt.normalize()
    if out["trade_date"].duplicated().any():
        raise ValueError("单段响应出现重复交易日期，需核对数据")
    out = out.loc[out["trade_date"].between(first.tz_localize(None),
                                           last.tz_localize(None))]
    out = out.sort_values("trade_date").reset_index(drop=True)
    return out, {"returned": len(raw), "possibly_truncated": len(raw) >= count}

september, check = daily_slice("600519.SH", "2026-09-01", "2026-09-30")
if september.empty:
    print("区间无返回，请核对权限、单位、日期与标的")
else:
    print(len(september), september["trade_date"].iloc[0],
          september["trade_date"].iloc[-1], check)
```

命中count上限是一项警报，需要继续缩小区间或核对服务限制；没有命中也不能自动证明无缺失，因为账号可读范围、上市时间、停牌、数据缺口都可能限制返回。不能只看“第一行和最后一行都对”就认定中间完整。

历史演示曾出现“20根，2026-09-02至2026-09-30”的记录。这个记录没有在本次写作中复算，而且第一天不是请求的9月1日，不能据此证明9月区间完整。需要结合标的实际交易状态、边界定义和交易日历核对，不把这个数字写成当前输出。

##### 4. 最近根数和固定历史区间分别写清楚

```python
recent = qd.klines.get("600519.SH", period="1d", count=120,
                       adjust="forward", to_dataframe=True)
h1, h1_check = daily_slice("600519.SH", "2026-01-01", "2026-06-30",
                           count=1000)
print("上半年返回:", len(h1), h1_check)
```

| 分析任务 | 请求方式 | 额外核对 |
| --- | --- | --- |
| 滚动指标要最近若干观察 | count | 最新一根是否已经完成、是否有停牌缺日 |
| 重现固定历史阶段 | 日期区间加显式count | 端点、截断、日历和复权口径 |
| 跨多年日线 | 分段区间后合并 | 分段交界重复或冲突 |
| 分钟级长历史 | 小时间段与容量设计 | 保留深度、交易时段及更高记录密度 |

前复权有助于降低公司行动造成的机械价格断点，但并不等于任何回测都必须使用它。研究成交价格、现金分红或点时可复现数据时，还要明确原始报价与公司行动处理。这里保留forward作为日线连续价格研究的示例口径。

##### 5. 按年切日线，严格裁剪首尾

```python
def fetch_range(symbol, start_date, end_date, period="1d", count=1000):
    if period != "1d":
        raise ValueError("此函数按年切日线；分钟线应改用更小的分段和时间列")
    first, last = local_day(start_date), local_day(end_date)
    if first > last:
        raise ValueError("开始日期晚于结束日期")
    parts = []
    audits = []
    for year in range(first.year, last.year + 1):
        left = max(first, local_day(f"{year}-01-01"))
        right = min(last, local_day(f"{year}-12-31"))
        part, audit = daily_slice(symbol, left, right, count=count)
        audits.append({"year": year, "start": str(left.date()),
                       "end": str(right.date()), **audit})
        if audit["possibly_truncated"]:
            raise ValueError(f"{year}段触及count，请缩小区间后核对")
        if not part.empty:
            parts.append(part)
    if not parts:
        return pd.DataFrame(), pd.DataFrame(audits)
    joined = pd.concat(parts, ignore_index=True)
    # 分段后的同日多条若值不同，不可随意保留最后一条掩盖冲突。
    if joined["trade_date"].duplicated().any():
        raise ValueError("分段交界出现重复日期，须检查边界和记录一致性")
    return joined.sort_values("trade_date").reset_index(drop=True), pd.DataFrame(audits)

history, audit = fetch_range("600519.SH", "2024-01-01", "2026-09-30")
print("合计行数:", len(history))
print(audit.to_string(index=False))
```

首年和末年必须裁剪到用户起止日，不能查询整年后把末年10月至12月的额外数据一并返回。分钟线不能沿用“每年1000根够用”的容量假设；例如5分钟观察密度远高于日线，应按天或周划分、按实际时间字段过滤，并核对可回溯深度。

另一组历史演示曾用一次请求读取2024年1月至2026年9月，记录666行。它只说明当时那次调用有这样的输出，不是当前权限或完整性保证。单段能返回全部数据时不必强行分段；分段用于容量与审计，不是突破历史范围或额度限制的方法。

##### 6. 常见问题（FAQ）

**Q：1. start_time传入后为什么没有预期结果？**

**A：** 先核对毫秒单位、明确时区、起止顺序和标的，再检查接口权限及时间范围。秒值直接当毫秒通常会落到完全不同的历史时刻；不能只凭空表就断言一定是单位问题。

**Q：2. count能与日期区间同时传吗？**

**A：** 可以把区间用于限制范围、count用于限制最大记录数。显式给出容量，并对触及上限的分段继续核对；当前默认值与服务上限应看实际版本，不靠历史约100根的经验假设。

**Q：3. 从某一天取到当前时刻如何写？**

**A：** 可用起始日期的毫秒与有时区的当前时刻作为边界，仍显式传count。若当前交易日未收盘，末根可能不完整，不能混入收盘回测。

```python
from_day = to_ms("2026-09-01")
now_ms = to_ms(pd.Timestamp.now(tz=TZ))
since = qd.klines.get("600519.SH", period="1d", start_time=from_day,
                      end_time=now_ms, count=1000, adjust="forward",
                      to_dataframe=True)
```

**Q：4. 区间取数是否需要付费？**

**A：** 取数标的、历史深度、条数和批量权限，以当前QuantDash账号及服务说明为准。先在授权范围核对字段和边界，不承诺固定免费额度、套餐门槛或任意区间可读。

##### 7. 小结

按日期取K线要同时管理时区、毫秒单位、返回容量与最终筛选。对长日线按年裁剪再拼接，对分钟线重新设计小段；最后借助实际交易状态和日历核查完整性，不能把一条成功请求等同于一段完整历史。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第66行｜如何用 Python 计算 PSY 心理线指标？（用上涨天数占比看市场情绪）

标题：Python计算PSY心理线：上涨天数、12日预热与75/25边界

摘要：完整实现12日PSY、6日PSYMA、首行方向预热及两股状态输出，说明严格75/25阈值与频次指标限制。

正文：

**一句话回答：**PSY是过去N个有效日收益方向里“上涨”所占的百分比，常用N=12。先用连续同口径收盘判断涨跌，再滚动统计；首行没有前收，不能当成一个已知的不涨日。PSY只数方向，不衡量涨跌金额、投资者真实心理或未来反转概率。

##### 1. 一个上涨日为什么不等于一种强度

涨0.1%和涨9%在PSY中都记1；下跌与平盘在本文约定下都记0。于是，少数大跌配合许多微涨，也可能得到偏高的PSY。它描述价格方向出现频次，不是资金净流入，也不是对所有投资者情绪的直接测量。

常见参数为12日，也可以并列看6日和24日。短窗口的离散跳动更大：12日每增加或减少一个上涨观察，PSY大约变化8.33个百分点；不能把这种台阶当成连续概率估计。强趋势里高值、低值都可能持续，极端区间不代表马上反转。

##### 2. 取复权日线并检查价格

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由运行环境安全提供，不打印密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=120,
                    adjust="forward", to_dataframe=True)


def ordered_closes(frame):
    if not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("缺少日期或收盘价")
    out = frame[["trade_date", "close"]].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").reset_index(drop=True)
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    out["close"] = pd.to_numeric(out["close"], errors="coerce")
    if not np.isfinite(out["close"]).all() or (out["close"] <= 0).any():
        raise ValueError("收盘价须为正且有限")
    return out

df = ordered_closes(raw)
```

前复权用于减少公司行动造成的机械价格跳变对涨跌方向的干扰，具体仍要核对调整方式。120根是请求值，不保证所有股票都有这么多有效观察；停牌、上市时间和缺行情可能改变覆盖。代码没有悄悄前向填充价格，也没有把缺日解释成平盘。

##### 3. 完整PSY函数与预热规则

```python
def psy(close, n=12):
    if not isinstance(n, int) or n < 1:
        raise ValueError("n须为正整数")
    c = pd.to_numeric(close, errors="raise").astype(float)
    if not np.isfinite(c).all() or (c <= 0).any():
        raise ValueError("价格序列不合格")
    change = c.diff()
    up = change.gt(0).astype(float).where(change.notna())
    return up.rolling(n, min_periods=n).mean() * 100

df["psy"] = psy(df["close"], 12)
df["psyma_6"] = df["psy"].rolling(6, min_periods=6).mean()
print(df[["trade_date", "close", "psy", "psyma_6"]].tail(3).to_string(index=False))
```

首行没有前一根收盘，方向未知；若直接把`close.diff() > 0`的首个False转成0，就会提前产生一个看似完整的12日窗口。这里保留首行NaN，至少13个有效价格才出现第一个12方向PSY；再取6点PSY均线，最早需要18个价格观察。

平盘与未知方向不同。平盘有明确前后价格，所以算非上涨；数据缺失则不能这样处理。以上函数拒绝缺价格，避免漏掉的行情被算成不涨日。若实际停牌跨了多天，相邻记录的方向只是相邻可用价格的变化，不自动等于某个固定市场交易日的方向。

| 参数或位置 | 本文定义 | 解释 |
| --- | --- | --- |
| n | 12，可比较6/24 | N个有效方向观察 |
| PSY范围 | 0至100 | 上涨观察占全部窗口的比例 |
| 50 | 一半观察上涨 | 其余可为平盘或下跌，不等于买卖力量完全平衡 |
| >75 | 严格高区间 | N=12时至少10个上涨观察 |
| <25 | 严格低区间 | N=12时至多2个上涨观察 |
| PSYMA | PSY的滚动均线 | 额外平滑，会增加预热和滞后 |

9个上涨日对应75，3个上涨日对应25，恰好在边界上；按本文严格不等式都归中性，不能把“约9天涨”直接写成大于75的条件。若研究包含边界的阈值，需要同时修改定义和代码。

##### 4. 给两只股票输出状态，保留不可判断

```python
def psy_state(symbol, count=120, n=12):
    data = qd.klines.get(symbol, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    clean = ordered_closes(data)
    if clean.empty:
        return {"symbol": symbol, "psy": None, "zone": "无数据"}
    value = psy(clean["close"], n).iloc[-1]
    if pd.isna(value):
        return {"symbol": symbol, "psy": None, "zone": "方向窗口不足"}
    zone = "高区间(>75)" if value > 75 else ("低区间(<25)" if value < 25 else "中性")
    return {"symbol": symbol, "trade_date": str(clean["trade_date"].iloc[-1].date()),
            "psy": round(float(value), 1), "zone": zone}

print(psy_state("600519.SH"))
print(psy_state("000001.SZ"))
```

历史演示曾记录600519.SH约33.3、000001.SZ约41.7，都处于25至75的中性区间，并且都低于50。这些不是本次取回的行情结果，不能称为当前信号；本文没有执行查询或指标计算。盘中尚未完成的日线会继续变化，使用收盘观察时需要核实末根已完成。

##### 5. PSY均线与指标比较

PSYMA只是给频次序列增加平滑。用PSY与其均线交叉做观察，会带来额外滞后，也不能保证过滤的全是假信号。价格处于单边趋势时，PSY可能长期偏一侧；震荡时则可能频繁跨越阈值，如何使用应由明确规则和样本外检验决定。

与RSI相比，PSY忽略涨跌幅大小；RSI的常用实现会对正负价格变动做平滑后计算比例。两者可以展示不同侧面，但一个更高、一个更低不构成资金流向结论。PSY50也不代表成交量、多空持仓或真实心理恰好各占一半。

可以自行构造数据检查首行预热：单调上升的13个价格，最后12方向PSY为100；完全相同的13个价格，平盘按非上涨处理，结果为0。这些只是公式边界示例，本次未执行断言。

```python
rising = pd.Series(np.arange(10.0, 23.0))
flat = pd.Series(np.repeat(10.0, 13))
assert pd.isna(psy(rising, 12).iloc[11])
assert psy(rising, 12).iloc[12] == 100
assert psy(flat, 12).iloc[12] == 0
```

##### 6. 常见问题（FAQ）

**Q：1. PSY和RSI的关键差别是什么？**

**A：** PSY对上涨方向计数，每天只有1或0；RSI还利用价格变动幅度及平滑约定。PSY更容易解释，但少数大跌与多数小涨可能被频次掩盖，必须回到价格路径理解。

**Q：2. 大于75就应当卖出吗？**

**A：** 不能这样推导。高PSY只说明这段观察里上涨日较多，强趋势可持续很久；它没有给出反转时点、交易成本或可成交条件。

**Q：3. 为什么与终端软件数值有差别？**

**A：** 先比对日期范围、复权、最新日线是否完成、平盘处理与首行预热。软件可能采用不同约定，不能只核对周期12就认为结果必定相同。

**Q：4. 计算是否需要付费？**

**A：** QuantDash的标的范围、历史长度和调用额度以当前账号权限及官方说明为准。先验证所需日线字段与可用范围，不依赖历史套餐名称或固定免费数量。

##### 7. 小结

PSY的实现不复杂，难点是把上涨、平盘和未知方向分清，并让阈值与计数边界一致。保留预热缺失和末根日期，把PSY当成价格方向频次观察，结合幅度、趋势和其他证据解释，才不会把一个台阶指标误读成交易指令。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第87行｜如何用 Python 按日期区间获取 A 股 K 线？

标题：为什么指定了半年日期却只拿到约100根K线？Python区间查询的几个边界

摘要：完整说明毫秒日期区间、时区、count截断、单段与按年裁剪取数，保留历史20/666行记录并限定完整性。

正文：

**一句话回答：**日期参数负责圈定请求范围，count仍可能限制实际返回条数；两者需要一起设置。另一个常见问题是结束日期被转成当天零点，未必涵盖当天全部数据。把北京时间边界明确转为Unix毫秒，返回后再按交易日期筛选，并检查截断与缺日，才适合复现一段固定历史。

##### 1. “请求成功”与“区间完整”是两回事

假设你要研究2026年上半年，接口返回了非空表，并不代表1月至6月都在表中。历史演示里，只给start_time和end_time、不指定count，曾取到约100根靠近区间后端的记录。只画后100根也能得到一条曲线，问题往往直到回测对不上才暴露。

因此，查询设计应分别回答三个问题：请求圈定了哪段绝对时间、最多允许返回多少条、返回的交易日期是否满足研究需要。默认容量与账号限制可能随版本变化，历史“约100根”是排查线索，不是服务规格承诺。

##### 2. 先让日期的时区可见

```bash
python -m pip install quantdash pandas
# 凭证通过安全环境中的 QUANTDASH_API_KEY 提供，不写入分享稿。
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
MARKET_TZ = "Asia/Shanghai"


def shanghai_midnight(date):
    value = pd.Timestamp(date)
    if value.tzinfo is None:
        value = value.tz_localize(MARKET_TZ)
    else:
        value = value.tz_convert(MARKET_TZ)
    return value.normalize()


def milliseconds(instant):
    value = pd.Timestamp(instant)
    value = (value.tz_localize(MARKET_TZ) if value.tzinfo is None
             else value.tz_convert(MARKET_TZ))
    return int(value.timestamp() * 1000)

left = shanghai_midnight("2026-09-01")
right_after = shanghai_midnight("2026-09-30") + pd.Timedelta(days=1)
print(milliseconds(left), milliseconds(right_after))
```

时间戳是一条绝对时间轴上的数字。无时区日期缺少“这个零点在哪个地区”的信息，而秒与毫秒又相差1000倍，两种错误不能混为一谈。对于A股交易日期，显式使用Asia/Shanghai比依靠电脑的默认解释更容易检查。

结束日期9月30日的零点并不是当天收盘。如果先请求到10月1日零点，再把返回的日线按trade_date限制在9月30日以内，就能减少日末边界歧义的影响。服务端到底包含哪一侧边界仍需核对，不能把这种留余量查询说成已经验证了接口的区间约定。

| 控制项 | 它决定什么 | 它不保证什么 |
| --- | --- | --- |
| start_time/end_time | 请求的时间范围，单位毫秒 | 范围内数据必定全部返回 |
| count | 最大返回根数 | 账号具有对应历史范围权限 |
| period=1d | 请求日线观察 | 每个自然日都有一行 |
| adjust=forward | 示例价格调整口径 | 已经模拟真实订单、分红现金或税费 |
| trade_date过滤 | 收紧最终日线样本日期 | 中间没有停牌、缺数或截断 |

##### 3. 写一个会留下检查信息的单段查询

```python
def get_daily_period(symbol, first_day, last_day, capacity=1000):
    first = shanghai_midnight(first_day)
    last = shanghai_midnight(last_day)
    if first > last or capacity <= 0:
        raise ValueError("请求边界或容量不正确")
    frame = qd.klines.get(
        symbol, period="1d", start_time=milliseconds(first),
        end_time=milliseconds(last + pd.Timedelta(days=1)),
        count=capacity, adjust="forward", to_dataframe=True)
    if frame is None or frame.empty:
        return pd.DataFrame(), {"rows_raw": 0, "at_capacity": False}
    if "trade_date" not in frame:
        raise ValueError("缺少日线交易日期")
    result = frame.copy()
    day = pd.to_datetime(result["trade_date"], errors="raise")
    if day.isna().any():
        raise ValueError("日期为空")
    if day.dt.tz is not None:
        day = day.dt.tz_convert(MARKET_TZ).dt.tz_localize(None)
    result["trade_date"] = day.dt.normalize()
    if result["trade_date"].duplicated().any():
        raise ValueError("存在同一天重复记录，先确认数据口径")
    result = result.loc[result["trade_date"].between(
        first.tz_localize(None), last.tz_localize(None))]
    result = result.sort_values("trade_date").reset_index(drop=True)
    return result, {"rows_raw": len(frame), "at_capacity": len(frame) >= capacity}

september, info = get_daily_period("600519.SH", "2026-09-01", "2026-09-30")
print("筛选后行数:", len(september), "请求检查:", info)
if not september.empty:
    print(september[["trade_date"]].iloc[[0, -1]].to_string(index=False))
```

到达容量时要警惕只拿到尾段，减少分段长度后重查或对照接口说明。未到容量时也仍要核查上市日期、停牌与实际交易日历；不能用通用工作日频率把中国市场节假日当作漏数，更不能把缺行全部填成未变价。

历史展示中的“20根、2026-09-02至2026-09-30”并非本文运行结果。它的首日没有落在9月1日，可能有需要进一步核对的边界或交易状态问题；仅凭这条输出无法证明查询没有遗漏。一个时间范围的可靠性，需要日期清单和对应交易条件共同支撑。

##### 4. 需要最近根数时，仍用count表达

```python
latest_120 = qd.klines.get("600519.SH", period="1d", count=120,
                           adjust="forward", to_dataframe=True)
first_half, half_info = get_daily_period("600519.SH", "2026-01-01",
                                         "2026-06-30", capacity=1000)
print("固定半年:", len(first_half), half_info)
```

滚动分析习惯使用最近120根，事件研究或固定区间回测则适合日期加count的组合。两种方式解决不同的样本定义问题，不是其中一种普遍更高级。最新一根日线是否完整，也要另核实，不能因为日期等于今天就自动视为收盘数据。

复权选择同样要贴合研究：前复权可以减少送转分红造成的机械跳价，none/backward等口径则有各自用途。需要点时复现时，要保存取数时点与快照，价格曲线连续不能代替完整的公司行动和现金记账。

##### 5. 多年数据分段，首末段不能越界

```python
def get_long_daily(symbol, first_day, last_day, period="1d", capacity=1000):
    if period != "1d":
        raise ValueError("按年分段只用于此处日线示例；分钟线须另设更小粒度")
    first, last = shanghai_midnight(first_day), shanghai_midnight(last_day)
    if first > last:
        raise ValueError("日期倒置")
    pieces = []
    checks = []
    for year in range(first.year, last.year + 1):
        begin = max(first, shanghai_midnight(f"{year}-01-01"))
        finish = min(last, shanghai_midnight(f"{year}-12-31"))
        part, info = get_daily_period(symbol, begin, finish, capacity)
        checks.append({"year": year, "first": str(begin.date()),
                       "last": str(finish.date()), **info})
        if info["at_capacity"]:
            raise ValueError(f"{year}段达到容量，需拆小并核查")
        if not part.empty:
            pieces.append(part)
    if not pieces:
        return pd.DataFrame(), pd.DataFrame(checks)
    combined = pd.concat(pieces, ignore_index=True)
    if combined["trade_date"].duplicated().any():
        raise ValueError("合并有同日记录，不能直接删除来掩盖内容冲突")
    combined = combined.sort_values("trade_date").reset_index(drop=True)
    return combined, pd.DataFrame(checks)

long_data, checks = get_long_daily("600519.SH", "2024-01-01", "2026-09-30")
print("合并行数:", len(long_data))
print(checks.to_string(index=False))
```

如果要到2026年9月，末段就应截止9月30日，不能循环到年末后忘记再裁剪。简单去重也有风险：同日两条若价格不同，是数据冲突或快照差异，需要明确解决规则，不宜静默取第一条。

对于5分钟等高密度序列，一整年显然不能按日线的1000根容量假设处理。应按天或周规划小段，使用相应的时间列核对，考虑交易时段、接口回溯范围与速率限制。本文的按年函数主动限制为日线，避免把一种分段规则误套所有周期。

曾有历史示例记录2024年1月至2026年9月一次取到666行，但本文没有重跑这个结果。它不保证当前任意账号都能读取同样范围，也不能代替这次查询的完整性审查。单次请求已经足够时可以不拆段，分段只是容量管理方法。

##### 6. 常见问题（FAQ）

**Q：1. 毫秒参数为什么仍可能取不到数据？**

**A：** 除了秒和毫秒的单位，还要核查时区、标的、日期顺序、账号权限及服务端历史覆盖范围。空响应只能说明这次请求没有返回记录，不能单独诊断具体原因。

**Q：2. 区间请求还需要count吗？**

**A：** 建议明确指定。日期限制时间，count限制条数，两者同时影响结果；历史默认约100根的现象提示了截断风险，但具体默认值仍应以当前实际版本为准。

**Q：3. 从某天读到现在怎样指定？**

**A：** 起点用该日期的有时区零点，终点用当前绝对时刻，均转毫秒。示例仍给出1000容量；是否完整和末根是否收盘需另外检查。

```python
until_now = qd.klines.get(
    "600519.SH", period="1d", start_time=milliseconds("2026-09-01"),
    end_time=milliseconds(pd.Timestamp.now(tz=MARKET_TZ)),
    count=1000, adjust="forward", to_dataframe=True)
```

**Q：4. 读取长区间是否有费用门槛？**

**A：** 访问权限、历史深度与调用额度以当前QuantDash账号和官方说明为准。先核对少量授权请求的返回，再设计批量范围，不根据历史套餐描述推断当前权益。

##### 7. 小结

固定日期查询最重要的是让样本定义可以被复查：时间戳有时区和单位，容量显式，首尾分段不越界，重复与缺失有记录。这样取到的才是经过检查的研究输入，而不只是一个非空DataFrame。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-11_1500_A_csdn -->
#### CSDN

来源：Sheet2 第91行｜如何用 Python 给双均线策略加趋势过滤减少假信号？

标题：Python给双均线加MA120过滤：统一预热、次日开盘和成本对照

摘要：完整比较5/20双均线与MA120入场过滤，统一预热、上一收盘信号下一开盘成交，含万13成本、订单/回撤与同起止基准。

正文：

**一句话回答：**以MA5上穿MA20为买入观察、下穿为退出观察，在入场时额外要求收盘高于MA120，就能构造趋势过滤版。比较基础版与过滤版时，两者应从相同预热结束点开始，用上一收盘信号在下一开盘执行、扣同样成本，并与相同评价区间的买入持有对照；不能预先保证过滤会改善收益或回撤。

##### 1. 过滤的规则比“顺大势”口号更重要

双均线在震荡里可能频繁交叉，增加换手和成本。长期均线过滤尝试拒绝部分入场，但“价格高于MA120”只是规则定义，不等于已经证明大趋势将继续。拒绝一次金叉也可能错过反转初期的上涨，筛掉的未必全是假信号。

这里仅过滤进场，不把跌破MA120增加为退出条件。已经持仓时，即使收盘回到MA120下方，只要没有MA5下穿MA20的退出观察，就继续持有。若想加入长期均线止损，应另写一套规则，不能混用本例结果。

##### 2. 800根日线与5/20/120均线

```bash
python -m pip install quantdash pandas numpy
# 使用安全环境中的 QUANTDASH_API_KEY，不输出真实凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=800,
                    adjust="forward", to_dataframe=True)


def prepare_bars(frame, fast=5, slow=20, trend=120):
    if not (1 <= fast < slow <= trend):
        raise ValueError("需满足1<=fast<slow<=trend")
    d = frame[["trade_date", "open", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for c in ["open", "close"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
        if not np.isfinite(d[c]).all() or d[c].le(0).any():
            raise ValueError("开收盘价不合格")
    for name, window in [("ma_fast", fast), ("ma_slow", slow), ("ma_trend", trend)]:
        d[name] = d["close"].rolling(window, min_periods=window).mean()
    d["golden"] = (d["ma_fast"] > d["ma_slow"]) & (
        d["ma_fast"].shift(1) <= d["ma_slow"].shift(1))
    d["dead"] = (d["ma_fast"] < d["ma_slow"]) & (
        d["ma_fast"].shift(1) >= d["ma_slow"].shift(1))
    d["trend_up"] = d["close"] > d["ma_trend"]
    return d

FAST, SLOW, TREND = 5, 20, 120
df = prepare_bars(raw, FAST, SLOW, TREND)
```

| 参数或条件 | 本文设置 | 具体含义 |
| --- | --- | --- |
| FAST/SLOW | 5/20 | 简单移动平均交叉，等号在上一观察侧 |
| TREND | 120 | 入场所需长期均线，可另研究200 |
| 过滤条件 | close>ma_trend | 当日收盘已知后才能判断 |
| 退出 | ma_fast下穿ma_slow | 不加长期趋势限制 |
| 成交 | 下一条日线open | 不在信号同一收盘假定成交 |
| fee | 0.0013单边 | 简化成本参数，不是实际账号费率 |

##### 3. 两套策略从同一评价起点开始

如果基础版从第20根就开始交易，而过滤版到第120根才具备长期均线，比较会混进不同预热阶段。下面统一在索引TREND的开盘开始评价，第一条可用信号来自TREND−1的收盘，两套策略在评价起点都从现金1开始，不带入更早仓位。

```python
def simulate(d, start, use_filter=False, fee=0.0013):
    if len(d) <= start or start < 1 or not (0 <= fee < 1):
        raise ValueError("评价范围或费用不合格")
    cash, shares = 1.0, 0.0
    logs, values = [], []
    for i in range(start, len(d)):
        signal, bar = d.iloc[i - 1], d.iloc[i]
        entry = bool(signal["golden"]) and (not use_filter or bool(signal["trend_up"]))
        exit_signal = bool(signal["dead"])
        px = float(bar["open"])
        if shares == 0 and entry:
            shares = cash / (px * (1 + fee))
            cash = 0.0
            logs.append({"side": "buy", "signal_date": signal["trade_date"],
                         "fill_date": bar["trade_date"], "price": px})
        elif shares > 0 and exit_signal:
            cash = shares * px * (1 - fee)
            shares = 0.0
            logs.append({"side": "sell", "signal_date": signal["trade_date"],
                         "fill_date": bar["trade_date"], "price": px})
        values.append({"date": bar["trade_date"], "equity": cash + shares * bar["close"]})
    curve = pd.DataFrame(values).set_index("date")["equity"]
    with_initial = pd.Series([1.0] + curve.tolist())
    return {"total_return": float(curve.iloc[-1] - 1),
            "max_drawdown": float((with_initial / with_initial.cummax() - 1).min()),
            "orders": len(logs), "round_trips": sum(x["side"] == "sell" for x in logs),
            "open_position": bool(shares > 0), "curve": curve, "order_log": pd.DataFrame(logs)}

base = simulate(df, TREND, use_filter=False)
filtered = simulate(df, TREND, use_filter=True)
```

先用i−1行决定动作，再用i行开盘成交，与“仓位先shift、开盘收益又shift”的混合写法相比，订单时间更容易核对。当天买入后会计入开盘到当天收盘的估值变化；最后一个收盘的新信号没有下一根开盘，因而不会被执行。

相邻记录可能跨停牌或缺失交易日，“下一条日线开盘”不自动等同下一市场交易日。这里也没有模拟涨跌停排队、开盘不可成交、整数手、价格冲击及完整T+1规则。复权价格与小数份额是连续价格教学模型，不是实盘撮合或公司行动逐项记账。

##### 4. 同起止基准、回撤和交易计数

```python
FEE = 0.0013
benchmark_shares = 1.0 / (float(df["open"].iloc[TREND]) * (1 + FEE))
benchmark_return = benchmark_shares * float(df["close"].iloc[-1]) - 1
for name, report in [("基础", base), ("趋势过滤", filtered)]:
    print(name, {k: report[k] for k in ["total_return", "max_drawdown", "orders", "round_trips", "open_position"]})
print("同起止买入持有(扣买入成本、期末估值):", benchmark_return)
print("评价区间:", df["trade_date"].iloc[TREND], df["trade_date"].iloc[-1])
```

单边订单数不等于完整交易轮数，期末仍持仓时不能用订单数整除2来假装已经平仓。基准也在相同起点开盘买入，按相同末日收盘估值，扣同一买入成本；两套策略与基准都没有强制在末日卖出，因此没有额外虚构卖出费用。

最大回撤从初始1及后续收盘估值计算，包含初期费用影响，但不包含盘中更深回撤。还应先确认末根日线已经结束。本文没有运行取数或模拟，不提供新收益、回撤、交易次数，也不声称过滤后已经改善。

##### 5. 过滤器的取舍与参数检验

拒绝某些入场通常意味着更少的暴露机会，但留下的交易可能更差，也可能错过强反转初期；总收益和最大回撤都不能事先保证变好。比较时应查看订单、错过区间与现金比例，不能把“不交易”自动命名为“避免了亏损”。

MA120与MA200都可研究，200个交易观察不等于完整一年。改参数时需同步预热与共同评价区间，避免基础版、过滤版和基准起点不同。5/20/120只是固定示例，不应围绕单只股票、单段历史挑出最好参数后宣称稳定有效。

成本0.0013是简化的单边成交金额费率。若把它近似包含手续费和滑点，需要清楚说明，不能同时把滑点又作为成交价惩罚重复计入。真实费用、停牌与涨跌停约束仍需独立建模，多标的、多阶段和样本外检查也不能省略。

##### 6. 常见问题（FAQ）

**Q：1. 趋势过滤一定提升表现吗？**

**A：** 不一定。它改变了入场集合与资金暴露，可能减少部分震荡交易，也可能错过获利机会。收益、回撤和风险调整表现都要在一致时间与成本下重新验证。

**Q：2. MA120与MA200怎么选？**

**A：** 周期越长通常越滞后，选取应服从事先定义的研究问题与稳健性检查。120约半年观察，200不精确等于一年；更换窗口后必须重新对齐评价起点。

**Q：3. 为什么退出没有长期均线条件？**

**A：** 因为本例只研究入场过滤，基础死叉退出保持一致，才能解释变化来自哪里。若同时改退出规则，就成为另一组策略比较，应明确区分。

**Q：4. 多标的回测有何数据权限要求？**

**A：** 历史长度、标的池与批量范围以当前QuantDash账号及官方说明为准。本文不承诺套餐门槛、免费数量或批量性能，先核对所需字段和数据范围。

##### 7. 小结

长期趋势过滤能否改善双均线策略，应该让统一的实验条件回答。固定入场与退出定义，保留下一开盘订单日志、共同预热和基准，再解释成本、持仓与回撤差异，才能避免用一个“过滤假信号”的名字替代证据。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第70行｜如何用 Python 分析股票收益率分布？（偏度、峰度与"尖峰厚尾"）

标题：Python分析日收益分布：偏度、超额峰度、直方图与正态Q-Q图

摘要：完整实现500根日简单收益的均值、样本波动、偏度、超额峰度与极值，保留两股历史表并给出直方图/正态Q-Q绘图。

正文：

**一句话回答：**对同口径日简单收益计算均值、样本标准差、偏度与超额峰度，再查看极端值和分布图，可描述样本与正态基准的差异。pandas的kurtosis返回正态基准为0的超额峰度；正的样本峰度提示尾部大偏差值得关注，但不能单靠一个数证明完整分布形状或所有阈值上的尾部概率。

##### 1. 不把正态假设当默认真相

不少简化风险模型借助正态分布描述收益，但实际样本可能有偏斜、大幅离群值和随时间变化的波动。即使均值和标准差相近，两组收益的极端损失也可能不同；只有日波动率并不足以描述全部风险。

“尖峰厚尾”是常见概括，但超额峰度衡量的是标准化四阶矩相关特征，对尾部大偏差非常敏感。它不唯一决定中间是否更尖、左右两侧是否同时更厚，也不能从有限样本的高值推出未来某个阈值的精确概率。

##### 2. 取500根日线，保留实际收益样本数

```bash
python -m pip install quantdash pandas numpy matplotlib scipy
# 使用安全环境中的 QUANTDASH_API_KEY，不打印密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()


def daily_simple_returns(symbol, count=500):
    d = qd.klines.get(symbol, period="1d", count=count,
                      adjust="forward", to_dataframe=True)
    if d is None or d.empty:
        raise ValueError("没有可用日线")
    d = d[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").set_index("trade_date")
    if d.index.hasnans or d.index.has_duplicates:
        raise ValueError("日期缺失或重复")
    c = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(c).all() or c.le(0).any():
        raise ValueError("收盘价不合格，不用填补价格制造收益")
    return c.pct_change(fill_method=None).dropna()

ret = daily_simple_returns("600519.SH", 500)
```

500个价格最多产生499个相邻收益，实际返回不足500时还会更少。前复权减少公司行动的机械跳变，但仍要核对数据修订、停牌和缺日；相邻价格间若跨多个市场交易日，就不是一个标准日收益，不能直接混入日频统计而不说明。

本文使用简单收益。若使用`log(1+r)`形成对数收益，应把后续表格和历史结果一并改为相同定义，不能只为画图方便在中间换序列。请求最新数据时还应确认最后日线已经完成。

##### 3. 分布统计与不可定义情况

```python
def return_distribution(returns):
    r = pd.to_numeric(returns, errors="raise").dropna().astype(float)
    if not np.isfinite(r).all() or len(r) < 4:
        raise ValueError("至少4个有限收益，且要有足够样本才适合解释高阶矩")
    sd = float(r.std(ddof=1))
    nonconstant = sd > 0
    return {"n": len(r),
            "first_date": str(r.index[0]), "last_date": str(r.index[-1]),
            "mean_pct": float(r.mean()) * 100,
            "std_pct": sd * 100,
            "skew": float(r.skew()) if nonconstant else None,
            "kurt_excess": float(r.kurtosis()) if nonconstant else None,
            "min_pct": float(r.min()) * 100,
            "max_pct": float(r.max()) * 100}

print(return_distribution(ret))
for symbol in ["600519.SH", "000001.SZ"]:
    print(symbol, return_distribution(daily_simple_returns(symbol, 500)))
```

| 统计量 | 本文口径 | 正态参考与限制 |
| --- | --- | --- |
| mean | 日简单收益算术均值 | 不是累计或年化收益 |
| std | ddof=1样本日标准差 | 衡量分散，不描述全部尾部风险 |
| skew | pandas样本偏度 | 正态基准0；接近0不证明正态或完全对称 |
| kurt_excess | pandas超额峰度 | 正态总体基准0；未减3的峰度基准是3 |
| min/max | 样本最差/最好单日收益 | 只是已观察极值，不是未来涨跌边界 |

对常数序列，标准差为0，标准化高阶矩没有通常的解释，代码用None保留不可定义。四个观察只是算法最低可用门槛，绝不表示样本已足够估计尾部；高阶矩在短样本和重尾条件下可能非常不稳定。

正偏度表示右侧较大偏差对三阶矩的贡献更突出，负偏度对应左侧；它不等于上涨天数更多或下跌概率更高。均值、方向频次和分布偏斜是不同统计信息。

##### 4. 历史两股表格只能说明当时样本

以下是约500条价格观察的历史演示记录，没有在本文重新取数，也缺完整起止区间供逐项复现。它不是当前行情、不是本版函数的实测输出。

| 历史标的 | 日均收益 | 日标准差 | 偏度 | 超额峰度 | 单日最差/最好 |
| --- | --- | --- | --- | --- | --- |
| 贵州茅台600519.SH | 0.004% | 1.56% | 1.52 | 8.78 | -7.42% / +9.29% |
| 平安银行000001.SZ | 0.051% | 1.26% | -0.07 | 10.03 | -9.32% / +6.92% |

这组历史数据的高超额峰度提醒我们注意大幅偏差，偏度1.52与-0.07也展示了不同程度的样本不对称。但不能由两个个股、一个窗口直接证明所有股票收益在任意时期都遵循同一分布，更不能仅凭-0.07认定完全对称。

某一天的大涨大跌可以显著改变偏度和峰度。应先核对是否数据错误、公司行动或真实事件；不能为了得到好看的正态拟合就随意删掉不利极值。若做截尾或稳健估计，需要同时保存处理规则与处理前统计。

##### 5. 直方图叠加同均值、标准差正态密度

```python
import matplotlib.pyplot as plt
from scipy import stats

r = ret.to_numpy(dtype=float)
mu, sigma = float(ret.mean()), float(ret.std(ddof=1))
if sigma <= 0 or len(r) < 4:
    raise ValueError("无足够非退化收益用于分布图")
x = np.linspace(r.min(), r.max(), 400)
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
axes[0].hist(r, bins=30, density=True, alpha=0.6, label="Observed returns")
axes[0].plot(x, stats.norm.pdf(x, loc=mu, scale=sigma), label="Normal reference")
axes[0].set_xlabel("Daily simple return")
axes[0].set_ylabel("Density")
axes[0].legend()
stats.probplot(r, dist="norm", plot=axes[1])
axes[1].set_title("Normal Q-Q reference")
fig.tight_layout()
fig.savefig("return_distribution.png", dpi=150)
plt.close(fig)
```

直方图对分箱数敏感，Q-Q图的尾部弯曲可以帮助观察偏离，但两张图都不是正式正态性检验。正态曲线参数由同一份样本估计，Q-Q参考线也是拟合展示，不提供未来尾部概率保证。本文没有执行绘图或统计，也没有生成这张图片。

若进一步做检验，要考虑样本量、时序依赖和波动变化，而不是机械套一个独立同分布检验就宣称分布真相。风险评估还需要分位损失、下行特征、压力情景与模型验证等信息。

##### 6. 对风险模型意味着什么

当数据尾部与拟合正态差异较大时，正态近似的某些风险估计可能不足，应核对具体分位与压力情景。但不能泛化为“所有置信度的VaR或所有期权价格都会被低估”；实际收益分布与期权风险中性定价分布也不是同一个概念。

日标准差是日频统计，不在表格里偷偷乘√252年化。样本区间、价格口径、简单或对数收益和标准差自由度都应记录，跨股票、跨库或跨年份比较才有意义。尤其峰度口径有0与3的基准差异，单看字段名kurt不能推断是否减3。

##### 7. 常见问题（FAQ）

**Q：1. 超额峰度大于0具体说明什么？**

**A：** 它表示该口径的四阶矩特征高于正态总体参考，常提示尾部大偏差值得检查。有限样本的高值不能独立证明中心一定更尖，或所有阈值的两侧尾部概率都更大。

**Q：2. 偏度为正、为负怎样解释？**

**A：** 分别表示右侧或左侧较大偏差的三阶矩贡献更突出。它不是上涨/下跌频率，接近0也不等于已经证明对称或正态。

**Q：3. 怎么更直观看分布差异？**

**A：** 可同时看直方图、同均值标准差正态密度和正态Q-Q图。分箱和样本量会影响外观，应结合数据检查与适合时序结构的检验，不能只凭图形下结论。

**Q：4. 读取500根日线有什么权限要求？**

**A：** 以当前QuantDash账号的标的、历史范围和额度说明为准。500是示例请求长度，不是固定免费配额，也不保证任意标的返回相同记录数。

##### 8. 小结

收益分布分析先要统一样本与统计定义，再用高阶矩和图形提供描述证据。保留极值、解释峰度基准、承认有限样本和时序变化，比用“尖峰厚尾”一句话替代风险验证更有价值。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第91行｜如何用 Python 给双均线策略加趋势过滤减少假信号？

标题：双均线加一道长期趋势条件，会更好吗？用同区间回测比较5/20/120

摘要：完整比较5/20双均线与MA120入场过滤，统一预热、上一收盘信号下一开盘成交，含万13成本、订单/回撤与同起止基准。

正文：

**一句话回答：**可以把MA5上穿MA20的入场，再加上“信号日收盘高于MA120”的条件，而死叉退出保持不变。是否更好要在相同预热、同一评价区间、下一开盘执行和相同成本下比较，不能因为条件叫“趋势过滤”就认为被拒绝的交易必定无效。

##### 1. 拒绝一次金叉，也可能拒绝一次机会

双均线在来回震荡时可能频繁切换仓位，费用会累积。长期均线条件希望限制逆势入场，但它只能表达当前价格相对过去平均的位置，无法保证未来趋势继续。强反转初期价格尚未站上长期均线时，也可能恰好错过上涨。

本例不额外规定跌破MA120就卖。持仓后仍等待MA5下穿MA20退出，因此只改变入场条件。若把长期均线同时当止损线，就不能把收益变化全归因于“过滤进场”，需要另设实验。

##### 2. 准备同一份800根日线

```bash
python -m pip install quantdash pandas numpy
# 在安全环境提供 QUANTDASH_API_KEY，稿件里不填写真实值。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
source = qd.klines.get("600519.SH", period="1d", count=800,
                       adjust="forward", to_dataframe=True)


def indicators(frame, fast=5, slow=20, trend=120):
    if not (1 <= fast < slow <= trend):
        raise ValueError("均线长度顺序不正确")
    k = frame[["trade_date", "open", "close"]].copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("交易日期存在空值或重复")
    for name in ["open", "close"]:
        k[name] = pd.to_numeric(k[name], errors="coerce")
        if not np.isfinite(k[name]).all() or k[name].le(0).any():
            raise ValueError("无法用缺失或非正价格模拟")
    k["fast"] = k["close"].rolling(fast, min_periods=fast).mean()
    k["slow"] = k["close"].rolling(slow, min_periods=slow).mean()
    k["trend"] = k["close"].rolling(trend, min_periods=trend).mean()
    k["buy_cross"] = k["fast"].gt(k["slow"]) & k["fast"].shift().le(k["slow"].shift())
    k["sell_cross"] = k["fast"].lt(k["slow"]) & k["fast"].shift().ge(k["slow"].shift())
    k["above_trend"] = k["close"].gt(k["trend"])
    return k

FAST, SLOW, TREND = 5, 20, 120
bars = indicators(source, FAST, SLOW, TREND)
```

| 决策位置 | 基础版 | 过滤版 |
| --- | --- | --- |
| 空仓入场观察 | MA5上穿MA20 | 同一金叉且close>MA120 |
| 持仓退出观察 | MA5下穿MA20 | 同一死叉，不受MA120限制 |
| 形成信号 | 当天收盘数据已知后 | 趋势条件也只用当天已知数据 |
| 交易执行 | 下一条日线开盘 | 同时刻、同成本假设 |
| 评价开始 | 120条均线已完成预热后的开盘 | 与基础版和基准一致 |

均线相等时不直接触发当前金叉或死叉，上一观察可相等。这个边界与使用大于等于作为当前条件的系统不同，验证软件结果时也要对齐，而不是只比较“5和20”两个数字。

##### 3. 订单顺序比单纯shift更容易核查

```python
def run_strategy(bars, first_fill=120, filtered=False, fee=0.0013):
    if first_fill < 1 or len(bars) <= first_fill or not (0 <= fee < 1):
        raise ValueError("评价区间或费率无效")
    balance, units = 1.0, 0.0
    transactions, path = [], []
    for i in range(first_fill, len(bars)):
        known = bars.iloc[i - 1]
        next_bar = bars.iloc[i]
        allow_entry = bool(known["buy_cross"]) and (
            not filtered or bool(known["above_trend"]))
        open_px = float(next_bar["open"])
        if units == 0 and allow_entry:
            units = balance / (open_px * (1 + fee))
            balance = 0.0
            transactions.append({"action": "buy", "signal": known["trade_date"],
                                 "fill": next_bar["trade_date"], "price": open_px})
        elif units > 0 and bool(known["sell_cross"]):
            balance = units * open_px * (1 - fee)
            units = 0.0
            transactions.append({"action": "sell", "signal": known["trade_date"],
                                 "fill": next_bar["trade_date"], "price": open_px})
        path.append({"date": next_bar["trade_date"],
                     "wealth": balance + units * next_bar["close"]})
    equity = pd.DataFrame(path).set_index("date")["wealth"]
    plus_initial = pd.Series([1.0] + equity.tolist())
    return {"return": float(equity.iloc[-1] - 1),
            "mdd": float((plus_initial / plus_initial.cummax() - 1).min()),
            "one_way_orders": len(transactions),
            "closed_trades": sum(t["action"] == "sell" for t in transactions),
            "holding_at_end": bool(units > 0),
            "equity": equity, "orders": pd.DataFrame(transactions)}

base = run_strategy(bars, first_fill=TREND)
with_filter = run_strategy(bars, first_fill=TREND, filtered=True)
```

这个循环在第i天开盘只看第i−1天已经结束的收盘信号。开盘完成买入后，持有资产按当天收盘估值；样本末日收盘新出现的信号没有下一根开盘，不能凭空执行。

两套策略都从共同起点现金1开始，而不是让基础版在预热期先赚一段、过滤版还没开始。起点之前的数据只用于计算指标。若研究带入历史仓位的另一种实验，也应让双方都遵守明确的相同规则。

##### 4. 用同起止、同估值的基准比较

```python
FEE = 0.0013
benchmark_units = 1 / (float(bars["open"].iloc[TREND]) * (1 + FEE))
buy_hold = benchmark_units * float(bars["close"].iloc[-1]) - 1
for name, result in [("双均线", base), ("增加趋势条件", with_filter)]:
    print(name, {k: result[k] for k in ["return", "mdd", "one_way_orders", "closed_trades", "holding_at_end"]})
print("同一段买入持有，扣初始买入费后估值:", buy_hold)
print("起止日期:", bars["trade_date"].iloc[TREND], bars["trade_date"].iloc[-1])
```

订单数包含买与卖，完整交易数以实际卖出次数统计。期末未卖的仓位仍是未平仓估值，不把订单数除2就称为全部交易已完成。基准也不在末日强行卖出，所以没有额外卖出费；这样的对照与用不同日期的收盘涨幅拼在一起不同。

最大回撤包含初始1和各日收盘财富，能反映买入成本后的初期损失，但不会捕捉盘中最低点。需要先核实最后一根是否已收盘。本文没有执行行情请求或回测，没有新收益、回撤或交易数可以展示。

##### 5. 这个模型还没有覆盖哪些现实条件

它允许小数份额，以复权开盘价模拟执行，没有逐项处理现金分红与股份变化、整数手、开盘无成交、涨跌停排队、价格冲击和完整交易制度。相邻记录若跨停牌或缺日，“下一条开盘”也不等于一个标准交易日后的可成交开盘。

0.0013作为简化单边成本，是教学参数，不是任何账户的真实费率。若它被用来近似吸收滑点，就需要说明，避免又在价格里扣同一部分成本。实际订单回放还需要不同的执行数据与规则。

MA120或MA200都应在多区间、多标的及样本外检查。长窗口一般更滞后，但不保证更安全；200条观察也不是严格一年。过滤可能留下更差的交易、丢掉早期上涨，所以收益和回撤能否改善必须由统一模型下的结果回答，不能先验保证“通常一定更好”。

##### 6. 常见问题（FAQ）

**Q：1. 加过滤就会少亏或多赚吗？**

**A：** 规则只改变了允许入场的条件，无法保证剩余交易更优。应同时看收益、回撤、现金时间与错过的交易，并纳入执行和成本约束。

**Q：2. 长期均线为什么用120，也有人用200？**

**A：** 这是不同观察长度的选择，不是统一最优值。可以事先指定若干窗口做稳健性比较，修改后同步预热与评价起点，不要只保留历史表现最好的一组。

**Q：3. 为什么退出不也看长期趋势？**

**A：** 为了隔离“入场多一道条件”的影响，退出保持同一死叉规则。把退出条件也更改后，就应当作另一个策略版本重新比较。

**Q：4. 获取多只股票历史有什么要求？**

**A：** 以当前QuantDash账号的标的、历史与批量权限为准。先检查实际字段和覆盖，再设计研究规模，不承诺固定免费额度或套餐门槛。

##### 7. 小结

趋势条件有没有价值，不能由它的名字决定。把双方放在同一条时间轴、同一预热和成本下，明确收盘知道信号、下一开盘执行，再保留订单与未平仓状态，才能得到可复核的策略差异。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-11_1300_B_csdn -->
#### CSDN

来源：Sheet2 第88行｜如何用 Python 判断一只股票“追涨”还是“抄底”更有效？

标题：Python研究收益率自相关与方差比：动量、反转和统计参考线

摘要：完整实现收益lag1至5、自相关近似参考线、2/5/10期方差比、五股500根批量与250日滚动研究，区分描述统计和策略收益。

正文：

**一句话回答：**可用日收益率的lag-1至lag-5自相关及2/5/10期方差比，观察某段历史中的持续或反转倾向。但负相关不直接证明“抄底更赚钱”，正相关也不证明“追涨有效”；近似统计参考线、样本稳定性与真实策略成本必须分别检查。

##### 1. 把“追涨还是抄底”变成可检验的问题

收益率自相关比较的是相邻或相隔若干观察的收益是否相关，不是股价水平的相关。若lag-1为负，上一日较高收益在样本里倾向与下一日较低收益相伴；正值则是同向变化倾向。这些都是统计关联，不能据此声称明天必然反转或延续。

一套策略还涉及阈值、持有期、交易时点、费用、涨跌停与风险预算。即使相关性存在，幅度也可能小到不足以覆盖交易成本。本文保留方向研究的完整计算，不把标签变成个股买卖建议。

##### 2. 取750根日线，建立简单收益和对数收益

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY在安全环境中配置，不打印真实值。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=750,
                    adjust="forward", to_dataframe=True)


def returns_from_bars(bars):
    d = bars[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").set_index("trade_date")
    if d.index.hasnans or d.index.has_duplicates:
        raise ValueError("日期缺失或重复")
    c = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(c).all() or (c <= 0).any():
        raise ValueError("价格非正或缺失，不能用填充值替代")
    simple = c.pct_change(fill_method=None).dropna()
    log_return = np.log(c).diff().dropna()
    return simple, log_return

ret, log_ret = returns_from_bars(raw)
```

自相关沿用日简单收益；方差比需要把多期收益相加，因此另用对数收益构造可加的q期收益。对简单收益直接滚动求和只是小收益近似，不是精确复合收益。两种序列在程序里分开，避免同一个ret变量悄悄换了定义。

前复权有助于减少公司行动产生的机械价格跳变，但它并不自动解决停牌、缺日和点时可复现问题。这里的lag按相邻记录计数；若记录之间跨多个交易日，需要先核对实际日历和收益间隔，不能把所有间隔都当一个标准日。

##### 3. 计算多阶自相关并保留不可定义值

```python
def autocorrs(r, lags=5):
    if not isinstance(lags, int) or lags < 1:
        raise ValueError("lags须为正整数")
    clean = pd.to_numeric(r, errors="raise").dropna().astype(float)
    if not np.isfinite(clean).all():
        raise ValueError("收益包含非有限值")
    out = {}
    for k in range(1, lags + 1):
        pair = pd.concat([clean, clean.shift(k)], axis=1).dropna()
        value = (clean.autocorr(lag=k) if len(pair) >= 3
                 and pair.iloc[:, 0].std() > 0 and pair.iloc[:, 1].std() > 0 else np.nan)
        out[f"lag{k}"] = float(value) if pd.notna(value) else None
    return out


def direction_reference(r):
    clean = r.dropna()
    n = len(clean)
    if n < 3 or clean.std(ddof=1) == 0:
        return {"n": n, "lag1": None, "threshold": None, "label": "不可判断"}
    value = clean.autocorr(lag=1)
    threshold = 1.96 / np.sqrt(n)
    if not np.isfinite(value):
        return {"n": n, "lag1": None, "threshold": threshold, "label": "不可判断"}
    label = ("负相关参考线外" if value < -threshold else
             "正相关参考线外" if value > threshold else "未超出近似参考线")
    return {"n": n, "lag1": float(value), "threshold": float(threshold), "label": label}

print(autocorrs(ret, 5))
print(direction_reference(ret))
```

| 统计量 | 问题 | 限定解释 |
| --- | --- | --- |
| lag-1自相关 | 相邻收益是否相关 | 负值偏反转，正值偏持续，均非收益保证 |
| lag-2至lag-5 | 关联是否衰减或呈周期 | 多阶检验增加偶然发现机会 |
| ±1.96/√N | 粗略白噪声参考线 | 不是任意金融收益下都有效的显著性检验 |
| 样本量N | 估计用了多少观察 | 记录多不代表行情制度或分布稳定 |

`±1.96/√N`是常见近似参照，依赖零自相关、较理想噪声等条件。异方差、序列依赖、重尾及同时筛许多股票，都会改变误判率。越过参考线可以提示进一步研究，不能在没有稳健标准误、多重比较控制或样本外检验时直接宣布“显著有效”。

同样，未越线并不能证明价格是随机游走，只表示在这一粗略检查下没有足够证据拒绝所看的关系。随机游走涉及更强的过程假设，不应简化成一个小lag-1数值。

##### 4. 用可加收益计算方差比

```python
def variance_ratio(log_returns, q=5):
    if not isinstance(q, int) or q < 2:
        raise ValueError("q须为至少2的整数")
    r = pd.to_numeric(log_returns, errors="raise").dropna().astype(float)
    if not np.isfinite(r).all() or len(r) < q + 2:
        return np.nan
    var1 = r.var(ddof=1)
    if not np.isfinite(var1) or var1 <= 0:
        return np.nan
    aggregated = r.rolling(q, min_periods=q).sum().dropna()
    return float(aggregated.var(ddof=1) / (q * var1))

for q in (2, 5, 10):
    value = variance_ratio(log_ret, q)
    print({"q": q, "VR": value})
```

VR(q)比较q期可加收益的方差与q倍单期方差。总体意义下，低于1可能对应加权自相关的负贡献，高于1可能对应正贡献；它不只由lag-1决定，所以不同q与单阶相关可能给出不同侧面。

这里的滚动q期样本彼此重叠，估计值也有有限样本偏差。仅凭VR=0.99就贴“均值回归”标签没有统计依据；这不是完整的异方差稳健方差比检验，代码只输出描述量，不输出伪造p值或确定策略结论。

##### 5. 批量研究五只股票，固定观察截止日

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(codes, period="1d", count=500,
                       adjust="forward", to_dataframe=True)


def compare_basket(batch, symbols, target_date):
    rows = []
    target = pd.Timestamp(target_date)
    for symbol in symbols:
        try:
            k = batch.get(symbol)
            if k is None or k.empty:
                raise ValueError("未返回日线")
            k = k.copy()
            k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
            k = k.loc[k["trade_date"] <= target]
            r, logs = returns_from_bars(k)
            if r.empty or r.index[-1].normalize() != target.normalize():
                raise ValueError("缺少目标收盘日，不能用旧日期混排")
            item = direction_reference(r)
            rows.append({"symbol": symbol, "date": str(target.date()), **item,
                         "VR2": variance_ratio(logs, 2), "VR5": variance_ratio(logs, 5),
                         "VR10": variance_ratio(logs, 10)})
        except (ValueError, KeyError, TypeError) as exc:
            rows.append({"symbol": symbol, "label": "数据不合格", "error": str(exc)})
    return pd.DataFrame(rows)

# 仅展示如何指定已结束的交易日，本文未查询该日行情。
print(compare_basket(data, codes, "2026-12-10").to_string(index=False))
```

请求500根是容量选择，不保证每只股票恰有499个日收益。上市时间、停牌和缺日需要保留说明；异常记录不应被静默删除后让剩余股票看起来覆盖全样本。若做全市场研究，还涉及当前股票池的幸存者偏差和更多重复检验问题。

##### 6. 时间变化与真实回测仍然必要

可以用250日滚动窗口观察lag-1是否稳定。250个收益常被用作约一年的起点，并不是“至少250就足够可靠”的统计保证；更长样本降低某些估计噪声，也可能混合完全不同的市场阶段。

```python
rolling_lag1 = ret.rolling(250, min_periods=250).apply(
    lambda window: pd.Series(window).autocorr(lag=1), raw=True)
print(rolling_lag1.tail(5))
```

日频关系不能直接迁移到周频或分钟频率；微观结构、停牌间隔与交易成本可能改变可用性。不要把“A股整体更偏某种风格”当成未经检验的前提。方向统计只能用于提出研究假设，策略需另定规则、避免未来信息，并在一致执行和成本口径下做样本外回测。

##### 7. 常见问题（FAQ）

**Q：1. lag-1为负究竟能说明什么？**

**A：** 它说明该段样本里相邻收益存在反向关联倾向，强度与可靠性还要进一步评估。它不等于某次下跌后必涨，也不足以证明低吸策略的净收益优于追涨。

**Q：2. VR低于1或高于1怎么读？**

**A：** 分别提示q期波动累积小于或大于单期方差线性累积的描述关系，可能对应负或正的加权自相关。需要统一可加收益定义、q与重叠处理；单凭大小不构成显著性结论。

**Q：3. 250个观察是否就够了？**

**A：** 250日可作为初步窗口，但可靠性取决于效应大小、分布、结构变化与检验设计。既要避免很短样本的噪声，也要检查长样本混合不同阶段的问题。

**Q：4. 批量研究是否要付费？**

**A：** QuantDash当前的标的、历史深度、批量范围和额度以账号权限与官方说明为准。不要依据历史套餐名称推断能否覆盖全市场，也不承诺接口速度。

##### 8. 小结

自相关和方差比可以为持续或反转研究提供描述证据，但“统计倾向”“近似参考线”“策略净收益”是三个层次。先清理收益口径与时间间隔，再检查稳定性和统计假设，最后用完整回测判断，才能避免把一个标签当成交易答案。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第67行｜如何用 Python 做股价历史分位选股？（筛出处于历史低位的股票）

标题：Python做股价历史分位筛选：250日排名、并列价格与批量覆盖检查

摘要：完整实现250日弱经验价格分位、低于20%筛选、150只分批与覆盖审计，说明并列、窗口不足和价格不等于估值。

正文：

**一句话回答：**本文把当前收盘在近N个价格观察中的弱经验分位定义为`窗口内价格≤当前价的条数/N×100`。固定N和截止日期后，用批量日线筛出≤20%的低位置候选；它既不是估值分位，也不能证明便宜、止跌或未来有收益。

##### 1. 历史分位与跌了多少不是一回事

最大值回撤只比较当前价和最高价的幅度，价格分位则利用窗口内每个观察的相对排序。即使两只股票距离最高点的跌幅相同，价格停留在高位、低位的时间分布也可能不同，所以分位可以补充另一种描述，却不是普遍“信息更多或一定更好”的风险指标。

必须把不等式方向写对：代码数的是历史价格不高于当前价的比例，不是当前价不高于历史价格的比例。前者越小表示当前价在窗口里越靠下；把两边说反，选股方向就会反转。

| 参数或定义 | 示例设置 | 注意事项 |
| --- | --- | --- |
| n | 250，可对照60/120/500 | 必须有完整N条有效观察，不悄悄缩短 |
| 分位 | 弱经验CDF，包含当前价 | 相同价格都计入≤，与其他并列处理不同 |
| 低位置阈值 | ≤20 | 位置筛选，不等于低估 |
| 高位置阈值 | ≥80 | 不等于已触及前高或一定将回落 |
| adjust | forward | 同口径比较，注意复权快照可变 |
| batch_size | 150 | 分批选择，不保证避免限频 |

##### 2. 定义足够明确的价格分位函数

```bash
python -m pip install quantdash pandas numpy
# API凭证从安全环境的 QUANTDASH_API_KEY读取。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()


def price_percentile(close, n=250):
    if not isinstance(n, int) or n < 1:
        raise ValueError("n须为正整数")
    values = pd.to_numeric(close, errors="coerce").astype(float)
    if len(values) < n:
        raise ValueError(f"不足{n}条观察，不与完整窗口股票混排")
    window = values.iloc[-n:]
    if not np.isfinite(window).all() or (window <= 0).any():
        raise ValueError("窗口内存在缺失或非正价格")
    current = float(window.iloc[-1])
    return float((window <= current).mean() * 100)
```

由于当前价也在分母中，250日窗口的唯一最低价对应0.4%，不是0%。若250个价格完全相同，所有价格都≤当前价，这个定义得到100%，而不是50%或0%；如果要对并列值使用中位秩，需要明确改变指标约定，不能仍沿用同一历史结果。

这也不是`(当前价-最小值)/(最大值-最小值)`的区间归一化。一个是排序频次，一个是幅度距离，后者在全常数窗口还会遇到分母0。不同指标应分别命名。

##### 3. 单批计算，缺数据和不足窗口单列

```python
def percentile_screen(symbols, target_date, count=250, n=250, thr=20.0):
    if count < n or not (0 <= thr <= 100):
        raise ValueError("count须覆盖n，阈值须在0至100")
    symbols = list(dict.fromkeys(symbols))
    bt = qd.klines.batch(symbols, period="1d", count=count,
                         adjust="forward", to_dataframe=True)
    target = pd.Timestamp(target_date)
    rows, audit = [], []
    for symbol in symbols:
        try:
            frame = bt.get(symbol)
            if frame is None or frame.empty:
                raise ValueError("接口未返回该标的")
            d = frame[["trade_date", "close"]].copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("交易日期缺失或重复")
            d = d.loc[d["trade_date"] <= target].sort_values("trade_date")
            if d.empty or d["trade_date"].iloc[-1].normalize() != target.normalize():
                raise ValueError("缺少指定已收盘日，不使用陈旧价格")
            pct = price_percentile(d["close"], n)
            rows.append({"symbol": symbol, "date": str(target.date()),
                         "window": n, "pct": pct, "low_zone": pct <= thr})
            audit.append({"symbol": symbol, "status": "valid", "available_rows": len(d)})
        except (ValueError, KeyError, TypeError) as error:
            audit.append({"symbol": symbol, "status": "unavailable", "error": str(error)})
    columns = ["symbol", "date", "window", "pct", "low_zone"]
    result = pd.DataFrame(rows, columns=columns)
    hits = result.loc[result["low_zone"].eq(True)].sort_values("pct")
    return hits.reset_index(drop=True), pd.DataFrame(audit)

# 仅作调用形式示例，没有执行此日期的扫描。
hits, audit = percentile_screen(["600519.SH", "000001.SZ"], "2026-12-10")
print(hits.to_string(index=False))
print(audit.to_string(index=False))
```

不足250条的股票不会被自动改为60日窗口再参与同一张250日排名。请求count250只是尽量取得所需容量，截止日筛选后可能不足，必须如实列入不可用记录。空结果也有固定列，避免在没有命中或全部失败时调用sort_values产生误导性的程序错误。

排序与阈值判断使用未经四舍五入的值；展示时可以另外取一位小数，不能先舍入后把20.04误判进≤20%的集合。最后一根若尚未收盘，就不应作为本例已收盘截面；target_date需要外部根据市场日历和行情状态确认。

##### 4. 全市场按150只分批，窗口长度同步传递

```python
def run_full_market(target_date, n=250, thr=20.0):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    if "symbol" not in q:
        raise ValueError("标的池缺少symbol")
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    hit_parts, audit_parts = [], []
    for i in range(0, len(symbols), 150):
        chunk = symbols[i:i + 150]
        # n改为500时count也必须增大，不能仍停在默认250。
        hits, audit = percentile_screen(chunk, target_date, count=n, n=n, thr=thr)
        hit_parts.append(hits)
        audit_parts.append(audit)
    hit_columns = ["symbol", "date", "window", "pct", "low_zone"]
    combined = (pd.concat(hit_parts, ignore_index=True) if hit_parts
                else pd.DataFrame(columns=hit_columns))
    coverage = (pd.concat(audit_parts, ignore_index=True) if audit_parts
                else pd.DataFrame(columns=["symbol", "status"]))
    return combined.sort_values("pct").reset_index(drop=True), coverage

# full_hits, coverage = run_full_market("2026-12-10", n=250, thr=20.0)
# print(full_hits.head(20).to_string(index=False))
# print(coverage["status"].value_counts())
```

150只是分批容量示例，不是保证不触发限频的值。应遵循实际接口响应、账号额度和退避要求；若一批请求本身抛异常，上面函数会停止，需要保留已完成批次后按服务规则处理，不能把部分返回冒充全市场完成。

“全市场”也限于本次标的池实际覆盖范围。用今天仍上市的股票研究过去，会引入幸存者偏差；个股停牌与记录缺口还可能让250条价格不覆盖同样的市场交易天数。这些问题不能通过单纯扩大count自动消除。

##### 5. 历史演示与解释限制

一组10只股票的历史演示曾记录分位约0.4%到95.6%，用于说明低到高的排序结果。本文没有复算这组数据，没有完整样本与时间清单，也没有执行全市场扫描，所以它不是当前分位范围或这次代码的真实输出。

低价格分位只表示这段价格分布中的位置。公司基本面持续变差时，价格可以不断创新低并长期处在低分位；这与PE/PB等估值分位不是一回事。估值分位需要独立、可比且点时正确的基本面数据，亏损导致的PE等异常也不能机械排序。

60日、250日和500日回答的是不同窗口的问题，不能混用后比较高低。前复权减少公司行动造成的错位，但历史复权快照可能随着后续公司行动变化，重现研究时应记录取数时点和口径。低位置候选可以作为进一步检查基本面和趋势的名单，不是入场、止损或收益承诺。

##### 6. 常见问题（FAQ）

**Q：1. 分位与从最高点跌了多少有什么区别？**

**A：** 回撤描述幅度距离，分位描述窗口中多少价格观察不高于当前价。它们使用的信息和尺度不同，价格分位不能替代最大回撤，也不能单独判断风险小。

**Q：2. 为什么不直接计算PE等估值分位？**

**A：** 本例只用行情价格。估值研究还需要基本面口径、披露时点和异常值处理；不能凭价格表生成没有来源的PE字段，或把价格低误称估值低。

**Q：3. ≤20%的股票是否可以买？**

**A：** 不能由此决定。长期下跌同样会形成低分位，需有独立投资研究、交易规则和风险评估；这里输出的是位置候选，不是买入建议。

**Q：4. 全市场批量计算需要付费吗？**

**A：** 标的池、历史长度和批量接口范围以当前QuantDash账号及官方说明为准。先核对字段、窗口和权限，不承诺具体免费数量、套餐名称或全市场运行速度。

##### 7. 小结

历史分位筛选的关键不是一行比较，而是把不等式、并列处理、窗口长度、截止日期与缺数据规则统一。保留覆盖审计，让低分位只承担价格位置描述的作用，才不会把“位置低”误写成“价值便宜”。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第88行｜如何用 Python 判断一只股票“追涨”还是“抄底”更有效？

标题：负自相关就适合抄底吗？用Python检查收益的“记忆”与方差比

摘要：完整实现收益lag1至5、自相关近似参考线、2/5/10期方差比、五股500根批量与250日滚动研究，区分描述统计和策略收益。

正文：

**一句话回答：**负的lag-1自相关表示某段样本中，相邻收益有反向联系的倾向；正值表示同向联系倾向。可以把它与多阶自相关、方差比和滚动窗口一起观察，但不能直接得出“该追涨”或“该抄底”，因为统计相关还没有回答交易规则、可成交性和扣费后收益。

##### 1. 先区分价格上涨和收益有记忆

一条不断上行的价格曲线，价格水平之间自然可能很相关；这不等于今天的收益能预测明天的收益。这里真正研究的是收益序列，lag-1比较相邻观察，lag-2再隔一个观察，以此类推。

即使某段历史确实偏反转，收益幅度也可能很小，或者只在不易成交的时点出现。反过来，正相关也不能保证一条追涨规则在费用、仓位和回撤约束下有效。需要把“提出假设的统计量”与“验证策略的回测”分开。

##### 2. 先取得价格，再明确两种收益

```bash
python -m pip install quantdash pandas numpy
# 使用安全提供的 QUANTDASH_API_KEY，不写真实凭证。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
bars = qd.klines.get("600519.SH", period="1d", count=750,
                     adjust="forward", to_dataframe=True)


def make_returns(frame):
    ordered = frame[["trade_date", "close"]].copy()
    ordered["trade_date"] = pd.to_datetime(ordered["trade_date"], errors="raise")
    ordered = ordered.sort_values("trade_date").set_index("trade_date")
    if ordered.index.has_duplicates or ordered.index.hasnans:
        raise ValueError("交易日期无法唯一确定")
    close = pd.to_numeric(ordered["close"], errors="coerce")
    if not np.isfinite(close).all() or close.le(0).any():
        raise ValueError("收盘价含缺失、无穷或非正数")
    return close.pct_change(fill_method=None).dropna(), np.log(close).diff().dropna()

simple_returns, log_returns = make_returns(bars)
```

自相关部分使用简单收益，对应相邻价格涨跌比例。方差比要把多天收益相加，改用可加的对数收益，避免把简单收益求和误当精确复利收益。区分变量名称也便于后续审计，不会一段代码里换定义而不说明。

前复权用于减少公司行动的机械跳变，不会自动补齐停牌或丢失交易日。lag在这段代码里是记录间隔，而不一定是一个完整市场日。如果个股长期停牌后才出现下一行，相邻收益的持有期已经改变，不能不加检查地套用普通日频解释。

##### 3. 给相关值加上样本信息，而不是直接贴买卖标签

```python
def acf_table(r, max_lag=5):
    values = pd.to_numeric(r, errors="raise").dropna().astype(float)
    if not np.isfinite(values).all():
        raise ValueError("收益不是有限值")
    rows = []
    for lag in range(1, max_lag + 1):
        pairs = pd.concat([values, values.shift(lag)], axis=1).dropna()
        good = (len(pairs) >= 3 and pairs.iloc[:, 0].std() > 0
                and pairs.iloc[:, 1].std() > 0)
        corr = values.autocorr(lag=lag) if good else np.nan
        rows.append({"lag": lag, "pairs": len(pairs), "autocorrelation": corr})
    return pd.DataFrame(rows)


def rough_label(r):
    valid = r.dropna()
    if len(valid) < 3 or valid.std(ddof=1) == 0:
        return {"n": len(valid), "lag1": None, "reference": None, "label": "数据不足或无波动"}
    value = valid.autocorr(lag=1)
    bound = 1.96 / np.sqrt(len(valid))
    if not np.isfinite(value):
        label = "相关不可定义"
    elif value < -bound:
        label = "负向关联值得进一步检验"
    elif value > bound:
        label = "正向关联值得进一步检验"
    else:
        label = "未越近似参考线"
    return {"n": len(valid), "lag1": float(value) if np.isfinite(value) else None,
            "reference": float(bound), "label": label}

print(acf_table(simple_returns, 5).to_string(index=False))
print(rough_label(simple_returns))
```

| 观察 | 可以先想到什么 | 还不能推出什么 |
| --- | --- | --- |
| lag-1负值 | 收益反向关联 | 下跌后必反弹、抄底净收益更高 |
| lag-1正值 | 收益同向关联 | 上涨会继续、突破规则一定盈利 |
| 多阶相关变化 | 关联长度或周期可能不同 | 每一阶发现都独立可靠 |
| 越过±1.96/√N | 值得做更严谨的检验 | 金融收益条件下已获得通用95%结论 |
| 未越近似线 | 当前描述证据较弱 | 已证明随机游走或完全不可预测 |

这个参考线源于较理想的白噪声近似，金融收益的重尾、波动聚集与异方差可能让它失准。检验很多股票和多个lag又会增加偶然命中；真正的统计显著性需要匹配假设的检验、稳健误差和多重比较控制，不能把一个阈值当成所有场景通用的证书。

##### 4. 方差比观察多个期限的累积波动

```python
def variance_ratio(log_r, q=5):
    if not isinstance(q, int) or q < 2:
        raise ValueError("聚合长度须至少2")
    clean = pd.to_numeric(log_r, errors="raise").dropna().astype(float)
    if not np.isfinite(clean).all() or len(clean) < q + 2:
        return np.nan
    one_period = clean.var(ddof=1)
    if not np.isfinite(one_period) or one_period <= 0:
        return np.nan
    q_period = clean.rolling(q, min_periods=q).sum().dropna()
    return float(q_period.var(ddof=1) / (q * one_period))

print({q: variance_ratio(log_returns, q) for q in [2, 5, 10]})
```

VR将q期收益方差除以q倍单期收益方差。在合适假设下，接近1对应近似线性累积，小于或大于1分别提示负或正的加权序列关联。它涉及多个lag的组合，所以和lag-1不总是同方向，不应勉强把所有结果塞进“追涨/抄底”二分标签。

滚动q期收益存在重叠，有限样本下估计还可能偏移。这里不是完整的方差比显著性检验，VR略低于1也可能只是噪声；代码没有输出p值，更没有把所有VR<1的股票认定为有效反转交易对象。

##### 5. 一篮子股票在同一截止日比较

```python
symbols = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
batch = qd.klines.batch(symbols, period="1d", count=500,
                        adjust="forward", to_dataframe=True)


def basket_diagnostics(data, symbols, closed_day):
    limit = pd.Timestamp(closed_day)
    records = []
    for symbol in symbols:
        try:
            frame = data.get(symbol)
            if frame is None or frame.empty:
                raise ValueError("没有返回行情")
            frame = frame.copy()
            frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
            frame = frame.loc[frame["trade_date"] <= limit]
            simple, logs = make_returns(frame)
            if simple.empty or simple.index[-1].normalize() != limit.normalize():
                raise ValueError("目标收盘日缺失，不以更早数据代替")
            records.append({"symbol": symbol, "date": str(limit.date()), **rough_label(simple),
                            "VR2": variance_ratio(logs, 2), "VR5": variance_ratio(logs, 5),
                            "VR10": variance_ratio(logs, 10)})
        except (ValueError, KeyError, TypeError) as error:
            records.append({"symbol": symbol, "label": "未完成数据检查", "error": str(error)})
    return pd.DataFrame(records)

# 日期用于说明参数，不是本文运行过的扫描结果。
print(basket_diagnostics(batch, symbols, "2026-12-10").to_string(index=False))
```

每只请求500根不等于有效样本相同。应保留实际N、最后日期和失败原因；如果最新日线未结束，不能与已收盘股票混为一个比较截面。若扩展到全市场，当前股票池还可能遗漏退市标的，历史研究需留意幸存者偏差。

##### 6. 一段历史的方向不必延续到下一段

```python
rolling_ac = simple_returns.rolling(250, min_periods=250).apply(
    lambda part: pd.Series(part).autocorr(lag=1), raw=True)
print(rolling_ac.tail(5))
```

250个日收益可以作为初步观察窗，不能承诺达到了就足够；样本更多有时提高精度，有时混入不同波动和制度阶段。把固定样本结论与滚动变化并列，至少能看到关系是否反复变号，而不是只挑一段支持预设故事的历史。

同一只股票在日频、周频和分钟频率的关系也可能不同。关于整个A股市场偏动量或反转的泛化判断，需要独立数据支持，不能替代个股和区间检验。最终策略还要明确何时知道信号、何时执行、费用与限制，留出样本外验证。

##### 7. 常见问题（FAQ）

**Q：1. 负的lag-1是不是抄底信号？**

**A：** 它最多提供样本内的反向关联线索，不是一次下跌后的买点。还要看估计误差、效应幅度、频率以及扣费后策略是否成立。

**Q：2. 方差比为什么可以辅助观察？**

**A：** 它查看多期波动是否按单期方差线性累积，对多个lag的加权影响较敏感。小于1或大于1都应结合采样、重叠与统计误差理解，不直接映射成确定交易动作。

**Q：3. 一年数据够不够？**

**A：** 大约250个收益适合做起步诊断，但不存在统一的足够样本数。短样本不稳，过长样本也可能跨越多个结构阶段，要同时检查稳定性与样本外表现。

**Q：4. 批量分析需要哪种权限？**

**A：** 以当前QuantDash账号的历史长度、标的范围、批量接口权限和额度为准。先检查少量标的数据，不能把旧套餐描述或调用速度当成当前保证。

##### 8. 小结

相关为正或为负，只是研究起点。把收益定义、多阶关联、方差比、滚动稳定性与统计近似的局限同时摆出来，再设计独立回测，才能回答某个交易规则是否有效，而不是用一个相关值替代全部判断。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-11_1500_B_csdn -->
#### CSDN

来源：Sheet2 第92行｜如何用 Python 定时在收盘后自动更新 A 股数据？

标题：Python收盘后增量更新A股数据：幂等合并、原子落盘与调度边界

摘要：完整实现原始日线增量、同日修订、POSIX锁与原子Parquet替换、交易日探针/可信日历、批量日志及APScheduler或cron配置示例。

正文：

**一句话回答：**更新函数应以交易日期为键，把新返回的原始日线覆盖到同日记录，排序后原子替换本地Parquet；定时触发可选择APScheduler或cron。去重只解决重复行，不会自动保证没有漏数、没有并发覆盖或当日数据已经最终完成，这些都需要额外检查。

##### 1. 自动更新的核心不是一条定时表达式

手工每天运行容易遗忘，但定时器只能保证尝试触发，不能证明数据正确。重复执行应保持日期键唯一，修订记录应被更新，中断时不应留下半个文件，重叠进程还要避免同时读旧文件再互相覆盖。

本例为Linux环境，使用原始价格`adjust="none"`存储。复权价格可能随公司行动重算，不宜被当成永久静态历史；如需复权研究，应另外保存有来源和版本的调整数据。这里不猜测一个不存在于材料中的因子接口。

##### 2. 环境、日期清洗与文件锁

```bash
python -m pip install quantdash pandas numpy pyarrow 'APScheduler>=3,<4'
# 使用APScheduler 3.x的BlockingScheduler API；凭证由安全环境QUANTDASH_API_KEY提供。
```

```python
from quantdash import QuantDash
from pathlib import Path
import pandas as pd
import numpy as np
import fcntl
import os
import re
import uuid

qd = QuantDash()
STORE = Path("./daily_store")


def normalize_daily(frame):
    if frame is None or frame.empty:
        raise ValueError("没有返回日线")
    required = ["trade_date", "open", "high", "low", "close"]
    if not set(required).issubset(frame.columns):
        raise ValueError("缺少日期或OHLC")
    out = frame.copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise").dt.normalize()
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("单次数据有缺失或重复日期，不能随意决定保留哪条")
    for name in ["open", "high", "low", "close"]:
        out[name] = pd.to_numeric(out[name], errors="coerce")
        if not np.isfinite(out[name]).all() or out[name].le(0).any():
            raise ValueError("OHLC含缺失或非正值")
    if ((out["low"] > out["high"]).any()
            or (out[["open", "close"]].min(axis=1) < out["low"]).any()
            or (out[["open", "close"]].max(axis=1) > out["high"]).any()):
        raise ValueError("OHLC范围不一致")
    return out.sort_values("trade_date").reset_index(drop=True)
```

fcntl属于POSIX文件锁，不能把这段锁实现原样用于Windows。pyarrow是Parquet引擎依赖；调度API也应与安装的APScheduler主版本相符，不能把不兼容版本当成同一接口。

##### 3. 幂等合并、修订计数与原子替换

```python
def update_symbol(symbol, closed_date, lookback=20):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", symbol) or lookback < 1:
        raise ValueError("标的或回看长度不合法")
    target = pd.Timestamp(closed_date).normalize()
    STORE.mkdir(parents=True, exist_ok=True)
    path = STORE / (symbol.replace(".", "_") + ".parquet")
    lock_path = path.with_suffix(".lock")
    with lock_path.open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            fresh = normalize_daily(qd.klines.get(
                symbol, period="1d", count=lookback, adjust="none", to_dataframe=True))
            fresh = fresh.loc[fresh["trade_date"] <= target].reset_index(drop=True)
            if fresh.empty or fresh["trade_date"].iloc[-1] != target:
                raise ValueError("未得到目标日期；可能停牌、延迟或覆盖不足，不能伪造当天记录")
            old = normalize_daily(pd.read_parquet(path)) if path.exists() else None
            if old is not None:
                if set(old.columns) != set(fresh.columns):
                    raise ValueError("字段集合改变，先处理迁移，不覆盖旧文件")
                if fresh["trade_date"].iloc[0] > old["trade_date"].iloc[-1]:
                    raise ValueError("回看窗口与旧尾部不重叠；扩大区间回补后核对漏数")
                fresh = fresh[old.columns]
                old_i = old.set_index("trade_date")
                new_i = fresh.set_index("trade_date")
                overlap = old_i.index.intersection(new_i.index)
                changes = 0
                for date in overlap:
                    a, b = old_i.loc[date], new_i.loc[date]
                    equal = a.eq(b) | (a.isna() & b.isna())
                    changes += int(not equal.all())
                combined = pd.concat([old, fresh], ignore_index=True)
                combined = combined.drop_duplicates("trade_date", keep="last")
                added = len(combined) - len(old)
            else:
                combined, added, changes = fresh, len(fresh), 0
            combined = combined.sort_values("trade_date").reset_index(drop=True)
            temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
            try:
                combined.to_parquet(temporary, engine="pyarrow", index=False)
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
            return {"symbol": symbol, "added": int(added), "revised": changes,
                    "rows": len(combined), "last_date": str(target.date()),
                    "mode": "incremental" if old is not None else "initial_recent_snapshot"}
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
```

新数据放在旧数据之后，同一天由较新的响应覆盖；即使新增0行，也可能修订了历史记录，不能把新增数当成唯一成功指标。首次只请求最近20条时，得到的是近期快照，不是从上市以来建成了完整数据库。

临时文件与目标在同一目录，os.replace用于原子替换；文件锁覆盖读取、请求、合并与写入，防止两个更新进程读到同一旧版本后互相丢更新。原子替换解决读到半文件的问题，不等于提供所有断电场景下的持久化事务保证，关键系统还应考虑日志、备份和文件系统同步。

窗口有重叠是最低接缝检查，不是完整性证明。长期停机超过lookback时应扩大count或按日期区间回补，再结合实际交易日历和停牌状态核对；不能靠drop_duplicates修复从来没有取到的日期。

##### 4. 交易日判断不能只靠一只股票

一个活跃股票的最后交易日期等于今天，可以作为数据探针，却不是权威交易日历。探针本身停牌、数据延迟或盘中已经返回当天未完成日线，都可能使这个判断误导。

```python
def latest_date_matches(symbol, day):
    frame = qd.klines.get(symbol, period="1d", count=1,
                          adjust="none", to_dataframe=True)
    if frame is None or frame.empty or "trade_date" not in frame:
        return False
    latest = pd.to_datetime(frame["trade_date"], errors="raise").max().normalize()
    return latest == pd.Timestamp(day).normalize()


def verified_calendar_is_open(day, calendar_path="verified_calendar.csv"):
    # 该CSV须由使用者从可信交易日历准备，不是虚构SDK日历方法。
    calendar = pd.read_csv(calendar_path)
    if not {"date", "is_open"}.issubset(calendar.columns):
        raise ValueError("日历需要date和is_open列")
    dates = pd.to_datetime(calendar["date"], errors="raise").dt.normalize()
    if dates.isna().any() or dates.duplicated().any():
        raise ValueError("日历日期不唯一")
    matches = calendar.loc[dates == pd.Timestamp(day).normalize(), "is_open"]
    if len(matches) != 1 or str(matches.iloc[0]) not in ["0", "1"]:
        raise ValueError("目标日历缺失或开市标记不合法")
    return str(matches.iloc[0]) == "1"
```

| 检查 | 能解决什么 | 仍缺什么 |
| --- | --- | --- |
| 可信日历 | 目标日是否计划开市 | 个股是否停牌、数据是否就绪 |
| 最新日期探针 | 是否已看到目标日记录 | 记录是否最终完成 |
| 15:30缓冲 | 降低收盘前触发概率 | 提供者延迟或后续修订仍可能存在 |
| 日期去重与原子写入 | 唯一键、文件替换安全 | 历史完整性与所有真实市场状态 |

准备日历时要明确日期格式与开市标记，缺失时停止而不是猜工作日。15:30只是缓冲，不是数据最终性的证明；生产更新还应接入所用数据源可验证的就绪条件。本例不会编造一个“completed”接口字段。停牌个股无目标日记录也可能合法，示例会报未完成，需结合真实停牌信息单独处理，不补零价或假交易行。

##### 5. 批量更新并保存每只结果

```python
import json

CODES = ["600519.SH", "000001.SZ", "601318.SH"]


def update_many(codes, closed_date, lookback=20):
    records = []
    for symbol in codes:
        try:
            records.append({"status": "updated", **update_symbol(symbol, closed_date, lookback)})
        except Exception as exc:
            records.append({"symbol": symbol, "status": "failed",
                            "error_type": type(exc).__name__, "error": str(exc)})
    log_dir = STORE / "update_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = pd.Timestamp.now(tz="Asia/Shanghai").strftime("%Y%m%dT%H%M%S")
    (log_dir / (stamp + ".json")).write_text(json.dumps(records, ensure_ascii=False, indent=2))
    return records
```

单只异常继续其余，但整批不能只打印“更新完成”而隐藏失败。重试要依据实际SDK行为和响应控制，不能未经核对就断言它自动处理所有429和超时。失败名单、修订计数和最后数据日期都应持续保存。

##### 6. 两种触发方式只选一种

将以上函数放在update_daily.py中，并增加统一的收盘后入口。这里依赖已准备的可信日历；数据源最终就绪检查仍须按实际能力补齐，不用时钟替代它。

```python
def job():
    now = pd.Timestamp.now(tz="Asia/Shanghai")
    if (now.hour, now.minute) < (15, 30):
        return
    day = now.date().isoformat()
    if verified_calendar_is_open(day):
        results = update_many(CODES, day, lookback=20)
        print(results)
```

常驻进程可以采用APScheduler 3.x，并限制重叠执行与过期补触发：

```python
from apscheduler.schedulers.blocking import BlockingScheduler

scheduler = BlockingScheduler(timezone="Asia/Shanghai")
scheduler.add_job(job, "cron", day_of_week="mon-fri", hour=15, minute=30,
                  max_instances=1, coalesce=True, misfire_grace_time=3600)
# 作为选定的常驻服务入口时才启用scheduler.start()。
```

只运行脚本时可选系统cron。下面是crontab配置文本，不是Python或Shell脚本；运行脚本的入口还需在文件末尾调用job。

```python
if __name__ == "__main__":
    job()
```

```text
30 15 * * 1-5 cd /path/to/proj && /usr/bin/python update_daily.py >> update.log 2>&1
```

cron的时区由具体实现和主机配置决定；应配置并验证Asia/Shanghai，不能以为Python里的时区设置会改变cron触发时刻。周一至周五表达式也不排除法定假期，所以内部日历检查仍必要。若使用APScheduler常驻方案，应将scheduler.start作为它的启动入口，而不是再同时启用cron入口。

##### 7. 常见问题（FAQ）

**Q：1. APScheduler和cron怎样选择？**

**A：** 已有常驻进程可使用明确版本的APScheduler；独立脚本可由系统cron触发。只选一种主触发器，时区、日历、并发和失败日志都不能因换工具而省略。

**Q：2. 按日期去重是否就保证更新安全？**

**A：** 它只保证键不重复。还需要处理同日修订、字段迁移、漏接历史、原子替换和并发锁；首次20条快照也不能冒称完整历史。

**Q：3. 盘中运行后收盘再覆盖就一定正确吗？**

**A：** 同日较新记录可以覆盖，但前提是后一次确实拿到完整可靠的记录。最后日期等于今天不证明最终性，15:30也不是绝对就绪时刻，需结合实际数据状态检查。

**Q：4. 每日批量更新是否有费用要求？**

**A：** 标的、历史窗口、批量范围与调用额度以当前QuantDash账号和官方说明为准。本文不承诺免费数量、套餐门槛或内置重试覆盖所有失败。

##### 8. 小结

可靠增量更新依赖一条可审计的数据链：取到什么、哪些新增或修订、如何避免并发覆盖、是否漏过历史，以及目标日记录是否已就绪。定时表达式只是触发入口，不能替代这些数据与存储条件。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第71行｜如何用 Python 做低波动率选股？（全市场按年化波动率排名筛低波股）

标题：Python筛选低波动股票：60日收益、完整窗口与全市场覆盖审计

摘要：完整实现60个日收益年化波动、N+1价格检查、150只批量、比例截取和覆盖审计，提供可选成交额过滤并保留历史17%至46%例子。

正文：

**一句话回答：**用N个日简单收益的样本标准差乘√252，按未舍入的年化波动率升序排列，再按事先定义的比例选取候选。至少需要N+1个有效价格，固定截止日、缺数和流动性处理；低历史波动只是一个风险维度，不等于安全、低估或未来收益更高。

##### 1. “低波异象”不能替代本次样本验证

低波动相关研究关注某些样本里低波组合的风险调整表现，但它不是每个时期、每个市场都成立的赚钱公式。本文只构造历史波动率排名，不声称已经复现任何长期异象，也没有计算组合净收益。

极低波动还可能来自停牌、陈旧报价或流动性不足。价格每天变化很小，不代表能按这个价格交易，也不能排除基本面恶化和持续阴跌。先做数据与可交易性检查，再解释低波名单，顺序不能颠倒。

##### 2. 定义N个收益需要N+1个价格

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全运行环境提供，勿写入分享文件。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import math

qd = QuantDash()


def annualized_vol(close, n=60, annual_days=252):
    if not isinstance(n, int) or n < 2 or annual_days <= 0:
        raise ValueError("n至少2，年化期数为正")
    values = pd.to_numeric(close, errors="coerce").astype(float)
    if len(values) < n + 1:
        raise ValueError("不足N+1个价格，不能缩短窗口混排")
    window = values.iloc[-(n + 1):]
    if not np.isfinite(window).all() or window.le(0).any():
        raise ValueError("窗口内价格无效")
    r = window.pct_change(fill_method=None).dropna()
    return float(r.std(ddof=1) * np.sqrt(annual_days)), float(r.eq(0).mean())
```

| 参数与口径 | 示例值 | 限制 |
| --- | --- | --- |
| n | 60，可另看120/250 | 指收益条数，不是价格条数 |
| 收益 | 简单日收益 | 同一复权口径，不用填价制造零收益 |
| 标准差 | ddof=1 | 对照其他实现时核对自由度 |
| 年化 | ×√252 | 常用缩放约定，不是实际未来年波动保证 |
| 低波比例 | 10%，可研究20% | 分母为通过检查的标的数，取整规则要公开 |
| 批量 | 每批150只 | 容量示例，不保证不触发限频 |

平方根缩放来自对等频、方差累积等条件的近似。收益有自相关、时变波动或不等间隔时，√252不一定描述未来一年的真实方差。周频和月频常用√52、√12，也要同时改收益频率、窗口和解释，不能只换一个常数。

##### 3. 单批扫描：日期、窗口和可选成交额门槛

```python
def low_vol_screen(symbols, target_date, count=120, n=60, min_avg_amount=None):
    if count < n + 1:
        raise ValueError("count必须覆盖N+1个价格")
    symbols = list(dict.fromkeys(symbols))
    batch = qd.klines.batch(symbols, period="1d", count=count,
                            adjust="forward", to_dataframe=True)
    target = pd.Timestamp(target_date)
    rows, audit = [], []
    for symbol in symbols:
        try:
            frame = batch.get(symbol)
            if frame is None or frame.empty:
                raise ValueError("未返回日线")
            d = frame.copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("日期缺失或重复")
            d = d.loc[d["trade_date"] <= target].sort_values("trade_date")
            if d.empty or d["trade_date"].iloc[-1].normalize() != target.normalize():
                raise ValueError("没有目标已收盘日，不采用陈旧记录")
            vol, zero_fraction = annualized_vol(d["close"], n)
            avg_amount = None
            if min_avg_amount is not None:
                if not np.isfinite(min_avg_amount) or min_avg_amount < 0:
                    raise ValueError("成交额门槛须为非负有限数，且事先核对单位")
                if "amount" not in d:
                    raise ValueError("要求流动性过滤但缺amount")
                amount = pd.to_numeric(d["amount"], errors="coerce").iloc[-n:]
                if len(amount) != n or not np.isfinite(amount).all() or amount.lt(0).any():
                    raise ValueError("成交额窗口不完整")
                avg_amount = float(amount.mean())
                if avg_amount < min_avg_amount:
                    audit.append({"symbol": symbol, "status": "liquidity_excluded",
                                  "avg_amount": avg_amount})
                    continue
            rows.append({"symbol": symbol, "date": str(target.date()), "n": n,
                         "ann_vol": vol, "zero_return_fraction": zero_fraction,
                         "avg_amount": avg_amount,
                         "liquidity_filter_applied": min_avg_amount is not None})
            audit.append({"symbol": symbol, "status": "valid"})
        except (ValueError, KeyError, TypeError) as error:
            audit.append({"symbol": symbol, "status": "unavailable", "error": str(error)})
    cols = ["symbol", "date", "n", "ann_vol", "zero_return_fraction", "avg_amount",
            "liquidity_filter_applied"]
    ranked = pd.DataFrame(rows, columns=cols).sort_values(["ann_vol", "symbol"])
    return ranked.reset_index(drop=True), pd.DataFrame(audit)

# 日期仅示范参数，本文未执行查询。
ranked, audit = low_vol_screen(["600519.SH", "000001.SZ"], "2026-12-10")
display = ranked.copy()
display["ann_vol_pct"] = display["ann_vol"] * 100
print(display.to_string(index=False))
print(audit.to_string(index=False))
```

成交额门槛默认None，表示尚未执行流动性验收，不会暗中选择一个任意“安全值”。如果启用，先核对amount的单位、市场定义和可用性，再提供门槛；它也只是历史成交额筛选，不能保证下次成交。零收益比例单列，便于发现异常安静窗口，不把所有零波动自动认定为低风险。

日期校验防止用不同末日的股票混排，但没有凭空补出完整交易日历。长时间停牌或中间缺行仍需另核对；N条记录跨越不同自然日数时，统一日频年化的解释可能不再成立。

##### 4. 全市场分批，窗口变长时同步count

```python
def run_full_market(target_date, n=60, top_ratio=0.1, min_avg_amount=None):
    if not np.isfinite(top_ratio) or not (0 < top_ratio <= 1):
        raise ValueError("比例须在(0,1]之间")
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    if "symbol" not in q:
        raise ValueError("标的池缺symbol")
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    parts, audits = [], []
    count = max(120, n + 1)
    for i in range(0, len(symbols), 150):
        chunk = symbols[i:i + 150]
        table, audit = low_vol_screen(chunk, target_date, count=count, n=n,
                                      min_avg_amount=min_avg_amount)
        parts.append(table)
        audits.append(audit)
    cols = ["symbol", "date", "n", "ann_vol", "zero_return_fraction", "avg_amount",
            "liquidity_filter_applied"]
    full = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=cols)
    full = full.sort_values(["ann_vol", "symbol"]).reset_index(drop=True)
    coverage = pd.concat(audits, ignore_index=True) if audits else pd.DataFrame(columns=["symbol", "status"])
    k = math.floor(len(full) * top_ratio)
    return full.head(k).copy(), full, coverage

# low, all_ranked, coverage = run_full_market("2026-12-10", n=60, top_ratio=0.1)
# print(low.head(20).to_string(index=False))
# print(coverage["status"].value_counts())
```

120或250日窗口需要更多价格，count在这里同步至少取N+1，避免沿用默认120造成250日研究整批不足。排名按原始浮点波动率，展示时才换百分数和舍入；相同波动按symbol排序，避免表面上相同的舍入数值掩盖真实顺序。

取最低10%的分母是通过检查的有效集合，不是请求股票总数。这里用向下取整，少于10个有效股票时可能选0只，应明确报告而不是擅自凑1只。并列在分界处按事先定义的排序截取，也可以另定全纳入规则，但要说明数量会改变。

单批请求异常会中止上面的全市场函数，应保存已完成批次并按实际响应处理；150只一批不保证免于限频。即使所有请求成功，结果也只是当前标的池及权限覆盖范围，不代表任意历史时点的完整可投资市场。

##### 5. 历史演示与低波解释边界

一组10只股票的历史演示曾记录约17%至46%的年化波动范围，其中平安银行约17%。这里没有复算，没有完整日期和样本清单，不能作为当前排名、当前波动水平或本版代码的实测输出。

低波不涵盖全部风险：资产可以缓慢下跌、发生跳跃、面临流动性与基本面问题。低波组合是否具有某种长期风险调整优势，要在明确股票池、再平衡、费用和样本外条件下独立研究，不能把“异象”当成这次筛选已验证的结果。

60日更关注近期，250日混合更长阶段，排名可能很不一样。长窗口常更平滑，但也可能掩盖近期结构变化。当前股票池用于回看还可能遗漏退市标的，数据完整、流动性筛选与点时股票池都需要留在研究记录里。

##### 6. 常见问题（FAQ）

**Q：1. 为什么要乘平方根252？**

**A：** 这是把日收益标准差按一年约252个交易期缩放的惯例，背后有方差累积等近似假设。时序相关、缺日或时变波动会影响解释，不能当作未来年风险预测保证。

**Q：2. 波动最低就更安全吗？**

**A：** 不一定。历史价格摆动小不表示基本面安全或容易成交，停牌与陈旧报价也可能制造低波。它只是风险维度之一，需要另看下行、跳跃与流动性。

**Q：3. 怎样反过来研究高波动？**

**A：** 对完整、同窗口的有效排名改为降序，再按事先定义数量选取即可。不要只把已经截出的低波子集倒排，也不能由高波动直接推断特定题材、换手或未来收益。

```python
# 已取得all_ranked完整排名后，可使用：
# k = math.floor(len(all_ranked) * 0.1)
# high = all_ranked.sort_values(["ann_vol", "symbol"], ascending=[False, True]).head(k)
```

**Q：4. 全市场计算需要什么权限？**

**A：** 当前QuantDash账号的标的池、历史深度和批量额度应按官方说明及实际响应确认。本文不承诺免费数量、套餐门槛或固定扫描速度。

##### 7. 小结

低波候选要建立在完整收益窗口、统一截止日和可解释的年化口径上。保留缺数、流动性过滤状态与排名取整规则，再把历史低波和未来投资安全分开，才是一张可以继续研究的名单。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第92行｜如何用 Python 定时在收盘后自动更新 A 股数据？

标题：每天收盘后更新行情，为什么去重和定时还不够？Python幂等入库示例

摘要：完整实现原始日线增量、同日修订、POSIX锁与原子Parquet替换、交易日探针/可信日历、批量日志及APScheduler或cron配置示例。

正文：

**一句话回答：**先把更新写成“同一交易日用新响应覆盖、日期唯一、原子落盘”的函数，再选APScheduler或cron触发。定时到了、最后日期等于今天、文件没有重复行，都不能单独证明数据已经完整；并发覆盖、漏接窗口与数据就绪还要分别处理。

##### 1. 四种看似成功却可能出错的情况

脚本重复跑后没有重复行，只能说明唯一键处理起作用。如果两个进程同时读取旧文件，后写的仍可能丢掉另一个进程刚追加的记录；如果直接写目标文件时中断，还可能破坏整个Parquet。

另两类问题是数据本身：停机很久但只取最近20条，早期缺失可能永远没补上；盘中或延迟数据虽然已经带今天日期，却未必是最终收盘记录。因此，自动化的可靠性不能浓缩成“去重后每天15:30跑一次”。

##### 2. 存原始价，明确代码运行条件

```bash
python -m pip install quantdash pandas numpy pyarrow 'APScheduler>=3,<4'
# 使用安全配置的 QUANTDASH_API_KEY；APScheduler代码对应3.x API。
```

这里以Linux、Parquet和POSIX文件锁演示。前复权序列可能随公司行动改变，用`adjust="none"`存原始日线，再在有来源的调整数据基础上另行研究复权，更容易保留取数快照；并不意味着可以忽略提供者对原始价格的后续修订。

```python
from quantdash import QuantDash
from pathlib import Path
import pandas as pd
import numpy as np
import os
import re
import uuid
import fcntl

qd = QuantDash()
STORE = Path("./daily_store")


def validated_bars(raw):
    fields = ["trade_date", "open", "high", "low", "close"]
    if raw is None or raw.empty or not set(fields).issubset(raw.columns):
        raise ValueError("无可用日线或字段不足")
    data = raw.copy()
    data["trade_date"] = pd.to_datetime(data["trade_date"], errors="raise").dt.normalize()
    if data["trade_date"].isna().any() or data["trade_date"].duplicated().any():
        raise ValueError("同一批里日期为空或重复，需先排查")
    prices = ["open", "high", "low", "close"]
    for col in prices:
        data[col] = pd.to_numeric(data[col], errors="coerce")
        if not np.isfinite(data[col]).all() or data[col].le(0).any():
            raise ValueError("价格不合法")
    if ((data["high"] < data["low"]).any()
            or (data[prices[:1] + ["close"]].min(axis=1) < data["low"]).any()
            or (data[prices[:1] + ["close"]].max(axis=1) > data["high"]).any()):
        raise ValueError("开收盘不在高低范围")
    return data.sort_values("trade_date").reset_index(drop=True)
```

##### 3. 一次更新要在锁内完成读、合并和替换

```python
def update_symbol(symbol, closed_date, lookback=20):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", symbol) or lookback < 1:
        raise ValueError("请求参数不合格")
    target = pd.Timestamp(closed_date).normalize()
    STORE.mkdir(parents=True, exist_ok=True)
    destination = STORE / (symbol.replace(".", "_") + ".parquet")
    with destination.with_suffix(".lock").open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            recent = qd.klines.get(symbol, period="1d", count=lookback,
                                   adjust="none", to_dataframe=True)
            fresh = validated_bars(recent)
            fresh = fresh.loc[fresh["trade_date"] <= target].reset_index(drop=True)
            if fresh.empty or fresh["trade_date"].iloc[-1] != target:
                raise ValueError("目标日记录尚未取得：检查延迟、停牌与历史范围")
            existing = validated_bars(pd.read_parquet(destination)) if destination.exists() else None
            revised = 0
            if existing is None:
                merged = fresh
                added = len(fresh)
            else:
                if set(existing.columns) != set(fresh.columns):
                    raise ValueError("新旧字段不同，停止自动覆盖")
                if fresh["trade_date"].iloc[0] > existing["trade_date"].iloc[-1]:
                    raise ValueError("近期窗口无法接上本地尾部，先扩大取数回补")
                fresh = fresh[existing.columns]
                a, b = existing.set_index("trade_date"), fresh.set_index("trade_date")
                for day in a.index.intersection(b.index):
                    same = a.loc[day].eq(b.loc[day]) | (a.loc[day].isna() & b.loc[day].isna())
                    revised += int(not same.all())
                merged = pd.concat([existing, fresh], ignore_index=True)
                merged = merged.drop_duplicates("trade_date", keep="last")
                added = len(merged) - len(existing)
            merged = merged.sort_values("trade_date").reset_index(drop=True)
            temporary = destination.with_name(destination.name + "." + uuid.uuid4().hex + ".tmp")
            try:
                merged.to_parquet(temporary, engine="pyarrow", index=False)
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
            return {"symbol": symbol, "added": int(added), "revised": revised,
                    "rows": len(merged), "last_date": str(target.date()),
                    "coverage": "recent_snapshot_only" if existing is None else "incremental_with_overlap_check"}
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
```

同一天旧值被新响应替换，可以处理修订；新增0行不等于什么都没变，所以分开报告added和revised。初次取20条只建立近期快照，不能据此宣布全历史库已经初始化完毕。

原子替换使读取者更不容易读到半文件，锁则让并发进程不会在同一个旧版本上各自追加后互相覆盖。这个锁只适用于配合相同锁规则的进程，fcntl也不是Windows通用方案；原子文件替换还不能代替完整的断电耐久、备份与事务日志设计。

接缝有重叠只是一条保守检查。即使有重叠，也可能有中间缺行情；没有重叠则不能擅自认定两段之间没有交易。应按真实交易日历和停牌情况复核，并用更大窗口或日期区间回补，而不是仅追加最近数据后把历史缺口忘掉。

##### 4. 谁来判断今天可以更新

单只活跃股票最新日期等于今天，是一个近似数据探针。它可能停牌或延迟，也可能在盘中已经带今天日期，因此不能兼任权威交易日历和收盘完成标记。

```python
def probe_latest_day(symbol, day):
    bars = qd.klines.get(symbol, period="1d", count=1,
                         adjust="none", to_dataframe=True)
    if bars is None or bars.empty or "trade_date" not in bars:
        return False
    last = pd.to_datetime(bars["trade_date"], errors="raise").max().normalize()
    return last == pd.Timestamp(day).normalize()


def calendar_open(day, file="verified_calendar.csv"):
    # 文件由使用者从可信日历准备，列为date和0/1的is_open。
    calendar = pd.read_csv(file)
    if not {"date", "is_open"}.issubset(calendar.columns):
        raise ValueError("日历缺少必要字段")
    dates = pd.to_datetime(calendar["date"], errors="raise").dt.normalize()
    if dates.isna().any() or dates.duplicated().any():
        raise ValueError("日历日期无效或重复")
    row = calendar.loc[dates.eq(pd.Timestamp(day).normalize()), "is_open"]
    if len(row) != 1 or str(row.iloc[0]) not in ["0", "1"]:
        raise ValueError("该日期没有可靠开市标记")
    return str(row.iloc[0]) == "1"
```

| 条件 | 它能提供的证据 | 常见误读 |
| --- | --- | --- |
| 本地可信日历记录 | 计划开市或休市 | 开市就代表所有个股有成交 |
| 最新日线日期 | 已看到该日期数据 | 日期相同就代表已经最终收盘 |
| 北京时间15:30 | 一个收盘后缓冲时点 | 数据提供者此时必定完全就绪 |
| 唯一日期键 | 没有重复行 | 数据没有漏日或修订 |

日历CSV缺失时应停止，不能临时用周一到周五代替所有交易日。源数据的最终就绪条件需要按提供者实际能力接入，这里没有虚构日历或completed字段API。停牌股票合法地没有当天记录时，示例保留未完成错误，生产规则应另行核验停牌，而不是生成一条假当天日线。

##### 5. 批量结果要能追踪每只失败

```python
import json

CODES = ["600519.SH", "000001.SZ", "601318.SH"]


def update_many(symbols, closed_date, lookback=20):
    outcomes = []
    for symbol in symbols:
        try:
            outcomes.append({"status": "updated", **update_symbol(symbol, closed_date, lookback)})
        except Exception as error:
            outcomes.append({"symbol": symbol, "status": "failed",
                             "error_type": type(error).__name__, "error": str(error)})
    folder = STORE / "update_logs"
    folder.mkdir(parents=True, exist_ok=True)
    name = pd.Timestamp.now(tz="Asia/Shanghai").strftime("%Y%m%dT%H%M%S") + ".json"
    (folder / name).write_text(json.dumps(outcomes, ensure_ascii=False, indent=2))
    return outcomes
```

捕获单只失败是为了继续其余标的，不是为了把整批写成全部成功。还要避免在日志里输出密钥或完整认证响应。SDK是否自动重试、如何处理429与超时，需要核对实际版本；不能把所有失败都假设为会自动修复。

##### 6. APScheduler与cron各自只是触发器

假设上述代码保存在update_daily.py中。入口使用北京时间和可信日历做最低检查；是否已获得最终版本仍需接入真实数据就绪依据，15:30并不替代这一条件。

```python
def job():
    now = pd.Timestamp.now(tz="Asia/Shanghai")
    if (now.hour, now.minute) < (15, 30):
        return
    day = now.date().isoformat()
    if calendar_open(day):
        print(update_many(CODES, day, lookback=20))
```

如果有常驻Python服务，可用APScheduler 3.x：

```python
from apscheduler.schedulers.blocking import BlockingScheduler

scheduler = BlockingScheduler(timezone="Asia/Shanghai")
scheduler.add_job(job, "cron", day_of_week="mon-fri", hour=15, minute=30,
                  max_instances=1, coalesce=True, misfire_grace_time=3600)
# 选择常驻进程方案后，入口调用scheduler.start()以持续运行。
```

如果用独立脚本配系统cron，则在脚本末尾使用直接入口，再设置一条系统配置。以下cron行作为配置文本展示：

```python
if __name__ == "__main__":
    job()
```

```text
30 15 * * 1-5 cd /path/to/proj && /usr/bin/python update_daily.py >> update.log 2>&1
```

要确认cron实现支持的时区配置，或将主机调度时区设为并验证Asia/Shanghai；脚本内部用中国时间不会让外部cron自动改时区。星期表达式不认识所有节假日，内部仍需要日历检查。两种入口不要同时启用，APScheduler方案用scheduler.start作为常驻入口，cron方案直接执行job。

##### 7. 常见问题（FAQ）

**Q：1. 常驻调度和系统cron选哪个？**

**A：** 看现有运行方式：常驻服务可在进程内管理，独立脚本可交给系统触发。两者都必须处理时区、重复触发、数据状态和失败恢复，换工具不会自动解决入库问题。

**Q：2. 怎样才算幂等而且没有丢数据？**

**A：** 日期键唯一只是幂等的一部分；还要让新响应覆盖修订、阻止并发覆盖、用原子替换保护文件，并核对取数窗口没有漏接。没有取回的日期无法靠去重补出来。

**Q：3. 盘中先跑一次有没有风险？**

**A：** 可能保存尚未完成的当天值。之后覆盖只有在确实取得可靠的新记录时才有意义，不能把“又跑了一次”当完成证明；示例按收盘后条件运行，但仍要接入数据就绪检查。

**Q：4. 少量与全市场更新的权限一样吗？**

**A：** 标的范围、历史条数和批量额度以当前QuantDash账号及官方说明为准。先验证实际返回，不引用固定免费数量或旧套餐门槛作为承诺。

##### 8. 小结

自动更新应先保证每一步留下可检查的结果：拿到了哪个日期、修订了几行、是否接上旧历史、失败在哪个标的。把调度、数据就绪和存储安全分开解决，才不会把一次定时触发误当成可靠数据库已经完成更新。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-11_1300_C_csdn -->
#### CSDN

来源：Sheet2 第89行｜如何用 Python 算最大回撤和回撤恢复期？

标题：Python计算最大回撤与恢复期：水下段、前高谷底和未修复样本

摘要：完整计算正净值水下曲线、最大回撤、连续水下与前高/谷底/修复事件，区分完成恢复、当前删失和真实日历时间。

正文：

**一句话回答：**对正净值序列计算`equity / equity.cummax() - 1`可得水下曲线，最小值是最大回撤。时间维度还要区分连续水下观察数、前高至修复、谷底至修复，以及末尾尚未修复的右删失区间；回到前高不等于严格创新高，自然日应直接用日期相减。

##### 1. 回撤不是一段每天都下跌的行情

从历史峰值到谷底之间可以出现反弹，只要没有回到旧峰值，仍处于同一个回撤过程。最大回撤衡量样本内最深的峰谷比例损失，不是“连续阴线最长的一段”，也不保证覆盖投资者实际买入以来的全部亏损。

深度相同，持续时间可以很不一样。假设同为-30%，三个月修复与两年未修复有不同的资金占用体验；这些是解释指标的假设情形，不是本文的新测量结果。只给一个最小值，会隐藏尚未修复的区间和观察窗口的限制。

##### 2. 用750根价格构造示例曲线

```bash
python -m pip install quantdash pandas numpy matplotlib
# API Key通过安全环境的 QUANTDASH_API_KEY提供。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
bars = qd.klines.get("600519.SH", period="1d", count=750,
                     adjust="forward", to_dataframe=True)


def price_equity(frame):
    out = frame[["trade_date", "close"]].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").set_index("trade_date")
    if out.empty or out.index.hasnans or out.index.has_duplicates:
        raise ValueError("无有效数据或日期缺失/重复")
    close = pd.to_numeric(out["close"], errors="coerce").astype(float)
    if not np.isfinite(close).all() or (close <= 0).any():
        raise ValueError("价格必须为正且有限")
    return (close / close.iloc[0]).rename("equity")

equity = price_equity(bars)
```

这是前复权价格归一化的买入持有研究曲线，不是逐笔模拟交易、现金分红、再投资、费用和税收的完整净值。复权减少公司行动的机械跳变，不能替代真实现金及股份记账。若输入的是组合，应先在别处形成口径一致、包含现金和成本的净值序列，再使用下面通用算法。

##### 3. 水下曲线与最大回撤

```python
peak = equity.cummax()
drawdown = equity / peak - 1
mdd = float(drawdown.min())
mdd_date = drawdown.idxmin() if mdd < 0 else None
print("最大回撤:", f"{mdd:.2%}")
print("谷底日期:", None if mdd_date is None else str(mdd_date.date()))
```

| 名称 | 定义 | 解释边界 |
| --- | --- | --- |
| peak | 截至当前观察的历史最高净值 | 只在已取样本内，不是上市以来峰值 |
| drawdown | equity/peak−1 | 非正，0表示达到样本前高 |
| 最大回撤 | drawdown最小值 | 可能有并列谷底，本文取最先出现者 |
| 水下观察数 | 连续drawdown<0的记录数 | 未核对日历前不能冒称完整交易日数 |
| 修复 | 净值重新≥回撤前峰值 | 达到旧高即可，不要求严格高于 |

全部单调不降时最大回撤为0，没有真正的水下谷底，代码用None表示“无回撤事件”，而不是把第一天硬说成谷底。浮点数据若需要容差，应预先统一定义；本文使用严格小于0的水下判定，不把“接近前高”自动算已修复。

##### 4. 连续水下长度和当前水下长度

```python
underwater = drawdown < 0
segment = (~underwater).cumsum()
spells = underwater.groupby(segment).sum()
longest_observed_underwater = int(spells.max()) if len(spells) else 0
current_underwater = int(underwater.iloc[::-1].cumprod().sum())
print("最长已观察连续水下:", longest_observed_underwater)
print("当前连续水下:", current_underwater)
```

这里最长长度可能包含样本末尾尚未修复的事件，它只说明“已经观察了这么久”，不是这次回撤最终用了多久。当前水下0表示最新观察已达到前高；并不表示在前高附近、也不保证下一天不会回撤。

连续低于前高的行数不包含前高行和修复行。前高至修复的记录步数、谷底至修复的步数又是不同量。要把这些区别直接落到事件表中，不能都叫“恢复期”再混着比较。

##### 5. 提取每个回撤事件及三个关键日期

```python
def drawdown_events(nav):
    if nav.empty or not nav.index.is_monotonic_increasing or nav.index.has_duplicates:
        raise ValueError("净值需有唯一、升序日期")
    values = pd.to_numeric(nav, errors="coerce").astype(float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("此算法要求正净值，破产或负净值须另作风险处理")
    dd = values / values.cummax() - 1
    rows = []
    peak_pos = 0
    start = None
    trough_pos = None
    for i in range(1, len(values)):
        if dd.iloc[i] < 0:
            if start is None:
                start = i
                trough_pos = i
            elif dd.iloc[i] < dd.iloc[trough_pos]:
                trough_pos = i
        else:
            if start is not None:
                rows.append((peak_pos, trough_pos, i, i - start))
                start = None
                trough_pos = None
            # 同样达到旧峰值时更新到最近一次峰值，避免从更早并列峰值计时。
            peak_pos = i
    if start is not None:
        rows.append((peak_pos, trough_pos, None, len(values) - start))
    result = []
    for p, t, r, underwater_n in rows:
        last = r if r is not None else len(values) - 1
        result.append({
            "peak_date": values.index[p], "trough_date": values.index[t],
            "recover_date": values.index[r] if r is not None else pd.NaT,
            "depth": float(dd.iloc[t]), "underwater_observations": underwater_n,
            "completed": r is not None,
            "peak_to_recovery_steps": r - p if r is not None else None,
            "trough_to_recovery_steps": r - t if r is not None else None,
            "observed_peak_to_end_days": (values.index[last] - values.index[p]).days,
        })
    columns = ["peak_date", "trough_date", "recover_date", "depth",
               "underwater_observations", "completed", "peak_to_recovery_steps",
               "trough_to_recovery_steps", "observed_peak_to_end_days"]
    return dd, pd.DataFrame(result, columns=columns)

dd, events = drawdown_events(equity)
print(events.to_string(index=False))
if not events.empty:
    deepest = events.loc[events["depth"].idxmin()]
    print("最深事件:", deepest.to_dict())
    completed = events.loc[events["completed"].eq(True)]
    print("已修复事件最长峰到修复步数:",
          None if completed.empty else completed["peak_to_recovery_steps"].max())
```

算法在等于前高时结束当前事件，并把峰值位置更新到最近一次等高点。例如同一水平停留多天后才跌下去，从最近一次到达前高的记录开始计时，避免`idxmax()`默认取第一个并列峰值而把平顶等待期也混进回撤。

尚未修复的事件用NaT和completed=False保留，不把样本末日当作恢复日期。对已完成事件可报告峰至修复、谷底至修复；对未完成事件只能报告截至样本末尾的已观察时长，比较恢复速度时应考虑右删失，不能把它当成已经结束的短事件。

自然日数直接用实际日期相减。乘“约1.4”无法精确处理长假、停牌和样本区间，不能用来声称真实恢复日历天数。只有核对了交易日完整性，记录步数才适合标为市场交易日数。

##### 6. 水下图与样本边界

```python
import matplotlib.pyplot as plt

ax = dd.mul(100).plot(figsize=(10, 3), color="steelblue")
ax.axhline(0, color="black", linewidth=0.8)
ax.set_ylabel("Drawdown (%)")
ax.set_title("Underwater curve")
plt.tight_layout()
plt.savefig("underwater.png", dpi=150)
plt.close()
```

图形帮助同时观察深度与持续时间，但没有产生新的风险度量。本文未执行取数、事件统计或绘图，也没有展示虚构的最大回撤与恢复日期。请求750根只是一个示例范围，跨股票或策略比较时要固定观察区间、采样频率和净值口径。

如果回撤开始在样本之前，窗口内的cummax看不到更早高点，得到的损失和水下时间会被截短。对组合使用相同公式也一样，需要先明确净值从何时开始，是否含费用、现金与分红，而不是把个股价格接口直接称为组合净值服务。

##### 7. 常见问题（FAQ）

**Q：1. 最大回撤和波动率有什么不同？**

**A：** 波动率衡量收益分散程度，最大回撤衡量样本内峰到谷的最大相对损失。回撤过程可以夹杂上涨，两个指标不是同一个“连续下跌”统计，应结合理解。

**Q：2. 为什么要同时报告恢复时间？**

**A：** 同样深度可能对应截然不同的资金占用期。需要说明是前高到修复、谷底到修复，还是尚未修复的已观察时间，不能把未结束事件当完整恢复期。

**Q：3. 水下曲线到底画什么？**

**A：** 就是净值除以截至当时历史峰值再减1的序列。0表示达到前高，低于0表示尚未修复；图中深而长的区间提示需要同时关注损失与持续时间。

**Q：4. 分析历史回撤是否需要付费？**

**A：** 行情长度、标的和批量范围以当前QuantDash账号及官方说明为准。组合净值还需要自己正确记账，不能从某个历史套餐描述推断任意组合分析已经具备。

##### 8. 小结

先用一致正净值构造水下曲线，再把回撤事件拆成前高、谷底和修复三点；同时报告当前水下与未完成事件。把记录步数、日历时间和删失状态区分清楚，才能让“跌了多少、等了多久”成为可复核的风险描述。

##### 9. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第68行｜如何用 Python 分析股票的日历效应？（星期效应与月份效应，附数据挖掘陷阱）

标题：Python研究星期效应与月份效应：分组收益、样本数和数据挖掘边界

摘要：完整实现1000根日线的星期/月度归组日收益、样本数与年度稳定性表，保留历史观察并解释数据挖掘、检验和样本外边界。

正文：

**一句话回答：**取复权日线计算收盘到收盘的日简单收益，再按收益结束日期的星期或月份分组，输出均值、样本数和离散程度。它得到的是描述性日收益统计，不是月度复合收益，更不能只凭均值正负宣布发现可交易的日历规律。

##### 1. 分组容易，辨别规律困难

“周一容易跌”“一月效应”或“五穷六绝”都可以被改写为可检验的假设，但不能先筛遍股票、年份、星期与月份，再把最显眼的一格当成事先预测。分组越多、选择越多，随机波动也越容易看起来像规律。

本例用一只股票的1000根日线展示流程，重点是保存分组口径与覆盖信息。没有运行记录就不宣称某个星期当前偏强，也不把历史个股现象扩展为整个市场的固定结论。

##### 2. 获取数据并定义收益归属日期

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY通过安全配置提供，不打印凭证。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=1000,
                    adjust="forward", to_dataframe=True)


def calendar_frame(frame):
    d = frame[["trade_date", "close"]].copy()
    d["dt"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("dt").reset_index(drop=True)
    if d["dt"].isna().any() or d["dt"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(d["close"]).all() or d["close"].le(0).any():
        raise ValueError("价格包含缺失或非正值")
    d["ret"] = d["close"].pct_change(fill_method=None)
    d["weekday"] = d["dt"].dt.dayofweek
    d["month"] = d["dt"].dt.month
    d["year"] = d["dt"].dt.year
    if d["weekday"].gt(4).any():
        raise ValueError("A股日线出现周末日期，请核对交易日期定义")
    return d

df = calendar_frame(raw)
```

收益归到结束日期：周一的收盘到收盘收益通常含周五收盘到周一收盘的隔夜及周末信息，不是只持有周一盘中的收益。节后第一个交易日可能跨更长间隔，停牌也会改变相邻记录收益的跨度，需要另核对日历和交易状态。

前复权减少公司行动的机械价格断点，但不能保证任何形式的日历统计都已经排除数据问题。最新日线若没收盘，不能与完整收盘观察混用；不同标的或时期也需要统一价格调整与观察区间。

##### 3. 星期、月份都输出样本量

```python
def group_summary(frame, dimension, categories):
    valid = frame.dropna(subset=["ret"])
    out = valid.groupby(dimension)["ret"].agg(
        count="count", mean="mean", median="median", std="std")
    out = out.reindex(categories)
    out["count"] = out["count"].fillna(0).astype(int)
    for c in ["mean", "median", "std"]:
        out[c + "_pct"] = out[c] * 100
    return out[["count", "mean_pct", "median_pct", "std_pct"]]

weekday = group_summary(df, "weekday", range(5))
month = group_summary(df, "month", range(1, 13))
print("按星期的日收益(%):")
print(weekday.round(3).to_string())
print("按月份归组的日收益(%):")
print(month.round(3).to_string())
```

| 分组维度 | 取值 | 输出含义 |
| --- | --- | --- |
| weekday | 0周一至4周五 | 结束在这些星期的平均日收益 |
| month | 1至12 | 结束在该月份的所有日收益的均值 |
| count | 每组有效收益观察数 | 首行无收益、停牌和缺数会影响样本 |
| median/std | 中位数与样本标准差 | 辅助看异常值与分散程度，不是显著性证明 |

月份分组并不等于每个月买入持有的收益。月收益需要在明确完整月份覆盖和起始前收的前提下，对该月日收益按`∏(1+r)-1`复合；本表只是“所有十月日收益的平均”，不能把0.1%的均值当成该月总涨幅。

缺少观察的类别保留count0和均值NaN，不拿0收益填补。某个分组的平均正值也可能由极少数大涨日驱动，所以样本数、中位数和标准差一起看比只看均值更有帮助。

##### 4. 用分年度表看方向是否稳定

```python
valid = df.dropna(subset=["ret"])
by_year_weekday = valid.pivot_table(index="year", columns="weekday",
                                    values="ret", aggfunc="mean") * 100
by_year_month = valid.pivot_table(index="year", columns="month",
                                  values="ret", aggfunc="mean") * 100
print(by_year_weekday.round(3).to_string())
print(by_year_month.round(3).to_string())
```

年度拆分是描述性稳定性检查，不是一次新的显著性验证。还要留意样本首尾年份可能不完整、各月份观察天数不同；若一边只含某年部分月份，一边是完整年度，不能直接说效应发生了结构变化。

历史演示曾对600519.SH约1000个观察描述：周二、周四均值偏正，周一、周三偏负，幅度约±0.1%；样本中十月偏负、十一月偏正。这里完整保留为历史例子，没有复算，不是当前分组表，也没有给出足以重现实验的完整日期与样本清单。

##### 5. 描述性均值之后还缺什么

若要主张统计效应，需要先指定假设和评价办法，再考虑重尾、异方差与时序依赖。简单把每组均值做普通t检验可能不符合独立同分布条件；应根据数据结构选择稳健误差或重抽样方法，并把多重比较带来的误发现纳入控制。

统计上显著也不保证经济上可交易。平均差异与真实策略回报之间，还隔着持有区间、换仓规则、手续费、滑点、涨跌停和成交约束。历史例子中的约0.1%只是某段样本描述，不能据此普遍宣称所有效应扣费后必然亏损，也不能反过来忽略成本。

应将训练、验证和样本外时间顺序固定。可以用早期数据提出预先限定的星期或月份假设，再用没有参与选择的后续数据检验；看过样本外后反复改规则，会把样本外又变成训练集。更长样本、更多标的有帮助，但也可能引入不同制度和更多筛选机会，不是自动消除偏差的办法。

本文只实现描述统计，没有执行显著性检验、策略回测或行情请求，也没有输出p值、胜率或最新日历规律。

##### 6. 常见问题（FAQ）

**Q：1. 日历效应究竟有没有？**

**A：** 是否存在、在哪些市场和时期出现，需要具体数据与检验支持。某个样本的正负均值不能直接回答普遍性，更不能仅凭一个个股短窗口推断长期稳定规律。

**Q：2. 怎样减少把噪声看成规律？**

**A：** 先确定假设，再记录全部尝试；检查多年份、多标的、数据口径和样本量，并使用合适检验、多重比较控制与真正未参与选择的样本外数据。不能只保留最好看的结果。

**Q：3. 可以据此直接做交易吗？**

**A：** 分组表本身不能。需要把信号可知时间、持有期和执行规则明确下来，检验成本与约束后的效果；弱小的平均差异可能被成本吞掉，但结论仍应来自具体模型。

**Q：4. 读取长历史要付费吗？**

**A：** 当前QuantDash账号能访问的历史长度、标的和批量范围，应以官方说明及实际权限为准。1000根是请求参数，不是固定免费权益或可用深度保证。

##### 7. 小结

groupby可以很快得到星期和月份表，难的是让每一格的含义、样本和选择过程透明。把结束日期日收益与月复合收益分开，保存失败和空组，再讨论稳定性、统计证据和成本，才能避免让一张均值表承载过多结论。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第89行｜如何用 Python 算最大回撤和回撤恢复期？

标题：最大回撤相同，为什么持有体验不同？Python拆解水下时间与修复过程

摘要：完整计算正净值水下曲线、最大回撤、连续水下与前高/谷底/修复事件，区分完成恢复、当前删失和真实日历时间。

正文：

**一句话回答：**最大回撤只描述峰值到谷底最深跌了多少，还应观察低于前高持续了几条记录、从谷底到修复用了多久，以及到样本末尾是否仍未修复。用`净值/截至当时最高净值−1`构造水下曲线后，可以把这些时间分别统计；“回到前高”和“严格创新高”也应分开。

##### 1. 一个百分数不包含完整的等待过程

假设两段投资经历都曾回撤20%，一段一个月修复，另一段三年还没回到前高，单看最大回撤会把两者放在同一行。这些是假设情景，目的是说明持续时间有独立信息，并非本文实测。

回撤期间也可以多次反弹。只要仍低于旧高，就处于水下；因此它不是“最长连续下跌天数”的另一种叫法。更重要的是，尚未恢复的事件没有最终恢复时长，不能为了填满表格而把观察结束日当成回本日。

##### 2. 先准备一条可以解释的曲线

```bash
python -m pip install quantdash pandas numpy matplotlib
# QUANTDASH_API_KEY通过安全配置传入，不写入文章或输出。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=750,
                    adjust="forward", to_dataframe=True)


def normalized_path(bars):
    frame = bars[["trade_date", "close"]].copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
    frame = frame.sort_values("trade_date").set_index("trade_date")
    if frame.empty or frame.index.hasnans or frame.index.has_duplicates:
        raise ValueError("日期或样本不合格")
    close = pd.to_numeric(frame["close"], errors="coerce").astype(float)
    if not np.isfinite(close).all() or close.le(0).any():
        raise ValueError("需有限正价格，不填补缺失价格")
    return (close / close.iloc[0]).rename("equity")

nav = normalized_path(raw)
```

前复权价格归一化方便研究一条连续价格路径，却不能自动代表现金分红再投、费用与税收逐项处理后的账户净值。真正的策略或组合净值应先在自己的持仓与现金台账中建立，再输入算法。使用前复权只是价格口径选择，不是“真实投资回报”认证。

750根也不是必然覆盖完整三年。停牌、上市时间和缺数据会改变行数；如果只看到一部分历史，样本开始之前的峰值和已经经历的水下时间无法从这里恢复出来。

##### 3. 深度、观察数与日历时间各有定义

```python
running_high = nav.cummax()
underwater_curve = nav / running_high - 1
max_drawdown = float(underwater_curve.min())
trough_date = underwater_curve.idxmin() if max_drawdown < 0 else None
below = underwater_curve.lt(0)
groups = (~below).cumsum()
lengths = below.groupby(groups).sum()
longest_observed = int(lengths.max()) if len(lengths) else 0
current_observed = int(below.iloc[::-1].cumprod().sum())
print({"max_drawdown": max_drawdown, "trough_date": trough_date,
       "longest_observed_underwater": longest_observed,
       "current_underwater": current_observed})
```

| 想了解什么 | 需要报告的量 | 不能混用的口径 |
| --- | --- | --- |
| 最深跌幅 | 水下曲线最小值 | 不是最差单日收益 |
| 连续在前高以下多久 | 连续负回撤观察数 | 不含峰值与修复端点 |
| 完整等待多久 | 前高到修复的步数/日历日 | 不等同谷底到修复 |
| 从最低点恢复多久 | 谷底到修复的步数 | 不包含之前的下跌阶段 |
| 当前还在等多久 | 未完成事件已观察长度 | 不是最终恢复期 |

最新水下长度0意味着这次观察达到旧峰值，不是“差不多接近前高”。本文把达到或超过旧峰值定义为修复；若要研究严格创新高，等号不能再作结束条件，结果会有所变化。

##### 4. 用事件表把前高、谷底和修复对应起来

```python
def episodes(series):
    if series.empty or not series.index.is_monotonic_increasing or series.index.has_duplicates:
        raise ValueError("输入需升序且日期唯一")
    value = pd.to_numeric(series, errors="coerce").astype(float)
    if not np.isfinite(value).all() or value.le(0).any():
        raise ValueError("只对正净值使用比例回撤；零或负净值另行处理")
    dd = value / value.cummax() - 1
    peak_index = 0
    first_underwater = None
    lowest_index = None
    raw_episodes = []
    for i in range(1, len(value)):
        if dd.iloc[i] < 0:
            if first_underwater is None:
                first_underwater, lowest_index = i, i
            elif dd.iloc[i] < dd.iloc[lowest_index]:
                lowest_index = i
        else:
            if first_underwater is not None:
                raw_episodes.append((peak_index, lowest_index, i, i - first_underwater))
                first_underwater, lowest_index = None, None
            peak_index = i
    if first_underwater is not None:
        raw_episodes.append((peak_index, lowest_index, None, len(value) - first_underwater))
    records = []
    for p, t, recovery, n in raw_episodes:
        end = recovery if recovery is not None else len(value) - 1
        records.append({
            "peak": value.index[p], "trough": value.index[t],
            "recovery": value.index[recovery] if recovery is not None else pd.NaT,
            "depth": float(dd.iloc[t]), "underwater_count": n,
            "is_completed": recovery is not None,
            "peak_to_recovery_steps": recovery - p if recovery is not None else None,
            "trough_to_recovery_steps": recovery - t if recovery is not None else None,
            "observed_calendar_days": (value.index[end] - value.index[p]).days,
        })
    cols = ["peak", "trough", "recovery", "depth", "underwater_count", "is_completed",
            "peak_to_recovery_steps", "trough_to_recovery_steps", "observed_calendar_days"]
    return dd, pd.DataFrame(records, columns=cols)

curve, table = episodes(nav)
print(table.to_string(index=False))
if not table.empty:
    deepest = table.loc[table["depth"].idxmin()]
    print("最大深度事件:", deepest.to_dict())
    done = table.loc[table["is_completed"].eq(True)]
    print("完成事件中最长等待步数:",
          None if done.empty else done["peak_to_recovery_steps"].max())
```

这个扫描过程每次回到前高就更新最近峰值位置。若前高水平连续出现几次，从最后一次到达该水平算起，避免使用`idxmax()`的第一个并列高点把平顶期也算入等待。谷底并列时保留最早一次最深观察，这一约定也应固定。

没有任何负回撤时，事件表为空；没有已完成事件时，最长完成恢复期为None，不把它写成0天。未修复事件保留NaT和is_completed=False，这叫右删失：真实持续时间可能更长，目前只能报告已经观察到的下限。

日历天数应从两个真实日期直接相减。把交易观察数乘约1.4只是粗略换算，长假和停牌会让它失真。记录步数只有在核对完整交易日历之后，才能准确称作市场交易日数。

##### 5. 水下图怎么读

```python
import matplotlib.pyplot as plt

fig, ax = plt.subplots(figsize=(10, 3))
ax.plot(curve.index, curve * 100, color="steelblue")
ax.axhline(0, color="black", linewidth=0.8)
ax.set_title("Underwater path")
ax.set_ylabel("Drawdown (%)")
fig.tight_layout()
fig.savefig("underwater.png", dpi=150)
plt.close(fig)
```

曲线低谷越深，代表峰谷损失比例越大；低于0持续越久，代表等待越长。图本身不能告诉你未来多久修复，也不能替代风险来源分析。本文没有执行行情、统计或绘图，因此没有新的净值曲线、最大回撤数字或修复日期可以展示。

比较两个策略时，起止区间、采样频率与现金分红口径都要一致。用一个策略的完整十年与另一只股票最近750根比较，不是在比较同一个风险条件；窗口截掉更早高点还可能低估已发生的回撤和等待时间。

##### 6. 常见问题（FAQ）

**Q：1. 波动率与最大回撤哪个更能说明风险？**

**A：** 两者描述不同侧面。波动率看收益的分散，回撤看已观察路径中峰谷损失；有反弹的回撤区间也可能很长，不能把它等同持续下跌或用其中一个完全代替另一个。

**Q：2. 恢复期到底从哪里开始算？**

**A：** 可以从前高算总等待，也可以从谷底算修复阶段，但必须标明。当前仍水下时，只能报告截至样本末尾的已观察时长，不能称作完整恢复期。

**Q：3. 水下曲线为什么不高于0？**

**A：** 分母是截至当时的最大净值，当前净值不会大于这个最大值，所以比例减1不为正。0表示达到旧高，负值表示尚未恢复到对应前高。

**Q：4. 获取数据需要哪种权限？**

**A：** 当前QuantDash账号能读取的标的、历史范围与批量额度，应以官方说明及实际响应确认。没有固定免费数量或套餐门槛可从本教程直接推断。

##### 7. 小结

回撤深度回答“跌过多深”，事件表回答“这次从哪里开始、何时最深、是否已经修复”。把未完成事件保留下来、把记录与日历时间分开，比用一个模糊的“恢复天数”更能支持实际风险讨论。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-11_1500_C_csdn -->
#### CSDN

来源：Sheet2 第95行｜如何用 Python计算 CR能量指标（中间意愿指标）？

标题：Python计算CR能量指标：前日中价、非负价差与零分母处理

摘要：完整计算CR26前日中价与非负两侧价差、零分母、MA10/20和区间，并实现五股60根低CR筛选及逐股审计。

正文：

**一句话回答：**CR以昨日`(high+low)/2`为基准，分别累计近N条观察的`max(今日high−昨日中价,0)`与`max(昨日中价−今日low,0)`，二者相除后乘100。默认N=26；第一条没有昨日中价，至少需要27根价格。分母为0时保留不可定义状态，不能把它当成低CR候选。

##### 1. “能量”是价差统计，不是真实资金或意愿

CR使用高低价相对前日中价的偏移，BR的常见定义则使用前日收盘作为参照。两者基准不同，不代表CR已经直接测量投资者心理、买卖盘或真实资金流，更不能从“更居中”的基准推导哪一个普遍更准确。

两个差值都要先截断到非负，再在窗口里求和。若直接把负值一起累加，可能互相抵消，得到另一种指标。基准也必须来自前一天，使用当日中价会改变定义，不能仍称为同一个CR实现。

##### 2. 获取250根前复权日线

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY从安全运行环境读取，不展示真实密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=250,
                    adjust="forward", to_dataframe=True)


def clean_hlc(frame):
    required = ["trade_date", "high", "low", "close"]
    if frame is None or frame.empty or not set(required).issubset(frame.columns):
        raise ValueError("日线为空或缺少HLC")
    d = frame[required].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for c in ["high", "low", "close"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
        if not np.isfinite(d[c]).all() or d[c].le(0).any():
            raise ValueError("价格非正、缺失或无穷")
    if ((d["high"] < d["low"]).any() or (d["close"] < d["low"]).any()
            or (d["close"] > d["high"]).any()):
        raise ValueError("HLC区间不一致")
    return d
```

前复权用于减少公司行动的机械价格跳变对跨日比较的影响，HLC必须来自同一口径。它不保证数据没有停牌或缺行，也不表示复权曲线就是已模拟费用和分红现金的账户净值。

##### 3. 完整CR及分母状态

```python
def cr(frame, n=26):
    if not isinstance(n, int) or n < 1:
        raise ValueError("n须为正整数")
    d = clean_hlc(frame)
    prior_mid = ((d["high"] + d["low"]) / 2).shift(1)
    up = (d["high"] - prior_mid).clip(lower=0)
    down = (prior_mid - d["low"]).clip(lower=0)
    up_sum = up.rolling(n, min_periods=n).sum()
    down_sum = down.rolling(n, min_periods=n).sum()
    d["CR"] = up_sum / down_sum.where(down_sum > 0) * 100
    d["down_sum"] = down_sum
    d["zero_denominator"] = down_sum.eq(0)
    return d

df = cr(raw, n=26)
print(df[["trade_date", "close", "CR", "zero_denominator"]].tail(5).to_string(index=False))
```

首行prior_mid为NaN，价差也保持NaN，不将未知方向补0。因此26个完整跨日价差需要27根HLC，头部预热缺失是正常结果，不是接口出错。请求40根常能提供一定缓冲，但若还需要长均线，必须按总预热长度再计算。

| 字段或参数 | 定义 | 使用边界 |
| --- | --- | --- |
| n | 26条跨日价差 | 记录有缺日时不等于完整市场交易日数 |
| prior_mid | 昨日最高最低均值 | 不是当日中价，也不是昨日收盘 |
| up/down | 截断到0以上的高低偏移 | 无成交量和订单归因 |
| CR | 上侧累计/下侧累计×100 | 可大于100，不是0至100概率 |
| zero_denominator | 完整窗口下侧和为0 | 本文输出NaN，另保留标记 |

下侧累计很小但仍为正时，CR可能非常大，应检查原始HLC与价格调整，而不是随意截到300。下侧和为0时，可能是只有上侧价差，也可能两侧都为0；比例本身不可定义，不用0或普通区间标签掩盖。

##### 4. 均线与区间只是观察规则

```python
df["CR_ma10"] = df["CR"].rolling(10, min_periods=10).mean()
df["CR_ma20"] = df["CR"].rolling(20, min_periods=20).mean()


def cr_zone(value):
    if pd.isna(value) or not np.isfinite(value):
        return "不可判断：预热或分母异常"
    if value < 40:
        return "低比值观察区"
    if value <= 160:
        return "中间观察区"
    if value <= 300:
        return "较高比值观察区"
    return "高比值观察区"

print(cr_zone(df["CR"].iloc[-1]))
```

| 示例区间 | 本文标签 | 不能据此保证 |
| --- | --- | --- |
| <40 | 低比值 | 已筑底或将反弹 |
| 40至160 | 中间区 | 无风险或收益稳定 |
| >160至300 | 较高比值 | 未来继续走强 |
| >300 | 高比值 | 马上回落；其他约定也可能关注400附近 |

这些是经验参考，不是经本文验证的临界值。筛选≤60又是另一条候选规则，包含40至60的一部分中间区，不能都叫超卖。代码完整划分区间，也避免NaN比较都为False后误落入“正常区”。

本例MA10和MA20是普通、不平移的CR均线。传统a/b/c/d线的周期与显示偏移存在不同约定，不能把这两条线冒称已经复刻某终端。若要加入偏移，应先固定公式和方向；不得用负shift把未来指标提前搬到过去。CR26的第一条均线MA10至少需36根价格，MA20至少需46根。

##### 5. 五只股票批量筛选低CR

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
batch = qd.klines.batch(codes, period="1d", count=60,
                        adjust="forward", to_dataframe=True)


def low_cr_candidates(data, symbols, closed_day, threshold=60.0):
    target = pd.Timestamp(closed_day)
    hits, audit = [], []
    for symbol in symbols:
        try:
            raw = data.get(symbol)
            if raw is None or raw.empty:
                raise ValueError("未返回日线")
            d = clean_hlc(raw)
            d = d.loc[d["trade_date"] <= target]
            if d.empty or d["trade_date"].iloc[-1].normalize() != target.normalize():
                raise ValueError("目标收盘日缺失")
            result = cr(d, 26)
            current = result["CR"].iloc[-1]
            if pd.isna(current) or not np.isfinite(current):
                raise ValueError("CR预热不足或分母不可用")
            if current <= threshold:
                hits.append({"symbol": symbol, "CR": float(current), "date": str(target.date())})
            audit.append({"symbol": symbol, "status": "valid"})
        except (ValueError, KeyError, TypeError) as exc:
            audit.append({"symbol": symbol, "status": "unavailable", "error": str(exc)})
    return pd.DataFrame(hits, columns=["symbol", "CR", "date"]), pd.DataFrame(audit)

# 仅示范参数，未执行该日筛选。
hits, audit = low_cr_candidates(batch, codes, "2026-12-10")
print(hits.to_string(index=False))
print(audit.to_string(index=False))
```

这段代码只扫描列出的五只股票，不是已经完成了全市场统计。扩展时应先取得核验过的标的池，再遵循实际权限、额度和分批要求；不能根据五股返回就声称全市场覆盖。60根对26价差有容量余量，但停牌、缺日和不足历史仍要保留失败记录。

最新日线若没完成，CR与候选也会变化。阈值判断使用完整精度，展示时再舍入；低CR、高CR都可能在价格趋势中持续，不能单独作为买卖时点。本文没有运行指标或行情代码，没有新的CR数字或候选名单。

##### 6. 常见问题（FAQ）

**Q：1. CR与BR为什么不是一回事？**

**A：** CR的常见基准是前日高低均值，BR通常用前日收盘。它们比较的价差不同，但都不是直接的心理、真实资金或订单指标，不能仅凭基准“更居中”宣称普遍更优。

**Q：2. CR均线如何理解？**

**A：** 本例使用无平移MA10/20作平滑观察。传统多线的周期及偏移需单独定义，核对显示移动方向，不能靠负shift提前使用未来值，也不保证交叉具有预测效果。

**Q：3. 默认26日要多少数据？**

**A：** 26个已知跨日价差至少需要27根HLC。若再计算10或20点CR均线，需要更多预热；停牌与缺行还要另核对，不能只看请求count。

**Q：4. 批量计算需要付费吗？**

**A：** 标的、历史长度和批量范围以当前QuantDash账号及官方说明为准。不承诺固定免费数量、套餐名称或全市场调用速度。

##### 7. 小结

CR的可复核实现依赖三个细节：前日中价、非负价差、完整窗口和分母状态。把均线约定、阈值边界及实际扫描范围同时写清楚，再将结果当作价格行为描述，才能避免把“能量”名称误当交易证据。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第72行｜如何用 Python 回测 MACD 金叉死叉策略？（真实收益与频繁交易的代价）

标题：Python回测MACD金叉死叉：12/26/9、次日开盘、成本与同区间基准

摘要：完整实现MACD12/26/9严格交叉、35根预热、下一开盘成交和万13费用，保留三股旧口径收益表并给出同起止基准、净值和订单。

正文：

**一句话回答：**用递推EMA计算DIF与DEA，严格判断上一观察的DIF≤DEA、当前DIF>DEA为金叉，反向为死叉。收盘信号应在下一根开盘执行，记录买卖动作与未平仓状态，并用相同起止、成本和期末估值口径比较买入持有；指标名称不能保证策略收益。

##### 1. 为什么不能只看DIF在DEA上方

DIF>DEA描述当前相对位置，不等于当天刚发生上穿。若每天在上方就重复买，会变成另一套仓位规则。本例只在空仓遇到金叉入场、持仓遇到死叉退出，不加仓、不做空。

MACD由过去价格平滑得到，存在滞后；震荡时交叉可能反复出现，也可能错过部分早期上涨。但不能据此预先保证它必然跑输或趋势行情里一定不如持有。费用、执行时点和样本区间都需要真实计算，不能由流行说法替代。

##### 2. 价格输入与12/26/9递推约定

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY通过安全环境变量提供，不打印真实值。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()


def clean_open_close(raw):
    if raw is None or raw.empty:
        raise ValueError("没有日线")
    df = raw[["trade_date", "open", "close"]].copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="raise")
    df = df.sort_values("trade_date").reset_index(drop=True)
    if df["trade_date"].isna().any() or df["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for col in ["open", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if not np.isfinite(df[col]).all() or df[col].le(0).any():
            raise ValueError("开收盘价格不合格")
    return df


def macd(close, fast=12, slow=26, signal=9):
    if not (1 <= fast < slow) or signal < 1:
        raise ValueError("EMA周期不合法")
    ef = close.ewm(span=fast, adjust=False).mean()
    es = close.ewm(span=slow, adjust=False).mean()
    dif = ef - es
    dea = dif.ewm(span=signal, adjust=False).mean()
    return dif, dea
```

adjust=False表示从序列起点递推，这里EMA种子取第一条价格，DEA从第一条DIF递推。与用更长前置历史或不同初始均值的软件，有限样本结果可能不同；跳过35根只是固定预热选择，不代表指标已与所有终端完全收敛。

| 参数或条件 | 本文设置 | 解释 |
| --- | --- | --- |
| fast/slow | 12/26 | DIF为两条EMA之差 |
| signal | 9 | DEA为DIF的EMA |
| count | 500根日线 | 以实际返回长度为准 |
| warmup | 至少35根 | 默认约slow+signal，种子影响仍可能存在 |
| fee | 0.0013单边 | 约万13的简化成本参数 |
| 入场/退出 | 严格交叉 | 不是每天根据大小重复下单 |
| 执行 | 下一条日线open | 最后一个收盘信号不凭空成交 |

前复权帮助减少公司行动造成的机械价格跳变，但以复权价格和小数份额交易只是连续价格模型。分红现金、股份变化、整数手和真实撮合没有因此被精确模拟。

##### 3. 完整事件回测与订单日志

```python
def macd_backtest(symbol, count=500, fee=0.0013, warmup=35,
                  fast=12, slow=26, signal=9, closed_date=None):
    if not np.isfinite(fee) or not (0 <= fee < 1):
        raise ValueError("费用不合法")
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    df = clean_open_close(raw)
    if closed_date is not None:
        cutoff = pd.Timestamp(closed_date)
        df = df.loc[df["trade_date"] <= cutoff].reset_index(drop=True)
        if df.empty or df["trade_date"].iloc[-1].normalize() != cutoff.normalize():
            raise ValueError("没有指定的已收盘观察日")
    dif, dea = macd(df["close"], fast, slow, signal)
    gold = dif.gt(dea) & dif.shift(1).le(dea.shift(1))
    dead = dif.lt(dea) & dif.shift(1).ge(dea.shift(1))
    start = max(warmup, slow + signal)
    if len(df) <= start or start < 2:
        raise ValueError("预热后没有足够评价观察")
    cash, units = 1.0, 0.0
    orders, path = [], []
    for i in range(start, len(df)):
        px = float(df["open"].iloc[i])
        if units == 0 and bool(gold.iloc[i - 1]):
            units = cash / (px * (1 + fee))
            cash = 0.0
            orders.append({"side": "buy", "signal_date": df["trade_date"].iloc[i - 1],
                           "fill_date": df["trade_date"].iloc[i], "price": px})
        elif units > 0 and bool(dead.iloc[i - 1]):
            cash = units * px * (1 - fee)
            units = 0.0
            orders.append({"side": "sell", "signal_date": df["trade_date"].iloc[i - 1],
                           "fill_date": df["trade_date"].iloc[i], "price": px})
        path.append({"date": df["trade_date"].iloc[i],
                     "equity": cash + units * df["close"].iloc[i]})
    curve = pd.DataFrame(path).set_index("date")["equity"]
    initial_and_close = pd.Series([1.0] + curve.tolist())
    benchmark = float(df["close"].iloc[-1]) / (
        float(df["open"].iloc[start]) * (1 + fee))
    return {"symbol": symbol,
            "start_date": str(df["trade_date"].iloc[start].date()),
            "end_date": str(df["trade_date"].iloc[-1].date()),
            "strategy_ret_pct": (float(curve.iloc[-1]) - 1) * 100,
            "buyhold_net_marked_ret_pct": (benchmark - 1) * 100,
            "max_drawdown_pct": float((initial_and_close / initial_and_close.cummax() - 1).min()) * 100,
            "orders": len(orders), "completed_round_trips": sum(o["side"] == "sell" for o in orders),
            "holding_at_end": bool(units > 0),
            "equity_curve": curve, "order_log": pd.DataFrame(orders)}

for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    report = macd_backtest(symbol, closed_date="2026-12-10")
    print({k: v for k, v in report.items() if k not in {"equity_curve", "order_log"}})
```

日期只是展示显式截止日参数，本文未查询或回测该日。若不指定closed_date，也需先核对最后一根是否已完成，不能把盘中数据当最终收盘。

每次开盘只看上一根已知的交叉，避免用当前收盘信息又假定同一收盘成交。起点是共同预热结束后的开盘，基准在同一开盘买入、同一末日收盘估值，扣相同买入成本；两者都没有强制末日卖出，所以不扣尚未发生的卖出费。

订单日志区分单边动作数与实际完成卖出次数。期末持仓只作估值，不把奇数订单除2就当作全部平仓。回撤从初始1与收盘财富计算，未覆盖盘中更深损失。

##### 4. 三股历史对照及其时序限制

以下为旧教学口径的历史记录：约500个价格观察，跳过35根，含简化费用，使用信号同日收盘假定成交。它没有在本文复算，也不是上面次日开盘版本的收益结果。

| 历史标的 | 历史策略收益 | 历史买入持有 | 单边动作数 |
| --- | --- | --- | --- |
| 贵州茅台600519.SH | -16.3% | -13.5% | 19 |
| 平安银行000001.SZ | +4.7% | +7.3% | 17 |
| 招商银行600036.SH | -0.6% | +13.4% | 20 |

这组历史记录都落后于当时基准，但没有完整起止日期与订单路径可在这里复核归因；不能仅凭表格就把差距全归为手续费或假信号。执行时点、成本计提、种子与窗口改变后，必须重新计算，不能沿用这几个数字证明新模型。

信号多会增加换手成本，但毛收益也可能变化，不能据此保证净收益随信号数单调下降。同样，基准对照提供机会成本背景，不等于绝对收益本身没有研究价值。

##### 5. 周线、过滤器与现实执行

周线可能减少观察和信号，但会更滞后，是否更稳或更有效仍需验证。先按完整周线形成指标，周结束之后才知道该周交叉，不能把周五收盘计算出的值提前用于周内交易；下一可成交时点也要重新定义。

加入ADX≥25、均线趋势或其他入场过滤后，就是另一套系统。需要明确过滤器的计算、预热、可知时间与退出条件，重新检验成本和样本外结果，不能默认它已经消除震荡误触发。本文没有调用未经资料确认的SDK指标接口。

该教学模型没有完整模拟停牌、涨跌停、开盘无成交、冲击成本、整数手和历史可投资股票池。前后两条日线若跨多天，下一条open不一定是下一市场交易日；实盘需要相应交易日历、执行规则和风控，不能直接复制函数下单。

##### 6. 常见问题（FAQ）

**Q：1. 为什么某段MACD策略会比持有差？**

**A：** 平滑滞后、震荡换手、成本与错过上涨都可能影响结果，具体要从订单和价格路径验证。某三股的历史差距不证明所有时期都跑输，也不能保证趋势行情下一定有效。

**Q：2. 改用周线是否更好？**

**A：** 周期变化会同时改变信号频率、滞后和评价样本。必须用完整周结束后的可知信息定义执行时点，再跨标的与区间验证，不能只看信号变少。

**Q：3. 这段代码能直接实盘运行吗？**

**A：** 它是历史教学模型，虽然修正为下一开盘执行，仍缺真实撮合、交易制度、现金与股份变化及完整风控。不能把模拟的复权小数份额当作可直接提交的真实订单。

**Q：4. 读取500根日线有什么权限前提？**

**A：** 按当前QuantDash账号的标的、历史与批量范围确认。500是请求容量，不是固定免费权益或所有标的都具备的历史长度。

##### 7. 小结

一套可复核的MACD比较，应先把递推口径、交叉定义、信号和成交日期、费用及同区间基准写清楚。历史跑输表格可以保留，但修正执行假设后需要新计算；没有真实运行就不应把旧数字当新验证。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第95行｜如何用 Python计算 CR能量指标（中间意愿指标）？

标题：CR低就意味着筑底吗？Python计算前日中价比值与均线的边界

摘要：完整计算CR26前日中价与非负两侧价差、零分母、MA10/20和区间，并实现五股60根低CR筛选及逐股审计。

正文：

**一句话回答：**CR比较的是近N条观察中，高价超过前日中价的非负差值之和，与前日中价超过低价的非负差值之和。它不是成交量指标，也不是筑底概率。默认26条跨日价差需要至少27根HLC，分母为0或预热不足时，应保留不可判断。

##### 1. 先把“意愿”这个名字还原成价格公式

CR的参照点是前一天最高和最低的平均，BR的常见参照点是前一天收盘。两种公式描述的是不同价格关系；参照取中间位置不等于它直接测量了更中性的真实投资者心理。

公式还规定两侧都只保留正部分。若今天最高价没高过昨天中价，上侧贡献为0而不是负数；若今天最低价在昨天中价上方，下侧也为0。把负值原样求和，或者换成今天中价，就已经换了定义。

##### 2. 用同口径HLC建立输入

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY从安全配置中读取，不在正文填写。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
prices = qd.klines.get("600519.SH", period="1d", count=250,
                       adjust="forward", to_dataframe=True)


def valid_prices(raw):
    cols = ["trade_date", "high", "low", "close"]
    if raw is None or raw.empty or not set(cols).issubset(raw.columns):
        raise ValueError("没有完整HLC日线")
    frame = raw[cols].copy()
    frame["trade_date"] = pd.to_datetime(frame["trade_date"], errors="raise")
    frame = frame.sort_values("trade_date").reset_index(drop=True)
    if frame["trade_date"].isna().any() or frame["trade_date"].duplicated().any():
        raise ValueError("日期不唯一或缺失")
    for name in ["high", "low", "close"]:
        frame[name] = pd.to_numeric(frame[name], errors="coerce")
        if not np.isfinite(frame[name]).all() or frame[name].le(0).any():
            raise ValueError("存在非有限或非正价格")
    if ((frame["high"] < frame["low"]).any()
            or (frame["close"] < frame["low"]).any()
            or (frame["close"] > frame["high"]).any()):
        raise ValueError("高低收盘范围冲突")
    return frame
```

跨日价差需要一致的价格调整方式，前复权可以减少送转等机械跳价干扰，但不是所有数据问题的解决器。停牌、缺行或复权快照变化仍应记录；“前一条记录”若跨了很久，也不能毫无说明地解释为标准的一日变化。

##### 3. 让分母异常和预热直接出现在结果中

```python
def calculate_cr(raw, n=26):
    if not isinstance(n, int) or n < 1:
        raise ValueError("窗口需为正整数")
    frame = valid_prices(raw)
    yesterday_mid = (frame["high"].shift() + frame["low"].shift()) / 2
    upward = (frame["high"] - yesterday_mid).clip(lower=0)
    downward = (yesterday_mid - frame["low"]).clip(lower=0)
    positive_sum = upward.rolling(n, min_periods=n).sum()
    negative_sum = downward.rolling(n, min_periods=n).sum()
    frame["CR"] = 100 * positive_sum / negative_sum.where(negative_sum > 0)
    frame["denominator_zero"] = negative_sum.eq(0)
    return frame

result = calculate_cr(prices, 26)
print(result[["trade_date", "close", "CR", "denominator_zero"]].tail(5).to_string(index=False))
```

第一根没有昨天中价，因此保留缺失；不能填0凑齐26个方向价差。CR也没有0至100的上界，它是一个乘100的比值。若分母为0，输出NaN并记录标记，避免无穷大或异常值被错划进低值名单。

| 容易混淆的位置 | 这里如何定义 |
| --- | --- |
| 基准日期 | 昨天，使用shift(1) |
| 正负价差 | 每天先clip到非负，再滚动求和 |
| 完整窗口 | N=26时至少27个价格观察 |
| 分母为0 | 不定义比值，保留状态，不填0 |
| 分母很小但正 | 可能有很大的有效比值，需回查数据与口径 |

250根只是请求容量，不是保证有效样本已足够的证据。即使使用60根批量请求，也应对每个标的实际返回和末日状态逐一检查。

##### 4. 区间和均线应按具体约定阅读

```python
result["CR_MA10"] = result["CR"].rolling(10, min_periods=10).mean()
result["CR_MA20"] = result["CR"].rolling(20, min_periods=20).mean()


def describe_cr(v):
    if pd.isna(v) or not np.isfinite(v):
        return "没有可用比值"
    if v < 40:
        return "低区间观察"
    if v <= 160:
        return "中段观察"
    if v <= 300:
        return "较高中段"
    return "高区间观察"

print(describe_cr(result["CR"].iloc[-1]))
```

可以用<40、40至160、160以上至300、>300描述位置，有的研究会另关注400附近，但没有统一阈值保证底部或顶部。低值可能续弱，高值也可能续强；“超买”“超卖”标签不能替代明确交易规则。

筛≤60与筛<40不是同一件事，前者还包含40至60的中段。代码按未舍入值判断，并将不可定义状态单列，不让NaN通过一串比较后落入默认“正常”。

两条均线在这里不作平移，只是10和20点CR的滚动均值。传统a/b/c/d曲线的周期和移位规则需要单独核对，本例没有宣称复刻它们。若没有精确定义“向前”，不能贸然负shift，把以后才知道的数提前用于历史判断。26点CR再接MA10/20，至少分别需要36/46根价格。

##### 5. 用五股例子做低CR候选表

```python
symbols = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
batch = qd.klines.batch(symbols, period="1d", count=60,
                        adjust="forward", to_dataframe=True)


def screen(data, symbols, target_day, limit=60.0):
    day = pd.Timestamp(target_day)
    selected, checks = [], []
    for symbol in symbols:
        try:
            k = data.get(symbol)
            if k is None or k.empty:
                raise ValueError("该标的没有返回")
            d = valid_prices(k)
            d = d.loc[d["trade_date"] <= day]
            if d.empty or d["trade_date"].iloc[-1].normalize() != day.normalize():
                raise ValueError("没有目标已收盘日期")
            current = calculate_cr(d, 26)["CR"].iloc[-1]
            if pd.isna(current) or not np.isfinite(current):
                raise ValueError("比值不可用或预热未满")
            if current <= limit:
                selected.append({"symbol": symbol, "CR": float(current), "day": str(day.date())})
            checks.append({"symbol": symbol, "status": "valid"})
        except (ValueError, KeyError, TypeError) as error:
            checks.append({"symbol": symbol, "status": "unavailable", "error": str(error)})
    return pd.DataFrame(selected, columns=["symbol", "CR", "day"]), pd.DataFrame(checks)

# 日期只作为参数示例，没有执行实际筛选。
selected, checks = screen(batch, symbols, "2026-12-10")
print(selected.to_string(index=False))
print(checks.to_string(index=False))
```

这是一篮子五只股票，不是全市场结果。要扩大范围，应另行核对标的池、分批、权限和数据覆盖，并保留每个失败原因。不能把接口返回的一部分结果包装成全部市场，也不能把盘中仍在变化的日线比值称为已确认收盘信号。

本文没有查询行情、计算CR或输出新的候选；没有用低CR承诺未来反弹，也没有给不同周期的传统移位线编造统一公式。

##### 6. 常见问题（FAQ）

**Q：1. CR和BR的基准差在哪里？**

**A：** 一个常用前日高低均值，另一个常用前日收盘。两种价差统计反映不同参照关系，不足以认定哪一种直接代表真实多空意愿或普遍更可靠。

**Q：2. CR配几条均线才正确？**

**A：** 取决于你采用的完整约定。这里用无平移的MA10/20辅助观察；若需要传统四线，要明确周期和移动方向，不能偷用未来值或沿用别的软件结论。

**Q：3. 26这个周期如何理解？**

**A：** 它是26个完整的跨日价差观察，因第一根没有参照价，至少要27根HLC。若再平滑或存在缺行情，还要增加并核对实际覆盖。

**Q：4. 全市场扩展需要什么权限？**

**A：** 以当前QuantDash账号的标的、历史长度和批量范围为准。先验证数据与字段，不承诺免费数量、套餐门槛或任意市场都能一次返回。

##### 7. 小结

先把CR还原成明确的价差比值，再检查预热、分母与阈值，才适合讨论它处于什么区间。均线和候选表提供的是观察方式，不是对真实心理、筑底概率或未来收益的直接测量。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-11_1300_D_csdn -->
#### CSDN

来源：Sheet2 第90行｜如何用 Python 获取上证指数、沪深300、中证500 等指数行情？

标题：Python获取A股指数行情：沪深300代码、日线快照与相对强弱对齐

摘要：完整覆盖六种指数代码、沪深300250根日线、双指数快照及个股对齐120根相对表现，说明点位、别名和分红口径。

正文：

**一句话回答：**可通过同一套`klines.get`和`quotes.get`查询已支持的指数标的，例如沪深300为`000300.SH`。需要区分指数点位与股票价格、不同代码别名的实际支持情况，以及个股和指数的共同观察日期；相对强弱线是归一化价格比值，不是扣费后的策略收益。

##### 1. 先确认指数标识，避免同数字代码混用

指数行情常用于基准比较、Beta研究、相对表现和市场环境描述。接口调用形式可与股票相似，但标的类型、字段含义及访问范围仍需核对，不能据此认定所有字段在每个指数上都有相同业务解释。

最典型的错误是把`000001.SH`与`000001.SZ`混淆：前者在这里是上证指数，后者是平安银行。数字部分相同不表示同一标的，交易所后缀不能省略后再靠猜测恢复。

| 指数名称 | 示例代码 | 说明 |
| --- | --- | --- |
| 上证指数 | 000001.SH | 上海市场综合指数，勿与000001.SZ混用 |
| 沪深300 | 000300.SH，亦常见399300.SZ | 两种发布/行情代码的支持需看实际数据定义 |
| 中证500 | 000905.SH | 常用于中盘方向的基准研究 |
| 上证50 | 000016.SH | 上海大盘代表性成份股指数 |
| 深证成指 | 399001.SZ | 成份股指数，不是深市全部股票的简单综合 |
| 创业板指 | 399006.SZ | 创业板代表性成份股指数 |

这些代码作为请求例子，不意味着任何账号、任何时间都能返回全部历史。选择基准还要结合策略的可投资范围、风格与指数编制定义，不能只凭“大盘”“成长”几个标签就认定匹配。

##### 2. 获取沪深300历史日线

```bash
python -m pip install quantdash pandas numpy
# 在安全环境设置 QUANTDASH_API_KEY，不打印或提交真实密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
hs300 = qd.klines.get("000300.SH", period="1d", count=250,
                       adjust="none", to_dataframe=True)


def ordered_index_bars(frame):
    required = ["trade_date", "open", "close"]
    if frame is None or frame.empty or not set(required).issubset(frame.columns):
        raise ValueError("指数日线为空或缺少所需字段")
    out = frame.copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").reset_index(drop=True)
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("指数日期不合格")
    for col in ["open", "close"]:
        out[col] = pd.to_numeric(out[col], errors="coerce")
        if not np.isfinite(out[col]).all() or out[col].le(0).any():
            raise ValueError(f"{col}包含无效点位")
    return out

hs300 = ordered_index_bars(hs300)
print(hs300[["trade_date", "open", "close"]].tail(3).to_string(index=False))
print("最后观察日期:", hs300["trade_date"].iloc[-1].date())
print("最后观察点位:", round(float(hs300["close"].iloc[-1]), 2))
```

指数点位不是一股可成交证券的价格，不按个股送转方式自行复权。这里显式none，避免将股票的forward参数机械复制到指数。价格指数与全收益指数又是不同序列，是否计入现金分红要看指数定义，不能因为都是指数就当成总回报相同。

取到最后一行只说明它是本次响应中最新记录；如果盘中日线尚未完成，不能把它称为当日最终收盘。本文没有运行查询，不提供新的点位或条数结果。

##### 3. 指数实时快照与单位核对

```python
snapshot = qd.quotes.get(symbols=["000300.SH", "000905.SH"], to_dataframe=True)
fields = ["symbol", "last_price", "prev_close", "high", "low"]
missing = [c for c in fields if c not in snapshot]
if missing:
    raise ValueError(f"快照缺字段: {missing}")
print(snapshot[fields].to_string(index=False))
if "ext.change_pct" in snapshot:
    # 在确认该字段为小数比例口径后，乘100显示百分数；0.01对应1%。
    pct = pd.to_numeric(snapshot["ext.change_pct"], errors="coerce") * 100
    print(pd.DataFrame({"symbol": snapshot["symbol"], "change_pct": pct}).to_string(index=False))
```

快照的最新价、前收和高低点是相应指数点位观察，比较不同指数时还要看报价时间是否一致。没有核实时间字段，不应把两个不同步快照的点位差异解释为走势差异。上面的代码没有凭空添加一个假定存在的时间戳列。

指数的volume、amount若有返回，需要确认提供者对成份股范围、加总、单位和缺失值的定义，不能一概说所有指数成交量都等于某种成份股简单相加。也不能拿指数volume直接当成一只股票的可成交股数。

##### 4. 个股与沪深300建立共同日期样本

```python
def close_series(symbol, n=120, adjust="none"):
    k = qd.klines.get(symbol, period="1d", count=n, adjust=adjust,
                      to_dataframe=True)
    if k is None or k.empty:
        raise ValueError(f"{symbol}无数据")
    d = k[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").set_index("trade_date")
    if d.index.hasnans or d.index.has_duplicates:
        raise ValueError("日期缺失或重复")
    close = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(close).all() or close.le(0).any():
        raise ValueError("收盘价格/点位不合格")
    return close

stock = close_series("600519.SH", n=120, adjust="forward")
benchmark = close_series("000300.SH", n=120, adjust="none")
union = pd.concat([stock.rename("stock"), benchmark.rename("index")], axis=1)
missing_rows = union.isna().sum().to_dict()
common = union.dropna()
if len(common) < 2:
    raise ValueError("共同观察不足")
rs = (common["stock"] / common["stock"].iloc[0]) / (
    common["index"] / common["index"].iloc[0])
last = float(rs.iloc[-1])
label = "样本端点跑赢" if last > 1 else ("样本端点跑输" if last < 1 else "样本端点持平")
print({"共同观察数": len(common), "起点": str(common.index[0].date()),
       "终点": str(common.index[-1].date()), "各列缺行": missing_rows,
       "相对归一化比值": last, "描述": label})
```

两边各请求120根，不代表对齐后仍有120个共同交易日。代码保留并集缺行计数、交集起止和实际长度；停牌、缺数或不同末日都会改变研究区间。若研究特定收盘日，应额外要求双方都覆盖那个已完成日期，不用较早结果冒充当前。

RS线从共同起点归一化为1。末值大于1表示个股这一口径下的增长因子高于指数，等于1应报告持平，不默认归到跑输。它不是市场中性组合或扣掉交易费用的超额收益；若拿来计算Beta或相关性，还要先统一收益间隔与日期，不能只凭价格比值替代回归。

##### 5. 沪深300的两个代码怎么使用

`000300.SH`和`399300.SZ`常作为同一沪深300指数的行情标识，但数据服务是否同时支持、字段时间是否一致，应从实际响应及定义确认。不能因为理论上对应同一指数，就承诺任何时点返回点位绝对相同；一个缓存陈旧也会造成差异。

比较基准时，应说明用的是哪条价格指数或全收益序列。个股前复权价格与价格指数的分红处理可能不完全可比，严谨的总回报研究需要统一处理。中证500、沪深300、创业板指可反映不同范围与风格，但最终基准选择仍应服从策略定义，而不是按最近谁表现弱来挑选。

##### 6. 常见问题（FAQ）

**Q：1. 上证指数和000001.SZ为什么不同？**

**A：** 本文上证指数使用000001.SH，000001.SZ是平安银行。代码后缀参与标的身份识别，不能因为数字部分相同就互换。

**Q：2. 沪深300选000300.SH还是399300.SZ？**

**A：** 可先使用资料中的000300.SH，并核对服务是否支持另一个行情标识。若交叉验证，应对齐报价日期、时刻及指数类型，不把不同步数据的差异误当指数不同。

**Q：3. 指数需要另一套特殊接口吗？**

**A：** 对支持的指数标的，调用形式仍是klines.get与quotes.get，换成完整指数代码即可。支持范围、字段含义和权限仍需实际核对，并非所有股票字段都能无条件套用。

**Q：4. 查询指数要付费吗？**

**A：** 标的、周期、历史深度与快照权限以当前QuantDash账号及官方说明为准。本文不承诺固定免费数量、套餐门槛或某个别名永远可用。

##### 7. 小结

指数取数首先是标的身份问题，其次才是接口调用。明确代码后缀、点位与价格、价格指数与总回报序列，再保存共同日期和样本缺口，相对表现与基准研究才有清楚的解释基础。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第69行｜如何用 Python 回测定投策略（定期定额 DCA）？（和一次性买入对比）

标题：Python回测定期定额DCA：每20条观察投入1000元与一次性买入对照

摘要：完整模拟500根、每20观察投入1000元DCA与同额期初买入，保留现金路径、成本约定和三股历史对照，区分现金流与收益口径。

正文：

**一句话回答：**按预先固定的观察间隔投入同样金额，可计算累计份额、累计投入和期末市值，再与相同总预算的期初一次性买入比较。但期末市值除累计投入的简单比率并未考虑资金投入时点；一次性对照还隐含全部资金起初已可用，不能无条件代表工资逐月到账的情景。

##### 1. 先说明比较的是哪一种资金安排

定投分散的是投入时点，不是保证摊低成本或保证收益。每次金额固定时，价格低买到的份额多、价格高买到的份额少；最终平均买入成本仍可能高于也可能低于初始价格，取决于路径。长期下跌的标的同样可能越投越亏。

本文采用“总预算一开始已备好”的对照：DCA把未投入预算留在现金中，现金收益简化为0；一次性方案在起点全部买入。这样终端预算一致，但两条路径的风险暴露与资金在场时间不同，正是需要解释的比较条件。

如果资金只会随工资逐期到来，期初全额买入在没有借款的情况下并不可行。那是另一组现金流约束，应设计同样可用资金的方案比较，不能把这次结果简单外推成所有投资者的最优选择。

##### 2. 参数、价格与成本口径

```bash
python -m pip install quantdash pandas numpy
# 用安全环境中的 QUANTDASH_API_KEY初始化，不打印密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()


def clean_prices(frame):
    d = frame[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d.empty or d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("数据为空或交易日期不合格")
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    if not np.isfinite(d["close"]).all() or d["close"].le(0).any():
        raise ValueError("价格必须为正且有限")
    return d
```

| 参数与口径 | 教学设置 | 限制 |
| --- | --- | --- |
| count | 500根日线 | 实际可用条数未必500 |
| every | 20条日线观察 | 约月度，不等于每个自然月同一天 |
| amount | 每次1000元总支出 | 默认允许小数份额 |
| fee | 默认0 | 可按成交金额加入简化单边费率 |
| 成交假设 | 固定计划日收盘价 | 预先决定日期，不按当天已知涨跌择时，但真实收盘成交仍需机制支持 |
| 期末 | 持有份额按最后收盘估值 | 不强制卖出，不扣没有发生的卖出费 |
| 现金收益 | 0 | 不代表真实货币资金收益 |

前复权日线有助于减少公司行动产生的机械跳价，但用调整后价格买卖小数份额不是对分红到账和再投的精确记账。若要复现真实账户，需要原始成交价格、现金和股份变化、税费、整数手与具体交易规则，不能直接说“前复权已经精确包含全部红利再投资”。

##### 3. 完整定投与一次性对照函数

```python
def dca_backtest(symbol, count=500, every=20, amount=1000.0, fee=0.0):
    if not isinstance(every, int) or every < 1:
        raise ValueError("every须为正整数")
    if not np.isfinite(amount) or amount <= 0 or not np.isfinite(fee) or not (0 <= fee < 1):
        raise ValueError("金额与费率不合法")
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    df = clean_prices(raw)
    buy_positions = list(range(0, len(df), every))
    total_budget = amount * len(buy_positions)
    cash, shares, invested = total_budget, 0.0, 0.0
    orders, path = [], []
    buy_set = set(buy_positions)
    for i, row in df.iterrows():
        px = float(row["close"])
        if i in buy_set:
            # 每期amount含交易成本，费用按成交金额乘fee计算。
            quantity = amount / (px * (1 + fee))
            shares += quantity
            cash -= amount
            invested += amount
            orders.append({"date": row["trade_date"], "price": px,
                           "outlay": amount, "shares_bought": quantity})
        path.append({"date": row["trade_date"], "cash": cash,
                     "asset_value": shares * px, "total_wealth": cash + shares * px})
    last_price = float(df["close"].iloc[-1])
    final_value = shares * last_price
    lump_shares = total_budget / (float(df["close"].iloc[0]) * (1 + fee))
    lump_value = lump_shares * last_price
    return {
        "symbol": symbol, "first_date": str(df["trade_date"].iloc[0].date()),
        "last_date": str(df["trade_date"].iloc[-1].date()), "observations": len(df),
        "buys": len(orders), "invested": invested, "initial_budget": total_budget,
        "dca_final_asset_value": final_value,
        "dca_ret_pct": (final_value / invested - 1) * 100,
        "lump_ret_pct": (lump_value / total_budget - 1) * 100,
        "cash_at_end": cash,
        "cash_inclusive_path": pd.DataFrame(path), "orders": pd.DataFrame(orders),
    }

for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    result = dca_backtest(symbol)
    print({k: v for k, v in result.items() if k not in {"cash_inclusive_path", "orders"}})
```

当实际返回500条、every20，从索引0到480共买25次，总预算25000元；返回少于500条时，代码报告实际观察数、买入次数与预算，不沿用25次的历史输出。所有预定买入在样本末日之前完成，期末现金理论上为0，浮点计算可有微小误差。

预定日期按观察行数而不是完整市场交易日历推进，停牌或缺数会改变现实间隔。真实扣款还要决定非交易日顺延、当日无法成交怎样处理，以及金额不足整数手时是否留现金；这些规则没有在教学模型里被假装解决。

##### 4. 收益比率不是年化资金加权收益

`最终市值/累计投入−1`可以描述累计支出对应的终端盈亏，但不反映每笔钱实际停留时间。若采用逐期外部流入，应按每笔流入与终值计算合适的资金加权收益；若评估策略本身的时间加权表现，也需要正确处理外部现金流。两种年化指标都不能从这个简单比率直接推出来。

在本例全部预算起初已备好的设定下，cash_inclusive_path把尚未投入的现金也留在账户财富中。若画收益或回撤，应使用这个同一预算下的总财富路径，不能只用不断注资的资产市值把新投入误当投资盈利。

默认fee0保留无费用演示口径；改为正费率时，DCA与一次性都按相同成交金额费率扣买入成本。它仍不是包含最低佣金、差异税费、冲击与真实滑点的执行模型，也没有执行最终卖出，不能称为真实实盘净收益。

##### 5. 保留历史对照，不把旧数字当作新结果

历史示例约500条观察、每20条投1000元、未计手续费，记录如下。它没有在本文重新计算，且缺完整起止日期清单，不是当前三只股票的收益，也不保证与本版显式现金路径及数据快照相同。

| 历史标的 | 次数 | 累计投入 | 定投收益 | 一次性收益 |
| --- | --- | --- | --- | --- |
| 贵州茅台600519.SH | 25 | 25000 | -7.4% | -2.7% |
| 平安银行000001.SZ | 25 | 25000 | +8.3% | +23.7% |
| 招商银行600036.SH | 25 | 25000 | +8.3% | +32.5% |

这组记录中一次性方案都更高，不能据此保证未来仍如此。对于持续单调上行的理想路径，早投入一般能获得更多上涨暴露；波动与下跌路径则会改变比较。定投可分散单一投入时点的依赖，也可能失去早期上涨，不存在只靠分批就保证降低所有风险的结论。

若目标是定投指数，应研究实际可交易的ETF或基金及其费率、跟踪误差和现金规则，指数点位本身不能直接买入。宽基可以分散部分个股风险，但不能据此承诺长期上涨概率或消除市场风险。

##### 6. 常见问题（FAQ）

**Q：1. 为什么有人愿意采用定投而不一次性买入？**

**A：** 分批可以匹配持续现金流、减少把全部预算集中在一个时点的依赖，也带来不同的资金暴露与纪律安排。是否更合适取决于资金实际可用时间和约束，不是“收益一定更高”的数学结论。

**Q：2. 定投指数与定投个股如何区分？**

**A：** 单一个股有集中风险，宽基相关基金能分散部分风险，但仍需核对可交易工具、费用与跟踪情况。指数点位不是证券价格，不能拿指数K线的小数份额模型直接当ETF实盘。

**Q：3. 这个函数可以直接用于实盘吗？**

**A：** 不可以把教学模型直接等同实盘。它按观察间隔、收盘价、小数份额和简化成本运行，未处理停牌、非交易日、整数手与真实公司行动；还需按账户现金流和执行规则重建。

**Q：4. 查询500根日线需要付费吗？**

**A：** 历史长度、标的和批量权限以当前QuantDash账号及官方说明为准。500是请求参数，不代表固定免费额度或保证返回的观察数。

##### 7. 小结

定投对照最重要的是把钱何时可用、何时投入和期末怎样计价说清楚。用同额预算、保留现金、报告真实次数与日期，并区分简单盈亏比与年化资金收益，才能让“分批还是一次”成为有条件的模型比较，而不是收益口号。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-11_1500_D_csdn -->
#### CSDN

来源：Sheet2 第96行｜如何用 Python 把多只股票对齐成一张宽表？

标题：Python把多只股票对齐成宽表：日期并集、严格pivot与缺失收益处理

摘要：完整展示五股250根的逐列合并与严格pivot、日期并集、缺失审计、可选有掩码估值沿用及无隐式填充收益/协方差输入。

正文：

**一句话回答：**将每只股票的唯一交易日期设为索引，再按列合并，或把长表按`trade_date×symbol`严格pivot，可得到价格宽表。原始缺失应保留；收益计算明确使用`pct_change(fill_method=None)`，不把缺价默认变成零收益。日期并集也不等于权威市场交易日历。

##### 1. 行数相同也可能日期错位

多只股票各取250根，可能由于停牌、上市日、缺数据或不同末日，对应不同日期。直接按第1行、第2行拼在一起，会把不同交易日错误地比较，污染相关性、组合风险和轮动输入。

正确的键是日期与标的，不是位置。先确保每个键唯一，再讨论共同日期或缺失填充。已有长表里如果同一日期、同一股票出现两条不同价格，自动求平均并不能证明得到了一条真实行情。

##### 2. 批量读取与逐股检查

```bash
python -m pip install quantdash pandas numpy
# 运行环境安全提供 QUANTDASH_API_KEY，不显示真实凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
data = qd.klines.batch(codes, period="1d", count=250,
                       adjust="forward", to_dataframe=True)


def valid_close_series(frame):
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("缺少该标的日线")
    d = frame[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise").dt.normalize()
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期空缺或同日多条，先确定冲突规则")
    d["close"] = pd.to_numeric(d["close"], errors="raise").astype(float)
    observed = d["close"].dropna()
    if not np.isfinite(observed).all() or observed.le(0).any():
        raise ValueError("有非正或无穷价格")
    return d.sort_values("trade_date").set_index("trade_date")["close"]

series, audit = {}, []
for symbol in codes:
    try:
        series[symbol] = valid_close_series(data.get(symbol))
        audit.append({"symbol": symbol, "status": "returned",
                      "observed_prices": int(series[symbol].notna().sum())})
    except (ValueError, TypeError, KeyError) as error:
        series[symbol] = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
        audit.append({"symbol": symbol, "status": "unavailable", "error": str(error)})
```

失败标的保留空列与审计，而不是从结果里悄悄消失。已有记录中的真实空值也保留为NaN；价格0或无穷不能伪装成一个正常收盘。前复权要求各股票各自口径一致，不代表不同股票的绝对价格可以直接比较估值。

##### 3. 两种建表方式在唯一键条件下等价

```python
closes = pd.DataFrame(series).reindex(columns=codes).sort_index()
print(closes.tail(3))
print("宽表形状:", closes.shape, "缺失单元:", int(closes.isna().sum().sum()))

parts = [s.rename("close").rename_axis("trade_date").reset_index().assign(symbol=symbol)
         for symbol, s in series.items() if len(s)]
if parts:
    long = pd.concat(parts, ignore_index=True)
    if long.duplicated(["trade_date", "symbol"]).any():
        raise ValueError("长表键重复，不能静默聚合价格")
    pivoted = long.pivot(index="trade_date", columns="symbol", values="close")
    pivoted = pivoted.reindex(index=closes.index, columns=codes).sort_index()
else:
    pivoted = pd.DataFrame(index=closes.index, columns=codes, dtype=float)
print("两种路径数值一致:", closes.equals(pivoted))
print(pd.DataFrame(audit).to_string(index=False))
```

`pivot_table`默认可以对重复键聚合，例如均值；这里改用严格pivot并主动拒绝重复，避免把不一致行情平均掉。若业务确实需要聚合，应先定义它为什么合理，比如分钟合成日线的OHLC规则，而不是让默认参数替你做决定。

逐列合并形成的是“这些标的出现过的日期并集”。所有标的在某个真实交易日都缺行情时，那天不会出现在并集里，所以不能称它已经是完整市场日历。若有经过核验的交易日索引，可显式reindex，并把新出现的NaN作为待核对缺口。

```python
union_days = closes.index
closes = closes.reindex(union_days).sort_index()
print("各标的缺失观察数:")
print(closes.isna().sum().to_string())
# 若已从可信来源准备verified_sessions，可显式closes.reindex(verified_sessions)。
# 不使用自然日date_range来假装交易日历。
```

##### 4. 先分类缺失，再决定能不能沿用旧价

| 缺失背景 | 价格表默认处理 | 若用于账户估值 |
| --- | --- | --- |
| 上市前 | 保留NaN，不填0或未来价 | 没有可持有标的，不伪造估值 |
| 已核验停牌 | 保留原始NaN | 可另定旧价估值规则，但不代表能交易 |
| 退市后 | 保留NaN | 需按真实退出、清算等规则处理，不无限沿用 |
| 数据源漏数 | 保留并报告 | 应回补和核验，不把漏数当停牌 |

bfill用更晚观察回填早期空值，会把未来信息搬到过去，不适合作为历史回测价格输入。ffill只用旧观察，虽然不直接引用未来，但也不是任何场景都安全：它会把停牌或漏数段变成零收益，可能压低波动和扭曲相关性，甚至在退市后创造长期静止的虚拟资产。

如确需旧价估值，可在独立副本中使用经过核验的逐格允许矩阵与最大长度；原始表保留不动。下面函数假定allow_carry来自真实状态资料，而不是仅从“这里缺价”猜停牌。

```python
def carry_for_valuation(prices, allow_carry, max_gap=1):
    if not allow_carry.index.equals(prices.index) or not allow_carry.columns.equals(prices.columns):
        raise ValueError("允许矩阵必须与宽表完全对齐")
    if allow_carry.isna().any().any() or not isinstance(max_gap, int) or max_gap < 1:
        raise ValueError("允许矩阵不能缺值，最大沿用长度需为正整数")
    candidate = prices.ffill(limit=max_gap)
    permitted = allow_carry.eq(True)
    return candidate.where(prices.notna() | permitted)
```

首次有效价格之前即使允许矩阵错误设True，ffill也没有历史值可用，不会向前凭空制造上市前价格；但这不能替代正确上市、退市与停牌状态。估值沿用与交易可执行性仍要分开，不能因为估值表有数字就允许订单成交。

##### 5. 收益和共同样本不做隐式填充

```python
rets = closes.pct_change(fill_method=None)
common_prices = closes.dropna(how="any")
common_returns = rets.dropna(how="any")
print("完整共同价格日期数:", len(common_prices))
print("完整共同收益日期数:", len(common_returns))
valid = rets.notna().astype(int)
pair_counts = valid.T.dot(valid)
print("逐对收益共同观察数:")
print(pair_counts.to_string())
if len(common_returns) >= 2:
    common_cov = common_returns.cov()
    print(common_cov)
else:
    print("共同收益不足，不能输出有意义的共同样本协方差")
```

缺失当天与紧接其后的收益可能都是NaN，因为相邻两次价格缺一个就不能算单期收益。不要先把价格dropna压缩日期再pct_change，否则可能把跨多天的变化当成单日。pandas不同版本的默认填充行为曾有差异，显式fill_method=None更易复核。

按所有标的完整的共同收益样本计算协方差，能统一日期，但也会丢弃大量观察，并可能因新股加入或缺数模式产生选择偏差，不是普遍“更稳”的保证。逐对删除会保留更多数据，却让不同相关系数来自不同区间，矩阵还可能不适合直接用于某些组合运算；应同时报告逐对样本数和矩阵性质。

本文没有执行批量取数、对齐或协方差计算，没有展示新的宽表和相关性结果。对于真实研究，还要保存价格调整快照、可投资股票池与时点可知的上市/退市信息，避免用今天的存续股票推断整个历史市场。

##### 6. 常见问题（FAQ）

**Q：1. 为什么不应使用bfill？**

**A：** 它用后面的有效价格填前面的空值，历史模型会提前知道后来才出现的信息。即使不保证每次都抬高回测收益，它也会破坏时间可知性。

**Q：2. dict逐列合并和pivot哪个好？**

**A：** 日期和标的键唯一、字段口径一致时，两条路径都能形成同一宽表。已有长表用严格pivot方便；重复键必须先解释，不让pivot_table默认平均掩盖冲突。

**Q：3. 不同上市日期怎样对齐？**

**A：** 上市前保留NaN，不补0或未来值。共同样本分析要报告实际起止与样本损失，必要时事先固定研究股票池与区间，不能把dropna当成无偏处理保证。

**Q：4. 批量读取需要哪些权限？**

**A：** 以当前QuantDash账号的标的、历史长度和批量范围为准。本文不承诺固定免费数量或套餐门槛，先核对实际返回与覆盖再扩大范围。

##### 7. 小结

价格宽表的可靠性来自唯一日期键、可解释的缺失和明确的收益间隔。保留原始NaN、区分日期并集与权威日历、拒绝未来填充，再报告共同样本的损失，才适合成为组合与相关性研究的输入。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-11_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第73行｜如何用 Python 回测唐奇安通道突破策略？（海龟交易思路与真实表现）

标题：Python回测唐奇安20/10突破：排除当日通道、下一开盘与历史对照

摘要：完整实现唐奇安20/10排除当日通道、下一开盘执行、万13费用与同区间基准，保留三股历史表并区分完整海龟系统。

正文：

**一句话回答：**以前N日最高价形成入场上轨、前M日最低价形成退出下轨，收盘高于上轨时观察买入、低于下轨时观察卖出。用`rolling(...).max/min().shift(1)`明确通道不含信号当日，再在下一条日线开盘执行；它只是通道规则的教学模型，不是完整海龟组合系统。

##### 1. 为什么“前N日”不能含糊

默认入场20日、退出10日，阈值在当天之前已经由过去高低价确定。如果把当日最高价也放进上轨，合法OHLC下当天收盘不可能严格大于包含自己当日最高的滚动最大值，规则会变成几乎无法触发的另一个定义。

在收盘后知道当日最高本身并不一定是未来信息；问题取决于你声称何时知道阈值、怎样执行。若在盘中下单却先使用全日最高，则存在时间泄露。这里通过排除当日和推迟到下一开盘，把两种时间关系都写清楚，不把所有错误都笼统叫未来函数。

##### 2. 价格、参数与历史窗口

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境提供，不打印密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()


def checked_ohlc(raw):
    cols = ["trade_date", "open", "high", "low", "close"]
    if raw is None or raw.empty or not set(cols).issubset(raw.columns):
        raise ValueError("无完整OHLC")
    d = raw[cols].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    d = d.sort_values("trade_date").reset_index(drop=True)
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for col in cols[1:]:
        d[col] = pd.to_numeric(d[col], errors="coerce")
        if not np.isfinite(d[col]).all() or d[col].le(0).any():
            raise ValueError("无效OHLC价格")
    if ((d["high"] < d["low"]).any()
            or (d[["open", "close"]].min(axis=1) < d["low"]).any()
            or (d[["open", "close"]].max(axis=1) > d["high"]).any()):
        raise ValueError("OHLC不满足高低范围")
    return d
```

| 参数或约定 | 示例值 | 含义 |
| --- | --- | --- |
| count | 500根日线 | 实际可用长度需检查 |
| entry_n | 20 | 信号日之前20个最高价的最大值 |
| exit_n | 10 | 信号日之前10个最低价的最小值 |
| shift(1) | 通道后移1条 | 排除信号当日高低价 |
| fee | 0.0013单边 | 约万13简化成本，非真实账户费率 |
| 入场/退出 | close>upper、close<lower | 等于阈值不触发 |
| 执行 | 下一条日线open | 非当日收盘成交 |

前复权减少公司行动机械跳价，但这里仍是调整价格、小数份额和现金的教学模型，不是原始报价下的真实股份、分红和税费记账。停牌或缺行也会让前20条观察不同于完整20个市场交易日。

##### 3. 完整回测与共同基准

```python
def donchian_backtest(symbol, count=500, entry_n=20, exit_n=10,
                      fee=0.0013, closed_date=None):
    if (not isinstance(entry_n, int) or not isinstance(exit_n, int)
            or min(entry_n, exit_n) < 1 or not np.isfinite(fee) or not (0 <= fee < 1)):
        raise ValueError("通道窗口或费用不合法")
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    df = checked_ohlc(raw)
    if closed_date is not None:
        last = pd.Timestamp(closed_date)
        df = df.loc[df["trade_date"] <= last].reset_index(drop=True)
        if df.empty or df["trade_date"].iloc[-1].normalize() != last.normalize():
            raise ValueError("指定已收盘日没有记录")
    upper = df["high"].rolling(entry_n, min_periods=entry_n).max().shift(1)
    lower = df["low"].rolling(exit_n, min_periods=exit_n).min().shift(1)
    start = max(entry_n, exit_n) + 1
    if len(df) <= start:
        raise ValueError("预热后无评价区间")
    cash, shares = 1.0, 0.0
    orders, path = [], []
    for i in range(start, len(df)):
        signal_pos = i - 1
        px = float(df["open"].iloc[i])
        buy = df["close"].iloc[signal_pos] > upper.iloc[signal_pos]
        sell = df["close"].iloc[signal_pos] < lower.iloc[signal_pos]
        if shares == 0 and buy:
            shares = cash / (px * (1 + fee))
            cash = 0.0
            orders.append({"side": "buy", "signal_date": df["trade_date"].iloc[signal_pos],
                           "fill_date": df["trade_date"].iloc[i], "price": px})
        elif shares > 0 and sell:
            cash = shares * px * (1 - fee)
            shares = 0.0
            orders.append({"side": "sell", "signal_date": df["trade_date"].iloc[signal_pos],
                           "fill_date": df["trade_date"].iloc[i], "price": px})
        path.append({"date": df["trade_date"].iloc[i],
                     "equity": cash + shares * df["close"].iloc[i]})
    curve = pd.DataFrame(path).set_index("date")["equity"]
    marked = pd.Series([1.0] + curve.tolist())
    benchmark = float(df["close"].iloc[-1]) / (float(df["open"].iloc[start]) * (1 + fee))
    return {"symbol": symbol, "start_date": str(df["trade_date"].iloc[start].date()),
            "end_date": str(df["trade_date"].iloc[-1].date()),
            "strategy_ret_pct": (float(curve.iloc[-1]) - 1) * 100,
            "buyhold_net_marked_ret_pct": (benchmark - 1) * 100,
            "max_drawdown_pct": float((marked / marked.cummax() - 1).min()) * 100,
            "orders": len(orders), "completed_round_trips": sum(x["side"] == "sell" for x in orders),
            "holding_at_end": bool(shares > 0), "equity_curve": curve,
            "order_log": pd.DataFrame(orders)}

for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    report = donchian_backtest(symbol, closed_date="2026-12-10")
    print({k: v for k, v in report.items() if k not in {"equity_curve", "order_log"}})
```

这里的突破是当前收盘超过前期阈值，空仓时满足即可，不另加“昨天尚未超过上轨”的严格交叉条件。通道在信号日排除当天，执行时又只读取上一日信号，不能把这两次时间安排误看成重复shift同一个收益。

基准从相同评价起点开盘买入，扣相同买入成本，期末按相同收盘估值；策略和基准都不强制末日卖出。订单数是买与卖的单边动作数，完整交易以实际卖出计数，末尾仓位单列。最后收盘的新信号没有下一条开盘，所以不会执行。

##### 4. 历史表格与修正后的结果不能混用

以下保留约500条观察、含简化费用的历史演示，采用信号当日收盘的旧教学假设，缺少完整起止日期与订单清单。本次没有复算，不能作为上面下一开盘模型的输出。

| 历史标的 | 历史策略收益 | 历史买入持有 | 单边动作数 |
| --- | --- | --- | --- |
| 贵州茅台600519.SH | -2.5% | -1.9% | 7 |
| 平安银行000001.SZ | +1.9% | +25.1% | 9 |
| 招商银行600036.SH | +2.0% | +32.3% | 10 |

这组历史记录中策略落后，可能需要检查趋势暴露、退出时点、交易费用与区间选择，但不能从表格独立证明每次退出都是假突破止损。跌破10日下轨也可能是在已有盈利之后退出，不是所有卖出都等于亏损。

价量样本、执行时点、费率计提和基准起点改变后，应重新生成对照。本文没有执行取数、回测或输出新的收益，不把旧数字包装成当前真实表现。

##### 5. 它与完整海龟系统还差什么

完整的相关系统还涉及多品种、波动调整仓位、风险上限、分批加仓及不同市场执行规则。本例只是单标的全仓/空仓的通道条件，不因为用了20/10就拥有那些风险管理特征。分散和仓位管理也不能保证策略稳定盈利。

参数55/20可以作为另一个事先定义的系统研究，不应在一个样本里反复挑到最优后宣称可推广。换窗口时预热与评价起点会改变，跨参数比较应统一实际评价区间并留出样本外数据，否则结果可能混入不同的市场阶段。

震荡区间可能反复触发条件，持续趋势也可能给持仓带来收益，但具体策略表现取决于路径、成本和规则。当前股票池遗漏退市标的会带来幸存者偏差；停牌、涨跌停、开盘无成交、整数手和价格冲击也未在此模拟，不能直接转成实盘指令。

##### 6. 常见问题（FAQ）

**Q：1. 为什么某段通道回测会落后买入持有？**

**A：** 错过上涨、反复进出、退出时点与费用都可能影响结果，需要从订单和价格路径检验。某几只股票的历史表不能证明所有区间都会落后，也不能把每次卖出都叫止损。

**Q：2. 改成55日入场、20日退出会更好吗？**

**A：** 可能不同，但没有先验保证。应事先定义参数、统一预热后的评价日期，跨样本检查，而不是只挑某个标的过去最好看的组合。

**Q：3. 这段模型能直接实盘吗？**

**A：** 不能。虽然明确了下一开盘时序，仍是复权价格、小数份额和简化费用模型，没有完整交易制度、仓位控制、公司行动或真实撮合，需另建执行和风险系统。

**Q：4. 500根日线与批量历史有什么权限要求？**

**A：** 以当前QuantDash账号的标的、历史深度和调用范围为准。本文不承诺免费条数、套餐门槛或任意股票都返回相同历史长度。

##### 7. 小结

唐奇安回测先要明确阈值来自哪几天、信号何时知道、何时成交。把20/10、成本、共同基准、未平仓与旧历史表的限制写清楚，才适合进一步讨论策略表现；“海龟”名称本身不是收益验证。

##### 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
