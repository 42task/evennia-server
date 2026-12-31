"""Conversational AI v2 DataStream captions for one private push-to-talk clip.

Capture checks the RTC publisher (agent). This parser checks the speaker
inside the caption. The agent's own replies are never player commands.
"""

import base64
import json
import re
from dataclasses import dataclass, field

from speech.text import STREAM_TEXT_LIMIT, _time, _valid_text


_MAX_JSON = 16384
_MAX_PARTS = 64


class Ambiguous(ValueError):
    """Conflicting, missing or out-of-order captions within a press."""


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


@dataclass
class _Message:
    parts: dict[int, bytes] = field(default_factory=dict)
    total: int | None = None

    def add(self, index, total, piece):
        if total is not None:
            if not 1 <= total <= _MAX_PARTS or self.total not in (None, total):
                raise ValueError
            self.total = total
        if not 1 <= index <= _MAX_PARTS or self.parts.setdefault(index, piece) != piece:
            raise ValueError
        if sum(map(len, self.parts.values())) > 4 * ((_MAX_JSON + 2) // 3):
            raise ValueError
        if self.total is None:
            return None
        if max(self.parts) > self.total:
            raise ValueError
        if len(self.parts) == self.total:
            encoded = b"".join(self.parts[i] for i in range(1, self.total + 1))
            return base64.b64decode(encoded, validate=True)


class Transcript:
    def __init__(self, uid: int, *, continuous=False):
        if isinstance(uid, str) and re.fullmatch("[1-9][0-9]{0,9}", uid):
            uid = int(uid)
        if type(uid) is not int or not 0 < uid <= 0xffffffff:
            raise ValueError("invalid uid")
        self.uid = uid
        self.continuous = continuous
        self.limit = STREAM_TEXT_LIMIT if continuous else 160
        self.segments = 0
        self._prefix = ""
        self._pending: dict[bytes, _Message] = {}
        self._key = None
        self._text = ""
        self._final = self._failed = False

    def text(self) -> str:
        return (self._prefix + self._text).strip()

    def final(self) -> str:
        # Even an unidentified fragment could be a correction or a second turn.
        return self.text() if self._final and self._text.strip() and not self._pending else ""

    def push(self, payload: bytes):
        if self._failed:
            raise ValueError("invalid agent transcript")
        try:
            if not isinstance(payload, (bytes, bytearray)) or not 0 < len(payload) <= _MAX_JSON:
                raise ValueError
            if not payload.lstrip().startswith(b"{"):
                payload = self._fragment(bytes(payload))
                if payload is None:
                    return
            if len(payload) > _MAX_JSON:
                raise ValueError
            message = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique)
            if not isinstance(message, dict):
                raise ValueError
            if message.get("object") == "user.transcription":
                self._accept(message)
        except (ValueError, RecursionError) as error:
            # Never release an earlier positive command after malformed input.
            self._failed = True
            self._pending.clear()
            self._prefix = ""
            self._text = ""
            self._final = False
            if isinstance(error, Ambiguous):
                raise
            raise ValueError("invalid agent transcript") from None

    def _fragment(self, payload):
        # Agora Agent Client Toolkit's RTC envelope is 1-based. Base64 quanta
        # may straddle packet boundaries, so decode only after reassembly.
        msg_id, index, total, piece = payload.split(b"|")
        if (not re.fullmatch(rb"[!-~]{1,128}", msg_id)
                or not re.fullmatch(rb"[0-9]{1,3}", index)
                or not re.fullmatch(rb"[0-9]{1,3}|\?{3}", total)
                or not re.fullmatch(rb"[a-zA-Z0-9+/=]+", piece)):
            raise ValueError
        if msg_id not in self._pending:
            if len(self._pending) >= 8:
                raise ValueError
            self._pending[msg_id] = _Message()
        data = self._pending[msg_id].add(int(index), None if total == b"???" else int(total), piece)
        if data is not None:
            del self._pending[msg_id]
        return data

    def _accept(self, message):
        speaker = message.get("user_id")
        if not ((type(speaker) is int and speaker == self.uid) or speaker == str(self.uid)):
            return
        turn, stream = message.get("turn_id"), message.get("stream_id")
        text, final = message.get("text"), message.get("final")
        if not (_time(turn) and _time(stream) and _valid_text(text, self.limit) and type(final) is bool):
            raise ValueError
        # A provider turn is a VAD segment, not a button release. Only a
        # complete predecessor can be appended, never an interim hypothesis.
        # Keep strict single-utterance handling for non-streamed clips.
        if self._key is not None and self._key != (turn, stream):
            previous, channel = self._key
            if (not self.continuous or not self._final or not self._text.strip()
                    or not (turn == previous + 1 or (turn == previous and stream == channel + 1))):
                raise Ambiguous()
            self._prefix += self._text
            self.segments += 1
            self._final = False
        if self._final and (not final or self._text != text):
            raise Ambiguous()
        if not _valid_text(self._prefix + text, self.limit):
            raise Ambiguous()
        self._key = (turn, stream)
        self._text, self._final = text, final
