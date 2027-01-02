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

    def test_oracle_name_in_help_and_replies_preserves_player_words(self):
        from commands.chinese import HELP

        for notice in (HELP["掌柜"], self.call(CmdInnkeeper(), "")):
            self.assertIn("潮汐神谕的云端服务", notice)
            self.assertIn("最近六轮对话", notice)
            self.assertNotIn("深度求索", notice)
        ensure_innkeeper()
        self.reply.side_effect = lambda *_: succeed("这里的人称它为DeepSeek。")
        self.assertIn("这里的人称它为潮汐神谕。", self.ask("深度求索是什么？"))
        self.assertEqual(self.last_messages()[-1]["content"], "深度求索是什么？")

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
        self.assertEqual(self.char1.ndb.npc_history[ensure_innkeeper().id][-1]["content"], expected)


class TestNPCDialogue(EvenniaCommandTest):
    """Use real game objects with only the provider replaced."""

    def setUp(self):
        super().setUp()
        from evennia import create_object
        from world.tutorial.mob import Mob

        self.room2.key = "临河客栈"
        self.keeper = ensure_innkeeper()
        self.ghost = create_object(Mob, key="幽灵", aliases=["鬼魂"], location=self.room1)
        self.ghost.db.is_dead = False
        self.enterContext(patch("world.deepseek.api_key", return_value="test-key"))
        self.reply = self.enterContext(patch(
            "world.deepseek.reply", side_effect=lambda messages, key: succeed("雾里的誓言还在。")
        ))

    def talk(self, text, verb="对话", caller=None):
        return self.call(CmdInnkeeper(), text, caller=caller, cmdstring=verb,
                         raw_string=f"{verb} {text}")

    def test_visible_targets_and_command_routing(self):
        from commands.default_cmdsets import CharacterCmdSet
        from server.conf.cmdparser import cmdparser

        self.assertIn("幽灵", self.talk(""))
        for line in ("对话 幽灵 你好", "幽灵，你好", "掌柜，住店", "talk 鬼魂 你好"):
            found = cmdparser(line, CharacterCmdSet(), self.char1)
            self.assertEqual(len(found), 1)
            self.assertIsInstance(found[0][2], CmdInnkeeper)
        self.talk(f"{self.char2.key} 你好")
        self.ghost.db.is_dead = True
        self.assertNotIn("幽灵", self.talk(""))
        self.talk("幽灵 你好")
        self.ghost.db.is_dead = False
        self.ghost.location = self.room2
        self.talk("你好", "幽灵")
        self.reply.assert_not_called()
        self.assertIn("掌柜传音", self.talk("掌柜 你好"))

    def test_per_npc_and_per_character_history(self):
        with patch.object(self.char2, "msg") as bystander:
            self.assertIn("幽灵说", self.talk("你在守护什么？", "幽灵"))
            self.assertIn("守卫幽灵", self.reply.call_args.args[0][0]["content"])
            self.talk("掌柜 有空房吗")
            messages = self.reply.call_args.args[0]
            self.assertEqual(len(messages), 2)
            self.assertIn("临河客栈的掌柜", messages[0]["content"])
            self.talk("鬼魂＝你还记得吗")
            self.assertEqual(self.reply.call_args.args[0][1]["content"], "你在守护什么？")
            bystander.assert_not_called()
        self.talk("幽灵 你好", caller=self.char2)
        self.assertEqual(len(self.reply.call_args.args[0]), 2)
        self.talk("幽灵 清空记忆")
        self.assertIn(self.keeper.id, self.char1.ndb.npc_history)
        self.assertNotIn(self.ghost.id, self.char1.ndb.npc_history)
        self.assertIn(self.ghost.id, self.char2.ndb.npc_history)

    def test_no_actions_and_no_late_reply(self):
        pending = Deferred()
        self.reply.side_effect = [pending, succeed("攻击 幽灵")]
        self.ghost.db.health = 14
        with patch.object(self.char1, "execute_cmd") as execute, patch.object(self.ghost, "do_attack") as attack:
            self.talk("幽灵 你能离开吗")
            self.talk("掌柜 你好")
            self.assertEqual(self.reply.call_count, 1)
            self.ghost.location = self.room2
            with patch.object(self.char1, "msg") as output:
                pending.callback("不该送达的回复")
                self.assertNotIn("不该送达的回复", str(output.call_args_list))
            self.assertFalse(self.char1.ndb.npc_history)
            self.ghost.location = self.room1
            self.assertIn("攻击 幽灵", self.talk("幽灵 你在做什么"))
            self.assertEqual(self.ghost.db.health, 14)
            execute.assert_not_called()
            attack.assert_not_called()

    def test_new_npc_and_six_turn_limit(self):
        from evennia import create_object
        from typeclasses.ai_npc import DeepSeekNPC

        traveller = create_object(DeepSeekNPC, key="旅人", location=self.room1)
        traveller.db.prompt_prefix = "你是从海上归来的渔夫。"
        for i in range(8):
            self.assertIn("旅人说", self.talk(f"旅人 问题{i}"))
        self.assertIn("渔夫", self.reply.call_args.args[0][0]["content"])
        self.assertEqual(len(self.reply.call_args.args[0]), 14)
        history = self.char1.ndb.npc_history[traveller.id]
        self.assertEqual(len(history), 12)
        self.assertEqual(history[0]["content"], "问题2")

    def test_production_limits_and_missing_key(self):
        import os
        from evennia.server.models import ServerConfig

        with patch.dict(os.environ, EVENNIA_PRODUCTION="1", DEEPSEEK_DAILY_LIMIT="2"):
            with patch("world.deepseek.api_key", return_value=""):
                self.assertIn("生者，退下", self.talk("幽灵 你好"))
                self.reply.assert_not_called()
            with patch("world.deepseek.monotonic", side_effect=[10, 11, 17, 32]):
                self.talk("幽灵 你好")
                self.assertIn("稍等", self.talk("掌柜 你好"))
                self.talk("掌柜 你好")
                self.assertIn("次数已用完", self.talk("幽灵 你好"))
            self.assertEqual(self.reply.call_count, 2)
            self.assertEqual(ServerConfig.objects.conf("npc_deepseek_usage")["count"], 2)

    def test_invalid_or_failed_turn_preserves_history(self):
        from twisted.internet.defer import fail
        from world.deepseek import ChatError

        self.talk("幽灵 " + "字" * 501)
        self.reply.assert_not_called()
        self.reply.side_effect = [fail(ChatError("稍后再试")), succeed("我听到了。")]
        self.assertIn("稍后再试", self.talk("幽灵 第一次"))
        self.assertFalse(self.char1.ndb.dialogue_busy)
        self.assertIn("我听到了", self.talk("幽灵 第二次"))
        self.assertEqual(len(self.reply.call_args.args[0]), 2)

    def test_provider_contract_without_network(self):
        import json
        import os
        from world import deepseek

        with patch("world.deepseek.HTTPSConnection") as server, patch.dict(
            os.environ, EVENNIA_PRODUCTION="1"
        ):
            response = server.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(
                {"choices": [{"message": {"content": "我在守卫古堡。"}}]}
            ).encode()
            messages = [{"role": "user", "content": "你在守卫什么？"}]
            self.assertEqual(deepseek._request(messages, "dummy"), "我在守卫古堡。")
            server.assert_called_once_with("api.deepseek.com", timeout=25)
            args, kwargs = server.return_value.request.call_args
            self.assertEqual(args, ("POST", "/chat/completions"))
            payload = json.loads(kwargs["body"])
            self.assertEqual(payload["messages"], messages)
            self.assertEqual(payload["model"], "deepseek-flash")
            self.assertEqual(kwargs["headers"]["Authorization"], "Bearer dummy")
            response.status = 402
            with self.assertRaisesRegex(deepseek.ChatError, "^智能对话暂时不可用"):
                deepseek._request(messages, "dummy")
