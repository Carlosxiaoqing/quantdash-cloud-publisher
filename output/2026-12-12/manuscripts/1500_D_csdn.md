# 复权价与同花顺对不上：五种adjust口径、共同日期和事件审计

**一句话回答：**先对齐前后复权、比例或加法、基准与事件版本，再判断价格差异。口径差异可以解释很多情况，却不能预先排除数据错误；事件因子应先审计含义，不直接累乘当作SDK复权算法。

## 1. 先拆开口径，再比较同一个观察

前复权通常以较新基准调整历史，后复权采用较早基准，但具体锚点由数据服务定义，不一定是当前查询片段的最后或第一行。比例调整与加法调整也不能混为同一组乘法因子。公司行动新事件、历史修订与缓存更新时间都会影响结果。

不能因为AKShare与同花顺不同就断言一方错误，也不能相反地说“几乎都没有错”。需要查看各自接口文档、交易日期、币种、价格精度、复权基准和事件处理，再做同口径对照。网页或SDK的名称本身不是质量证明。

## 2. 保留五种模式和历史示例的范围

| adjust | 含义 | 一组历史末日显示记录 |
| --- | --- | --- |
| none | 不复权报价 | 1257.12 |
| forward | 比例前复权 | 1257.12 |
| backward | 比例后复权 | 9641.55 |
| forward_additive | 加法前复权 | 该历史表未提供数值 |
| backward_additive | 加法后复权 | 该历史表未提供数值 |

这些是600519的一组旧记录，本次没有复算或确认其日期，不能当作当前收盘。该例forward末价等于raw，说明当时锚点关系；不能直接把它写成任意截取区间的最后一价都必然相等。后复权数值较高也不等于真实现金分红再投资后的可实现总收益。

## 3. SDK显式复权，事件记录用于核对

```bash
python -m pip install quantdash pandas numpy
# 使用QUANTDASH_API_KEY环境配置，不显示凭证。
```

```python
from quantdash import QuantDash
import pandas as pd
import numpy as np
import json, hashlib, datetime as dt
import importlib.metadata
from pathlib import Path
qd = QuantDash()
symbol = "600519.SH"
modes = ["none","forward","backward","forward_additive","backward_additive"]
frames = {}
for mode in modes:
    raw = qd.klines.get(symbol,period="1d",count=250,adjust=mode,to_dataframe=True)
    if raw is None or raw.empty:
        raise ValueError(mode+"无数据，不能继续声称五口径完整对照")
    d = raw[["trade_date","close"]].copy()
    d["trade_date"] = pd.to_datetime(d["trade_date"],errors="raise")
    if d["trade_date"].isna().any() or d["trade_date"].duplicated().any():
        raise ValueError(mode+"日期异常")
    d["close"] = pd.to_numeric(d["close"],errors="raise")
    if not np.isfinite(d["close"]).all():
        raise ValueError(mode+"含非有限价格")
    # 加法调整可能产生非正历史值，先保留审计，不用于对数/比例收益。
    frames[mode] = d.sort_values("trade_date").set_index("trade_date")
comparison = pd.concat({mode:d["close"] for mode,d in frames.items()},axis=1)
print(comparison.tail(5))
print("各口径缺失观察",comparison.isna().sum().to_dict())
last_common = comparison.dropna().tail(1)
if not last_common.empty:
    row = last_common.iloc[0]
    print("最后共同观察",last_common.index[0],
          "forward-raw",float(row["forward"]-row["none"]))
else:
    print("没有共同日期，不能比较")

ex = qd.klines.ex_factors([symbol],to_dataframe=True)
if ex is None or ex.empty:
    print("未返回事件；不据此断言没有公司行动")
else:
    required = ["trade_date","ex_factor"]
    if not set(required).issubset(ex.columns):
        raise ValueError("事件字段与预期不一致，需核对接口契约")
    events = ex.copy()
    events["trade_date"] = pd.to_datetime(events["trade_date"],errors="raise")
    print(events.sort_values("trade_date").tail(5)[required])

run_id = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
folder = Path("adjustment-audit")/run_id
folder.mkdir(parents=True,exist_ok=False)
hashes = {}
for mode,d in frames.items():
    blob = d.reset_index().to_json(orient="records",date_format="iso",force_ascii=False)
    (folder/(mode+".json")).write_text(blob)
    hashes[mode] = hashlib.sha256(blob.encode()).hexdigest()
if ex is not None:
    blob = ex.to_json(orient="records",date_format="iso",force_ascii=False)
    (folder/"ex-factor.json").write_text(blob)
    hashes["ex-factor"] = hashlib.sha256(blob.encode()).hexdigest()
(folder/"manifest.json").write_text(json.dumps({"symbol":symbol,"count":250,"period":"1d",
    "modes":modes,"received_at_utc":run_id,
    "sdk_version":importlib.metadata.version("quantdash"),"response_sha256":hashes},ensure_ascii=False))
```

每种口径先验证日期并排序，再按日期索引拼接。没有共同日期就不能逐行比较；即使有共同日期，也要核对它们是否代表同一个已完成周期。加法调整历史价格可能为非正，不能直接套对数收益或普通比例收益公式。

ex_factor是事件记录的字段名称，不自动等于连续累计调整系数；它是否包含分红、配股等具体语义，需以真实契约确认。这里仅展示事件审计，不虚构一段“逐因子相乘”算法来保证还原SDK价格。

## 4. 如何让历史研究真正可复核

同一条分析序列必须保持统一口径，不把A源前复权与B源原始价直接拼接。确需融合来源时，应在一致字段、时点和调整定义下重新核对，而不是把换源当作无缝替代。

保存原始价与adjust参数有帮助，但未来用相同参数重取仍可能因新事件或修订得到不同历史。应冻结当次原始响应、事件版本、取数时刻、SDK版本、基准说明和哈希；示例保存五口径对照快照，正式研究还需要原始OHLC、量额和完整字段契约的版本管理。

代码中的默认模式不应成为隐含研究条件。即使某版本接口默认forward，仍建议显式指定并记录版本；对齐后若仍有差异，应继续调查舍入、事件遗漏或数据错误，而不是宣布“哪家准的问题自然消失”。

## 5. 常见问题（FAQ）

**Q：1. AKShare和同花顺的复权价不同，该信谁？**

**A：** 先取得双方明确的调整方式、锚点、事件和日期，做同口径比较。差异可能是定义也可能是错误，不能只凭来源名称先判对错，也不能未经核对断言两者都正确。

**Q：2. 不写adjust时是什么口径？**

**A：** 这套接口说明以forward为默认前复权，但默认行为仍需和实际安装SDK版本核对。研究代码直接写明adjust并记录版本，避免把隐含默认当成永久契约。

**Q：3. 怎样保存才能复现过去结果？**

**A：** 保留当次不复权输入、事件响应、调整定义与基准、软件版本和输出哈希，最好保存不可覆盖批次。只写none加一个参数、以后再重取，无法抵抗数据修订和事件变化。

## 6. 小结

复权对照的结论必须落在共同日期和明确契约上。统一口径能排除一类差异，事件审计与版本快照则帮助定位剩余差异；两者都不能代替对数据错误的继续核验，也不能把复权价等同于真实交易与现金收益。

## 7. 参考

- [QuantDash Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
