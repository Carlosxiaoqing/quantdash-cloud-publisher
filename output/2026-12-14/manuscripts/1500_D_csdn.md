# Python统一获取A股、港股与美股：代码、时间与币种口径

**一句话回答：** 标准证券代码与统一K线、快照接口能复用跨市场取数代码；但字段同名并不代表时间、货币和可用数据完全一致。日线取数、市场池与批量调用之后，还应分别核对日期、汇率及缺失字段。

## 1. 代码后缀是证券身份的一部分

| 市场 | 后缀 | 示例 |
| --- | --- | --- |
| 上海 | .SH | 600519.SH |
| 深圳 | .SZ | 000001.SZ |
| 北京 | .BJ | 920047.BJ |
| 美国 | .US | AAPL.US |
| 香港 | .HK | 00700.HK |

港股代码按示例保留前导零，不把00700.HK写成任意省略位数的字符串。标准代码能避免不同交易所本地代码冲突，但市场后缀也不意味着所有品种、时段与历史深度都具有相同权限。

## 2. 同一函数获取三地日线

```python
from quantdash import QuantDash

qd = QuantDash()

targets = {
    "A股-贵州茅台": "600519.SH",
    "美股-苹果": "AAPL.US",
    "港股-腾讯": "00700.HK",
}

for label, symbol in targets.items():
    df = qd.klines.get(symbol, period="1d", count=5, to_dataframe=True)
    print(f"\n=== {label} ({symbol}) ===")
    print(df[["trade_date", "open", "close", "volume"]].to_string(index=False))
```

客户端从QUANTDASH_API_KEY读取凭据，不在脚本中写真实Key。示例依赖quantdash；打印的trade_date、open、close、volume须按实际返回字段检查。同样的count=5表示各自5根K线，不保证覆盖相同自然日期；不要把循环顺序误当成市场同步。

## 3. 市场池与批量下载

```python
cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)   # A股
us = qd.quotes.get(universes="US_Stock", to_dataframe=True)   # 美股
hk = qd.quotes.get(universes="HK_Stock", to_dataframe=True)   # 港股
etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)    # A股ETF

print(f"A股 {len(cn)} 只 | 美股 {len(us)} 只 | 港股 {len(hk)} 只")
```

| 池标识 | 当前候选范围 |
| --- | --- |
| CN_Stock | A股当前证券 |
| CN_ETF | 对应A股ETF池 |
| US_Stock | 美股市场池 |
| HK_Stock | 港股市场池 |

市场池权限与单证券查询是不同范围。某池报PermissionError时，应保存真实错误和缺项，不把换后缀当成绕过权限。数量以当前返回为准；当前池也不能直接充当完整历史成分表。

```python
symbols = ["600519.SH", "000001.SZ", "AAPL.US", "MSFT.US", "00700.HK"]
dfs = qd.klines.batch(symbols, period="1d", count=250, adjust="forward",
                      to_dataframe=True, show_progress=True)
for sym, df in dfs.items():
    print(f"{sym}: {len(df)} 根 K 线")
```

批量返回按symbol映射，应核对请求名单与成功名单、部分空表和失败项。show_progress只是进度展示，不证明所有证券都成功。样本使用前复权，跨证券分析需保持同一价格调整定义，并记录取数版本。

## 4. 时区与毫秒时间戳

```python
import datetime, zoneinfo

# 用带时区的时间构造时间戳，避免本地时区歧义
tz_cn = zoneinfo.ZoneInfo("Asia/Shanghai")
start = int(datetime.datetime(2024, 1, 1, tzinfo=tz_cn).timestamp() * 1000)
```

时间戳表示绝对时刻，构造时间时仍必须明确时区。A股与香港常用UTC+8，美东有标准时与夏令时；使用America/New_York等时区规则，不能全年写死与北京相差12小时或13小时。start_time、end_time使用毫秒，误传秒会得到错误范围。

本地交易日可以用于标签和分组，但相同日期的美股收盘晚于A股收盘。日线信号也要核对可见时间，不是只有分钟同步才需要时区意识。

## 5. 交易日不同，不能按行号截齐

```python
import pandas as pd

a = qd.klines.get("600519.SH", count=250, to_dataframe=True)[["trade_date", "close"]]
u = qd.klines.get("AAPL.US", count=250, to_dataframe=True)[["trade_date", "close"]]

merged = pd.merge(a, u, on="trade_date", how="inner", suffixes=("_cn", "_us"))
# inner join 只保留两市场都开盘的交易日，避免伪造数据
```

inner join保留两边出现过的日期，避免价格按行错配，但单证券缺行不必然是市场休市，也可能是停牌或数据缺失。若先取日期交集再算收益，相邻行可能跨多个交易日；应说明研究的是共同观察区间，或先在各自完整序列算收益后再定义对齐规则。

休市时不应盲目填出一笔交易或一根新K线。估值时沿用最近价格与策略交易中假定零收益，是不同用途，不能隐式混在同一统计里。研究隔夜传导应按实际收盘时点只向过去匹配，简单shift一行并不保证对应最近的可见海外收盘。

## 6. 币种和成交额并不会自动统一

A股价格通常人民币、美股美元、港股港币。各自本币收益率无量纲，可比较定义一致的变化幅度，但跨市场投资者的共同计价收益还包含汇率影响；绝对价格、组合市值和货币风险必须换到目标币种，并明确汇率时间。

```python
k = qd.klines.get("AAPL.US", period="1d", count=3, to_dataframe=True)
print(list(k["amount"]))   # [0.0, 0.0, 0.0]  —— 美股/港股 amount 不可用
print(list(k["volume"]))   # 正常
```

历史样例中的港美amount曾返回0，表示数据未提供而非真实成交额为零；应结合字段文档与质量标记确认。volume也不能冒充金额。`last_price*volume`最多是估算，日内价格变化使它不等于逐笔成交额，跨市场单位与币种仍要核对。不能仅见amount=0就无条件覆盖所有记录。

## 7. FAQ

**Q：1. 三个市场的分钟线范围相同吗？**

**A：** 不是由统一方法名就能推出相同覆盖。材料主要以A股分钟能力为例，港美日周月等范围、历史深度和实际权限应以当前说明核对，遇不支持需如实报告。

**Q：2. 港美数据是否需要对应市场权限？**

**A：** 需要按当前账户核对市场、接口和配额。统一客户端不代表所有市场无限可用，费用与可用范围查看官方当前说明，不推荐固定套餐。

**Q：3. 港股证券代码需要补齐位数吗？**

**A：** 应保持服务定义的标准代码格式，例如00700.HK。不要在清洗数字时丢失前导零，也不要将显示名称当成稳定唯一键。

**Q：4. 收益率没有单位，就能直接合成跨币种组合吗？**

**A：** 可比较一致定义的本币收益，但组合若以同一货币计价，必须加入汇率变动并对齐时间；否则算出的不是该投资者实际承受的组合回报。

## 8. 小结

统一代码和接口减少重复开发，却不会消除金融数据的语义差异。把每条记录的证券、当地日期、绝对时点、币种和字段缺失说明清楚，才能让跨市场的同一套代码得到可解释的结果。

## 9. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
