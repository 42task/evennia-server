# Tutorial World 游玩与中文向导接入指南

适用于独立的 Evennia 6.1.0 原版教学世界。中文主项目已有掌柜和幽灵，参见[当前实现](../README.md#npc-对话)。这个目录独立于游戏，只有执行下方接入步骤才会启用向导。玩原版无需安装模型。

## 从序章到海边古堡

打开[本机游戏](http://127.0.0.1:4001/webclient/)，用自己的普通玩家账号登录。屏幕下方每输入一条指令就按一次回车。若显示 Limbo，先输入 `tutorial`。若显示 Intro，直接输入 `begin`。若已在别处，参考 `Exits` 里的出口名。不要重复导入地图。

你来寻找与一位战士公主合葬的魔法武器。玩法是阅读场景，找出能交互的名词，试着用动词操作它们。下面只介绍开局。

| 位置 | 依次输入 | 可以发现什么 |
| --- | --- | --- |
| 海边悬崖 | `look` → `look ruin` | 古堡的大致方位 |
| 木牌 | `look sign` → `read sign` | 看清牌子，再读警告下的刻字 |
| 老树 | `look tree` → `climb tree` → `look` | 爬树后会自动下来。对比两次的出口列表 |
| 可选的旅店支线 | `north` → `enter` → `look barrel` → `get weapon` → `i` | 从桶里拿一件武器并检查背包 |
| 回到悬崖 | `leave` → `south` | 回到上桥的起点 |
| 吊桥 | `east`，随后每次走一步 `east` | 向古堡前进。用 `west` 往回走。桥上用 `help`，在西段和中段反复 `look` 有坠落风险 |

拿到教程武器后可以用 `slash 敌人英文名` 斩击、`stab 敌人英文名` 突刺、`parry` 格挡。进入教程后，`tutorial` 会显示当前房间的实现说明，`tutorial sign` 解释木牌机制。想自己解谜可以先不看。若主动放弃，`give up` 后输入 `exit` 回到 Limbo，教程物品和状态会被清理。

## 怎样接入中文向导

示例使用官方 `CmdLLMTalk` 和 `LLMNPC`，把模型调用替换成非流式 Chat Completions 请求。向导保留简短对话记录，知道开局提示。它不会自动翻译整款游戏，也不能替玩家移动、给物品或更改任务。向导只在放置它的房间里可用，房内其他人也能看到对话。

### 1. 选择模型

**本机方案**　安装并打开 [Ollama](https://ollama.com/download/mac)，在终端执行下面两行。第一行会下载模型，占用本机磁盘空间。

```sh
ollama pull qwen2.5:3b
curl -fsS http://127.0.0.1:11434/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"qwen2.5:3b","messages":[{"role":"user","content":"请用中文说你好"}],"stream":false}'
```

返回中应有 `choices[0].message.content`。这也是示例的默认接口，无需配置密钥。使用其他本地聊天模型时，把下一段中的 `GUIDE_CHAT_MODEL` 改成 `ollama list` 显示的模型名即可，只需设置这一项。

**可选的云端方案**　如果已有兼容 Chat Completions 且支持 Bearer 认证的服务，可以跳过 Ollama。将下面三项填入 `mygame/server/conf/secret_settings.py`，保留文件原有内容。使用服务商给出的完整 HTTPS 地址和模型名，密钥只放在本机，不要发到聊天窗口或提交到 Git。

```python
GUIDE_CHAT_URL = "https://你的服务商域名/v1/chat/completions"
GUIDE_CHAT_MODEL = "服务商提供的模型名"
GUIDE_CHAT_KEY = "仅在本机填写"
```

云端会收到角色名、向导所在地、提示词和近期对话，可能按用量收费。这个示例没有做多人限流，适合本机体验。

### 2. 在游戏工程里启用对话

在终端中进入本项目并复制示例。只需复制一次。

```sh
cp -n guide-example/guide_npc.py mygame/typeclasses/guide_npc.py
```

在 `mygame/commands/default_cmdsets.py` 顶部添加导入。

```python
from evennia.contrib.rpg.llm import CmdLLMTalk
```

在已有的 `CharacterCmdSet.at_cmdset_creation` 方法中，紧接着 `super().at_cmdset_creation()` 添加下面这行，缩进与上一行相同。不要新建第二个同名类。

```python
        self.add(CmdLLMTalk())
```

保存后在上述项目目录执行以下命令。重载游戏逻辑时会有短暂停顿。

```sh
source .venv/bin/activate
cd mygame
evennia reload
```

### 3. 在序章放一位向导

用另一个浏览器的隐私窗口打开本机游戏，以本机管理员身份登录。下面是游戏内指令，不能在系统终端执行。

先在本机确认 Intro 的房间编号。下面以 `#3` 为例，请把编号换成实际值，用 `@examine #3` 核对房间名后再创建。

```text
@spawn {"key":"向导","typeclass":"typeclasses.guide_npc.Guide","location":"#3"}
```

看到 `Spawned` 后退出管理员。用普通玩家账号在 Intro 输入 `look` 检查向导是否出现，然后输入下面的指令。

```text
talk 向导 我刚到海边，第一步该观察什么？
```

如果不知道 `talk`，检查命令是否加在角色命令集并完成重载。如果找不到向导，先确认玩家在 Intro。若提示模型无法联系，检查第 1 步的接口、模型名和返回格式。首次加载模型可能较慢。

### 4. 停用

用本机管理员账号在游戏中通过 `@examine` 核对向导的对象编号，保留代码时可以直接把这个 NPC 移出玩家活动区域。如果要完全移除示例，先用 `@destroy` 加向导自己的编号删除该 NPC，再撤销命令集的两处新增内容，移除复制的模块和可选云端配置，最后重载。切勿把 Intro 的房间编号当成向导编号。

## 实现依据

- [官方开局和旅店地图](https://github.com/evennia/evennia/blob/v6.1.0/evennia/contrib/tutorials/tutorial_world/build.ev#L107-L461) 与 [吊桥行为](https://github.com/evennia/evennia/blob/v6.1.0/evennia/contrib/tutorials/tutorial_world/rooms.py#L637-L705)
- [官方 NPC 与对话记忆](https://github.com/evennia/evennia/blob/v6.1.0/evennia/contrib/rpg/llm/llm_npc.py#L54-L213) 与 [6.1.0 的默认响应格式](https://github.com/evennia/evennia/blob/v6.1.0/evennia/contrib/rpg/llm/llm_client.py#L153-L176)
- [Ollama 接口格式](https://docs.ollama.com/api/openai-compatibility) 与 [示例模型](https://ollama.com/library/qwen2.5:3b)
