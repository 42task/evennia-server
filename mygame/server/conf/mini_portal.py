"""A native HTTPS long-polling protocol on Evennia's existing Portal.

Only the Portal sees the platform bearer. Only the client and Portal see the
short-lived play token. The Server receives a verified subject, optional
traveler selection and plain text.
"""

import http.client
import json
import re
import secrets
from collections import deque
from os import environ
from time import monotonic

from evennia.server.session import Session
from evennia.utils.ansi import parse_ansi
from twisted.internet import reactor, threads
from twisted.internet.defer import DeferredSemaphore
from twisted.web.resource import Resource
from twisted.web.server import NOT_DONE_YET

from mini.rooms import allowed_glasses_command
from mini.travelers import TRAVELER_FIELDS, valid_traveler
from server.conf.mini_identity import LoginError, verify_glasses, verify_mini
from server.conf.room_voice import MAX_UID, issue_voice, valid_channel


ROOM_LIMIT = 16 * 1024
RECHECK_SECONDS = 45
SPEECH_WORKERS = 4
SPEECH_DEADLINE = 2


def _prepare_speech(subject, mode, actions):
    """Worker thread. Only a verified subject and the server's menu leave the Portal."""
    client = http.client.HTTPConnection("127.0.0.1", 4175, timeout=1.5)
    try:
        payload = {"subject": subject, "mode": mode, "actions": actions}
        client.request("POST", "/prepare", body=json.dumps(payload).encode(),
                       headers={"Content-Type": "application/json"})
        response = client.getresponse()
        if response.status != 200:
            return 429 if response.status == 429 else None
        raw = response.read(513)
        if len(raw) > 512:
            return None
        data = json.loads(raw)
        if isinstance(data, dict) and set(data) == {"token"}:
            return data["token"] if isinstance(data["token"], str) else None
    finally:
        client.close()


def _reply(request, status, payload=None):
    if request is None or request.finished or request._disconnected:
        return
    request.setResponseCode(status)
    request.write(json.dumps(payload or {"error": {"status": status}}, ensure_ascii=False).encode())
    request.finish()


def _cancel(call):
    if call and call.active():
        call.cancel()


