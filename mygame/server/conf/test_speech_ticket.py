"""Isolated Portal speech tests. No devices, accounts, RTC or live HTTP."""

import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock, patch

from twisted.internet.defer import Deferred, maybeDeferred
from twisted.internet.task import Clock

from server.conf import mini_portal as portal


SUBJECT = "a1" * 32
DEVICE = "b2" * 32
TICKET = "c3" * 32


class TestSpeechTicket(TestCase):
    def setUp(self):
        self.clock = Clock()
        self.enterContext(patch.object(portal, "reactor", self.clock))
        self.enterContext(patch.object(portal, "monotonic", self.clock.seconds))
        self.env = self.enterContext(patch.object(portal, "environ", {"STORM_SPEECH": "1"}))
        self.worker = self.enterContext(patch.object(portal.threads, "deferToThread", side_effect=maybeDeferred))
        self.issuer = self.enterContext(patch.object(portal, "verify_glasses", return_value=SUBJECT))
        self.http = self.enterContext(patch.object(portal.http.client, "HTTPConnection"))
        self.client = self.http.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = json.dumps({"token": TICKET}).encode()
        self.resource = portal.MiniResource(Mock())
        self.eye = self.glasses()
        self.worker.reset_mock()

    def post(self, route, token, data):
        req = Mock(finished=False, _disconnected=False, postpath=[route.encode()],
                   content=BytesIO(json.dumps(data).encode()), notifyFinish=Mock(return_value=Deferred()))
        req.getHeader.side_effect = {"authorization": "Bearer " + token, "x-forwarded-for": "127.0.0.1"}.get
        self.resource.render_POST(req)
        return req

    def glasses(self):
        login = self.post("glasses", DEVICE, {})
        eye = self.resource.handler.connect.call_args.args[0]
        eye.logged_in = True
        eye.send_mini_ready()
        self.assertEqual(self.check(login, 200), {"token": eye.token})
        return eye

    def ticket(self, mode="control", eye=None):
        return self.post("speech", (eye or self.eye).token, {"mode": mode})

    def check(self, request, status):
        request.setResponseCode.assert_called_once_with(status)
        request.finish.assert_called_once()
        payload = json.loads(request.write.call_args.args[0])
        if status != 200:
            self.assertEqual(payload, {"error": {"status": status}})
        return payload

    def test_verified_identity_and_latest_menu_only_no_device_or_play_credential(self):
        self.issuer.assert_called_once_with("Bearer " + DEVICE)
        self.assertEqual(self.eye.suid, SUBJECT)
        self.check(self.ticket("world"), 409)
        self.eye.send_glasses_room('{"actions":["爬树"]}')
        self.eye.send_text("旅人说“去客栈”")
        self.eye.send_glasses_room('{"actions":["读 木牌","看 古井"],"name":"旅人","place":"海崖","players":["同伴"]}')
        self.check(self.post("poll", self.eye.token, {"after": 0}), 200)
        for mode, actions in (("world", ["读 木牌", "看 古井"]), ("control", [])):
            self.http.reset_mock()
            self.assertEqual(self.check(self.ticket(mode), 200), {"token": TICKET})
            self.http.assert_called_once_with("127.0.0.1", 4175, timeout=1.5)
            args, kwargs = self.client.request.call_args
            self.assertEqual(args, ("POST", "/prepare"))
            self.assertEqual(kwargs["headers"], {"Content-Type": "application/json"})
            self.assertEqual(json.loads(kwargs["body"]), {"subject": SUBJECT, "mode": mode, "actions": actions})
            self.client.close.assert_called_once()
        self.resource.handler.data_in.assert_not_called()
        self.assertNotIn(TICKET, str(self.eye.messages))

    def test_disabled_invalid_or_unverified_requests_cannot_call_service(self):
        self.env.clear()
        self.check(self.ticket(), 503)
        self.env["STORM_SPEECH"] = "1"
        for data in ({}, {"mode": ["control"]}, {"mode": "other"},
                     {"mode": "control", "actions": ["爬树"]}, {"mode": "control", "subject": SUBJECT}):
            self.check(self.post("speech", self.eye.token, data), 400)
        self.check(self.post("speech", "invalid", {"mode": "control"}), 401)
        self.check(self.post("speech", DEVICE, {"mode": "control"}), 409)
        self.eye.suid = "bad"
        self.check(self.ticket(), 409)
        self.eye.suid = SUBJECT
        self.eye.logged_in = False
        self.check(self.ticket(), 409)
        self.post("glasses", DEVICE, {})
        pending = self.resource.handler.connect.call_args.args[0]
        pending.logged_in = True
        self.check(self.ticket(eye=pending), 409)
        with patch.object(portal, "verify_mini", return_value=SUBJECT):
            self.post("login", DEVICE, {})
        mini = self.resource.handler.connect.call_args.args[0]
        mini.logged_in = True
        mini.send_mini_ready()
        self.check(self.ticket(eye=mini), 403)
        self.http.assert_not_called()

    def test_darkness_keeps_private_actions_but_invalid_packets_clear_prior_menu(self):
        self.eye.send_glasses_room('{"players":null,"voiceRoom":null,"actions":["摸索"]}')
        self.check(self.ticket("world"), 200)
        self.assertEqual(json.loads(self.client.request.call_args.kwargs["body"])["actions"], ["摸索"])
        for packet in ("{", "{}", '{"actions":[2]}', '{"actions":["说 你好"]}', '{"actions":["掌柜 今晚有房吗"]}'):
            self.eye.send_glasses_room('{"actions":["北边小路"]}')
            self.eye.send_glasses_room(packet)
            self.check(self.ticket("world"), 409)
        self.http.assert_called_once()

    def test_unavailable_or_malformed_service_never_exposes_response_or_breaks_play(self):
        for status, body, expected in ((429, b"", 429), (302, b"", 503), (503, b"", 503),
                                       (200, b"{", 503), (200, b" " * 512 + b"{}", 503),
                                       (200, b'{"token":123}', 503), (200, b'{"token":"abc"}', 503),
                                       (200, json.dumps({"token": TICKET.upper()}).encode(), 503)):
            self.response.status = status
            self.response.read.return_value = body
            self.check(self.ticket(), expected)
        self.client.request.side_effect = TimeoutError
        self.check(self.ticket(), 503)
        self.assertEqual(self.http.call_count, self.client.close.call_count)
        self.assertFalse(self.resource.speech_workers)
        self.check(self.post("send", self.eye.token, {"text": "看"}), 200)

    def test_one_in_flight_per_player_and_global_slots_held_until_workers_finish(self):
        eyes = [self.eye] + [self.glasses() for _ in range(portal.SPEECH_WORKERS)]
        pending = [Deferred() for _ in eyes]
        self.worker.side_effect = iter(pending)
        requests = [self.ticket(eye=eye) for eye in eyes[:-1]]
        self.check(self.ticket(eye=eyes[-1]), 429)
        self.clock.advance(portal.SPEECH_DEADLINE)
        self.check(self.ticket(eye=eyes[-1]), 429)
        for job, request in zip(pending, requests):
            job.callback(TICKET)
            self.check(request, 503)
        active = self.ticket()
        self.check(self.ticket(), 429)
        pending[-1].callback(TICKET)
        self.check(active, 200)
        self.assertFalse(self.resource.speech_workers)

    def test_discard_late_tickets_on_room_change_client_abort_or_session_close(self):
        changed, aborted, closed = Deferred(), Deferred(), Deferred()
        self.worker.side_effect = iter((changed, aborted, closed))
        self.eye.send_glasses_room('{"actions":["东","西"]}')
        request = self.ticket("world")
        self.eye.send_glasses_room('{"actions":["爬树"]}')
        changed.callback(TICKET)
        self.check(request, 409)
        request = self.ticket()
        request.notifyFinish.return_value.errback(ConnectionError())
        aborted.callback(TICKET)
        request.write.assert_not_called()
        request = self.ticket()
        self.check(self.post("close", self.eye.token, {}), 200)
        closed.callback(TICKET)
        self.check(request, 409)
        self.assertFalse(self.resource.speech_workers)
        self.assertFalse(self.clock.getDelayedCalls())
        self.check(self.ticket(), 409)

    def test_expiry_and_revocation_during_preparation_do_not_issue_tickets(self):
        changed, expired = Deferred(), Deferred()
        self.worker.side_effect = iter((changed, expired))
        request = self.ticket()
        self.eye.suid = "d" * 64
        changed.callback(TICKET)
        self.check(request, 409)
        self.eye.started = self.clock.seconds() - 3599
        request = self.ticket()
        self.clock.advance(1)
        expired.callback(TICKET)
        self.check(request, 409)
        self.check(self.ticket(), 409)
        self.assertNotIn(self.eye.token, self.resource.active)

    def test_speech_rate_limit_is_independent_of_gameplay(self):
        for _ in range(12):
            self.check(self.ticket(), 200)
        self.check(self.ticket(), 429)
        self.check(self.post("send", self.eye.token, {"text": "看"}), 200)
        self.clock.advance(30)
        self.check(self.ticket(), 200)
