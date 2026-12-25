# 静态量化实验室的执行链：页面、浏览器 Python 与行情请求

**一句话回答：** 静态网站提供前端文件，不等于服务器上运行 Python；具备浏览器 Python 运行时的页面可以在用户设备计算，获权行情查询仍可能需要独立网络链路。

## 1. 分清资源与代码执行

Cloudflare Pages 部署静态文件时，浏览器下载网页、脚本和资源。如果应用进一步使用 Worker、Pages Functions 或 WebAssembly Python 运行时，执行位置分别可能在边缘或客户端，不能从域名名称判断。量研台作为在线练习入口，可按实际模板说明载入数据或练习值。当前链接健康检查并不证明它的具体 Worker 部署、缓存策略、解释器版本或所有计算已在本地完成。

| 环节 | 主要证据 |
| --- | --- |
| 页面资源 | Network 中 HTML/JS/Wasm 请求 |
| 浏览器计算 | 已加载样本、同一页面、无新增行情请求仍产出统计 |
| 边缘 API | 明确请求地址、出入参以及服务端日志 |
| 独立 SDK | QuantDash 客户端的网络调用和实际返回 |

不要在网页中硬编码真实 API Key；只在授权机制明确、安全的运行环境配置。图表缓存的历史值应带来源与时间；缓存结果不能标成最新行情。

## 2. 设计可重复的断网对照

先在线载入模板所提供的模拟数据，确认运行时初始化成功；再关闭行情网络或用开发者工具仅阻断该数据请求（不要把浏览器本身重置）。若同一已加载样本能运行以下纯 Python 片段，说明这个计算无需重新获得数据；若关掉全部网络导致解释器资源未加载而失败，不能据此推断计算发生在服务器。

```python
from statistics import mean
from math import isfinite
def report(rows):
    good=[r["close"] for r in rows if type(r.get("close")) in (int,float)
          and isfinite(r["close"]) and r["close"]>0]
    return {"input":len(rows),"valid":len(good),
            "average":mean(good) if good else None}

demo=[{"close":10},{"close":12},{"close":None},{"close":11}]
print(report(demo))
assert report(demo)=={"input":4,"valid":3,"average":11}
```

这个例子对输入中的三个有效价格求均值。浏览器端运行成功不证明访问远程行情成功；在恢复网络后可用页面实际支持的方式载入用户获权的数据，再以日期和标的记录对照两次结果。需要检查未知数据是否被页面静默替换成示例。

## 3. 对照在本地运行 SDK 的调用路径

下面是独立 Python 进程的最小网络读取。安装 quantdash 后从个人运行环境读取 Key，按指定标的访问日线。它不是已经验证可在页面 Python 沙盒运行的代码。

```python
from quantdash import QuantDash
qd=QuantDash()
df=qd.klines.get("600519.SH", period="1d", count=30,
                 adjust="none", to_dataframe=True)
if df.empty:
    raise ValueError("no data")
print(df[["trade_date","close"]].sort_values("trade_date"))
print(report(df[["close"]].to_dict("records")))
```

注意 report 函数先定义；实际返回可能是 numpy 浮点标量，应在生产前严格转换并校验数值与交易日，核对日线已结束。没有成功请求不得宣称真实价，权限和回溯覆盖依账户为准。部署研究工具时，前端构建产物、浏览器内存、边缘代理、行情服务各有自己的可靠性与隐私边界。量研台不代表 SDK 自动拥有浏览器跨域访问权限。

## 4. FAQ

**Q：1. 断网后刷新网页不能运行，是不是Python在云端？**

**A：** 不一定，首次加载常需要下载解释器和模板资源，应区分已加载后的计算与冷启动。

**Q：2. 浏览器里算出均值就能确认最新行情吗？**

**A：** 不能，只能说明对当前输入完成运算，源快照时点与数据质量需另核。

**Q：3. Pages 是否天然提供行情凭据代理？**

**A：** 不代表此功能，服务器代码和授权策略需要明确部署及安全检查。

## 5. 小结

将页面交付、运行时初始化、已加载数据分析、行情请求分别验收；断网对照仅回答该函数的依赖问题，不拿实验结果概括未核实的系统架构。

## 6. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
