# 2026-12-12 当前状态

完整稿22/22篇已按full-source-r1归档，16条固定来源；正文3865–5868字符、83组FAQ。render与来源/内容哈希校验通过。05:00纯生成任务事实见generation-run.json及generation-validation.json；当时平台动作0不覆盖本次午间发布。

13:00轮原计划11篇，zhihu_a暂停跳过1篇，其他10篇预检；通过最终提交资格检查7篇，取得原生最终按钮标记7篇。真实统计：{"published": 7, "account_paused": 1, "draft": 1, "unknown": 2}。15:00轮尚未执行，不把整天22篇称为已发布。

逐篇真实结果、链接和错误见PUBLICATION-RESULT-1300.md、publication-result-1300.json与final-receipts/。预检、提交及独立回查证据在publication-evidence/1300-*，预检/提交收据备份在receipt-history/。

## 当前逐篇状态

| 文章ID | 账号 | 当前实际状态 |
| --- | --- | --- |
| 2026-12-12_1300_A_csdn | csdn_a | 已公开 |
| 2026-12-12_1300_A_tencent-cloud | tencent_a | 已公开 |
| 2026-12-12_1300_A_zhihu | zhihu_a | 账号暂停，未创建草稿/提交 |
| 2026-12-12_1300_B_csdn | csdn_b | 已公开 |
| 2026-12-12_1300_B_tencent-cloud | tencent_b | 草稿 |
| 2026-12-12_1300_B_zhihu | zhihu_b | 已公开 |
| 2026-12-12_1300_C_csdn | csdn_c | 已公开 |
| 2026-12-12_1300_C_tencent-cloud | tencent_c | 已公开 |
| 2026-12-12_1300_C_zhihu | zhihu_c | 已公开 |
| 2026-12-12_1300_D_csdn | csdn_d | 未知 |
| 2026-12-12_1300_D_tencent-cloud | tencent_d | 未知 |
| 2026-12-12_1500_A_csdn | csdn_a | 已生成，15:00尚未执行 |
| 2026-12-12_1500_A_tencent-cloud | tencent_a | 已生成，15:00尚未执行 |
| 2026-12-12_1500_A_zhihu | zhihu_a | 仅归档、账号暂停 |
| 2026-12-12_1500_B_csdn | csdn_b | 已生成，15:00尚未执行 |
| 2026-12-12_1500_B_tencent-cloud | tencent_b | 已生成，15:00尚未执行 |
| 2026-12-12_1500_B_zhihu | zhihu_b | 已生成，15:00尚未执行 |
| 2026-12-12_1500_C_csdn | csdn_c | 已生成，15:00尚未执行 |
| 2026-12-12_1500_C_tencent-cloud | tencent_c | 已生成，15:00尚未执行 |
| 2026-12-12_1500_C_zhihu | zhihu_c | 已生成，15:00尚未执行 |
| 2026-12-12_1500_D_csdn | csdn_d | 已生成，15:00尚未执行 |
| 2026-12-12_1500_D_tencent-cloud | tencent_d | 已生成，15:00尚未执行 |

## 未完成与重跑保护

- 2026-12-12_1300_A_zhihu：账号暂停，未创建草稿/提交。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-12_1300_B_tencent-cloud：草稿。只读草稿列表按精确ID和标题确认仍为未发布草稿；公开状态接口此前返回not_confirmed，未执行最终提交。 未通过本轮提交资格检查，未进入最终提交；保留现有稿件和错误。 真实错误：Tencent Cloud draft differs from the approved file; draft_detail_received=True; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/13-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-content-mismatch-20261212T050826Z.json
- 2026-12-12_1300_D_csdn：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：CSDN tag read-back did not match available configured tags: actual=['python', '开发语言', 'pandas', 'QuantDash', '量化交易', '股票数据', '数据分析'], expected=['pandas', 'QuantDash', '量化交易', '股票数据', '数据分析']
- 2026-12-12_1300_D_tencent-cloud：未知。草稿创建阶段没有取得可验证原生收据，平台草稿状态未知；未执行最终提交，不再次创建。 No verified native draft receipt; inspect existing diagnostics, do not recreate 真实错误：Tencent Cloud Markdown editor did not expose a unique ready model; readiness={"wait_timeout_ms": 45000, "expected_body_chars": 5339, "monaco_editor_count": 0, "monaco_model_count": 0, "codemirror_count": 0, "codemirror_ready_count": 0, "plain_textarea_count": 0, "codemirror6_count": 0}; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-12/13-00/tencent_d/artifacts/browser/tencent-cloud/tencent-cloud-editor-readiness-20261212T051208Z.json

下午恢复既有11篇，知乎A不得创建草稿/预检/最终提交，实际最多10篇；不为凑数转投或补发。本轮所有已处理账号在重跑中只查询，预检失败草稿不自动再发；审核驳回不自动重投，不能因跨天或重新进入会话而重复点发布。知乎A必须等用户确认，不按12天自动恢复。

12月11日全天当时11公开/8未知/1草稿/2暂停。7份CSDN公开验证受HTTP521阻断；午间腾讯云A不一致草稿未提交，知乎B创建未知，下午对应账号的独立稿公开。12月9日腾讯云C两篇恢复授权已消费；历史未知、草稿及审核驳回均未重投，上一日22份最终收据哈希未改。

## 台账、环境与校验

16条来源均已占用/生成，成功、未发、失败和未知都不再用于新题。已更新data/SOURCE-USAGE.md、CSV/JSON及source_usage_marked.xlsx，原始Excel不回写。来源、完整稿、plan、quality-review、原表、workflow与暂停配置逐字节保持原状。

实例运行中，源配置版本与最新发布版本一致。SSH经Tailscale TCP CONNECT proxy:8088，StrictHostKeyChecking=yes、HostKeyAlias=111.229.157.34，公钥与CLOUD-SSH.md一致；只输出安全状态，不打印密钥。服务器身份ubuntu/VM-0-13-ubuntu、Python3.12.3及既有发布目录已验证。

77项仓库测试通过；稿件中的39段Python/22段Shell此前只作静态语法检查，没有执行行情、回测或其他文章代码。保持production_enabled=false，按精确recurring_authorization及暂停覆盖执行；全部掘金和知乎D禁用。

本次无重复提交、DOT联系、旧生成器/run-cycle、模型CLI或付费API调用；未创建或修改日程。仓库同步以实际Git推送结果为准。
