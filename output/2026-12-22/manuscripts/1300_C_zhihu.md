# 价格曲线没变，回撤为什么变了？先检查高点有没有被截掉

**一句话回答：** 相同的近20日曲线不一定对应相同回撤，因为真正的参照高点可能在图表之外。

## 1. 两张一样的图可以得到不同答案

设可见区只有90和95这两个合成价格。此前高点是100时，95距离峰值是一个比例；此前高点是120时，距离又不同。图没画出过去，不等于过去对计算没有影响。若报告不带峰值来源，读者容易把差异误解为程序随机波动。

因此“近20日回撤”最好拆开说：是只在20日内寻找峰值，还是展示20日、峰值回看更长范围？这两个定义都可以研究，不能同一个按钮今天按前者、明天按后者。

## 2. 最有用的说明是峰点在哪里

我会在每一行旁边保留峰价和峰点日期，再显示峰点是否落在图上。图外高点不必硬画进来，可以在说明中列出。这样读者知道曲线下方的回撤并不是只由可见片段产生。

|变化|是否需要重新计算|
|---|---|
|只改图表可见起点|长范围输入有效时只改展示|
|更换峰值回看起点|需要重算定义|
|改成另一种复权|需要重取或核对整段口径|
|输入价格被修订|需要保存版本并核查|

同价高点出现多次，也应选定日期政策。本文记第一次，以免几天同价让峰点来源反复跳动；若需要最近峰点，可以改政策，但要在报告中明确。

## 3. 查询时别让两份范围各用默认参数

下面用QuantDash日线表达长回看与短展示的差别，显式传相同复权和末端。配置好环境密钥后才可真实调用；当前示例只是调用路径，没有行情结果。

```python
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"], max_retries=0)
z = ZoneInfo("Asia/Shanghai")
def ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=z).timestamp()*1000)
common = dict(period="1d", end_time=ms("2026-12-19"), adjust="none", to_dataframe=True)
anchor = qd.klines.get("600000.SH", start_time=ms("2026-09-01"), **common)
view = qd.klines.get("600000.SH", start_time=ms("2026-12-01"), **common)
print({"anchor_rows": len(anchor), "view_rows": len(view)})
```

实际使用可从长范围响应直接截取短窗，从而确保重叠区是同一版本。若分别查询，需比较共同日期和价格。账户能返回多长历史、是否缺行以及是否修订，都要看实际证据，不把查询参数当作完整性证明。

## 4. 把峰值来源放进结果结构

```python
from datetime import date
from math import isfinite

def report(history, view_start, view_end):
    rows = sorted(history, key=lambda r: r["day"])
    if len({r["day"] for r in rows}) != len(rows):
        raise ValueError("duplicate_day")
    peak = None
    output = []
    for r in rows:
        d, p = date.fromisoformat(r["day"]), r["close"]
        if not isinstance(p, (int, float)) or not isfinite(p) or p <= 0:
            raise ValueError("invalid_close")
        if d > view_end:
            continue
        if peak is None or p > peak[1]:
            peak = (d, p)  # 同价峰值保留最早日期。
        if view_start <= d:
            output.append({"day": d.isoformat(), "close": p,
                           "drawdown": p/peak[1]-1,
                           "peak_day": peak[0].isoformat(), "peak_price": peak[1],
                           "peak_inside_view": view_start <= peak[0] <= view_end})
    return output

# 两条合成曲线拥有相同可见片段，但窗口外的峰值不同。
visible = [{"day": "2026-12-17", "close": 90}, {"day": "2026-12-18", "close": 95}]
a = report([{"day": "2026-11-30", "close": 100}]+visible,
           date(2026,12,17), date(2026,12,18))
b = report([{"day": "2026-11-30", "close": 120}]+visible,
           date(2026,12,17), date(2026,12,18))
assert a[-1]["drawdown"] != b[-1]["drawdown"]
assert not a[-1]["peak_inside_view"] and not b[-1]["peak_inside_view"]
print(a, b)
```

这段离线代码逐日更新参照高点，保留最早同价峰点，之后才选择可见范围。两个合成输入共享可见片段，只有图外高点不同；输出中数值与文字依据会一同变化。重复日期直接拒绝，避免同一日期的两版价格无声覆盖。

## 5. 别把回看范围叫成全部历史

有限查询下能说的是“这段已取得数据内的高点”。如果缺了早期或中间记录，就不能保证真正最高价已经出现。这个限制应放在报告元信息里，而不是靠使用者猜测。

回撤也不是账户收益。不同复权方式会改变价格表示，持仓现金流、费用和股数又影响净值。本文只处理价格相对已知峰值的窗口口径，不支持从一张回撤图推导交易建议。将时间依赖保存清楚，才能避免下次重开会话又从图表第一天重新算起。

## 6. FAQ

**Q：1. 只想算窗口内回撤可以吗？**

**A：** 可以。把回看起点与展示起点设成同一天，并明确这是局部窗口定义，别与更长历史口径混用。

**Q：2. 为什么峰点日期没有每天更新？**

**A：** 本文同价保留首次出现日，只有更高价格才更新；这是一项显式的本地政策。

**Q：3. 输入不全时怎样写结果？**

**A：** 保留计算所用范围和缺失说明，只称已取得样本内的峰点，不冒充全历史最高。

## 7. 小结

回撤需要解释参照物。峰价从何时开始寻找、哪一天出现、是否在当前图内，比单独一个百分比更能说明问题。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线练习，打开模板后可运行 Python](https://quantdash-marketlab.pages.dev/?template=drawdown&utm_source=zhihu)
