# klines.batch怎样评估提速：同等工作量、完整性与并发预算

**一句话回答：** batch可集中组织分块与并发，减少串行网络等待，但提速倍数必须在参数、数据范围和返回完整性相同的条件下测量；缺键、空表、重试与限频都应进入记录，不能把一次批量调用当成单个HTTP请求或保证整批成功。

## 1. 串行等待与请求频率不是同一个问题

循环逐只请求时，网络往返和序列化等待会累加。并发可能压缩这些等待，也可能更快触及单位时间的访问限制。串行不天然更容易429，并发也不天然更安全，两者都需要服从相同授权和请求预算。

SDK提供批量入口，通常会在内部组织请求和分批；一次函数调用不代表只发一个网络请求。能减少多少时间，取决于标的数、返回量、网络、缓存、服务限额和恢复过程，本文没有实际测量，不报告新的提速倍数。

下面保留五只股票各250根前复权日线、batch_size=50/max_workers=8示例，以及全市场200一组、每只60根的独立流程。

## 2. 先拿到分标的字典并核对缺项

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash
import pandas as pd

qd = QuantDash()
codes = ["600519.SH", "000001.SZ", "601318.SH", "000858.SZ", "300750.SZ"]


def inspect_result(result, requested):
    if not isinstance(result, dict):
        raise TypeError("预期dict{symbol: DataFrame}")
    valid, missing = {}, []
    for symbol in requested:
        frame = result.get(symbol)
        if (frame is None or frame.empty
                or not {"trade_date", "close"}.issubset(frame.columns)):
            missing.append(symbol)
            continue
        k = frame.copy().sort_values("trade_date").reset_index(drop=True)
        if k.trade_date.duplicated().any():
            raise ValueError("重复交易日期：" + symbol)
        k["close"] = pd.to_numeric(k.close, errors="raise")
        if k.close.isna().any() or (k.close <= 0).any():
            raise ValueError("收盘价缺失或非正：" + symbol)
        valid[symbol] = k
    return valid, missing


data = qd.klines.batch(codes, period="1d", count=250,
                       adjust="forward", to_dataframe=True)
accepted, missing = inspect_result(data, codes)
print(type(data), list(data.keys()))
if "600519.SH" in accepted:
    print(accepted["600519.SH"][["trade_date", "close"]].tail(2).to_string(index=False))
for symbol in codes:
    if symbol not in accepted:
        continue
    k = accepted[symbol]
    interval_return = k.close.iloc[-1] / k.close.iloc[0] - 1
    print(symbol, "记录数", len(k), "价格区间变化", f"{interval_return:+.2%}")
print("缺失标的", missing)
```

按请求codes遍历可以保留需要的顺序，不能把字典的返回顺序当成证券映射依据。区间变化只描述实际返回的首末价格，不保证每只都250根或处于相同日期范围，更不是含费用的策略收益。

## 3. 计时必须比较同等返回结果

```python
import time


def timed(function):
    start = time.perf_counter()
    output = function()
    return output, time.perf_counter() - start


loop_data, loop_seconds = timed(lambda: {
    symbol: qd.klines.get(symbol, period="1d", count=250,
                           adjust="forward", to_dataframe=True)
    for symbol in codes
})
batch_data, batch_seconds = timed(lambda: qd.klines.batch(
    codes, period="1d", count=250, adjust="forward", to_dataframe=True,
))
loop_valid, loop_missing = inspect_result(loop_data, codes)
batch_valid, batch_missing = inspect_result(batch_data, codes)
equivalent = not loop_missing and not batch_missing
if equivalent:
    equivalent = all(
        loop_valid[symbol][["trade_date", "close"]].equals(
            batch_valid[symbol][["trade_date", "close"]])
        for symbol in codes
    )
print("循环耗时秒", loop_seconds, "批量耗时秒", batch_seconds)
if equivalent and batch_seconds > 0:
    print("同等日期/收盘结果下的本次比值", loop_seconds / batch_seconds)
else:
    print("返回工作量或价格未对齐，不将耗时比称为等效提速")
