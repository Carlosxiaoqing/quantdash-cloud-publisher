# AKShare找不到stock_zh_a_hist：先定位接口更名，再判断是否需要换源

**一句话回答：** `stock_zh_a_hist`不存在时先核对解释器、导入路径与AKShare版本；1.20.46已将它更名为`stock_zh_a_hist_em`，这类本地名称错误不等于行情服务失效，也不应先做网络重试。

## 1. AttributeError发生在哪一层

从旧教程复制代码后，`ak.stock_zh_a_hist(...)`可能立即抛出`AttributeError`。这一步通常尚未发送行情请求：Python先在已导入模块里查找属性，找到函数以后才会进入取数逻辑。因此“函数不存在”“连接超时”“账号无权限”是三个不同的问题，处理顺序不能颠倒。

AKShare更新记录明确说明，1.20.46给一批行情函数补上数据源后缀，日线入口由`stock_zh_a_hist`改为`stock_zh_a_hist_em`。后续版本对旧名可能给出更具体的提示，但不表示会透明转发到新函数。不要依赖旧名在所有安装版本里继续有效。

## 2. 先看实际运行的是哪个环境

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

## 3. 名称更正后再检查请求合同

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

## 4. 不同错误应走不同的下一步

| 现象 | 先核对 | 此时不该做什么 |
| --- | --- | --- |
| 属性或导入名称不存在 | 版本、更名记录、模块路径 | 高频重试HTTP或立刻换数据源 |
| 网络超时、连接中断 | 网络、上游状态、允许频率 | 把暂时故障当成本地函数缺失 |
| 认证/权限拒绝 | 当前账号、接口与标的权限 | 通过改IP或增加并发绕过限制 |
| 有数据但指标不一致 | 日期、单位、复权、字段和排序 | 仅比较一行收盘就宣布完全兼容 |
| 空表 | 日期区间、交易日、覆盖与错误 | 直接解释成策略没有匹配 |

如果更名修正后请求正常，原问题就已经解决。是否更换来源应根据长期维护、数据范围和接口合同另行评估，不应把修复一个方法名扩大成整套系统迁移。

## 5. 评估第二来源时，先圈出可迁移范围

QuantDash的固定版本AKShare兼容适配器提供`stock_zh_a_hist_em`，并让`stock_zh_a_hist`指向同一个适配函数。这是**该适配器自己的兼容选择**，不是AKShare所有版本都保留旧名的证据。

它仅支持已结束的A股不复权历史日线，输出日期、六位代码和OHLC，要求显式起止日期，并限制单次自然日跨度。它不支持快照、分钟线、复权、成交量/额，也没有自动重试或备用源。已有脚本如果依赖这些能力，不能简单把整个`import akshare as ak`换成兼容模块。

迁移前列出真正消费的列、函数、周期和价格口径。只改满足合同的日线取数点，其他AKShare调用先保持独立；用同一历史范围逐日对齐，再比较OHLC和均线。某个样本通过不代表整个市场或全部账号权限都通过。

## 6. FAQ

**Q：1. 报错提示了新名称，是否说明旧名还能自动调用？**

**A：** 不一定。提示可以只是帮助定位更名，实际旧名仍抛出异常。以当前模块提供的可调用对象和对应版本更新记录为准，显式修改调用点更容易复查。

**Q：2. 更新AKShare以后还是报同样错误怎么办？**

**A：** 先重新检查`sys.executable`与`ak.__file__`，确认运行环境确实更新并且没有同名文件遮蔽。交互环境可能还持有已导入模块，重新启动对应内核后再验证，不能只看安装命令执行成功。

**Q：3. 兼容适配器的旧别名可用，能否直接替换整个库？**

**A：** 不能据此推断。该版本只覆盖指定的不复权日线合同；快照、分钟、成交量和其他AKShare数据需要分别处理。未知字段不补零，缺权限不当作空行情，验证范围也不外推。

## 7. 小结

先判断错误发生在本地查找、网络请求还是数据解析阶段，再做对应修复。接口更名通常是一个可定位的兼容问题；真正的来源迁移应建立在明确的列、日期和能力清单上。把这两件事分开，能避免为解决一个名称错误而引入更大的语义变化。

## 8. 参考

- [AKShare更新记录](https://github.com/akfamily/akshare/blob/main/docs/changelog.md)
- [固定版本日线适配器支持边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md)
