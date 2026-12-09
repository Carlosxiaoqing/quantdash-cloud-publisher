# 2026-12-09 当前状态

完整稿22/22篇已按full-source-r1归档，16条固定来源，render和内容哈希验收通过。13:00及15:00两轮均已执行并完成独立只读回查，不能把适配器存储状态当实时公开证明。

两轮共有17篇取得最终提交按钮标记；3篇预检失败未执行最终提交（知乎B草稿1篇、腾讯云C草稿状态未知2篇），知乎A两篇暂停跳过。已最终提交的17篇中，11篇实时确认公开、6篇CSDN公开状态仍待核。

全天实际统计：{"published": 11, "account_paused": 2, "unknown": 8, "draft": 1}。

13:00：{"published": 6, "account_paused": 1, "unknown": 4}；腾讯云C创建草稿失败未最终提交，其余9篇执行最终提交，知乎A暂停。

15:00：{"published": 5, "account_paused": 1, "unknown": 4, "draft": 1}；原计划11篇、知乎A暂停1篇，其他10篇预检，通过8篇进入最终提交流程，确认最终按钮标记8篇。

逐篇文章ID、平台、账号、内容哈希、实际状态和链接见PUBLICATION-RESULT.md、分轮PUBLICATION-RESULT-1300/1500.md、publication-result.json及final-receipts。预检/提交前后收据和实时回查在receipt-history与publication-evidence，不重跑任何已有提交。

## 未完成与暂停

- 2026-12-09_1300_A_zhihu：account_paused。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-09_1300_B_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1300_C_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1300_C_tencent-cloud：unknown。草稿创建错误：Tencent Cloud Markdown editor did not expose a unique ready model。没有取得可验证的平台草稿收据；未执行最终提交，平台草稿状态未知，本轮未重试。
- 2026-12-09_1300_D_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1500_A_zhihu：account_paused。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-09_1500_B_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，响应为脚本页面且未匹配文章标题，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1500_B_zhihu：draft。只读GET确认当前为draft、has_publishing_draft=false。创建阶段发现远端草稿与批准本地稿件不一致；保留现有草稿，未进入最终提交，不修改稿件或重试。
- 2026-12-09_1500_C_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，响应为脚本页面且未匹配文章标题，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1500_C_tencent-cloud：unknown。预检失败，本轮未执行最终提交；仅查询，不重试。create-draft.stderr: Tencent Cloud Markdown editor did not expose a unique ready model 没有取得可验证的平台草稿收据，平台草稿状态未知。
- 2026-12-09_1500_D_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，响应为脚本页面且未匹配文章标题，无法确认公开可见性。不认定为审核驳回，只查询、不重投。

知乎A不按12天自动恢复，须用户确认；两轮均没有平台草稿/预检/提交。未知提交只查询，审核驳回不自动重投，不补发、不转投。12月8日及12月7日已有未知历史继续保留，不因今天任务重发。

## 本轮两项预检失败

知乎B：Zhihu draft differs from the approved local file；只读GET确认draft、has_publishing_draft=false。实际草稿保留，内容一致性未通过，不提交、不修改稿件或重试。腾讯云C：Tencent Cloud Markdown editor did not expose a unique ready model；无可验证草稿收据，平台草稿状态未知，未最终提交。

## 校验与执行边界

实例Running且配置版本与最新发布版本一致。SSH通过Tailscale TCP CONNECT proxy:8088、StrictHostKeyChecking=yes、HostKeyAlias=111.229.157.34，公钥匹配CLOUD-SSH.md。ubuntu/VM-0-13-ubuntu、Python3.12.3、既有适配器目录已验收；服务器适配器哈希未改变。

原plan、来源、完整稿、quality-review、原Excel、暂停/授权配置逐字节保留，午间所有已记录收据及昨天22份最终收据哈希核对未变。素材已用台账及标记副本更新，失败/未知/暂停和未公开稿同样算已用。73项仓库测试通过，文章SDK示例没有执行。

pipeline的--article-id选项只在完整22篇验收和精确授权之后缩小本时段执行范围，不跳过暂停检查。预检失败稿不进入最终提交，本轮未知不重试。运行证据见publication-evidence/1500-run.json、1500-server-before/precommit/after.json、1500-live-query.json、publication-validation-1500.json。

production_enabled=false；全部掘金、知乎D禁用，知乎A暂停。本次未联系DOT、未调用旧生成器/run-cycle、模型CLI或付费API，没有新建或修改日程。
