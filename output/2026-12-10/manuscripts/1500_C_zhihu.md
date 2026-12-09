# 高开3%以后还在涨吗？用Python把跳空、现价和缺口回补分开看

**一句话回答：**今日高开或低开可以用“开盘价÷前收参考价−1”筛出，再对照现价是否超过开盘。这个结果说明价格位置，并不证明资金方向、缺口一定回补或可以买到；最容易出错的地方其实是快照日期、价格口径和开盘前的无效报价。

## 1. 为什么只看高开榜还不够

设某股票前收参考价10元、开盘10.4元，它高开4%。如果之后现价10.2元，仍比前收高2%，却比开盘低：它可以同时是“今天上涨”和“高开后回落到开盘以下”。把这两个参照点分开，才不会看到正涨幅就误称开盘后继续走强。

这只是便于理解的算术例子，不是真实个股的当天结果。另一个需要区分的概念是图表上的完整缺口：今天最低价仍高于昨天最高价，才符合一种常用的向上缺口定义；开盘高于前收并不意味着这两个价格区间没有重叠。

| 要回答的问题 | 所需数据 | 今天的快照能否独立回答 |
| --- | --- | --- |
| 开盘偏离前收多少 | open、prev_close | 确认交易日和口径后可以 |
| 此刻高于还是低于开盘 | last_price、open | 当前价有效时可以 |
| 盘中是否曾冲高再回落 | 分时轨迹或额外高低价 | 仅开盘与现价不足 |
| 未来多久回补缺口 | 后续历史与回补定义 | 不可以 |

## 2. 用同一个快照建立可比价格表

```bash
python -m pip install quantdash pandas numpy
# 使用安全配置的 QUANTDASH_API_KEY，勿写入分享文件。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np

qd = QuantDash()
snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print([name for name in ["symbol", "open", "prev_close", "last_price"]
       if name in snapshot.columns])
```

拿到表还要先核实它对应哪一天、是否已经开盘、股票是否有有效交易。开盘前读到的可能是上一交易日行情，停牌记录也可能沿用旧值。下列程序不臆造时间戳字段，所以目标交易日和交易状态需要结合实际返回说明确认，不能用代码运行的电脑日期代替行情日期。

`prev_close`是报价体系给出的前收参考价，除权除息日可能有调整含义。自己拿未复权历史收盘，或把前复权日线价格和实时开盘相拼，反而可能改变分母口径。先理解这个字段，再决定是否需要历史校验；不能笼统说所有场景都不需要核对前收。

## 3. 把异常数据单独列出来

```python
def opening_gaps(raw):
    needed = ["symbol", "open", "prev_close"]
    missing = [field for field in needed if field not in raw]
    if missing:
        raise ValueError(f"快照缺字段: {missing}")
    frame = raw.copy()
    if frame["symbol"].isna().any() or frame["symbol"].duplicated().any():
        raise ValueError("标的缺失或重复，不能直接合并成扫描结果")
    for field in ["open", "prev_close"]:
        frame[field] = pd.to_numeric(frame[field], errors="coerce")
    good = (np.isfinite(frame["open"]) & np.isfinite(frame["prev_close"])
            & frame["open"].gt(0) & frame["prev_close"].gt(0))
    invalid = frame.loc[~good, needed].copy()
    valid = frame.loc[good].copy()
    valid["opening_pct"] = (valid["open"] - valid["prev_close"]) / valid["prev_close"] * 100
    if "ext.name" not in valid:
        valid["ext.name"] = ""
    return valid, invalid

prices, invalid_prices = opening_gaps(snapshot)
print("有效价格:", len(prices), "无效价格:", len(invalid_prices))
print(invalid_prices.head(5).to_string(index=False))
```

如果只排除前收为0，却保留开盘0元，就会制造出大量“低开100%”。新股首日、停牌和复牌情况需要分别判断，不能把错误价格当成极端事件研究。名称只是展示信息，缺名称可以留空；缺标的或缺关键价格则不能继续假装数据齐全。

## 4. 先做3%双向筛选，再观察高开股票

```python
threshold = 3.0
if not np.isfinite(threshold) or threshold <= 0:
    raise ValueError("threshold需要为正的百分数")
up = prices.loc[prices["opening_pct"] >= threshold].copy()
down = prices.loc[prices["opening_pct"] <= -threshold].copy()
up = up.sort_values("opening_pct", ascending=False)
down = down.sort_values("opening_pct")
view = ["symbol", "ext.name", "open", "prev_close", "opening_pct"]
print("高开数量:", len(up))
print(up[view].head(5).to_string(index=False))
print("低开数量:", len(down))
print(down[view].head(5).to_string(index=False))
```

