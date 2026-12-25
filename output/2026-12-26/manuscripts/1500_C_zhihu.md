# 明明装了 quantdash，为什么 Jupyter 还说没有这个包？

**一句话回答：** 先确认安装包的 Python 和执行单元格的 Python 是不是同一个。弄清运行位置后，就能区分缺包、缺权限和取数失败。

## 1. 有两个窗口，就可能有两套环境

在 VS Code 打开一份脚本，右上角运行按钮把它交给了项目环境。你又在网页上打开 notebook，浏览器只负责展示内容，代码可能由服务器上的另一个内核执行。两边打开的是同一个文件夹，也不能说明它们能看到相同的包。

| 你看到的现象|最值得问的问题|先做什么 |
| --- | --- | --- |
| 刚导入就报错|谁在运行这一格|对比解释器 |
| 能导入但初始化失败|变量何时注入|重启并检查存在性 |
| 调用时才超时|内核在哪里联网|核对远端网络 |

## 2. 哪些信息能从接口中得到

接下来的例子展示从导入到日线读取之间还有哪些步骤。只定义函数并不会自动拿到价格。确认有权限且个人密钥在内核启动时可用，再调用一次。返回表格还依赖 pandas，所以要看清报错里究竟提到哪个包。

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

把这几行代码分别放进两个窗口，它不会发出行情请求。比较两次输出中 Python 的位置和包所在目录。若一个指向电脑的虚拟环境，另一个指向远程路径，先选对已有内核。确定没有合适内核之后，再考虑在获准环境安装依赖。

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

## 4. 适用范围与排查顺序

检查输出中的 True 只说明那个进程能读到非空变量，不代表它拥有查询权限。不要在分享屏幕时打印密钥。对公司托管的 notebook，修改电脑上的设置通常影响不到远端进程，应从管理员提供的环境和机密设置入口处理。

## 5. FAQ

**Q：1. 两边 Python 版本号完全一样呢？**

**A：** 同一版本可以创建多个相互隔离的环境。绝对路径和模块实际文件位置比单看版本号更能说明问题。

**Q：2. 换内核会丢掉以前的变量吗？**

**A：** 新内核通常没有旧进程的内存对象。切换前保存笔记本，再从第一格按顺序运行，避免把残留结果当作新输出。

## 6. 小结

判断问题时记住先后顺序。程序先找到包，才能构造客户端，最后才轮到行情查询。最早出现的错误通常比最后一屏提示更有用。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
