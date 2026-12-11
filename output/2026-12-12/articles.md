# QuantDash 2026-12-12 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-12_1300_A_csdn -->
#### CSDN

来源：Sheet2 第101行｜如何用 Python 筛选连续上涨（N 连阳）的股票？

标题：Python筛选N连阳：连续阳线、连涨与有限窗口审计

摘要：先用close>open定义阳线，再从末根往回统计连续True；close>昨收属于另一个“连涨”口径。批量筛选必须核对共同末日、缺数、零成交和窗口截断，连阳本身不保证后续收益。

正文：

**一句话回答：**先用close>open定义阳线，再从末根往回统计连续True；close>昨收属于另一个“连涨”口径。批量筛选必须核对共同末日、缺数、零成交和窗口截断，连阳本身不保证后续收益。

##### 1. 先把两种连续走势分开

一根低开高走的K线可能收阳，却仍低于昨收；反过来，高开低走也可能高于昨收。若研究目标是实体颜色，用开收比较；若关心每日价格变化，比较相邻收盘。不要把两种名单混作同一个信号。

| 名称 | 严格条件 | 平盘处理 |
| --- | --- | --- |
| 连阳 | close > open | 十字线中断 |
| 连涨 | close > previous close | 相等中断，首行未知 |
| 连阴/连跌 | 对应条件改为< | 相等同样中断 |

连续只描述这段价格形态，不能直接推断资金流入或“强势必涨”。小实体、低流动性和涨跌停约束必须另外观察。

##### 2. 先取60根日线，再计算末端连续长度

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境提供，不打印凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def checked_prices(raw):
    if raw is None or raw.empty:
        raise ValueError("没有日线")
    k = raw.copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    k = k.sort_values("trade_date").reset_index(drop=True)
    for col in ["open", "close", "volume"]:
        k[col] = pd.to_numeric(k[col], errors="raise")
        if not np.isfinite(k[col]).all() or (k[col] < 0).any():
            raise ValueError("价格或成交量异常")
    if (k[["open", "close"]] <= 0).any().any():
        raise ValueError("价格必须为正")
    return k

k = checked_prices(qd.klines.get("600519.SH", period="1d", count=60,
                      adjust="forward", to_dataframe=True))
k["is_yang"] = k["close"] > k["open"]
k["is_up"] = (k["close"] > k["close"].shift()).astype("boolean")
k.loc[0, "is_up"] = pd.NA

def current_streak(flags):
    total = 0
    for flag in reversed(list(flags)):
        if pd.isna(flag) or not bool(flag):
            break
        total += 1
    return total

print("末根日期", k["trade_date"].iloc[-1])
print("连阳", current_streak(k["is_yang"]))
print("连涨", current_streak(k["is_up"]))
```

current_streak只从最后一个观察向前走，遇到False或缺失即停止。它不会跳过中间的失败日。连涨的第一个价格没有昨收，因此保留未知；将NaN比较结果直接当False虽然常见，也应明确其语义。

##### 3. 全市场按300只分批，保留未检查原因

```python
def scan_yang(target_day, n=3, count=10, chunk=300):
    if not 1 <= n <= count:
        raise ValueError("n必须在已请求根数之内")
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = snapshot["symbol"].dropna().drop_duplicates().tolist()
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for start in range(0, len(symbols), chunk):
        part = symbols[start:start+chunk]
        try:
            data = qd.klines.batch(part, period="1d", count=count,
                                  adjust="forward", to_dataframe=True)
        except Exception as error:
            audit.extend({"symbol":s, "status":type(error).__name__} for s in part)
            continue
        for symbol in part:
            try:
                frame = checked_prices(data.get(symbol))
                frame = frame.loc[frame["trade_date"] <= target]
                if len(frame) < n or frame["trade_date"].iloc[-1] != target:
                    raise ValueError("样本不足或末日未对齐")
                if (frame["volume"].tail(n) <= 0).any():
                    raise ValueError("窗口内有零成交量，需核对交易状态")
                streak = current_streak(frame["close"] > frame["open"])
                if streak >= n:
                    mean_volume = frame["volume"].tail(n).mean()
                    hits.append({"symbol":symbol, "streak":streak,
                        "left_censored":streak == len(frame),
                        "last_volume_above_n_mean":bool(frame["volume"].iloc[-1] > mean_volume)})
                audit.append({"symbol":symbol, "status":"checked"})
            except Exception as error:
                audit.append({"symbol":symbol, "status":str(error)})
    columns = ["symbol", "streak", "left_censored", "last_volume_above_n_mean"]
    result = pd.DataFrame(hits, columns=columns)
    if not result.empty:
        result = result.sort_values(["streak", "symbol"], ascending=[False, True])
    return result, pd.DataFrame(audit)

# target_day应是已经完成且已核实的共同交易日。
# result, audit = scan_yang("2026-12-11", n=3)
# print(result.head(10)); print(audit["status"].value_counts())
```

这里示范N=3、count=10，仅请求近期窗口以控制数据量。若窗口10根全为阳，实际连阳可能超过10根，left_censored为真，此时长度是下界而非精确总长。需要精确长度时扩大窗口，不能凭10根数据宣称历史连续长度。

当前标的池不等于历史时点标的池，以上扫描用于指定末日的观察，不可直接用于历史策略评估。批量接口的权限、容量和限频以实际账号为准，300只不是无条件安全的请求上限。

##### 4. 量能过滤的真实含义和边界

last_volume_above_n_mean比较末日成交量与包含末日在内的近n根均量，不是“每天都比前一天放量”。若要求逐日递增，可单独检查volume.tail(n).diff().iloc[1:] > 0，但这是新的、更严格条件。均量过滤只补充形态描述，不证明更高收益。

日线应在收盘且数据更新后使用，盘中未完成K线的阴阳会变化。停牌导致缺观察或平价零量，需要真实交易状态与日历核验；跳过零量并不能证明其余日期完全连续。新股不足N根要报告不足，不能填价凑样本。

前复权主要缓和跨日公司行动的机械断点。同一天开收通常受同一正因子调整，阴阳关系并不会因此翻转；不能声称不复权就必然出现伪阴阳。一字涨停若open=close，严格close>open为假。是否另加涨幅、换手、实体长度或排除一字板，要作为独立规则公布。

##### 5. 常见问题（FAQ）

**Q：1. 连阳和连涨为何不是同一回事？**

**A：** 前者以当天开盘为基准，后者以昨天收盘为基准。低开后收涨但仍未回到昨收时，会出现阳线与负日收益并存；必须先选定要研究的口径。

**Q：2. 怎样统计连阴或连跌？**

**A：** 分别使用close<open和close<close.shift(1)，再交给同一个末端计数函数。昨收缺失、价格相等和无有效交易数据的情况仍需显式处理中断。

**Q：3. 这里为什么采用前复权？**

**A：** 是为了跨日价格研究时减少公司行动断点的影响，并保持样本口径一致。它不是改变单日阳线判定的魔法，也不自动等于含现金分红的完整组合收益。

**Q：4. 全市场扫描需要什么权限？**

**A：** 需要账号能读取CN_Stock标的池与所需日线，并满足batch容量和调用额度。具体范围以当前官方说明和账号授权为准，不沿用固定免费数量或套餐结论。

##### 6. 小结

N连阳筛选的顺序应是定义、日线校验、末端计数和覆盖审计。保留有限窗口下界与未对齐标的，才能解释名单为什么产生；量能或实体过滤只能作为附加条件，不能替代交易成本与可成交性研究。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第74行｜如何用 Python 画 K 线图（蜡烛图）？（mplfinance + 均线 + 成交量）

标题：Python画蜡烛图：mplfinance的时间索引、均线与成交量

摘要：把日线整理成按时间递增的DatetimeIndex和标准Open/High/Low/Close/Volume列，再交给mplfinance.plot，就能输出带均线、成交量的蜡烛图。绘图前应先检查重复时间、空表、价格关系及复权口径。

正文：

**一句话回答：**把日线整理成按时间递增的DatetimeIndex和标准Open/High/Low/Close/Volume列，再交给mplfinance.plot，就能输出带均线、成交量的蜡烛图。绘图前应先检查重复时间、空表、价格关系及复权口径。

##### 1. 为什么图画不出来，或画出来却有误导

手写矩形和影线并不是必需工作，mplfinance已经提供蜡烛图渲染。常见问题发生在输入：日期仍是普通列、数字读成字符串、时间乱序，或拼入重复日线。另一个问题是把公司行动引起的报价断点当成普通跳空。绘图库不会替你验证这些业务含义。

日线示例使用前复权来观察较连贯的历史价格，但不是所有研究都应“一律前复权”。若要看真实历史报价，应使用适合目标的口径，并解释公司行动。成交量字段保持其数据定义，不能因为价格做了复权就自行缩放成交量。

##### 2. 安装依赖，读取60根并建立规范表

```bash
python -m pip install quantdash pandas numpy mplfinance matplotlib
# QUANTDASH_API_KEY通过安全环境配置。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()
raw = qd.klines.get("600519.SH", period="1d", count=60,
                    adjust="forward", to_dataframe=True)

def prepare_ohlc(frame, time_column="trade_date"):
    columns = [time_column, "open", "high", "low", "close", "volume"]
    if frame is None or frame.empty:
        raise ValueError("没有可绘制的K线")
    data = frame[columns].copy()
    data[time_column] = pd.to_datetime(data[time_column], errors="raise")
    if data[time_column].isna().any() or data[time_column].duplicated().any():
        raise ValueError("时间缺失或重复，先核对周期和时区")
    data = data.sort_values(time_column).set_index(time_column)
    data.columns = ["Open", "High", "Low", "Close", "Volume"]
    for name in data.columns:
        data[name] = pd.to_numeric(data[name], errors="raise")
    if not np.isfinite(data.to_numpy()).all():
        raise ValueError("存在非有限值")
    if (data[["Open", "High", "Low", "Close"]] <= 0).any().any():
        raise ValueError("价格必须为正")
    if (data["Volume"] < 0).any():
        raise ValueError("成交量不能为负")
    if ((data["High"] < data[["Open", "Close"]].max(axis=1)) |
        (data["Low"] > data[["Open", "Close"]].min(axis=1))).any():
        raise ValueError("OHLC高低关系异常")
    return data

data = prepare_ohlc(raw)
print(data.tail(3))
```

日期转换失败应先修数据，不要忽略错误继续画。这里拒绝相同时间键，而不是取平均生成一根并不存在的K线。OHLC检查也不能证明来源完全准确，只能筛出一部分结构异常。

| 输入要求 | 本例做法 |
| --- | --- |
| DatetimeIndex | trade_date转时间后set_index |
| Open/High/Low/Close | 使用默认识别的首字母大写列 |
| Volume | volume=True时提供数值列 |
| 时间顺序 | 升序且唯一 |
| 价格口径 | 同一标的、周期、复权和截止日 |

这些是本文默认参数约定；mplfinance也有列映射等配置，不必把默认名称误说成任何情况下都不能自定义。

##### 3. 先输出基础图，再加附加面板

```python
import matplotlib
matplotlib.use("Agg")  # 无显示服务器；桌面交互时可不指定该后端。
import mplfinance as mpf

# 仅在系统已经安装相应字体时使用；也可保留英文标题。
# matplotlib.rcParams["font.sans-serif"] = ["SimHei"]
# matplotlib.rcParams["axes.unicode_minus"] = False
mpf.plot(data, type="candle", volume=True, mav=(5, 20),
         style="charles", title="600519.SH daily",
         savefig="kline.png")
```

type="candle"画蜡烛，另有ohlc、line等形式；volume=True使用成交量面板；mav=(5,20)按输入观察根数计算均线，日线对应5日和20日，分钟线则不是5天和20天。savefig指定输出路径，本例只展示写图代码，没有实际生成图片。

一组历史示例曾以60根茅台日线生成约50KB的PNG；文件大小受分辨率、字体、样式、软件版本和压缩影响，不作为本次产物或大小承诺。把60根日线换成其他样本，也不能沿用该大小当实测结果。

MACD或RSI副图需要先自行算出与价格索引对齐的序列，然后make_addplot，不是绘图库自动完成指标研究。下面仅示范12/26/9的EMA线绘制，首价种子与有限样本预热会影响数值，60根数据不是精确收敛保证。
```python
close = data["Close"]
dif = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
dea = dif.ewm(span=9, adjust=False).mean()
extra = [mpf.make_addplot(dif, panel=2, color="blue", ylabel="MACD"),
         mpf.make_addplot(dea, panel=2, color="orange")]
mpf.plot(data, type="candle", volume=True, mav=(5, 20),
         addplot=extra, panel_ratios=(3, 1, 1), style="charles",
         savefig="kline_macd.png")
```

##### 4. 服务器、字体、分钟线与密度选择

无显示环境通常选非交互后端并保存文件；本地桌面可使用交互后端，去掉savefig后显示窗口。后端应在导入绘图模块前确定，不能先导入再期望所有环境都可靠切换。中文字体必须真实安装，配置一个不存在的字体名称不会解决方块字。

60至250根日线一般便于查看，几百上千根同挤一图可能难以分辨实体；可调整图宽或采用明确聚合后的周/月周期。周线、月线的最后一根也可能未完成，不应和完整周期混用。分钟K线需使用真实日期时间字段和正确时区，只有日期会让同一天的所有分钟成为重复键。

##### 5. 常见问题（FAQ）

**Q：1. Expect data.index as DatetimeIndex如何处理？**

**A：** 检查传给plot的最终对象是否真的以时间索引组织。对时间列用pd.to_datetime并set_index，同时排序、核对缺失和重复，而不是只把列名改成date。

**Q：2. 能用同样方法画分钟蜡烛吗？**

**A：** 可以将SDK实际返回的分钟OHLCV转换为相同结构。intraday等入口的参数按当前SDK说明核对；分钟时间列必须含时分和明确时区，不能照搬日线trade_date当唯一键。

**Q：3. 如何叠加MACD或RSI？**

**A：** 先计算指标并使索引与价格一致，再通过make_addplot及panel选择位置，传入plot的addplot。本例给出MACD线，RSI也用已计算的序列接入；绘制线条并不能验证交易效果。

**Q：4. 数据读取是否有固定的免费额度？**

**A：** 这里不假定套餐或数量。单股历史、批量范围和分钟深度都以当前账号权限及官方说明为准，绘图依赖本身与数据权限是两件事。

##### 6. 小结

画图流程应当从可验证的数据表开始：唯一时间键、统一价格口径和数值检查，比样式更先决定图是否可信。基础蜡烛、均线、成交量和附图都可由同一索引驱动；输出文件和视觉效果仍须在实际运行环境另行验证。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1300_A_zhihu -->
#### 知乎

来源：Sheet2 第101行｜如何用 Python 筛选连续上涨（N 连阳）的股票？

标题：连阳等于连续上涨吗？用Python区分K线实体与昨收收益

摘要：不一定。连续收阳比较每天的收盘和开盘，连续上涨则比较本日收盘和昨收；相同的一组日线可能得到不同长度。用批量日线筛选时，还必须把观察不足和停牌缺日与真正的条件中断区分开。

正文：

**一句话回答：**不一定。连续收阳比较每天的收盘和开盘，连续上涨则比较本日收盘和昨收；相同的一组日线可能得到不同长度。用批量日线筛选时，还必须把观察不足和停牌缺日与真正的条件中断区分开。

##### 1. 先问你要统计的到底是哪种“涨”

“低开后收回来一些”可以是一根阳线，却不代表相对昨日盈利。单凭颜色数天数，回答不了连续持有收益的问题。因此本文把阳线形态和跨日收益分开，并保留一套可以分别替换条件的Python流程。

阳线是close>open，阴线是close<open；连涨使用close>前一收盘，连跌反向。等号不属于任何严格上涨条件。第一行没有昨收，不能凭空补一个价格。所有这些比较都是历史价格观察，不是对明日走势的概率保证。

##### 2. 从一只股票理解“当前”长度

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY由安全环境提供，不打印凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def checked_prices(raw):
    if raw is None or raw.empty:
        raise ValueError("没有日线")
    k = raw.copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    k = k.sort_values("trade_date").reset_index(drop=True)
    for col in ["open", "close", "volume"]:
        k[col] = pd.to_numeric(k[col], errors="raise")
        if not np.isfinite(k[col]).all() or (k[col] < 0).any():
            raise ValueError("价格或成交量异常")
    if (k[["open", "close"]] <= 0).any().any():
        raise ValueError("价格必须为正")
    return k

k = checked_prices(qd.klines.get("600519.SH", period="1d", count=60,
                      adjust="forward", to_dataframe=True))
k["is_yang"] = k["close"] > k["open"]
k["is_up"] = (k["close"] > k["close"].shift()).astype("boolean")
k.loc[0, "is_up"] = pd.NA

def current_streak(flags):
    total = 0
    for flag in reversed(list(flags)):
        if pd.isna(flag) or not bool(flag):
            break
        total += 1
    return total

print("末根日期", k["trade_date"].iloc[-1])
print("连阳", current_streak(k["is_yang"]))
print("连涨", current_streak(k["is_up"]))
```

算法倒序读取标志，第一处不成立就停；它计算的是紧贴末端的连续段，而不是整个窗口里阳线总数。一段先跌后涨的60根日线，即使总共有40根阳线，也可能只有末尾2连阳。若全部请求数据都成立，计数被窗口截住，只能解释为至少这么长。

##### 3. 把定义带到市场名单时，先统一截止日

```python
def scan_yang(target_day, n=3, count=10, chunk=300):
    if not 1 <= n <= count:
        raise ValueError("n必须在已请求根数之内")
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = snapshot["symbol"].dropna().drop_duplicates().tolist()
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for start in range(0, len(symbols), chunk):
        part = symbols[start:start+chunk]
        try:
            data = qd.klines.batch(part, period="1d", count=count,
                                  adjust="forward", to_dataframe=True)
        except Exception as error:
            audit.extend({"symbol":s, "status":type(error).__name__} for s in part)
            continue
        for symbol in part:
            try:
                frame = checked_prices(data.get(symbol))
                frame = frame.loc[frame["trade_date"] <= target]
                if len(frame) < n or frame["trade_date"].iloc[-1] != target:
                    raise ValueError("样本不足或末日未对齐")
                if (frame["volume"].tail(n) <= 0).any():
                    raise ValueError("窗口内有零成交量，需核对交易状态")
                streak = current_streak(frame["close"] > frame["open"])
                if streak >= n:
                    mean_volume = frame["volume"].tail(n).mean()
                    hits.append({"symbol":symbol, "streak":streak,
                        "left_censored":streak == len(frame),
                        "last_volume_above_n_mean":bool(frame["volume"].iloc[-1] > mean_volume)})
                audit.append({"symbol":symbol, "status":"checked"})
            except Exception as error:
                audit.append({"symbol":symbol, "status":str(error)})
    columns = ["symbol", "streak", "left_censored", "last_volume_above_n_mean"]
    result = pd.DataFrame(hits, columns=columns)
    if not result.empty:
        result = result.sort_values(["streak", "symbol"], ascending=[False, True])
    return result, pd.DataFrame(audit)

# target_day应是已经完成且已核实的共同交易日。
# result, audit = scan_yang("2026-12-11", n=3)
# print(result.head(10)); print(audit["status"].value_counts())
```

扫描使用CN_Stock当前名单、每块300只、默认10根日线及至少3连阳。遇到失败不是默默消失，而是放进audit；缺数据不等于未入选。代码只要求返回末日一致，尚不能证明中间没有漏交易日，严谨的连续交易日判定还需外部日历和停牌状态。

如果要比较“连涨”，需要先取得至少N+1个有效价格，且核对公司行动与复权。不要只把列名换掉却仍仅拿N根价格。当前截面的名单也不应伪装为历史当日可见的完整投资范围。

##### 4. 名单可以描述什么，不能说明什么

末日成交量高于近n日均量，和逐日放量是两个测试。前者允许中间某天缩量；后者要求相邻成交量持续递增。无论用哪种，筛出的都只是满足规则的样本，不能直接下“更强、更值得买”的结论。

| 现象 | 应怎样解释 |
| --- | --- |
| 十字星 | 开收相等，严格连阳中断 |
| 一字涨停 | 可能开收相等，并非必然阳线，且成交受限 |
| 缺少交易日 | 先核对停牌或漏数，不直接拼接为连续交易日 |
| 10根全阳 | 已知至少10根，真实起点可能更早 |
| 日内尚未收盘 | 当前颜色未定，不能当完成日线 |

复权要服务于比较目标：同日开收通常共同缩放，不会因此改变阳线符号；跨日昨收比较才更容易受除权断点影响。复权价也不是对所有策略都适用的真实成交价。

##### 5. 常见问题（FAQ）

