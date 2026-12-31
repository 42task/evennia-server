"""Network-free checks of the mini protocol's account and message boundaries."""

from base64 import urlsafe_b64decode
from copy import deepcopy
from hashlib import sha256
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase
from django.utils.crypto import salted_hmac
from twisted.internet.defer import Deferred, fail, maybeDeferred, succeed
from twisted.internet.task import Clock

from server.conf.mini_identity import LoginError, verify_glasses, verify_mini
from server.conf.mini_portal import MiniResource, MiniSession
from server.conf.room_voice import issue_voice
from server.conf.serversession import ServerSession


VOICE_ROOM = "sc_" + "c" * 32
VOICE_ENV = {
    "ROKID_VOICE_ROOM": "1",
    "AGORA_APP_ID": "a" * 32, "AGORA_APP_CERTIFICATE": "b" * 32,
    "AGORA_WHIP_BASE_URL": "https://ap-webrtc-whip.ap.sd-rtn.com",
}
ROKID_PROFILE = {
    "gameId": "storm-coast", "sessionKind": "rokid", "rokidVerified": True,
    "user": {"id": "rk_" + "a1" * 32},
}
TRAVELER = {"name": "沈听潮", "avatar": "plume", "identity": "引航员", "color": "月白"}


def issuer_reply(data):
    return Mock(status=data if type(data) is int else 200,
                read=lambda _: json.dumps(data).encode())


class TestWhip(SimpleTestCase):
    def test_legacy_credentials_alone_never_enable_the_voice_room(self):
        legacy = {key: value for key, value in VOICE_ENV.items() if key.startswith("AGORA_")}
        for opt_in in (None, "", "0", "true", "yes", " 1"):
            env = legacy if opt_in is None else {**legacy, "ROKID_VOICE_ROOM": opt_in}
            with self.subTest(opt_in=opt_in), patch("server.conf.room_voice.environ", env):
                self.assertIsNone(issue_voice(VOICE_ROOM, 12))

    @patch("server.conf.room_voice.environ", VOICE_ENV)
    @patch("server.conf.room_voice.time", lambda: 1700000000.567)
    def test_duplex_jwt_matches_yodaos_example(self):
        result = issue_voice(VOICE_ROOM, 87654321)
        token = result["token"]
        # SHA-256 of the reference createWhipToken() result for these public
        # fixtures, now=1700000000567, lifetime=120. No audio service is called.
        self.assertEqual(sha256(token.encode()).hexdigest(),
                         "54875e426c7e426b658cb76d9d2a93567dbac09dd76185202f15e42643db2fca")
        payload = json.loads(urlsafe_b64decode(token.split(".")[1] + "=="))
        self.assertEqual(payload, {
            "version": "1.0", "appID": "a" * 32, "streamID": VOICE_ROOM, "uid": "87654321",
            "exp": 1700000120, "action": "pub", "enableSubAuth": True,
        })
        self.assertEqual(result["ttl"], 120)
        self.assertEqual(result["uid"], 87654321)
        self.assertEqual(result["baseURL"], VOICE_ENV["AGORA_WHIP_BASE_URL"])

    def test_require_trusted_whip_origin_and_valid_settings(self):
        origin = VOICE_ENV["AGORA_WHIP_BASE_URL"]
        for invalid in ("", "http://ap-webrtc-whip.ap.sd-rtn.com", origin + "/extra", origin + ":8080",
                        origin + "?x", origin + "#x", origin + ".example.net", origin + "@example.net",
                        "https://example.sd-rtn.com", "https://xx-webrtc-whip.ap.sd-rtn.com"):
            with patch("server.conf.room_voice.environ", {**VOICE_ENV, "AGORA_WHIP_BASE_URL": invalid}):
                self.assertIsNone(issue_voice(VOICE_ROOM, 12))
        for setting in VOICE_ENV:
            with patch("server.conf.room_voice.environ", {**VOICE_ENV, setting: "invalid"}):
                self.assertIsNone(issue_voice(VOICE_ROOM, 12))
        for invalid in (True, "12", 0, 4294967295):
            with self.assertRaises(ValueError):
                issue_voice(VOICE_ROOM, invalid)


