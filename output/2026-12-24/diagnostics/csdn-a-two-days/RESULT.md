# A组CSDN两天漏发核对：2026-12-24

用户反馈：12月23日13:00和12月24日15:00各缺一篇。两篇均已生成并归档，原因不同，不是账号每天只允许一篇的证据。本次只读SSH核对4个原ID、持久状态及服务器代码，没有平台草稿、预检、发布或重试，没有改写任何原稿、原生收据或最终状态。

| 原文章ID | 结果与原因 | 文章位置/返回地址 |
| --- | --- | --- |
| 2026-12-23_1300_A_csdn | 摘要28字符，服务器要求至少30；prepare-draft明确拒绝，未创建平台草稿、未进入提交 | 昨日articles.md / articles.json；标题“行情快照同一时间戳出现不同价格：保留版本，不自动覆盖” |
| 2026-12-23_1500_A_csdn | 已有最终提交标记和原生收据；普通公开页回查曾HTTP521，原机器状态unknown保留 | https://blog.csdn.net/weixin_45515140/article/details/172943988 |
| 2026-12-24_1300_A_csdn | 已有最终提交标记和原生收据；普通公开页回查曾HTTP521，原机器状态unknown保留 | https://blog.csdn.net/weixin_45515140/article/details/172997484 |
| 2026-12-24_1500_A_csdn | 创建阶段报CSDN category column picker did not open；bridge=creating_draft，没有原生草稿收据或远端ID，未进入最终提交 | 今日articles.md / articles.json；标题“给AI压缩股票历史前，先生成可审计的覆盖摘要与证据切片” |

## 今天15点稿停在哪里

服务器完整待发Markdown仍在：`/home/ubuntu/pi-workspace/quantdash-daily-publisher/app/artifacts/cloud-publisher/2026-12-24/15-00/csdn_a/artifacts/pending/csdn-20261224070649-a37ac56a.md`。对应approved content_sha256为`2ee4e72ceb408fbdca5aadaabd86355080dc1385f334b534bd450da7d9bf1781`；pending文件采用服务器自己的准备文件哈希，二者不能混用。

服务器create_draft的顺序是填标题/正文→打开发布设置→填摘要/标签/分类→校验→点击保存草稿→取得articleId。错误出在分类步骤，位于显式保存草稿之前，所以不能说已经成功存入草稿箱；正文已进入过编辑器，是否存在平台自动保存稿尚未核实，后续恢复必须先查草稿及文章列表，避免重复。

_open_column_picker在点击column_add后轮询20次、每次100ms，名义等待约2秒；未出现column_options即抛异常。这表明就绪等待和错误诊断有薄弱点，但没有历史现场截图/DOM，不能把延迟、页面控件变化或浮层遮挡中的某一项当成已证实唯一根因。今天错误路径没有保存浏览器截图。

## 修复状态与后续边界

昨天摘要漏项已在云端新稿checkpoint、提示词及CONTENT-STANDARD修复，后续新稿归档前必须满足至少30字；今天全部摘要通过。这个修复没有自动修改或补发昨天的旧签名稿。昨天腾讯云独立标签页补丁仅作用于腾讯云，不能宣称已修复CSDN分类选择器。

本次CSDN分类脚本尚未修改或部署，也未做写入式复现；只读取得的服务器模块SHA为`ebe5b6fb0f90697bbf6659666326207782d10f1c51a9ed216228bd7d75fa0e24`。两个漏发ID均未在本次重试。后续需修复并验证分类控件就绪逻辑、保留失败诊断，核对今天是否自动保存；昨日不足摘要需明确修订后重新验收，不能直接反复运行旧publish命令。

当前全天状态和其他稿件不变。production_enabled=false、暂停配置和原日程不变；无DOT、旧生成器、模型CLI或付费API。原始历史报告保持当时结果，不用本次诊断覆写。
