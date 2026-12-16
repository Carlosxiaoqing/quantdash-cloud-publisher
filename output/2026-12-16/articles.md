# QuantDash 2026-12-16 文章合稿

时区：Asia/Shanghai；共22篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。

## A组

### 第1篇 · 13:00

<!-- article:2026-12-16_1300_A_csdn -->
#### CSDN

来源：Sheet2 补充选题 idea.md A01（第296行）｜AKShare 报错找不到 stock_zh_a_hist，先查版本还是换数据源？

标题：AKShare找不到stock_zh_a_hist：先定位接口更名，再判断是否需要换源

摘要：定位AKShare函数更名、环境与错误阶段，区分局部修复和窄日线迁移。

正文：

**一句话回答：** `stock_zh_a_hist`不存在时先核对解释器、导入路径与AKShare版本；1.20.46已将它更名为`stock_zh_a_hist_em`，这类本地名称错误不等于行情服务失效，也不应先做网络重试。

##### 1. AttributeError发生在哪一层

从旧教程复制代码后，`ak.stock_zh_a_hist(...)`可能立即抛出`AttributeError`。这一步通常尚未发送行情请求：Python先在已导入模块里查找属性，找到函数以后才会进入取数逻辑。因此“函数不存在”“连接超时”“账号无权限”是三个不同的问题，处理顺序不能颠倒。

AKShare更新记录明确说明，1.20.46给一批行情函数补上数据源后缀，日线入口由`stock_zh_a_hist`改为`stock_zh_a_hist_em`。后续版本对旧名可能给出更具体的提示，但不表示会透明转发到新函数。不要依赖旧名在所有安装版本里继续有效。

##### 2. 先看实际运行的是哪个环境

终端里显示的版本，未必是Notebook、编辑器或定时脚本使用的版本。还要排除项目目录中有`akshare.py`或同名文件夹遮蔽真正的包。下面只做环境和函数存在性检查，不读取密钥、不访问行情：

```python
import inspect
import sys
from importlib.metadata import version, PackageNotFoundError

print("Python:", sys.executable)
try:
    print("AKShare distribution:", version("akshare"))
except PackageNotFoundError:
    raise SystemExit("当前解释器没有安装AKShare")

import akshare as ak
print("Imported module:", ak.__file__)
for name in ("stock_zh_a_hist_em", "stock_zh_a_hist"):
    try:
        function = getattr(ak, name)
    except AttributeError:
        print(name, "not available in this imported module")
        continue
    print(name, "callable:", callable(function))
    if callable(function):
        print("signature:", inspect.signature(function))
```

如果模块路径指向你自己的脚本，先改文件名并清理对应缓存；如果解释器不一致，使用该解释器的`python -m pip`管理依赖。不要一边更新系统包，一边继续运行另一个虚拟环境。

安装或升级前记录当前版本，并在隔离环境验证。升级可能同时改变其他接口，生产脚本应保留可回退的依赖记录，而不是将所有依赖盲目升级后再排查。

##### 3. 名称更正后再检查请求合同

确认当前版本提供新函数以后，可将调用点改为新名称，并显式保留日期、周期和价格调整参数。下面的日期只是已结束历史区间的调用示例，不是本次执行过的行情验收：

```python
import akshare as ak
import pandas as pd

bars = ak.stock_zh_a_hist_em(
    symbol="000001", period="daily",
    start_date="20260701", end_date="20260831", adjust="",
)
required = {"日期", "开盘", "收盘", "最高", "最低"}
if bars is None or bars.empty or not required.issubset(bars.columns):
    raise RuntimeError("日线为空或字段合同不符")
bars = bars.copy()
bars["日期"] = pd.to_datetime(bars["日期"], errors="raise")
if bars["日期"].isna().any() or bars["日期"].duplicated().any():
    raise ValueError("日期缺失或重复")
print(bars.sort_values("日期").head().to_string(index=False))
```

六位代码必须保留字符串前导零。这个例子使用不复权日线；若自己的算法消费前复权价格、成交量或其他列，不能因为新函数能返回OHLC，就跳过这些额外合同的核验。

##### 4. 不同错误应走不同的下一步

| 现象 | 先核对 | 此时不该做什么 |
| --- | --- | --- |
| 属性或导入名称不存在 | 版本、更名记录、模块路径 | 高频重试HTTP或立刻换数据源 |
| 网络超时、连接中断 | 网络、上游状态、允许频率 | 把暂时故障当成本地函数缺失 |
| 认证/权限拒绝 | 当前账号、接口与标的权限 | 通过改IP或增加并发绕过限制 |
| 有数据但指标不一致 | 日期、单位、复权、字段和排序 | 仅比较一行收盘就宣布完全兼容 |
| 空表 | 日期区间、交易日、覆盖与错误 | 直接解释成策略没有匹配 |

如果更名修正后请求正常，原问题就已经解决。是否更换来源应根据长期维护、数据范围和接口合同另行评估，不应把修复一个方法名扩大成整套系统迁移。

##### 5. 评估第二来源时，先圈出可迁移范围

QuantDash的固定版本AKShare兼容适配器提供`stock_zh_a_hist_em`，并让`stock_zh_a_hist`指向同一个适配函数。这是**该适配器自己的兼容选择**，不是AKShare所有版本都保留旧名的证据。

它仅支持已结束的A股不复权历史日线，输出日期、六位代码和OHLC，要求显式起止日期，并限制单次自然日跨度。它不支持快照、分钟线、复权、成交量/额，也没有自动重试或备用源。已有脚本如果依赖这些能力，不能简单把整个`import akshare as ak`换成兼容模块。

迁移前列出真正消费的列、函数、周期和价格口径。只改满足合同的日线取数点，其他AKShare调用先保持独立；用同一历史范围逐日对齐，再比较OHLC和均线。某个样本通过不代表整个市场或全部账号权限都通过。

##### 6. FAQ

**Q：1. 报错提示了新名称，是否说明旧名还能自动调用？**

**A：** 不一定。提示可以只是帮助定位更名，实际旧名仍抛出异常。以当前模块提供的可调用对象和对应版本更新记录为准，显式修改调用点更容易复查。

**Q：2. 更新AKShare以后还是报同样错误怎么办？**

**A：** 先重新检查`sys.executable`与`ak.__file__`，确认运行环境确实更新并且没有同名文件遮蔽。交互环境可能还持有已导入模块，重新启动对应内核后再验证，不能只看安装命令执行成功。

**Q：3. 兼容适配器的旧别名可用，能否直接替换整个库？**

**A：** 不能据此推断。该版本只覆盖指定的不复权日线合同；快照、分钟、成交量和其他AKShare数据需要分别处理。未知字段不补零，缺权限不当作空行情，验证范围也不外推。

##### 7. 小结

先判断错误发生在本地查找、网络请求还是数据解析阶段，再做对应修复。接口更名通常是一个可定位的兼容问题；真正的来源迁移应建立在明确的列、日期和能力清单上。把这两件事分开，能避免为解决一个名称错误而引入更大的语义变化。

##### 8. 参考

