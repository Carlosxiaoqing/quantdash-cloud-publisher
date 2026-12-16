# 两个接口的成交量差100倍：用显式单位合同排查，而不是直接乘100

**一句话回答：** 先确认成交量、成交额、涨幅和统计区间的单位，再做规范化；100倍差异可能来自手与股，也可能来自范围或时点不同，不能仅凭倍数推断某个真实数据源用了什么单位。

## 1. 同名字段不能直接比较

`volume`与“成交量”只是名字，不能证明两侧都以股计。`amount`可能还需要确认币种和金额倍率；涨幅可能是小数`0.05`，也可能是百分数5。相同股票、相同日期还不够，盘中累计值与单根分钟量同样不是同一个统计对象。

核查顺序可以固定为：标的及市场、统计窗口、行情时间、量的单位、金额币种和单位、是否存在累计重置或缺值。只有这些一致后，数量级差异才适合进入数值对照。

| 输入差异 | 应核实的合同 | 不能仅凭什么下结论 |
| --- | --- | --- |
| 股与手 | 每个量单位代表多少股 | 两个数刚好差100倍 |
| 元与千元 | 金额倍率与币种 | 字段都叫amount |
| 小数与百分数 | 0.05还是5表示5% | 列名中有pct或rate |
| 累计与区间 | 当日累计还是单根K线 | 同一时刻取得数据 |
| 缺值与零 | 缺失标记、停牌、未返回 | DataFrame中存在这一列 |

## 2. 用明确参数完成单位规范化

下面所有单位参数都由你核实的合同提供，不根据供应商名称自动猜测。`volume_multiplier=100`仅表示合成例子中一单位相当于100股，不是全部市场或任一供应商的默认承诺。股票代码从读取时保留为字符串，避免丢失前导零。

```python
import math
import pandas as pd


def normalize_units(frame, *, volume_multiplier, amount_multiplier):
    for multiplier in (volume_multiplier, amount_multiplier):
        if not math.isfinite(multiplier) or multiplier <= 0:
            raise ValueError("单位倍率必须为有限正数")
    required = {"symbol", "volume", "amount", "last_price", "prev_close"}
    if not required.issubset(frame.columns):
        raise ValueError("缺少规范化字段")
    f = frame.copy()
    f["symbol"] = f["symbol"].astype("string")
    if f["symbol"].isna().any() or f["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    for c in ("volume", "amount", "last_price", "prev_close"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("数值缺失或非有限")
    if f[["volume", "amount"]].lt(0).any().any() or f["last_price"].le(0).any():
        raise ValueError("量额或价格范围不合法")
    f["volume_shares"] = f["volume"] * volume_multiplier
    f["amount_yuan"] = f["amount"] * amount_multiplier
    valid_prev = f["prev_close"].gt(0)
    f["change_fraction"] = float("nan")
    f.loc[valid_prev, "change_fraction"] = (
        f.loc[valid_prev, "last_price"] / f.loc[valid_prev, "prev_close"] - 1)
    f["average_price_check"] = float("nan")
    has_volume = f["volume_shares"].gt(0)
    f.loc[has_volume, "average_price_check"] = (
        f.loc[has_volume, "amount_yuan"] / f.loc[has_volume, "volume_shares"])
    return f
```

昨收为零时涨幅保留缺失，而非填为零涨幅。量为零时也不能计算均价；如果有成交额却无量，应输出异常待核，不能用分母1绕过问题。以元和股计算出来的价格量纲才是元/股；币种不同或量额不属于同一统计区间时，这个检查没有解释意义。

## 3. 一个会差100倍、却不代表数据错误的合成样本

```python
import pandas as pd

# 纯合成：A量单位为每单位100股，金额为元；B量为股，金额为千元
a = pd.DataFrame({"symbol": ["000001.SZ"], "volume": [1000], "amount": [1050000],
                  "last_price": [10.5], "prev_close": [10.0]})
b = pd.DataFrame({"symbol": ["000001.SZ"], "volume": [100000], "amount": [1050],
                  "last_price": [10.5], "prev_close": [10.0]})
a_std = normalize_units(a, volume_multiplier=100, amount_multiplier=1)
b_std = normalize_units(b, volume_multiplier=1, amount_multiplier=1000)
assert a_std["volume_shares"].iloc[0] == b_std["volume_shares"].iloc[0]
assert a_std["amount_yuan"].iloc[0] == b_std["amount_yuan"].iloc[0]
print(a_std[["symbol", "volume_shares", "amount_yuan", "change_fraction", "average_price_check"]])
```

归一化以后，两侧都表示10万股、105万元，量额比为10.5元/股。这些数字是人为构造，用于说明单位换算，不是对AKShare或QuantDash实际返回值的测量。

如果两侧实际不同，并且单位合同已经确认，不要继续随意调整倍率直到结果相等。下一步应检查统计区间、是否含竞价、复权对价量的处理、数据修订和重复记录，再定位第一项差异。

## 4. 代码前导零也属于数据合同

CSV读入时应给股票代码指定字符串类型，例如`pd.read_csv(path, dtype={"symbol":"string"})`。若前导零已经在上游丢失，不能简单补到六位就认为市场确定了；跨市场还存在后缀与不同位数，应依据证券元数据恢复。

字段映射也应逐列显式完成，不按列位置整体重命名。尤其是扩展字段与原生字段可能同时出现，写错映射会让数值看似合理却含义错误。单位合同最好与来源版本、端点和观察日期一起保存。

## 5. SDK列存在不等于字段已验证

QuantDash SDK 0.1.0的数据模型声明了`volume`和`amount`，但发布包的通用字段说明没有为每种端点提供可直接套用的具体单位承诺。K线DataFrame转换在原始`amount`缺失时还可能填零，因此不能看到金额列就把它当作真实成交额。

固定版本AKShare日线兼容适配器更加明确：成交量/额尚未逐字段核验，所以不输出。这种情况下，正确动作是报告所需字段不在范围，不是自行增加同名零列。快照与分钟场景需要原生入口和独立字段合同，不能从OHLC对照成功推断量额也一致。

## 6. FAQ

**Q：1. 发现刚好100倍，先统一乘100是不是最快？**

**A：** 可以把“单位可能不同”作为排查假设，但正式转换必须有端点、版本和量纲依据。否则可能掩盖累计窗口、重复或时点差异，暂时对上一个样本也没有证明力。

**Q：2. 成交额除成交量接近价格，就证明单位对了吗？**

**A：** 这是合理性检查，不能单独认证。先确认币种、区间与单位，再与同区间价格范围核对；某些错误可能偶然抵消，价格也会在区间中变化。

**Q：3. 兼容层没有量额，能否从OHLC估算后继续筛选？**

**A：** OHLC不能恢复真实成交量与金额。若策略依赖这些字段，应保留有证据的来源或另验接口，不把估算或默认值当成真实输入。

## 7. 小结

单位排查依靠明示合同，而不是看倍数猜供应商。保留代码、统计时点、原始单位与换算参数，分别处理零和缺失，再对比归一化后的量额。合成样例能够解释100倍从何而来，无法替代真实端点的单位验证。

## 8. 参考

- [SDK数据模型与发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [兼容层不输出未核实量额](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
