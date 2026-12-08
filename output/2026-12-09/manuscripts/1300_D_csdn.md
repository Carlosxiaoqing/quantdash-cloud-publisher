# 从baostock迁移行情代码：会话、证券代码、复权和类型逐项对照

**一句话回答：** 可将baostock的历史K线链路映射到QuantDash的klines.get，减少逐行读取和部分字段适配；迁移仍需处理sh./sz.前缀、日期窗口、数值单位和复权差异，快照、五档及多市场应作为单独能力验收，而不是改完包名就算完成。

## 1. 先明确为什么需要迁移

如果现有任务只是A股历史日线研究，且数据质量和使用条件满足要求，没有必要仅为换工具而迁移。baostock的登录、历史查询和复权因子链路有自己的使用场景，不应被简单描述为过时或不可靠。

需要增加行情快照、盘口、整池访问或其他市场时，可以评估另一套契约。这里讨论QuantDash的K线、快照、盘口与元数据接口，不据此承诺完整财务和另类数据覆盖，也不把调用简短等同于没有访问权限要求。

本文保留2024年baostock前复权日线与250根QuantDash前复权示例，并列出分钟线和复权参数映射；所有代码均未实际运行。

## 2. 迁移清单先于代码替换

| 需求 | baostock常用写法 | QuantDash示例 | 需额外核验 |
| --- | --- | --- | --- |
| 会话 | `bs.login()/bs.logout()` | `QuantDash()` | 无需这组会话函数，但仍需Key和授权 |
| 历史K线 | `query_history_k_data_plus` | `klines.get` | 日期窗口和字段语义 |
| 前后复权 | `adjustflag` | `adjust` | 因子、锚点与数据版本 |
| 分钟线 | `frequency="5"/"15"/"30"/"60"` | `period="5m"/"15m"/"30m"/"60m"` | 支持范围与回溯深度 |
| 实时快照 | 不从历史查询推定实时能力 | `quotes.get` | 数据年龄及实际访问条件 |
| 五档盘口 | 按当前接口范围确认 | `depth.get` | 档位、数量和时间含义 |
| 全A快照 | 不把逐股历史遍历当实时整池 | `universes="CN_Stock"` | 整池授权和完整性 |
| 美股/港股 | 对具体工具现行覆盖核实 | `AAPL.US / 00700.HK` | 市场字段、单位和日历 |

将常见历史定位写清楚，比对第三方所有现行功能作绝对否定更稳妥。迁移的价值应由真实需求与验收结果决定。

## 3. 完整保留baostock查询与退出流程

```bash
python -m pip install baostock quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
import baostock as bs
import pandas as pd

login_result = bs.login()
if login_result.error_code != "0":
    raise RuntimeError("baostock登录未成功，停止查询")
try:
    response = bs.query_history_k_data_plus(
        "sh.600519", "date,code,open,high,low,close,volume,amount",
        start_date="2024-01-01", end_date="2024-12-31",
        frequency="d", adjustflag="2",
    )
    if response.error_code != "0":
        raise RuntimeError("历史查询未成功，请记录脱敏错误并核对条件")
    rows = []
    while response.error_code == "0" and response.next():
        rows.append(response.get_row_data())
    if response.error_code != "0":
        raise RuntimeError("逐行读取时发生错误，不把部分结果当完整历史")
    old = pd.DataFrame(rows, columns=response.fields)
    if old.empty:
        raise ValueError("指定历史范围无记录")
    for field in ["open", "high", "low", "close", "volume", "amount"]:
        old[field] = pd.to_numeric(old[field], errors="raise")
    print(old[["date", "code", "close"]].tail().to_string(index=False))
finally:
    bs.logout()
```

返回字段需要按实际字符串内容转换，空白或异常值不能直接当作0。先检查查询错误，再进入next循环；使用短路 `and`，避免在错误条件下仍然求值读取操作。finally保证查询或类型转换失败后也结束这次登录会话。

## 4. 替换为明确的日线契约