- [AKShare更新记录](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)
- [固定版本日线适配器支持边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

<!-- article:2026-12-16_1300_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第138行｜从 Excel 手动选股到 Python 自动化：一个散户的进化路径

标题：把Excel选股流程搬进Python：从条件记录到收盘后扫描

摘要：从人工条件到快照初筛、MA5/MA20与放量检查、CSV留档和通知，补齐字段、时点、失败状态与调度边界。

正文：

**一句话回答：** 先把人工判断写成可检查的条件，再依次完成行情初筛、历史K线校验、结果留档和失败通知；自动化的价值是规则可重复，不能用执行速度代替数据完整性或策略有效性的验证。

##### 1. 先整理每天重复做的判断

手工选股常见的流程是看涨幅榜、逐个打开K线、在Excel记下代码，第二天再判断是否继续观察。这里真正需要搬进程序的不是鼠标动作，而是选择理由。如果只保存五个代码，没有记录观察时点、成交额门槛和均线条件，过一周便很难解释当时为何入选。

可以先在表格增加几列：观察日期、股票代码、触发条件、用于计算的数据日期、需要复核的异常。随后把“走势不错”拆为明确表达：成交额超过3亿元、涨幅处于3%至8%之间、收盘价高于5日均线且5日均线高于20日均线、当日成交量至少达到此前10个交易日均量的1.5倍。突破前20个交易日最高价可以单独记录为标签，不必偷偷变成额外筛选条件。

这些都是演示规则，不意味着满足条件的股票值得买入。人工花多久、脚本能快多少，要在相同输入范围、接口权限和机器条件下记录，不能直接套用“几秒扫完市场”的结论。

| 手工环节 | 程序需要的输入 | 应保留的结果 |
| --- | --- | --- |
| 翻榜单 | 股票池快照、行情时间 | 查询范围、成功标的数量 |
| 判断涨幅和成交额 | 昨收、最新价、成交额 | 明确单位后的筛选条件 |
| 看均线与量能 | 已完成且排序正确的日线 | 窗口长度、复权口径、异常原因 |
| 记录Excel | 标准化筛选结果 | CSV、运行时间、参数和错误清单 |

##### 2. 从一个明确的数据合同开始

本文使用QuantDash原生SDK的`quotes.get`和`klines.batch`作为取数示例。`symbols`用于指定自选标的，`universes="CN_Stock"`用于按标的池查询；实际权限、返回覆盖与最新时点要由账号和返回内容核对。这里使用的是原生SDK，不是只支持不复权历史日线的兼容层。

安装及密钥通过环境变量处理，不在脚本中写真实值：

```bash
python -m pip install quantdash pandas requests
export QUANTDASH_API_KEY='your-api-key'
```

SDK 0.1.0的快照转换保留`symbol`字段，扩展字段使用`ext.`前缀，例如名称可能为`ext.name`。示例不假定一定存在`change_rate`，而是用`last_price / prev_close - 1`得到小数形式的涨幅：3%对应`0.03`。若昨收缺失、为零或价格非有限，应从筛选输入中剔除并记录。

成交额比较按“元”说明，量能比较要求同一来源、同一单位。只有字段合同确认这一点之后，才能把`3e8`解释为3亿元。不能通过看到一个列名叫`amount`就推断所有数据源的计量单位一样。

##### 3. 先做快照初筛，再读取候选股历史

下面的脚本保留初筛、均线、放量、突破标签和CSV输出的完整路径。运行前用`AS_OF_DATE`指定上海时区已经完成的交易日；交易日历、行情覆盖与账户权限应另行确认。脚本不会把“请求失败”和“当日没有符合条件的股票”合并为一个成功结果。

```python
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from quantdash import QuantDash

SH = ZoneInfo("Asia/Shanghai")
AS_OF = os.environ["AS_OF_DATE"]  # 例如已结束的交易日 YYYY-MM-DD
pd.Timestamp(AS_OF)  # 先校验日期可解析
AMOUNT_FLOOR = 3e8  # 仅在已确认 amount 单位为元时使用
OUT = Path("scan-output")
OUT.mkdir(exist_ok=True)


def ordered_bars(frame):
    needed = {"timestamp", "close", "high", "volume"}
    if frame is None or not needed.issubset(frame.columns):
        raise ValueError("日线缺少必需字段")
    f = frame.copy()
    f["time"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True).dt.tz_convert(SH)
    if f["time"].isna().any() or f["time"].duplicated().any():
        raise ValueError("日线时间缺失或重复")
    f = f.sort_values("time")
    f = f[f["time"].dt.strftime("%Y-%m-%d") <= AS_OF].copy()
    if len(f) < 21:
        raise ValueError("历史不足21根，无法比较此前20日高点")
    if f["time"].iloc[-1].strftime("%Y-%m-%d") != AS_OF:
        raise ValueError("最后交易日与扫描日期不同")
    for c in ("close", "high", "volume"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("价格或成交量非有限")
    if (f["close"] <= 0).any() or (f["volume"] < 0).any():
        raise ValueError("价格或成交量范围错误")
    return f


started = datetime.now(SH).isoformat()
errors = []
with QuantDash(timeout=15.0, max_retries=2) as qd:
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
    required = {"symbol", "timestamp", "last_price", "prev_close", "amount"}
    if snapshot.empty or not required.issubset(snapshot.columns):
        raise RuntimeError("快照为空或缺列，停止本轮")
    snapshot = snapshot.copy()
    if snapshot["symbol"].isna().any() or snapshot["symbol"].duplicated().any():
        raise RuntimeError("快照代码缺失或重复，停止本轮")
    for c in ("last_price", "prev_close", "amount"):
        snapshot[c] = pd.to_numeric(snapshot[c], errors="coerce")
    snapshot["trade_day"] = pd.to_datetime(
        snapshot["timestamp"], unit="ms", utc=True
    ).dt.tz_convert(SH).dt.strftime("%Y-%m-%d")
    finite = ~snapshot[["last_price", "prev_close", "amount"]].isin(
        [float("inf"), -float("inf")]
    ).any(axis=1)
    valid = snapshot[["last_price", "prev_close", "amount"]].notna().all(axis=1)
    valid &= finite & snapshot["prev_close"].gt(0) & snapshot["last_price"].gt(0)
    valid &= snapshot["amount"].ge(0) & snapshot["trade_day"].eq(AS_OF)
    rejected_snapshot_rows = int((~valid).sum())
    snapshot = snapshot.loc[valid].copy()
    snapshot["change_fraction"] = snapshot["last_price"] / snapshot["prev_close"] - 1
    candidates = snapshot.loc[
        snapshot["amount"].gt(AMOUNT_FLOOR)
        & snapshot["change_fraction"].gt(0.03)
        & snapshot["change_fraction"].lt(0.08)
    ].copy()
    symbols = candidates["symbol"].tolist()
    histories = qd.klines.batch(
        symbols, period="1d", count=30, adjust="forward",
        to_dataframe=True, max_workers=2, show_progress=True,
    ) if symbols else {}

records = []
for symbol in symbols:
    try:
        frame = ordered_bars(histories.get(symbol))
        close = frame["close"]
        ma5, ma20 = close.tail(5).mean(), close.tail(20).mean()
        if not close.iloc[-1] > ma5 > ma20:
            continue
        previous_volume = frame["volume"].iloc[-11:-1].mean()
        if previous_volume <= 0:
            raise ValueError("此前10日均量为零，无法计算放量条件")
        if frame["volume"].iloc[-1] < previous_volume * 1.5:
            continue
        previous_high = frame["high"].iloc[-21:-1].max()
        quote = candidates.loc[candidates["symbol"].eq(symbol)].iloc[0]
        records.append({
            "代码": symbol,
            "名称": quote.get("ext.name", ""),
            "涨幅": quote["change_fraction"],
            "日线收盘": close.iloc[-1],
            "MA5": ma5,
            "MA20": ma20,
            "突破前20日高点": bool(close.iloc[-1] > previous_high),
            "数据日期": AS_OF,
        })
    except (ValueError, TypeError, KeyError) as exc:
        errors.append({"symbol": symbol, "error_type": type(exc).__name__})

columns = ["代码", "名称", "涨幅", "日线收盘", "MA5", "MA20", "突破前20日高点", "数据日期"]
result = pd.DataFrame(records, columns=columns)
result.to_csv(OUT / f"selected-{AS_OF}.csv", index=False, encoding="utf-8-sig")
report = {
    "started_at": started, "as_of": AS_OF, "snapshot_rejected": rejected_snapshot_rows,
    "candidates": len(symbols), "selected": len(result), "errors": errors,
    "complete": not errors, "adjust": "forward", "amount_floor": AMOUNT_FLOOR,
}
(OUT / f"report-{AS_OF}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(result.to_string(index=False))
print("存在取数或字段异常，结果不完整" if errors else "本轮处理完成")
```

这里把最后一个均线窗口与前20日最高价窗口分开。`tail(20)`包含当前收盘，而`iloc[-21:-1]`恰好排除当前日；若把今天的最高价也加入“此前最高”，突破判断的含义就变了。涨幅仍来自快照，均线则由同口径日线计算，不用快照最后价冒充前复权收盘价。

##### 4. 输出给Excel，同时留下可追溯记录

CSV可直接用Excel打开，`utf-8-sig`方便中文列名显示。涨幅列保存小数，展示成百分数应由表格格式处理，避免后续又乘100。没有入选项时仍输出有表头的空表，日志里同时区分初筛数量、异常数量和最终数量。

CSV不是完整审计记录。还应保留规则版本、依赖版本、查询参数和当次使用的标的池快照。上例报告保存部分关键信息，但`complete=true`只表示处理过程没有捕获到异常，不代表已经验证全市场覆盖，更不代表选股策略能盈利。用于真实研究前，需要另核停牌、上市时间、返回代码数量与交易日历。

##### 5. 定时和通知是最后增加的两层

先连续手动检查几轮，再考虑调度。下面仅为部署示意，不会因为文章里写了配置就自动创建任务。工作日不是交易日；服务器时区也必须明确，不能以机器默认时区推断15:05一定是上海时间。

```text
# crontab示意：服务器时区已确认是Asia/Shanghai
5 15 * * 1-5 cd /your/path && AS_OF_DATE=$(date +\%F) python daily_scan.py
```

如果使用通知服务，密钥从本机环境读取，不写进正文或日志。通知失败不应抹去已经保存的CSV，也不能把本轮数据不完整的信息改为成功。发送函数可以单独存为`notify.py`：

```python
import os
from datetime import date
import requests


def push_result(results_df, incomplete=False):
    sendkey = os.environ["NOTIFY_SENDKEY"]
    lines = ["状态：" + ("数据不完整，须复核" if incomplete else "扫描处理完成")]
    for _, row in results_df.head(15).iterrows():
        lines.append(f"- {row['代码']} 涨幅{row['涨幅']:.1%} 突破标签{row['突破前20日高点']}")
    response = requests.post(
        f"https://sctapi.ftqq.com/{sendkey}.send",
        data={"title": f"扫描结果 {date.today()}", "desp": "\n".join(lines)},
        timeout=10,
    )
    response.raise_for_status()
```

HTTP成功只证明通知请求被接受到相应层级；实际投递状态须遵循通知服务的响应合同。若不需要外部通知，先保留本地结果即可，无需为自动化额外增加依赖。

##### 6. 数据接口如何比较

AKShare提供多种公开数据接口，Tushare的`daily`适用于指定交易日的日行情，QuantDash提供标的池快照及批量K线入口。它们不应只按代码行数排名。对照时首先统一查询日期、价格调整、金额单位、失败处理和覆盖范围；日行情与盘中快照也不是同一个任务。

SDK里的批量调用减少应用层循环代码，不意味着服务器只收到一次请求，更不意味着可以忽略限频。客户端可配置并发和重试，但权限拒绝、错误参数或上游故障仍需停止并报告。不存在“配置一次就保证跑一年”的推论。

##### 7. 小结

从Excel到脚本可以分四步推进：先固定条件和时点，再让程序生成候选清单，随后保存结果与异常，最后才接入调度和通知。每一步都应能独立核对。自动扫描增加了可复现性，但股票池、行情单位、历史窗口及失败标记依然需要维护；这些检查完成以后，才有讨论策略表现的基础。

##### 8. 参考

- [QuantDash Python SDK](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-16_1300_A_zhihu -->
#### 知乎

来源：Sheet2 补充选题 idea.md A01（第296行）｜AKShare 报错找不到 stock_zh_a_hist，先查版本还是换数据源？

标题：旧AKShare教程报“没有这个函数”，值得因此更换行情接口吗？

摘要：定位AKShare函数更名、环境与错误阶段，区分局部修复和窄日线迁移。

正文：

**一句话回答：** 先把环境和函数更名问题解决，再讨论换源；`stock_zh_a_hist`在1.20.46更名并不代表所有日线能力都失效，而另一套兼容层有同名函数也不代表能接管整份脚本。

##### 1. 先判断你真正遇到的是什么

看到“module has no attribute”时，容易把原因归到网络或数据服务。然而这类错误描述的是Python在当前模块里没有找到名称，取数代码可能根本还没有开始。多试几次、增加等待、改变请求日期，都无法让不存在的模块属性突然出现。

AKShare更新记录把`stock_zh_a_hist`到`stock_zh_a_hist_em`的变化列为不兼容更名。旧教程若没有标出对应依赖版本，复制后出现问题并不意外。正确的问题首先是“这段代码对哪个版本成立”，随后才是“该版本能否满足我的数据需求”。

一个包的升级和一个数据源的替换，成本不同。前者可能只涉及少数调用点，后者还要重新处理代码格式、列名、复权、历史覆盖、权限和缺数。如果先把两者混在一起，很可能花很多时间迁移，最后才发现最初只需要改一个名称。

##### 2. 用一个只读诊断把环境问题收窄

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

##### 3. 修复名称不等于完成数据验收

即便新函数可以调用，后续仍可能遇到网络故障、历史覆盖变化或字段差异。可以把验收分成三个小问题：能不能调用、是否返回预期交易日、返回值能否支持原来的计算。

例如一个均线脚本只需要日期与收盘，但成交量筛选还需要明确量的单位；有些价格必须保持前复权，有些涨跌停判断却要使用未复权价格。把这些需求列出来，比先寻找一套“全部兼容”的入口更实际。

| 你的观察 | 说明到了哪一步 | 仍然没有说明什么 |
| --- | --- | --- |
| 找到了新函数 | 当前环境提供此入口 | 网络与账号一定可用 |
| 返回了非空表 | 这次查询有数据 | 日期完整、口径正确 |
| 一只股票的均线相同 | 这个样本满足比较条件 | 所有股票、日期与周期都相同 |
| 另一模块有旧别名 | 它自行提供这一兼容名 | 可直接替换AKShare全部功能 |

因此，更名修复后先跑一个范围小、日期明确的验证，再恢复常规研究。不要把单个成功样本包装成接口长期稳定性或全市场一致性的结论。

##### 4. 真要评估第二来源，先做依赖清单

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

##### 5. 什么时候才值得迁移

如果只是旧名失效而新名满足原合同，先完成局部修复通常更可控。如果持续出现满足不了的覆盖、频率、数据语义或维护问题，才有理由评估其他来源。比较依据应是可核实的需求，而不是“代码少”“有API所以不会失败”之类口号。

另一来源也可能有权限、请求预算和历史深度限制。迁移计划应允许保留原接口、针对性替换日线、分别验收；遇到未知列不填零，遇到拒绝不反复请求，也不要为追求“已经迁移”改变指标定义。

##### 6. FAQ

**Q：1. 为什么旧教程能运行，我的环境却不行？**

**A：** 教程与当前依赖版本可能不同，当前解释器也可能导入了别处的包。更名记录、实际模块路径和函数是否可调用，能比单看报错截图更快缩小问题。

**Q：2. 降回旧版是不是最省事？**

**A：** 在隔离环境复现旧代码可以帮助定位，但旧版也可能依赖已经变化的上游。是否回退要结合安全维护、其他调用点和可恢复性判断，不能把“旧名称存在”当作完整解决。

**Q：3. 只比最终MA20相同够不够？**

**A：** 还不够。先比较日期、OHLC与窗口成员，说明数据是否包含未结束交易日、是否缺日和复权是否相同。最终均值相等也可能掩盖不同的中间序列。

##### 7. 小结

处理这类错误最划算的起点是把问题拆小：先定位当前环境与更名，再验证数据合同，最后决定是否迁移。这样既不会把本地名称错误误判成远端故障，也不会把另一套窄范围兼容函数当成整库替代品。

##### 8. 参考

- [AKShare版本变化与更名](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)
- [QuantDash日线兼容层边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

### 第2篇 · 15:00

<!-- article:2026-12-16_1500_A_csdn -->
#### CSDN

来源：Sheet2 补充选题 idea.md A06（第321行）｜从 5 只自选股到全市场扫描，同一个 pandas 筛选器怎么复用？

标题：从5只自选股扩到股票池：把pandas筛选器与行情范围分开

摘要：固定输入合同复用pandas筛选，明确指定标的和股票池范围、无效值与统计分母。

正文：

**一句话回答：** 让筛选函数只接收已规范化的代码、最新价和小数涨幅，指定标的与股票池只改变输入范围；字段、时间、权限和覆盖要分别验收，五只自选股的结果不能当作全市场排名。

##### 1. 先固定筛选合同，别先改算法

从几只股票扩到更多标的时，最容易一起改动取数、列名、条件和输出，结果变了却不知道原因。可以先把筛选器定为纯函数：例如最新价大于10、相对昨收涨幅超过2%。这是演示条件，不是策略效果结论；后续扩大范围也不改变这两个阈值。

QuantDash原生SDK提供`quotes.get(symbols=[...])`和`quotes.get(universes=["CN_Stock"])`，两者互斥。指定五个代码说明查询范围是这五个，不意味着它们代表市场；股票池名称也不自动证明当前账号拥有完整查询权限或全部标的都返回。

##### 2. 把原生字段转成稳定输入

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

##### 3. 用五只合成样本检查规则边界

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

##### 4. 扩大范围只替换输入函数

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

##### 5. 结果应该怎样命名

| 输入范围 | 可以输出 | 不应输出 |
| --- | --- | --- |
| 五只自选 | 自选范围内的条件匹配 | 全市场排名、市场匹配比例 |
| 股票池有效返回 | 该次已核查范围的匹配 | 未核对覆盖就称市场全集 |
| 含剔除记录 | 有效子样本与缺项 | 无说明的完整结果 |
| 本地合成表 | 程序分支与格式验证 | 平台权限、实时性和真实价格结论 |

同一筛选器复用的是条件，不是结果分布。不同范围的行业、流动性和上市结构不同，命中比例自然可能变化；没有相同范围与时点，不能用比例差异证明算法或数据源谁更好。

日线兼容适配器没有快照和股票池能力，不能用于这个输入扩展。原生SDK方法存在也不等于账户可用，完整性和权限应分别记录。

##### 6. FAQ

**Q：1. 自选样本跑通后，下一步可以直接扫全市场吗？**

**A：** 先核对股票池权限、调用预算和覆盖检查，再扩大范围。样本验证可复用字段处理，但不能证明另一种请求范围已经可用。

**Q：2. 无效昨收为什么不改成1，避免除零？**

**A：** 那会创造错误涨幅并改变筛选结果。应保留缺项或剔除清单，明确结果仅覆盖有效数据，不能用任意默认值修补真实价格。

**Q：3. 两个范围都用同一函数，为什么比例不能直接比较？**

**A：** 函数相同只固定了条件，样本集合可能完全不同。五只主观挑选的股票并不代表市场构成，比较之前需要固定范围、时点与数据资格。

##### 7. 小结

将取数范围、规范化和筛选规则分开，才能从小样本逐步扩大而不改变题意。先验证五只样本的格式，再核对真实接口权限与覆盖，输出中一直保留范围和缺失说明。这样复用的才是同一个筛选器，而不是用一个函数名掩盖不同的研究问题。

##### 8. 参考

- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [日线兼容层范围说明](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

<!-- article:2026-12-16_1500_A_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第142行｜还在手动维护股票代码列表？你的 Python 选股脚本可能已经漏了几百只票

标题：股票池不该只有一份代码列表：快照更新、差异记录与历史范围校验

摘要：把当前股票池获取、差异留档、筛选、收益矩阵、涨跌停边界和板块活跃度连成可核查流程。

正文：

**一句话回答：** 可以用标的池快照减少手工维护当前代码列表，但还要记录池的日期、返回范围与变化；当前快照不能替代历史成分，新股、停牌、退市和缺数也不能仅靠一次行数统计判定。

##### 1. 先检查硬编码列表漏掉了什么

很多选股程序从一段代码列表开始，例如五只自选股扩成几十只，再不断追加代码。问题不在列表这种形式，而在列表缺少来源与更新时间。只知道它“以前能跑”，无法知道最近新增、改名、停牌或退出研究范围的标的是谁。

比起直接声称漏了几百只股票，更可靠的做法是先量化差异：当前代码集合与上次保存的集合分别有多少项，新增与消失的代码能否找到原因，消失项是退市、无当日行情、权限变化还是接口失败。没有这些证据，不能把返回数量变化直接解释为上市数量变化。

| 变化 | 需要核对 | 不能直接做的动作 |
| --- | --- | --- |
| 新出现的代码 | 上市时间、市场、权限或覆盖变化 | 直接假定可用于长窗口指标 |
| 原列表代码消失 | 停牌、退市、请求范围、服务错误 | 立即删除所有历史记录 |
| 名称发生变化 | 名称字段和当日证券状态 | 只靠名称字符串推断全部交易限制 |
| 最新数据日期变旧 | 交易日历与行情时间 | 将停牌前价格当今日实时行情 |

##### 2. 标的池查询负责访问范围，应用负责验收

QuantDash原生SDK接受`quotes.get(universes="CN_Stock", to_dataframe=True)`；官方示例还列出`CN_ETF`、`US_Stock`、`HK_Stock`等池名称。实际账号是否有权限、返回是否包含研究需要的全部标的、时间戳是否足够新，应在每轮核对，不写成“永远最新”“零维护”或“100%覆盖”。

指定`symbols`查询自选股，与指定`universes`查询股票池，是两种不同范围，调用时二选一。以下只演示当前快照的读取、字段校验和集合留档；CSV的保存属于应用代码，并非SDK自带的历史股票池服务。

```python
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
from quantdash import QuantDash

SH = ZoneInfo("Asia/Shanghai")
OUT = Path("pool-snapshots")
OUT.mkdir(exist_ok=True)

with QuantDash(timeout=15.0, max_retries=1) as qd:
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
required = {"symbol", "timestamp", "last_price", "prev_close", "amount"}
if snapshot.empty or not required.issubset(snapshot.columns):
    raise RuntimeError("当前快照为空或缺字段，不覆盖旧快照")
if snapshot["symbol"].isna().any() or snapshot["symbol"].duplicated().any():
    raise ValueError("标的代码为空或重复")
snapshot = snapshot.copy()
snapshot["symbol"] = snapshot["symbol"].astype("string")
snapshot["quote_time"] = pd.to_datetime(
    snapshot["timestamp"], unit="ms", utc=True
).dt.tz_convert(SH)
if snapshot["quote_time"].isna().any():
    raise ValueError("行情时间无效")
observed_at = datetime.now(SH)
stamp = observed_at.strftime("%Y%m%d-%H%M%S")
path = OUT / f"CN_Stock-{stamp}.csv"
snapshot.to_csv(path, index=False, encoding="utf-8-sig")
metadata = {"observed_at": observed_at.isoformat(), "universe": "CN_Stock",
            "rows": len(snapshot), "unique_symbols": snapshot["symbol"].nunique(),
            "min_quote_time": snapshot["quote_time"].min().isoformat(),
            "max_quote_time": snapshot["quote_time"].max().isoformat()}
(OUT / f"CN_Stock-{stamp}.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
print(metadata)
```

读取成功后，也应检查时间分布。有的标的可能处于停牌或不同交易状态，最早时间与最晚时间不同不能简单用均值掩盖。研究若要求当日有效行情，应明确剔除规则并保存剔除数量；不应在未经说明的情况下把返回池称为当日可交易全集。

##### 3. 场景一：用当前池做条件筛选

下面延续涨幅超过5%、成交额超过1亿元的示例条件。成交额按已确认单位为元的输入合同解释。涨幅由最新价与昨收计算为小数形式，避免混淆`5`与`0.05`。缺失或非有限数值单列，不用零填充。

```python
for c in ("last_price", "prev_close", "amount"):
    snapshot[c] = pd.to_numeric(snapshot[c], errors="coerce")
valid = snapshot[["last_price", "prev_close", "amount"]].notna().all(axis=1)
valid &= ~snapshot[["last_price", "prev_close", "amount"]].isin(
    [float("inf"), -float("inf")]).any(axis=1)
valid &= snapshot["last_price"].gt(0) & snapshot["prev_close"].gt(0)
valid &= snapshot["amount"].ge(0)
usable = snapshot.loc[valid].copy()
usable["change_fraction"] = usable["last_price"] / usable["prev_close"] - 1
hot = usable.loc[usable["change_fraction"].gt(0.05) & usable["amount"].gt(1e8)].copy()
print("未通过数值校验", int((~valid).sum()), "条件匹配", len(hot))
print(hot[["symbol", "last_price", "change_fraction", "amount"]].head(10).to_string(index=False))
```

这个结果的含义是“本轮有效返回范围内的条件匹配”。如果有部分标的因为停牌或时间陈旧而剔除，必须在比例计算中注明分母。自动获取了当前列表，也不能据此消除选股规则自身的样本偏差。

##### 4. 场景二：构建历史收益率矩阵

当前快照可作为当次研究的入口，例如先以成交额大于5000万元筛出活跃标的，再批量读取20根日线。矩阵必须按日期对齐，缺失值不自动当作零收益。对退市、上市不足窗口和跨日缺数，应保留原因。

```python
from quantdash import QuantDash

symbols = usable.loc[usable["amount"].gt(5e7), "symbol"].tolist()
with QuantDash(timeout=15.0, max_retries=1) as qd:
    histories = qd.klines.batch(
        symbols, period="1d", count=20, adjust="forward",
        to_dataframe=True, show_progress=True, max_workers=2,
    ) if symbols else {}
series, rejected = {}, []
for symbol in symbols:
    frame = histories.get(symbol)
    if frame is None or frame.empty:
        rejected.append({"symbol": symbol, "reason": "missing_history"})
        continue
    try:
        f = frame[["timestamp", "close"]].copy()
        f["date"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True).dt.tz_convert(
            "Asia/Shanghai").dt.date
        f["close"] = pd.to_numeric(f["close"], errors="raise")
        if f["date"].duplicated().any() or f["close"].isna().any() or f["close"].le(0).any():
            raise ValueError("日期重复或价格无效")
        if f["close"].isin([float("inf"), -float("inf")]).any():
            raise ValueError("价格非有限")
        series[symbol] = f.sort_values("date").set_index("date")["close"].pct_change(fill_method=None)
    except (ValueError, KeyError, TypeError):
        rejected.append({"symbol": symbol, "reason": "invalid_history"})
returns = pd.DataFrame(series).sort_index()
returns.to_csv(OUT / f"returns-{stamp}.csv", encoding="utf-8-sig")
print("返回序列", len(series), "历史缺失或异常", len(rejected))
print(returns.notna().sum().describe())
```

20根价格最多给出19个相邻收益率；若研究需要20个收益率，应请求至少21根且满足实际日期要求。这里使用当前池做当次观察，不是恢复三年前的全市场。用今天仍存在的股票回测过去，仍可能有幸存者偏差。

##### 5. 场景三：把涨停统计建立在真实价格边界上

用涨幅大于9.8%来统计涨停，会混淆不同板块、ST、特殊上市阶段与价格取整规则。若只是统计“大涨超过某阈值”，可以明确这样命名；若要识别涨停附近价格，应提供对应证券、当日有效的实际边界及最小报价单位。

下面从经过核实的本地`limits.csv`读取`symbol/limit_up/limit_down/tick_size`。这个文件需要你的有效数据依据，代码不会自动生成涨跌停规则。未匹配边界的股票不进入涨停统计。

```python
limits = pd.read_csv("limits.csv", dtype={"symbol": "string"})
need = {"symbol", "limit_up", "limit_down", "tick_size"}
if not need.issubset(limits.columns) or limits["symbol"].duplicated().any():
    raise ValueError("涨跌停边界表结构错误")
for c in ("limit_up", "limit_down", "tick_size"):
    limits[c] = pd.to_numeric(limits[c], errors="raise")
    if limits[c].isna().any() or limits[c].le(0).any() or limits[c].isin([float("inf")]).any():
        raise ValueError("边界或报价单位无效")
joined = usable.merge(limits, on="symbol", how="left", validate="one_to_one")
known = joined.dropna(subset=["limit_up", "limit_down", "tick_size"]).copy()
known["near_up"] = (known["last_price"] - known["limit_up"]).abs() <= known["tick_size"] / 2
known["near_down"] = (known["last_price"] - known["limit_down"]).abs() <= known["tick_size"] / 2
print("边界覆盖", len(known), "未覆盖", len(joined) - len(known))
print("价格接近涨停", int(known["near_up"].sum()), "价格接近跌停", int(known["near_down"].sum()))
```

最后价格接近涨停不等于盘口封板，更不代表可按该价格成交。若要研究封单，还需要独立的盘口和时间校验。统计比例时只对有有效边界的范围解释，不能将“已知边界中的比例”写成全市场涨停率。

##### 6. 场景四：按交易所和板块汇总成交活跃度

代码后缀可以辅助区分交易所，但行业或完整板块分类需要单独依据。北交所不应只用`8`前缀猜测；创业板、科创板也存在不同代码段。演示分类保留“其他/待核”项，不把粗分结果叫完整行业分类。

```python
f = usable.copy()
f["board"] = "其他/待核"
f.loc[f["symbol"].str.endswith(".BJ", na=False), "board"] = "北交所"
f.loc[f["symbol"].str.match(r"^(300|301)[0-9]{3}\.SZ$", na=False), "board"] = "创业板"
f.loc[f["symbol"].str.match(r"^(688|689)[0-9]{3}\.SH$", na=False), "board"] = "科创板"
f.loc[f["symbol"].str.match(r"^(600|601|603|605)[0-9]{3}\.SH$", na=False), "board"] = "沪市主板"
f.loc[f["symbol"].str.match(r"^(000|001|002|003)[0-9]{3}\.SZ$", na=False), "board"] = "深市主板"
stats = f.groupby("board", dropna=False).agg(
    标的数=("symbol", "nunique"), 上涨数=("change_fraction", lambda s: int(s.gt(0).sum())),
    平均涨幅=("change_fraction", "mean"), 成交额合计=("amount", "sum"),
).reset_index()
stats["上涨占比"] = stats["上涨数"] / stats["标的数"]
print(stats.to_string(index=False))
```

成交额合计表示成交活跃程度，不是净资金流入。每笔成交都有买方和卖方，仅从成交额及涨跌比例不能直接得到“资金正在流入某板块”。行业资金流研究还需要明确方法和额外数据，不能改一个表头便得出结论。

##### 7. 当前列表仍需每日留痕

服务端池查询可以替代一部分手工添加代码，但仍需要保存快照、观察时间、库版本和异常。将本轮与上轮代码做集合差异，新增与消失项先进入待核列表；如果接口临时只返回一部分，不能覆盖掉唯一的旧快照。

使用当前列表做历史研究时，必须另行取得当时的成分、上市日期、退市记录或相应的历史可得性约束。日积月累的当前快照能帮助未来研究，但不能自动恢复此前从未存过的历史全集。

##### 8. 小结

股票池查询降低的是获取当前研究范围的重复工作，不是取消范围验证。四个场景分别需要数值单位、历史时间对齐、证券级价格边界和可解释的分类。把覆盖与缺失说明写清楚，才不会把“接口返回了一张表”误写为“已完整扫描市场”。本文没有新的市场数量、执行耗时或全覆盖实测。

##### 9. 参考

- [QuantDash Python SDK](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-16_1500_A_zhihu -->
#### 知乎

来源：Sheet2 补充选题 idea.md A06（第321行）｜从 5 只自选股到全市场扫描，同一个 pandas 筛选器怎么复用？

标题：五只自选股能复用全市场筛选逻辑吗？可以，但不能复用结论的分母

摘要：固定输入合同复用pandas筛选，明确指定标的和股票池范围、无效值与统计分母。

正文：

**一句话回答：** 相同的pandas条件可以处理自选股或股票池数据，前提是字段与单位已经统一；它们的覆盖面和抽样方式不同，所以命中率、排名和市场判断不能直接互换。

##### 1. 代码可以相同，研究问题未必相同

“这五只股票里哪些符合条件”与“整个市场哪些符合条件”共享一部分计算，却不是同一个统计问题。自选名单通常带有人工偏好，股票池还会受到当前权限、停牌和返回覆盖影响。把函数扩成接收更多行，不会自动消除这些差异。

比较稳妥的做法，是先规定筛选函数需要的输入：代码、最新价、小数形式的涨幅。数据入口负责把不同来源映射到这个合同，函数只负责执行既定条件。范围变大时，取数、覆盖和请求预算单独调整，条件保持不动。

##### 2. 先把接口范围与字段说清楚

QuantDash原生`quotes.get`可以给`symbols`或`universes`，不能同时提供。指定五个代码与`CN_Stock`股票池查询需要分别验证，不宜把“方法接受这个参数”理解为“当前账号可以读取全部范围”。本文不据样例承诺免费权益。

SDK发布代码中快照扩展字段带`ext.`前缀，最新价和昨收可以用于构造小数涨幅；没有必要把一个未保证存在的`change_rate`写成必需列。2%是`0.02`，如果另一份输入用数字2表达百分数，必须在进入条件函数以前完成转换。

| 要素 | 先确认什么 | 扩大范围后还要确认什么 |
| --- | --- | --- |
| 代码 | 字符串与交易所后缀 | 唯一代码集合与覆盖缺口 |
| 最新价 | 数值有效、观察时间明确 | 不同证券是否属于同一观察日 |
| 涨幅 | 分数还是百分数 | 昨收缺失与新股等特殊状态 |
| 范围 | 指定列表或股票池 | 权限、限频、停牌与更新时间 |

##### 3. 一个只做条件判断的函数

下面以价格超过10、涨幅超过2%作为演示条件。传入值已经是统一的小数比例，不读取账号、不请求行情，也不承担范围判断。数值不合格时明确拒绝，而不是给价格补零。

```python
import pandas as pd


def apply_rule(table):
    columns = ["symbol", "price", "change_fraction"]
    if not set(columns).issubset(table.columns):
        raise ValueError("统一合同缺列")
    f = table.loc[:, columns].copy()
    if f["symbol"].isna().any() or f["symbol"].duplicated().any():
        raise ValueError("标的缺失或重复")
    for column in ("price", "change_fraction"):
        f[column] = pd.to_numeric(f[column], errors="raise")
        if f[column].isna().any() or f[column].isin([float("inf"), -float("inf")]).any():
            raise ValueError("筛选值不是有限数")
    if f["price"].le(0).any():
        raise ValueError("价格不是有效正数")
    return f.loc[f["price"].gt(10) & f["change_fraction"].gt(0.02)].copy()


# 本地合成演示，不代表实际证券当日表现
sample = pd.DataFrame({"symbol": ["A", "B", "C", "D", "E"],
                       "price": [12, 20, 8, 15, 30],
                       "change_fraction": [0.03, -0.01, 0.05, 0.01, 0.04]})
matched = apply_rule(sample)
print(matched)
print("仅在这份合成五项列表内的比例:", len(matched) / len(sample))
```

即使这个例子产生40%的比例，它也只属于构造的五项列表。不能把它写成市场有40%的股票符合条件；把五项扩成几百项，也必须先说明它们如何进入样本。

##### 4. 接入真实快照时，映射层承担什么

快照转换需要检查昨收和时间戳。昨收为零不能用任意常数替代，时间戳应按毫秒解释；读取完成时间与行情时间也不同。下面仅提供原生字段到统一合同的转换，不判断市场覆盖或是否已收盘。

```python
import pandas as pd


def from_native_quotes(snapshot):
    needed = {"symbol", "last_price", "prev_close", "timestamp"}
    if snapshot is None or snapshot.empty or not needed.issubset(snapshot.columns):
        raise ValueError("原生快照没有满足合同")
    latest = pd.to_numeric(snapshot["last_price"], errors="raise")
    previous = pd.to_numeric(snapshot["prev_close"], errors="raise")
    if latest.isna().any() or previous.isna().any() or latest.le(0).any() or previous.le(0).any():
        raise ValueError("最新价或昨收缺失/非正")
    if latest.isin([float("inf"), -float("inf")]).any() or previous.isin(
        [float("inf"), -float("inf")]).any():
        raise ValueError("价格非有限")
    times = pd.to_datetime(snapshot["timestamp"], unit="ms", utc=True, errors="raise")
    if times.isna().any():
        raise ValueError("缺少行情时间")
    f = pd.DataFrame({"symbol": snapshot["symbol"].astype("string"),
                      "price": latest, "change_fraction": latest / previous - 1})
    return f, {"oldest": times.min().isoformat(), "newest": times.max().isoformat()}
```

指定标的和股票池的结果都可以经过此映射，但查询范围要跟随结果保存。若账户只有较小范围权限，保留较小范围的真实状态即可，不自动扩大请求；若请求被拒绝，记录拒绝，不悄悄换输入后称原任务完成。

##### 5. 增加一份范围说明，比多一个排名更重要

输出可以附带范围名称、请求代码数、返回唯一代码数、无效行数、行情时间分布和匹配数量。如果有缺失或过滤，比例的分母是请求范围、有效返回还是完整市场，应明确写出。

| 运行状态 | 结果可以如何表述 |
| --- | --- |
| 自选五只且全部有效 | 自选五只中的匹配清单 |
| 股票池返回但尚未核覆盖 | 此次返回样本中的匹配，覆盖待验 |
| 有时间陈旧或无效行 | 合格子样本结果与缺项清单 |
| 权限拒绝或空响应 | 本轮没有完成取数，不能解释为零匹配 |

股票池快照也不能恢复任意历史日期的证券全集。若拿当前池回测过去，还需要处理当时尚未上市和已经退市的证券。复用筛选函数降低的是程序组织成本，不能直接证明统计代表性或历史研究有效。

固定日线兼容适配器不支持快照、股票池和批量查询。原生SDK与兼容层是不同范围；选择后者不能自动完成从自选快照到全市场快照的扩展。

##### 6. FAQ

**Q：1. 我先用五只股票验证，有什么实际价值？**

**A：** 可以先确认字段映射、数值单位、异常分支和结果结构，降低排错范围。它验证的是一条小路径，不是全市场权限或覆盖的替代证明。

**Q：2. 为什么不让筛选函数自己去获取行情？**

**A：** 分开以后，同样条件可以接离线样本和不同查询范围，失败也容易定位到取数或计算层。若把二者混在一个函数里，扩大范围时更难知道究竟改了什么。

**Q：3. 结果里有效数据只有一部分，能否照常报命中率？**

**A：** 可以对明确的有效子样本描述比例，但必须同时说明剔除和分母。若任务要求整个请求范围完整，出现缺项就应标为未完成，不能把子样本率写成市场率。

##### 7. 小结

同一个pandas条件可以从五行数据用到更多行，但输入范围与结论范围必须一直可见。先统一字段，再确认权限、时间和覆盖，最后只对实际验证的范围解释结果。可复用的代码不应成为扩大统计结论的理由。

##### 8. 参考

- [原生SDK查询参数与字段](https://pypi.org/project/quantdash/0.1.0/)
- [窄日线兼容范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

## B组

### 第1篇 · 13:00

<!-- article:2026-12-16_1300_B_csdn -->
#### CSDN

来源：Sheet2 补充选题 idea.md A03（第306行）｜已有的 Python 选股脚本，换行情接口到底要改多少代码？

标题：选股脚本只换日线入口：用依赖注入保留指标和其他AKShare调用

摘要：拆分取数与指标筛选，保留其他AKShare调用，按实际字段估计局部迁移范围。

正文：

**一句话回答：** 先找出脚本实际消费的函数与字段，再把满足相同合同的日线取数点注入计算函数；不复权OHLC可以单独验证，快照、成交量和其他AKShare功能不能因一次导入替换就视为已经迁移。

##### 1. 改动量来自依赖，不来自import行数

一个脚本可能同时取得股票名称、日线收盘、全市场快照和成交额，然后计算均线、量能与筛选条件。即便日线入口提供相近参数，也不代表另外几项能够同时替换。估算迁移量时应先列出取数点和下游消费，而不是搜索`import`出现几次。

固定版本的QuantDash日线兼容适配器输出日期、六位代码与OHLC，只支持已结束日期、不复权和`period="daily"`。它没有成交量/额、快照、分钟、批量、自动重试或备用源。如果策略读取`成交量`，这条兼容路径就不满足其输入合同，不能补零让程序继续。

| 现有调用或依赖 | 可否由该日线兼容层接管 | 推荐边界 |
| --- | --- | --- |
| 已结束历史日线OHLC | 在支持代码、日期范围内单独验收 | 只替换相应取数函数 |
| 前复权/后复权 | 此版本不支持 | 保留原入口或另验原生SDK |
| 成交量、成交额 | 此版本不输出 | 保留原数据来源，不填默认量 |
| 股票名称与其他数据 | 不属于该合同 | 继续显式使用原有库 |
| 快照、分钟与全市场扫描 | 此模块不支持 | 独立接口与权限核查 |

##### 2. 让计算函数只依赖确定的列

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

##### 3. 用不联网样本验证计算层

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

##### 4. 在真实脚本里只换已确认的调用点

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

##### 5. 验收成本怎样记录

先按相同交易日比较两侧原始列，再看指标和最终选择。至少保存共同日期数量、单侧缺失日期、重复检查、OHLC差值、有效MA20点数、查询参数和版本。只看两个布尔结果一样，无法排除双方都缺了一段历史。

把工作分成必须改的输入映射、必须补的合同验证和暂时保留的原调用。维护成本应根据实际改动与验证记录估算，不能仅因为示例只换一个函数参数就承诺整个项目一行完成。原生SDK有更多行情入口，也不意味着它们都经过了当前兼容层验证。

##### 6. FAQ

**Q：1. 指标函数一行不改，就能说迁移成功吗？**

**A：** 只能说明计算函数可复用。还要确认输入的交易日期、价格口径、窗口与缺失情况保持一致，并核对真实数据差异；不变的代码也可能算着不同的数据。

**Q：2. 原脚本需要成交量，能先填零等以后再补吗？**

**A：** 不可以把它当作等价迁移。零代表真实数值，会改变量比和筛选结果。应明确该能力缺失，保留原入口或另行验证有该字段及单位合同的原生接口。

**Q：3. 为什么不直接把整个库替换掉？**

**A：** 当前兼容范围是窄日线合同，其他功能没有承诺。逐点替换更容易回退、定位差异，也不会让名称表、快照等无关调用受到影响。

##### 7. 小结

迁移应围绕输入合同和实际依赖展开。把取数点从计算层抽出来，只替换证据支持的部分，保留不在范围内的调用，再用固定样本验证日期与数值。这样估计出的改动量，才比“换一个import”更接近真实维护工作。

##### 8. 参考

- [日线适配器支持范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [QuantDash原生SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-16_1300_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第139行｜你的量化脚本要跑一年不挂，数据源该怎么选？6 条生产级评估标准

标题：量化脚本长期运行前，数据源需要通过的六项检查

摘要：按六项标准验收长期运行的数据入口，给出有限探测、失败分类、并发重试预算和固定历史指纹比较代码。

正文：

**一句话回答：** 长期运行需要验证可用性、错误语义、频率预算、数据一致性、跨市场合同和维护成本，而不是把某次取数成功或某种SDK架构当作全年稳定的保证。

##### 1. 稳定性应当测量什么

手动研究可以发现错误后重跑，服务器上的定时扫描却可能在无人关注时中断。若取数失败被识别成“没有股票符合条件”，后续报告看起来正常，实际上整轮研究已经失效。因此，数据源评估要从系统结果倒推：哪一类错误会让结果不可信，多久需要报警，哪些数据允许延后补齐。

公开网页接口、正式API、SDK只是访问形式，不直接决定可用性高低。网页来源可能受到上游改版和访问限制影响；API同样可能出现鉴权失效、权限变化、限频、网络超时与服务端故障。是否有版本公告、状态页、变更记录、错误码和支持路径，都应纳入验证，不宜用供应商星级表替代实测。

先写一份固定测试合同，例如指定股票、已结束的日期区间、不复权日线、相同必需字段和明确的请求间隔。不同来源若查询的市场、周期或历史范围不同，成功率和耗时不能直接放在一张表中比较。

下面是一个有限次数的探测器，只记录运行事实，不内置任何供应商优劣结论。示例默认不附带真实取数函数；接入后仍须遵守账号限频规则。探测器中的等待也计入整体预算。

```python
import json
import statistics
import time
from datetime import datetime, timezone


def probe(fetch, validate, name, rounds=5, interval=5.0):
    if rounds < 1 or interval < 0:
        raise ValueError("次数或间隔不合法")
    records = []
    for i in range(rounds):
        started = time.perf_counter()
        item = {"source": name, "round": i + 1,
                "observed_at": datetime.now(timezone.utc).isoformat()}
        try:
            frame = fetch()
            validate(frame)
            item.update(status="valid", rows=len(frame))
        except Exception as exc:
            # 不记录完整异常文本，避免URL、令牌或响应体泄露
            item.update(status="failed", error_type=type(exc).__name__)
        item["seconds"] = time.perf_counter() - started
        records.append(item)
        if i + 1 < rounds:
            time.sleep(interval)
    valid_times = [x["seconds"] for x in records if x["status"] == "valid"]
    summary = {"rounds": rounds, "valid": len(valid_times),
               "failed": rounds - len(valid_times),
               "median_valid_seconds": statistics.median(valid_times) if valid_times else None,
               "total_request_seconds": sum(x["seconds"] for x in records)}
    print(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2))
    return summary, records


def validate_prices(frame):
    required = {"timestamp", "open", "high", "low", "close"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        raise ValueError("缺少有效日线")
    if frame["timestamp"].isna().any() or frame["timestamp"].duplicated().any():
        raise ValueError("时间戳缺失或重复")
    for c in ("open", "high", "low", "close"):
        values = frame[c].astype(float)
        if values.isna().any() or values.isin([float("inf"), -float("inf")]).any():
            raise ValueError("价格不是有限数值")
```

五轮或一百轮都只是观测样本。平均耗时只来自成功请求时，还需要单列失败耗时、重试次数和超时分布；不能把少量成功请求的中位数称为全年服务水平。也不要为了增加样本，在生产账号上持续高频探测。

##### 2. 失败必须与合法空结果分开

空DataFrame可能表示休市、查询范围没有交易、标的没有覆盖，也可能来自上游响应异常。应用层应根据任务合同判断，而不是看到`len(frame)==0`就输出“策略没有机会”。

可以把执行结果分为四类：有效有数据、有效无匹配、输入或权限失败、暂时性取数失败。只有数据通过字段、时间、覆盖检查之后，筛选出零行才属于“有效无匹配”。整轮取数失败时，应保存失败状态并阻止下游生成正常报告。

| 现象 | 先检查 | 处理原则 |
| --- | --- | --- |
| 参数错误或标的格式错误 | 文档、代码及范围 | 修复输入，通常不重复请求 |
| 401/403 | 密钥有效性与接口权限 | 停止此账号请求并记录错误 |
| 429 | 返回的等待规则与频率预算 | 遵守服务端要求，不靠增加并发绕过 |
| 网络超时或部分5xx | 是否允许重试、总时间预算 | 有限退避，仍失败则明确终止 |
| 返回空表 | 交易日、标的、历史覆盖 | 与预期空结果核对后再决定 |

QuantDash 0.1.0客户端提供`timeout`和`max_retries`配置，并将请求失败映射成异常；这可以作为工程工具，不能保证所有业务错误都能自动恢复。客户端源码中的重试判断与实际服务端错误合同还需一起检查。其他库也应按所用具体接口验证，不把一个端点的行为推广到整个项目。

##### 3. 并发、批量和重试共享同一个预算

批量入口减少应用代码，不等于没有请求拆分。QuantDash SDK的批量工具会把标的列表分块，用线程池获取多个块；默认实现中可以配置`batch_size`与`max_workers`。若某个future抛异常，调用者仍可能收到异常，不能仅根据说明文字推断“失败块永远不会影响整批”。

下面显式限制并发和重试，便于把实际请求负载纳入验收。`symbols`取少量示例标的，并不代表账户拥有全部历史或市场权限：

```python
from quantdash import QuantDash

symbols = ["600519.SH", "000001.SZ"]
with QuantDash(timeout=15.0, max_retries=2) as qd:
    frames = qd.klines.batch(
        symbols, period="1d", count=100, adjust="none",
        to_dataframe=True, max_workers=2, batch_size=20,
        show_progress=False,
    )
missing = sorted(set(symbols) - set(frames))
if missing:
    raise RuntimeError(f"返回缺少{len(missing)}个请求标的")
for symbol in symbols:
    validate_prices(frames[symbol])  # 使用前一节的校验函数
```

在这个配置下，每个可重试请求最多发生首次尝试加两次重试。若外层又包三次“整批重跑”，潜在负载会再次放大。总耗时还包括线程调度、网络等待和退避，不能简单把`timeout=15`解释为整轮只会运行15秒。

批量结果必须核对请求集合与返回集合，逐标的记录缺失、空表及最后交易日期。一批返回了199个键，而请求有200个，不能只记录“API成功”。并发参数是客户端能力，实际允许的并发和调用量以服务合同为准。

##### 4. 一致性检查要固定历史区间和比较对象

盘中快照两次不同通常是正常的，前复权历史随锚点或公司行动变化也可能重新计算。评估一致性时，应固定已结束区间、价格调整方式、字段集合及查询版本。先按主键排序，再计算指纹，否则行顺序变化也会被误认成数值变化。

```python
import hashlib
import time
import pandas as pd


def canonical_digest(frame):
    cols = ["timestamp", "open", "high", "low", "close"]
    if not set(cols).issubset(frame.columns):
        raise ValueError("缺少比较字段")
    f = frame.loc[:, cols].copy()
    f["timestamp"] = pd.to_numeric(f["timestamp"], errors="raise")
    if f["timestamp"].isna().any() or f["timestamp"].duplicated().any():
        raise ValueError("时间戳无效")
    for c in cols[1:]:
        f[c] = pd.to_numeric(f[c], errors="raise")
    if f.isna().any().any() or f[cols].isin([float("inf"), -float("inf")]).any().any():
        raise ValueError("比较对象包含缺失或无穷值")
    content = f.sort_values("timestamp").to_csv(index=False, float_format="%.12g")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def check_repeatability(fetch, rounds=3, interval=10):
    if rounds < 1 or interval < 0:
        raise ValueError("参数不合法")
    fingerprints = []
    for i in range(rounds):
        fingerprints.append(canonical_digest(fetch()))
        if i + 1 < rounds:
            time.sleep(interval)
    return {"runs": rounds, "distinct": len(set(fingerprints)),
            "all_equal": len(set(fingerprints)) == 1}
```

相同指纹只表示所选字段和序列化规则下相同。出现差异后应进一步输出首个不同日期、具体列和绝对差值，而不是仅凭哈希给出“某个来源不可靠”。若服务会修订历史，保存查询时间及修订原因，明确研究流程是冻结快照还是采用最新修订。

##### 5. 跨市场统一的是调用形态，不是交易规则

同一个方法可以接收不同市场代码，确实有助于复用取数与字段校验代码。例如SDK示例使用`600519.SH`、`AAPL.US`与`0700.HK`。但统一方法名并不统一交易日历、货币、最小报价单位、是否包含盘前盘后以及时间戳归属。

```python
from quantdash import QuantDash

with QuantDash(timeout=15.0, max_retries=1) as qd:
    frames = {
        symbol: qd.klines.get(symbol, period="1d", count=100,
                              adjust="none", to_dataframe=True)
        for symbol in ["600519.SH", "AAPL.US", "0700.HK"]
    }
for symbol, frame in frames.items():
    print(symbol, len(frame), list(frame.columns))
```

这段代码只展示统一入口，不证明三个市场均在当前账号权限内，也不意味着三张表可以直接按“第几行”相减。做跨市场收益比较前，应转换为各市场交易日期，再明确共同日期或滞后规则，避免用一个市场尚未发生的收盘价解释另一个市场的信号。

##### 6. 维护成本用记录衡量

“每周维护零分钟”不是可继承的产品能力。应记录接口升级次数、字段变更、权限处理、缺数补齐、告警误报和恢复耗时，再与任务价值比较。开源库、积分制服务与专门的行情SDK各有适用范围；如果研究需要财务、公告或其他非行情数据，必须单独核对接口覆盖，不能靠行情示例推断已有支持。

| 评估项目 | 需要保存的证据 | 不能直接推导的结论 |
| --- | --- | --- |
| 稳定性 | 分时段成功/失败与延迟日志 | 小样本等于全年可用性 |
| 错误行为 | 错误码、空数据及业务分类 | 有异常类就不会静默业务错误 |
| 并发能力 | 请求分块、重试和限频记录 | SDK批量等于无限吞吐 |
| 一致性 | 固定参数、历史快照与差异 | 指纹相同等于字段都正确 |
| 跨市场 | 时区、代码、日历、币种 | 同名方法等于同样市场规则 |
| 维护成本 | 变更次数、恢复时间、人工介入 | 代码更短一定维护更少 |

先给自己的任务定义通过条件，再用同一套条件验证候选数据源。学习时可以优先让简单样例可运行；长期自动执行则应增加失败告警和恢复记录。不要仅因存在订阅、开源或并发接口，就预设服务质量、费用权益或性能排名。

##### 7. 小结

六项检查是从取数成功走向可维护系统的最低工作清单。SDK可以帮助减少重复代码，但应用仍要负责输入合同、请求预算、缺失检测、日志与告警。本文没有提供新的线上稳定性或供应商对比实测；真正的选择应建立在你自己的查询范围、权限和长期观测之上。

##### 8. 参考

- [QuantDash Python SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-16_1300_B_zhihu -->
#### 知乎

来源：Sheet2 补充选题 idea.md A03（第306行）｜已有的 Python 选股脚本，换行情接口到底要改多少代码？

标题：换行情接口究竟要改多少代码？先数清你的选股脚本依赖了什么

摘要：拆分取数与指标筛选，保留其他AKShare调用，按实际字段估计局部迁移范围。

正文：

**一句话回答：** 如果脚本只依赖特定历史日线，取数层可能局部替换；一旦还依赖成交量、复权、快照和其他数据，改动量应按这些合同分别计算，不能用演示里少写几行来估算整个迁移项目。

##### 1. 先把“换接口”拆成三种情况

一种情况是方法名变化，算法和数据合同没有变；另一种是接入新的取数对象，但仍消费同样的日期与价格；还有一种是连字段、复权、市场范围和权限都变了。这三种工作常被称作同一件事，实际成本却相差很大。

判断自己的情况，可以从策略条件倒推：均线消费收盘，突破消费最高价，量能条件消费成交量，市场扫描还要有当前股票池。代码里调用了几次函数，不一定与依赖数量相同；一次批量调用也可能包含多条网络请求和复杂返回检查。

最有用的第一份文档不是供应商对照表，而是自己的“输入依赖表”：字段是什么、单位是什么、是哪一个时点、缺失时怎么办。把这张表写清楚，才知道哪些部分可以沿用。

##### 2. 兼容层为什么不等于完整替代

以固定版本QuantDash日线兼容层为例，它只承接已结束A股不复权日线，返回日期、代码和OHLC。没有成交量、成交额、分钟、快照或自动备用源。这个限制并不说明原生SDK没有其他入口，只说明这份兼容代码没有把那些入口变成已验证的AKShare替代合同。

| 下游使用方式 | 迁移判断 |
| --- | --- |
| 只比较收盘与20日均线 | 可以针对不复权历史日线做局部验证 |
| 使用前复权均线 | 先确认价格口径，不能沿用只支持不复权的入口 |
| 筛选成交量放大 | 缺量的兼容层不够用 |
| 同时取名称、快照和行业数据 | 保留这些独立调用并分别判断 |
| 希望失败自动切换其他来源 | 属于额外应用逻辑，不能推断已内置 |

把暂不支持的部分写出来，有助于缩小一次迁移的范围。若两种入口能够共存，就不必为了“全迁移”的口号同时改变所有取数点。

##### 3. 计算层应有自己稳定的小合同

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

##### 4. 对照真实入口时，保留双路径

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

##### 5. 如何估计实际维护成本

可以把改动列成三部分：接口映射需要改多少处；已有算法是否真的只依赖支持字段；验证与回退需要哪些记录。每处都给出明确结论，例如“这处只消费不复权收盘，可以测试”“这处需要量额，保留原入口”“这处需要前复权，另行验证”。

若原有脚本结构混乱，迁移会顺带暴露环境、代码前导零、排序、未收盘数据和缺失值问题。这些不是换一套函数名就能消失的。也不要把一次整理代码的时间写成所有用户的固定维护成本。

原生QuantDash SDK提供按标的或股票池读取行情等入口，但账户可用范围与兼容适配器支持范围必须分开。新增能力应另立输入合同，不能悄悄加入当前策略后继续比较“同一套筛选”。

##### 6. FAQ

**Q：1. 数据列名相同，为什么还不能直接切换？**

**A：** 列名不表达完整语义。同叫收盘可能有不同复权、日期标签或历史修订；同叫量也可能单位不同。只有这些条件都核对以后，计算函数的复用才有意义。

**Q：2. 双入口会不会让代码更复杂？**

**A：** 如果只把差异限制在取数层，复杂度可以被明确隔离。直接替换整个模块虽然表面简洁，却可能让其他未覆盖功能在运行中才失败。对照通过后是否继续保留双入口，再由维护需求决定。

**Q：3. 能否先把缺数当零，保证整轮扫描有输出？**

**A：** 那会把取数故障改写成真实输入，影响均线、量能和结果数量。更合适的是单列失败与有效样本，并明确是否允许部分报告，而不是把所有情况包装成一次成功扫描。

##### 7. 小结

迁移量取决于脚本依赖的真实合同。先拆取数与计算，再局部替换、逐日比较和保留失败，得到的工作量才可解释。文章中的窄日线示例不承诺一行替换所有AKShare功能，也没有执行新的行情或策略验证。

##### 8. 参考

- [适配器明确支持的合同](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [QuantDash原生SDK](https://pypi.org/project/quantdash/0.1.0/)

---

### 第2篇 · 15:00

<!-- article:2026-12-16_1500_B_csdn -->
#### CSDN

来源：Sheet2 补充选题 idea.md A07（第326行）｜两个行情接口都叫“成交量”，为什么结果可能差 100 倍？

标题：两个接口的成交量差100倍：用显式单位合同排查，而不是直接乘100

摘要：用显式单位合同解释量额百倍差异，保留代码前导零、缺失语义和量纲检查。

正文：

**一句话回答：** 先确认成交量、成交额、涨幅和统计区间的单位，再做规范化；100倍差异可能来自手与股，也可能来自范围或时点不同，不能仅凭倍数推断某个真实数据源用了什么单位。

##### 1. 同名字段不能直接比较

`volume`与“成交量”只是名字，不能证明两侧都以股计。`amount`可能还需要确认币种和金额倍率；涨幅可能是小数`0.05`，也可能是百分数5。相同股票、相同日期还不够，盘中累计值与单根分钟量同样不是同一个统计对象。

核查顺序可以固定为：标的及市场、统计窗口、行情时间、量的单位、金额币种和单位、是否存在累计重置或缺值。只有这些一致后，数量级差异才适合进入数值对照。

| 输入差异 | 应核实的合同 | 不能仅凭什么下结论 |
| --- | --- | --- |
| 股与手 | 每个量单位代表多少股 | 两个数刚好差100倍 |
| 元与千元 | 金额倍率与币种 | 字段都叫amount |
| 小数与百分数 | 0.05还是5表示5% | 列名中有pct或rate |
| 累计与区间 | 当日累计还是单根K线 | 同一时刻取得数据 |
| 缺值与零 | 缺失标记、停牌、未返回 | DataFrame中存在这一列 |

##### 2. 用明确参数完成单位规范化

下面所有单位参数都由你核实的合同提供，不根据供应商名称自动猜测。`volume_multiplier=100`仅表示合成例子中一单位相当于100股，不是全部市场或任一供应商的默认承诺。股票代码从读取时保留为字符串，避免丢失前导零。

```python
import math
import pandas as pd


def normalize_units(frame, *, volume_multiplier, amount_multiplier):
    for multiplier in (volume_multiplier, amount_multiplier):
        if not math.isfinite(multiplier) or multiplier <= 0:
            raise ValueError("单位倍率必须为有限正数")
    required = {"symbol", "volume", "amount", "last_price", "prev_close"}
    if not required.issubset(frame.columns):
        raise ValueError("缺少规范化字段")
    f = frame.copy()
    f["symbol"] = f["symbol"].astype("string")
    if f["symbol"].isna().any() or f["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    for c in ("volume", "amount", "last_price", "prev_close"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("数值缺失或非有限")
    if f[["volume", "amount"]].lt(0).any().any() or f["last_price"].le(0).any():
        raise ValueError("量额或价格范围不合法")
    f["volume_shares"] = f["volume"] * volume_multiplier
    f["amount_yuan"] = f["amount"] * amount_multiplier
    valid_prev = f["prev_close"].gt(0)
    f["change_fraction"] = float("nan")
    f.loc[valid_prev, "change_fraction"] = (
        f.loc[valid_prev, "last_price"] / f.loc[valid_prev, "prev_close"] - 1)
    f["average_price_check"] = float("nan")
    has_volume = f["volume_shares"].gt(0)
    f.loc[has_volume, "average_price_check"] = (
        f.loc[has_volume, "amount_yuan"] / f.loc[has_volume, "volume_shares"])
    return f
```

昨收为零时涨幅保留缺失，而非填为零涨幅。量为零时也不能计算均价；如果有成交额却无量，应输出异常待核，不能用分母1绕过问题。以元和股计算出来的价格量纲才是元/股；币种不同或量额不属于同一统计区间时，这个检查没有解释意义。

##### 3. 一个会差100倍、却不代表数据错误的合成样本

```python
import pandas as pd

# 纯合成：A量单位为每单位100股，金额为元；B量为股，金额为千元
a = pd.DataFrame({"symbol": ["000001.SZ"], "volume": [1000], "amount": [1050000],
                  "last_price": [10.5], "prev_close": [10.0]})
b = pd.DataFrame({"symbol": ["000001.SZ"], "volume": [100000], "amount": [1050],
                  "last_price": [10.5], "prev_close": [10.0]})
a_std = normalize_units(a, volume_multiplier=100, amount_multiplier=1)
b_std = normalize_units(b, volume_multiplier=1, amount_multiplier=1000)
assert a_std["volume_shares"].iloc[0] == b_std["volume_shares"].iloc[0]
assert a_std["amount_yuan"].iloc[0] == b_std["amount_yuan"].iloc[0]
print(a_std[["symbol", "volume_shares", "amount_yuan", "change_fraction", "average_price_check"]])
```

归一化以后，两侧都表示10万股、105万元，量额比为10.5元/股。这些数字是人为构造，用于说明单位换算，不是对AKShare或QuantDash实际返回值的测量。

如果两侧实际不同，并且单位合同已经确认，不要继续随意调整倍率直到结果相等。下一步应检查统计区间、是否含竞价、复权对价量的处理、数据修订和重复记录，再定位第一项差异。

##### 4. 代码前导零也属于数据合同

CSV读入时应给股票代码指定字符串类型，例如`pd.read_csv(path, dtype={"symbol":"string"})`。若前导零已经在上游丢失，不能简单补到六位就认为市场确定了；跨市场还存在后缀与不同位数，应依据证券元数据恢复。

字段映射也应逐列显式完成，不按列位置整体重命名。尤其是扩展字段与原生字段可能同时出现，写错映射会让数值看似合理却含义错误。单位合同最好与来源版本、端点和观察日期一起保存。

##### 5. SDK列存在不等于字段已验证

QuantDash SDK 0.1.0的数据模型声明了`volume`和`amount`，但发布包的通用字段说明没有为每种端点提供可直接套用的具体单位承诺。K线DataFrame转换在原始`amount`缺失时还可能填零，因此不能看到金额列就把它当作真实成交额。

固定版本AKShare日线兼容适配器更加明确：成交量/额尚未逐字段核验，所以不输出。这种情况下，正确动作是报告所需字段不在范围，不是自行增加同名零列。快照与分钟场景需要原生入口和独立字段合同，不能从OHLC对照成功推断量额也一致。

##### 6. FAQ

**Q：1. 发现刚好100倍，先统一乘100是不是最快？**

**A：** 可以把“单位可能不同”作为排查假设，但正式转换必须有端点、版本和量纲依据。否则可能掩盖累计窗口、重复或时点差异，暂时对上一个样本也没有证明力。

**Q：2. 成交额除成交量接近价格，就证明单位对了吗？**

**A：** 这是合理性检查，不能单独认证。先确认币种、区间与单位，再与同区间价格范围核对；某些错误可能偶然抵消，价格也会在区间中变化。

**Q：3. 兼容层没有量额，能否从OHLC估算后继续筛选？**

**A：** OHLC不能恢复真实成交量与金额。若策略依赖这些字段，应保留有证据的来源或另验接口，不把估算或默认值当成真实输入。

##### 7. 小结

单位排查依靠明示合同，而不是看倍数猜供应商。保留代码、统计时点、原始单位与换算参数，分别处理零和缺失，再对比归一化后的量额。合成样例能够解释100倍从何而来，无法替代真实端点的单位验证。

##### 8. 参考

- [SDK数据模型与发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [兼容层不输出未核实量额](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

<!-- article:2026-12-16_1500_B_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第143行｜你的 Python 量化脚本为什么总在关键时刻挂掉：数据接口稳定性才是量化的地基

标题：量化脚本没有结果时，先分清取数失败、空数据和零匹配

摘要：将启动、取数、空表、合同失败与零匹配区分，保留有限探测器和带失败清单的批量保存实现。

正文：

**一句话回答：** 把数据获取、合同校验、策略筛选和结果保存分成独立阶段，每个阶段都记录真实状态；SDK重试能处理一部分传输故障，但不能替代缺数检测、字段检查或业务告警。

##### 1. “今天没有结果”不是一个足够明确的状态

定时脚本没有生成文件，可能因为任务没有启动、网络超时、密钥失效、数据为空、某只股票历史不足，也可能是真的没有标的符合规则。如果日志只写一行“扫描完成”，这些情况会混在一起。对无人值守程序来说，先把执行状态表达清楚，比先更换数据源更重要。

公开数据接口可能受网页或上游接口变化影响，正式API也可能发生权限、频率、服务故障和字段语义变化。不能把访问形式直接写成“必然失败”或“永不被封”的质量结论。一次成功调用证明的是当次路径，不是未来每个交易日都会成功。

建议至少分开记录：任务是否启动、请求是否成功、数据是否通过校验、筛选是否产生匹配、文件是否完整保存。只有前面的阶段都有效，零匹配才是正常业务结果。

| 观察到的现象 | 可能原因 | 推荐保留的信息 |
| --- | --- | --- |
| 请求抛异常 | 网络、权限、参数、服务错误 | 脱敏错误类型、重试和等待时间 |
| 请求返回空表 | 合法空范围或覆盖缺失 | 查询日期、范围与预期样本 |
| 表有数据但缺列 | 接口或版本变化 | 实际列集合、要求的合同版本 |
| 标的返回不齐 | 分块失败、权限或历史不足 | 请求集合与返回集合差异 |
| 有效数据但筛出零行 | 条件未满足 | 策略版本和有效输入数量 |

##### 2. 不用静默忽略来“保证程序跑完”

下面这种写法会隐藏错误：循环取数时捕获所有异常，然后什么也不保存。即使200只股票只成功了两只，后续程序也可能输出一份看似完整的报告。等待0.5秒并不能证明符合上游访问规则，更不能把失败后的继续运行等同于数据完整。

可以改成“成功映射＋失败清单”两份输出。对于当前任务，是否允许部分结果需要明确规定；不能等运行结束后再根据结果多少决定是否算成功。

```python
import time


def collect_one_by_one(symbols, fetch, validate, interval=1.0):
    if interval < 0 or len(symbols) != len(set(symbols)):
        raise ValueError("请求间隔或代码列表不合法")
    good, failed = {}, []
    for i, symbol in enumerate(symbols):
        try:
            frame = fetch(symbol)
            validate(frame)
            good[symbol] = frame
        except Exception as exc:
            failed.append({"symbol": symbol, "error_type": type(exc).__name__})
        if i + 1 < len(symbols):
            time.sleep(interval)
    return {"frames": good, "failed": failed,
            "complete": not failed and set(good) == set(symbols)}
```

`fetch`和`validate`是应用注入的函数，并非某家产品自动具备的兜底逻辑。函数中不保存完整异常文本，是为了避免请求地址、密钥和响应内容进入日志。需要更具体的错误分类时，应读取SDK公开的异常类型和错误码，并进行必要脱敏。

##### 3. 稳定性问题往往也包含数据合同问题

不同入口可能用`收盘`、`close`或`Close`表达价格；同名字段也可能分别使用股、手、元或千元。更新一个库后，旧代码不应只用“列名看着差不多”继续运行。

AKShare 1.20.46更新记录包含`stock_zh_a_hist`更名为`stock_zh_a_hist_em`。这种`AttributeError`发生在本地方法查找阶段，不是远端网站响应慢，也不能靠重复网络请求解决。部署时记录实际依赖版本，并把接口更名、网络失败和权限失败分开。

QuantDash 0.1.0的日线与快照字段同样需要按真实结构读取。快照的扩展字段展开为`ext.*`，不应假设每张表都有`change_rate`。代码后缀也要按市场核对；港股示例为`0700.HK`，不能从其他来源的位数规则直接推断。

| 合同项目 | 检查办法 | 不应采用的修补 |
| --- | --- | --- |
| 字段与类型 | 比较必需列、数值可解析性 | 按列顺序整体改名 |
| 股票代码 | 字符串、后缀、前导零 | 转整数后猜市场 |
| 时间 | 毫秒时间戳、交易日期、排序 | 把请求时间当行情时间 |
| 空表与缺数 | 对照查询范围与交易日历 | 无条件填零或当作零匹配 |
| 数值单位 | 核对端点合同和样本量纲 | 同名列直接相加 |

##### 4. SDK重试有边界，外层也要有总预算

QuantDash原生客户端支持请求超时和最大重试次数，K线支持批量入口。示例显式设置参数，以便说明行为；它没有执行任何线上稳定性测试。

```python
from quantdash import QuantDash

symbols = ["600519.SH", "000001.SZ", "300750.SZ"]
with QuantDash(timeout=12.0, max_retries=2) as qd:
    frames = qd.klines.batch(
        symbols, period="1d", count=250, adjust="forward",
        to_dataframe=True, max_workers=2, batch_size=20,
        show_progress=False,
    )
print("请求", len(symbols), "返回键数", len(frames))
```

客户端可以对特定网络错误和可重试服务响应进行有限尝试，参数和权限问题通常不应照搬同一策略。设定`max_retries=2`表示允许首次请求后再尝试两次，不代表整批任务最多只等待一个超时时间。

原生批量工具会拆块和并发，减少的是应用代码重复，不是免除服务端限频。源码中的`future.result()`可能将失败传播到调用者；不要写成“用了batch就无需处理异常”。若外层再次重跑整批，应考虑已经成功的标的是否会被重复请求，并给总请求数与截止时间设限。

兼容层则是另一条路径：固定版本日线兼容适配器明确不自动重试、不切备用源，也不支持快照或分钟。不要把原生SDK的可配置能力套到所有包装层上。

##### 5. 做一次有限探测，而不是直接宣布可靠

下面的探测器把有数据、空结果、合同失败和异常分别统计，并限制轮数及等待间隔。这里的空结果是否允许，必须由测试合同决定。函数本身不自动调用市场接口。

```python
import json
import time
from datetime import datetime, timezone


def stability_probe(fetch, validate, name, rounds=5, interval=10.0):
    if rounds < 1 or interval < 0:
        raise ValueError("探测参数不合法")
    observations = []
    for number in range(1, rounds + 1):
        record = {"name": name, "round": number,
                  "at": datetime.now(timezone.utc).isoformat()}
        start = time.perf_counter()
        try:
            value = fetch()
            if value is None or len(value) == 0:
                record["status"] = "empty"
            else:
                try:
                    validate(value)
                    record.update(status="valid", rows=len(value))
                except (ValueError, TypeError, KeyError) as exc:
                    record.update(status="contract_error", error_type=type(exc).__name__)
        except Exception as exc:
            record.update(status="request_error", error_type=type(exc).__name__)
        record["seconds"] = time.perf_counter() - start
        observations.append(record)
        if number < rounds:
            time.sleep(interval)
    counts = {label: sum(x["status"] == label for x in observations)
              for label in ("valid", "empty", "contract_error", "request_error")}
    report = {"counts": counts,
              "valid_fraction": counts["valid"] / rounds,
              "mean_all_seconds": sum(x["seconds"] for x in observations) / rounds,
              "max_all_seconds": max(x["seconds"] for x in observations),
              "observations": observations}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report
```

接入真实取数时可以选择已结束日期区间，固定股票、周期、复权和字段。否则盘中值持续变化会被误当作不一致；返回少量数据也不一定是故障。运行次数和间隔以账号允许的频率为边界，不为了追求“100次样本”连续冲击服务。

探测报告只能描述当次条件。没有请求日志、测试区间和样本范围，不应写供应商成功率排名，更不应把短时间全成功解释为全年不出错。维护时还要统计不同时间段、数据修订、权限变化和计划任务是否实际启动。

##### 6. 一个更明确的批量日线保存边界

以下应用层函数把每个请求标的都纳入检查，要求非空、基本字段完整、历史数量不低于研究阈值、时间戳不重复、价格有效。它把“低于100根”作为这项任务的失败条件，不主张所有策略都必须使用100根。

```python
import json
import logging
from pathlib import Path
import pandas as pd
from quantdash import QuantDash

logger = logging.getLogger("history-job")


def safe_fetch_klines(symbols, folder="daily-data"):
    symbols = list(dict.fromkeys(symbols))
    if not symbols:
        raise ValueError("没有请求标的")
    try:
        with QuantDash(timeout=12.0, max_retries=2) as qd:
            frames = qd.klines.batch(
                symbols, period="1d", count=250, adjust="forward",
                to_dataframe=True, max_workers=2,
            )
    except Exception as exc:
        logger.error("batch request failed: %s", type(exc).__name__)
        raise RuntimeError("批量取数失败，未生成正常业务结果") from None
    failures = []
    for symbol in symbols:
        frame = frames.get(symbol)
        if frame is None or len(frame) < 100:
            failures.append({"symbol": symbol, "reason": "insufficient_history"})
            continue
        required = {"timestamp", "open", "high", "low", "close"}
        if not required.issubset(frame.columns):
            failures.append({"symbol": symbol, "reason": "missing_columns"})
            continue
        if frame["timestamp"].isna().any() or frame["timestamp"].duplicated().any():
            failures.append({"symbol": symbol, "reason": "invalid_timestamp"})
            continue
        prices = frame[["open", "high", "low", "close"]].apply(pd.to_numeric, errors="coerce")
        if prices.isna().any().any() or prices.le(0).any().any() or prices.isin(
            [float("inf"), -float("inf")]).any().any():
            failures.append({"symbol": symbol, "reason": "invalid_price"})
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=True)
    (target / "validation.json").write_text(json.dumps(
        {"requested": len(symbols), "returned": len(frames), "failures": failures},
        ensure_ascii=False, indent=2))
    if failures:
        raise RuntimeError("数据未通过完整性检查，失败清单已保存")
    for number, symbol in enumerate(symbols):
        # 文件序号与索引映射，避免直接用外部标识构造任意路径
        frames[symbol].sort_values("timestamp").to_csv(target / f"{number:04d}.csv", index=False)
    (target / "index.json").write_text(json.dumps(dict(enumerate(symbols)), ensure_ascii=False))
    logger.info("validated and saved %d symbols", len(symbols))
    return frames
```

正式部署还应加入目标交易日、OHLC关系、磁盘写入失败与整批原子归档检查。上例是可扩展的边界示范，不是对“生产级”能力的认证。若中途写文件失败，调度系统应收到非零退出码；旧结果也需要带日期，不能让消费者误读为新结果。

##### 7. 小结

稳定运行依赖清楚的失败边界：取数失败就停止正常报告，部分数据就报告部分，不把缺列、旧数据和空表当作筛选结论。选择数据源时同时考虑覆盖、接口语义、可观测性与维护成本；没有统一适用于所有人的固定排名。SDK与服务可以减少一些工程工作，应用仍要承担数据合同和告警责任。

##### 8. 参考

- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [AKShare更新日志](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)

---

<!-- article:2026-12-16_1500_B_zhihu -->
#### 知乎

来源：Sheet2 补充选题 idea.md A07（第326行）｜两个行情接口都叫“成交量”，为什么结果可能差 100 倍？

标题：成交量相差一百倍，怎样判断是单位问题，还是比较错了对象？

摘要：用显式单位合同解释量额百倍差异，保留代码前导零、缺失语义和量纲检查。

正文：

**一句话回答：** 把单位差异当作待验证的解释，而不是看到100倍就自动认定“一个是手、一个是股”；还要核对证券、时间区间、累计方式与金额量纲，才能判断两份数据是否可比较。

##### 1. 先问“这两个数在描述同一件事吗”

两张表都写成交量，可能一张是整日累计，另一张是单分钟发生量；一张是股，另一张是其他数量单位；一张已经更新到收盘，另一张还停在盘中。即使来源都没有错误，直接相除也可能得到很大的倍数。

因此，数据迁移不能只把列名统一成英文就结束。要把每个数的语义带过来：什么证券、哪个市场、哪段区间、是否累计、量与金额分别用什么单位、未返回如何表示。

一个可以复查的记录包括端点、依赖版本、字段说明和样本观察时间。没有这些材料，结论应是“单位尚待确认”，而不是先选一个倍率修成想要的结果。

##### 2. 100倍差异可以完全合理

假设两份**合成样本**都描述同一段交易：1000个量单位，每单位100股，与100000股等价；成交额1050000元，也可以写成1050千元。只看原数会误判数量和金额同时不同，注明单位后却没有矛盾。

| 合成记录 | 原始量 | 每量单位股数 | 原始金额 | 每金额单位元数 |
| --- | --- | --- | --- | --- |
| 样本甲 | 1000 | 100 | 1050000 | 1 |
| 样本乙 | 100000 | 1 | 1050 | 1000 |

这里的100只是演示参数，不是股票市场普遍的交易规则，也不是任一真实供应商的量单位判断。最小下单数量、盘口数量单位和行情成交量单位也不是天然同一个概念，不能互相替代。

##### 3. 用独立合同描述单位

下面把数值与合同分别保存，缺少单位信息就拒绝转换。示例本身不调用任何数据源；它展示的是应用层如何避免隐含倍率。

```python
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class UnitContract:
    shares_per_volume: float
    yuan_per_amount: float
    window: str
    currency: str = "CNY"


def canonical_trade(volume, amount, contract):
    if contract.currency != "CNY" or not contract.window:
        raise ValueError("需要明确币种和统计窗口")
    values = [volume, amount, contract.shares_per_volume, contract.yuan_per_amount]
    if not all(math.isfinite(float(x)) for x in values):
        raise ValueError("输入包含非有限值")
    if volume < 0 or amount < 0 or contract.shares_per_volume <= 0 or contract.yuan_per_amount <= 0:
        raise ValueError("数值或倍率不合法")
    shares = volume * contract.shares_per_volume
    yuan = amount * contract.yuan_per_amount
    mean_price = yuan / shares if shares > 0 else None
    return {"shares": shares, "yuan": yuan, "mean_price": mean_price,
            "window": contract.window}


a = canonical_trade(1000, 1050000, UnitContract(100, 1, "synthetic-day"))
b = canonical_trade(100000, 1050, UnitContract(1, 1000, "synthetic-day"))
assert a == b
print(a)
```

转换后的量额比可以用作价格量纲检查，但必须仍然限定在同一窗口。累计金额除单分钟量即使算出一个数字，也没有这一均价含义。若量为零而金额非零，不能用默认分母把异常藏起来。

##### 4. 百分数与代码同样容易被悄悄改坏

涨幅5%可以用数字5表示，也可以用`0.05`表示。通用计算通常使用小数比例，展示时再格式化成百分数；同名`pct`或`rate`字段未必足以确定是哪种写法。

昨收为零、缺失或异常时，涨幅应标记不可计算，而非填成0%。下面是独立的安全计算示例，数值仍是合成输入：

```python
import math


def change_fraction(last, previous):
    if last is None or previous is None:
        return None
    if not math.isfinite(last) or not math.isfinite(previous) or last <= 0 or previous <= 0:
        return None
    return last / previous - 1


value = change_fraction(10.5, 10.0)
print(f"展示为百分数：{value:.2%}")
assert change_fraction(10.5, 0.0) is None
```

股票代码也有类似问题：读CSV时如果把`000001`当成整数1，之后再转字符串并不能自动恢复证券身份。应在读入时指定字符串类型，并保留市场后缀；不同市场的代码位数与规则要分别确认，不能一律补六位。

##### 5. 真实SDK能证明到哪一步

QuantDash 0.1.0模型包含量与金额字段，支持在快照和K线等不同结构里返回；但本次静态读取的通用字段说明不足以替所有端点确定量的计量单位。更特别的是，K线转换器在原始金额缺失时可能补零，列存在不等于金额数据已完整验证。

固定版本日线兼容模块只输出日期、代码和OHLC，明确不提供尚未逐字段核实的成交量与金额。该兼容层不支持的量额字段，不应由应用填上零后写成“兼容完成”。需要量能筛选时，应该另行验证拥有相应字段的真实入口。

对真实数据源也应保留这个证据边界。不能把这篇文章的甲、乙样本贴上两家供应商名称，变成“已测得差100倍”；更不能由某个价格样本一致推导全部量额、分钟或股票池都一致。

##### 6. FAQ

**Q：1. 单位文档没写清楚，还能继续研究吗？**

**A：** 可以先验证不依赖该字段的部分，将单位列为明确缺项。依赖量额的筛选不能据猜测运行并声称结果可靠；应取得合同说明或获权样本再核对。

**Q：2. 为什么不能挑一个倍率，让两个来源先对齐？**

**A：** 因为这会把验证变成拟合目标。时点、累计方式和数据缺失也可能造成差异，倍率恰好能解释一个样本，不代表解释了其他日期或标的。

**Q：3. 统一到元和股以后就完成了吗？**

**A：** 还需要相同证券、区间、时间和有效数据资格。量纲一致只是可比较的必要条件，并不是行情真实性或完整性的充分证明。

##### 7. 小结

排查一百倍差异，先确认比较对象，再确认单位，最后才做换算和数值对照。代码、百分数和缺失语义都应与量额一起记录。明确承认哪些字段还未验证，比给每张表补出看似齐全的列更接近真实可用的数据合同。

##### 8. 参考

- [QuantDash发布包与模型说明](https://pypi.org/project/quantdash/0.1.0/)
- [兼容接口量额边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

## C组

### 第1篇 · 13:00

<!-- article:2026-12-16_1300_C_csdn -->
#### CSDN

来源：Sheet2 补充选题 idea.md A04（第311行）｜换了股票数据源，如何验证原来的 20 日均线还能用？

标题：换数据源后的MA20验收：先各算窗口，再按交易日对齐

摘要：通过独立窗口和合成缺日反例验证MA20，分别保留价格、日期与指标差异。

正文：

**一句话回答：** 两侧都先按各自真实日线计算20个观测的均值，再对齐共同日期比较；如果先取日期交集再算，会把缺日证据删掉，可能掩盖迁移后指标口径已经改变。

##### 1. 最后收盘相同不代表MA20相同

20日均线依赖窗口中的20个有效观测。来源少一天、日期重复、排序倒序或包含未完成K线，即使最后一个收盘完全相同，窗口成员仍可能不同。只比较最终选股布尔值也不够：两条均线可以不同，但都暂时低于现价，差异在下一次接近阈值时才显现。

固定证券、起止日期、复权和字段以后，应先验证日期和数值，再比较原始OHLC及指标。本文讨论的兼容适配器只支持已结束A股不复权日线；不能把这个验收直接当作复权、分钟或成交量一致性的证明。

##### 2. 建立比较前的最小合同

| 检查项 | 通过条件 | 失败时应保留什么 |
| --- | --- | --- |
| 日期 | 可解析、无缺失、无重复 | 具体失败类型或日期摘要 |
| OHLC | 有限正数且字段完整 | 不合格列，不能填零 |
| 价格调整 | 两侧相同 | 口径名称与锚点说明 |
| 日线范围 | 只用已结束交易日 | 请求区间、最后有效日期 |
| 窗口 | 各侧先形成20个观测 | 有效MA点数，不足不称为一致 |

同一个`rolling(20)`是否表示20个交易日，还取决于日期完整性。若来源漏了一个本应存在的交易日，滚动20行实际上跨越了更长时间，应用需要先报告缺日，而不是把算法输出继续称作完全相同的窗口。

##### 3. 用一个合成反例看出交集陷阱

下例只创建本地表，不代表真实股票行情。两侧共同日期的OHLC完全相同，但第二张表删掉了第10个观测。到最后一个日期，第一侧最近20个收盘是2到21，均值11.5；第二侧只有20个观测，均值11.05。这个差异来自窗口成员，而不是供应商价格不同。

```python
import pandas as pd
from quantdash_akshare.compare import compare_daily

calendar = pd.bdate_range("2026-07-01", periods=21)
price = pd.Series(range(1, 22), dtype="float64")
left = pd.DataFrame({
    "日期": calendar, "开盘": price, "收盘": price,
    "最高": price + 0.1, "最低": price - 0.1,
})
right = left.drop(index=9).reset_index(drop=True)
result = compare_daily(left, right, ohlc_tolerance=0.0050001)
print(result)

left_ma = left.set_index("日期")["收盘"].rolling(20).mean()
right_ma = right.set_index("日期")["收盘"].rolling(20).mean()
last_day = calendar[-1]
print("合成最后MA20", left_ma.loc[last_day], right_ma.loc[last_day])
assert abs(left_ma.loc[last_day] - 11.5) < 1e-12
assert abs(right_ma.loc[last_day] - 11.05) < 1e-12
assert result.only_adapter == 1 and result.compared_ma20 == 1
```

`pd.bdate_range`只构造工作日，不是实际交易所日历，所以该例仅验证比较算法。真实检查需要证券相应交易日与停牌规则。固定版本`compare_daily`按两侧各自完整序列先滚动，再对齐有效均线，正是为了不让共同日期集合掩盖缺失。

如果先把两张表都裁成20个共同日期，两侧就会在同一组价格上得到相同均值。那不是证明两来源都完整，而是验证程序主动删除了原来不同的窗口证据。

##### 4. 把OHLC差异与均线差异分别输出

固定版本比较函数会报告共同日期、单侧日期、OHLC最大差、MA20最大差、首个超过OHLC容差的日期和有效MA比较点数。不同指标的含义不能互相替代。尤其是没有有效MA点时，输出中的差值零不能理解为“均线验证通过”，必须同时看`compared_ma20`。

可以在应用层增加均线差异列表，明确采用的容差。下面只处理已经规范化并以日期为索引的收盘序列：

```python
import pandas as pd


def compare_ma_series(left_close, right_close, tolerance=1e-8):
    if tolerance < 0:
        raise ValueError("容差不能为负")
    a = left_close.sort_index().rolling(20).mean()
    b = right_close.sort_index().rolling(20).mean()
    compared = pd.concat([a.rename("left_ma20"), b.rename("right_ma20")], axis=1).dropna()
    if compared.empty:
        return {"status": "insufficient_overlap", "points": 0, "first_difference": None}
    compared["absolute_difference"] = (compared["left_ma20"] - compared["right_ma20"]).abs()
    bad = compared.loc[compared["absolute_difference"] > tolerance]
    return {"status": "compared", "points": len(compared),
            "max_difference": float(compared["absolute_difference"].max()),
            "first_difference": bad.index[0].isoformat() if not bad.empty else None}


print(compare_ma_series(left.set_index("日期")["收盘"], right.set_index("日期")["收盘"]))
```

`0.0050001`是固定比较函数用于OHLC的绝对价格容差，不是所有市场的标准，也不是均线可随意接受的差值。数值核对容差、报价最小单位和策略阈值属于不同概念，应分别记录，不能用一个宽阈值同时掩盖价格与窗口问题。

##### 5. 真实来源对照怎么进行

在有权限的环境中分别查询同一证券、相同已结束日期范围、不复权日线，先保留查询参数与版本，再进入比较函数。适配器返回不包含量额，不能把OHLC检查扩展成成交量正确性结论。

日期交集之外的部分要保留。如果单侧缺日，先检查停牌、上市时间、来源覆盖和解析规则，再决定是否属于合法差异；不得直接把另一侧价格向前填充后继续当作真实观测。排序可以规范化，重复日期必须解决原因，不能随意保留第一条。

仓库的样本验证报告只覆盖其中列出的三个证券及指定区间。它说明该次样本的OHLC与MA20比较结果，不证明所有证券、历史深度、复权或账号权益。迁移自己的脚本时仍需重新做与实际范围对应的检查。

##### 6. FAQ

**Q：1. 同一个函数算两次，为什么换源以后还会不同？**

**A：** 计算规则相同不代表输入窗口相同。缺失、重复、排序、复权与未完成K线都会改变参与计算的价格；应先核窗口成员，再追查公式。

**Q：2. 能否先取共同日期，避免缺数影响比较？**

**A：** 原始价格可以在共同日期比较，但MA20必须先在各自序列上计算，并单列缺日。先删除单侧日期会改变窗口，无法再观察真实迁移差异。

**Q：3. MA20最大差为零就算通过了吗？**

**A：** 还要有足够的有效比较点，确认日期范围和缺数。没有可比较窗口时差值零没有通过含义；少量样本一致也不能外推到整个历史或所有证券。

##### 7. 小结

稳妥的顺序是固定合同、验证日期与OHLC、在各侧独立计算、对齐后输出差异。合成11.5与11.05只说明缺一个观测会改变窗口，不是任何供应商的实盘价格。把比较点数、单侧缺日和容差一起留档，均线验收才可复查。

##### 8. 参考

- [固定版本compare_daily实现](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/src/quantdash_akshare/compare.py)
- [限定范围的样本验收报告](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/validation.md)

---

<!-- article:2026-12-16_1300_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第140行｜同一个选股任务，用 akshare、Tushare、AlphaFeed 各实现一遍——代码量差了多少？

标题：用三种数据入口完成同一筛选：先统一成交额、涨幅和MA20口径

摘要：用公共筛选合同连接三种数据入口，保留金额与涨幅换算、AKShare更名、Tushare复权连接和SDK批量实现。

正文：

**一句话回答：** 对比AKShare、Tushare和QuantDash的选股代码之前，应先把交易日、金额单位、复权、时间排序和失败统计统一；否则代码更短可能只是少做了校验，三份结果也未必回答同一个问题。

##### 1. 把任务合同固定下来

演示任务是：筛出成交额超过5亿元、涨幅超过3%，且所选交易日的前复权收盘价高于20日均线的股票。计算均线需要至少20个有效交易日，而不是20个自然日。最新价、收盘价和前复权价格在不同条件下可能不同，不能因为列名都含“价格”就混合计算。

任务拆成四步：获取候选范围内的行情；将单位转为统一的元和小数涨幅；读取候选标的历史K线；对前复权收盘计算MA20并保存结果。原生批量入口可以减少应用层循环，但也必须核对请求与返回集合。

| 项目 | 本文约定 | 不满足时的处理 |
| --- | --- | --- |
| 日期 | 一个已确认收盘的交易日 | 中止当轮，避免混入其他日期 |
| 涨幅 | `0.03`表示3% | 从百分数形式转换后比较 |
| 金额 | 统一为元，阈值`5e8` | 未确认单位不进入比较 |
| 均线 | 前复权收盘、20个有效观测 | 不足窗口或口径不同单列 |
| 最后价格 | 同一前复权序列的末值 | 不拿实时快照价替代 |

AKShare快照与QuantDash快照都可能用于当前时点初筛，Tushare的`daily`则是指定交易日的日行情。若使用历史日期，不能把今天快照与过去的`daily`并排当成同一个市场。下面的快照示例限定为当前日期收盘后的人工验收环境；若没有可核查的行情日期，结果只能标待验证。

##### 2. 公共筛选逻辑独立于数据源

将数据入口与指标逻辑拆开，可以看见真正的迁移成本。以下函数要求日线先映射成`date/close`，一旦发生缺失、重复或无效数值便拒绝。排序是算法的一部分，不能依赖供应商“通常返回正序”。

```python
import pandas as pd


def evaluate_daily(frame, as_of):
    if frame is None or not {"date", "close"}.issubset(frame.columns):
        raise ValueError("日线缺列")
    f = frame[["date", "close"]].copy()
    f["date"] = pd.to_datetime(f["date"], errors="raise").dt.normalize()
    f["close"] = pd.to_numeric(f["close"], errors="raise")
    if f.isna().any().any() or f["date"].duplicated().any():
        raise ValueError("日期或收盘缺失、日期重复")
    if f["close"].isin([float("inf"), -float("inf")]).any() or (f["close"] <= 0).any():
        raise ValueError("收盘价不是有效正数")
    f = f.sort_values("date")
    target = pd.Timestamp(as_of).normalize()
    f = f[f["date"] <= target]
    if len(f) < 20 or f["date"].iloc[-1] != target:
        raise ValueError("交易日不一致或MA20窗口不足")
    ma20 = float(f["close"].tail(20).mean())
    last = float(f["close"].iloc[-1])
    return last > ma20, last, ma20


def select_snapshot(frame):
    required = {"symbol", "amount_yuan", "change_fraction"}
    if not required.issubset(frame.columns):
        raise ValueError("初筛字段不完整")
    f = frame.copy()
    if f["symbol"].isna().any() or f["symbol"].duplicated().any():
        raise ValueError("代码缺失或重复")
    for c in ("amount_yuan", "change_fraction"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("筛选字段含非有限数值")
    return f.loc[f["amount_yuan"].gt(5e8) & f["change_fraction"].gt(0.03)].copy()
```

统一函数没有读取文件、网络或账号信息。可以先用自己构造的小表验证边界：金额恰好5亿元不满足“超过”，涨幅恰好3%也不满足；少于20根K线不能返回一个看似正常的均线。离线测试只证明程序分支符合规则，不证明任何数据源行情正确。

##### 3. AKShare入口：处理中文列名与接口更名

当前相关更新记录明确指出：`stock_zh_a_hist`在1.20.46更名为`stock_zh_a_hist_em`，旧名称不能普遍假定为自动别名。这里按新名称编写；部署时应记录实际安装版本并核对该版本字段。

```python
import time
import akshare as ak
import pandas as pd


def scan_akshare(as_of, start_date, interval=1.0):
    spot = ak.stock_zh_a_spot_em()
    if spot is None or spot.empty:
        raise RuntimeError("AKShare快照为空")
    # 以下映射以已核实的该接口版本、金额为元且涨跌幅为百分数为前提
    normalized = pd.DataFrame({
        "symbol": spot["代码"].astype("string"),
        "amount_yuan": pd.to_numeric(spot["成交额"], errors="raise"),
        "change_fraction": pd.to_numeric(spot["涨跌幅"], errors="raise") / 100,
    })
    candidates = select_snapshot(normalized)
    rows, failed = [], []
    for code in candidates["symbol"]:
        try:
            daily = ak.stock_zh_a_hist_em(
                symbol=str(code), period="daily", start_date=start_date,
                end_date=as_of.replace("-", ""), adjust="qfq",
            )
            f = daily.rename(columns={"日期": "date", "收盘": "close"})
            chosen, close, ma = evaluate_daily(f, as_of)
            if chosen:
                rows.append({"symbol": code, "close": close, "ma20": ma})
        except Exception as exc:
            failed.append({"symbol": str(code), "error_type": type(exc).__name__})
        finally:
            time.sleep(interval)  # 仍以真实服务规则设置，不承诺该间隔一定足够
    return pd.DataFrame(rows, columns=["symbol", "close", "ma20"]), failed
```

这个入口用一次快照获取初筛范围，再逐标的取日线。中文列名本身不是缺点，真正需要管理的是字段合同与版本变化。字符串代码要保留前导零；不要把`000001`读成整数1后再猜它属于哪个市场。

快照若没有可核验的行情日期，应在整批报告中标记这一缺口，并用来源说明或对照样本确认时点。请求完成时间不等于行情时间，收盘后调用也不自动证明上游返回的就是当日完整结果。

##### 4. Tushare入口：千元换算与复权因子对齐

`daily`演示用指定交易日，不能称为盘中实时快照。按该接口合同中成交额为千元的约定，转成元后与`5e8`比较；不要直接把`amount`与其他来源同名列拼接。权限及频率条件应查当前账号，不沿用固定积分或免费调用次数。

```python
import os
import time
import tushare as ts
import pandas as pd


def scan_tushare(as_of, start_date, interval=1.0):
    pro = ts.pro_api(os.environ["TUSHARE_TOKEN"])
    end = as_of.replace("-", "")
    spot = pro.daily(trade_date=end)
    if spot is None or spot.empty:
        raise RuntimeError("指定日行情为空，不能当零匹配")
    normalized = pd.DataFrame({
        "symbol": spot["ts_code"].astype("string"),
        "amount_yuan": pd.to_numeric(spot["amount"], errors="raise") * 1000,
        "change_fraction": pd.to_numeric(spot["pct_chg"], errors="raise") / 100,
    })
    candidates = select_snapshot(normalized)
    rows, failed = [], []
    for code in candidates["symbol"]:
        try:
            bars = pro.daily(ts_code=code, start_date=start_date, end_date=end)
            factors = pro.adj_factor(ts_code=code, start_date=start_date, end_date=end)
            if bars is None or factors is None or bars.empty or factors.empty:
                raise ValueError("缺日线或复权因子")
            if bars["trade_date"].duplicated().any() or factors["trade_date"].duplicated().any():
                raise ValueError("日线或复权因子日期重复")
            merged = bars.merge(
                factors[["trade_date", "adj_factor"]], on="trade_date", how="left",
                validate="one_to_one",
            ).sort_values("trade_date")
            factor = pd.to_numeric(merged["adj_factor"], errors="raise")
            if factor.isna().any() or factor.le(0).any() or factor.isin([float("inf")]).any():
                raise ValueError("复权因子缺失或无效")
            close = pd.to_numeric(merged["close"], errors="raise")
            adjusted = close * factor / factor.iloc[-1]
            f = pd.DataFrame({"date": pd.to_datetime(merged["trade_date"], format="%Y%m%d"),
                              "close": adjusted})
            chosen, last, ma = evaluate_daily(f, as_of)
            if chosen:
                rows.append({"symbol": code, "close": last, "ma20": ma})
        except Exception as exc:
            failed.append({"symbol": str(code), "error_type": type(exc).__name__})
        finally:
            time.sleep(interval)
    return pd.DataFrame(rows, columns=["symbol", "close", "ma20"]), failed
```

公式以本次区间最后一个复权因子作归一化锚点。不同来源如果锚点、四舍五入或公司行动处理不同，即使都称“前复权”，价格也可能存在差异。先验证因子覆盖与日期连接，不能用内连接悄悄丢掉缺因子的交易日；上例用左连接并检查空值。

##### 5. QuantDash入口：快照与批量K线分两层检查

原生SDK支持`quotes.get`按`universes`查询，也支持`klines.batch`。快照里不要直接假设存在`change_rate`；这里从最新价和昨收计算小数涨幅。成交额阈值仍以已经确认其单位为元为前提。

```python
from quantdash import QuantDash
import pandas as pd


def scan_quantdash(as_of):
    with QuantDash(timeout=15.0, max_retries=2) as qd:
        spot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
        if spot.empty:
            raise RuntimeError("快照为空")
        last = pd.to_numeric(spot["last_price"], errors="raise")
        prev = pd.to_numeric(spot["prev_close"], errors="raise")
        if prev.isna().any() or prev.le(0).any():
            raise ValueError("昨收缺失或为零")
        day = pd.to_datetime(spot["timestamp"], unit="ms", utc=True).dt.tz_convert(
            "Asia/Shanghai").dt.strftime("%Y-%m-%d")
        if not day.eq(as_of).all():
            raise ValueError("快照中有其他日期的行情，需先定义停牌/缺数处理")
        normalized = pd.DataFrame({"symbol": spot["symbol"],
            "amount_yuan": spot["amount"], "change_fraction": last / prev - 1})
        candidates = select_snapshot(normalized)
        symbols = candidates["symbol"].tolist()
        # 截止所选交易日，避免后续新K线进入这个观察窗口
        end_ms = int((pd.Timestamp(as_of, tz="Asia/Shanghai") + pd.Timedelta(days=1)).timestamp()*1000)-1
        histories = qd.klines.batch(
            symbols, period="1d", count=30, end_time=end_ms, adjust="forward",
            to_dataframe=True, max_workers=2, show_progress=True,
        ) if symbols else {}
    rows, failed = [], []
    for symbol in symbols:
        try:
            f = histories[symbol].copy()
            f["date"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True).dt.tz_convert(
                "Asia/Shanghai").dt.tz_localize(None).dt.normalize()
            chosen, close, ma = evaluate_daily(f, as_of)
            if chosen:
                rows.append({"symbol": symbol, "close": close, "ma20": ma})
        except Exception as exc:
            failed.append({"symbol": symbol, "error_type": type(exc).__name__})
    return pd.DataFrame(rows, columns=["symbol", "close", "ma20"]), failed
```

SDK批量会分块取数，不能把“一次方法调用”写成“一次HTTP请求”。应用依然遍历各标的结果计算指标，失败的块或缺失的键必须进入异常清单。快照与历史K线的覆盖面可能不同，账号有快照权限也不自动证明拥有所需的历史深度。

##### 6. 对比结果应报告哪些信息

运行三套入口前，分别安装并记录实际库版本、账号权限与时间范围。示例安装命令只是依赖说明，不包含账号注册或权限获取操作：

```bash
python -m pip install akshare tushare quantdash pandas
```

对每个实现记录相同的项目：规范化输入的标的数、金额和涨幅筛选数量、有效历史标的数、缺数/错误数、最终结果数、总耗时、请求和重试数量。结果表保存到CSV时明确代码后缀规则，展示行数之外还要比较集合差异。

| 对比维度 | 可以从代码确认 | 仍需实际核对 |
| --- | --- | --- |
| 中文/英文字段 | 本文映射关系 | 所安装版本的真实返回列 |
| 批量路径 | 循环或SDK批量入口 | 分块、并发、账号限频与总耗时 |
| 复权 | 参数或因子计算公式 | 锚点、历史修订、数值误差 |
| 时间排序 | 本文统一排序 | 交易日和未完成K线的语义 |
| 运行质量 | 缺数和失败单列 | 不同时间段的连续可用性 |
| 费用与权限 | 代码没有权益保证 | 当前服务说明与账号合同 |

不要用固定的“40行对20行”“几秒对几分钟”替代同条件运行记录。这里三个入口并未实际执行，也没有新的供应商速度、稳定性或选股结果结论。若某个入口缺少同一口径的时点证据，应先补齐该证据，而不是把结果不同归因于策略。

##### 7. 小结

跨数据源比较最有价值的部分，是把原来隐含在脚本中的假设变成明确合同。共同的筛选函数可以复用，输入映射、权限和复权却需要分别确认。先保证三套流程计算的是同一个交易日、同一种价格和相同单位，再讨论代码量、维护工作与执行效率。

##### 8. 参考

- [QuantDash Python SDK](https://pypi.org/project/quantdash/0.1.0/)
- [AKShare更新日志](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)

---

<!-- article:2026-12-16_1300_C_zhihu -->
#### 知乎

来源：Sheet2 补充选题 idea.md A04（第311行）｜换了股票数据源，如何验证原来的 20 日均线还能用？

标题：两个数据源收盘价一样，为什么20日均线仍然对不上？

摘要：通过独立窗口和合成缺日反例验证MA20，分别保留价格、日期与指标差异。

正文：

**一句话回答：** 均线比较的是一段窗口，不是最后一个价格；若两侧少了不同日期，先删掉不共同的日子再计算，反而会把最需要发现的迁移问题隐藏起来。

##### 1. 不要急着归因于公式或供应商

迁移取数入口时，一个常见检查是看最后收盘是否相同，再看选股结果有没有变化。这两个检查有用，但都不足以确认20日均线输入一致。均线取决于20个观测的成员、价格口径与当时可知范围，最后一行相同并不约束前面的19行。

即使两个来源共同日期的每一个价格都相同，其中一侧如果缺了一天，最近20行就会多包含更早的一天。此时算法仍然正确执行`rolling(20)`，但它处理的时间范围已经不同。这正是输入合同变化比代码变化更隐蔽的地方。

##### 2. 一个不需要真实行情的反例

用连续21个合成价格1到21作为第一侧序列，第二侧删除价格为10的那一天。两者最后收盘都是21，共同日期的OHLC也完全一致；第一侧最后20个价格均值为11.5，第二侧的20个价格均值为11.05。

| 检查结果 | 第一侧 | 第二侧 |
| --- | --- | --- |
| 最后收盘 | 21 | 21 |
| 全部观测数 | 21 | 20 |
| 最近20个观测 | 不含最早价格1 | 含价格1、缺价格10 |
| 最后MA20 | 11.5 | 11.05 |

这不是价格纠错，也不是实盘数值，只是窗口成员不同的算术结果。下面给出完整的本地构造和对齐比较；工作日序列同样仅用于示例，不冒充实际证券交易日历。

```python
import pandas as pd

calendar = pd.bdate_range("2026-07-01", periods=21)
a = pd.Series(range(1, 22), index=calendar, dtype="float64", name="close")
b = a.drop(calendar[9])
ma_a = a.sort_index().rolling(20).mean()
ma_b = b.sort_index().rolling(20).mean()
comparison = pd.concat([ma_a.rename("a"), ma_b.rename("b")], axis=1).dropna()
comparison["difference"] = (comparison["a"] - comparison["b"]).abs()
print("共同价格完全一致:", a.loc[b.index].equals(b))
print("第一侧单独拥有的日期:", list(a.index.difference(b.index).date))
print(comparison)
assert len(comparison) == 1
assert abs(comparison.iloc[-1]["difference"] - 0.45) < 1e-12
```

如果先对a、b做交集，再各自求20日均线，两边都只剩同样20个价格，于是结果会“恢复一致”。但这个处理相当于修改了第一侧的窗口，证明的已经不是迁移前后的输入等价。

##### 3. 该怎样安排真正的验收顺序

先固定同一标的、日期区间、复权和已完成数据范围。检查日期是否重复、是否有空值、价格是否有效，分别排序。再保存单侧日期差异，在各自有效序列上算滚动指标，最后按共同日期比较指标。

把缺失日期单列并不意味着它一定是供应商错误。停牌、上市时间、请求边界、账号覆盖和日历处理都可能解释差异。关键是先保留证据，不让“为了比较方便”破坏本来要检查的事实。

固定版本QuantDash适配器的`compare_daily`采用先各自滚动再对齐的方式，并报告共同日期、单侧日期、OHLC及MA20最大差和有效MA点数。其输入是日期与OHLC，不支持借此验证成交量、分钟或复权。

##### 4. 小样本一致究竟能说明什么

项目里的日线验证报告列出三个证券在指定不复权历史区间的对照。这样的报告能说明对应样本、版本和配置的结果，不能替你的账户验证全部证券，也不能顺带证明分钟历史、复权模式或成交量单位。

同样，“最大MA差为零”要连同有效点数一起阅读。如果两侧都不足20个观测，没有可比较的均线，那么零差值并没有实际通过含义。报告应明确“未形成有效窗口”，而不是将其涂成绿色。

可以用一个小函数强制检查比较资格，让不足窗口和有效一致得到不同状态：

```python
import pandas as pd


def inspect_ma_equivalence(left, right, tolerance=1e-8):
    if tolerance < 0:
        raise ValueError("容差不能为负")
    for name, series in [("left", left), ("right", right)]:
        if series.index.has_duplicates or series.index.hasnans:
            raise ValueError(name + " 日期无效")
        numeric = pd.to_numeric(series, errors="raise")
        if numeric.isna().any() or numeric.le(0).any() or numeric.isin(
            [float("inf"), -float("inf")]).any():
            raise ValueError(name + " 价格无效")
    x = pd.to_numeric(left, errors="raise").sort_index().rolling(20).mean()
    y = pd.to_numeric(right, errors="raise").sort_index().rolling(20).mean()
    paired = pd.concat([x.rename("x"), y.rename("y")], axis=1).dropna()
    missing = {"only_left": len(left.index.difference(right.index)),
               "only_right": len(right.index.difference(left.index))}
    if paired.empty:
        return {"status": "no_valid_ma_window", "points": 0, **missing}
    difference = (paired["x"] - paired["y"]).abs()
    bad = difference[difference > tolerance]
    return {"status": "difference" if not bad.empty else "within_tolerance",
            "points": len(paired), "maximum_difference": float(difference.max()),
            "first_difference": bad.index[0].isoformat() if not bad.empty else None,
            **missing}


print(inspect_ma_equivalence(a, b))
```

这个应用函数只接受已经以日期为索引的收盘序列，它没有读取真实行情。更完整的输入检查还需要OHLC关系、交易时点和对齐范围，不应把示例函数当作所有策略的通用认证。

##### 5. 容差、策略阈值与观察范围要分开

价格有最小报价单位，计算有浮点误差，均线又可能参与策略阈值判断。三者不是同一个容差。固定比较代码的OHLC绝对容差，不应自动变成MA20或所有市场的标准。

如果策略刚好处于临界位置，小差异就可能改变条件；如果离阈值很远，最终选择可能没变，但仍应解释输入差异。验收的目的不是寻找一个足够大的容差让报告全部通过，而是说明哪些差异被接受、依据是什么以及影响范围。

##### 6. FAQ

**Q：1. 为什么不把缺日价格向前填充，再统一计算？**

**A：** 向前填充会创造新的观测。除非策略本来就明确使用这种日历与填充规则，否则会改变研究口径。更合适的第一步是解释缺失原因并保留原始日期差异。

**Q：2. 两侧筛选出来的股票一样，还需要继续核对吗？**

**A：** 需要。同一个布尔结果可以由不同输入得出；靠近阈值、窗口变化或扩大样本后差异可能显现。应把数据层与策略结果层分开验收。

**Q：3. 三个样本的报告能用于全市场迁移吗？**

**A：** 可以帮助理解比较方法，不能替代自己的全范围检查。证券、区间、库版本、复权和账号权限都限定了结果，未知范围应保持未验证。

##### 7. 小结

均线对不上时，先看参与计算的是哪20个观测。独立计算、保留缺日、对齐指标，再一起阅读容差和有效点数，能避免让“为了比较而删数据”制造虚假的一致性。本文的11.5与11.05只属于合成反例，不是新的行情实测。

##### 8. 参考

- [独立窗口比较实现](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/src/quantdash_akshare/compare.py)
- [样本验证与未验证范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/validation.md)

---

### 第2篇 · 15:00

<!-- article:2026-12-16_1500_C_csdn -->
#### CSDN

来源：Sheet2 补充选题 idea.md A09（第336行）｜stock_zh_a_hist_min_em 迁移实战，如何对齐 1 分钟和 5 分钟 K 线？

标题：从stock_zh_a_hist_min_em迁移分钟K线：1m与5m先统一时区和标签

摘要：分钟迁移按实际源分支与SDK时间合同，校验标签、午休、完整窗口及历史范围。

正文：

**一句话回答：** 分钟迁移先确认原接口各周期的真实查询路径，再把毫秒时间戳、上海时区、左右端标签和完整分钟窗口统一；当日分时、历史分钟及日线兼容层是不同能力，不能只替换周期字符串便称完成。

##### 1. 原接口的1分钟和5分钟并非完全相同

本次核对的AKShare源码中，`stock_zh_a_hist_min_em`的`period="1"`走分时入口，并请求`ndays="5"`；开始和结束日期随后用于本地切片。把`start_date`写得很早，并不能扩大上游已经返回的历史范围。这个分支也没有把`adjust`送入复权参数。

其他周期分支使用分钟K线入口，`adjust`通过映射变为上游参数。源码表达的是这份版本的请求逻辑，不是对所有时期、证券及实时可用性的保证；没有做真实取数时，更不能给出固定历史深度或完整性结论。

| 迁移前需要记录 | 迁移后如何确认 |
| --- | --- |
| 原周期`1`或`5`及具体源码版本 | 原生SDK周期为`1m`或`5m` |
| 原参数是否实际影响上游请求 | 核实目标入口参数，不按名称猜行为 |
| 当日分时还是历史区间 | 当日用intraday，历史另核get范围 |
| 价格复权、量额单位 | 同口径比较，未知单位不补默认值 |
| 分钟标签和完整状态 | 先定义左右端，剔除未完成K线 |

##### 2. 原生SDK调用与时间范围

QuantDash 0.1.0原生`klines.get`声明支持`1m/5m`，`start_time/end_time`是毫秒时间戳。`intraday`用于当天持续更新的分钟数据，不能因为方法返回分钟线就称它覆盖任意历史日期。固定版本日线兼容适配器则完全不支持分钟。

```python
import pandas as pd
from quantdash import QuantDash

start = pd.Timestamp("2026-12-15 09:30:00", tz="Asia/Shanghai")
end = pd.Timestamp("2026-12-15 15:00:00", tz="Asia/Shanghai")
with QuantDash(timeout=15.0, max_retries=1) as qd:
    minute = qd.klines.get(
        "000001.SZ", period="1m", start_time=int(start.timestamp()*1000),
        end_time=int(end.timestamp()*1000), count=300, adjust="none",
        to_dataframe=True,
    )
print("实际返回", len(minute))
```

日期和数量都是请求示例，未证明这个账户拥有该历史范围。`count=300`不表示保证返回300根，更不是账户单次上限。触及返回截断风险时，按服务合同分段、保留重叠窗口并核对去重；不能仅把起止时间写全就宣称历史完整，也不凭空编写分页参数。

##### 3. 将分钟统一为明确的右端标签

下面的本地转换示例只处理一个交易日中的已完成分钟。`label_side`必须依据真实接口合同填写：左端标签加一分钟转成右端标签。随后用毫秒时间戳得到上海时间，拒绝重复和错误价格。

```python
import pandas as pd


def canonical_minutes(frame, label_side):
    need = {"timestamp", "open", "high", "low", "close", "volume"}
    if not need.issubset(frame.columns) or label_side not in ("left", "right"):
        raise ValueError("字段或标签合同不完整")
    f = frame.copy()
    stamp = pd.to_numeric(f["timestamp"], errors="raise")
    if stamp.isna().any() or ((stamp % 1) != 0).any():
        raise ValueError("需要整数毫秒时间戳")
    f["time"] = pd.to_datetime(stamp, unit="ms", utc=True).dt.tz_convert("Asia/Shanghai")
    if label_side == "left":
        f["time"] += pd.Timedelta(minutes=1)
    if f["time"].isna().any() or f["time"].duplicated().any():
        raise ValueError("时间缺失或重复")
    if not ((f["time"].dt.second == 0) & (f["time"].dt.microsecond == 0)).all():
        raise ValueError("时间未落在整分钟")
    for c in ("open", "high", "low", "close", "volume"):
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("价格或量无效")
    if f[["open", "high", "low", "close"]].le(0).any().any() or f["volume"].lt(0).any():
        raise ValueError("数值范围错误")
    if not (f["low"].le(f[["open", "close"]].min(axis=1))
            & f["high"].ge(f[["open", "close"]].max(axis=1))).all():
        raise ValueError("OHLC关系错误")
    return f.sort_values("time").set_index("time")
```

右端标签09:35在此表示09:30至09:35结束的5分钟区间。若不先说明这一点，同名时间可能对应不同的5分钟窗口。未完成分钟的结束时点晚于实际可用观察时间时，应排除或等待；下文合成样本都是事先声明已完成的数据，不用当前机器时间冒充服务状态。

##### 4. 按上午、下午分别合成5分钟

不能把午休补成连续分钟，也不能直接跨午休聚合。下面仅保留普通连续交易区间，逐段重采样；每个参与输出的5分钟组必须有五个不同、已验证的分钟，缺一根就拒绝该次合成。

```python
import pandas as pd


def to_five_minutes(right_labeled):
    f = right_labeled
    if len({x.date() for x in f.index}) != 1:
        raise ValueError("先按交易日拆分")
    pieces = []
    for start, end in [("09:31", "11:30"), ("13:01", "15:00")]:
        section = f.between_time(start, end)
        if section.empty:
            continue
        groups = section.resample("5min", origin="start_day", closed="right", label="right")
        sizes = groups.size()
        nonempty = sizes[sizes > 0]
        if not nonempty.eq(5).all():
            raise ValueError("发现不完整5分钟窗口")
        bars = groups.agg(open=("open", "first"), high=("high", "max"),
                          low=("low", "min"), close=("close", "last"), volume=("volume", "sum"))
        pieces.append(bars.loc[nonempty.index])
    if not pieces:
        raise ValueError("没有可比较的连续交易分钟")
    return pd.concat(pieces).sort_index()
```

前面的转换已检查整分钟、重复和OHLC关系，真实数据还应核对交易日历和证券交易状态，不能仅凭每组有五行就认定整个交易日都正确。完整普通交易日若适用右端合同，上午与下午各120分钟，理论上形成48个5分钟组；这只是期望网格，不能写成接口必定返回48根。

##### 5. 用首段、午后和尾段合成样例核对

下例构造三个完整5分钟块，分别覆盖上午首段、午后首段和收盘前最后一段。它不代表完整交易日或真实行情，只用来检查不会跨午休以及首尾标签是否正确。

```python
import pandas as pd

blocks = [pd.date_range("2026-12-15 09:31", periods=5, freq="1min", tz="Asia/Shanghai"),
          pd.date_range("2026-12-15 13:01", periods=5, freq="1min", tz="Asia/Shanghai"),
          pd.date_range("2026-12-15 14:56", periods=5, freq="1min", tz="Asia/Shanghai")]
time_index = blocks[0].append(blocks[1:])
sample = pd.DataFrame({"timestamp": time_index.as_unit("ms").asi8,
    "open": [10.0]*15, "high": [10.2]*15, "low": [9.9]*15,
    "close": [10.1]*15, "volume": list(range(1,16))})
converted = canonical_minutes(sample, "right")
five = to_five_minutes(converted)
assert len(five) == 3
assert five.index.strftime("%H:%M").tolist() == ["09:35", "13:05", "15:00"]
print(five)
```

将SDK真实5分钟与本地合成结果比较时，先确认同样复权、同样量单位和窗口，再按标签连接并输出OHLC差异。没有这些前提，不能把数值不一致都归为服务错误。日线对照通过的旧报告也不能用作分钟已验证证据。

##### 6. FAQ

**Q：1. start_date写得很早，为什么1分钟仍只有近期数据？**

**A：** 所核源码1分钟分支先请求有限的近期分时，再按日期切片。客户端筛选只能减少已有数据，不能扩大上游范围；真实深度还需按版本和服务返回核实。

**Q：2. 原参数adjust可以填qfq，是否表示1分钟一定已复权？**

**A：** 不能仅看签名。该版本1分钟分支未把adjust送入请求，其他分钟分支才走复权映射。迁移时需要核对实际执行路径，而非直接将字符串替换成forward。

**Q：3. 两个5分钟收盘一样，就可以宣布迁移完成吗？**

**A：** 还要比较时间标签、首尾区间、午休、缺分钟、OHLC和量额合同。单个收盘相同既不能证明完整性，也不能推广到全部历史和账号权限。

##### 7. 小结

分钟迁移的关键是把窗口语义带过去：实际历史范围、毫秒时间、时区、标签、复权和完成状态缺一不可。合成首午尾样本只验证聚合逻辑；真实分钟覆盖、请求上限及数值一致性仍应在自己的获权范围内单独验收。

##### 8. 参考

- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [所核版本AKShare分钟实现](https://github.com/akfamily/akshare/blob/59d6666ce4c271f904b84667b2c8905f239b6e56/akshare/stock/quote/stock_hist_em.py)

---

<!-- article:2026-12-16_1500_C_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第144行｜用股票分时数据捕捉尾盘异动：最后 30 分钟的量价信号最值得看

标题：尾盘30分钟量价扫描：先验证分钟标签，再计算放量与价格偏离

摘要：保留尾盘单股与批量扫描，完整检查分钟网格，计算三类量价标记与VWAP近似差异并归档。

正文：

**一句话回答：** 把尾盘定义成一个明确且已经完成的交易窗口，先校验时区、分钟标签和缺数，再计算区间收益、量占比、量比及加权价格；这些是行情描述，不能单独证明资金意图或预测次日走势。

##### 1. 尾盘观察要回答什么问题

最后30分钟可以作为日内量价研究的一个固定窗口，例如观察成交是否集中、价格相对窗口起点如何变化、是否出现单分钟成交量突增。选择这个窗口的好处是便于跨日期使用相同规则，而不是因为它天然比其他时段更有预测价值。

价格上涨和成交量增加，既可能来自多种交易需求，也可能受指数调整、集合竞价、流动性和消息影响。仅凭分钟K线无法识别具体买方、卖方或所谓主力，更不能从尾盘下跌直接推出次日大概率低开。本文只建立描述性扫描器，不给买卖指令。

首先固定三个合同：研究的股票和交易日；时间戳表示一根K线的开始还是结束；是否包含集合竞价及特殊交易状态。若这些没有确认，即使程序能算出一个百分比，也可能是在比较不同窗口。

| 指标 | 定义 | 本文如何解释 |
| --- | --- | --- |
| 尾盘区间收益 | 尾盘末根收盘/首根开盘−1 | 指定窗口内的价格变化 |
| 尾盘成交量占比 | 尾盘量/全日量 | 本日成交量的时段集中程度 |
| 尾盘量比 | 尾盘分钟均量/前段分钟均量 | 同一标的、同一单位的均量比较 |
| 分钟量突增倍数 | 尾盘最大分钟量/此前基准均量 | 局部量能异常，不能识别交易主体 |
| 加权价格偏离 | 尾盘加权价/全日加权价−1 | 成交重心或近似指标的相对位置 |

##### 2. 取得当日分钟线，但不要假定它一定完整

QuantDash原生SDK 0.1.0提供`klines.intraday`与`intraday_batch`，参数`period="1m"`表示1分钟周期；当日分时入口没有任意历史日期参数。历史分钟应另行确认`klines.get`的时间范围和账号覆盖，不能把当日分时方法称为任意年份的历史分钟接口。

```python
from quantdash import QuantDash

with QuantDash(timeout=15.0, max_retries=1) as qd:
    frame = qd.klines.intraday("600519.SH", period="1m", to_dataframe=True)
print("实际返回根数", len(frame))
print(frame[["timestamp", "open", "high", "low", "close", "volume"]].tail(10))
```

程序应依据整数毫秒时间戳转换到`Asia/Shanghai`，不依赖服务器默认时区。SDK转换出的`trade_time`方便阅读，但“显示为14:30”本身并不能说明这一根代表14:29至14:30还是14:30至14:31。标签约定需要从实际接口合同或获权样本确认。

以下算法明确使用**右端标签**：09:31表示09:30至09:31，尾盘30分钟为标签落在`(14:30,15:00]`的30根。这里的240根是普通完整交易日、连续交易分钟和此标签合同下的期望网格，**不是对服务返回完整性的保证**。如果实际接口使用左端标签、包含其他时段或证券停牌，应修改并记录合同，而不是盲目套用网格。

##### 3. 完整的分钟校验和窗口切分

下面的函数只适用于上述已确认的A股普通交易日合同。它检查重复、缺失、数值、OHLC关系和同一交易日，遇到不符就拒绝，并不自动补分钟、补量或向前填价。对实时未完成日也会拒绝完整日分析，避免把14:40之前的结果称作整天尾盘统计。

```python
import pandas as pd


def expected_right_labels(day):
    start = pd.Timestamp(day, tz="Asia/Shanghai")
    morning = pd.date_range(start + pd.Timedelta(hours=9, minutes=31),
                            start + pd.Timedelta(hours=11, minutes=30), freq="1min")
    afternoon = pd.date_range(start + pd.Timedelta(hours=13, minutes=1),
                              start + pd.Timedelta(hours=15), freq="1min")
    return morning.append(afternoon)


def validate_minutes(frame, day):
    columns = ["timestamp", "open", "high", "low", "close", "volume"]
    if frame is None or frame.empty or not set(columns).issubset(frame.columns):
        raise ValueError("分钟线为空或缺必需字段")
    f = frame.copy()
    stamp = pd.to_numeric(f["timestamp"], errors="raise")
    if stamp.isna().any() or ((stamp % 1) != 0).any():
        raise ValueError("时间戳不是整数毫秒")
    f["time"] = pd.to_datetime(stamp, unit="ms", utc=True).dt.tz_convert("Asia/Shanghai")
    if f["time"].isna().any() or f["time"].duplicated().any():
        raise ValueError("分钟时间戳缺失或重复")
    f = f.sort_values("time").set_index("time")
    expected = expected_right_labels(day)
    missing = expected.difference(f.index)
    extra = f.index.difference(expected)
    if len(missing) or len(extra):
        raise ValueError(f"分钟网格不符：缺{len(missing)}，额外{len(extra)}")
    for c in ["open", "high", "low", "close", "volume"]:
        f[c] = pd.to_numeric(f[c], errors="raise")
        if f[c].isna().any() or f[c].isin([float("inf"), -float("inf")]).any():
            raise ValueError("分钟价格或量不是有限数")
    if f[["open", "high", "low", "close"]].le(0).any().any() or f["volume"].lt(0).any():
        raise ValueError("分钟价格/成交量范围错误")
    valid_ohlc = f["low"].le(f[["open", "close"]].min(axis=1))
    valid_ohlc &= f["high"].ge(f[["open", "close"]].max(axis=1))
    if not valid_ohlc.all():
        raise ValueError("分钟OHLC关系不成立")
    if f["volume"].sum() <= 0:
        raise ValueError("全日成交量为零，不能计算量比")
    return f


def split_tail(frame, day):
    f = validate_minutes(frame, day)
    edge = pd.Timestamp(day, tz="Asia/Shanghai") + pd.Timedelta(hours=14, minutes=30)
    late, early = f.loc[f.index > edge].copy(), f.loc[f.index <= edge].copy()
    if len(late) != 30 or early.empty:
        raise ValueError("尾盘或对照窗口不完整")
    return f, early, late
```

验证全部分钟网格是一个严格选择，适用于要求完整日比较的研究。它不适用于“只要部分数据也可以”的任务，也不应在停牌标的上悄悄放松为有30根就算完整。需要允许特殊状态时，应显式增加状态字段、样本资格和输出标记。

14:30这一根归入前段，是因为这里采用右端标签；14:31才是尾盘第一根。若采用左端标签，尾盘应为`[14:30,15:00)`。这两个选择可以表达同样的区间，但必须先确认标签含义，不能把31个时间点误当成30分钟。

##### 4. 先算指标，再给多个独立标记

下面延续尾盘收益超过0.5%、均量比超过1.5、突增倍数超过5、尾盘量占比超过25%的演示阈值。它们只是待验证的研究参数，不是市场正常值分布，也没有新的收益或预测实测。量突增基准使用尾盘开始前的数据，并排除09:35之前的开盘初段；这样不把待检测的突增分钟放进自己的基准。

```python
import math
import pandas as pd


def late_metrics(frame, day):
    full, early, late = split_tail(frame, day)
    total_volume = float(full["volume"].sum())
    early_mean = float(early["volume"].mean())
    base_start = pd.Timestamp(day, tz="Asia/Shanghai") + pd.Timedelta(hours=9, minutes=35)
    baseline = early.loc[early.index >= base_start, "volume"]
    if baseline.empty or early_mean <= 0 or baseline.mean() <= 0:
        raise ValueError("对照分钟均量为零或窗口无效")
    ret = float(late["close"].iloc[-1] / late["open"].iloc[0] - 1)
    share = float(late["volume"].sum() / total_volume)
    ratio = float(late["volume"].mean() / early_mean)
    peak_time = late["volume"].idxmax()
    spike = float(late.loc[peak_time, "volume"] / baseline.mean())
    day_open_close = float(full["close"].iloc[-1] / full["open"].iloc[0] - 1)
    values = [ret, share, ratio, spike, day_open_close]
    if not all(math.isfinite(v) for v in values):
        raise ValueError("指标含非有限值")
    return {"late_return": ret, "late_volume_share": share,
            "late_mean_volume_ratio": ratio, "peak_volume_ratio": spike,
            "peak_time": peak_time.isoformat(),
            "peak_close": float(late.loc[peak_time, "close"]),
            "day_open_close_return": day_open_close,
            "late_minutes": len(late), "early_minutes": len(early)}


def describe_flags(metrics):
    flags = []
    if metrics["late_return"] > 0.005 and metrics["late_mean_volume_ratio"] > 1.5:
        flags.append("尾盘价格上行且均量放大")
    if metrics["late_return"] < -0.005 and metrics["late_mean_volume_ratio"] > 1.5:
        flags.append("尾盘价格下行且均量放大")
    if metrics["peak_volume_ratio"] > 5:
        flags.append("尾盘存在分钟量突增")
    if metrics["late_volume_share"] > 0.25:
        flags.append("尾盘成交量集中")
    return flags
```

多个标记可以同时成立，因此不采用只保留一个结果的`elif`链。价格上行同时有量突增时，两者都保留。输出里`day_open_close_return`表示本日开盘到收盘的变化，不是相对昨收的日涨跌幅；字段含义不能只在代码注释里说明。

如果尾盘没有达到阈值，结果是“有效输入下没有这些标记”；如果网格不完整或成交量为零，则是“数据不满足分析条件”。这两种情况需要不同状态，不能都返回`None`后打印“今天没有异动”。

##### 5. 三类检测如何使用同一个有效输入

单标的调用可以先读取一次，随后把同一张表交给所有指标，不必为每个检测函数重新请求。它减少了同一观察任务内的时点差异，也避免重复消耗调用预算。对批量扫描，逐个请求标的必须覆盖到结果或失败清单。

```python
from quantdash import QuantDash

# 此日期应为接口实际返回的已完成交易日；当日入口不能用来补任意历史日期
day = "2026-12-16"
with QuantDash(timeout=15.0, max_retries=1) as qd:
    data = qd.klines.intraday("600519.SH", period="1m", to_dataframe=True)
try:
    metrics = late_metrics(data, day)
    print(metrics)
    print(describe_flags(metrics) or ["未满足演示阈值"])
except (ValueError, KeyError, TypeError) as exc:
    print("该标的数据不符合分析合同：", type(exc).__name__)
```

在真实使用时，`day`应来自明确的任务参数及交易日历，不能看到机器日期就认为市场已经收盘。盘中运行完整日函数会因缺失未来分钟被拒绝，这正是它的边界；若做盘中版本，应设计“截至当前已完成分钟”的另一种合同，不能用同一套全天分母。

“尾盘放量下跌”表示价格和量的共同现象，不证明机构离场；“某一分钟量突增”也无法仅凭收盘价判定交易是谁主动发起。输出最好保留原始数值、阈值版本和样本资格，供后续研究检验，而不是将解释词直接写成交易动作。

##### 6. VWAP要区分真实成交额口径与收盘价近似

用分钟收盘价乘分钟成交量再求和，得到的是**收盘价加权近似**，不是逐笔成交意义上的精确VWAP。若分钟成交额与量的单位已确认并且完整，才可使用`sum(amount) / sum(volume)`，还要处理“股/手”带来的比例因子。

SDK 0.1.0在转换K线DataFrame时，缺失`amount`会以零填入。因此不能只因看见`amount`列就认定有有效真实成交额。若没有核实原始响应及字段单位，宁可输出近似指标，并在名称中注明，不把零值成交额默默当真。

```python
import pandas as pd


def weighted_price(frame, *, amount_verified=False, shares_per_volume_unit=1.0):
    volume = float(frame["volume"].sum())
    if volume <= 0 or shares_per_volume_unit <= 0:
        raise ValueError("成交量或单位因子无效")
    if amount_verified:
        if "amount" not in frame:
            raise ValueError("缺少已核实的成交额")
        amount = pd.to_numeric(frame["amount"], errors="raise")
        if amount.isna().any() or amount.lt(0).any() or amount.isin([float("inf")]).any():
            raise ValueError("成交额无效")
        if amount.sum() <= 0:
            raise ValueError("有量无有效成交额，不能计算真实口径VWAP")
        return float(amount.sum() / (volume * shares_per_volume_unit)), "成交额口径"
    return float((frame["close"] * frame["volume"]).sum() / volume), "分钟收盘加权近似"


def tail_price_deviation(frame, day, *, amount_verified=False, shares_per_volume_unit=1.0):
    full, _, late = split_tail(frame, day)
    whole, method = weighted_price(full, amount_verified=amount_verified,
                                   shares_per_volume_unit=shares_per_volume_unit)
    tail, _ = weighted_price(late, amount_verified=amount_verified,
                             shares_per_volume_unit=shares_per_volume_unit)
    if whole <= 0:
        raise ValueError("全日加权价必须为正")
    deviation = tail / whole - 1
    label = "尾盘加权价高于全日0.3%以上" if deviation > 0.003 else (
        "尾盘加权价低于全日0.3%以上" if deviation < -0.003 else "位于演示阈值内")
    return {"whole_weighted_price": whole, "late_weighted_price": tail,
            "deviation": deviation, "method": method, "description": label}
```

`shares_per_volume_unit`只在成交额为元、分母要换算为股的合同下使用；它是明确的应用参数，不代表所有市场的量单位。默认近似分支用于避免未经核实的单位承诺，不能将近似值命名为真实市场VWAP。

尾盘加权价高于全日均值，只说明所选权重下的相对价格位置。没有逐笔和交易主体数据，不能继续外推为“高位扫货”“资金净流入”或下一交易日方向。

##### 7. 完整批量扫描入口

把前面函数放入`late_scan.py`后，增加下面入口。它一次请求批量当日分钟，名称来自独立标的信息；名称失败可以回退显示代码，但行情校验失败必须进入失败清单。代码中没有自动购买权限或创建平台账号的逻辑。

```python
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import pandas as pd
from quantdash import QuantDash

WATCHLIST = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH",
             "000858.SZ", "600036.SH", "000333.SZ", "601012.SH", "600276.SH",
             "600900.SH", "601398.SH", "600030.SH", "000651.SZ", "002415.SZ"]


def scan_tail(day, output="tail-output"):
    symbols = list(dict.fromkeys(WATCHLIST))
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    close_time = pd.Timestamp(day, tz="Asia/Shanghai") + pd.Timedelta(hours=15)
    if pd.Timestamp(now) <= close_time:
        raise RuntimeError("完整尾盘分析需要收盘并等待数据就绪")
    metadata_error = None
    with QuantDash(timeout=15.0, max_retries=1) as qd:
        all_data = qd.klines.intraday_batch(
            symbols, period="1m", to_dataframe=True,
            max_workers=2, show_progress=False,
        )
        try:
            instruments = qd.instruments.batch(symbols, max_workers=2)
            names = {x["symbol"]: x.get("name", x["symbol"]) for x in instruments}
        except Exception as exc:
            metadata_error = type(exc).__name__
            names = {}
    rows, failures = [], []
    for symbol in symbols:
        try:
            frame = all_data.get(symbol)
            values = late_metrics(frame, day)
            weighted = tail_price_deviation(frame, day, amount_verified=False)
            rows.append({"symbol": symbol, "name": names.get(symbol, symbol),
                         "date": day, **values, **weighted,
                         "flags": "；".join(describe_flags(values))})
        except (ValueError, KeyError, TypeError) as exc:
            failures.append({"symbol": symbol, "error_type": type(exc).__name__})
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    result = pd.DataFrame(rows)
    if result.empty:
        result = pd.DataFrame(columns=["symbol", "name", "date", "flags"])
    result.to_csv(folder / f"tail-{day}.csv", index=False, encoding="utf-8-sig")
    report = {"date": day, "observed_at": now.isoformat(),
              "requested": len(symbols), "valid": len(rows), "failures": failures,
              "metadata_error": metadata_error, "complete": not failures,
              "label_contract": "right; ordinary full A-share sessions; verified separately",
              "weighted_price_method": "minute-close approximation"}
    (folder / f"tail-{day}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    if failures:
        raise RuntimeError("存在不完整或无效分钟数据，结果仅为部分样本")
    return result


if __name__ == "__main__":
    report_day = os.environ["AS_OF_DATE"]
    result = scan_tail(report_day)
    print(result.to_string(index=False))
```

调用批量接口之前应验证账户权限和请求频率。服务端数据尚未就绪时，记录未就绪状态，不能反复高速调用。批量拆分、网络等待、元数据访问和重试都会影响时间，不使用“15只票几秒完成”这种没有本次证据的描述。

`intraday`仍是当日数据入口。若在次日要求重算昨日，应读取已保存的当日数据或获权的历史分钟接口，不能仅修改`AS_OF_DATE`后继续调用当日入口。上述校验会拒绝返回日期不匹配的情况，而不是把不同日期的分钟拼进报告。

##### 8. 调度只是文章中的部署示意

先人工确认若干交易日的标签与网格，再考虑定时执行。北京时间15:05只是一个可配置的检查时点，不保证所有标的数据已经齐备；工作日也不等于交易日。应在入口增加交易日历与服务就绪判断。

```text
# 示例：服务器时区已核实为Asia/Shanghai，不是本文实际创建的任务
5 15 * * 1-5 cd /path/to/project && AS_OF_DATE=$(date +\%F) python late_scan.py >> late_scan.log 2>&1
```

调度系统需要接收程序非零退出码，保留当前失败与此前成功结果的日期，避免拿昨天的CSV当成今天的新结果。不要把“任务触发了”“取数成功”“指标算完”和“数据验收通过”混成一个成功标志。

##### 9. 如何解释这些描述性标记

| 标记 | 能支持的说明 | 仍需额外证据的问题 |
| --- | --- | --- |
| 尾盘上行且均量放大 | 指定区间价格和均量同时变化 | 谁在交易、次日是否延续 |
| 尾盘下行且均量放大 | 同一窗口内价格下降、量增加 | 是否属于信息交易或被动调整 |
| 分钟量突增 | 相对既定基准出现高量分钟 | 大单买卖方向、逐笔分布 |
| 成交量集中 | 本日较大比例的量出现在尾盘 | 与同标的历史基线相比是否异常 |
| 加权价偏离 | 尾盘与全日的加权价格不同 | 是否具有预测价值或可交易性 |

演示中的0.5%、1.5倍、5倍、25%与0.3%都应进入参数版本。研究阈值有效性需要独立样本、费用与可交易约束，不能通过更换文案把它们变为收益承诺。一般化的“尾盘量通常占15%至20%”也需要足够的标的和日期样本才能使用，本文不作这一分布结论。

##### 10. 小结

尾盘分析的起点是数据合同，而不是先给市场行为起名字。确认时区和左右标签，拒绝缺数，保留独立量价标记，区分真实VWAP与分钟收盘近似，再把成功与部分结果分别落盘，才有可复查的研究输入。本文保留了单标的、批量、价格偏离及每日扫描完整流程，没有执行新的行情取数、调度部署或策略实测。

##### 11. 参考

- [QuantDash Python SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

<!-- article:2026-12-16_1500_C_zhihu -->
#### 知乎

来源：Sheet2 补充选题 idea.md A09（第336行）｜stock_zh_a_hist_min_em 迁移实战，如何对齐 1 分钟和 5 分钟 K 线？

标题：从1分钟换到5分钟，为什么同一个时间点的K线不能直接对上？

摘要：分钟迁移按实际源分支与SDK时间合同，校验标签、午休、完整窗口及历史范围。

正文：

**一句话回答：** 时间标签可能代表开始或结束，午休和未完成窗口也会改变分组；迁移分钟数据时要先确定窗口语义，再比较价格，不能只把`1`换成`1m`、把`5`换成`5m`。

##### 1. 同一个09:35可能不是同一个区间

有的接口用09:35标记09:30到09:35结束的区间，有的用它标记09:35开始的区间。如果把两列时间直接连接，表格看上去对齐了，实际比较的价格却可能相差五分钟。

时区也会造成同样的问题。毫秒时间戳代表绝对时点，显示为哪一天、哪一分钟取决于转换；服务器处于UTC并不意味着证券交易按UTC钟表执行。比较A股普通交易时段前，应明确转成`Asia/Shanghai`，同时保存原始时间戳。

##### 2. 先核对旧接口真正用了哪些参数

本次读取的AKShare`stock_zh_a_hist_min_em`源码把1分钟与其他分钟分成不同路径。1分钟请求近期分时，参数中是`ndays="5"`，起止日期随后只切返回表；这个分支没有使用复权映射。其他周期才把`adjust`映射到K线请求。

这说明签名相同不代表参数对所有分支都产生同样作用。开始日期设到很多年前，不能从近期分时中创造历史；填入前复权字符串，也不一定改变1分钟分支的数据。具体历史深度和服务现状仍需实际核实，源码不能保证所有请求一定成功。

QuantDash原生SDK有`klines.get(period="1m"/"5m")`及毫秒起止时间，也有当天更新的`intraday`。当日分时不是任意历史分钟入口；窄范围日线兼容层更不包含分钟能力。迁移比较应把这几条路径分清楚。

##### 3. 用一份窗口合同约束对照

| 需要约定的内容 | 为什么影响结果 |
| --- | --- |
| 证券和交易日 | 不同日期不能仅靠相同时分连接 |
| 价格调整方式 | 相同OHLC含义要在同一口径下比较 |
| 左端或右端标签 | 决定09:35属于哪个五分钟 |
| 是否包含竞价 | 影响首尾分钟、量和价格 |
| 午休与缺失分钟 | 不能补成真实连续交易 |
| 数据是否完成 | 盘中最后一根可能仍变化 |
| 单位与数量上限 | 量额不能照搬，截断也不等于全覆盖 |

只有这些前提明确，比较差值才有意义。没有证据的地方可以先标未验证，而不是挑选看起来相同的几根作为整个迁移的结果。

##### 4. 一个本地例子：右端标签如何分组

下面构造十个一分钟区间，右端标签从09:31到09:40。前三列只用于理解时间归属，所有数值都是合成。合成的两个五分钟窗口分别结束于09:35和09:40，不是供应商的真实分钟对照。

```python
import pandas as pd

idx = pd.date_range("2026-12-15 09:31", periods=10, freq="1min", tz="Asia/Shanghai")
sample = pd.DataFrame({"open": [10.0]*10, "high": [10.2]*10,
                       "low": [9.8]*10, "close": [10.1]*10,
                       "volume": list(range(1,11))}, index=idx)
group = sample.resample("5min", closed="right", label="right", origin="start_day")
if not group.size().eq(5).all():
    raise ValueError("样例窗口缺分钟")
result = group.agg({"open":"first", "high":"max", "low":"min",
                    "close":"last", "volume":"sum"})
assert result.index.strftime("%H:%M").tolist() == ["09:35", "09:40"]
print(result)
```

如果输入是左端标签09:30到09:39，可以在已确认合同的前提下将每根标签加一分钟，再采用上述右端规则。不要看到结果差一分钟就盲目平移；也可能是竞价、区间包含规则或时区的问题。

午休必须分段处理。整天重采样可能生成空的午休窗口，填充它们会制造没有发生的价格或量。即便把空组删除，也还要检查每个实际输出组是否拥有五个有效且不重复的一分钟区间。

##### 5. 真实数据的资格检查比“最后价一样”更重要

以下函数不请求网络，只检查一个已切分连续交易段的时间网格。它显式接受已经确认的标签方向，并只保留观察时点之前结束的分钟。观察时点需要有时区，不能从机器默认值推断。

```python
import pandas as pd


def completed_minute_index(timestamps_ms, observed_at, label_side):
    if label_side not in ("left", "right"):
        raise ValueError("必须先核实标签方向")
    raw = pd.Series(timestamps_ms)
    numeric = pd.to_numeric(raw, errors="raise")
    if numeric.isna().any() or ((numeric % 1) != 0).any():
        raise ValueError("需要整数毫秒")
    times = pd.DatetimeIndex(pd.to_datetime(numeric, unit="ms", utc=True)).tz_convert("Asia/Shanghai")
    if label_side == "left":
        times = times + pd.Timedelta(minutes=1)
    if times.hasnans or times.has_duplicates:
        raise ValueError("分钟缺失或重复")
    if not ((times.second == 0) & (times.microsecond == 0)).all():
        raise ValueError("时间未落在整分钟")
    observed = pd.Timestamp(observed_at)
    if observed.tzinfo is None:
        raise ValueError("观察时间必须有时区")
    observed = observed.tz_convert("Asia/Shanghai")
    return times[times <= observed].sort_values()


stamp = idx.as_unit("ms").asi8
completed = completed_minute_index(stamp,
    pd.Timestamp("2026-12-15 09:40", tz="Asia/Shanghai"), "right")
print("合成已完成分钟", len(completed))
```

这还不等于完整交易日验收。实际应按上午、下午分别建立期望网格，记录缺失、额外标签和停牌状态，再比较OHLC及量额。当前返回不足，不能根据最后一根存在就认定中间没有洞。

##### 6. 历史范围和账户限制要怎样写

向原生入口传`count`只是请求数量，不是承诺返回根数。也不应在没有具体服务依据时写固定分页参数、最大历史天数或套餐额度。需要分段时，保留参数与重叠区间，按真实主键去重并报告缺口；触及返回上限时明确无法证明覆盖完整。

验证可以从同一交易日的上午首段、午后首段和收盘尾段开始，分别检查标签、区间包含方式与未完成数据处理。样本通过以后再扩大日期和标的范围，仍不能把几段相同的结果外推成全部分钟覆盖一致。

##### 7. FAQ

**Q：1. 为什么1分钟和5分钟不能只比较同名时间？**

**A：** 同一标签可能代表不同窗口。先确认左右端与时区，再按区间比较；否则一边的结束时点可能被连接到另一边的开始时点。

**Q：2. 午休补齐为零量分钟会更方便吗？**

**A：** 方便不等于符合策略合同。补出的价格和量会改变均值、窗口数量及聚合边界。若策略明确需要日历网格，要把人工填充与真实观测分开标记。

**Q：3. 接口接受很早的start_date，就一定有相应历史吗？**

**A：** 接受参数不代表覆盖。旧实现可能先获取有限近期数据再切片，目标服务也可能受历史深度、权限与数量限制影响；应核实际返回与缺口。

##### 8. 小结

分钟数据首先描述时间区间，其次才是这一段的价格和量。迁移时把来源版本、标签、时区、交易时段、复权和完成状态一同验证，才不会让“同一列时间”制造虚假的对齐。本文仅提供静态核查与合成程序，没有新的历史覆盖或真实行情一致性结论。

##### 9. 参考

- [QuantDash原生SDK](https://pypi.org/project/quantdash/0.1.0/)
- [所核AKShare分钟分支](https://github.com/akfamily/akshare/blob/59d6666ce4c271f904b84667b2c8905f239b6e56/akshare/stock/quote/stock_hist_em.py)

---

## D组

### 第1篇 · 13:00

<!-- article:2026-12-16_1300_D_csdn -->
#### CSDN

来源：Sheet2 补充选题 idea.md A05（第316行）｜stock_zh_a_spot_em 请求失败，如何排查并迁移全市场快照？

标题：stock_zh_a_spot_em失败后：先定位故障，再验证原生快照的范围与字段

摘要：分层排查快照失败，用明确范围和时间合同核对原生quotes入口，合成自选不冒充全市场。

正文：

**一句话回答：** 先区分本地版本、网络超时、上游拒绝和限频，再选择获权的快照入口；QuantDash原生`quotes.get`支持指定标的或股票池查询，但日线兼容适配器不支持快照，也不能把自选股返回当作全市场验证。

##### 1. 先保存一次真实错误，别立刻反复请求

`stock_zh_a_spot_em`是快照场景，失败可能发生在环境导入、连接、响应状态或解析阶段。先记录实际库版本、发生时间和脱敏后的错误类型，再判断下一步。不要在未知原因时不断增大并发、切IP或循环重试；这可能放大限频，也不能修复已经变化的接口合同。

| 错误类别 | 核查方向 | 推荐动作 |
| --- | --- | --- |
| 名称/导入不存在 | 当前解释器、包版本、模块路径 | 本地修复，先不做网络重试 |
| 连接中断/超时 | 网络、上游状态、超时预算 | 确认允许后有限重试 |
| 401/403或明确拒绝 | 身份、权限、访问规则 | 停止该请求并保留真实原因 |
| 429 | 服务等待提示、全局调用频率 | 按要求等待，不绕过限制 |
| 空表/缺列 | 覆盖、日期、版本与返回合同 | 不当成有效的零匹配 |

函数名称更正后出现网络错误，是新的故障层级，不能继续把它称为同一个“函数不存在”。一次返回成功也只是请求层成功，快照还需要检查范围、时点与字段。

##### 2. 分清指定标的、股票池与日线兼容层

QuantDash原生SDK的`quotes.get`要求`symbols`与`universes`二选一。前者指定代码，后者给股票池标识，例如`universes=["CN_Stock"]`。两种查询都需要核对账号权限，不能依据示例默认推断免费权益或全市场覆盖。

固定版本的AKShare兼容模块只提供不复权历史日线，不包含`stock_zh_a_spot_em`、全市场快照、分钟或量额。若要迁移快照，应直接为原生SDK建立字段映射和验证，而不是把整个兼容模块当作AKShare的替身。

SDK 0.1.0快照包含`symbol/timestamp/last_price/prev_close/volume/amount`等字段，扩展字段展开为`ext.*`。不要假设一定有`change_rate`，可用最新价与昨收构造小数涨幅。成交量与金额的具体单位仍需按所用端点合同核实，字段名字本身不是证明。

##### 3. 建立可复用的快照检查函数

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

##### 4. 先用合成自选样本检查格式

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

##### 5. 真实入口不做静默切换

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

##### 6. FAQ

**Q：1. 原接口失败，换一个快照入口就能保证结果相同吗？**

**A：** 不能。应重新核实股票池、时点、字段与单位，再映射到筛选函数。同名最新价也可能来自不同时间，范围差异会改变结果数量。

**Q：2. 五只自选股查询通过，是否代表CN_Stock也可用？**

**A：** 只代表该次指定范围通过，不能推断股票池权限或覆盖。两种请求范围应分别记录，不能用自选结果冒充市场排名或比例。

**Q：3. 429后怎样避免反复失败？**

**A：** 先遵守响应中的等待规则并检查整项任务的请求预算。不要继续增加并发或绕访问限制；超过恢复预算后明确报告失败，保留已完成部分及缺项。

##### 7. 小结

故障排查应先定位层级，再明确是否需要替换快照入口。原生SDK与日线兼容层各有范围，真实快照也需要覆盖、时间和字段验收。把合成验证、指定标的验证和股票池验证分别记录，才能避免“请求有返回”被误写成“全市场已经迁移成功”。

##### 8. 参考

- [QuantDash原生SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [日线兼容层不支持的范围](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)

---

<!-- article:2026-12-16_1300_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第141行｜做量化选股到底需要什么数据？先理清需求，再选数据源

标题：选股数据怎么配：从日线、股票池到盘口和跨市场的需求清单

摘要：按日线、股票池、分钟盘口、跨市场和长期维护列出需求合同，保留日线批量、快照和深度三个验证任务。

正文：

**一句话回答：** 先把策略要计算的量列出来，再选择行情类型、时间频率、价格口径和取数方式；接口覆盖与长期可运行性需要分别验收，不能从一个成功的日线示例推断整套数据需求都已满足。

##### 1. 日线策略首先需要一份清楚的输入表

计算均线、MACD或RSI与研究盘中成交分布，使用的输入并不相同。选数据源时，先写“需要什么数据才能完成计算”，比先比较工具名称更有效。需求应包含股票范围、研究时点、更新频率、历史深度、必需字段和可接受的缺失情况。

| 研究任务 | 基础输入 | 需要进一步决定的口径 |
| --- | --- | --- |
| 收盘后的均线或动量筛选 | 日线日期及OHLC | 复权方式、窗口预热、交易日排序 |
| 放量或流动性筛选 | 成交量、成交额 | 股/手、元/千元、停牌及异常值 |
| 涨跌停相关观察 | 未复权价格与实际涨跌停边界 | 板块、ST、特殊上市阶段 |
| 历史回测 | 当时可知的价格与标的范围 | 公司行动、退市、幸存者偏差 |

前复权可以让价格序列更便于比较，但不能据此写成“所有回测都必须只使用前复权”。不同研究可能选择未复权价加分红处理，或固定锚点的调整序列；关键是策略和成交模拟使用一致的合同。成交额也不是OHLCV缩写中自动包含的字段，应当单独列出。

如果策略只消费日期和OHLC，一个明确限制在不复权历史日线的兼容入口可能够用；如果依赖成交量、快照或分钟频率，就必须确认这些能力存在，不能在缺字段时补零冒充。

##### 2. 全市场扫描增加的是覆盖与批处理问题

从几只自选股扩大到市场范围后，除了每只股票的K线，还需要回答“今天应该查询哪些股票”。手工代码列表容易失效，但服务端标的池也不能仅凭名称就认为覆盖完整。记录所请求的池、返回的唯一代码数、行情日期分布，以及停牌和新股是否有数据。

QuantDash原生SDK提供`quotes.get(universes="CN_Stock")`作为标的池查询入口，也提供`klines.batch`读取多标的K线。这是访问方式，不是账号权限或实时覆盖的保证。以下是一个少量指定标的的日线合同检查示例，先验证格式，再扩大请求范围：

```python
import pandas as pd
from quantdash import QuantDash

symbols = ["600519.SH", "000001.SZ"]
with QuantDash(timeout=15.0, max_retries=1) as qd:
    histories = qd.klines.batch(
        symbols, period="1d", count=250, adjust="forward",
        to_dataframe=True, max_workers=2, show_progress=False,
    )
for symbol in symbols:
    frame = histories.get(symbol)
    if frame is None or frame.empty:
        raise RuntimeError(f"缺少标的日线：{symbol}")
    required = {"timestamp", "open", "high", "low", "close", "volume"}
    if not required.issubset(frame.columns):
        raise ValueError("日线不满足研究字段合同")
    stamp = pd.to_numeric(frame["timestamp"], errors="raise")
    if stamp.isna().any() or stamp.duplicated().any():
        raise ValueError("时间戳缺失或重复")
    print(symbol, len(frame), "最后时间戳", stamp.max())
```

`count=250`是请求数量，不是承诺一定有250根有效K线。新上市、停牌、历史覆盖与账号权限都可能使结果不同。批量工具还可能拆分请求，因此要把并发、请求次数、重试和失败恢复纳入预算，而不是把“一个Python调用”当成“零循环、零错误处理”。

##### 3. 日内分析需要分钟线，盘口研究还要独立的深度数据

研究开盘区间、尾盘量能或日内VWAP，需要分钟K线或当日分时。分析买卖价差、挂单数量和盘口流动性，则需要深度快照。日线无法恢复分钟成交路径；五档挂单也不等于已经成交的逐笔交易。

| 数据类型 | 能观察什么 | 不能直接推断什么 |
| --- | --- | --- |
| 1分钟/5分钟K线 | 区间价格与成交量分布 | 区间内逐笔顺序、真实成交执行 |
| 当日分时 | 指定当日窗口走势 | 任意年份的历史分钟覆盖 |
| 五档盘口 | 时点上的买卖报价与挂单 | 订单一定成交、真实冲击成本 |
| 多标的批量 | 批量访问同类数据 | 不限频、无权限差异或同时刻快照 |

原生SDK的`depth.batch`可以查询多个代码的盘口，是否返回所需市场、档位和足够新鲜的时间戳仍要检查。下面仅检查访问与结构，不据此判断是否适合真实交易：

```python
from quantdash import QuantDash

symbols = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH"]
with QuantDash(timeout=15.0, max_retries=1) as qd:
    depths = qd.depth.batch(symbols)
for symbol in symbols:
    if symbol not in depths:
        raise RuntimeError("盘口返回标的缺失")
    depth = depths[symbol]
    keys = {"timestamp", "bid_prices", "bid_volumes", "ask_prices", "ask_volumes"}
    if not keys.issubset(depth):
        raise ValueError("盘口结构与需求不同")
    bid_count = len(depth["bid_prices"])
    ask_count = len(depth["ask_prices"])
    if bid_count != len(depth["bid_volumes"]) or ask_count != len(depth["ask_volumes"]):
        raise ValueError("盘口价格与数量长度不一致")
    print(symbol, "买卖档数", bid_count, ask_count, "时间", depth["timestamp"])
```

实际验收还应检查买卖价格顺序、非负数量、缺档、时间戳和单位。不能因为有五个位置就把零值占位当成五个有效档位，也不能在尚未核对数量单位前计算盘口金额。

##### 4. 跨市场与长期运行要增加工程合同

A股、港股、美股可以复用数据获取函数，但不同市场有不同的货币、交易日、时区、代码格式与盘前盘后定义。统一接口解决部分接入成本，不能消除这些差异。计算跨市场相关性时，应先说明日期对齐和缺失处理，不能按行号拼接。

长期定时执行还需要明确超时、有限重试、权限失败、服务端限频、重复运行与告警。把网络错误自动重试几次，只是失败处理的一部分；若目标日期缺数、返回一半标的或列单位改变，SDK可能并不知道研究合同已经被破坏。

将这些能力写成验收项：错误是否可区分、日志是否脱敏、批量返回是否完整、是否保留查询版本与参数、是否能定位失败标的。没有实际连续观测时，不写“永远不会被封”“部署后不用维护”或“保证稳定一年”。

##### 5. 用三个小任务评估现有工具

第一项是少量股票的历史日线：检查窗口、复权、排序、空结果和时间戳。第二项是指定范围的快照涨幅：检查最新价、昨收及快照时间。第三项是少量盘口：检查档位、价格数量与时点。三项都应先核权限，再按允许频率运行，不把请求成功理解为研究需求完全覆盖。

下面的快照涨幅示例只定义小数形式的收益变化，不依赖名为`change_rate`的列；昨收为零不能用一个随意的默认值替代：

```python
import pandas as pd
from quantdash import QuantDash

with QuantDash(timeout=15.0, max_retries=1) as qd:
    snapshot = qd.quotes.get(universes="CN_Stock", to_dataframe=True)
if snapshot.empty:
    raise RuntimeError("快照为空")
last = pd.to_numeric(snapshot["last_price"], errors="raise")
prev = pd.to_numeric(snapshot["prev_close"], errors="raise")
valid = last.notna() & prev.notna() & last.gt(0) & prev.gt(0)
valid &= ~last.isin([float("inf"), -float("inf")])
valid &= ~prev.isin([float("inf"), -float("inf")])
result = snapshot.loc[valid, ["symbol", "timestamp"]].copy()
result["change_fraction"] = last.loc[valid] / prev.loc[valid] - 1
print("快照行数", len(snapshot), "涨幅可计算行数", len(result))
print(result.head().to_string(index=False))
```

比较AKShare、efinance、Tushare或其他来源时，对每个具体端点建立同样的需求矩阵。不要把“没有某个统一入口”理解为“无法实现任务”，也不要把某份行情SDK样例当成财务报表、行业分类和历史成分接口的覆盖证明。文档、权限、服务条款和实测缺口应分别记录。

##### 6. 小结

数据选型可以从日线研究开始，随着任务扩大逐步增加股票池、批量、分钟、盘口和跨市场要求。选择依据是你的输入合同与维护预算，而不是全能标签。本文的代码是待自行验收的访问示例，没有新行情实测、性能排名或账号权益承诺；如果现有工具已满足同样合同，不需要为了换工具而迁移。

##### 7. 参考

- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---

### 第2篇 · 15:00

<!-- article:2026-12-16_1500_D_csdn -->
#### CSDN

来源：Sheet2 补充选题 idea.md A10（第341行）｜从 AKShare 切到 QuantDash，已有 SQLite 行情库如何增量更新？

标题：切换日线数据源时，SQLite怎样增量写入、对照和回滚

摘要：用内存合成SQLite示例保留数据身份、重叠对照、事务、幂等写入和原子检查点。

正文：

**一句话回答：** 先备份并在小样本库验证，将来源、标的、周期、时间和复权一起作为主键；新数据经过临时表与重叠区间检查后，在同一事务中写入和推进检查点，失败时两者一起回滚。

##### 1. 迁移不是改一个连接地址

旧库已经保存了日期和价格，换数据源后继续往后追加，看似最省事。但新旧字段、复权锚点、时区和历史修订可能不同。如果没有来源与口径标记，写入以后很难判断哪一段来自哪里，也无法解释重新计算的均线为何变化。

本文只处理明确的不复权历史日线OHLC。固定版本QuantDash兼容适配器可以提供日期、六位代码与这些价格列，但它不支持写SQLite，没有自动增量、批量迁移、前复权重建或断点恢复功能；这些都属于下面的应用层示例。

先复制小型样本库，并记录迁移前表结构、行数、最早/最晚时间及校验摘要。不要直接对唯一生产库试改。全文代码使用内存数据库和合成价格，不是已经完成真实数据库迁移的证明。

##### 2. 主键保留完整的数据身份

| 维度 | 为什么要保留 |
| --- | --- |
| 来源provider | 同日同标的可能有不同版本或口径 |
| 标的symbol | 使用完整证券身份，保留前导零与市场 |
| 周期period | 日线与分钟不能混在同一个时间键下 |
| 时间ts_ms | 明确毫秒与时区，不能混秒和毫秒 |
| 复权adjust | 不复权、前复权及锚点不能隐式混用 |

日线示例把交易日期转换为上海零点对应的UTC毫秒，作为应用自己的存储约定。这不声称每个上游日线时间戳都标在同一时刻；适配器先完成交易日解释，应用再将日期转为自己的键。

如果已有库使用其他时间约定，应先写显式映射并对照，不直接将旧整数乘1000后覆盖。前复权还可能随公司行动或锚点重算，不能永远只追加最后一天；本文的不复权示例也需要允许有证据的历史修订流程。

##### 3. 初始化样本库与严格输入校验

```python
import math
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo


def open_sample_database():
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.execute("""CREATE TABLE bars (
        provider TEXT NOT NULL, symbol TEXT NOT NULL, period TEXT NOT NULL,
        ts_ms INTEGER NOT NULL, adjust TEXT NOT NULL,
        open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
        PRIMARY KEY (provider, symbol, period, ts_ms, adjust)
    )""")
    db.execute("""CREATE TABLE checkpoint (
        provider TEXT NOT NULL, symbol TEXT NOT NULL, period TEXT NOT NULL,
        adjust TEXT NOT NULL, last_ts_ms INTEGER NOT NULL,
        PRIMARY KEY (provider, symbol, period, adjust)
    )""")
    db.execute("""CREATE TEMP TABLE stage (
        ts_ms INTEGER PRIMARY KEY, open REAL, high REAL, low REAL, close REAL
    )""")
    return db


def validated_rows(records):
    result, dates = [], set()
    for item in records:
        day = datetime.strptime(item["date"], "%Y-%m-%d").replace(tzinfo=ZoneInfo("Asia/Shanghai"))
        if day.date() >= datetime.now(ZoneInfo("Asia/Shanghai")).date():
            raise ValueError("本例仅写已结束日期")
        stamp = int(day.timestamp() * 1000)
        if stamp in dates:
            raise ValueError("输入交易日重复")
        dates.add(stamp)
        o, h, l, c = [float(item[k]) for k in ("open", "high", "low", "close")]
        if not all(math.isfinite(x) and x > 0 for x in (o, h, l, c)):
            raise ValueError("OHLC必须为有限正数")
        if not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError("OHLC价格关系错误")
        result.append((stamp, o, h, l, c))
    if not result:
        raise ValueError("没有待写记录，不推进检查点")
    return sorted(result)
```

这些检查不能代替交易所日历与证券停牌判断，但可以阻止重复日、无穷数和明显错误价格直接入库。缺量额不会被添加为零列，因为当前合同根本不提供这些字段。

##### 4. 临时表比较与事务写入

下面的函数先将这一批写入临时表，再与同口径参考来源的重叠日期比较。显式提供`reference_provider`时，必须至少有一个重叠点；如果没有，不能声称做过对照。容差是示例参数，实际应按价格精度与研究用途设定。

```python

def write_daily(db, provider, symbol, records, *, reference_provider=None, tolerance=1e-8):
    if not provider or not symbol or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("身份或容差不合法")
    rows = validated_rows(records)
    period, adjust = "1d", "none"
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("DELETE FROM stage")
        db.executemany("INSERT INTO stage VALUES (?, ?, ?, ?, ?)", rows)
        # 初始装载可无外部参考；目标自身和外部基线分别检查
        references = list(dict.fromkeys([provider] + ([reference_provider] if reference_provider else [])))
        checked_overlap = {}
        for reference in references:
            overlap = db.execute("""SELECT COUNT(*) FROM bars b JOIN stage s ON b.ts_ms=s.ts_ms
                WHERE b.provider=? AND b.symbol=? AND b.period=? AND b.adjust=?""",
                (reference, symbol, period, adjust)).fetchone()[0]
            checked_overlap[reference] = overlap
            if reference_provider == reference and overlap == 0:
                raise ValueError("缺少重叠区间，不能验证切换")
            differences = db.execute("""SELECT COUNT(*) FROM bars b JOIN stage s ON b.ts_ms=s.ts_ms
                WHERE b.provider=? AND b.symbol=? AND b.period=? AND b.adjust=?
                  AND (abs(b.open-s.open)>? OR abs(b.high-s.high)>?
                    OR abs(b.low-s.low)>? OR abs(b.close-s.close)>?)""",
                (reference, symbol, period, adjust, tolerance, tolerance, tolerance, tolerance)
            ).fetchone()[0]
            if differences:
                raise ValueError("重叠价格有差异，保留原库并人工复核")
        db.executemany("""INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(provider, symbol, period, ts_ms, adjust) DO UPDATE SET
              open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close""",
            [(provider, symbol, period, stamp, adjust, o, h, l, c) for stamp,o,h,l,c in rows])
        last = rows[-1][0]
        db.execute("""INSERT INTO checkpoint VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(provider, symbol, period, adjust) DO UPDATE SET
              last_ts_ms=max(checkpoint.last_ts_ms, excluded.last_ts_ms)""",
            (provider, symbol, period, adjust, last))
        db.execute("COMMIT")
        return {"written_input_rows": len(rows), "checked_overlap": checked_overlap,
                "checkpoint_ms": last}
    except Exception:
        db.execute("ROLLBACK")
        raise
```

这个示例把不一致作为停止条件，没有实现自动接受历史修订。如果服务有合理修订，应另存差异、版本和审批依据，再走明确的修订流程；不能在一次增量任务中悄悄覆盖后继续称“新旧完全相同”。

上例分别检查目标来源已有数据与外部参考：前者防止同来源历史被静默改写，后者核对迁移基线。两者都通过才进入写入。若确实需要接受修订，应走独立、留痕的修订流程，不通过关闭其中一层校验让批次继续。

##### 5. 重复执行、备份和回滚的合成演示

```python
import sqlite3

db = open_sample_database()
old = [
    {"date":"2026-07-01", "open":10.0, "high":10.5, "low":9.8, "close":10.2},
    {"date":"2026-07-02", "open":10.2, "high":10.8, "low":10.0, "close":10.5},
]
new = old[1:] + [
    {"date":"2026-07-03", "open":10.5, "high":11.0, "low":10.3, "close":10.7}]
write_daily(db, "synthetic-old", "000001.SZ", old)
backup = sqlite3.connect(":memory:")
db.backup(backup)  # 内存备份；真实库先按自己的备份/恢复流程验证

write_daily(db, "synthetic-new", "000001.SZ", new, reference_provider="synthetic-old")
count_once = db.execute("SELECT COUNT(*) FROM bars").fetchone()[0]
write_daily(db, "synthetic-new", "000001.SZ", new, reference_provider="synthetic-old")
assert db.execute("SELECT COUNT(*) FROM bars").fetchone()[0] == count_once

before = db.execute("SELECT * FROM checkpoint ORDER BY provider").fetchall()
bad = [dict(old[1], close=10.6)]  # 仍在高低价内，但与参考价格不同
try:
    write_daily(db, "synthetic-new", "000001.SZ", bad, reference_provider="synthetic-old")
except ValueError:
    pass
else:
    raise AssertionError("差异应该阻断写入")
assert db.execute("SELECT * FROM checkpoint ORDER BY provider").fetchall() == before
assert db.execute("SELECT COUNT(*) FROM bars").fetchone()[0] == count_once
print("合成库重复写未增加主键记录，差异批次未推进检查点")
backup.close()
db.close()
```

主键避免了同一来源、标的、周期、时间与复权的重复记录。检查点与数据处于同一个事务，差异抛错时都会回滚。这个本地构造展示控制流，不说明任何真实供应商价格一致，也不代表现有生产库已经备份或迁移。

##### 6. 增量不能永远从最后一天之后开始

每次只请求最后时间之后的数据，会失去检查重叠和发现历史修订的机会。可以明确设置回看窗口，读取末尾若干已结束交易日，对照已有数据再写入。窗口应依据修订规则、任务频率和历史范围，而不是随意固定为某个保证安全的天数。

若旧库前复权历史使用可变锚点，新增公司行动可能使更早价格变化；只比较最近几天无法证明全库仍在同一口径。更稳妥的设计是保存原始价、因子或不可变快照，并按清楚的重算规则管理版本。本例固定`adjust="none"`，没有提供前复权重建能力。

断点续传以最后一次**已提交**检查点为准。读取到文件、取到响应或写完临时表都不是进度完成；如果数据与检查点分开提交，崩溃可能留下“进度已前移但价格未写完”的缺口。

##### 7. FAQ

**Q：1. SQLite有主键，就能保证迁移无误吗？**

**A：** 主键只能约束身份重复，不能核实价格口径、日期语义与覆盖。来源或复权没有入键时，甚至可能把本来不同的数据互相覆盖。

**Q：2. 重叠价格不同，是否说明某个来源错误？**

**A：** 需要检查复权、时间、修订、精度和合同，再判断原因。示例选择停止并保留原库，不自动决定哪边正确，也不为让写入通过而放宽容差。

**Q：3. 日线适配器会替我维护SQLite检查点吗？**

**A：** 不会。固定版本仅负责有限范围日线合同，写库、增量窗口、事务、备份和恢复均属于应用层工作，需要单独实现和验收。

##### 8. 小结

可靠的增量迁移需要清楚主键、真实备份、临时表核查、重叠对照和原子检查点。把来源与口径保留下来，差异时停住，比无条件继续追加更容易恢复。合成库可以验证控制逻辑，真实历史完整性与复权修订仍须按自己的库和获权数据另行核查。

##### 9. 参考

- [固定日线适配器的数据边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
- [QuantDash SDK发布资料](https://pypi.org/project/quantdash/0.1.0/)

---

<!-- article:2026-12-16_1500_D_tencent-cloud -->
#### 腾讯云开发者社区

来源：腾讯云 第145行｜A股日线看不出方向？用 Python 多周期 K 线做共振选股，趋势一目了然

标题：日线、周线与月线一起分析：多周期评分和完整性检查的Python实现

摘要：保留三周期取数、单股解释、五项打分、加权排序、共振分组、动量和完整扫描，并修正窗口与未来信息问题。

正文：

**一句话回答：** 多周期分析可以把同一价格序列的短、中、长窗口并列描述，但必须使用已完成K线、足够的均线窗口和统一复权；共振评分是一套研究规则，不会自动提高胜率，也不能把缺数据算成震荡。

##### 1. 先说明三个周期分别表达什么

日线更快反映近期变化，周线将多个交易日聚合，月线覆盖更长时间。把它们一起看，可以帮助解释“短期反弹而较长窗口仍下行”等结构差异。但三个周期来自同一标的的价格，并不是三份相互独立的证据；窗口同时指向一个方向，也不能直接推断下一阶段价格一定继续。

| 周期 | 可以描述的变化 | 使用前需要检查 |
| --- | --- | --- |
| 日线`1d` | 较短交易窗口的价格与均线位置 | 当日是否收盘、历史是否满足窗口 |
| 周线`1w` | 跨交易周的聚合走势 | 本周是否完成、周标签和假日处理 |
| 月线`1M` | 较长窗口的价格位置 | 本月是否完成、上市年限与历史覆盖 |

这里的“多头”“空头”“震荡”都是下文规则对数值的分类标签，不是买入、卖出建议。大周期与小周期不一致时，也只表示规则描述不同，不能自动判断哪个一定正确。

最容易被忽略的问题是未完成K线。周二请求的周线可能包含本周截至当前的部分价格，月中请求的月线也可能正在变化。历史回测若直接使用最终周/月收盘，会把未来信息带回当时的日线判断。因此要先明确每个观察时点实际能知道哪根完整K线。

##### 2. 三个周期的取数入口相同，完成边界分别配置

QuantDash原生SDK支持`klines.get`和`klines.batch`，周期参数区分大小写：`1M`是月线，不能误写成分钟。示例统一使用`adjust="forward"`，但相同复权参数仍需核对锚点与历史修订规则，尤其是复现某个过去时点时。

安装示意只提供依赖，不包含账号注册或权益承诺：

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

下面使用`COMPLETE_THROUGH`表示依据交易日历和接口标签合同核实的完整周期截止日期。它应由真实观察时点确定：日线、周线、月线可以分别停在不同日期。不能把今天的日期直接复制给三个周期，也不能假设SDK会替应用过滤所有未完成周期。

```python
import os
import json
import pandas as pd
from quantdash import QuantDash

# 环境中提供经过交易日历/标签核对的映射，例如三个周期各自的已完成截止日期
COMPLETE_THROUGH = json.loads(os.environ["COMPLETE_THROUGH_JSON"])
if set(COMPLETE_THROUGH) != {"1d", "1w", "1M"}:
    raise ValueError("需要分别指定日、周、月完整周期边界")


def end_of_day_ms(day):
    end = pd.Timestamp(day, tz="Asia/Shanghai") + pd.Timedelta(days=1)
    return int(end.timestamp() * 1000) - 1


with QuantDash(timeout=15.0, max_retries=1) as qd:
    single = {
        period: qd.klines.get(
            "600519.SH", period=period, count=count, adjust="forward",
            end_time=end_of_day_ms(COMPLETE_THROUGH[period]), to_dataframe=True,
        )
        for period, count in [("1d", 250), ("1w", 100), ("1M", 36)]
    }
print({period: len(frame) for period, frame in single.items()})
```

请求36根月线并不保证存在36根。若上市时间不足或当前权限历史不够，应保留“数据不足”状态。既然规则称MA20，就需要20个有效周期；不能在仅有12根月线时用`rolling(min(20,len(frame)))`计算后仍显示MA20。

##### 3. 统一排序、数值和周期边界

这个预处理函数把时间戳转为上海时区日期，拒绝重复、非有限值和非正收盘。它按明确截止日期排除更晚标签，并要求最近返回标签属于该截止日所在的日、周或月。周期标签若由服务使用不同方式表达，应先修改合同与函数，不应仅为让代码继续运行就放松校验。

```python
import pandas as pd


def normalize_closed(frame, period, cutoff):
    if frame is None or frame.empty or not {"timestamp", "close"}.issubset(frame.columns):
        raise ValueError("K线为空或缺字段")
    if period not in ("1d", "1w", "1M"):
        raise ValueError("未定义的周期")
    f = frame[["timestamp", "close"]].copy()
    f["time"] = pd.to_datetime(f["timestamp"], unit="ms", utc=True).dt.tz_convert(
        "Asia/Shanghai").dt.tz_localize(None).dt.normalize()
    f["close"] = pd.to_numeric(f["close"], errors="raise")
    if f["time"].isna().any() or f["time"].duplicated().any():
        raise ValueError("周期标签缺失或重复")
    if f["close"].isna().any() or f["close"].le(0).any() or f["close"].isin(
        [float("inf"), -float("inf")]).any():
        raise ValueError("收盘价格无效")
    last_allowed = pd.Timestamp(cutoff).normalize()
    f = f.loc[f["time"] <= last_allowed].sort_values("time").reset_index(drop=True)
    if len(f) < 20:
        raise ValueError("不足20个有效周期，不能计算MA20")
    latest = f["time"].iloc[-1]
    if period == "1d":
        fresh = latest == last_allowed
    elif period == "1w":
        fresh = latest.to_period("W-SUN") == last_allowed.to_period("W-SUN")
    else:
        fresh = latest.to_period("M") == last_allowed.to_period("M")
    if not fresh:
        raise ValueError("最后一个周期与指定完整周期不同")
    return f
```

这个函数没有内置证券停牌日历或历史成分。若某只股票在目标周/月没有可用K线，应先说明研究是否允许跳过该周期，再设计相应规则。不能把“其他股票有本周K线”当作它也应该有；同时也不能悄悄把更早一周价格标成当前周。

对边界的核验不仅在本地过滤。请求使用的`end_time`与服务端区间含义、周/月标签方式也要一致。本文把它们作为运行前合同，不声称仅根据一列时间戳就可以完全识别所有未完成周期。

##### 4. 单标的先看各窗口的具体数值

用于解释的第一套打分保留价格相对MA5、MA10、MA20的位置，并额外考虑均线排列。三项价格比较各加1分，均线多头排列再加2分，空头排列减2分。这个解释分数范围是−2至5，不能与下一节的五条件−5至5评分混为同一指标。

```python

def explain_trend(frame, label):
    close = frame["close"]
    if len(close) < 20:
        raise ValueError("解释窗口不足")
    price = float(close.iloc[-1])
    ma5, ma10, ma20 = (float(close.tail(n).mean()) for n in (5, 10, 20))
    score, details = 0, []
    for n, ma in [(5, ma5), (10, ma10), (20, ma20)]:
        if price > ma:
            score += 1
            details.append(f"收盘高于MA{n}={ma:.4f}")
        elif price == ma:
            details.append(f"收盘等于MA{n}")
    if ma5 > ma10 > ma20:
        score += 2
        details.append("MA5>MA10>MA20")
    elif ma5 < ma10 < ma20:
        score -= 2
        details.append("MA5<MA10<MA20")
    state = "多头" if score >= 3 else "空头" if score <= -1 else "震荡"
    return {"周期": label, "收盘": price, "MA5": ma5, "MA10": ma10,
            "MA20": ma20, "解释分": score, "状态": state, "细节": "；".join(details)}


closed_single = {period: normalize_closed(frame, period, COMPLETE_THROUGH[period])
                 for period, frame in single.items()}
for period in ("1M", "1w", "1d"):
    print(explain_trend(closed_single[period], period))
```

先看数值和各项条件，有助于定位标签由什么产生。若两个周期状态不同，至少可以看出是价格位于哪条均线之上，以及均线排列是否一致。不要只输出一个绿色或红色标签，让读者误以为标签来自不可解释的预测模型。

##### 5. 批量研究采用五项对称评分

批量排序的第二套规则分别比较：收盘对MA5、MA10、MA20，MA5对MA10，MA10对MA20。大于记1、小于记−1、相等记0，合计范围−5至5。缺数据抛错并进入失败清单，不返回0；0仅表示有效数据下五项比较的综合结果。

```python

def compare_sign(a, b):
    return int(a > b) - int(a < b)


def trend_score(frame):
    close = frame["close"]
    if len(close) < 20:
        raise ValueError("五项评分窗口不足")
    price = float(close.iloc[-1])
    ma5, ma10, ma20 = (float(close.tail(n).mean()) for n in (5, 10, 20))
    return (compare_sign(price, ma5) + compare_sign(price, ma10)
            + compare_sign(price, ma20) + compare_sign(ma5, ma10)
            + compare_sign(ma10, ma20))


def classify(score):
    if score >= 3:
        return "多头"
    if score <= -3:
        return "空头"
    return "震荡"


def describe_resonance(day_state, week_state, month_state):
    if day_state == week_state == month_state == "多头":
        return "共振多头"
    if day_state == week_state == month_state == "空头":
        return "共振空头"
    if week_state == month_state == "多头":
        return "大周期多头、日线不同"
    return "方向不一致"
```

对比中如果把相等视为−1，横盘标的会被无条件推向负分。这里明确采用相等记0，并在复现时保持同样规则。价格的浮点近似若需要容差，也要先定义价格单位和容差阈值，不能在得到结果后随意改动。

综合分按照月线3、周线2、日线1的演示权重计算，范围−30至30。它只是人为选择的排序分数，不能称为预期收益或胜率。月线权重大也不代表较长周期天然更准确，验证时应比较不同权重和观察窗口。

##### 6. 批量取三个周期，并保留每个失败标的

股票池先去重，再分别请求日、周、月。保留示例中的日线60根、周线30根；月线请求36根以容纳MA20，不能再以12根月线替代完整均线。每个标的都要有结果或失败原因，不仅遍历返回字典中已有的键。

```python
import pandas as pd
from quantdash import QuantDash

STOCK_POOL = ["600519.SH", "000001.SZ", "300750.SZ", "002594.SZ", "601318.SH",
              "000858.SZ", "600036.SH", "000333.SZ", "601012.SH", "600276.SH",
              "600900.SH", "601398.SH", "600030.SH", "000651.SZ", "002415.SZ",
              "600887.SH", "601166.SH", "000568.SZ", "600809.SH", "002304.SZ",
              "601888.SH", "600809.SH", "300059.SZ", "002475.SZ", "000725.SZ",
              "601899.SH", "600031.SH", "002714.SZ", "600585.SH", "000002.SZ"]


def fetch_periods(symbols, cutoffs):
    symbols = list(dict.fromkeys(symbols))
    if not symbols:
        raise ValueError("股票池为空")
    data = {}
    with QuantDash(timeout=15.0, max_retries=1) as qd:
        for period, count in [("1d", 60), ("1w", 30), ("1M", 36)]:
            data[period] = qd.klines.batch(
                symbols, period=period, count=count, adjust="forward",
                end_time=end_of_day_ms(cutoffs[period]), to_dataframe=True,
                max_workers=2, show_progress=True,
            )
    return symbols, data


def score_pool(symbols, data, cutoffs):
    results, failed, valid_frames = [], [], {}
    for symbol in symbols:
        try:
            frames = {period: normalize_closed(data[period].get(symbol), period, cutoffs[period])
                      for period in ("1d", "1w", "1M")}
            ds, ws, ms = (trend_score(frames[period]) for period in ("1d", "1w", "1M"))
            dt, wt, mt = classify(ds), classify(ws), classify(ms)
            results.append({"代码": symbol, "月线": mt, "周线": wt, "日线": dt,
                            "月得分": ms, "周得分": ws, "日得分": ds,
                            "共振": describe_resonance(dt, wt, mt),
                            "综合分": ms * 3 + ws * 2 + ds})
            valid_frames[symbol] = frames
        except (ValueError, KeyError, TypeError) as exc:
            failed.append({"symbol": symbol, "error_type": type(exc).__name__})
    columns = ["代码", "月线", "周线", "日线", "月得分", "周得分", "日得分", "共振", "综合分"]
    result = pd.DataFrame(results, columns=columns).sort_values("综合分", ascending=False)
    return result, failed, valid_frames


symbols, period_data = fetch_periods(STOCK_POOL, COMPLETE_THROUGH)
ranking, failed, normalized = score_pool(symbols, period_data, COMPLETE_THROUGH)
print("请求标的", len(symbols), "有效标的", len(ranking), "失败标的", len(failed))
print(ranking.to_string(index=False))
```

示例列表包含一次重复代码，去重后不能继续把它称为30只独立标的。三次批量方法调用也不等于“30×3=90次HTTP请求”；实际请求由分块、并发、元数据访问及重试共同决定，时间需要真实记录。

运行中若整个批量请求失败，应保留请求错误并终止正常报告，而不是返回全零评分。账户是否可取到所需周/月历史，也必须在正式使用前确认；请求参数存在不代表所有证券都有相同历史深度。

##### 7. 分开查看共振、较长周期一致和反向状态

结果分组应使用统一的五项评分标签，不能把上一节解释分数混入。三周期多头、月周多头但日线不同、三周期空头是三个描述类别，而非自动执行动作。

```python
bull = ranking.loc[
    ranking["月线"].eq("多头") & ranking["周线"].eq("多头") & ranking["日线"].eq("多头")]
large_bull = ranking.loc[
    ranking["月线"].eq("多头") & ranking["周线"].eq("多头") & ranking["日线"].ne("多头")]
bear = ranking.loc[
    ranking["月线"].eq("空头") & ranking["周线"].eq("空头") & ranking["日线"].eq("空头")]
for name, group in [("三周期多头", bull), ("月周多头、日线不同", large_bull), ("三周期空头", bear)]:
    print(name, len(group))
    print(group[["代码", "月线", "周线", "日线", "综合分"]].to_string(index=False))
```

如果有效样本本身只有一小部分，分组数量也只代表这部分。报告应同时输出失败标的数量及原因，不用“没有共振标的”掩盖月线权限不足或价格数据未通过检查。

##### 8. 动量确认要数清楚间隔

N个周期的价格变化需要N+1个价格点。20日动量比较最后一个收盘与20个间隔之前的收盘，应使用`iloc[-21]`，而不是`iloc[-20]`；8周同理需要9根周线。缺失不能返回0，因为0有明确的“价格未变化”含义。

```python

def momentum(frame, intervals):
    if intervals < 1 or len(frame) < intervals + 1:
        raise ValueError("动量窗口不足")
    close = frame["close"]
    return float(close.iloc[-1] / close.iloc[-(intervals + 1)] - 1)


momentum_rows = []
for symbol in bull["代码"]:
    frames = normalized[symbol]
    momentum_rows.append({"代码": symbol,
        "20日动量": momentum(frames["1d"], 20),
        "8周动量": momentum(frames["1w"], 8)})
momentum_table = pd.DataFrame(momentum_rows, columns=["代码", "20日动量", "8周动量"])
if not momentum_table.empty:
    momentum_table = momentum_table.sort_values("20日动量", ascending=False)
print(momentum_table.to_string(index=False))
```

“按动量排序”需要真正调用排序，而不是只计算列后就把显示顺序称为排序。这里默认按20日动量降序，不把日动量和周动量未经说明相加。如果要设计新的综合排序，应单独定义权重和评估条件。

##### 9. 将流程保存为可复查的研究任务

把前面通用函数放入脚本，调用时将完整周期边界、样本池和库版本一同归档。下面封装取数、评分、CSV和失败报告。它不是在运行环境里实际创建计划任务，也不会触发交易。

```python
import json
from pathlib import Path


def resonance_scan(symbols, cutoffs, output="resonance-output"):
    requested, data = fetch_periods(symbols, cutoffs)
    ranking, failures, valid_frames = score_pool(requested, data, cutoffs)
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    ranking.to_csv(folder / "ranking.csv", index=False, encoding="utf-8-sig")
    report = {"requested": len(requested), "valid": len(ranking),
              "failures": failures, "complete_through": cutoffs,
              "score_contract": "five comparisons; ties=0; month/week/day weights=3/2/1",
              "adjust": "forward", "complete": not failures}
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    if failures:
        raise RuntimeError("存在缺数或无效标的，结果只能作为部分样本")
    return ranking, valid_frames
```

使用原生周/月入口可以减少自己聚合日线的代码，但并不免除周期含义验证。如果改用日线合成，则还需要逐组确定开高低收、成交量和成交额聚合、节假日、不完整首尾周期以及标签。两条路径都应检查，不存在只换一个参数就消除全部时间问题的结论。

##### 10. 怎样评估这套规则

这套方法可以帮助把窗口冲突显式表达出来，例如日线偏强、周线偏弱时，不把短窗口结论直接推广到较长窗口。但“过滤掉一些信号”并不等于收益更高，也可能减少样本、延迟识别或引入选择偏差。

| 研究状态 | 能描述什么 | 不能直接推出什么 |
| --- | --- | --- |
| 日线多头、周线空头 | 短长窗口分类不同 | 日线信号必然是假的 |
| 月周多头、日线空头 | 较长窗口与近期表现不同 | 应继续持有或立即买入 |
| 三周期多头 | 三组规则同时满足 | 未来必然延续、可靠性已提高 |
| 月线历史不足 | 无法完成既定MA20规则 | 标的属于震荡或中性 |

正式验证应冻结每个观察时点可获得的数据，逐步向前计算，加入真实交易约束、成本和样本外评估。周/月最终值如果在当时尚未形成，不能用于解释此前日线的决策。复权历史可能修订，也应记录快照和锚点，而不是只保留最终评分表。

本文没有执行新的市场扫描、回测或策略胜率测试，代码的静态可读性也不能替代数值复现。接口能力与当前账号可获得的数据范围分别核对；方法名相同并不证明所有市场或日期都具有相同覆盖。

##### 11. 小结

多周期研究需要先解决完整周期、窗口数量、缺失状态和时间顺序，再谈共振标签。保留单标的解释、五项评分、三类分组、动量排序与整批归档，可以让结果被逐项核对。所有标签和权重都属于明确的演示规则，适合研究比较，不应写成“趋势一目了然”或交易效果保证。

##### 12. 参考

- [QuantDash Python SDK](https://pypi.org/project/quantdash/0.1.0/)
- [Python SDK快速开始](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)

---
