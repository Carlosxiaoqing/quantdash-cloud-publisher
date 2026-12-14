# Python实时行情接入：从环境变量到字段校验、缓存与异常分流

**一句话回答：** 配置凭据后，用quotes.get读取指定证券或市场池，再检查返回字段、价格有效性和时间。实时看板还需要异常分类、缓存及更新时间展示，不能把一次DataFrame返回当成持续实时服务的证明。

## 1. 安装与运行环境

```bash
pip install quantdash pandas
```

使用前核对当前包的Python兼容范围与依赖。材料中的Python3.9+和依赖清单属于当时版本信息，不能只替换品牌就认作当前安装契约。项目应记录实际环境、锁定经过验证的依赖，在升级前检查字段和错误行为。

## 2. 凭据通过环境传递

Linux或macOS shell示例：

```bash
export QUANTDASH_API_KEY="your-api-key"
```

PowerShell的语法不同，以下仅作配置文本展示，不作为bash执行：

```text
$env:QUANTDASH_API_KEY="your-api-key"
```

```python
from quantdash import QuantDash

client = QuantDash()
```

your-api-key是需要由运行环境配置的示例值，不是真实密钥。不要将有效凭据放进Git、网页、截图或日志；报错时记录类型和状态，而不是打印客户端完整配置。

## 3. 获取单只与多只行情

```python
quotes = client.quotes.get(
    symbols=["600519.SH", "000001.SZ", "601318.SH"],
    to_dataframe=True,
)
columns = ["symbol", "last_price", "prev_close", "volume", "ext.name", "ext.change_pct"]
missing = set(columns).difference(quotes.columns)
if missing:
    raise ValueError(f"响应缺少字段: {sorted(missing)}")
print(quotes[columns])
```

symbols保留交易所后缀，避免跨市场代码冲突。to_dataframe负责转换结构，不证明所有扩展列都一定存在；ext.name等名称取决于实际展平方式。查询成功仍需核对请求代码与返回代码，不把缺失证券静默删掉。

## 4. 全A快照与必要字段

```python
quotes = client.quotes.get(universes="CN_Stock", to_dataframe=True)
required = {"symbol", "last_price", "volume"}
missing = required.difference(quotes.columns)
if missing:
    raise ValueError(f"响应缺少字段: {sorted(missing)}")
valid_quotes = quotes.dropna(subset=["last_price"]).copy()
print(f"收到 {len(valid_quotes)} 条有效行情")
```

CN_Stock是当前市场池，不是历史成分档案。接口403表示权限问题，不是合法空行情；少量symbols可查询，也不能据此推断有整个市场池权限。停牌、未开盘或价格缺失应另记状态，不能都补为0。

## 5. 只为明确暂时失败设置重试

```python
from __future__ import annotations
import time
from typing import Any
import pandas as pd
from quantdash import (
    QuantDash, RateLimitError, InternalServerError,
    ConnectionError as QDConnectionError, TimeoutError as QDTimeoutError,
)

RETRYABLE = (RateLimitError, InternalServerError, QDConnectionError, QDTimeoutError)

def load_a_share_quotes(client: QuantDash, retries: int = 3) -> pd.DataFrame:
    if retries < 1:
        raise ValueError("尝试次数必须为正")
    last_error = None
    for attempt in range(retries):
        try:
            result: Any = client.quotes.get(universes="CN_Stock", to_dataframe=True)
            if not isinstance(result, pd.DataFrame) or result.empty:
                raise ValueError("行情响应为空或格式不正确")
            required = {"symbol", "last_price", "prev_close", "volume"}
            missing = required.difference(result.columns)
            if missing:
                raise ValueError(f"缺少字段: {sorted(missing)}")
            return result
        except RETRYABLE as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(2 ** attempt, 30))
    raise RuntimeError("暂时失败在预算内未恢复") from last_error

client = QuantDash()
df = load_a_share_quotes(client)
```

401、403、400和响应格式错误不进入上述白名单。429需要遵守服务端等待建议并降低整体速率，5xx与网络错误也只作有限重试；SDK内部若已重试，外层预算要合并计算。保留上一次缓存可以降级展示，但必须显式标注过期时间，不能伪装新行情。

## 6. 安全计算涨跌幅

```python
import pandas as pd

mask = df["prev_close"].notna() & df["last_price"].notna() & df["prev_close"].gt(0)
df["change_pct_calculated"] = float("nan")
df.loc[mask, "change_pct_calculated"] = (
    df.loc[mask, "last_price"] / df.loc[mask, "prev_close"] - 1
)
df["change_pct_calculated"] = pd.to_numeric(df["change_pct_calculated"], errors="coerce")
```

这个值以小数表达，0.03才是3%。如果接口给出ext.change_pct，应核对它与所用prev_close的参考口径，尤其除权日，不能只因有差异就认定某个值错。缺失或零昨收不参与除法，排名也不要把无行情当成下跌100%。

## 7. 刷新、缓存与观察时间

材料曾描述快照约3秒刷新，不等于今天每条证券有固定3秒时延，更不是逐笔数据。每100毫秒重复请求也不会自动提高上游信息频率。应按实际需求与配额设刷新节奏，多页面共享上游缓存，并保存fetched_at以及可用的数据时间戳。

上游失败时显示“数据暂不可用”和上次更新时间；保留经脱敏的响应样本帮助字段升级回归。请求成功率、内容新鲜度和价格质量是不同指标，不能只看HTTP200。盘前、集合竞价和跨日切换也需要独立定义。

## 8. REST接入只使用已核验基址

材料给出Header鉴权方式，但不能把其他产品域名机械替换为猜测的QuantDash地址。QD_REST_BASE是此示例自定义配置，需从当前正式接入说明核验HTTPS基址，配置缺失就停止；不宣称它是SDK自带环境变量。

```bash
: "${QD_REST_BASE:?请配置已核验的REST HTTPS基址}"
: "${QUANTDASH_API_KEY:?请配置API Key}"
curl --fail-with-body --silent --show-error --get \
  -H "X-API-Key: ${QUANTDASH_API_KEY}" \
  --data-urlencode 'symbols=600519.SH,000001.SZ' \
  "${QD_REST_BASE%/}/v1/quotes"
```

不要把api_key放进公开URL。除鉴权外，还需核对当前路径、GET/POST规则、状态码和JSON结构。本文没有实际连通REST或执行行情查询，代码中的凭据也没有真实值。

## 9. FAQ

**Q：1. 北交所可以使用怎样的代码格式？**

**A：** 材料中的A股范围包含沪深京，北交所代码以.BJ表示，例如430047.BJ这样的格式；具体证券代码、存续状态及当前覆盖仍须核对元数据。

**Q：2. ETF如何查询？**

**A：** 可使用已知ETF标准代码，或在权限允许时查询CN_ETF池。证券交易单位、市场规则和字段可用性不因使用同一方法而自动相同。

**Q：3. 实时快照等于逐笔成交吗？**

**A：** 不等于。固定节奏快照只展示采样状态，不能据此重建完整逐笔成交或委托流，也不构成低延迟交易保证。

**Q：4. 港股与美股怎样接入？**

**A：** 使用符合格式的.HK、.US代码或相应HK_Stock、US_Stock池，并核对市场权限、时区和币种。额度与费用以当前官方说明为准，不作套餐推荐。

## 10. 小结

完整接入链路是凭据、指定证券、市场池、字段校验、错误分流、缓存与时间记录。统一DataFrame减少开发步骤，但真实数据质量和刷新保证仍需要独立观察。

## 11. 参考

[QuantDash Python SDK](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)
