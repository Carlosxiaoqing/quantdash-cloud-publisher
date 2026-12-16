# 2026-12-16第一批即时恢复发布结果

原逻辑13:00批11篇，知乎A暂停，实际最多10篇。本次预检通过10篇，最终按钮标记10篇。独立回查：{"published": 8, "account_paused": 1, "unknown": 2}。

使用原完整22篇及哈希，先核持久收据，再预检，仅向通过者最终提交，最后只读回查。创建草稿、提交、审核与已公开分开，stored_receipt不单独当公开证明。

| 文章ID | 平台 | 账号 | 实际状态 | 链接 |
| --- | --- | --- | --- | --- |
| 2026-12-16_1300_A_csdn | CSDN | csdn_a | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/172565617) |
| 2026-12-16_1300_A_tencent-cloud | 腾讯云开发者社区 | tencent_a | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2812975) |
| 2026-12-16_1300_A_zhihu | 知乎 | zhihu_a | 账号暂停，未创建草稿/提交 | — |
| 2026-12-16_1300_B_csdn | CSDN | csdn_b | 已公开 | [公开文章](https://blog.csdn.net/quantdash_cc/article/details/172565641) |
| 2026-12-16_1300_B_tencent-cloud | 腾讯云开发者社区 | tencent_b | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2812978) |
| 2026-12-16_1300_B_zhihu | 知乎 | zhihu_b | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2116582023678661045) |
| 2026-12-16_1300_C_csdn | CSDN | csdn_c | 未知（最终结果待确认） | [返回公开地址，待核实](https://blog.csdn.net/2601_96694965/article/details/172565701) · [编辑/草稿](https://editor.csdn.net/md?articleId=172565701) |
| 2026-12-16_1300_C_tencent-cloud | 腾讯云开发者社区 | tencent_c | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2812981) |
| 2026-12-16_1300_C_zhihu | 知乎 | zhihu_c | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2116582579323327791) |
| 2026-12-16_1300_D_csdn | CSDN | csdn_d | 未知（最终结果待确认） | [返回公开地址，待核实](https://blog.csdn.net/2601_96639854/article/details/172565746) · [编辑/草稿](https://editor.csdn.net/md?articleId=172565746) |
| 2026-12-16_1300_D_tencent-cloud | 腾讯云开发者社区 | tencent_d | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2812983) |

## 未完成项与真实错误

- 2026-12-16_1300_A_zhihu：账号暂停，未创建草稿/提交；最终按钮标记False。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-16_1300_C_csdn：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。
- 2026-12-16_1300_D_csdn：未知；最终按钮标记True。公开页HTTP521，公开可见性仍未确认；只查询不重投。 已进入最终提交阶段但结果尚未确认，只查询，不重新点击。

第二批逻辑15:00仍保持原稿，已安排仅今天18:00（Asia/Shanghai）一次性执行，第一批有未决也不转投或重发。原每日05:00/13:00/15:00不改。知乎A两篇继续暂停不自动恢复，掘金全部/知乎D禁用。

production_enabled=false，严格Tailscale CONNECT proxy:8088、HostKeyAlias=111.229.157.34与可信公钥校验。服务器腾讯云仍为已部署新版Markdown，未修改适配器。正文/来源/质量验收与原Excel哈希不变；未知、失败、驳回不自动重投。收据、原生状态和错误见recovery-1300-*及final-receipts。旧13:00/15:00缺稿报告保持原样。
