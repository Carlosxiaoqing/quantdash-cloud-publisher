> 本文保留接入历史与可信公钥。当前连接已通过实际验收，最新账号/授权/调度读 [START-HERE.md](START-HERE.md)，不要据旧段落认定尚未连通。

# 云端 SSH 的配置与验收

2026-12-06：用户选择本轮14篇从云端生成、从云端SSH实发，完整验证链路。不能用本机SSH代替云端验收。

## 已完成

- 私有仓库可从云端读取。测试批次 `output/2026-12-06/test-180000/` 的14篇由云端生成，提交 `31962795954c74666ad45ac062de978fbb4d95b2`。
- 14个ID、8条来源、A/B/C/D=4/4/3/3、最短正文1612字符、27个Python代码块语法检查通过；原Excel未更改。
- 建立本仓库专用云端环境设置草稿，依赖安装、工作簿预览与原13项测试已在云端通过。尚未发布环境。
- 本机至服务器SSH已连接。云端至服务器尚未验证，尚未提交本批次文章；正式日程尚未启用。

## 必须完成的配置

当前受管云端的出站原生TCP需要获准的Tailscale路径。HTTP域名白名单和云机器的入站“SSH访问”开关都不能替代它。

1. 用户登录/注册自己的Tailscale网络，将服务器作为设备加入。服务器保留普通OpenSSH认证，不启用Tailscale SSH，不作为出口节点，不发布子网路由。保留当前DNS设置。
2. 在云端环境“高级 → Tailscale”填入同一网络的认证密钥。供短期云实例使用的密钥需要支持后续实例加入；具体可复用、临时节点与访问范围应由用户在设置中审阅。密钥只在设置填写，不在聊天、仓库或日志出现。
3. 在环境变量中安全设置 `PUBLISH_SSH_PRIVATE_KEY_B64`。不要使用HTTP密钥占位符作为原生SSH私钥。环境绑定与密钥是否对定时任务可用必须实测。
4. 设置 `PUBLISH_SSH_HOST` 为该服务器的真实Tailscale IPv4或MagicDNS名称，`PUBLISH_SSH_USER=ubuntu`、`PUBLISH_SSH_PORT=22`。
5. 设置 `PUBLISH_SSH_USE_VPN_PROXY=true`，通过托管代理 `proxy:8088` 的HTTP CONNECT连接。需安装维护版socat，且在允许访问该代理的外层命令环境运行；仍遵守云端网络策略。不能改用HTTP代理绕过TCP限制。
6. 设置 `PUBLISH_SSH_HOST_KEY_ALIAS=111.229.157.34`，`PUBLISH_SSH_KNOWN_HOSTS` 用已核验的以下主机公钥（公钥可公开）：

```
111.229.157.34 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIF/f1BVbTXeowVuTRLH8CZKun6IzHFUftHjtlmIxmUkc
```

指纹：`SHA256:FvYT+uB6vMYFDADty6jCcuqlmHfMSJrbQwbHhmSrRkA`。即使运输地址变化，仍严格校验同一台服务器的身份，不使用StrictHostKeyChecking=no。

## 验收顺序

先审核/保存/发布环境，再从新版配置启动的云端任务验证只读SSH：用户、主机名、固定Python与发布目录。必须保留真实命令结果，不能因密钥已填写就标记连通。

使用已预留的本轮14篇，不重新抽题。先预检，再在同一批次执行：

```
python3 scripts/pipeline.py publish --date 2026-12-06 --batch test-180000 --slot test-180000
python3 scripts/pipeline.py publish --date 2026-12-06 --batch test-180000 --slot test-180000 --commit
```

脚本按账号保留服务器持久收据，未知提交仅查询，不能再次点击。逐篇核对草稿/已提交/审核中/已公开/失败/未知，不混报。完成后提交receipts到仓库。

最后用正式云端定时触发验证凭据和网络继承，暂停重叠的旧DOT任务，才启用每日13:00/15:00各14篇。云端任务启动有延迟，不能承诺秒级准点。

## 2026-12-07 接入进展

- 用户已自行Connect服务器。真实状态为Running，Tailscale IPv4为100.119.224.76，MagicDNS为quantdash-publisher.taila1beb7.ts.net。
- 发布专用SSH公钥指纹：SHA256:+hTiDgds3q/uQARfUL6zY8bQTLxk49wgqvEfqrtpXiw。服务器authorized_keys已核验该公钥只有一条，带restrict与from=100.64.0.0/10。现有登录密钥保留。
- 云端草稿已填入六项公开连接参数（主机公钥、目标地址、用户名、端口、VPN代理开关、HostKeyAlias）。SSH私钥及Tailscale认证密钥仍待用户在设置填写。
- 云端已安装socat 1.8.0.3，校验Debian包SHA-256，15项测试通过；安装脚本和启动说明已保存、读回。
- 拟建tag:codex-publisher，仅管理员分配；将默认全互通收窄为成员访问自己设备、该标签仅访问100.119.224.76的tcp:22，保留已有成员SSH规则并增加允许/拒绝测试。自动审批要求这项具体策略变更的当场确认；原ACL未改变，确认卡待回复。不能把总体授权推定为已通过该审批。
- 旧设置页刷新也被自动审批拦截（担心两项草稿变更丢失），保留原页后在新页读回相同草稿，没有丢弃设置。
