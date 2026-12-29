# 《声临奇境》1.3.11 私人语音服务

玩家按住镜腿、听到高音后说话，松手才上传录音。有屏和无屏都由游戏服务器调用声网对话式智能体（Agent）和凤鸣 ASR 识别普通话，Rokid 系统负责朗读。无需电脑中转或单独开通实时转录翻译（STT）。

## 部署

在 [Portainer 栈](../compose.portainer.yml) 更新游戏镜像和环境变量，并重新创建容器。只更新镜像标签无法给正在运行的容器增加环境变量。语音进程和 Portal 在同一个容器内，通过回环地址通信。对外只用游戏原有的 HTTPS 主机。不要公开 4175 端口。

| 环境变量 | 用途 |
| --- | --- |
| `STORM_SPEECH` | 设为 `1` 启用。默认关闭，未设置时眼镜使用系统识别 |
| `AGORA_APP_ID`、`AGORA_APP_CERTIFICATE` | 同一声网项目的应用 ID 和证书。项目需支持 RTC、对话式 AI 引擎和凤鸣 ASR |
| `AGORA_CUSTOMER_ID`、`AGORA_CUSTOMER_SECRET` | 可选。成对配置时使用 Basic 认证调用 Agent REST API。均留空时使用 Token 认证。仅设置一项会停止语音服务 |
| `MINIMAX_API_KEY`、`MINIMAX_MODEL` | 可选。仅用于过滤后的文字行动匹配，默认模型 MiniMax-M3 |
| `STORM_SPEECH_DAILY_LIMIT` | 默认同一语音进程每天接受 300 次已授权录音上传。按 UTC 日期计算，进程重启清零。超额后退回系统识别。此限制不能代替供应商账户的费用管理 |

凭据只在服务器配置，不写进仓库、安装包、日志或聊天。容器需能访问声网 RTC 网络、Agent API 和可选的 MiniMax 接口。语音进程不接收数据库密码、Rokid 登录凭据、游戏会话或掌柜密钥。Compose 容器上限为 896 MiB 和 192 个进程或线程。

声网 Agent 音频处理和凤鸣 ASR 可能产生费用，RTC 和可选的 MiniMax 调用另行计费。启用前核对[声网计费说明](https://docs.shengwang.cn/ai/reference/pricing)。私人指令无需开启多人语音房 `ROKID_VOICE_ROOM`。

## 转写与回调

每段录音使用独立 RTC 频道。[创建对话式智能体](https://docs.shengwang.cn/api-reference/api-ref/conversational-ai/join)时只订阅本轮用户，使用凤鸣 ASR、自动语音活动检测（VAD）和 RTC 数据流（`data_channel="datastream"`），关闭会话留存（`opt_out=true`）。服务重组分片，只采纳指定智能体发回的本轮用户最终字幕。缺片、混轮或最终字幕冲突时不提交行动。

Agent 的 `llm.output_modalities=["audio"]` 配合同域 `POST /mud/speech/agent/completions` 使用。该回调需允许声网通过 HTTPS 访问，每轮单独鉴权，只返回空的结束响应。Agent 不生成或播放云端回答，回调也不调用 MiniMax。

游戏模式先过滤掌柜私聊、敏感信息和控制语句，再按当前可用行动匹配。即使未配置 MiniMax，少量固定说法也能直接识别，例如「我想爬上那棵老树」可匹配「爬树」。其余符合条件的行动请求才会交给已配置的 MiniMax。控制模式只返回转写。掌柜对话沿用游戏内的 DeepSeek 流程。

## 请求与回退

1. 旅人大厅没有已登录会话，优先保留正常选人流程，使用系统识别或触控。进入世界后，眼镜向 `POST /mud/mini/speech` 发送游戏会话 Bearer 和 `{"mode":"world"}` 或 `{"mode":"control"}`。Portal 仅允许已登录的眼镜。手机会话、无效模式或客户端自选菜单均被拒绝。
2. Portal 在工作线程中调用本机 `/prepare`，只发送服务器生成的用户摘要、模式和当前房间允许的动作。控制模式不含动作。服务启动且有余量时返回一次性 `token`，有效期 60 秒。同一用户再次申请时会替换未用票据。每个游戏会话在 30 秒内最多申请 12 次，服务同时处理最多两段录音。
3. 眼镜按住后约 1.5 秒内未取得票据或不能采集 WAV，则在同一次按住时尝试系统识别。只有获得票据才走云端录音。能否签发票据只反映本机服务是否可用，不能保证外部网络、账号余额或声网权限正常。
4. 松手后向 `POST /mud/speech/turn` 上传二进制 WAV。HTTP 头使用 `Authorization: Bearer <一次性票据>`、`Content-Type: application/octet-stream`、`X-Coast-Client: glasses-v1`、`X-Coast-Format: audio/wav`。只此路由允许 2 MiB，游戏 JSON 路由仍限制为 4 KiB。应用录音最长 20 秒。服务在内存中转为 16 kHz 单声道 PCM，按原速发送，因此松手后的等待时间会随录音长度增加。服务不保存录音或转写日志。
5. 响应示例为 `{"transcript":"我想爬上那棵老树","command":"爬树"}`。没有确定候选时 `command` 为空字符串。眼镜校验当前菜单和本轮状态后，才可能通过 `/mud/mini/send` 提交行动。取消、静音或不完整的转写不会提交。只有明确称呼掌柜并附上有效问题才会发起私聊。
6. 识别服务在录音后出错时，不重发已上传音频。按提示下一次使用系统识别，之后再优先尝试声网。服务端对上游故障暂停签发语音票据 30 秒。独立进程异常退出时，容器入口只重启语音进程。需要停用时将 `STORM_SPEECH` 设为 `0` 并更新栈，游戏数据无需迁移。

## 复验

- 使用 Python 3.12 在仓库根目录运行 `PYTHONPATH=deploy python -m unittest discover -s deploy/speech`。测试包含录音格式、票据、静音、临时字幕、更正、隐私过滤及模型候选限制。
- [构建脚本](../build_speech.py) 固定并校验官方 Python SDK、Linux amd64 库和 AccessToken2 工具的 SHA-256。[构建检查](../check_speech_sdk.py) 离线验证原生回调。
- [容器联测](../ci-smoke.sh) 使用临时数据库和模拟身份，只在测试容器内挂载 [语音替身](../fixture_speech.py)。[语音检查](../verify_speech.py) 验证 HTTPS 网关后面的票据、音频通路、防重放和游戏隔离。测试不请求计费服务。
- 启用真实服务后，使用独立测试角色说「爬树」，检查只解锁一次「北边小路」。再分别验证「我可以做什么」、没听清、主动取消、断开语音服务、恢复以及仅明确呼叫掌柜时才发起私聊。真机验收需要分别检查有屏和无屏的收音、提示音、触控和朗读。
