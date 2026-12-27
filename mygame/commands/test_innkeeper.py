"""Exercise the innkeeper in an isolated Evennia test world without network calls."""

from unittest.mock import patch

from evennia.utils.test_resources import EvenniaCommandTest
from twisted.internet.defer import Deferred, succeed

from commands.innkeeper import CmdInnkeeper
from typeclasses.ai_npc import Innkeeper, ensure_innkeeper


class TestInnkeeper(EvenniaCommandTest):
    def setUp(self):
        super().setUp()
        self.api_key = self.enterContext(patch("world.deepseek.api_key", return_value="test-key"))
        self.reply = self.enterContext(
            patch("world.deepseek.reply", side_effect=lambda messages, key: succeed("临河房三十文。"))
        )
        self.room2.key = "The Evennia Inn"

    def ask(self, text, caller=None):
        return self.call(CmdInnkeeper(), text, caller=caller, cmdstring="掌柜", raw_string=f"掌柜 {text}")

    def last_messages(self):
        args, kwargs = self.reply.call_args
        return args[0] if args else kwargs["messages"]

    def test_placement(self):
        self.room2.key = "Other"
        self.assertIsNone(ensure_innkeeper())
        self.room2.key = "The Evennia Inn"
        npc = ensure_innkeeper()
        self.assertIsInstance(npc, Innkeeper)
        self.assertEqual(npc.location, self.room2)
        self.assertEqual(ensure_innkeeper(), npc)
        self.assertEqual([obj for obj in self.room2.contents if isinstance(obj, Innkeeper)], [npc])

    def test_missing_key(self):
        ensure_innkeeper()
        self.api_key.return_value = ""
        self.assertIn("配置掌柜密钥.command", self.ask("有人吗？"))
        self.reply.assert_not_called()

    def test_private_history_and_clear(self):
        ensure_innkeeper()
        self.assertIn("掌柜", CmdInnkeeper.aliases)
        with patch.object(self.char2, "msg") as bystander:
            response = self.call(CmdInnkeeper(), "掌柜 我叫阿舟，住宿多少钱？")
            self.assertIn("临河房三十文。", response)
            bystander.assert_not_called()
        self.ask("我叫什么？")
        messages = self.last_messages()
        self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
        self.assertIn("阿舟", messages[1]["content"])
        self.assertIn("三十文", messages[2]["content"])
        self.ask("你好", caller=self.char2)
        self.assertEqual([m["role"] for m in self.last_messages()], ["system", "user"])
        self.ask("/clear")
        self.assertEqual(self.reply.call_count, 3)
        self.ask("还记得我吗？")
        self.assertEqual([m["role"] for m in self.last_messages()], ["system", "user"])

    def test_single_pending_request_per_character(self):
        ensure_innkeeper()
        pending = Deferred()
        self.reply.side_effect = [pending, succeed("客官请进。"), succeed("还有空房。")]
        self.ask("住店")
        self.ask("住店")
        self.assertEqual(self.reply.call_count, 1)
        self.assertIn("客官请进", self.ask("有人吗？", caller=self.char2))
        pending.callback("请进。")
        self.assertIn("还有空房", self.ask("还有空房吗？"))

    def test_directions_are_chinese_on_both_maps(self):
        self.room2.key = "临河客栈"
        self.assertEqual(ensure_innkeeper().location, self.room2)
        for label in ("Intro", "序章"):
            self.char1.location.key = label
            self.ask("怎么去客栈？")
            prompt = self.last_messages()[0]["content"]
            self.assertIn("客人当前在序章", prompt)
            self.assertIn("「开始」", prompt)
            self.assertNotRegex(prompt, r"[A-Za-z]")

    def test_legacy_directions_are_localized_before_display_and_recall(self):
        ensure_innkeeper()
        self.reply.side_effect = lambda *_: succeed("客官还在Intro，输入 begin 去海崖，再 climb tree。")
        expected = "客官还在序章，输入 开始 去海崖，再 爬树。"
        self.assertIn(expected, self.ask("如何去客栈？"))
        self.assertEqual(self.char1.ndb.innkeeper_history[-1]["content"], expected)
