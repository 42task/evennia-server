"""Offline rollout tests. Replace both transports before invoking the CLI."""

from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
from io import StringIO
import json
import unittest
from unittest.mock import MagicMock, patch

import verify_rollout as gate


OLD = "a" * 40
NEW = "b" * 40
PLAN = ["plan", "--commit", NEW, "--base", OLD]
TAKEN = ["taken", "--commit", NEW, "--base", OLD, "--node", "g1"]
COMPLETE = ["complete", "--commit", NEW, "--node", "g1"]
WELCOME = '["text",["welcome"],{}]'
PONG = '["coast_pong",["ok"],{}]'


def evidence(node="g0", current=OLD, other=OLD, epoch=3):
    return dict(gitCommit=current, rollout=1, node=node, epoch=epoch, updated=1000,
                speech=True, peer=gate.PEER[node], peerCommit=other)


def reply(data, status=200, age="0", mime="application/json"):
    response = MagicMock(status=status, headers=Message())
    response.headers["Content-Type"] = mime
    response.headers["Age"] = age
    response.read.return_value = data if isinstance(data, bytes) else json.dumps(data).encode()
    client = MagicMock()
    client.getresponse.return_value = response
    return client


def socket(*packets, protocol="v1.evennia.com"):
    ws = MagicMock(subprotocol=protocol)
    ws.__enter__.return_value = ws
    ws.recv.side_effect = [*(packets or (WELCOME, PONG)), TimeoutError("private response")]
    return ws


