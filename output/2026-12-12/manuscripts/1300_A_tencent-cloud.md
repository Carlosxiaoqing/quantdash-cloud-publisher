# Python画蜡烛图：mplfinance的时间索引、均线与成交量

**一句话回答：**把日线整理成按时间递增的DatetimeIndex和标准Open/High/Low/Close/Volume列，再交给mplfinance.plot，就能输出带均线、成交量的蜡烛图。绘图前应先检查重复时间、空表、价格关系及复权口径。

## 1. 为什么图画不出来，或画出来却有误导

手写矩形和影线并不是必需工作，mplfinance已经提供蜡烛图渲染。常见问题发生在输入：日期仍是普通列、数字读成字符串、时间乱序，或拼入重复日线。另一个问题是把公司行动引起的报价断点当成普通跳空。绘图库不会替你验证这些业务含义。

日线示例使用前复权来观察较连贯的历史价格，但不是所有研究都应“一律前复权”。若要看真实历史报价，应使用适合目标的口径，并解释公司行动。成交量字段保持其数据定义，不能因为价格做了复权就自行缩放成交量。

## 2. 安装依赖，读取60根并建立规范表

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

## 3. 先输出基础图，再加附加面板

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

## 4. 服务器、字体、分钟线与密度选择

无显示环境通常选非交互后端并保存文件；本地桌面可使用交互后端，去掉savefig后显示窗口。后端应在导入绘图模块前确定，不能先导入再期望所有环境都可靠切换。中文字体必须真实安装，配置一个不存在的字体名称不会解决方块字。

60至250根日线一般便于查看，几百上千根同挤一图可能难以分辨实体；可调整图宽或采用明确聚合后的周/月周期。周线、月线的最后一根也可能未完成，不应和完整周期混用。分钟K线需使用真实日期时间字段和正确时区，只有日期会让同一天的所有分钟成为重复键。

## 5. 常见问题（FAQ）

**Q：1. Expect data.index as DatetimeIndex如何处理？**

**A：** 检查传给plot的最终对象是否真的以时间索引组织。对时间列用pd.to_datetime并set_index，同时排序、核对缺失和重复，而不是只把列名改成date。

**Q：2. 能用同样方法画分钟蜡烛吗？**

**A：** 可以将SDK实际返回的分钟OHLCV转换为相同结构。intraday等入口的参数按当前SDK说明核对；分钟时间列必须含时分和明确时区，不能照搬日线trade_date当唯一键。

**Q：3. 如何叠加MACD或RSI？**

**A：** 先计算指标并使索引与价格一致，再通过make_addplot及panel选择位置，传入plot的addplot。本例给出MACD线，RSI也用已计算的序列接入；绘制线条并不能验证交易效果。

**Q：4. 数据读取是否有固定的免费额度？**

**A：** 这里不假定套餐或数量。单股历史、批量范围和分钟深度都以当前账号权限及官方说明为准，绘图依赖本身与数据权限是两件事。

## 6. 小结

画图流程应当从可验证的数据表开始：唯一时间键、统一价格口径和数值检查，比样式更先决定图是否可信。基础蜡烛、均线、成交量和附图都可由同一索引驱动；输出文件和视觉效果仍须在实际运行环境另行验证。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
