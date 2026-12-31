# 风暴海崖 · 古堡之谜｜游戏时序图

按本仓库的 Evennia 实现绘制。Unity、网页、微信小程序和 Rokid AIUI 眼镜进入同一个游戏世界，浏览器模拟器 `rokid-preview` 使用独立预览服务。图中实线表示操作或调用，虚线表示反馈。连续的移动指令按先后顺序合并展示，实际逐条执行。

**[Unity 多人沙盘与各入口的流程对照](unity-flow-comparison.md)** 包含开箱选人、爬树、多人同步和语音授权。下文第 3、4 节的眼镜指 AIUI《声临奇境》。Unity AR 沙盘使用第 2 节的 WebSocket 通道。

## 1. 从海崖到古墓

以新角色先去客栈取武器、再成功过桥为例。爬树解锁北边小路，玩家也能从海崖直接上桥。

```mermaid
sequenceDiagram
    actor P as 玩家
    participant W as Evennia 世界
    participant C as 角色状态
    participant A as 账号收藏
    opt 先去临河客栈
        P->>W: 在风暴海崖爬树
        W-->>P: 发现北边小路
        W->>C: 标记已爬树，解锁北边小路
        P->>W: 北边小路 → 进店 → 取武器
        W->>C: 发放武器，记录已从武器桶领取
        P->>W: 出店 → 返回海崖
    end
    P->>W: 踏上吊桥，逐步向东
    alt 失足坠桥
        W-->>P: 落在崖壁石台
        P->>W: 钻洞 → 攀链，回海崖重试
    else 成功过桥
        W-->>P: 抵达残破门楼
    end
    Note over P,W: 以下从成功过桥后继续
    P->>W: 城堡一角 → 看 方尖碑
    W->>C: 随机生成并保存本人的图案线索
    W-->>P: 描述石面图景
    P->>W: 荒芜庭院 → 神殿遗迹 → 走下石阶
    P->>W: 在墓前厅选择五座墓中的一座
    W->>C: 比对所选墓道与个人线索
    alt 选错或没有线索
        W-->>P: 落入漆黑地牢，需解谜脱身
    else 选对
        W-->>P: 进入古墓
        P->>W: 在石棺旁取武器
        W->>C: 发放神兵，解锁终章出口
        P->>W: 结束旅程，或符合条件时接替守夜
        W->>A: 进入终章，首次达成时收藏结局卡
        W-->>P: 显示获得的结局
        W->>C: 清理本次冒险的临时状态与教学物品
    end
```

| 进入结局的条件 | 结局 |
| --- | --- |
| 取得石棺武器，有击败幽灵的记录，结束旅程 | 破雾剑士 |
| 取得石棺武器，无击败记录，选择接替守夜 | 守夜人的黎明 |
| 取得石棺武器，无击败记录，选择结束旅程 | 携宝归航 |
| 冒险途中主动放弃，进入暂别旅途 | 风雨折返 |

击败记录授予击杀者和当时在同一房间的在线队友。Unity 和 AIUI 均支持「接替守夜」。重温结局只更新本次到访标记，旧存档原有的累计次数保留。

对应实现见[地图与出口](../mygame/world/provision.py)、[物件](../mygame/world/tutorial/objects.py)、[吊桥、墓道与终章](../mygame/world/tutorial/rooms.py)和[结局判定](../mygame/world/endings.py)。

## 2. 网页登录与行动

```mermaid
sequenceDiagram
    actor P as 玩家
    participant B as 网页
    participant G as Portal
    participant W as Evennia 世界
    B->>G: 连接 WebSocket /mud/ws
    G->>W: 建立游戏会话
    W-->>G: 欢迎信息
    G-->>B: 显示登录提示
    P->>B: 登录并进入角色
    B->>G: 发送登录指令
    G->>W: 交给账号与角色系统
    W-->>G: 当前场景
    G-->>B: 当前位置
    opt 新角色从大厅开始
        P->>B: 教学 → 开始
        B->>G: 依次发送指令
        G->>W: 进入教学之旅，再到风暴海崖
    end
    loop 每次行动
        P->>B: 输入指令，例如「北」
        B->>G: text
        G->>W: 解析中文指令，检查出口条件
        alt 已经爬树
            W-->>G: 移动到临河客栈外，返回场景
        else 小路尚未解锁
            W-->>G: 返回提示，角色留在海崖
        end
        G-->>B: WebSocket 消息
        B-->>P: 显示行动结果
    end
    opt 支持场景查询的网页
        B->>G: coast_room
        G->>W: 请求只读快照
        W-->>G: 可见场景、动作、探索记录与本人结局
        G-->>B: coast_room
    end
```

网页连接异常中断后，生产客户端按 `g → g0 → g1` 尝试重连，旧输入不会重发。对应实现见[网页连接](../deploy/webproxy/connection.js)、[登录指令](../mygame/commands/login.py)和[快照查询](../mygame/server/conf/inputfuncs.py)。

## 3. 微信与眼镜的登录、行动和续玩

