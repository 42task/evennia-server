"""Authenticate the Agent's required conversation callback without generating speech."""
from contextlib import contextmanager
import re
import secrets
from threading import Lock


_lock = Lock()
_active = set()
# A complete OpenAI-compatible event stream with no reply, tools or audio.
EMPTY = (b'data: {"object":"chat.completion.chunk","choices":[{"index":0,'
         b'"delta":{"role":"assistant","content":""},"finish_reason":null}]}\n\n'
         b'data: {"object":"chat.completion.chunk","choices":[{"index":0,'
         b'"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')


@contextmanager
def authorize():
    # The key lives only for one task. It is neither an upload ticket nor
    # a reusable credential for an LLM or the game's private interfaces.
    key = secrets.token_hex(24)
    with _lock:
        _active.add(key)
    try:
        yield key
    finally:
        with _lock:
            _active.discard(key)


def allowed(header):
    if not re.fullmatch("Bearer [0-9a-f]{48}", header):
        return False
    with _lock:
        return header[7:] in _active
