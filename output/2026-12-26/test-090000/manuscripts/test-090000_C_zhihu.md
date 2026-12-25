# 想试一个新行情入口，为什么最好别把 notebook 里的 ak 全换掉？

**一句话回答：** 可以先把同一只股票的日线交给两个独立函数，保留原库的其他入口。检验迁移是否可靠，关键在于重启后还能比较，也还能切回去。

## 1. 一份笔记本里可能藏着三个版本的函数

你今天改了第一格的 import，却只运行了最后一格，内存里的旧对象仍在工作。旁边另一个函数可能早就通过 from import 保存了独立引用。屏幕上两张图很接近，连是不是从两个入口读出来的都无法确定。先列出入口，再把取数写成独立函数，问题会缩小很多。

| 想确认的事|最小动作|保留什么 |
| --- | --- | --- |
| 有没有改到别的地方|检查原库绑定|导入单元 |
| 两个来源是否相同|按日核对四价|差异清单 |
| 能否撤回|重启后只跑原路径|旧结果 |

## 2. 哪些信息能从接口中得到

不妨先认识底层客户端：日线请求里的 none 明确使用不复权价格，返回表还可能包含成交量和金额。这和兼容层向老脚本承诺的六个字段是两件事。示例按条数取样，用它交叉核对时要先确认目标日期确实在样本中。

```python
from quantdash import QuantDash

def bars(symbol="600519.SH"):
    qd = QuantDash()
    data = qd.klines.get(symbol, period="1d", count=30,
                         adjust="none", to_dataframe=True)
    if data.empty or data["timestamp"].duplicated().any():
        raise ValueError("check timestamps")
    fields = ["timestamp", "open", "high", "low", "close", "volume", "amount"]
    return data[fields].sort_values("timestamp").copy()
```

## 3. 把判断放进一个小实验

如果准备亲手比较，可装好两套依赖并核对授权，传给 compare 两个已经过去的日期，例如同一周的周一和周五。第一遍只看哪些日期只在一边出现，第二遍再看共同日期的开收高低。函数只定义步骤，不自动请求行情。

```python
import akshare as original
from quantdash_akshare import daily as adapter

def compare(start, end):
    params = dict(symbol="000001", period="daily", start_date=start,
                  end_date=end, adjust="")
    old = original.stock_zh_a_hist
    alternative = adapter.stock_zh_a_hist_em
    left = old(**params)
    right = alternative(**params)
    assert original.stock_zh_a_hist is old
    fields = ["日期", "开盘", "收盘", "最高", "最低"]
    import pandas as pd
    def standard(frame):
        out = frame[fields].copy()
        out["日期"] = pd.to_datetime(out["日期"], errors="raise").dt.date
        if out.isna().any().any() or out["日期"].duplicated().any():
            raise ValueError("invalid daily rows")
        return out
    return standard(left).merge(standard(right), on="日期", how="outer",
                                suffixes=("_old", "_candidate"),
                                indicator=True, validate="one_to_one")
```

## 4. 适用范围与排查顺序

首版适配器仅适用于已经结束的单股日线，不复权，日期跨度不超过 366 天。比较时把日期统一到上海市场，代码保留六位。旧研究若依赖复权收益或成交量，先保留原入口，不能假设另一个名叫 history 的扩展就能无缝接手。

## 5. FAQ

**Q：1. 有扫描工具是不是可以直接批量替换？**

**A：** 扫描报告能帮助找到写在源文件里的调用。动态导入、其他单元保存的函数和未运行的分支，仍需自己清点。

**Q：2. 为什么要专门做一次回退？**

**A：** 这能暴露脚本是否悄悄依赖新表的列名或内存状态。删掉候选调用后，原分析应该可以从空内核重新完成。

## 6. 小结

先在一小段历史上证明两个入口能独立运行，再决定哪些单元值得迁移。发现差异时，能留下原来的分析路径比一次替换多少行更重要。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [AKShare 适配器首版兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
