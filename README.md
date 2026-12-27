# 风暴海崖 · 古堡之谜

基于 Evennia 6.1 教学世界的中文 MUD。网页入口为 [g.4mr.cn/mud/](https://g.4mr.cn/mud/)，WebSocket 使用 `wss://g.4mr.cn/mud/ws`。游戏内输入「帮助」查看登录方法。新角色可以依次输入「教学」「开始」「爬树」「北」「进店」「取武器」。

原 DND 服务已停用。Maya 的导航直接链接到 `/mud/`，旧书签 `/dnd` 和 `/dnd/` 由 [Maya 网关](https://github.com/42task/maya-server/blob/publish/apps/admin/nginx.conf) 返回 308，跳转到 `/mud/` 并丢弃旧查询参数。旧接口返回 410。Evennia 使用独立账号和数据库，不继承旧游戏的角色、剧情或密钥。

## 微信小程序

在码鸭制造首页点「风暴海崖」。首次按微信提示授权手机号，已验证的登录用户可直接进入。新角色从海崖出发，可以先「爬树」再向北走。返回首页会断开本次连接，同一微信账号再次进入会恢复原角色。网页注册的角色和微信角色相互独立。

小程序只使用已有的 `https://g.4mr.cn` 请求域名。Portal 在 `POST /mud/mini/login` 接收小程序登录凭据，通过固定 HTTPS 地址分别核验平台的 `/api/v1/me/bindings` 和 `/api/v1/me`，只接受已验证手机号的小程序账号。没有眼镜也可以玩。平台负责按 AppID 和 OpenID 确定唯一用户。独立游戏库的新增表 `mini_miniplayer` 只保存该用户身份的摘要和无密码游戏账号的关联。不要在 URL、日志、指令或对话中写入凭据。

登录成功后，客户端只用内存中的游戏令牌发起 `poll`、`send` 和 `close`，都在 `/mud/mini/` 下。轮询最多等待 12 秒，75 秒无活动或达到一小时会话期限后重新验证。消息通过 Evennia 原生会话传递，与网页玩家共用同一世界和 NPC。游戏会话仅在单实例 Portal 中有效。仅生产配置启用此协议，本地验收用下方隔离容器。

请将现有的 `EVENNIA_SECRET_KEY` 和数据库分别妥善备份。身份摘要使用这个持久密钥计算。迁移服务器时保留该密钥，如需轮换，须先设计并完成旧身份映射迁移，否则回访用户会得到新角色。

## 部署

1. 在腾讯云 MySQL 8 中预建空库 `evennia`，使用 utf8mb4。创建同名普通账号，只允许游戏服务器的内网 IP 连接，只授权该库的读写和迁移权限。生产从空世界启动，不导入本机数据库或登录信息。
2. 为 GitHub Actions 关联组织密钥 `TENCENT_DOCKER_USERNAME` 和 `TENCENT_DOCKER_PASSWORD`。推送 `develop` 创建 linux/amd64 镜像，在临时 MySQL 上验证世界初始化、中文交互和重启后的角色存档，然后推送到香港私有镜像仓库。拉取请求只跑测试。
3. 验证成功后，将 `main` 快进到已测提交，再将 `publish` 快进到同一提交。两个分支都从香港拉取对应的 `sha-<完整提交号>` 并复测。只有 `publish` 分支更新生产标签，生产只使用 `:publish`。
4. 首次上线时在 Portainer 新建独立 Stack `evennia`，使用 [Compose 文件](deploy/compose.portainer.yml)。在 Stack 环境变量中设置 `EVENNIA_DB_HOST`、`EVENNIA_DB_PASSWORD` 和独立随机的 `EVENNIA_SECRET_KEY`。保持这些值稳定，不要写入 Git。复用现有 Traefik 的外部网络 `proxy`，无需开放新端口。
5. Watchtower 检测到生产镜像更新后替换游戏容器。CI 轮询 [版本接口](https://g.4mr.cn/mud/version.json)，核对提交、中文网页、客户端脚本和匿名 WebSocket 帮助，并检查共享站点的 `/health`、`/`、`/gb` 以及旧入口的跳转和接口下线状态。变更 Stack 参数需要在 Portainer 单独应用。单实例替换期间在线客户端需要重连。

生产只运行一个副本。初始化会在专用库中写入归属标记，拒绝操作不带标记的非空库。首个系统账号禁止登录。默认不启用付费模型，不提供管理站点或公网 Telnet。原版教程的许可见 [LICENSE](mygame/world/tutorial/LICENSE.txt)。

## NPC 对话

输入「对话」查看当前可交流的角色。掌柜可以传音，例如「掌柜 路怎么走？」。幽灵必须在场且存活，例如「对话 幽灵 你在守护什么？」。幽灵的巡逻与攻击照常进行。回复只发给提问者，模型不能执行命令。每对玩家角色与 NPC 保留最近六轮成功对话，重启后清空。用「掌柜 清空记忆」或「幽灵 清空记忆」分别清除。

生产默认关闭，未配置密钥时返回固定台词。启用时将 [Compose 模板](deploy/compose.portainer.yml) 更新到独立的 Evennia Stack，在 Portainer 环境变量中填写 `DEEPSEEK_API_KEY` 并重新部署。只修改镜像不会为存量 Stack 新增变量。密钥留在服务器，禁止写入仓库、镜像或客户端。模型使用 `deepseek-flash`。玩家主动向 NPC 提问时才会发送提问、已知地点名、角色设定和对应对话历史，普通聊天不会转发。请提醒玩家不要输入敏感信息。

生产按账号共享 6 秒冷却。单实例全服默认每天最多请求 300 次，可在 Stack 中配置 `DEEPSEEK_DAILY_LIMIT`。设为 0 暂停付费调用。按北京时间自然日统计，请求发出前计数，失败也占一次，已用次数保存在 Evennia 数据库。实际费用取决于模型用量。

新增 NPC 可继承 `typeclasses.ai_npc.DeepSeekNPC` 并设置 `persona`，或给实例指定 `db.prompt_prefix`。已有行为的怪物可像 `world.tutorial.mob.Mob` 一样混入 `world.dialogue.DeepSeekDialogue`。两种方法都支持「对话 名字 内容」，默认只允许当面交谈。

## 验证和回退

在装好 Docker、OpenSSL 3、Python 3.12、`websockets==15.0.1` 的环境中执行以下命令。临时容器只向本机开放游戏端口。CI 在临时 Docker 网络内模拟平台身份服务，使用一次性 TLS 证书和独立 MySQL 库检查首次入场、设备账号与未授权账号拦截、游戏指令、重启续玩和退出。线上验证只检查未登录请求被拒绝及原有网页功能。

```sh
docker build --platform linux/amd64 --provenance=false -t evennia-mud:check .
bash deploy/ci-smoke.sh evennia-mud:check local
python3 deploy/verify.py https://g.4mr.cn/mud/ --commit "$(git rev-parse publish)"
```

回退前确认数据库迁移向后兼容，并核对最近的数据库备份。可将本 Stack 的镜像临时固定为上个成功版本的 `sha-<完整提交号>`，关闭本服务的 Watchtower 标签后重新部署。修复并复测后恢复 Compose 配置。不要删除游戏库或改动其他 Stack。

## Rokid 眼镜多人模式

微信小程序在「风暴海岸」绑定眼镜，进入「风暴海崖」可用手机玩。已经绑定的眼镜选择「多人世界」后接管同一微信角色。手机和眼镜一起玩时用两个微信账号，只有处在相同地点且互相可见的角色会出现在同房名单中。游戏角色沿用已有存档，单人剧情仍保存在眼镜上。

眼镜用独立设备凭据向 `POST /mud/mini/glasses` 登录。Portal 仅信任平台 `/api/v1/games/storm-coast/me` 返回的有效签名设备绑定和已验证手机号的用户，并每 45 秒重验。`/mud/mini/login` 仍只接收小程序凭据。游戏令牌用于短期的 poll、send、close、voice 会话。房间快照由服务器按角色实际位置和可见权限生成。眼镜端只执行限定的游戏指令及单行发言。

可选的声网双向 WHIP 需要在部署环境设置 `AGORA_APP_ID`、`AGORA_APP_CERTIFICATE`、`AGORA_WHIP_BASE_URL`。未配置时语音房返回 503，游戏、名单和文字聊天仍可用。房间签名凭据有效 120 秒，切换房间后不可续签旧频道。开发环境在独立数据库和身份服务上执行 `deploy/verify_glasses.py`，检查 12 个眼镜会话与 1 个微信会话同场、移动、消息、权限和退出。