**Q：1. 为什么看着收阳，账户当天仍可能亏损？**

**A：** 因为阳线只意味着收盘高于当天开盘；若股票大幅低开，收盘即使回升仍可能低于上一收盘。颜色与隔夜持有的价格变化基准不同。

**Q：2. 把上涨条件反过来就能看连续下跌吗？**

**A：** 可以复用计数器，但要分别定义阴线与跨日下跌，并保持相等中断、首个昨收未知的约定。样本缺口不能简单当作另一个有效价格。

**Q：3. 前复权会把阴线变阳线吗？**

**A：** 在同日开收采用同一正调整因子的常见情况下不会。使用前复权是为了统一价格序列并减少跨日机械跳变，不是为了修改蜡烛实体的方向。

**Q：4. 扫描所有股票是否有固定免费范围？**

**A：** 本文不假定固定额度。标的池、批量根数、历史深度和请求频率都受当前账号权限约束，先确认可读范围，再观察覆盖审计。

##### 6. 小结

先说清“涨”以谁为基准，再让程序按同一规则处理所有样本。连续形态、量能条件、可交易性和历史收益属于不同层次；能保留未知与截断信息的名单，比一个看似完整却混淆口径的排名更便于复核。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-12_1500_A_csdn -->
#### CSDN

来源：Sheet2 第138行｜如何用 Python 计算 CCI 顺势指标？（超买超卖与背离，不用 TA-Lib）

标题：Python计算CCI：同窗口平均绝对偏差、0.015与阈值穿越

摘要：CCI用典型价相对其窗口均值的偏离，除以0.015倍平均绝对偏差。MD要在同一个窗口内计算，不能用标准差替代；±100是参考线，零分母和预热不足应保留为不可判定。

正文：

**一句话回答：**CCI用典型价相对其窗口均值的偏离，除以0.015倍平均绝对偏差。MD要在同一个窗口内计算，不能用标准差替代；±100是参考线，零分母和预热不足应保留为不可判定。

##### 1. 逐项核对公式，比寻找现成指标名更重要

典型价TP=(H+L+C)/3，MA(TP)是n根典型价均值，MD是窗口里每个TP到该窗口均值的绝对距离再取平均。然后CCI=(TP-MA)/(0.015×MD)。这里是平均绝对偏差，不是平方偏差、标准差或中位绝对偏差。

| 字段 | 计算约定 |
| --- | --- |
| TP | 当根最高、最低、收盘的算术平均 |
| MA | 同一个n根窗口的TP均值 |
| MD | mean(abs(TP_window-mean(TP_window))) |
| 常数 | 0.015，经验缩放 |
| n | 默认14，也可用20并明确记录 |
| 参考区间 | ±100，非硬上限/下限 |

先计算每根相对各自滚动均线的偏差，再把这些偏差滚动平均，会混入不同基准，不等价于同窗口MD。代码中rolling.apply把当前窗口整体送入函数，正是为了避免这个错误。

##### 2. 日线取数与完整CCI函数

```bash
python -m pip install quantdash pandas numpy
# 请从安全环境读取QUANTDASH_API_KEY。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def hlc(raw):
    if raw is None or raw.empty:
        raise ValueError("无日线")
    d = raw[["trade_date", "high", "low", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期异常")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for field in ["high", "low", "close"]:
        d[field] = pd.to_numeric(d[field], errors="raise")
    x = d[["high", "low", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("价格不合法")
    if ((d["high"] < d["close"]) | (d["low"] > d["close"])).any():
        raise ValueError("高低收关系错误")
    return d

def cci(d, n=14):
    if n < 2:
        raise ValueError("n至少为2")
    tp = (d["high"] + d["low"] + d["close"])/3
    mean = tp.rolling(n, min_periods=n).mean()
    md = tp.rolling(n, min_periods=n).apply(
        lambda x: np.mean(np.abs(x-x.mean())), raw=True)
    return (tp-mean)/(0.015*md.where(md > 0))

d = hlc(qd.klines.get("600519.SH", period="1d", count=120,
                     adjust="forward", to_dataframe=True))
d["CCI"] = cci(d, 14)
print(d[["trade_date", "close", "CCI"]].tail(3))
```

使用forward作为连续价格示例，并保持H/L/C处于同一口径；不能只复权收盘而保留未复权高低价。日期排序、唯一键和价格关系检查先于公式，结构合法也不保证完整无漏数，仍需按研究目标核对交易日历与可读范围。

当窗口TP全部相同，MD=0，公式不能定义。前n-1根也没有完整窗口，这两种NaN均不能偷偷填成0再称中性。样本应从足够长的、已完成的同周期K线中选择，不把盘中变化的末根当最终值。

##### 3. 状态与穿越是两类输出

```python
def cci_state(symbol, count=120, n=14):
    d = hlc(qd.klines.get(symbol, period="1d", count=count,
                         adjust="forward", to_dataframe=True))
    values = cci(d, n)
    current = values.iloc[-1]
    if not np.isfinite(current):
        zone = "不可判定"
    elif current > 100:
        zone = "高位(>100)"
    elif current < -100:
        zone = "低位(<-100)"
    else:
        zone = "中间区"
    cross = "不可判定"
    if len(values) >= 2 and np.isfinite(values.iloc[-2:]).all():
        before = values.iloc[-2]
        cross = "上穿+100" if before <= 100 < current else "下穿-100" if before >= -100 > current else "未发生所列穿越"
    return {"symbol":symbol, "last_date":str(d["trade_date"].iloc[-1]),
        "CCI":float(current) if np.isfinite(current) else None,
        "zone":zone, "threshold_cross":cross}

for symbol in ["600519.SH", "000001.SZ"]:
    print(cci_state(symbol))
```

当前CCI>100是高位状态，上一根不大于100且当前大于100才是上穿事件；负向参考线同理。代码保留未发生穿越和不可判定两种结果。打印时附末根日期，并用未舍入数值判阈值，避免显示值恰好100引发混淆。

历史示例里600519约-140.6、000001约41.6，分别对应低位与中间区。本次没有取数或重算，不能把它们作为当前行情，也不意味着上面的完整校验和不同样本会给出同样值。

##### 4. 超买、顺势和均值回归不能混用

把CCI高于100解释为超买等待回归，和把上穿100解释为趋势启动，是不同的交易假设，方向甚至可能相反。必须先说明研究哪一种，再明确成交时点和风险约束；单纯穿线不证明后续收益。

CCI可超过±200、±300，没有RSI那种固定0至100的显示范围。对固定有限窗口，公式本身仍有约束，不必把“不是固定±100范围”夸大成可以任意无限。0.015有历史经验尺度意义，但不会保证任何样本恰有70%至80%的值在±100内。漏掉它会让数值缩小约66.7倍，而不是产生另一个可直接沿用阈值的同名指标。

震荡中反复穿线和趋势中长期停留在一侧都可能发生。均线、ADX或止损若加入系统，需要独立实现和验证，不能靠免责声明让未定义策略变得完整。

##### 5. 常见问题（FAQ）

**Q：1. 0.015为什么不能省略？**

**A：** 它决定CCI的尺度。省略后，结果只有完整公式的0.015倍，原来的±100参考线不能照用。这个经验缩放并不是对当前样本分布比例的数学保证。

**Q：2. CCI低于-100能说明应当买入吗？**

**A：** 不能，价格可以继续低于近期中心，且阈值只是状态描述。趋势、持有期、下单时点、费用和可成交性必须在另一个完整规则里定义。

**Q：3. CCI和RSI有什么本质差别？**

**A：** RSI使用涨跌变化的平滑并通常落在0至100，CCI用典型价到窗口均值的距离和平均绝对偏差。响应快慢与参数有关，不能无条件断言谁更早或更准。

**Q：4. 计算该指标有固定套餐要求吗？**

**A：** 公式本身不要求套餐名；数据前提是当前账号可读取对应标的与历史日线。范围和额度按官方现行说明核对，不沿用历史免费数量。

##### 6. 小结

CCI算对的关键是同一窗口的中心和平均绝对偏差。把不可定义、当前状态、穿越事件和历史示例分开记录，才能让一个指标值成为可审查的技术输入，而不是未经验证的交易建议。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第79行｜如何用 Python 筛选均线多头排列的股票？（MA5>MA10>MA20>MA60 全市场选股）

标题：Python筛选均线多头排列：MA5/10/20/60与末日覆盖检查

摘要：按MA5>MA10>MA20>MA60且收盘>MA5的明确规则筛选，可得到一组历史价格形态候选。它描述均线的相对位置，不证明各周期资金一致买入，也不保证所有均线都在上升或价格即将继续涨。

正文：

**一句话回答：**按MA5>MA10>MA20>MA60且收盘>MA5的明确规则筛选，可得到一组历史价格形态候选。它描述均线的相对位置，不证明各周期资金一致买入，也不保证所有均线都在上升或价格即将继续涨。

##### 1. 四个不等式要一起核对

只打印MA5、MA20和MA60不足以确认包含MA10的完整排列。本文把四条均线全部计算并返回，使用未舍入值进行严格比较；等号不满足条件。收盘>MA5是额外的价格条件，不能说它天然包含在“多头排列”四个字里。

| 条件 | 可描述的关系 |
| --- | --- |
| MA5>MA10 | 更短期均值在较短期均值上方 |
| MA10>MA20 | 10根均值高于20根均值 |
| MA20>MA60 | 中期均值位于更长均值之上 |
| close>MA5 | 最后收盘高于最短均值 |

这些是价格平均的位置，不是资金流向测量。四条线的当天位置有序，并不必然意味着每条线较昨日上升；若要均线斜率为正，需要单独加入并公开该条件。

##### 2. 完整市场扫描：先检查日期，再计算均线

```bash
python -m pip install quantdash pandas numpy
# 安全配置QUANTDASH_API_KEY，不将真实凭证写入脚本。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def alignment(close, windows=(5,10,20,60)):
    if len(windows) != 4 or list(windows) != sorted(set(windows)) or min(windows) < 1:
        raise ValueError("需要四个递增的正窗口")
    if len(close) < max(windows):
        return None
    ma = {w:float(close.rolling(w, min_periods=w).mean().iloc[-1]) for w in windows}
    if not np.isfinite(list(ma.values())).all():
        return None
    ordered = all(ma[a] > ma[b] for a,b in zip(windows[:-1],windows[1:]))
    return {"matched":bool(ordered and close.iloc[-1] > ma[windows[0]]),
            "close":float(close.iloc[-1]), **{f"ma{w}":v for w,v in ma.items()}}

def ma_bullish_screen(symbols, target_day, count=120, windows=(5,10,20,60)):
    if count < max(windows):
        raise ValueError("count小于最长均线窗口")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            raw = data.get(symbol)
            if raw is None or raw.empty:
                raise ValueError("空日线")
            d = raw[["trade_date", "close"]].copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("日期异常")
            d = d.sort_values("trade_date")
            d = d.loc[d["trade_date"] <= target]
            c = pd.to_numeric(d["close"], errors="raise")
            if d.empty or d["trade_date"].iloc[-1] != target:
                raise ValueError("末日未对齐")
            if not np.isfinite(c).all() or (c <= 0).any():
                raise ValueError("价格异常")
            result = alignment(c, windows)
            if result is None:
                raise ValueError("不足完整窗口")
            audit.append({"symbol":symbol, "status":"checked"})
            if result["matched"]:
                hits.append({"symbol":symbol, **result})
        except Exception as error:
            audit.append({"symbol":symbol, "status":str(error)})
    return pd.DataFrame(hits, columns=["symbol","matched","close"]+[f"ma{w}" for w in windows]), pd.DataFrame(audit)

def run_full_market(target_day, windows=(5,10,20,60)):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    output, audits = [], []
    for i in range(0,len(symbols),150):
        part = symbols[i:i+150]
        try:
            hit,audit = ma_bullish_screen(part,target_day,count=max(120,max(windows)),windows=windows)
            output.append(hit);audits.append(audit)
        except Exception as error:
            audits.append(pd.DataFrame({"symbol":part,"status":type(error).__name__}))
    hits = pd.concat(output,ignore_index=True) if output else pd.DataFrame(columns=["symbol"])
    if not hits.empty:
        hits = hits.sort_values("symbol")
    return hits, pd.concat(audits,ignore_index=True) if audits else pd.DataFrame()

# hits, audit = run_full_market("2026-12-11")
# print(hits.head(20).round(2)); print(audit["status"].value_counts())
```

计算MA60最低需要60个有效价格，不是数学上必须65根；示例count120提供更多观察，但仍不证明没有缺交易日。切换为10/20/60/120时，最长窗口、请求根数和有效样本检查都会同步变化。

代码按150只分块，批次和单股失败都进入audit，未命中与未成功检查分别记录。没有候选时返回空表，不因空concat报错。150不是平台限频保证，具体请求容量和权限仍须核对。

##### 3. 历史例子、滞后与联合规则

一组10只股票的历史演示曾报告招商银行出现MA5>MA20>MA60且收盘在MA5上方，但没有完整列出MA10，不能据此独立验证本文四条完整规则。本次没有重新取数，也不将该旧例声称为今天仍成立。

排列状态往往在价格已经变化后出现，不是起涨点证明。“刚成立”还需要前一日完整状态作比较，而不能只看当前一行。均线高度发散可用乖离率另行描述，但加过滤并不保证风险下降或收益改善；需预先定义阈值与样本外检验。

##### 4. 复权、流动性和可交易性仍要单独处理

本例以forward保持历史价格调整一致，不宜在公司行动前后混用报价口径；这也不意味着复权价格就是实盘可成交价格。最后日线必须完整，陈旧行情、停牌和缺日可能让均线看似平稳却不具可交易性。

成交额、买卖价差、涨跌停和止损执行都不在排列本身之内。若增加流动性条件，需要真实字段、单位与截止时点，不凭空假定“所有命中股都流动性好”。当前标的池不应直接用于历史点时回测，参数也不应在单段行情反复调到最好。

##### 5. 常见问题（FAQ）

**Q：1. 为什么还加收盘>MA5？**

**A：** 这是本文额外要求，排除均线仍有序但当前收盘已低于短均线的情况。它只能收窄形态集合，不能保证减少错误信号或提高收益。

**Q：2. 排列与均线金叉有什么区别？**

**A：** 排列是同一时点多条均线的顺序状态，金叉是两个时点间的穿越事件。谁更早取决于所比较周期和历史路径，不能无条件认定金叉必然先于完整排列。

**Q：3. 空头排列怎么写？**

**A：** 反向要求MA5<MA10<MA20<MA60且close<MA5即可得到对称的形态条件，但它本身不是可执行做空权限或建议，A股标的的卖空约束须独立核对。

**Q：4. 全市场取数是否有固定免费范围？**

**A：** 没有在这里作承诺。标的池、历史长度和批量调用范围需符合当前账号权限与官方说明，不保留历史套餐或升级建议。

##### 6. 小结

让规则中的每一条均线都可见，比把形态叫作“强势”更有用。固定窗口、截止日与异常处理后，再单独讨论斜率、流动性和执行，才能清楚知道名单筛掉了什么，又仍然遗漏哪些风险。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1500_A_zhihu -->
#### 知乎

来源：Sheet2 第138行｜如何用 Python 计算 CCI 顺势指标？（超买超卖与背离，不用 TA-Lib）

标题：CCI到了-100就算便宜吗？从Python公式看位置、尺度与策略差别

摘要：CCI低于-100只说明典型价相对近期中心的负向偏离较大，不证明估值便宜或即将反弹。理解它需要同时核对平均绝对偏差、缩放常数、窗口和状态/穿越的区别。

正文：

**一句话回答：**CCI低于-100只说明典型价相对近期中心的负向偏离较大，不证明估值便宜或即将反弹。理解它需要同时核对平均绝对偏差、缩放常数、窗口和状态/穿越的区别。

##### 1. 先回答“偏离谁”，再解释超买超卖

CCI的中心不是公司价值，而是最近n根典型价的均值。典型价由最高、最低、收盘取平均，所以高低波动也会进入计算。它描述短期统计位置，不直接回答股票是否低估，更不能据此承诺反弹。

同样低于-100，有人用来研究均值回归，有人将继续下穿视为弱势确认。若不先选择假设，同一个数字会被拿来支持相反操作。本文只给出完整计算与状态，不把经验标签转换成确定买卖动作。

##### 2. 用同一窗口算中心与绝对偏差

```bash
python -m pip install quantdash pandas numpy
# 请从安全环境读取QUANTDASH_API_KEY。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def hlc(raw):
    if raw is None or raw.empty:
        raise ValueError("无日线")
    d = raw[["trade_date", "high", "low", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期异常")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for field in ["high", "low", "close"]:
        d[field] = pd.to_numeric(d[field], errors="raise")
    x = d[["high", "low", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("价格不合法")
    if ((d["high"] < d["close"]) | (d["low"] > d["close"])).any():
        raise ValueError("高低收关系错误")
    return d

def cci(d, n=14):
    if n < 2:
        raise ValueError("n至少为2")
    tp = (d["high"] + d["low"] + d["close"])/3
    mean = tp.rolling(n, min_periods=n).mean()
    md = tp.rolling(n, min_periods=n).apply(
        lambda x: np.mean(np.abs(x-x.mean())), raw=True)
    return (tp-mean)/(0.015*md.where(md > 0))

d = hlc(qd.klines.get("600519.SH", period="1d", count=120,
                     adjust="forward", to_dataframe=True))
d["CCI"] = cci(d, 14)
print(d[["trade_date", "close", "CCI"]].tail(3))
```

MD不是标准差，也不是相对每根自己的滚动均值偏差后再滚动。当前窗口中的每一个TP，都要减去当前这个窗口的同一个均值，再求绝对值平均。否则程序看似输出CCI，实际分母已经换了定义。

14和20只是常见窗口，必须和比较软件的参数一致。价格调整方式、日期范围、最后一根是否完成和异常数据都会影响数值；前复权只是本例的输入选择，并不保证自动对齐所有终端。

##### 3. 两只股票的观察方式，以及历史数值的限制

```python
def cci_state(symbol, count=120, n=14):
    d = hlc(qd.klines.get(symbol, period="1d", count=count,
                         adjust="forward", to_dataframe=True))
    values = cci(d, n)
    current = values.iloc[-1]
    if not np.isfinite(current):
        zone = "不可判定"
    elif current > 100:
        zone = "高位(>100)"
    elif current < -100:
        zone = "低位(<-100)"
    else:
        zone = "中间区"
    cross = "不可判定"
    if len(values) >= 2 and np.isfinite(values.iloc[-2:]).all():
        before = values.iloc[-2]
        cross = "上穿+100" if before <= 100 < current else "下穿-100" if before >= -100 > current else "未发生所列穿越"
    return {"symbol":symbol, "last_date":str(d["trade_date"].iloc[-1]),
        "CCI":float(current) if np.isfinite(current) else None,
        "zone":zone, "threshold_cross":cross}

for symbol in ["600519.SH", "000001.SZ"]:
    print(cci_state(symbol))
```

上面的结果同时报告zone、threshold_cross和last_date。只看当前值无法知道何时发生穿线，缺失的前一个观察也不能补成有效事件。等于100或-100归中间区域是本文明确约定，改为含边界需要同步文案与代码。

一组历史数据曾显示600519约-140.6、000001约41.6；在本文约定下前者低位、后者中间。这里没有重新查询这些数，更没有把它们当作当前可用信号。保留日期和口径比重复历史数值更重要。

##### 4. 尺度、范围与平滑印象要分开

0.015是经验缩放常数，不能保证每个市场和窗口都有70%至80%落在±100。省略后绝对数值约缩小66.7倍，继续使用原阈值会改变名单。

| 常见混淆 | 更准确的理解 |
| --- | --- |
| ±100是边界 | 它们只是参考线，CCI可能超过±200或±300 |
| MD等于波动率 | MD是绝对距离平均，不是收益标准差 |
| 低位等于便宜 | 只是相对局部典型价中心的位置 |
| 上穿等于盈利 | 只是两个时点的相对阈值改变 |
| NaN等于中性 | 可能是样本不足或分母0，应单列未知 |

RSI通常有0至100范围，CCI没有这类固定显示界；KDJ也不能笼统说三条线都在0至100，因为J可能越界。比较指标前应先说清公式，谁更敏感取决于参数与样本。

持续趋势中CCI可能长期停留在某一侧；横盘时来回穿线也可能增加。策略若额外使用趋势过滤、风险预算或止损，要把新规则作为整体重新检验，不能认定多个相关指标一致就获得独立确认。

##### 5. 常见问题（FAQ）

**Q：1. 为什么偏偏用0.015？**

