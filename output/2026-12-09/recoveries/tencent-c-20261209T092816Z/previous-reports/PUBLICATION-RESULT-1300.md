# 2026-12-09 13:00轮真实发布结果

原计划11篇，zhihu_a暂停1篇，其余10篇预检；腾讯云C创建草稿失败并停止，9篇通过预检后执行最终提交。实际回查统计：{"published": 6, "account_paused": 1, "unknown": 4}。

使用现有适配器预检，仅向通过的9篇执行最终提交，再独立只读回查。创建草稿、提交尝试与确认公开分开记录，stored_receipt不单独作为当前公开证明。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-09_1300_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/172112784) |
| 2026-12-09_1300_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2806332) |
| 2026-12-09_1300_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | 无平台链接 |
| 2026-12-09_1300_B_csdn | CSDN | csdn_b | 未知（公开/发布结果待确认） | [公开地址（待核实）](https://blog.csdn.net/quantdash_cc/article/details/172112849) · [编辑页](https://editor.csdn.net/md?articleId=172112849) |
| 2026-12-09_1300_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2806334) |
| 2026-12-09_1300_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113983503348060938) |
| 2026-12-09_1300_C_csdn | CSDN | csdn_c | 未知（公开/发布结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96694965/article/details/172112955) · [编辑页](https://editor.csdn.net/md?articleId=172112955) |
| 2026-12-09_1300_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 未知 | 无平台链接 |
| 2026-12-09_1300_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113983959818303220) |
| 2026-12-09_1300_D_csdn | CSDN | csdn_d | 未知（公开/发布结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96639854/article/details/172113076) · [编辑页](https://editor.csdn.net/md?articleId=172113076) |
| 2026-12-09_1300_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2806335) |

## 未完成与真实错误

- 2026-12-09_1300_A_zhihu / zhihu_a：账号暂停，未创建草稿/提交，最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-09_1300_B_csdn / csdn_b：未知，最终按钮标记True。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1300_C_csdn / csdn_c：未知，最终按钮标记True。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1300_C_tencent-cloud / tencent_c：未知，最终按钮标记False。草稿创建错误：Tencent Cloud Markdown editor did not expose a unique ready model。没有取得可验证的平台草稿收据；未执行最终提交，平台草稿状态未知，本轮未重试。
- 2026-12-09_1300_C_tencent-cloud / create-draft.stderr：Tencent Cloud Markdown editor did not expose a unique ready model
- 2026-12-09_1300_C_tencent-cloud 原始适配器进程错误：Traceback (most recent call last):   File "<string>", line 163, in <module>   File "<string>", line 139, in run   File "<string>", line 107, in cli RuntimeError: create-draft failed; inspect /home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-09/13-00/tencent_c/create-draft.stderr ；当前实际状态以上表实时回查为准。
- 2026-12-09_1300_D_csdn / csdn_d：未知，最终按钮标记True。已执行最终提交且适配器返回published；实时公开页HTTP521，页面为安全验证，无法确认公开可见性。不认定为审核驳回，只查询、不重投。

## 边界与证据

- zhihu_a没有平台草稿或提交动作，暂停配置未更改，不自动恢复。全部掘金和知乎D继续禁用。
- production_enabled=false，仅固定recurring_authorization与13:00范围；没有转投、补发或重试未知提交。
- 完整22篇归档、来源与quality-review哈希保持不变；原Excel不回写，失败和未知也保持已用。
- 15:00尚未执行，本次未触碰下午文章。既有知乎A历史草稿和未知提交不重投。
- 原始预检、提交、原生收据和实时回查见publication-evidence/1300-*、receipt-history/preflight-1300与final-receipts。
- 不调用旧生成器/run-cycle、模型CLI或付费API，不联系DOT，不创建或修改定时任务。
