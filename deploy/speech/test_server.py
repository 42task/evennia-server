"""Local tests. All external calls and the RTC connection are replaced."""
import http.client
import json
import struct
from threading import Thread
import unittest
from unittest.mock import Mock, patch

from speech import audio, provider, reply, server


def wave(rate=16000, channels=1, bits=16, codec=1, ms=200):
    width = channels * bits // 8
    count = int(rate * ms / 1000)
    samples = bytes(count * width)
    fmt = struct.pack("<4sIHHIIHH", b"fmt ", 16, codec, channels, rate, rate * width, width, bits)
    return struct.pack("<4sI4s", b"RIFF", 36 + len(samples), b"WAVE") + fmt + b"data" + struct.pack("<I", len(samples)) + samples


def caption(uid, final=True):
    return json.dumps({"object": "user.transcription", "user_id": uid, "turn_id": 1,
                       "stream_id": 89, "text": "爬树", "final": final}).encode()


class WaveTests(unittest.TestCase):
    def test_normalize_mono_stereo_pcm_and_float(self):
        for args in [(), (8000, 2, 16), (44100, 1, 24), (48000, 2, 32, 3)]:
            data = audio.decode(wave(*args))
            self.assertLessEqual(abs(len(data) - 6400), 4)
            self.assertFalse(any(data))

    def test_invalid_clips(self):
        valid = wave()
        for clip in [valid[:40], valid + b"odd", b"NOPE" + valid[4:],
                     wave(ms=50), wave(ms=20500), wave(channels=3), wave(codec=7),
                     wave(bits=32, codec=3)[:-4] + struct.pack("<f", float("nan"))]:
            with self.assertRaises(ValueError):
                audio.decode(clip)


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.task = provider.Task(lambda channel, uid: "mock" + str(uid), {"AGORA_APP_ID": "0"*32})
        self.task.request = Mock()
        self.capture = provider.Capture(self.task, lambda: False)

    def test_configuration_fails_closed(self):
        config = {"AGORA_APP_ID": "0"*32, "AGORA_APP_CERTIFICATE": "1"*32}
        self.assertFalse(provider.configured({}))
        self.assertTrue(provider.configured(config))
        config.update(AGORA_CUSTOMER_ID="id")
        self.assertFalse(provider.configured(config))
        config.update(AGORA_CUSTOMER_SECRET="secret")
        self.assertTrue(provider.configured(config))

    def test_start_poll_leave_once_even_on_cancellation(self):
        self.task.request.side_effect = [{"agent_id":"a", "status":"STARTING"},
                                         {"agent_id":"a", "status":"RUNNING"}, {}]
        with patch.object(provider.time, "sleep"), self.assertRaises(provider.Cancelled):
            with self.task.running(self.capture.check):
                props = self.task.request.call_args_list[0].args[1]["properties"]
                callback = "Bearer " + props["llm"]["api_key"]
                self.assertTrue(reply.allowed(callback))
                raise provider.Cancelled()
        self.assertFalse(reply.allowed(callback))
        calls = self.task.request.call_args_list
        self.assertEqual([call.args[0] for call in calls], ["/join", "/agents/a", "/agents/a/leave"])
        self.assertEqual(props["remote_rtc_uids"], [self.task.uid])
        self.assertEqual(props["agent_rtc_uid"], self.task.publisher)
        self.assertEqual(props["asr"]["vendor"], "fengming")
        self.assertEqual(props["parameters"], {"data_channel":"datastream", "opt_out":True})
        self.assertEqual(props["llm"]["url"], "https://g.4mr.cn/mud/speech/agent/completions")
        self.assertNotIn("tts", props)
        self.assertNotEqual(props["llm"]["api_key"], props["token"])
        self.assertIn("conversational-ai-agent/v2", self.task.path)
        self.assertNotEqual(self.task.uid, self.task.publisher)

    def test_fail_closed_on_changed_task_or_join_failure(self):
        self.task.request.side_effect = [{"agent_id":"a", "status":"STARTING"},
                                         {"agent_id":"b", "status":"RUNNING"}, {}]
        with patch.object(provider.time, "sleep"), self.assertRaises(provider.Unavailable):
            with self.task.running(self.capture.check):
                self.fail("wrong Agent task")
        self.assertEqual(self.task.request.call_args.args[0], "/agents/a/leave")
        self.task.request.reset_mock()
        self.task.request.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            with self.task.running(self.capture.check):
                self.fail()
        self.assertEqual(self.task.request.call_count, 1)

    def test_only_expected_bot_full_utterance_and_correct_pcm_pacing(self):
        clock = Mock()
        clock.monotonic.side_effect = lambda: clock.now
        clock.now = 10
        def advance(seconds):
            clock.now += seconds
            # State heartbeats must not keep extending the final-caption timer.
            self.capture.receive(self.task.publisher, b'{"object":"state","state":"listening"}')
        clock.sleep.side_effect = advance
        connection = Mock()
        connection.push_audio_pcm_data.return_value = 0
        with patch.object(provider, "time", clock):
            self.capture.receive("unknown", b"bad")
            self.capture.receive(self.task.publisher, caption(int(self.task.uid)))
            self.assertEqual(self.capture.send(connection, b"x" * 3210), "爬树")
        frames = [c.args[0] for c in connection.push_audio_pcm_data.call_args_list]
        self.assertTrue(all(isinstance(f, bytearray) and len(f) == 640 for f in frames))
        self.assertEqual(b"".join(frames).strip(b"\0"), b"x" * 3210)
        self.assertGreaterEqual(clock.now, 11.7)

    def test_garbled_or_interim_never_submits(self):
        self.capture.receive(self.task.publisher, caption(self.task.uid, False))
        conn = Mock()
        conn.push_audio_pcm_data.return_value = 0
        with patch.object(provider.time, "sleep"), self.assertRaises(provider.Unavailable):
            self.capture.send(conn, b"x" * 64)
        self.capture.receive(self.task.publisher, b"bad")
        with self.assertRaises(provider.Unavailable):
            self.capture.check()


