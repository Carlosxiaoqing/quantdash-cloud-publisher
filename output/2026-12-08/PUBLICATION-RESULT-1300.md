# 2026-12-08 13:00轮真实发布结果

共11篇，A/B/C/D=3/3/3/2；实际回查统计：{"published": 10, "draft": 1}。

调用现有服务器适配器执行预检与符合条件稿件的最终提交，再只读回查。创建草稿、尝试提交和确认公开分开记录；stored_receipt不单独作为当前公开证明。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-08_1300_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/172048979) |
| 2026-12-08_1300_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2805135) |
| 2026-12-08_1300_A_zhihu | 知乎 | zhihu_a | 草稿（提交结果待确认） | [编辑/草稿](https://zhuanlan.zhihu.com/p/2113619434573149182/edit) |
| 2026-12-08_1300_B_csdn | CSDN | csdn_b | 已公开 | [公开文章](https://blog.csdn.net/quantdash_cc/article/details/172049043) |
| 2026-12-08_1300_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2805144) |
| 2026-12-08_1300_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113619880419316472) |
| 2026-12-08_1300_C_csdn | CSDN | csdn_c | 已公开 | [公开文章](https://blog.csdn.net/2601_96694965/article/details/172049093) |
| 2026-12-08_1300_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2805153) |
| 2026-12-08_1300_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113620320003290819) |
| 2026-12-08_1300_D_csdn | CSDN | csdn_d | 已公开 | [公开文章](https://blog.csdn.net/2601_96639854/article/details/172049156) |
| 2026-12-08_1300_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2805157) |

## 未完成与真实错误

- 2026-12-08_1300_A_zhihu / zhihu_a：草稿，最终按钮标记True。精确稿件GET接口仍为draft、has_publishing_draft=false；发布权限is_able_to=true，未取得明确拒绝原因。最终提交曾尝试，保持未知提交保护，不重投。

- 腾讯云A：最终提交后的等待超时150秒，原始收据为failed_or_unknown；后续实时公开页已确认公开（2805135），已计入10篇公开，不重新提交。

## 范围与证据

- 只处理13:00这11篇；15:00仍未提交。全部掘金和知乎D未创建草稿或提交。
- production_enabled=false，使用config精确recurring_authorization，没有扩大账号或日期时段范围。
- 原表不回写；已占用、已生成、失败和未知素材保持已用。完整稿和来源/内容哈希未修改。
- 原生收据、预检/提交记录及只读回查见publication-evidence/1300-*、receipt-history与final-receipts。
- 未调用旧生成器/run-cycle、模型CLI或付费API；不联系DOT，不创建或修改日程。
- 本轮结果未知只查，审核驳回不自动重投；12月7日知乎A的历史未知提交同样不重投。
