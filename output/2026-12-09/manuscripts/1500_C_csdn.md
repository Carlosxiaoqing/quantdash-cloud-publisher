# 信息比率与跟踪误差怎样算：先对齐收益区间，再谈年化

**一句话回答：** 在相同交易区间上计算个股减基准的日主动收益，以均值乘252得到算术年化主动收益、样本标准差乘√252得到跟踪误差，再相除为IR；停牌缺口不能只靠事后dropna解决，高IR也不证明不是运气。

## 1. 绝对收益与相对收益回答不同问题

一段时间股票涨20%、基准涨25%，按区间累计收益比较仍然落后。评价相对表现时，需要同时看偏离基准的收益和波动，而不只是股票本身的涨跌。

主动收益是同一期个股或组合收益减基准收益；跟踪误差是这组主动收益的波动；IR则把主动均值与这份波动联系起来。它不是直接识别投资能力的检验，也不能由一个历史数值推断未来是否值得持仓。

本例保留600519.SH与000300.SH各500根日线、252年化与ddof=1设置，没有实际取数或计算当前表现。

## 2. 获取证券和基准价格

```bash
python -m pip install quantdash pandas numpy
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import numpy as np
import pandas as pd

qd = QuantDash()
stock = qd.klines.get("600519.SH", period="1d", count=500,
                      adjust="forward", to_dataframe=True)
bench = qd.klines.get("000300.SH", period="1d", count=500,
                      adjust="none", to_dataframe=True)
```

000300.SH作为沪深300示例，000905.SH可作为另一种基准选择示例，但不能只按“大盘/小盘”标签机械决定基准。应依据策略目标、可投资范围、币种、费用和收益定义选择。

本例使用股票前复权价格和指数价格序列，不将它们声称为包含全部现金分红、税费的总收益数据。价格指数与全收益指数的区别，会影响相对评价；使用真实组合净值时，也应统一这些口径。

## 3. 先把价格放到同一参考日历

```python
def close_series(frame, expected_symbol):
    if frame is None or frame.empty or not {"trade_date", "close"}.issubset(frame.columns):
        raise ValueError("没有完整价格记录：" + expected_symbol)
    k = frame.copy()
    if "symbol" in k and not k.symbol.astype(str).eq(expected_symbol).all():
        raise ValueError("证券身份不符")
    dates = pd.to_datetime(k.trade_date, format="%Y-%m-%d", errors="raise")
    if dates.duplicated().any():
        raise ValueError("价格日期重复")
    values = pd.to_numeric(k.close, errors="coerce")
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("价格存在缺失、非有限或非正值")
    return pd.Series(values.to_numpy(), index=pd.DatetimeIndex(dates),
                     name=expected_symbol).sort_index()


s = close_series(stock, "600519.SH")
b = close_series(bench, "000300.SH")
# 参考窗口以内，股票若有基准缺少的交易日，应先核查日历完整性
inside = s.loc[(s.index >= b.index.min()) & (s.index <= b.index.max())]
if len(inside.index.difference(b.index)):
    raise ValueError("基准日期有缺口或日历冲突，不能静默配对")
prices = pd.DataFrame({"benchmark": b}).join(s.rename("stock"), how="left")
# 不前向填充停牌或缺失价格，再在同一参考区间内计算收益
returns = prices.pct_change(fill_method=None)
pair = returns.dropna(subset=["stock", "benchmark"])
active = pair["stock"] - pair["benchmark"]
print("基准价格观察数", len(prices), "有效配对收益数", len(pair))
print("股票价格缺失日期数", int(prices.stock.isna().sum()))
```

如果先在股票自己的稀疏日期上pct_change，复牌日可能得到跨多个交易日收益，而基准却是单日收益。之后concat再dropna，只能对齐终点标签，不能修复起点不同的问题。

这里先按基准观察日期放置价格，禁用填充，因此股票缺失日及缺失后的首个跨缺口区间不会进入单期配对。没有凭空给停牌日生成价格或零收益。基准序列自身是否覆盖连续交易日，还需对照可信交易日历确认；本文未发明SDK日历接口。

