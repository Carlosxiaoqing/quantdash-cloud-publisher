# QuantDash接入backtrader：日线映射、订单回报、多标的与报告

**一句话回答：** QuantDash提供历史数据，backtrader组织事件、订单、仓位与分析器；框架不会自动补齐真实市场规则，数据时点、成交假设和订单状态仍要明确验收。

## 1. 安装与两层职责

pandas适合快速检查信号和因子，事件驱动框架适合把订单与仓位变化组织起来。本例保留双均线、止盈止损、参数搜索、多标的与报告的完整路径，不声称已经做过真实回测或获得任何收益。安装命令由读者自行执行，Key通过环境变量提供。



```bash
pip install quantdash backtrader pandas matplotlib
```



## 2. 先把日线映射为可靠输入

backtrader的PandasData需要时间索引和OHLCV映射。QuantDash的日线DataFrame提供交易日列，下面公共函数先拒绝空样本、重日、非有限数、非正价格和不合理包络。示例映射只支持1d，分钟线不能丢掉日内时间后沿用相同索引。将此公共函数与后续片段置于同一脚本。



```python
import math
import pandas as pd

def prepare_daily_frame(frame, period="1d"):
    if period != "1d":
        raise ValueError("本数据映射只验收日线，分钟线需独立时间索引")
    if frame.empty:
        raise ValueError("没有日线")
    out = frame.sort_values("trade_date").reset_index(drop=True).copy()
    if out["trade_date"].duplicated().any():
        raise ValueError("日线时间重复")
    for col in ["open", "high", "low", "close", "volume"]:
        out[col] = pd.to_numeric(out[col], errors="raise")
        if not out[col].map(math.isfinite).all():
            raise ValueError("数据含缺失或非有限数")
    if (out[["open", "high", "low", "close"]] <= 0).any().any() or (out["volume"] < 0).any():
        raise ValueError("价格/数量不合法")
    if ((out["high"] < out[["open", "close"]].max(axis=1)) | (out["low"] > out[["open", "close"]].min(axis=1)) | (out["high"] < out["low"])).any():
        raise ValueError("OHLC包络异常")
    out["trade_date"] = pd.to_datetime(out["trade_date"], errors="raise")
    return out.set_index("trade_date")
```





```python
import pandas as pd
import backtrader as bt
from quantdash import QuantDash

def load_quantdash_data(symbol: str, count: int = 500, period: str = "1d") -> bt.feeds.PandasData:
    qd = QuantDash()

    df = qd.klines.get(
        symbol,
        period=period,
        count=count,
        adjust="forward",
        to_dataframe=True,
    )
    df = prepare_daily_frame(df, period)

    df = df.rename(columns={
        "open": "open",
        "high": "high",
        "low": "low",
        "close": "close",
        "volume": "volume",
    })

    data = bt.feeds.PandasData(
        dataname=df,
        open="open",
        high="high",
        low="low",
        close="close",
        volume="volume",
        openinterest=-1,
    )

    return data
```



价格使用forward作信号研究，但它不等于真实成交价格。严格撮合还需不复权价格、当时限价、停牌、可卖数量等资料，不能仅凭调整后的OHLC声称可真实成交。数量单位也需另核实，数据映射本身不会转换交易单位。

## 3. 双均线信号与未完成订单

20/60均线交叉只生成订单意图。保存未完成order，收到Completed或失败状态后才放开下一次提交，避免每根bar重复下单。常规市场单按框架默认在后续bar处理，不应把当前收盘信号自动视作同价成交。



