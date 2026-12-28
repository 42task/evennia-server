# 风暴海岸的声网语音输入

这是可选的本地开发模式。默认浏览器演示和静态构建无需安装这里的依赖。云端模式每次按下都会新建频道，首次授权和连接需要等待。按住直到出现「正在聆听」，说一句话，松开提交。在就绪前松开、失焦、切换页面或按 Esc 都会取消。

## 本地配置

进入 `rokid-preview/` 后执行 `npm ci --prefix voice`。使用 Node.js 20 或以上版本。在启动 Vite 的进程环境中设置以下变量，再运行 `npm run dev`。使用浏览器打开开发服务器的本机回环地址。不要在网页、聊天、版本库、命令历史或任何 `VITE_` 变量里放密钥。

| 变量 | 用途 |
| --- | --- |
| `ROKID_VOICE` | 设为 `1` 才启用 |
| `AGORA_APP_ID` | 开通 RTC、RTM、对话式 AI 服务的声网中国区项目 |
| `AGORA_APP_CERTIFICATE` | 同一项目的 App 证书 |
| `MINIMAX_API_KEY` | 支持中国站文本模型和语音合成的按量密钥 |
| `MINIMAX_MODEL` | 可选，默认 `MiniMax-M4`，需支持 OpenAI 兼容接口和 low 推理档位 |

本机中转只在开发模式注册。开启后访问 `/api/voice/status` 可检查配置是否齐全，接口不会测试凭据或产生云端调用。关闭后重新启动开发服务器即可恢复浏览器模式。

## 工作方式和边界

- 每次按下使用独立频道和单次任务。服务端用官方 `agora-token` 签发短时凭据，浏览器只拿到普通用户 RTC/RTM 令牌。声网智能体的凭据与 MiniMax 密钥由开发服务器提交给声网。
- 本机服务从游戏状态枚举所有可能的选项组，只接受完整的一组。凤鸣 ASR 使用这组指令作为热词。MiniMax 只负责分类。客户端依次校验本轮信令回执、最终转写、候选指令，游戏在执行前再次检查当前选项。任何自由文本都不能直接执行。
- 每轮按住最多 20 秒。取消、报错和完成时关闭麦克风并发起退出。另设智能体 10 秒频道空闲退出和本地 60 秒会话上限。一次一轮便于隔离，但连接时间比复用已有频道长。
- 开启后，用户语音经声网处理，转写及动作列表交给 MiniMax。声网的 `parameters.opt_out` 已打开，本地服务不存录音或转写。第三方服务的数据处理以各自条款为准。请勿说出隐私信息。
- 中国区 v2 文字管线要求提供 TTS 配置。此处使用 MiniMax 双向流式 TTS，浏览器不订阅、不播放远端音频。云端语音合成、实时通信和模型等仍可能产生费用。游戏自己的本地朗读由界面另行控制。
- 仅供个人在本机测试，不提供生产身份鉴权或线上配额管理。不要向公网或共享网络转发这个开发服务。

## 验证

`npm test --prefix voice` 使用模拟凭据、本地请求替身与实际安装的客户端组件，不需要麦克风或云账号。已核对 SDK 回执、最终字幕、无效指令拒绝和清理路径。真实录音、计费、模型兼容性以及实际响应速度需在开通服务后联调。

接口依据见[手动控制说话开始和结束](https://docs.shengwang.cn/ai/build/shape-the-conversation/manual-turn-control)、[创建对话式智能体](https://docs.shengwang.cn/api-reference/api-ref/conversational-ai/join)、[退出智能体](https://docs.shengwang.cn/api-reference/api-ref/conversational-ai/leave)、[声网 HTTP 鉴权](https://docs.shengwang.cn/ai/build/http-basic-auth)和 [MiniMax OpenAI 兼容接口](https://platform.minimaxi.com/docs/api-reference/text-openai-api)。