**A：** 这是CCI的传统经验尺度，用于让数字便于围绕±100讨论；不是对任意当前数据的覆盖比例承诺。对照实现时应保留它，否则必须另行定义阈值。

**Q：2. 出现超卖状态可以直接下单吗？**

**A：** 状态只能描述输入，无法证明后续走势。还需公开信号何时可知、何时可成交、成本与仓位规则，并验证是否适用于不同阶段。

**Q：3. CCI比RSI更适合突破吗？**

**A：** 两者的输入与标准化方式不同，不能从公式直接保证哪个策略更有效。应按具体窗口、参数、执行方式及样本外结果来判断，不能只凭指标名字。

**Q：4. 取数是否默认不受额度限制？**

**A：** 不默认。具体历史深度、标的和请求额度以当前账号和官方说明为准；本文不使用旧套餐或免费数量作为复现保证。

##### 6. 小结

把CCI拆成中心、偏差和尺度后，超买超卖就不再是含糊口号。先保留未知、清楚说明参考线，再区分逆势与顺势假设，才有可能围绕同一份数据讨论策略是否成立。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-12_1300_B_csdn -->
#### CSDN

来源：Sheet2 第102行｜如何用 Python 计算索提诺比率和卡玛比率？

标题：Python计算Sortino与Calmar：下行偏差口径、年化和零分母

摘要：Sortino用相对目标的下行偏差衡量风险，Calmar用年化收益除以最大回撤绝对值。计算前先统一收益频率、样本区间及分母定义；只在负收益子样本取均方根，与在全部日期上计算下行偏差不是同一种口径。

正文：

**一句话回答：**Sortino用相对目标的下行偏差衡量风险，Calmar用年化收益除以最大回撤绝对值。计算前先统一收益频率、样本区间及分母定义；只在负收益子样本取均方根，与在全部日期上计算下行偏差不是同一种口径。

##### 1. 三个比率分别惩罚什么

Sharpe把相对无风险基准的总体收益波动放入分母；Sortino关注低于目标收益的偏差；Calmar直接使用观察区间内的最深净值回撤。它们回答的是不同问题，不能因为某个数更大就说某只股票更值得持有。

| 指标 | 分子 | 分母 | 需要公布的选择 |
| --- | --- | --- | --- |
| Sharpe | 平均超额收益并年化 | 全部超额收益样本标准差 | rf与ddof |
| Sortino | 相对目标的平均收益并年化 | 低于目标偏差的均方根 | 目标和平均时的样本集合 |
| Calmar | 区间CAGR | 最大回撤绝对值 | 区间起止和净值口径 |

下行偏差不是把负收益取出来再计算普通标准差。本文默认目标与日无风险收益都为0，以便单独观察定义；实际应用若使用不同目标和无风险利率，需要分别命名，不应默认它们总相同。

##### 2. 读取500根日线，实现完整计算

```bash
python -m pip install quantdash pandas numpy
# 密钥使用QUANTDASH_API_KEY安全提供。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()
TRADING_DAYS = 252

def clean_close(frame):
    if frame is None or frame.empty:
        raise ValueError("空行情")
    k = frame[["trade_date", "close"]].copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    k = k.sort_values("trade_date").set_index("trade_date")
    c = pd.to_numeric(k["close"], errors="raise").astype(float)
    if len(c) < 3 or not np.isfinite(c).all() or (c <= 0).any():
        raise ValueError("需要至少三个有效正价格")
    return c

def ratios(close, rf_daily=0.0, annual_days=252):
    ret = close.pct_change(fill_method=None).dropna()
    if len(ret) < 2 or annual_days <= 0:
        raise ValueError("收益样本不足或年化因子错误")
    excess = ret - rf_daily
    sigma = excess.std(ddof=1)
    # 低于目标的平方偏差在全样本上平均，其余日期贡献0。
    downside = np.minimum(excess, 0.0)
    dd = np.sqrt(np.mean(downside ** 2))
    # 另一种口径：仅负偏差子样本上的均方根，数值通常不同。
    negative = excess[excess < 0]
    conditional_dd = np.sqrt(np.mean(negative ** 2)) if len(negative) else np.nan
    years = (len(close) - 1) / annual_days
    annual_return = (close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1
    equity = close / close.iloc[0]
    mdd = (equity / equity.cummax() - 1).min()
    return {"Sharpe":np.sqrt(annual_days)*excess.mean()/sigma if sigma > 0 else np.nan,
            "Sortino":np.sqrt(annual_days)*excess.mean()/dd if dd > 0 else np.nan,
            "conditional_downside_rms":conditional_dd,
            "CAGR":annual_return, "MDD":mdd,
            "Calmar":annual_return/abs(mdd) if mdd < 0 else np.nan,
            "observations":len(ret)}

close = clean_close(qd.klines.get("600519.SH", period="1d", count=500,
                               adjust="forward", to_dataframe=True))
print(close.index.min(), close.index.max(), ratios(close))
```

代码默认采用全样本下行偏差：每个日期保留一项min(超额收益,0)的平方，非下行日为0，最后对所有收益日取平均。conditional_downside_rms则只对低于目标的日期求均方根，便于核对另一类实现。两者会因下行日期占比不同而变化，不可混用数值排名。

##### 3. 年化、最大回撤和不可定义的情形

CAGR依据末价/初价和有效价格间隔数n-1计算，252是日频常用年化约定，实际交易日数随年份变化。若要按真实日历年计算，可另用起止日期差，并对所有样本统一，不能一部分按日历、一部分按交易观察数。

MDD来自价格归一化后的累计峰值跌幅，是负数。Calmar分母取绝对值；没有任何回撤时，代码返回NaN，不将0分母称为“无限优秀”。波动为0或没有下行观察时，Sharpe/Sortino也没有有限可比较值。负CAGR得到负Calmar是正常结果，不能只删负数留下好看的排名。

历史前复权价格有助于处理公司行动断点，却不自动代表现金分红再投资的总收益；真实策略应基于包含费用和现金流的净值，而不是单股收盘价直接替代组合表现。

##### 4. 四只股票比较时先严格对齐日期

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ"]
data = qd.klines.batch(codes, period="1d", count=500,
                       adjust="forward", to_dataframe=True)
valid, audit = {}, []
for symbol in codes:
    try:
        valid[symbol] = clean_close(data.get(symbol))
    except Exception as error:
        audit.append({"symbol":symbol, "status":str(error)})
rows = []
reference = valid.get("600519.SH")
if reference is not None:
    for symbol, close in valid.items():
        if not close.index.equals(reference.index):
            audit.append({"symbol":symbol, "status":"日期不完全一致，未比较"})
            continue
        rows.append({"symbol":symbol, **ratios(close)})
else:
    audit.append({"symbol":"600519.SH", "status":"共同日期基准不可用"})
result = pd.DataFrame(rows)
print(result.round(4).to_string(index=False))
print(pd.DataFrame(audit).to_string(index=False))
```

仅设置count=500不能保证四只股票有同样起止日期，停牌、新上市或缺数会使窗口不同。这里选择一只样本作为共同日期基准，日期不一致就报告并排除，没有向前填价或删掉个别日期来制造可比性。该严格策略可能减少可比标的，但原因透明。

500个价格约有499个日收益，远少于常见的三年Calmar观察长度。三年只是常见报告习惯，非公式硬性要求；任何区间都必须标注起止、样本数和是否覆盖完整交易日。所谓大于1较好只是经验参考，不是跨品种、跨区间的保证。

##### 5. 常见问题（FAQ）

**Q：1. Sortino一定比Sharpe大吗？**

**A：** 不能保证。它们使用的分母不同，Sortino还受目标收益和下行偏差口径影响；超额收益均值为负时，缩小正分母反而会让负比率更低。应比较定义而不是预设大小顺序。

**Q：2. Calmar超过1就合格吗？**

**A：** 只能作为特定研究中的参考线。回撤是路径与样本区间的结果，短样本可能没有经历主要风险；需要同时列出CAGR、MDD、时间范围、费用和样本外表现。

**Q：3. 252为何出现在这些公式中？**

**A：** 本文按日收益用252作交易日年化因子：波动或平均收益比率常见平方根缩放，CAGR按相同约定换算年数。月频常用12，但换频时不能直接搬用日频因子。

**Q：4. 批量比较是否需要某种付费套餐？**

**A：** 所需日线深度、标的和批量调用权限以当前账号与官方说明为准。计算公式本身不依赖套餐名，不在文章中沿用历史免费额度或升级建议。

##### 6. 小结

先让每个分母的含义可复核，再讨论比率高低。统一日期、收益口径和年化，并保留0分母、负收益及缺数状态，三个比率才有可能共同解释历史风险，而不是给单一排名提供虚假的确定性。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第75行｜如何用 Python 计算威廉指标 WR（%R）？（超买超卖判断，不用 TA-Lib）

标题：Python计算Williams %R：负值方向、区间位置与零分母

摘要：Williams %R等于-100×(近N根最高价-收盘价)/(近N根最高价-最低价)。有效高低区间内结果在-100到0之间，接近0表示靠近顶部，接近-100表示靠近底部；它描述位置，不直接给出反转时点。

正文：

**一句话回答：**Williams %R等于-100×(近N根最高价-收盘价)/(近N根最高价-最低价)。有效高低区间内结果在-100到0之间，接近0表示靠近顶部，接近-100表示靠近底部；它描述位置，不直接给出反转时点。

##### 1. 先确定负值口径，避免把方向看反

常见摆动指标有正数和负数两种画法，直接照搬阈值会把高低区颠倒。本文使用经典负值口径：-10比-90更靠近窗口高点，严格大于-20标记高位，严格小于-80标记低位；等于边界归中间区。名称上的“超买超卖”不表示买卖动作已经合理。

WR用high、low确定历史范围，用close定位，而不是计算近N天的涨跌幅。两个标的即使WR一样，区间宽度、波动幅度和趋势持续性也可能完全不同。

##### 2. 读取120根日线，计算14根窗口

```bash
python -m pip install quantdash pandas numpy
# 使用QUANTDASH_API_KEY环境配置，代码不显示凭证。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()

