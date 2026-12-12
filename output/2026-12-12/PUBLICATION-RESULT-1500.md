# 2026-12-12 15:00轮真实发布结果

12月12日15:00提交阶段于当日07:16:06 UTC结束；只读回查于北京时间12月13日05:00生成任务恢复时完成，真实观察时间见逐篇checked_at。恢复阶段没有创建草稿、预检或提交，未重复发布；不能把此次回查时间当原提交时间。

原计划11篇，zhihu_a暂停1篇，其余10篇进入预检。通过提交资格检查9篇，取得最终按钮标记9篇。真实回查统计：{"published": 7, "account_paused": 1, "unknown": 3}。

先核对本地与服务器持久收据，再使用现有适配器预检、仅向通过者最终提交，最后独立只读回查。创建草稿、提交动作、审核与确认公开分开记录；stored_receipt不单独作为当前公开证明。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-12_1500_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/172315784) |
| 2026-12-12_1500_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2809184) |
| 2026-12-12_1500_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | 无平台链接 |
| 2026-12-12_1500_B_csdn | CSDN | csdn_b | 已公开 | [公开文章](https://blog.csdn.net/quantdash_cc/article/details/172315806) |
| 2026-12-12_1500_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 未知 | 无平台链接 |
| 2026-12-12_1500_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2115099439257997792) |
| 2026-12-12_1500_C_csdn | CSDN | csdn_c | 未知（提交/公开结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96694965/article/details/172315836) · [编辑/草稿](https://editor.csdn.net/md?articleId=172315836) |
| 2026-12-12_1500_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2809189) |
| 2026-12-12_1500_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2115099862840692805) |
| 2026-12-12_1500_D_csdn | CSDN | csdn_d | 未知（提交/公开结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96639854/article/details/172315851) · [编辑/草稿](https://editor.csdn.net/md?articleId=172315851) |
| 2026-12-12_1500_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2809193) |

## 未完成与真实错误

- 2026-12-12_1500_A_tencent-cloud 原始进程错误：Traceback (most recent call last):   File "<string>", line 163, in <module>   File "<string>", line 150, in run   File "<string>", line 102, in cli   File "/usr/lib/python3.12/subprocess.py", line 550, in run     stdout, stderr = process.communicate(input, timeout=timeout)                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^   File "/usr/lib/python3.12/subprocess.py", line 1209, in communicate     stdout, stderr = self._communicate(input, endtime, timeout)                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^   File "/usr/lib/python3.12/subprocess.py", line 2116, in _communicate     self._check_timeout(endtime, orig_timeout, stdout, stderr)   File "/usr/lib/python3.12/subprocess.py", line 1253, in _check_timeout     raise TimeoutExpired( subprocess.TimeoutExpired: Command '['/home/ubuntu/pi-workspace/.venv-playwright/bin/python', '-m', 'article_publisher', '--root', '/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/15-00/tencent_a', 'publish-draft', '--platform', 'tencent-cloud', '--url', 'https://cloud.tencent.com/developer/article/write-new?draftId=362308']' timed out after 150 seconds ；实际状态以实时回查及原生收据为准。
- 2026-12-12_1500_A_zhihu / zhihu_a：账号暂停，未创建草稿/提交；最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-12_1500_B_tencent-cloud / tencent_b：未知；最终按钮标记False。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 4331, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/15-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261212T070314Z.json
- 2026-12-12_1500_B_tencent-cloud / create-draft.stderr：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 4331, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/15-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261212T070314Z.json
- 2026-12-12_1500_B_tencent-cloud 原始进程错误：Traceback (most recent call last):   File "<string>", line 163, in <module>   File "<string>", line 139, in run   File "<string>", line 107, in cli RuntimeError: create-draft failed; inspect /home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/15-00/tencent_b/create-draft.stderr ；实际状态以实时回查及原生收据为准。
- 2026-12-12_1500_C_csdn / csdn_c：未知；最终按钮标记True。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-12_1500_D_csdn / csdn_d：未知；最终按钮标记True。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。

## 边界与证据

- zhihu_a没有创建平台草稿/预检/提交，暂停配置未改；不按12天自动恢复。全部掘金和知乎D继续禁用。
- production_enabled=false，仅使用固定recurring_authorization与15:00范围，不转投、不补发、不重试未知提交或审核驳回。
- 完整22篇归档、来源、quality-review和原Excel哈希不变，失败/未知仍保持素材已用。
- 本轮只处理15:00独立ID，午间原始收据和未知/草稿结果保持原状，不补发或转投。
- 证据：publication-evidence/1500-*、receipt-history/preflight-1500和commit-1500、final-receipts/，包含逐篇哈希与链接。
- 未调用旧生成器、run-cycle、模型CLI或付费API，未联系DOT，未创建或修改定时任务。
