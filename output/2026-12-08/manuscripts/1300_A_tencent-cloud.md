# QuantDash Python SDK 安装与鉴权：从环境检查到第一条行情

**一句话回答：** 基本路径是安装 `quantdash`，在实际运行 Python 的环境中设置 `QUANTDASH_API_KEY`，再用 `QuantDash()` 发出一个小范围请求。排查时把包安装、凭据鉴权、数据权限和网络连接分开检查，不把所有失败都归结为“SDK 没装好”。

## 1. 安装成功与请求成功是不同环节

有时终端显示安装完成，Notebook 仍然无法导入；也有时能够导入，却在请求时返回 401。前者可能是解释器或依赖环境不一致，后者才需要重点检查凭据。还有一种情况是小范围查询正常，某个整池或批量能力不可用，那应核对权限范围，而不是反复重装包。

本文围绕四步展开：确认安装环境、配置凭据、发出最小请求、按错误类型排查。所有代码都是示例，没有在这里执行联网调用，也不以代码中出现某个接口就推定账号已经拥有对应权限。

密钥应只进入请求程序的运行环境，不进入源码、聊天、截图或完整异常转储。环境变量可以减少源码中的明文配置，但仍需要配合日志控制和环境访问权限，不能据此宣称绝对安全。

## 2. 用同一个解释器安装并检查版本

命令行可以采用：

```bash
python -m pip install quantdash
python -m pip install pandas
```

使用 uv 管理项目时，对应依赖声明为：

```bash
uv add quantdash pandas
```

选择与项目一致的一种管理方式即可，不需要为了完成安装把两套命令都执行一次。使用 `python -m pip` 的目的，是减少 pip 与目标解释器不一致的机会；虚拟环境、Notebook 内核和任务执行环境仍需核对。

可以通过标准库读取实际安装的分发版本，而不是照抄某个历史版本号：

```python
import sys
from importlib.metadata import version
import quantdash

print(sys.executable)
print(version("quantdash"))
```

能够导入，只证明当前解释器找到相应模块；版本输出也只是本机安装信息，不证明网络可达或密钥有效。历史文章里的其他包版本号不能直接迁移成 QuantDash 的版本声明。

## 3. 把凭据送入实际运行环境

Linux 或 macOS 的 shell 中可以设置：

```bash
export QUANTDASH_API_KEY="your-api-key"
```

占位值需要由使用者在自己的运行环境中配置，不要把真实值写入公开命令记录。终端里设置了变量，也不意味着已经运行的 Notebook、容器或后台任务自动继承；需要确认变量进入了最终执行 Python 的进程。

默认构造方式为：

```python
from quantdash import QuantDash

qd = QuantDash()
```

本地项目需要使用 `.env` 时，可以明确加载，且将文件加入版本控制忽略规则：

```bash
python -m pip install python-dotenv
```

```python
from dotenv import load_dotenv
from quantdash import QuantDash

load_dotenv(override=False)
qd = QuantDash()
```

`override=False` 表示 python-dotenv 不覆盖已经存在的环境变量。这是此加载步骤的行为，不应被扩写成未经核实的 SDK 全部配置优先级。

显式传参也可以表达相同来源，但不要把真实值写死：

```python
import os
from quantdash import QuantDash

qd = QuantDash(api_key=os.environ["QUANTDASH_API_KEY"])
```

| 凭据提供方式 | 典型路径 | 应注意什么 |
| --- | --- | --- |
| 环境变量 | 设置变量后调用 `QuantDash()` | 要进入真正运行程序的进程 |
| `.env` | 加载到环境后再构造客户端 | 文件不提交，明确覆盖行为 |
| 显式参数 | `api_key=` 接收运行时配置 | 不将真实密钥变成源码常量 |

开发、测试与生产环境应分别管理自己的凭据。检查变量时可以确认是否存在，不应通过打印完整内容来“证明配置成功”。

## 4. 用一个小范围请求检查整条链路

先请求 `600519.SH` 的 5 根前复权日线，减少初次排查涉及的数据规模：

```python
bars = qd.klines.get(
    "600519.SH", period="1d", count=5,
    adjust="forward", to_dataframe=True,
)
print(bars[["trade_date", "open", "close"]].to_string(index=False))
```

