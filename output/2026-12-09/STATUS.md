# 2026-12-09 当前状态

完整稿22/22篇已按full-source-r1归档，16条固定来源，render与内容哈希验收通过。本文为午间发布后的当前状态；05:00纯生成任务的历史事实仍见generation-run.json及generation-validation.json。

13:00轮原计划11篇，zhihu_a暂停跳过1篇，10篇进入预检（A/B/C/D=2/3/3/2），腾讯云C创建草稿失败不再重试，其余9篇执行最终提交。实际统计：{"published": 6, "account_paused": 1, "unknown": 4}。15:00轮尚未执行，不能将22篇都称为已发布。

逐篇文章ID、平台、账号、内容哈希、链接和真实错误见PUBLICATION-RESULT-1300.md、publication-result-1300.json和final-receipts。服务器原生收据及实时回查在publication-evidence/1300-*；预检与提交前后收据在receipt-history/。创建草稿、最终提交、已公开分开记录。

## 未完成和重跑保护

- 2026-12-09_1300_A_zhihu：account_paused。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-09_1300_B_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1300_C_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1300_C_tencent-cloud：unknown。草稿创建错误：Tencent Cloud Markdown editor did not expose a unique ready model。没有取得可验证的平台草稿收据；未执行最终提交，平台草稿状态未知，本轮未重试。
- 2026-12-09_1300_D_csdn：unknown。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。

15:00的11篇完整稿已备妥，知乎A仅归档，不得创建平台草稿/预检/最终提交；实际最多10篇。由已有下午任务独立执行，不新建日程，不临时重选题或生成短稿。未知提交只查询，审核驳回不自动重投，不补发或转投以凑数。

12月8日的知乎A草稿/最终结果未知、下午CSDN B/C/D公开可见性被WAF阻断，以及12月7日知乎A历史未知均属于历史待核，不因今天运行而重新发布。zhihu_a没有自动恢复日期，必须等待用户确认。

## 发布筛选修复

为避免预检失败稿被整批commit再次触碰，pipeline.py增加可重复--article-id选项。先校验完整22篇、精确日常授权、修订权限，再限定本时段ID；不允许跨时段、未知ID或重复ID，账号暂停仍在SSH适配器调用前检查。新增4项单元/集成测试覆盖筛选、完整授权及暂停拦截。腾讯云C本轮被明确排除，没有再次创建或提交。

## 校验和边界

实例运行中，配置版本与最新发布版本一致。SSH经过Tailscale TCP CONNECT proxy:8088，StrictHostKeyChecking=yes、HostKeyAlias=111.229.157.34，公钥与CLOUD-SSH.md匹配。服务器身份ubuntu/VM-0-13-ubuntu、Python3.12.3和既有适配器目录已验收。运行与连接证据见publication-evidence/1300-run.json、1300-environment.json及1300-ssh-readiness.json。

原plan、来源、完整稿、quality-review、原Excel和暂停配置逐字节未改；来源与内容哈希匹配，台账和标记副本更新。71段Python、22段Shell此前完成静态检查，文章SDK示例未执行；73项仓库单元测试通过。

production_enabled=false，按精确recurring_authorization和account-pauses执行。全部掘金、知乎D禁用，知乎A暂停。无重复发布、DOT联系、旧生成器/run-cycle、模型CLI或付费API调用；本次未新建或修改日程。
