# 2026-12-22当前状态：两轮发布均已回查

下午4个未知均为A/B/C/D组CSDN：已有原生最终提交标记及返回地址，普通公开页复核均返回HTTP521，公开可见性仍未确认，后续只查原ID，不重投。午间另外4个CSDN未知沿用原13:00回查结果，本轮未重查或修改午间收据；HTTP521不构成审核驳回证据。

2026-12-22两轮已处理并独立回查。下午真实状态{"unknown": 4, "published": 6, "account_paused": 1}，最终按钮标记10篇；全天{"unknown": 8, "published": 12, "account_paused": 2}，最终按钮标记20篇。逐篇文章ID/平台/账号/哈希/实际状态/链接/真实错误见PUBLICATION-RESULT.md、分轮报告、publication-result.json及final-receipts。午间报告与原收据逐字节保留；下文“15:00尚未处理/仅生成”是历史时点，不能覆盖当前结果。

已处理、creating_draft/committing、失败和未知只允许查询，不重复创建或点发布，审核驳回不重投。知乎A两篇持续暂停，无平台草稿/预检/提交，须用户确认恢复；掘金全部及知乎D禁用，不凑数转投。

完整22篇、16来源、内容验收哈希、午间及历史最终收据、原Excel和配置不变。严格Tailscale CONNECT proxy:8088、公钥/HostKeyAlias校验，密钥隐藏；腾讯云沿用已部署新版Markdown适配器，模块前后哈希一致，本轮没有修改或部署服务器代码。production_enabled=false，原每日日程与精确授权不变，无DOT、旧生成器、嵌套模型CLI或付费模型API。

44段Python静态检查、66组FAQ与141项测试属于生成验收；下午最新141项仓库测试通过，见1500-tests.log，正文代码未联网或回测实测。素材台账继续更新，已占用/已生成/失败/未知均已用；当前可选记录腾讯云164、Sheet2 170，跨表唯一305题。main基线为f127167，今天两轮均恢复今晨已验收归档稿；本轮没有改写正文、体验链接、来源或验收哈希，没有重选题或生成新稿。完整生成详情见GENERATION-RESULT.md。

本轮另存10份原生JSON收据和10份bridge-state精确副本，位于 native-receipts/1500，SHA-256与服务器原字节一致；清单 publication-evidence/1500-native-receipt-manifest.json。午间原收据、报告与副本、完整稿件及验收哈希均保持不变。
