# 2026-12-08 15:00轮真实发布结果

原计划11篇，zhihu_a暂停1篇，实际可处理10篇（A/B/C/D=2/3/3/2）。实际回查统计：{"published": 7, "account_paused": 1, "unknown": 3}。

使用现有适配器预检与最终提交，再独立只读回查。创建草稿、提交尝试与确认公开分开记录，stored_receipt不单独作为当前公开证明。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-08_1500_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/172053943) |
| 2026-12-08_1500_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2805340) |
| 2026-12-08_1500_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | 无平台链接 |
| 2026-12-08_1500_B_csdn | CSDN | csdn_b | 未知（公开/发布结果待确认） | [公开地址（待核实）](https://blog.csdn.net/quantdash_cc/article/details/172053975) · [编辑页](https://editor.csdn.net/md?articleId=172053975) |
| 2026-12-08_1500_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2805341) |
| 2026-12-08_1500_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113649690310865990) |
| 2026-12-08_1500_C_csdn | CSDN | csdn_c | 未知（公开/发布结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96694965/article/details/172054026) · [编辑页](https://editor.csdn.net/md?articleId=172054026) |
| 2026-12-08_1500_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2805345) |
| 2026-12-08_1500_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113650135758541873) |
| 2026-12-08_1500_D_csdn | CSDN | csdn_d | 未知（公开/发布结果待确认） | [公开地址（待核实）](https://blog.csdn.net/2601_96639854/article/details/172054093) · [编辑页](https://editor.csdn.net/md?articleId=172054093) |
| 2026-12-08_1500_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2805346) |

## 未完成与真实错误

- 2026-12-08_1500_A_zhihu / zhihu_a：账号暂停，未创建草稿/提交，最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-08_1500_B_csdn / csdn_b：未知，最终按钮标记True。适配器返回published且已点击最终提交；匿名HTTP返回521/安全验证，独立匿名浏览器返回403 Forbidden WAF。当前无法核实公开状态，不认定为平台审核驳回，只查询、不重投。
- 2026-12-08_1500_C_csdn / csdn_c：未知，最终按钮标记True。适配器返回published且已点击最终提交；匿名HTTP返回521/安全验证，独立匿名浏览器返回403 Forbidden WAF。当前无法核实公开状态，不认定为平台审核驳回，只查询、不重投。
- 2026-12-08_1500_D_csdn / csdn_d：未知，最终按钮标记True。适配器返回published且已点击最终提交；匿名HTTP返回521/安全验证，独立匿名浏览器返回403 Forbidden WAF。当前无法核实公开状态，不认定为平台审核驳回，只查询、不重投。

## 边界与证据

- zhihu_a没有平台草稿或提交动作，暂停配置未更改，不自动恢复。全部掘金和知乎D继续禁用。
- production_enabled=false，仅固定recurring_authorization与15:00范围；没有转投、补发或重试未知提交。
- 完整22篇归档、来源与quality-review哈希保持不变；原Excel不回写，失败和未知也保持已用。
- 13:00真实收据保留，未重跑其发布。既有知乎A历史草稿和未知提交不重投。
- 原始预检、提交、原生收据和实时回查见publication-evidence/1500-*、receipt-history/preflight-1500与final-receipts。
- 不调用旧生成器/run-cycle、模型CLI或付费API，不联系DOT，不创建或修改定时任务。
