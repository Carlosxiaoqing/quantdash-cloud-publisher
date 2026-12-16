# 旧AKShare教程报“没有这个函数”，值得因此更换行情接口吗？

**一句话回答：** 先把环境和函数更名问题解决，再讨论换源；`stock_zh_a_hist`在1.20.46更名并不代表所有日线能力都失效，而另一套兼容层有同名函数也不代表能接管整份脚本。

## 1. 先判断你真正遇到的是什么

看到“module has no attribute”时，容易把原因归到网络或数据服务。然而这类错误描述的是Python在当前模块里没有找到名称，取数代码可能根本还没有开始。多试几次、增加等待、改变请求日期，都无法让不存在的模块属性突然出现。

AKShare更新记录把`stock_zh_a_hist`到`stock_zh_a_hist_em`的变化列为不兼容更名。旧教程若没有标出对应依赖版本，复制后出现问题并不意外。正确的问题首先是“这段代码对哪个版本成立”，随后才是“该版本能否满足我的数据需求”。

一个包的升级和一个数据源的替换，成本不同。前者可能只涉及少数调用点，后者还要重新处理代码格式、列名、复权、历史覆盖、权限和缺数。如果先把两者混在一起，很可能花很多时间迁移，最后才发现最初只需要改一个名称。

## 2. 用一个只读诊断把环境问题收窄

不要仅凭“我刚更新了”作判断。Notebook内核、终端和服务器任务可能各自使用不同解释器；脚本也可能与库同名。下面不请求行情，只显示正在使用的环境以及两个名称是否存在：

```python
from importlib import import_module
from importlib.metadata import version, PackageNotFoundError
import sys


def diagnose():
    try:
        installed = version("akshare")
    except PackageNotFoundError:
        return {"python": sys.executable, "status": "not installed"}
    module = import_module("akshare")
    available = {}
    for name in ["stock_zh_a_hist", "stock_zh_a_hist_em"]:
        try:
            available[name] = callable(getattr(module, name))
        except AttributeError:
            available[name] = False
    return {"python": sys.executable, "distribution_version": installed,
            "module_path": module.__file__, "callable_names": available}


print(diagnose())
```

路径比“安装成功”更能说明运行的实际对象。若指向项目里的同名文件，先处理遮蔽；若解释器不是目标环境，先把依赖装到目标解释器。完成这些检查后，再按照版本记录修改函数名，并核对签名是否还接受自己的参数。

## 3. 修复名称不等于完成数据验收

即便新函数可以调用，后续仍可能遇到网络故障、历史覆盖变化或字段差异。可以把验收分成三个小问题：能不能调用、是否返回预期交易日、返回值能否支持原来的计算。

例如一个均线脚本只需要日期与收盘，但成交量筛选还需要明确量的单位；有些价格必须保持前复权，有些涨跌停判断却要使用未复权价格。把这些需求列出来，比先寻找一套“全部兼容”的入口更实际。

| 你的观察 | 说明到了哪一步 | 仍然没有说明什么 |
| --- | --- | --- |
| 找到了新函数 | 当前环境提供此入口 | 网络与账号一定可用 |
| 返回了非空表 | 这次查询有数据 | 日期完整、口径正确 |
| 一只股票的均线相同 | 这个样本满足比较条件 | 所有股票、日期与周期都相同 |
| 另一模块有旧别名 | 它自行提供这一兼容名 | 可直接替换AKShare全部功能 |

因此，更名修复后先跑一个范围小、日期明确的验证，再恢复常规研究。不要把单个成功样本包装成接口长期稳定性或全市场一致性的结论。

## 4. 真要评估第二来源，先做依赖清单

把脚本分为取数、清洗、指标与筛选四层，记录每层消费什么。若取数点只有不复权历史OHLC，迁移范围可能很小；若还用到分时、快照、成交量、财务或其他接口，迁移就是多项任务，不能用一行`import`估算工作量。

固定版本QuantDash日线适配器是一个有明确窄范围的例子：它接受指定A股代码、显式开始和结束日期，返回日期、代码及OHLC；只允许已结束日期与不复权日线，不支持快照、分钟、成交量/额或自动备源。原生SDK的其他功能不能自动算作这个兼容模块已经支持。

若需要验证自己是否只依赖少量字段，可以先给纯计算函数一个不联网的合成样本。以下仅用于检查计算层的输入边界，并不表示任一供应商真实行情：

```python
import pandas as pd


def close_mean(frame, window=20):
    if window < 1 or not {"日期", "收盘"}.issubset(frame.columns):
        raise ValueError("窗口或列不合法")
    f = frame[["日期", "收盘"]].copy()
    f["日期"] = pd.to_datetime(f["日期"], errors="raise")
    f["收盘"] = pd.to_numeric(f["收盘"], errors="raise")
    if f.isna().any().any() or f["日期"].duplicated().any():
        raise ValueError("缺失或重复日期")
    if f["收盘"].le(0).any() or f["收盘"].isin([float("inf"), -float("inf")]).any():
        raise ValueError("价格无效")
    if len(f) < window:
        raise ValueError("观测数量不足")
    return float(f.sort_values("日期")["收盘"].tail(window).mean())


synthetic = pd.DataFrame({"日期": pd.bdate_range("2026-07-01", periods=20),
                          "收盘": list(range(10, 30))})
print(close_mean(synthetic))
```

业务函数能够独立验证之后，再替换取数入口，更容易分辨问题来自接口还是算法。真正对照时仍需使用同一证券、时间区间和复权，保留单侧缺日与差异，而不是只看最终筛出的股票数量一样不一样。

## 5. 什么时候才值得迁移

如果只是旧名失效而新名满足原合同，先完成局部修复通常更可控。如果持续出现满足不了的覆盖、频率、数据语义或维护问题，才有理由评估其他来源。比较依据应是可核实的需求，而不是“代码少”“有API所以不会失败”之类口号。

另一来源也可能有权限、请求预算和历史深度限制。迁移计划应允许保留原接口、针对性替换日线、分别验收；遇到未知列不填零，遇到拒绝不反复请求，也不要为追求“已经迁移”改变指标定义。

## 6. FAQ

**Q：1. 为什么旧教程能运行，我的环境却不行？**

**A：** 教程与当前依赖版本可能不同，当前解释器也可能导入了别处的包。更名记录、实际模块路径和函数是否可调用，能比单看报错截图更快缩小问题。

**Q：2. 降回旧版是不是最省事？**

**A：** 在隔离环境复现旧代码可以帮助定位，但旧版也可能依赖已经变化的上游。是否回退要结合安全维护、其他调用点和可恢复性判断，不能把“旧名称存在”当作完整解决。

**Q：3. 只比最终MA20相同够不够？**

**A：** 还不够。先比较日期、OHLC与窗口成员，说明数据是否包含未结束交易日、是否缺日和复权是否相同。最终均值相等也可能掩盖不同的中间序列。

## 7. 小结

处理这类错误最划算的起点是把问题拆小：先定位当前环境与更名，再验证数据合同，最后决定是否迁移。这样既不会把本地名称错误误判成远端故障，也不会把另一套窄范围兼容函数当成整库替代品。

## 8. 参考

- [AKShare版本变化与更名](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)
- [QuantDash日线兼容层边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
