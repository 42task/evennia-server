"""Offline tests for session admission, voice grants and the release handshake."""
import json
import os
from pathlib import Path
import tempfile
from unittest import TestCase, main
from unittest.mock import Mock, patch

import rollout_gate
from runtime import rollout
from speech.server import Grants, Reject


class Gate(TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(rollout_gate, "PATH", root/"lease"))
        self.enterContext(patch.dict(os.environ, WORLD_NODE="g0", SPEECH_ROLLOUT_GUARD="1"))

    def test_wait_for_all_and_hold_until_done(self):
        with rollout_gate.join():
            with rollout_gate.join():
                self.assertIsNone(rollout_gate.exclusive())
            self.assertIsNone(rollout_gate.exclusive())
        with rollout_gate.exclusive():
            self.assertIsNone(rollout_gate.join())
        with rollout_gate.join():
            self.assertIsNone(rollout_gate.exclusive())

    def test_unused_ticket_and_worker_keep_the_gate_closed(self):
        grants = Grants(3)
        body = dict(subject="a"*64, mode="world", actions=[])
        with patch.object(grants, "_schedule"):
            with rollout_gate.exclusive(), self.assertRaises(Reject):
                grants.prepare(body)
            token = grants.prepare(body)["token"]
            self.assertIsNone(rollout_gate.exclusive())
            ticket = grants.consume("Bearer "+token)
            grants._expire()
            self.assertIsNone(rollout_gate.exclusive())
            grants.finish(ticket)
            grants._expire()
            with rollout_gate.exclusive():
                self.assertFalse(grants.active)
            grants.prepare(body)
            with patch("speech.server.time.monotonic", return_value=ticket.expires+65):
                grants._expire()
            with rollout_gate.exclusive():
                self.assertFalse(grants.pending)


class Agreement(TestCase):
    def setUp(self):
        self.report = Path(self.enterContext(tempfile.TemporaryDirectory()))/"status"
        self.enterContext(patch.object(rollout, "REPORT", self.report))
        self.enterContext(patch.object(rollout, "revision", return_value="a"*40))
        self.ready = self.enterContext(patch.object(rollout, "speech_ready", return_value=True))
        self.db = Mock()

    def check(self, *row):
        self.db.fetchone.return_value = row
        return rollout.request(self.db, "g0", 42)

    def test_fresh_successor_only(self):
        a, b = "a"*40, "b"*40
        self.assertTrue(self.check(b, a, 42, 8))
        self.assertIn("steady_since+INTERVAL 8 SECOND", self.db.execute.call_args.args[0])
        self.assertIn("last_seen>UTC_TIMESTAMP(6)-INTERVAL 6 SECOND", self.db.execute.call_args.args[0])
        self.assertEqual(json.loads(self.report.read_text())["peerCommit"], b)
        for row in [(b,b,42,9), (a,a,42,20), (b,a,41,12), (b,a,42,600), (b,a,42,1), ()]:
            self.assertFalse(self.check(*row))
        self.assertFalse(self.report.exists())
        self.ready.return_value = False
        self.assertFalse(self.check(b,a,42,10))


if __name__ == "__main__":
    main()
