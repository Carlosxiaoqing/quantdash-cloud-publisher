# 2026-12-17 15:00真实发布结果

本轮原计划11篇，知乎A暂停，其余10账号按授权处理。预检通过10篇，原生最终按钮标记10篇；独立回查：{"unknown": 4, "published": 6, "account_paused": 1}。

恢复当天完整22篇及哈希绑定验收，先核本地和服务器持久收据；仅对未处理且预检/内容/原生草稿状态通过的子集最终提交一次。草稿创建、预检、提交、审核与公开分开，stored_receipt不单独当公开证据。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-17_1500_A_csdn | CSDN | csdn_a | 未知（最终结果未确认） | [返回地址，待核实](https://blog.csdn.net/weixin_45515140/article/details/172625249) · [编辑/草稿](https://editor.csdn.net/md?articleId=172625249) |
| 2026-12-17_1500_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2813798) |
| 2026-12-17_1500_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | — |
| 2026-12-17_1500_B_csdn | CSDN | csdn_b | 未知（最终结果未确认） | [返回地址，待核实](https://blog.csdn.net/quantdash_cc/article/details/172625274) · [编辑/草稿](https://editor.csdn.net/md?articleId=172625274) |
| 2026-12-17_1500_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2813802) |
| 2026-12-17_1500_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2116912761389302682) |
| 2026-12-17_1500_C_csdn | CSDN | csdn_c | 未知（最终结果未确认） | [返回地址，待核实](https://blog.csdn.net/2601_96694965/article/details/172625308) · [编辑/草稿](https://editor.csdn.net/md?articleId=172625308) |
| 2026-12-17_1500_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2813810) |
| 2026-12-17_1500_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2116913228597012231) |
| 2026-12-17_1500_D_csdn | CSDN | csdn_d | 未知（最终结果未确认） | [返回地址，待核实](https://blog.csdn.net/2601_96639854/article/details/172625355) · [编辑/草稿](https://editor.csdn.net/md?articleId=172625355) |
| 2026-12-17_1500_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2813817) |

## 未完成项和真实错误

- 2026-12-17_1500_A_csdn / csdn_a：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。
- 2026-12-17_1500_A_zhihu / zhihu_a：账号暂停，未创建草稿/提交；最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-17_1500_B_csdn / csdn_b：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。
- 2026-12-17_1500_C_csdn / csdn_c：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。
- 2026-12-17_1500_D_csdn / csdn_d：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。

本轮处理结束，两轮原稿均已处理；不将任何失败或未知稿件转投或重投。已提交、creating_draft/committing、失败和未知只查询，审核驳回不重投，知乎A须用户确认恢复。

所有原生收据仍在服务器原路径，本地保留preflight/commit返回、bridge/native字段、只读回查、内容SHA256及错误。见final-receipts、receipt-history和publication-evidence/1500-*。腾讯云使用已部署新版Markdown，模块前后哈希一致，本次未改服务器适配器。

严格Tailscale TCP CONNECT proxy:8088、StrictHostKeyChecking=yes、HostKeyAlias=111.229.157.34及可信公钥验证；密钥未输出/入库。production_enabled=false，原Excel、完整稿/来源/验收、配置及历史最终收据字节保持不变。无DOT、旧生成器、嵌套模型CLI或付费模型API，无新增或修改日程。
