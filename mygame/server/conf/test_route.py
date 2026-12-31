"""No network or game database required."""
import json
from unittest import TestCase
from unittest.mock import Mock, patch
from server.conf.mini_identity import LoginError, verify_glasses, verify_mini


def reply(status, body=None):
    response = Mock(status=status)
    response.read.return_value = json.dumps(body).encode()
    return response


@patch("server.conf.mini_identity.http.client.HTTPSConnection")
class Routing(TestCase):
    def test_network_and_gateway_errors(self, connect):
        connect.return_value.getresponse.side_effect = [
            TimeoutError(), reply(502), reply(200, {"gameId": "storm-coast", "sessionKind": "rokid",
                                                   "rokidVerified": True, "user": {"id": "rk_" + "1"*64}})
        ]
        kind, _ = verify_glasses("Bearer fixture", with_kind=True)
        self.assertEqual(kind, "rokid")
        self.assertEqual([c.args[0] for c in connect.call_args_list],
                         ["g.4mr.cn", "g0.4mr.cn", "g1.4mr.cn"])
        self.assertEqual(connect.return_value.close.call_count, 3)

    def test_stop_on_rejection_and_redirect(self, connect):
        for status in (401, 403, 429, 302, 200):
            connect.reset_mock()
            connect.return_value.getresponse.return_value = reply(status, {})
            with self.assertRaises(LoginError):
                verify_glasses("Bearer fixture")
            self.assertEqual(connect.call_count, 1)

    def test_restart_both_reads_on_same_issuer(self, connect):
        bindings = reply(200, {"items": []})
        connect.return_value.getresponse.side_effect = [
            bindings, reply(503), bindings, reply(200, {"user": {"id": "42", "phoneVerified": True}})
        ]
        self.assertEqual(len(verify_mini("Bearer fixture")), 64)
        self.assertEqual([c.args[1] for c in connect.return_value.request.call_args_list],
                         ["/api/v1/me/bindings", "/api/v1/me"] * 2)
