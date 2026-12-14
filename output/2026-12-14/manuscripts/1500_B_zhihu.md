# 怎样建立一份不把当前行情当历史事实的A股证券清单？

**一句话回答：** 全市场代码表不只是一些字符串。它既有相对稳定的证券身份，也有随时间变化的行情、股本和状态；先从当前股票池取代码，再补元数据，才能知道每个字段究竟描述哪个时点。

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

示例环境使用pandas和quantdash，密钥由环境提供。600519.SH这样的代码同时表达证券与市场身份，不能只保留六位数字做跨市场唯一键。5556只只是旧示例记录，今天实际范围应以接口返回为准。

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

历史例子中的ETF约1572只，并不是本次查询数字。两池合并前应保留品种和交易单位等身份信息。权限不足要报告真实错误；知道个别代码时可另查instruments.get，但若不知道有哪些证券，单证券查询不会自动补出全市场名单。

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

这一段只处理前200只，作用是展示映射方法。元数据没有返回或扩展字段为空时，应记录原因，不把未知股本补成真实零股。名称、股本和上市信息都有更新或纠错可能，解析日期也应保留异常。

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

CSV里保存的是元数据整理结果，不能因此宣称同时有了当前行情。价格与换手率要另按symbol连接，并检查一对一关系和请求时点。上市日期通常少变，涨跌停价却是当日信息，缓存不应采用同一更新周期。

涉及金额计算时，用对应币种的价格乘以“股”为单位的股本。换手率0.05表达的是百分之五，展示成5%可以，参与公式时不应误当5。总市值与流通市值还要选不同股本。

## 5. 当前清单不能反向变成历史名单

今日还在上市的证券，不等于某年全部存在过的公司。按上市日期过滤只能去掉当年尚未成立的候选，退市样本仍可能缺失。历史分析也不能直接套用当前风险警示、股本和成交金额。

维护清单可从新增、消失代码的差异开始，再分别处理属性变动。批量运行完成不等于没有漏项；应将请求名单与实际返回逐项对账，保留限频、无权限与缺失记录。

## 6. FAQ

**Q：1. 得到全A之后如何按交易所分组？**

**A：** 证券元数据的exchange以及代码后缀都能辅助区分，先核验字段一致性再建分类，避免去后缀造成代码冲突。

**Q：2. 能不能靠上市时间识别较新的证券？**

**A：** 可以，但应先把字符串解析为日期，再区分已知上市时间和缺失时间。上市时长筛选并不保证证券具有足够流动性。

**Q：3. 为什么股票与ETF要先分池再合并？**

**A：** 两个池的品种和制度不同；合并有助统一分析，但类型列和单位仍必须留下，否则同一段筛选逻辑容易误用。

**Q：4. 没有市场池权限能直接枚举所有代码吗？**

**A：** 不能把单证券查询当作系统性枚举。已知代码可按实际权限查属性，完整市场池是否可用应查看账户与官方当前说明，不作套餐推荐。

## 7. 小结

市场清单的价值在于身份、属性和时点都可解释，而不是表格行数够多。把今天的名单保存好，同时承认它不包含所有过去存在的公司，才能用于正确的问题。

## 8. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
