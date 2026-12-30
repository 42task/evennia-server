"""Run without a world or database using DJANGO_SETTINGS_MODULE=evennia.settings_default."""

import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from evennia.server.portal.wire_formats.evennia_v1 import EvenniaV1Format

from world.story_links import send_hint


class TestStoryLinks(TestCase):
    def setUp(self):
        self.format = EvenniaV1Format()
        self.board = SimpleNamespace(protocol_key="websocket", logged_in=True,
                                     protocol_flags={}, coast_links=True)
        self.character = Mock()
        self.character.sessions.all.return_value = [self.board]

    def html(self, text, *commands):
        send_hint(self.character, text, *commands)
        encoded, binary = self.format.encode_text(self.character.msg.call_args.args[0])
        self.assertFalse(binary)
        return json.loads(encoded)[1][0]

    def test_mxp_preserves_command_and_display(self):
        for command in ("看", "提示", "点燃 木片", "移动 红根 左", "掌柜 有什么趁手的武器？"):
            with self.subTest(command=command):
                result = self.html(f"输入 |w{command}|n。", command)
                self.assertIn(f'[&quot;{command}&quot;],{{}});return false;">[{command}]</a>', result)
                self.assertIn('<span class="color-015"><a id="mxplink" href="#"', result)
        self.assertEqual(self.html("输入「看」或「提示」。", "看", "提示").count('id="mxplink"'), 2)

    def test_literal_labels_and_scene_words_are_not_commands(self):
        result = self.html("[公共]【私信】【队伍】[看] |w桥心|n。|w密道|n露了出来，输入 |w密道|n。", "密道")
        self.assertEqual(result.count('id="mxplink"'), 1)
        self.assertIn("[公共]【私信】【队伍】[看]", result)
        self.assertIn("桥心</span>", result)
        self.assertIn("密道</span>露了出来", result)
        self.assertNotIn("mxplink", self.html("试试 |w看|n 或「提示」。"))

    def test_other_sessions_on_same_character_keep_original_message(self):
        original = "抓牢绳索。输入 |w东|n 或 |w西|n。"
        others = [SimpleNamespace(protocol_key=kind, logged_in=active, protocol_flags=flags,
                                  coast_links=links) for kind, active, flags, links in (
            ("websocket", True, {}, False), ("websocket", True, {}, "true"),
            ("websocket", False, {}, True), ("websocket", True, {"RAW": True}, True),
            ("websocket", True, {"SCREENREADER": True}, True), ("rokid-glasses", True, {}, True),
        )]
        self.character.sessions.all.return_value = [self.board, *others]
        send_hint(self.character, original, "东", "西")
        first, second = self.character.msg.call_args_list
        self.assertEqual(first.kwargs["session"], [self.board])
        self.assertIn("|w|lc东|lt[东]|le|n", first.args[0])
        self.assertEqual(second.args, (original,))
        self.assertEqual(second.kwargs["session"], others)

    def test_request_capability_preserves_voice_argument(self):
        raw = b'["coast_room",["voice"],{"links":true}]'
        args, kwargs = self.format.decode_incoming(raw, False)["coast_room"]
        self.assertEqual(args, ["voice"])
        self.assertIs(kwargs["links"], True)
