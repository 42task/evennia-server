"""Local speech process. Only local game processes can reach /prepare."""
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import secrets
import select
import socket
import threading
import time

from speech import dispatch, provider, reply
from speech.audio import MAX_BYTES
from speech.matcher import classify
from speech.text import result_fields


class Reject(Exception):
    def __init__(self, code):
        self.code = code


@dataclass(frozen=True)
class Ticket:
    expires: float
    subject: str
    mode: str
    actions: list
    dispatch: str | None = None

    def result(self, transcript):
        """Apply the same server-selected mode to stream and WAV finals."""
        if self.mode == "control":
            return result_fields(transcript, "")
        options = {}
        if self.dispatch or self.mode in ("unity", "unity_chat"):
            options["storytelling"] = True
        # Only server-v1 glasses get a dispatch grant. Their room UI handles
        # private narration, while older glasses expect transcript/command only.
        if self.mode == "unity_chat" or (self.mode == "world" and self.dispatch):
            options["conversation"] = True
        return result_fields(transcript, classify(transcript, self.actions, **options))


def admission():
    # The isolated RTC worker has no access to the game or database environment.
    if os.environ.get("SPEECH_ROLLOUT_GUARD") == "1":
        from rollout_gate import acquire
        guard = acquire()
        if guard is None:
            raise Reject(503)
        return guard
    from contextlib import nullcontext
    return nullcontext()


