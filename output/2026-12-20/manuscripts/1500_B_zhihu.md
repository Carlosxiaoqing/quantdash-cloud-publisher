# 换电脑后行情脚本能运行，为什么还不能算复现成功？

**一句话回答：** 新电脑“能取数”只通过了很小一部分检查；先让脚本报告实际版本、目标和参数，再讨论研究结果是否可比。

## 1. 看起来跑通，可能只是另一个环境跑通

换系统或Python解释器后，包版本、默认目标和代码列表都可能变化。若只看返回了几行数据，就认为迁移成功，之后的结果差异很容易被误判成策略效果。

这里选择0.1.0作为明确的SDK合同，不把它称为最新版本。本文也没有在Windows或Mac做兼容性实测，示例只说明配置应怎样自证。

## 2. 哪些信息可以出现在报告里

api.quantdash.net目标、版本、代码和参数属于公开配置。认证值则留在进程环境，既不输出值，也不靠公开Key摘要来证明“用的是同一个”。不要将整份环境变量拿去计算指纹。

| 想排查的差异 | 可比较的资料 |
| --- | --- |
| 包导入变化 | 实际安装版本与解释器环境 |
| 目标变化 | 显式base_url与客户端实际值 |
| 市场变化 | 代码清单与目标市场 |
| 口径变化 | 周期和复权参数 |
| 配置是否一致 | 非敏感白名单内容标识 |

缺参数时停止，比给一个隐含默认值更容易定位。尤其版本和目标地址，不能由一次成功请求替代核查。

## 3. 用离线配置演示哪些差异应被挡住

下面把同一清单调换顺序，内容标识不变；删除一个代码则发生变化。另两种夹具故意漏掉版本或填错误版本，CN配置中出现US代码也会被拒绝。没有任何真实Key参与指纹。

```python
import hashlib,json,re
from copy import deepcopy
TARGET = "https://api.quantdash.net"
REGIONS = {"SH":"CN","SZ":"CN","HK":"HK","US":"US"}
REQUIRED = {"sdk_version","base_url","symbols","markets","period","adjust"}

def public_config(cfg,actual_version):
    if set(cfg)!=REQUIRED:
        raise ValueError("配置字段缺失或存在未允许字段")
    if cfg["sdk_version"]!="0.1.0" or actual_version!=cfg["sdk_version"]:
        raise ValueError("SDK版本不匹配")
    if cfg["base_url"]!=TARGET or cfg["period"]!="1d" or cfg["adjust"] not in {"none","forward","backward"}:
        raise ValueError("目标或参数不匹配")
    raw_symbols, raw_markets = cfg["symbols"], cfg["markets"]
    if not isinstance(raw_symbols,list) or not raw_symbols or any(
        not isinstance(s,str) or not re.fullmatch(r"[A-Z0-9]+\.(SH|SZ|HK|US)",s) for s in raw_symbols
    ):
        raise ValueError("代码清单无效")
    if not isinstance(raw_markets,list) or not raw_markets or any(
        not isinstance(m,str) or m not in {"CN","HK","US"} for m in raw_markets
    ):
        raise ValueError("市场清单无效")
    symbols, markets = sorted(set(raw_symbols)), set(raw_markets)
    if any(REGIONS.get(s.rsplit(".",1)[1]) not in markets for s in symbols):
        raise ValueError("代码与目标市场不符")
    return {**cfg,"symbols":symbols,"markets":sorted(markets)}

def report(cfg,actual_version):
    public = public_config(cfg,actual_version)
    fingerprint = hashlib.sha256(json.dumps(public,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {"sdk_version":actual_version,"target_host":"api.quantdash.net",
            "config":public,"config_sha256":fingerprint}
expected = {"sdk_version":"0.1.0","base_url":TARGET,"symbols":["600519.SH","000001.SZ"],
            "markets":["CN"],"period":"1d","adjust":"none"}
old = report(expected,"0.1.0")
new_config = deepcopy(expected);new_config["symbols"] = ["000001.SZ","600519.SH"]
assert report(new_config,"0.1.0")["config_sha256"]==old["config_sha256"]
changed = deepcopy(expected);changed["symbols"]=["600519.SH"]
assert report(changed,"0.1.0")["config_sha256"]!=old["config_sha256"]
for bad,version in [(expected,"0.2.0"),({k:v for k,v in expected.items() if k!="sdk_version"},"0.1.0")]:
    try: report(bad,version);raise AssertionError("本应拒绝")
    except ValueError: pass
wrong = deepcopy(expected);wrong["symbols"]=["AAPL.US"]
try: report(wrong,"0.1.0");raise AssertionError("市场不符本应拒绝")
except ValueError: pass
print(old)
```

这个标识只能回答白名单配置是否一致，不能证明数据、依赖或系统相同。对Key、Cookie或整个账户对象做公开摘要，既没有必要，也超出了示例的诊断范围。

## 4. 真正运行前再确认客户端和身份

安装版本由包元数据读取，Key来自QUANTDASH_API_KEY，目标显式传入。单代码instruments.get返回字典，核对symbol、name、exchange之后才把样本身份写进报告。

```python
import os
from importlib.metadata import version
from quantdash import QuantDash
# expected为上一段公开配置；也可从自己已审核的本地JSON读取。
actual = version("quantdash")
configuration = report(expected,actual)  # 在创建客户端前先拒绝版本或目标差异。
key = os.environ.get("QUANTDASH_API_KEY")
if not key:
    raise ValueError("未设置QUANTDASH_API_KEY，不打印环境")
with QuantDash(api_key=key,base_url=expected["base_url"],max_retries=0) as qd:
    if qd.base_url!=TARGET:
        raise ValueError("客户端实际目标不符")
    instrument = qd.instruments.get("600519.SH")
    if instrument.get("symbol")!="600519.SH" or not instrument.get("name") or not instrument.get("exchange"):
        raise ValueError("标的资料核验未完成")
print({"environment":configuration,"instrument":{k:instrument[k] for k in ["symbol","name","exchange"]}})
# 不记录Key的值、前缀、长度或摘要；配置摘要只包含REQUIRED白名单字段。
```

返回资料依赖真实账户权限。字段齐全也不代表跨市场发行人映射或其他代码均可访问，示例没有替你完成所有覆盖测试。

## 5. 配置相同之后，还需比较什么

接下来应看实际数据窗口、来源版本和输入哈希，再看计算代码。不要为了让两台电脑结果靠近就先改均线窗口，否则可能把真正环境问题藏在调参里。

本方案不代表桌面OS已通过测试，也不保证未来版本行为不变。升级应形成新记录，旧报告与旧输入一起保留，才能解释差异来自哪里。

## 6. FAQ

**Q：1. 为什么要显式写目标，而不是相信默认值？**

**A：** 因为环境和兼容配置可能改变默认选择。明确目标便于报告，也能在认证前拒绝意外地址。

**Q：2. 两台电脑的清单顺序不同，需要判定不一致吗？**

**A：** 如果任务定义只关心集合，可以先规范化顺序；若顺序有业务含义，则应另设合同，不能随意去重排序。

**Q：3. 固定SDK就能锁定所有研究结果吗？**

**A：** 不能。资料版本、时间窗口和其他依赖仍需分别记录，固定版本只解决其中一层。

## 7. 小结

把能取数拆成版本、目标、公开参数与标的身份几项证据。新环境先交代自己是谁，再让结果进入旧研究的比较范围。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
