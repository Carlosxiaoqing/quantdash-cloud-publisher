# 股票 MCP 工具如何拆分：给报价和历史日线各写一份参数约束

**一句话回答：** 将多代码快照和单代码历史拆成两个只读工具，分别限定字段、周期、数量与可访问标的，在请求发出前拒绝互相冲突的参数。

## 1. 一个万能查询入口会让哪些错误通过

假设工具同时接受 symbols、universes、symbol、period 和 count。模型询问一只股票最近五天，可能顺手把上轮的市场池也带进来。若服务端选择一个字段静默忽略其他字段，使用者甚至不知道查错了范围。将工具按返回形状拆开，错误就能定位到具体字段。

| 工具|允许输入|返回约定 |
| --- | --- | --- |
| get_quotes|非空代码数组|每个代码的快照与缺项 |
| get_klines|一个代码及日线条数|按时间排序的序列 |
| 未登记工具|无|拒绝执行 |

## 2. 在隔离环境验证处理逻辑

本地验证器限定两个示范标的，列表长度最多五项，历史限一至三十根日线。三组错误分别覆盖空数组、同时给代码和市场池、非法周期。这里用 type 检查整数以拒绝布尔值。线上应由服务端按当前用户生成允许列表，不能把示范名单当授权。

```python
def validate(tool, args):
    if not isinstance(args, dict):
        raise TypeError("object required")
    if tool == "get_quotes":
        if set(args) != {"symbols"}:
            raise ValueError("only symbols allowed")
        codes = args["symbols"]
        if not isinstance(codes, list) or not 1 <= len(codes) <= 5:
            raise ValueError("one to five codes")
    elif tool == "get_klines":
        if set(args) != {"symbol", "period", "count"}:
            raise ValueError("wrong fields")
        n = args["count"]
        if args["period"] != "1d" or type(n) is not int or not 1 <= n <= 30:
            raise ValueError("bad range")
        codes = [args["symbol"]]
    else:
        raise ValueError("unknown tool")
    if any(c not in ("600519.SH", "000001.SZ") for c in codes):
        raise ValueError("outside authorized example")
    return list(dict.fromkeys(codes))

for name, args in [("get_quotes", {"symbols":[]}),
                   ("get_quotes", {"symbols":["600519.SH"], "universes":"CN_Stock"}),
                   ("get_klines", {"symbol":"000001.SZ", "period":"7x", "count":5})]:
    try:
        validate(name, args)
    except ValueError as exc:
        print(str(exc))
```

## 3. 服务端取数与异常处理

下方给出校验后分发的 Python 函数，与上一段放在同一模块。快照调用 quotes.get，日线调用 klines.get 并显式选不复权。通过环境变量在受信端注入密钥，返回给调用者之前再加数据时间、价格定义和缺项，避免直接暴露底层错误。

```python
from quantdash import QuantDash

def dispatch(tool, args):
    codes = validate(tool, args)
    with QuantDash() as qd:
        if tool == "get_quotes":
            return qd.quotes.get(symbols=codes)
        return qd.klines.get(codes[0], period="1d",
                             count=args["count"], adjust="none")
```

## 4. 适用范围与排查顺序

这里未验证特定 MCP 安装包采用哪些工具名称。例子只覆盖业务参数和调用映射，协议协商、工具描述、会话身份与响应编码仍要由宿主实现。模型不能传任意 URL、请求头或凭证。若要支持全市场查询，单独审核权限及成本。

## 5. FAQ

**Q：1. 是不是每个参数都要拆一个工具？**

**A：** 不用。相同权限、结果形状与计量规则的变化可以作为参数，例如同一日线工具内改变条数。

**Q：2. 输入合法就一定成功吗？**

**A：** 还要看实际账户、服务状态和数据范围。工具应区分参数失败、拒绝访问和有效空结果，不能让模型盲目重试。

## 6. 小结

用负例驱动工具设计。只要一个额外字段可能改变查询权限、成本或时间含义，就值得把它从当前入口明确排除。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