```python
import backtrader as bt

class DualMA(bt.Strategy):
    params = (
        ("short_period", 20),
        ("long_period", 60),
    )

    def __init__(self):
        self.order = None
        self.ma_short = bt.indicators.SimpleMovingAverage(
            self.data.close, period=self.params.short_period,
        )
        self.ma_long = bt.indicators.SimpleMovingAverage(
            self.data.close, period=self.params.long_period,
        )
        self.crossover = bt.indicators.CrossOver(self.ma_short, self.ma_long)

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status in [order.Partial, order.Completed] and order.isbuy():
            self.entry_price = order.executed.price
        if order.status == order.Partial:
            return
        if order.status in [order.Canceled, order.Margin, order.Rejected, order.Expired]:
            print("订单未完成:", order.getstatusname())
        self.order = None

    def next(self):
        if self.order is not None:
            return
        if not self.position:
            if self.crossover > 0:
                self.order = self.buy()
        elif self.crossover < 0:
            self.order = self.close()
```



## 4. 数据、策略、费用和分析器组合

保留600519.SH、800根、初始100万元、演示单边费率0.001和风险无风险率参数。单标的每次100股只是基本整手示意，不包含最低佣金、印花税、涨跌停队列或所有实际交易规则。图表和分析器输出都需要读者执行后取得，这里不填造数值。



```python
import backtrader as bt
import pandas as pd
from quantdash import QuantDash

def load_quantdash_data(symbol: str, count: int = 500) -> bt.feeds.PandasData:
    qd = QuantDash()
    df = qd.klines.get(
        symbol, period="1d", count=count,
        adjust="forward", to_dataframe=True,
    )
    df = prepare_daily_frame(df)
    return bt.feeds.PandasData(
        dataname=df,
        open="open", high="high", low="low",
        close="close", volume="volume", openinterest=-1,
    )

class DualMA(bt.Strategy):
    params = (
        ("short_period", 20),
        ("long_period", 60),
    )

    def __init__(self):
        self.order = None
        self.ma_short = bt.indicators.SMA(self.data.close, period=self.p.short_period)
        self.ma_long = bt.indicators.SMA(self.data.close, period=self.p.long_period)
        self.crossover = bt.indicators.CrossOver(self.ma_short, self.ma_long)

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status in [order.Partial, order.Completed] and order.isbuy():
            self.entry_price = order.executed.price
        if order.status == order.Partial:
            return
        if order.status in [order.Canceled, order.Margin, order.Rejected, order.Expired]:
            print("订单未完成:", order.getstatusname())
        self.order = None

    def next(self):
        if self.order is not None:
            return
        if not self.position:
            if self.crossover > 0:
                self.order = self.buy()
        elif self.crossover < 0:
            self.order = self.close()


cerebro = bt.Cerebro()

data = load_quantdash_data("600519.SH", count=800)
cerebro.adddata(data)

cerebro.addstrategy(DualMA)
cerebro.addsizer(bt.sizers.FixedSize, stake=100)

cerebro.broker.setcash(1_000_000)
cerebro.broker.setcommission(commission=0.001)

cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe", riskfreerate=0.02)
cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")
cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")

print(f"初始资金: {cerebro.broker.getvalue():,.0f}")

results = cerebro.run()
strategy = results[0]

print(f"最终资金: {cerebro.broker.getvalue():,.0f}")
print(f"总收益率: {(cerebro.broker.getvalue() / 1_000_000 - 1) * 100:.2f}%")

sharpe = strategy.analyzers.sharpe.get_analysis()
dd = strategy.analyzers.drawdown.get_analysis()
trades = strategy.analyzers.trades.get_analysis()

print(f"夏普比率: {sharpe.get('sharperatio', 'N/A')}")
print(f"最大回撤: {dd.max.drawdown:.2f}%")
print("总订单交易记录:", trades.get("total", {}).get("total", 0))

cerebro.plot(style="candlestick")
```



## 5. 止盈止损以实际成交回报为基准

入场价在notify_order中读取executed.price，不能下单时把信号收盘价写成成交价。5%止损和15%止盈仍保留为示例参数。next按bar收盘评价后发出订单，这是收盘规则，不是盘中触价立即成交的保护单；跳空和实际成交价格可能越过阈值。



