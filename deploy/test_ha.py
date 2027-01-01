"""Exercise the actual lease supervisor without launching a world or touching MySQL."""

import unittest
from unittest.mock import Mock, patch

from runtime import ha


class TestHeartbeats(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.probes = []
        self.child = Mock()
        self.child.poll.return_value = None
        self.renew = Mock()
        self.enterContext(patch.multiple(
            ha, STOP=False, STAMP=Mock(), status=Mock(), renew=self.renew,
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


if __name__ == "__main__":
    unittest.main()
