# A股历史分钟线与当日分时：period、intraday和时间核对

**一句话回答：**历史分钟K线使用klines.get并显式指定1m、5m等period；当日分时使用klines.intraday，多只使用intraday_batch。接口选对后仍需核对真实时间范围、原始价口径、空表与未完成K线，不能用固定根数推断一个交易日完整。

## 1. 历史窗口与当天走势要分开

最近48根5分钟K线和某一天的全部分时不是同一请求。48×5等于240个标称分钟，但返回可能跨日期、包含特殊交易时段或有缺数，不保证恰好覆盖完整最近一天。当日分时语义聚焦当日，不能用来查询任意过去日期；非交易日、缓存和更新策略仍需检查实际返回日期。

| period或入口 | 用途与边界 |
| --- | --- |
| 1m | 分钟级研究，体量大，检查完成状态 |
| 5m/15m/30m | 明确聚合周期的分钟K线 |
| 60m | 小时级观察，端点按市场与服务定义 |
| 1d/1w/1M/1Q/1Y | 日、周、月、季、年；m和M不可混淆 |
| intraday | 当日分时窗口 |
| intraday_batch | 多代码到DataFrame的映射 |

## 2. 按时间戳整理，完整展示三个读取入口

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

## 3. 与其他来源比较时保留可验证条件

| 需求 | 本文SDK路径 | 比较其他来源时要核对 |
| --- | --- | --- |
| 历史1m至60m | klines.get(period=...) | AkShare、Baostock等具体接口支持周期和保留深度，不按产品名一概判断 |
| 当日分时 | intraday | 是累计当日还是历史窗口、延迟和更新时点 |
| 多只读取 | intraday_batch | 返回字典、容量、失败与覆盖范围 |
| 港美分钟 | 同一SDK的对应市场能力 | 时区、交易日、字段可用性及账号权限 |

这里没有新做跨源稳定性或延迟测试，不使用“免费接口一定不稳”“某库必然实时”等结论。选型应基于具体入口与当前契约，而不是把所有分钟数据当作一种相同商品。

## 4. 复权、体量与成交额限制

本例历史请求明确adjust="none"，intraday不凭空增加未提供的adjust参数。原始价格跨公司行动时可能产生机械跳变；做跨日分钟研究应使用经确认的调整规则或拆分事件段，不能直接拿事件因子随意累乘。当天没有价格调整事件，也不代表所有数据问题自动消失。

常见“约240多根一分钟”只是交易时段量级，集合竞价、端点、缺数和接口定义都会影响数量。count或已有start_time/end_time范围可用于控制体量，历史深度以账号当前可用范围为准，不把count大就等同历史更完整。

A股分钟amount可用于成交额研究，但必须核对单位；港美日线amount曾出现为0的材料限制，不能把0当真实零成交，也不能推断所有市场所有周期都相同。字段不支持时明确记缺失，不用无依据的值填充。

## 5. 常见问题（FAQ）

**Q：1. 历史分钟线可以回溯多久？**

**A：** 由具体市场、周期、数据保留与当前账号权限决定。count控制返回观察数，不承诺固定可回溯年数；固定日期研究需另外核对首末时间、截断和缺失。

**Q：2. 分钟价格是否已经复权？**

**A：** 本文历史示例显式取none，分时入口按实际返回契约核对，不假定日线forward会自动传递到分钟。跨事件拼接须明确处理方法，不能猜测调整公式。

**Q：3. 分钟和批量读取有固定套餐要求吗？**

**A：** 访问范围、频率、历史深度及额度以当前账号与官方说明为准，不沿用旧套餐名、固定免费数量或升级建议。

## 6. 小结

分钟研究的第一步是把入口与时间语义区分清楚。明确period、完整时间戳、实际首末观察和价格口径，再逐股保存失败记录，才能让后续日内统计建立在可复核的输入上。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
