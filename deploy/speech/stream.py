"""One authenticated, push-to-talk PCM stream per WebSocket connection."""
import json
import logging
import queue
import re
import threading
from time import monotonic

from websockets.exceptions import ConnectionClosed
from websockets.protocol import State
from websockets.sync.server import serve as listen

from speech import dispatch, provider
from speech.matcher import classify
from speech.text import STREAM_TEXT_LIMIT, _valid_text, result_fields


FRAME_LIMIT = 32768
MIN_BYTES, MAX_BYTES = 2560, 2_888_000  # 80 ms to 90.25 s of mono 16 kHz s16le.
IDLE, RECORD, RESULT = 5, 95, 25
KEEPALIVE = 20


class Busy(Exception):
    """Local RTC slots are occupied. Don't open the provider circuit breaker."""


class Reject(Exception):
    def __init__(self, status):
        self.status = status


def _control(message, kind, key):
    if not isinstance(message, str) or len(message) > 256:
        raise Reject(400)

    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise Reject(400)
        return dict(pairs)

    try:
        data = json.loads(message, object_pairs_hook=unique)
    except ValueError:
        raise Reject(400) from None
    if not isinstance(data, dict) or data.keys() != {"type", key} or data["type"] != kind:
        raise Reject(400)
    return data[key]


def _send(ws, **data):
    ws.send(json.dumps(data, ensure_ascii=False, separators=(",", ":")))


class Turn:
    """The socket handler owns all I/O. RTC callbacks never block on a peer."""
    def __init__(self, ws):
        self.ws = ws
        self.deadline = monotonic() + RECORD
        self.idle = monotonic() + IDLE
        self.size = 0
        self.ended = self.drained = False
        self.audio = queue.Queue(maxsize=2048)
        self.stopped = threading.Event()
        self.done = threading.Event()
        self.caption = ""
        self.result = {"type": "error", "status": 503}

    def cancelled(self):
        return (self.stopped.is_set() or self.ws.state is not State.OPEN
                or monotonic() >= min(self.deadline, self.idle))

    def stop(self):
        self.stopped.set()
        try:
            self.audio.put_nowait(None)  # Wake a waiting provider, never signal EOF.
        except queue.Full:
            pass

    def read(self, timeout):
        if self.cancelled():
            return None
        if self.drained:
            return b""
        try:
            chunk = self.audio.get(timeout=timeout)
        except queue.Empty:
            return None
        if self.cancelled():
            return None
        self.drained = chunk == b""
        return chunk

    def partial(self, text):
        if _valid_text(text, STREAM_TEXT_LIMIT) and text.strip() and not self.cancelled():
            self.caption = text

    def recognize(self, grants, ticket):
        # Hold the grant until the worker exits, even on an early disconnect.
        failed = False
        try:
            try:
                text = provider.transcribe_stream(self.read, self.cancelled, self.partial)
            except Busy:
                self.result = {"type": "error", "status": 429}
                return
            except ValueError:
                text = ""
            except Exception:
                failed = not self.cancelled()
                return
            if self.cancelled():
                return
            if not self.drained or not _valid_text(text, STREAM_TEXT_LIMIT) or not text.strip():
                # VAD can finish during a pause while the player is still
                # holding the button. Reject the result irrevocably, but keep
                # reading until the byte-checked end marker or cancellation.
                # The socket still enforces frame, duration and idle limits.
                self.result = {"type": "error", "status": 422}
                while not self.drained and not self.cancelled():
                    self.read(.1)
                return
            options = {"storytelling": True} if ticket.dispatch or ticket.mode == "unity" else {}
            command = classify(text, ticket.actions, **options) if ticket.mode in ("world", "unity") else ""
            if not self.cancelled():
                self.result = {"type": "final", **result_fields(text, command)}
        except Exception:
            # A classifier failure doesn't indicate a speech provider outage.
            pass
        finally:
            grants.finish(ticket, failed)
            self.done.set()

    def receive(self, message):
        if self.ended:
            raise Reject(400)
        if isinstance(message, bytes):
            if not message or len(message) % 2:
                raise Reject(415)
            self.size += len(message)
            if self.size > MAX_BYTES:
                raise Reject(413)
            self.idle = monotonic() + IDLE
        else:
            count = _control(message, "end", "bytes")
            if type(count) is not int or count != self.size:
                raise Reject(400)
            if count < MIN_BYTES:
                raise Reject(422)
            self.ended = True
            self.deadline = self.idle = monotonic() + RESULT
            message = b""
        try:
            self.audio.put_nowait(message)
        except queue.Full:
            raise Reject(429) from None

    def relay(self, ticket):
        sent = ""
        last_output = monotonic()
        while True:
            remaining = min(self.deadline, self.idle) - monotonic()
            if remaining <= 0:
                raise Reject(408)
            # Keep watching for cancellation or extra data even after end.
            try:
                message = self.ws.recv(timeout=min(remaining, .03))
            except TimeoutError:
                message = None
            now = monotonic()
            if now >= min(self.deadline, self.idle):
                raise Reject(408)
            if message is not None:
                self.receive(message)
                if self.ended:
                    # Even an immediate result must not outrun a queued second end.
                    continue
            if self.done.is_set():
                if not self.cancelled():
                    # Only commit after the socket owner has checked for a
                    # queued cancellation, duplicate end or trailing audio.
                    if not dispatch.submit(ticket, self.result, self.cancelled):
                        raise Reject(409)
                    _send(self.ws, **self.result)
                return
            caption = self.caption
            if caption and caption != sent:
                _send(self.ws, type="partial", transcript=caption)
                sent = caption
                last_output = now
            elif isinstance(message, bytes) and now - last_output >= KEEPALIVE:
                # Quiet PCM still counts as recording. Keep the proxy's read
                # side alive without clearing captions or extending deadlines.
                self.ws.ping()
                last_output = now


