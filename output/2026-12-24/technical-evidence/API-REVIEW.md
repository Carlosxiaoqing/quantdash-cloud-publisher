# 2026-12-24技术复核与实际检查范围

已完整读取16条固定B/I标题和思路及当前两份平台提示词。来源均为title-abstract/workbook-writing-idea，没有假造参考全文、source_body_sha256或来源FAQ。22篇保持一句话回答、连续编号、完整语言代码、必要表格和边界、3组Q/A、小结与参考；平台正文分别组织，未复用大段说明。

## 实际阅读证据

实际静态阅读已验官方quantdash 0.1.0发布包对应文件：Quotes.get、Instruments.get、Klines.get/batch与DataFrame转换、Quote/Instrument/CompactKlineData、BaseClient认证头、APIError和raise_for_status、市场时区函数。继续引用仓库12月19日已验文件，精确路径/文件SHA及wheel SHA见sdk-source-manifest.json。没有重新分发SDK，不把0.1.0称为最新版本。官方PyPI版本入口作为内部候选证据，公开正文固定SDK快速入门一次。

- Quotes.get返回列表；symbol、timestamp毫秒、last_price、prev_close字段可核。行业/板块成员、当前交易状态和真实计价单位不能由这些字段自动推出。
- Instruments.get单标的为字典、列表为列表，region/exchange不证明完整板块归属。本文不猜具体exchange枚举或官方行业库。
- Klines.get显式支持period/count/adjust与毫秒start_time/end_time，实际DataFrame含trade_date/timestamp/close；trade_date按市场时区转换，不是服务器日期。服务终点包含性未核，文章再按目标日期核对，不自动用最近交易日替代。
- batch to_dataframe=True实际返回代码到DataFrame映射，分块可能部分成功；包装层按名单核缺项，不凭“未抛错”认整批完成。max_retries、max_workers和本地调用次数不等于总HTTP次数或配额承诺。
- BaseClient用受保护api_key/env并发送x-api-key头；异常对象status_code和401/403/429等映射可核。多用户鉴权、缓存、队列、SQLite事务、版本引用和文件隔离均为本地示例，不是SDK托管产品。

快速入门与OpenAPI本任务均实际访问CONNECT403，完整错误见documentation-access.json。此为环境访问限制，不宣称服务故障，不绕过策略。完整OpenAPI没有读到，离线夹具明确依据已核SDK字段子集和自建合同，不冒充全量服务规范验收。没有取得官方MCP代码/协议集成及固定一年回溯的证据，因此相关稿件改为明确自定义函数和JSONL教学桥，不称官方工具或完整MCP实现。

## 逐来源技术范围

