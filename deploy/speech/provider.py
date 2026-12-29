"""One private Shengwang conversational Agent per press. Only consume user ASR."""
from base64 import b64encode
from contextlib import contextmanager
import http.client
import json
import os
import re
import secrets
import tempfile
from threading import Event, Lock
import time

from speech import reply
from speech.audio import decode
from speech.agent_transcript import Transcript

BASE = "/cn/api/conversational-ai-agent/v2/projects/"
COMPLETIONS = "https://g.4mr.cn/mud/speech/agent/completions"
_config_lock = Lock()
_service = None


def configured(env):
    app, cert = env.get("AGORA_APP_ID", ""), env.get("AGORA_APP_CERTIFICATE", "")
    customer, secret = env.get("AGORA_CUSTOMER_ID", ""), env.get("AGORA_CUSTOMER_SECRET", "")
    return (all(re.fullmatch("[0-9a-fA-F]{32}", s) for s in (app, cert))
            and app.lower() != cert.lower()
            and (not (customer or secret) or
                 (":" not in customer and all(re.fullmatch("[!-~]{1,256}", s) for s in (customer, secret)))))


def ready():
    global _service
    if not configured(os.environ):
        return False
    with _config_lock:
        if _service is None:
            from agora.rtc.agora_service import AgoraService
            from agora.rtc.agora_base import AgoraServiceConfig
            from agora_key.RtcTokenBuilder2 import RtcTokenBuilder  # noqa: F401
            from agora_key.convoai_token_builder import ConvoAITokenBuilder  # noqa: F401
            service = AgoraService()
            # The SDK derives a second agoraapi.log from the configured parent.
            # Keep both sinks private and discard their contents.
            service.log_dir = tempfile.TemporaryDirectory(prefix="private-rtc-")
            log_path = os.path.join(service.log_dir.name, "agorasdk.log")
            os.symlink(os.devnull, log_path)
            os.symlink(os.devnull, os.path.join(service.log_dir.name, "agoraapi.log"))
            config = AgoraServiceConfig(appid=os.environ["AGORA_APP_ID"], enable_video=0,
                                        enable_audio_device=0, log_level=0, log_path=log_path)
            service.initialize(config)
            if not service.inited or not service.media_node_factory:
                service.release()
                return False
            _service = service
    return True


class Cancelled(Exception):
    pass


class Unavailable(Exception):
    pass


class Task:
    """Start exactly once. Capture the task ID before handling cancellation."""
    def __init__(self, sign, env):
        self.channel = "coast" + secrets.token_hex(16)
        self.uid = str(100000000 + secrets.randbelow(900000000))
        self.publisher = str(1000000000 + secrets.randbelow(500000000))
        self.path = BASE + env["AGORA_APP_ID"]
        self.token = sign(self.channel, self.publisher)
        if env.get("AGORA_CUSTOMER_ID"):
            key = env["AGORA_CUSTOMER_ID"] + ":" + env["AGORA_CUSTOMER_SECRET"]
            self.auth = "Basic " + b64encode(key.encode()).decode()
        else:
            self.auth = 'agora token="' + self.token + '"'

    def request(self, path, data=None, timeout=4):
        client = http.client.HTTPSConnection("api.agora.io", timeout=timeout)
        try:
            client.request("POST" if data is not None else "GET", self.path + path,
                           None if data is None else json.dumps(data).encode(),
                           {"Authorization": self.auth, "Content-Type": "application/json"})
            response = client.getresponse()
            raw = response.read(65537)
            if not 200 <= response.status < 300 or len(raw) > 65536:
                raise Unavailable()
            return json.loads(raw) if raw else {}
        finally:
            client.close()

    @contextmanager
    def running(self, check):
        with reply.authorize() as key, self._session(check, key):
            yield

    @contextmanager
    def _session(self, check, key):
        check()
        deadline = time.monotonic() + 11
        result = self.request("/join", {
            "name": self.channel,
            "properties": {
                "channel": self.channel, "token": self.token,
                "agent_rtc_uid": self.publisher, "remote_rtc_uids": [self.uid],
                "idle_timeout": 10,
                "advanced_features": {"enable_rtm": False},
                "parameters": {"data_channel": "datastream", "opt_out": True},
                "asr": {"language": "zh-CN", "vendor": "fengming",
                        "keywords": ["掌柜", "爬树", "木牌", "古井", "风暴海崖", "吊桥", "客栈", "重听"]},
                # The Agent requires a conversation endpoint. Return an empty
                # completion on our own host. No external LLM receives raw
                # transcripts and no reply is played over Rokid's narration.
                "llm": {"url": COMPLETIONS, "api_key": key,
                        "params": {"model": "no-reply"}, "max_history": 1,
                        "output_modalities": ["audio"]},
            },
        }, timeout=8)
        agent = result.get("agent_id")
        if not isinstance(agent, str) or not re.fullmatch("[a-zA-Z0-9_-]{1,128}", agent):
            raise Unavailable()
        path = "/agents/" + agent
        try:
            check()
            while result.get("status") in ("STARTING", "RECOVERING", "IDLE"):
                time.sleep(.35)
                check()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise Unavailable()
                result = self.request(path, timeout=min(remaining, 3))
                if result.get("agent_id") != agent:
                    raise Unavailable()
            if result.get("status") != "RUNNING":
                raise Unavailable()
            yield
        finally:
            try:
                self.request(path + "/leave", {}, timeout=3)
            except Exception:
                # Channel teardown and idle_timeout also bound an orphaned task.
                pass


