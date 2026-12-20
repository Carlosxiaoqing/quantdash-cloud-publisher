# 旧CSV和新日线价格不一样，怎样分清小数差、日期错位与口径问题？

**一句话回答：** 先问两条价格是否属于同一标的、同一天和同一口径，再讨论差多少；差异的形状提供线索，不替代来源说明。

## 1. 看起来只差一点，并不代表问题很小

换掉旧网页CSV后，最自然的做法是随手抽几天收盘价。数值接近时就放心，差得多时又想选一个“更准”的来源。但价格比较之前，旧文件究竟保存了什么往往还没有被确认。

文件可能在不同时间导出、采用不同复权或日期标记。这里不评价供应商精度，而是给出一份能把疑点留下的对照表。旧文件授权和导出规则不明确时，要先承认它是待核材料，而不是由新接口替它补齐出处。

## 2. 三种差异应留下不同证据

同一天同一代码才能进入价格对照。外连接还能保留单边日期，重复键则应直接拒绝。价格口径未对齐时，不适合用一个宽松误差阈值强行判为相同。

| 看见什么 | 下一步查什么 |
| --- | --- |
| 只有一个细小小数差 | 旧文件舍入规则、修订情况 |
| 两端缺行且中间整段不合 | 日期含义、时区与错位 |
| 很多日期出现近似偏差 | 复权、币种、资料版本 |

即使误差符合两位显示的量级，也不能说原因已经确定。报告里应使用“候选”这样的状态，把事实与解释分开。

## 3. 先让人工错误暴露出来

同一段价格用三份修改副本测试：一个值改变0.004、日期整体错一格、所有OHLC加上固定差值。下面只是人工观测键，不是对真实交易日和服务准确率的测量。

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

## 4. 真实日线只作为另一侧资料

显式period和adjust可以使新侧口径清楚。旧CSV则应先确认自己的定义，再提供给比较函数。缺少精度证据时保持rounding_bound=None，宁可保留待复核。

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

认证由环境变量QUANTDASH_API_KEY提供，不把它存进CSV。当前账户能否读取所选窗口仍需独立确认，示例未调用真实服务，也没有为两边缺失日期补造价格。

## 5. 一致的部分与尚未解释的部分一起交付

与其只展示平均误差，不如保留逐日两侧OHLC、键匹配情况和最大绝对差，再把可能原因列成复核清单。平均值会压低局部问题的可见性，也解释不了为何日期对不上。

这套方法不代表全接口质量验收。OHLC匹配不能证明量额、覆盖和实时性；发现日期偏移也不能自动移行修复。每一次修订都应说明依据并保留旧对照，避免比较程序自己制造“已经一致”的结论。

## 6. FAQ

**Q：1. 小差异能直接忽略吗？**

**A：** 只有符合你预先规定且有依据的合同才可接受；未解释的小差异仍应留在记录中。

**Q：2. 找到错一格的样子能自动挪日期吗？**

**A：** 不能，先核日期定义与来源，再单独做有记录的修订。

**Q：3. 为什么保留单边缺行？**

**A：** 因为缺少哪些日期本身就是迁移证据，删掉会让比较只看到好看的部分。

## 7. 小结

把价差变成可追踪的记录，比选一个看起来更可信的数字更有用。解释可以逐步补齐，两侧事实应始终保留。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