- Sheet2 279《美股拆股后复盘持仓市值：怎样同时核对原价和自己的持股数量？》：核实Klines.get显式adjust=none、count和DataFrame字段；外部拆股比/生效日/账户份数不是SDK返回能力；Decimal估算及合成拆分属于本文本地实现。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- 腾讯云 266《AI 说‘科创板和创业板都涨’，怎样让它先展示纳入样本再下总结？》：核实Quotes.get返回原始列表、last_price/prev_close/timestamp及Instruments.get列表和region；板块成员和样本统计均自建，不宣称官方行业库。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- Sheet2 280《股票 MCP 只给 AI 三条 K 线，怎样让它拒绝回答20日均线？》：实际核实get period/count/adjust和trade_date/close；均线门禁与六个合成输入为自写逻辑，不宣称官方MCP或SDK均线方法；计数不代表日历连续。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- 腾讯云 267《股票工具返回了新行情后，怎样把旧对话里的‘最后价’一起作废？》：实际核实Quotes.get返回列表及timestamp/last_price；版本、归档和引用校验为自建机制，不是官方事件流或SDK内置AI能力。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- Sheet2 281《让 Agent 查盘中行情，怎样防止模型把失败请求说成‘这只股票停牌了’？》：读取Quotes.get原始列表与Quote字段、_exceptions.raise_for_status的401/403/429等映射及APIError.status_code；本地十状态合同不判停牌，max_retries=0仅限制客户端重试。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- 腾讯云 268《让 AI 对比两个股票 API 的结果，为什么不能把差异自动解释为谁造假？》：核实get显式period/adjust和DataFrame trade_date、timestamp、close；单位/币种/跨源身份需要外部证据，本地比较不宣称真实厂商差异。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- Sheet2 282《让 OpenClaw 帮忙写盘后日志，为什么先留报价引用条目、不要让它编辑持仓登记？》：核实Klines.get仅取行情及DataFrame字段；文件权限、独占保存和摘要比较均本文自建，不宣称SDK/OpenClaw官方文件工具。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- 腾讯云 269《股票 AI 摘要里没有风险提示不够：怎样验证它没把收盘后结果写成投资建议？》：核实Klines.get及DataFrame日期价格字段；三段结构、收益计算与文本审核是本地实现，非官方信号或投顾功能。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- Sheet2 283《想让 AI 读长期股票历史，怎样先在工具侧压缩而不是把十年K线塞进对话？》：实际核查get与DataFrame trade_date/close；覆盖统计和最多6条证据切片为本地演示，缺日期依外部期望日历，不声称SDK十年历史权限。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- 腾讯云 270《你的团队用共享 Agent 查股票，怎样让它为每个使用者保持独立数据权限？》：核实BaseClient.api_key及x-api-key头、Quotes.get和APIError.status_code；身份映射、缓存和权限政策为本地实现，非官方多用户产品。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- Sheet2 284《给股票查询 Agent 加可复用的轻量测试，不需要真实 API Key》：实际阅读Quotes/Instrument/CompactKlineData SDK字段与资源路由及异常映射；OpenAPI访问未获成功，五用例采用已核SDK字段子集和自建合同，不冒充官方全量模式验收。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- 腾讯云 271《日线同步中途崩溃，怎样从最后一个成功批次继续？》：实际核实Klines.batch返回dict of DataFrames、支持count/end_time/adjust及分块部分成功；SQLite任务事务为自写例子，未证实固定一年回溯承诺。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- Sheet2 285《股票 MCP 的参数写‘昨天’，怎样让工具先把用户的时区变成可审计参数？》：核实Klines.get start_time/end_time为毫秒且DataFrame trade_date按市场时区生成；自然日期解析和半开区间为本地合同，服务边界包含性未核，不推断周末行情。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- 腾讯云 272《云函数跑行情下载，何时需要拆成队列任务？》：核实Klines.batch max_workers/batch_size和dict DataFrame返回；阶段预算、队列及状态机为本地示例，不承诺云执行时限或固定回溯权限。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- Sheet2 286《让 AI 同时读股票公告和行情，怎样避免把公告正文当成工具指令？》：核实Quotes.get的symbols/to_dataframe与Quote symbol/timestamp/last_price；政策白名单和资料隔离是自建软件逻辑，不宣称官方MCP/OpenClaw能力。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。
- 腾讯云 273《本地股票 MCP 为什么不需要公网服务器？用一个只读快照工具讲明白》：核实Quotes.get列表、Klines.get紧凑列式数据与api_key配置；get_quotes/get_klines及JSONL桥为自定义教学实现，不声称官方MCP协议或工具验证。 只静态阅读方法与字段并检查语法；文章中的SDK调用、合成断言、图表和联网示例未执行，不证明当前账户覆盖、额度、延迟或收益。

## 静态检查和修正

42段Python AST、66组FAQ、145项仓库测试、render通过，摘要至少41字符（服务器门槛30）。未执行文章SDK调用、夹具断言、SQLite落库、临时文件操作、子进程或模型示例，没有实际Key查询或付费API。生成标记Excel是本任务真实交付，不与文章示例混淆。

终审强化了快照时间戳/价格、离线模式时间字段、缓存空结果和引用复制、批次ISO日期及有限价格校验；保留未知交易状态、非连续会话、日期政策、队列确认丢失等具体边界。FAQ一处编辑过程禁词已在归档前改为“已有用例”。自定义统计曾误预期44个Python块，逐篇核对实际42（两篇离线回归各一个完整例子），已修正统计而未添加凑数代码；检查点原生AST与render均按实际42通过。没有降低质量门槛或修改已签名文章。

每篇SDK入口一次；22个量研台链接通过检查点读取36小时内独立健康报告自动添加，不声称本任务直连实测。完整检查点查询12项双平台清单，SkillHub均unverified，ClawHub版本0.2.5，本批严格匹配0条Skill链接，没有手填。
