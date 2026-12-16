# 2026-12-16两批临时发布执行与恢复约束

用户明确授权第一批立即、第二批仅当天18:00；不是改变每日05:00/13:00/15:00日程。第二批等待第一批回查完成，于18:04起处理，逻辑15:00与全部原ID不改。环境、启动日期、版本、暂停、精确授权、render、来源和正文哈希均先验证。

先只读检查本地receipts/final-receipts/receipt-history及服务器bridge-state/native receipt，已有记录只查询。两个恢复批各10个非暂停账号在各自初始检查均无记录。再逐篇调用现有pipeline.publish(..., article_ids=[原ID])进行草稿/平台预检；知乎A仅本地account_paused记录，不SSH平台操作。逐篇调用同样pipeline.publish(..., commit=True, article_ids=[预检合格原ID])到最终提交，提交开始ID在调用前持久记录；不合格子集不提交。服务器bridge与平台锁是第二层防重保护。

每次阶段都记录recovery-1300/1500-run.json，预检、提交的原始pipeline返回保存在receipt-history分目录，服务器原生收据保留原路径。snapshot保存bridge/native关键字段及适配器模块SHA256，独立解析服务器待发布文件还原标题正文计算内容SHA256，证明与批准稿一致。原生prepared哈希是另一种格式，不能仅因它不同于pipeline内容哈希就认定串稿。

最终逐篇运行现有scripts/remote_query.py，只读publish-status和适配器公开页核验；stored_receipt不足以证明公开。CSDN未知最多再做一次无登录公开HTTP检查，HTTP200且精确H1匹配才提升公开，HTTP521仍未知。所有查询时间与真实链接、服务器错误都保存，不能从最终按钮标记推导公开。原13:00/15:00缺稿报告及旧aggregate备份保留历史时点。

恢复本次任务：先读STATUS、publication-result.json、final-receipts及两个recovery-run。已经开始创建、最终提交、失败或未知的ID不再创建/预检/最终点击，仅按需要查询。两个临时授权已消费；当天18:00不自动延期，不能对明天或其他稿复用。知乎A须用户明确确认恢复，全部掘金/知乎D禁用。不联系DOT、不调用服务器旧生成器、嵌套模型CLI或付费模型API。production_enabled=false。

完整22篇/来源/验收、原Excel与第一批最终收据哈希在第二批前后核对，服务器适配器哈希前后核对。没有修订正文或输出格式。台账标记生成与发布状态，失败/未知同样已用，原Excel不回写；剩Sheet2思路1条，下一完整日还缺7条Sheet2新来源。
