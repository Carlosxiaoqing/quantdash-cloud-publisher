# 股票接口“能用”到什么程度，为什么一张免费清单说明不了？

**一句话回答：** 能不能完成你的任务，要看一组明确条件下的真实返回；免费标签和SDK里有这个方法，都不能替代一次可复核的验收。

## 1. 先问清自己到底想完成什么

设想你想每天收盘后查看沪深各一只股票的价格。第一天拿到几条数据，第二天便把脚本改成全市场扫描，再顺手加入分钟回放。如果第三天报权限错误，很难知道是接口突然变化，还是之前根本没有验证过这些需求。

问题出在把“一个样本有结果”扩展成了“整个产品都能这样用”。自用脚本也应列出研究名单、市场、周期、日期范围、复权和调用节奏。写不清这些条件，就无法判断免费范围是否刚好满足需求，更无法复现过去的成功。

下面讨论的是验收方法。具体免费项目、是否允许匿名、次数与权限，以当前官方说明和账号实际授权为准；这里不宣布某个市场或接口免费。示例中的数据是手工编写的，不是新取到的行情。

## 2. 最容易混淆的三个“支持”

第一种是客户端支持。QuantDash SDK 0.1.0里有`quotes.get(symbols=...)`、`klines.get(...)`，它能帮助组织请求。但默认服务客户端初始化时会从环境读取Key，没有可用Key还会先拒绝运行。所以，代码里没有写`api_key=`，不代表一次无Key请求成功。

第二种是账号获准。一个接口可以存在，账号仍可能得到401或403；前者与认证有关，后者表示当前请求被拒绝。把二者都叫“数据源挂了”，排查方向就错了；换一个股票后成功，也不足以解释原股票为什么没返回。

第三种是任务成立。成功响应还可能漏掉一只股票、只有前一天的日线、缺少价格字段。研究脚本需要的是这一层通过，而不是终端没有报错。一张验收表最好保留三个独立结论，允许它们暂时不同。

| 看到的事实 | 可以写下的结论 | 还不能推出 |
| --- | --- | --- |
| SDK有快照方法 | 客户端有这个入口 | 免费、匿名、所有账号获准 |
| 两只股票返回200 | 本次请求完成网络响应 | 全市场覆盖、无缺数 |
| 日期和字段核验通过 | 这组条件满足当前任务 | 其他周期和市场也通过 |
| 没有执行查询 | 待验证 | 默认支持或默认不支持 |

## 3. 用证据卡片代替凭印象打勾

先把两个待验收任务写成普通数据：一个是两只股票的显式快照，一个是指定股票的已结束日线，后者明确不复权。这里没有整池，也没有历史全市场截面。未执行项初始就是`not_run`，它不会因为代码能够导入而自动变成成功。

```python
from dataclasses import dataclass, asdict
import json

@dataclass
class Evidence:
    task: str
    scope: dict
    documentation: str = "needs_current_confirmation"
    request_state: str = "not_run"
    data_state: str = "not_checked"
    detail: str = ""

cards = [
    Evidence("两只A股快照", {
        "symbols": ["600519.SH", "000001.SZ"],
        "required": ["symbol", "last_price", "timestamp"],
    }),
    Evidence("一只A股历史日线", {
        "symbol": "600519.SH", "period": "1d",
        "date": "2026-12-01", "adjust": "none",
        "required": ["timestamp", "open", "high", "low", "close"],
    }),
]

def record(card, status=None, has_target=False, shape_ok=False):
    if status is None:
        card.request_state = "not_run"
        card.data_state = "not_checked"
    elif status in (401, 403):
        card.request_state = "authentication_failed" if status == 401 else "denied"
        card.data_state = "not_checked"
    elif status != 200:
        card.request_state = "request_failed"
        card.data_state = "not_checked"
    else:
        card.request_state = "http_ok"
        card.data_state = "accepted" if has_target and shape_ok else "rejected"
    return asdict(card)

print(json.dumps(record(cards[0]), ensure_ascii=False, indent=2))
# 以下状态由合成条件生成，不是接口实测。
print(json.dumps(record(cards[1], 200, False, True), ensure_ascii=False, indent=2))
assert cards[0].request_state == "not_run"
assert cards[1].data_state == "rejected"
```

第一张卡片没有被执行，结论仍为空白。第二张卡片即使模拟200，因为目标日期不存在，仍然被数据验收拒绝。这种写法有点啰嗦，却能防止历史结果被后面的新需求悄悄继承。

## 4. 为什么“不用Key”也必须单独证明

在自己的电脑上试代码时，环境变量、浏览器Cookie、代理附加头都可能让你误判请求身份。若要核验匿名能力，应使用可审查的独立请求配置，并确认没有Key、Authorization或Cookie；不要把敏感字段打印出来证明“我确实配过”。

另一种情况是：官方服务与本地模拟服务使用不同配置。SDK允许自定义服务地址，并不意味着官方API允许匿名。这种为了测试而设置的本地例外，不能被写进产品的免费能力表。

与其尝试证明所有接口都不需认证，不如让每一项记录都回答两个问题：当时使用了哪种认证方式，当前授权究竟允许了什么范围。没有答案就写“尚未核实”，不是缺点，而是保留下一次调查的入口。

## 5. 数据通过以后，也别把边界丢掉

对于快照，逐只对照请求名单，确认`symbol`没有缺失或重复，再检查毫秒时间戳。对于历史日线，把上海时区的目标日窗口写清，核对返回日期、OHLC、唯一性和请求复权方式。不要仅用“返回了1行”替代这些判断。

如果以后加入整池、分钟、盘口、港股或美股，需要新增验收卡片。不要把原来两只A股的绿色结果复制过去。刷新频率、客户端重试次数和请求耗时也分别属于不同概念，不能根据一个默认参数向读者承诺免费次数或服务时效。

## 6. FAQ：常见问题

**Q：1. 我只查两只股票，为什么还需要记录这些条件？**

**A：** 因为同一个函数换日期、换复权、换股票后，成功条件已经变化。个人脚本不必搭复杂系统，但至少保留那组真正验证过的条件和日期。

**Q：2. 认证失败意味着这项任务不能用吗？**

**A：** 它只说明当前认证请求没有通过。应先区分配置缺失、认证方式和访问权限，再讨论任务支持；不把失败直接归因为数据能力不存在。

**Q：3. 数据校验通过了，免费范围是不是也确定了？**

**A：** 没有。账号可能使用了已有授权，测试本身并不证明费用条件。免费或匿名范围必须有单独的当前说明与清晰身份条件，不能从数据形状反推。

## 7. 小结

可维护的“能用”是一组证据：需求有范围、请求有身份、返回有核验、结论有日期。先把两只股票的小任务证明清楚，再扩展其他需求，比一开始列出一张没有条件的免费全功能清单更可靠。

## 8. 参考

- [QuantDash Python SDK 0.1.0](https://pypi.org/project/quantdash/0.1.0/)
- [固定日线适配器支持范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
