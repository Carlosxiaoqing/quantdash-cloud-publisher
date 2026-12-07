# 自然语言策略落地 Python：用数据契约约束均线回测

**一句话回答：** 把自然语言变成可审查的策略代码，先固定 QuantDash 取数接口、字段和成交时点，再让 AI 实现 MA5/MA20 逻辑；“能运行”必须由本地验证确认，未来函数、费用、持仓估值和基准都需要人工复核。

## 1. 先区分三个问题：接口、时序和账本

“帮我写一个均线策略”缺少的条件很多。模型可能自行选择未安装的数据包，把 `trade_date` 写成 `date`，或者用今天收盘才知道的金叉，在今天开盘买入。即使脚本没有抛异常，第三种错误也足以让收益失真。

因此，生成前应明确数据来自哪个接口、预期列有哪些、复权方式是什么，以及信号何时产生、订单何时成交。固定接口能减少猜测，却不能保证账号有权限、网络正常或每段代码都正确。代码审查也不能只盯一个 `shift`：缺失价格、未平仓头寸、交易费用与比较区间同样影响结论。

本文使用一只股票、250 根前复权日线和两条均线演示。代码是可复用的实现示例，未在此执行取数，也没有任何实际收益报告。

## 2. 给生成器一份可核对的接口契约

安装和凭证在本地处理，不能把真实 Key 放进提示词或输出日志。

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

以下约束可以作为代码生成任务的一部分。它是文本规则，不会自动验证模型是否服从。

```text
数据入口使用 QuantDash Python SDK：
from quantdash import QuantDash
af = QuantDash()  # 从 QUANTDASH_API_KEY 读取凭证
日线调用：af.klines.get("600519.SH", period="1d", count=250,
                         adjust="forward", to_dataframe=True)
预期字段：symbol,name,timestamp,trade_date,trade_time,
          open,high,low,close,volume,amount
全市场快照：af.quotes.get(universes="CN_Stock", to_dataframe=True)
股票代码用 600519.SH、000001.SZ、北交所代码.BJ 等带市场后缀形式。
只允许历史已知数据参与信号；收盘确认后，在下一根交易日线的开盘执行。
不得用下一日价格参与选股、阈值选择或信号计算。
输出完整导入、检查、策略、基准和风险说明，不声称已经运行。
```

| 项目 | 本例固定约定 | 验收重点 |
| --- | --- | --- |
| 数据 | `af.klines.get` 日线 DataFrame | 真实字段、空结果、日期顺序 |
| 价格 | `adjust="forward"` | OHLC 同口径，不混入未复权开盘价 |
| 信号 | MA5 与 MA20 的交叉 | 每个值只使用当时已经结束的日线 |
| 成交 | 信号后一根日线开盘 | 不能把当日收盘信息用于当日开盘 |
| 标的 | `600519.SH` | 后缀和市场不能靠模型猜 |
| 扫描 | `quotes.get(universes="CN_Stock")` | 当前快照不能充当历史成分股池 |

需求可以具体写为：“读取贵州茅台近250根前复权日线，MA5上穿MA20后次日开盘买入，死叉后次日开盘卖出；输出成交记录、含未平仓估值的累计收益和同区间买入持有基准。”这里的“近250根”是返回观察窗口，并不是任意指定起止日。

## 3. 先检验日线，再计算均线

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd


def load_prices(af, symbol="600519.SH"):
    data = af.klines.get(
        symbol, period="1d", count=250,
        adjust="forward", to_dataframe=True,
    )
    need = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
    if data is None or data.empty or not need.issubset(data.columns):
        raise ValueError("日线为空或必要字段缺失")
    k = data.copy()
    k["trade_date"] = k["trade_date"].astype(str)
    k = k.sort_values("trade_date").reset_index(drop=True)
    if k["trade_date"].duplicated().any():
        raise ValueError("重复交易日期必须先核对")
    for name in ["open", "high", "low", "close"]:
        k[name] = pd.to_numeric(k[name], errors="coerce")
        if not np.isfinite(k[name]).all() or (k[name] <= 0).any():
            raise ValueError("价格缺失、非有限或非正，不自动填补")
    if (k["high"] < k["low"]).any():
        raise ValueError("最高价低于最低价")
    if len(k) < 22:
        raise ValueError("交叉判断与次日成交至少需要22根有效日线")
    k["ma5"] = k["close"].rolling(5, min_periods=5).mean()
    k["ma20"] = k["close"].rolling(20, min_periods=20).mean()
    return k