class TestIdentity(SimpleTestCase):
    def test_require_both_mini_session_and_verified_phone(self):
        def profile(uid, verified):
            return {"user": {"id": uid, "phoneVerified": verified}}

        bind = {"items": []}
        good = profile("123", True)
        header = "Bearer " + "a" * 64
        with patch("server.conf.mini_identity.http.client.HTTPSConnection") as https:
            client = https.return_value

            def check(*rows):
                client.getresponse.side_effect = list(map(issuer_reply, rows))
                return verify_mini(header)

            subject = check(bind, good)
            https.assert_called_once_with("g.4mr.cn", timeout=4)
            self.assertEqual([call.args[1] for call in client.request.call_args_list],
                             ["/api/v1/me/bindings", "/api/v1/me"])
            self.assertTrue(all(c.kwargs["headers"] == {"Authorization": header}
                                for c in client.request.call_args_list))
            self.assertRegex(subject, "^[0-9a-f]{64}$")
            self.assertEqual(subject, check(bind, good))
            self.assertNotEqual(subject, check(bind, profile("124", True)))
            for status, rows in (
                (401, (401,)), (401, (bind, 401)), (429, (429,)), (503, (302,)),
                (503, ({"items": None},)), (403, (bind, profile("123", "true"))),
                (403, (bind, profile("123", False))), (503, (bind, profile("", True))),
            ):
                with self.assertRaises(LoginError) as error:
                    check(*rows)
                self.assertEqual(error.exception.status, status)

    @patch("server.conf.mini_identity.http.client.HTTPSConnection")
    def test_glasses_require_positive_scoped_device_claims_and_share_mini_subject(self, https):
        user = {"id": "11", "phoneVerified": True}
        device = {"sessionKind": "device", "gameId": "storm-coast",
                  "deviceBound": True, "signed": True, "user": user}
        auth = "Bearer " + "1" * 64
        client = https.return_value

        client.getresponse.return_value = issuer_reply(device)
        subject = verify_glasses(auth)
        self.assertEqual(subject, salted_hmac("g.4mr.cn:mini:v1", "11", algorithm="sha256").hexdigest())
        https.assert_called_once_with("g.4mr.cn", timeout=4)
        client.request.assert_called_once_with("GET", "/api/v1/games/storm-coast/me",
                                               headers={"Authorization": auth})
        client.close.assert_called_once()
        client.getresponse.side_effect = [issuer_reply({"items": []}), issuer_reply({"user": user})]
        self.assertEqual(subject, verify_mini("Bearer " + "a" * 64))
        client.getresponse.side_effect = None
        client.getresponse.return_value = issuer_reply({**device, "rokidBound": True, "bound": True})
        self.assertEqual(verify_glasses(auth), subject)

        for status, invalid in (
            (401, 401), (401, 403), (429, 429), (503, 302),
            (403, {"user": user, "deviceBound": True}),
            (403, {**device, "sessionKind": "mini"}),
            (403, {**device, "rokidVerified": True}),
            (403, {**device, "user": {**user, "rokidVerified": True}}),
            (403, {**device, "gameId": "pocket-gb"}),
            (403, {**device, "signed": 1}), (403, {**device, "deviceBound": "true"}),
            (403, {**device, "user": {**user, "phoneVerified": 1}}),
            (503, {**device, "user": {**user, "id": "011"}}),
            (503, {**device, "user": {**user, "id": 11}}),
            (503, {**device, "padding": " " * 65536}),
        ):
            client.getresponse.return_value = issuer_reply(invalid)
            with self.assertRaises(LoginError) as error:
                verify_glasses(auth)
            self.assertEqual(error.exception.status, status)

    @patch("server.conf.mini_identity.http.client.HTTPSConnection")
    def test_standalone_rokid_uses_only_issuer_verified_id_and_separate_namespace(self, https):
        client = https.return_value
        client.getresponse.return_value = issuer_reply(ROKID_PROFILE)
        auth = "Bearer " + "1" * 64
        subject = verify_glasses(auth)
        https.assert_called_once_with("g.4mr.cn", timeout=4)
        client.request.assert_called_once_with("GET", "/api/v1/games/storm-coast/me",
                                               headers={"Authorization": auth})
        client.close.assert_called_once()
        self.assertEqual(subject, salted_hmac(
            "g.4mr.cn:storm-coast:rokid:v1", ROKID_PROFILE["user"]["id"], algorithm="sha256"
        ).hexdigest())
        self.assertEqual(verify_glasses("Bearer " + "2" * 64), subject)
        other = {**ROKID_PROFILE, "user": {"id": "rk_" + "b" * 64}}
        client.getresponse.return_value = issuer_reply(other)
        self.assertNotEqual(verify_glasses(auth), subject)
        client.getresponse.side_effect = [issuer_reply({"items": []}), issuer_reply(ROKID_PROFILE)]
        with self.assertRaises(LoginError) as error:
            verify_mini(auth)
        self.assertEqual(error.exception.status, 403)

    @patch("server.conf.mini_identity.http.client.HTTPSConnection")
    def test_reject_unverified_mixed_or_malformed_rokid_profile(self, https):
        invalid = [
            {**ROKID_PROFILE, "gameId": "other"},
            {**ROKID_PROFILE, "sessionKind": "device"},
            {**ROKID_PROFILE, "sessionKind": "mini"},
            {**ROKID_PROFILE, "user": None}, {**ROKID_PROFILE, "user": []},
            {**ROKID_PROFILE, "user": {}},
        ]
        invalid.extend({k: v for k, v in ROKID_PROFILE.items() if k != field}
                       for field in ROKID_PROFILE)
        invalid.extend({**ROKID_PROFILE, "rokidVerified": value}
                       for value in (False, 1, "true", None))
        invalid.extend({**ROKID_PROFILE, "user": {"id": uid}}
                       for uid in (11, "11", None, "a" * 64, "rk_" + "A" * 64,
                                   "rk_" + "a" * 63, "rk_" + "a" * 65, "rk_" + "a" * 64 + "\n"))
        for field in ("signed", "deviceBound", "rokidBound", "phoneVerified"):
            invalid.append({**ROKID_PROFILE, field: True})
            invalid.append({**ROKID_PROFILE, "user": {**ROKID_PROFILE["user"], field: False}})
        for profile in invalid:
            with self.subTest(profile=profile):
                https.return_value.getresponse.return_value = issuer_reply(profile)
                with self.assertRaises(LoginError) as error:
                    verify_glasses("Bearer " + "1" * 64)
                self.assertEqual(error.exception.status, 403)


