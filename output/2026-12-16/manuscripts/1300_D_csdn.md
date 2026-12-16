# stock_zh_a_spot_em失败后：先定位故障，再验证原生快照的范围与字段

**一句话回答：** 先区分本地版本、网络超时、上游拒绝和限频，再选择获权的快照入口；QuantDash原生`quotes.get`支持指定标的或股票池查询，但日线兼容适配器不支持快照，也不能把自选股返回当作全市场验证。

## 1. 先保存一次真实错误，别立刻反复请求

`stock_zh_a_spot_em`是快照场景，失败可能发生在环境导入、连接、响应状态或解析阶段。先记录实际库版本、发生时间和脱敏后的错误类型，再判断下一步。不要在未知原因时不断增大并发、切IP或循环重试；这可能放大限频，也不能修复已经变化的接口合同。

| 错误类别 | 核查方向 | 推荐动作 |
| --- | --- | --- |
| 名称/导入不存在 | 当前解释器、包版本、模块路径 | 本地修复，先不做网络重试 |
| 连接中断/超时 | 网络、上游状态、超时预算 | 确认允许后有限重试 |
| 401/403或明确拒绝 | 身份、权限、访问规则 | 停止该请求并保留真实原因 |
| 429 | 服务等待提示、全局调用频率 | 按要求等待，不绕过限制 |
| 空表/缺列 | 覆盖、日期、版本与返回合同 | 不当成有效的零匹配 |

函数名称更正后出现网络错误，是新的故障层级，不能继续把它称为同一个“函数不存在”。一次返回成功也只是请求层成功，快照还需要检查范围、时点与字段。

## 2. 分清指定标的、股票池与日线兼容层

QuantDash原生SDK的`quotes.get`要求`symbols`与`universes`二选一。前者指定代码，后者给股票池标识，例如`universes=["CN_Stock"]`。两种查询都需要核对账号权限，不能依据示例默认推断免费权益或全市场覆盖。

固定版本的AKShare兼容模块只提供不复权历史日线，不包含`stock_zh_a_spot_em`、全市场快照、分钟或量额。若要迁移快照，应直接为原生SDK建立字段映射和验证，而不是把整个兼容模块当作AKShare的替身。

SDK 0.1.0快照包含`symbol/timestamp/last_price/prev_close/volume/amount`等字段，扩展字段展开为`ext.*`。不要假设一定有`change_rate`，可用最新价与昨收构造小数涨幅。成交量与金额的具体单位仍需按所用端点合同核实，字段名字本身不是证明。

## 3. 建立可复用的快照检查函数

下面的函数既可接指定标的，也可接股票池返回。它不访问网络，只校验代码、价格和时间，并把查询范围作为显式输出。`max_age_seconds`是研究任务自己的新鲜度要求，不代表服务保证；盘后或特殊状态要另行配置，不能机械沿用盘中阈值。

```python
import pandas as pd


def validate_snapshot(frame, *, observed_at, scope, max_age_seconds):
    needed = {"symbol", "timestamp", "last_price", "prev_close"}
    if frame is None or frame.empty or not needed.issubset(frame.columns):
        raise ValueError("快照为空或缺字段")
    if max_age_seconds < 0:
        raise ValueError("新鲜度阈值不合法")
    f = frame.copy()
    f["symbol"] = f["symbol"].astype("string")
    if f["symbol"].isna().any() or f["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    f["quote_time"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True, errors="raise")
    now = pd.Timestamp(observed_at)
    if now.tzinfo is None:
        raise ValueError("观察时点需要显式时区")
    now = now.tz_convert("UTC")
    for c in ("last_price", "prev_close"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].le(0).any() or f[c].isin(
            [float("inf"), -float("inf")]).any():
            raise ValueError("价格字段不合法")
    if f["quote_time"].isna().any():
        raise ValueError("行情时间缺失")
    age = (now - f["quote_time"]).dt.total_seconds()
    if age.lt(0).any() or age.gt(max_age_seconds).any():
        raise ValueError("有未来时间戳或超出研究新鲜度范围")
    f["change_fraction"] = f["last_price"] / f["prev_close"] - 1
    summary = {"scope": scope, "rows": len(f), "unique_symbols": f["symbol"].nunique(),
               "oldest_quote": f["quote_time"].min().isoformat(),
               "newest_quote": f["quote_time"].max().isoformat()}
    return f, summary
```

