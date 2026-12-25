# VS Code 能查行情，Jupyter 却找不到 quantdash：从内核路径开始排查

**一句话回答：** 在脚本和 notebook 各打印一次解释器路径、发行版版本及模块来源，先解决环境错位，再分别检查密钥继承和行情网络。

## 1. 看到 ModuleNotFoundError 时先别换密钥

编辑器状态栏选中的解释器、集成终端激活的虚拟环境、笔记本实际运行的内核可能是三个进程。终端里 pip 显示安装成功，只说明那个安装命令找到了包。内核在 import 阶段停止时，业务请求甚至还没有发出去。

| 证据|要比较的内容|排查方向 |
| --- | --- | --- |
| sys.executable|解释器绝对路径|是否选错内核 |
| metadata.version|发行版版本|当前环境是否安装 |
| spec.origin|模块文件路径|是否同名遮蔽 |
| key present|是否继承变量|进程启动顺序 |

## 2. 用 Python 复现关键步骤

这段诊断只用标准库，分别放到能跑通的脚本和失败的第一格。输出中包含本机路径，分享时先删去个人目录。若解释器不同，优先在 notebook 的内核选择器中换到已有环境。确需补依赖时，使用该内核对应解释器的 -m pip，并遵守项目锁定版本，安装完成后重启。

```python
import importlib.util
import os
import sys
from importlib import metadata

print("python", sys.executable)
print("prefix", sys.prefix)
print("version", sys.version_info[:3])
for pkg in ("quantdash", "pandas"):
    try:
        print(pkg, metadata.version(pkg))
    except metadata.PackageNotFoundError:
        print(pkg, "distribution missing")
    spec = importlib.util.find_spec(pkg)
    print("module", spec.origin if spec else "not found")
print("key present", bool(os.environ.get("QUANTDASH_API_KEY")))
```

## 3. 接到获权数据源

环境一致且可以导入后，配置好 QUANTDASH_API_KEY，再在有访问权的环境定义 bars 并调用一次。这里用 pandas 表模式，需同时具备 pandas。若已能创建客户端却在查询时失败，检查域名解析、证书及响应状态，先保留脱敏错误类别。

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

## 4. 适用范围与排查顺序

变量存在不代表密钥有效。远程 Jupyter 的内核运行在另一台机器，不能只设置本地终端变量。检查同名 quantdash.py 或工作目录下的同名包；改名后重启，避免旧模块残留。不要将令牌值或完整环境字典贴进笔记本。

## 5. FAQ

**Q：1. 发行版存在但依旧报缺模块呢？**

**A：** 读完整异常里缺少的模块名，可能是依赖而非主包。对照模块来源和安装记录，先定位第一个失败的导入。

**Q：2. 为什么重启后又失败？**

**A：** 核对重新连接的内核名称及启动脚本。只在某一格临时改过 sys.path 或环境变量，重启后这些改动不会自动重现。

## 6. 小结

最终从空内核按顺序运行“路径检查、依赖导入、单股请求”。哪个环节先失败，就在哪个层面修复，避免把环境和业务错误混在一起。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
