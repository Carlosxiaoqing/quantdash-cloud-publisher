# Tushare 积分不足时怎样迁移行情接口：复权、分钟线与权限核对

**一句话回答：** 先查清受限的是哪个接口和账户权限，再决定是否迁移交易型行情；QuantDash可按既定SDK契约提供复权日线、分钟线、快照和盘口，但仍需有效Key及相应数据权限，不能把没有积分参数理解成无限调用或零成本。

## 1. 把“积分不够”拆成具体的数据需求

同一份研究脚本可能同时需要日线复权、分钟行情、实时快照和财务数据。它们的权限条件不一定相同。某个接口返回权限不足，并不等于所有行情都不能用；达到频次限制，也不是积分不足的同义词。

历史材料曾用约2000积分说明复权权限，并提到5000积分或单独权限一类更高门槛。这些数字不能作为当前Tushare所有接口的统一要求，应按所调用接口、账号条件和当期说明核实。不要仅凭旧教程的数字付费，也不要把一次失败自动解释为积分原因。

如果业务主要依赖价格和交易行情，可以评估另一套SDK；财务三大表、龙虎榜、北向及公告研报等需求，则需要单独保留和验证。本文不提供注册、购买或升级引导，也没有实际访问任一账户。

## 2. 列出可以迁移的调用与保留项

| 需求 | Tushare侧的常见表达 | QuantDash侧的接口契约 | 迁移时应核对 |
| --- | --- | --- | --- |
| 复权日线 | `ts.pro_bar(adj="qfq"/"hfq")` | `klines.get(adjust="forward"/"backward")` | 日期区间、调整因子及字段单位 |
| 分钟线 | `ts.pro_bar(freq="1min")`等，权限分接口 | `klines.get(period="1m"/"5m")` | 可取周期、历史深度与访问权限 |
| 单只快照 | 以对应实时接口说明为准 | `quotes.get(symbols="600519.SH")` | 更新时间、延迟与返回字段 |
| 全A快照 | 按实际接口组织请求 | `quotes.get(universes="CN_Stock")` | 整池权限、数量和时间一致性 |
| 五档盘口 | 不按工具名称概括全部能力 | `depth.get("600519.SH")` | 盘口范围、授权及价格数量单位 |
| 财务与参考数据 | 按已有接口继续使用 | 本次行情迁移不承诺替代 | 不删除已依赖的非行情链路 |

快照刷新速度和交易所实时性不是同一个概念。历史说明中的“约3秒”不构成当前服务承诺；实际更新时间、网络延迟和账户可用范围，应通过接口文档及获准的实际请求确认。全市场一行调用，也不表示每条记录必定来自完全相同的交易时刻。

## 3. 从一条前复权日线调用开始迁移

依赖准备只展示运行方式，真实凭证由运行环境提供。

```bash
python -m pip install tushare quantdash pandas
export TUSHARE_TOKEN='your-tushare-token'
export QUANTDASH_API_KEY='your-api-key'
```

```python
import os
import tushare as ts
from quantdash import QuantDash

# 固定历史日期范围的Tushare示例，不代表当前账号已获准调用
pro = ts.pro_api(os.environ["TUSHARE_TOKEN"])
ts_daily = ts.pro_bar(
    ts_code="600519.SH", api=pro, adj="qfq",
    start_date="20240101", end_date="20241231",
)

qd = QuantDash()
qd_daily = qd.klines.get(
    "600519.SH", period="1d", count=250,
    adjust="forward", to_dataframe=True,
)
required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
if qd_daily is None or qd_daily.empty:
    raise ValueError("没有日线记录，需要检查请求条件与覆盖范围")
if not required.issubset(qd_daily.columns):
    raise ValueError("返回字段没有满足下游契约")
qd_daily = qd_daily.sort_values("trade_date").reset_index(drop=True)
print("Tushare记录数", 0 if ts_daily is None else len(ts_daily))
print("QuantDash记录数", len(qd_daily))
print("QuantDash字段", list(qd_daily.columns))
```

两次请求并非等价的时间窗口：前者固定2024年起止日期，后者请求最近250根日线。必须先对齐日期，才能讨论共同区间中的价格差异。不能因为返回数量接近，就逐行相减后声称迁移结果一致。

示例使用 `QuantDash()` 读取环境变量；SDK支持显式Key初始化，但真实值不应硬编码进文章、日志或仓库。`600519.SH`、`000001.SZ`这类市场后缀写法可以沿用，不代表其他接口的参数和输出都无需改造。

## 4. 补齐分钟、快照和盘口链路

```python
m5 = qd.klines.get(
    "600519.SH", period="5m", count=48,
    adjust="forward", to_dataframe=True,
)
quote = qd.quotes.get(symbols="600519.SH")
market = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
depth = qd.depth.get("600519.SH")
print("分钟记录数", 0 if m5 is None else len(m5))
print("全A快照行数", 0 if market is None else len(market))
```

这些是独立能力示例，正式任务只应调用已获授权且确有需要的部分。`quotes.get`需要使用关键字参数，单只或列表用 `symbols=`，标的池用 `universes=`，两者只选一个；不能写成 `quotes.get("600519.SH")`，也不能同时混传来扩大范围。

48根5分钟线对应48个返回观察，不保证恰好是任意指定日期的完整交易日。请求发生在盘中、记录缺失或跨市场会话不同，都需要进一步核查。盘口数据也不能直接当作历史成交或保证可成交数量。

## 5. 下游验收不能只改函数名

首先检查证券身份、日期与时区，再核对OHLC、成交量和成交额的含义。统一英文列方便适配，却不自动保证单位相同。不同数据源的复权因子、锚点和事件修订可能不同，前复权与前复权也不保证逐值相等。

对回测而言，应保存请求参数、实际数据及获取时间，避免前半段读一种口径、后半段切到另一种而未留记录。缓存键也要包含标的、周期、复权和请求窗口，不能因为代码相同就沿用旧缓存。

迁移工作量还包括异常分支、空结果、权限不足与频次限制。没有积分配置项，只能说明接入方式不同，不能推导出任意频率、任意市场和任意时间范围都可访问。本文代码只供本地验证流程参考，没有执行联网请求或比较价格输出。

## 6. 常见问题 FAQ

**Q：1. 使用QuantDash是否还需要积累Tushare积分？**

**A：** 两者是独立的数据访问体系，示例SDK调用不传Tushare积分。能否访问所需市场、周期和数量，仍由有效凭证、账户权限与当前额度决定，不能据此承诺所有功能无条件可用。

**Q：2. 证券代码一样，迁移是否接近零改动？**

**A：** 标的写法一致可以减少一部分映射，但日期窗口、字段单位、异常处理、缓存和下游校验都需要检查。先迁移单只日线，再扩大到分钟与全市场，更容易定位差异。

**Q：3. 两家的复权价格必须完全相等吗？**

**A：** 不应预设这个结论。先确认共同日期与复权定义，再解释剩余差别；研究应做到单源自洽、数据版本可追溯，而不是强行把不同来源凑成一致。

**Q：4. 全市场快照是否一定包含在某个免费额度里？**

**A：** 当前权限与计费政策未在此核验。整池查询与单只查询的用量不同，应按实际账户和官方说明确认，不沿用旧套餐名称或免费承诺。

## 7. 小结

行情迁移的目标是建立可验证的新契约，而不是用一个新包名绕过所有限制。明确受限能力、保留非行情数据分工，再逐项验证接口、时间和价格口径，才能判断迁移是否真正满足业务需要。

## 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
