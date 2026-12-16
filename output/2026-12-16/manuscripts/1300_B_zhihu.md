# 换行情接口究竟要改多少代码？先数清你的选股脚本依赖了什么

**一句话回答：** 如果脚本只依赖特定历史日线，取数层可能局部替换；一旦还依赖成交量、复权、快照和其他数据，改动量应按这些合同分别计算，不能用演示里少写几行来估算整个迁移项目。

## 1. 先把“换接口”拆成三种情况

一种情况是方法名变化，算法和数据合同没有变；另一种是接入新的取数对象，但仍消费同样的日期与价格；还有一种是连字段、复权、市场范围和权限都变了。这三种工作常被称作同一件事，实际成本却相差很大。

判断自己的情况，可以从策略条件倒推：均线消费收盘，突破消费最高价，量能条件消费成交量，市场扫描还要有当前股票池。代码里调用了几次函数，不一定与依赖数量相同；一次批量调用也可能包含多条网络请求和复杂返回检查。

最有用的第一份文档不是供应商对照表，而是自己的“输入依赖表”：字段是什么、单位是什么、是哪一个时点、缺失时怎么办。把这张表写清楚，才知道哪些部分可以沿用。

## 2. 兼容层为什么不等于完整替代

以固定版本QuantDash日线兼容层为例，它只承接已结束A股不复权日线，返回日期、代码和OHLC。没有成交量、成交额、分钟、快照或自动备用源。这个限制并不说明原生SDK没有其他入口，只说明这份兼容代码没有把那些入口变成已验证的AKShare替代合同。

| 下游使用方式 | 迁移判断 |
| --- | --- |
| 只比较收盘与20日均线 | 可以针对不复权历史日线做局部验证 |
| 使用前复权均线 | 先确认价格口径，不能沿用只支持不复权的入口 |
| 筛选成交量放大 | 缺量的兼容层不够用 |
| 同时取名称、快照和行业数据 | 保留这些独立调用并分别判断 |
| 希望失败自动切换其他来源 | 属于额外应用逻辑，不能推断已内置 |

把暂不支持的部分写出来，有助于缩小一次迁移的范围。若两种入口能够共存，就不必为了“全迁移”的口号同时改变所有取数点。

## 3. 计算层应有自己稳定的小合同

下面用合成数据展示这一点：两个取数函数返回同一个字段合同，选股逻辑只处理日期和收盘，不知道网络或账号。两个例子没有请求真实行情，也不是跨来源结果一致性的实测。

```python
import pandas as pd


def normalize_for_rule(frame):
    if not {"日期", "收盘"}.issubset(frame.columns):
        raise ValueError("日线合同不满足")
    f = frame[["日期", "收盘"]].copy()
    f["日期"] = pd.to_datetime(f["日期"], errors="raise")
    f["收盘"] = pd.to_numeric(f["收盘"], errors="raise")
    if f.isna().any().any() or f["日期"].duplicated().any():
        raise ValueError("输入缺失或日期重复")
    if f["收盘"].le(0).any() or f["收盘"].isin([float("inf"), -float("inf")]).any():
        raise ValueError("输入价格不合法")
    return f.sort_values("日期")


def select_by_ma(loader, query):
    frame = normalize_for_rule(loader(**query))
    if len(frame) < 20:
        return {"status": "insufficient_history", "selected": None}
    ma = float(frame["收盘"].tail(20).mean())
    last = float(frame["收盘"].iloc[-1])
    return {"status": "valid", "selected": last > ma,
            "ma20": ma, "last_close": last}


def example_loader(**query):
    return pd.DataFrame({"日期": pd.bdate_range("2026-07-01", periods=24),
                          "收盘": [20.0 + i * 0.05 for i in range(24)]})


query = {"symbol": "000001", "period": "daily", "start_date": "20260701",
         "end_date": "20260831", "adjust": ""}
print(select_by_ma(example_loader, query))
```

这里故意将历史不足表示为`selected=None`，与有效输入下的`False`不同。缺数据不是震荡，也不是“没选中”；这种区别在更换数据入口以后尤其重要，否则迁移过程中多出来的空表会改变策略结果却不被发现。

## 4. 对照真实入口时，保留双路径

纯函数分离后，可以让旧入口与新入口都走同一计算函数，逐项比较。其他AKShare调用继续保留，不让日线迁移改变它们。真实对照必须由拥有相应权限的环境执行，并使用已结束、相同范围与相同复权的日线。

```python
import akshare as ak
from quantdash_akshare import stock_zh_a_hist_em

# 只在准备验证的日线位置注入新入口
providers = {"akshare": ak.stock_zh_a_hist_em,
             "quantdash_daily_adapter": stock_zh_a_hist_em}


def inspect_both(query):
    outcome = {}
    for name, loader in providers.items():
        try:
            outcome[name] = select_by_ma(loader, query)
        except Exception as exc:
            outcome[name] = {"status": "failed", "error_type": type(exc).__name__}
    return outcome
```

异常记录保留来源和类型，避免直接输出可能含密钥或响应内容的完整文本。这个比较函数不会自动重试或切源。若一侧失败，结果就是一侧失败，而不是用另一侧覆盖后称“两侧一致”。

只比较最后一个选股结果还不够。两份数据可能都让`last>MA20`成立，但日期窗口和中间价格已经变化。应在计算前检查日期集合、单侧缺失和OHLC，再比较MA20与最终条件；这些验收才是迁移的主要工作。

## 5. 如何估计实际维护成本

可以把改动列成三部分：接口映射需要改多少处；已有算法是否真的只依赖支持字段；验证与回退需要哪些记录。每处都给出明确结论，例如“这处只消费不复权收盘，可以测试”“这处需要量额，保留原入口”“这处需要前复权，另行验证”。

若原有脚本结构混乱，迁移会顺带暴露环境、代码前导零、排序、未收盘数据和缺失值问题。这些不是换一套函数名就能消失的。也不要把一次整理代码的时间写成所有用户的固定维护成本。

原生QuantDash SDK提供按标的或股票池读取行情等入口，但账户可用范围与兼容适配器支持范围必须分开。新增能力应另立输入合同，不能悄悄加入当前策略后继续比较“同一套筛选”。

## 6. FAQ

**Q：1. 数据列名相同，为什么还不能直接切换？**

**A：** 列名不表达完整语义。同叫收盘可能有不同复权、日期标签或历史修订；同叫量也可能单位不同。只有这些条件都核对以后，计算函数的复用才有意义。

**Q：2. 双入口会不会让代码更复杂？**

**A：** 如果只把差异限制在取数层，复杂度可以被明确隔离。直接替换整个模块虽然表面简洁，却可能让其他未覆盖功能在运行中才失败。对照通过后是否继续保留双入口，再由维护需求决定。

**Q：3. 能否先把缺数当零，保证整轮扫描有输出？**

**A：** 那会把取数故障改写成真实输入，影响均线、量能和结果数量。更合适的是单列失败与有效样本，并明确是否允许部分报告，而不是把所有情况包装成一次成功扫描。

## 7. 小结

迁移量取决于脚本依赖的真实合同。先拆取数与计算，再局部替换、逐日比较和保留失败，得到的工作量才可解释。文章中的窄日线示例不承诺一行替换所有AKShare功能，也没有执行新的行情或策略验证。

## 8. 参考

- [适配器明确支持的合同](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [QuantDash原生SDK](https://pypi.org/project/quantdash/0.1.0/)
