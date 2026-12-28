"""Evennia 6.1 独立示例。仅在空白教学项目中复制到 mygame/typeclasses/ai_npc.py。
本仓库已有掌柜实现，请勿覆盖。

在 commands/default_cmdsets.py 导入
    from evennia.contrib.rpg.llm import CmdLLMTalk
在 CharacterCmdSet.at_cmdset_creation() 的 super() 调用后添加
    self.add(CmdLLMTalk())

启动本地 Ollama，执行 ollama pull qwen2.5:1.5b，再重载游戏。
以 Builder 身份在房间里执行一次
    spawn {"key":"掌柜","typeclass":"typeclasses.ai_npc.Innkeeper"}
随后用普通角色交谈。同一房间的人都能看到对话。
    talk 掌柜 我叫阿舟，今晚还有空房吗？
    talk 掌柜 你还记得我叫什么吗？

如需改用其他兼容服务，可以在 server/conf/secret_settings.py 配置
NPC_CHAT_HOST（不含 /v1）、NPC_CHAT_MODEL 和 NPC_CHAT_API_KEY。
服务会收到角色名、地点、NPC 描述及该角色的近期对话。
"""

import json

from django.conf import settings
from twisted.internet import reactor
from twisted.internet.defer import TimeoutError, inlineCallbacks

from evennia import logger
from evennia.contrib.rpg.llm import LLMClient, LLMNPC


class ChatClient(LLMClient):
    """沿用 Evennia 的异步 HTTP 请求，适配 Chat Completions 格式。"""

    def __init__(self):
        super().__init__()
        self.hostname = getattr(settings, "NPC_CHAT_HOST", "http://127.0.0.1:11434").rstrip("/")
        self.pathname = "/v1/chat/completions"
        self.headers = {"Content-Type": ["application/json"]}
        if key := getattr(settings, "NPC_CHAT_API_KEY", ""):
            self.headers["Authorization"] = [f"Bearer {key}"]

    def _format_request_body(self, prompt):
        return {
            "model": getattr(settings, "NPC_CHAT_MODEL", "qwen2.5:1.5b"),
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "你是渡口客栈的掌柜。楼上还剩一间临河的客房，每晚三十文。"
                        "根据场景和对话记录回应客人的最后一句。只用一两句中文台词，"
                        "省略说话人、旁白和引号，不替客人说话。"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "max_tokens": 128,
        }

    @inlineCallbacks
    def get_response(self, prompt):
        try:
            request = self._get_response_from_llm_server(prompt)
            status, body = yield request.addTimeout(45, reactor)
            if status != 200:
                logger.log_warn(f"NPC 对话请求失败，状态码 {status}，请检查服务和模型名称。")
                return ""
            text = json.loads(body)["choices"][0]["message"]["content"]
            if not isinstance(text, str):
                return ""
            # msg_contents 会解析格式符和内联函数。模型只提供台词。
            return " ".join(text.split()).translate(str.maketrans("{}$|", "｛｝＄｜"))
        except (TimeoutError, ValueError, KeyError, IndexError, TypeError) as exc:
            logger.log_warn(f"NPC 对话超时或返回格式异常 ({type(exc).__name__})")
            return ""


class Innkeeper(LLMNPC):
    """复用 LLMNPC 的分角色记忆、等待提示和房间广播。"""

    prompt_prefix = "地点为{location}，你是{name}（{desc}），客人是{character}。以下是对话记录。"
    response_template = "$You()说：「{response}」"
    thinking_messages = ["{name}合上了账本，抬头想了想。"]

    def at_object_creation(self):
        super().at_object_creation()
        self.db.desc = "渡口客栈的掌柜，手边放着一本旧账簿。"

    @property
    def llm_client(self):
        if not self.ndb.llm_client:
            self.ndb.llm_client = ChatClient()
        return self.ndb.llm_client
