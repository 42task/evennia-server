"""Optional Evennia 6.1 example. Copy into mygame/typeclasses to enable it."""

import json
import logging
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from django.conf import settings
from evennia.contrib.rpg.llm import LLMNPC
from twisted.internet.threads import deferToThread

LOG = logging.getLogger(__name__)
LOCAL_URL = "http://127.0.0.1:11434/v1/chat/completions"
INSTRUCTIONS = (
    "你是海边的向导。用一到两句简体中文回答玩家最后的问题，保留英文游戏指令。"
    "每次只给一个提示，不剧透结局，不假装已经执行动作或发放物品。"
    "线索：在 Limbo 输入 tutorial 进入序章，在 Intro 输入 begin。"
    "到海崖后可以 look sign 查看木牌，read sign 读字，climb tree 爬树，"
    "再用 look 查看出口。发现北边小路后可 north 再 enter 进入旅店，"
    "旅店里 get weapon 领取武器。离开旅店用 leave，再 south 回到悬崖。"
    "从海崖往 east 上桥。其他信息不确定时就坦白说不知道。"
)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ChatClient:
    """Implement the Deferred-returning interface expected by Evennia's LLMNPC."""

    def get_response(self, prompt):
        return deferToThread(self._request, prompt)

    def _request(self, prompt):
        url = getattr(settings, "GUIDE_CHAT_URL", LOCAL_URL)
        model = getattr(settings, "GUIDE_CHAT_MODEL", "qwen2.5:3b")
        key = getattr(settings, "GUIDE_CHAT_KEY", "")
        local = urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}
        if not local and (urlsplit(url).scheme != "https" or not key):
            return "远程模型需要 HTTPS 地址和 API 密钥，请检查向导配置。"
        headers = {"Content-Type": "application/json"}
        if key and not local:
            headers["Authorization"] = "Bearer " + key
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        }
        try:
            request = Request(url, json.dumps(payload).encode("utf-8"), headers)
            handlers = [_NoRedirect()]
            if local:
                handlers.append(ProxyHandler({}))
            with build_opener(*handlers).open(request, timeout=60) as response:
                text = json.load(response)["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError("No reply")
            # Treat generated content as dialogue, not Evennia formatting.
            safe = str.maketrans({"|": "｜", "$": "＄", "{": "｛", "}": "｝"})
            return " ".join(text.split())[:500].translate(safe)
        except HTTPError as exc:
            LOG.warning("Guide model HTTP status %s", exc.code)
            return f"向导暂时无法回答，模型服务返回 HTTP {exc.code}。"
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            LOG.warning("Guide model request failed (%s)", type(exc).__name__)
            return "暂时联系不上向导。请检查模型服务、模型名和接口格式。"


class Guide(LLMNPC):
    """A guide who only talks, with Evennia's per-character dialogue history."""

    prompt_prefix = "你叫{name}，位于{location}。下面是你和{character}的对话记录。"

    @property
    def llm_client(self):
        if self.ndb.llm_client is None:
            self.ndb.llm_client = ChatClient()
        return self.ndb.llm_client
