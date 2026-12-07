# AkShare 报错或返回空表：从环境定位到行情接口迁移

**一句话回答：** 先分清导入环境、函数版本、参数区间、上游变更和限流，再处理 AkShare 的异常或空 DataFrame；若需要迁移交易型行情，可用 QuantDash 的统一字段和类型化异常建立新契约，但不能把换接口视为消除故障，也不能据此替代宏观、财务等全部数据。

## 1. 不要根据一个 AttributeError 就认定上游坏了

AkShare 的不少函数依赖公开网页或第三方接口。页面结构调整、返回格式变化、访问限制，确实可能导致解析失败、字段变化和空结果。不过 `module ... has no attribute ...` 通常先提示当前导入的模块没有那个属性：本地文件重名、解释器装错环境、版本不一致、接口改名或移除都值得排查。

`KeyError` 则常与列名不符有关；空表只说明返回结果没有行，不能单凭这一点确认被限流。日期没有覆盖交易日、标的代码不适用、接口本身不提供所需区间，也会得到空结果。先保存必要诊断信息，再判断属于本地可修的问题、库版本问题，还是需要等待上游恢复的问题。

本文按排查、判断、迁移、验收的顺序给出完整路径。没有对当前任何 AkShare 接口发起测试，也没有对其他服务作可用性保证。

## 2. 先确认运行的究竟是哪一个模块

在正在运行任务的同一个解释器中执行以下检查，输出模块位置和版本，不打印环境变量或凭证。

```python
import sys
from importlib.metadata import version
import akshare as ak

print("Python", sys.executable)
print("AkShare文件", ak.__file__)
print("AkShare版本", version("akshare"))
# 将这个名称换成报错代码实际调用的函数名
function_name = "stock_zh_a_hist"
print("函数存在", hasattr(ak, function_name))
```

如果路径指向项目里的 `akshare.py` 或同名目录，先处理模块遮蔽；如果系统有多个虚拟环境，应确认安装位置与 `sys.executable` 一致。函数是否更名、参数是否变化，以当前版本文档为准，不要仅凭旧博客把新名字猜出来。

需要升级时，在隔离环境中进行并记录升级前后版本，先验证最小请求，再更新正式任务的依赖锁定。

```bash
python -m pip show akshare
python -m pip install -U akshare
```

升级可能修复已知解析问题，也可能引入兼容变化。没有证据时，不应把“升级一下”写成必定成功的结论。

## 3. 空 DataFrame 要连同请求条件一起核对

```python
import pandas as pd


def inspect_frame(df):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("预期DataFrame，请先检查接口返回类型")
    print("shape", df.shape)
    print("columns", list(df.columns))
    if df.empty:
        print("没有记录：核对标的、日期范围、交易日和接口约束")
    else:
        print("先检查列名、类型、日期顺序与单位，不直接进入回测")
```

先用一只确认存在的标的和一个包含交易日的短区间复现，再与文档中的参数要求比较。只记录脱敏后的参数与异常类别，不把完整请求头、Cookie 或含密钥的 URL 粘贴进日志。

如果确认是临时网络问题或上游限频，应降低并发，遵守服务允许的频率和明确返回的等待时间，采取有上限的退避。不要把所有空表都立刻重试，也不要循环升级、重复请求同一非法参数。User-Agent 只能在函数公开支持的参数或合法配置中设置，不能向不支持的函数随意添加一个参数，更不能将其当作绕过访问控制的办法。

## 4. 哪些部分可以迁移，哪些应保留

| 维度 | AkShare 使用时的关注点 | QuantDash 接入时的关注点 |
| --- | --- | --- |
| 数据入口 | 不同函数依赖不同公开页面或接口 | 按 SDK 文档使用提供的行情接口 |
| 变更影响 | 上游变化可能传递到解析和字段 | 仍须处理服务、网络、版本和接口变更 |
| 返回字段 | 具体函数的中文或其他列名需核对 | 行情契约使用 `open/high/low/close/volume/amount` 等英文列 |
| 异常处理 | 根据实际异常和返回结果诊断 | 可按鉴权、参数、限频等类型分别处理 |
| 标的格式 | 部分函数用无后缀代码，不能一概而论 | 示例用 `600519.SH`，沪深北分别 `.SH/.SZ/.BJ` |
| 非行情数据 | 宏观、另类、行业、财务等按相应接口使用 | 本文迁移范围不包含这些数据的替代承诺 |

