# Python获取A股指数行情：沪深300代码、日线快照与相对强弱对齐

**一句话回答：**可通过同一套`klines.get`和`quotes.get`查询已支持的指数标的，例如沪深300为`000300.SH`。需要区分指数点位与股票价格、不同代码别名的实际支持情况，以及个股和指数的共同观察日期；相对强弱线是归一化价格比值，不是扣费后的策略收益。

## 1. 先确认指数标识，避免同数字代码混用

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

## 2. 获取沪深300历史日线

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

## 3. 指数实时快照与单位核对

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

## 4. 个股与沪深300建立共同日期样本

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

## 5. 沪深300的两个代码怎么使用

`000300.SH`和`399300.SZ`常作为同一沪深300指数的行情标识，但数据服务是否同时支持、字段时间是否一致，应从实际响应及定义确认。不能因为理论上对应同一指数，就承诺任何时点返回点位绝对相同；一个缓存陈旧也会造成差异。

比较基准时，应说明用的是哪条价格指数或全收益序列。个股前复权价格与价格指数的分红处理可能不完全可比，严谨的总回报研究需要统一处理。中证500、沪深300、创业板指可反映不同范围与风格，但最终基准选择仍应服从策略定义，而不是按最近谁表现弱来挑选。

## 6. 常见问题（FAQ）

**Q：1. 上证指数和000001.SZ为什么不同？**

**A：** 本文上证指数使用000001.SH，000001.SZ是平安银行。代码后缀参与标的身份识别，不能因为数字部分相同就互换。

**Q：2. 沪深300选000300.SH还是399300.SZ？**

**A：** 可先使用资料中的000300.SH，并核对服务是否支持另一个行情标识。若交叉验证，应对齐报价日期、时刻及指数类型，不把不同步数据的差异误当指数不同。

**Q：3. 指数需要另一套特殊接口吗？**

**A：** 对支持的指数标的，调用形式仍是klines.get与quotes.get，换成完整指数代码即可。支持范围、字段含义和权限仍需实际核对，并非所有股票字段都能无条件套用。

**Q：4. 查询指数要付费吗？**

**A：** 标的、周期、历史深度与快照权限以当前QuantDash账号及官方说明为准。本文不承诺固定免费数量、套餐门槛或某个别名永远可用。

## 7. 小结

指数取数首先是标的身份问题，其次才是接口调用。明确代码后缀、点位与价格、价格指数与总回报序列，再保存共同日期和样本缺口，相对表现与基准研究才有清楚的解释基础。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
