# Python计算MFI资金流量指标：14日窗口、零分母与成交量口径

**一句话回答：**MFI先用典型价`(high + low + close) / 3`乘成交量，再按典型价相对前一天的方向分为正、负流量。14个有效方向观察的正负流量汇总后，计算`100 × 正流量 / (正流量 + 负流量)`；只有正流量时为100，只有负流量时为0，两者都为0则保留不可定义，而不是强行填成中性。

## 1. 为什么说它像“带成交量的RSI”

RSI主要根据价格变化构造强弱比，MFI则让成交量参与典型价涨跌的权重。它可以作为量价动能观察，但“资金流量”是指标名称，`典型价×成交量`并不等于真实净买入资金，也不能识别主力账户或订单的买卖归属。

当典型价上涨时，这一天的全部名义流量被记入正侧；下跌时记入负侧；与前一天相同则两侧都不计入。它比较的是典型价方向，不是直接用今日收盘减昨日收盘，也不是按涨跌金额加权，因此与RSI出现差异很正常，不能仅凭背离就断言“上涨没有量”。

经典窗口是14日，也可研究9日或21日。短窗口通常变化更快，长窗口较平滑；这只是参数响应特性，不保证预测效果。80和20是常见观察阈值，不是自动买卖条件。

## 2. 准备环境并获取带成交量的日线

```bash
python -m pip install quantdash pandas numpy
# 通过环境安全提供 QUANTDASH_API_KEY，不在输出中打印。
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
df = qd.klines.get("600519.SH", period="1d", count=120,
                   adjust="forward", to_dataframe=True)
```

下面使用前复权HLC以减少公司行动导致的机械价格断点，但不能把“前复权价×成交量”直接称为真实成交金额。复权价格和成交量的调整定义需要核实，不同市场或数据版本可能不同；MFI本身也不要求`amount`字段。港股、美股是否有成交额，应检查实际返回，不能一概宣称恒为0。

| 字段或参数 | 含义 | 本文约定 |
| --- | --- | --- |
| high、low、close | 同一口径最高、最低、收盘价 | 正且有限，收盘位于高低区间 |
| volume | 成交量 | 非负且有限，明确单位与调整方式 |
| trade_date | 观察日期 | 排序、去歧义，重复日期报错 |
| tp | 典型价 | `(high+low+close)/3` |
| raw_flow | 方向分类前的名义流量 | `tp*volume`，并非真实净流入 |
| n | 有效方向窗口 | 默认14，可对照9/21 |
| MFI | 正流量占正负合计的百分比 | 可定义时范围0至100 |

## 3. 完整实现：预热、平盘和边界都显式处理

```python
def prepare_hlcv(data):
    fields = ["trade_date", "high", "low", "close", "volume"]
    missing = [c for c in fields if c not in data]
    if missing:
        raise ValueError(f"缺字段: {missing}")
    out = data[fields].copy()
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    out = out.sort_values("trade_date").reset_index(drop=True)
    if out["trade_date"].isna().any() or out["trade_date"].duplicated().any():
        raise ValueError("日期缺失或重复")
    for c in fields[1:]:
        out[c] = pd.to_numeric(out[c], errors="coerce")
    if not np.isfinite(out[fields[1:]].to_numpy()).all():
        raise ValueError("价格/成交量包含缺失或非有限值")
    if ((out[["high", "low", "close"]] <= 0).any().any()
            or (out["volume"] < 0).any()
            or (out["high"] < out["low"]).any()
            or (out["close"] < out["low"]).any()
            or (out["close"] > out["high"]).any()):
        raise ValueError("HLC范围或成交量不合法")
    return out


def mfi(data, n=14):
    if not isinstance(n, int) or n < 1:
        raise ValueError("n须为正整数")
    clean = prepare_hlcv(data)
    tp = (clean["high"] + clean["low"] + clean["close"]) / 3.0
    flow = tp * clean["volume"]
    if not np.isfinite(flow).all():
        raise ValueError("名义流量计算溢出")
    direction = tp.diff()
    positive = flow.where(direction > 0, 0.0).where(direction.notna())
    negative = flow.where(direction < 0, 0.0).where(direction.notna())
    pos_sum = positive.rolling(n, min_periods=n).sum()
    neg_sum = negative.rolling(n, min_periods=n).sum()
    total = pos_sum + neg_sum
    # 代数上等价于100-100/(1+正/负)，但无需先对负流量做除法。
    clean["mfi"] = 100 * pos_sum / total.where(total > 0)
    clean["positive_flow_sum"] = pos_sum
    clean["negative_flow_sum"] = neg_sum
    return clean

result = mfi(df, 14)
print(result[["trade_date", "close", "mfi"]].tail(3).to_string(index=False))
```

第一行没有前一天典型价，方向未知，不能把它当作已知的“零流量日”参与完整窗口。默认14日需要至少15根有效日线才出现第一个完整方向窗口；120根是示例取数长度，不是任何标的都能返回120个有效交易观察的保证。缺日与停牌还可能让“14条观察”不同于预期的14个市场交易日。

