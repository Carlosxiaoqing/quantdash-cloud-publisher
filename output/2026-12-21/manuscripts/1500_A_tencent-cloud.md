# pandas收益出现无穷大：按标的保存分母、前值日期与错误状态

**一句话回答：** 先保留原始行和前值来源，按symbol分组配对；只有当前价与前一观测价均有限且为正才计算比值，其余保留明确错误状态。

## 1. 无穷大先是输入问题，不是极端收益

回测表出现inf时，直接把收益裁剪到某个区间，会把零分母、缺值填充或跨标的配对藏进看似平滑的结果。一旦把错误行删除，又可能失去定位这次计算究竟引用了哪根bar的线索。

应先锁定价格口径，再按代码和日期排序，把当前值与前值日期一起保存。这里仅计算相邻已观测bar的价格变化，不保证它们一定相邻交易日，更不把它当个人账户投资回报。

## 2. 前值应带来源键，不只带数字

长表里的shift如果没有groupby，后一只股票可能沿用前一只的收盘价。即使分组正确，零值、缺值和历史缺bar也需要分别说明。不能用fillna(0)把“不知道”变成可计算的价格。

| 检查 | 保留状态 |
| --- | --- |
| 当前价缺失、非有限或非正 | invalid_current |
| 每个标的第一根观测 | no_previous_bar |
| 有前一行但前价无效 | invalid_previous |
| 两端有限正数 | pair_ready，继续算比值 |

前一观测不是接口原生prev_close，也不保证等于上一交易日收盘。存在日期间隔时，应配合独立交易日历判断；未核清间隔前，不把bar_return命名成固定一天收益。

## 3. 把零价与缺值都放进人工样本

SYN_A依次含零价、缺价和恢复后的价格，SYN_B有自己的两根观测。预期只有两组有效配对，所有错误行仍留在报告中；代码没有执行真实数据读取。

```python
import pandas as pd
import numpy as np
rows=[("SYN_A","2024-01-02",10),("SYN_A","2024-01-03",0),
      ("SYN_A","2024-01-04",12),("SYN_A","2024-01-05",None),
      ("SYN_A","2024-01-08",13),("SYN_A","2024-01-09",14),
      ("SYN_B","2024-01-02",20),("SYN_B","2024-01-03",22)]
source=pd.DataFrame(rows,columns=["symbol","trade_date","close"])
def checked_returns(data):
    f=data.copy();f["trade_date"]=pd.to_datetime(f["trade_date"],format="%Y-%m-%d",errors="raise").dt.strftime("%Y-%m-%d")
    if f.duplicated(["symbol","trade_date"]).any():raise ValueError("duplicate_bar")
    f=f.sort_values(["symbol","trade_date"]).reset_index(drop=True)
    f["close_raw"]=f["close"];f["close"]=pd.to_numeric(f["close"],errors="coerce")
    group=f.groupby("symbol",sort=False)
    f["prev_close_observed"]=group["close"].shift(1)
    f["prev_trade_date"]=group["trade_date"].shift(1)
    current=np.isfinite(f["close"]) & f["close"].gt(0)
    previous=np.isfinite(f["prev_close_observed"]) & f["prev_close_observed"].gt(0)
    f["state"]=np.select([~current,f["prev_trade_date"].isna(),~previous],
                         ["invalid_current","no_previous_bar","invalid_previous"],default="pair_ready")
    f["bar_return"]=np.nan
    good=current & previous
    f.loc[good,"bar_return"]=f.loc[good,"close"]/f.loc[good,"prev_close_observed"]-1
    if not np.isfinite(f.loc[good,"bar_return"]).all():raise ValueError("arithmetic_overflow")
    return f
out=checked_returns(source)
assert out["bar_return"].notna().sum()==2
assert out.loc[out["trade_date"]=="2024-01-04","state"].eq("invalid_previous").all()
assert out.loc[(out["symbol"]=="SYN_A")&(out["trade_date"]=="2024-01-08"),"state"].iloc[0]=="invalid_previous"
assert np.isfinite(out["bar_return"].dropna()).all()
print(out[["symbol","trade_date","close_raw","prev_trade_date","prev_close_observed","state","bar_return"]])
```

## 4. 批量SDK结果按实际字典展开

QuantDash 0.1.0的批量DataFrame转换实际返回代码到DataFrame的字典。下面逐个核对代码身份，缺失或空表记录状态，不创造零价行。Key来自QUANTDASH_API_KEY，例子未联网运行。

```python
from quantdash import QuantDash
import pandas as pd
symbols=["600519.SH","000001.SZ"]
with QuantDash(max_retries=0) as qd:
    result=qd.klines.batch(symbols,period="1d",count=10,adjust="none",to_dataframe=True)
frames=[];status={}
for symbol in symbols:
    frame=result.get(symbol)
    if frame is None or frame.empty:
        status[symbol]="missing_or_empty";continue
    if not frame["symbol"].eq(symbol).all():raise ValueError("symbol_identity_mismatch")
    frames.append(frame[["symbol","trade_date","close"]]);status[symbol]="observed"
if not frames:raise ValueError("no_observations")
report=checked_returns(pd.concat(frames,ignore_index=True))
print(status);print(report.tail())
```

period与adjust显式固定，只能约束请求口径；返回窗口、代码权限和历史覆盖仍需核对。把多个代码拼成长表后再统一计算，也必须保留分组，否则会把数据组织变化误当成价格变化。

## 5. 有效算式之外仍要追查异常原因

数值为正不等于业务上正确；价格修订、复权不一致和证券身份问题仍可能需要进一步核查。对于错误行，应保留源文件/请求参数、原始close_raw、当前键和前值键，再回到数据层调查，而不是给出零收益维持曲线连续。

本文不支持用裁剪来“修好”坏输入，也不把缺行判断成0收益。一次有限数检查通过，只说明本次算式有可用分母；策略费用、交易可执行性和未来信息仍需单独审查。

## 6. FAQ

**Q：1. 把inf换成0不就能继续了吗？**

**A：** 这样会抹掉无效分母，把未确认的数据写成零收益，应该保留错误并追查输入。

**Q：2. 分组shift得到的就是昨收吗？**

**A：** 它只是前一条返回观测的收盘，是否相邻交易日以及复权口径仍需核查。

**Q：3. 为什么保留close_raw？**

**A：** 便于定位转换前输入以及对应来源行，数值转换失败时尤其不能只剩一个NaN。

## 7. 小结

先给每个分母一个来源，再给每行一个状态。只有有效配对进入算式，异常输入才不会被漂亮的收益曲线吞掉。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=returns&utm_source=tencent)
