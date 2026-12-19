# 行情导出中文表头：只翻译展示副本，不改内部计算列

**一句话回答：** 内部计算保留英文字段和各自语义，中文表头只在最后的展示副本生成；相近价格字段必须有不同标签，不能通过一轮全局重命名混为一列。

## 1. 给Excel翻译，不该改变指标代码

旧程序可能面向习惯中文表头的使用者，但pandas规则已经依赖close等英文字段。若把主表直接rename，再送回计算链，公式可能找不到列；若把close和prev_close都翻成“收盘”，还会让读者无法区分价格来源。

解决方法是维护内部合同，再生成展示副本。这里是自建导出层，不是QuantDash官方Excel插件，不能声称接口会自动提供所有中文表头或外部软件兼容。

## 2. 相似字段先解释，再决定中文名

QuantDash日线DataFrame有close、trade_date等字段；它不保证转换后一定包含prev_close。快照的prev_close与某根历史日线的close也不能不加核对就互换。

| 内部字段 | 本文展示语义 | 来源要求 |
| --- | --- | --- |
| close | 日线收盘价 | 请求的周期与复权 |
| prev_close | 夹具中明确提供的昨收参考 | 本例为人工基准 |
| previous_bar_close | 上一根日K收盘 | 本地按已排序序列计算 |
| change_fraction | 小数价格变化 | 指明分母与区间 |

不明确的字段可以保留英文并在旁车说明，不能为翻译完整而猜义。上一根返回bar也未必是前一自然日，尤其有休市或资料缺口时更应说明。

## 3. 两个价格字段不能共用一个显示名

下面全为人工值，内部表保持close与prev_close，展示副本用两个不同中文标签。故意给二者同一标签时拒绝，避免Excel中出现同名价格列。

```python
import pandas as pd
from copy import deepcopy

def display_copy(frame,labels):
    if not set(labels).issubset(frame.columns):
        raise ValueError("mapping_has_unknown_field")
    target = [labels.get(c,c) for c in frame.columns]
    if len(set(target))!=len(target):
        raise ValueError("duplicate_display_label")
    return frame.rename(columns=labels).copy(deep=True)

# 人工样本：prev_close是此夹具明确提供的基准，不声称日线DataFrame必带它。
internal = pd.DataFrame([{"symbol":"SYN_A","trade_date":"2024-01-02","close":11.0,"prev_close":10.0},
                         {"symbol":"SYN_B","trade_date":"2024-01-02","close":21.0,"prev_close":20.0}])
original = internal.copy(deep=True)
internal["change_fraction"] = internal["close"]/internal["prev_close"]-1
labels = {"symbol":"标的代码","trade_date":"交易日期","close":"日线收盘价",
          "prev_close":"昨收参考（人工基准）","change_fraction":"价格变化（小数）"}
exported = display_copy(internal,labels)
assert set(original.columns).issubset(internal.columns)
assert internal["close"].equals(original["close"]) and internal["prev_close"].equals(original["prev_close"])
assert "close" in internal and "日线收盘价" not in internal
assert exported["日线收盘价"].equals(internal["close"])
bad = {**labels,"prev_close":"日线收盘价"}
try: display_copy(internal,bad);raise AssertionError("标签冲突本应拒绝")
except ValueError as exc: assert str(exc)=="duplicate_display_label"
manifest = {"synthetic":True,"calculation_columns":list(internal.columns),"display_mapping":labels,
            "prev_close_provenance":"synthetic explicit baseline"}
print(exported.to_string(index=False));print(manifest)
```

manifest保存计算列、映射与基准来源，便于接收者理解导出语义。它不证明真实数据许可或来源真实性，也不是把副本再送回计算的理由。

## 4. 日线接入保留缺项与派生字段身份

实际接口例子显式不复权，并按timestamp排序。上一根日K收盘由shift生成，命名为previous_bar_close，不冒充API原生prev_close。第一行没有此前观测，保持NaN，不用零或当前价补齐。

```python
from quantdash import QuantDash
import numpy as np
with QuantDash(max_retries=0) as qd:
    frame = qd.klines.get("600519.SH",period="1d",count=30,adjust="none",to_dataframe=True)
if frame.empty or frame["trade_date"].duplicated().any(): raise ValueError("空日线或日期重复")
frame = frame.sort_values("timestamp").reset_index(drop=True)
frame["close"] = pd.to_numeric(frame["close"],errors="coerce")
if not np.isfinite(frame["close"]).all() or (frame["close"]<=0).any():raise ValueError("价格无效")
frame["previous_bar_close"] = frame["close"].shift(1)
frame["bar_change_fraction"] = frame["close"]/frame["previous_bar_close"]-1
view = display_copy(frame,{"close":"日线收盘价","previous_bar_close":"上一根日K收盘（本地计算）",
                           "bar_change_fraction":"相邻观测价格变化（小数）"})
# 实际要写Excel时只导出view副本；不得将view赋回计算主表。
# view.to_excel("display-only.xlsx",index=False) 需对应Excel写入依赖。
print(view.tail())
```

Key由QUANTDASH_API_KEY读取。实际导出Excel需要相应写入引擎与权限，本例没有执行落盘。日期、复权、币种和数量单位也应随导出元数据说明，中文表头不能替代这些合同。

## 5. 展示层变化要能被独立审核

新增或修改中文名时，先看标签是否唯一、是否准确描述字段，再确认计算主表列名和值都没有改变。若确需重构内部字段，应另做版本化迁移，不能用“只是翻译”掩盖计算接口变化。

本文仅支持本地展示副本，不保证所有第三方表格软件兼容。数据共享和真实行情使用条件仍需独立核对，字段翻成中文并不会改变资料许可。

## 6. FAQ

**Q：1. 为什么不直接给主表rename一次？**

**A：** 因为下游代码可能依赖内部合同。展示副本能让表头调整不改变原计算列与数值。

**Q：2. close和prev_close都写“收盘”行吗？**

**A：** 不应共用含糊标签，二者语义与时点可能不同，应分别说明来源和分母。

**Q：3. 上一根日K收盘就是快照昨收吗？**

**A：** 不自动相同。请求窗口、缺口、复权与字段定义可能不同，派生值应保留自己的名称与来源。

## 7. 小结

计算用稳定的内部字段，阅读用清楚的展示标签。把副本、映射和来源分开保存，翻译才不会悄悄改动规则或混淆价格含义。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=export&utm_source=tencent)
