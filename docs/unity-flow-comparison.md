# 风暴海崖｜Unity 沙盘和 Evennia 的流程对照

[回到游戏时序图](game-sequence.md) · [Unity 原始版本 8e60ec0](https://github.com/gdgeek/StormCoast/tree/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast) · [当前服务端](../mygame/)

Unity《风暴海崖》用网页账号接入 Evennia。玩家在沙盘上选择目标，Unity 编排角色动作与镜头，Evennia 判定指令并保存进度。AIUI《声临奇境》也使用 Rokid 眼镜，但有独立的登录和消息通道。以下对照源码，未验证线上部署或真机表现。

## 一、玩家经历的差异

| 环节 | Unity AR 沙盘 | 网页文字端 | Rokid AIUI 眼镜 |
| --- | --- | --- | --- |
| 进入前 | 摆放公文箱，开箱，旅人大厅预览形象 | 打开网页，建立连接 | 启动后自动登录，新角色自动生成旅人 |
| 登录 | 选定旅人后连接 `/mud/ws`，再登录网页账号 | `/mud/ws` 注册或登录网页账号 | `/mud/mini/glasses` 验证身份，也有单独的访客入口 |
| 新角色 | 走网页角色流程，从虚空大厅经序章抵达海崖 | 教学 → 开始 | 创建角色时直接放在风暴海崖 |
| 行动 | 射线、触碰或语音选动作，角色靠近目标后发 `text` | 提交文字指令 | 手动 `send`，或授权语音服务提交 |
| 看结果 | 收到剧情文本后呈现叙事，另用 `coast_room` 快照更新模型、出口和同伴 | WebSocket 收到文字，支持扩展的客户端可查快照 | `poll` 取回文本和房间快照，显示或朗读 |
| 退出与续玩 | 收箱断开连接，重新登录恢复服务端角色 | 异常断线重连，不重发上次输入 | 会话失效后重新登录，恢复对应角色 |

## 二、开箱到入场

“旅人大厅”是 Unity 本地选人界面。“虚空大厅”是 Evennia 中的真实房间。切换候选人不会切换存档。

```mermaid
sequenceDiagram
    actor P as 玩家
    participant U as Unity 沙盘
    participant W as Evennia 会话
    participant D as 角色与存档
    P->>U: 固定位置，点「进入世界」
    U-->>P: 开箱，显示旅人大厅
    opt 换一个
        P->>U: 更换候选人
        U-->>P: 本地预览姓名、身份、头饰和衣色
    end
    P->>U: 点「进入游戏」
    U->>W: 连接 WebSocket /mud/ws
    U->>W: 发送 coast_lobby 候选资料
    W->>W: 暂存这条连接的首份合法候选资料
    P->>U: 登录网页账号，必要时先注册
    U->>W: text 登录
    W->>D: 验证账号，检查默认角色和归属
    alt 首次登录且只有一个未使用的默认角色
        W->>D: 保存所选资料，重名时另取姓名
    else 角色已有存档或经过定制
        W->>D: 保留原角色和进度，仅补齐缺失资料
    end
    D-->>W: 当前角色
    W-->>U: 进入世界的系统消息
    U->>W: coast_room，启用 links 和 story_v 1
    W-->>U: 实际角色、场景、可选动作、探索与结局
    U-->>P: 旅人穿门，呈现当前房间
    opt 新网页角色在虚空大厅
        P->>U: 教学之旅 → 开始冒险
        U->>W: 依次发送两条指令
        W-->>U: 进入序章，再进入风暴海崖
    end
```

入口依据见 [JourneyCase.cs](https://github.com/gdgeek/StormCoast/blob/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast/Assets/Scripts/JourneyCase.cs#L188-L210)、[TravelerLobby.cs](https://github.com/gdgeek/StormCoast/blob/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast/Assets/Scripts/TravelerLobby.cs#L32-L69)、[Evennia.cs](https://github.com/gdgeek/StormCoast/blob/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast/Assets/Scripts/Evennia.cs#L68-L84) 和 [CoastClient.cs](https://github.com/gdgeek/StormCoast/blob/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast/Assets/Scripts/CoastClient.cs#L553-L595)。当前服务端见 [inputfuncs.py](../mygame/server/conf/inputfuncs.py) 与 [characters.py](../mygame/typeclasses/characters.py)。

## 三、同一次「爬树」怎么发生

```mermaid
sequenceDiagram
    actor P as 玩家
    participant U as Unity 沙盘
    participant W as Evennia 世界
    participant A as AIUI 眼镜
    alt Unity 玩家爬树
        P->>U: 点老树，选择「爬树」
        U->>U: 靠近老树，播放攀爬动作
        U->>U: 回调复核连接、来源房间和操作选项
        U->>W: WebSocket text「爬树」
        W-->>U: 返回树冠见闻
        W->>W: 给该角色写入爬树标记
        U->>W: 只读请求 coast_room
        W-->>U: 地点仍为风暴海崖，动作新增北边小路
        U-->>P: 在树冠呈现发现，显示新路，落地后补完叙事
    else AIUI 玩家手动爬树
        P->>A: 选中「爬树」并确认
        A->>W: 经 Portal 发送 send
        W-->>A: Portal 返回已接收
        W->>W: 执行同一游戏指令，更新该角色
        W-->>A: 经持续 poll 分批送达文字与动作列表
        A-->>P: 朗读结果，提供「北边小路」选项
    end
```

两条分支表示不同玩家的操作。爬树只解锁自己的小路，下一次执行「北」才移动到临河客栈外。Unity 的 `coast_room` 只读查询不会代替玩家执行「看」，这一点在吊桥上尤其重要，因为主动「看」可能触发失足。

- **Unity 刷新时机**　首次入场探测快照，支持后通常约每 2 秒查询。发送指令后将查询安排在约 0.4 秒后，识别到爬树发现文本时可提前查询。旧服没有快照时可回退到文字解析。
- **AIUI 刷新时机**　由服务器在入场后发布首份快照，随后约每 2 秒检查变化。Portal 的 `poll` 有消息即返回，空闲时最多等待 12 秒。手动提交成功只说明网关已接收。
- **语音差异**　Unity 使用声网识别，自由探索时可和旁白私下聊天，菜单与草稿只请求转写。沙盘保留本地操作与确认流程。AIUI 的 `server-v1` 模式允许语音服务在授权范围内直接提交，眼镜收到 `submitted` 后不再重发。

交互依据见 [CoastClient.Execute](https://github.com/gdgeek/StormCoast/blob/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast/Assets/Scripts/CoastClient.cs#L395-L421)、[刷新调度](https://github.com/gdgeek/StormCoast/blob/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast/Assets/Scripts/CoastClient.cs#L637-L651)、[TreeLookout.cs](https://github.com/gdgeek/StormCoast/blob/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast/Assets/Scripts/TreeLookout.cs#L37-L97)、[CoastSpeech.cs](https://github.com/gdgeek/StormCoast/blob/8e60ec03bb4d263b958415d3309d8056a1c28ae8/StormCoast/Assets/Scripts/CoastSpeech.cs#L232-L266)、[爬树判定](../mygame/world/tutorial/objects.py)、[眼镜快照](../mygame/server/conf/serversession.py)和[语音协议](../deploy/speech/README.md)。

## 四、统一后的服务端

游戏逻辑由 `42task/evennia-server` 维护，StormCoast 只保留 Unity 客户端和联调工具。两端可以在同一房间相遇。网页账号和 Rokid 身份仍按各自登录流程查找存档，选了同名旅人也不会合并账号。

| 功能 | Unity | AIUI |
| --- | --- | --- |
| 角色和队服 | 从 `coast_room` 渲染旅人 | 从房间事件朗读同伴身份和衣色 |
| 分线 | `board.line`、`board.capacity` 或 `board.party` | 房间顶层 `line`、`capacity` 或 `party`，说「分线」查人数 |
| 结局 | 沙盘翻卡，同一结局重温时不重复收藏 | 说「结局卡册」翻阅收藏，「接替守夜」需再次语音确认 |
| 私人语音 | `coast_speech` 取票，指令由沙盘处理 | `/mud/mini/speech` 取票，可选择服务端执行 |
| 同房通话 | `coast_room("voice")` 获取频道，再用 `coast_voice` 申请凭据 | 从可见房间获取频道，再调用 `/mud/mini/voice` |

```mermaid
sequenceDiagram
    participant U as Unity 沙盘
    participant E as Evennia 游戏服
    participant S as 私人语音服务
    participant G as AIUI 眼镜
    U->>E: coast_speech、本轮请求编号及 conversation
    E->>S: 自由探索用 unity_chat，菜单和草稿用 control，旧版用 unity
    E-->>U: 一次性语音票据
    U->>S: 声网流式识别，松手后等待定稿
    S-->>U: 转写、DeepSeek 候选动作或私人旁白
    opt 本地匹配成功或玩家确认建议
        U->>E: 发送一次文字动作
        E->>E: 校验动作、判定分线并更新世界
        E-->>U: 结果和后续房间快照
        E-->>G: 仅同步该玩家能看到的变化
    end
    opt 两端主动加入同房语音
        U->>E: 申请本房间的通话凭据
        G->>E: 申请本房间的通话凭据
        E->>E: 分别核验真实房间和可见性
        E-->>U: 独立的短期 WHIP 凭据
        E-->>G: 独立的短期 WHIP 凭据
    end
```

两端共享声网和 DeepSeek 配置。私人语音和同房通话各有独立开关。详见[服务端授权与回退](../deploy/speech/README.md)。

## 五、Unity 联调协议

使用 `v1.evennia.com`。第一帧的唯一参数是 JSON 字符串，第二帧在登录和进入角色后发送。两帧之间沿用网页账号流程。

```json
["coast_lobby",["{\"name\":\"沈听潮\",\"avatar\":\"hood\",\"identity\":\"引航员\",\"color\":\"朱红\"}"],{}]
```

```json
["coast_room",[],{"links":true,"story_v":1}]
```

候选资料必须完整匹配[旅人词表](../mygame/mini/travelers.py)，无效输入不影响正常登录。`coast_lobby` 不单独回执，客户端以登录后 `coast_room` 的实际资料为准。同一连接只暂存首份合法选择，登录时消费，断线时清除。

本人快照保留 `name`、`avatar`、`identity`、`color`。组队时另有 `partyColor`，渲染时优先使用队色。可见同伴的 `profiles` 和 `players` 一一对应，穿队服的同伴仅展示队色，同队成员有 `teammate: true`。没有可见同伴时两者都是空数组，角色看不见房间时两者都为 `null`。AIUI 的快照若超过 16 KiB 会省略同伴外观列表，保留玩家姓名和行动菜单。

本人快照包含 `endingCards`、`endingTotal` 和 `canGiveUp`。本次达成结局时才有 `endingVisit`，其中 `new` 标记首次获得。离开结局房间或重新登录后该标记消失，收藏不受影响。参见[角色快照](../mygame/mini/rooms.py)、[分线](../mygame/world/lines.py)、[结局判定](../mygame/world/endings.py)和[语音取票](../mygame/server/conf/websocket_speech.py)。