```python
import backtrader as bt

class DualMAWithRisk(bt.Strategy):
    params = (
        ("short_period", 20),
        ("long_period", 60),
        ("stop_loss", 0.05),
        ("take_profit", 0.15),
    )

    def __init__(self):
        self.order = None
        self.ma_short = bt.indicators.SMA(self.data.close, period=self.p.short_period)
        self.ma_long = bt.indicators.SMA(self.data.close, period=self.p.long_period)
        self.crossover = bt.indicators.CrossOver(self.ma_short, self.ma_long)
        self.entry_price = None

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status in [order.Partial, order.Completed] and order.isbuy():
            self.entry_price = order.executed.price
        if order.status == order.Partial:
            return
        if order.status in [order.Canceled, order.Margin, order.Rejected, order.Expired]:
            print("订单未完成:", order.getstatusname())
        self.order = None

    def next(self):
        if self.order is not None:
            return
        if not self.position:
            if self.crossover > 0:
                self.order = self.buy()
        else:
            current = self.data.close[0]
            pnl_pct = (current - self.entry_price) / self.entry_price

            if pnl_pct <= -self.p.stop_loss:
                self.order = self.close()
                self.log(f"止损平仓 | 亏损 {pnl_pct:.2%}")
            elif pnl_pct >= self.p.take_profit:
                self.order = self.close()
                self.log(f"止盈平仓 | 盈利 {pnl_pct:.2%}")
            elif self.crossover < 0:
                self.order = self.close()
                self.log(f"信号平仓 | 盈亏 {pnl_pct:.2%}")

    def log(self, txt):
        dt = self.data.datetime.date(0)
        print(f"[{dt}] {txt}")
```



## 6. 参数搜索与样本外

短窗10到30步长5、长窗40到80步长10组成网格。optreturn=False保留完整策略，单进程便于脚本复现，独立FinalValue分析器在每次运行结束保存资金，避免事后读共享broker状态。最高夏普仍可能过拟合，要按时间划分训练、验证并冻结参数，不能在测试集继续择优。



```python
import backtrader as bt

cerebro = bt.Cerebro()

data = load_quantdash_data("600519.SH", count=800)
cerebro.adddata(data)

cerebro.optstrategy(
    DualMA,
    short_period=range(10, 31, 5),
    long_period=range(40, 81, 10),
)

cerebro.broker.setcash(1_000_000)
cerebro.broker.setcommission(commission=0.001)
class FinalValue(bt.Analyzer):
    def stop(self):
        self.rets = {"value": self.strategy.broker.getvalue()}

cerebro.addanalyzer(FinalValue, _name="final_value")
cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe")

results = cerebro.run(optreturn=False, maxcpus=1)

param_results = []
for run in results:
    for strategy in run:
        sharpe_info = strategy.analyzers.sharpe.get_analysis()
        sr = sharpe_info.get("sharperatio", None)
        param_results.append({
            "short": strategy.params.short_period,
            "long": strategy.params.long_period,
            "sharpe": sr,
            "final_value": strategy.analyzers.final_value.get_analysis()["value"],
        })

import pandas as pd
param_df = pd.DataFrame(param_results).sort_values("sharpe", ascending=False, na_position="last")
print("=== 参数优化结果 ===")
print(param_df.head(10).to_string(index=False))
```



## 7. 多证券动量再平衡

五只股票、20间隔动量、每20次策略调用调仓、Top2等权研究逻辑保留。新增2%现金缓冲和100股取整，降低理想满仓分配的资金不足问题；仍不保证订单可成交。待完成订单未清空时不再次调仓，所有数据当前日期一致才排名。不同数据起点、停牌及退市缺口仍需样本层处理。



