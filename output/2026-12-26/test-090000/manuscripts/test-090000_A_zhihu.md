# 自选股平均涨了，怎么打开列表看见的却大多是绿的？

**一句话回答：** 平均涨幅反映变化的大小，涨跌家数反映方向的分布。一只涨得足够多的股票，完全可以盖过另外三只的小幅下跌。

## 1. 把四个数字从小到大排一遍

想象你的五只自选股里有一只暂时没有报价。剩下四只的涨跌幅依次为负二、负一、负一、正十，单位都是百分点。看队伍中间，两只都跌了百分之一。看总和，正十把负四盖了过去。你眼睛看到的大多数股票和软件算出的平均值可以同时成立。

| 想知道的事|优先看|容易漏掉的条件 |
| --- | --- | --- |
| 多数股票涨了吗|涨跌数量|有没有缺报 |
| 中间位置如何|中位数|平盘也占位置 |
| 谁影响最大|移除最大项再算|必须保留完整值 |

## 2. 哪些信息能从接口中得到

如果你能在获权环境查询，先用 one 看一只股票的最新价、昨收和时间，再选择 list 读取两只。名单是你自己给出的，与服务端定义的整个市场池并非同一个研究对象。代码保留两种入口，方便检查范围；没有市场池权限时不要调用 pool。

```python
from quantdash import QuantDash

def read(scope):
    qd = QuantDash()
    if scope == "daily":
        return qd.klines.get("600519.SH", period="1d", count=1, adjust="none")
    if scope == "one":
        return qd.quotes.get(symbols=["600519.SH"])
    if scope == "list":
        return qd.quotes.get(symbols=["600519.SH", "000001.SZ"])
    if scope == "pool":
        return qd.quotes.get(universes="CN_Stock")
    raise ValueError(scope)
```

## 3. 把判断放进一个小实验

用一份虚构的五只股票名单试算。字母 E 故意不给价格。把 A 的 110 改成 103，观察哪些结果翻了方向，哪些没有改变。你会发现，即使家数和中位数相同，平均数也可以从正变负。

```python
from statistics import mean, median
from decimal import Decimal as D

def breadth(pool, prices):
    delta, missing = {}, []
    for s in sorted(set(pool)):
        if s not in prices:
            missing.append(s)
            continue
        last, prev = map(D, prices[s])
        if not (last.is_finite() and prev.is_finite() and min(last, prev) > 0):
            missing.append(s)
            continue
        delta[s] = 100 * (last / prev - 1)
    if not delta:
        return {"missing": missing}
    largest = max(delta, key=delta.get)
    rest = [x for s, x in delta.items() if s != largest]
    x = list(delta.values())
    return dict(avg=mean(x), mid=median(x), up=sum(v > 0 for v in x),
                down=sum(v < 0 for v in x), flat=x.count(0), missing=missing,
                excluded=largest, without=mean(rest) if rest else None)

print(breadth("ABCDE", {"A": ("110", "100"), "B": ("99", "100"),
                        "C": ("98", "100"), "D": ("99", "100")}))
```

## 4. 适用范围与排查顺序

这组算术仅适用于同一比较基准和有效样本。如果失联的那一只后来恢复了，前后两次平均数的成员已经不同。可以同时列一列共同的四只和恢复后的五只，把样本变化与价格变化拆开。别据此推断大盘，也不要把等权数字当成实有持仓收益。

## 5. FAQ

**Q：1. 最大的那一只正好是我的重仓股呢？**

**A：** 那就另外按期初实际权重算贡献。这里删去它是为了看榜单是否依赖单个样本，无法代替持仓分析。

**Q：2. 缺报价的股票为什么不算作没涨没跌？**

**A：** 平盘需要观察到可比较的价格。没有收到数据只说明暂时不知道，可能是停牌、权限或连接问题。

## 6. 小结

下次看自选列表，可以先读“计划五只，有效四只，一涨三跌”，然后再读平均涨幅。短短一行就能避免把均值误读成多数。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
