"""Check opt-in and the lifetime of invitations without a live database."""

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from world import tide_chart as chart
from world import tide_service as story


class ChartParticipation(TestCase):
    def setUp(self):
        room = SimpleNamespace(pk=91)

        def player(pk):
            return SimpleNamespace(
                pk=pk, key=f"旅人{pk}", location=room, msg=Mock(),
                db=SimpleNamespace(tide_chart_marks=None, tide_chart_active=None),
                ndb=SimpleNamespace(tide_offers=None, tide_visit=None, tide_last_line=None),
                has_account=True,
            )

        self.a, self.b = player(1), player(2)
        self.enterContext(patch.object(story, "_room", return_value="风暴海崖"))
        self.enterContext(patch.object(story, "_peers", side_effect=lambda who: [self.b if who is self.a else self.a]))
        self.time = self.enterContext(patch.object(story, "monotonic", return_value=0))
        story.act(self.a, "status")
        story.observed(self.a, "看 古井")
        story.act(self.a, "trace")

    def test_no_accidental_entry_or_invitation(self):
        story.observed(self.b, "看 古井")
        story.act(self.a, "show")
        self.b.msg.assert_not_called()
        for request in ("trace", "copy", "down", "replay"):
            story.act(self.b, request)
        self.assertFalse(story.active(self.b))
        self.assertEqual(story.read_marks(self.b), 0)
        snapshot = {"actions": ["爬树"], "players": ["旅人1"]}
        story.add_voice_actions(self.b, snapshot)
        self.assertEqual(snapshot["actions"], ["爬树", "听海图"])

    def test_offer_expires_or_is_revoked_on_either_departure(self):
        story.act(self.b, "status")
        for event in ("time", "a", "b", "pause"):
            with self.subTest(event=event):
                story.act(self.a, "show")
                self.assertTrue(story._pending(self.b, "copy"))
                if event == "time":
                    self.time.return_value += 120
                elif event == "pause":
                    story.act(self.a, "pause")
                    story.act(self.a, "status")
                else:
                    story.leave(getattr(self, event))
                story.act(self.b, "copy")
                self.assertFalse(story.read_marks(self.b) & chart.RUBBING)
        story.act(self.a, "show")
        story.act(self.b, "copy")
        self.assertEqual(story.read_marks(self.b), chart.COPIED | chart.RUBBING)
        self.assertFalse(story._pending(self.b, "copy"))

    def test_replay_does_not_resume(self):
        last = self.a.msg.call_args.args[0]
        story.act(self.a, "pause")
        story.act(self.a, "replay")
        self.assertEqual(self.a.msg.call_args.args[0], last)
        self.assertFalse(story.active(self.a))
        story.observed(self.a, "读 木牌")
        self.assertEqual(story.read_marks(self.a), chart.WELL | chart.RUBBING)