```python
import backtrader as bt
import pandas as pd
from quantdash import QuantDash

def load_data(symbol: str, count: int = 500) -> bt.feeds.PandasData:
    qd = QuantDash()
    df = qd.klines.get(
        symbol, period="1d", count=count,
        adjust="forward", to_dataframe=True,
    )
    df = prepare_daily_frame(df)
    return bt.feeds.PandasData(
        dataname=df,
        open="open", high="high", low="low",
        close="close", volume="volume", openinterest=-1,
    )


class MultiStockMomentum(bt.Strategy):
    params = (("momentum_period", 20), ("rebalance_interval", 20),
              ("top_n", 2), ("cash_buffer", 0.02), ("lot", 100))
    def __init__(self):
        self.counter = 0
        self.pending = {}
        self.momentums = {d._name: bt.indicators.RateOfChange(d.close, period=self.p.momentum_period) for d in self.datas}
    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return
        if order.status == order.Partial:
            return
        self.pending.pop(order.data._name, None)
        if order.status != order.Completed:
            print("调仓订单未完成:", order.data._name, order.getstatusname())
    def next(self):
        self.counter += 1
        if self.pending or self.counter % self.p.rebalance_interval:
            return
        usable = [d for d in self.datas if len(d) > self.p.momentum_period
                  and d.datetime.date(0) == self.datetime.date(0)]
        if len(usable) != len(self.datas):
            return
        rankings = sorted(usable, key=lambda d: self.momentums[d._name][0], reverse=True)
        selected = {d._name for d in rankings[:self.p.top_n]}
        equity = self.broker.getvalue()
        # 先提交降低仓位的订单，再提交增加仓位；不代表真实成交顺序保证。
        targets = {}
        for d in self.datas:
            cash = equity*(1-self.p.cash_buffer)/self.p.top_n if d._name in selected else 0
            targets[d] = int(cash / d.close[0] / self.p.lot) * self.p.lot
        for reducing in [True, False]:
            for d, target in targets.items():
                current = self.getposition(d).size
                if target == current or (target < current) != reducing:
                    continue
                order = self.order_target_size(d, target=target)
                if order:
                    self.pending[d._name] = order


cerebro = bt.Cerebro()

symbols = {
    "maotai": "600519.SH",
    "pingan": "601318.SH",
    "byd": "002594.SZ",
    "catl": "300750.SZ",
    "wuliangye": "000858.SZ",
}

for name, sym in symbols.items():
    data = load_data(sym, count=500)
    data._name = name
    cerebro.adddata(data, name=name)

cerebro.addstrategy(MultiStockMomentum)
cerebro.broker.setcash(1_000_000)
cerebro.broker.setcommission(commission=0.001)

cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe")
cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")

print(f"初始资金: {cerebro.broker.getvalue():,.0f}")

results = cerebro.run()
st = results[0]

print(f"最终资金: {cerebro.broker.getvalue():,.0f}")
print(f"总收益率: {(cerebro.broker.getvalue() / 1_000_000 - 1) * 100:.2f}%")

sharpe = st.analyzers.sharpe.get_analysis()
dd = st.analyzers.drawdown.get_analysis()
print(f"夏普比率: {sharpe.get('sharperatio', 'N/A')}")
print(f"最大回撤: {dd.max.drawdown:.2f}%")
```



## 8. 复用数据源类

QuantDashData.create封装取数与日线验收，不隐藏错误或改用其他来源。非1d会被拒绝，防止分钟数据全部压到交易日索引。多证券应用还应固定共同历史窗口、检查证券清单，不要只靠请求count假定完全对齐。



```python
import pandas as pd
import backtrader as bt
from quantdash import QuantDash


class QuantDashData(bt.feeds.PandasData):
    """QuantDash 数据源封装，直接传 symbol 即可"""

    @classmethod
    def create(
        cls,
        symbol: str,
        period: str = "1d",
        count: int = 500,
        adjust: str = "forward",
        api_key: str = None,
    ):
        qd = QuantDash(api_key=api_key) if api_key else QuantDash()

        df = qd.klines.get(
            symbol,
            period=period,
            count=count,
            adjust=adjust,
            to_dataframe=True,
        )
        df = prepare_daily_frame(df, period)

        return cls(
            dataname=df,
            open="open",
            high="high",
            low="low",
            close="close",
            volume="volume",
            openinterest=-1,
        )


cerebro = bt.Cerebro()
cerebro.adddata(QuantDashData.create("600519.SH", count=800))
cerebro.addstrategy(DualMA)
cerebro.addsizer(bt.sizers.FixedSize, stake=100)
cerebro.broker.setcash(1_000_000)
cerebro.run()
```