class RolloutTests(unittest.TestCase):
    def setUp(self):
        self.https = self.enterContext(patch.object(gate.http.client, "HTTPSConnection"))
        self.connect = self.enterContext(patch.object(gate, "connect", side_effect=lambda *a, **k: socket()))
        self.timer = self.enterContext(patch.object(gate.signal, "setitimer"))
        clock = self.enterContext(patch.object(gate, "time"))
        self.now = 0
        clock.monotonic.side_effect = lambda: self.now
        clock.time.side_effect = lambda: self.now + 1000
        clock.sleep.side_effect = self.advance

    def advance(self, seconds):
        self.now += seconds

    def rounds(self, *reports):
        self.https.side_effect = [reply(data) for data in reports for _ in range(2)]

    def check(self, argv, expected=None, timeout=1, code=None):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                result = gate.main([*argv, "--timeout", str(timeout)])
            except SystemExit as exc:
                result = exc.code
        self.assertEqual(result, code if code is not None else int(expected is None), err.getvalue())
        self.assertEqual(out.getvalue(), f"{expected}\n" if expected else "")
        self.assertEqual(bool(err.getvalue()), expected is None)
        self.assertNotIn("private response", err.getvalue())

    def test_plan_is_dynamic_and_probes_only_the_active_routes(self):
        for node, target in gate.PEER.items():
            active = evidence(node)
            clients = [reply(active), reply(dict(active, updated=999.5))]
            probes = [socket(), socket()]
            self.https.reset_mock()
            self.connect.reset_mock()
            self.https.side_effect, self.connect.side_effect = clients, probes
            self.check(PLAN, target)
            hosts = ["g.4mr.cn", f"{node}.4mr.cn"]
            self.assertEqual([c.args[0] for c in self.https.call_args_list], hosts)
            for client in clients:
                request = client.request.call_args
                self.assertEqual(request.args, ("GET", "/mud/version.json?rollout=1"))
                self.assertIn("no-cache", request.kwargs["headers"]["Cache-Control"])
                client.close.assert_called_once()
            for call, host, ws in zip(self.connect.call_args_list, reversed(hosts), probes):
                self.assertEqual(call.args, (f"wss://{host}/mud/ws",))
                self.assertEqual(call.kwargs["origin"], f"https://{host}")
                self.assertIsNone(call.kwargs["proxy"])
                ws.send.assert_called_once()
                self.assertEqual(json.loads(ws.send.call_args.args[0]), ["coast_ping", [], {}])

    def test_taken_then_complete_and_reverse_next_release(self):
        for node, other in gate.PEER.items():
            mixed = evidence(node, NEW, OLD)
            final = evidence(node, NEW, NEW)
            self.rounds(mixed, mixed, final, final)
            self.check([*TAKEN[:-1], node], other, timeout=6)
            self.check([*COMPLETE[:-1], node], node, timeout=6)
            self.now = 0
        self.assertEqual(self.connect.call_count, 16)

    def test_mixed_or_wrong_versions_and_wrong_current_node(self):
        for command, data in (
            (PLAN, evidence("g0", OLD, NEW)), (PLAN, evidence("g0", NEW, OLD)),
            (TAKEN, evidence("g0", NEW, OLD)), (TAKEN, evidence("g1", NEW, NEW)),
            (COMPLETE, evidence("g1", NEW, OLD)), (COMPLETE, evidence("g0", NEW, NEW)),
        ):
            self.https.side_effect = [reply(data)]
            self.check(command)
        self.connect.assert_not_called()

    def test_incomplete_or_invalid_evidence_never_passes(self):
        for key in evidence():
            data = evidence()
            del data[key]
            self.https.side_effect = [reply(data)]
            self.check(PLAN)
        for key, bad in (
            ("rollout", True), ("rollout", 0), ("speech", 1), ("speech", False),
            ("epoch", True), ("epoch", 0), ("epoch", 3.5), ("node", "unknown"),
            ("peer", "g0"), ("updated", 985), ("updated", 1001), ("updated", "1000"),
        ):
            self.https.side_effect = [reply(dict(evidence(), **{key: bad}))]
            self.check(PLAN)
        self.connect.assert_not_called()

    def test_conflicting_direct_route_never_passes(self):
        for data in (evidence("g1"), evidence(epoch=4), evidence(other=NEW),
                     evidence(current=NEW), dict(evidence(), speech=False)):
            self.https.side_effect = [reply(evidence()), reply(data)]
            self.check(PLAN)
        self.connect.assert_not_called()

    def test_inconclusive_http_never_follows_redirects_or_prints_response(self):
        for result in (reply(evidence(), status=302), reply(evidence(), age="1"),
                       reply(evidence(), mime="text/html"), reply(b"private response"),
                       reply(b'{"node":"g0","node":"g1"}'), reply(b"x" * 8193),
                       TimeoutError("private response")):
            self.https.side_effect = [result]
            self.check(PLAN)
        self.connect.assert_not_called()

    def test_both_routes_need_an_application_response_after_ping(self):
        for bad in (socket(PONG, WELCOME), socket(WELCOME, '["coast_pong",[],{}]'),
                    socket(protocol=None), TimeoutError("private response")):
            self.rounds(evidence())
            self.connect.side_effect = [socket(), bad]
            self.check(PLAN)
        self.rounds(evidence())
        self.connect.side_effect = [socket(WELCOME)]
        self.check(PLAN)

    def test_epoch_change_or_failure_resets_success_count(self):
        first, later = evidence("g1", NEW, OLD), evidence("g1", NEW, OLD, 4)
        self.rounds(first, later, later)
        self.check(TAKEN, "g0", timeout=10)
        self.assertEqual(self.now, 8)
        self.now = 0
        self.https.side_effect = [reply(first), reply(first), TimeoutError(), reply(first), reply(first)]
        self.check(TAKEN, timeout=10)
        self.assertEqual(self.now, 8)

    def test_one_round_is_insufficient_and_time_is_bounded(self):
        self.rounds(evidence("g1", NEW, OLD), evidence("g1", NEW, NEW))
        self.check(TAKEN)
        self.check(COMPLETE)
        self.assertEqual(self.now, 0)
        self.rounds(evidence())
        self.connect.side_effect = lambda *a, **kw: (self.advance(8), socket())[1]
        self.check(PLAN, timeout=16)
        self.assertEqual(self.now, 16)

    def test_slow_two_round_confirmation_keeps_freshness_and_resets_on_error(self):
        first = evidence("g1", NEW, NEW)
        last = dict(first, updated=1016)
        self.https.side_effect = [
            reply(first), reply(first), TimeoutError(),
            reply(last), reply(last),
            reply(dict(first, updated=1028)), reply(dict(first, updated=1028)),
        ]
        self.connect.side_effect = lambda *a, **kw: (self.advance(4), socket())[1]
        self.check(COMPLETE, "g1", timeout=90)
        self.assertEqual(self.now, 36)
        self.assertEqual(self.connect.call_count, 6)

    def test_timer_limits_dns_and_reads_to_round_and_remaining_budget(self):
        def stall(*args, **kwargs):
            self.advance(kwargs["timeout"])
            gate.expire()

        self.https.side_effect = stall
        self.check(PLAN, timeout=23)
        self.assertEqual(self.now, 23)
        self.assertEqual([call.args[1] for call in self.timer.call_args_list], [15, 0, 4, 0])
        self.connect.assert_not_called()

    def test_bad_cli_never_probes(self):
        for command in ([*PLAN[:-1], NEW], [*PLAN[:-1], "a" * 39], TAKEN[:-2],
                        [*COMPLETE[:-1], "g2"], ["taken", "--commit", NEW, "--node", "g1"]):
            self.check(command, code=2)
        self.check(PLAN, timeout=0, code=2)
        self.https.assert_not_called()
        self.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