成功收到符合预期的结果，说明这一请求使用的导入、连接、鉴权和访问路径可以工作；它不能证明其他市场、其他历史范围或整池接口也已获准。返回为空时，还应核对证券代码、覆盖和请求参数，不能只看“没有抛异常”。

如需分别核对快照和证券基本信息，可以使用各自的小请求：

```python
quotes = qd.quotes.get(
    symbols=["600519.SH"], to_dataframe=True,
)
instrument = qd.instruments.get("600519.SH")
print(quotes[["symbol", "last_price"]].to_dict("records"))
print(instrument["name"])
```

这些接口承担不同的数据任务。日线结果、最新快照和证券元数据不是同一张表，也不应以某一项成功来替其他能力作权限保证。

## 5. 按错误所在层次排查

最小异常检查可以先记录类别，避免未经审查把整个异常字符串连同认证信息输出：

```python
try:
    data = qd.klines.get("600519.SH", count=5, to_dataframe=True)
    print("返回记录数:", len(data))
except Exception as error:
    print("请求失败类型:", type(error).__name__)
```

实际工程中可以在受控日志中保留经过脱敏的错误码、请求标识和必要上下文。这里没有覆盖所有 SDK 异常类型，也不把一个通用 `except` 当成完整容错方案。

| 现象 | 优先核查方向 | 处理重点 |
| --- | --- | --- |
| 未设置 Key、401 | 环境变量未进入进程，或凭据无效 | 检查配置来源与有效性，不打印值 |
| `PermissionError`、权限不足 | 账号的数据范围或能力授权 | 核对具体接口，不直接推断全部能力不可用 |
| 429、限频 | 调用节奏与预算 | 按实际限制退避，避免层层重试放大请求 |
| 连接超时 | 网络、代理、服务响应 | 判断发生位置，再采用有上限的重试 |
| DataFrame 缺依赖 | 当前解释器没有 pandas | 在同一环境按需安装依赖 |

如果当前 SDK 有内置重试，应核对实际版本及配置，再决定业务层是否重试。不能凭历史描述假定所有版本都会自动退避，也不能把权限拒绝当成临时网络错误不断尝试。

## 6. 调试时保留小输入，运行时隔离环境

配置问题未解决前，先固定证券、数量和接口，不要一边改 Key、一边改市场、一边增加批量范围。一次只核查一个层次，才能知道哪项修改解决了问题。

需要重复分析同一份已取得的数据时，可以使用本地缓存减少重复请求；缓存并不会增加访问权限。凭据或数据授权发生变化时，也不能只因为磁盘上还留着旧文件就认为仍可继续使用。

`.env`、容器配置、任务运行配置和 Notebook 内核各有生命周期。更新一个地方之后，应该确认目标进程重新加载配置，不能依赖另一个终端窗口中的状态。环境隔离同时有助于避免开发请求误用生产凭据。

## 7. FAQ

**Q：1. 包名、安装命令和导入名称分别是什么？**

**A：** 包名为 `quantdash`，可以用 `python -m pip install quantdash` 或项目中的 `uv add quantdash`。客户端导入方式是 `from quantdash import QuantDash`，版本应读取当前安装信息。

**Q：2. 一定只能通过环境变量提供 Key 吗？**

**A：** 也可以使用 `api_key=` 显式参数，但参数值应来自运行时配置。不要把真实密钥写进源码；`.env` 需要明确加载并排除版本控制。

**Q：3. 怎样判断鉴权链路已经可以工作？**

**A：** 对明确的小范围请求，成功取得与参数相符的数据是一项实际证据。还要检查是否为空以及字段是否合理，不把一次日线成功扩展为所有接口和市场都可用。

**Q：4. `PermissionError` 应如何处理？**

**A：** 先确认具体能力的授权范围和参数。有些小范围接口可用，并不意味着全市场或批量权限相同；依据实际账号与官方说明处理，不用反复重试或猜测套餐。

**Q：5. 数据使用条件是否由安装 SDK 决定？**

**A：** 安装只解决客户端依赖。历史覆盖、数量、批量和实时能力仍取决于有效凭据的当前授权及接口说明，不能由示例承诺免费额度或固定套餐。

## 8. 小结

让第一条请求成功，需要把解释器、依赖、配置和访问路径串起来。先装到正确环境，再安全提供凭据，用小请求核对结果，最后按错误类别处理。安装、鉴权与权限分开检查，比反复改代码或输出密钥更容易定位问题。

## 9. 参考

[Python SDK 文档](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
