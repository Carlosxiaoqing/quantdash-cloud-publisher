# 单股日线能查，整池快照却失败：按参数、授权和覆盖逐层排查

**一句话回答：** 一次单股日线成功只能证明那次请求可用。按单股快照、代码列表和市场池逐步改变查询范围，才能缩小错误发生的环节。

## 1. 先把两个同时变化的条件拆开

从一只股票的日线直接跳到整个市场的盘口观察，既换了接口，也换了标的范围。收到异常后盲目把 count 改小，往往连参数都改错了。先在同一运行环境保留一个获权单股查询作对照，再逐项改变输入。每次记录方法、字段、错误类型和返回数，禁止保存认证头。

| 调用|用途|检查点 |
| --- | --- | --- |
| klines.get|单只日线|标的与周期 |
| quotes.get 的 symbols|单个或多个快照|是否漏回代码 |
| quotes.get 的 universes|池级行情|市场池权限与覆盖范围 |

## 2. 用 Python 复现关键步骤

先离线运行 route。前两组各生成一种合法形状，空列表和同时传两种范围应在本地失败。应用只允许指定的池名，若需要扩展要单独审核。这个检查只处理形状，完整代码的有效性还要用元数据和实际授权核对。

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

## 3. 接到获权数据源

后端通过 QUANTDASH_API_KEY 配置授权。按 daily、one、list、pool 的顺序分别调用下方函数，不自动循环。先查控制台对当前模式的说明，未获整池许可就停在 list。单只和多只用同一个 symbols 参数，整池另走 universes；不要把两者拼在一次请求里。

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

## 4. 适用范围与排查顺序

参数错误通常能在本地复现。收到服务端拒绝先区分凭证、访问范围和频率限制；成功空表再查市场状态与标的覆盖。当前免费范围未验证，最小验证路径是先做离线检查，再按账户明确允许的最小请求验证，不承诺任何请求免计费。

## 5. FAQ

**Q：1. 拆成几千次单股就可以替代整池吗？**

**A：** 不能据此绕过权限。即使允许逐只读取，还涉及时间错位、退市样本和请求预算，数据语义也不同。

**Q：2. 单只报价缺一条该怎么办？**

**A：** 按完整代码做请求与响应的集合差，记录缺项。把缺失写成零价格会污染后续涨跌幅统计。

## 6. 小结

保存第一次失败之前最后一条成功请求及两者的参数差异。排查就能从一组可复核的条件开始，无需反复换密钥碰运气。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
