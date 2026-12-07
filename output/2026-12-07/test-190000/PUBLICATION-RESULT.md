# 本轮11篇真实发布与回查结果

北京时间日期2026-12-07；批次test-190000。使用8条来源记录，事后核查其中3个原标题与历史已用题重复、影响5篇，未完全满足“新主题”要求；详见TOPIC-REUSE-AUDIT.md。原表不回写。实际统计：{"published": 10, "draft": 1}。

逐篇使用现有服务器适配器执行预检与最终提交，再只读实时回查。原生CLI返回stored_receipt时，不据此宣称当前公开，另用公开页或已有适配器实时核实。未知状态只查询，不重投。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-07_test-190000_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/171996280) |
| 2026-12-07_test-190000_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2804533) |
| 2026-12-07_test-190000_A_zhihu | 知乎 | zhihu_a | 草稿（提交结果待确认） | [现有草稿](https://zhuanlan.zhihu.com/p/2113340029984678937/edit) |
| 2026-12-07_test-190000_B_csdn | CSDN | csdn_b | 已公开 | [公开文章](https://blog.csdn.net/quantdash_cc/article/details/171996368) |
| 2026-12-07_test-190000_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2804516) |
| 2026-12-07_test-190000_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113340413717256027) |
| 2026-12-07_test-190000_C_csdn | CSDN | csdn_c | 已公开 | [公开文章](https://blog.csdn.net/2601_96694965/article/details/171996446) |
| 2026-12-07_test-190000_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2804520) |
| 2026-12-07_test-190000_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113340831465840895) |
| 2026-12-07_test-190000_D_csdn | CSDN | csdn_d | 已公开 | [公开文章](https://blog.csdn.net/2601_96639854/article/details/171996510) |
| 2026-12-07_test-190000_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2804530) |

## 稿件、素材和修复

完整稿见articles.md，逐篇内容审查见QUALITY-REVIEW.md与quality-review.json。正文4197–6105字符、48组FAQ，44个Python和11个Shell代码块仅作静态语法检查，未执行文中联网代码。

素材使用台账见仓库data/SOURCE-USAGE.md、source_usage.csv/json；带标记副本为本目录source_usage_marked.xlsx。所有8条新来源均已占用，失败或未知也不重新选题。

本轮编辑器准备及行内代码回读修复见docs/ADAPTER-FIXES-2026-12-07.md。原状态、原始错误、预检、提交和回查收据均保留；没有覆盖旧14篇或其修订历史。

## 定时任务

已保存并启用：北京时间2026-12-08起05:00提前生成22篇，13:00/15:00各发布11篇。三个任务已读回核对均继承当前云环境和/workspace，详情见config/automations.json。首次自动运行尚未发生，不能把创建成功当成端到端执行已实测；启动和平台响应可能导致实际发文晚于计划时刻。

production_enabled=false；固定每日范围走精确recurring_authorization，所有掘金和知乎D继续禁用。用户已确认旧DOT写稿/发布任务全部停用，未联系DOT。

## 剩余事项

- zhihu_a / 2026-12-07_test-190000_A_zhihu：草稿（提交结果待确认），最终按钮标记True。最终提交曾尝试，平台回查仍为draft；发布权限is_able_to=true，未取得明确拒绝原因。保持未知提交保护，不自动重投。后续只查询；未知提交不得重复，审核驳回不自动重投。
- 明日首次自动任务的实际执行和凭据/网络继承结果仍待观察。
