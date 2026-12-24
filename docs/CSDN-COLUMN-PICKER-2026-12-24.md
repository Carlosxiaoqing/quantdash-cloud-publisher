# CSDN分类选择器修复与A组单篇恢复

用户于2026-12-24明确要求“把今天的补发吧，问题尝试去修复”。本次只恢复原ID `2026-12-24_1500_A_csdn`，不改稿件、标题/正文哈希或来源，不补发昨天摘要不足稿，不改变定时任务、暂停和production_enabled=false。

原报错为 `CSDN category column picker did not open`，发生在显式保存草稿之前。只读复现时原选择器约0.2秒可打开，历史触发未复现，没有原时点DOM/截图，不能宣称已证实唯一原因。原实现点击后轮询20×100ms，约2秒。

仓库补丁 `scripts/server_adapters/patch_csdn_column_picker.py` 只替换 `_open_column_picker`：点击一次后等待至多15秒，已经打开时不再点击，保持既有选择器与分类回读校验；失败保存控件可见性、时长及去敏URL元数据，不保存查询值、表单值、Cookie或页面HTML。对未知旧实现拒绝应用，不自动重试创建/提交。

服务器旧SHA：`ebe5b6fb0f90697bbf6659666326207782d10f1c51a9ed216228bd7d75fa0e24`。

已部署SHA：`d4ef701bf248faea70aebf9bbdd0aecadf84117431a2c18407c052d61e8221b6`。

服务器备份：`/home/ubuntu/pi-workspace/quantdash-daily-publisher/data/adapter-backups/csdn-a-20261224/`。原子部署前后490份配置及原生收据哈希不变，其他适配器代码不变。150项测试通过，包括延迟超过旧2秒限制、已打开不重复点击、超时失败与敏感值去除；候选两轮、实际安装版一轮完整正文/分类/设置/最终按钮检查通过，检查时阻断所有平台写请求，保存及发布均0。

恢复前两次正常后台完整分页，各核对462篇文章和11条草稿，目标同标题及规范化标题匹配均0。直接列表请求401，没有绕过认证，改用后台正常翻页完成核对。证据在 `evidence/csdn-column-picker-2026-12-24/`；原失败现场、报告和收据备份在 `output/2026-12-24/recoveries/csdn-a-20261224/before/` 及服务器 recovery-backups。

最终恢复结果以 `output/2026-12-24/recoveries/csdn-a-20261224/RESULT.md` 和真实收据为准；部署/预检通过不等于已经公开。授权一次性使用，已有提交或未知结果只查询，不得重复消费恢复授权。原午间和下午报告保留当时快照，其他账号不重投。
