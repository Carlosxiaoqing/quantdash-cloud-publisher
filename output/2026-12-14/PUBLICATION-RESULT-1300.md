# 2026-12-14 第一批临时恢复发布结果（逻辑13:00）

本报告为用户要求完成22篇后立即补发的实际执行；最终提交始于北京时间17:22，回查于17:33完成。原13:00缺稿任务没有发布，其JSON与恢复前报告保留。

原计划11篇，zhihu_a暂停1篇，其余10篇进入预检。通过提交资格检查10篇，取得最终按钮标记10篇。真实回查统计：{"published": 7, "account_paused": 1, "unknown": 3}。

先核对本地与服务器持久收据，再使用现有适配器预检、仅向通过者最终提交，最后独立只读回查。创建草稿、提交动作、审核与确认公开分开记录；stored_receipt不单独作为当前公开证明。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-14_1300_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/172437641) |
| 2026-12-14_1300_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2810526) |
| 2026-12-14_1300_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | 无平台链接 |
| 2026-12-14_1300_B_csdn | CSDN | csdn_b | 未知（提交/公开结果待确认） | [公开地址（待核实）](https://blog.csdn.net/quantdash_cc/article/details/172437672) · [编辑/草稿](https://editor.csdn.net/md?articleId=172437672) |
| 2026-12-14_1300_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2810536) |
| 2026-12-14_1300_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2115858347836626542) |
| 2026-12-14_1300_C_csdn | CSDN | csdn_c | 未知（提交/公开结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96694965/article/details/172437709) · [编辑/草稿](https://editor.csdn.net/md?articleId=172437709) |
| 2026-12-14_1300_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2810543) |
| 2026-12-14_1300_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2115858765979436509) |
| 2026-12-14_1300_D_csdn | CSDN | csdn_d | 未知（提交/公开结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96639854/article/details/172437752) · [编辑/草稿](https://editor.csdn.net/md?articleId=172437752) |
| 2026-12-14_1300_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2810548) |

## 未完成与真实错误

- 2026-12-14_1300_A_zhihu / zhihu_a：账号暂停，未创建草稿/提交；最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-14_1300_B_csdn / csdn_b：未知；最终按钮标记True。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-14_1300_C_csdn / csdn_c：未知；最终按钮标记True。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-14_1300_D_csdn / csdn_d：未知；最终按钮标记True。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。

## 边界与证据

- zhihu_a没有创建平台草稿/预检/提交，暂停配置未改；不按12天自动恢复。全部掘金和知乎D继续禁用。
- production_enabled=false，仅使用固定recurring_authorization与用户本次临时恢复的13:00范围，不转投、不额外补发、不重试未知提交或审核驳回。
- 完整22篇归档、来源、quality-review和原Excel哈希不变，失败/未知仍保持素材已用。
- 第二批逻辑15:00按用户本次授权移至今天17:30，稿件与原ID保留；不以本轮缺额改写后续计划。
- 证据：publication-evidence/1300-*、receipt-history/preflight-1300和commit-1300、final-receipts/，包含逐篇哈希与链接。
- 未调用旧生成器、run-cycle、模型CLI或付费API，未联系DOT；原日常三任务未改，仅按用户要求创建今天17:30单次临时任务。
