# 2026-12-08 当前状态

完整稿22/22篇，full-source-r1与render通过；13:00和15:00两轮均已执行并完成独立回查。实际状态以真实收据和实时证据为准。

全天统计：{"published": 17, "draft": 1, "account_paused": 1, "unknown": 3}，发布/公开结果待确认4篇。

13:00：{"published": 10, "draft": 1}。

15:00：{"published": 7, "account_paused": 1, "unknown": 3}；原计划11篇，zhihu_a暂停，实际可处理10篇（A/B/C/D=2/3/3/2）。

逐篇文章ID、平台、账号和链接见PUBLICATION-RESULT.md及两份PUBLICATION-RESULT-1300/1500.md；结构化结果为publication-result.json和分轮JSON，真实收据在final-receipts。原始预检/提交在receipts、receipt-history及publication-evidence，不重跑任何已有提交。

## 未完成与重跑保护

- 2026-12-08_1300_A_zhihu：draft。精确稿件GET接口仍为draft、has_publishing_draft=false；发布权限is_able_to=true，未取得明确拒绝原因。最终提交曾尝试，保持未知提交保护，不重投。 已尝试最终提交但未确认完成；仅查询，禁止重复提交。
- 2026-12-08_1500_A_zhihu：account_paused。用户于2026-12-08确认zhihu_a因广告营销被禁言，截图显示12天后恢复；立即暂停该账号创建平台草稿和最终提交。
- 2026-12-08_1500_B_csdn：unknown。适配器返回published且已点击最终提交；匿名HTTP返回521/安全验证，独立匿名浏览器返回403 Forbidden WAF。当前无法核实公开状态，不认定为平台审核驳回，只查询、不重投。
- 2026-12-08_1500_C_csdn：unknown。适配器返回published且已点击最终提交；匿名HTTP返回521/安全验证，独立匿名浏览器返回403 Forbidden WAF。当前无法核实公开状态，不认定为平台审核驳回，只查询、不重投。
- 2026-12-08_1500_D_csdn：unknown。适配器返回published且已点击最终提交；匿名HTTP返回521/安全验证，独立匿名浏览器返回403 Forbidden WAF。当前无法核实公开状态，不认定为平台审核驳回，只查询、不重投。

知乎A暂停依据为用户文字及截图（广告营销禁言、当时显示剩余12天），不自动恢复，待用户确认。所有未知提交只查询、不重投；审核驳回不自动重投。12月7日知乎A历史未知提交与主题复用审计继续保留。

## 验证与运行边界

两轮均核验完整22篇、来源/内容哈希和固定账号矩阵，使用受管Tailscale CONNECT proxy:8088与严格HostKeyAlias=111.229.157.34/可信主机公钥。15:00暂停账号在适配器调用前跳过，服务器该时段没有该账号草稿目录。证据见publication-evidence/1500-run.json、1500-server-before/precommit/after.json、1500-live-query.json及publication-validation-1500.json。

原稿、plan、quality-review、原始Excel及13:00真实收据逐字节保留。已用标题台账及标记副本更新；原始素材不回写，不因为失败、未知或暂停重选素材。69项仓库测试通过；文章代码只做此前静态检查，未执行行情/回测或模型调用。

production_enabled=false，使用精确recurring_authorization和account-pauses覆盖。全部掘金、知乎D禁用，知乎A继续暂停。无转投、补发、DOT联系、旧生成器/run-cycle、模型CLI或付费API调用；本次未创建或修改日程。

CSDN B/C/D本轮均已点击最终提交，适配器返回published；匿名HTTP521、安全验证及独立匿名浏览器403 WAF使公开状态暂不能核实。这不是已取得平台审核驳回证据。保留原生返回的公开URL供核对，只查询、不重投，不绕过安全验证。额外只读证据见publication-evidence/1500-csdn-anonymous-http.json和1500-csdn-anonymous-browser.json。
