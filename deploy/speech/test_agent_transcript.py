"""Offline tests for the RTC Agent's two caption wire formats."""

import base64
import json
import unittest

from speech.agent_transcript import Transcript


def message(**changes):
    return json.dumps({
        "object": "user.transcription", "user_id": "42", "turn_id": 2,
        "stream_id": 0, "text": "爬树", "final": True, **changes,
    }, ensure_ascii=False).encode()


def fragments(data, key=b"A-9"):
    encoded = base64.b64encode(data)
    return (key + b"|001|???|" + encoded[:19],
            key + b"|002|???|" + encoded[19:34],
            key + b"|003|003|" + encoded[34:])


class AgentTranscriptTests(unittest.TestCase):
    def test_speaker_and_object_are_distinct_from_rtc_publisher(self):
        for uid in (False, 42.0, "042", "0", 0, None, 2**32):
            with self.subTest(uid=uid), self.assertRaises(ValueError):
                Transcript(uid)
        t = Transcript("42")
        for uid in (17, "17", "042", None, 42.0, True, [42]):
            t.push(message(user_id=uid))
        for obj in ("assistant.transcription", "message.metrics", "message.interrupt", "turn.finished"):
            t.push(message(object=obj))
        self.assertEqual((t.text(), t.final()), ("", ""))
        t.push(message(user_id=42))
        t.push(message(object="assistant.transcription", text="上桥"))
        self.assertEqual(t.final(), "爬树")

    def test_revised_hypotheses_replace_instead_of_appending(self):
        t = Transcript(42)
        for text in ("怕", "爬", "爬树"):
            t.push(message(text=text, final=False))
            self.assertEqual(t.text(), text)
            self.assertEqual(t.final(), "")
        t.push(message(text="不要爬树"))
        t.push(message(text="不要爬树"))
        self.assertEqual(t.final(), "不要爬树")

    def test_conflicting_final_incomplete_correction_and_mixed_turns_poison_clip(self):
        for update in (message(text="不爬树"), message(final=False), message(turn_id=3),
                       message(stream_id=1), message(turn_id=1, final=False)):
            t = Transcript(42)
            t.push(message())
            with self.assertRaises(ValueError):
                t.push(update)
            self.assertEqual((t.text(), t.final()), ("", ""))
            with self.assertRaises(ValueError):
                t.push(message())

    def test_continuous_speech_retains_complete_ordered_segments_only(self):
        t = Transcript(42, continuous=True)
        t.push(message(text="我"))
        t.push(message(text="我"))
        t.push(message(turn_id=3, text="在", final=False))
        self.assertEqual((t.text(), t.final()), ("我在", ""))
        t.push(message(turn_id=3, text="在哪"))
        t.push(message(turn_id=3, stream_id=1, text="里？"))
        self.assertEqual(t.final(), "我在哪里？")
        with self.assertRaises(ValueError):
            t.push(message(turn_id=2, text="爬树"))
        self.assertEqual((t.text(), t.final()), ("", ""))

    def test_continuous_speech_never_discards_veto_or_reuses_positive_prefix(self):
        for invalid in (message(turn_id=4), message(text="另一个定稿"), message(turn_id=3, text="人"*2047)):
            t = Transcript(42, continuous=True)
            t.push(message())
            with self.assertRaises(ValueError):
                t.push(invalid)
            self.assertEqual(t.final(), "")
        t = Transcript(42, continuous=True)
        t.push(message(text="爬树"))
        t.push(message(turn_id=3, text="不爬了"))
        self.assertEqual(t.final(), "爬树不爬了")
        t.push(message(turn_id=4, text=""))
        self.assertEqual(t.final(), "")

    def test_long_press_revisions_accumulate_without_cutting_off_a_late_veto(self):
        t = Transcript(42, continuous=True)
        t.push(message(text="爬树"))
        for turn in range(3, 33):
            t.push(message(turn_id=turn, text="风", final=False))
            self.assertEqual(t.final(), "")
            t.push(message(turn_id=turn, text="风雨交加，远处的灯光在树林间若隐若现。"))
        t.push(message(turn_id=33, text="算了，别爬了。"))
        self.assertEqual(t.final(), "爬树" + "风雨交加，远处的灯光在树林间若隐若现。" * 30 + "算了，别爬了。")
        t = Transcript(42, continuous=True)
        t.push(message(text="🏮" * 1024))
        self.assertEqual(t.final(), "🏮" * 1024)
        with self.assertRaises(ValueError):
            t.push(message(turn_id=3, text="停"))
        self.assertEqual(t.final(), "")

    def test_interleaved_out_of_order_fragments_and_duplicates(self):
        user = fragments(message(text="看 木牌🏮"))
        bot = fragments(message(object="assistant.transcription", text="踏上吊桥"), b"reply")
        t = Transcript(42)
        for payload in (bot[1], user[2], user[2], user[0], bot[2], user[1]):
            t.push(payload)
            self.assertEqual(t.final(), "")
        self.assertEqual(t.text(), "看 木牌🏮")
        t.push(bot[0])
        self.assertEqual(t.final(), "看 木牌🏮")
        t.push(b"new|1|2|e30")
        self.assertEqual(t.final(), "")

    def test_broken_fragment_cannot_reveal_a_previous_command(self):
        for packets in (
            (b"a|0|1|e30=",), (b"a|1|65|YQ==",), (b"a|2|1|AA==",),
            (b"a|1|1|!!!",), (b"a|1|1|/w==",), (b"a|1|1|AAA",),
            (b"a|1|2|ab", b"a|1|2|cd"), (b"a|1|2|ab", b"a|2|3|cd"),
            (b"a|3|???|ab", b"a|1|2|cd"), (b"a|1|2|" + b"A" * 12000, b"a|2|2|" + b"A" * 12000),
            tuple(str(i).encode() + b"|1|2|AA" for i in range(9)),
        ):
            t = Transcript(42)
            t.push(message())
            with self.assertRaises(ValueError):
                for packet in packets:
                    t.push(packet)
            self.assertEqual(t.final(), "")

    def test_invalid_data_never_becomes_a_command(self):
        for bad in (message(final=1), message(turn_id=True), message(stream_id=None),
                    message(text="树\n上"), message(text="🏮" * 81), message(text={}),
                    message()[:-1] + b',"final":false}', b"", b"[]", b"{" * 16385,
                    b'{"data":' + b"[" * 2000, b"\x00", "爬树"):
            with self.assertRaises(ValueError):
                Transcript(42).push(bad)
        t = Transcript(42)
        t.push(bytearray(message(text="读|这|个|牌子")))
        self.assertEqual(t.final(), "读|这|个|牌子")
