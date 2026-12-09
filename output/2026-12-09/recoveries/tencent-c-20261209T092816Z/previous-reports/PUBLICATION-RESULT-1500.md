# 2026-12-09 15:00轮真实发布结果

原计划11篇，zhihu_a暂停1篇，其他10篇预检；通过8篇进入最终提交流程，失败2篇只查询、不重试。实际回查统计：{"published": 5, "account_paused": 1, "unknown": 4, "draft": 1}。

使用服务器现有适配器，创建草稿、最终提交与实时公开分开记录；stored_receipt不单独作为公开证明。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-09_1500_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/172118233) |
| 2026-12-09_1500_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2806498) |
| 2026-12-09_1500_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | 无平台链接 |
| 2026-12-09_1500_B_csdn | CSDN | csdn_b | 未知（公开/提交结果待确认） | [公开地址（待核实）](https://blog.csdn.net/quantdash_cc/article/details/172118257) · [编辑页](https://editor.csdn.net/md?articleId=172118257) |
| 2026-12-09_1500_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2806507) |
| 2026-12-09_1500_B_zhihu | 知乎 | zhihu_b | 草稿 | [编辑/草稿](https://zhuanlan.zhihu.com/p/2114013671789704584/edit) |
| 2026-12-09_1500_C_csdn | CSDN | csdn_c | 未知（公开/提交结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96694965/article/details/172118291) · [编辑页](https://editor.csdn.net/md?articleId=172118291) |
| 2026-12-09_1500_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 未知 | 无平台链接 |
| 2026-12-09_1500_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2114014076716184395) |
| 2026-12-09_1500_D_csdn | CSDN | csdn_d | 未知（公开/提交结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96639854/article/details/172118328) · [编辑页](https://editor.csdn.net/md?articleId=172118328) |
| 2026-12-09_1500_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2806513) |

## 未完成与真实错误

- 2026-12-09_1500_A_zhihu / zhihu_a：账号暂停，未创建草稿/提交，最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-09_1500_B_csdn / csdn_b：未知，最终按钮标记True。已执行最终提交且适配器返回published；实时公开页HTTP521，响应为脚本页面且未匹配文章标题，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1500_B_zhihu / zhihu_b：草稿，最终按钮标记False。只读GET确认当前为draft、has_publishing_draft=false。创建阶段发现远端草稿与批准本地稿件不一致；保留现有草稿，未进入最终提交，不修改稿件或重试。
- 2026-12-09_1500_B_zhihu / create-draft.stderr：Zhihu draft differs from the approved local file; diagnostic=/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-09/15-00/zhihu_b/artifacts/browser/zhihu/zhihu-content-mismatch-20261209T070915Z.json
- 2026-12-09_1500_B_zhihu 原始适配器进程错误：Traceback (most recent call last):   File "<string>", line 163, in <module>   File "<string>", line 139, in run   File "<string>", line 107, in cli RuntimeError: create-draft failed; inspect /home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-09/15-00/zhihu_b/create-draft.stderr 
- 2026-12-09_1500_C_csdn / csdn_c：未知，最终按钮标记True。已执行最终提交且适配器返回published；实时公开页HTTP521，响应为脚本页面且未匹配文章标题，无法确认公开可见性。不认定为审核驳回，只查询、不重投。
- 2026-12-09_1500_C_tencent-cloud / tencent_c：未知，最终按钮标记False。预检失败，本轮未执行最终提交；仅查询，不重试。create-draft.stderr: Tencent Cloud Markdown editor did not expose a unique ready model 没有取得可验证的平台草稿收据，平台草稿状态未知。
- 2026-12-09_1500_C_tencent-cloud / create-draft.stderr：Tencent Cloud Markdown editor did not expose a unique ready model
- 2026-12-09_1500_C_tencent-cloud 原始适配器进程错误：Traceback (most recent call last):   File "<string>", line 163, in <module>   File "<string>", line 139, in run   File "<string>", line 107, in cli RuntimeError: create-draft failed; inspect /home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-09/15-00/tencent_c/create-draft.stderr 
- 2026-12-09_1500_D_csdn / csdn_d：未知，最终按钮标记True。已执行最终提交且适配器返回published；实时公开页HTTP521，响应为脚本页面且未匹配文章标题，无法确认公开可见性。不认定为审核驳回，只查询、不重投。

## 运行边界

- zhihu_a未创建平台草稿、未预检或最终提交，不自动恢复。全部掘金及知乎D继续禁用。
- production_enabled=false；使用精确recurring_authorization和15:00本轮ID，无转投、补发、未知重试。
- 午间真实收据、固定22篇完整稿/来源/quality-review、原Excel及暂停配置保持不变；素材台账及标记副本同步。
- 不联系DOT、不调用旧生成器/run-cycle、模型CLI或付费API，不创建或修改日程。
- 逐篇原生收据、预检/提交/回查证据在final-receipts、receipt-history和publication-evidence/1500-*。
