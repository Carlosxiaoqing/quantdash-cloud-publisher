# Python获取A股与ETF清单：股票池、基础属性和落库

**一句话回答：** 当前股票清单可先由CN_Stock获取代码与行情，再用instruments.batch补齐上市日期、股本和价格单位；ETF另从CN_ETF取得。落库时要保留查询时点，不能把当前快照用作历史横截面。

## 1. 从当前全A池取得标准代码

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()  # 读取 QUANTDASH_API_KEY

q = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
print("全 A 数量:", len(q))            # 实测约 5556
codes = q["symbol"].tolist()
print(codes[:5])                       # ['301069.SZ', '002666.SZ', ...]
```

依赖quantdash与pandas，QUANTDASH_API_KEY由客户端读取。标准代码带交易所后缀，例如600519.SH，不应去掉后缀后与其他市场混作唯一键。股票池范围由服务当前返回决定；历史示例曾约5556只，不是本文新取数或永恒数量。

| 快照字段 | 解释 | 例子/口径 |
| --- | --- | --- |
| symbol | 代码与交易所标识 | 600519.SH |
| ext.name | 证券简称 | 以实际展平字段为准 |
| last_price | 当前最新价 | 保存报价时点 |
| ext.change_pct | 涨跌幅 | 0.03表示3% |
| ext.turnover_rate | 换手率 | 小数而非已乘100 |
| ext.type | 证券类型 | 不是历史状态记录 |

## 2. ETF池单独获取再合并

```python
etf = qd.quotes.get(universes="CN_ETF", to_dataframe=True)
print("全 A ETF 数量:", len(etf))       # 实测约 1572
```

CN_Stock与CN_ETF分别提供相应候选范围，历史ETF数量约1572仅作当时记录。若需要同时分析股票与ETF，可合并两张表并保留品种、币种和交易单位。市场池权限不足时应处理PermissionError，而不是改名重试；已知单证券代码可按实际权限查询instruments.get，但它无法替代完整市场枚举。

## 3. 用元数据补齐证券属性

```python
insts = qd.instruments.batch(codes[:200])   # 返回 list[dict]，支持批量
rows = [{
    "symbol": i["symbol"],
    "name": i["name"],
    "exchange": i["exchange"],          # SH / SZ / BJ
    "type": i["type"],                  # stock / etf ...
    "listing_date": i["ext"].get("listing_date"),
    "total_shares": i["ext"].get("total_shares"),
    "float_shares": i["ext"].get("float_shares"),
    "limit_up": i["ext"].get("limit_up"),
    "limit_down": i["ext"].get("limit_down"),
    "tick_size": i["ext"].get("tick_size"),
} for i in insts]
info = pd.DataFrame(rows)
print(info.head(3).to_string(index=False))
```

先以200只演示映射，不能把这部分结果称作全A全部基础信息。字段可能缺失，扩展字典和返回完整性都要检查，保留缺失值而非替成合法零值。上市日期须解析，证券名称和股本也可能在以后修正或更新。

| 元数据 | 含义 | 用途 |
| --- | --- | --- |
| symbol/code | 标准代码/本地代码 | 跨表关联 |
| name,exchange,type | 简称、交易所、品种 | 分类与展示 |
| ext.listing_date | 上市日期 | 次新筛选和时间校验 |
| total_shares,float_shares | 总/流通股本，单位股 | 结合价格估算市值 |
| limit_up,limit_down | 当日适用价格限制 | 不能当长期不变量缓存 |
| tick_size | 最小价格单位 | 订单价格量化 |

## 4. 全量元数据整理与CSV落地

```python
insts_all = qd.instruments.batch(codes)     # 全量基础信息（约 5556）
base = pd.DataFrame([{
    "symbol": i["symbol"], "name": i["name"], "exchange": i["exchange"],
    "type": i["type"], "listing_date": i["ext"].get("listing_date"),
    "total_shares": i["ext"].get("total_shares"),
    "float_shares": i["ext"].get("float_shares"),
} for i in insts_all])

base.to_csv("a_share_list.csv", index=False)
print("已保存清单:", base.shape)
```

这段保存的是基础信息表，没有把实时行情一并自动合并。若还需要last_price、换手率等，应按symbol关联快照，检查唯一性，保存两次请求的时间和可用状态。`listing_date`与代码身份相对稳定，而限价、股本及简称的更新周期不同，不适合全都永久缓存。

市值可用最新价乘总股本，流通市值则乘流通股本；价格币种和股数单位必须明确。ext字段中的0.05表示5%，计算之前再乘100会改变含义，展示与计算应分开。

## 5. 当前清单不能反向变成历史名单

当前在市池不含系统性完整的退市序列，做过去回测须有历史成分、上市/退市和状态记录。上市日期过滤可以排除当时还不存在的证券，无法找回已退市样本。不要用现在的ST标签、现在的股本或今天的快照成交额回看过去。

首次保存后，可以定期重取清单、检测新增和消失代码，再分层更新静态与动态字段。批量接口支持组织分批和并发，但仍受权限、限频和返回缺失影响，应核对请求数与成功记录数，不能只看进度结束就宣称全量齐备。

## 6. FAQ

**Q：1. 如何只取沪市、深市或北交所？**

**A：** 在元数据按exchange过滤SH/SZ/BJ，或结合标准代码后缀；应对返回字段进行核对，不能凭股票名称推断交易所。

**Q：2. 上市日期能用于次新筛选吗？**

**A：** 可以解析ext.listing_date并按研究日期判断上市时长，但日期缺失需单列，新股上市也不意味着任何价格都能成交。

**Q：3. 股票和ETF可以放在同一张表吗？**

**A：** 可以分别获取CN_Stock与CN_ETF后concat，保留类型与交易单位；不要将两类品种当成同一交易制度。

**Q：4. 使用全市场池有何权限要求？**

**A：** 需要API Key及对应市场池权限，单标的元数据能力与全市场枚举是不同范围。当前配额与费用以官方说明为准。

## 7. 小结

代码池、实时快照与基础属性应分别取数、按symbol关联并保留时间。全量与200只样例区分清楚，静态和当日字段分层更新，才是一份能长期维护的证券清单。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
