# 2026-12-13 13:00轮真实发布结果

原计划11篇，zhihu_a暂停1篇，其余10篇进入预检。通过提交资格检查8篇，取得最终按钮标记8篇。真实回查统计：{"published": 5, "account_paused": 1, "unknown": 5}。

先核对本地与服务器持久收据，再使用现有适配器预检、仅向通过者最终提交，最后独立只读回查。创建草稿、提交动作、审核与确认公开分开记录；stored_receipt不单独作为当前公开证明。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-13_1300_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/172369927) |
| 2026-12-13_1300_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2809606) |
| 2026-12-13_1300_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | 无平台链接 |
| 2026-12-13_1300_B_csdn | CSDN | csdn_b | 未知（提交/公开结果待确认） | [公开地址（待核实）](https://blog.csdn.net/quantdash_cc/article/details/172369967) · [编辑/草稿](https://editor.csdn.net/md?articleId=172369967) |
| 2026-12-13_1300_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 未知 | 无平台链接 |
| 2026-12-13_1300_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2115433045687788149) |
| 2026-12-13_1300_C_csdn | CSDN | csdn_c | 未知（提交/公开结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96694965/article/details/172370051) · [编辑/草稿](https://editor.csdn.net/md?articleId=172370051) |
| 2026-12-13_1300_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2809607) |
| 2026-12-13_1300_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2115433474459025721) |
| 2026-12-13_1300_D_csdn | CSDN | csdn_d | 未知（提交/公开结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96639854/article/details/172370121) · [编辑/草稿](https://editor.csdn.net/md?articleId=172370121) |
| 2026-12-13_1300_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 未知 | 无平台链接 |

## 未完成与真实错误

- 2026-12-13_1300_A_zhihu / zhihu_a：账号暂停，未创建草稿/提交；最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-13_1300_B_csdn / csdn_b：未知；最终按钮标记True。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_B_tencent-cloud / tencent_b：未知；最终按钮标记False。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 3079, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T050852Z.json
- 2026-12-13_1300_B_tencent-cloud / create-draft.stderr：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 3079, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T050852Z.json
- 2026-12-13_1300_B_tencent-cloud 原始进程错误：Traceback (most recent call last):   File "<string>", line 163, in <module>   File "<string>", line 139, in run   File "<string>", line 107, in cli RuntimeError: create-draft failed; inspect /home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_b/create-draft.stderr ；实际状态以实时回查及原生收据为准。
- 2026-12-13_1300_C_csdn / csdn_c：未知；最终按钮标记True。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_D_csdn / csdn_d：未知；最终按钮标记True。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_D_tencent-cloud / tencent_d：未知；最终按钮标记False。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 5533, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_d/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T051253Z.json
- 2026-12-13_1300_D_tencent-cloud / create-draft.stderr：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 5533, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_d/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T051253Z.json
- 2026-12-13_1300_D_tencent-cloud 原始进程错误：Traceback (most recent call last):   File "<string>", line 163, in <module>   File "<string>", line 139, in run   File "<string>", line 107, in cli RuntimeError: create-draft failed; inspect /home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_d/create-draft.stderr ；实际状态以实时回查及原生收据为准。

## 边界与证据

- zhihu_a没有创建平台草稿/预检/提交，暂停配置未改；不按12天自动恢复。全部掘金和知乎D继续禁用。
- production_enabled=false，仅使用固定recurring_authorization与13:00范围，不转投、不补发、不重试未知提交或审核驳回。
- 完整22篇归档、来源、quality-review和原Excel哈希不变，失败/未知仍保持素材已用。
- 15:00尚未执行，下午稿件与原计划保留；不以本轮缺额改写后续计划。
- 证据：publication-evidence/1300-*、receipt-history/preflight-1300和commit-1300、final-receipts/，包含逐篇哈希与链接。
- 未调用旧生成器、run-cycle、模型CLI或付费API，未联系DOT，未创建或修改定时任务。
