# 腾讯云A/B初始化修复与原稿恢复

用户明确授权：先排查A/B、修复并同步服务器，验证后处理2026-12-23下午两篇，先核草稿避免重复。此授权仅覆盖原ID `2026-12-23_1500_A_tencent-cloud` 和 `2026-12-23_1500_B_tencent-cloud`，不覆盖其他失败或未知稿件。production_enabled=false，账号暂停、日程及稿件内容不变。

## 已确认的问题和证据限制

- A在填写标题/正文前，空白写作页地址检查拒绝：`Expected the blank Tencent compose page; refusing editor migration`。
- B在同一初始化阶段45秒内未取得唯一可用Markdown模型：`Tencent native Markdown editor did not become uniquely ready`。
- 原失败目录没有保存当时URL/控件数量，不能事后断言具体跳转地址、账号掉线或平台改版。只读复现时两账号均约2秒正常就绪，历史异常未重现。错误分支已定位，唯一历史触发原因仍未证实。
- 代码确认父类用`--restore-last-session`恢复浏览器并沿用`context.pages[0]`。新任务可能与该页的会话恢复导航相互影响；这是已修复的初始化风险，不把它冒充两次历史失败已经实证的唯一根因。

## 修复与实际部署

新版适配器在原账号context内新开任务页，避免复用恢复出的标签页；退出时关闭任务页。既有认证profile继续使用，不导出凭据，不清空用户草稿。初始化失败保存去敏host/path、query键名、文档状态及标题/模型数量，不记录URL参数值、标题、正文或Cookie。

空白页/非空页保护、已有draftId拒绝、唯一完整Markdown模型、正文逐字校验、代码语言检查和一次最终点击保护保持。没有新增自动重复保存/提交或把creating_draft当作可直接重试的逻辑。父类create_draft/publish_draft和工厂配置未改。

145项仓库测试通过；新增测试验证恢复标签页隔离和诊断去敏。A/B各两轮候选模块真实全文、发布设置和最终按钮就绪验证均通过，保存/提交写请求拦截；部署后实际导入安装模块，两账号再次验证通过。这些检查本身没有平台草稿/提交。

持有腾讯云平台锁，校验旧SHA、备份后原子替换，导入/保护检查失败则回滚。部署前SHA `ac8e1f4d9d9478b61e59e2107fcfdef7a56f233c732064e24a006c7091094b93`；部署后SHA `27327bc91b46bb3f8f7aecedde45dbe299872d4184a49b6c19f8771fcd18f8b4`。服务器备份`data/adapter-backups/tencent-ab-20261223/`。136份既有任务配置、329份原生收据和父模块SHA未变。部署及验证见`evidence/tencent-ab-editor-2026-12-23/`。

## 查重与恢复边界

恢复前两次完整查重：A169篇文章/3篇草稿，B115篇文章/2篇草稿，两个草稿接口的数量和ID一致，目标精确及规范化标题匹配均0。原bridge停在creating_draft、无native receipt，未进入最终提交。原稿、summary及内容哈希一致后，按本次授权备份原目录，一次性恢复prepared。服务器authorization marker阻止再次消费；原失败证据保留在远端recovery-backups及本地恢复目录before。

仅对这两篇按原稿创建草稿并预检，各取得唯一未提交原生收据，解析正文哈希核对通过后各最终提交一次。真实结果和公开链接以[恢复结果](../output/2026-12-23/recoveries/tencent-ab-20261223/RESULT.md)、最终收据及只读查询为准。已提交或未知不得再次消费本授权。原15:00报告保留历史时点，最新结果由恢复报告和当天STATUS覆盖。

本轮不处理CSDN未知、午间摘要不足稿及暂停账号，不联系DOT、不运行旧生成器，不修改原Excel、签名稿和验收。
