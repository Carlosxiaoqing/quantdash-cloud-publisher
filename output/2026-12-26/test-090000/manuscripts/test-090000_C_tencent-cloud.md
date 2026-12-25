# 浏览器版 pandas 更新后导入失败：用版本清单隔离新旧运行资源

**一句话回答：** 给解释器、数据包和加载脚本绑定同一份版本清单，让旧标签页继续按旧清单取资源，新页面验证完整后再切换版本。

## 1. 一个容易复现的混装场景

用户昨天打开练习页，还没有导入 pandas。今天部署后，他点运行，旧解释器才开始加载挂在固定地址上的新包。开发者在新窗口却始终看不到报错。复现时要保留旧窗口，并在升级后首次触发延迟导入。记录运行时版本与资源摘要，不要只截取最后一行异常。

| 对象|建议缓存策略|原因 |
| --- | --- | --- |
| 入口页面|重新验证|发现新清单 |
| 带内容摘要的资源|不可变长缓存|旧地址继续有效 |
| 服务工作线程|按版本分区|避免跨版本回退 |
| 用户行情|按授权单独处理|不进入公共静态缓存 |

## 2. 在隔离环境验证处理逻辑

用 Python 字典模拟文件存储。两个版本的二进制内容都用短字节串代替。先发布旧版，再发新版，旧清单仍能解析旧包。试着删除旧版 pandas 的键，应该明确报缺失，而不是去新清单找同名资源。摘要只能校验内容，清单本身要由可信部署流程提供。

```python
import hashlib

def digest(content):
    return hashlib.sha256(content).hexdigest()

def publish(store, assets):
    manifest = {}
    for name, data in assets.items():
        key = digest(data)
        store[key] = data
        manifest[name] = key
    return manifest

def resolve(store, version):
    result = {}
    for name, key in version.items():
        data = store[key]
        if digest(data) != key:
            raise ValueError(name)
        result[name] = data
    return result

store = {}
old = publish(store, {"wasm": b"r1", "pandas": b"p1"})
new = publish(store, {"wasm": b"r2", "pandas": b"p2"})
print(resolve(store, old), resolve(store, new))
```

## 3. 服务端取数与异常处理

行情数据和浏览器运行包的缓存策略要分开。量研台练习可先用模拟表验证导入与绘图；下方是有个人授权的可信 Python 后端独立读取日线的方式。不要把密钥打进网页静态包，也不要把图表已经显示的范围当成 SDK 新请求的结果。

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

这个实验不代表某个在线站点的实际部署。上线前核对解释器 ABI、轮子平台、依赖版本和跨域响应头。清单最后发布，旧资源保留到活跃会话退出或给出明确的刷新说明。离线缓存不完整时显示需要联网修复，避免新旧资源拼装。

## 5. FAQ

**Q：1. 强制全部用户刷新可以解决吗？**

**A：** 会打断还没保存的计算。先允许导出本地内容，再提示切换，旧版本支持期内尽量保证已打开页面可用。

**Q：2. 为什么开发机总是正常？**

**A：** 开发服务常禁用缓存，且每次都从入口重载。保留旧标签页、开启普通缓存并延后第一次导入，才更接近故障条件。

## 6. 小结

发布验收要保留两条路径：新窗口能加载新版本，旧窗口也能完成尚未发生的首次导入。两者通过后再清理过期资源。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
