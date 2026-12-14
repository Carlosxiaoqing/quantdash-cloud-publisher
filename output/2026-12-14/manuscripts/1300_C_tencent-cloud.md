# 不用SDK如何处理行情REST请求：鉴权、列式JSON与错误分层

**一句话回答：** REST调用不依赖某一种编程语言：发出带鉴权头的HTTPS请求，检查状态码，再解析响应的data字段即可。这里将服务地址作为应用配置，展示K线、快照、盘口和元数据的处理流程；缺少有效配置时程序应直接报错，不能猜测一个服务域名继续发送密钥。

## 1. 为什么先把接入配置与数据解析分开

Go、Java、Node.js和Power Query都可以发送带自定义头的HTTP请求。Python SDK的价值不仅是发请求，还包括DataFrame转换、批量组织、部分重试、名称缓存和异常类型。绕过SDK并不绕过账户权限，也不自动获得这些工程能力。

下面沿用x-api-key头及/v1资源路径说明请求结构。服务基址须从当前官方接入说明或已核验的应用配置取得，本文没有验证新的REST服务地址，也不向推测域名发请求。`QD_REST_BASE`是本示例自定义配置名，不宣称它是SDK官方支持的环境变量；QUANTDASH_API_KEY则用于凭据。

## 2. 用cURL请求单只日线

先在运行环境配置经过核验的HTTPS基址和API Key，示例不包含真实值。shell参数检查会在缺少配置时停止，避免发往错误地址。

```bash
: "${QD_REST_BASE:?需要已核验的REST HTTPS基址}"
: "${QUANTDASH_API_KEY:?需要受保护API Key}"
curl --fail-with-body --silent --show-error --get \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbol=600519.SH' \
  --data-urlencode 'period=1d' \
  --data-urlencode 'count=3' \
  --data-urlencode 'adjust=forward' \
  "${QD_REST_BASE%/}/v1/klines"
```

K线data采用列式结构：每个字段对应一个等长数组，同一数组下标属于同一个观测。以下仅是历史格式示例，不是本文请求的新响应：

```json
{"data":{"timestamp":[1788451200000,1788710400000],"open":[1295.88,1324.0],"high":[1338.86,1333.6],"low":[1295.6,1312.66],"close":[1330.0,1316.01],"volume":[45416,25250],"amount":[6022594729.0,3336029500.0]}}
```

symbol、name、trade_date等辅助列未必存在于REST原始列式数据，不能因SDK的DataFrame里有它们，就要求HTTP响应必然包含。转换前应检查各字段长度；timestamp和查询时间边界使用毫秒，不是秒。

## 3. 快照请求：少量GET与批量POST

```bash
curl --fail-with-body --silent --show-error --get \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbols=600519.SH,000001.SZ' \
  "${QD_REST_BASE%/}/v1/quotes"

curl --fail-with-body --silent --show-error \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  -H 'Content-Type: application/json' \
  --data '{"symbols":["600519.SH","000001.SZ"]}' \
  "${QD_REST_BASE%/}/v1/quotes"

curl --fail-with-body --silent --show-error \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  -H 'Content-Type: application/json' \
  --data '{"universes":"CN_Stock"}' \
  "${QD_REST_BASE%/}/v1/quotes"
```

少量代码可用逗号分隔的GET，较多代码或股票池用POST避免URL过长；材料中的20只可作为请求拆分示例，不当成所有服务版本永远不变的阈值。快照data为对象数组，与K线列式结构不同，常见字段包括last_price、prev_close、open、high、low、volume、amount及ext内的name、change_pct、amplitude和turnover_rate。具体响应与可用权限应实际核对。

## 4. 五档盘口和元数据

```bash
curl --fail-with-body --silent --show-error --get \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbol=600519.SH' \
  "${QD_REST_BASE%/}/v1/depth"

curl --fail-with-body --silent --show-error --get \
  -H "x-api-key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbols=600519.SH,000001.SZ' \
  "${QD_REST_BASE%/}/v1/instruments"
```