平盘日的方向已知且为零，所以正负流量都记0；第一天的方向未知，所以保持NaN。这两种情况不能混为一谈。对于缺失数据，代码选择报错，避免把缺行情误当作平盘或零成交；是否补全交易日要由研究者另行定义。

| 完整窗口的正流量 | 负流量 | 输出 |
| --- | --- | --- |
| 大于0 | 大于0 | 正常计算0至100之间的占比 |
| 大于0 | 等于0 | 100 |
| 等于0 | 大于0 | 0 |
| 等于0 | 等于0 | NaN，不可定义 |
| 观察不足 | 观察不足 | NaN，尚未预热 |

将负流量0直接替换成NaN再算正负比，会把“只有正流量”的窗口也错误抹成NaN。用正侧除以两侧总和能保留这个合法边界，但不应把双方都为0的停滞窗口填50，除非明确采用另一种指标约定。

## 4. 输出状态时保留不可判断分支

```python
def mfi_state(symbol, count=120, n=14):
    raw = qd.klines.get(symbol, period="1d", count=count,
                        adjust="forward", to_dataframe=True)
    values = mfi(raw, n)
    if values.empty:
        return {"symbol": symbol, "mfi": None, "zone": "无数据"}
    last = values.iloc[-1]
    value = last["mfi"]
    if pd.isna(value):
        zone = "不可判断：预热不足或正负流量均为0"
        number = None
    else:
        zone = "超买观察区(>80)" if value > 80 else (
            "超卖观察区(<20)" if value < 20 else "中性区")
        number = round(float(value), 1)
    return {"symbol": symbol, "trade_date": str(last["trade_date"].date()),
            "mfi": number, "zone": zone}

for symbol in ["600519.SH", "000001.SZ"]:
    print(mfi_state(symbol))
```

边界80、20按此定义归中性区，若改为包含边界，需要在说明和代码中同时调整。盘中日线可能尚未结束，MFI会跟着价格、成交量变化；研究收盘信号时应先核实最后一根是否已完成，不能只看本地时间。

历史演示曾记录600519.SH约38.0、000001.SZ约57.7，都在中性区。这两个数字仅保留为历史阅读例子，没有对应本轮重新查询的日期和数据，不是当前MFI，也不作为此版本代码的验收输出。本文未运行联网计算。

## 5. 本地边界检查示例与使用限制

下面是读者可自行执行的构造样本：单调上涨且成交量非零，完整窗口应为100；单调下跌为0；典型价完全不变且两侧没有流量则不可定义。它们检查公式约定，不验证真实行情、预测力或客户端安装情况。

```python
def synthetic(prices):
    p = np.asarray(prices, dtype=float)
    return pd.DataFrame({"trade_date": pd.date_range("2020-01-01", periods=len(p)),
                         "high": p + 0.1, "low": p - 0.1,
                         "close": p, "volume": np.ones(len(p)) * 100})

assert mfi(synthetic(np.arange(10, 30)), 14)["mfi"].iloc[-1] == 100
assert mfi(synthetic(np.arange(30, 10, -1)), 14)["mfi"].iloc[-1] == 0
assert pd.isna(mfi(synthetic(np.ones(20) * 10), 14)["mfi"].iloc[-1])
```

成交量权重大的一天会更明显影响窗口汇总，但不能简单说“放量时所有情况下都反应更剧烈”。如果近期流量极少，少量新成交也可能大幅改变正负占比，应结合成交量、可用成交额、交易活跃度和价格趋势观察。成交量单位若整段统一乘常数，比例会抵消；价格复权因子随时间变化则可能改变方向及流量权重。

强趋势里MFI可以持续在80以上，低于20也不保证马上反弹。指标没有资金账户归因，更不包含费用、滑点、可成交性和交易规则，不应被单独当成策略回测或买卖指令。

## 6. 常见问题（FAQ）

**Q：1. MFI与RSI应该选哪一个？**

**A：** 关注纯价格动能可以先看RSI；需要成交量参与权重时可同时观察MFI。两者的价格输入和计算形式不同，差异本身不构成交易结论，应回到具体量价路径解释。

**Q：2. MFI常用多长窗口？**

**A：** 14日是常见选择，9日或21日可以做灵敏度对照。要有足够有效方向观察并明确平盘约定，不宜在少量样本中挑出一个表现最好的参数就当成稳定规律。

**Q：3. 为什么与行情软件相差一点？**

**A：** 检查HLC与成交量口径、复权方式、窗口边界、第一行方向处理、平盘归类，以及正负都为0时的约定。统一这些条件后再逐行比较；仅说双方用了前复权还不足以保证一致。

**Q：4. 运行需要付费吗？**

**A：** QuantDash当前账号能读取哪些标的、历史长度和调用范围，应按官方说明及实际响应确认。先小范围核对字段与权限，本文不保证固定免费额度或某个套餐可以完成任意批量任务。

## 7. 小结

MFI的核心是典型价方向下的成交量加权比例。完整实现不仅要有14日公式，还要把第一条未知方向、平盘、单边流量和双方零流量分别处理。保留日期和不可定义状态，再结合价格与流动性解释，比只输出一个“超买/超卖”标签更可靠。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