如果返回数据来自不同交易状态，新鲜度规则可能需要按证券状态分类。示例选择严格拒绝，不会偷偷丢掉旧数据后声称全市场都通过。实际系统也可以输出合格与不合格两份清单，但必须报告剔除范围。

## 4. 先用合成自选样本检查格式

下面是离线构造，时间与价格都不是新行情。它仅验证代码可以按相同合同处理指定标的，不证明全市场权限、覆盖或实时性。指定标的有五只，也只能解释这五只的样本范围。

```python
import pandas as pd

observed = pd.Timestamp("2026-12-16 15:01:00", tz="Asia/Shanghai")
stamp = int(pd.Timestamp("2026-12-16 15:00:00", tz="Asia/Shanghai").timestamp()*1000)
sample = pd.DataFrame({
    "symbol": ["000001.SZ", "600519.SH", "300750.SZ", "002594.SZ", "601318.SH"],
    "timestamp": [stamp] * 5,
    "last_price": [10.2, 1501.0, 201.0, 80.5, 40.3],
    "prev_close": [10.0, 1500.0, 200.0, 80.0, 40.0],
})
checked, summary = validate_snapshot(sample, observed_at=observed,
    scope="synthetic-five-symbols", max_age_seconds=120)
print(summary)
print(checked[["symbol", "change_fraction"]])
```

格式校验通过以后，再在获权账户读取真实数据。不要把合成五只样本的行数、价格或时间分布复制成平台调用结果；也不要因本地代码可运行，就跳过真实响应中的缺列检查。

## 5. 真实入口不做静默切换

```python
from quantdash import QuantDash


def read_quotes(*, symbols=None, universe=None):
    if (symbols is None) == (universe is None):
        raise ValueError("明确选择指定标的或一个股票池")
    with QuantDash(timeout=12.0, max_retries=0) as qd:
        if symbols is not None:
            return qd.quotes.get(symbols=symbols, to_dataframe=True)
        return qd.quotes.get(universes=[universe], to_dataframe=True)
```

这里把重试设为0，便于应用清楚观察单次错误，再由统一请求预算决定是否重试；不是建议所有任务永久不重试。权限拒绝或明确平台错误应保留，不自动降为较小股票池后仍称“全市场成功”。

真实调用后，除了通过前面的检查，还要对照请求与返回标的集合，核对证券状态、缺失代码和行情日期。股票池返回的唯一代码数只是覆盖检查的一项，不能单独证明市场全集完整。若全市场权限不可用，可继续用明确的自选范围做格式验证，但报告必须标明范围缩小。

## 6. FAQ

**Q：1. 原接口失败，换一个快照入口就能保证结果相同吗？**

**A：** 不能。应重新核实股票池、时点、字段与单位，再映射到筛选函数。同名最新价也可能来自不同时间，范围差异会改变结果数量。

**Q：2. 五只自选股查询通过，是否代表CN_Stock也可用？**

**A：** 只代表该次指定范围通过，不能推断股票池权限或覆盖。两种请求范围应分别记录，不能用自选结果冒充市场排名或比例。

**Q：3. 429后怎样避免反复失败？**

**A：** 先遵守响应中的等待规则并检查整项任务的请求预算。不要继续增加并发或绕访问限制；超过恢复预算后明确报告失败，保留已完成部分及缺项。

## 7. 小结

故障排查应先定位层级，再明确是否需要替换快照入口。原生SDK与日线兼容层各有范围，真实快照也需要覆盖、时间和字段验收。把合成验证、指定标的验证和股票池验证分别记录，才能避免“请求有返回”被误写成“全市场已经迁移成功”。

## 8. 参考

- [QuantDash原生SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [日线兼容层不支持的范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
