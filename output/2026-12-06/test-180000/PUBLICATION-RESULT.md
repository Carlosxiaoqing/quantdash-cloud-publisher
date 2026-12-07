# 2026-12-06 / test-180000 一次性发布结果

回查完成时间：2026-12-07T14:20:10.387502+08:00（北京时间）。

共14篇：已公开 6篇，审核中 0篇，已提交（公开待确认） 3篇，草稿（提交失败） 1篇，失败（未创建草稿） 3篇，未知（已尝试最终提交） 1篇。

通过 Tailscale HTTP CONNECT proxy:8088 调用服务器现有适配器，StrictHostKeyChecking=yes，HostKeyAlias=111.229.157.34。production_enabled=false，原计划、稿件、来源输入、validated.json 和工作流配置保持逐字节一致。未联系DOT、未创建日程、未调用旧生成流程。

| 文章ID | 平台 | 账号 | 实际状态 | 可用链接 |
| --- | --- | --- | --- | --- |
| `2026-12-06_test-180000_A_csdn` | CSDN | `csdn_a` | 已公开 | [公开文章](https://blog.csdn.net/weixin_45515140/article/details/171982377) |
| `2026-12-06_test-180000_A_tencent-cloud` | 腾讯云 | `tencent_a` | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2804101) |
| `2026-12-06_test-180000_A_zhihu` | 知乎 | `zhihu_a` | 未知（已尝试最终提交） | [编辑/草稿](https://zhuanlan.zhihu.com/p/2113271214064063907/edit) |
| `2026-12-06_test-180000_A_juejin` | 掘金 | `juejin_a` | 失败（未创建草稿） | — |
| `2026-12-06_test-180000_B_csdn` | CSDN | `csdn_b` | 已提交（公开待确认） | [返回链接（公开待确认）](https://blog.csdn.net/quantdash_cc/article/details/171982493) |
| `2026-12-06_test-180000_B_tencent-cloud` | 腾讯云 | `tencent_b` | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2804105) |
| `2026-12-06_test-180000_B_zhihu` | 知乎 | `zhihu_b` | 已公开 | [公开文章](https://zhuanlan.zhihu.com/p/2113271622941553954) |
| `2026-12-06_test-180000_B_juejin` | 掘金 | `juejin_b` | 失败（未创建草稿） | — |
| `2026-12-06_test-180000_C_csdn` | CSDN | `csdn_c` | 已提交（公开待确认） | [返回链接（公开待确认）](https://blog.csdn.net/2601_96694965/article/details/171982604) |
| `2026-12-06_test-180000_C_tencent-cloud` | 腾讯云 | `tencent_c` | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2804106) |
| `2026-12-06_test-180000_C_zhihu` | 知乎 | `zhihu_c` | 草稿（提交失败） | [编辑/草稿](https://zhuanlan.zhihu.com/p/2113272043529565851/edit) |
| `2026-12-06_test-180000_D_csdn` | CSDN | `csdn_d` | 已提交（公开待确认） | [返回链接（公开待确认）](https://blog.csdn.net/2601_96639854/article/details/171982715) |
| `2026-12-06_test-180000_D_tencent-cloud` | 腾讯云 | `tencent_d` | 已公开 | [公开文章](https://cloud.tencent.com/developer/article/2804115) |
| `2026-12-06_test-180000_D_juejin` | 掘金 | `juejin_d` | 失败（未创建草稿） | — |

## 剩余未完成项

- `2026-12-06_test-180000_A_zhihu`：最终提交标记为true；仅执行publish-status回查，仍未确认发布结果。不得再次提交。
- `2026-12-06_test-180000_A_juejin`：摘要为38字，低于现有适配器至少50字的要求；prepare-draft失败，未创建平台草稿。保持原稿不变；需显式修订摘要后才能继续。
- `2026-12-06_test-180000_B_csdn`：适配器有已发布收据，但独立公开HTTP回查返回521，现有浏览器返回403；未确认公开可见，也没有证据标记为审核中。保留返回链接，仅继续查询，不重发。
- `2026-12-06_test-180000_B_juejin`：摘要为34字，低于现有适配器至少50字的要求；prepare-draft失败，未创建平台草稿。保持原稿不变；需显式修订摘要后才能继续。
- `2026-12-06_test-180000_C_csdn`：适配器有已发布收据，但独立公开HTTP回查返回521，现有浏览器返回403；未确认公开可见，也没有证据标记为审核中。保留返回链接，仅继续查询，不重发。
- `2026-12-06_test-180000_C_zhihu`：现有适配器报错：Zhihu question search returned no selectable result。最终提交标记为false，保留现有草稿；未重试。
- `2026-12-06_test-180000_D_csdn`：适配器有已发布收据，但独立公开HTTP回查返回521，现有浏览器返回403；未确认公开可见，也没有证据标记为审核中。保留返回链接，仅继续查询，不重发。
- `2026-12-06_test-180000_D_juejin`：摘要为36字，低于现有适配器至少50字的要求；prepare-draft失败，未创建平台草稿。保持原稿不变；需显式修订摘要后才能继续。

## 收据与验证

每篇保存了预检、提交阶段收据、服务器原生持久收据和最终回查结果；机器可读详情在 publication-result.json 和 final-receipts/。未知提交的防重标记保留在服务器，未重复点击。

公开结果通过现有适配器回查；final-receipts 中的 status_query 保存了实时回查原始结果。

## 平台元数据提示

- `2026-12-06_test-180000_A_zhihu`：不可用标签=[]；不可用话题=["python"]。
- `2026-12-06_test-180000_B_csdn`：不可用标签=[]；不可用话题=[]。Independent public-page check was not confirmed; retain submitted status and query only.
- `2026-12-06_test-180000_C_csdn`：不可用标签=[]；不可用话题=[]。Independent public-page check was not confirmed; retain submitted status and query only.
- `2026-12-06_test-180000_C_zhihu`：不可用标签=[]；不可用话题=["股票数据", "python"]。
- `2026-12-06_test-180000_D_csdn`：不可用标签=["python", "QuantDash", "量化交易", "股票数据", "pandas"]；不可用话题=[]。Independent public-page check was not confirmed; retain submitted status and query only.
