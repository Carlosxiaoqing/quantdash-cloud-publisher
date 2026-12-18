# 首版支持边界

| 范围 | 处理 |
|---|---|
| 离线兼容矩阵 | Ubuntu 24.04 与 Windows Server 2025 上分别覆盖 Python 3.9 和 3.12。Python 3.9 仅用于旧脚本兼容，不建议新环境使用。 |
| 原函数名 | stock_zh_a_hist_em 和 stock_zh_a_hist 指向同一适配器 |
| 日线口径 | daily 固定为 1d；adjust='' 或 'none' 显式转成 'none' |
| 日期 | 显式 YYYYMMDD；上海时区；开始含午夜，结束含末毫秒；排除当日和未来 |
| 标的 | 沪 600/601/603/605/688、深 000/001/002/003/300/301、京 920；代码段不代表已查证标的上市 |
| 数据 | 日期和六位代码；开、收、高、低。不把未知字段补零 |
| 异常 | 错误参数不访问 API；无重试、无备用源；请求失败只返回脱敏摘要 |
| 成交量/额 | 尚未逐字段验证计量单位与历史覆盖，不输出 |
| 线上结论 | 沪、深、京各一个样本通过日线、OHLC 与 20 日均线核验；见 [样本验证报告](validation.md)。不推广为所有标的、历史区间或套餐保证 |

[QuantDash SDK 文档](https://pypi.org/project/quantdash/) / [官方示例](https://github.com/quantdash-net/QuantDash) / [AKShare 更新日志](https://akshare.akfamily.xyz/changelog.html)
