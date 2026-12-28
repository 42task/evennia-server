# 风暴海崖与风暴海岸 · 项目交接

**先分清三个入口。** [风暴海崖网页版](https://g.4mr.cn/mud/)连接线上多人世界。Rokid 眼镜的《风暴海岸》提供单人冒险，也能进入同一个多人世界。浏览器原型用本地角色演示单人冒险、小说和条漫，不会读写线上角色。

交接时，生产接口返回 [`4ef0f74`](https://github.com/42task/evennia-server/commit/4ef0f74b3a9f3914911fed016744042b14cd1361)，已支持眼镜和微信同房。**本次交接只更新代码，未发布生产。** 新增的分线、组队古堡、随机中文名与形象需在新版服务上验收。以后请用[线上版本接口](https://g.4mr.cn/mud/version.json)的 `gitCommit` 判断实际运行版本。

## 从哪里开始

```sh
git clone https://github.com/42task/evennia-server.git
cd evennia-server
```

| 接手内容 | 先看这里 | 重点 |
| --- | --- | --- |
| 服务端游戏逻辑 | [中文指令](mygame/commands/)、[分线](mygame/world/lines.py)、[队伍](mygame/world/parties.py)、[地图初始化](mygame/world/provision.py) | 海岸与公共古堡分别计数，默认每线 30 人，每队最多 5 人。 |
| 微信和眼镜的多人会话 | [账号及旧角色升级](mygame/mini/accounts.py)、[房间视图](mygame/mini/rooms.py)、[Portal](mygame/server/conf/mini_portal.py) | 微信走 `/mud/mini/login`，眼镜走 `/mud/mini/glasses`。同一个微信账号会接管原角色，网页账号独立。 |
| Rokid 眼镜 | [操作与安装](rokid-glasses/README.md)、[开发包](rokid-glasses/dist/storm-coast.aix) | 单人进度保存在设备上。构建从浏览器项目同步 `game.js` 和 `intent.js`，请保留两个目录。 |
| 浏览器原型 | [使用说明](rokid-preview/README.md)、[首章长图](rokid-preview/storm-coast-01.jpg) | 模拟绑定，浏览器按来源保存进度。默认可离线生成初稿和条漫，静态版本不提供云端改写。 |
| 部署 | [流水线](.github/workflows/ci.yml)、[Stack 模板](deploy/compose.portainer.yml)、[部署与回退](README.md#部署) | 游戏容器只包含服务端和网页客户端。眼镜包、原型、微信端分别交付。 |

## 在新机器上验证

以下命令均从仓库根目录执行。前端使用 Node.js 24。浏览器演示和自动化测试无需真实微信账号或付费服务密钥。

**浏览器原型**　执行后打开 [本机演示](http://127.0.0.1:4173/) 或 [第一章条漫](http://127.0.0.1:4173/?comic=1)。用文字依次尝试「爬树」「北」「进店」，刷新后检查进度。按 Ctrl+C 停止本地服务。

```sh
(cd rokid-preview && npm ci && npm test && npm run dev -- --port 4173 --strictPort)
```

**眼镜和可选语音**　眼镜检查需要 `unzip`。下列命令不会向设备安装应用。连接开发模式眼镜后，按[真机步骤](rokid-glasses/README.md#运行和复验)使用 ADB 安装和启动。语音测试使用模拟服务。

```sh
(cd rokid-glasses && npm ci && npm test && npm run build)
(cd rokid-preview/voice && npm ci && npm test)
```

**多人服务**　准备 Python 3.12、Docker、OpenSSL 3 和 Bash。以下脚本构建隔离测试镜像，临时创建 MySQL 和模拟身份服务，测试结束会清理容器。请勿把测试脚本指向生产数据库。根目录的 macOS 启停脚本仅适用于已初始化的本机教学世界。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install websockets==15.0.1
docker build --platform linux/amd64 --provenance=false -t evennia-mud:check .
PYTHON="$PWD/.venv/bin/python" bash deploy/ci-smoke.sh evennia-mud:check local
```

本次本地复验通过了 66 项 Evennia 测试、41 项浏览器测试、48 项眼镜及共用剧情测试、3 项可选语音测试。眼镜开发包也通过了解包和模拟启动检查。服务端集成验收以[对应提交的 GitHub Actions](https://github.com/42task/evennia-server/actions/workflows/ci.yml) 为准，默认检查重启续玩、13 人眼镜与手机同房、32 个网页账号的分线和两队独立进堡。

## 微信联调与下一步

配套 API 和小程序在私有仓库 [42task/maya-server](https://github.com/42task/maya-server)，接手微信端需另有读取权限和小程序测试权限。以 [API 版本 adf394f](https://github.com/42task/maya-server/commit/adf394f3981e0de64f0d632db41446c6a37563ce) 和 [小程序分支 feature/stormcliff-mini](https://github.com/42task/maya-server/tree/feature/stormcliff-mini) 的 `3ba5bd5` 为联调基线。既有记录显示开发版 `2026.1228.0240` 已上传，体验版指向和审核状态需在微信公众平台核对。

1. 用微信 A 在「码鸭制造 → 风暴海岸」显示绑定码，眼镜扫码，手机确认六位数一致，再从眼镜进入「多人世界」。[绑定流程](rokid-glasses/platform/README.md)
2. **用另一个微信账号 B** 从「风暴海崖」进入。两人在海崖会合。新版若看不到对方，手机输入「分线」和「换线 眼镜角色名」，再核对眼镜的「同房旅人」。
3. 手机发送「说 你好」，眼镜从「房间发言」确认回复。手机先「爬树」再「北」，眼镜名单应移除 B。「返回海崖」后应重新出现。
4. 在新版用两个网页角色测试「邀请 角色名」「接受邀请」「队伍」「队聊 过桥」。过桥后应进入同一队伍副本，离队者应回到公共门楼。[完整指令](README.md#多人同行)

优先补测两台设备的真实扫码、长按松开、录音、朗读、随机头像和老角色续玩。真实声网通话、混音、MiniMax 识别效果与费用尚未验证。未配置声网时语音房返回 503，文字游戏可继续。

## 发布与数据保护

- `develop` 构建并验证镜像。通过后将 `main` 快进到同一提交并复测。只有准备上线时才推进 `publish`，它会更新生产镜像标签。发布后核对版本接口和重连续玩。回退步骤见[验证和回退](README.md#验证和回退)。
- 生产保持单实例。数据库连接依赖 `EVENNIA_DB_HOST` 和 `EVENNIA_DB_PASSWORD`。**迁移前备份数据库，另行保管并沿用原来的 `EVENNIA_SECRET_KEY`**，否则回访玩家可能被映射成新角色。升级时会为符合条件的旧自动名角色补发名字和形象。
- 生产配置、数据库、登录资料和密钥均不随代码交接。由管理员通过部署平台授予所需权限。按需单独启用 [NPC 对话](README.md#npc-对话)、[眼镜语音房](rokid-glasses/README.md#声网语音房) 或 [浏览器语音](rokid-preview/voice/README.md)。不要把凭据填入前端或提交到 Git。