def _handle(ws, grants):
    token = _control(ws.recv(timeout=IDLE), "start", "token")
    if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{64}", token):
        raise Reject(401)
    turn = Turn(ws)
    try:
        ticket = grants.consume("Bearer " + token)
    except Exception as exc:
        # server.py may run as __main__. Don't import a second copy of Reject.
        code = getattr(exc, "code", None)
        raise Reject(code if code in (401, 429, 503) else 503) from None
    try:
        _send(ws, type="ready")
        threading.Thread(target=turn.recognize, args=(grants, ticket), daemon=True).start()
    except Exception:
        grants.finish(ticket)
        raise
    try:
        turn.relay(ticket)
    finally:
        turn.stop()


def serve(grants, port=4177):
    slots = threading.BoundedSemaphore(8)

    def handle(ws):
        if not slots.acquire(blocking=False):
            _send(ws, type="error", status=429)
            return
        try:
            try:
                try:
                    guard = grants.admission()
                except Exception:
                    raise Reject(503) from None
                with guard:
                    _handle(ws, grants)
            except Reject as exc:
                _send(ws, type="error", status=exc.status)
            except TimeoutError:
                _send(ws, type="error", status=408)
            except ConnectionClosed:
                pass
        finally:
            slots.release()

    def path(ws, request):
        if request.path != "/stream":
            return ws.respond(404, "Not found")

    # Nginx terminates TLS. No cookies, query tokens, compression or wire logs.
    return listen(handle, "127.0.0.1", port, process_request=path,
                  origins=[None, "null", "https://g.4mr.cn", "https://g0.4mr.cn", "https://g1.4mr.cn"], compression=None,
                  ping_interval=None, open_timeout=3, close_timeout=1,
                  max_size=FRAME_LIMIT, max_queue=8, server_header=None,
                  logger=logging.Logger("private.speech", logging.CRITICAL + 1))