def request():
    return Mock(finished=False, _disconnected=False, notifyFinish=Mock(return_value=Deferred()))


class TestSession(SimpleTestCase):
    def setUp(self):
        self.clock = Clock()
        self.enterContext(patch("server.conf.mini_portal.reactor", self.clock))
        self.resource = SimpleNamespace(handler=Mock(), active={})
        self.login = request()
        self.session = MiniSession(self.resource, self.login, "a" * 64)
        self.session.logged_in = True
        self.session.send_mini_ready()

    def test_replay_after_dropped_poll_then_expiry(self):
        session = self.session
        self.assertNotIn(session.token, session.get_sync_data().values())
        first, second = request(), request()
        session.poll(first, 0)
        session.send_text("|g海崖|n")
        session.poll(second, 0)
        for item in [first, second]:
            self.assertEqual(json.loads(item.write.call_args.args[0]),
                             {"messages": [{"id": 1, "text": "海崖"}]})
        waiting = request()
        session.poll(waiting, 1)
        self.clock.advance(12)
        self.assertEqual(json.loads(waiting.write.call_args.args[0]), {"messages": []})
        self.clock.advance(64)
        self.assertFalse(self.resource.active)
        self.resource.handler.disconnect.assert_called_once_with(session)

    def test_only_single_line_text_and_one_waiter(self):
        for line in ("", "北\n南", "看" * 401, ["text", ["看"], {}]):
            self.session.command(request(), line)
        self.resource.handler.data_in.assert_not_called()
        self.session.command(request(), "北")
        self.resource.handler.data_in.assert_called_once_with(self.session, text="北")
        first, second = request(), request()
        self.session.poll(first, 0)
        self.session.poll(second, 0)
        first.finish.assert_called_once()
        self.session.close()
        second.setResponseCode.assert_called_once_with(409)

    def test_mini_keeps_its_protocol_and_never_receives_glasses_packets(self):
        self.assertEqual(self.session.protocol_key, "wechat-mini")
        self.session.send_glasses_room('{"place":"海崖"}')
        self.assertEqual(self.session.sequence, 0)
        self.session.command(request(), "帮助 手记")
        self.resource.handler.data_in.assert_called_once_with(self.session, text="帮助 手记")
        with patch("server.conf.mini_portal.threads.deferToThread") as worker:
            self.clock.advance(46)
            worker.assert_not_called()


