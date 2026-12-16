# 选股脚本只换日线入口：用依赖注入保留指标和其他AKShare调用

**一句话回答：** 先找出脚本实际消费的函数与字段，再把满足相同合同的日线取数点注入计算函数；不复权OHLC可以单独验证，快照、成交量和其他AKShare功能不能因一次导入替换就视为已经迁移。

## 1. 改动量来自依赖，不来自import行数

一个脚本可能同时取得股票名称、日线收盘、全市场快照和成交额，然后计算均线、量能与筛选条件。即便日线入口提供相近参数，也不代表另外几项能够同时替换。估算迁移量时应先列出取数点和下游消费，而不是搜索`import`出现几次。

固定版本的QuantDash日线兼容适配器输出日期、六位代码与OHLC，只支持已结束日期、不复权和`period="daily"`。它没有成交量/额、快照、分钟、批量、自动重试或备用源。如果策略读取`成交量`，这条兼容路径就不满足其输入合同，不能补零让程序继续。

| 现有调用或依赖 | 可否由该日线兼容层接管 | 推荐边界 |
| --- | --- | --- |
| 已结束历史日线OHLC | 在支持代码、日期范围内单独验收 | 只替换相应取数函数 |
| 前复权/后复权 | 此版本不支持 | 保留原入口或另验原生SDK |
| 成交量、成交额 | 此版本不输出 | 保留原数据来源，不填默认量 |
| 股票名称与其他数据 | 不属于该合同 | 继续显式使用原有库 |
| 快照、分钟与全市场扫描 | 此模块不支持 | 独立接口与权限核查 |

## 2. 让计算函数只依赖确定的列

下面的纯函数消费日期与收盘，检查排序、重复、非有限数和窗口。它不知道数据从哪来，也不根据函数名称推断数据质量。样例采用20日均线和最后收盘比较，完整返回实际窗口范围。

```python
import pandas as pd


def evaluate(frame, window=20):
    if window < 1 or not {"日期", "收盘"}.issubset(frame.columns):
        raise ValueError("缺少计算所需字段")
    f = frame[["日期", "收盘"]].copy()
    f["日期"] = pd.to_datetime(f["日期"], errors="raise")
    f["收盘"] = pd.to_numeric(f["收盘"], errors="raise")
    if f.isna().any().any() or f["日期"].duplicated().any():
        raise ValueError("日期/价格缺失或重复")
    if f["收盘"].le(0).any() or f["收盘"].isin([float("inf"), -float("inf")]).any():
        raise ValueError("价格必须为有限正数")
    f = f.sort_values("日期")
    if len(f) < window:
        raise ValueError("历史不足，不返回中性结果")
    prices = f["收盘"].tail(window)
    average = float(prices.mean())
    last = float(prices.iloc[-1])
    return {"above_ma": last > average, "close": last, "ma": average,
            "window": window, "last_date": f["日期"].iloc[-1].date().isoformat()}


def screen_one(fetch_daily, symbol, start_date, end_date):
    frame = fetch_daily(symbol=symbol, period="daily", start_date=start_date,
                        end_date=end_date, adjust="")
    return {"symbol": symbol, **evaluate(frame)}
```

只取所需列使合同更清楚，但不能据此隐藏缺失的策略依赖。若真正的筛选还包括量比，必须将量的单位和有效性加入函数合同；不能为了迁移方便暂时删掉条件，然后把结果称为同一策略。

## 3. 用不联网样本验证计算层

下面的测试数据完全合成，仅检验依赖注入与窗口计算，不代表任何股票的行情，也未验证线上权限。可先检查计算函数，再在获权环境对真实取数入口进行对照。

```python
import pandas as pd


def synthetic_daily(**query):
    return pd.DataFrame({
        "日期": pd.bdate_range("2026-07-01", periods=25),
        "收盘": [10 + i / 10 for i in range(25)],
    })


result = screen_one(synthetic_daily, "000001", "20260701", "20260831")
assert result["window"] == 20 and result["above_ma"]
print(result)
```

`synthetic_daily`只模拟返回形状，没有模拟真实交易日历、停牌或价格调整。它的用途是确认计算层并不需要知道网络、API Key或供应商对象，不能替代两来源数据一致性验收。

## 4. 在真实脚本里只换已确认的调用点

原来使用AKShare时，可以显式给`screen_one`传入当前版本的日线函数。改用兼容层时，仅替换这个参数，保留其他AKShare调用。以下片段需要相应项目及依赖已经按其说明安装，密钥在环境中设置；本文没有实际请求行情。

```python
import akshare as ak
from quantdash_akshare import stock_zh_a_hist_em as qd_daily

# 其他业务仍然明确使用AKShare，不把整个模块别名替换掉
name_table_loader = ak.stock_info_a_code_name

# 可分别在自己的获权环境运行并比较；日期、周期和价格口径保持一致
query = {"symbol": "000001", "start_date": "20260701", "end_date": "20260831"}
old_result = screen_one(ak.stock_zh_a_hist_em, **query)
new_result = screen_one(qd_daily, **query)
print(old_result)
print(new_result)
```

这里的`name_table_loader`仍指向AKShare。它说明取数点可以共存，不需要为了日线迁移把其他功能也换掉。也不要把兼容模块直接命名为`ak`后期望任意旧调用继续存在；这会把“不支持的函数”变成运行到那里才暴露的隐患。

兼容层要求显式起止日期、上海时区已结束的范围，并限制单次跨度。超出范围时应拆分并对重叠区间验收，不能通过更大`count`参数绕过合同；该模块的参数与原生SDK并不完全相同。

## 5. 验收成本怎样记录

先按相同交易日比较两侧原始列，再看指标和最终选择。至少保存共同日期数量、单侧缺失日期、重复检查、OHLC差值、有效MA20点数、查询参数和版本。只看两个布尔结果一样，无法排除双方都缺了一段历史。

把工作分成必须改的输入映射、必须补的合同验证和暂时保留的原调用。维护成本应根据实际改动与验证记录估算，不能仅因为示例只换一个函数参数就承诺整个项目一行完成。原生SDK有更多行情入口，也不意味着它们都经过了当前兼容层验证。

## 6. FAQ

**Q：1. 指标函数一行不改，就能说迁移成功吗？**

**A：** 只能说明计算函数可复用。还要确认输入的交易日期、价格口径、窗口与缺失情况保持一致，并核对真实数据差异；不变的代码也可能算着不同的数据。

**Q：2. 原脚本需要成交量，能先填零等以后再补吗？**

**A：** 不可以把它当作等价迁移。零代表真实数值，会改变量比和筛选结果。应明确该能力缺失，保留原入口或另行验证有该字段及单位合同的原生接口。

**Q：3. 为什么不直接把整个库替换掉？**

**A：** 当前兼容范围是窄日线合同，其他功能没有承诺。逐点替换更容易回退、定位差异，也不会让名称表、快照等无关调用受到影响。

## 7. 小结

迁移应围绕输入合同和实际依赖展开。把取数点从计算层抽出来，只替换证据支持的部分，保留不在范围内的调用，再用固定样本验证日期与数值。这样估计出的改动量，才比“换一个import”更接近真实维护工作。

## 8. 参考

- [日线适配器支持范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [QuantDash原生SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
