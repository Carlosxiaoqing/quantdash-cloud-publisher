# A股实时行情API怎样选：快照、五档盘口与全市场覆盖

**一句话回答：** 选择实时行情接口，应分别验证更新时间、盘口深度、全市场完整性和故障处理；QuantDash的快照、五档和整池接口可用于相应需求，但不能把秒级快照视为逐笔Level-2，也不能把历史刷新描述当作当前延迟保证。

## 1. 先给“实时”一个可以检验的定义

接口能返回一个价格，只说明取到了一条记录。它可能是最后成交价、某个时刻的快照、分钟K线或更早缓存。对于盯盘应用，数据年龄和更新间隔都重要；对于策略研究，还要知道这条价格在决策时是否已经可知。

历史材料以约3秒刷新描述一类快照服务，这个数字不等于请求延迟，更不等于交易所到应用的最大时延。本文没有测量当前服务，不据此作高频、毫秒级直连或持续可用率承诺。

需求可以先拆成三项：需要什么频率的观测，是否确实需要盘口档位，以及需要单只还是全市场。这比笼统问“哪个API最好”更容易形成验收条件。

## 2. 保留比较维度，避免按工具名下绝对结论

| 维度 | AkShare | baostock | Tushare | QuantDash示例契约 |
| --- | --- | --- | --- | --- |
| 实时快照 | 核对具体接口、上游与时间字段 | 常用链路偏历史研究，实时需求另行核实 | 按具体接口及授权核对 | `quotes.get` |
| 五档盘口 | 依实际函数与返回字段验证 | 不由历史日线推断盘口能力 | 逐接口确认范围 | `depth.get`提供所述五档结构 |
| 全市场取数 | 核对范围、限频和缺失 | 不把逐股历史查询当实时整池 | 按接口组织及权限处理 | `universes="CN_Stock"` |
| 稳定与错误 | 可能受上游变化影响，需实测 | 稳定性按自己的任务验证 | 权限、频次和服务错误需分开 | 结构化错误与SDK恢复机制仍需处理 |
| 个人接入 | 看公开接口约束 | 看实际访问要求 | 看账户条件 | 有效Key及相应数据权限 |
| 成本 | 不据免费字样推导零维护成本 | 覆盖与维护成本一起评估 | 现行权限和积分规则为准 | 不承诺当前免费额度或套餐 |

公开页面或第三方接口变动确实可能影响抓取型函数，但不能据此声称所有免费工具都不可靠，或所有商业接口永不失败。比较应绑定具体函数、版本、市场时段与负载，而不是只做品牌排序。

## 3. 一次取出单只快照和五档结构

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
quote = qd.quotes.get(symbols="600519.SH", to_dataframe=True)
if quote is None or quote.empty:
    raise ValueError("没有快照记录，需要核对标的和访问条件")
required = {"symbol", "last_price", "prev_close", "open", "high", "low",
            "volume", "amount", "timestamp"}
if not required.issubset(quote.columns):
    raise ValueError("快照字段不完整")
quote = quote.copy()
quote["dt_utc"] = pd.to_datetime(pd.to_numeric(quote["timestamp"], errors="raise"),
                                  unit="ms", utc=True, errors="raise")
print(quote[["symbol", "last_price", "prev_close", "dt_utc"]].to_string(index=False))

depth = qd.depth.get("600519.SH")
```

快照包含 `last_price/prev_close/open/high/low/volume/amount/timestamp`等字段；扩展字段可包括 `ext.change_pct`、`ext.amplitude`、`ext.turnover_rate`。不能因为SDK提供了这些列，就省略对单位、分母和空值的核对。小数比例与百分数显示也应区分，不能在不同源之间直接复制阈值。

盘口约定有 `bid_prices/bid_volumes/ask_prices/ask_volumes`四组数组，所述能力为五档。具体返回容器应按安装版本使用，不在这里猜测对象属性或字典层级。取得后需要验证数组等长、档位与数量有效，缺档不应被默默填成真实零报价。

## 4. 整池快照不自动保证整池完整

```python
all_cn = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if all_cn is None or all_cn.empty or "symbol" not in all_cn.columns:
    raise ValueError("全A快照没有满足基础结构要求")
if all_cn["symbol"].isna().any() or all_cn["symbol"].duplicated().any():
    raise ValueError("证券标识缺失或重复")
print("实际返回证券数", len(all_cn))
```

单只或列表查询使用 `symbols=`，整池查询使用 `universes=`，二者不能同时给出。所述SDK约定中，symbols数量不超过20或universes数量不超过5时使用GET，更多时自动切换POST；这是客户端实现层的规则，接入时应对照版本确认，不意味着可以无限扩大范围或绕过限额。

全A一行调用减少了业务端逐股拼接，但返回数量、覆盖证券、时间分布和缺失仍要核对。不要预先写死某个全市场股票数，也不要把所有返回记录都当成同一瞬间更新。频次受限、网络超时和部分返回，要有各自的任务状态。

## 5. 快照、盘口与逐笔成交不是同一种数据

快照可以观察价格状态和量额，五档可以观察几个价位的委托情况，但都不是逐笔成交明细。即使连续保存快照，也不能还原两次采样之间所有成交顺序与撤单。

用盘口研究委比、委差或封板相关状态时，先定义档位有效性、停牌、价格精度以及“触及限价”和“持续封板”的区别。五档数据存在不等于这些结论已经由接口保证。

| 目标场景 | 先验证的链路 |
| --- | --- |
| 纯历史日频研究 | 历史覆盖、复权与数据质量，不必为实时入口增加复杂度 |
| 个人盯盘或分钟级观察 | 快照新鲜度、失败处理，必要时再加入盘口 |
| 全市场扫描 | 整池权限、完整性、数据年龄与请求预算 |
| 逐笔Level-2研究 | 专门逐笔数据契约，不能由本文快照示例替代 |

不能因为本文只演示快照，就断言其他工具所有现行产品都没有逐笔能力；应核对需要的那条具体数据服务。毫秒级策略也不应以本文历史秒级刷新描述作为基础。

## 6. 常见问题 FAQ

**Q：1. 个人能否接入这样的行情接口？**

**A：** 需要根据服务的账户、Key、市场与用量条件确认。本文展示的是技术接入形式，不保证任何账号注册后即可访问全部实时或整池数据，也不提供购买建议。

**Q：2. 这里能保证多少延迟？**

**A：** 没有当前实测。历史约3秒刷新只说明某类快照的描述，不能当作端到端时延上限。应在获准使用的环境中记录行情时间、接收时间与请求耗时后分别评估。

**Q：3. 五档盘口能否替代Level-2逐笔？**

**A：** 不能。它们的观测粒度和信息内容不同。本文的quotes/depth链路不提供完整逐笔成交序列，需要逐笔时应另行验证专门服务。

## 7. 小结

实时选型应形成可检验的要求，而不是只有“实时”两个字。把快照更新时间、盘口结构、整池完整性和错误恢复分别验证，才能知道接口是否适合自己的应用边界。

## 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
