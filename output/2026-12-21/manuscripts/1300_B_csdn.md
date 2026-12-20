# 旧收盘价CSV迁移到日线API：先对键，再分类OHLC残差

**一句话回答：** 先对齐代码、日期和价格口径，再记录OHLC差异；小误差、错位与持续偏差只形成有证据的候选解释，不能据此宣布某一源更准。

## 1. 从肉眼抽看改成可复核的比较

多年CSV经常只留下日期和收盘价，却没有下载时点、是否复权及显示精度。迁移时挑几行看起来接近，很难发现一段整体错位，或者复权口径不同产生的持续残差。

先盘点旧文件能证明什么：代码、日期定义、价格类型、授权及导出规则。证据缺少就列为待复核。比较方法不能替旧文件补写这些事实，也不应为了对齐而把新价格覆盖回旧CSV。

## 2. 分类前先固定键和口径

示例只比较日线且显式不复权。旧文件若保存了调整价，应暂停直接比较，先确认口径；不能给残差设置一个很大的阈值来“验收”。

| 现象 | 可记录的证据 | 不能立刻推出 |
| --- | --- | --- |
| 小数差很小 | 符合已知舍入量级 | 一定由舍入造成 |
| 日期边缘缺一行，中段不合 | 日期偏移线索 | 应自动平移 |
| 多日差值近似固定 | 持续残差候选 | 哪一源绝对错误 |

外连接保留两边独有行，避免内连接只留下恰好匹配的部分。字段唯一性也要先检查，否则一条旧记录与多条新记录连接会放大样本。

## 3. 三种两周人工夹具

下面使用十个人工工作日键，不是实际市场日历。三组试验分别加入一笔0.004差异、整体偏移一格和OHLC持续偏差。舍入上限只有在旧文件确实采用相应规则时才能传入。

```python
import pandas as pd
import numpy as np
COLS=["open","high","low","close"]
days=pd.bdate_range("2024-01-02",periods=11).strftime("%Y-%m-%d")
base=pd.DataFrame([{"symbol":"SYN_A","trade_date":d,"open":10+i,"high":12+i,
                    "low":9+i,"close":11+i} for i,d in enumerate(days[:10])])
def compare(old,new,rounding_bound=None):
    keys=["symbol","trade_date"]
    for f in [old,new]:
        if f.duplicated(keys).any():raise ValueError("duplicate_keys")
        if not np.isfinite(f[COLS].to_numpy(dtype=float)).all():raise ValueError("invalid_price")
    out=old.merge(new,on=keys,how="outer",validate="one_to_one",suffixes=("_old","_new"),indicator=True)
    out["kind"]=out["_merge"].astype(str).map({"left_only":"only_old","right_only":"only_new","both":"unclassified"})
    both=out["_merge"]=="both"
    out["max_abs_delta"]=np.nan
    for idx in out.index[both]:
        delta=max(abs(float(out.loc[idx,c+"_old"])-float(out.loc[idx,c+"_new"])) for c in COLS)
        out.loc[idx,"max_abs_delta"]=delta
        out.loc[idx,"kind"]=("equal" if delta==0 else "rounding_consistent_candidate"
                             if rounding_bound is not None and delta<=rounding_bound+1e-9 else "review_price_basis")
    return out
small=base.copy();small.loc[1,"close"]+=0.004
r=compare(small,base,rounding_bound=0.005)
assert (r["kind"]=="rounding_consistent_candidate").sum()==1
shifted=base.copy();shifted["trade_date"]=days[1:11]
s=compare(shifted,base)
assert set(s["kind"]) >= {"only_old","only_new","review_price_basis"}
biased=base.copy();biased[COLS]=biased[COLS]+0.2
b=compare(biased,base)
assert (b["kind"]=="review_price_basis").all()
print(r[["trade_date","kind","max_abs_delta"]]);print(s[["trade_date","kind"]])
print(b[["trade_date","max_abs_delta"]])
```

## 4. 新源读取与旧文件验收分开

下面SDK调用只提供一侧数据。Key从QUANTDASH_API_KEY读取，返回实际窗口不必恰好等于旧CSV的两周；例子没有执行联网或读取用户文件。

```python
from quantdash import QuantDash
with QuantDash(max_retries=0) as qd:
    new=qd.klines.get("600519.SH",period="1d",count=20,adjust="none",to_dataframe=True)
if new.empty:raise ValueError("empty_window")
new=new[["symbol","trade_date","open","high","low","close"]].copy()
# old需来自自己有权使用且已核对日期/复权/精度合同的CSV。
# old=pd.read_csv("old-prices.csv",dtype={"symbol":"string","trade_date":"string"})
# report=compare(old,new,rounding_bound=None)  # 精度证据不足，不自动解释成舍入。
print(new.tail())
```

价格字段应保持数值，日期保留为明确格式的键。若比较美股或其他市场，还需额外核对市场日期定义和币种；不能把本例A股窗口的处理直接当作所有市场的验收结果。

## 5. 保留残差，不替两家裁判

一个字段小误差可能符合舍入，也可能是报价修订恰好落在同一量级。固定偏差也需结合复权、日期和文件生成规则解释。报告应保留两个数值、残差、来源版本和待核原因，不只给一个通过布尔值。

本文仅支持OHLC样本对照，不证明成交量、成交额、延迟或权限相同。日期偏移候选必须人工核实后形成显式修订，禁止通过自动平移把错误藏掉；未经解释的差异仍是未完成项。

## 6. FAQ

**Q：1. 两位小数的旧价可以统一用0.005吗？**

**A：** 只有确认旧数据按最近值舍入且单位相同才有这个量级依据；它仍是候选解释而非真因证明。

**Q：2. 为什么不用内连接后直接算平均误差？**

**A：** 这会丢掉两边独有日期，整体错位可能被剩余样本掩盖。

**Q：3. OHLC都一致就能验收全部接口吗？**

**A：** 不能，量额、覆盖、可用时点和其他市场需分别测试。

## 7. 小结

价差报告应展示证据与剩余疑点。对齐键、保存两侧数值、谨慎解释残差，迁移结果才可继续复核。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