```python
from quantdash import QuantDash

qd = QuantDash()
new = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
fields = {"symbol", "trade_date", "open", "high", "low", "close", "volume", "amount"}
if new is None or new.empty or not fields.issubset(new.columns):
    raise ValueError("新的行情结果未满足字段契约")
new = new.sort_values("trade_date").reset_index(drop=True)
for field in ["open", "high", "low", "close", "volume", "amount"]:
    if not pd.api.types.is_numeric_dtype(new[field]):
        raise TypeError("字段类型与数值契约不符：" + field)
print(new[["symbol", "trade_date", "close"]].tail().to_string(index=False))
```

这段取数没有调用baostock式login/logout，但凭证、权限与错误处理仍存在。带类型DataFrame可以减少重复转换，不应取消空值、单位和范围检查。

前一段指定2024-01-01至2024-12-31，后一段请求最近250根，两段不是相同时间区间。比较时必须先对齐证券与共同交易日，再解释复权或字段差异，不能直接比较最后一行或同一行号。

## 5. 前缀、周期与复权分别映射

```python
import re


def convert_code(code):
    match = re.fullmatch(r"(sh|sz)\.(\d{6})", code.lower())
    if match is None:
        raise ValueError("仅演示已确认的sh./sz.六位A股代码，不猜其他市场")
    exchange, number = match.groups()
    return number + "." + exchange.upper()


print(convert_code("sh.600519"))
print(convert_code("sz.000001"))
metadata = qd.instruments.get(symbols=["600519.SH", "000001.SZ"], to_dataframe=True)
```

转换规则只处理明确的格式，不能验证证券确实存在。需要结合元数据确认身份与交易所；北交所、指数或其他证券类型不能无条件套用这段映射。统一后缀减少一部分转换，却没有让跨市场日历与单位自动相同。

| baostock adjustflag | 含义 | QuantDash adjust |
| --- | --- | --- |
| `"3"` | 不复权 | `"none"` |
| `"2"` | 前复权 | `"forward"` |
| `"1"` | 后复权 | `"backward"` |

此外，所述SDK还有 `forward_additive/backward_additive`加法调整，与三种基本取值构成五种方式。价格差与收益比例研究可能需要不同口径，不能仅因名称相近就强行逐值相等。

分钟周期的对应形式为5→5m、15→15m、30→30m、60→60m。频率和复权参数是两个独立维度，实际覆盖与历史深度仍需核验；不能把日线窗口的能力直接外推到分钟线。

## 6. 新增快照、盘口和整池时分步验证

```python
single = qd.quotes.get(symbols="600519.SH", to_dataframe=True)
book = qd.depth.get("600519.SH")
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
us_daily = qd.klines.get("AAPL.US", period="1d", count=120,
                         adjust="forward", to_dataframe=True)
hk_daily = qd.klines.get("00700.HK", period="1d", count=120,
                         adjust="forward", to_dataframe=True)
```

这些调用是按需独立示例，不应一次开启所有未获准能力。quotes使用关键字参数，symbols与universes互斥；盘口的五档结构不等于逐笔。历史约3秒刷新不作为当前承诺，整池一行调用也不保证样本完整或更新时间一致。

跨源迁移还应核对成交量、成交额单位，保留复权因子或相关数据快照。SDK提供调整方式或除权因子能力，并不意味着只凭一个因子列就能自行重建全部公司行为处理；具体因子接口不在这里猜测。

## 7. 常见问题 FAQ

**Q：1. 历史日线已经够用，还有必要迁吗？**

**A：** 应看新增需求。现有工具满足A股历史研究时可以保留；需要快照、盘口或多市场时，再对相应接口作最小验证，而不是先整体替换再发现缺项。

**Q：2. sh./sz.怎样转换最可靠？**

**A：** 明确的sh.600519、sz.000001可变为600519.SH、000001.SZ，但字符串转换不证明标的身份。对超出映射范围的代码应停止并查元数据，不通过猜前缀批量扩张。

**Q：3. 两边复权为什么可能对不上？**

**A：** 日期窗口、因子定义、锚点或修订都可能不同。先对齐输入再检查差异，最终保持下游使用同一口径、同一版本，并留存可复现数据。

## 8. 小结

迁移不是删除login/logout后就结束。把证券、周期、日期窗口、复权和数值契约逐一映射，再对新增能力独立验收，才能知道哪些维护工作确实减少了，哪些仍然必须保留。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
