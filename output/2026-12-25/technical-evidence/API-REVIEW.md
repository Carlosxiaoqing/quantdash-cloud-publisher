# 2026-12-25 技术复核证据

本次实际读取正本两表各8条标题与写作思路及两份平台Prompt。16个唯一的实际输入，均为 title-abstract/workbook-writing-idea；不伪造参考全文、不填写全文哈希。稿件只引用经核查的候选技术资料；保持既有链接限制，其他真实源码使用以下内部证据，不擅自扩大参考白名单。

## 官方资料及固定版本

- [官方 Python SDK 快速入门](https://docs.quantdash.net/zh-Hans/sdk/python-quickstart)：实际读取初始化、日K线、复权、批量获取、实时行情和元数据。官方文档与归档版本源码均支持按标的读取及日线周期/复权明确指定。Web工具未成功读取完整OpenAPI JSON，页面模板URL未成功打开，因此不把现有SDK字段子集冒充全协议验证，也不声称量研台实际计算部署架构。
- 重新读取12月19日归档的正式SDK 0.1.0 `resources/quotes.py`、`klines.py`、`instruments.py`、`models.py`、`_base_client.py` 及批处理逻辑；10个归档源码SHA均与上一份官方发布包来源manifest匹配，不宣称是最新SDK。小批报价GET路径 /v1/quotes 和鉴权x-api-key来自源码；HTTP 200业务验证是本地实现。K线DataFrame对缺失amount的默认填值不是真实零。
- [迁移首版兼容边界](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md) 和 [新扩展扫描器](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/19b4a6d8dcf872d9b4a36ea13129a79be3cb14ed/src/quantdash_akshare/cli.py) / [README](https://github.com/quantdash-net/quantdash-akshare-adapter/blob/19b4a6d8dcf872d9b4a36ea13129a79be3cb14ed/README.md)：实际核查scan静态AST导入/调用匹配，原严格六列与扩展history边界不同，静态扫描不识别所有动态引用、不能证明等价。
- [官方本地MCP源码，固定commit](https://github.com/quantdash-net/quantdash-mcp/blob/cfcc7fca89b73a184905af542c05508977b513b4/qd_server.py) 及 [README](https://github.com/quantdash-net/quantdash-mcp/blob/cfcc7fca89b73a184905af542c05508977b513b4/README.md)：实际读工具注册get_quotes、get_klines、stdIO启动、输入验证及真实SDK调用；未安装运行MCP客户端，JSON行夹具只是本地教学。
- [官方提醒规则](https://github.com/quantdash-net/quantdash-alerts/blob/7f7c081b34b95e4cd967a892244429baee88a3e9/quantdash_alerts/scenarios/price_levels/rule.py)：实际阅读穿越、cooldown_seconds、notify_if_already_met和乱序/间隔控制；滞回复位带和按渠道回执是稿件自建逻辑。
- [官方盘前筛选Skill](https://github.com/quantdash-net/QuantDash/blob/3c30d04eb0590e6697781ff665f37363edaa6a71/skills/screen-premarket-stocks/SKILL.md)：实际读取CSV入口、必需字段、快照与时间、参数和候选结果边界。五个合成标的只验证作者的简化双门禁，不冒充原工具完整评分。
- 量研台使用仓库独立健康报告（2026-12-24T23:32:33.952629+00:00）的实际检查结果作为补链依据；本次网页工具没有确认页面运行时、Worker或加载数据方式，稿件条件化描述，不声称本次真机或浏览器运行。Skill链接由既有 checkpoint 自动匹配及核验，不手填。

## 逐篇技术范围

- 1300_A_csdn：SDK日线的period、count、adjust=none与trade_date/OHLC字段；迁移器另核；方法技术核验：适配器 CLI 扫描；自写列索引预检；单只不复权已结束日线；适用限制及边界：动态引用、复权、交易量及等价性单独审核。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_A_zhihu：SDK日线的显式不复权及trade_date、close适合作共同窗口对照；方法技术核验：人工消费清单；静态定位；SDK不复权日期对照；适用限制及边界：不要自动补额或推断权限。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_A_tencent-cloud：Quotes.get支持symbols和to_dataframe，快照含last_price、prev_close、timestamp；方法技术核验：SDK快照；本地事件回执与显式拒绝重试；适用限制及边界：超时不等于未送达、无恰好一次承诺。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_B_csdn：Klines.get支持count=30日线及显式不复权；数据列trade_date与close可核；方法技术核验：纯Python计数；实验模板与获权SDK查询分开；适用限制及边界：没有真实数据则示例，不能从缺口补价格。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_B_zhihu：Klines.get日线按市场交易日期返回，前复权与不复权参数可显式指定；方法技术核验：使用量研台模板与本地纯函数；独立日线调用；适用限制及边界：不推断图表对象、不声称真行情或收益。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_B_tencent-cloud：独立SDK客户端可经获权接口取日线并返回trade_date与close；方法技术核验：静态与计算与网络拆分；已加载数据断网实验；SDK日线；适用限制及边界：不确认实际Worker部署或浏览器缓存范围。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_C_csdn：Quotes.get返回报价字段last_price、prev_close、timestamp毫秒；本地滞回不属于SDK；方法技术核验：SDK快照与本地滞回状态机；现有alerts冷却区别；适用限制及边界：快照不代表逐笔；阈值非交易建议。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_C_zhihu：Quotes.get按指定代码返回报价列表，last_price和timestamp可核；方法技术核验：人工滞回复位规则，现有price_levels仅核已读源码；适用限制及边界：不承诺行情连续，不交易，不等同逐笔。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_C_tencent-cloud：单代码GET /v1/quotes、x-api-key及data数组由SDK实现核对；分层合同自建；方法技术核验：SDK /v1/quotes、x-api-key、data；应用合同；适用限制及边界：不冒充官方所有错误码，不把空数据算成功。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_D_csdn：报价及K线SDK方法已核；MCP注册行为另以对应官方源码验证；方法技术核验：实际源码核实MCP get_quotes/get_klines；SDK适配与本地能力分流；适用限制及边界：不能替宿主扩大权限，未验证实际连接。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1300_D_tencent-cloud：Instruments.get单标的/多标的不同形状，symbol、name、region、type；快照独立读取；方法技术核验：Instruments.get与Quotes.get；自写观察区间；适用限制及边界：观测不等于实际生效/退市，不推断状态。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_A_csdn：按CN_Stock取快照、批量日线返回每标的DataFrame映射、前复权参数；方法技术核验：官方screen-premarket-stocks CSV与批量快照日线；本地简化门禁；适用限制及边界：不冒充官方完整评分、不做买卖指令、不证明竞价新鲜。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_A_zhihu：按标的池快照与选定代码批量前复权日线；缺项需自行对账；方法技术核验：合成闸门及官方CSV能力；真实SDK查询分离；适用限制及边界：不将合成收益冒充回测或完整Skill评分。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_A_tencent-cloud：Klines.batch按batch_size拆分且max_workers控制并发，可能部分返回；客户端重试单独设置；方法技术核验：Klines.batch分块返回与本地计量包装；适用限制及边界：不宣称真实计费公式/套餐、SDK版本差异。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_B_csdn：Quotes.get既接受代码列表也支持DataFrame，快照不是逐笔；方法技术核验：SDK按symbol快照；任务预算和权限核对；适用限制及边界：不臆测免费额度/定价/限额、不保证实时。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_B_zhihu：按指定标的代码返回报价，包括last_price、prev_close及timestamp；方法技术核验：官方SDK按代码快照；离线五日预算；适用限制及边界：不编免费配额、响应时效、成本和交易能力。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_B_tencent-cloud：Klines.batch支持period/count/adjust及按标的DataFrame返回，需核缺项；方法技术核验：SDK批量日线与本地递增令牌、完成条件；适用限制及边界：示例单进程模型非分布式保证、交易日期需外部证据。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_C_csdn：Klines.get前复权参数forward，返回trade_date、close及timestamp；方法技术核验：SDK前复权日线；本地高水位及水下区间算法；适用限制及边界：ETF二级市场价格非基金净值，不保证实际收益。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_C_zhihu：ETF代码的前复权交易价格日线使用Klines.get语法，覆盖依权限；方法技术核验：本地回撤区间计算及前复权同窗SDK查询；适用限制及边界：ETF交易价格非实际净值和收益，不能买卖建议。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_C_tencent-cloud：Quotes.get按代码返回报价列表；get_klines的SDK调用与真实工具入口另核官方MCP源码；方法技术核验：官方MCP qd_server.py stdio与工具、SDK实际对应；自写解析教学；适用限制及边界：教学帧不等于完整MCP实现，未验证真实客户端协议。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_D_csdn：Klines.get显式不复权与DataFrame列timestamp、OHLC、volume、amount；部分缺列可能有默认值；方法技术核验：本地启动器与模拟/真实模式，SDK日线字段；适用限制及边界：不打包密钥、不承诺一次安装适配所有系统。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。
- 1500_D_tencent-cloud：Quotes.get快照字段与毫秒时间戳；窗口、事件和回执是本地软件；方法技术核验：报价快照与本地窗口聚合、新旧事件编号；适用限制及边界：不丢原始事件、不声称平台通知能力或证券成交。静态审阅及语法检查，未执行正文命令、不证明账户覆盖或真实收益。

任何示例命令、行情调用、模拟断言、平台操作、实际交易、模型API均未执行；本次依仓库要求检查Python AST、Shell语法和原生内容/回归测试。实际权限、可取版本、行情实时性、固定回溯年限、采购价格与结果不作保证。
