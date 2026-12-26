# 2026-12-26 15:00 常规发布回查

北京时间 15:25，15 点常规批次预检通过 10 篇，点击最终提交 10 次。逐篇回查后，已发布 9 篇，暂停未发 1 篇，1 篇发布失败并保留草稿。知乎 A 未创建草稿，未执行平台预检或提交。CSDN D 达到日发文上限，173103074 保留草稿。本批不再重投。

**CSDN D 发布失败，原稿仍在草稿箱。** 平台提示“今日发文已达上限”。原生记录显示已点过一次发布，服务器停在 committing，未取得公开链接。只读检查创作后台，文章 ID 173103074 与验收标题均在草稿箱匹配。首次核查因平台锁占用退出，锁释放后复核成功。保留[原始提交错误](publication-evidence/1500-after-commit-snapshot.json)、[限额提示](publication-evidence/1500-csdn-d-diagnostic-summary.json)和[草稿核查](publication-evidence/1500-csdn-d-draft-check.json)。本条只查不重投，不更换账号。

CSDN A、B、C 的匿名请求均返回 HTTP 521。两次创作后台核对均匹配文章 ID 与标题，状态为 1，有发布时间和浏览入口，未见待审核或驳回标记。按后台确认已发布，未独立确认匿名可见性。腾讯云四个公开页均返回 HTTP 200，主标题匹配。知乎 B、C 由实时适配器确认发布。

|文章 ID|平台|账号|状态|核对来源|平台链接|
|---|---|---|---|---|---|
|[2026-12-26_1500_A_csdn](final-receipts/2026-12-26_1500_A_csdn.json)|CSDN|csdn_a|已发布|创作后台|[文章地址](https://blog.csdn.net/weixin_45515140/article/details/173103023)|
|[2026-12-26_1500_A_tencent-cloud](final-receipts/2026-12-26_1500_A_tencent-cloud.json)|腾讯云|tencent_a|已发布|公开页标题|[文章地址](https://cloud.tencent.com/developer/article/2822082)|
|[2026-12-26_1500_A_zhihu](final-receipts/2026-12-26_1500_A_zhihu.json)|知乎|zhihu_a|暂停未发|本地暂停规则|—|
|[2026-12-26_1500_B_csdn](final-receipts/2026-12-26_1500_B_csdn.json)|CSDN|csdn_b|已发布|创作后台|[文章地址](https://blog.csdn.net/quantdash_cc/article/details/173103038)|
|[2026-12-26_1500_B_tencent-cloud](final-receipts/2026-12-26_1500_B_tencent-cloud.json)|腾讯云|tencent_b|已发布|公开页标题|[文章地址](https://cloud.tencent.com/developer/article/2822083)|
|[2026-12-26_1500_B_zhihu](final-receipts/2026-12-26_1500_B_zhihu.json)|知乎|zhihu_b|已发布|实时适配器|[文章地址](https://zhuanlan.zhihu.com/p/2120174139143147788)|
|[2026-12-26_1500_C_csdn](final-receipts/2026-12-26_1500_C_csdn.json)|CSDN|csdn_c|已发布|创作后台|[文章地址](https://blog.csdn.net/2601_96694965/article/details/173103055)|
|[2026-12-26_1500_C_tencent-cloud](final-receipts/2026-12-26_1500_C_tencent-cloud.json)|腾讯云|tencent_c|已发布|公开页标题|[文章地址](https://cloud.tencent.com/developer/article/2822085)|
|[2026-12-26_1500_C_zhihu](final-receipts/2026-12-26_1500_C_zhihu.json)|知乎|zhihu_c|已发布|实时适配器|[文章地址](https://zhuanlan.zhihu.com/p/2120174599287719331)|
|[2026-12-26_1500_D_csdn](final-receipts/2026-12-26_1500_D_csdn.json)|CSDN|csdn_d|发布失败，保留草稿|额度提示及草稿箱|[草稿](https://editor.csdn.net/md?articleId=173103074)|
|[2026-12-26_1500_D_tencent-cloud](final-receipts/2026-12-26_1500_D_tencent-cloud.json)|腾讯云|tencent_d|已发布|公开页标题|[文章地址](https://cloud.tencent.com/developer/article/2822089)|

[逐篇哈希、状态、草稿及错误](publication-result-1500.json) · [提交前的正文核对](publication-evidence/1500-content-identity-check.json) · [原生收据校验](publication-evidence/1500-native-receipt-manifest.json) · [后台状态](publication-evidence/creator-labels/) · [素材标记表](source_usage_marked.xlsx)

本次只处理常规 15:00 批次。未操作早间临时批次、昨日旧稿或 13 点稿件。首次实时回查及后续核对记录均保留于 publication-evidence。
