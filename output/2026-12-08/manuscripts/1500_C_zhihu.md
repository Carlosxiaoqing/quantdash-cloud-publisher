# AkShare 总是空表，要不要直接换数据源？

**一句话回答：** 先确认空表是否真的来自故障，再决定是否换源；AkShare 的环境、版本、参数和上游访问都可能影响结果，QuantDash 可以作为交易型行情的另一种接口契约，但迁移前必须验证字段、单位与异常处理，宏观和财务等需求需要单独保留。

## 1. 先问一句：你看见的“失败”是哪一种

“没有这个属性”“找不到这列”和“返回零行”不是同一种错误。第一种可能是本地导错模块或版本不含该函数，第二种可能来自字段变化，第三种甚至可能是有效请求在那段时间确实没有记录。

AkShare 的一些功能依赖公开页面和第三方接口，上游调整或访问限制会传递到使用者，这种维护成本确实需要考虑。但把所有故障都归为“爬虫坏了，本地无能为力”，会错过解释器、同名文件和请求条件这些可以修复的原因。换成服务型 API 也不会消除网络故障、鉴权失败或配额限制。

判断是否迁移之前，最好先形成一个能复现的最小问题。下面按证据链展开，不假设当前某个接口正在故障，也不保证更换后永不空表。

## 2. 用几行信息判断是否需要升级

运行脚本的 Python 未必是终端默认的那个，项目中若恰好有 `akshare.py`，还可能导入自己的文件。检查信息应来自同一个运行环境：

```python
import sys
import akshare as ak
from importlib.metadata import version

print("解释器路径", sys.executable)
print("实际导入文件", ak.__file__)
print("安装版本", version("akshare"))
name_to_check = "stock_zh_a_hist"  # 替换为你实际报错的函数
print("目标函数可见", hasattr(ak, name_to_check))
```

如果模块路径不对，先消除命名冲突。如果函数不存在，再比较该版本的文档，确认是否改名、移除或迁移，而不是随意给函数名加一个后缀。确有新版修复时，可以在独立环境升级并重跑最小案例：

```bash
python -m pip show akshare
python -m pip install -U akshare
```

升级前后的版本应记录下来，成功后再固化到任务环境。否则，本地交互窗口能跑、定时任务仍报错的情况很难追踪。升级属于依赖变更，不是一个不需要复核的通用修复按钮。

## 3. 空表需要请求上下文，不能只截图零行

```python
import pandas as pd


def describe_result(result):
    if not isinstance(result, pd.DataFrame):
        raise TypeError("先核对返回类型，不能按DataFrame盲目处理")
    print("结果维度", result.shape)
    print("实际列名", list(result.columns))
    if result.empty:
        print("请核对代码、接口支持范围、日期和交易日")
    else:
        print("还需核验字段含义、数值单位及日期顺序")
```

代码和日期必须符合该函数约定，不能把其他接口的格式直接搬过来。先挑一个确定有交易的短区间测试；若它正常而目标区间为空，再研究覆盖范围。若已明确上游限频，应减少请求并按照允许的等待时间退避，设置最大次数，避免自动重试变成持续施压。

User-Agent 也应通过函数公开支持的设置处理。给不接收它的函数硬塞参数，只会制造另一个错误。这里讨论的是遵守服务规则的诊断，不是规避访问控制。保存证据时，只需版本、脱敏参数、异常类别、列名和 shape，不应复制完整凭证或请求头。

## 4. 决定换源时，先画清业务边界

| 你需要检查的维度 | AkShare 这边要做什么 | 接入 QuantDash 时要做什么 |
| --- | --- | --- |
| 接口变动 | 对照具体函数及其上游维护情况 | 对照 SDK 契约、版本和服务状态 |
| 字段 | 逐函数确认实际列和含义 | 校验英文行情字段是否齐全 |
| 空结果 | 分辨无记录与异常 | 同样保留空结果分支与诊断信息 |
| 错误 | 查看实际异常，不统一猜原因 | 按鉴权、参数、限频等类型分流 |
| 证券代码 | 某些接口不用市场后缀 | 本例需 `600519.SH` 一类带后缀代码 |
| 非行情需求 | 宏观、行业、财务等继续维护 | 不因引入行情 SDK 就假定全部覆盖 |

日线、快照、盘口和元数据属于本次讨论的交易型数据。宏观指标、另类数据、行业、资金流、财务三大表或龙虎榜等依赖，应留在经过验证的原有链路，或另做替代方案验收。不能仅为了把工具数量从两个变成一个，就删掉真实需求。

