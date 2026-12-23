# AI总结板块涨跌前，先展示明确样本、有效分母与缺失记录

**一句话回答：** 固定样本名单并展示请求数、有效数、缺失项和观察时点，行业或板块归属另核；局部快照不支持整个板块都上涨的结论。

## 1. 把总结范围写进数据结构

一个自选列表里几只股票上涨，和科创板、创业板整体上涨不是同一道问题。哪怕返回的每条价格都正确，样本选择、缺失情况、比较基准和权重也会决定最终表述。不能让模型看到几个上涨字段，就把主语换成整个市场。

本文实现的是自建摘要工具的输入验收，不提供行业成分股数据库。假设名单由用户事先确认，报告要保留来源与版本；模型只能请求允许名单，不得自行追加看起来能支撑结论的标的。

## 2. 接口字段与外部归属分开

QuantDash quotes.get可按symbols查询快照，instruments.get可读取标的信息；region可帮助确认市场，但不等于行业或板块归属。exchange也不能未经枚举核实就直接当科创板、创业板标签。

| 层次 | 示例内容 | 验收要求 |
| --- | --- | --- |
| 样本合同 | 五只完整代码及名单版本 | 不重复、不扩张 |
| 行情观察 | last_price、prev_close、timestamp | 有限值、基准有效 |
| 标的信息 | symbol、region | 与名单对应 |
| 外部分类 | 独立提供的板块归属 | 保留来源，不由代码前缀猜 |
| 语言结论 | 本次有效样本中几只上涨 | 引用有效分母 |

## 3. 五只样本中的一条缺失如何展示

以下为完全人工构造的名单和价格，代码将缺失项单列，拒绝重复快照，分母只使用通过校验的观察。

```python
import math

def sample_report(symbols, quotes, metadata, membership):
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError("sample must be nonempty and unique")
    qmap, mmap = {}, {}
    for item in quotes:
        symbol = item.get("symbol")
        if symbol in qmap:
            raise ValueError("duplicate quote")
        qmap[symbol] = item
    for item in metadata:
        symbol = item.get("symbol")
        if symbol in mmap:
            raise ValueError("duplicate instrument")
        mmap[symbol] = item
    valid, missing = [], []
    for symbol in symbols:
        quote, instrument = qmap.get(symbol), mmap.get(symbol)
        if not quote or not instrument or instrument.get("region") != "CN":
            missing.append({"symbol": symbol, "reason": "quote_or_market_unconfirmed"})
            continue
        a, b = quote.get("last_price"), quote.get("prev_close")
        if (any(isinstance(x, bool) or not isinstance(x, (int, float))
                or not math.isfinite(x) for x in [a, b]) or b <= 0
            or a <= 0 or isinstance(quote.get("timestamp"), bool)
            or not isinstance(quote.get("timestamp"), int) or quote["timestamp"] <= 0):
            missing.append({"symbol": symbol, "reason": "invalid_observation"})
            continue
        valid.append({"symbol": symbol, "timestamp": quote["timestamp"],
                      "return": a/b-1, "external_group": membership.get(symbol)})
    return {"scope": "explicit_sample_only", "requested_count": len(symbols),
            "valid_count": len(valid), "missing": missing, "observations": valid,
            "up_count": sum(x["return"] > 0 for x in valid),
            "market_conclusion_allowed": False}

symbols = ["S1.SH", "S2.SZ", "S3.SH", "S4.SZ", "S5.SH"]
quotes = [{"symbol": s, "last_price": 101, "prev_close": 100,
           "timestamp": 1767225600000} for s in symbols[:-1]]
metadata = [{"symbol": s, "region": "CN"} for s in symbols]
report = sample_report(symbols, quotes, metadata, {"S1.SH": "synthetic_group"})
assert report["requested_count"] == 5 and report["valid_count"] == 4
assert report["up_count"] == 4 and not report["market_conclusion_allowed"]
```

例子只允许说“五只请求样本中，四只取得有效记录，四只有正的该口径变化”。它没有平均加权，也没有计算指数收益。timestamp只是逐条记录的观察时点，实际跨证券可能不同步，报告还应按业务要求设新鲜度门槛，不能因同在一批就当同时成交。

## 4. 真实接入先核请求，再核实际返回

安装quantdash并配置QUANTDASH_API_KEY后，可单独执行以下连接方式。

```python
from quantdash import QuantDash
qd = QuantDash()
symbols = ["600519.SH", "000001.SZ"]  # replace only with the approved sample
quotes = qd.quotes.get(symbols=symbols, to_dataframe=False)
instruments = qd.instruments.get(symbols)
print(len(quotes), len(instruments))
```

原始快照为字典列表，标的列表查询也返回列表。实际结果仍须按symbol对齐，不按位置zip；漏项不应用前一个价格填补。本文未执行联网调用，不证明当前账户覆盖任何板块。外部分组只作为额外输入，不能从接口调用成功推断它已正确。

## 5. 让模型输出能被审核的一句话

建议摘要先显示scope、请求名单、有效数量和缺失数量，再解释观察。模型输出须引用本次证据编号，涉及“板块整体”“全市场”时，宿主应拒绝或改成可核验的有限样本表述。单靠关键词过滤不能证明语义绝对安全，应优先用固定模板渲染数量和范围。

模型也不能把快照比例当成可投资的板块收益。要做板块统计，还需要独立核实成分股、权重、时点、变更及缺数政策。本文不代表这些数据已经具备，也不生成投资建议。

## 6. FAQ

**Q：1. 五只都上涨，为什么不能说板块都涨？**

**A：** 样本不必覆盖总体，也可能有选择偏差；结论应限定在这次名单和有效观察范围。

**Q：2. instruments有region，能直接分科创板吗？**

**A：** 不能。region描述市场范围，不提供足够的板块成员证明，归属需独立核实。

**Q：3. 缺一只时用其上次价格行不行？**

**A：** 只有业务明确采用陈旧值政策并标注才可讨论；不能静默替代后仍称同一时点观察。

## 7. 小结

先展示分母，再允许总结。样本、缺失、归属和时点清楚后，读者才能判断一句“上涨”究竟覆盖了哪些记录，而不是被语言扩大了范围。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