class MiniSession(Session):
    """One bounded message queue per connected player. No client-chosen IDs."""

    def __init__(self, resource, login, subject, device_authorization=None, traveler=None):
        address = login.getHeader("x-forwarded-for") or login.getClientAddress().host
        protocol = "rokid-glasses" if device_authorization else "wechat-mini"
        self.init_session(protocol, address, resource.handler)
        self.suid = subject
        if device_authorization and traveler is not None:
            self.server_data["traveler"] = traveler
        # Private Portal state only. Never put a bearer in SESSION_SYNC_ATTRS,
        # protocol_flags, server_data, the command stream or the message queue.
        self._device_authorization = device_authorization
        self._check_timer = None
        self._voice_room = self._voice_uid = None
        self._voice_requests = deque()
        self._speech_actions = self._speech_request = self._speech_timer = None
        self._speech_requests = deque()
        self.protocol_flags.update(NOCOLOR=True, SCREENWIDTH={0: 48})
        self.resource = resource
        self.login = login
        self.token = secrets.token_hex(32)
        self.messages = deque(maxlen=64)
        self.sequence = 0
        self.waiting = self.poll_timer = None
        self.started = monotonic()
        self.sent = deque()
        self.expiry = reactor.callLater(10, self.close)
        self.resource.active[self.token] = self
        self.login.notifyFinish().addErrback(lambda _: self.close())
        self.sessionhandler.connect(self)

    def at_login(self):
        # Wait for the Server's mini_ready after successful character selection.
        pass

    def send_mini_ready(self, *args, **kwargs):
        if self.login and self.logged_in:
            self.server_data.pop("traveler", None)
            self.refresh()
            if self._device_authorization:
                self._check_timer = reactor.callLater(RECHECK_SECONDS, self._recheck)
            request, self.login = self.login, None
            _reply(request, 200, {"token": self.token})

    def _recheck(self):
        # A slow or unavailable issuer must not keep a revoked session alive.
        # Bound both the worker wait and the request without blocking Twisted.
        self._check_timer = reactor.callLater(8, self.close)
        self.resource.rechecks.run(self._verify_device).addBoth(self._checked)

    def _verify_device(self):
        if self._device_authorization:
            return threads.deferToThread(verify_glasses, self._device_authorization)

    def _checked(self, result):
        if not self._device_authorization:
            return
        if result != self.suid:
            self.close()
            return
        _cancel(self._check_timer)
        self._check_timer = reactor.callLater(RECHECK_SECONDS, self._recheck)

    def refresh(self):
        self.expiry.reset(75)

    def close(self):
        if self.disconnect():
            self.sessionhandler.disconnect(self)

    def disconnect(self, reason=None):
        # The Server can disconnect us too, e.g. on duplicate login.
        if not self.resource.active.pop(self.token, None):
            return False
        _cancel(self.expiry)
        _cancel(self._check_timer)
        self._device_authorization = None
        self._voice_room = self._voice_uid = None
        self._speech_actions = None
        self._finish_speech(409)
        self.flush(409)
        _reply(self.login, 503)
        self.login = None
        self.logged_in = False
        return True

    def poll(self, request, after):
        if type(after) is not int or not 0 <= after <= self.sequence:
            return _reply(request, 400)
        if self.waiting:
            self.flush()
        self.waiting, self.after = request, after
        if after < self.sequence:
            self.flush()
        else:
            self.poll_timer = reactor.callLater(12, self.flush)
            request.notifyFinish().addErrback(lambda _: self._forget(request))

    def _forget(self, request):
        if self.waiting is request:
            _cancel(self.poll_timer)
            self.waiting = None

    def flush(self, status=200):
        if self.waiting:
            request, self.waiting = self.waiting, None
            _cancel(self.poll_timer)
            messages = [m for m in self.messages if m["id"] > self.after]
            _reply(request, status, {"messages": messages} if status == 200 else None)

    def command(self, request, text):
        if (not isinstance(text, str) or not 1 <= len(text.strip()) <= 400
                or re.search(r"[\x00-\x1f\x7f\ud800-\udfff]", text)):
            return _reply(request, 400)
        text = text.strip()
        if self.protocol_key == "rokid-glasses" and not allowed_glasses_command(text):
            return _reply(request, 403)
        now = monotonic()
        while self.sent and self.sent[0] < now - 1:
            self.sent.popleft()
        if len(self.sent) >= 5:
            return _reply(request, 429)
        self.sent.append(now)
        self.sessionhandler.data_in(self, text=text)
        _reply(request, 200, {"ok": True})

    def data_out(self, **kwargs):
        self.sessionhandler.data_out(self, **kwargs)

    def send_text(self, text=None, *args, **kwargs):
        if text:
            line = parse_ansi(str(text), strip_ansi=True, mxp=False).strip()
            if line:
                self.sequence += 1
                item = {"id": self.sequence, "text": line[:8192]}
                options = kwargs.get("options")
                if (self.protocol_key == "rokid-glasses" and isinstance(options, dict)
                        and options.get("npc_voice") == "keeper"):
                    dialogue = re.fullmatch(r"掌柜(?:说|传音)“(.+)”", line)
                    if dialogue:
                        # Keep the original desktop chat intact. One short
                        # spoken line fits the two-row glasses display.
                        answer = re.split(r"(?<=[。！？!?])", dialogue[1], maxsplit=1)[0].strip()
                        item.update(text=answer if len(answer) <= 38 else answer[:37] + "…", speaker="keeper")
                self.messages.append(item)
                self.flush()

    send_prompt = send_text

    def send_glasses_room(self, text=None, *args, **kwargs):
        # Invalidate old permissions before parsing. Hidden rooms have no voice
        # channel but can still offer safe private actions such as 摸索.
        self._voice_room = None
        self._speech_actions = None
        if self.protocol_key != "rokid-glasses" or not isinstance(text, str) or len(text) > ROOM_LIMIT:
            return
        try:
            if len(text.encode()) > ROOM_LIMIT:
                return
            room = json.loads(text)
            if not isinstance(room, dict):
                return
            # Reject escaped invalid Unicode and non-finite numbers before
            # they can make a queued response impossible to encode or parse.
            json.dumps(room, ensure_ascii=False, allow_nan=False).encode()
        except (ValueError, RecursionError):
            return
        if isinstance(room.get("players"), list) and valid_channel(room.get("voiceRoom")):
            self._voice_room = room["voiceRoom"]
        actions = room.get("actions")
        if (isinstance(actions, list) and len(actions) <= 64
                and all(allowed_glasses_command(a) and not a.startswith(("说 ", "掌柜 ")) for a in actions)):
            self._speech_actions = tuple(actions)
        self.sequence += 1
        self.messages.append({"id": self.sequence, "room": room})
        self.flush()

    def voice(self, request, room_key):
        if self.protocol_key != "rokid-glasses" or not self._device_authorization:
            return _reply(request, 403)
        if not valid_channel(room_key):
            return _reply(request, 400)
        if room_key != self._voice_room:
            return _reply(request, 403)
        now = monotonic()
        while self._voice_requests and self._voice_requests[0] <= now - 30:
            self._voice_requests.popleft()
        if len(self._voice_requests) >= 12:
            return _reply(request, 429)
        self._voice_requests.append(now)
        if self._voice_uid is None:
            # An opaque UID lasts one play session, including renewals.
            occupied = {s._voice_uid for s in self.resource.active.values()}
            uid = secrets.randbelow(MAX_UID) + 1
            while uid in occupied:
                uid = uid % MAX_UID + 1
            self._voice_uid = uid
        grant = issue_voice(self._voice_room, self._voice_uid)
        if grant is None:
            return _reply(request, 503)
        self.refresh()
        _reply(request, 200, grant)

    def speech(self, request, mode):
        if self.protocol_key != "rokid-glasses" or not self._device_authorization:
            return _reply(request, 403)
        if mode not in ("world", "control"):
            return _reply(request, 400)
        if environ.get("STORM_SPEECH") != "1":
            return _reply(request, 503)
        actions = self._speech_actions if mode == "world" else ()
        if (actions is None or not isinstance(self.suid, str)
                or not re.fullmatch(r"[a-f0-9]{64}", self.suid)):
            return _reply(request, 409)
        now = monotonic()
        while self._speech_requests and self._speech_requests[0] <= now - 30:
            self._speech_requests.popleft()
        workers = self.resource.speech_workers
        if self in workers or len(self._speech_requests) >= 12 or len(workers) >= SPEECH_WORKERS:
            return _reply(request, 429)
        self._speech_requests.append(now)
        worker = threads.deferToThread(_prepare_speech, self.suid, mode, actions)
        workers.add(self)
        self._speech_request = request
        self._speech_timer = reactor.callLater(SPEECH_DEADLINE, self._finish_speech, 503)
        request.notifyFinish().addErrback(lambda _: self._abort_speech(request))
        worker.addBoth(self._prepared, self.suid, mode, actions)

    def _abort_speech(self, request):
        if self._speech_request is request:
            self._finish_speech(None)

    def _prepared(self, result, subject, mode, actions):
        # A timeout or disconnected HTTP client cannot cancel a running thread.
        # Keep its slot occupied until it settles, and discard its late result.
        self.resource.speech_workers.discard(self)
        if self._speech_request is None:
            return
        if (self.resource.active.get(self.token) is not self or not self.logged_in
                or not self._device_authorization or self.suid != subject
                or monotonic() - self.started >= 3600
                or (mode == "world" and self._speech_actions != actions)):
            return self._finish_speech(409)
        if not isinstance(result, str) or not re.fullmatch(r"[a-f0-9]{64}", result):
            return self._finish_speech(429 if result == 429 else 503)
        self.refresh()
        self._finish_speech(200, {"token": result})

    def _finish_speech(self, status, payload=None):
        _cancel(self._speech_timer)
        request, self._speech_request = self._speech_request, None
        self._speech_timer = None
        if status is not None:
            _reply(request, status, payload)

    def send_default(self, *args, **kwargs):
        # Never expose other protocols' control packets to this client.
        pass