class Capture:
    """Serialize callbacks from native threads. Reject incomplete corrections."""
    def __init__(self, task, cancelled):
        self.publisher = task.publisher
        self.transcript = Transcript(int(task.uid))
        self.cancelled = cancelled
        self.connected = Event()
        self.failed = Event()
        self.lock = Lock()
        self.updated = 0
        self.frames = 0

    def receive(self, sender, payload):
        if str(sender) != self.publisher:
            return
        with self.lock:
            self.frames += 1
            try:
                if self.frames > 512:
                    raise ValueError()
                previous = self.transcript.final()
                self.transcript.push(payload)
                # Agent state events continue even after ASR has finalized.
                # Only transitions in the complete user caption reset the timer.
                if self.transcript.final() != previous:
                    self.updated = time.monotonic()
            except Exception:
                self.failed.set()

    def check(self):
        if self.cancelled():
            raise Cancelled()
        if self.failed.is_set():
            raise Unavailable()

    def send(self, connection, pcm):
        # Run at the recorded pace, including short leading and trailing silence.
        # 20 ms of mono 16-bit 16 kHz PCM. The SDK needs a writable buffer.
        size = 640
        started = time.monotonic()
        frames = (len(pcm) + size - 1) // size
        last = started + .16 + frames * .02
        for index in range(-8, frames + 300):
            self.check()
            now = time.monotonic()
            if now >= last + 1.5:
                with self.lock:
                    if self.failed.is_set():
                        raise Unavailable()
                    final = self.transcript.final()
                    if final and now - self.updated >= .65:
                        return final
            offset = index * size
            chunk = pcm[offset:offset+size] if 0 <= index < frames else b""
            if connection.push_audio_pcm_data(bytearray(chunk.ljust(size, b"\0")), 16000, 1) != 0:
                raise Unavailable()
            time.sleep(max(0, started + (index + 9) * .02 - time.monotonic()))
        self.check()
        with self.lock:
            if not self.frames or self.failed.is_set() or self.transcript.text():
                # Missing Agent data or an incomplete correction is a relay fault.
                raise Unavailable()
        return ""


def transcribe(wav, cancelled):
    from agora.rtc.agora_base import RTCConnConfig, RtcConnectionPublishConfig
    from agora.rtc.rtc_connection_observer import IRTCConnectionObserver
    from agora.rtc.local_user_observer import IRTCLocalUserObserver
    from agora_key.RtcTokenBuilder2 import Role_Publisher, RtcTokenBuilder
    from agora_key.convoai_token_builder import ConvoAITokenBuilder

    def sign(channel, uid):
        return ConvoAITokenBuilder.build_token(
            os.environ["AGORA_APP_ID"], os.environ["AGORA_APP_CERTIFICATE"],
            channel, uid, 120, 120)

    task = Task(sign, os.environ)
    capture = Capture(task, cancelled)
    pcm = decode(wav)

    class Events(IRTCConnectionObserver, IRTCLocalUserObserver):
        def on_connected(self, *args):
            capture.connected.set()

        def on_stream_message(self, user, sender, stream, data, length):
            capture.receive(sender, data)

        def fail(self, *args):
            capture.failed.set()

        on_error = on_connection_failure = on_connection_lost = on_disconnected = fail
        on_audio_track_publication_failure = on_stream_message_error = fail

    capture.check()
    config = RTCConnConfig()
    config.auto_subscribe_audio = config.auto_subscribe_video = 0
    connection = _service.create_rtc_connection(config, RtcConnectionPublishConfig())
    if not getattr(connection, "conn_handle", None):
        raise Unavailable()
    try:
        observer = Events()
        user_token = RtcTokenBuilder.build_token_with_uid(
            os.environ["AGORA_APP_ID"], os.environ["AGORA_APP_CERTIFICATE"],
            task.channel, int(task.uid), Role_Publisher, 120, 120)
        if (connection.register_observer(observer) != 0 or
                connection.register_local_user_observer(observer) != 0 or
                connection.connect(user_token, task.channel, task.uid) != 0):
            raise Unavailable()
        deadline = time.monotonic() + 6
        while not capture.connected.wait(.05):
            capture.check()
            if time.monotonic() >= deadline:
                raise Unavailable()
        if connection.publish_audio() != 0:
            raise Unavailable()
        try:
            with task.running(capture.check):
                return capture.send(connection, pcm)
        except (ValueError, AttributeError) as exc:
            # Malformed provider replies are not a WAV format error.
            raise Unavailable() from exc
    finally:
        try:
            connection.disconnect()
        finally:
            connection.release()
