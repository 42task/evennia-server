"""Loopback WebSocket tests. Speech and classification are offline doubles."""
import json
import threading
import time
import unittest
from unittest.mock import Mock, patch

from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect

from speech import server, stream


PCM = bytes(range(256)) * 12


def receive(ws):
    return json.loads(ws.recv(timeout=2))


def finish(ws, size=len(PCM)):
    ws.send(json.dumps({"type": "end", "bytes": size}))


def recognize(read, cancelled, partial):
    while not cancelled():
        if read(.5) == b"":
            return "我想爬上那棵老树"
    return ""


class StreamTests(unittest.TestCase):
    def setUp(self):
        self.grants = server.Grants(100)
        self.asr = self.enterContext(patch.object(stream.provider, "transcribe_stream",
                                                  side_effect=recognize))
        self.match = self.enterContext(patch.object(server, "classify", return_value="爬树"))
        service = stream.serve(self.grants, 0)
        self.url = "ws://127.0.0.1:%s" % service.socket.getsockname()[1]
        thread = threading.Thread(target=service.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(service.shutdown)

    def test_full_length_stream_keeps_revisable_captions_and_all_pcm_until_release(self):
        prefix = "风吹过树梢，雨打在身上。" * 50
        def listen(read, cancelled, partial):
            for index in range(90):
                if read(2) != bytes([index]) * 32000:
                    raise ValueError
                if index == 0:
                    partial("风")
                if index == 60:
                    partial(prefix + "我在那")
                if index == 89:
                    partial(prefix + "我在哪")
            return prefix + "我在哪？" if read(2) == b"" else ""

        self.asr.side_effect = listen
        self.match.return_value = "查询地点"
        with self.connect() as ws:
            self.start(ws)
            updates = {0: "风", 60: prefix + "我在那", 89: prefix + "我在哪"}
            for index in range(90):
                ws.send(bytes([index]) * 32000)
                if index in updates:
                    self.assertEqual(receive(ws), {"type": "partial", "transcript": updates[index]})
                    self.match.assert_not_called()
            finish(ws, 2880000)
            self.assertEqual(receive(ws), {"type": "final", "transcript": prefix + "我在哪？",
                                           "command": "", "query": "location", "reaction": "puzzled"})
            self.match.assert_called_once()

    def test_identity_query_is_separate_from_authorized_game_actions(self):
        self.asr.side_effect = lambda read, cancelled, partial: recognize(read, cancelled, partial) and "我是谁"
        self.match.return_value = "查询角色"
        with self.connect() as ws:
            self.start(ws)
            ws.send(PCM)
            finish(ws)
            self.assertEqual(receive(ws), {"type": "final", "transcript": "我是谁",
                                           "command": "", "query": "identity", "reaction": "wave"})

    def ticket(self, mode="world", subject="a"):
        return self.grants.prepare({"subject": subject * 64, "mode": mode,
                                    "actions": ["爬树"] if mode == "world" else []})["token"]

    def connect(self, path="/stream", origin=None):
        return connect(self.url + path, origin=origin, proxy=None, open_timeout=2, close_timeout=1)

    def start(self, ws, token=None, error=None):
        ws.send(json.dumps({"type": "start", "token": token or self.ticket()}))
        expected = {"type": "error", "status": error} if error else {"type": "ready"}
        self.assertEqual(receive(ws), expected)

    def idle(self):
        end = time.monotonic() + 2
        while self.grants.active and time.monotonic() < end:
            time.sleep(.005)
        self.assertFalse(self.grants.active)
        self.assertEqual(self.grants.retry, 0)

    def test_exact_path_and_origins(self):
        for path, origin in [("/stream/", None), ("/stream?token=no", None),
                             ("/prepare", None), ("/stream", "https://example.org")]:
            with self.assertRaises(InvalidStatus):
                self.connect(path, origin)
        for origin in [None, "null", "https://g.4mr.cn", "https://g0.4mr.cn", "https://g1.4mr.cn"]:
            with self.connect(origin=origin) as ws:
                self.start(ws, "0" * 64, 401)
        self.asr.assert_not_called()

    def test_partial_before_release_and_single_final_after_last_frame(self):
        pieces = []

        def capture(read, cancelled, partial):
            while not cancelled():
                chunk = read(.1)
                if chunk is None:
                    continue
                if not chunk:
                    return "我想爬上那棵老树"
                pieces.append(chunk)
                partial("爬")

        self.asr.side_effect = capture
        with self.connect() as ws:
            self.start(ws)
            ws.send(PCM)
            self.assertEqual(receive(ws), {"type": "partial", "transcript": "爬"})
            self.match.assert_not_called()
            ws.send(b"\x01\x02")
            finish(ws, len(PCM) + 2)
            self.assertEqual(receive(ws), {"type": "final", "transcript": "我想爬上那棵老树",
                                           "command": "爬树"})
            with self.assertRaises(ConnectionClosed):
                ws.recv(timeout=2)
        self.assertEqual(pieces, [PCM, b"\x01\x02"])
        self.match.assert_called_once_with("我想爬上那棵老树", ["爬树"])

    def test_unity_uses_same_classifier_but_never_dispatches(self):
        data = {"subject": "a"*64, "mode": "unity", "actions": ["爬树"]}
        with self.assertRaises(server.Reject):
            self.grants.prepare({**data, "dispatch": "b"*64})
        token = self.grants.prepare(data)["token"]
        with patch("speech.dispatch.http.client.HTTPConnection") as http, self.connect() as ws:
            self.start(ws, token)
            ws.send(PCM)
            finish(ws)
            self.assertEqual(receive(ws), {"type": "final", "transcript": "我想爬上那棵老树",
                                           "command": "爬树"})
            self.match.assert_called_once_with("我想爬上那棵老树", ["爬树"], storytelling=True)
            http.assert_not_called()

    def test_unity_chat_can_reply_but_never_dispatches(self):
        data = {"subject": "a"*64, "mode": "unity_chat", "actions": ["爬树"]}
        with self.assertRaises(server.Reject):
            self.grants.prepare({**data, "dispatch": "b"*64})
        self.asr.side_effect = lambda *args: recognize(*args) and "你好"
        self.match.return_value = "旁白：海风也在向你问好。#wave"
        with patch("speech.dispatch.http.client.HTTPConnection") as http, self.connect() as ws:
            self.start(ws, self.grants.prepare(data)["token"])
            ws.send(PCM)
            finish(ws)
            self.assertEqual(receive(ws), {"type": "final", "transcript": "你好", "command": "",
                                           "narration": "海风也在向你问好。", "reaction": "wave"})
            self.match.assert_called_once_with("你好", ["爬树"], storytelling=True, conversation=True)
            http.assert_not_called()

    def test_server_action_ack_never_offers_a_command_for_replay(self):
        for status in (200, 409):
            token = self.grants.prepare({"subject": "a"*64, "mode": "world",
                                         "actions": ["爬树"], "dispatch": "b"*64})["token"]
            with patch("speech.dispatch.http.client.HTTPConnection") as http, self.connect() as ws:
                reply = http.return_value.getresponse.return_value
                reply.status, reply.read.return_value = status, b'{"ok":true}'
                self.start(ws, token)
                ws.send(PCM)
                http.assert_not_called()
                finish(ws)
                response = receive(ws)
                if status == 200:
                    self.assertEqual(response, {"type": "final", "transcript": "我想爬上那棵老树",
                                                "command": "", "submitted": "爬树"})
                else:
                    self.assertEqual(response, {"type": "error", "status": 409})
                http.assert_called_once_with("127.0.0.1", 4001, timeout=2)
                http.return_value.request.assert_called_once()
                method, path, body, headers = http.return_value.request.call_args.args
                self.assertEqual((method, path), ("POST", "/mini/speech-action"))
                self.assertEqual(json.loads(body), {"command": "爬树"})
                self.assertEqual(headers["Authorization"], "Bearer " + "b"*64)
                self.assertNotIn("b"*64, str(response))

    def test_glasses_conversation_has_no_action_or_room_delivery(self):
        self.asr.side_effect = lambda *args: recognize(*args) and "你好"
        self.match.return_value = "旁白：海风也在向你问好。#wave"
        token = self.grants.prepare({"subject": "a"*64, "mode": "world",
                                     "actions": ["爬树"], "dispatch": "b"*64})["token"]
        with patch("speech.dispatch.http.client.HTTPConnection") as http, self.connect() as ws:
            self.start(ws, token)
            ws.send(PCM)
            self.match.assert_not_called()
            finish(ws)
            self.assertEqual(receive(ws), {"type": "final", "transcript": "你好", "command": "",
                                           "narration": "海风也在向你问好。", "reaction": "wave"})
            self.match.assert_called_once_with("你好", ["爬树"], storytelling=True, conversation=True)
            http.assert_not_called()

    def test_narration_does_not_dispatch(self):
        line = "连海鸥都听愣了。"
        self.match.return_value = "旁白：" + line + "#laugh"
        token = self.grants.prepare({"subject": "a"*64, "mode": "world",
                                     "actions": ["爬树"], "dispatch": "b"*64})["token"]
        with patch("speech.dispatch.http.client.HTTPConnection") as http, self.connect() as ws:
            self.start(ws, token)
            ws.send(PCM)
            finish(ws)
            self.assertEqual(receive(ws), {"type": "final", "transcript": "我想爬上那棵老树",
                                           "command": "", "narration": line, "reaction": "laugh"})
            http.assert_not_called()

    def test_no_client_selected_actions_or_other_start_fields(self):
        token = self.ticket()
        for message in [PCM, "[]", "bad", '{"type":"start","token":"","token":""}',
                        json.dumps({"type": "start", "token": token, "actions": ["恶意指令"]})]:
            with self.connect() as ws:
                ws.send(message)
                self.assertEqual(receive(ws), {"type": "error", "status": 400})
        self.assertEqual(self.grants.used, 0)
        self.asr.assert_not_called()

    def test_shared_capacity_replay_and_control_has_no_classifier(self):
        token = self.ticket("control")
        other = self.ticket(subject="b")
        third = self.ticket(subject="c")
        with self.connect() as ws:
            self.start(ws, token)
            with self.assertRaises(server.Reject):
                self.grants.consume("Bearer " + token)
            with self.assertRaises(server.Reject):
                self.ticket()
            active = self.grants.consume("Bearer " + other)
            with self.connect() as busy:
                self.start(busy, third, 429)
            self.grants.finish(active)
            ws.send(PCM)
            finish(ws)
            self.assertEqual(receive(ws), {"type": "final", "transcript": "我想爬上那棵老树",
                                           "command": ""})
        with self.connect() as replay:
            self.start(replay, token, 401)
        self.assertEqual(self.grants.used, 2)
        self.match.assert_not_called()

    def test_truncation_format_and_duration(self):
        for messages, status in [
            ([b""], 415), ([b"!"], 415), ([b"\0\0", '{"type":"end","bytes":2}'], 422),
            ([PCM, '{"type":"end","bytes":1}'], 400),
            ([PCM, '{"type":"end","bytes":3072.0}'], 400),
            ([PCM, '{"type":"end","bytes":3072,"actions":[]}'], 400),
            ([PCM, '{"type":"start","token":""}'], 400),
            ([bytes(32000)] * 90 + [bytes(8002)], 413),
        ]:
            with self.connect() as ws:
                self.start(ws)
                for data in messages:
                    ws.send(data)
                self.assertEqual(receive(ws), {"type": "error", "status": status})
            self.idle()
        self.match.assert_not_called()

    def test_message_limit_and_exact_total_limit(self):
        with self.connect() as ws:
            self.start(ws)
            ws.send(bytes(stream.FRAME_LIMIT + 2))
            with self.assertRaises(ConnectionClosed):
                ws.recv(timeout=2)
            self.assertEqual(ws.close_code, 1009)
        self.idle()
        with self.connect() as ws:
            self.start(ws)
            for _ in range(90):
                ws.send(bytes(32000))
            ws.send(bytes(8000))
            finish(ws, 2_888_000)
            self.assertEqual(receive(ws)["type"], "final")

    def test_silent_pcm_keeps_proxy_alive_without_repeating_or_erasing_captions(self):
        # One second per PCM message on a deterministic clock. At second 25
        # the recognizer emits a partial and then goes quiet again.
        now = 0
        beats = []
        ws = Mock(state=stream.State.OPEN)
        ws.ping.side_effect = lambda: beats.append(now)

        def receive_frame(timeout):
            nonlocal now
            now += 1
            if now == 25:
                turn.partial("爬")
            if now <= 90:
                return bytes(32000)
            if now == 91:
                return '{"type":"end","bytes":2880000}'
            turn.done.set()
            raise TimeoutError

        ws.recv.side_effect = receive_frame
        with patch.object(stream, "monotonic", lambda: now):
            turn = stream.Turn(ws)
            turn.result = {"type": "error", "status": 422}
            turn.relay(Mock(dispatch=None))
        self.assertEqual(beats, [20, 45, 65, 85])
        self.assertEqual([json.loads(c.args[0]) for c in ws.send.call_args_list], [
            {"type": "partial", "transcript": "爬"},
            {"type": "error", "status": 422},
        ])
        self.assertEqual(turn.deadline, 91 + 25)
        self.assertEqual((stream.IDLE, stream.RECORD), (5, 95))

    def test_close_wakes_reader_without_releasing_ticket_early(self):
        waiting = threading.Event()
        canceled = threading.Event()

        def wait(read, cancelled, partial):
            waiting.set()
            if read(10) is None and cancelled():
                canceled.set()
            raise RuntimeError("cancelled")

        self.asr.side_effect = wait
        with self.connect() as ws:
            self.start(ws)
            self.assertTrue(waiting.wait(1))
        self.assertTrue(canceled.wait(1))
        self.idle()
        self.match.assert_not_called()

    def test_duplicate_end_data_after_end_and_deadlines(self):
        def stall(read, cancelled, partial):
            recognize(read, cancelled, partial)
            while not cancelled():
                time.sleep(.005)
            return "爬树"

        self.asr.side_effect = stall
        for extra in (PCM, '{"type":"end","bytes":3072}'):
            with self.connect() as ws:
                self.start(ws)
                ws.send(PCM)
                finish(ws)
                ws.send(extra)
                self.assertEqual(receive(ws), {"type": "error", "status": 400})
            self.idle()
        for name in ("IDLE", "RECORD", "RESULT"):
            with patch.object(stream, name, .15), self.connect() as ws:
                self.start(ws)
                if name == "RESULT":
                    ws.send(PCM)
                    finish(ws)
                self.assertEqual(receive(ws), {"type": "error", "status": 408})
            self.idle()
        self.match.assert_not_called()

    def test_early_or_ambiguous_transcripts_never_return_commands(self):
        for text in ("爬树", "", ValueError("mixed turns")):
            returned = threading.Event()

            def premature(read, cancelled, partial):
                read(1)
                returned.set()
                if isinstance(text, Exception):
                    raise text
                return text

            self.asr.side_effect = premature
            with self.connect() as ws:
                self.start(ws)
                ws.send(PCM)
                self.assertTrue(returned.wait(1))
                with self.assertRaises(TimeoutError):
                    ws.recv(timeout=.1)
                with self.assertRaises(server.Reject) as busy:
                    self.ticket()
                self.assertEqual(busy.exception.code, 429)
                ws.send(PCM)
                finish(ws, 2 * len(PCM))
                self.assertEqual(receive(ws), {"type": "error", "status": 422})
            self.idle()
        self.match.assert_not_called()

    def test_early_rejection_still_checks_end_size_timeout_and_cancellation(self):
        self.asr.side_effect = lambda read, cancelled, partial: ""
        for reason in ("bytes", "idle", "close"):
            with patch.object(stream, "IDLE", .25), self.connect() as ws:
                self.start(ws)
                ws.send(PCM)
                with self.assertRaises(TimeoutError):
                    ws.recv(timeout=.08)
                if reason == "bytes":
                    finish(ws, len(PCM) + 2)
                    self.assertEqual(receive(ws), {"type": "error", "status": 400})
                elif reason == "idle":
                    self.assertEqual(receive(ws), {"type": "error", "status": 408})
                else:
                    ws.close()
            self.idle()
        self.match.assert_not_called()

    def test_upstream_failure_backoff_has_no_private_details(self):
        self.asr.side_effect = TimeoutError("private")
        with self.connect() as ws:
            self.start(ws)
            self.assertEqual(receive(ws), {"type": "error", "status": 503})
        self.assertGreater(self.grants.retry, time.monotonic())
        self.match.assert_not_called()

    def test_busy_rtc_cleanup_does_not_disable_speech(self):
        self.asr.side_effect = stream.Busy()
        with self.connect() as ws:
            self.start(ws)
            self.assertEqual(receive(ws), {"type": "error", "status": 429})
        self.idle()
        self.match.assert_not_called()
        self.asr.side_effect = recognize
        with self.connect() as ws:
            self.start(ws)
            ws.send(PCM)
            finish(ws)
            self.assertEqual(receive(ws)["type"], "final")
