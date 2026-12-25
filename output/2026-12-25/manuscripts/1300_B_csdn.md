# 零安装量化入门：从已载入的日线生成涨跌平统计表

**一句话回答：** 在浏览器量研台从已加载的行情或模拟模板开始，把统计函数与取数动作分离，先验证有限值和计数，再选择是否接入自己的日线数据。

## 1. 先搞清楚“运行 Python”与“获取行情”

量研台可以作为在线 Python 练习入口。浏览器环境是否已经加载某组行情、模板是否含模拟值、是否有真实 Key，是三件不同的事。先看图表当前标的、周期、价格口径和样本长度，记录它们后再做计算。即使图表能显示历史曲线，也不能假定 Python 变量名一定叫 df 或某次查询自动发生；按页面实际提供的数据引用或导出方法取数。

下面的纯 Python 函数只接受按已核日期排序的收盘序列，因此可以将数值直接贴进练习环境。不需要先装 pandas，不联网，不冒充实时行情。模拟序列为 [10,11,11,None,9,10]。

## 2. 构建可审计的分类计数

每两个相邻有效日线观察值比较一次，收盘价较前一观察值高、低或等分别计1。如果前后任一缺失，跳过该对，不能将它补成0或跨越缺口。第一根没有前一观察值，不能算平盘。

```python
import math

def stats(values):
    counts = dict(up=0, down=0, flat=0, unavailable=0)
    def good(x):
        return type(x) in (int,float) and math.isfinite(x) and x > 0
    for a,b in zip(values,values[1:]):
        if not (good(a) and good(b)):
            counts["unavailable"] += 1
        elif b > a: counts["up"] += 1
        elif b < a: counts["down"] += 1
        else: counts["flat"] += 1
    counts["eligible"] = counts["up"]+counts["down"]+counts["flat"]
    assert counts["eligible"] + counts["unavailable"] == max(0,len(values)-1)
    return counts

sample = [10,11,11,None,9,10]
print(stats(sample))
assert stats(sample)["eligible"] == 3
assert stats(sample)["unavailable"] == 2
```

| 统计项 | 合成样本的预期结果 |
| --- | --- |
| 上涨对 | 2 |
| 下跌对 | 0 |
| 平盘对 | 1 |
| 不可比较对 | 2 |
| 有效分母 | 3 |

可以替换最后一个收盘9.5来构造下跌样本。涨跌数是日线变化对的数量，不是整个市场的涨跌股票数。若希望统计实际交易日期间隔，需要额外日历信息，不能把缺失交易日直接等同于休市。

## 3. 真行情另做一次独立取数

在可安装 SDK 的本地 Python 环境设置自己的 QUANTDASH_API_KEY，以下代码展示真实查询接入，不假定量研台自动携带凭据或装好这个 SDK。本篇没有发起查询。

```python
from quantdash import QuantDash
qd = QuantDash()
bars = qd.klines.get("600519.SH", period="1d", count=30,
                     adjust="none", to_dataframe=True)
if bars.empty or bars["trade_date"].duplicated().any():
    raise ValueError("为空或日期重复，不能统计")
prices = bars.sort_values("trade_date")["close"].tolist()
print(stats(prices))
```

函数在同一文件或练习单元中先运行。日期按SDK市场列解释，需要排除未结束当日并验证预期交易日；前复权与不复权不可混用。回溯深度、接口频率和标的权限请以账户实际返回为准。

## 4. FAQ

**Q：1. 没有 Key 可以先学计算吗？**

**A：** 可以用模拟输入先完成分类；获得实盘日线则需要相应接口权限。

**Q：2. 图表已载入数据和独立 SDK 查数有什么区别？**

**A：** 前者复用已经在页面的数据，后者触发新的获权请求，不共享当然成立的隐式环境。

**Q：3. 统计上涨次数就能测试策略收益吗？**

**A：** 不代表收益。上涨次数不衡量涨幅、持仓、成本或执行时点。

## 5. 小结

第一张表不必复杂：把输入日期与有效分母保留下来，先对照一个人工样本，再用真实读取替换合成值。计算稳定与取数成功应分别核验。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
