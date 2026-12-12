# 2026-12-12 当前状态

12月12日15:00提交阶段于当日07:16:06 UTC结束；只读回查于北京时间12月13日05:00生成任务恢复时完成，真实观察时间见逐篇checked_at。恢复阶段没有创建草稿、预检或提交，未重复发布；不能把此次回查时间当原提交时间。

22/22篇完整稿按full-source-r1归档，16条固定来源，正文3865–5868字符、83组FAQ。13:00及15:00两轮均已执行并独立回查；不能把创建草稿或适配器存储状态当成确认公开。

全天实际统计：{"published": 14, "account_paused": 2, "draft": 1, "unknown": 5}；最终按钮标记16篇。

13:00：{"published": 7, "account_paused": 1, "draft": 1, "unknown": 2}；午间真实记录保持原样。

15:00：{"published": 7, "account_paused": 1, "unknown": 3}；原计划11篇、知乎A暂停1篇，其余10篇预检，通过9篇，最终按钮标记9篇。

逐篇文章ID、平台、账号、哈希、实际状态、链接及真实错误见PUBLICATION-RESULT.md、两份分轮报告、publication-result.json与final-receipts。预检、提交和回查证据见receipt-history/及publication-evidence/。

## 未完成与重跑保护

- 2026-12-12_1300_A_zhihu：账号暂停，未创建草稿/提交。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-12_1300_B_tencent-cloud：草稿。只读草稿列表按精确ID和标题确认仍为未发布草稿；公开状态接口此前返回not_confirmed，未执行最终提交。 未通过本轮提交资格检查，未进入最终提交；保留现有稿件和错误。 真实错误：Tencent Cloud draft differs from the approved file; draft_detail_received=True; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/13-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-content-mismatch-20261212T050826Z.json
- 2026-12-12_1300_D_csdn：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：CSDN tag read-back did not match available configured tags: actual=['python', '开发语言', 'pandas', 'QuantDash', '量化交易', '股票数据', '数据分析'], expected=['pandas', 'QuantDash', '量化交易', '股票数据', '数据分析']
- 2026-12-12_1300_D_tencent-cloud：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 5339, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/13-00/tencent_d/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261212T051208Z.json
- 2026-12-12_1500_A_zhihu：账号暂停，未创建草稿/提交。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-12_1500_B_tencent-cloud：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 4331, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/15-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261212T070314Z.json
- 2026-12-12_1500_C_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-12_1500_D_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。

所有已处理账号在重跑中只查询，预检失败的草稿不自动再发，审核驳回不重投，未知不重复点发布。知乎A需用户确认才可恢复，两轮均没有平台草稿/预检/提交，不按12天恢复；不为凑数转投或补发。

12月9日腾讯云C两篇用户单次授权恢复已经完成且授权已消费，历史CSDN未知、知乎B不一致草稿、SAR/BRAR驳回观察均保留。本次不重投这些历史稿件，上一日22份最终收据及本日午间收据/报告哈希核对均未改变。

## 校验与执行边界

render、来源/内容哈希、账号映射和完整22篇验收通过。原plan、inputs、完整稿、quality-review、原Excel、workflow和暂停配置逐字节未改；16条来源全部已用，成功、未发、失败和未知仍占用，台账与source_usage_marked.xlsx已更新。

实例running且源配置版本与最新发布版本一致。经Tailscale TCP CONNECT proxy:8088、StrictHostKeyChecking=yes与HostKeyAlias=111.229.157.34连接，可信公钥匹配CLOUD-SSH.md；服务器ubuntu/VM-0-13-ubuntu、Python3.12.3及既有发布目录已验证，服务器适配器哈希未改。密钥值不打印、不入库。

77项仓库测试通过；39段Python、22段Shell此前只作静态语法检查，文章中的行情、构造样本、绘图及回测均未执行。

production_enabled=false，仅用固定recurring_authorization；全部掘金和知乎D禁用，知乎A暂停。未联系DOT、调用旧生成器/run-cycle、模型CLI或付费API，没有创建或修改定时任务。05:00生成任务的平台动作0仅描述当时生成，不能覆盖两轮发布结果。仓库同步以实际Git推送结果为准。