class TicketTests(unittest.TestCase):
    data = {"subject":"a"*64, "mode":"world", "actions":["爬树"]}

    def test_one_time_expiry_and_capacity(self):
        grants = server.Grants(limit=2, concurrency=1)
        bearer = lambda: "Bearer " + grants.prepare(self.data)["token"]
        older, current = bearer(), bearer()
        with self.assertRaises(server.Reject):
            grants.consume(older)
        ticket = grants.consume(current)
        with self.assertRaises(server.Reject):
            grants.prepare(self.data)
        grants.finish(ticket)
        with self.assertRaises(server.Reject):
            grants.consume(current)
        expired = bearer()
        with patch.object(server.time, "monotonic", return_value=ticket.expires + 300):
            with self.assertRaises(server.Reject):
                grants.consume(expired)
        grants.finish(grants.consume(bearer()))
        with self.assertRaises(server.Reject):
            grants.prepare(self.data)

    def test_ignores_untrusted_fields(self):
        for unsafe in [{"mode":"control"}, {"token":"foo"}, {"mode":"challenge"}, {"actions":["\x00"]}]:
            with self.assertRaises(server.Reject):
                server.Grants(2).prepare({**self.data, **unsafe})

    def test_local_server_contract(self):
        with server.Server(0, 20) as service, patch.object(provider, "transcribe") as stt, patch.object(server, "classify") as match:
            worker = Thread(target=service.serve_forever, daemon=True)
            worker.start()
            def post(path, data, code, token=""):
                conn = http.client.HTTPConnection(*service.server_address, timeout=2)
                try:
                    if path == "/prepare":
                        headers = {"Content-Type":"application/json"}
                        data = json.dumps(data)
                    else:
                        headers = {"Authorization": "Bearer " + token, "Content-Type":"application/octet-stream",
                                   "X-Coast-Client":"glasses-v1", "X-Coast-Format":"audio/wav"}
                    conn.request("POST", path, data, headers)
                    response = conn.getresponse()
                    self.assertEqual(response.status, code)
                    self.assertEqual(response.getheader("Cache-Control"), "no-store")
                    return json.loads(response.read())
                finally:
                    conn.close()
            try:
                def callback(key, expected):
                    conn = http.client.HTTPConnection(*service.server_address, timeout=2)
                    try:
                        conn.request("POST", "/agent/completions", b'{"private":"secret"}',
                                     {"Authorization": "Bearer " + key})
                        response = conn.getresponse()
                        self.assertEqual(response.status, expected)
                        body = response.read()
                        self.assertNotIn(b"secret", body)
                        if expected == 200:
                            self.assertEqual(response.getheader("Content-Type"), "text/event-stream")
                            self.assertTrue(body.endswith(b"data: [DONE]\n\n"))
                    finally:
                        conn.close()
                with reply.authorize() as key:
                    callback(key, 200)
                    callback("0"*48, 401)
                    post("/turn", wave(), 401, key)
                callback(key, 401)
                clip = wave()
                stt.return_value, match.return_value = "我想上树", "爬树"
                post("/turn", clip, 401, "0"*64)
                ticket = post("/prepare", self.data, 200)["token"]
                self.assertEqual(post("/turn", clip, 200, ticket), {"transcript":"我想上树", "command":"爬树"})
                post("/turn", clip, 401, ticket)
                self.assertEqual(stt.call_count, 1)
                match.assert_called_once_with("我想上树", ["爬树"])
                control = post("/prepare", {**self.data, "mode":"control", "actions":[]}, 200)
                self.assertEqual(post("/turn", clip, 200, control["token"])["command"], "")
                self.assertEqual(match.call_count, 1)
                unity = post("/prepare", {**self.data, "mode":"unity"}, 200)
                match.return_value = "旁白：风吹走了你的帽子。#shake_head"
                result = post("/turn", clip, 200, unity["token"])
                match.assert_called_with("我想上树", ["爬树"], storytelling=True)
                self.assertEqual(result, {"transcript": "我想上树", "command": "",
                                          "narration": "风吹走了你的帽子。", "reaction": "shake_head"})
                post("/turn", clip, 401, unity["token"])
                chat = post("/prepare", {**self.data, "mode":"unity_chat"}, 200)
                stt.return_value = "你好"
                match.return_value = "旁白：海风也在向你问好。#wave"
                result = post("/turn", clip, 200, chat["token"])
                match.assert_called_with("你好", ["爬树"], storytelling=True, conversation=True)
                self.assertEqual(result, {"transcript": "你好", "command": "",
                                          "narration": "海风也在向你问好。", "reaction": "wave"})
                glasses = post("/prepare", {**self.data, "dispatch": "b"*64}, 200)
                stt.return_value = "你叫什么名字？"
                match.return_value = "旁白：我是潮汐神谕。#wave"
                result = post("/turn", clip, 200, glasses["token"])
                match.assert_called_with("你叫什么名字？", ["爬树"], storytelling=True, conversation=True)
                self.assertEqual(result, {"transcript": "你叫什么名字？", "command": "",
                                          "narration": "我是潮汐神谕。", "reaction": "wave"})
                stt.return_value = ""
                post("/turn", clip, 422, post("/prepare", self.data, 200)["token"])
                stt.side_effect = TimeoutError("no details may escape")
                self.assertEqual(post("/turn", clip, 503, post("/prepare", self.data, 200)["token"]), {})
                post("/prepare", self.data, 503)
            finally:
                service.shutdown()
                worker.join(2)
