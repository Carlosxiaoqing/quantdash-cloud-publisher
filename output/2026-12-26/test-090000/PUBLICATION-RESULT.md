# 2026-12-26 09:00 临时补发回查

北京时间 09:16，09 点临时批次预检通过 10 篇，最终提交 10 篇。逐篇回查后，已发布 10 篇，暂停未发 1 篇。知乎 A 未创建草稿，未执行平台预检或提交。本批不再重投。

腾讯云四篇均通过匿名访问核验，返回 HTTP 200 且页面主标题一致。知乎 B、C 经实时适配器确认已发布。

CSDN 四篇首次实时查询未能确认，匿名请求均返回 HTTP 521。两次读取创作后台，四篇的文章 ID 和标题均匹配，状态均为 1，页面均有发布时间及浏览入口，未显示待审核或驳回。按后台记录计为已发布，匿名可见性未独立验证。

|文章 ID|平台|账号|状态|核对来源|平台链接|
|---|---|---|---|---|---|
|[2026-12-26_test-090000_A_csdn](final-receipts/2026-12-26_test-090000_A_csdn.json)|CSDN|csdn_a|已发布|创作后台|[文章地址](https://blog.csdn.net/weixin_45515140/article/details/173089869)|
|[2026-12-26_test-090000_A_tencent-cloud](final-receipts/2026-12-26_test-090000_A_tencent-cloud.json)|腾讯云|tencent_a|已发布|公开页标题|[文章地址](https://cloud.tencent.com/developer/article/2821791)|
|[2026-12-26_test-090000_A_zhihu](final-receipts/2026-12-26_test-090000_A_zhihu.json)|知乎|zhihu_a|暂停未发|本地暂停规则|—|
|[2026-12-26_test-090000_B_csdn](final-receipts/2026-12-26_test-090000_B_csdn.json)|CSDN|csdn_b|已发布|创作后台|[文章地址](https://blog.csdn.net/quantdash_cc/article/details/173089959)|
|[2026-12-26_test-090000_B_tencent-cloud](final-receipts/2026-12-26_test-090000_B_tencent-cloud.json)|腾讯云|tencent_b|已发布|公开页标题|[文章地址](https://cloud.tencent.com/developer/article/2821793)|
|[2026-12-26_test-090000_B_zhihu](final-receipts/2026-12-26_test-090000_B_zhihu.json)|知乎|zhihu_b|已发布|实时适配器|[文章地址](https://zhuanlan.zhihu.com/p/2120082093657026777)|
|[2026-12-26_test-090000_C_csdn](final-receipts/2026-12-26_test-090000_C_csdn.json)|CSDN|csdn_c|已发布|创作后台|[文章地址](https://blog.csdn.net/2601_96694965/article/details/173090110)|
|[2026-12-26_test-090000_C_tencent-cloud](final-receipts/2026-12-26_test-090000_C_tencent-cloud.json)|腾讯云|tencent_c|已发布|公开页标题|[文章地址](https://cloud.tencent.com/developer/article/2821794)|
|[2026-12-26_test-090000_C_zhihu](final-receipts/2026-12-26_test-090000_C_zhihu.json)|知乎|zhihu_c|已发布|实时适配器|[文章地址](https://zhuanlan.zhihu.com/p/2120082498944353754)|
|[2026-12-26_test-090000_D_csdn](final-receipts/2026-12-26_test-090000_D_csdn.json)|CSDN|csdn_d|已发布|创作后台|[文章地址](https://blog.csdn.net/2601_96639854/article/details/173090257)|
|[2026-12-26_test-090000_D_tencent-cloud](final-receipts/2026-12-26_test-090000_D_tencent-cloud.json)|腾讯云|tencent_d|已发布|公开页标题|[文章地址](https://cloud.tencent.com/developer/article/2821797)|

[逐篇哈希、状态、草稿及错误](publication-result.json) · [提交前的正文核对](publication-evidence/0900-content-identity-check.json) · [原生收据校验](publication-evidence/0900-native-receipt-manifest.json) · [后台状态](publication-evidence/creator-labels/) · [素材标记表](source_usage_marked.xlsx)

本次授权仅限 test-090000。未操作昨天旧稿、08 点批次或 13、15 点常规稿。首次实时回查及后续核对记录均保留于 publication-evidence。