class MiniResource(Resource):
    isLeaf = True

    def __init__(self, handler):
        super().__init__()
        self.handler = handler
        self.active = {}
        self.speech_workers = set()
        self.verifying = 0
        self.rechecks = DeferredSemaphore(4)

    def render_POST(self, request):
        request.setHeader(b"Content-Type", b"application/json; charset=utf-8")
        request.setHeader(b"Cache-Control", b"no-store")
        try:
            self._handle(request)
        except (ValueError, RecursionError):
            _reply(request, 400)
        except Exception:
            _reply(request, 503)
        return NOT_DONE_YET

    def _handle(self, request):
        auth = request.getHeader("authorization") or ""
        if not re.fullmatch(r"Bearer [a-f0-9]{64}", auth):
            return _reply(request, 401)
        if request.postpath not in ([b"login"], [b"glasses"], [b"poll"], [b"send"],
                                    [b"voice"], [b"speech"], [b"close"]):
            return _reply(request, 404)
        action = request.postpath[0]
        body = request.content.read(4097)
        if len(body) > 4096:
            return _reply(request, 400)
        data = json.loads(body)
        traveler = None
        fields = {b"poll": {"after"}, b"send": {"text"}, b"voice": {"roomKey"},
                  b"speech": {"mode"}}.get(action, set())
        if action == b"glasses" and isinstance(data, dict) and data.keys() & TRAVELER_FIELDS:
            # Older gateways reject all nonempty logins with 400. The glasses
            # retry those without a selection, so signal bad selections separately.
            if not valid_traveler(data):
                return _reply(request, 422)
            traveler = data
        elif not isinstance(data, dict) or set(data) != fields:
            return _reply(request, 400)
        if action in (b"login", b"glasses"):
            # Keep capacity available for normal website and game services.
            pending = self.verifying + sum(s.login is not None for s in self.active.values())
            if self.verifying >= 6 or pending >= 8 or len(self.active) + self.verifying >= 128:
                return _reply(request, 503)
            self.verifying += 1
            glasses = action == b"glasses"
            worker = threads.deferToThread(verify_glasses if glasses else verify_mini, auth)
            worker.addBoth(self._verified, request, auth if glasses else None, traveler)
            return
        session = self.active.get(auth[7:])
        if not session or not session.logged_in or session.login:
            return _reply(request, 409)
        if action == b"close":
            session.close()
            return _reply(request, 200, {"ok": True})
        if monotonic() - session.started >= 3600:
            session.close()
            return _reply(request, 409)
        if action == b"voice":
            return session.voice(request, data["roomKey"])
        if action == b"speech":
            return session.speech(request, data["mode"])
        session.refresh()
        if action == b"poll":
            return session.poll(request, data["after"])
        session.command(request, data["text"])

    def _verified(self, result, request, device_authorization, traveler):
        self.verifying -= 1
        if request.finished or request._disconnected:
            return
        if not isinstance(result, str):
            status = result.value.status if result.check(LoginError) else 503
            return _reply(request, status)
        try:
            MiniSession(self, request, result, device_authorization, traveler)
        except Exception:
            _reply(request, 503)
