# 定时行情脚本读了哪份自选清单：期望、装入与请求分开记录

**一句话回答：** 自选清单更新后，应并列记录期望清单、进程已装入清单、实际请求代码和加载时刻；页面一直刷新不证明新配置已经生效。

## 1. 改了文件，不代表改了正在运行的对象

测试脚本每次启动会读新JSON，放进守护进程后可能只在启动时加载一次。此后文件改了，页面时钟仍动，程序却继续请求旧股票。只记录“获取成功”，很难发现配置根本没有装入。

这里用本地清单指纹帮助比较，不声称QuantDash会推送自选变化，也不推断服务器有你的持仓。接口只接收传入的symbols，应用需要自己说明这些代码来自哪一版配置。

## 2. 三份清单各有职责

期望清单来自最新需求，已加载清单来自运行对象，返回清单来自本次响应。比较前可以去重、排序，但前提是该任务把清单当集合；若顺序有语义，就不能套用这个规范化。

| 字段 | 证明的事实 |
| --- | --- |
| expected | 此次希望读取谁 |
| actual_request_symbols | 进程准备发送谁 |
| loaded_at | 配置何时装入进程 |
| requested_at | 本次请求时点 |
| returned_symbols | 服务实际返回谁 |
| missing | 请求清单中缺了谁 |

指纹只对公开代码清单计算，不包含Key、Cookie或完整环境，也不对凭证生成公开衍生标识。指纹相同只证明清单规范化后相同，不证明价格新鲜或权限完整。

## 3. 旧清单与新清单的离线验收

下面旧配置中有000001.SZ，新配置移除它并加入601318.SH。旧进程被识别后不发请求；重新装入新配置，才调用一次人工快照并记录新的加载时刻。

```python
import re,json,hashlib
from datetime import datetime

def normalized(symbols):
    if not isinstance(symbols,list) or not symbols:
        raise ValueError("清单为空或类型错误")
    values = [s.strip().upper() for s in symbols if isinstance(s,str)]
    if len(values)!=len(symbols) or any(not re.fullmatch(r"[A-Z0-9]{1,12}\.(SH|SZ|HK|US)",s) for s in values):
        raise ValueError("代码格式无效")
    return sorted(set(values))

def fingerprint(symbols):
    return hashlib.sha256(json.dumps(normalized(symbols),separators=(",",":")).encode()).hexdigest()

class LoadedWatchlist:
    def __init__(self,symbols,loaded_at):
        self.symbols,self.loaded_at = normalized(symbols),loaded_at
    def run(self,expected,requested_at,fetch):
        desired = normalized(expected)
        base = {"expected":desired,"actual_request_symbols":self.symbols,
                "loaded_at":self.loaded_at,"requested_at":requested_at,
                "expected_fingerprint":fingerprint(desired),
                "loaded_fingerprint":fingerprint(self.symbols),
                "added":sorted(set(desired)-set(self.symbols)),
                "removed":sorted(set(self.symbols)-set(desired))}
        if desired!=self.symbols:
            return {**base,"status":"stale_configuration","request_sent":False}
        rows = fetch(self.symbols)
        returned = [r["symbol"] for r in rows]
        if len(set(returned))!=len(returned) or set(returned)-set(self.symbols):
            raise ValueError("快照身份重复或越界")
        return {**base,"status":"observed" if set(returned)==set(self.symbols) else "partial_return",
                "request_sent":True,"returned_symbols":sorted(returned),
                "missing":sorted(set(self.symbols)-set(returned))}

old = ["600519.SH","000001.SZ"]
new = ["600519.SH","601318.SH"]
calls = []
def fake(symbols):
    calls.append(list(symbols))
    return [{"symbol":s,"last_price":100,"synthetic":True} for s in symbols]
worker = LoadedWatchlist(old,"2024-01-08T09:00:00+08:00")
stale = worker.run(new,"2024-01-08T10:00:00+08:00",fake)
assert stale["status"]=="stale_configuration" and not calls
assert stale["added"]==["601318.SH"] and stale["removed"]==["000001.SZ"]
worker = LoadedWatchlist(new,"2024-01-08T10:01:00+08:00")
current = worker.run(new,"2024-01-08T10:02:00+08:00",fake)
assert current["request_sent"] and len(calls)==1
assert current["loaded_at"]!="2024-01-08T09:00:00+08:00"
assert fingerprint(new)==fingerprint(list(reversed(new)))
print(stale,current,sep="\n")
```

不要在比较之前将actual直接赋成expected，否则差异会被程序自己抹去。生产程序可选择阻止或明确允许旧版本运行，但必须记录这种选择，不能让用户误以为最新清单已经起效。

## 4. 实际接口按装入的清单查询

QuantDash快照方法接受symbols，Key由QUANTDASH_API_KEY读取。包装检查配置差异后再调用，不需要查询全市场来猜自选股，也不需要把认证材料放入报告。

```python
from quantdash import QuantDash
# desired_config与loaded_config应来自各自已核实版本，不能在报告前偷改为同一变量。
desired_config = new
loaded_config = new
worker = LoadedWatchlist(loaded_config,"2024-01-08T10:01:00+08:00")
with QuantDash(max_retries=0) as qd:
    record = worker.run(desired_config,"2024-01-08T10:02:00+08:00",
                        lambda symbols:qd.quotes.get(symbols=symbols))
print(record)
# 时间为示意，真实程序用带时区的实际加载/请求时刻；不输出环境Key或其摘要。
```

返回缺代码时，配置可能已经正确装入，但数据或权限仍有缺项，因此需要partial_return而不是再次说“配置没更新”。同样，列表匹配也不能证明数值有效，价格与时间戳应由另一层检查。

## 5. 运行记录应让变更生效时点可见

保存旧、新清单版本和进程加载时刻，能回答哪次请求开始用了新代码。定时器若每次启动新进程，也应在每次启动记录配置来源，而不是假设工作目录与测试时一样。

本文仅支持本地可观测性，不实现推送、持仓同步或真实日程创建。报告可以显示清单差异，但不能从一次成功响应推断整个定时流程一直正确。

## 6. FAQ

**Q：1. 页面时间不断变化，为什么还可能查旧股票？**

**A：** 页面渲染与配置重载是不同动作。进程可能保留旧对象，需要记录实际装入清单和加载时刻。

**Q：2. 指纹不同就一定是行情接口错误吗？**

**A：** 不是。它首先说明公开清单有差异，应先核对配置来源，不把本地装载问题归给接口。

**Q：3. 请求清单正确，返回少一只怎么办？**

**A：** 保留请求与返回的区别，列缺项和真实错误，再排查权限与数据条件，不能伪造价格补齐。

## 7. 小结

让配置变更留下可以对照的清单与时间。进程加载、实际请求和接口返回分开记录，成功日志才不会掩盖一个从未生效的新清单。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