更换数据契约能让业务代码更集中地适配字段与错误，不等于服务从此没有空结果。也不能仅根据本文断言某个服务所有数据的上游实现、覆盖范围或可用率。应以当前文档和实际权限验证需要的接口。

宏观、行业、资金流、财务三大表、龙虎榜等依赖，不能因为行情迁移就删掉。合理做法是保留它们已有的取数路径，给日线、快照、盘口、元数据等交易型需求单独评估迁移成本。

## 5. QuantDash 日线与类型化异常处理

以下示例保留250根前复权日线、代码后缀和空结果分支。凭证从环境读取；也可以通过 SDK 支持的 `api_key="your-api-key"` 参数传入占位值对应的运行时配置，但真实值不能硬编码进仓库。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import (
    QuantDash, AuthenticationError, BadRequestError, RateLimitError,
)


def report_error(kind, exc):
    # 仅记录分类与结构化代码，不输出整个异常或请求上下文
    print(kind, "code", getattr(exc, "code", None),
          "status_code", getattr(exc, "status_code", None))


def load_daily(client, symbol="600519.SH"):
    try:
        df = client.klines.get(
            symbol, period="1d", count=250,
            adjust="forward", to_dataframe=True,
        )
        if df is None or df.empty:
            print("该标的或返回范围内没有日线记录，需要核对请求条件")
            return None
        required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
        missing = required.difference(df.columns)
        if missing:
            raise ValueError("行情字段缺失：" + ",".join(sorted(missing)))
        print("shape", df.shape, "columns", list(df.columns))
        return df
    except AuthenticationError as exc:
        report_error("鉴权失败：检查凭证配置，不自动重试", exc)
    except BadRequestError as exc:
        report_error("参数不合法：核对标的、周期与请求范围", exc)
    except RateLimitError as exc:
        report_error("达到请求限制：暂停并按服务规则退避", exc)
    return None


if __name__ == "__main__":
    load_daily(QuantDash())
```

鉴权常关联401，限频常关联429；应依据实际异常类型和结构化字段判断，而不是依赖一段报错字符串。示例只覆盖所列异常，网络故障、服务端异常和未知错误仍需在任务边界记录并停止或按明确策略处理，不能被统一吞掉后返回“成功”。空结果也没有被伪装成全零价格。

## 6. 迁移验收比改列名更重要

逐项核对证券身份、日期覆盖、时区、缺失记录、OHLC单位、成交量与成交额单位，以及复权口径。股票后缀应通过可靠的标的映射或元数据确认，不能只看一位数字批量猜市场。不同源前复权锚点和事件处理可能导致数值不同，迁移目标是同源自洽和可追溯，不是强制逐值相等。

建议保留一小段脱敏样本与请求参数，记录所用 SDK 版本及获取时间。下游回测、缓存和报表必须明确切换日，避免前半段用一种口径、后半段混入另一种。字段通过检查后，还应验证数值范围及交易时序，不能把统一英文列等同于研究结果正确。

## 7. 常见问题 FAQ

**Q：1. `has no attribute` 一定是我写错了吗？**

**A：** 不一定。先看模块导入路径、解释器与版本，再查函数是否更名或移除；上游变更也可能引起相关适配调整。完成定位后才决定改代码、升级还是等待修复。

**Q：2. 为什么会反复得到空表？**

**A：** 有效但无记录的区间、参数不适用、上游异常和访问限制都可能造成空结果。保留请求条件与 shape，按最小案例验证。换成其他 API 后仍需检查 `.empty`，不能把服务形式当作有数据的保证。

**Q：3. 能否把 AkShare 整体替换掉？**

**A：** 不应这样迁移。先划出行情需求，宏观、另类、财务等功能继续按各自的数据契约维护，除非另有经过验证的等价数据源。

**Q：4. 改成另一套行情接口的工作量大吗？**

**A：** 调用代码可能很短，但完整成本包括代码映射、英文列、异常分支、单位和复权、缓存以及下游验收。先迁移一条最小日线链路，通过后逐步扩大范围更可靠。

## 8. 小结

处理报错的关键是形成证据：当前环境导入了什么、请求了什么、实际返回了什么。需要迁移时，再把接口、字段和错误写成明确契约，保留不属于迁移范围的数据，而不是用“商业 API”四个字代替故障分析。

## 9. 参考

- QuantDash Python SDK：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
