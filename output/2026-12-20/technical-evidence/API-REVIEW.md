# 2026-12-20 技术核查与范围

实际阅读现有官方 quantdash 0.1.0 对应源码，文件哈希及 wheel 身份见 sdk-source-manifest.json，未宣称为最新发布版本。原始证据保留于 2026-12-19，今天没有再次复制 SDK 源码。SDK 说明与报价页面的访问错误原样见 documentation-access.json、additional-documentation-access.json：CONNECT 403 是本执行环境阻断，不是服务不可用或套餐结论。

## 已核实的客户端合同

- client.py、_base_client.py：显式 api_key/base_url 优先，默认 api.quantdash.net；环境 QUANTDASH_API_KEY；认证头 x-api-key；max_retries=0 不执行 SDK 内部重试。SDK 内部重试不读取顶层 retry_after_ms。本文 203 的等待提示处理属于自写 REST 包装层，并保留尝试与逻辑任务两层编号。
- resources/quotes.py、models.py：quotes.get 可接代码列表，原始列表与 DataFrame 形态不同；单价/昨收/时间戳是可核实字段。时间戳按毫秒处理；具体市场数量单位、成交量累积口径、字段完整性、额度和实时性不可由模型字段推断。SDK JSON 普通浮点后转 Decimal 不能恢复已丢精度。
- resources/klines.py：1d、count、起止毫秒、none/forward/backward 与 DataFrame/批量字典实现；DataFrame 含 trade_date/trade_time/OHLCV，不拷贝可选 prev_close，缺失 amount 的转换会使用 0.0。批量结果字典按各代码独立验收；名称解析可能产生额外元数据请求。文章按来源限定实际口径，不声称账户覆盖。
- resources/instruments.py：单代码 get 返回 dict/空 dict，多代码返回 list；name/exchange 可作样本身份核对，不能冒充模糊搜索、发行人跨市场映射或交易日历。
- _exceptions.py：APIError.status_code 与 401/403/429 路径；不打印完整异常、响应头/正文或 Key。日志示例用显式假值演示遮盖，不声称万能扫描器。
- utils.py：CN/HK/US 市场时区转换有实现。本文午休、节假日与两周日期表均是独立的本地演示配置，不是 SDK 官方日历。

## 逐题人工复核

Sheet2 216：Decimal 解析原始 JSON、展示与比较分离；217：认证、URL、异常统一日志出口；218：小样本快照/日线探活分开；219：人工日历与半开时段；220：累积量前提、迟到/跨日/修订分段；221：公开白名单、固定实际 SDK 版本、市场和代码检查；222：三个市场独立错误保留；223：应用自定容量与无重试逻辑调用预算，元数据另计。

腾讯云 170 完整来源：保留 OHLCV、清洗、收益、MA、MACD 12/26/9、SMA RSI 6/14（不是 Wilder）、Boll 20/ddof=1、成交量均线、交叉事件与五股批量；修正固定历史切片描述、预热与零分母、批量字典、事件不是仓位。来源没有独立 FAQ，不为模板新增；行内排错与限制功能保留。

腾讯云 203：每次尝试与逻辑结果分开；204：CSV SHA 只作内容身份，自建 schema/旁车与独立期望口径；205：期望/实际装入/请求清单三层；206：未运行与运行空值账本；207：严格三个程序生成文件与合成行情、许可边界；208：冻结旧字段与 SDK 原始字段两个适配器，同一合成夹具比较，不猜真实价格；209：展示副本标签唯一，上一根日 K 为本地 shift，禁止冒充原生 prev_close。

各思路篇 3 组 Q/A；CSDN/知乎分别撰写问题、解释和结尾，只共享必要事实/代码。API 调用、断言、文件导出、图表、回测均未执行。实际执行仅生成脚本、AST、bash -n、JSON 校验和仓库测试，不将静态校验当运行或账户权限实测。

## 候选参考与真实来源

15 个思路来源保留原工作表、行号、标题与 I 列完整思路，候选补入已实际核过的官方 0.1.0 包作为内部证据；不生成假全文哈希。公共文章文末固定 SDK 快速入门，内部包 URL 不出现在公共正文。腾讯云 207 另外保留用户思路提供的官方 SDK-NOTICE 精确 URL；已实际读到 957 bytes 的官方 raw 内容，并保存 sdk-notice.txt。示例仓库 MIT 不自动覆盖单独 SDK、API/服务、行情与再分发，不给法律结论。

旧白名单误拒绝这一个已核实的官方文件。pipeline.py 只增加该精确路径，不允许任意 GitHub 链接；新增测试拒绝其他文件、其他 owner、近似域名和查询参数。保持每来源至多 4 个候选参考：207 移除未使用的 akshare 候选，加入许可文件。正文仍 1–2 个技术参考。

已修正的执行过程错误：203 临时写作脚本括号 SyntaxError 在保存稿件前修复；207 阶段校验的参考白名单错误已按上项修复。221 终审补强列表类型、代码格式及市场白名单，之后重新静态验收。没有因此跳过任何内容门槛。

量研台由检查点读取独立报告自动处理；本地 CONNECT 错误不能用于省略入口。SkillHub 仅由完整检查点自动核验，未确认链接不手工补入，具体真实结果见 quality-review.json 的 skill_check。
