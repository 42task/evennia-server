"""Offline device guest and verified glasses boundary tests."""

from copy import deepcopy
from io import BytesIO
import json
from unittest import TestCase
from unittest.mock import Mock, patch

from twisted.internet.defer import Deferred, maybeDeferred
from twisted.internet.task import Clock

from server.conf import mini_portal as portal
from server.conf.mini_identity import device_digest


DEVICE = {"agentDeviceId": "private-device"}
TRAVELER = {"name": "沈听潮", "avatar": "plume", "identity": "引航员", "color": "月白"}
ROKID = {"gameId": "storm-coast", "sessionKind": "rokid", "rokidVerified": True,
         "user": {"id": "rk_" + "a1" * 32}}
BOUND = {"gameId": "storm-coast", "sessionKind": "device", "signed": True,
         "deviceBound": True, "user": {"id": "323", "phoneVerified": True}}
BEARER = "bd" * 32
TICKET = "cf" * 32


class TestGuest(TestCase):
    def setUp(self):
        self.clock = Clock()
        self.enterContext(patch.object(portal, "reactor", self.clock))
        self.enterContext(patch.object(portal, "monotonic", self.clock.seconds))
        self.wall = self.enterContext(patch.object(portal, "time", return_value=86400))
        self.enterContext(patch.object(portal, "environ", {"STORM_SPEECH": "1"}))
        self.worker = self.enterContext(patch.object(portal.threads, "deferToThread", side_effect=maybeDeferred))
        self.https = self.enterContext(patch("server.conf.mini_identity.http.client.HTTPSConnection"))
        self.prepare = self.enterContext(patch.object(portal, "_prepare_speech", return_value=TICKET))
        self.resource = portal.MiniResource(Mock())

    def post(self, route, data, token=None, ip="127.0.0.1"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        req = Mock(finished=False, _disconnected=False, postpath=[route.encode()],
                   content=BytesIO(body), notifyFinish=Mock(return_value=Deferred()))
        headers = {"x-forwarded-for": ip}
        if token is not None:
            headers["authorization"] = "Bearer " + token
        req.getHeader.side_effect = headers.get
        self.resource.render_POST(req)
        return req

    def check(self, req, code):
        req.setResponseCode.assert_called_once_with(code)
        req.finish.assert_called_once()
        value = json.loads(req.write.call_args.args[0])
        if code != 200:
            self.assertEqual(value, {"error": {"status": code}})
        return value

    def login(self, route="guest", data=DEVICE, token=None, ip="127.0.0.1"):
        req = self.post(route, data, token, ip)
        req.finish.assert_not_called()
        session = self.resource.handler.connect.call_args.args[0]
        self.assertEqual(session.protocol_key, "rokid-glasses")
        synced = deepcopy(session.get_sync_data())
        session.logged_in = True
        session.send_mini_ready()
        packet = self.check(req, 200)
        self.assertNotIn("identity", session.server_data)
        self.assertNotIn("traveler", session.server_data)
        self.assertEqual(packet["token"], session.token)
        self.assertIsNone(session._guest_token)
        return session, packet, synced

    def test_device_identifier_is_not_a_recovery_credential(self):
        session, packet, synced = self.login(data={**DEVICE, **TRAVELER})
        self.assertEqual(set(packet), {"deviceToken", "token"})
        token = packet["deviceToken"]
        self.assertRegex(token, "^[0-9a-f]{64}$")
        self.assertNotEqual(token, session.token)
        self.assertRegex(session.suid, "^[0-9a-f]{64}$")
        device = device_digest(DEVICE["agentDeviceId"])
        self.assertNotEqual(session.suid, device)
        self.assertEqual(synced["server_data"], {
            "identity": {"kind": "guest", "device": device, "account": ""},
            "traveler": TRAVELER,
        })
        for private in (DEVICE["agentDeviceId"], token, session.token):
            self.assertNotIn(private, json.dumps(synced))
        self.check(self.post("send", {"text": "看"}, token), 409)
        self.check(self.post("guest", DEVICE, session.token), 401)
        self.check(self.post("guest", {"agentDeviceId": "other"}, token), 401)
        self.check(self.post("guest", DEVICE, token[:-1] + ("0" if token[-1] != "0" else "1")), 401)
        self.check(self.post("guest", DEVICE, "wrong"), 401)
        session.close()
        resumed, reply, _ = self.login(token=token)
        self.assertEqual(reply["deviceToken"], token)
        self.assertEqual(resumed.suid, session.suid)
        self.assertNotEqual(resumed.token, session.token)
        other, other_reply, _ = self.login()
        self.assertNotEqual(other.suid, resumed.suid)
        self.assertNotEqual(other_reply["deviceToken"], token)
        self.clock.advance(46)
        self.https.assert_not_called()
        self.worker.assert_not_called()

    def test_device_claims_and_extra_fields_fail_before_verification(self):
        for value in (None, 7, {}, "", "a b", "a\n", "a\u200d", "\ud800", "a" * 256, "🌐" * 128):
            with self.subTest(value=value):
                self.check(self.post("guest", {"agentDeviceId": value}), 400)
                self.check(self.post("glasses", {"agentDeviceId": value}, BEARER), 400)
        for data in ({}, [], {**DEVICE, "subject": BEARER}, {**DEVICE, "deviceToken": BEARER},
                     {**DEVICE, "kind": "rokid"}, b'{"agentDeviceId":"a","agentDeviceId":"b"}'):
            self.check(self.post("guest", data), 400)
        self.check(self.post("guest", {**DEVICE, "name": "沈听潮"}), 422)
        self.check(self.post("glasses", {**DEVICE, "account": BEARER}, BEARER), 400)
        self.check(self.post("login", DEVICE, BEARER), 400)
        for route in ("login", "glasses", "send", "poll", "close"):
            self.check(self.post(route, DEVICE), 401)
        self.worker.assert_not_called()
        self.resource.handler.connect.assert_not_called()

    def test_same_hardware_does_not_merge_verified_or_guest_accounts(self):
        guest, _, _ = self.login()
        subjects = {guest.suid}
        for profile in (ROKID, BOUND):
            response = self.https.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(profile).encode()
            eye, reply, synced = self.login("glasses", {**DEVICE, **TRAVELER}, BEARER)
            self.assertEqual(reply, {"token": eye.token})
            self.assertEqual(synced["server_data"]["identity"], {
                "kind": profile["sessionKind"], "device": device_digest(DEVICE["agentDeviceId"]),
                "account": eye.suid,
            })
            self.assertEqual(synced["server_data"]["traveler"], TRAVELER)
            for private in (BEARER, eye.token, DEVICE["agentDeviceId"]):
                self.assertNotIn(private, json.dumps(synced))
            legacy, _, old = self.login("glasses", TRAVELER, BEARER)
            self.assertEqual(eye.suid, legacy.suid)
            self.assertEqual(old["server_data"], {"traveler": TRAVELER})
            subjects.add(eye.suid)
            eye.close()
            legacy.close()
        self.assertEqual(len(subjects), 3)
        response.status = 403
        self.check(self.post("glasses", DEVICE, BEARER), 401)

    def test_guest_private_speech_and_gameplay_but_no_voice_room_or_paid_npc(self):
        eye, _, _ = self.login()
        room = "sc_" + "a" * 32
        eye.send_glasses_room(json.dumps({"actions": ["爬树"], "players": [], "voiceRoom": room}))
        self.check(self.post("voice", {"roomKey": room}, eye.token), 403)
        self.check(self.post("send", {"text": " 掌柜 今晚有房吗 "}, eye.token), 403)
        self.resource.handler.data_in.assert_not_called()
        self.check(self.post("send", {"text": "爬树"}, eye.token), 200)
        self.resource.handler.data_in.assert_called_once_with(eye, text="爬树")
        self.assertEqual(self.check(self.post("speech", {"mode": "world"}, eye.token), 200),
                         {"token": TICKET})
        self.prepare.assert_called_once_with(eye.suid, "world", ("爬树",))

    def test_guest_speech_limits_do_not_exhaust_verified_workers_or_reopen_sessions(self):
        eye, _, _ = self.login()
        other, _, _ = self.login()
        self.enterContext(patch.object(portal, "verify_glasses", return_value="b" * 64))
        verified, _, _ = self.login("glasses", {}, BEARER)

        def speech(session):
            return self.post("speech", {"mode": "control"}, session.token)

        for _ in range(8):
            self.check(speech(eye), 200)
        self.check(speech(other), 429)
        self.check(speech(verified), 200)
        self.clock.advance(61)
        self.resource.guest_speech.used = 59
        pending = Deferred()
        self.prepare.side_effect = [pending, TICKET, TICKET]
        request = speech(eye)
        self.check(speech(other), 429)
        self.check(speech(verified), 200)
        eye.close()
        self.check(request, 409)
        pending.callback(TICKET)
        self.check(speech(other), 429)
        self.check(speech(verified), 200)
        self.assertFalse(self.resource.speech_workers)

    def test_new_guest_rate_and_capacity_are_separate_from_resume(self):
        eye, packet, _ = self.login()
        eye.close()
        for _ in range(2):
            self.login()
        self.check(self.post("guest", DEVICE), 429)
        self.resource.guest_creations.used = 100
        self.check(self.post("guest", DEVICE, ip="127.0.0.2"), 429)
        self.login(token=packet["deviceToken"])
        self.clock.advance(61)
        self.wall.return_value += 86400
        self.login()
        self.assertEqual(self.resource.guest_creations.used, 1)
        for _ in range(4):
            self.login(token=packet["deviceToken"])
        self.check(self.post("guest", DEVICE, packet["deviceToken"]), 429)
        for _ in range(4):
            self.login(token=packet["deviceToken"], ip="127.0.0.2")
        self.check(self.post("guest", DEVICE, packet["deviceToken"], ip="127.0.0.3"), 429)

    def test_pending_guests_are_limited_and_cleaned_up(self):
        requests = [self.post("guest", DEVICE) for _ in range(3)]
        sessions = list(self.resource.active.values())
        self.check(self.post("guest", DEVICE, ip="127.0.0.2"), 429)
        self.clock.advance(11)
        for req, session in zip(requests, sessions, strict=True):
            self.check(req, 503)
            self.assertIsNone(session._guest_token)
        self.assertFalse(self.resource.active)
