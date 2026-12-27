"""Network-free checks of the mini protocol's account and message boundaries."""

import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase
from twisted.internet.defer import Deferred
from twisted.internet.task import Clock

from server.conf.mini_identity import LoginError, verify_mini
from server.conf.mini_portal import MiniSession


class TestIdentity(SimpleTestCase):
    def test_require_both_mini_session_and_verified_phone(self):
        def profile(uid, verified):
            return {"user": {"id": uid, "phoneVerified": verified}}

        bind = {"items": []}
        good = profile("123", True)
        header = "Bearer " + "a" * 64
        with patch("server.conf.mini_identity.http.client.HTTPSConnection") as https:
            client = https.return_value

            def response(data):
                return Mock(status=data if type(data) is int else 200,
                            read=lambda _: json.dumps(data).encode())

            def check(*rows):
                client.getresponse.side_effect = list(map(response, rows))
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