统一字段与异常类型的价值在于让业务逻辑更容易维护。它并不证明任何服务完全不受外部依赖、版本和网络影响；没有实际证据，也不能断言其上游实现或服务可用率。

## 5. 迁移一条日线链路，验证成本到底在哪里

先从一只股票开始，固定250根前复权日线，不同时改变标的、复权与计算逻辑。环境中的 Key 由运行时读取，示例不会打印凭证。

```bash
python -m pip install quantdash pandas
export QUANTDASH_API_KEY='your-api-key'
```

```python
from quantdash import QuantDash, AuthenticationError, BadRequestError, RateLimitError


def safe_error(category, error):
    print(category,
          "code", getattr(error, "code", None),
          "status_code", getattr(error, "status_code", None))


def one_symbol(client):
    try:
        prices = client.klines.get(
            "600519.SH", period="1d", count=250,
            adjust="forward", to_dataframe=True,
        )
        if prices is None or prices.empty:
            print("无日线记录：继续核对标的和覆盖区间")
            return None
        required = {"trade_date", "open", "high", "low", "close", "volume", "amount"}
        if not required.issubset(prices.columns):
            raise ValueError("返回结果没有满足日线字段契约")
        print("返回行列", prices.shape)
        print("返回字段", list(prices.columns))
        return prices
    except AuthenticationError as error:
        safe_error("凭证校验失败，应停止并检查配置", error)
    except BadRequestError as error:
        safe_error("请求参数不符合要求，不盲目重试", error)
    except RateLimitError as error:
        safe_error("调用受限，应等待并降低频率", error)
    return None


if __name__ == "__main__":
    one_symbol(QuantDash())
```

如需显式初始化，SDK 也支持 `QuantDash(api_key="your-api-key")` 这样的参数形式；占位符不是实际凭证，真实配置应避免写入代码和版本库。代码中的异常类别及 `code/status_code` 比解析一整段错误字符串更适合分流。401通常指向鉴权、429通常指向限频，具体仍按实际返回判断。

这不是覆盖所有故障的统一包装器。网络中断或未列出的服务异常会继续向上报告，需要任务入口单独处理，不能捕获后悄悄宣告成功。完整异常文本可能含请求上下文，因此示例只输出必要结构化信息。

## 6. 字段对齐之后，还要对齐价格的含义

`600519` 到 `600519.SH` 不能代表所有证券代码都能机械加 `.SH`；沪、深、北分别使用 `.SH/.SZ/.BJ`，映射时应验证证券身份，不能只凭字符串前缀猜测。列名换成英文之后，成交量是股还是手、成交额是什么货币单位、时间属于哪个时区，仍需要逐项核对。

不同源的复权锚点和公司行动处理可能不同，逐值不一致不一定代表哪一方出错。研究中更重要的是保留请求参数、数据获取时间、SDK版本和价格口径，在同一段计算里保持自洽。切换数据源后，应重新跑一小段已知样本与下游检查，防止缓存把两种口径混到一起。

这里的代码没有在当前环境取数，不能据此宣布迁移已成功。实际验收至少包括空结果、鉴权失败、参数失败、限频和正常结果五条路径，然后才适合扩大标的与请求规模。

## 7. 常见问题 FAQ

**Q：1. 报 `has no attribute` 是否只能等库更新？**

**A：** 先确认导入模块、版本和函数名称。有些问题来自自己的文件命名或环境，有些确实需要依赖更新或适配上游；没有定位之前，不宜直接归因。

**Q：2. 空 DataFrame 是不是被限流了？**

**A：** 只是候选原因之一。检查有效交易日、代码形式、接口覆盖与字段，必要时做受控重试。别的数据接口也可能返回空表，应把“无记录”和“调用错误”分别表达。

**Q：3. 能不能完全不用 AkShare？**

**A：** 是否能替代取决于完整需求清单。本文只讨论交易行情契约，不能覆盖你可能依赖的宏观、财务和其他特色数据；保留分工比遗漏需求更稳妥。

**Q：4. 迁移主要就是改一个包名吗？**

**A：** 包名和调用只是开头，还包括证券映射、错误分流、价格复权、单位、时间和下游结果验证。先把一只股票的链路迁好，比一次改完所有脚本更容易找出问题。

## 8. 小结

是否换源应由故障证据和业务需要决定。先定位现有问题，再用清楚的数据契约评估替代方案，才能知道维护成本真正下降在哪里，以及哪些风险仍然需要自己处理。

## 9. 参考

- QuantDash Python SDK 文档：https://docs.quantdash.net/zh-Hans/sdk/python-quickstart
