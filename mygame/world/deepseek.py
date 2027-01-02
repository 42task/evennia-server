"""Shared, non-streaming DeepSeek client for NPC dialogue."""

import json
import os
from datetime import datetime, timedelta, timezone
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from time import monotonic

from django.conf import settings
from twisted.internet import reactor
from twisted.internet.threads import deferToThread


class ChatError(Exception):
    """A player-facing message. Never include raw responses or credentials."""


def reserve(account):
    """Reserve one request on the single Evennia reactor before dispatch.

    The per-account cooldown spans NPCs and characters. Persist the daily
    counter across container replacements, without storing dialogue.
    """
    if os.getenv("EVENNIA_PRODUCTION") != "1":
        return
    from evennia.server.models import ServerConfig

    now = monotonic()
    if not account or now < (account.ndb.next_npc_request or 0):
        raise ChatError("说得太快了，请稍等几秒再交谈。")
    raw_limit = os.getenv("DEEPSEEK_DAILY_LIMIT", "300")
    limit = (
        int(raw_limit)
        if raw_limit.isascii() and raw_limit.isdigit() and len(raw_limit) <= 8
        else 0
    )
    today = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    counter = ServerConfig.objects.conf("npc_deepseek_usage", default={})
    used = counter.get("count", 0) if counter.get("date") == today else 0
    if used >= limit:
        raise ChatError("今天的智能对话次数已用完，输入「帮助」可以继续冒险。")
    ServerConfig.objects.conf("npc_deepseek_usage", {"date": today, "count": used + 1})
    account.ndb.next_npc_request = now + 6


def api_key():
    if os.getenv("EVENNIA_PRODUCTION") == "1":
        return os.getenv("DEEPSEEK_API_KEY", "").strip()
    # Resolve on every turn so the Mac setup helper also works with a running server.
    path = Path(settings.GAME_DIR).parent / ".local" / "deepseek.key"
    try:
        return path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return os.environ.get("DEEPSEEK_API_KEY", "").strip()
    except (OSError, UnicodeError):
        return ""


def _request(messages, key):
    payload = {
        "model": "deepseek-flash",
        "thinking": {"type": "disabled"},
        "stream": False,
        "max_tokens": 160,
        "messages": messages,
    }
    # The standard library provides verified HTTPS without optional Twisted TLS extras.
    conn = HTTPSConnection("api.deepseek.com", timeout=25)
    try:
        conn.request(
            "POST", "/chat/completions", body=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        )
        response = conn.getresponse()
        if response.status != 200:
            if os.getenv("EVENNIA_PRODUCTION") == "1":
                raise ChatError("智能对话暂时不可用，请稍后再试。")
            errors = {
                401: "密钥验证失败，请重新运行「配置掌柜密钥.command」。",
                402: "潮汐神谕的云端服务余额不足，请检查服务账户。",
                403: "当前密钥没有调用权限，请检查潮汐神谕的云端服务账户。",
                429: "请求太频繁，请稍候再和掌柜说话。",
            }
            raise ChatError(errors.get(response.status, f"潮汐神谕暂时无法回复（状态码 {response.status}）。"))
        data = json.loads(response.read(65536))
        content = data["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ChatError("对方没能答上来，请换个问法。")
        return " ".join(content.split())[:450]
    except (OSError, HTTPException):
        raise ChatError("潮汐神谕的声音被海风盖住了，请稍后再试。") from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise ChatError("潮汐神谕的回音模糊不清，请稍后再试。") from None
    finally:
        conn.close()


def reply(messages, key):
    """Keep blocking I/O and JSON handling off the game reactor."""
    return deferToThread(_request, messages, key).addTimeout(30, reactor)