```

这只是计时方法示例，不是本次测量输出。严格基准测试还需比较完整字段和数值、记录缓存与重试次数，最好在已收盘稳定数据上进行。请求顺序本身可能让后一组受益于缓存，盘中末根变化也可能使两组价格不同。

不能因少返回一些股票而宣布更快。批量内部重试会计入总耗时，异常中断也必须报告；不要只保留最快的一次结果或忽略失败样本。

## 4. 并发参数需要和账号预算一起看

```python
tuned = qd.klines.batch(codes, period="1d", count=250,
                        adjust="forward", to_dataframe=True,
                        batch_size=50, max_workers=8)
tuned_valid, tuned_missing = inspect_result(tuned, codes)
print("调参后有效标的", len(tuned_valid), "缺项", tuned_missing)
```

| 参数 | 本例 | 核对重点 |
| --- | --- | --- |
| batch_size | 50 | 每块标的数，影响请求体与响应规模 |
| max_workers | 8 | 并发上限，不是每秒请求数 |
| adjust | forward | 研究口径固定，跨事件与版本留档 |
| to_dataframe | True | 分标的表结构，仍需空值与类型检查 |

历史讨论中的8至16并发只是可调范围示例，不是所有账号的推荐值。应从实际许可负载和保守规模开始，观察总请求数、429和耗时；提高并发不一定提高有效吞吐量。

SDK内置对部分429/5xx的有限退避重试可以减少样板代码，但不保证最终成功。外层再次循环重试会放大请求预算，鉴权、参数和权限问题也不应当作暂时故障反复发送。

## 5. 全A分块与混合市场的边界

```python
quotes = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if quotes is None or quotes.empty or "symbol" not in quotes:
    raise ValueError("股票池未读取完成")
if quotes.symbol.isna().any() or quotes.symbol.duplicated().any():
    raise ValueError("清单含缺失或重复代码")
all_codes = quotes.symbol.astype(str).tolist()
all_data, all_missing = {}, []
CHUNK = 200
for offset in range(0, len(all_codes), CHUNK):
    requested = all_codes[offset:offset + CHUNK]
    part = qd.klines.batch(requested, period="1d", count=60,
                           adjust="forward", to_dataframe=True)
    valid, missing = inspect_result(part, requested)
    all_data.update(valid)
    all_missing.extend(missing)
    print("已返回有效表", len(all_data), "目标总数", len(all_codes))
print("最终缺项", all_missing)
```

这个独立任务用60根，而前面的计时用250根，不能将两段耗时直接比较。几千只全部保存在内存只是演示形态，实际大规模任务可每块落盘或流式处理；200至500一块也需要结合数据量和配额评估。

所给SDK支持在codes里混合 `.SH/.SZ/.HK/.US`等标准标识，但跨市场可能有不同日历、字段单位与amount可用性。混合调用成功不等于可以直接比较各自的量额或同一日期标签。

部分标的可能缺键或空表，需要单独记录；也可能发生整次调用的鉴权、网络或服务异常，不能保证任何失败都被隔离成一只股票的空结果。代码没有吞掉整批异常后宣称完成。

## 6. 常见问题 FAQ

**Q：1. 返回顺序必须和codes一致吗？**

**A：** 用标准代码作为键访问更可靠。需要展示顺序时，按自己的codes遍历，再检查该键与DataFrame是否存在，不根据字典位置猜标的。

**Q：2. 能把A股、港股、美股放进同一批吗？**

**A：** 在所给标准代码契约与实际权限允许时可以组织混合请求。之后仍需按市场核对时间、单位、价格口径和缺失，不能将接入统一误当成数据语义统一。

**Q：3. 一只失败是否保证不影响整批？**

**A：** 部分结果可能通过缺键或空表表达，其他成功表仍可处理，但整次异常同样可能发生。必须同时记录缺项与调用错误，不能把任何失败都假定为已隔离。

**Q：4. 小批量或全市场是否一定免费？**

**A：** 取数权限、数量和频率由实际账户及官方当前说明决定。本文没有核验免费范围，计时和DataFrame运算本身也不代表远端调用没有用量。

## 7. 小结

批量提速应以有效、完整的工作量衡量。保留计时条件、返回缺项和重试成本，再控制并发与分块，才能知道减少的是等待时间，而不是悄悄减少了数据或验证。

## 8. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