盘口与元数据是不同资源。前者面向买卖报价层级，后者用于代码信息、涨跌停价格、股本或上市日期等描述；不应以某一市场存在某字段为依据，假定全部市场一定返回同样信息。

## 5. requests解析与时间转换

```python
import os
import requests
import pandas as pd
from urllib.parse import urlparse

base = os.environ["QD_REST_BASE"].rstrip("/")
parsed = urlparse(base)
if parsed.scheme != "https" or not parsed.hostname:
    raise ValueError("REST基址必须是已核验的HTTPS地址")
headers = {"x-api-key": os.environ["QUANTDASH_API_KEY"]}
response = requests.get(
    base + "/v1/klines", headers=headers, timeout=30,
    params={"symbol": "600519.SH", "period": "1d",
            "count": 3, "adjust": "forward"},
    allow_redirects=False,
)
if 300 <= response.status_code < 400:
    raise RuntimeError("拒绝未核验重定向")
response.raise_for_status()
payload = response.json()
data = payload["data"]
frame = pd.DataFrame(data)
frame["symbol"] = "600519.SH"
if "timestamp" in frame:
    frame["time_utc"] = pd.to_datetime(frame["timestamp"], unit="ms", utc=True)
print(frame)
```

pandas可将等长字段数组转为行，但不会替你确定交易所时区、交易日期和证券名称。时间戳先按UTC解释，再根据具体市场转换，不简单按本机日期截取。示例不自动重试；正式客户端应定义超时、退避、429等待及失败落盘策略，同时防止日志打印请求密钥。

## 6. 资源路径与错误处理清单

| 资源 | 方法 | 主要参数 | 用途 |
| --- | --- | --- | --- |
| /v1/klines | GET | symbol,period,count,adjust,start_time,end_time | 单证券K线 |
| /v1/klines/batch | GET | symbols及K线参数 | 批量K线 |
| /v1/klines/intraday | GET | symbol | 当日分时 |
| /v1/klines/intraday/batch | GET | symbols | 批量当日分时 |
| /v1/klines/ex-factors | GET | symbols | 复权因子 |
| /v1/quotes | GET/POST | symbols或universes | 实时快照 |
| /v1/depth | GET | symbol | 五档盘口 |
| /v1/instruments | GET | symbols | 标的元数据 |

这些路径用于解释材料中的接口组织，接入时仍须以当前说明核对。成功才解析data；401通常表示凭据无效或过期，403表示功能权限不足，429表示限频，5xx为服务端错误。错误体可能包含code和message，但不能在读错误体之前跳过HTTP状态检查，也不能用重复重试解决无权限。

## 7. FAQ

**Q：1. REST和SDK取到的是两套数据吗？**

**A：** 它们是相同数据能力的不同接入方式。SDK补充表格转换、分批、部分重试与缓存等便利；直连需自己实现相应错误处理，不能把SDK辅助列当作REST原生字段。

**Q：2. 可以把凭据写成Bearer Token吗？**

**A：** 本文接口材料采用x-api-key自定义头，不应擅自改为Authorization: Bearer。当前鉴权格式须与正式接入说明保持一致。

**Q：3. Go、Java或Excel可以直接访问吗？**

**A：** 可以用支持HTTPS、自定义请求头和JSON解析的客户端；例如Go的net/http、Java HTTP客户端或Power Query的Web.Contents。语言变化不会免除地址核验、权限和时间口径要求。

**Q：4. 不使用SDK是否能绕过费用和接口权限？**

**A：** 不能。相同账户的权限与配额仍适用，历史数据、股票池和市场范围以官方当前说明为准，不承诺固定免费额度。

## 8. 小结

直连流程是配置已核验地址、附带鉴权、检查状态和解析data。K线与快照的结构差异、毫秒时间戳以及辅助列的来源，都比选哪一种语言更需要明确。未知的基址不应靠品牌名称猜出来。

## 9. 参考

[QuantDash Python SDK接入说明](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
