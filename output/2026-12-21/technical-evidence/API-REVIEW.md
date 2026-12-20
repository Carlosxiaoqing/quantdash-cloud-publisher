# 2026-12-21 技术核查与实际范围

已逐条完整读取16个B/I标题与思路及两份当前平台prompt，按实际source_mode写22篇完整新稿，不假造参考全文。官方quantdash 0.1.0版本证据继续取自仓库2026-12-19的既有文件；今天实际阅读models、klines/get与batch/DataFrame转换、quotes、instruments、client及utils。精确wheel与各文件SHA见sdk-source-manifest.json，未重新分发SDK或宣称最新版本。

## 真实核查

- models.py：CompactKlineData必要列式数组和可选prev_close，Period含1w、60m，AdjustType含none/forward/backward；QuoteExt.turnover_rate可选，不能从名称断言历史因子与单位。
- resources/klines.py：显式period/count/adjust转发到v1/klines；原始dict与DataFrame不同。DataFrame含symbol/trade_date/OHLCV等，不复制可选prev_close；缺amount时转换会用0.0，此兜底不当作真实零额。批量转换实际返回代码到DataFrame字典，名称解析可能增加元数据请求。
- resources/quotes.py：原始quotes列表的ext结构，DataFrame展平ext.前缀；日期需由毫秒时间戳按市场时区解释，不能把电脑今天当数据日期。
- resources/instruments.py及models.py Instrument：单码返回dict、name/exchange用于当前展示；未承诺更名历史、发行人跨市场映射或代码沿革。
- client.py：显式max_retries等参数与环境Key说明；utils.py：CN/HK/US市场时区。示例仅使用已核过的客户端合同，不把参数可表达当当前账户覆盖证明。

SDK文档、OpenAPI、价格页及两条Tushare文档均实际访问失败，原始CONNECT403错误见documentation-access.json。该错误是环境访问限制，不宣称服务不可用。候选参考补入已核过的精确quantdash 0.1.0包，仅作内部证据；公共文章只保留固定SDK技术入口。未核实的第三方默认、数字编码和单位没有写成事实。

## 逐题技术取舍

- Sheet2 231：十日价格与一日快照分列，历史因子缺项不回填；turnover_rate单位和daily_basic全字段等价未假定。
- 232：OHLC外连接保留单边日期；舍入仅一致候选，日期错位不自动平移，多日残差不判供应商输赢。
- 233：原价展示、调整研究与个人成本分开；yfinance旧版本及调用设置由真实本地记录恢复，不猜当前默认；人工价格不冒充实际复权算法。
- 234：故障恢复采用自写影子验收状态机，连续阈值为本地示例，不宣称官方容灾，不增加真实调度或网络压力。
- 235：成交many_to_one左连接日K，不改流水金额/行数，订单与成交标识分开，仅上海时区样例。
- 236：仅映射核实OHLC，不猜pre_close、pct_chg、量额单位或盘后量；未知需求显式拒绝，非完整Tushare兼容。
- 237：自有合成输入、独立字面黄金输出与公开配置分层；配置变化、输入变化、无关载荷变化和错列回归分别记录。离线不当在线一致性证明。
- 238：不捏造Baostock数值映射；人工代号仅示范旧业务含义到新枚举的两步转换，真实旧值须有版本依据，未知值无默认。
- 腾讯218：两周人工运行账本、逐字段退出与双源独立预算；逻辑计数不是供应商账单，费用/额度未虚构。
- 219：当前元数据与生效/获知双时间事件表分开；同名不合并、当前name不覆盖历史，未承诺历史更名服务。
- 220：ETF市场价格与个人现金/再投资份额独立；合成无外部资金账本，不等于真实总回报或基金分红/净值API。
- 221：信号可用、委托拟定、下一观测分列；候选open不是成交，缺bar不推断停牌，人工日历不冒充官方日历。
- 222：按symbol分组前值，保留close_raw、前值日期和错误状态；零值/缺值不填0、不裁剪，相邻观测不保证相邻交易日。
- 223：固定快照只扰动未来三根，对照尾随、居中及全表标准化；仅特征依赖检查，不保证整套策略无偏或收盘可成交。
- 224：紧凑数组等长、唯一有序时间键；单行None保留、短数组拒绝，可选列出现也验长；人为损坏不指称API线上故障。
- 225：A股60m仅为可表达请求样例，未保证覆盖或港美历史分钟；Excel按文本保留标识/数值，同一瞬间换时区不误报，不能恢复SDK转浮点前精度。

所有人工断言、SDK联网、回测、图表、Excel写入与导出均未执行。实际运行是写作保存脚本、44段Python AST、141项仓库测试与render；静态复核不冒充运行实测。终审补强可选ext空值、非有限价格和账本金额检查。一次工具编排括号错误未执行命令即修正；禁词扫描对子串“原文件”误触发，改为“输入文件”，未放宽校验或改变输出结构。

量研台使用36小时内独立健康报告自动补链，具体checked_at绑定在逐篇lab_check；不是今天直接站点探测。完整检查点读取双平台公开清单：12项SkillHub均unverified，ClawHub版本清单有数据，但按严格任务匹配本批最终0条体验Skill链接。未人工补链或调整匹配门槛。以上实际结果见quality-review.json的skill_check。
