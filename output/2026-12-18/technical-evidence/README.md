# 2026-12-18技术核查

官方SDK 0.1.0发布包由此前已校验副本复用并逐项重新阅读，来源与轮子SHA见api-review.json/reading-review.json；本次补齐instruments.py。原文/思路提供主题，不作为新增能力证明。官方文档站两次实际CONNECT403保存在documentation-access.json，未绕过访问限制；仅把实际核实的官方精确版本发布页加入候选参考，原标题/思路与原Excel不改，manifest绑定参考补充，见reference-supplement.json。

115段Python与2段Shell只作静态语法检查，人工断言、联网请求、回测、绘图、通知与调度示例均未执行。完整稿中交易日历、单位换算、价格许可、撮合与资金规则均作为明确的应用前提，未虚构SDK服务。
