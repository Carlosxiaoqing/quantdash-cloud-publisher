# 能查一只股票的历史，为什么还看不到整个 A 股市场？

**一句话回答：** 单只股票的历史记录和一整个市场的当前报价回答的是两个问题。要判断卡在哪里，最好先确认同一只股票能否读到快照。

## 1. 先问自己真正需要多大的范围

如果你只关心自选股里的十个代码，读取市场池再过滤会多出权限和范围问题。相反，若你要统计市场里上涨的比例，一份便利抽取的自选股列表又不能充当全体。先把想回答的问题写成一句话，再选所需数据，能少走很多弯路。

| 想知道什么|可以先尝试|仍要核对 |
| --- | --- | --- |
| 一只股票昨天怎样|日线|是否已收盘 |
| 两只股票此刻怎样|指定代码快照|时间是否接近 |
| 市场有多少只上涨|获权市场池|样本覆盖与缺项 |

## 2. 哪些信息能从接口中得到

如果你有可用账户，先看控制台写明的可访问范围。下面的例子把历史、单个快照、列表和市场池做成四个独立选项。只试自己被允许的那一项，个人密钥由运行环境提供。拿到数字后还要看具体代码和报价时间，别把行情返回的条数当上市公司总数。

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

这里给了四个无需联网的请求选择。你可以把同一只股票和整个市场同时交给程序，它会拒绝猜测。这个小例子能帮助你读懂一些报错：有些错误在请求离开电脑前已经发生，当然也就不能只靠升级账户解决。

```python
def route(symbols=None, pool=None):
    if (symbols is None) == (pool is None):
        raise ValueError("provide one scope")
    if pool is not None:
        if pool != "CN_Stock":
            raise ValueError("unsupported pool in this app")
        return {"universes": pool}
    if not isinstance(symbols, list) or not symbols:
        raise ValueError("expected a non-empty list")
    if not all(isinstance(s, str) and s.strip() for s in symbols):
        raise ValueError("invalid code")
    return {"symbols": list(dict.fromkeys(s.strip() for s in symbols))}

for codes, pool in [(["600519.SH"], None), (None, "CN_Stock"),
                    ([], None), (["000001.SZ"], "CN_Stock")]:
    try:
        print(route(codes, pool))
    except ValueError as exc:
        print(str(exc))
```

## 4. 适用范围与排查顺序

知道 SDK 有这个参数不代表你的套餐能调用它。对免费试用，最稳妥的起点是本地模拟，再核实当下的费用与许可。若同一环境下列表成功而市场池被明确拒绝，留存脱敏错误编号与请求范围，向服务方确认即可。

## 5. FAQ

**Q：1. 市场池里为什么找不到我关心的股票？**

**A：** 检查它是否属于所选市场和证券类别，再看该次是否缺报或停牌。不要把不在列表里直接解释成退市。

**Q：2. 看到价格就能拿来算今天的表现吗？**

**A：** 还要核对交易日期、最新价和昨收是否有效。休市时看到的快照也可能来自上一个交易段。

## 6. 小结

先把需要的范围说清楚，再逐个验证。这样你会知道问题是请求写错、访问权不足，还是数据范围本来就不符合研究需要。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
