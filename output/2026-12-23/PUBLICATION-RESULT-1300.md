# 2026-12-23 13:00真实发布结果

本轮未完成项：A组CSDN摘要28字符、C组知乎27字符，均低于服务器既有30字符门槛，在prepare-draft拒绝，未建平台草稿或提交；需明确修订再验收，不能自动改原稿或重投。B/C/D组CSDN已有提交标记，但公开页HTTP521，状态保留未知，仅查询。知乎A继续暂停。云端新稿检查和提示词已补齐摘要门槛，143项测试通过，现有22篇签名稿不变，详见SUMMARY-CONTRACT-INCIDENT.md。

本轮原计划11篇，知乎A暂停，其余10账号按授权处理。预检通过8篇，原生最终按钮标记8篇；独立回查：{"failed": 2, "published": 5, "account_paused": 1, "unknown": 3}。

恢复当天完整22篇及哈希绑定验收，先核本地和服务器持久收据；仅对未处理且预检/内容/原生草稿状态通过的子集最终提交一次。草稿创建、预检、提交、审核与公开分开，stored_receipt不单独当公开证据。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-23_1300_A_csdn | CSDN | csdn_a | 失败 | — |
| 2026-12-23_1300_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2818839) |
| 2026-12-23_1300_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | — |
| 2026-12-23_1300_B_csdn | CSDN | csdn_b | 未知（最终结果未确认） | [返回地址，待核实](https://blog.csdn.net/quantdash_cc/article/details/172941865) · [编辑/草稿](https://editor.csdn.net/md?articleId=172941865) |
| 2026-12-23_1300_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2818840) |
| 2026-12-23_1300_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2119056509074141771) |
| 2026-12-23_1300_C_csdn | CSDN | csdn_c | 未知（最终结果未确认） | [返回地址，待核实](https://blog.csdn.net/2601_96694965/article/details/172941896) · [编辑/草稿](https://editor.csdn.net/md?articleId=172941896) |
| 2026-12-23_1300_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2818841) |
| 2026-12-23_1300_C_zhihu | 知乎 | zhihu_c | 失败 | — |
| 2026-12-23_1300_D_csdn | CSDN | csdn_d | 未知（最终结果未确认） | [返回地址，待核实](https://blog.csdn.net/2601_96639854/article/details/172941909) · [编辑/草稿](https://editor.csdn.net/md?articleId=172941909) |
| 2026-12-23_1300_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2818843) |

## 未完成项和真实错误

- 2026-12-23_1300_A_csdn / csdn_a：失败；最终按钮标记False。No verified native draft receipt; inspect existing diagnostics, do not recreate 本轮提交资格未通过，未再次创建或提交；保留真实错误。 服务器prepare-draft摘要长度校验拒绝，未创建平台草稿或执行最终提交。 prepare-draft.stderr: Article validation failed: [{"field": "summary", "code": "too_short", "message": "summary must contain at least 30 characters"}]
- 2026-12-23_1300_A_zhihu / zhihu_a：账号暂停，未创建草稿/提交；最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-23_1300_B_csdn / csdn_b：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。
- 2026-12-23_1300_C_csdn / csdn_c：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。
- 2026-12-23_1300_C_zhihu / zhihu_c：失败；最终按钮标记False。No verified native draft receipt; inspect existing diagnostics, do not recreate 本轮提交资格未通过，未再次创建或提交；保留真实错误。 服务器prepare-draft摘要长度校验拒绝，未创建平台草稿或执行最终提交。 prepare-draft.stderr: Article validation failed: [{"field": "summary", "code": "too_short", "message": "summary must contain at least 30 characters"}]
- 2026-12-23_1300_D_csdn / csdn_d：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。

15:00尚未处理，继续使用当天另一组独立稿件与原ID；不挪入本轮失败或未知文章，不转投凑数。已提交、creating_draft/committing、失败和未知只查询，审核驳回不重投，知乎A须用户确认恢复。

所有原生收据仍在服务器原路径，本地保留preflight/commit返回、bridge/native字段、只读回查、内容SHA256及错误。见final-receipts、receipt-history和publication-evidence/1300-*。腾讯云使用已部署新版Markdown，模块前后哈希一致，本次未改服务器适配器。

严格Tailscale TCP CONNECT proxy:8088、StrictHostKeyChecking=yes、HostKeyAlias=111.229.157.34及可信公钥验证；密钥未输出/入库。production_enabled=false，原Excel、完整稿/来源/验收、配置及历史最终收据字节保持不变。无DOT、旧生成器、嵌套模型CLI或付费模型API，无新增或修改日程。

本轮另存8份原生JSON收据和8份bridge-state精确副本，位于 native-receipts/1300，SHA-256与服务器原字节一致；清单 publication-evidence/1300-native-receipt-manifest.json。历史原收据、报告与副本、完整稿件及验收哈希均保持不变。
