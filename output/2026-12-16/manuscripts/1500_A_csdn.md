# 从5只自选股扩到股票池：把pandas筛选器与行情范围分开

**一句话回答：** 让筛选函数只接收已规范化的代码、最新价和小数涨幅，指定标的与股票池只改变输入范围；字段、时间、权限和覆盖要分别验收，五只自选股的结果不能当作全市场排名。

## 1. 先固定筛选合同，别先改算法

从几只股票扩到更多标的时，最容易一起改动取数、列名、条件和输出，结果变了却不知道原因。可以先把筛选器定为纯函数：例如最新价大于10、相对昨收涨幅超过2%。这是演示条件，不是策略效果结论；后续扩大范围也不改变这两个阈值。

QuantDash原生SDK提供`quotes.get(symbols=[...])`和`quotes.get(universes=["CN_Stock"])`，两者互斥。指定五个代码说明查询范围是这五个，不意味着它们代表市场；股票池名称也不自动证明当前账号拥有完整查询权限或全部标的都返回。

## 2. 把原生字段转成稳定输入

SDK 0.1.0保留`symbol/last_price/prev_close/timestamp`，扩展字段带`ext.`前缀。不依赖固定的`change_rate`，先计算`last_price / prev_close - 1`。2%使用`0.02`，不是2。昨收为零、缺失或无穷数时，不能继续计算涨幅。

```python
import pandas as pd


def normalize_quotes(frame):
    required = {"symbol", "last_price", "prev_close", "timestamp"}
    if not required.issubset(frame.columns):
        raise ValueError("快照缺少必需列")
    f = frame.copy()
    f["symbol"] = f["symbol"].astype("string")
    if f["symbol"].isna().any() or f["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复，不能直接统计")
    for c in ("last_price", "prev_close"):
        f[c] = pd.to_numeric(f[c], errors="coerce")
    valid = f[["last_price", "prev_close"]].notna().all(axis=1)
    valid &= ~f[["last_price", "prev_close"]].isin([float("inf"), -float("inf")]).any(axis=1)
    valid &= f["last_price"].gt(0) & f["prev_close"].gt(0)
    invalid_symbols = f.loc[~valid, "symbol"].tolist()
    accepted = f.loc[valid].copy()
    accepted["quote_time"] = pd.to_datetime(accepted["timestamp"], unit="ms", utc=True)
    if accepted["quote_time"].isna().any():
        raise ValueError("行情时间缺失")
    accepted["change_fraction"] = accepted["last_price"] / accepted["prev_close"] - 1
    return accepted, invalid_symbols


def screen(frame):
    needed = {"symbol", "last_price", "change_fraction"}
    if not needed.issubset(frame.columns):
        raise ValueError("筛选合同不满足")
    return frame.loc[frame["last_price"].gt(10)
                     & frame["change_fraction"].gt(0.02),
                     ["symbol", "last_price", "change_fraction"]].copy()
```

这里把无效价格剔除并返回代码清单，是一个明确的应用选择。若任务要求全范围完整，出现任何剔除就应将整轮标为不完整；不能默默少算几只后仍输出“市场全部扫描完成”。行情新鲜度也应依据观察时点和交易状态检查，不能因为数值有效就视为实时。

## 3. 用五只合成样本检查规则边界

以下价格、时间和代码组合是离线演示，不代表本次真实行情。样本包含恰好2%与昨收为零两种情况，帮助确认严格大于条件及无效数据处理。

```python
import pandas as pd

stamp = int(pd.Timestamp("2026-12-16 15:00:00", tz="Asia/Shanghai").timestamp()*1000)
five = pd.DataFrame({
    "symbol": ["000001.SZ", "600519.SH", "300750.SZ", "002594.SZ", "601318.SH"],
    "last_price": [10.5, 20.0, 30.6, 9.0, 11.0],
    "prev_close": [10.0, 19.0, 30.0, 8.0, 0.0],
    "timestamp": [stamp] * 5,
})
valid, rejected = normalize_quotes(five)
selected = screen(valid)
print("合成输入", len(five), "有效", len(valid), "剔除", rejected)
print(selected.to_string(index=False))
```

