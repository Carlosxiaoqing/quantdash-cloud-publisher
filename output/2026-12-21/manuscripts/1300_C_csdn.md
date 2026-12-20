# 美股周线迁移：为原价展示和调整价研究建立两份合同

**一句话回答：** 迁移周线前，先把原价展示与调整价研究分流，记录旧库版本和实际参数；两边都叫close，不代表可以互换。

## 1. 默认设置变化会改变研究问题

从yfinance旧报表切换读取层时，风险不只是函数名不同。旧脚本可能显式配置过调整参数，也可能依赖某个版本的默认选择。只记住“以前下载的是周线”，不足以确定原价还是调整价。

本文不声明yfinance当前默认值，而是要求从本地版本、脚本和实际调用记录恢复合同。周线原价可以用于价格展示，但本人持仓成本仍来自独立账本；发生拆分或份额变化时，不能仅用周收盘价重新定义成本。

## 2. 给每条数据流加上用途标签

QuantDash 0.1.0的周期枚举含1w，adjust可显式传none、forward等值。这只证明客户端可表达请求，不保证某账户在某市场、日期均有完整资料。

| 用途 | 本文选择 | 额外要求 |
| --- | --- | --- |
| 原价行情展示 | 1w、none | 日期、币种一致 |
| 调整价格研究 | 1w、forward | 调整定义及窗口版本明确 |
| 本人持仓成本 | 独立成交与份额账本 | 不从周线推导 |

研究选择forward是此例自己的合同，不表示所有研究只能用这种调整。两家同名调整也不保证算法相同；涉及分红、拆分和修订的等价性必须另外核实。

## 3. 人工变价序列让口径差异可见

两条四周人工价格刻意不同。W3原价变化为负50%，另一条人工调整序列变化为0；这只是说明输入改变会改变算式，不是实际拆分事件或任何供应商计算结果。

```python
import pandas as pd
import math
# 人工变价历史；不是AAPL真实走势，也不代表任何供应商的复权公式。
raw=pd.DataFrame({"week":["W1","W2","W3","W4"],"close":[100.,102.,51.,52.]})
adjusted=pd.DataFrame({"week":["W1","W2","W3","W4"],"close":[50.,51.,51.,52.]})
bundle={"display":{"basis":"raw","adjust":"none","currency":"USD","frame":raw},
        "research":{"basis":"adjusted","adjust":"forward","currency":"USD","frame":adjusted}}
def select(purpose,streams):
    wanted={"display":("raw","none"),"research":("adjusted","forward")}[purpose]
    item=streams[purpose]
    if (item["basis"],item["adjust"])!=wanted:raise ValueError("basis_mismatch")
    if item["currency"]!="USD" or item["frame"]["week"].duplicated().any():raise ValueError("contract_mismatch")
    frame=item["frame"].copy()
    if not frame["close"].map(lambda x:pd.notna(x) and math.isfinite(x)).all() or (frame["close"]<=0).any():raise ValueError("invalid_close")
    frame["price_change"]=frame["close"]/frame["close"].shift(1)-1
    return frame
shown=select("display",bundle);study=select("research",bundle)
assert shown.loc[2,"price_change"]==-0.5 and study.loc[2,"price_change"]==0
bad={**bundle,"display":bundle["research"]}
try:select("display",bad);raise AssertionError("口径本应拒绝")
except ValueError as e:assert str(e)=="basis_mismatch"
print(shown);print(study)
```

## 4. 真实读取时把参数写进记录

Key由QUANTDASH_API_KEY读取。下面打印安装版本，并分别请求两种显式口径；没有执行真实查询，返回根数、实际日期与权限须运行者核对。

```python
from quantdash import QuantDash
from importlib.metadata import version,PackageNotFoundError
print({"quantdash_version":version("quantdash")})
try:old_version=version("yfinance")
except PackageNotFoundError:old_version="not_installed"
print({"legacy_library_version":old_version})
# 旧脚本参数还需从自己的配置/调用记录核对，不能凭库版本猜auto_adjust等设置。
with QuantDash(max_retries=0) as qd:
    display=qd.klines.get("AAPL.US",period="1w",count=12,adjust="none",to_dataframe=True)
    research=qd.klines.get("AAPL.US",period="1w",count=12,adjust="forward",to_dataframe=True)
for name,frame in [("display",display),("research",research)]:
    if frame.empty or frame["trade_date"].duplicated().any():raise ValueError(name+"_window_invalid")
    print(name,frame[["timestamp","trade_date","close"]].tail())
```

导入数据后还应保存source、period、adjust、币种和观测时间，不要仅把两个DataFrame命名成old和new。若旧库已经不在环境里，不能把not_installed当作旧版本号，应从已有环境清单恢复；没有证据就保留未完成。

## 5. 价格变化不能冒充完整投资回报

周线相邻价格比值没有包含个人现金流、交易费用、税务或实际份额变化。即使用调整价，也不能不加核对就称为个人总回报。当前周若未结束，还需避免把暂时观测与完整周比较。

本文仅支持口径分流与样本检查，不证明供应商算法等价，也不保证所有美股周线可用。对于旧结果，应保留输入版本，口径修订后形成新结果，而不是用新价格覆写过去的验证。

## 6. FAQ

**Q：1. 可以把旧auto_adjust值直接改名为adjust吗？**

**A：** 不应盲目映射，先核对旧版本参数含义，再明确选择新合同。

**Q：2. 原价展示就能算出持仓成本吗？**

**A：** 不能。真实成本和拆分后的份额需要个人账本，行情价格只是独立参考。

**Q：3. 调整后周变化为0意味着没有损益吗？**

**A：** 示例只展示人工价格序列的比值，不包括实际持仓和现金流，不能推出个人损益。

## 7. 小结

先决定每条价格流服务什么用途，再选择API参数。用途、版本与价格定义一起留下，比一个无标签close列更可复现。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
