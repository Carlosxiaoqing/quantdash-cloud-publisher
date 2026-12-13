# 2026-12-13 当前状态

完整稿22/22篇按full-source-r1归档，16条固定来源，正文3079–6459字符、79组FAQ。render及来源/内容哈希检查通过。05:00归档时点记录在generation-run.json与generation-validation.json，其平台动作0不覆盖本轮午间执行。

13:00原计划11篇，知乎A暂停1篇，其他10篇预检；通过提交资格检查8篇，原生最终按钮标记8篇。真实统计：{"published": 5, "account_paused": 1, "unknown": 5}。15:00尚未执行。

逐篇链接、状态和真实错误见PUBLICATION-RESULT-1300.md、publication-result-1300.json及final-receipts/。预检、最终提交和独立只读回查证据在publication-evidence/1300-*，原始收据分阶段保存在receipt-history/。创建成功不等于公开，stored_receipt不能单独当实时证据。

## 当前逐篇状态

| 文章ID | 账号 | 当前实际状态 |
| --- | --- | --- |
| 2026-12-13_1300_A_csdn | csdn_a | 已公开 |
| 2026-12-13_1300_A_tencent-cloud | tencent_a | 已公开 |
| 2026-12-13_1300_A_zhihu | zhihu_a | 账号暂停，未创建草稿/提交 |
| 2026-12-13_1300_B_csdn | csdn_b | 未知 |
| 2026-12-13_1300_B_tencent-cloud | tencent_b | 未知 |
| 2026-12-13_1300_B_zhihu | zhihu_b | 已公开 |
| 2026-12-13_1300_C_csdn | csdn_c | 未知 |
| 2026-12-13_1300_C_tencent-cloud | tencent_c | 已公开 |
| 2026-12-13_1300_C_zhihu | zhihu_c | 已公开 |
| 2026-12-13_1300_D_csdn | csdn_d | 未知 |
| 2026-12-13_1300_D_tencent-cloud | tencent_d | 未知 |
| 2026-12-13_1500_A_csdn | csdn_a | 已生成，15:00尚未执行 |
| 2026-12-13_1500_A_tencent-cloud | tencent_a | 已生成，15:00尚未执行 |
| 2026-12-13_1500_A_zhihu | zhihu_a | 仅归档，账号暂停 |
| 2026-12-13_1500_B_csdn | csdn_b | 已生成，15:00尚未执行 |
| 2026-12-13_1500_B_tencent-cloud | tencent_b | 已生成，15:00尚未执行 |
| 2026-12-13_1500_B_zhihu | zhihu_b | 已生成，15:00尚未执行 |
| 2026-12-13_1500_C_csdn | csdn_c | 已生成，15:00尚未执行 |
| 2026-12-13_1500_C_tencent-cloud | tencent_c | 已生成，15:00尚未执行 |
| 2026-12-13_1500_C_zhihu | zhihu_c | 已生成，15:00尚未执行 |
| 2026-12-13_1500_D_csdn | csdn_d | 已生成，15:00尚未执行 |
| 2026-12-13_1500_D_tencent-cloud | tencent_d | 已生成，15:00尚未执行 |

## 未完成与重跑保护

- 2026-12-13_1300_A_zhihu：账号暂停，未创建草稿/提交。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-13_1300_B_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_B_tencent-cloud：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 3079, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T050852Z.json
- 2026-12-13_1300_C_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_D_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_D_tencent-cloud：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 5533, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_d/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T051253Z.json

本轮所有已处理账号重跑只查询，不重试预检失败稿、creating_draft/committing、结果未知或审核驳回稿。下午恢复固定11篇独立文章，知乎A继续跳过，实际最多10篇，不转投补发凑数。知乎A不按12天自动恢复，必须等用户确认。

12月12日全天真实观察保留14公开、5未知、1草稿、2暂停；下午状态于12月13日05:00任务内只读恢复完成，未重复提交。腾讯云B不一致草稿/编辑器未就绪、D组创建未知、CSDN公开页HTTP521等历史情况保留原证据，本次没有补发。12月9日腾讯云C单次恢复授权已消费。上一日22份最终收据哈希未改。

## 台账与校验

16条来源已用；成功、失败、未知与未发布都不回到待选池。data/SOURCE-USAGE.md、CSV/JSON和source_usage_marked.xlsx已同步，原Excel逐字节不变。固定plan、inputs、完整稿、quality-review、workflow及暂停配置均与开始基线一致。

实例running且配置版本与最新发布一致。SSH使用Tailscale TCP CONNECT proxy:8088、StrictHostKeyChecking=yes、HostKeyAlias=111.229.157.34；公钥匹配CLOUD-SSH.md。服务器ubuntu/VM-0-13-ubuntu、Python3.12.3和发布目录已验证，适配器文件哈希未改。密钥值不显示、不保存到仓库。

77项仓库测试通过；24段Python与10段Shell此前只作静态检查，未执行文章示例。production_enabled=false，只用精确recurring_authorization；全部掘金/知乎D禁用，知乎A持续暂停。

没有重复提交、DOT联系、旧生成器/run-cycle、嵌套模型CLI或付费API调用，没有创建或修改定时任务。仓库同步以实际Git推送结果为准。
