# C组新版Markdown编辑器真实发布测试

执行日期：2026-12-15，Asia/Shanghai。用户本轮明确授权C组测试一篇，授权已消费；重跑只查，不再创建或提交。

| 文章ID | 标题 | 账号 | 编辑器 | 真实状态 | 公开链接 |
| --- | --- | --- | --- | --- | --- |
| 2026-12-14_1500_C_tencent-cloud | 原始行情与除权因子分开存：前复权重建和按日期对账 | tencent_c（UID12916235） | 新版Markdown | 已公开 | https://cloud.tencent.com/developer/article/2811733 |

采用2026-12-14已完成并验收、此前尚未提交的C组归档稿，原稿3566字、来源与内容哈希保持不变，没有重新生成。原计划ID与15:00槽只是归档身份，本次实际执行于2026-12-15 16时许，不把过期的昨日17:30授权延长；当前单篇授权见authorization.json。

完整发布列表在提交前36篇、后37篇，批准标题/来源原标题提交前均无匹配，提交后只有一条匹配，公开文章ID2811733。真实创建一份新版草稿363714，重新加载完整正文并严格回读，原创、两项系统标签、四项自定义关键词、摘要预检通过，最终提交一次。独立公开页HTTP200、H1与批准标题完全一致、作者UID匹配C账号，平台原生收据最终按钮标记为true。

工厂/模块核对采用已部署TencentCloudNewEditorPublisher，native模块SHA-256 ac8e1f4d9d9478b61e59e2107fcfdef7a56f233c732064e24a006c7091094b93。本次同时实际验证了新版真实保存、按ID重新打开、预检和最终发布链路，此前“仅拦截写请求预检，真实保存/提交未运行”是部署时点记录，由本次实测补齐。

测试起初候选为2026-12-15午间C稿，但只读发现其已公开为2811723，因此跳过。没有对该稿点击发布。该新增观察不等于由本次测试提交，另见当天C-TENCENT-READONLY-OBSERVATION.md。

production_enabled=false；暂停、工作流授权范围、原始Excel、完整稿和此前最终收据未改。只处理这一个C组ID，不处理其余昨日第二轮稿件，不修改定时任务、不联系DOT、不跑旧生成器或付费模型。

证据包括authorization.json、inventory-before/after、preflight-result、server-precommit、native-runtime-verification、commit-result、live-query、server-after、public-page-verification与final-receipt。
