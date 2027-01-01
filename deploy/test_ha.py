"""Exercise the actual lease supervisor without launching a world or touching MySQL."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import os
from pathlib import Path
import select
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from runtime import ha
from server.conf import rollout_gate


class TestHeartbeats(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.probes = []
        self.child = Mock()
        self.child.poll.return_value = None
        self.renew = Mock()
        self.enterContext(patch.dict(os.environ, WORLD_ROLLOUT="0"))
        self.enterContext(patch.multiple(
            ha, STOP=False, STAMP=Mock(), status=Mock(), renew=self.renew, listen=Mock(return_value=None),
            subprocess=Mock(Popen=Mock(return_value=self.child)),
            time=Mock(monotonic=lambda: self.now), pause=self.advance,
        ))

    def advance(self, seconds):
        self.now += seconds
        if self.now >= 180:
            ha.STOP = True

    def run_probes(self, *failures):
        def probe():
            self.probes.append(self.now)
            return self.now not in failures

        with patch.object(ha, "responsive", probe):
            ha.lead(Mock(), 1, "test")

    def test_late_transient_failures_reset_on_success(self):
        self.run_probes(126, 150, 162)
        self.assertEqual(self.probes[-5:], [126, 138, 150, 162, 174])

    def test_only_third_consecutive_failure_retires_an_active_world(self):
        with self.assertRaisesRegex(RuntimeError, "Game heartbeat failed"):
            self.run_probes(18, 30, 126, 138, 150)
        self.assertEqual(self.probes[-1], 150)
        self.child.terminate.assert_called_once()

    def test_startup_uses_its_own_deadline(self):
        with patch.object(ha, "responsive", return_value=False):
            with self.assertRaisesRegex(RuntimeError, "Game startup timed out"):
                ha.lead(Mock(), 1, "test")
        self.assertEqual(self.now, 126)

    def test_first_success_ends_startup_grace_period(self):
        with self.assertRaisesRegex(RuntimeError, "Game heartbeat failed"):
            self.run_probes(6, 12, 30, 42, 54)
        self.assertEqual(self.probes[-1], 54)

    def test_lease_loss_is_immediate(self):
        self.renew.side_effect = [None, RuntimeError("Lease lost")]
        with self.assertRaisesRegex(RuntimeError, "Lease lost"):
            ha.lead(Mock(), 1, "test")
        self.assertEqual(self.now, 0)
        self.child.terminate.assert_called_once()

    def test_child_exit_is_immediate(self):
        self.child.poll.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "World exited"):
            ha.lead(Mock(), 1, "test")
        self.assertEqual(self.now, 0)


class TestHandoff(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(ha, NODE="g0", STOP=False, STATE=path/"role",
                                         STAMP=path/"lease", CONTROL=path/"ipc", VERSION=path/"version"))
        self.gate, self.auto = Mock(), Mock()
        self.enterContext(patch.dict(sys.modules, {
            "server.conf.rollout_gate": self.gate, "rollout": self.auto,
            "healthcheck": Mock(healthy=Mock(return_value=True)),
        }))
        self.enterContext(patch.dict(os.environ, WORLD_ROLLOUT="0", STORM_SPEECH="1"))
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
        self.resources = self.enterContext(ExitStack())
        self.listener = ha.listen(self.resources)
        self.assertIsNotNone(self.listener)

    def test_status_exposes_only_a_fresh_active_epoch(self):
        ha.VERSION.write_text('{"gitCommit":"' + 'a'*40 + '"}')
        ha.status("standby")
        self.assertEqual(ha.describe(), dict(node="g0", role="standby", revision="a"*40,
                                             epoch=None, handoff=True, speech_enabled=True))
        ha.status("active")
        ha.write(ha.STAMP, f"42 {ha.time.monotonic()}")
        self.assertEqual(ha.describe()["epoch"], 42)
        ha.write(ha.STAMP, f"42 {ha.time.monotonic()-20}")
        with self.assertRaises(SystemExit):
            ha.describe()

    def submit(self, epoch=42):
        job = self.pool.submit(ha.handoff, epoch, "g1")
        self.assertTrue(select.select([self.listener], [], [], 2)[0])
        return job

    def test_cli_rejects_wrong_peer_epoch_stale_and_malformed_request(self):
        self.assertNotEqual(ha.handoff(42, "g0"), 0)
        job = self.submit(41)
        self.assertEqual(ha.accept_handoff(self.listener, 42, True, False, self.resources), (False, None))
        self.assertNotEqual(job.result(2), 0)
        for message in (b"42 g1 0.0\n", b"42 g0 0.0\n", b"43 g1\n", b"\xff"):
            with socket.socket(socket.AF_UNIX) as client:
                client.connect(str(ha.CONTROL))
                client.sendall(message)
                self.assertEqual(ha.accept_handoff(self.listener, 42, True, False, self.resources), (False, None))
        self.gate.exclusive.assert_not_called()

    def test_busy_or_failed_session_guard_never_authorizes_a_handoff(self):
        self.gate.exclusive.side_effect = [None, OSError()]
        for expected in (3, 1):
            job = self.submit()
            self.assertEqual(ha.accept_handoff(self.listener, 42, True, False, self.resources), (False, None))
            self.assertEqual(job.result(2), expected)
        self.assertEqual(ha.accept_handoff(None, 42, False, True, self.resources), (False, None))
        self.assertEqual(self.gate.exclusive.call_count, 2)

    def test_real_gate_blocks_new_admission_and_incomplete_handoff_never_succeeds(self):
        with patch.dict(sys.modules, {"server.conf.rollout_gate": rollout_gate}), \
                patch.object(rollout_gate, "PATH", ha.CONTROL.with_name("activity")):
            with rollout_gate.join():
                job = self.submit()
                self.assertEqual(ha.accept_handoff(self.listener, 42, True, False, self.resources), (False, None))
                self.assertEqual(job.result(2), 3)
            job = self.submit()
            self.assertTrue(ha.accept_handoff(self.listener, 42, True, False, self.resources)[0])
            self.assertIsNone(rollout_gate.join())
            self.assertEqual(ha.accept_handoff(None, 42, True, True, self.resources), (False, None))
            self.resources.close()
            self.assertNotEqual(job.result(2), 0)
            self.assertNotEqual(ha.handoff(42, "g1"), 0)
            with rollout_gate.join():
                pass

    def simulate(self, *, exitcode=0, changed=1, released=1, automatic=False):
        child = Mock()
        child.poll.return_value = None
        guard = Mock()
        self.gate.exclusive.return_value = guard
        cur = Mock(rowcount=changed)
        cur.fetchone.return_value = (released,)
        steps = self.steps = []
        child.terminate.side_effect = lambda: steps.append("stop")
        child.wait.side_effect = lambda timeout: steps.append("exit") or exitcode
        guard.close.side_effect = lambda: steps.append("close")

        def execute(sql, args):
            self.assertFalse(guard.close.called)
            self.assertTrue(child.wait.called)
            if "UPDATE" in sql:
                self.assertIn("planned=0", sql)
                self.assertIn("IS_USED_LOCK", sql)
                self.assertEqual(args, ("g0", 42, "term", ha.LOCK))
                steps.append("expire")
            else:
                self.assertIn("RELEASE_LOCK", sql)
                steps.append("release")
        cur.execute.side_effect = execute
        self.auto.request.return_value = automatic
        # Skip only the first 6s probe delay. Keep the concurrent CLI on real time.
        thread = threading.current_thread()
        times = iter([time.monotonic()-6])
        def monotonic():
            if threading.current_thread() is thread:
                return next(times, time.monotonic())
            return time.monotonic()
        with patch.dict(os.environ, WORLD_ROLLOUT="1" if automatic else "0"), patch.multiple(
            ha, subprocess=Mock(Popen=Mock(return_value=child)), renew=Mock(),
            responsive=Mock(return_value=True), time=Mock(monotonic=monotonic), status=Mock(),
            listen=Mock(return_value=self.listener), pause=Mock(side_effect=AssertionError("not drained")),
        ):
            ha.lead(cur, 42, "term")

    def test_cli_waits_for_clean_exit_and_both_sql_operations(self):
        job = self.submit()
        self.simulate()
        self.assertEqual(job.result(2), 0)
        self.assertEqual(self.steps, ["stop", "exit", "expire", "release", "close"])
        self.auto.request.assert_not_called()

    def test_uncertain_exit_or_lease_cannot_report_success(self):
        for failure, steps in [
            (dict(exitcode=1), []), (dict(changed=0), ["expire"]), (dict(released=0), ["expire","release"]),
        ]:
            job = self.submit()
            with self.assertRaises(RuntimeError):
                self.simulate(**failure)
            self.assertNotEqual(job.result(2), 0)
            self.assertEqual(self.steps, ["stop", "exit", *steps, "close"])

    def test_rollout_opt_in_errors_and_shared_guard(self):
        cur = Mock()
        ha.rollout(cur)
        self.auto.advertise.assert_not_called()
        with patch.dict(os.environ, WORLD_ROLLOUT="1"):
            ha.rollout(cur)
            self.auto.advertise.assert_called_once_with(cur, "g0")
            self.auto.request.side_effect = OSError()
            self.assertFalse(ha.rollout(cur, 42))
            self.auto.request.side_effect = None
            self.gate.exclusive.return_value = None
            self.assertEqual(ha.accept_handoff(None, 42, True, True, self.resources), (False, None))
        self.simulate(automatic=True)
        self.assertEqual(self.steps, ["stop", "exit", "expire", "release", "close"])
        self.assertEqual(self.gate.exclusive.call_count, 2)

    def test_rollout_requires_automatic_handshake_even_with_cli_environment_override(self):
        # Simulate a CLI overriding its own environment to reach a stale listener.
        job = self.submit()
        with patch.dict(os.environ, WORLD_ROLLOUT="1"):
            self.assertNotEqual(ha.handoff(42, "g1"), 0)
            self.assertIsNone(ha.listen(self.resources))
            self.assertEqual(ha.accept_handoff(self.listener, 42, True, False, self.resources), (False, None))
            self.gate.exclusive.assert_not_called()
            self.resources.close()
        self.assertNotEqual(job.result(2), 0)


if __name__ == "__main__":
    unittest.main()