class TestGlasses(SimpleTestCase):
    subject = "2" * 64
    device = "1" * 64

    def setUp(self):
        self.clock = Clock()
        self.enterContext(patch("server.conf.mini_portal.reactor", self.clock))
        self.enterContext(patch("server.conf.mini_portal.monotonic", self.clock.seconds))
        self.worker = self.enterContext(patch("server.conf.mini_portal.threads.deferToThread"))
        self.handler = Mock()
        self.resource = MiniResource(self.handler)

    def post(self, action, token, body=None):
        req = request()
        req.postpath = [action.encode()]
        req.content = BytesIO(json.dumps({} if body is None else body).encode())
        req.getHeader.side_effect = {"authorization": "Bearer " + token,
                                     "x-forwarded-for": "127.0.0.1"}.get
        self.resource.render_POST(req)
        return req

    def open_session(self):
        self.worker.return_value = succeed(self.subject)
        login = self.post("glasses", self.device)
        self.worker.assert_called_once_with(verify_glasses, "Bearer " + self.device)
        self.worker.reset_mock()
        self.assertEqual(self.resource.verifying, 0)
        session = self.handler.connect.call_args.args[0]
        self.assertEqual(session.protocol_key, "rokid-glasses")
        self.assertEqual(session.suid, self.subject)
        login.finish.assert_not_called()
        session.logged_in = True
        session.send_mini_ready()
        login.setResponseCode.assert_called_once_with(200)
        payload = json.loads(login.write.call_args.args[0])
        self.assertEqual(payload, {"token": session.token})
        synced = json.dumps(session.get_sync_data(), default=str)
        self.assertNotIn(self.device, synced)
        self.assertNotIn(session.token, synced)
        return session

    def test_separate_verification_with_shared_capacity(self):
        for body in ({"gameId": "storm-coast"}, {"subject": self.subject}, ROKID_PROFILE, [], " " * 4096):
            self.post("glasses", self.device, body).setResponseCode.assert_called_once_with(400)
        self.post("glasses", "bad").setResponseCode.assert_called_once_with(401)
        self.worker.assert_not_called()
        self.worker.return_value = fail(LoginError(401))
        self.post("login", self.device).setResponseCode.assert_called_once_with(401)
        self.worker.assert_called_once_with(verify_mini, "Bearer " + self.device)
        self.worker.return_value = fail(LoginError(403))
        self.post("glasses", self.device).setResponseCode.assert_called_once_with(403)
        self.assertEqual(self.resource.verifying, 0)
        self.handler.connect.assert_not_called()
        self.worker.side_effect = lambda *_: Deferred()
        for _ in range(6):
            self.post("glasses", self.device)
        for path in ("login", "glasses"):
            self.post(path, self.device).setResponseCode.assert_called_once_with(503)
        self.assertEqual(self.resource.verifying, 6)

    def test_invalid_selections_do_not_trigger_legacy_login_fallback(self):
        for body in (
            {"name": TRAVELER["name"]}, {**TRAVELER, "subject": self.subject},
            {**TRAVELER, "name": "未知名字"}, {**TRAVELER, "avatar": []},
            {**TRAVELER, "identity": "掌柜"}, {**TRAVELER, "color": None},
        ):
            with self.subTest(body=body):
                self.post("glasses", self.device, body).setResponseCode.assert_called_once_with(422)
        self.post("login", self.device, TRAVELER).setResponseCode.assert_called_once_with(400)
        self.worker.assert_not_called()
        self.handler.connect.assert_not_called()

    def sync_login(self, portal):
        server = ServerSession()
        server.load_sync_data(deepcopy(portal.get_sync_data()))
        server.sessionhandler = Mock()
        server.sessionhandler.get.return_value = server
        # Exercise the actual sync and join hooks without starting a game world.
        join = Mock()
        with patch.dict("sys.modules", {"mini.accounts": SimpleNamespace(login_mini=join)}):
            server._join_mini()
        server.sessionhandler.data_out.assert_called_once_with(server, mini_ready="ok")
        self.assertNotIn("traveler", server.get_sync_data()["server_data"])
        return server, join

    @patch("server.conf.mini_identity.http.client.HTTPSConnection")
    def test_rokid_selection_crosses_session_sync_once_and_never_changes_identity(self, https):
        self.worker.side_effect = maybeDeferred
        https.return_value.getresponse.return_value = issuer_reply(ROKID_PROFILE)
        login = self.post("glasses", self.device, TRAVELER)
        portal = self.handler.connect.call_args.args[0]
        subject = salted_hmac(
            "g.4mr.cn:storm-coast:rokid:v1", ROKID_PROFILE["user"]["id"], algorithm="sha256"
        ).hexdigest()
        synced = portal.get_sync_data()
        self.assertEqual(synced["server_data"], {"traveler": TRAVELER})
        self.assertEqual(synced["suid"], subject)
        for private in (self.device, portal.token, ROKID_PROFILE["user"]["id"]):
            self.assertNotIn(private, json.dumps(synced))

        server, join = self.sync_login(portal)
        join.assert_called_once_with(server, subject, traveler=TRAVELER)
        portal.logged_in = True
        portal.send_mini_ready()
        self.assertNotIn("traveler", portal.get_sync_data()["server_data"])
        self.assertEqual(json.loads(login.write.call_args.args[0]), {"token": portal.token})

    def test_empty_login_keeps_the_original_server_call_for_both_protocols(self):
        for path in ("login", "glasses"):
            with self.subTest(path=path):
                self.worker.return_value = succeed(self.subject)
                self.post(path, self.device, {})
                portal = self.handler.connect.call_args.args[0]
                self.assertNotIn("traveler", portal.server_data)
                server, join = self.sync_login(portal)
                join.assert_called_once_with(server, self.subject)

    def test_room_and_text_share_replay_cursor_but_never_share_fields(self):
        session = self.open_session()
        for packet in (None, {}, "null", "[]", "{", '{"hp":NaN}', '{"name":"\\ud800"}',
                       json.dumps({"name": "海" * 6000}, ensure_ascii=False)):
            session.send_glasses_room(packet)
        self.assertEqual(session.sequence, 0)
        room = {"place": "海崖", "players": ["旅人"], "actions": ["北"]}
        first = self.post("poll", session.token, {"after": 0})
        session.send_glasses_room(json.dumps(room))
        session.send_text("|g你好|n")
        self.assertEqual(json.loads(first.write.call_args.args[0]),
                         {"messages": [{"id": 1, "room": room}]})
        replay = self.post("poll", session.token, {"after": 0})
        self.assertEqual(json.loads(replay.write.call_args.args[0]),
                         {"messages": [{"id": 1, "room": room}, {"id": 2, "text": "你好"}]})
        self.post("poll", session.token, {"after": 3}).setResponseCode.assert_called_once_with(400)

    def test_only_trusted_keeper_dialogue_requests_the_male_voice(self):
        session = self.open_session()
        for action in ("说", "传音"):
            text = f"|y掌柜{action}|n“客官，请进。”"
            session.send_text(text)
            session.send_text(text, options={"npc_voice": "keeper"})
        session.send_text("旅人说“掌柜说你好”", options={"npc_voice": "keeper"})
        session.send_text("掌柜传音“客官，喝茶！今天有雨。”", options={"npc_voice": "keeper"})
        replay = self.post("poll", session.token, {"after": 0})
        self.assertEqual(json.loads(replay.write.call_args.args[0])["messages"], [
            {"id": 1, "text": "掌柜说“客官，请进。”"},
            {"id": 2, "text": "客官，请进。", "speaker": "keeper"},
            {"id": 3, "text": "掌柜传音“客官，请进。”"},
            {"id": 4, "text": "客官，请进。", "speaker": "keeper"},
            {"id": 5, "text": "旅人说“掌柜说你好”"},
            {"id": 6, "text": "客官，喝茶！", "speaker": "keeper"},
        ])

    def test_only_allowlisted_commands_reach_server_and_are_rate_limited(self):
        session = self.open_session()
        for text in ("修改密码", "创建角色 新人", "退出", "说 |r你好", "说 " + "海" * 121):
            self.post("send", session.token, {"text": text}).setResponseCode.assert_called_once_with(403)
        self.post("send", session.token, {"text": "看\n北"}).setResponseCode.assert_called_once_with(400)
        self.handler.data_in.assert_not_called()
        for text in ("看", "北", "背包", "读 木牌", "说 大家好"):
            self.post("send", session.token, {"text": text}).setResponseCode.assert_called_once_with(200)
            self.handler.data_in.assert_called_with(session, text=text)
        self.post("send", session.token, {"text": "看"}).setResponseCode.assert_called_once_with(429)
        self.clock.advance(1.1)
        self.post("send", session.token, {"text": "看"}).setResponseCode.assert_called_once_with(200)

    def test_device_revocation_notifies_waiter_and_invalidates_play_token(self):
        session = self.open_session()
        self.worker.return_value = succeed(self.subject)
        self.clock.advance(45)
        self.worker.assert_called_once_with(verify_glasses, "Bearer " + self.device)
        self.post("send", session.token, {"text": "看"}).setResponseCode.assert_called_once_with(200)
        self.clock.advance(44)
        waiting = self.post("poll", session.token, {"after": 0})
        self.worker.return_value = fail(LoginError(401))
        self.clock.advance(1)
        waiting.setResponseCode.assert_called_once_with(409)
        self.assertFalse(self.resource.active)
        self.assertIsNone(session._device_authorization)
        self.handler.disconnect.assert_called_once_with(session)
        self.post("send", session.token, {"text": "看"}).setResponseCode.assert_called_once_with(409)

    @patch("server.conf.mini_identity.http.client.HTTPSConnection")
    def test_rokid_recheck_closes_revoked_or_reassigned_sessions(self, https):
        self.worker.side_effect = maybeDeferred  # Run the real verifier against the mock issuer.
        self.subject = salted_hmac(
            "g.4mr.cn:storm-coast:rokid:v1", ROKID_PROFILE["user"]["id"], algorithm="sha256"
        ).hexdigest()
        for changed in (
            401, {**ROKID_PROFILE, "rokidVerified": False},
            {**ROKID_PROFILE, "user": {"id": "rk_" + "c" * 64}},
            {"gameId": "storm-coast", "sessionKind": "device", "signed": True,
             "deviceBound": True, "user": {"id": "11", "phoneVerified": True}},
        ):
            with self.subTest(changed=changed):
                self.worker.reset_mock()
                https.return_value.getresponse.side_effect = [
                    issuer_reply(ROKID_PROFILE), issuer_reply(ROKID_PROFILE), issuer_reply(changed)
                ]
                session = self.open_session()
                self.clock.advance(45)
                self.worker.assert_called_once_with(verify_glasses, "Bearer " + self.device)
                self.post("send", session.token, {"text": "看"}).setResponseCode.assert_called_once_with(200)
                self.clock.advance(45)
                self.assertFalse(self.resource.active)
                self.assertIsNone(session._device_authorization)
                self.post("send", session.token, {"text": "看"}).setResponseCode.assert_called_once_with(409)

    def test_check_timeout_cannot_reactivate_a_closed_session(self):
        session = self.open_session()
        pending = self.worker.return_value = Deferred()
        self.clock.advance(45)
        self.clock.advance(8)
        pending.callback(self.subject)
        self.clock.advance(90)
        self.handler.disconnect.assert_called_once_with(session)
        self.assertFalse(self.resource.active)
        self.assertFalse(self.clock.getDelayedCalls())

    def test_changed_subject_or_explicit_close_stops_rechecking(self):
        session = self.open_session()
        self.worker.return_value = succeed("3" * 64)
        self.clock.advance(45)
        self.handler.disconnect.assert_called_once_with(session)
        self.assertFalse(self.resource.active)
        self.worker.reset_mock()
        other = self.open_session()
        self.post("close", other.token).setResponseCode.assert_called_once_with(200)
        self.clock.advance(90)
        self.worker.assert_not_called()
        self.assertFalse(self.resource.active)

    @patch("server.conf.room_voice.environ", VOICE_ENV)
    def test_only_latest_visible_room_authorizes_voice_even_if_old_snapshot_replayed(self):
        session = self.open_session()
        old = {"roomKey": VOICE_ROOM}
        new = {"roomKey": "sc_" + "d" * 32}

        def status(body, code):
            response = self.post("voice", session.token, body)
            response.setResponseCode.assert_called_once_with(code)
            return json.loads(response.write.call_args.args[0])

        status(old, 403)
        session.send_glasses_room(json.dumps({"players": [], "voiceRoom": old["roomKey"]}))
        for bad in ({}, {**old, "uid": 5}, {**old, "channel": "other"}, {"roomKey": None}, {"roomKey": "海崖"}):
            status(bad, 400)
        first = status(old, 200)
        self.assertEqual(set(first), {"channel", "uid", "token", "baseURL", "ttl"})
        self.assertEqual(first["channel"], old["roomKey"])
        self.assertIs(type(first["uid"]), int)
        self.assertTrue(1 <= first["uid"] <= 4294967294)
        self.assertNotIn(VOICE_ENV["AGORA_APP_CERTIFICATE"], json.dumps(first))
        session.send_glasses_room(json.dumps({"players": ["旅人"], "voiceRoom": new["roomKey"]}))
        self.post("poll", session.token, {"after": 0})
        status(old, 403)
        second = status(new, 200)
        self.assertEqual(second["channel"], new["roomKey"])
        self.assertEqual(second["uid"], first["uid"])
        self.assertEqual(session.sequence, 2)
        self.handler.data_in.assert_not_called()
        self.assertFalse(first["token"] in json.dumps(session.get_sync_data(), default=str))
        self.assertFalse(second["token"] in json.dumps(list(session.messages)))
        session.send_glasses_room(json.dumps({"players": None, "voiceRoom": new["roomKey"]}))
        status(new, 403)
        session.send_glasses_room(json.dumps({"players": [], "voiceRoom": new["roomKey"]}))
        session.send_glasses_room("{")
        status(new, 403)
        session.close()
        status(new, 409)

    def test_disabling_voice_prevents_renewal_but_preserves_the_text_session(self):
        session = self.open_session()
        session.send_glasses_room(json.dumps({"players": [], "voiceRoom": VOICE_ROOM}))
        body = {"roomKey": VOICE_ROOM}
        config = VOICE_ENV.copy()
        with patch("server.conf.room_voice.environ", config):
            self.post("voice", session.token, body).setResponseCode.assert_called_once_with(200)
            del config["ROKID_VOICE_ROOM"]
            denied = self.post("voice", session.token, body)
            denied.setResponseCode.assert_called_once_with(503)
            self.assertEqual(json.loads(denied.write.call_args.args[0]), {"error": {"status": 503}})
            session.send_text("海崖集合")
            poll = self.post("poll", session.token, {"after": 1})
            self.assertEqual(json.loads(poll.write.call_args.args[0]),
                             {"messages": [{"id": 2, "text": "海崖集合"}]})
            config["ROKID_VOICE_ROOM"] = "1"
            self.post("voice", session.token, body).setResponseCode.assert_called_once_with(200)

    def test_voice_unavailable_without_config_and_for_mini_or_device_bearers(self):
        body = {"roomKey": VOICE_ROOM}
        session = self.open_session()
        session.send_glasses_room(json.dumps({"players": [], "voiceRoom": VOICE_ROOM}))
        with patch("server.conf.room_voice.environ", {}):
            self.post("voice", session.token, body).setResponseCode.assert_called_once_with(503)
        self.post("voice", self.device, body).setResponseCode.assert_called_once_with(409)
        mini = MiniSession(self.resource, request(), "3" * 64)
        mini.logged_in = True
        mini.send_mini_ready()
        mini.send_glasses_room(json.dumps({"players": [], "voiceRoom": VOICE_ROOM}))
        self.post("voice", mini.token, body).setResponseCode.assert_called_once_with(403)
        self.assertFalse(mini.messages)

    @patch("server.conf.room_voice.environ", VOICE_ENV)
    @patch("server.conf.mini_portal.secrets.randbelow", lambda _: 0)
    def test_voice_renewal_limits_are_per_session_and_uids_do_not_collide(self):
        first = self.open_session()
        second = self.open_session()
        for session in (first, second):
            session.send_glasses_room(json.dumps({"players": [], "voiceRoom": VOICE_ROOM}))

        def join(session, expected=200):
            response = self.post("voice", session.token, {"roomKey": VOICE_ROOM})
            response.setResponseCode.assert_called_once_with(expected)
            return json.loads(response.write.call_args.args[0]).get("uid")

        for _ in range(12):
            self.assertEqual(join(first), 1)
        join(first, 429)
        self.assertEqual(join(second), 2)
        self.clock.advance(30)
        self.assertEqual(join(first), 1)
