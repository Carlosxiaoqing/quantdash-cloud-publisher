# 两只ETF最后都涨了10%，为什么持有感受可能不同？

**一句话回答：** 终点涨幅只看起点和终点，持有过程还要看价格从高点落下以后多久没有回来。

## 1. 用一个小例子把区别讲清楚

两组价格都从100到110。第一组100、105、103、105、108、110，第二组100、108、103、105、107、110。二者首尾变化同为10%。不同的是，此后第一组很快达到以前的高点，而第二组要等更多根日线才恢复108。

这里使用ETF二级市场的前复权比例价格作为研究曲线代理，不是基金单位净值；真实定投、分红、资产现金流和买卖费用都会改变实际收益。我们仅研究历史价格路径。水下区间从首次低于过去高水位开始、恢复高点的当天结束，恢复日不算水下观察值。

## 2. 在纸上标出峰值和状态

| 人工序列 | 最高点形成 | 水下区间 | 恢复 |
| --- | --- | --- | --- |
| 第一组 | d2=105 | d3 | d4 |
| 第二组 | d2=108 | d3、d4、d5 | d6 |

下面用一个按已排序日期处理的纯 Python 函数收集段落。最长并非跌幅最大，末段未恢复则仍报告截至窗口的长度。

```python
import math
def timeline(values):
    if not values or any(not math.isfinite(x) or x<=0 for x in values):
        raise ValueError("价格缺失或无效")
    high=values[0]
    begin=None
    segments=[]
    for i,x in enumerate(values):
        if x<high:
            if begin is None: begin=i
        else:
            if begin is not None:
                segments.append((begin+1,i,True,i-begin))
                begin=None
            high=max(high,x)
    if begin is not None:
        segments.append((begin+1,len(values),False,len(values)-begin))
    return segments,max((x[3] for x in segments),default=0)
first=[100,105,103,105,108,110]
second=[100,108,103,105,107,110]
print(timeline(first),timeline(second))
assert timeline(first)[1]==1
assert timeline(second)[1]==3
assert timeline([100,110,107,108])[0][-1][2] is False
```

如果要按天计算，把段的序号映射为真实交易日期，并记下每个区间对应的高点与低点。市场休市日是否计入自然日时长与“水下交易观察根数”意义不同，不要混写。

## 3. 实际研究时怎样取统一数据

通过授权账户和已安装的 QuantDash SDK 请求两只ETF，在研究代码里对齐共同日期、显式指定前复权口径，用选定窗口对照：

```python
from quantdash import QuantDash
qd=QuantDash()
names=["510300.SH","510500.SH"]
frames={}
for name in names:
    d=qd.klines.get(name,period="1d",count=60,adjust="forward",to_dataframe=True)
    if d.empty or d.trade_date.duplicated().any(): raise ValueError("检查数据")
    frames[name]=d.set_index("trade_date").close
days=sorted(set(frames[names[0]].index)&set(frames[names[1]].index))
if not days: raise ValueError("no common date")
for name in names:
    out,longest=timeline(frames[name].loc[days].tolist())
    print(name,longest,[(days[a-1],days[b-1],ok,n) for a,b,ok,n in out])
```

仍要核对所需交易日是否缺失、剔除未完结日线，比较时避免把各自不同的最早日期拼成相同收益窗口。上述真实读取未执行，权限或历史窗口不足应显示问题，不填造价格。复权价格变化不代表本人基金净值回报或投资适合性。

## 4. FAQ

**Q：1. 最高价相等是恢复还是继续水下？**

**A：** 恢复，本例定义低于此前高水位才是水下；等于高水位结束该区间。

**Q：2. 一只ETF历时较短能说明预测风险低吗？**

**A：** 不代表未来风险不同，已有观察仅限于当前历史窗口和指标。

**Q：3. 最后仍低于峰值怎么汇报？**

**A：** 显示截至末日已经持续的观察根数并标出未恢复，不把它当完整区间预测。

## 5. 小结

不能用一个终点涨幅代替历史路径。使用一致价格和日期，再加入水下时间、最大回撤与费用等不同维度，才有可解释的历史比较。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
