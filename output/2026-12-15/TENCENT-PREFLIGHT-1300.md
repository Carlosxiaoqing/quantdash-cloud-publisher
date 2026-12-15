# 2026-12-15 午间腾讯云预检阻塞

B/C/D均已经创建原生草稿，本轮未进入最终提交；先前持久收据为draft，final_button_clicked=false。平台发布设置窗口未打开，真实页面提示为：

- tencent_b：文中第3处代码块未设置语言，请补全后再操作。
- tencent_c：文中第3处代码块未设置语言，请补全后再操作。
- tencent_d：文中第3、4、5、6处代码块未设置语言，请补全后再操作。

批准Markdown的对应代码块均明确标记text，其他python/bash块未在这些提示中报错。这个对应关系说明text标记进入平台编辑器后未被平台认可；不能将原稿语法检查通过等同于平台语言校验通过。未取得平台内部语言转换数据，尚不声称已经定位具体映射代码。

本次发布任务保存原稿、来源、内容哈希与quality-review，没有修改稿件、部署适配器或自动重试失败预检。服务器适配器前后哈希核对独立保存在publication-evidence；这份记录不表示问题已修复。后续应验证平台支持的纯文本语言设置并补充兼容处理，在重新提交前先查已有草稿和提交记录，不重新创建同文。

原始证据：publication-evidence/1300-tencent-preflight-diagnostics.json（页面文本与控件）、1300-tencent-code-language-static.json（批准稿语言序列）、1300-server-precommit.json（原生草稿与错误）。现有草稿的最终实时状态以PUBLICATION-RESULT-1300.md及逐篇final-receipts为准。未知只查、失败不自动重试。