小数浮点在边界附近可能有表示误差。实际策略如需价格精度或容差，应明确最小报价单位及比较规则，不能在看到结果之后随意调整阈值。这个例子只展示格式与数据流，不声称构造的某个边界值能代表所有真实计算情况。

## 4. 扩大范围只替换输入函数

```python
from quantdash import QuantDash


def load_snapshot(*, symbols=None, universe=None):
    if (symbols is None) == (universe is None):
        raise ValueError("symbols与universe必须且只能提供一项")
    with QuantDash(timeout=12.0, max_retries=1) as qd:
        if symbols is not None:
            return qd.quotes.get(symbols=symbols, to_dataframe=True)
        return qd.quotes.get(universes=[universe], to_dataframe=True)


def run_filter(snapshot, scope):
    if snapshot.empty:
        raise RuntimeError("取数为空，不能解释为零匹配")
    valid, rejected = normalize_quotes(snapshot)
    answer = screen(valid)
    return answer, {"scope": scope, "returned": len(snapshot), "valid": len(valid),
                    "rejected_symbols": rejected, "matched": len(answer)}
```

指定标的时调用`load_snapshot(symbols=[...])`，有对应权限的股票池场景则使用`load_snapshot(universe="CN_Stock")`，二者得到的数据继续进入同一个`run_filter`。这里没有为了自选请求失败而自动改成全市场，也没有在全市场被拒绝后静默降为五只股票。

放大范围后需增加请求集合核对、新股/停牌状态、唯一代码数与行情时间分布。返回更多行也可能意味着时间混杂或重复，不能只看行数变大就判断迁移成功。调用间隔与重试次数遵循账号及服务规则，不能用并发掩盖限频。

## 5. 结果应该怎样命名

| 输入范围 | 可以输出 | 不应输出 |
| --- | --- | --- |
| 五只自选 | 自选范围内的条件匹配 | 全市场排名、市场匹配比例 |
| 股票池有效返回 | 该次已核查范围的匹配 | 未核对覆盖就称市场全集 |
| 含剔除记录 | 有效子样本与缺项 | 无说明的完整结果 |
| 本地合成表 | 程序分支与格式验证 | 平台权限、实时性和真实价格结论 |

同一筛选器复用的是条件，不是结果分布。不同范围的行业、流动性和上市结构不同，命中比例自然可能变化；没有相同范围与时点，不能用比例差异证明算法或数据源谁更好。

日线兼容适配器没有快照和股票池能力，不能用于这个输入扩展。原生SDK方法存在也不等于账户可用，完整性和权限应分别记录。

## 6. FAQ

**Q：1. 自选样本跑通后，下一步可以直接扫全市场吗？**

**A：** 先核对股票池权限、调用预算和覆盖检查，再扩大范围。样本验证可复用字段处理，但不能证明另一种请求范围已经可用。

**Q：2. 无效昨收为什么不改成1，避免除零？**

**A：** 那会创造错误涨幅并改变筛选结果。应保留缺项或剔除清单，明确结果仅覆盖有效数据，不能用任意默认值修补真实价格。

**Q：3. 两个范围都用同一函数，为什么比例不能直接比较？**

**A：** 函数相同只固定了条件，样本集合可能完全不同。五只主观挑选的股票并不代表市场构成，比较之前需要固定范围、时点与数据资格。

## 7. 小结

将取数范围、规范化和筛选规则分开，才能从小样本逐步扩大而不改变题意。先验证五只样本的格式，再核对真实接口权限与覆盖，输出中一直保留范围和缺失说明。这样复用的才是同一个筛选器，而不是用一个函数名掩盖不同的研究问题。

## 8. 参考

- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [日线兼容层范围说明](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