## 9. 分开解释收益、回撤与交易数

Returns分析器的rtot是对数累计收益，使用expm1还原简单收益；回撤长度按bar数解释。胜率分母用已平仓交易，未平仓不能当作失败或成功交易塞进分母。没有完成交易时，统计可能没有对应字段，应保留N/A或零计数的实际含义。



```python
import backtrader as bt

cerebro = bt.Cerebro()

data = load_quantdash_data("600519.SH", count=800)
cerebro.adddata(data)
cerebro.addstrategy(DualMAWithRisk, stop_loss=0.05, take_profit=0.15)
cerebro.addsizer(bt.sizers.FixedSize, stake=100)

cerebro.broker.setcash(1_000_000)
cerebro.broker.setcommission(commission=0.001)

cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe", riskfreerate=0.02)
cerebro.addanalyzer(bt.analyzers.DrawDown, _name="drawdown")
cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")
cerebro.addanalyzer(bt.analyzers.Returns, _name="returns")
cerebro.addanalyzer(bt.analyzers.VWR, _name="vwr")

results = cerebro.run()
st = results[0]

print("=" * 50)
print("回测报告")
print("=" * 50)

returns = st.analyzers.returns.get_analysis()
import math
print(f"总简单收益率: {math.expm1(returns.get('rtot', 0)) * 100:.2f}%")
print(f"年化收益率: {returns.get('rnorm', 0) * 100:.2f}%")

sharpe = st.analyzers.sharpe.get_analysis()
print(f"夏普比率:   {sharpe.get('sharperatio', 'N/A')}")

vwr = st.analyzers.vwr.get_analysis()
print(f"变异加权收益: {vwr.get('vwr', 'N/A')}")

dd = st.analyzers.drawdown.get_analysis()
print(f"最大回撤:   {dd.max.drawdown:.2f}%")
print(f"最长回撤bar数: {dd.max.len}")

trades = st.analyzers.trades.get_analysis()
print(f"\n交易统计:")
print("  总交易记录:", trades.get("total", {}).get("total", 0))
if hasattr(trades, 'won') and hasattr(trades.won, 'total'):
    print(f"  盈利: {trades.won.total}")
    print(f"  亏损: {trades.lost.total}")
    closed = trades.get("total", {}).get("closed", 0)
    win_rate = trades.won.total / closed * 100 if closed > 0 else 0
    print(f"  胜率: {win_rate:.1f}%")
```



## 10. pandas与框架的选择

| 维度 | pandas手写 | backtrader |
| --- | --- | --- |
| 起步 | 便于检查列式信号 | 需要理解data/strategy/broker/order |
| 仓位与订单 | 自行维护时间关系 | 有事件组织，但仍需订单状态逻辑 |
| 止损 | 自行定义路径与成交 | 可用策略或订单实现，非自动真实化 |
| 多标的 | 自己对齐与维护现金 | 可组织多数据流，日期仍需验收 |
| 费用 | 手动扣减 | 可配置，真实税费与冲击需扩展 |
| 参数与图表 | 自建循环和matplotlib | 提供网格与plot接口 |
| 实盘 | 需独立交易实现 | 需匹配broker适配及实际权限 |

从快速研究进入事件模拟时，要同时升级数据、成交和约束检查。默认引擎不是A股规则证明，也不会因使用框架就消除未来函数。T+1、整手、涨跌停、停牌、费用、滑点及信号可得时间必须按具体研究另行建模。

## 11. 小结

数据层、策略层、订单回报和报告分别有明确职责。保留完整处理链、可失败输入和未完成订单信息，比给模板冠以“专业级”更重要。本文只进行了代码静态与逻辑复核，没有执行策略、联网行情或实盘操作。

## 12. 参考

- [QuantDash SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
