"""Run with python -m unittest world.test_tide_chart. No Evennia or database."""

from unittest import TestCase

from world import tide_chart as chart

SHORE = "风暴海崖"
YARD = "临河客栈外"
INN = "临河客栈"
OBSERVATIONS = ((SHORE, "看 古井"), (SHORE, "读 木牌"), (INN, "看 掌柜"), (INN, "看 店主"))
VERSE = "井水在下，铁链向水。"


class TestTideChart(TestCase):
    def test_journal_matches_unity_and_rejects_impossible_states(self):
        fields = (
            chart.WELL, chart.SIGN, chart.LEDGER, chart.RUBBING, chart.FRAGMENT, chart.WARNING,
            chart.JOINED, chart.REVEALED, chart.SECRET, chart.CREDIT, chart.COPIED, chart.TOLD,
        )
        self.assertEqual(fields, tuple(1 << i for i in range(12)))
        for invalid in (None, False, True, -1, 1.0, "1", [], {}, 4096, 8192, 4095,
                        chart.COPIED, chart.TOLD, chart.FRAGMENT, chart.WARNING, chart.RUBBING,
                        chart.JOINED, chart.REVEALED, chart.SECRET, chart.CREDIT):
            with self.subTest(invalid=invalid):
                self.assertFalse(chart.validate(invalid))
                with self.assertRaises(ValueError):
                    chart.perform(invalid, INN, "status")
                with self.assertRaises(ValueError):
                    chart.observe(invalid, SHORE, "看 古井")

        # Explore all orderings, including a personal discovery after accepting a copy.
        reached = {0}
        pending = [0]
        while pending:
            marks = pending.pop()
            successors = [chart.observe(marks, place, verb) for place, verb in OBSERVATIONS]
            successors.append(chart.perform(marks, SHORE, "trace"))
            for action in ("mark", "keeper", "down", "maid", "secret", "credit", "copy", "learn"):
                successors.append(chart.perform(marks, INN, action))
            for updated, _ in successors:
                self.assertEqual(updated & marks, marks)
                self.assertTrue(chart.validate(updated))
                if updated not in reached:
                    reached.add(updated)
                    pending.append(updated)
        self.assertSetEqual(reached, {i for i in range(4096) if chart.validate(i)})

    def test_only_verified_room_observations_unlock_actions(self):
        for place, verb in OBSERVATIONS:
            self.assertEqual(chart.observe(0, YARD, verb), (0, None))
            self.assertEqual(chart.observe(0, place, "说 " + verb), (0, None))
        self.assertEqual(chart.observe(0, SHORE, "看 木牌"), (0, None))
        marks, hint = chart.observe(0, INN, "看 店主")
        self.assertEqual(marks, 0)
        self.assertIn("看掌柜", hint)
        for action in ("trace", "mark", "keeper", "puzzle", "up", "right", "down",
                       "left", "maid", "secret", "credit", "unknown"):
            for place in (INN, SHORE):
                updated, line = chart.perform(marks, place, action)
                self.assertEqual(updated, 0)
                self.assertNotIn("阿澜", line)
                self.assertNotIn(VERSE, line)
        for (place, verb), flag, clue in zip(
            OBSERVATIONS, (chart.WELL, chart.SIGN, chart.LEDGER), ("拓印井沿", "读刻痕", "问掌柜海图")
        ):
            marks, hint = chart.observe(marks, place, verb)
            self.assertTrue(marks & flag)
            self.assertIn(clue, hint)
            self.assertEqual(chart.observe(marks, place, verb), (marks, None))
        self.assertEqual(chart.observe(marks, INN, "看 店主"), (marks, None))
        self.assertEqual(chart.perform(marks, INN, "trace")[0], marks)
        self.assertEqual(chart.perform(marks, SHORE, "keeper")[0], marks)

    def test_solo_journey_can_be_completed_by_ear(self):
        marks, line = chart.perform(0, SHORE, "status")
        self.assertIn("看古井", line)
        marks, hint = chart.observe(marks, SHORE, "看 古井")
        self.assertIn("听海图", hint)
        marks, line = chart.perform(marks, SHORE, "trace")
        for word in ("井沿拓印", "读木牌", "爬树", "「北」", "进店", "看掌柜"):
            self.assertIn(word, line)
        self.assertFalse(marks & (chart.SIGN | chart.WARNING))
        self.assertIn("进店", chart.perform(marks, YARD, "status")[1])
        marks, _ = chart.observe(marks, INN, "看 掌柜")
        marks, line = chart.perform(marks, INN, "keeper")
        self.assertEqual(line.splitlines()[0], "掌柜说：「这圈石纹我认得。拿去，替我找找画这张图的人。」")
        self.assertIn("半张旧海图", line)
        self.assertIn("拼海图", line)
        self.assertEqual(chart.perform(marks, INN, "keeper")[0], marks)
        report = chart.perform(marks, INN, "status")
        self.assertEqual(report, chart.perform(marks, INN, "repeat"))
        for word in ("古井", "井沿拓印", "铁链", "半张旧海图", "半圈井沿"):
            self.assertIn(word, report[1])
        updated, question = chart.perform(marks, INN, "puzzle")
        self.assertEqual(updated, marks)
        self.assertIn("水桶", question)
        self.assertNotIn(VERSE, question)
        for direction in "上右下左":
            self.assertIn("铁链朝" + direction, question)
        for action, clue in (("up", "浪纹断成两截"), ("left", "拖进海里"), ("right", "横穿了酒馆")):
            updated, line = chart.perform(marks, INN, action)
            self.assertEqual(updated, marks)
            self.assertIn(clue, line)
            self.assertEqual(chart.perform(marks, INN, "status"), report)
        marks, line = chart.perform(marks, INN, "down")
        self.assertTrue(marks & chart.JOINED)
        for word in ("风暴海崖", "临河客栈", "托盘", "一支笔", "问侍者"):
            self.assertIn(word, line)
        self.assertNotIn("阿澜", line)
        self.assertEqual(chart.perform(marks, SHORE, "maid")[0], marks)
        self.assertEqual(chart.perform(marks, INN, "credit")[0], marks)
        self.assertEqual(chart.perform(marks, INN, "learn")[0], marks)
        self.assertEqual(chart.perform(marks, INN, "left")[0], marks)
        marks, line = chart.perform(marks, INN, "maid")
        self.assertEqual(line.splitlines()[0], "阿澜说：「认出我的笔迹了？我是阿澜。那年风暴里，只有半张图上了岸。」")
        self.check_endings(marks, line)

    def check_endings(self, marks, line):
        self.assertTrue(marks & chart.REVEALED)
        self.assertFalse(marks & (chart.CREDIT | chart.SECRET))
        self.assertIn("替她保密", line)
        self.assertIn("记下绘图人", line)
        self.assertIn("想好了吗", chart.perform(marks, INN, "maid")[1])
        endings = (
            ("secret", chart.SECRET, "你已经替她保密，海图上没有署名。",
             "阿澜说：「嘘，还是叫我小二。你的茶，我留在老位子。」", "从来没夹过"),
            ("credit", chart.CREDIT, "你已经记下绘图人，阿澜。",
             "阿澜说：「你把我的名字写在海图上了？那下一张，我亲自来画。」", "阿澜"),
        )
        for intent, flag, decision, greeting, keeper in endings:
            with self.subTest(ending=intent, marks=marks):
                saved, line = chart.perform(marks, INN, intent)
                self.assertEqual(saved, marks | flag)
                self.assertIn(decision, line)
                for retry in ("secret", "credit"):
                    self.assertEqual(chart.perform(saved, INN, retry)[0], saved)
                self.assertIn(decision, chart.perform(saved, SHORE, "status")[1])
                self.assertIn(keeper, chart.perform(saved, INN, "keeper")[1].splitlines()[0])
                self.assertEqual(chart.perform(saved, INN, "maid")[1].splitlines()[0], greeting)
                self.assertFalse(chart.validate(saved | chart.CREDIT | chart.SECRET))

    def test_inn_first_and_optional_inscription(self):
        marks, _ = chart.observe(0, INN, "看 掌柜")
        marks, line = chart.perform(marks, INN, "keeper")
        for word in ("押了三夜", "出店", "「南」", "看古井"):
            self.assertIn(word, line)
        updated, line = chart.perform(marks, INN, "maid")
        self.assertEqual(marks, updated)
        self.assertTrue(line.startswith("侍者说：「"))
        self.assertIn("古井", line)
        marks, _ = chart.observe(marks, SHORE, "读 木牌")
        self.assertNotIn(VERSE, chart.perform(marks, SHORE, "status")[1])
        marks, line = chart.perform(marks, SHORE, "mark")
        self.assertIn(VERSE, line)
        self.assertTrue(marks & chart.WARNING)
        marks, _ = chart.observe(marks, SHORE, "看 古井")
        marks, _ = chart.perform(marks, SHORE, "trace")
        for action in ("copy", "learn", "trace", "mark", "maid"):
            self.assertEqual(chart.perform(marks, SHORE, action)[0], marks)
        self.assertFalse(marks & (chart.COPIED | chart.TOLD))
        self.assertIn(VERSE, chart.perform(marks, SHORE, "puzzle")[1])
        marks, line = chart.perform(marks, SHORE, "down")
        self.assertIn("爬树", line)
        self.assertIn("问侍者", line)

    def test_shared_clues_still_require_ledger_puzzle_and_consent(self):
        marks, line = chart.perform(0, INN, "learn")
        self.assertEqual(marks, chart.WARNING | chart.TOLD)
        self.assertIn("耳语", line)
        self.assertIn(VERSE, line)
        marks, line = chart.perform(marks, INN, "copy")
        self.assertIn("照描", line)
        self.assertEqual(marks, chart.WARNING | chart.TOLD | chart.RUBBING | chart.COPIED)
        for action in ("learn", "copy", "keeper", "puzzle", "down", "maid", "secret", "credit"):
            self.assertEqual(chart.perform(marks, INN, action)[0], marks)
        marks, _ = chart.observe(marks, INN, "看 掌柜")
        marks, _ = chart.perform(marks, INN, "keeper")
        self.assertFalse(marks & (chart.JOINED | chart.REVEALED))
        self.assertIn("侍者说：「", chart.perform(marks, INN, "maid")[1])
        marks, _ = chart.perform(marks, INN, "down")
        marks, line = chart.perform(marks, INN, "maid")
        self.assertEqual(line.splitlines()[0], "阿澜说：「两个人，竟把海路找回来了。我叫阿澜，图是我画的。」")
        self.check_endings(marks, line)

    def test_status_respects_every_discovery_and_needs_no_screen(self):
        for marks in range(4096):
            if not chart.validate(marks):
                continue
            unchanged, words = chart.perform(marks, INN, "status")
            self.assertEqual(unchanged, marks)
            self.assertEqual("托盘" in words, bool(marks & chart.JOINED))
            self.assertEqual(VERSE in words, bool(marks & chart.WARNING))
            if not marks & chart.REVEALED:
                self.assertNotIn("阿澜", words)
            for token in ("点击", "按钮", "屏幕", "手柄", "图中", "|", "<", ">"):
                self.assertNotIn(token, words)
