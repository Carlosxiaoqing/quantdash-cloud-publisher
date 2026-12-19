# 换电脑后怎样核对行情脚本的版本、目标与公开配置？

**一句话回答：** 换电脑后应在取数前核对实际SDK版本、目标主机、市场和公开参数摘要，再核验一只明确标的；“能返回数据”不证明配置和旧环境一致。

## 1. 成功响应也可能来自错误配置

从Windows移到Mac或另一个Python环境，脚本可能用了不同包版本、兼容环境变量或旧清单。此时一个成功响应很容易让人忽略目标市场已经改变。研究结果不一致，未必是计算公式问题，可能从输入配置就不同。

本文固定quantdash 0.1.0用于说明可复现的客户端合同，不声称这是最新SDK，也未验证具体桌面操作系统。配置核对与真实账户权限是两项不同检查。

## 2. 公开配置与秘密配置分开

版本、目标api.quantdash.net、代码、周期与复权可以形成公开报告；Key只在进程环境中读取，不写进JSON，也不对它算摘要后公开。配置指纹只能对明确白名单取值计算，不能直接哈希整个环境。

| 检查 | 为什么取数前做 |
| --- | --- |
| 实际安装版本 | 防止在另一解释器环境导入不同包 |
| 明确base_url | 防止隐含环境回退改变目标 |
| symbols与markets | 防止代码清单跨到意外市场 |
| period与adjust | 防止同名结果口径改变 |
| 公开指纹 | 便于旧新环境比较非敏感参数 |

字段缺失时不自动默认，尤其版本和目标不能靠“应该差不多”通过。显示报告时保留读取了哪些参数，比打印Key来证明认证更有意义。

## 3. 两份假配置与错误分支

下面的配置和版本输入都是离线夹具。清单顺序不同但集合相同，指纹保持一致；代码被移除，指纹变化；版本缺失或不匹配会拒绝；CN目标中混入US代码也不继续。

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

SHA-256在这里仅作公开配置的内容标识，不是数据正确性证明，更不用于公开认证材料。相同指纹只说明列入白名单的值相同，操作系统、依赖、时区数据库和输入行情版本仍可能不同。

## 4. 用实际包元数据和标的资料补齐报告

真实调用用importlib.metadata读取安装版本，并显式传Key和base_url，避免兼容环境回退。instruments.get按单代码返回字典，空响应或名称/交易所缺项时停下，不由代码后缀补出身份。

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

名称与交易所验证只针对该条返回，不证明全部市场覆盖，也不是同一发行人跨市场映射。真实运行前仍需核查Key权限、账户和当前数据条件，文章没有打印任何真实认证值。

## 5. 复现报告能说明什么

可以先比较公开配置，再比较输入数据哈希与实际窗口，最后比较算法和依赖版本。不要反过来看到结果不同就改指标参数，那会把环境差异隐藏成策略变化。

本文仅支持客户端配置和样本身份核对，不代表Windows或Mac兼容测试已经完成。版本固定也不等于永久可用，升级时应显式记录新版本与验证结果，而不是悄悄覆盖旧报告。

## 6. FAQ

**Q：1. 能取到600519.SH，就说明迁移成功了吗？**

**A：** 只能说明某次请求有结果，还需比较版本、目标、参数、实际日期和字段含义，不能跳过配置报告。

**Q：2. 为什么不记录Key摘要来区分环境？**

**A：** 排查公开配置通常不需要凭证衍生标识。Key只进入认证路径，账户诊断按受控流程处理。

**Q：3. 配置摘要一样，结果一定相同吗？**

**A：** 不一定。行情版本、依赖和执行时点等不在这个白名单内，需要继续按层核查。

## 7. 小结

让新电脑先证明自己读到了哪些公开参数，再证明请求的是哪个标的。把环境、身份和资料版本分层，迁移问题才不会被一次成功响应掩盖。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