这里展示平台账号登录。两个入口均使用 `/mud/mini/` 下的接口。眼镜另有访客入口，未在图中展开。

```mermaid
sequenceDiagram
    participant C as 微信或眼镜
    participant G as Portal
    participant I as 身份平台
    participant W as Evennia 世界
    participant D as 游戏库
    alt 微信小程序
        C->>G: POST login
        G->>I: 核验小程序身份与手机号绑定
    else Rokid 眼镜
        C->>G: POST glasses
        G->>I: 核验眼镜身份
    end
    I-->>G: 身份核验结果
    break 核验未通过
        G-->>C: 登录失败，不发游戏令牌
    end
    G->>W: 创建会话，传入已验证的身份摘要
    W->>D: 查找账号映射与角色
    alt 没有角色
        W->>D: 创建角色，设置形象、生命与海崖起点
    else 已有角色
        D-->>W: 恢复原角色与进度
    end
    W->>W: 接管角色，按地点和容量分线
    W-->>G: mini_ready
    G-->>C: 返回游戏令牌
    par 持续接收消息
        loop 在线期间
            C->>G: poll，携带上次收到的消息编号 after
            G-->>C: 返回更新，空闲时最多等待 12 秒
        end
    and 玩家发出行动
        C->>G: send，例如「爬树」
        G->>W: 校验通过后转交指令
        G-->>C: ok 表示已接收
        W-->>G: 行动文本进入消息队列
        W->>D: 保存角色的爬树标记
    and 仅眼镜接收房间快照
        W-->>G: 入场后首次发送，此后约每 2 秒检查
        Note over W,G: 场景变化或指令后需刷新时推送快照
    end
    C->>G: 主动退出时发送 close
    G->>W: 断开会话，释放在线名额
    Note over C,W: 会话过期后须重新登录，原角色可以续玩
```

行动文本和眼镜快照都由 `poll` 取回，可能分批到达。对应实现见[会话网关](../mygame/server/conf/mini_portal.py)、[角色登录](../mygame/mini/accounts.py)、[会话同步](../mygame/server/conf/serversession.py)与[房间可见性](../mygame/mini/rooms.py)。

## 4. 眼镜语音行动

以下为启用私人语音、客户端携带 `X-Coast-Speech: server-v1` 的流式模式。旧版由眼镜收到候选指令后决定是否提交。

```mermaid
sequenceDiagram
    participant C as Rokid 眼镜
    participant G as Portal
    participant S as 语音服务
    participant W as Evennia 世界
    C->>G: POST speech，申请 world 票据
    G->>S: 绑定本轮动作列表与一次性提交授权
    S-->>G: 生成语音票据
    G-->>C: 返回一次性票据
    C->>S: /mud/speech/stream 发送 start
    S-->>C: ready
    loop 按住说话
        C->>S: 发送音频帧
        S-->>C: partial 临时字幕，不执行
    end
    C->>S: 松手，发完末帧后发送 end
    S->>S: 完整转写，匹配本轮允许的动作
    alt 唯一匹配且授权有效
        S->>G: 内部提交「爬树」
        G->>W: 复核授权和命令后转交
        G-->>S: 已接收
        S-->>C: final 含 submitted，眼镜不再发送
        W-->>G: 游戏结果进入队列
        G-->>C: 通过 poll 送达文本和房间更新
    else 没有匹配
        S-->>C: 空指令，可附私人旁白
    else 提交前场景已变化
        S->>G: 尝试提交旧动作
        G-->>S: 授权已撤销，拒绝执行
    end
```

语音回执和游戏消息使用两条通道，到达顺序可能不同。公开发言、退出和重新开始需要另行确认。详见[私人语音协议](../deploy/speech/README.md)与[网关授权](../mygame/server/conf/mini_portal.py)。

## 5. 组队进入独立古堡

```mermaid
sequenceDiagram
    actor A as 队长
    participant W as Evennia 世界
    actor B as 队友
    participant R as 古堡副本
    A->>W: 邀请 角色名
    W-->>B: 发出邀请，有效期 60 秒
    B->>W: 接受邀请
    W->>W: 复核队长、邀请与队伍容量，保存成员关系
    W-->>A: 通知新成员加入
    W-->>B: 确认入队
    A->>W: 成功过桥
    W->>R: 按队伍标识分配古堡
    W-->>A: 进入副本门楼
    B->>W: 自行过桥
    W->>R: 复用同队古堡
    W-->>B: 进入同一副本门楼
    B->>W: 在副本中离队
    W-->>B: 返回公共门楼，移除队伍关系
    Note over W,R: 仍有在线队员留在副本，古堡继续保留
    A->>W: 最后一位在线队员离开副本或断线
    W->>R: 重置古堡，供后续队伍使用
```

已在公共门楼组队的玩家也可以输入「进副本」。断线保留队伍关系。相关逻辑见[邀请和离队](../mygame/world/parties.py)、[分线和副本](../mygame/world/lines.py)以及[角色移动和断线](../mygame/typeclasses/characters.py)。