这里的3.0是3%，不能填0.03。若要检查至少5%的开盘偏离，可以改阈值，但不同板块的涨跌幅制度与风险状态不同，绝对5%并不总是同等强度。条件使用大于等于与小于等于，恰好落在边界的记录也会计入，展示舍入不应影响筛选。

下面将高开股票分成现价高于、低于、等于开盘三类，缺现价则保留“不可判断”。

```python
if "last_price" not in up:
    print("无当前价字段，不能判断开盘后的价格位置")
else:
    up["last_price"] = pd.to_numeric(up["last_price"], errors="coerce")
    valid_last = np.isfinite(up["last_price"]) & up["last_price"].gt(0)
    up["position"] = "不可判断"
    up.loc[valid_last & up["last_price"].gt(up["open"]), "position"] = "高于开盘"
    up.loc[valid_last & up["last_price"].lt(up["open"]), "position"] = "低于开盘"
    up.loc[valid_last & up["last_price"].eq(up["open"]), "position"] = "等于开盘"
    up["current_pct"] = np.nan
    up.loc[valid_last, "current_pct"] = (
        up.loc[valid_last, "last_price"] / up.loc[valid_last, "prev_close"] - 1) * 100
    print(up["position"].value_counts().to_string())
    print(up[view + ["last_price", "current_pct", "position"]].head(5).to_string(index=False))
```

当分母都用相同的正前收时，`current_pct > opening_pct`等价于现价高于开盘。如果实际响应提供小数形式的`ext.change_pct`，可乘100转换后比较；先确认单位与参考价一致，避免把0.04和4直接比较。直接用现价和开盘比较能减少这一步单位混淆。

```python
if "ext.change_pct" in prices:
    percent_from_snapshot = pd.to_numeric(prices["ext.change_pct"], errors="coerce") * 100
    print(percent_from_snapshot.head(3))
```

## 5. 这张表适合盯盘，不适合替代证据

高开可能伴随隔夜利好或情绪变化，也可能来自除权口径、流动性和其他机制。仅凭当前价格位置无法断言“资金继续抢”或识别真实净流入。盘后最新价通常对应收盘附近的观察，而盘中结果会继续变化，保存观察时点和原始快照很有必要。

一字涨停尤其需要谨慎：即使榜单排名第一，也可能没有可获得的卖盘。盘口和量能分析不能保证成交。缺口是否回补同样需要定义统计样本、回补基准和观察期限，不能把没有限定的“常回补”当成交易胜率。

全市场接口的权限、覆盖范围与额度取决于实际账号。如果返回部分市场，就只能报告已返回范围内的结果。本教程没有运行当天行情扫描，没有给出今日真实命中数，也没有任何下单步骤。

## 6. 常见问题（FAQ）

**Q：1. 开盘跳空的百分比如何计算？**

**A：** 用开盘减前收参考价，再除以前收参考价、乘100。价格必须有效且参照口径一致；没有可比前收的标的不应计算出一个看似精确的结果。

**Q：2. 为什么还需要另外做历史缺口分析？**

**A：** 实时扫描关注“此时有哪些开盘偏离”。历史分析关注“形成后发生了什么”，涉及回补定义、等待天数、尚未回补的样本以及退市和缺失数据，是另一组统计问题。

**Q：3. 只关注某板块或自选股怎么办？**

**A：** 先准备明确的标的清单，通过`symbols`查询这个清单，不再同时使用全市场参数。例如：

```python
selected = qd.quotes.get(symbols=["600519.SH", "000001.SZ"], to_dataframe=True)
selected_prices, selected_invalid = opening_gaps(selected)
print(selected_prices[view].to_string(index=False))
```

**Q：4. 是否必须购买套餐才能使用？**

**A：** 应查看当前QuantDash账号的接口授权、标的范围与额度。少量测试是否可用、全市场是否允许，都以实际服务说明和响应为准，不能靠教程中的历史套餐名称判断。

## 7. 小结

先问快照是不是目标交易日，再问开盘和前收是否可比，最后才用阈值找高开、低开。多加一列现价相对开盘的位置，就能避免把“仍然上涨”误当成“开盘后继续涨”；至于真实缺口、回补概率和交易可行性，需要另外的证据。

## 8. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
