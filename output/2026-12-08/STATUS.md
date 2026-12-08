# 2026-12-08 当前状态

最新用户覆盖：zhihu_a因广告营销禁言（用户附图显示12天）暂停，不创建平台草稿、不提交，不自动恢复。今天15:00原11篇中跳过知乎A，其余10个按计划继续；已有13:00真实结果和未知提交原样保留。配置见config/account-pauses.json，依据见account-pauses/zhihu-a.md。

完整稿22/22篇，full-source-r1与render通过。13:00首次自动发布已实际执行并回查：11篇均完成预检和一次最终提交尝试，10篇实时确认公开，知乎A当前草稿/最终提交结果未知1篇。

| 轮次 | A组 | B组 | C组 | D组 | 当前结果 |
| --- | --- | --- | --- | --- | --- |
| 13:00 | 3 | 3 | 3 | 2 | 公开10，草稿且提交结果未知1 |
| 15:00 | 3 | 3 | 3 | 2 | 未提交11，留待既有下午任务 |

逐篇账号、文章ID和可用链接见PUBLICATION-RESULT-1300.md及publication-result-1300.json；整天概览见PUBLICATION-RESULT.md/publication-result.json；真实收据在final-receipts，原始尝试在receipts，预检备份在receipt-history/preflight-1300。不要重跑13:00的publish。

## 未完成项与错误

- 2026-12-08_1300_A_zhihu / zhihu_a：最终按钮标记true；实时GET稿件接口返回draft、has_publishing_draft=false，发布权限is_able_to=true，未取得明确拒绝原因。仅可查询，不创建新草稿、不再次提交。编辑链接见本轮结果；不能写为已公开或审核中。
- 腾讯云A提交后的等待曾超时150秒，保留原始failed_or_unknown收据；后续实时回查已确认公开，不能因旧错误补发。
- 15:00轮11篇未执行；下午任务只处理15:00固定ID，先查本地/服务器收据，恢复同一plan与完整稿，不重抽主题、不补投13:00未知稿。
- 12月7日test-190000的知乎A历史未知提交及3个历史已用主题复用审计继续保留，不自动重投、删文或补发。

## 运行证据与约束

实例Running且配置版本匹配最新发布，受管Tailscale CONNECT与严格HostKeyAlias=111.229.157.34/可信公钥实际验收通过。证据见publication-evidence/1300-ssh-acceptance.log、1300-run.json、1300-server-before/precommit/after.json。

11篇均从not_started开始；11份原生预提交草稿哈希一致且final_button_clicked=false，预检通过后只执行一次提交。本次11份最终点击标记均为true。实时回查见1300-live-query.json，知乎A额外只读GET证据见1300-zhihu-a-readonly-status.json；该检查屏蔽非GET/HEAD/OPTIONS请求。结果校验见publication-validation-1300.json；仓库69项测试通过。

05:00生成的正文、来源与quality-review哈希保持不变；16条素材及已用标题台账已同步状态，失败/未知也算已用。原Excel逐字节未变，标记副本为source_usage_marked.xlsx。稿件91组FAQ、74块Python、27块Shell、2块JSON只作静态检查，5块text保留，没有执行文章代码。

production_enabled=false；仅精确recurring_authorization内固定11账号。全部掘金和知乎D禁用。无额外日程、无DOT联系、无旧生成器/run-cycle或模型CLI/付费API调用。

## 15:00任务执行中

已核验当天完整22篇及质量哈希，15:00原计划11篇中zhihu_a暂停，其他10篇可处理（A/B/C/D=2/3/3/2）。严格主机密钥SSH及本地/服务器排重通过，初始均not_started；开始现有pipeline预检。未确认公开前不计为成功，不触碰13:00历史收据。

15:00预检完成：10/10可发布稿通过，zhihu_a暂停1篇。10份原生草稿均未点击最终提交，哈希匹配；暂停账号没有服务器草稿目录。预检收据备份receipt-history/preflight-1500，即将按既有授权执行一次最终提交。

15:00提交阶段已完成：10个未暂停账号均返回published，zhihu_a返回account_paused。正在独立只读回查；未将适配器返回直接当作公开确认。
