# 把股票API报错发给别人之前，哪些信息必须先隐藏？

**一句话回答：** 可以分享“哪里失败了”，不该连同“用什么秘密访问”一起分享；认证头、URL与异常都必须先清洗。

## 1. 一张报错截图也可能带走Key

个人脚本调试时，很容易把完整URL、请求头或堆栈贴进聊天。只要里面有可复用的Key，接收者看到的就不只是排错线索。请求失败也不能说明凭证已经没有价值，尤其403可能只针对某种资源权限。

QuantDash使用认证头传Key，客户端可以从QUANTDASH_API_KEY读取。头部认证比把Key写在URL里更适合这个合同，但头本身依然需要隐藏，不能直接截图整个请求。

## 2. 分享前先决定别人真正需要什么

股票代码、周期、窗口、耗时与错误状态通常足以开始定位；认证值、Cookie和整份环境则不应进入分享包。清洗的目标是留下有效线索，不是把所有错误都改成“失败”。

| 应保留 | 应排除 |
| --- | --- |
| 方法和端点 | URL中的认证参数 |
| 非敏感标的与窗口 | 真实Key和Cookie |
| 401/403/429等状态 | 请求头完整认证值 |
| 耗时和字段名 | 未审核的环境转储 |

截图最好来自已经清洗的诊断页。给文字日志加了过滤器，不会改变已有图片、剪贴板或别人保存的副本；这些出口需要分别确认。

## 3. 三处故意放同一假Key，再走统一清洗

以下是离线演示。假值不是凭证，目的在于检查URL编码、头部和错误字符串是否都被处理。清洗后仍能看见请求代码、403与耗时，便于继续讨论问题。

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

白名单有助于减少未知字段泄露，已知密钥替换则处理示例中的异常文本。它不代表任何格式的秘密都会被自动识别；尤其嵌套对象、任意附件与截图内容并未由这个函数完整扫描。

## 4. 真实调用只把Key交给客户端

下面的调用不会输出Key，只输出返回条数和字段名。max_retries=0用于让这个示例的失败尝试清楚可见，不构成生产重试建议。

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

真实使用仍受账户授权、覆盖和服务状态影响。排错时应区分认证失败、资源拒绝和限流，不要让通用“网络错误”把所有状态吞掉，也不要把敏感服务器正文原样发出去。

## 5. 脱敏是后续保护，不是历史删除证明

如果真实值已经传播，后续日志清洗不能让旧副本失效。应按账号既有流程处理泄露凭证，别把“删了消息”当作风险已经消失。本文没有读取、测试或轮换任何真实Key。

这个方案仅支持自建诊断出口，不是官方提供的自动日志卫生服务。分享前还要考虑账号标识与行情许可，隐藏Key并不自动允许分发其他资料。

## 6. FAQ

**Q：1. 不放URL里，还要检查异常文本吗？**

**A：** 要。底层库、应用拼接或手写报错仍可能回显敏感值，所有外发出口都应经过同一规则。

**Q：2. 把Key打码一半够不够？**

**A：** 对一般诊断没有必要保留部分值。直接替换完整认证内容更清楚，也避免暴露可关联的凭证片段。

**Q：3. 示例断言通过就能保证分享包没有秘密吗？**

**A：** 不能。它只覆盖人工夹具的已知格式，真实附件和其他字段仍要按白名单与人工审查处理。

## 7. 小结

把认证和诊断分开传递。让别人能看到状态、窗口与字段，看到秘密的机会则尽量不存在，排错才不会制造新的凭证副本。

## 8. 参考

- [QuantDash Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
- [量研台在线调试，真实查询需个人 Key](https://quantdash-marketlab.pages.dev/?template=api&utm_source=zhihu)
