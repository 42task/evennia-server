"""Board v1 checks against the real tutorial map and in-memory player sessions.

From mygame, run: evennia test --settings settings.py world.test_coast_board
The base class also runs the five existing room regressions.
"""

import json
from unittest.mock import Mock, patch

import evennia

from mini import test_rooms
from server.conf.inputfuncs import coast_room, coast_voice, coast_speech
from world import atlas, endings, lines, parties
from world.coast_board import coast_board
from world.tutorial.mob import Mob


class TestCoastBoard(test_rooms.TestGlassesRooms):
    def card_view(self, player=None):
        player = player or self.eye.puppet
        session = Mock(protocol_key="websocket", logged_in=True, account=player.account)
        session.get_puppet.return_value = player
        coast_room(session)
        return json.loads(session.data_out.call_args.kwargs["coast_room"])

    def test_unity_and_glasses_share_visible_profiles_and_party_outfits(self):
        from mini.travelers import COLORS

        leader = self.eye.puppet
        ally = self.join("b", "wechat-mini").puppet
        outsider = self.join("c").puppet
        self.send("衣色 海蓝")
        self.send("衣色 非法值")
        self.assertEqual(self.card_view()["color"], "海蓝")
        parties.invite(leader, ally)
        parties.reply(ally, True)
        parties.create(outsider)
        frame = self.card_view()
        self.assertEqual(frame["players"], [p["name"] for p in frame["profiles"]])
        self.assertEqual(frame["profiles"], self.view()["profiles"])
        team = frame["partyColor"]
        self.assertIn(team, COLORS)
        profiles = {p["name"]: p for p in frame["profiles"]}
        self.assertTrue(profiles[ally.key]["teammate"])
        self.assertEqual(profiles[ally.key]["partyColor"], team)
        self.assertNotIn("color", profiles[ally.key])
        self.assertNotIn("teammate", profiles[outsider.key])
        self.assertNotEqual(profiles[outsider.key]["partyColor"], team)
        self.assertNotIn(parties.party_id(leader), json.dumps(frame))
        self.send("衣色 藤紫")
        self.assertEqual(self.card_view()["color"], "藤紫")
        self.assertEqual(self.card_view()["partyColor"], team)
        self.assertIn(f"身穿{team}色", leader.get_display_desc(ally))
        parties.leave(leader)
        self.assertEqual(self.card_view(ally)["partyColor"], team)
        self.assertNotIn("partyColor", self.card_view())
        self.assertIn("身穿藤紫色", leader.get_display_desc(ally))
        self.assertEqual(next(p for p in self.card_view(ally)["profiles"]
                              if p["name"] == leader.key)["color"], "藤紫")
        self.handler.disconnect(self.eye)
        self.eye = self.join("a")
        self.assertEqual(self.view()["color"], "藤紫")
        self.assertNotIn("partyColor", self.view())

    def test_atlas_records_arrivals_not_previews_or_client_claims(self):
        self.eye.protocol_key = "websocket"
        player = self.eye.puppet
        self.assertEqual(self.card_view()["exploredRooms"], ["风暴海崖"])
        self.send("北边小路")  # Locked until the tree is climbed.
        self.send("爬树")
        self.assertEqual(self.card_view()["exploredRooms"], ["风暴海崖"])
        self.send("北边小路")
        self.send("进店")
        self.send("出店")
        self.send("返回海崖")
        expected = ["风暴海崖", "临河客栈外", "临河客栈"]
        # No snapshots were requested en route. Never learn adjacent areas
        # or accept a client-supplied discovery in a read-only room query.
        session = Mock(protocol_key="websocket", logged_in=True, account=player.account)
        session.get_puppet.return_value = player
        coast_room(session, ["古墓"], exploredRooms=["旅途终章"])
        self.assertEqual(json.loads(session.data_out.call_args.kwargs["coast_room"])["exploredRooms"], expected)
        self.assertNotIn("exploredRooms", self.view())
        peer = self.join("b").puppet
        self.assertEqual(self.card_view(peer)["exploredRooms"], ["风暴海崖"])
        session.account = peer.account
        coast_room(session)
        self.assertNotIn("exploredRooms", json.loads(session.data_out.call_args.kwargs["coast_room"]))
        self.handler.disconnect(self.eye)
        player.attributes.reset_cache()
        self.eye = self.join("a")
        self.assertEqual(self.card_view()["exploredRooms"], expected)

    def test_atlas_follows_character_even_under_the_same_account(self):
        self.eye.protocol_key = "websocket"
        first, account = self.eye.puppet, self.eye.account
        self.send("爬树")
        self.send("北边小路")
        # This fixture grants an extra character slot only for this account.
        with patch.object(account, "check_available_slots", return_value=None):
            second, errors = account.create_character(key="SecondScout", location=first.home)
        self.assertTrue(second, errors)
        account.puppet_object(self.eye, second)
        self.assertEqual(self.eye.puppet, second)
        self.assertEqual(self.card_view()["exploredRooms"], ["虚空大厅"])
        self.send("教学之旅")
        self.send("开始冒险")
        self.send("放弃")
        self.assertEqual(self.card_view()["exploredRooms"], ["虚空大厅", "序章", "暂别旅途", "风暴海崖"])
        account.puppet_object(self.eye, first)
        self.assertEqual(self.card_view()["exploredRooms"], ["风暴海崖", "临河客栈外"])

    def test_all_atlas_rooms_and_only_real_destinations(self):
        from evennia.objects.models import ObjectDB

        rooms = [obj for obj in ObjectDB.objects.all() if "room" in obj._content_types]
        numbers = [n for room in rooms if (n := atlas.room_number(room)) is not None]
        self.assertEqual(sorted(numbers), list(atlas.ROOMS))
        fake = evennia.create_object("typeclasses.rooms.Room", key="古墓", location=None)
        self.assertIsNone(atlas.room_number(fake))
        self.assertIsNone(atlas.room_number(None))
        self.assertIsNone(atlas.room_number(self.eye.puppet))

    def test_ending_cards_are_private_and_collected_once_per_kind(self):
        self.eye.protocol_key = "websocket"
        player = self.eye.puppet
        friend = self.join("b").puppet
        self.assertEqual(self.card_view()["endingCards"], [])
        self.assertNotIn("endingVisit", self.card_view())
        self.assertTrue(self.card_view()["canGiveUp"])
        self.send("接替守夜")
        self.assertEqual(self.view()["place"], "风暴海崖")
        self.send("放弃")
        self.assertEqual(self.view()["place"], "暂别旅途")
        self.assertFalse(self.card_view()["canGiveUp"])
        self.assertEqual(self.card_view()["endingCards"][0]["id"], "farewell")
        self.assertFalse(self.card_view()["endingCards"][0]["good"])
        self.assertEqual(self.card_view()["endingVisit"], {"id": "farewell", "new": True})
        self.assertNotIn("endingVisit", self.card_view(friend))
        self.assertNotIn("endingVisit", self.view())
        wrong = Mock(protocol_key="websocket", logged_in=True, account=friend.account)
        wrong.get_puppet.return_value = player
        coast_room(wrong)
        denied = json.loads(wrong.data_out.call_args.kwargs["coast_room"])
        self.assertNotIn("endingCards", denied)
        self.assertNotIn("endingVisit", denied)
        self.send("重新开始")
        self.assertNotIn("endingVisit", self.card_view())
        self.send("离开教学")
        self.assertEqual(self.card_view()["endingTotal"], 1)
        self.assertNotIn("endingVisit", self.card_view())
        self.send("重新开始")
        self.send("开始冒险")
        tomb, = evennia.search_object("tut#15")
        for command, key, is_new in (("结束旅程", "escape", True),
                                     ("接替守夜", "freed", True),
                                     ("结束旅程", "escape", False)):
            player.move_to(tomb, quiet=True)
            self.send("接替守夜")
            self.assertEqual(player.location, tomb)
            self.assertNotIn("接替守夜", self.card_view()["actions"])
            self.send("取武器")
            self.assertIn("接替守夜", self.card_view()["actions"])
            before = self.card_view()["endingTotal"]
            self.output.reset_mock()
            self.send(command)
            self.assertEqual(self.view()["place"], "旅途终章")
            self.assertTrue(any(f"结局「{endings.CARDS[key][0]}」" in str(call.kwargs.get("text"))
                                for call in self.output.call_args_list if call.args[0] is self.eye))
            for _ in range(2):
                self.assertEqual(self.card_view()["endingVisit"], {"id": key, "new": is_new})
            self.assertNotIn("endingVisit", self.card_view(friend))
            # Evennia can deliver a receive hook again on re-login. Repeated
            # inputs and snapshots must not duplicate a reward either.
            player.location.at_object_receive(player, None)
            self.send(command)
            self.assertNotIn("endingVisit", self.card_view())
            self.assertEqual(self.card_view()["endingTotal"], before + int(is_new))
            self.send("返回大厅")
            self.send("教学之旅")
            self.send("开始冒险")

        player.account.attributes.reset_cache()
        cards = self.card_view()["endingCards"]
        self.assertEqual([(c["id"], c["count"], c["good"]) for c in cards],
                         [("freed", 1, True), ("escape", 1, False), ("farewell", 1, False)])
        self.assertTrue(all(len(c["description"]) <= 18 for c in cards))
        other = self.card_view(friend)
        self.assertEqual(other["endingCards"], [])
        self.assertEqual(other["endingTotal"], 0)
        self.assertNotIn("endingCards", other["profiles"][0])
        self.assertNotIn("endingCards", self.view())

    def test_repeat_ending_preserves_legacy_album_and_only_lasts_for_this_visit(self):
        self.eye.protocol_key = "websocket"
        player = self.eye.puppet
        player.account.db.storm_ending_cards = {"escape": 3, "farewell": 7}
        self.send("放弃")
        self.assertEqual(self.card_view()["endingVisit"], {"id": "farewell", "new": False})
        player.account.attributes.reset_cache()
        self.assertEqual(self.card_view()["endingTotal"], 10)
        self.assertEqual(list(player.account.db.storm_ending_cards.items()),
                         [("escape", 3), ("farewell", 7)])
        outro = player.location
        self.send("重新开始")
        self.assertNotIn("endingVisit", self.card_view())
        # A scripted transfer can bypass OutroRoom's receive hook altogether.
        player.move_to(outro, quiet=True, move_hooks=False)
        self.assertEqual(player.location, outro)
        self.assertNotIn("endingVisit", self.card_view())

    def test_ghost_credit_is_local_to_the_party_and_one_journey(self):
        self.eye.protocol_key = "websocket"
        # The shared test fixture disables ticker registration.
        self.enterContext(patch.object(evennia.TICKER_HANDLER, "remove"))
        player, ally = self.eye.puppet, self.join("b").puppet
        spectator, away = self.join("c").puppet, self.join("d").puppet
        for teammate in (ally, away):
            parties.invite(player, teammate)
            parties.reply(teammate, True)
        tomb, = evennia.search_object("tut#15")
        corner, = evennia.search_object("tut#11")
        player.move_to(tomb, quiet=True)
        self.send("取武器")
        weapon = next(item for item in player.contents if item.db.magic)
        for member in (player, ally, spectator):
            member.move_to(corner, quiet=True)
        ghost = next(obj for obj in corner.contents if isinstance(obj, Mob))
        ghost.at_hit(weapon, player, 1000)
        self.assertTrue(ghost.db.is_dead)
        for traveller in (player, ally, spectator, away):
            self.assertEqual(self.card_view(traveller)["endingTotal"], 0)
            self.assertEqual(traveller.tags.has(endings.VICTORY_TAG, category="tutorial_world"),
                             traveller in (player, ally))
        player.move_to(tomb, quiet=True)
        self.assertNotIn("接替守夜", self.card_view()["actions"])
        self.send("接替守夜")
        self.assertEqual(player.location, tomb)
        self.send("结束旅程")
        card, = self.card_view()["endingCards"]
        self.assertEqual((card["id"], card["count"], card["good"]), ("victor", 1, True))
        self.send("返回大厅")
        self.send("教学之旅")
        self.send("开始冒险")
        player.move_to(tomb, quiet=True)
        self.send("取武器")
        self.assertIn("接替守夜", self.card_view()["actions"])

    def test_party_tomb_choices_and_relogin_are_independent(self):
        self.enterContext(patch.object(evennia.TICKER_HANDLER, "remove"))
        self.eye.protocol_key = "websocket"
        peer = self.join("b")
        peer.protocol_key = "websocket"
        player, ally = self.eye.puppet, peer.puppet
        parties.invite(player, ally)
        parties.reply(ally, True)
        gate, = evennia.search_object("tut#09")
        player.move_to(gate, quiet=True)
        ally.move_to(gate, quiet=True)
        self.assertEqual(lines.place(player.location).region, "party")
        self.assertEqual(player.location, ally.location)
        items = lines._objects(player.location.db.storm_key)
        player.move_to(items[61], quiet=True)
        ally.move_to(items[61], quiet=True)
        self.send("取武器")
        self.assertNotIn("接替守夜", self.card_view(ally)["actions"])
        self.send("接替守夜")
        self.assertEqual(self.card_view()["endingCards"][0]["id"], "freed")
        self.assertEqual(self.card_view()["exploredRooms"], ["风暴海崖", "残破门楼", "古墓", "旅途终章"])
        self.assertEqual(self.card_view(ally)["exploredRooms"], ["风暴海崖", "残破门楼", "古墓"])
        self.assertEqual(ally.location, items[61])
        self.handler.data_in(peer, text=[["放弃"], {}])
        self.assertEqual(self.card_view(ally)["exploredRooms"], ["暂别旅途", "风暴海崖", "残破门楼", "古墓"])
        self.assertEqual(self.card_view(ally)["endingCards"][0]["id"], "farewell")
        self.assertIsNone(items[29].db.storm_owner)
        self.handler.disconnect(self.eye)
        self.eye = self.join("a")
        self.assertEqual(self.eye.puppet, player)
        self.assertEqual(self.view()["place"], "旅途终章")
        self.assertEqual(self.card_view()["endingTotal"], 1)
        self.assertEqual(self.card_view()["endingCards"][0]["id"], "freed")
        self.assertEqual(self.card_view()["exploredRooms"], ["风暴海崖", "残破门楼", "古墓", "旅途终章"])

    def board(self):
        snapshot = self.view()
        before = json.dumps(snapshot, ensure_ascii=False)
        board = coast_board(self.eye.puppet, snapshot)
        self.assertEqual(before, json.dumps(snapshot, ensure_ascii=False))
        self.assertEqual(board["v"], 1)
        self.assertNotIn("voiceRoom", board)
        return board

    def test_bridge_reports_own_position_without_rolling_for_a_fall(self):
        peer = self.join("b", "wechat-mini")
        with patch("world.tutorial.rooms.random.random", return_value=0.5):
            self.handler.data_in(peer, text=[["踏上吊桥"], {}])
            self.send("踏上吊桥")
            for position in range(5):
                with patch("world.tutorial.rooms.random.random", side_effect=AssertionError):
                    board = self.board()
                    self.assertTrue(board["visible"])
                    self.assertTrue(self.card_view()["canGiveUp"])
                    self.assertEqual(board["bridgePosition"], position)
                    self.assertEqual(
                        {e["command"]: e["to"] for e in board["exits"]},
                        {"东": "残破门楼", "西": "风暴海崖"},
                    )
                    self.assertEqual(peer.puppet.db.tutorial_bridge_position, 0)
                self.send("东")
        self.assertEqual(self.view()["place"], "残破门楼")
        self.assertNotIn("bridgePosition", self.board())
        self.assertEqual(len(self.board()["exits"]), 3)

    def test_darkness_hides_roots_until_lit_and_passage_until_open(self):
        dark, = evennia.search_object("tut#08")
        self.eye.puppet.move_to(dark, quiet=True)
        self.assertEqual(self.board(), {
            "v": 1, "visible": False, "exits": [], "objects": [], "ghostAlive": False,
        })
        with patch("world.tutorial.rooms.random.random", return_value=0.99):
            self.send("摸索")
        self.assertNotIn("roots", self.board())
        self.send("点燃 木片")
        self.assertEqual(self.board()["roots"], {
            "red": 0, "blue": 0, "yellow": 0, "green": 0,
            "buttonExposed": False, "exitOpen": False,
        })
        for move in ("移动 红根 左", "移动 蓝根 右", "移动 黄根 上", "移动 绿根 下"):
            self.assertIn(move, self.board()["objects"][0]["commands"])
            self.send(move)
        board = self.board()
        self.assertEqual(board["roots"], {
            "red": -1, "blue": 1, "yellow": -1, "green": 1,
            "buttonExposed": True, "exitOpen": False,
        })
        self.assertEqual(board["exits"], [])
        self.assertEqual(board["objects"][0]["commands"], ["按按钮"])
        self.send("按按钮")
        board = self.board()
        self.assertEqual(board["exits"], [{"title": "密道", "command": "密道", "to": "地下通道"}])
        self.assertTrue(board["roots"]["exitOpen"])
        self.send("密道")
        self.assertEqual(self.view()["place"], "地下通道")
        self.assertNotIn("roots", self.board())

    def test_ghost_visibility_and_tomb_doors_do_not_reveal_clue(self):
        corner, = evennia.search_object("tut#11")
        self.eye.puppet.move_to(corner, quiet=True)
        ghost = next(obj for obj in corner.contents if isinstance(obj, Mob))
        board = self.board()
        self.assertTrue(board["ghostAlive"])
        self.assertEqual(next(obj for obj in board["objects"] if obj["title"] == "幽灵")["commands"], [])
        self.assertIsNone(self.eye.puppet.db.puzzle_clue)
        ghost.locks.add("view:false()")
        self.assertFalse(self.board()["ghostAlive"])
        ghost.locks.add("view:all()")
        ghost.db.is_dead = True
        self.assertFalse(self.board()["ghostAlive"])
        self.send("看 方尖碑")
        clue = self.eye.puppet.db.puzzle_clue
        self.board()
        self.assertEqual(self.eye.puppet.db.puzzle_clue, clue)
        self.send("荒芜庭院")
        self.send("神殿遗迹")
        self.send("走下石阶")
        board = self.board()
        self.assertEqual(len(board["exits"]), 6)
        self.assertEqual(sum(e["command"] == e["to"] and e["to"].endswith("墓")
                             for e in board["exits"]), 5)
        self.eye.puppet.db.puzzle_clue = (clue + 1) % 5
        self.assertEqual(board, self.board())

    def test_only_authenticated_websocket_receives_public_board(self):
        session = Mock(protocol_key="websocket", logged_in=False)
        session.get_puppet.return_value = self.eye.puppet
        coast_room(session)
        session.data_out.assert_not_called()
        session.logged_in = True
        session.protocol_key = "rokid-glasses"
        coast_room(session)
        session.data_out.assert_not_called()
        session.protocol_key = "websocket"
        coast_room(session)
        snapshot = json.loads(session.data_out.call_args.kwargs["coast_room"])
        self.assertNotIn("voiceRoom", snapshot)
        self.assertEqual(snapshot["board"], self.board())

    @patch.dict("os.environ", {"ROKID_VOICE_ROOM": "1"})
    def test_websocket_voice_checks_real_location_and_session(self):
        session = Mock(protocol_key="websocket", logged_in=True)
        session.get_puppet.return_value = self.eye.puppet
        session.account = self.eye.account
        coast_room(session, "voice")
        snapshot = json.loads(session.data_out.call_args.kwargs["coast_room"])
        self.assertEqual(snapshot["voiceRoom"], self.view()["voiceRoom"])
        self.assertNotIn("token", snapshot)
        request = snapshot["voiceRoom"] + ":" + "1" * 32
        session.data_out.reset_mock()
        for protocol, logged, puppet in (("telnet", True, self.eye.puppet),
                                         ("websocket", False, self.eye.puppet),
                                         ("websocket", True, None)):
            session.protocol_key, session.logged_in = protocol, logged
            session.get_puppet.return_value = puppet
            coast_voice(session, request)
        session.get_puppet.return_value = self.eye.puppet
        coast_voice(session, "forged")
        session.data_out.assert_not_called()

        def ask():
            coast_voice(session, request)
            return json.loads(session.data_out.call_args.kwargs["coast_voice"])

        with patch.dict("os.environ", {"AGORA_APP_CERTIFICATE": ""}):
            self.assertEqual(ask()["error"], "unconfigured")
        with patch.dict("os.environ", {
            "AGORA_APP_ID": "a" * 32, "AGORA_APP_CERTIFICATE": "b" * 32,
            "AGORA_WHIP_BASE_URL": "https://ap-webrtc-whip.ap.sd-rtn.com",
        }):
            grant = ask()
            self.assertEqual(grant["channel"], snapshot["voiceRoom"])
            self.assertEqual(grant["request"], "1" * 32)
            self.assertEqual(grant["ttl"], 120)
            self.assertEqual(grant["uid"], ask()["uid"])
            self.assertNotIn("b" * 32, str(grant))
            self.send("踏上吊桥")
            with patch("server.conf.room_voice.issue_voice") as issue:
                self.assertEqual(ask()["error"], "room")
                for _ in range(8):
                    ask()
                self.assertEqual(ask()["error"], "rate")
                issue.assert_not_called()

    def test_glasses_owner_receives_line_and_private_album(self):
        other = self.join("b")
        first = self.packets(self.eye)[-1]
        self.assertEqual((first["line"], first["capacity"]), (1, 5))
        self.assertEqual(first["endingCards"], [])
        self.send("放弃")
        self.clock.advance(2)
        card = self.packets(self.eye)[-1]
        self.assertEqual(card["endingVisit"], {"id": "farewell", "new": True})
        self.assertFalse(card["canGiveUp"])
        self.assertEqual(self.packets(other)[-1]["endingCards"], [])
        self.assertNotIn("endingVisit", self.packets(other)[-1])

    @patch.dict("os.environ", {"STORM_SPEECH": "1"})
    @patch("server.conf.websocket_speech.threads.deferToThread")
    def test_unity_private_turn_requires_owner_and_current_room(self, defer):
        from twisted.internet.defer import Deferred

        nonce = "2" * 32
        session = Mock(protocol_key="websocket", logged_in=True, account=self.eye.account)
        session.get_puppet.return_value = self.eye.puppet
        coast_speech(session, "bad")
        session.account = self.join("b").account
        coast_speech(session, nonce)
        defer.assert_not_called()
        session.account = self.eye.account
        task = defer.return_value = Deferred()
        coast_speech(session, nonce)
        _, subject, mode, actions = defer.call_args.args
        self.assertRegex(subject, r"^[a-f0-9]{64}$")
        self.assertEqual(mode, "unity")
        self.assertIn("爬树", actions)
        self.assertNotIn("放弃", actions)
        self.assertEqual(defer.call_args.kwargs, {})
        task.callback("c" * 64)
        self.assertEqual(json.loads(session.data_out.call_args.kwargs["coast_speech"]),
                         {"request": nonce, "token": "c" * 64})
        session.data_out.reset_mock()
        task = defer.return_value = Deferred()
        coast_speech(session, nonce)
        self.send("踏上吊桥")
        task.callback("d" * 64)
        session.data_out.assert_not_called()

    @patch.dict("os.environ", {"STORM_SPEECH": "1"})
    @patch("server.conf.websocket_speech.threads.deferToThread")
    def test_unity_speech_conversation_is_opt_in_per_turn(self, defer):
        from twisted.internet.defer import succeed

        session = Mock(protocol_key="websocket", logged_in=True, account=self.eye.account)
        session.get_puppet.return_value = self.eye.puppet
        nonce = "3" * 32
        for invalid in (None, 0, 1, "true", "false", [], {}):
            coast_speech(session, nonce, conversation=invalid)
        coast_speech(session, nonce, conversation=True, actions=["重新开始"])
        defer.assert_not_called()

        defer.side_effect = lambda *args: succeed("a" * 64)
        for kwargs, expected in (({"conversation": True}, "unity_chat"),
                                 ({"conversation": False}, "control"), ({}, "unity")):
            with self.subTest(mode=expected):
                defer.reset_mock()
                coast_speech(session, nonce, **kwargs)
                defer.assert_called_once()
                _, _, mode, actions = defer.call_args.args
                self.assertEqual(mode, expected)
                self.assertEqual(defer.call_args.kwargs, {})
                if mode == "control":
                    self.assertEqual(actions, [])
                else:
                    self.assertIn("爬树", actions)
                    self.assertNotIn("放弃", actions)
