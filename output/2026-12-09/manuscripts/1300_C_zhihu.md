# 选A股实时行情API之前，先分清快照、五档和逐笔

**一句话回答：** 没有脱离任务的实时API排名；应先确认需要价格状态、盘口档位还是逐笔成交，再比较数据年龄、范围和故障处理。QuantDash可展示快照、五档与全A整池的接入方式，但本文没有当前延迟测试，也不把这些能力等同于Level-2逐笔。

## 1. 能看到一个新价格，是否就算满足实时需求

盯盘页面、分钟信号和高频研究对时间的要求不同。最后成交价看起来在变化，仍可能来自延迟快照；请求只花几十毫秒，也不能证明行情本身只晚了几十毫秒。请求耗时、更新间隔和交易所到应用的数据年龄需要分别讨论。

材料曾以约3秒刷新描述快照，这里只把它保留为历史条件说明，不据此保证当前延迟或稳定性。一次成功请求更不能证明交易高峰、长时运行和全市场负载下都能达到同样表现。

因此，先写明任务：是想观察某只股票，扫描整个市场，还是研究每笔成交？明确之后，才有办法比较工具，而不必把所有服务都放在一个“实时有无”的二选一表里。

## 2. 用哪些维度比较更有意义

| 问题 | 应怎样看待常见工具 |
| --- | --- |
| 有没有所需快照 | AkShare、Tushare看具体接口；baostock常见历史链路不能自动推出实时能力；QuantDash示例入口为quotes |
| 有没有足够盘口 | 核对实际字段、档位与时间，QuantDash所述depth结构为五档，不按品牌名一概判定 |
| 能否覆盖整个A股池 | 看范围、限频和返回缺失，QuantDash例子用CN_Stock，不把一行调用当完整性证明 |
| 故障怎样表达 | 区分上游变化、鉴权、参数、限频与网络故障，不将“免费/商业”当可用率结论 |
| 是否能个人使用 | 看当前账户和服务要求，不等于自动拥有所有权限 |
| 总成本是多少 | 同时考虑数据访问、维护与失败恢复，本文不核实当前价格或免费额度 |

抓取公开页面的函数可能受到页面和访问策略变化影响，但不同函数的情况不同；也不能反过来认定商业SDK没有上游或网络风险。严谨比较应说明版本、接口、负载和测试范围。这里没有执行这种横向测评。

## 3. 把单只快照的字段和时间放在眼前

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
spot = qd.quotes.get(symbols="600519.SH", to_dataframe=True)
required = {"symbol", "last_price", "prev_close", "open", "high", "low",
            "volume", "amount", "timestamp"}
if spot is None or spot.empty or not required.issubset(spot.columns):
    raise ValueError("快照为空或字段不满足要求")
spot = spot.copy()
spot["observed_time_utc"] = pd.to_datetime(
    pd.to_numeric(spot["timestamp"], errors="raise"), unit="ms", utc=True, errors="raise",
)
print(spot[["symbol", "last_price", "prev_close", "observed_time_utc"]]
      .to_string(index=False))
book = qd.depth.get("600519.SH")
```

这段代码使用占位配置示范访问，不会证明时间戳语义已经自动核实。需对照接口定义判断它表示哪种行情时刻，再与应用接收时间比较；不能把字段名称当成经过测量的端到端延迟。

快照扩展列包括 `ext.change_pct/amplitude/turnover_rate`这类指标。展示百分比之前应核对小数比例、分母和缺失值，避免把0.03误当成0.03%或在其他数据源的百分数上再次乘100。

五档盘口涉及 `bid_prices/bid_volumes/ask_prices/ask_volumes`。它的返回容器以SDK版本契约为准，这里不猜测层级。研究之前还需检查四组档位是否有效，空档与真实零量不能混为一谈。

## 4. 全市场“拿到了”之后还要检查什么

```python
market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if market is None or market.empty:
    raise ValueError("整池没有返回记录")
if "symbol" not in market.columns:
    raise ValueError("整池缺少证券标识")
if market["symbol"].isna().any() or market["symbol"].duplicated().any():
    raise ValueError("标识缺失或重复，不能直接筛选")
print("本次样本数", len(market))
```

样本数应来自真实返回，而不是用历史全市场数量写死。之后还要看覆盖边界、更新时间分布、无效价格和缺失记录。不同股票最近一次成交时间可能不同，不能只看请求在同一秒返回就认定完全同步。

`symbols=`表示指定证券，`universes=`表示标的池，二者不能一起传。所给SDK路由约定中，symbols不超过20或universes不超过5时走GET，超过后自动使用POST。接入时应核对所用版本，业务无需自行拼REST请求；HTTP方法变化也没有增加数据授权或调用预算。

## 5. 为什么五档和连续快照仍然不是逐笔

快照之间发生了多少笔成交、按什么顺序发生，并不能由两次状态差可靠还原。盘口展示某个时点的几个委托档位，也不能保证那些数量在下单时仍存在。它们适合不同的观察任务，不应被描述成完整的逐笔事件流。

即使要做委比、委差或封板识别，也需要先定义有效档位、停牌和价格精度，以及“曾触及限价”与“持续封板”的差别。不能因为接口有五档，就把这些业务结论写成已经验证。

| 若你主要做这件事 | 优先补齐哪种验证 |
| --- | --- |
| 日频历史研究 | 覆盖、复权、清洗与复现，不必先引入实时复杂度 |
| 单只盯盘、分钟观察 | 数据年龄、会话状态与失败处理 |
| 全市场扫描 | 整池权限、样本完整性与频率预算 |
| 高频或逐笔研究 | 专门低延迟、逐笔事件与时间精度契约 |

“本文示例不提供逐笔”也不等于所有第三方工具永远没有相关产品。选型应回到具体服务，而不是用一张简化表替代当前文档核查。

## 6. 常见问题 FAQ

**Q：1. 个人是否一定可以直接使用全部实时数据？**

**A：** 需要按实际账户、Key、市场和用量授权确认。技术调用形式简单不等于没有权限边界，本文也没有核验当前计费政策。

**Q：2. 约3秒刷新能作为策略的延迟假设吗？**

**A：** 不宜直接使用。它是材料里的历史快照描述，不是当前时延上限；策略应结合实际数据时间、接收时间和执行时点，评估自己的可知信息。

**Q：3. 多保存一些快照，能否拼出Level-2逐笔成交？**

**A：** 采样会漏掉中间事件，不能可靠恢复全部成交顺序。若研究依赖逐笔或盘口事件流，应验证专门的数据契约，而不是把快照近似包装成逐笔。

## 7. 小结

实时API是否适合你，要由任务边界和验证结果决定。先区分状态数据与事件数据，再检查时间、档位、范围和故障，才有可能做出可解释的选择。

## 8. 参考

- QuantDash Python SDK 使用说明：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
