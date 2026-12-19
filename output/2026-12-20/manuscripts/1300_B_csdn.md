# 股票API调试日志怎样脱敏：URL、认证头与异常统一出口

**一句话回答：** Key应由环境进入认证头，不进URL；日志、异常与截图分享都走同一脱敏出口，同时保留状态、参数范围和耗时帮助排查。

## 1. 调试资料不该成为另一份凭证

把请求URL和错误全文发给别人，可能同时发出了可复用Key。URL可能进入浏览器历史、代理日志和截图；即便某请求返回403，也不能推断Key失效到可以公开。诊断需要的是何时、请求什么、哪种错误，不是认证值本身。

QuantDash客户端会构造x-api-key头。HTTP头名称大小写不影响这个含义，但认证头仍是敏感资料，不能因为没有放在URL里就任意打印。隐藏Key是应用自己的责任，不代表SDK会自动清洗所有日志。

## 2. 先定义允许记录什么

建议保留GET等方法、代码清单、日线周期/窗口、状态码、耗时与响应字段名。401、403、429分别留下原始状态，不通过删除错误信息来“脱敏”。请求头只保留必要名称，未知参数默认不进入分享记录。

| 出口 | 处理方式 | 仍保留的排错线索 |
| --- | --- | --- |
| URL | 只允许公开查询键，去认证和fragment | 端点与股票代码 |
| 请求头 | 敏感值替换，其他值也可省略 | 使用了哪些头 |
| 异常文本 | 已知密钥及常见认证片段替换 | 类别与错误状态 |
| 截图 | 只展示清洗后的诊断页 | 状态、耗时、字段 |

截图没有自动识别秘密的保证。应先输出清洗后的内容，再截图；已有包含真实值的图片不能只靠改日志文件来修复，分享前需要另行确认敏感区域不再可见。

## 3. URL、头和异常使用一个出口

下面把人工假Key同时放入三个位置，验证清洗后均没有原值及其URL编码。示例还保留403、123毫秒和标的字段，说明脱敏不需要删掉所有有用证据。

```python
import re
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode,quote,quote_plus
SENSITIVE = {"x-api-key","api_key","apikey","authorization","token","cookie"}
PUBLIC_PARAMS = {"symbol","symbols","period","count","adjust","start_time","end_time"}

def clean_text(text,secrets):
    out = str(text)
    for secret in secrets:
        if secret:
            for form in {secret,quote(secret,safe=""),quote_plus(secret)}:
                out = out.replace(form,"[REDACTED]")
    return re.sub(r"(?i)((?:x-api-key|api[_-]?key|authorization|token)\s*[:=]\s*)[^\s,;&]+",
                  r"\1[REDACTED]",out)

def safe_url(url,secrets):
    u = urlsplit(url)
    params = [(k,clean_text(v,secrets)) for k,v in parse_qsl(u.query,keep_blank_values=True)
              if k in PUBLIC_PARAMS]
    # 不保留用户名密码、fragment或未知查询字段。
    host = u.hostname or ""
    return clean_text(urlunsplit((u.scheme,host,u.path,urlencode(params),"")),secrets)

def safe_headers(headers):
    return {k:("[REDACTED]" if k.lower() in SENSITIVE else "[VALUE_OMITTED]")
            for k in headers}

def diagnostic(url,headers,error,status,elapsed_ms,secrets):
    return {"method":"GET","url":safe_url(url,secrets),"headers":safe_headers(headers),
            "error":clean_text(error,secrets),"http_status":status,"elapsed_ms":elapsed_ms,
            "response_fields":["symbol","last_price","timestamp"]}

# 假Key只用于离线脱敏夹具，不是可用凭证。
fake = "DEMO_NOT_A_KEY/a+b"
url = "https://api.quantdash.net/v1/quotes?symbols=600519.SH&api_key="+quote(fake,safe="")
headers = {"X-API-Key":fake,"Accept":"application/json"}
error = "request rejected; x-api-key="+fake
record = diagnostic(url,headers,error,403,123,[fake])
import json
serialized = json.dumps(record,ensure_ascii=False)
assert all(form not in serialized for form in [fake,quote(fake,safe=""),quote_plus(fake)])
assert record["http_status"]==403 and record["elapsed_ms"]==123
assert "600519.SH" in record["url"] and "api_key" not in record["url"]
assert record["headers"]["X-API-Key"]=="[REDACTED]"
print(record)
```

这个函数不是万能秘密扫描器。它依赖允许字段、已知敏感值和有限格式，不能保证识别任意文件、Cookie或嵌套对象。正式项目应更偏向结构化日志，不要先拼接整个请求对象再期待正则全部修好。

## 4. 认证与排错分别传递

真实调用只从QUANTDASH_API_KEY读取Key，并交给SDK构建认证头。不在参数里加api_key，不将完整客户端对象、环境或异常响应全文输出到聊天。

```python
import os
from quantdash import QuantDash
key = os.environ.get("QUANTDASH_API_KEY")
if not key:
    raise ValueError("QUANTDASH_API_KEY未设置")
# SDK构建x-api-key认证头，Key不放进查询参数；不要打印key或客户端认证属性。
with QuantDash(api_key=key,max_retries=0) as qd:
    rows = qd.quotes.get(symbols=["600519.SH"])
    print({"rows":len(rows),"fields":sorted(rows[0]) if rows else []})
```

max_retries=0让这个示例只尝试一次，便于区分本次失败；实际重试策略需另行设计。账户权限和覆盖未在这里验证，成功读取字段名也不代表全服务可用。

## 5. 真实凭证曾经泄露时如何处理

脱敏只能保护后续输出，不能收回已经传播的凭证。应按账号的既有流程处理泄露值及留存记录，不能因为消息已删除就继续假定旧Key安全。本例不读取或展示任何真实密钥，也不执行密钥更换操作。

本文仅适用于个人项目的诊断卫生，不是官方自动脱敏服务。分享资料时还需检查账号标识、真实行情及数据使用条件，不能只看Key是否消失。

## 6. FAQ

**Q：1. 放在请求头里，就可以完整打印请求了吗？**

**A：** 不可以。头部认证同样敏感，调试应记录名称和脱敏值，避免整对象日志。

**Q：2. 403证明Key不能用，可以公开吗？**

**A：** 不证明。它可能只反映某个资源没有权限，凭证本身仍可能对其他请求有效。

**Q：3. 日志脱敏后，之前的截图也自动安全吗？**

**A：** 不会。截图是独立副本，必须逐份确认，最好只截清洗后的诊断内容。

## 7. 小结

认证值只进受控调用路径，诊断资料只出白名单出口。保留状态与请求范围，删除秘密值，才能既排查问题又避免把调试材料变成凭证副本。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=csdn)
