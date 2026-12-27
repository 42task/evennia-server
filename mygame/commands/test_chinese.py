"""Regression checks for the localized player interface. No live server or API key."""
from unittest import TestCase
from evennia.utils.ansi import strip_ansi
from evennia.utils.test_resources import EvenniaCommandTest
from commands.default_cmdsets import CharacterCmdSet, UnloggedinCmdSet
from commands.chinese import CmdGuide, CmdInventory, CmdUnknown
from commands.login import CmdConnect, CmdRegister
from server.conf.cmdparser import cmdparser, normalize
from server.conf.serversession import ServerSession, localize
from world.localize import LABELS
from world.story_zh import STORY


class TestStory(TestCase):
    def test_complete_chinese_content(self):
        self.assertEqual(set(LABELS), set(range(2, 67)))
        self.assertEqual(set(STORY), set(LABELS))
        for number, fields in STORY.items():
            for field, value in fields.items():
                lines = value.values() if isinstance(value, dict) else value
                for line in [lines] if isinstance(lines, str) else lines:
                    with self.subTest(number=number, field=field):
                        self.assertNotRegex(strip_ansi(line), r"[a-zA-Z]{2}")

    def test_speech_and_navigation(self):
        for entry, expected in [
            ("向北走", "北"), ("看木牌", "look 木牌"), ("取武器", "get weapon"),
            ("开始", "开始"), ("说 开始", "say 开始"), ("掌柜，能住店吗？", "掌柜 能住店吗？"),
            ("拿 木片", "get 木片"), ("私信/上次", "page/上次"), ("get weapon", "get weapon"),
        ]:
            self.assertEqual(normalize(entry), expected)
        self.assertEqual(localize("Say what?"), "你想说什么？比如「说 你好」。")
        self.assertEqual(localize("你说：「Say what?」"), "你说：「Say what?」")

    def test_login_scope(self):
        session = ServerSession()
        session.logged_in = False
        for line, kind in [("登录 示例 测试", CmdConnect), ("注册 示例 测试", CmdRegister)]:
            results = cmdparser(line, UnloggedinCmdSet(), session)
            self.assertEqual(len(results), 1)
            self.assertIsInstance(results[0][2], kind)


class TestPlayerCommands(EvenniaCommandTest):
    def test_character_commands(self):
        for key, kind in [("帮助", CmdGuide), ("背包", CmdInventory), ("inventory", CmdInventory)]:
            results = cmdparser(key, CharacterCmdSet(), self.char1)
            self.assertEqual(len(results), 1)
            self.assertIsInstance(results[0][2], kind)
        self.assertIn("掌柜", self.call(CmdGuide(), "掌柜"))
        self.assertIn("格挡", self.call(CmdGuide(), "战斗"))
        self.assertIn("公共", self.call(CmdGuide(), "频道"))
        self.assertIn("帮助", self.call(CmdUnknown(), "不存在"))
