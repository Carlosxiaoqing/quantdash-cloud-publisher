# Python纸面持仓估值：缺一只股票价格，完整净值就保留未知

**一句话回答：** 缺价资产不能从完整净值中消失；可以展示已覆盖市值，但完整权益应为未知并列出缺失代码。

## 1. 求和成功不代表估值完成

持仓三只股票，当天一只没有价格。若将持仓和价格合并后直接sum，许多处理路径会跳过空值，剩下两只的市值被当成整户净值。图表突然下跌，实际上反映的是覆盖变化，而不是资产价格变化。

先定义两个指标：covered_market_value只合计有合格价格的持仓；complete_equity只有全部资产可估值时才计算。两者同时存在并不矛盾，前者帮助观察已知部分，后者防止用户把部分当成全部。不能把缺价资产记为零，因为缺失不是价值归零。

## 2. 价格来源与账本分开

以下用QuantDash批量日线作为市场价候选，显式不复权。真实调用前配置环境密钥并确认数据权限。返回字典按代码分开，每只都要选择同一目标trade_date，缺少目标日不能拿更早末行替代而不标记。

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
frames = qd.klines.batch(["600000.SH", "000001.SZ", "600519.SH"],
    period="1d", count=5, end_time=1797638400000,
    adjust="none", to_dataframe=True, max_workers=1)
for symbol, frame in frames.items():
    print(symbol, frame[["trade_date", "close"]].tail())
# 对目标日期做精确选择，不用每只股票各自最后一行冒充同日价格。
```

持仓股数、现金、交易、拆股和分红不由这次K线查询提供，需由用户自己的账本记录。这里不支持官方持仓查询或自动对账。选择不复权价格只是本例估值口径，并不自动保证股数与除权处理一致。

## 3. 让输出结构阻止错误消费

|输出|含义|允许下游用途|
|---|---|---|
|covered_market_value|可定价持仓市值之和|覆盖观察|
|complete_equity|全持仓市值加现金，缺项即None|完整日估值|
|missing|缺失或非法价格的代码|排查清单|
|status|complete/missing_price|图表与报表门禁|

不能为了画连续曲线将complete_equity填0。若下游要求收益率，应同时检查相邻两日完整性与现金流；缺一日就保留空洞，别让绘图库自动连接后误导读者。覆盖比例的分母也要谨慎：缺失资产市值未知，不能据此计算精确的市值覆盖百分比。

## 4. 完整的单日估值代码

```python
from decimal import Decimal

def value(holdings, prices, day, cash):
    covered, missing, detail = Decimal("0"), [], []
    for symbol, quantity in holdings.items():
        row = prices.get((symbol, day))
        p = None if row is None or row.get("close") is None else Decimal(str(row["close"]))
        if p is None or not p.is_finite() or p <= 0:
            missing.append(symbol)
            detail.append({"symbol": symbol, "market_value": None})
            continue
        amount = Decimal(str(quantity))*p
        covered += amount
        detail.append({"symbol": symbol, "market_value": str(amount)})
    return {"day": day, "covered_market_value": str(covered),
            "complete_equity": str(covered+Decimal(str(cash))) if not missing else None,
            "status": "complete" if not missing else "missing_price",
            "missing": sorted(missing), "detail": detail}

# 合成账本：只演示正股数、同币种、无交易的一日估值。
holdings = {"600000.SH": 100, "000001.SZ": 200, "600519.SH": 10}
prices = {(s,"2026-12-18"): {"close":p} for s,p in
          [("600000.SH",10), ("000001.SZ",20)]}
r = value(holdings, prices, "2026-12-18", cash=500)
assert r["covered_market_value"] == "5000"
assert r["complete_equity"] is None and r["missing"] == ["600519.SH"]
prices[("600519.SH", "2026-12-18")] = {"close":100}
assert value(holdings, prices, "2026-12-18",500)["complete_equity"] == "6500"
print(r)
```

三个仓位和价格全为合成数字。前两只覆盖市值是5000，第三只未知时完整权益为None；补齐同日合成价格后才得到6500。Decimal只用于本地十进制计算，不恢复上游已解析浮点的精度。示例限制为正股数、同币种、无交易的一天，调用方需预先验证股数与现金。

## 5. 多日净值需要额外的合同

若持仓发生变化，应按账本有效时刻使用对应股数，不可把今天持仓倒灌整个历史区间。现金分红、送转和费用也需要独立记录；用后复权价格乘当前股数会改变估值含义，不能随意混用。外币资产还需要同时点汇率和币种合同，本例不处理。

缺价原因可能来自查询范围、权限、缺数或其他情况，不应自动标成停牌、退市或零价值。缓存补价需要单列来源日和陈旧时长，并获得业务允许，不能静默前向填充。这里仅演示数据完整性门禁，不做真实交易账本或收益承诺。

## 6. FAQ

**Q：1. 覆盖市值还能显示吗？**

**A：** 可以，但必须标清只是已知部分，并与完整权益分列；不能把它画成账户净值。

**Q：2. 用昨日价格暂估行不行？**

**A：** 需要显式的估值政策和陈旧标记。本文不采用前填，缺目标日就保留未知。

**Q：3. 日线复权价格是否适合直接乘股数？**

**A：** 要与账本的股数调整、分红和估值目的相匹配，不能只因曲线平滑就选复权价。

## 7. 小结

让完整权益的计算依赖全部资产可定价，而不是依赖求和函数能跑完。缺价留下可观察空洞，才能区分市场变化和数据覆盖变化。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
