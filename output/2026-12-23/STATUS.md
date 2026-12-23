# 2026-12-23当前状态：两轮发布均已回查

## 最新恢复：2026-12-23腾讯云A/B已公开

用户明确要求修复并同步服务器、验证后处理这两篇。原ID2026-12-23_1500_A_tencent-cloud和2026-12-23_1500_B_tencent-cloud已各提交一次并独立确认公开：A2819171、B2819172。恢复前两次完整查重无目标；发布后A169→170、B115→116，每个标题只一条匹配且无同标题草稿。恢复授权已消费，后续只查不重投。原失败现场/收据在recoveries/tencent-ab-20261223/before及服务器recovery-backups，本次没有覆盖原15:00报告或其他20份最终收据。

新版适配器改用任务独立标签页，避免复用恢复会话首个标签；补齐去敏初始化诊断。实际已部署SHA27327bc91b46bb3f8f7aecedde45dbe299872d4184a49b6c19f8771fcd18f8b4，145项测试、A/B候选四轮和安装模块两轮完整预检通过。历史异常没有复现，原时点缺失URL/模型现场，不能宣称已证实唯一触发原因或保证以后不失败。详见docs/TENCENT-AB-EDITOR-2026-12-23.md。

最新全天{"failed": 2, "published": 11, "account_paused": 2, "unknown": 7}，最终按钮标记18篇；详见当天PUBLICATION-RESULT.md及恢复RESULT。7个CSDN未知沿用原收据，本轮未重查/重投。午间两篇摘要不足仍需明确修订，知乎A持续暂停。原稿/来源/质量验收、原Excel、授权、日程与production_enabled=false未改，无DOT、旧生成器或付费模型API。下文原下午结果为恢复之前的历史时点。

下午A/B/C/D四篇CSDN均已有最终提交标记和返回地址，但普通公开HTTP检查均为521，无法确认公开，保留未知；HTTP521不是审核驳回证据，仅查询不重投。

下午腾讯云A创建阶段返回Expected the blank Tencent compose page; refusing editor migration；腾讯云B返回Tencent native Markdown editor did not become uniquely ready。两者bridge均停在creating_draft且无可验证原生草稿收据，未进入最终提交；创建结果保留未知，只读查询，不自动重建。腾讯云C/D新版Markdown预检通过，其余账号以逐篇真实结果为准。

午间A组CSDN和C组知乎因摘要低于服务器30字符门槛在prepare-draft拒绝，未建草稿/提交；需用户明确修订后再验收，不能自动改写或补发。午间3个CSDN未知保留原收据仅查询。云端新稿摘要检查已补齐，143项测试通过；本批下午摘要均达到门槛，原签名稿未改。详见SUMMARY-CONTRACT-INCIDENT.md。

2026-12-23两轮已处理并独立回查。下午真实状态{"unknown": 6, "account_paused": 1, "published": 4}，最终按钮标记8篇；全天{"failed": 2, "published": 9, "account_paused": 2, "unknown": 9}，最终按钮标记16篇。逐篇文章ID/平台/账号/哈希/实际状态/链接/真实错误见PUBLICATION-RESULT.md、分轮报告、publication-result.json及final-receipts。午间报告与原收据逐字节保留；下文“15:00尚未处理/仅生成”是历史时点，不能覆盖当前结果。

已处理、creating_draft/committing、失败和未知只允许查询，不重复创建或点发布，审核驳回不重投。知乎A两篇持续暂停，无平台草稿/预检/提交，须用户确认恢复；掘金全部及知乎D禁用，不凑数转投。

完整22篇、16来源、内容验收哈希、午间及历史最终收据、原Excel和配置不变。严格Tailscale CONNECT proxy:8088、公钥/HostKeyAlias校验，密钥隐藏；腾讯云沿用已部署新版Markdown适配器，模块前后哈希一致，本轮没有修改或部署服务器代码。production_enabled=false，原每日日程与精确授权不变，无DOT、旧生成器、嵌套模型CLI或付费模型API。

44段Python静态检查、66组FAQ与141项测试属于生成验收；下午最新143项仓库测试通过，见1500-tests.log，正文代码未联网或回测实测。素材台账继续更新，已占用/已生成/失败/未知均已用；当前可选记录腾讯云148、Sheet2 154，跨表唯一289题。main基线为d64a8d9，今天两轮均恢复今晨已验收归档稿；本轮没有改写正文、体验链接、来源或验收哈希，没有重选题或生成新稿。完整生成详情见GENERATION-RESULT.md。

本轮另存8份原生JSON收据和10份bridge-state精确副本，位于 native-receipts/1500，SHA-256与服务器原字节一致；清单 publication-evidence/1500-native-receipt-manifest.json。午间原收据、报告与副本、完整稿件及验收哈希均保持不变。

补充匿名核查：两篇均无Cookie HTTP200且H1与批准标题一致，无审核提示。B第一次发布后清单status=0/hostStatus=1，17:40复查创作者页已明确“已发布”，status=2/hostStatus=2；原始观察分别保留，不将过渡状态抹去。证据evidence/tencent-ab-editor-2026-12-23/public_check.json。