def clean_hlc(raw):
    if raw is None or raw.empty:
        raise ValueError("没有日线")
    d = raw[["trade_date", "high", "low", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for name in ["high", "low", "close"]:
        d[name] = pd.to_numeric(d[name], errors="raise")
    x = d[["high", "low", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("价格不合法")
    if ((d["high"] < d["close"]) | (d["low"] > d["close"])).any():
        raise ValueError("高低收关系异常")
    return d

def williams_r(d, n=14):
    if n < 1:
        raise ValueError("n必须为正整数")
    high_n = d["high"].rolling(n, min_periods=n).max()
    low_n = d["low"].rolling(n, min_periods=n).min()
    width = high_n - low_n
    return -100 * (high_n - d["close"]) / width.where(width > 0)

d = clean_hlc(qd.klines.get("600519.SH", period="1d", count=120,
                          adjust="forward", to_dataframe=True))
d["wr"] = williams_r(d)
print(d[["trade_date", "close", "wr"]].tail(3))
```

示例采用forward使窗口内价格调整口径一致，不是对所有用途都强制前复权。若价格在公司行动前后不可比，滚动高低点会被断点影响；但复权数据也不能代替真实成交价或现金分红记账。

| 项目 | 本文定义 |
| --- | --- |
| n | 默认14，也可研究6或10 |
| Hn/Ln | 包含当前已完成K线的近n根最高/最低 |
| 结果 | 经典负值区间[-100,0] |
| 高位 | WR>-20 |
| 低位 | WR<-80 |
| 无有效范围 | 预热不足或Hn=Ln，返回NaN |

不能把零区间强制填成-50当中性，也不要把非法价格产生的越界值直接裁剪到边界来隐藏问题。

##### 3. 输出状态时同时带上最后一根日期

```python
def wr_state(symbol, count=120, n=14):
    d = clean_hlc(qd.klines.get(symbol, period="1d", count=count,
                              adjust="forward", to_dataframe=True))
    value = williams_r(d, n).iloc[-1]
    if not np.isfinite(value):
        zone = "不可判定：预热不足或区间宽度为零"
    elif value > -20:
        zone = "高位区(>-20)"
    elif value < -80:
        zone = "低位区(<-80)"
    else:
        zone = "中间区"
    return {"symbol":symbol, "last_date":str(d["trade_date"].iloc[-1]),
            "wr":float(value) if np.isfinite(value) else None, "zone":zone}

for symbol in ["600519.SH", "000001.SZ"]:
    print(wr_state(symbol))
```

代码先检查可定义性，缺少14根或整个范围恒定时明确报不可判定，避免NaN在条件判断中落入“中性”。打印原始数值后再展示舍入，阈值用未舍入值，免得-20.04被显示为-20后改变归类。

一组历史演示给出600519约-87.2、000001约-43.3，分别对应低位和中间区。这些是历史示例值，本次没有请求或复算，不能当成今天的状态；使用函数时需要同时核对last_date，盘中未完成日线也可能继续变化。

##### 4. 与RSV的关系及平滑的代价

同一窗口和相同高低收口径下，RSV=100×(C-Ln)/(Hn-Ln)，所以经典WR=RSV-100。二者是平移关系，方向一致，不是一个增大另一个减小的“符号相反”。若软件用正值的(100-RSV)，它才与经典负值WR互为相反数，比较时必须说明画法。

KDJ通常再对RSV作递归平滑。平滑可能减少短期波动，也会引入滞后，但不能据此保证WR每次都更早、或KDJ一定更准。相同信息派生出的两条线也不是独立证据。

若希望平滑WR，可用wr.rolling(3).mean()这类明确的新增序列；需要区分原始WR和WR均线。强趋势中指标可能长期停留在高位或低位，不能把阈值当反转保证。均线、ADX或风险约束若加入策略，都需要另行定义和回测，本文不调用未经说明的指标接口。

##### 5. 常见问题（FAQ）

**Q：1. 为什么我的WR显示0到100？**

**A：** 可能使用了经典WR的相反数，也可能画的是RSV。先对比公式、窗口和阈值方向，再判断差异，不应仅因为正值就认定软件算错。

**Q：2. WR与KDJ应该选哪个？**

**A：** 两者共享区间位置这一信息，KDJ另有平滑与初值。应根据研究问题检查噪声、滞后和参数稳定性，而不是预设某个指标必然更早或更可靠。

**Q：3. 低于-80可以直接买入吗？**

**A：** 不可以。它仅意味着当前收盘更靠近这段高低范围底部，弱趋势可能持续；交易还涉及下一可成交时点、涨跌停、费用与风险预算。

**Q：4. 取日线有没有固定费用前提？**

**A：** 所用标的、历史深度及批量接口以当前账号权限和官方说明为准。这里没有继承历史套餐名称、升级建议或固定免费数量。

##### 6. 小结

WR最重要的是把范围、符号和不可定义状态说清楚。完整日线输入、有效区间检查和带日期的状态输出，比单看“超卖”两个字更便于复核；任何买卖解释都需要独立的策略和执行证据。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1300_B_zhihu -->
#### 知乎

来源：Sheet2 第102行｜如何用 Python 计算索提诺比率和卡玛比率？

标题：只怕下跌时该看什么？用Python核对Sortino、Calmar和夏普

摘要：可以把Sortino和Calmar与Sharpe一起观察，但要先问清风险如何定义。Sortino的目标下行偏差、Calmar的区间最大回撤以及总体标准差并不能互相替代，样本长度与零分母也会改变解释。

正文：

**一句话回答：**可以把Sortino和Calmar与Sharpe一起观察，但要先问清风险如何定义。Sortino的目标下行偏差、Calmar的区间最大回撤以及总体标准差并不能互相替代，样本长度与零分母也会改变解释。

##### 1. 为什么同一条收益曲线会有三种评价

价格快速上涨也会抬高总体波动，Sharpe并不会把这种变化全部当“好风险”排除。若关心低于目标的收益，用Sortino能换一个观察角度；若更在意从历史峰值跌下来的深度，则需要Calmar及其最大回撤分母。没有一个角度能单独代表持有体验。

风险偏好与统计定义要分开。下行偏差不是“所有亏损的平均亏损”，最大回撤也不是“最差一天”。把两个分母混为一谈，得到的比率即使能运行也无法与其他报告比较。本文以日目标0和日rf=0演示，不将这个简化变成当前市场利率事实。

##### 2. 先核对实现，再看打印出的数字

```bash
python -m pip install quantdash pandas numpy
# 密钥使用QUANTDASH_API_KEY安全提供。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()
TRADING_DAYS = 252

def clean_close(frame):
    if frame is None or frame.empty:
        raise ValueError("空行情")
    k = frame[["trade_date", "close"]].copy()
    k["trade_date"] = pd.to_datetime(k["trade_date"], errors="raise")
    if k["trade_date"].isna().any() or k["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    k = k.sort_values("trade_date").set_index("trade_date")
    c = pd.to_numeric(k["close"], errors="raise").astype(float)
    if len(c) < 3 or not np.isfinite(c).all() or (c <= 0).any():
        raise ValueError("需要至少三个有效正价格")
    return c

def ratios(close, rf_daily=0.0, annual_days=252):
    ret = close.pct_change(fill_method=None).dropna()
    if len(ret) < 2 or annual_days <= 0:
        raise ValueError("收益样本不足或年化因子错误")
    excess = ret - rf_daily
    sigma = excess.std(ddof=1)
    # 低于目标的平方偏差在全样本上平均，其余日期贡献0。
    downside = np.minimum(excess, 0.0)
    dd = np.sqrt(np.mean(downside ** 2))
    # 另一种口径：仅负偏差子样本上的均方根，数值通常不同。
    negative = excess[excess < 0]
    conditional_dd = np.sqrt(np.mean(negative ** 2)) if len(negative) else np.nan
    years = (len(close) - 1) / annual_days
    annual_return = (close.iloc[-1] / close.iloc[0]) ** (1 / years) - 1
    equity = close / close.iloc[0]
    mdd = (equity / equity.cummax() - 1).min()
    return {"Sharpe":np.sqrt(annual_days)*excess.mean()/sigma if sigma > 0 else np.nan,
            "Sortino":np.sqrt(annual_days)*excess.mean()/dd if dd > 0 else np.nan,
            "conditional_downside_rms":conditional_dd,
            "CAGR":annual_return, "MDD":mdd,
            "Calmar":annual_return/abs(mdd) if mdd < 0 else np.nan,
            "observations":len(ret)}

close = clean_close(qd.klines.get("600519.SH", period="1d", count=500,
                               adjust="forward", to_dataframe=True))
print(close.index.min(), close.index.max(), ratios(close))
```

关键选择藏在平均时用多少个日期：将非下行日的偏差置零并对全样本求均方根，是本文Sortino主口径；只保留负偏差后求RMS是条件下行口径。代码同时返回后者，供排查差异，但没有把两个分母都写成同一个标准答案。

零下行波动或零总体波动时返回NaN，意味着这段有限样本无法给出有限比率；不意味着资产没有风险。收益序列使用fill_method=None，不让缺价格默默变成零收益。

##### 3. Calmar为什么特别依赖你截取哪一段

一次大回撤可能在区间外，也可能恰好落在末端。换一个起点就可能改变累计峰值、CAGR和最深回撤，因此应先固定区间，再比较资产。代码把最大回撤保留为负数显示，除法时才取其绝对值。

| 容易误解的项目 | 应公布的信息 |
| --- | --- |
| 年化收益 | 交易观察数或日历时间，是否n-1个间隔 |
| 回撤为0 | 返回不可定义，不排名为无穷大 |
| 500根日线 | 并不是三年，需列真实首末日 |
| rf | 日收益单位，不能直接填年利率百分数 |
| 复权价格 | 价格研究口径，不自动等于策略净值 |

Sharpe与Sortino的平方根年化依赖常见的缩放约定，实际收益存在自相关时未必具备同样统计性质。若无风险利率不为0，年率转日率应使用统一换算，并区分目标收益与无风险基准。

##### 4. 横向比较需要相同的日期，而不是相同的行数

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ"]
data = qd.klines.batch(codes, period="1d", count=500,
                       adjust="forward", to_dataframe=True)
valid, audit = {}, []
for symbol in codes:
    try:
        valid[symbol] = clean_close(data.get(symbol))
    except Exception as error:
        audit.append({"symbol":symbol, "status":str(error)})
rows = []
reference = valid.get("600519.SH")
if reference is not None:
    for symbol, close in valid.items():
        if not close.index.equals(reference.index):
            audit.append({"symbol":symbol, "status":"日期不完全一致，未比较"})
            continue
        rows.append({"symbol":symbol, **ratios(close)})
else:
    audit.append({"symbol":"600519.SH", "status":"共同日期基准不可用"})
result = pd.DataFrame(rows)
print(result.round(4).to_string(index=False))
print(pd.DataFrame(audit).to_string(index=False))
```

这段流程只在日期索引完全一样时输出比率。审计表中的日期不一致或空行情，不会被当作没有风险的候选。要放宽对齐，须先解释缺失原因、交易状态和共同日历；删掉不利日期或跨缺口重新计算日收益会改变问题本身。

三个指标只描述同一份历史输入：Sharpe对总波动敏感，Sortino对目标与下行频次敏感，Calmar对路径和截取区间敏感。使用含费用、滑点与现金流的策略净值时，还要同步报告执行假设，不能把个股价格比率直接当组合可实现收益。

##### 5. 常见问题（FAQ）

**Q：1. 索提诺听起来更合理，是否必然比夏普高？**

**A：** 并非如此。尤其当分子为负时，相同的分母变化会产生不同的大小直觉；此外目标收益和全样本/条件下行偏差都会影响结果。先统一定义再谈排名。

**Q：2. 卡玛应达到多少才值得关注？**

**A：** 没有脱离区间的通用门槛。即使数值高于1，也可能只是样本较短或尚未经历大回撤；需要对比收益、回撤幅度、时间长度和其他市场阶段。

**Q：3. 年化因子能随便选吗？**

**A：** 必须与收益频率一致并公开。这里日频采用252这个约定，月频通常改为12；观察数年化与真实日历年化也是不同的选择，不应在同一张比较表里混合。

**Q：4. 把四只股票放在一起算有固定费用要求吗？**

**A：** 读数权限取决于当前账号能用的标的、历史长度和batch调用额度，计算不要求某个历史套餐名称。请以当前官方说明确定数据前提。

##### 6. 小结

比率是把一条路径压缩成一个数，压缩也会丢掉信息。把口径、日期和不可定义状态一并交代，Sortino和Calmar才是补充判断的工具；它们不替代净值曲线、风险约束和样本外验证。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-12_1500_B_csdn -->
#### CSDN

来源：Sheet2 第140行｜如何用 Python 计算 KDJ 随机指标？（金叉死叉与超买超卖，不用 TA-Lib）

标题：Python实现KDJ：RSV窗口、递推初值与零区间处理

摘要：先按窗口高低价计算RSV，再用K和D的递推平滑，最后令J=3K-2D。经典9/3/3参数并不能单独保证与终端相同，还要明确初值、复权、缺失和高低区间为零时的处理。

正文：

**一句话回答：**先按窗口高低价计算RSV，再用K和D的递推平滑，最后令J=3K-2D。经典9/3/3参数并不能单独保证与终端相同，还要明确初值、复权、缺失和高低区间为零时的处理。

##### 1. 公式、边界与参数先公布

RSV=100×(C-Ln)/(Hn-Ln)，近n根范围包含当前已完成观察。默认K_t=(2/3)K_(t-1)+(1/3)RSV_t，D_t=(2/3)D_(t-1)+(1/3)K_t。D使用当前K，而不是上一K；rolling(3).mean()是简单均值，不能替代这种递归。

| 项目 | 本文约定 |
| --- | --- |
| RSV窗口n | 9 |
| K/D平滑 | 各3，alpha=1/3 |
| K/D初值 | 默认首有效RSV，可选前值50模式 |
| J | 3K-2D，不截断 |
| 状态线 | 按K严格>80、<20，边界归中间区 |
| 零高低宽度 | RSV与当根K/D/J未知，后续有效段重启 |

K/D在有效0至100输入及范围内初值的递推下通常保持0至100；J是线性放大差异，可能为负或超过100，不能把它裁剪成看似正常的摆动值。

##### 2. 读取120根日线并实现两种种子

```bash
python -m pip install quantdash pandas numpy
# 密钥由QUANTDASH_API_KEY安全配置，不写真实值。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def clean_kline(raw):
    if raw is None or raw.empty:
        raise ValueError("日线为空")
    d = raw[["trade_date", "high", "low", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for name in ["high", "low", "close"]:
        d[name] = pd.to_numeric(d[name], errors="raise")
    x = d[["high", "low", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("价格异常")
    if ((d["high"] < d["close"]) | (d["low"] > d["close"])).any():
        raise ValueError("高低价关系不合法")
    return d

def kdj(d, n=9, k_smooth=3, d_smooth=3, seed="first_rsv"):
    if min(n,k_smooth,d_smooth) < 1 or seed not in ["first_rsv","50"]:
        raise ValueError("参数错误")
    lo = d["low"].rolling(n,min_periods=n).min()
    hi = d["high"].rolling(n,min_periods=n).max()
    width = hi-lo
    rsv = 100*(d["close"]-lo)/width.where(width > 0)
    k, dd = pd.Series(np.nan,index=d.index), pd.Series(np.nan,index=d.index)
    previous_k = previous_d = None
    for i,value in enumerate(rsv):
        if not np.isfinite(value):
            previous_k = previous_d = None
            continue  # 本根未知，后续有效段重新初始化，不沿用旧值。
        if previous_k is None:
            if seed == "first_rsv":
                current_k = current_d = float(value)
            else:
                current_k = (1-1/k_smooth)*50 + value/k_smooth
                current_d = (1-1/d_smooth)*50 + current_k/d_smooth
        else:
            current_k = (1-1/k_smooth)*previous_k + value/k_smooth
            current_d = (1-1/d_smooth)*previous_d + current_k/d_smooth
        k.iloc[i], dd.iloc[i] = current_k, current_d
        previous_k, previous_d = current_k, current_d
    out = d.copy()
    out["RSV"],out["K"],out["D"],out["J"] = rsv,k,dd,3*k-2*dd
    return out

d = clean_kline(qd.klines.get("600519.SH",period="1d",count=120,
                            adjust="forward",to_dataframe=True))
out = kdj(d,9,3,3)
print(out[["trade_date","K","D","J"]].tail(3))
```

first_rsv模式使首个有效K、D等于该RSV，与连续有效序列上的首值递归思路对应。50模式把上一K、D设为50后进行第一次更新，初期结果会不同。较长序列可能减弱种子影响，但不能以“count120”或“参数一样”保证可忽略；应取相同输入直接比较尾部差异。

若Hn=Ln，区间位置没有定义。此处不是用前值悄悄补掉当前未知，而是保留NaN并重启之后的有效段。部分终端采用保持前值或填50等其他约定，输出差异应解释，而非默认为某方错误。

##### 3. 金叉、死叉与区域状态各自输出

```python
def kdj_state(symbol,count=120,seed="first_rsv"):
    d = clean_kline(qd.klines.get(symbol,period="1d",count=count,
                                adjust="forward",to_dataframe=True))
    o = kdj(d,seed=seed)
    last = o.iloc[-1]
    valid_last = np.isfinite(last[["K","D","J"]].to_numpy(dtype=float)).all()
    cross = "不可判定"
    if len(o) >= 2 and np.isfinite(o[["K","D"]].iloc[-2:].to_numpy()).all():
        prev = o.iloc[-2]
        cross = "金叉" if prev["K"] <= prev["D"] and last["K"] > last["D"] else "死叉" if prev["K"] >= prev["D"] and last["K"] < last["D"] else "无交叉"
    zone = "不可判定" if not valid_last else "高位" if last["K"] > 80 else "低位" if last["K"] < 20 else "中间区"
    return {"symbol":symbol,"last_date":str(last["trade_date"]),
            **{name:float(last[name]) if valid_last else None for name in ["K","D","J"]},
            "signal":cross,"zone":zone,"seed":seed}

print(kdj_state("600519.SH"))
# 同一输入可改seed="50"比较尾部敏感性，不能只靠周期一致假定数值相同。
```

交叉需要前后两根有效K/D，上一K≤D且当前K>D才算金叉，反向为死叉。仅知道今天K高于D不代表刚发生交叉。区域状态则只看当前K，不能把低位状态和低位交叉混用。

一组历史示例曾列K约24.7、D约38.0、J约-1.8，说明J可以低于0；它们是独立舍入后的显示值，用显示K/D反算可能得到-1.9，这不等于证明底层公式错误。本次没有取数或重算，也不将该组值当作今天行情。

##### 4. 终端对齐与策略解释的限制

排查差异时依次核对同一标的、周期、日期、完成状态和HLC价格，再看复权方式、RSV窗口、K/D权重、种子、零区间与缺失政策。仅把平滑改成ewm和复权设为forward，不足以保证J完全一样。

前复权用于保持价格调整口径一致，不是任何用途的唯一正确价格；历史复权因子和数据修订也会改变结果。停牌缺日不能随意补价，当前观察必须以最后日期核验。

强趋势中K可以长期高于80或低于20，交叉也可能频繁。所谓低位金叉更可靠需要单独研究证据，不是公式结论。趋势过滤、成交量或止损作为新规则加入后，仍需考虑费用、下单时点和可成交限制。

##### 5. 常见问题（FAQ）

**Q：1. KDJ必须从50开始吗？**

**A：** 不是唯一选择。本文默认首有效RSV为种子，并提供前值50递推模式；使用哪种应公开。即使长序列差异可能衰减，也要用同一尾部输入验证，而不能默认已经一致。

**Q：2. J与软件差很多先查什么？**

**A：** 先检查相同日期与HLC、复权和窗口，再核对递推权重、初始化及零区间处理。J会放大K/D差异，不能只改成相同9/3/3就宣称问题解决。

**Q：3. 低位金叉能直接当买点吗？**

**A：** 不能。交叉只是派生序列的关系改变，可能滞后或反复；应明确信号可知时点、执行方式和风险规则，并用多阶段、样本外数据验证。

**Q：4. 日线是否有固定免费额度？**

**A：** 这里不作这类承诺。具体标的范围、历史深度和批量能力取决于当前账号与官方说明，文章不沿用历史套餐名或升级建议。

##### 6. 小结

KDJ复现最容易被忽略的是初值和缺失政策，而不是公式那一行。把零区间保留未知、将交叉与状态分开，并让J自然越界，才能对照不同实现的真实差别，不把技术指标误当确定交易结论。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第81行｜如何用 Python 获取全部 ETF 列表与行情？（按成交额筛选活跃 ETF）

标题：Python获取ETF列表与行情：CN_ETF、成交额筛选和分类边界

摘要：调用quotes.get(universes="CN_ETF")取得账号当前可读的ETF快照，再按amount门槛排序筛选。成交额能描述当时交投活跃程度，但不能单独保证价差、深度或大额交易成本，也不能把二级市场最新价当基金净值。

正文：

**一句话回答：**调用quotes.get(universes="CN_ETF")取得账号当前可读的ETF快照，再按amount门槛排序筛选。成交额能描述当时交投活跃程度，但不能单独保证价差、深度或大额交易成本，也不能把二级市场最新价当基金净值。

##### 1. 先有ETF池，再定义要研究哪类资产

股票池与ETF池不是同一个范围，不能从CN_Stock的返回中推断ETF全部覆盖。CN_ETF减少手工维护清单的工作，但当前返回也仍受账号、数据时点和服务覆盖约束，“全部”应以明确的市场范围和披露清单交叉验证。

一组历史演示曾返回约1500多只、形状示例(1577,18)，不是今天固定数量或列数。本次没有读取行情，新增、终止上市或账号范围变化都会改变结果。不要把历史条数当作完整覆盖的验收标准。

##### 2. 字段含义与单位先核对

| 字段 | 用途 | 需要留意 |
| --- | --- | --- |
| symbol | ETF代码，如510300.SH | 以代码作唯一键，不以简称去重 |
| ext.name | ETF名称 | 属ext命名空间，名称不等于权威分类 |
| last_price | 二级市场最新成交价 | 不是NAV或IOPV |
| amount | 当日累计成交额，元 | 盘中不是全天成交额 |
| ext.change_pct | 输入约定为比例，0.01表示1% | 比较实际字段契约后再做百分数展示 |
| ext.turnover_rate | 换手率比例字段 | 若可读，需核对单位及定义 |

客户端记录的收到响应时间不是交易所行情更新时间；即使请求刚返回，字段也可能陈旧。要研究盘中时点，需要使用服务实际提供且经过核对的时间信息，不自行发明时间字段名或把本机时间当行情时间。

##### 3. 一次快照复用：1亿元过滤、2亿元取前20只

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY仅由安全运行环境提供。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import datetime as dt
qd = QuantDash()

def etf_snapshot():
    raw = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
    received_at = dt.datetime.now(dt.timezone.utc).isoformat()
    if raw is None or raw.empty:
        raise ValueError("CN_ETF返回为空，需核对权限与服务状态")
    required = ["symbol", "ext.name", "last_price", "amount"]
    absent = set(required)-set(raw.columns)
    if absent:
        raise ValueError("缺列：" + str(sorted(absent)))
    q = raw.copy()
    if q["symbol"].isna().any() or q["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    for name in ["last_price", "amount"]:
        q[name] = pd.to_numeric(q[name], errors="coerce")
    if "ext.change_pct" not in q:
        q["ext.change_pct"] = np.nan
    else:
        q["ext.change_pct"] = pd.to_numeric(q["ext.change_pct"], errors="coerce")
    ok = np.isfinite(q["last_price"]) & (q["last_price"] > 0) & np.isfinite(q["amount"]) & (q["amount"] >= 0)
    audit = q.loc[~ok, ["symbol", "ext.name", "last_price", "amount"]].copy()
    return q.loc[ok].copy(), audit, received_at

def active_etfs(q, min_amount=1e8, equity_whitelist=None):
    if min_amount < 0:
        raise ValueError("成交额门槛不能为负")
    out = q.loc[q["amount"] >= min_amount].copy()
    if equity_whitelist is not None:
        out = out.loc[out["symbol"].isin(equity_whitelist)]
    return out[["symbol","ext.name","last_price","amount","ext.change_pct"]].sort_values(
        ["amount","symbol"],ascending=[False,True])

q, invalid, received_at = etf_snapshot()
top = active_etfs(q, min_amount=1e8)
print("客户端收到响应的UTC时间", received_at)
print("有效条数", len(q), "异常条数", len(invalid), "过门槛", len(top))
print(top.head(10).to_string(index=False))
# 如使用经披露资料核实的权益ETF白名单，可显式传入；不要凭名称自动保证分类。
# equity_only = active_etfs(q, 1e8, equity_whitelist={"510300.SH"})
symbols = active_etfs(q, min_amount=2e8)["symbol"].head(20).tolist()
if symbols:
    data = qd.klines.batch(symbols, period="1d", count=60,
                           adjust="forward", to_dataframe=True)
    for symbol in symbols:
        k = data.get(symbol)
        print(symbol, "无日线" if k is None or k.empty else f"返回{len(k)}根，需另核对日期和口径")
else:
    data = {}
    print("没有达到2亿元门槛的ETF，未发起空批量请求")
```

同一份快照被复用，避免先打印一批、再取另一时点列表却说两者完全相同。异常价格或成交额单独保存，不当作低流动性标的偷偷删除；没有命中就返回空名单。最新价为0或缺失可能有交易状态原因，需要进一步核对，不能断言数据源整体出错。

后续批量取60根forward日线只是分析起点。动量和相关性需另做同日期、缺数和样本长度校验；复权价也不自动等于现金分红再投资收益，不把“返回60根”说成60个共同交易日已完整。

##### 4. 活跃、分类和套利需要不同证据

历史示例曾有债券、货币类ETF成交额靠前，如短融ETF、银华日利ETF，这不代表当前榜单也如此。做权益轮动应依据官方披露或维护的代码白名单筛选；名称关键词可作初筛，却可能漏判或错判跨境、商品、债券与混合命名，不能凭关键词保证股票型。

成交额门槛1亿元或2亿元只是示例，在盘中不同时间使用会有偏差。更长期流动性研究应结合多日成交额、价差、深度、冲击和交易规模；高成交额也不保证每个价位都有足够对手盘。

last_price是场内二级市场报价。折溢价研究需要匹配净值或IOPV、时区、估值时点和币种，跨境ETF还可能涉及底层市场不同步。本文不猜测成分股、跟踪指数或IOPV的SDK字段，也没有提供套利执行保证。

##### 5. 常见问题（FAQ）

**Q：1. CN_ETF到底应该有多少只？**

**A：** 没有可在此固定的当前数字。约1500多只是历史示例，真实数量取决于覆盖范围、上市变化、账号权限和查询时点；完整性要同权威清单核对。

**Q：2. 怎样只留下股票型宽基ETF？**

**A：** 先明确研究范围，再依据官方披露维护代码白名单或可靠分类表。名称关键词适合初筛但有误判风险，示例中的510300.SH白名单也只是单个已知代码，不代表全部宽基。

**Q：3. 能从这份快照拿到成分和跟踪指数吗？**

**A：** 本篇给出的字段只支持列表和报价。成分、跟踪标的、NAV或IOPV应另用经核实的披露和接口，不自行推测未展示字段的能力。

**Q：4. 全市场ETF池有固定套餐门槛吗？**

**A：** 可用范围和额度以当前账号及官方现行说明为准。本文不继承历史套餐名称、固定免费数量或升级指引，少量调用也不自动等于无限制。

##### 6. 小结

ETF清单、当时活跃度、资产分类和净值偏离是不同层次。保留快照时点限制与异常记录，按明确单位过滤，再给后续日线研究准备同一批代码，才能避免把一个成交额排行榜误当完整的流动性或套利判断。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1500_B_zhihu -->
#### 知乎

来源：Sheet2 第140行｜如何用 Python 计算 KDJ 随机指标？（金叉死叉与超买超卖，不用 TA-Lib）

标题：KDJ为什么和软件对不上？先看初值、零区间和J的越界

摘要：周期都写9/3/3也可能算出不同KDJ，因为种子、复权、时间范围和缺失政策仍有差异。J小于0或大于100本身并非错误，真正应检查的是RSV与两次递推是否使用了明确一致的输入。

正文：

**一句话回答：**周期都写9/3/3也可能算出不同KDJ，因为种子、复权、时间范围和缺失政策仍有差异。J小于0或大于100本身并非错误，真正应检查的是RSV与两次递推是否使用了明确一致的输入。

##### 1. 先把三条线各自在做什么分开

RSV描述收盘在近9根最高最低范围中的位置。K递推平滑RSV，D继续平滑K，J则用3K-2D放大两条平滑线的差异。它们都是价格派生信息，不是三份独立证据。

平滑的“3”不是简单把最近三个RSV平均：默认前值占2/3，新值占1/3，旧观察的影响会逐步衰减。初始从哪里开始，自然会影响后面的有限序列；这正是同样参数却不完全相同的常见原因。

##### 2. 用完整代码把种子选择显式化

```bash
python -m pip install quantdash pandas numpy
# 密钥由QUANTDASH_API_KEY安全配置，不写真实值。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def clean_kline(raw):
    if raw is None or raw.empty:
        raise ValueError("日线为空")
    d = raw[["trade_date", "high", "low", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for name in ["high", "low", "close"]:
        d[name] = pd.to_numeric(d[name], errors="raise")
    x = d[["high", "low", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("价格异常")
    if ((d["high"] < d["close"]) | (d["low"] > d["close"])).any():
        raise ValueError("高低价关系不合法")
    return d

def kdj(d, n=9, k_smooth=3, d_smooth=3, seed="first_rsv"):
    if min(n,k_smooth,d_smooth) < 1 or seed not in ["first_rsv","50"]:
        raise ValueError("参数错误")
    lo = d["low"].rolling(n,min_periods=n).min()
    hi = d["high"].rolling(n,min_periods=n).max()
    width = hi-lo
    rsv = 100*(d["close"]-lo)/width.where(width > 0)
    k, dd = pd.Series(np.nan,index=d.index), pd.Series(np.nan,index=d.index)
    previous_k = previous_d = None
    for i,value in enumerate(rsv):
        if not np.isfinite(value):
            previous_k = previous_d = None
            continue  # 本根未知，后续有效段重新初始化，不沿用旧值。
        if previous_k is None:
            if seed == "first_rsv":
                current_k = current_d = float(value)
            else:
                current_k = (1-1/k_smooth)*50 + value/k_smooth
                current_d = (1-1/d_smooth)*50 + current_k/d_smooth
        else:
            current_k = (1-1/k_smooth)*previous_k + value/k_smooth
            current_d = (1-1/d_smooth)*previous_d + current_k/d_smooth
        k.iloc[i], dd.iloc[i] = current_k, current_d
        previous_k, previous_d = current_k, current_d
    out = d.copy()
    out["RSV"],out["K"],out["D"],out["J"] = rsv,k,dd,3*k-2*dd
    return out

d = clean_kline(qd.klines.get("600519.SH",period="1d",count=120,
                            adjust="forward",to_dataframe=True))
out = kdj(d,9,3,3)
print(out[["trade_date","K","D","J"]].tail(3))
```

代码保留first_rsv与50两种起点，而不是把其中一种说成所有软件的统一标准。起始数据更早，种子影响可能更小；遇到零高低范围后的重启，也会产生新的有效段，所以不能只按整张表长度判断充分预热。

| 容易忽略的选择 | 本例怎样处理 |
| --- | --- |
| 首个RSV尚未出现 | 保留NaN |
| Hn=Ln | 无区间位置，当前不输出有效指标 |
| 零区间后的新观察 | 按指定种子重新开始递推 |
| J超出0到100 | 保留原值，不裁剪 |
| K等于20或80 | 归中间区 |

这不是对某个终端零区间政策的推测，而是可以复核的独立约定。对齐软件时要先确定双方规则，而不是让缺失默默沿用上一根，误以为今天仍有可用信号。

##### 3. 如何判断交叉，为什么单看一行不够

```python
def kdj_state(symbol,count=120,seed="first_rsv"):
    d = clean_kline(qd.klines.get(symbol,period="1d",count=count,
                                adjust="forward",to_dataframe=True))
    o = kdj(d,seed=seed)
    last = o.iloc[-1]
    valid_last = np.isfinite(last[["K","D","J"]].to_numpy(dtype=float)).all()
    cross = "不可判定"
    if len(o) >= 2 and np.isfinite(o[["K","D"]].iloc[-2:].to_numpy()).all():
        prev = o.iloc[-2]
        cross = "金叉" if prev["K"] <= prev["D"] and last["K"] > last["D"] else "死叉" if prev["K"] >= prev["D"] and last["K"] < last["D"] else "无交叉"
    zone = "不可判定" if not valid_last else "高位" if last["K"] > 80 else "低位" if last["K"] < 20 else "中间区"
    return {"symbol":symbol,"last_date":str(last["trade_date"]),
            **{name:float(last[name]) if valid_last else None for name in ["K","D","J"]},
            "signal":cross,"zone":zone,"seed":seed}

print(kdj_state("600519.SH"))
# 同一输入可改seed="50"比较尾部敏感性，不能只靠周期一致假定数值相同。
```

今天K>D只表明相对位置，上一根也可能已经K>D很久。上穿要求前后关系改变，前两点无效则报告不可判定。区域按K判断，和交叉信号同时保留，才能避免“低位”两个字自动变成“刚形成低位金叉”。

历史演示曾列K约24.7、D约38.0、J约-1.8，是一组旧显示值，不是本文新运行。分别舍入后用K/D倒算J会有差异；应比较未舍入的底层序列，而不是为符合打印表修改公式。

##### 4. 复权对齐仍不等于策略有效

HLC必须使用相同价格调整口径，否则RSV的分子分母不再对应同一市场信息。示例用forward，不表示原始成交价研究也必须这样做。K线缺日、末根未完成、修订和不同历史范围都要检查。

K/D在有效范围内的凸组合通常有界，J没有同样的0至100限制。J极端值说明两层平滑差异较大，不直接给出价格反转时点。上涨趋势可以长期保持高位，下跌趋势也可能低位钝化；把低位金叉称为可靠买点，需要超出公式本身的证据。

若加入均线、ADX或成交量过滤，应把整体规则、下单时点和成本一起检验。复刻出软件里的线，只能说明一定程度的数值一致，不能证明实盘可成交或具备盈利优势。

##### 5. 常见问题（FAQ）

**Q：1. 不用50初值就不是经典KDJ吗？**

**A：** 不能这样简单判断。递推权重、首个种子和显示预热是不同约定；这里给出两种起点供对照，差异是否可忽略需要同区间尾部比较。

**Q：2. J偏差大是因为它更灵敏吗？**

**A：** J=3K-2D会放大K/D差异，但根因仍应从输入价格、时间范围、种子、平滑和缺失政策排查。仅说灵敏并不能解释为何数值不一致。

**Q：3. 低位金叉之后是否一定上涨？**

**A：** 不一定，它是滞后的历史形态，可能很快反向。要验证交易意义，应预先明确完整规则并检查不同市场阶段、费用和可成交限制。

**Q：4. 取120根是否保证账号都能复现？**

**A：** 不保证，读取范围和历史深度以当前账号权限及官方说明为准。120只是本例请求数量，也不是初值影响消失的数学保证。

##### 6. 小结

先问清每个数由哪些观察和初始化得到，再讨论交叉名称。保留未知、越界和历史显示精度的限制，KDJ才是一套可以对照的计算过程，而不是看到某个字样就可以直接操作的按钮。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-12_1300_C_csdn -->
#### CSDN

来源：Sheet2 第112行｜如何用 Python 计算 TRIX 三重指数平滑均线指标？

标题：Python实现TRIX与MATRIX：三重EMA、交叉信号和预热审计

摘要：对收盘价连续做三次EMA，再对第三层序列计算百分比变化率，即为TRIX；MATRIX是它的m期简单均线。实现必须同时公布EMA初值、信号线口径和预热规则，交叉只是一项历史形态观察。

正文：

**一句话回答：**对收盘价连续做三次EMA，再对第三层序列计算百分比变化率，即为TRIX；MATRIX是它的m期简单均线。实现必须同时公布EMA初值、信号线口径和预热规则，交叉只是一项历史形态观察。

##### 1. 先写清楚公式和字段单位

TRIX不是三条普通均线相加，而是EMA的输出继续送入下一层。本文每层采用相同周期n，第三层的相邻变化率乘100，因而单位是百分比；MATRIX用滚动简单平均，不是第四层EMA。

| 参数或字段 | 约定 |
| --- | --- |
| n | 三层EMA周期，默认12，可研究25 |
| m | MATRIX的SMA窗口，默认9 |
| adjust | False，按首价递归种子 |
| TRIX | EMA3相邻观察的百分比变化 |
| warmup | 默认丢弃前3n+m根显示值 |
| 正/负/零 | 平滑价格变化方向，不等于可交易趋势保证 |

递归平滑通常减少高频波动，也会滞后。但不同样本和参数下，交叉数量及错误信号不一定少于MACD，不能把“只留下真正趋势”当数学性质。

##### 2. 单股250根：保留种子和缺失语义

```bash
python -m pip install quantdash pandas numpy
# 使用QUANTDASH_API_KEY环境绑定，不输出密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()

def closes(raw):
    if raw is None or raw.empty:
        raise ValueError("空日线")
    d = raw[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    d = d.sort_values("trade_date").reset_index(drop=True)
    d["close"] = pd.to_numeric(d["close"], errors="raise")
    if not np.isfinite(d["close"]).all() or (d["close"] <= 0).any():
        raise ValueError("价格必须为有限正数")
    return d

def trix(close, n=12, m=9, warmup=None):
    if n < 1 or m < 1:
        raise ValueError("周期必须为正整数")
    ema1 = close.ewm(span=n, adjust=False).mean()
    ema2 = ema1.ewm(span=n, adjust=False).mean()
    ema3 = ema2.ewm(span=n, adjust=False).mean()
    tr = ema3.pct_change(fill_method=None) * 100
    matrix = tr.rolling(m, min_periods=m).mean()
    discard = 3*n + m if warmup is None else warmup
    if discard < 0:
        raise ValueError("warmup不能为负")
    tr.iloc[:discard] = np.nan
    matrix.iloc[:discard] = np.nan
    return tr, matrix

def signal(t, s):
    if len(t) < 2 or not np.isfinite([t.iloc[-2], s.iloc[-2], t.iloc[-1], s.iloc[-1]]).all():
        return "不可判定", "不可判定"
    previous, current = t.iloc[-2]-s.iloc[-2], t.iloc[-1]-s.iloc[-1]
    cross = "上穿" if previous <= 0 < current else "下穿" if previous >= 0 > current else "未穿越"
    direction = "正值" if t.iloc[-1] > 0 else "负值" if t.iloc[-1] < 0 else "零值"
    return cross, direction

d = closes(qd.klines.get("600519.SH", period="1d", count=250,
                        adjust="forward", to_dataframe=True))
d["TRIX"], d["MATRIX"] = trix(d["close"], 12, 9)
print(d.tail(5)); print(signal(d["TRIX"], d["MATRIX"]))
```

这里使用前复权连续价格作为输入示例，不能在一条序列里混合不同调整口径。日期缺失、重复或价格非正时先停止核对；补价会改变EMA路径，不宜为了连续画线静默填入。

adjust=False从第一价开始递归，所以三层EMA本身不会天然各等待n根才有数。最初变化率缺少前值，MATRIX又需要m个有效变化率。代码额外遮罩前3n+m根，是公开的展示预热选择，不是pandas自动生成的缺失，更不是任意序列已收敛的证明。

##### 3. 交叉与零轴分开解释

金叉定义为上一观察TRIX不高于MATRIX，而当前严格高于；死叉反向。触线未越过不算完成交叉。两个时点必须同时有效，不能让NaN比较自动变成“没有信号”，更不能将其分类为空头。零轴恰为0时独立输出零值。

TRIX正值说明三重平滑序列相对上一观察上升，而非价格本日一定上涨；信号线之上的负TRIX也可能出现上穿。若把交叉或零轴组合成策略，应明确何时生成信号、何时成交，并计算成本，而不是直接使用收盘后才知道的信号在同一收盘成交。

##### 4. 五股批量检查及扩展边界

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
def scan_trix(symbols, target_day, count=120, n=12, m=9):
    if count < 3*n+m+2:
        raise ValueError("请求根数不足以留下两个预热后观察")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            k = closes(data.get(symbol))
            k = k.loc[k["trade_date"] <= target]
            if k.empty or k["trade_date"].iloc[-1] != target:
                raise ValueError("末日不一致")
            t, s = trix(k["close"], n, m)
            cross, direction = signal(t, s)
            audit.append({"symbol":symbol, "cross":cross, "direction":direction})
            if cross == "上穿":
                hits.append(symbol)
        except Exception as error:
            audit.append({"symbol":symbol, "error":str(error)})
    return hits, pd.DataFrame(audit)
# 示例目标日应先核实为完整且已更新的共同交易日。
# hits, audit = scan_trix(codes, "2026-12-11")
# print(hits); print(audit)
```

这是一组五个代码的样例，不是“全市场已扫描”。要扩大为市场筛选，需先取得有权限的CN_Stock名单，分块调用、保存失败与覆盖范围，并使用同一已完成末日；当前名单回测历史还会带来幸存者偏差。

默认count120给12/9留出观察，但若增大周期，取数与预热都必须重新评估。至少100根只是常见起点；可用更长历史对比同一尾部TRIX，量化初值敏感性，不把某个固定根数说成所有行情都足够。强震荡仍会反复穿越，趋势过滤或ADX需另行定义与验证。

##### 5. 常见问题（FAQ）

**Q：1. TRIX与MACD的主要区别是什么？**

**A：** MACD通常看不同周期EMA之差，TRIX看同周期三层EMA之后的百分比变化率。平滑层次和单位不同，响应速度和误差取决于参数与样本，不能保证TRIX总更少假信号。

**Q：2. 12与25周期如何选择？**

**A：** 同一采样频率下，25通常更平滑且反应更慢，12更快。应预先确定研究目标，用多个区间检查敏感性，不在一段历史里反复调出最好结果。

**Q：3. 为什么开头有NaN？**

**A：** 第一项变化率没有前值，MATRIX需要完整的m项变化率；本文还主动遮罩前3n+m根。首价递归EMA和真正充分预热不同，不能只看有没有NaN来判断收敛。

**Q：4. 批量计算是否有固定套餐门槛？**

**A：** 代码需要所用标的、历史长度与batch接口的当前权限。额度和能力以官方现行说明及账号授权为准，不沿用旧套餐名或固定免费数量。

##### 6. 小结

可复核的TRIX实现应同时交代三层递归、百分比单位、信号线均值和预热遮罩。将缺失、0值和未穿越分别保存，再以同一截止日检查批量结果，才能避免用一条平滑线掩盖数据与执行假设。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第76行｜如何用 Python 回测 RSI 超卖反弹策略？（RSI<30 买入的真实收益与陷阱）

标题：Python回测RSI超卖反弹：Wilder初值、次日开盘和同区间基准

摘要：先用明确初值的Wilder RSI生成收盘信号，再在下一根开盘按阈值执行买卖，并将费用、净值与同起止买入持有基准一起记录。RSI低于30不保证反弹；三个历史例子也不足以证明策略在某种行情中必然占优。

正文：

**一句话回答：**先用明确初值的Wilder RSI生成收盘信号，再在下一根开盘按阈值执行买卖，并将费用、净值与同起止买入持有基准一起记录。RSI低于30不保证反弹；三个历史例子也不足以证明策略在某种行情中必然占优。

##### 1. 把超卖标签变成可复核规则

本文研究的是空仓且前一完成日RSI<30时买入，持仓且前一日RSI>55时卖出，其他情况维持仓位。它是低于阈值的状态规则，不额外要求“今天刚跌破30”；若改成交叉事件，那是另一套策略。

| 参数 | 数值 | 解释 |
| --- | --- | --- |
| n | 14 | Wilder平均涨跌幅窗口 |
| buy_th / sell_th | 30 / 55 | 严格小于和大于才触发 |
| count | 500 | 请求观察数，不保证覆盖同一历史区间 |
| fee | 0.0013 | 成交名义金额上的单边综合比例假设 |
| 成交时间 | 下一观察开盘 | 不用当日完整收盘信息成交于同一收盘 |

费用参数是教学假设，不能代表每个市场、券商、标的和日期的真实费率；滑点也不会恒定按固定比例发生。

##### 2. Wilder平滑先处理首个种子和极端状态

```bash
python -m pip install quantdash pandas numpy
# 运行环境安全设置QUANTDASH_API_KEY，不打印真实值。
```

```python
import numpy as np
import pandas as pd
from quantdash import QuantDash
qd = QuantDash()

def wilder_rsi(close, n=14):
    if n < 1:
        raise ValueError("n必须为正整数")
    delta = close.diff()
    gain, loss = delta.clip(lower=0.0), (-delta).clip(lower=0.0)
    ag = pd.Series(np.nan, index=close.index)
    al = ag.copy()
    if len(close) <= n:
        return ag
    ag.iloc[n] = gain.iloc[1:n+1].mean()
    al.iloc[n] = loss.iloc[1:n+1].mean()
    for j in range(n+1, len(close)):
        ag.iloc[j] = ((n-1)*ag.iloc[j-1] + gain.iloc[j])/n
        al.iloc[j] = ((n-1)*al.iloc[j-1] + loss.iloc[j])/n
    value = 100 - 100/(1 + ag/al.where(al > 0))
    value.loc[(al == 0) & (ag > 0)] = 100.0
    value.loc[(ag == 0) & (al > 0)] = 0.0
    value.loc[(ag == 0) & (al == 0)] = 50.0
    return value

def clean_prices(raw):
    if raw is None or raw.empty:
        raise ValueError("没有行情")
    d = raw[["trade_date", "open", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("日期异常")
    d = d.sort_values("trade_date").reset_index(drop=True)
    for name in ["open", "close"]:
        d[name] = pd.to_numeric(d[name], errors="raise")
    x = d[["open", "close"]]
    if not np.isfinite(x.to_numpy()).all() or (x <= 0).any().any():
        raise ValueError("报价必须为有限正数")
    return d
```

首个平均涨跌幅由前n个价格变化的算术均值初始化，随后递推((n-1)×上一平均+当前变化)/n。直接从第一项ewm(alpha=1/n,adjust=False)开始，是另一种种子约定；有限样本下不能说两者必然与所有软件一致。

只有上涨而无下跌时RSI取100，只有下跌取0；两者都为0的恒价情况本文约定50，并明确这不是所有终端的统一约定。前n个变化未满时保持NaN，不用0填充让它触发超卖。

##### 3. 次日开盘执行，同时返回净值和订单

```python
def rsi_backtest(symbol, count=500, n=14, buy_th=30, sell_th=55, fee=0.0013):
    if not 0 <= fee < 1 or not 0 <= buy_th < sell_th <= 100:
        raise ValueError("阈值或费用不合法")
    d = clean_prices(qd.klines.get(symbol, period="1d", count=count,
                                 adjust="forward", to_dataframe=True))
    d["rsi"] = wilder_rsi(d["close"], n)
    start = n+1
    if len(d) <= start:
        raise ValueError("没有预热后的评价区间")
    cash, shares, entries, exits = 1.0, 0.0, 0, 0
    equity, orders = [], []
    for i in range(start, len(d)):
        signal_rsi = d["rsi"].iloc[i-1]
        price = d["open"].iloc[i]
        if np.isfinite(signal_rsi):
            if shares == 0 and signal_rsi < buy_th:
                shares = cash/(price*(1+fee))
                cash = 0.0
                entries += 1
                orders.append({"date":str(d["trade_date"].iloc[i]), "side":"buy", "price":float(price)})
            elif shares > 0 and signal_rsi > sell_th:
                cash = shares*price*(1-fee)
                shares = 0.0
                exits += 1
                orders.append({"date":str(d["trade_date"].iloc[i]), "side":"sell", "price":float(price)})
        equity.append(cash + shares*d["close"].iloc[i])
    nav = pd.Series(equity, index=d["trade_date"].iloc[start:])
    peaks = np.maximum.accumulate(np.r_[1.0, nav.to_numpy()])
    maxdd = float(np.min(np.r_[1.0, nav.to_numpy()]/peaks - 1))
    bh = d["close"].iloc[-1]/(d["open"].iloc[start]*(1+fee))
    summary = {"strategy_ret_%":100*(nav.iloc[-1]-1),
        "buyhold_ret_%":100*(bh-1), "max_drawdown_%":100*maxdd,
        "entries":entries, "exits":exits, "orders":entries+exits,
        "ending_position":bool(shares > 0),
        "start":str(d["trade_date"].iloc[start]), "end":str(d["trade_date"].iloc[-1])}
    return summary, nav, pd.DataFrame(orders)

for symbol in ["600519.SH", "000001.SZ", "600036.SH"]:
    summary, nav, orders = rsi_backtest(symbol)
    print(symbol, summary)
    # 如需审计每笔假设成交，可查看orders，不应仅比较最终收益。
```

每次循环只读取i-1的RSI，使用i的开盘价；不会用i日收盘才知道的指标提前在i开盘交易。基准同样从评价起点开盘买入，计入一次买入费，末日按收盘估值。策略和基准均不强制期末卖出；若要清仓，两边都应按同样规则计算卖出费。

这里允许小数股、全部资金建仓，使用复权开盘和收盘进行抽象比较，没有手数、现金分红、停复牌、涨跌停排队或真实冲击模型。缺失观察还可能把下一观察误当下一交易日，必须在严肃研究中加入日历和可交易性检查。

##### 4. 保留历史表，但不当成新实现的结果

下面是约500根日线的一组历史演示，采用过同收盘信号成交等简化口径。本次没有运行；由于种子、成交时间、费用与基准已明确调整，不能期待上方代码复现这些数字。

| 标的 | 历史策略收益 | 历史买入持有 | 历史记录的入场次数 |
| --- | --- | --- | --- |
| 600519.SH | +9.4% | +3.2% | 4 |
| 000001.SZ | +14.8% | +35.2% | 4 |
| 600036.SH | +5.1% | +52.1% | 3 |

这组记录只能说明三个特定例子里一只领先、两只落后。不能由此推出“只在震荡或弱势有效”，也不能确认每次落后都由提前卖出造成。需要进一步检查持仓轨迹、交易记录、多区间与样本外数据。

现存股票列表用于历史研究会产生幸存者偏差，退市样本和历史可见范围要另行纳入。阈值70可能延长持仓，也可能增加回撤；在单段历史反复调参会造成过拟合，含费也不等于真实可成交。

##### 5. 常见问题（FAQ）

**Q：1. 为何RSI反弹策略可能落后买入持有？**

**A：** 一种机制是趋势持续时阈值卖出使策略空仓，错过后续上涨，但这不是对每个样本的已证实归因。还需看持仓时间、买入成本、费用和行情区间，历史表不能证明普遍规律。

**Q：2. 把55改成70是否一定改善？**

**A：** 没有保证。提高阈值会改变离场时点和风险路径，应提前设计多参数、多区间和样本外检验，不能只在一只股票的旧数据上选择最好值。

**Q：3. 这个实现能直接执行实盘交易吗？**

**A：** 不能。它只是含比例费用、允许小数股的教学模拟；没有真实撮合、涨跌停与停牌、手数、冲击成本或完整现金流模型。次日开盘修正也不自动解决这些问题。

**Q：4. 500根日线是否有固定免费保证？**

**A：** 没有在本文作这类承诺。标的范围、历史长度和调用额度取决于当前账号权限与官方说明，计算逻辑不依赖历史套餐名称。

##### 6. 小结

回测的首要价值是让假设可检查：RSI种子、阈值状态、下一观察成交、费用、基准和期末估值需要一一对应。保留历史结果的限制，再检查多时段与可交易性，才能避免将一个超卖标签误读成稳定收益公式。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1300_C_zhihu -->
#### 知乎

来源：Sheet2 第112行｜如何用 Python 计算 TRIX 三重指数平滑均线指标？

标题：TRIX平滑三次就更可靠吗？用Python拆开趋势、预热与交叉

摘要：三次EMA能改变价格序列的频率响应，却不能证明信号更可靠。计算TRIX时要先看第三层EMA的百分比变化，再看它与MATRIX的相对位置，同时检查种子、样本长度和信号生成时点。

正文：

**一句话回答：**三次EMA能改变价格序列的频率响应，却不能证明信号更可靠。计算TRIX时要先看第三层EMA的百分比变化，再看它与MATRIX的相对位置，同时检查种子、样本长度和信号生成时点。

##### 1. 平滑解决的是抖动，不是盈利证明

一条线看起来更稳，并不代表它能提前知道未来。TRIX把收盘价依次经过三层相同周期的EMA，再计算第三层的相邻变化率；这会保留更缓慢的变化，也可能使拐点出现较晚。震荡行情里交叉仍然可能密集，不能据此宣布它必然优于MACD。

MATRIX在本文是TRIX的9期简单均线。若软件用了另一种平滑或种子，两条线即使都标12/9也不一定完全相同。先核对算法定义，才有资格比较数值和交叉日期。

##### 2. 用完整实现检查每层在做什么

```bash
python -m pip install quantdash pandas numpy
# 使用QUANTDASH_API_KEY环境绑定，不输出密钥。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd
qd = QuantDash()

def closes(raw):
    if raw is None or raw.empty:
        raise ValueError("空日线")
    d = raw[["trade_date", "close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError("交易日期缺失或重复")
    d = d.sort_values("trade_date").reset_index(drop=True)
    d["close"] = pd.to_numeric(d["close"], errors="raise")
    if not np.isfinite(d["close"]).all() or (d["close"] <= 0).any():
        raise ValueError("价格必须为有限正数")
    return d

def trix(close, n=12, m=9, warmup=None):
    if n < 1 or m < 1:
        raise ValueError("周期必须为正整数")
    ema1 = close.ewm(span=n, adjust=False).mean()
    ema2 = ema1.ewm(span=n, adjust=False).mean()
    ema3 = ema2.ewm(span=n, adjust=False).mean()
    tr = ema3.pct_change(fill_method=None) * 100
    matrix = tr.rolling(m, min_periods=m).mean()
    discard = 3*n + m if warmup is None else warmup
    if discard < 0:
        raise ValueError("warmup不能为负")
    tr.iloc[:discard] = np.nan
    matrix.iloc[:discard] = np.nan
    return tr, matrix

def signal(t, s):
    if len(t) < 2 or not np.isfinite([t.iloc[-2], s.iloc[-2], t.iloc[-1], s.iloc[-1]]).all():
        return "不可判定", "不可判定"
    previous, current = t.iloc[-2]-s.iloc[-2], t.iloc[-1]-s.iloc[-1]
    cross = "上穿" if previous <= 0 < current else "下穿" if previous >= 0 > current else "未穿越"
    direction = "正值" if t.iloc[-1] > 0 else "负值" if t.iloc[-1] < 0 else "零值"
    return cross, direction

d = closes(qd.klines.get("600519.SH", period="1d", count=250,
                        adjust="forward", to_dataframe=True))
d["TRIX"], d["MATRIX"] = trix(d["close"], 12, 9)
print(d.tail(5)); print(signal(d["TRIX"], d["MATRIX"]))
```

单股示例取得250根前复权日线，明确排序和有效性。EMA3并不是三次各等12根后突然开始：首价递归从起点就有数，早期结果仍受初值影响。本文默认丢弃前3n+m根，是为了让预热选择可见；它只是一项约定，没有证明余下序列已经足够接近更长历史的结果。

##### 3. 不要把上穿、正值和买入混成一件事

上穿回答TRIX是否从MATRIX下方跨到上方；正值回答第三层平滑价格是否较上一观察提高。它们可以给出不同描述，例如负区间也能发生上穿。恰为0应该保留零值，样本不足则不可判定，两者都不能直接归入空头。

| 你看到的现象 | 可以得到的有限结论 |
| --- | --- |
| TRIX>0 | 第三层EMA的相邻变化为正 |
| TRIX<0 | 平滑序列相邻变化为负 |
| TRIX上穿MATRIX | 两条派生序列的位置关系改变 |
| 无有效前两点 | 本次没有可判定的交叉状态 |
| 数值接近0 | 只说明该单位下的变化较小，不保证风险低 |

若把信号用于交易，收盘确认后通常只能安排之后的可成交时点，并考虑停牌、涨跌停和费用。本文没有把观察信号包装成实盘指令，也没有执行回测。

##### 4. 先在五股例子检查覆盖，再考虑扩大范围

```python
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]
def scan_trix(symbols, target_day, count=120, n=12, m=9):
    if count < 3*n+m+2:
        raise ValueError("请求根数不足以留下两个预热后观察")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    hits, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            k = closes(data.get(symbol))
            k = k.loc[k["trade_date"] <= target]
            if k.empty or k["trade_date"].iloc[-1] != target:
                raise ValueError("末日不一致")
            t, s = trix(k["close"], n, m)
            cross, direction = signal(t, s)
            audit.append({"symbol":symbol, "cross":cross, "direction":direction})
            if cross == "上穿":
                hits.append(symbol)
        except Exception as error:
            audit.append({"symbol":symbol, "error":str(error)})
    return hits, pd.DataFrame(audit)
# 示例目标日应先核实为完整且已更新的共同交易日。
# hits, audit = scan_trix(codes, "2026-12-11")
# print(hits); print(audit)
```

五只代码不代表完整市场，audit中不可判定也不等于没有上穿。实际按市场扫描时，还需管理标的池时点、分批容量、限频、缺失和统一末日。把当前股票名单直接拿去回测历史，会遗漏退市或不再上市的样本。

默认12比25响应更快，一般也更容易随短期变化波动。换周期后不应仍机械取同样的120根并声称收敛；需增加预热、延长输入，并比较重叠尾部的稳定性。常见TRIX落在较小百分比区间也不是固定范围，极端行情或异常输入都可能超出经验值。

##### 5. 常见问题（FAQ）

**Q：1. 它和MACD能否简单选更平滑的那个？**

**A：** 不能只凭视觉平滑决定。MACD是不同EMA之差，TRIX是三层平滑后的变化率；用途、尺度和滞后不同，应在既定规则与样本外区间中评估。

**Q：2. n=25是不是一定更好？**

**A：** 更长周期通常更慢，不自动更好。使用12还是25，应先确定观察频率和允许滞后，并公开信号线参数，避免根据某几次历史拐点倒推最优参数。

**Q：3. NaN是代码出错还是正常预热？**

**A：** 两者都有可能。首项变化率与滚动均线会正常缺失，本文还显式遮罩早期值；日期或价格异常则应先修数据。没有NaN也不能证明初值影响消失。

**Q：4. 从五只扩大到全市场需要哪些权限？**

**A：** 需要真实可读取的标的池与对应历史日线、批量容量和请求额度。具体以当前账号与官方说明为准，本文不承诺固定免费范围或升级后的结果。

##### 6. 小结

TRIX值得保留的不是“更可靠”的标签，而是一套明确的定义：三次平滑、一次变化率、一个信号线以及可复核的预热。把这些与样本、缺失和执行时序一同公开，才能看清它在研究中实际提供了什么信息。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-12_1500_C_csdn -->
#### CSDN

来源：Sheet2 第142行｜本地 A股量化数据库怎么设计？（方便做因子计算的表结构）

标题：本地A股因子库设计：原始日线长表、幂等写入与版本快照

摘要：以不复权日线长表作为价格底座，按symbol与trade_date建立唯一键，除权事件和标的元数据分开保存。可复现还要求冻结抓取批次、响应、版本和时点；仅保存当前原始价与复权参数，不能保证未来重取完全一致。

正文：

**一句话回答：**以不复权日线长表作为价格底座，按symbol与trade_date建立唯一键，除权事件和标的元数据分开保存。可复现还要求冻结抓取批次、响应、版本和时点；仅保存当前原始价与复权参数，不能保证未来重取完全一致。

##### 1. 把价格底座、事件和时点信息分层

因子研究常按某一日横截面计算，也会按单个代码滚动。长表(symbol,trade_date,OHLCV,amount)易于追加标的和分组，宽表可留给分析输出，而不是作为唯一永久底座。

| 核心表 | 内容 | 键或来源 |
| --- | --- | --- |
| daily_bar | 不复权日线价格、量额 | symbol+trade_date；klines.batch |
| ex_factor | 除权事件原始记录 | 事件日期与标的，保存真实字段定义 |
| instrument | 当前标的元数据 | instruments.batch；symbol |
| fundamental可选 | 财报与基本面 | 专门授权来源，需报告期和实际可知时间 |

按输入材料，QuantDash承担行情、事件和标的元数据，不在这里扩展为财务、龙虎榜、北向或其他另类数据源。财报可另用Tushare、Wind等经授权资料，但只存report_date不足以避免未来信息，还需要公告/发布时间、实际可用时间和修订版本。

##### 2. SQLite建表：主键防重复，日期索引支持截面

```bash
python -m pip install quantdash pandas numpy
# 数据凭证使用安全环境变量QUANTDASH_API_KEY。
```

```python
import sqlite3
schema = """
CREATE TABLE IF NOT EXISTS daily_bar (
 symbol TEXT NOT NULL, trade_date TEXT NOT NULL,
 open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
 volume REAL NOT NULL, amount REAL NOT NULL,
 PRIMARY KEY(symbol,trade_date));
CREATE INDEX IF NOT EXISTS idx_bar_date ON daily_bar(trade_date);
CREATE TABLE IF NOT EXISTS ex_factor (
 symbol TEXT NOT NULL, trade_date TEXT NOT NULL,
 payload_json TEXT NOT NULL, PRIMARY KEY(symbol,trade_date));
CREATE TABLE IF NOT EXISTS instrument (
 symbol TEXT PRIMARY KEY, payload_json TEXT NOT NULL);
"""
# 在明确选择的本地数据库里建表；这不是交易或调度代码。
# con = sqlite3.connect("market.sqlite")
# con.executescript(schema)
```

这份可执行建表字符串选用SQLite，日期以ISO日字符串保存；PostgreSQL可采用DATE和相应数值类型，并按规模设计分区。CREATE INDEX不是日期分区，SQLite也不会因有日期列就自动分区。

volume与amount使用REAL以保留接口实际数值，不在未知单位时截断成整数；生产库应依据确认过的字段契约选择精度、单位和约束。ex_factor的事件键是否足以容纳同日多事件也需核对，若真实数据允许多条，应扩展事件ID或版本键，而不是覆盖后称完整。

##### 3. 抓取、审计快照与日线upsert的完整示例

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import json, datetime as dt
import importlib.metadata
from pathlib import Path
qd = QuantDash()
symbols = ["600519.SH", "000001.SZ"]
bars = qd.klines.batch(symbols,period="1d",count=250,
                       adjust="none",to_dataframe=True)
ex = qd.klines.ex_factors(symbols,to_dataframe=True)
meta = qd.instruments.batch(symbols)

fields = ["open","high","low","close","volume","amount"]
frames = []
for symbol in symbols:
    raw = bars.get(symbol)
    if raw is None or raw.empty:
        raise ValueError(symbol+"缺失，先核对再提交入库事务")
    if "symbol" in raw and not raw["symbol"].eq(symbol).all():
        raise ValueError("字典代码与行代码冲突")
    d = raw[["trade_date"]+fields].copy()
    dates = pd.to_datetime(d["trade_date"],errors="raise")
    if dates.isna().any() or dates.duplicated().any():
        raise ValueError("缺失或重复交易日期")
    d["trade_date"] = dates.dt.strftime("%Y-%m-%d")
    for name in fields:
        d[name] = pd.to_numeric(d[name],errors="raise")
    if not np.isfinite(d[fields].to_numpy()).all():
        raise ValueError("非有限数值")
    if (d[["open","high","low","close"]] <= 0).any().any() or (d[["volume","amount"]] < 0).any().any():
        raise ValueError("价格或量额范围异常")
    if ((d["high"] < d[["open","close"]].max(axis=1)) | (d["low"] > d[["open","close"]].min(axis=1))).any():
        raise ValueError("OHLC关系错误")
    d.insert(0,"symbol",symbol)
    frames.append(d)
if not frames:
    raise ValueError("没有可入库日线")
daily = pd.concat(frames,ignore_index=True)

# 因子与元数据的真实返回形状先审计，不猜测嵌套字段。
print(daily.shape, type(ex).__name__, list(ex.columns) if hasattr(ex,"columns") else None)
print("metadata type:",type(meta).__name__)
run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
snapshot = Path("market-snapshots")/run_id
snapshot.mkdir(parents=True,exist_ok=False)
daily.to_json(snapshot/"daily-none.json",orient="records",force_ascii=False)
if hasattr(ex,"to_json"):
    (snapshot/"ex-factor-response.json").write_text(ex.to_json(orient="records",force_ascii=False))
else:
    (snapshot/"ex-factor-response.json").write_text(json.dumps(ex,ensure_ascii=False,default=str))
(snapshot/"instrument-response.json").write_text(json.dumps(meta,ensure_ascii=False,default=str))
(snapshot/"manifest.json").write_text(json.dumps({"run_id":run_id,"adjust":"none",
    "period":"1d","count":250,"symbols":symbols,
    "sdk_version":importlib.metadata.version("quantdash"),"field_contract":"保留当次接口定义与单位"},ensure_ascii=False))

upsert = """INSERT INTO daily_bar
 (symbol,trade_date,open,high,low,close,volume,amount) VALUES (?,?,?,?,?,?,?,?)
 ON CONFLICT(symbol,trade_date) DO UPDATE SET open=excluded.open,
 high=excluded.high,low=excluded.low,close=excluded.close,
 volume=excluded.volume,amount=excluded.amount"""
with sqlite3.connect("market.sqlite") as con:
    con.executescript(schema)
    con.executemany(upsert,daily[["symbol","trade_date"]+fields].itertuples(index=False,name=None))
# ex_factor/instrument先保留原始响应；字段确认后再映射payload_json并独立事务入表。
```

SDK的batch返回代码到DataFrame的字典，不应假定每个表内一定带symbol；代码从字典键注入，并检查已有列是否冲突。整个批次通过验证后再写daily_bar，重复运行同一键会更新，不新增重复行。

示例为因子与元数据建了容器表并冻结响应，但没有猜测其实际嵌套字段后强行写入。必须查看当次真实形状、确认事件和ext语义，再编写对应映射事务；这一步尚未在本文执行。快照也应有备份、访问控制及校验清单，不能只依赖同一块磁盘上的目录。

##### 4. 幂等不等于保留历史，复现需要更多条件

upsert得到的是每个键的最新状态，被修订的旧数值会被覆盖。独立快照用于保存每次观测，正式系统还可增加批次哈希和入库版本表，记录来源、取数时间、SDK版本、复权基准与因子版本。当前元数据中的股本、涨跌停或上市状态不能直接代表历史日当时可知信息。

价格复权可在查询或计算阶段按已冻结口径生成，不把最新前复权价写死成唯一历史真相。但事件因子不是可随手累乘的累计价格调整系数，未经完整算法与字段契约不能用“原始价×因子”重建。

停牌的零量或缺行要与漏数区分，分析前按真实交易日历和状态对齐，不自动向前填价制造可交易样本。个人单机读多写少可从SQLite起步；并发写、多用户和规模需求更高时再评估PostgreSQL，不能只凭工具名保证性能。

##### 5. 常见问题（FAQ）

**Q：1. 库里究竟存哪种价格？**

**A：** 优先保留adjust="none"及其抓取批次，分析层另外生成所需复权口径；也可以缓存派生价，但须绑定版本。仅有当前原始价和参数不保证过去结果能完整复现。

**Q：2. SQLite与PostgreSQL怎样选择？**

**A：** 按读写并发、数据量、部署与备份需求选择。SQLite适合单机起步但并发写受约束，PostgreSQL支持更丰富并发和分区；两者都需要明确主键、事务和版本设计。

**Q：3. 能直接由行情SDK得到财务因子吗？**

**A：** 本文材料只支持行情、事件和标的元数据，不将其扩展成财务或另类能力。财务需专门来源与授权，保存公告可知时间及修订，不能仅按报告期回填历史。

##### 6. 小结

日线唯一键解决重复，事务解决批次一致性，版本快照解决观测历史，它们互不替代。先明确数据契约，再逐步补事件和元数据映射，才能让本地库从行情存储成长为可审查的因子输入。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第83行｜A股数据源是否全覆盖、准确吗？（停牌/除权/覆盖度怎么自己验证）

标题：A股数据覆盖与准确性怎么验：标的清单、零成交和复权抽查

摘要：把覆盖度拆成广度、深度、完整性与准确性，分别同权威清单、交易状态、公司行动和同口径已知值核对。返回几千只、零成交若干或前复权最大涨跌不大，都不能单独证明数据全覆盖或完全准确。

正文：

**一句话回答：**把覆盖度拆成广度、深度、完整性与准确性，分别同权威清单、交易状态、公司行动和同口径已知值核对。返回几千只、零成交若干或前复权最大涨跌不大，都不能单独证明数据全覆盖或完全准确。

##### 1. 先确定要验收什么，而不是寻找一个好看的数量

广度看市场与标的范围，深度看历史区间和退市样本，完整性看缺失、停牌及公司行动处理，准确性看字段、单位与同口径对照。四者分别需要证据，不能用“行情覆盖广”替代“财务数据齐全”，也不能用当前名单代替历史时点名单。

| 数据类别 | 本篇能力范围与验收边界 |
| --- | --- |
| A股行情 | 日线、复权、快照和盘口等需按接口和账号分别核对 |
| 美股/港股行情 | 可通过同一SDK使用，但字段与量额可用性需分市场检查 |
| 标的元数据 | instruments及ext字段要核对时点、语义和单位 |
| 财务、龙虎榜、北向、两融、公告、研报或情绪 | 不在本文所用行情底座范围，需专门授权来源 |
| 历史指数成分 | 不由当前行情池推导，需权威历史资料 |

复权有none、forward、backward及加法等明确口径，不能只检查一条线便认定所有模式正确。港美股日线amount曾有为0的示例情况，也不能把该历史限制外推成今天每个字段的保证。

##### 2. 一套可检查、但不冒充完整验收的脚本

```bash
python -m pip install quantdash pandas numpy
# 安全运行环境提供QUANTDASH_API_KEY，不输出真实密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import datetime as dt
qd = QuantDash()
q = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
received_at = dt.datetime.now(dt.timezone.utc).isoformat()
if q is None or q.empty or "symbol" not in q:
    raise ValueError("未取得可核对标的池")
symbols = q["symbol"]
print("响应行数",len(q),"唯一代码数",symbols.nunique(dropna=True),
      "缺失代码",int(symbols.isna().sum()),"重复代码",int(symbols.duplicated().sum()))
if "volume" in q:
    volume = pd.to_numeric(q["volume"],errors="coerce")
    print("零成交观察",int(volume.eq(0).sum()),
          "成交量缺失",int(volume.isna().sum()),"负成交量",int(volume.lt(0).sum()))
else:
    print("响应无volume列，无法检查零成交")
print("客户端收到响应UTC时间",received_at)

raw = qd.klines.get("600519.SH",period="1d",count=250,
                    adjust="forward",to_dataframe=True)
if raw is None or raw.empty:
    raise ValueError("抽样日线为空")
d = raw[["trade_date","close"]].copy()
d["trade_date"] = pd.to_datetime(d["trade_date"],errors="raise")
if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
    raise ValueError("抽样日期缺失或重复")
d = d.sort_values("trade_date")
d["close"] = pd.to_numeric(d["close"],errors="raise")
if not np.isfinite(d["close"]).all() or (d["close"] <= 0).any():
    raise ValueError("抽样价格不合法")
returns = d["close"].pct_change(fill_method=None)
print("观察范围",d["trade_date"].min(),d["trade_date"].max(),"价格数",len(d))
print("最大相邻观察绝对变化",float(returns.abs().max()) if returns.notna().any() else None)
print("超过30%的待查观察",d.loc[returns.abs()>0.30].to_dict("records"))
ins = qd.instruments.get("600519.SH")
print("元数据名称",ins.get("name"),"上市日期",ins.get("ext",{}).get("listing_date"))

def compare_universe(returned_symbols, expected_symbols):
    got = set(pd.Series(returned_symbols).dropna())
    expected = set(expected_symbols)
    return {"missing":sorted(expected-got),"unexpected":sorted(got-expected)}
# expected_symbols须来自同一日期、同一市场口径的权威清单，未提供时不宣称覆盖率。
# coverage = compare_universe(symbols, expected_symbols)
```

脚本先排序并验证价格，再计算相邻观察收益，避免乱序和默认填值改变最大涨跌。注意“相邻观察”不自动等于相邻交易日，若有缺口还需日历核对。代码只报告待查项目，不把一条经验线当错误标签。

客户端接收时间不是行情更新时间。若要确认快照新鲜度，应使用真实字段契约中的交易时点与服务更新信息；不能以本机刚收到响应就断言它是最新市场状态。

##### 3. 历史5565、12和8.6%分别能说明什么

一组历史演示记录CN_Stock约5565只、零成交约12只、600519前复权250根日线最大相邻绝对变化约8.6%，元数据曾列贵州茅台上市日2001-08-27。它们是历史输入记录，本次没有查询或复算，不能作为当前结果或完整覆盖证明。

零成交可能来自停牌、尚未开盘、无成交、陈旧快照或其他状态；缺失值也不是零。停牌需要同日期的正式交易状态核验，不应把volume=0的数量直接标题化为停牌数量，更不应删掉它们后宣布数据干净。

数量一致仍可能缺A多B，因此代码提供代码集合差。真正覆盖率要求一份同日、同市场定义的权威完整清单，还要区分已上市、已退市、暂停上市和账号不可读等边界。

##### 4. 异常跳变是线索，不是裁决

超过30%的变化可作为待查线索，但不同板块、上市阶段、公司行动、停复牌间隔和数据缺口都可能影响结果，不能一律认定复权错误。反过来，最大变化只有8.6%也不证明没有小幅偏差、缺数或错误因子。

抽查应使用一致标的、周期、截止日、复权基准、币种和字段单位，同独立授权来源或正式事件资料比较，并记录差值及容忍度。只比较最新价无法检验全部历史调整。

严肃回测需要退市和点时标的，当前仍上市的样本可能有幸存者偏差，偏差大小与方向也需具体研究。历史深度、修订政策、缺失解释和数据版本都应进入验收记录；一段单股检查不能扩展为全市场准确性承诺。

##### 5. 常见问题（FAQ）

**Q：1. 全A股到底应有多少只？**

**A：** 会随上市退市和市场范围变化，约5565只是旧演示。先明确日期、板块、退市范围与账号权限，再比较代码集合；不要把某个固定行数当覆盖标准。

**Q：2. 怎样知道复权是否正确？**

**A：** 核对同口径独立价格与公司行动，比较多日期和事件附近的序列，并审计因子和基准。异常跳变能提示排查，但平滑并不自动证明价格正确。

**Q：3. 行情SDK是否也提供完整财务或另类数据？**

**A：** 本篇功能范围是行情与相关元数据，不扩大为财报、北向、龙虎榜或历史指数成分等服务。这些应从明确的专门来源获取，并核对授权和可知时点。

##### 6. 小结

可用的数据验收应留下四类证据和每项边界。先查代码集合、日期和字段，再查状态与事件，最后做同口径交叉验证；把历史演示和本次未运行项讲清楚，比用一个数量或最大涨跌得出整体结论更可靠。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1500_C_zhihu -->
#### 知乎

来源：Sheet2 第142行｜本地 A股量化数据库怎么设计？（方便做因子计算的表结构）

标题：本地量化数据库为什么会越用越难复现？从原始价、事件和时间版本说起

摘要：问题通常不只是选SQLite还是PostgreSQL。若价格、复权基准和当前元数据不断覆盖历史，即使主键正确也无法说明过去看到了什么；需要把原始日线、除权事件、元数据与观测批次分开保存。

正文：

**一句话回答：**问题通常不只是选SQLite还是PostgreSQL。若价格、复权基准和当前元数据不断覆盖历史，即使主键正确也无法说明过去看到了什么；需要把原始日线、除权事件、元数据与观测批次分开保存。

##### 1. 先问数据库要回答哪一种“历史”

行情日的历史与当时可获取的数据版本不是一回事。一条过去的日线可能后来被修订，前复权历史可能随着新公司行动变化，股本等元数据也可能更新。如果只保留最新一份，下一次回测不一致时很难定位原因。

长表适合增量和按代码分组，分析时可以再pivot成宽表。symbol与trade_date确保一根日线一个键，但并不保存修订前的值；这就是为什么联合主键和版本快照必须同时考虑。

##### 2. 三张核心表，以及基本面为什么要另外建

| 层次 | 建议保存 | 不应默默假定 |
| --- | --- | --- |
| daily_bar | 不复权OHLCV与amount | 最新值永远等于当时值 |
| ex_factor | 事件原始记录和含义 | 每个记录就是累计乘法系数 |
| instrument | 标的元数据原始响应 | 当前字段天然适用于所有历史日期 |
| fundamental | 独立来源的财报与可知时间 | report_date就是市场已经知道的日期 |

输入范围中的QuantDash是行情底座，包含原始价、事件和标的资料；本文不将其描述成财务或另类数据服务。基本面可另接经过授权的Tushare、Wind等来源，并明确公告时点、入库可用时间及修订，避免事后数据提前出现在历史横截面。

##### 3. 用SQLite把键和日线写入路径写完整

```bash
python -m pip install quantdash pandas numpy
# 数据凭证使用安全环境变量QUANTDASH_API_KEY。
```

```python
import sqlite3
schema = """
CREATE TABLE IF NOT EXISTS daily_bar (
 symbol TEXT NOT NULL, trade_date TEXT NOT NULL,
 open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
 volume REAL NOT NULL, amount REAL NOT NULL,
 PRIMARY KEY(symbol,trade_date));
CREATE INDEX IF NOT EXISTS idx_bar_date ON daily_bar(trade_date);
CREATE TABLE IF NOT EXISTS ex_factor (
 symbol TEXT NOT NULL, trade_date TEXT NOT NULL,
 payload_json TEXT NOT NULL, PRIMARY KEY(symbol,trade_date));
CREATE TABLE IF NOT EXISTS instrument (
 symbol TEXT PRIMARY KEY, payload_json TEXT NOT NULL);
"""
# 在明确选择的本地数据库里建表；这不是交易或调度代码。
# con = sqlite3.connect("market.sqlite")
# con.executescript(schema)
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import json, datetime as dt
import importlib.metadata
from pathlib import Path
qd = QuantDash()
symbols = ["600519.SH", "000001.SZ"]
bars = qd.klines.batch(symbols,period="1d",count=250,
                       adjust="none",to_dataframe=True)
ex = qd.klines.ex_factors(symbols,to_dataframe=True)
meta = qd.instruments.batch(symbols)

fields = ["open","high","low","close","volume","amount"]
frames = []
for symbol in symbols:
    raw = bars.get(symbol)
    if raw is None or raw.empty:
        raise ValueError(symbol+"缺失，先核对再提交入库事务")
    if "symbol" in raw and not raw["symbol"].eq(symbol).all():
        raise ValueError("字典代码与行代码冲突")
    d = raw[["trade_date"]+fields].copy()
    dates = pd.to_datetime(d["trade_date"],errors="raise")
    if dates.isna().any() or dates.duplicated().any():
        raise ValueError("缺失或重复交易日期")
    d["trade_date"] = dates.dt.strftime("%Y-%m-%d")
    for name in fields:
        d[name] = pd.to_numeric(d[name],errors="raise")
    if not np.isfinite(d[fields].to_numpy()).all():
        raise ValueError("非有限数值")
    if (d[["open","high","low","close"]] <= 0).any().any() or (d[["volume","amount"]] < 0).any().any():
        raise ValueError("价格或量额范围异常")
    if ((d["high"] < d[["open","close"]].max(axis=1)) | (d["low"] > d[["open","close"]].min(axis=1))).any():
        raise ValueError("OHLC关系错误")
    d.insert(0,"symbol",symbol)
    frames.append(d)
if not frames:
    raise ValueError("没有可入库日线")
daily = pd.concat(frames,ignore_index=True)

# 因子与元数据的真实返回形状先审计，不猜测嵌套字段。
print(daily.shape, type(ex).__name__, list(ex.columns) if hasattr(ex,"columns") else None)
print("metadata type:",type(meta).__name__)
run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
snapshot = Path("market-snapshots")/run_id
snapshot.mkdir(parents=True,exist_ok=False)
daily.to_json(snapshot/"daily-none.json",orient="records",force_ascii=False)
if hasattr(ex,"to_json"):
    (snapshot/"ex-factor-response.json").write_text(ex.to_json(orient="records",force_ascii=False))
else:
    (snapshot/"ex-factor-response.json").write_text(json.dumps(ex,ensure_ascii=False,default=str))
(snapshot/"instrument-response.json").write_text(json.dumps(meta,ensure_ascii=False,default=str))
(snapshot/"manifest.json").write_text(json.dumps({"run_id":run_id,"adjust":"none",
    "period":"1d","count":250,"symbols":symbols,
    "sdk_version":importlib.metadata.version("quantdash"),"field_contract":"保留当次接口定义与单位"},ensure_ascii=False))

upsert = """INSERT INTO daily_bar
 (symbol,trade_date,open,high,low,close,volume,amount) VALUES (?,?,?,?,?,?,?,?)
 ON CONFLICT(symbol,trade_date) DO UPDATE SET open=excluded.open,
 high=excluded.high,low=excluded.low,close=excluded.close,
 volume=excluded.volume,amount=excluded.amount"""
with sqlite3.connect("market.sqlite") as con:
    con.executescript(schema)
    con.executemany(upsert,daily[["symbol","trade_date"]+fields].itertuples(index=False,name=None))
# ex_factor/instrument先保留原始响应；字段确认后再映射payload_json并独立事务入表。
```

这里按字典键恢复symbol，避免以为batch一定返回一个大表或每张小表都含代码列。数据通过日期、数值和OHLC关系检查才进入事务；缺一只时先停止这次示例的日线入库，而不是把不完整批次写成全量完成。

事件与元数据先留原始响应，容器表不代表字段映射已验证。实际解析需核对当次字段、ext层次和同日多事件可能性，本文没有虚构这部分已经运行。SQL位于Python字符串内，示例不会被本次写作执行。

##### 4. 为什么有upsert仍然需要快照

ON CONFLICT能让同一键重跑不增加重复，但它仍然会用新值覆盖旧值。独立批次目录留存价格、因子和元数据响应，连同SDK版本和取数范围，才能帮助比较修订；正式系统还需哈希、备份和恢复流程。

索引支持按日查询，却不等于按日分区。SQLite日期可用统一ISO字符串，PostgreSQL可以采用DATE和按需分区设计；实际量额类型、精度和单位应按真实字段契约确定，不能因为示例写了REAL就忽略精度要求。

把最新复权价格当唯一价格底座，会隐藏基准变化。保留不复权输入更便于审计，但“原始价+当前事件+同adjust重取”仍不是复现保证；需要冻结事件版本及派生规则。停牌缺行也不能靠无条件填价解决，是否可交易要有独立状态信息。

##### 5. 常见问题（FAQ）

**Q：1. 前复权是不是完全不能入库？**

**A：** 可以作为带版本的派生缓存，但不宜覆盖唯一原始历史。保留不复权观测、事件版本和处理规则，才能解释为何某次前复权结果与另一次不同。

**Q：2. 个人电脑一定只能用SQLite吗？**

**A：** 不一定，应看并发写、运维和数据规模。SQLite适合轻量起步，PostgreSQL更适合有较多并发与服务需求的场景；主键、备份和可追溯性都不会由数据库品牌自动解决。

**Q：3. 行情表能否直接扩展为财务研究？**

**A：** 需要单独的财务数据来源和授权，还要存市场当时可知的发布时间及修订。不能把报告期字段当公告日，也不能由行情SDK的名称推测它提供未说明能力。

##### 6. 小结

数据库是否便于研究，取决于能否追踪一个结果用了哪一份输入。长表、主键和upsert解决组织与重复，观测快照和点时信息解决历史解释；先把这些边界划清，再谈更多因子和更大规模。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-12_1300_D_csdn -->
#### CSDN

来源：Sheet2 第129行｜如何用 Python 做乖离率（BIAS）选股？（全市场筛负乖离超跌股）

标题：Python做BIAS选股：均线偏离、负乖离阈值与全市场覆盖审计

摘要：BIAS=100×(收盘价-MA)/MA，以百分比描述价格相对均线的距离。用同一周期、复权和截止日计算，再筛BIAS≤-8等候选条件；负乖离只说明低于均线，不能单凭它判断价格已经见底。

正文：

**一句话回答：**BIAS=100×(收盘价-MA)/MA，以百分比描述价格相对均线的距离。用同一周期、复权和截止日计算，再筛BIAS≤-8等候选条件；负乖离只说明低于均线，不能单凭它判断价格已经见底。

##### 1. 先定义均线，再讨论超跌

6日、12日和24日均线给出不同参照，同一收盘价可能同时在短均线上方、长均线下方。因此名单必须带周期，不能把不同n的负值放在一张表里直接排名。均线包含当前收盘，窗口中有n个价格即可计算，不必把价格数和收益率所需的N+1个价格混为一谈。

| 项目 | 示例设置 | 解释 |
| --- | --- | --- |
| n | 6，另可研究12/24 | 收盘简单均线窗口 |
| 负阈值 | ≤-8% | 只是候选线，非见底线 |
| 正阈值 | ≥+8% | 表示正偏离，非必跌线 |
| count | 默认60且不小于n | 返回观察数量 |
| 复权 | forward | 保持跨日价格调整一致 |

高波动组更容易出现大负值，统一-8%可能主要选出波动大的股票，而不是更便宜的股票。可考虑按波动分组或用每只标的历史BIAS分位数，但需要先建立足够历史和一致样本，不能把低分位直接叫买入概率。

##### 2. 批量函数与150只分块的完整流程

```bash
python -m pip install quantdash pandas numpy
# 账号凭证由QUANTDASH_API_KEY安全环境提供。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def bias(close, n=6):
    if n < 1:
        raise ValueError("n必须为正整数")
    ma = close.rolling(n, min_periods=n).mean()
    return 100*(close-ma)/ma.where(ma > 0)

def bias_screen(symbols, target_day, count=60, n=6, thr=-8.0):
    if count < n:
        raise ValueError("请求根数小于窗口")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    rows, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            raw = data.get(symbol)
            if raw is None or raw.empty:
                raise ValueError("无日线")
            d = raw[["trade_date", "close"]].copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("日期异常")
            d = d.sort_values("trade_date")
            d = d.loc[d["trade_date"] <= target]
            c = pd.to_numeric(d["close"], errors="raise")
            if len(d) < n or d["trade_date"].iloc[-1] != target:
                raise ValueError("窗口不足或末日未对齐")
            if not np.isfinite(c).all() or (c <= 0).any():
                raise ValueError("价格异常")
            value = float(bias(c, n).iloc[-1])
            if not np.isfinite(value):
                raise ValueError("BIAS不可定义")
            rows.append({"symbol":symbol, "bias_%":value, "below_threshold":value <= thr})
            audit.append({"symbol":symbol, "status":"checked"})
        except Exception as error:
            audit.append({"symbol":symbol, "status":str(error)})
    result = pd.DataFrame(rows, columns=["symbol", "bias_%", "below_threshold"])
    if not result.empty:
        result = result.sort_values(["bias_%", "symbol"])
    return result.loc[result["below_threshold"] == True].copy(), pd.DataFrame(audit)

def run_full_market(target_day, n=6, thr=-8.0):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    out, audits = [], []
    for i in range(0, len(symbols), 150):
        part = symbols[i:i+150]
        try:
            result, audit = bias_screen(part, target_day, count=max(60,n), n=n, thr=thr)
            out.append(result); audits.append(audit)
        except Exception as error:
            audits.append(pd.DataFrame({"symbol":part, "status":type(error).__name__}))
    hits = pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["symbol","bias_%","below_threshold"])
    if not hits.empty:
        hits = hits.sort_values(["bias_%", "symbol"])
    return hits, pd.concat(audits, ignore_index=True) if audits else pd.DataFrame()

# 确认目标日收盘数据完整后，再在自己的授权数据环境运行。
# hits, audit = run_full_market("2026-12-11", n=6, thr=-8.0)
# print(hits.head(20).round(2)); print(audit["status"].value_counts())
```

结果按未舍入BIAS升序，展示时才round；否则-7.996可能显示-8.00，被误判成达标。代码先处理空表，再排序和合并，市场没有候选时返回空表，不会因空列表concat报错。审计区分没有命中和根本没有检查成功。150只分块是容量示例，不能保证避免平台限频。

##### 3. 保留历史演示的边界，不把名字当结论

一个10只股票的历史样例曾出现6日BIAS约-5.5%至+0.7%，本次没有重新运行。即使最小值看起来为负，它也没有达到本文≤-8%的筛选线，不能把这组样例称为已经筛出符合门槛的超跌股。排名逻辑与候选条件是两件事。

下降趋势里价格可以长期低于不断下移的均线。成交量、K线形态或其他指标可形成另外的联合规则，但共同来源的指标不构成独立预测证据，必须验证样本外表现、费用及可成交性。

##### 4. 范围、复权与缺数要怎样理解

BIAS没有RSI的0至100或经典WR的-100至0那样通用的固定显示区间，能出现超过±8%的值。但不能笼统说数学上完全无界：正价格、当前价包含在n期简单均线时，-100<BIAS<100(n-1)，n=1恒为0。这些界限不等于实用阈值，只用来检查概念。

价格序列口径应一致，前复权能缓和公司行动断点，并不意味着任何研究都必须使用它。当前标的池不是历史时点可用标的池；缺交易日、停牌或陈旧行情需要日历和状态资料，代码末日检查只能排除一部分问题。不要用ffill凑够n根后声称是有效连续样本。

##### 5. 常见问题（FAQ）

**Q：1. 负乖离多少才可以叫超跌？**

**A：** 没有统一数字。6日的-5%至-10%是常见经验参考，但要结合标的波动和研究目标；分组或历史最负5%分位也只是另一个筛选定义，不能直接解释为反弹概率。

**Q：2. BIAS与RSI、WR测量的东西相同吗？**

**A：** 不同。BIAS是价格相对均线的百分比，RSI利用涨跌变化的平滑，WR描述区间高低位置。它们可能相关，不能把三者同时指向低位当作三份独立证据。

**Q：3. 进入负乖离名单可以直接买入吗？**

**A：** 不可以。持续下行会让负乖离维持很久，买卖还需要明确时点、费用、风险预算与可成交性。名单只表示当前输入满足规则。

**Q：4. 全市场取数是否保证某个固定额度？**

**A：** 不保证。标的池、历史深度和批量调用能力需按当前账号及官方说明核对，文章不保留旧套餐名、免费数量或升级建议。

##### 6. 小结

BIAS筛选的核心是可复核的参照：同一均线、同一日期和同一调整口径。把门槛命中、缺失失败和历史演示分开记录，再研究分组与分位数，才能避免把“偏离均线”误读成“价格即将回归”。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第77行｜如何用 Python 做放量选股？（全市场扫描成交量突增的异动股）

标题：Python做放量选股：排除当日均量、统一截止日与全局排序

摘要：用末日成交量除以前N根完整日线的平均成交量，排除当日即可得到日线放量倍数。以N=20、倍数≥2为示例筛选时，应检查至少21根观察、均量零值、停复牌和共同末日；放量不直接证明资金流向或下一日涨跌。

正文：

**一句话回答：**用末日成交量除以前N根完整日线的平均成交量，排除当日即可得到日线放量倍数。以N=20、倍数≥2为示例筛选时，应检查至少21根观察、均量零值、停复牌和共同末日；放量不直接证明资金流向或下一日涨跌。

##### 1. 日线放量和盘中量比不是同一个指标

这篇讨论收盘后的全天成交量。常见盘中“量比”通常把当前每分钟成交量与过去若干日每分钟均量比较，必须考虑已经交易的时间；如果午间把半天累计量直接除以完整日均量，得到的比值与这里不同。

| 参数 | 本文默认 | 统计含义 |
| --- | --- | --- |
| n | 20 | 先前n个观察的均量窗口 |
| k | 2.0 | 当前量至少为基准两倍 |
| 其他阈值参考 | 1.5或3.0 | 需事先定义并样本外验证 |
| count | max(30,n+1) | 确保包含当前观察和基准窗口 |
| 基准 | 不含当日 | 避免当日大成交量抬高自身分母 |

排除当日不是为了保证“预测有效”，只是明确相对历史基准的测量。对同一股票，量单位在整个窗口保持一致时会在比值中抵消；若接口或公司行动导致单位定义改变，就不能直接比较。

##### 2. 从倍数到全市场筛选的完整实现

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY在运行环境中安全配置。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()

def volume_ratio(volume, n=20):
    if n < 1 or len(volume) < n+1:
        return np.nan
    sample = pd.to_numeric(volume.tail(n+1), errors="raise")
    if not np.isfinite(sample).all() or (sample < 0).any():
        return np.nan
    baseline = sample.iloc[:-1].mean()
    return float(sample.iloc[-1]/baseline) if baseline > 0 else np.nan

def volume_surge_screen(symbols, target_day, count=30, n=20, k=2.0):
    if count < n+1 or not np.isfinite(k) or k <= 0:
        raise ValueError("根数不足或阈值错误")
    data = qd.klines.batch(symbols, period="1d", count=count,
                           adjust="forward", to_dataframe=True)
    rows, audit = [], []
    target = pd.Timestamp(target_day).normalize()
    for symbol in symbols:
        try:
            frame = data.get(symbol)
            if frame is None or frame.empty:
                raise ValueError("空日线")
            d = frame[["trade_date", "volume", "close"]].copy()
            d["trade_date"] = pd.to_datetime(d["trade_date"], errors="raise")
            if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
                raise ValueError("日期异常")
            d = d.sort_values("trade_date")
            d = d.loc[d["trade_date"] <= target]
            if len(d) < n+1 or d["trade_date"].iloc[-1] != target:
                raise ValueError("样本不足或末日未对齐")
            close = pd.to_numeric(d["close"].tail(2), errors="raise")
            if not np.isfinite(close).all() or (close <= 0).any():
                raise ValueError("价格异常")
            ratio = volume_ratio(d["volume"], n)
            if not np.isfinite(ratio):
                raise ValueError("均量为零或成交量异常")
            change = 100*(close.iloc[-1]/close.iloc[-2]-1)
            rows.append({"symbol":symbol, "vol_ratio":ratio,
                         "chg_pct":float(change), "surge":ratio >= k})
            audit.append({"symbol":symbol, "status":"checked"})
        except Exception as error:
            audit.append({"symbol":symbol, "status":str(error)})
    result = pd.DataFrame(rows, columns=["symbol","vol_ratio","chg_pct","surge"])
    hits = result.loc[result["surge"] == True].copy()
    if not hits.empty:
        hits = hits.sort_values(["vol_ratio", "symbol"], ascending=[False, True])
    return hits, pd.DataFrame(audit)

def run_full_market(target_day, n=20, k=2.0):
    q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    symbols = q["symbol"].dropna().drop_duplicates().tolist()
    parts, audits = [], []
    for i in range(0, len(symbols), 150):
        group = symbols[i:i+150]
        try:
            hit, audit = volume_surge_screen(group, target_day,
                                             count=max(30,n+1), n=n, k=k)
            parts.append(hit); audits.append(audit)
        except Exception as error:
            audits.append(pd.DataFrame({"symbol":group, "status":type(error).__name__}))
    hits = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["symbol","vol_ratio","chg_pct","surge"])
    if not hits.empty:
        hits = hits.sort_values(["vol_ratio", "symbol"], ascending=[False, True])
    return hits, pd.concat(audits, ignore_index=True) if audits else pd.DataFrame()

# 仅在目标交易日的完整日线已经可用时运行。
# hits, audit = run_full_market("2026-12-11", n=20, k=2.0)
# print(hits.head(20).round(2)); print(audit["status"].value_counts())
```

函数先对数字和日期做结构检查，空表和零均量保留审计原因。列表没有命中时返回有列的空表，不因concat空集合失败。所有块合并后再全局降序排列，而不是让前150只股票的结果永远排在前面。筛选使用原始精度，round只用于展示。

##### 3. 涨跌幅、停复牌和标的覆盖怎样一起看

chg_pct给出相邻收盘价变化，与放量倍数共同描述价格与交投；“放量上涨就是抢筹”“放量下跌就是出货”都超出了这两列能够证明的范围。每一笔成交同时有买方与卖方，需要订单和交易者等额外信息才能研究更具体的资金行为。

新股历史不足会被排除，停牌后复牌可能让近期均量偏低，进而产生很高倍数。仅检查len>=n+1不能识别复牌首日，代码也没有伪装成已经验证连续交易；需要真实交易日历和停复牌状态追加筛查。观察日期缺口不能随意用0或前值填成完整样本。

当前CN_Stock名单适合当前截面观察，但不是历史时点完整股票名单。150只分块只用于管理请求，限频、重试等待和容量仍依赖真实服务约束；批次失败会被记录，不能把失败标的说成未放量。

##### 4. 空名单、阈值和复权的边界

小样本没有达到2倍很正常，但也要先查看audit，确认它是全部成功检查后的无命中。全市场无候选同样是合法结果，不能为得到文章里的数字去降低阈值或换样本。

示例日线请求采用forward供涨跌幅比较，但价格复权不意味着成交量自动变成某种“复权量”。成交量采用接口实际定义，需保证当前和基准期间单位一致。1.5、2、3倍都不是通用买入线；高波动、流动性不足、涨跌停和冲击成本都可能限制实际交易。

##### 5. 常见问题（FAQ）

**Q：1. 这是行情软件的量比吗？**

**A：** 本文是完整当日总量/过去20个日线观察均量。软件盘中量比常按每分钟速度和过去5日等窗口计算，时间归一和样本范围不同，不能直接拿两个数值对表。

**Q：2. 倍数阈值如何选？**

**A：** 2是明确的教学起点，1.5或3会产生不同候选集合。应按标的范围与研究目标预先设定，用多阶段、样本外数据检查，不以一次筛选结果反推最好阈值。

**Q：3. 几只股票都没有命中是否说明代码有错？**

**A：** 不一定，放量事件可能没有发生。先确认成功覆盖数量、末日一致性和基准可定义，再解释空名单；扩大范围也不能保证一定命中。

**Q：4. 全市场扫描需要什么数据授权？**

**A：** 需要当前可读的标的池、日线和批量接口额度。具体以账号权限及官方现行说明为准，不继承旧套餐名、免费数量或升级号召。

##### 6. 小结

放量倍数的核心是可比较的基准，而不是给成交量贴上资金意图标签。排除当日、处理零值、统一末日和保存覆盖审计后，名单才说明哪些样本满足同一规则；是否交易仍需另行研究。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-12_1500_D_csdn -->
#### CSDN

来源：Sheet2 第144行｜复权价和同花顺对不上？前/后复权哪家准、复权因子怎么用？

标题：复权价与同花顺对不上：五种adjust口径、共同日期和事件审计

摘要：先对齐前后复权、比例或加法、基准与事件版本，再判断价格差异。口径差异可以解释很多情况，却不能预先排除数据错误；事件因子应先审计含义，不直接累乘当作SDK复权算法。

正文：

**一句话回答：**先对齐前后复权、比例或加法、基准与事件版本，再判断价格差异。口径差异可以解释很多情况，却不能预先排除数据错误；事件因子应先审计含义，不直接累乘当作SDK复权算法。

##### 1. 先拆开口径，再比较同一个观察

前复权通常以较新基准调整历史，后复权采用较早基准，但具体锚点由数据服务定义，不一定是当前查询片段的最后或第一行。比例调整与加法调整也不能混为同一组乘法因子。公司行动新事件、历史修订与缓存更新时间都会影响结果。

不能因为AKShare与同花顺不同就断言一方错误，也不能相反地说“几乎都没有错”。需要查看各自接口文档、交易日期、币种、价格精度、复权基准和事件处理，再做同口径对照。网页或SDK的名称本身不是质量证明。

##### 2. 保留五种模式和历史示例的范围

| adjust | 含义 | 一组历史末日显示记录 |
| --- | --- | --- |
| none | 不复权报价 | 1257.12 |
| forward | 比例前复权 | 1257.12 |
| backward | 比例后复权 | 9641.55 |
| forward_additive | 加法前复权 | 该历史表未提供数值 |
| backward_additive | 加法后复权 | 该历史表未提供数值 |

这些是600519的一组旧记录，本次没有复算或确认其日期，不能当作当前收盘。该例forward末价等于raw，说明当时锚点关系；不能直接把它写成任意截取区间的最后一价都必然相等。后复权数值较高也不等于真实现金分红再投资后的可实现总收益。

##### 3. SDK显式复权，事件记录用于核对

```bash
python -m pip install quantdash pandas numpy
# 使用QUANTDASH_API_KEY环境配置，不显示凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import json, hashlib, datetime as dt
import importlib.metadata
from pathlib import Path
qd = QuantDash()
symbol = "600519.SH"
modes = ["none","forward","backward","forward_additive","backward_additive"]
frames = {}
for mode in modes:
    raw = qd.klines.get(symbol,period="1d",count=250,adjust=mode,to_dataframe=True)
    if raw is None or raw.empty:
        raise ValueError(mode+"无数据，不能继续声称五口径完整对照")
    d = raw[["trade_date","close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"],errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError(mode+"日期异常")
    d["close"] = pd.to_numeric(d["close"],errors="raise")
    if not np.isfinite(d["close"]).all():
        raise ValueError(mode+"含非有限价格")
    # 加法调整可能产生非正历史值，先保留审计，不用于对数/比例收益。
    frames[mode] = d.sort_values("trade_date").set_index("trade_date")
comparison = pd.concat({mode:d["close"] for mode,d in frames.items()},axis=1)
print(comparison.tail(5))
print("各口径缺失观察",comparison.isna().sum().to_dict())
last_common = comparison.dropna().tail(1)
if not last_common.empty:
    row = last_common.iloc[0]
    print("最后共同观察",last_common.index[0],
          "forward-raw",float(row["forward"]-row["none"]))
else:
    print("没有共同日期，不能比较")

ex = qd.klines.ex_factors([symbol],to_dataframe=True)
if ex is None or ex.empty:
    print("未返回事件；不据此断言没有公司行动")
else:
    required = ["trade_date","ex_factor"]
    if not set(required).issubset(ex.columns):
        raise ValueError("事件字段与预期不一致，需核对接口契约")
    events = ex.copy()
    events["trade_date"] = pd.to_datetime(events["trade_date"],errors="raise")
    print(events.sort_values("trade_date").tail(5)[required])

run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
folder = Path("adjustment-audit")/run_id
folder.mkdir(parents=True,exist_ok=False)
hashes = {}
for mode,d in frames.items():
    blob = d.reset_index().to_json(orient="records",date_format="iso",force_ascii=False)
    (folder/(mode+".json")).write_text(blob)
    hashes[mode] = hashlib.sha256(blob.encode()).hexdigest()
if ex is not None:
    blob = ex.to_json(orient="records",date_format="iso",force_ascii=False)
    (folder/"ex-factor.json").write_text(blob)
    hashes["ex-factor"] = hashlib.sha256(blob.encode()).hexdigest()
(folder/"manifest.json").write_text(json.dumps({"symbol":symbol,"count":250,"period":"1d",
    "modes":modes,"received_at_utc":run_id,
    "sdk_version":importlib.metadata.version("quantdash"),"response_sha256":hashes},ensure_ascii=False))
```

每种口径先验证日期并排序，再按日期索引拼接。没有共同日期就不能逐行比较；即使有共同日期，也要核对它们是否代表同一个已完成周期。加法调整历史价格可能为非正，不能直接套对数收益或普通比例收益公式。

ex_factor是事件记录的字段名称，不自动等于连续累计调整系数；它是否包含分红、配股等具体语义，需以真实契约确认。这里仅展示事件审计，不虚构一段“逐因子相乘”算法来保证还原SDK价格。

##### 4. 如何让历史研究真正可复核

同一条分析序列必须保持统一口径，不把A源前复权与B源原始价直接拼接。确需融合来源时，应在一致字段、时点和调整定义下重新核对，而不是把换源当作无缝替代。

保存原始价与adjust参数有帮助，但未来用相同参数重取仍可能因新事件或修订得到不同历史。应冻结当次原始响应、事件版本、取数时刻、SDK版本、基准说明和哈希；示例保存五口径对照快照，正式研究还需要原始OHLC、量额和完整字段契约的版本管理。

代码中的默认模式不应成为隐含研究条件。即使某版本接口默认forward，仍建议显式指定并记录版本；对齐后若仍有差异，应继续调查舍入、事件遗漏或数据错误，而不是宣布“哪家准的问题自然消失”。

##### 5. 常见问题（FAQ）

**Q：1. AKShare和同花顺的复权价不同，该信谁？**

**A：** 先取得双方明确的调整方式、锚点、事件和日期，做同口径比较。差异可能是定义也可能是错误，不能只凭来源名称先判对错，也不能未经核对断言两者都正确。

**Q：2. 不写adjust时是什么口径？**

**A：** 这套接口说明以forward为默认前复权，但默认行为仍需和实际安装SDK版本核对。研究代码直接写明adjust并记录版本，避免把隐含默认当成永久契约。

**Q：3. 怎样保存才能复现过去结果？**

**A：** 保留当次不复权输入、事件响应、调整定义与基准、软件版本和输出哈希，最好保存不可覆盖批次。只写none加一个参数、以后再重取，无法抵抗数据修订和事件变化。

##### 6. 小结

复权对照的结论必须落在共同日期和明确契约上。统一口径能排除一类差异，事件审计与版本快照则帮助定位剩余差异；两者都不能代替对数据错误的继续核验，也不能把复权价等同于真实交易与现金收益。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-12_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第85行｜爬新浪/东财接口稳定吗？会不会封 IP？（vs 正规数据 API/SDK）

标题：网页取数与行情SDK怎么选：字段契约、限频和失败审计

摘要：稳定性需要从授权、字段契约、额度、错误处理和观测记录一起评估。API Key与SDK能够提供更明确的调用边界，却不等于永不封禁、永不失败或自动拥有商用权；低频临时读取也应符合来源规则。

正文：

**一句话回答：**稳定性需要从授权、字段契约、额度、错误处理和观测记录一起评估。API Key与SDK能够提供更明确的调用边界，却不等于永不封禁、永不失败或自动拥有商用权；低频临时读取也应符合来源规则。

##### 1. 先区分页面接口、正式接口和客户端封装

页面背后的接口可能随前端变动，未经稳定性契约支持的字段和返回结构需要使用方承担维护。正式API通常有更明确的认证和额度说明，但具体服务等级、重试和错误类型必须看文档与合同，不能仅凭“SDK”三个字作保证。

| 维度 | 自行读取页面接口 | 积分或额度制接口，如Tushare | 行情SDK，如本文QuantDash示例 |
| --- | --- | --- | --- |
| 身份与权限 | 需核对来源允许的用途 | 当前凭证与权益范围 | API Key及当前账号范围 |
| 字段契约 | 页面变化可能影响结构，需监测 | 以对应文档为准 | 按SDK和服务实际契约校验 |
| 限频 | 应遵守公开规则，不以换IP绕过 | 积分、频率与接口规则需核对 | batch与universes仍受额度约束 |
| 重试 | 仅对适合重试的只读失败设计 | 按响应与客户端能力处理 | SDK内置机制也需核对范围 |
| 复权 | 需说明基准和算法 | 以具体接口定义为准 | 显式adjust及事件审计 |
| 商业使用 | 看授权，不能仅凭网页可访问 | 看数据许可和合同 | SDK或Key本身不等于转售授权 |

不能一概说个人使用就没问题、商用爬取一定违法，或正规SDK必然有SLA。实际权利、来源条款、可用范围和服务承诺需要具体确认，本文不替第三方下统一结论。

##### 2. 同一批三只股票，返回结构和异常都检查

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY经安全环境绑定，不写入日志或正文。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
qd = QuantDash()
codes = ["600519.SH","000001.SZ","300750.SZ"]
# 最大工作数是请求端并发设置，不代表服务端额度或稳定性承诺。
data = qd.klines.batch(codes,period="1d",count=120,adjust="forward",
                       to_dataframe=True,max_workers=5)
rows = []
for symbol in codes:
    try:
        frame = data.get(symbol)
        if frame is None or frame.empty:
            raise ValueError("空或缺失日线")
        d = frame[["trade_date","close"]].copy()
        d["trade_date"] = pd.to_datetime(d["trade_date"],errors="raise")
        if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
            raise ValueError("日期异常")
        d = d.sort_values("trade_date")
        d["close"] = pd.to_numeric(d["close"],errors="raise")
        if not np.isfinite(d["close"]).all() or (d["close"] <= 0).any():
            raise ValueError("价格异常")
        rows.append({"symbol":symbol,"status":"received","rows":len(d),
                     "last_date":str(d["trade_date"].iloc[-1]),
                     "last_close":float(d["close"].iloc[-1])})
    except Exception as error:
        rows.append({"symbol":symbol,"status":str(error)})
print(pd.DataFrame(rows).to_string(index=False))
# 全市场快照需先核对当前账号权限与容量，不在示例里默认调用。
# q = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
```

batch(to_dataframe=True)在这里是symbol到DataFrame的映射，不是一个大DataFrame。遍历请求代码而非只遍历返回项，可发现缺失标的；空表、重复时间和异常价格也不应被一个成功HTTP响应掩盖。示例输出received只说明结构检查通过，仍需同交易日和来源交叉验证，不能据此宣布价格准确或服务长期稳定。

max_workers=5沿用并发示例，不代表每个账号都允许该负载。实际使用可减少并发、分块和缓存，保留每次请求范围、时间、返回数与失败原因；不要为了完成全量而持续发送已被拒绝的请求。

##### 3. 重试应该有边界，失败要能解释

```python
import time

def bounded_read_retry(read_call, retryable=(TimeoutError,ConnectionError), attempts=3):
    if attempts < 1:
        raise ValueError("attempts至少为1")
    for attempt in range(attempts):
        try:
            return read_call()
        except retryable:
            if attempt+1 == attempts:
                raise
            time.sleep(min(0.5*(2**attempt),4.0))
# retryable要按实际SDK异常契约选择；这里的内建异常不是SDK类型声明。
# 对有明确Retry-After的限频响应，应先遵守该等待时间，再决定是否允许重试。
# 未确认的权限、认证和字段错误不要放入retryable。
```

这段只读重试骨架有次数上限，采用递增等待，不是对任何异常都重试。实际SDK可能包装网络错误，应用必须根据真实异常文档和返回信息选择；本文没有编造类型化异常类名或限频错误码。若SDK已内置重试，外层还需计算总时长与总尝试数，避免多层重试放大负载。

认证失败、权限不足、字段契约变化和非法参数通常需要停止并修正。若服务返回限频及Retry-After，应尊重其等待说明；若受限制，不用代理池、换身份或换IP绕过。超时也不等于服务“封IP”，应区分连接、认证、额度和数据形状问题。

##### 4. 从研究脚本走向长期运行，还缺哪些证据

临时读取成功一次不能证明定时任务可持续。应观察多个运行窗口中的成功率、响应时间、缺数、错误分类和恢复能力，明确缓存有效期、历史修订与版本回滚。klines、quotes、depth、instruments各有自己的范围，batch或universes也不保证一次调用返回全市场完整数据。

输入契约包括复权五种模式及ex_factors事件审计，但字段稳定和重试承诺仍需核对实际版本。数据商业使用、展示、再分发和转售的权利各不相同，应以明确授权处理；数据可读并不意味着所有用途都被允许。

本文没有对新浪、东财或Tushare做新稳定性测试，没有当前封禁率、时延或SLA测量，也不声称QuantDash不会因滥用、账号异常或其他原因限制访问。选择方案时把这些未知写清楚，而不是用宣传对照表代替证据。

##### 5. 常见问题（FAQ）

**Q：1. 页面取数完全不能用于研究吗？**

**A：** 不能一概而论。是否允许取决于来源规则、授权、访问方式与用途；低频临时工作也需要遵守边界，长期任务则尤其要考虑接口变动、额度、数据质量与维护成本。

**Q：2. 使用SDK就不会限制IP或账号吗？**

**A：** 没有这种保证。服务仍可能限频、限制账号或因异常流量拒绝访问。应依据真实响应和文档识别原因，减少负载、尊重等待规则，不把认证或额度错误当可无限重试的故障。

**Q：3. 批量和全市场是否有固定免费额度？**

**A：** 具体标的、历史深度、频率及商业许可以当前账号和官方说明为准。本文不使用历史套餐名称、固定免费数量或升级建议，API Key也不自动赋予商用转售权。

##### 6. 小结

选择数据路径的重点是可解释的契约和失败处理。把授权、额度、结构校验、覆盖审计与有限重试纳入同一流程，才能区分一次研究成功与长期可用；SDK是工程入口，不能替代数据和服务验收。

##### 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
