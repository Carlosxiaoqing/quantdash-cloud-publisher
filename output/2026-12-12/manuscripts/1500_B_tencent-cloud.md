# Python获取ETF列表与行情：CN_ETF、成交额筛选和分类边界

**一句话回答：**调用quotes.get(universes="CN_ETF")取得账号当前可读的ETF快照，再按amount门槛排序筛选。成交额能描述当时交投活跃程度，但不能单独保证价差、深度或大额交易成本，也不能把二级市场最新价当基金净值。

## 1. 先有ETF池，再定义要研究哪类资产

股票池与ETF池不是同一个范围，不能从CN_Stock的返回中推断ETF全部覆盖。CN_ETF减少手工维护清单的工作，但当前返回也仍受账号、数据时点和服务覆盖约束，“全部”应以明确的市场范围和披露清单交叉验证。

一组历史演示曾返回约1500多只、形状示例(1577,18)，不是今天固定数量或列数。本次没有读取行情，新增、终止上市或账号范围变化都会改变结果。不要把历史条数当作完整覆盖的验收标准。

## 2. 字段含义与单位先核对

| 字段 | 用途 | 需要留意 |
| --- | --- | --- |
| symbol | ETF代码，如510300.SH | 以代码作唯一键，不以简称去重 |
| ext.name | ETF名称 | 属ext命名空间，名称不等于权威分类 |
| last_price | 二级市场最新成交价 | 不是NAV或IOPV |
| amount | 当日累计成交额，元 | 盘中不是全天成交额 |
| ext.change_pct | 输入约定为比例，0.01表示1% | 比较实际字段契约后再做百分数展示 |
| ext.turnover_rate | 换手率比例字段 | 若可读，需核对单位及定义 |

客户端记录的收到响应时间不是交易所行情更新时间；即使请求刚返回，字段也可能陈旧。要研究盘中时点，需要使用服务实际提供且经过核对的时间信息，不自行发明时间字段名或把本机时间当行情时间。

## 3. 一次快照复用：1亿元过滤、2亿元取前20只

```bash
python -m pip install quantdash pandas numpy
# QUANTDASH_API_KEY仅由安全运行环境提供。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import datetime as dt
qd = QuantDash()

def etf_snapshot():
    raw = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
    received_at = dt.datetime.now(dt.timezone.utc).isoformat()
    if raw is None or raw.empty:
        raise ValueError("CN_ETF返回为空，需核对权限与服务状态")
    required = ["symbol", "ext.name", "last_price", "amount"]
    absent = set(required)-set(raw.columns)
    if absent:
        raise ValueError("缺列：" + str(sorted(absent)))
    q = raw.copy()
    if q["symbol"].isna().any() or q["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    for name in ["last_price", "amount"]:
        q[name] = pd.to_numeric(q[name], errors="coerce")
    if "ext.change_pct" not in q:
        q["ext.change_pct"] = np.nan
    else:
        q["ext.change_pct"] = pd.to_numeric(q["ext.change_pct"], errors="coerce")
    ok = np.isfinite(q["last_price"]) & (q["last_price"] > 0) & np.isfinite(q["amount"]) & (q["amount"] >= 0)
    audit = q.loc[~ok, ["symbol", "ext.name", "last_price", "amount"]].copy()
    return q.loc[ok].copy(), audit, received_at

def active_etfs(q, min_amount=1e8, equity_whitelist=None):
    if min_amount < 0:
        raise ValueError("成交额门槛不能为负")
    out = q.loc[q["amount"] >= min_amount].copy()
    if equity_whitelist is not None:
        out = out.loc[out["symbol"].isin(equity_whitelist)]
    return out[["symbol","ext.name","last_price","amount","ext.change_pct"]].sort_values(
        ["amount","symbol"],ascending=[False,True])

q, invalid, received_at = etf_snapshot()
top = active_etfs(q, min_amount=1e8)
print("客户端收到响应的UTC时间", received_at)
print("有效条数", len(q), "异常条数", len(invalid), "过门槛", len(top))
print(top.head(10).to_string(index=False))
# 如使用经披露资料核实的权益ETF白名单，可显式传入；不要凭名称自动保证分类。
# equity_only = active_etfs(q, 1e8, equity_whitelist={"510300.SH"})
symbols = active_etfs(q, min_amount=2e8)["symbol"].head(20).tolist()
if symbols:
    data = qd.klines.batch(symbols, period="1d", count=60,
                           adjust="forward", to_dataframe=True)
    for symbol in symbols:
        k = data.get(symbol)
        print(symbol, "无日线" if k is None or k.empty else f"返回{len(k)}根，需另核对日期和口径")
else:
    data = {}
    print("没有达到2亿元门槛的ETF，未发起空批量请求")
```

同一份快照被复用，避免先打印一批、再取另一时点列表却说两者完全相同。异常价格或成交额单独保存，不当作低流动性标的偷偷删除；没有命中就返回空名单。最新价为0或缺失可能有交易状态原因，需要进一步核对，不能断言数据源整体出错。

后续批量取60根forward日线只是分析起点。动量和相关性需另做同日期、缺数和样本长度校验；复权价也不自动等于现金分红再投资收益，不把“返回60根”说成60个共同交易日已完整。

## 4. 活跃、分类和套利需要不同证据

历史示例曾有债券、货币类ETF成交额靠前，如短融ETF、银华日利ETF，这不代表当前榜单也如此。做权益轮动应依据官方披露或维护的代码白名单筛选；名称关键词可作初筛，却可能漏判或错判跨境、商品、债券与混合命名，不能凭关键词保证股票型。

成交额门槛1亿元或2亿元只是示例，在盘中不同时间使用会有偏差。更长期流动性研究应结合多日成交额、价差、深度、冲击和交易规模；高成交额也不保证每个价位都有足够对手盘。

last_price是场内二级市场报价。折溢价研究需要匹配净值或IOPV、时区、估值时点和币种，跨境ETF还可能涉及底层市场不同步。本文不猜测成分股、跟踪指数或IOPV的SDK字段，也没有提供套利执行保证。

## 5. 常见问题（FAQ）

**Q：1. CN_ETF到底应该有多少只？**

**A：** 没有可在此固定的当前数字。约1500多只是历史示例，真实数量取决于覆盖范围、上市变化、账号权限和查询时点；完整性要同权威清单核对。

**Q：2. 怎样只留下股票型宽基ETF？**

**A：** 先明确研究范围，再依据官方披露维护代码白名单或可靠分类表。名称关键词适合初筛但有误判风险，示例中的510300.SH白名单也只是单个已知代码，不代表全部宽基。

**Q：3. 能从这份快照拿到成分和跟踪指数吗？**

**A：** 本篇给出的字段只支持列表和报价。成分、跟踪标的、NAV或IOPV应另用经核实的披露和接口，不自行推测未展示字段的能力。

**Q：4. 全市场ETF池有固定套餐门槛吗？**

**A：** 可用范围和额度以当前账号及官方现行说明为准。本文不继承历史套餐名称、固定免费数量或升级指引，少量调用也不自动等于无限制。

## 6. 小结

ETF清单、当时活跃度、资产分类和净值偏离是不同层次。保留快照时点限制与异常记录，按明确单位过滤，再给后续日线研究准备同一批代码，才能避免把一个成交额排行榜误当完整的流动性或套利判断。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