```

日期转字符串只适用于返回值保持可按字典序排序的统一日期格式；混合格式应先按接口约定解析，不能直接套用。这里遇到脏数据就停止，没有用前向填充伪造停牌日的可成交价格。

## 4. 用开盘成交、收盘估值完成一个账本

下面不依赖 `open.shift(-1)` 计算特征。循环走到交易日 `j` 的开盘时，只读取 `j-1` 和 `j-2` 已结束的均线。它与“收盘发信号、次日开盘执行”等价，可以清楚地区分可知信息和执行价格。

```python
def run_cross(k, initial_cash=100000.0, fee_rate=0.0):
    if initial_cash <= 0 or not 0 <= fee_rate < 1:
        raise ValueError("初始资金或费用率不合法")
    cash, qty = float(initial_cash), 0.0
    trades, equity = [], []
    first_j = 21  # j-2=19时，MA20首次具备完整窗口
    for j in range(first_j, len(k)):
        yesterday, before = k.iloc[j - 1], k.iloc[j - 2]
        golden = before.ma5 <= before.ma20 and yesterday.ma5 > yesterday.ma20
        death = before.ma5 >= before.ma20 and yesterday.ma5 < yesterday.ma20
        px = float(k.iloc[j]["open"])
        if qty == 0 and golden:
            qty = cash / (px * (1 + fee_rate))
            fee = qty * px * fee_rate
            cash -= qty * px + fee
            trades.append({"date": k.iloc[j].trade_date,
                           "side": "buy", "price": px, "qty": qty, "fee": fee})
        elif qty > 0 and death:
            fee = qty * px * fee_rate
            cash += qty * px - fee
            trades.append({"date": k.iloc[j].trade_date,
                           "side": "sell", "price": px, "qty": qty, "fee": fee})
            qty = 0.0
        equity.append({"date": k.iloc[j].trade_date,
                       "equity": cash + qty * float(k.iloc[j]["close"])})
    # 基准和策略从相同的第一个可执行开盘开始，期末都按收盘估值
    entry_px = float(k.iloc[first_j]["open"])
    benchmark_qty = initial_cash / (entry_px * (1 + fee_rate))
    benchmark_end = benchmark_qty * float(k.iloc[-1]["close"])
    nav = pd.DataFrame(equity)
    return {
        "return": float(nav.equity.iloc[-1] / initial_cash - 1),
        "buy_hold_return": float(benchmark_end / initial_cash - 1),
        "closed_trades": sum(t["side"] == "sell" for t in trades),
        "open_position": bool(qty > 0),
        "trades": pd.DataFrame(trades),
        "equity": nav,
    }


if __name__ == "__main__":
    af = QuantDash()
    prices = load_prices(af)
    result = run_cross(prices, fee_rate=0.0)
    print("已平仓交易次数", result["closed_trades"])
    print("策略累计收益%", round(result["return"] * 100, 2))
    print("买入持有收益%", round(result["buy_hold_return"] * 100, 2))
    print("期末仍持仓", result["open_position"])
    print(result["trades"].to_string(index=False))
```

这是允许碎股、全仓进出、无滑点的教学账本。`fee_rate=0` 只是透明的简化配置，不能当作真实交易无费用；如改为非零，买卖费率对称计算。期末未强制卖出，策略和基准都不扣假定的最后卖出费用。真实 A 股还涉及整手、最低佣金、税费、涨跌停、停牌和可成交性，需要独立建模。

只把已平仓交易的 `(卖价/买价-1)` 相乘会漏掉末尾未平仓持仓，而且不必然对应一条完整的逐日净值。这里保留现金与数量，避免把“交易统计”混称为“完整账户收益”。

## 5. 人工验收要检查哪些时点

| 检查 | 正确含义 | 常见误用 |
| --- | --- | --- |
| `rolling(20)` | 当前及过去20根 | 之后又居中平滑并当成实时指标 |
| `shift(-1)` | 可用于回测中取未来执行价 | 把未来价当作信号输入 |
| `j-1` 收盘信号 | 在 `j` 开盘前可知 | 同一根收盘产生信号却按该根开盘成交 |
| 交叉比较 | 当前均线与前一次均线配对 | 仅 MA5>MA20 就每天重复买入 |
| 基准区间 | 与策略首个可执行日一致 | 用更早日线起点夸大或缩小相对收益 |

同日收盘用于信号不必然是未来函数，关键是订单在该收盘信息可获得之后执行。不要机械要求所有代码都再 `shift(1)`，造成重复延迟。先单标的短窗口打印信号日期、执行日期、开盘价、仓位，再扩大标的数；还应检查缺失数据、异常成交、参数过拟合和历史样本代表性。

## 6. 常见问题 FAQ

**Q：1. 完全不会编程，可以把策略交给 AI 吗？**

**A：** 可以借助它起草代码，但至少要读懂输入、信号、成交和输出。遇到异常或漂亮得反常的收益，不能只让模型把报错改没；需要核对交易明细，复杂交易规则还应请有经验的人复审。

**Q：2. 为什么要固定 QuantDash，不能让模型随便选源？**

**A：** 单一契约便于检查接口、字段与复权，减少生成阶段的不确定性。这是工程约束，不代表别的数据源不能用，也不等于代码获得了“保证可运行”的认证。

**Q：3. 怎样快速发现未来函数？**

**A：** 给每个信号写出“最晚知道它的时间”，再给成交标出时间，前者必须早于后者。重点检查负向 shift、居中窗口、全样本标准化，以及当前股票池被回填到历史的问题。

**Q：4. 练习这段代码需要付费吗？**

**A：** 是否可访问历史日线、批量接口和所需频率，以当前账户权限、额度及官方说明为准。本文没有核实免费额度或套餐门槛，也不据旧价格信息作承诺。

## 7. 小结

自然语言需求只有落实成明确的输入、时序和账本才能验收。固定数据契约后，AI 可以协助实现策略；研究者仍需证明每一笔交易使用了当时已知的信息，并对净值、基准与现实交易约束负责。

## 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
