# 风暴海岸 · Rokid AI Glasses

[下载开发包](dist/storm-coast.aix) · [游戏首屏](verification/first.png) · [多人实机画面](verification/world-room.png) · [同房名单](verification/world-list.png) · [微信平台接入](platform/README.md)

这是可独立安装的 AIUI 应用。单人冒险可立即使用。[正式多人服务](https://g.4mr.cn/mud/) 已部署眼镜入口。眼镜用微信账号 A 绑定「码鸭制造」里的《风暴海岸》，手机用另一个微信账号 B 玩《风暴海崖》。两端会分别接回自己的角色和位置。

约在「风暴海崖」会合。在「临河客栈」的玩家先「出店」再「返回海崖」。眼镜双击选择「同房旅人」，手机发送 `说 你好`，眼镜选择「房间发言」→「大家好！」→「确认发言」即可回话。以下实机联调记录使用隔离测试服。

## 1.1.1 场景配乐与动作音效

[试听 54 秒游戏片段](verification/storm-coast-mix.mp3)从风暴海崖出发，经过客栈、吊桥、古堡和墓室，最后与幽灵战斗。试听按单人游戏触发时间混合，关闭了自动朗读，另做淡入淡出和整体音量调整。录制时未连接眼镜，真机混音和循环衔接仍待试听。

单人和多人冒险时可说「关闭背景音乐」「开启背景音乐」「关闭动作音效」「开启动作音效」。单人菜单的最后两项也能分别开关，本机记住设置。朗读时音乐和动作声自动减小，收音、识别等待和同房语音期间暂停配乐并停止动作声。

配乐沿用 [Stormcoast 的场景表](https://github.com/gdgeek/Stormcoast/blob/74c59241e2ebab3267226ee7d47520f32c66d739/StormCoast/Assets/Scripts/TavernScore.cs)。同一主题内移动时续播，离开再回来交替使用 A、B 两版。短于 550 毫秒的过路场景跳过换曲。单人按剧情选曲，多人以服务器房间名为准。

| 场景 | 曲目 |
| --- | --- |
| 风暴海崖、木牌 | 11 The Dawn Watch |
| 树顶、客栈外 | 03 Tales by the Fire |
| 临河客栈 | 01 Tavern Dance |
| 单人打听古堡、取铁剑、喝茶 | 02 The Old Innkeeper |
| 吊桥、桥中央、东岸 | 07 The Tavern’s Last Dance |
| 石台、地下通道、地牢 | 05 The Shadowy Corner |
| 门楼、城墙、城堡一角 | 06 The Late Guest at the Counter |
| 庭院、神殿、方尖碑 | 04 The Whispers at the Far Table |
| 墓前厅、古墓 | 10 Sleep Under the Vaults |
| 古墓守卫、潮水漫过 | 09 The Song of the Fading Hearth |
| 对战、受伤、格挡 | 08 The Shards and the Silence |
| 破雾剑士、携宝归航、守夜人的黎明 | 分别播放 End07A、End09B、End11A，单次 21 秒 |

[Shadanakar Music 的 Medieval Tavern Music](https://shadanakar.itch.io/fantasy-tavern-music) 采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，[署名与修改说明](app/MusicCredits.txt)随包提供。22 段循环截取原曲约 14 至 26 秒，在相似乐句间做 320 毫秒交叉淡化。3 首结局曲保留各自的收尾。配乐统一到约 −19 LUFS。另从 BoardSounds 选取 43 个可触发的动作音效，包括五座墓门各自的提示声。音乐许可仅涵盖配乐。

音频均在包内，使用单声道 Ogg/Opus，音乐目标 28 kb/s，音效目标 24 kb/s。正常构建直接使用 `app/assets/sound`。需要从原始录音重新转换时，准备带 libopus 的 FFmpeg，运行 `node tools/prepare-sound.mjs /path/to/Stormcoast`，可用 `FFMPEG` 指定程序路径。脚本会核对解码后时长与峰值。再运行 `npm test` 和 `npm run build`，后者检查包内音频、署名、语音交互和 2 MiB 上限。

## 在眼镜里玩

- 滑动选行动，轻点确认，双击打开菜单。从第一项向上滑到「打开菜单」也可以进入。菜单内双击交还系统返回操作。
- 在剧情页长按镜腿约 0.4 秒，看到「正在聆听」再说话，抬起提交。比如说「爬树」「第二个」「这里有谁」。系统仅提供轻点时，可在菜单选「语音输入」，轻点开始、再点发送。双击取消，最长 20 秒。
- 单人开局可以爬上老树、沿北边小路走、去客栈向掌柜打听古堡。手记记录最近 20 步，重新启程保留收集到的三个结局。眼镜上的游客和不同微信角色分别存档。
- 菜单中可打开「自动朗读」或「朗读当前剧情」。眼镜直接调用 Rokid 系统识别和系统 TTS，识别文字由本地指令表匹配。系统服务可能联网。眼镜没有嵌入密钥，也没有接入付费语音智能体。[浏览器的可选声网和 MiniMax 指令服务](../rokid-preview/voice/README.md)使用另一条音频链路。
- 启动时检查本游戏设备凭据或已授权的 Rokid 账号映射。首次通过「微信绑定」扫描码鸭制造里《风暴海岸》的独立二维码，并在微信核对六位数。已绑定无需重复扫码。仅使用过小程序《风暴海崖》不会自动授权眼镜。
- 选「多人世界」后确认进入。眼镜接管同一微信账号在 Evennia 内的角色，手机上的同角色会话会下线。多人角色、装备和位置由服务器保存，独立于眼镜的单人剧情。
- 创建多人角色时会随机获得中文名和形象。名字旁的[像素头像](verification/portraits.png)对应兜帽、斗笠、高髻、头巾、双辫或羽帽。选「状态」可查看形象，长消息可双击后选「查看消息」翻页。仍叫「旅人ABC123」这类旧版自动名的角色也会获得新名字和形象，原有进度保留。
- 同房数字不含自己和 NPC。双击查看「同房旅人」名单，滑动翻页，或查看最近的世界消息。「在线」是全服名单。黑暗或不可见地点不显示名单。
- 说「说，大家好」或选择「房间发言」，核对文字后再确认。同房玩家收到文字。多人模式的「朗读消息」只在主动选择后播放。语音识别原文不会作为任意指令执行。

## 声网语音房

多人模式双击，选「声网语音房」再选「加入语音房」。首次加入会请求麦克风，接收语音时本机音轨默认关闭。仅在语音房页看到「正在收听」后，长按才会把声音实时传给同地点已加入的玩家，松开立即闭麦。选择「返回房间，继续收听」后，剧情页的长按仍然是游戏指令。需要完全释放麦克风时选择「退出语音房」，或退出多人游戏。

频道由实际房间决定。同名的不同房间、分线与副本有不同频道。移动时先关闭旧的语音连接，收到新快照后按需重连。进入不可见地点时暂停。令牌有效期 120 秒，续期时以闭麦状态重新连接，可能短暂中断。离开后旧频道不再签发新令牌，已签发的令牌仍有剩余有效期。上限和多人下行混音能力以实际开通的双向 WHIP 网关为准。

服务器从部署环境读取以下配置，全部留空仍可玩单人和多人文字游戏。勿将真实值写进仓库、客户端、二维码或日志。

| 环境变量 | 用途 |
| --- | --- |
| `AGORA_APP_ID` | 已开通双向 WHIP 的项目 |
| `AGORA_APP_CERTIFICATE` | 只在服务端签发短时网关凭据 |
| `AGORA_WHIP_BASE_URL` | 声网开通的区域 HTTPS 网关源地址，当前校验形如 `https://ap-webrtc-whip.ap.sd-rtn.com`，不要直接照填示例 |

真人通话只需要声网。MiniMax 用于后续理解自由口语。现阶段尚未用真实项目验证音频、延迟、混音、计费或麦克风与系统识别并行的表现。实现参考本机 YodaOS Project 的双向 WHIP 样例，许可见 [客户端](app/LICENSE.txt) 与 [服务端](../mygame/server/conf/WHIP-LICENSE.txt)。

## 运行和复验

使用已安装 ADB 的开发机，在本目录执行下列命令。只有最后两条会操作开发模式眼镜。

```sh
npm ci
npm test
npm run build
npm run device:install
npm run device:launch
```

单人状态和指令来自同仓库 `rokid-preview/src`，准备时同步到 `app/shared`。构建会解包并验证优化后的入口、按键、存档和体积。保留 `app/.aix/agent-id` 以便覆盖安装同一开发应用。调试工具需额外在 `../rokid-preview` 执行过 `npm ci`。

**服务器接入** 使用配套[微信平台和小程序](platform/README.md)和本仓库的 Portal、ServerSession、房间视图及反向代理。眼镜登录只调用 `POST /mud/mini/glasses`，按固定 HTTPS 平台地址校验游戏、设备会话、签名绑定、手机号和用户身份。原 `/mud/mini/login` 仍只接受小程序登录。设备凭据在 Portal 中约每 45 秒复核。游戏令牌只在内存中用于 `poll`、`send`、`voice`、`close`。房间快照由服务器约每两秒检查一次，客户端不会自动执行有剧情副作用的「看」。`voice` 只接受当前可见房间的频道标识。

**随机形象版** 开发包为 31,612 字节，通过 48 项客户端和剧情测试、AIX 检查与解包启动测试。六种头像已在本地模拟画布验证，尚未在真机复测。

**加入随机形象前的验证记录** 通过 47 项客户端和剧情测试、27 项 Evennia 账号及房间测试、452 项小程序测试和 24 项平台数据库集成测试。服务端单元测试使用含项目翻译资源的完整源码和内存 SQLite。多人测试使用临时 MySQL 8、HTTPS 身份替身和本地 Evennia 服务。具体边界如下。

| 场景 | 结果 |
| --- | --- |
| 安装包 | 31,358 字节，官方检查 0 项诊断。真机按键走到[客栈](verification/inn-real.png)，重载后恢复 3 步进度。最终将本次游客试玩恢复到[起点](verification/first.png)。 |
| 单人调试页 | [15 步达成守夜人的黎明](verification/ending-test.png)，中途重建控制器验证 5 步和铁剑。 |
| 多人调试页 | 1 台真眼镜经临时 USB 转接与 12 个模拟客户端同场，验证[来信](verification/world-room.png)、[名单](verification/world-list.png)、[发言](verification/world-say.png)、[离开](verification/world-away.png)与[返回](verification/world-return.png)。测试账户均为虚构角色。 |
| 多人协议 | [回归脚本](../deploy/verify_glasses.py)在一次性本地栈验证 12 个模拟眼镜会话和 1 个小程序会话。频道一致、跨房拒绝、无密钥返回 503、离开和退出名单更新均通过。此结果不代表服务容量上限。 |
| 未覆盖 | 真实微信扫码、物理手指长按与抬起的时序、麦克风实录、耳边朗读效果、真实声网与 MiniMax 服务。 |

测试使用 ADB 按键和一次性调试页面。开发工具 `tools/device-smoke.mjs` 和 `tools/device-world.mjs` 只在本机生成独立调试页。后者仅用于 ADB 反向端口连接隔离服务。测试页与模拟账号不在开发包内。测试栈和 USB 转接已清理。