## 4. 在同一频率下年化

```python
TRADING_DAYS = 252


def information_ratio(active_returns, annual_periods=252):
    x = pd.Series(active_returns, dtype=float)
    if len(x) < 2 or not np.isfinite(x).all() or annual_periods <= 0:
        raise ValueError("主动收益样本不足或无效")
    mean_annual = float(x.mean() * annual_periods)
    tracking_error = float(x.std(ddof=1) * np.sqrt(annual_periods))
    ratio = mean_annual / tracking_error if tracking_error > 0 else np.nan
    return {"arithmetic_annual_active": mean_annual,
            "annual_tracking_error": tracking_error, "IR": ratio,
            "observations": len(x)}


result = information_ratio(active, TRADING_DAYS)
print("算术年化主动收益%", round(result["arithmetic_annual_active"] * 100, 2))
print("年化跟踪误差%", round(result["annual_tracking_error"] * 100, 2))
print("IR", round(result["IR"], 3), "样本数", result["observations"])
```

分子是日主动收益算术均值乘252，不是区间累计超额收益的CAGR。分母使用样本标准差ddof=1，不要与总体标准差或另一种频率混用。若换成周收益，应更换相应年期数并重新定义配对区间，不能继续乘252。

跟踪误差为零时，IR不应被当作无限优异；即使主动均值不为零，这种分母退化也需要单独解释，所以返回NaN。平方根年化也依赖对序列性质的假设，明显自相关和非平稳性下不宜无条件外推。

## 5. 经验区间与历史示例的边界

| IR范围 | 有限的样本描述 | 不能直接推导 |
| --- | --- | --- |
| >0.5 | 某些经验框架认为相对均值/波动比较高 | 必定优秀、不是运气或未来继续有效 |
| 0至0.5 | 在TE>0时主动算术均值非负、比值较低 | 已证明稳定跑赢或风险可忽略 |
| <0 | 所定义样本的主动算术均值为负 | 必须减仓、未来一定落后 |

一份标注2026-10-05的历史演示记录，在499个配对收益观察上给出算术年化主动收益约−15.65%、年化跟踪误差约23.66%、IR约−0.662。数值属于历史输入，不是当前结果；显示值已四舍五入，不应再以两项显示数硬求逐位一致。

负IR表达该口径下的平均主动收益偏负，不自动等同于区间复合累计收益必然落后，更不能推出某只股票“不该重仓”。历史SDK号0.1.4只说明当时记录，不作为当前QuantDash版本要求。

## 6. 指标解释与样本选择

夏普比率常用同频收益减无风险收益，再除以自身收益波动；IR则使用相对基准的主动收益及其波动。两者的分子、分母和评价目标不同，不应把自身波动塞进IR或把年无风险利率直接减日收益。

追踪指数的任务可能希望偏离较小，但零TE不代表没有投资风险。主动策略则需要结合超额目标和风险预算，不能只追求一个最大比率。基准选择、样本期、费用与数据修订都可能显著改变结果。

## 7. 常见问题 FAQ

**Q：1. IR与夏普究竟差在哪里？**

**A：** 前者以基准为参照，波动也是主动收益的波动；后者通常以无风险收益为参照，分母是自身收益波动。先统一收益频率，再按评价目标选择，二者不可直接混算。

**Q：2. 跟踪误差越小是否总是越好？**

**A：** 贴近指数和主动获取超额是不同目标。小TE表示偏离波动小，不保证收益高、绝对风险小或样本外稳定，分母为零时比率也不可正常解释。

**Q：3. 单股与指数、批量比较的访问条件相同吗？**

**A：** 需要按实际账户核对市场、指数、批量与数量权限。本地统计不访问服务，本文未核实免费额度或套餐，不能由一次单只成功推导全部可用。

## 8. 小结

信息比率的可靠性从收益区间开始，而不是从除法开始。先证明两边收益覆盖相同区间，再说明年化、基准和样本限制，才能让IR成为有含义的历史相对表现描述。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
