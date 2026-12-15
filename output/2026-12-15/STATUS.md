# 2026-12-15 当前状态：两轮已执行并回查

最后回查完成时间UTC：2026-12-15T07:15:19.911063+00:00。22/22篇完整稿、16来源、full-source-r1及render验收通过；本轮96项仓库测试通过，文章中的联网示例、绘图和回测等未执行。生成任务的平台动作0只描述05:00生成时点。

13:00：{"published": 4, "account_paused": 1, "unknown": 3, "draft": 3}；午间结果/收据保留原样。15:00：{"published": 6, "account_paused": 1, "unknown": 3, "draft": 1}；下午原计划11篇，知乎A暂停1篇，10篇预检，通过9篇，最终按钮标记9篇。

全天统计：{"published": 10, "account_paused": 2, "unknown": 6, "draft": 4}；原生最终按钮标记共16篇。创建草稿、已点击提交、审核与公开确认分别记录。

逐篇文章ID、平台、账号、来源与内容哈希、实际状态、草稿/公开链接与错误见PUBLICATION-RESULT.md、两份分轮报告、publication-result.json与final-receipts/。

## 未完成与重跑保护

- 2026-12-15_1300_A_zhihu：账号暂停，未创建草稿/提交。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-15_1300_B_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-15_1300_B_tencent-cloud：草稿。只读草稿列表按精确ID和标题确认仍为未发布草稿；公开状态接口此前返回not_confirmed，未执行最终提交。 未通过本轮提交资格检查，未进入最终提交；保留现有稿件和错误。 平台页面真实提示：文中第3处代码块未设置语言，请补全后再操作。批准原稿对应代码块已标text，平台未识别；未改稿或自动重试。 真实错误：Tencent Cloud publish settings did not open; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-15/13-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-publish-dialog-error-20261215T050646Z.json
- 2026-12-15_1300_C_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-15_1300_C_tencent-cloud：草稿。只读草稿列表按精确ID和标题确认仍为未发布草稿；公开状态接口此前返回not_confirmed，未执行最终提交。 未通过本轮提交资格检查，未进入最终提交；保留现有稿件和错误。 平台页面真实提示：文中第3处代码块未设置语言，请补全后再操作。批准原稿对应代码块已标text，平台未识别；未改稿或自动重试。 真实错误：Tencent Cloud publish settings did not open; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-15/13-00/tencent_c/artifacts/browser/tencent-cloud/tencent-cloud-publish-dialog-error-20261215T050836Z.json
- 2026-12-15_1300_D_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-15_1300_D_tencent-cloud：草稿。只读草稿列表按精确ID和标题确认仍为未发布草稿；公开状态接口此前返回not_confirmed，未执行最终提交。 未通过本轮提交资格检查，未进入最终提交；保留现有稿件和错误。 平台页面真实提示：文中第3、4、5、6处代码块未设置语言，请补全后再操作。批准原稿对应代码块已标text，平台未识别；未改稿或自动重试。 真实错误：Tencent Cloud publish settings did not open; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-15/13-00/tencent_d/artifacts/browser/tencent-cloud/tencent-cloud-publish-dialog-error-20261215T051017Z.json
- 2026-12-15_1500_A_zhihu：账号暂停，未创建草稿/提交。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-15_1500_B_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-15_1500_B_tencent-cloud：草稿。只读草稿列表按精确ID和标题确认仍为未发布草稿；公开状态接口此前返回not_confirmed，未执行最终提交。 未通过本轮提交资格检查，未进入最终提交；保留现有稿件和错误。 平台页面真实提示：文中第6处代码块未设置语言，请补全后再操作。批准原稿对应代码块已标text，平台未识别；未改稿或自动重试。 真实错误：Tencent Cloud publish settings did not open; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-15/15-00/tencent_b/artifacts/browser/tencent-cloud/tencent-cloud-publish-dialog-error-20261215T070028Z.json
- 2026-12-15_1500_C_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。
- 2026-12-15_1500_D_csdn：未知。公开页HTTP521，响应未确认文章标题，无法验证公开可见性。不是审核驳回；只查询、不重投。 已进入提交阶段但最终结果未确认；只查询，不重投。

所有已处理ID重跑仅查询；预检失败草稿不自动再发，未知不再次点击，审核驳回不重投，不为凑数转投或补发。知乎A两轮均没有平台草稿/预检/提交，不能按12天自动恢复，须用户确认。全部掘金、知乎D继续禁用。

午间腾讯云B/C/D原生草稿没有补发。平台未认可原稿text代码块语言的诊断已保留；本轮未修改或部署服务器适配器，不声称兼容问题已修复。服务器适配器哈希前后相同。

## 验收与交接

原Excel、固定计划/来源/22篇完整稿/质量验收、workflow与暂停配置、午间和历史最终收据逐字节未改。16条来源在失败、未知、草稿和暂停时仍算已用；已同步台账和source_usage_marked.xlsx副本，不回写原表。

实例running且配置版本匹配最新发布。经Tailscale TCP CONNECT proxy:8088、StrictHostKeyChecking=yes、HostKeyAlias=111.229.157.34连接；公钥匹配CLOUD-SSH.md。服务器ubuntu/VM-0-13-ubuntu、Python3.12.3及发布目录已验证。密钥值隐藏，不入库。

production_enabled=false，仅精确recurring_authorization；没有DOT联系、旧生成器/run-cycle、模型CLI、付费API或日程变更。

Sheet2新来源已耗尽，下一天生成前需补充不同标题的完整新来源。腾讯云表不能代替指定Sheet2，不重复选题。12月14日过期临时第二批没有在本轮补发，不能把历史计划当成功或延长昨日授权。

## 后续脚本迁移（不增加发布次数）

按用户要求，腾讯云新批次默认新版Markdown编辑器已部署，110项测试、四账号空白页及完整稿发布设置预检通过。text代码块在新版显示TXT。所有测试均拦截保存/提交，平台稿件和提交新增0；今天原两轮统计、22篇与最终收据保持不变。现有失败稿未补发，旧任务配置保留。首次真实新版保存和提交仍需下一次授权实发时验收。部署、备份及实际模块哈希见docs/TENCENT-NEW-EDITOR-2026-12-15.md（仓库根目录）。A组两篇公开状态另有独立HTTP200/H1/作者复核，见A-TENCENT-READONLY-RECHECK.md。

## 后续C组真实测试与只读状态补充

新版编辑器已于本日按用户新授权真实发布一篇：2026-12-14_1500_C_tencent-cloud / https://cloud.tencent.com/developer/article/2811733 。该篇使用昨日完整未发归档稿，不占用今天任何一个已处理ID；没有重投今天文章。今日午间C稿只读确认已公开2811723，未在本次提交，旧收据保留当时观察；见C-TENCENT-READONLY-OBSERVATION.md。今天22篇最新已知为11公开、6未知、3草稿、2暂停。下文或上文真实新版尚未实测属于初始部署时点，现已由本次C账号实发补齐。
