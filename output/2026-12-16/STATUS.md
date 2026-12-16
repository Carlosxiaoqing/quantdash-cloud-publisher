# 2026-12-16当前状态：两批临时发布已执行并回查

22篇完整稿、16来源、quality-review和原内容哈希保持不变。第一批按用户要求即时发布，第二批原逻辑15:00今天移至18:00；第二批等待第一批提交和回查、平台锁空闲，于北京时间18:04开始，原ID不改。两批实际结果：{"published": 18, "account_paused": 2, "unknown": 2}，原生最终按钮标记20篇；第一批{"published": 8, "account_paused": 1, "unknown": 2}，第二批{"published": 10, "account_paused": 1}。

全部22篇ID/平台/账号/哈希/状态/链接/真实错误见PUBLICATION-RESULT.md、publication-result.json及final-receipts。分别见PUBLICATION-RESULT-RECOVERY-1300/1500.md，逐步证据看publication-evidence/recovery-1300/1500-*。旧定时两轮缺稿记录保留历史时点，不覆盖本次真实收据。草稿、提交、审核、公开与未知分开，没有把stored_receipt当公开证据。

未知仅查不重投、审核驳回不重投；知乎A两篇继续暂停（不创建平台草稿/平台预检/提交），须用户确认恢复；全部掘金/知乎D禁用，不挪账号凑数。本次18:00是当天一次性移时，原每日05:00/13:00/15:00不变，不自动延期。production_enabled=false。

严格Tailscale CONNECT、公钥/HostKeyAlias校验通过；腾讯云四账号两轮使用新版Markdown，模块前后哈希见证据。本次未更改服务器适配器，未改原Excel、正文、来源和验收，第一批最终收据在第二批前后哈希不变。无DOT、旧生成器、模型CLI或付费API。

最新素材核对：8fa7fa1已补入两表各100行标题＋完整思路（同一批100个唯一题），全部未使用。现可选记录Sheet2 101、腾讯云125，跨表唯一126题；此前“Sheet2剩1条、还缺7条”是补充前快照，已由此次统计覆盖。导出与校验见source-table-check/，不重复取已占用/生成/失败/未知素材。生成详情GENERATION-RESULT.md。本文件只报告已观测结果，不承诺平台登录/审核/公开探测在下一轮必定成功。
