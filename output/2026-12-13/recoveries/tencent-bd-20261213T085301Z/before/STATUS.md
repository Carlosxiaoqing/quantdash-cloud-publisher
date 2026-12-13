# 2026-12-13 当前状态

22/22篇完整稿按full-source-r1归档，16条固定来源，正文3079–6459字符、79组FAQ。13:00及15:00两轮均已执行并独立回查；不能把创建草稿或适配器存储状态当成确认公开。

全天实际统计：{"published": 11, "account_paused": 2, "unknown": 9}；最终按钮标记17篇。

13:00：{"published": 5, "account_paused": 1, "unknown": 5}；午间真实记录保持原样。

15:00：{"published": 6, "account_paused": 1, "unknown": 4}；原计划11篇、知乎A暂停1篇，其余10篇预检，通过9篇，最终按钮标记9篇。

逐篇文章ID、平台、账号、哈希、实际状态、链接及真实错误见PUBLICATION-RESULT.md、两份分轮报告、publication-result.json与final-receipts。预检、提交和回查证据见receipt-history/及publication-evidence/。

下午腾讯云D提交阶段出现导航后的状态警告，适配器随后报告恢复；独立只读live_adapter_check已确认本次文章公开（2809652），未重复提交。原始publish_warning、诊断路径和实时回查均保留在15:00分轮报告及逐篇收据。

只读后续排查：腾讯云B两篇及D午间稿均在正文写入前失败，当前完整草稿列表无目标标题；模式切换/就绪判定存在代码缺口，但历史现场未完全复现。没有补发、没有部署修改，历史22份最终收据不改。详见../../docs/TENCENT-BD-DIAGNOSIS-2026-12-13.md。

## 未完成与重跑保护

- 2026-12-13_1300_A_zhihu：账号暂停，未创建草稿/提交。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-13_1300_B_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_B_tencent-cloud：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 3079, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T050852Z.json
- 2026-12-13_1300_C_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_D_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1300_D_tencent-cloud：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 5533, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/13-00/tencent_d/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T051253Z.json
- 2026-12-13_1500_A_zhihu：账号暂停，未创建草稿/提交。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-13_1500_B_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1500_B_tencent-cloud：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 4807, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-13/15-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261213T070100Z.json
- 2026-12-13_1500_C_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-13_1500_D_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。

所有已处理账号在重跑中只查询，预检失败的草稿不自动再发，审核驳回不重投，未知不重复点发布。知乎A需用户确认才可恢复，两轮均没有平台草稿/预检/提交，不按12天恢复；不为凑数转投或补发。

12月9日腾讯云C单次恢复授权已消费；12月12日全天14公开/5未知/1草稿/2暂停及历史未知、草稿和审核驳回均保留原时点观察。本次不重投这些历史稿件，上一日22份最终收据及本日午间收据/报告哈希核对均未改变。

## 校验与执行边界

render、来源/内容哈希、账号映射和完整22篇验收通过。原plan、inputs、完整稿、quality-review、原Excel、workflow和暂停配置逐字节未改；16条来源全部已用，成功、未发、失败和未知仍占用，台账与source_usage_marked.xlsx已更新。

实例running且源配置版本与最新发布版本一致。经Tailscale TCP CONNECT proxy:8088、StrictHostKeyChecking=yes与HostKeyAlias=111.229.157.34连接，可信公钥匹配CLOUD-SSH.md；服务器ubuntu/VM-0-13-ubuntu、Python3.12.3及既有发布目录已验证，服务器适配器哈希未改。密钥值不打印、不入库。

77项仓库测试通过；24段Python、10段Shell此前只作静态语法检查，文章中的行情、构造样本、绘图及回测均未执行。

production_enabled=false，仅用固定recurring_authorization；全部掘金和知乎D禁用，知乎A暂停。未联系DOT、调用旧生成器/run-cycle、模型CLI或付费API，没有创建或修改定时任务。05:00生成任务的平台动作0仅描述当时生成，不能覆盖两轮发布结果。仓库同步以实际Git推送结果为准。