class Grants:
    """One unused ticket per subject. Only uploads consume the daily budget."""
    def __init__(self, limit, concurrency=2):
        self.lock = threading.Lock()
        self.pending = {}
        self.active = set()
        self.concurrency = concurrency
        self.limit = limit
        self.day = self.used = 0
        self.retry = 0
        self._admission = None

    def _expire(self):
        with self.lock:
            now = time.monotonic()
            self.pending = {k: t for k, t in self.pending.items() if t.expires > now}
            if self.pending or self.active:
                self._schedule()
            else:
                self._admission.close()
                self._admission = None

    def _schedule(self):
        timer = threading.Timer(1, self._expire)
        timer.daemon = True
        timer.start()

    admission = staticmethod(admission)

    def _check(self, subject):
        today = int(time.time() // 86400)
        if self.day != today:
            self.day, self.used = today, 0
        if self.retry > time.monotonic():
            raise Reject(503)
        if self.used >= self.limit or len(self.active) >= self.concurrency or subject in self.active:
            raise Reject(429)

    def prepare(self, payload):
        required = {"subject", "mode", "actions"}
        if not isinstance(payload, dict) or payload.keys() not in (required, required | {"dispatch"}):
            raise Reject(400)
        subject, mode, actions = payload["subject"], payload["mode"], payload["actions"]
        grant = payload.get("dispatch")
        if "dispatch" in payload and (mode != "world" or not isinstance(grant, str)
                                      or not re.fullmatch("[0-9a-f]{64}", grant)):
            raise Reject(400)
        if (not isinstance(subject, str) or not re.fullmatch("[0-9a-f]{64}", subject)
                or mode not in ("control", "world", "unity", "unity_chat") or not isinstance(actions, list)
                or (mode == "control" and actions) or len(actions) > 64
                or not all(isinstance(a, str) and a.isprintable() and 0 < len(a) <= 80 for a in actions)):
            raise Reject(400)
        with self.lock:
            self._check(subject)
            now = time.monotonic()
            self.pending = {key: t for key, t in self.pending.items()
                            if t.expires > now and t.subject != subject}
            if len(self.pending) >= 128:
                raise Reject(429)
            # A player may still be recording locally after obtaining a WAV ticket.
            if self._admission is None and os.environ.get("SPEECH_ROLLOUT_GUARD") == "1":
                self._admission = admission()
                try:
                    self._schedule()
                except Exception:
                    self._admission.close()
                    self._admission = None
                    raise
            token = secrets.token_hex(32)
            self.pending[token] = Ticket(now + 60, subject, mode, actions, grant)
            return {"token": token}

    def consume(self, bearer):
        if not re.fullmatch("Bearer [a-f0-9]{64}", bearer):
            raise Reject(401)
        with self.lock:
            ticket = self.pending.pop(bearer[7:], None)
            if ticket is None or ticket.expires <= time.monotonic():
                raise Reject(401)
            self._check(ticket.subject)
            self.active.add(ticket.subject)
            self.used += 1
            return ticket

    def finish(self, ticket, failure=False):
        with self.lock:
            self.active.discard(ticket.subject)
            if failure:
                # A failed provider must not keep accepting more recordings.
                self.retry = time.monotonic() + 30


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def cancelled(self):
        try:
            return bool(select.select([self.connection], [], [], 0)[0] and
                        not self.connection.recv(1, socket.MSG_PEEK))
        except OSError:
            return True

    def read_body(self, limit):
        lengths = self.headers.get_all("Content-Length", [])
        if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                or not re.fullmatch("[0-9]{1,10}", lengths[0])):
            raise Reject(400)
        size = int(lengths[0])
        if size > limit:
            raise Reject(413)
        body = self.rfile.read(size)
        if not size or len(body) != size:
            raise Reject(400)
        return body

    def handle_post(self):
        grants = self.server.grants
        if self.path == "/prepare":
            if self.headers.get("Content-Type") != "application/json":
                raise Reject(415)
            return grants.prepare(json.loads(self.read_body(16384)))
        if self.path == "/agent/completions":
            if not reply.allowed(self.headers.get("Authorization", "")):
                raise Reject(401)
            self.read_body(32768)  # Discard the dialogue without logging or interpreting it.
            return reply.EMPTY
        if self.path != "/turn":
            raise Reject(404)
        if (self.headers.get("Content-Type") != "application/octet-stream"
                or self.headers.get("X-Coast-Client") != "glasses-v1"
                or self.headers.get("X-Coast-Format") != "audio/wav"):
            raise Reject(415)
        ticket = grants.consume(self.headers.get("Authorization", ""))
        failed = False
        try:
            wav = self.read_body(MAX_BYTES)
            try:
                transcript = provider.transcribe(wav, self.cancelled)
            except ValueError:
                raise Reject(415) from None
            except Exception:
                failed = not self.cancelled()
                raise Reject(503) from None
            if self.cancelled() or not transcript:
                raise Reject(422)
            result = ticket.result(transcript)
            if not dispatch.submit(ticket, result, self.cancelled):
                raise Reject(409)
            return result
        finally:
            grants.finish(ticket, failed)

    def do_POST(self):
        try:
            with admission():
                self._respond()
        except Reject as exc:
            self.send_error(exc.code)

    def _respond(self):
        try:
            data = self.handle_post()
            code = 200
        except Reject as error:
            code, data = error.code, {}
        except (ValueError, RecursionError):
            code, data = 400, {}
        except Exception:
            code, data = 503, {}
        try:
            event = data is reply.EMPTY
            body = data if event else json.dumps(data, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/event-stream" if event else "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except OSError:
            pass


class Server(ThreadingHTTPServer):
    def __init__(self, port, limit):
        self.slots = threading.BoundedSemaphore(10)
        self.grants = Grants(limit)
        super().__init__(("127.0.0.1", port), Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        # Never expose request headers, voice or provider diagnostics.
        pass


if __name__ == "__main__":
    from speech import matcher, stream

    matcher.connect()

    if os.environ.get("STORM_SPEECH") != "1" or not provider.ready():
        raise SystemExit(1)
    limit = int(os.environ.get("STORM_SPEECH_DAILY_LIMIT", "300"))
    with Server(4175, limit) as service, stream.serve(service.grants) as streaming:
        threading.Thread(target=service.serve_forever, daemon=True).start()
        streaming.serve_forever()
