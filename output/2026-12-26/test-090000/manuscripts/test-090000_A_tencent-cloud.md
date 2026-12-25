# 容器内查询股票行情报证书错误：把 TLS 握手和密钥验证分开

**一句话回答：** 在出现错误的容器内用无凭证握手核对主机名、系统时间和信任链，再走相同获准网络路径测试带密钥的单标的请求。

## 1. 从失败的位置决定检查顺序

开发机通过并不能证明精简镜像也装了同一套根证书。更隐蔽的差异在出口：宿主机由公司代理签发内网证书，容器使用独立的信任库。先记录镜像版本、解释器与实际出口策略，再对照报错阶段。TLS 没有完成时，改股票代码或更换密钥都解决不了握手失败。

| 现象|先核对|保留的证据 |
| --- | --- | --- |
| 域名解析失败|容器 DNS|异常类别 |
| 证书未生效|UTC 与有效期|可信时间偏差 |
| 未知签发者|CA 包与授权代理|校验错误号 |
| HTTP 拒绝|凭证及权限|脱敏状态码 |

## 2. 在隔离环境验证处理逻辑

这段诊断只为允许直连的环境设计，不带 API Key，也不发送 HTTP 请求。若必须经代理，使用运维批准的代理连接诊断工具在相同路径检查，不能为了比对而绕开代理。默认 CA 路径存在只是线索，握手结果才说明当前目标能否通过校验。

```python
import socket
import ssl
from datetime import datetime, timezone

host = "api.quantdash.net"
print("UTC", datetime.now(timezone.utc).isoformat())
paths = ssl.get_default_verify_paths()
print("default CA available", bool(paths.cafile), bool(paths.capath))
ctx = ssl.create_default_context()
try:
    with socket.create_connection((host, 443), timeout=5) as raw:
        with ctx.wrap_socket(raw, server_hostname=host) as sock:
            print(sock.version(), sock.getpeercert().get("notAfter"))
except ssl.SSLCertVerificationError as exc:
    print("TLS verification failed", exc.verify_code, exc.verify_message)
except OSError as exc:
    print("transport", type(exc).__name__)
```

## 3. 服务端取数与异常处理

握手通过后在获权后端执行下方单次调用。SDK 的短列表可走 GET /v1/quotes，参数为 symbols=600519.SH，凭证通过 X-API-Key 请求头发送。把密钥作为运行期机密注入 QUANTDASH_API_KEY，避免放入镜像层。不要把完整请求、代理地址或带凭证的异常内容写进工单。

```python
from quantdash import QuantDash

def sample():
    qd = QuantDash()
    return qd.quotes.get(symbols=["600519.SH"])
```

## 4. 适用范围与排查顺序

标准库成功不代表业务客户端使用了相同证书集合。核对依赖锁文件与客户端信任设置，必要时用经过审查的基础镜像安装系统根证书，并按组织规定导入可信企业根。重建后既要验证正确主机成功，也要用本地错误主机名测试确认校验仍然生效。

## 5. FAQ

**Q：1. 为什么不用关闭验证临时排障？**

**A：** 那会失去对服务端身份的检查，带密钥调用尤其危险。无凭证握手已经能提供校验错误和证书期限线索。

**Q：2. 打包时成功，启动后失败呢？**

**A：** 构建与运行时可能采用不同阶段的基础镜像，也可能在启动时挂载了新的证书目录。检查最终运行容器里的解释器和挂载。

## 6. 小结

把无凭证握手与授权查询作为两个独立检查项。前者失败先修环境，后者失败再按状态码排查服务层，避免把两类问题混成一次重装。

## 7. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=tencent)
