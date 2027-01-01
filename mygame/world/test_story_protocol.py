"""Exercise story v1 through real commands, session cleanup and the WebSocket codec.

Run from mygame with evennia test --settings settings.py world.test_story_protocol.
"""

import json
from unittest.mock import patch

from evennia.server.portal.wire_formats.evennia_v1 import EvenniaV1Format
from twisted.internet.defer import succeed

from mini import test_rooms
from server.conf.inputfuncs import coast_room
from server.conf.serversession import ServerSession
from world import parties
from world.story_links import send_hint


class TestStoryProtocol(test_rooms.TestGlassesRooms):
    wire = EvenniaV1Format()

    def negotiate(self):
        self.eye.protocol_key = "websocket"
        request = b'["coast_room",[],{"links":true,"story_v":1}]'
        self.handler.data_in(self.eye, **self.wire.decode_incoming(request, False))
        self.assertIn("coast_room", self.output.call_args.kwargs)
        self.output.reset_mock()

    def line(self, containing="", session=None):
        """Apply the production transport conversion after the fixture's mocked AMP boundary."""
        session = session or self.eye
        frames = []
        for call in self.output.call_args_list:
            if call.args[0] is not session:
                continue
            self.assertNotIn("coast_story", call.kwargs)
            if "text" not in call.kwargs:
                continue
            args, meta = self.handler.clean_senddata(session, dict(call.kwargs))["text"]
            data, binary = self.wire.encode_text(*args, protocol_flags=session.protocol_flags, **meta)
            self.assertFalse(binary)
            kind, [body], fields = json.loads(data)
            self.assertEqual(kind, "text")
            if containing in body:
                frames.append((body, fields))
        self.assertEqual(len(frames), 1, frames)
        return frames[0]

    def test_story_same_character_mixed_sessions_and_link_order(self):
        self.negotiate()
        player = self.eye.puppet
        # Give the same character a links-only client, then a plain-text client.
        older = ServerSession()
        older.init_session("websocket", "192.0.2.3", self.handler)
        older.logged_in, older.account, older.puppet = True, self.eye.account, player
        text = "先输入「看」，再输入「提示」。"
        with patch.object(player.sessions, "all", return_value=[self.eye, older]):
            for links in (True, False):
                coast_room(older, links=links)
                self.output.reset_mock()
                send_hint(player, text, "提示", "不存在", "看")
                html, meta = self.line()
                old_html, old_meta = self.line(session=older)
                self.assertEqual(old_meta, {})
                self.assertEqual(old_html, html if links else text)
                self.assertEqual(html.count('id="mxplink"'), 2)
                story = meta["story"]
                self.assertEqual(story["version"], 1)
                self.assertIs(story["actionable"], True)
                self.assertEqual(story["commands"], ["看", "提示"])
                self.assertEqual([part["command"] for part in story["segments"]
                                  if part["type"] == "command"], story["commands"])

    def test_story_renegotiation_preserves_legacy_metadata(self):
        self.negotiate()
        meta = {"type": "look", "extra": 4}
        for version in (1, True, "1", 1.0, 2, None, 1, 0):
            with self.subTest(version=version):
                coast_room(self.eye, "voice", **({} if version is None else {"story_v": version}))
                self.output.reset_mock()
                self.eye.puppet.msg(("风暴海崖", meta))
                body, fields = self.line()
                self.assertEqual(body, "风暴海崖")
                story = fields.pop("story", None)
                self.assertEqual(fields, {"type": "look", "extra": 4})
                self.assertEqual(meta, fields)
                if type(version) is int and version == 1:
                    self.assertIs(story["isNarration"], True)
                else:
                    self.assertIsNone(story)
        self.negotiate()
        for state in ({"logged_in": False}, {"protocol_key": "telnet"}, {"puppet": None}):
            with self.subTest(state=state), patch.multiple(self.eye, **state):
                self.output.reset_mock()
                self.eye.data_out(text=("风暴海崖", meta))
                self.assertEqual(self.line(), ("风暴海崖", meta))
        foreign = self.join("b")
        with patch.object(self.eye, "account", foreign.account):
            coast_room(self.eye, story_v=1, links=True)
        self.output.reset_mock()
        send_hint(self.eye.puppet, "输入「看」。", "看")
        self.assertEqual(self.line(), ("输入「看」。", {}))

    def test_story_mixed_dialogue_and_command_segments(self):
        self.negotiate()
        # Force the authored fallback with no model call or secret lookup.
        with patch("world.dialogue.deepseek.api_key", return_value=None), \
                patch.dict("os.environ", EVENNIA_PRODUCTION="1"):
            self.send("掌柜 怎么走")
        body, fields = self.line("掌柜指了指地图")
        story = fields["story"]
        self.assertEqual((story["kind"], story["speaker"]), ("dialogue", "innkeeper"))
        self.assertEqual(story["reaction"], "puzzled")
        self.assertNotIn("puzzled", body)
        self.assertEqual(body.count('id="mxplink"'), 2)
        self.assertEqual(story["commands"], ["看", "提示"])
        parts = story["segments"]
        self.assertEqual(parts[0]["type"], "narration")
        self.assertIn("掌柜指了指地图", parts[0]["text"])
        self.assertTrue(any(p["type"] == "speech" and "客官" in p["text"] for p in parts))
        self.assertEqual([p["command"] for p in parts if p["type"] == "command"], story["commands"])
        self.output.reset_mock()
        send_hint(self.eye.puppet, "这里的 [看] 是例子。输入「看」。", "看")
        parts = self.line()[1]["story"]["segments"]
        self.assertEqual(parts[0], {"type": "narration", "text": "这里的 [看] 是例子。输入"})
        self.assertEqual(parts[1], {"type": "command", "text": "[看]", "command": "看"})
        # Story v1 and clickable hints are negotiated independently.
        coast_room(self.eye, story_v=1)
        self.output.reset_mock()
        send_hint(self.eye.puppet, "试试「看」。", "看")
        body, fields = self.line()
        self.assertEqual(body, "试试「看」。")
        self.assertIs(fields["story"]["actionable"], False)
        self.assertEqual(fields["story"]["commands"], [])

    def test_story_chat_keeps_sender_and_cannot_offer_actions(self):
        peer = self.join("b")
        peer.protocol_key = "websocket"
        self.negotiate()
        player, friend = self.eye.puppet, peer.puppet
        parties.invite(player, friend)
        parties.reply(friend, True)
        words = "掌柜说“试试[看]。”"
        for command, mode, audience in (
            ("说", "say", "room"), (f"耳语 {player.key} =", "whisper", "private"),
            ("队聊", None, "party"),
        ):
            with self.subTest(command=command):
                self.output.reset_mock()
                self.handler.data_in(peer, text=[[f"{command} {words}"], {}])
                _, fields = self.line(words)
                self.assertEqual(fields.get("type"), mode)
                story = fields["story"]
                self.assertEqual(story["role"], "player")
                self.assertNotIn("reaction", story)
                self.assertEqual(story["speaker"], friend.get_display_name(player))
                self.assertEqual(story["audience"], audience)
                self.assertIs(story["isNarration"], False)
                self.assertIs(story["actionable"], False)
                self.assertEqual(story["commands"], [])
                self.assertNotIn("story", self.line(words, peer)[1])

    def test_story_weather_look_and_inn(self):
        self.negotiate()
        self.send("看")
        self.assertIs(self.line("风暴海崖")[1]["story"]["isNarration"], True)
        self.output.reset_mock()
        with patch("world.tutorial.rooms.random.random", return_value=0):
            self.eye.puppet.location.update_weather()
        weather = self.line()[1]["story"]
        self.assertEqual((weather["kind"], weather["audience"]), ("environment", "room"))
        self.assertIs(weather["isNarration"], True)
        for command in ("爬树", "北边小路", "进店"):
            self.send(command)
        welcome = self.line("掌柜向你招了招手")[1]["story"]
        self.assertEqual(welcome["speaker"], "innkeeper")
        self.assertIs(welcome["isNarration"], True)
        self.assertEqual(welcome["commands"], ["掌柜 有什么趁手的武器？"])
        self.send("取武器")
        self.assertEqual(self.line("你从桶里挑出")[1]["story"]["outcome"], "success")
        self.send("取武器")
        refusal = self.line("一人只能拿一件")[1]["story"]
        self.assertEqual((refusal["speaker"], refusal["outcome"]), ("innkeeper", "failure"))
        self.assertIn("一人只能拿一件", refusal["speech"])

    def test_story_private_npc_speech_at_a_distance(self):
        peer = self.join("b")
        self.negotiate()
        answer = "你可以试试[看]。"
        with patch("world.dialogue.deepseek.api_key", return_value="test"), \
                patch("world.dialogue.deepseek.reserve"), \
                patch("world.dialogue.deepseek.reply", return_value=succeed(answer)):
            self.send("掌柜 问个路")
        html, fields = self.line(answer)
        self.assertIn("掌柜传音", html)
        self.assertNotIn("type", fields)
        story = fields["story"]
        self.assertEqual((story["kind"], story["role"], story["speaker"]),
                         ("dialogue", "npc", "innkeeper"))
        self.assertEqual((story["delivery"], story["audience"]), ("remote", "private"))
        self.assertEqual(story["speech"], answer)
        self.assertEqual(story["reaction"], "nod")
        self.assertNotIn("nod", html)
        self.assertIs(story["isNarration"], False)
        self.assertIs(story["actionable"], False)
        self.assertFalse(any(call.args[0] is peer and answer in str(call.kwargs)
                             for call in self.output.call_args_list))

    def test_story_ghost_events_are_scoped_to_a_hit(self):
        import evennia
        from world.tutorial.mob import Mob

        self.negotiate()
        self.enterContext(patch.object(evennia.TICKER_HANDLER, "remove"))
        player = self.eye.puppet
        tomb, = evennia.search_object("tut#15")
        corner, = evennia.search_object("tut#11")
        player.move_to(tomb, quiet=True)
        self.send("取武器")
        weapon = next(item for item in player.contents if item.db.magic)
        player.move_to(corner, quiet=True)
        ghost = next(obj for obj in corner.contents if isinstance(obj, Mob))
        self.output.reset_mock()
        ghost.at_hit(weapon, player, 1000)
        self.assertEqual(self.line("幽灵痛得")[1]["story"]["event"], "ghost_hit")
        defeat = self.line("最后一击")[1]["story"]
        self.assertEqual((defeat["event"], defeat["outcome"]), ("ghost_defeated", "success"))
        self.output.reset_mock()
        player.msg(ghost.db.death_msg)
        self.assertNotIn("event", self.line()[1]["story"])
