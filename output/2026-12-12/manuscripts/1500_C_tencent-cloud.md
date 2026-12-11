# A股数据覆盖与准确性怎么验：标的清单、零成交和复权抽查

**一句话回答：**把覆盖度拆成广度、深度、完整性与准确性，分别同权威清单、交易状态、公司行动和同口径已知值核对。返回几千只、零成交若干或前复权最大涨跌不大，都不能单独证明数据全覆盖或完全准确。

## 1. 先确定要验收什么，而不是寻找一个好看的数量

广度看市场与标的范围，深度看历史区间和退市样本，完整性看缺失、停牌及公司行动处理，准确性看字段、单位与同口径对照。四者分别需要证据，不能用“行情覆盖广”替代“财务数据齐全”，也不能用当前名单代替历史时点名单。

| 数据类别 | 本篇能力范围与验收边界 |
| --- | --- |
| A股行情 | 日线、复权、快照和盘口等需按接口和账号分别核对 |
| 美股/港股行情 | 可通过同一SDK使用，但字段与量额可用性需分市场检查 |
| 标的元数据 | instruments及ext字段要核对时点、语义和单位 |
| 财务、龙虎榜、北向、两融、公告、研报或情绪 | 不在本文所用行情底座范围，需专门授权来源 |
| 历史指数成分 | 不由当前行情池推导，需权威历史资料 |

复权有none、forward、backward及加法等明确口径，不能只检查一条线便认定所有模式正确。港美股日线amount曾有为0的示例情况，也不能把该历史限制外推成今天每个字段的保证。

## 2. 一套可检查、但不冒充完整验收的脚本

```bash
python -m pip install quantdash pandas numpy
# 安全运行环境提供QUANTDASH_API_KEY，不输出真实密钥。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import datetime as dt
qd = QuantDash()
q = qd.quotes.get(universes="CN_Stock",to_dataframe=True)
received_at = dt.datetime.now(dt.timezone.utc).isoformat()
if q is None or q.empty or "symbol" not in q:
    raise ValueError("未取得可核对标的池")
symbols = q["symbol"]
print("响应行数",len(q),"唯一代码数",symbols.nunique(dropna=True),
      "缺失代码",int(symbols.isna().sum()),"重复代码",int(symbols.duplicated().sum()))
if "volume" in q:
    volume = pd.to_numeric(q["volume"],errors="coerce")
    print("零成交观察",int(volume.eq(0).sum()),
          "成交量缺失",int(volume.isna().sum()),"负成交量",int(volume.lt(0).sum()))
else:
    print("响应无volume列，无法检查零成交")
print("客户端收到响应UTC时间",received_at)

raw = qd.klines.get("600519.SH",period="1d",count=250,
                    adjust="forward",to_dataframe=True)
if raw is None or raw.empty:
    raise ValueError("抽样日线为空")
d = raw[["trade_date","close"]].copy()
d["trade_date"] = pd.to_datetime(d["trade_date"],errors="raise")
if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
    raise ValueError("抽样日期缺失或重复")
d = d.sort_values("trade_date")
d["close"] = pd.to_numeric(d["close"],errors="raise")
if not np.isfinite(d["close"]).all() or (d["close"] <= 0).any():
    raise ValueError("抽样价格不合法")
returns = d["close"].pct_change(fill_method=None)
print("观察范围",d["trade_date"].min(),d["trade_date"].max(),"价格数",len(d))
print("最大相邻观察绝对变化",float(returns.abs().max()) if returns.notna().any() else None)
print("超过30%的待查观察",d.loc[returns.abs()>0.30].to_dict("records"))
ins = qd.instruments.get("600519.SH")
print("元数据名称",ins.get("name"),"上市日期",ins.get("ext",{}).get("listing_date"))

def compare_universe(returned_symbols, expected_symbols):
    got = set(pd.Series(returned_symbols).dropna())
    expected = set(expected_symbols)
    return {"missing":sorted(expected-got),"unexpected":sorted(got-expected)}
# expected_symbols须来自同一日期、同一市场口径的权威清单，未提供时不宣称覆盖率。
# coverage = compare_universe(symbols, expected_symbols)
```

脚本先排序并验证价格，再计算相邻观察收益，避免乱序和默认填值改变最大涨跌。注意“相邻观察”不自动等于相邻交易日，若有缺口还需日历核对。代码只报告待查项目，不把一条经验线当错误标签。

客户端接收时间不是行情更新时间。若要确认快照新鲜度，应使用真实字段契约中的交易时点与服务更新信息；不能以本机刚收到响应就断言它是最新市场状态。

## 3. 历史5565、12和8.6%分别能说明什么

一组历史演示记录CN_Stock约5565只、零成交约12只、600519前复权250根日线最大相邻绝对变化约8.6%，元数据曾列贵州茅台上市日2001-08-27。它们是历史输入记录，本次没有查询或复算，不能作为当前结果或完整覆盖证明。

零成交可能来自停牌、尚未开盘、无成交、陈旧快照或其他状态；缺失值也不是零。停牌需要同日期的正式交易状态核验，不应把volume=0的数量直接标题化为停牌数量，更不应删掉它们后宣布数据干净。

数量一致仍可能缺A多B，因此代码提供代码集合差。真正覆盖率要求一份同日、同市场定义的权威完整清单，还要区分已上市、已退市、暂停上市和账号不可读等边界。

## 4. 异常跳变是线索，不是裁决

超过30%的变化可作为待查线索，但不同板块、上市阶段、公司行动、停复牌间隔和数据缺口都可能影响结果，不能一律认定复权错误。反过来，最大变化只有8.6%也不证明没有小幅偏差、缺数或错误因子。

抽查应使用一致标的、周期、截止日、复权基准、币种和字段单位，同独立授权来源或正式事件资料比较，并记录差值及容忍度。只比较最新价无法检验全部历史调整。

严肃回测需要退市和点时标的，当前仍上市的样本可能有幸存者偏差，偏差大小与方向也需具体研究。历史深度、修订政策、缺失解释和数据版本都应进入验收记录；一段单股检查不能扩展为全市场准确性承诺。

## 5. 常见问题（FAQ）

**Q：1. 全A股到底应有多少只？**

**A：** 会随上市退市和市场范围变化，约5565只是旧演示。先明确日期、板块、退市范围与账号权限，再比较代码集合；不要把某个固定行数当覆盖标准。

**Q：2. 怎样知道复权是否正确？**

**A：** 核对同口径独立价格与公司行动，比较多日期和事件附近的序列，并审计因子和基准。异常跳变能提示排查，但平滑并不自动证明价格正确。

**Q：3. 行情SDK是否也提供完整财务或另类数据？**

**A：** 本篇功能范围是行情与相关元数据，不扩大为财报、北向、龙虎榜或历史指数成分等服务。这些应从明确的专门来源获取，并核对授权和可知时点。

## 6. 小结

可用的数据验收应留下四类证据和每项边界。先查代码集合、日期和字段，再查状态与事件，最后做同口径交叉验证；把历史演示和本次未运行项讲清楚，比用一个数量或最大涨跌得出整体结论更可靠。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
