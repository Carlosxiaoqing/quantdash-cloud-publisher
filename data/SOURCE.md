# 素材来源

source_articles.xlsx 是用户在本地工作区提供的工作簿1.xlsx的逐字节副本，两张工作表为腾讯云和Sheet2。来源行数、哈希、可用量通过脚本实际检查，不手动编写不存在的文章。

2026-12-06 DOT确认：其Library中的工作簿1.xlsx文件ID为libfile_993c265f26808191a9206c839c2ae945，列A使用状态、B原文标题、H原文全文哈希_sha256、I原文全文_1。该ID只作来源记录，不是可公开下载链接。

prompts/three-platforms.md 来自DOT这次交付的附件 QuantDash-CSDN-知乎-稀土掘金-三篇Prompt.md（Library ID libfile_ce2ec9ce5fd081918b2ebe886bf59327），2026-12-06下载后保留原文。four-platforms-original.md保留用户本地新版四平台prompt.md作历史依据。

prompts/tencent-cloud.md 已于2026-12-06从DOT提供的 QuantDash-腾讯云-单篇Prompt.md 原附件恢复，替换临时整理版，内容保持原样。

DOT补交的25条历史来源保存在legacy_sources_2026-12-06.csv，逐条核对工作表、实际Excel行号和H列哈希后导入legacy_usage.json。原表A=1仍单独排除。原始发布状态表保存在legacy_publish_2026-12-06.xlsx，原件不改。已交付、已提交、审核中、已公开保持不同语义。

Excel中的使用状态只反映该副本的时间点，不能单独替代交付与发布台账。正式切换时要刷新此次快照之后的新增交付。
