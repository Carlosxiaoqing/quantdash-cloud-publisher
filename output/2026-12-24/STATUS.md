# 2026-12-24当前状态：两轮发布均已回查

## 最新恢复：2026-12-24 15点A组CSDN已补发

用户本次明确授权后，原ID2026-12-24_1500_A_csdn按原稿/来源/内容哈希提交一次，后台已发布列表462→463，唯一目标173000844、status=1，草稿仍11且无同标题。后台已发布状态已核实，普通公开页自动回查未确认，原unknown查询保留，不能称匿名HTTP200验收。恢复授权已消费，后续只查询。原失败现场、报告和收据在recoveries/csdn-a-20261224/before及服务器recovery-backups；其他21份当日最终收据、午间及原下午报告未变。详情同目录RESULT.md与当天PUBLICATION-RESULT.md。

服务器CSDN分类选择器补丁已部署，SHA d4ef701bf248faea70aebf9bbdd0aecadf84117431a2c18407c052d61e8221b6；150项测试、候选两轮和安装版一轮无写完整预检通过。等待2秒改为15秒、保持单次点击与分类回读，失败补去敏诊断；旧异常未复现，不保证今后零失败。详见docs/CSDN-COLUMN-PICKER-2026-12-24.md。昨天13点摘要不足稿未补发；今日13点和昨日15点在本次后台只读列表可见已发布，独立观察保留，不改历史收据。

模型设置新要求：用户要求后续文章生成及13/15点发布任务改为6.3 astra、思考medium。实际切换尚未完成：任务工具无模型/思考修改字段，云浏览器设置入口无法操作；config/automation-model-request.json明确pending_task_settings_change，需任务设置页完成并回查，不能宣称已生效或通过改prompt替代模型设置。原三个任务时间、正文、启用状态均未改。production_enabled=false和知乎A暂停不变，未联系DOT、运行旧生成器/模型CLI/付费API或创建日程。

下午15:00原计划11篇：6篇已公开、4篇未知、知乎A暂停1篇；预检通过9篇，最终提交标记9篇。全天22篇当前为12公开、8未知、2暂停，最终提交标记19篇。逐篇ID、平台、账号、来源/内容哈希、真实状态、链接和错误见PUBLICATION-RESULT.md、两份分轮报告、publication-result.json及final-receipts。

下午6篇公开为腾讯云A/B/C/D和知乎B/C；腾讯云4篇另外通过无Cookie HTTP200及精确H1匹配。当前已部署新版Markdown适配器SHA为27327bc91b46bb3f8f7aecedde45dbe299872d4184a49b6c19f8771fcd18f8b4，本轮前后相同，没有修改或部署代码。

下午未完成项分开处理：A组CSDN创建阶段报 `CSDN category column picker did not open`，bridge停在creating_draft，无可核验原生草稿收据，未进入最终提交；创建结果记未知，不自动重建。B/C/D组CSDN各有最终提交标记和返回地址，普通公开页检查均HTTP521，公开可见性未知；HTTP521不证明审核驳回。上述4篇只允许查询，不再次创建或点击发布。午间4篇CSDN未知保留原字节，本轮没有重查或混入补发。

知乎A两篇持续暂停，没有平台草稿、预检或提交，须用户确认才恢复；不按12天自动解禁，不转投凑数。全部掘金和知乎D仍禁用。原每日日程、精确授权及production_enabled=false未变。无DOT、旧生成器、模型CLI、付费API或新日程。

恢复今晨5865056归档的原22篇和16来源，main基线7a7dc48；本轮未重选题、生成、改稿、改链接或重新签名。145项仓库测试、render和9篇服务器正文/原生草稿身份核对通过；712个保护文件前后SHA不变，包括完整稿、来源、验收、原Excel、配置、午间及历史成果。生成验收的42段Python AST、66组FAQ与145项测试只代表静态检查，文章代码未执行或回测实测。

本轮保留9份原生JSON和10份bridge-state精确副本，服务器原字节SHA匹配，清单publication-evidence/1500-native-receipt-manifest.json；A组CSDN只有bridge-state，无原生收据。严格Tailscale CONNECT proxy:8088、StrictHostKeyChecking=yes、HostKeyAlias=111.229.157.34及可信公钥验证通过，密钥未输出或入库。

素材台账和已用标记Excel已同步；原Excel只读，已占用/生成/失败/未知/暂停未发及同名题均已用。当前可选腾讯云132、Sheet2 141，跨表唯一273题。完整生成详情GENERATION-RESULT.md；下文尚未发布或平台动作0属于早先时点，不能覆盖本轮真实结果。

## A组CSDN两天漏发核对：2026-12-24 15:35后只读诊断

昨天13:00缺稿是摘要28<30，被prepare-draft拒绝；新稿摘要门槛已修复，但旧稿未修订或补发。今天15:00完整稿已生成，CSDN分类选择器报错，停在显式保存草稿之前，没有原生草稿ID、未进入最终提交；是否平台自动保存仍须查重，不能直接重建。服务器分类选择器点击后名义等待约2秒，历史没有截图/DOM，具体触发条件未证实；该CSDN脚本本次未修改或部署，腾讯云补丁不能覆盖它。

详情与4篇原ID核对见 `output/2026-12-24/diagnostics/csdn-a-two-days/RESULT.md`。昨日15点/今日13点已有提交标记与文章地址，原HTTP521未知收据保留。此次平台动作0，未重发或改任何原稿/收据；原日程和production_enabled=false不变。
