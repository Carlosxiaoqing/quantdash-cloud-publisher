# 两只ETF同样收益，最大水下时间可能完全不同：Python实现

**一句话回答：** 用同口径价格构造累计净值代理，寻找每段低于历史高水位的日起止位置，不只看跌幅，还报告连续未恢复的观察根数。

## 1. 先区分水下时间和最大回撤

最大回撤表达高点到后续低点的损失比例，水下时间则表达从离开高点直到重新达到高点要等待多久。两个序列可能最后都上升10%，却有一只在回撤区停留较久。ETF日线的二级市场收盘价格不是基金单位净值；本文用前复权比例价格建立分析代理，不代表现金流、分红实际到账或买卖回报。

| 变量 | 定义 |
| --- | --- |
| curve | 当日价格 / 第一个价格 |
| peak | 截止当日累计最高curve |
| drawdown | curve / peak - 1 |
| underwater | curve < peak |
| length | 连续处于水下的已记录日线数 |

恢复日不计入水下根数；最后一段未恢复也应保留，而不是假设下一天自然回升。若日期不连续，需要交易日历判定缺数；本文只计算已观察根数。

## 2. 完整离线函数

```python
from decimal import Decimal as D

def underwater(dates,prices):
    if not prices or len(dates)!=len(prices) or dates!=sorted(set(dates)):
        raise ValueError("日期必须唯一升序，价格非空")
    values=[D(str(x)) for x in prices]
    if any(not x.is_finite() or x<=0 for x in values):
        raise ValueError("价格无效")
    peak=values[0]; start=None; out=[]; deepest=D(0)
    for i,p in enumerate(values):
        if p>=peak:
            if start is not None:
                out.append(dict(start=dates[start],last_underwater=dates[i-1],
                                recovered=dates[i],bars=i-start))
                start=None
            peak=p
        else:
            if start is None:start=i
            deepest=min(deepest,p/peak-1)
    if start is not None:
        out.append(dict(start=dates[start],last_underwater=dates[-1],
                        recovered=None,bars=len(values)-start))
    return {"return":values[-1]/values[0]-1,"max_drawdown":deepest,
            "segments":out,"longest":max((r["bars"] for r in out),default=0)}

days=["d1","d2","d3","d4","d5","d6"]
a=underwater(days,[100,105,100,103,105,110])
b=underwater(days,[100,108,100,102,104,110])
assert a["return"]==b["return"]==D("0.1")
assert (a["longest"],b["longest"])==(2,3)
assert underwater(days,[100,110,100,103,104,105])["segments"][-1]["recovered"] is None
print(a,b)
```

示例日期是人工编号，不代表实际交易自然日。A的d3–d4为水下，d5恢复；B从d3到d5连续3根水下、d6恢复，终点同为110。若想计算日历天数或高点到恢复日的总时间，应另保存高点日期，明确周末、节假日如何处理。

## 3. 用QuantDash读取统一口径日线

安装SDK，配置自己的Key并确认ETF行情权限。以下读取两只ETF示例的60根前复权日线（未执行查询），先交集日期而不是按行号比较。

```python
from quantdash import QuantDash
qd=QuantDash()
codes=["510300.SH","510500.SH"]
series={}
for code in codes:
    frame=qd.klines.get(code,period="1d",adjust="forward",count=60,to_dataframe=True)
    if frame.empty or not frame.trade_date.is_unique:
        raise ValueError("缺失或重复日期")
    series[code]=frame.set_index("trade_date").close
common=sorted(set(series[codes[0]].index)&set(series[codes[1]].index))
if len(common)<2: raise ValueError("共同窗口不足")
for code in codes:
    print(code,underwater(common,series[code].loc[common].tolist()))
```

执行前排除未结束日线、按预期交易日历检查缺口；交集会缩短窗口，报告排除日期与有效根数，如不能一致就停止。账户实际历史覆盖和权限决定查询结果，不宣称一年之外或所有ETF均能获取。ETF市场价格曲线受溢折价等影响，不能推导真实基金投资者的净值收益。

## 4. FAQ

**Q：1. 水下区间长度越短是否一定越好？**

**A：** 只能说明在所选历史口径下较快恢复高点，也需对照深度、波动、费用和观察窗口。

**Q：2. 样本结束未恢复怎么比较？**

**A：** 保留已持续根数、结束时仍未恢复的标记；不能将其当最终总时长。

**Q：3. 不同复权方式所得指标能直接比吗？**

**A：** 不代表同口径，采用相同比例复权和一致日期再比，独立检查复权与数据限制。

## 5. 小结

同时输出累计变化、最大回撤、全部水下段和最长段。用两个可手算序列先锁定恢复规则，再让获权真实样本填入算法。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=drawdown&utm_source=csdn)
