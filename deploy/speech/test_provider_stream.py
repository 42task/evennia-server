"""Offline PCM, release gating, timing and RTC lifecycle checks."""
from contextlib import contextmanager
import json
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from speech import provider


class LiveTests(TestCase):
    def setUp(self):
        task = Mock(uid="42", publisher="77")
        self.capture = provider.Capture(task, lambda: False, streaming=True)
        self.connection = Mock()
        self.push = self.connection.push_audio_pcm_data
        self.push.return_value = 0
        self.partial = Mock()
        self.now = 10
        clock = Mock()
        clock.monotonic.side_effect = lambda: self.now
        clock.sleep.side_effect = self.advance
        self.enterContext(patch.object(provider, "time", clock))

    def advance(self, seconds):
        self.now += seconds

    def caption(self, text, final=False, turn=1):
        data = dict(object="user.transcription", user_id=42, stream_id=1,
                    turn_id=turn, text=text, final=final)
        self.capture.receive("77", json.dumps(data).encode())

    def run_stream(self, chunks):
        source = iter(chunks)
        return self.capture.stream(self.connection, lambda timeout: next(source), self.partial)

    def test_interim_before_release_final_after_last_frame(self):
        pcm = bytes(range(256)) * 26

        def chunks():
            yield pcm[:2]
            self.caption("我想")
            yield pcm[2:3200]
            self.partial.assert_called_once_with("我想")
            yield None
            yield pcm[3200:]
            yield b""

        def push(frame, rate, channels):
            self.assertEqual((len(frame), rate, channels), (640, 16000, 1))
            if self.push.call_count == 14:
                self.caption("我想爬树。", True)
            return 0

        self.push.side_effect = push
        self.assertEqual(self.run_stream(chunks()), "我想爬树。")
        audio = b"".join(c.args[0] for c in self.push.call_args_list)
        self.assertEqual(audio[1280:].rstrip(b"\0"), pcm)
        self.assertLess(self.now, 11)

    def test_final_during_hold_cannot_finish_until_end(self):
        self.caption("爬树", True)
        def chunks():
            for _ in range(10):
                self.advance(.2)
                yield None
            yield bytes(3200)
            yield b""
        self.assertEqual(self.run_stream(chunks()), "爬树")
        self.assertGreaterEqual(self.now, 12)

    def test_only_silence_after_checked_end_can_fast_forward(self):
        times = []
        def push(frame, rate, channels):
            times.append(self.now)
            # The VAD tail begins after two pre-roll and five live frames.
            if len(times) > 7:
                self.assertEqual(frame, bytes(640))
            if len(times) == 7 + provider.TAIL_FRAMES + 5:
                self.caption("爬树", True)
            return 0

        def read(timeout):
            if len(times) == 2:
                return b"xy" * 1600
            if len(times) < 7:
                return None
            self.assertEqual(len(times), 7)
            return b""

        self.push.side_effect = push
        self.assertEqual(self.capture.stream(self.connection, read, self.partial), "爬树")
        self.assertAlmostEqual(times[6] - times[2], .08)
        resume = 7 + provider.TAIL_FRAMES
        self.assertAlmostEqual(times[resume] - times[7], provider.TAIL_FRAMES * .003)
        self.assertAlmostEqual(times[resume+4] - times[resume], .08)

    def test_cancel_provider_error_and_interim_timeout(self):
        self.capture.cancelled = lambda: True
        with self.assertRaises(provider.Cancelled):
            self.run_stream([])
        self.capture.cancelled = lambda: False
        self.push.return_value = -1
        with self.assertRaises(provider.Unavailable):
            self.run_stream([])
        self.push.return_value = 0
        self.caption("爬树")
        self.assertEqual(self.run_stream([bytes(3200), b""]), "")

    def test_untranscribed_late_audio_cannot_commit_earlier_words(self):
        self.caption("爬树", True)
        self.assertEqual(self.run_stream([b"xy" * 1600, b""]), "")

    def test_final_read_only_question_tolerates_noisy_release_after_revision_window(self):
        def chunks():
            self.caption("我。", True)
            yield bytes(3200)
            self.caption("是谁？", True, turn=2)
            yield b"xy" * 1600
            yield b""
        self.assertEqual(self.run_stream(chunks()), "我。是谁？")
        self.assertGreaterEqual(self.now, 11.65)

    def test_new_partial_after_complete_question_still_prevents_readback(self):
        def chunks():
            self.caption("我在哪？", True)
            yield b"xy" * 1600
            self.caption("不用了", turn=2)
            yield bytes(3200)
            yield b""
        self.assertEqual(self.run_stream(chunks()), "")

    def test_stream_survives_long_pause_and_new_caption_until_release(self):
        def chunks():
            self.caption("我", True)
            for _ in range(240):
                yield bytes(3200)
            self.assertEqual(self.partial.call_args.args, ("我",))
            yield b"xy" * 1600
            yield bytes(3200)
            self.caption("在", turn=2)
            yield bytes(3200)
            self.caption("在哪？", True, turn=2)
            yield bytes(3200)
            self.assertEqual(self.partial.call_args.args, ("我在哪？",))
            yield b""
        self.assertEqual(self.run_stream(chunks()), "我在哪？")

    def test_incomplete_correction_vetoes_prior_positive(self):
        def chunks():
            self.caption("爬树", True)
            yield bytes(3200)
            self.caption("别爬", turn=2)
            yield bytes(3200)
            yield b""
        self.assertEqual(self.run_stream(chunks()), "")

    def test_missing_segment_still_rejects_turn(self):
        self.caption("爬树", True)
        self.caption("别爬", True, turn=3)
        with self.assertRaises(provider.Ambiguous):
            self.capture.check()

    def test_late_negative_during_tail_cancels_an_early_positive(self):
        def push(frame, *args):
            if self.push.call_count == 8:
                self.caption("爬树", True)
            if self.push.call_count == 19:
                self.caption("不爬了", turn=2)
            return 0
        self.push.side_effect = push
        self.assertEqual(self.run_stream([b"xy" * 1600, b""]), "")

    def test_delivery_does_not_wait_for_leave(self):
        done = Event()
        leaving = Event()
        released = Event()

        @contextmanager
        def session(cancelled, streaming):
            capture = Mock()
            capture.stream.return_value = "爬树"
            yield capture, self.connection
            leaving.set()
            done.wait(2)
            released.set()

        with patch.object(provider, "_connected", session):
            try:
                self.assertEqual(provider.transcribe_stream(None, lambda: False, self.partial), "爬树")
                self.assertTrue(leaving.wait(1))
                self.assertFalse(released.is_set())
            finally:
                done.set()
                self.assertTrue(released.wait(1))
