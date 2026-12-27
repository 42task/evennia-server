"""Small, non-streaming DeepSeek client for the innkeeper."""

import json
import os
from http.client import HTTPException, HTTPSConnection
from pathlib import Path

from django.conf import settings
from twisted.internet import reactor
from twisted.internet.threads import deferToThread


class ChatError(Exception):
    """A player-facing message. Never include raw responses or credentials."""


def api_key():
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
            errors = {
                401: "密钥验证失败，请重新运行「配置掌柜密钥.command」。",
                402: "深度求索账户余额不足，请在开放平台检查账户余额。",
                403: "当前密钥没有调用权限，请检查 深度求索账户。",
                429: "请求太频繁，请稍候再和掌柜说话。",
            }
            raise ChatError(errors.get(response.status, f"深度求索暂时无法回复（状态码 {response.status}）。"))
        data = json.loads(response.read(65536))
        content = data["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ChatError("掌柜没能答上来，请换个问法。")
        return " ".join(content.split())[:450]
    except (OSError, HTTPException):
        raise ChatError("暂时连不上深度求索，请检查网络后重试。") from None
    except (ValueError, KeyError, IndexError, TypeError):
        raise ChatError("深度求索返回的内容无法读取，请稍后再试。") from None
    finally:
        conn.close()


def reply(messages, key):
    """Keep blocking I/O and JSON handling off the game reactor."""
    return deferToThread(_request, messages, key).addTimeout(30, reactor)
