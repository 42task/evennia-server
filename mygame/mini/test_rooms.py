"""Real tutorial rooms, in-memory sessions and a deterministic reactor clock."""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import evennia
from django.test import SimpleTestCase, TransactionTestCase
from evennia.accounts.models import AccountDB
from evennia.objects.models import ObjectDB
from evennia.server import initial_setup
from evennia.utils.idmapper.models import flush_cache
from twisted.internet.defer import succeed
from twisted.internet.task import Clock

from mini.rooms import _SCENE_MD5, allowed_glasses_command, glasses_room
from server.conf.mini_identity import verify_glasses
from server.conf.serversession import ServerSession
from world.provision import provision


class TestSceneFiles(SimpleTestCase):
    def test_scene_ids_match_actual_bitmap_bytes(self):
        root = Path(__file__).with_name("scenes")
        self.assertEqual(set(_SCENE_MD5.values()), {path.stem for path in root.glob("*.json")})
        for digest in set(_SCENE_MD5.values()):
            body = (root / (digest + ".json")).read_bytes()
            self.assertLessEqual(len(body), 8192)
            self.assertEqual(hashlib.md5(body, usedforsecurity=False).hexdigest(), digest)
            rows = json.loads(body)
            self.assertEqual(len(rows), 40)
            for row in rows:
                self.assertRegex(row, r"^[ .+*#]{0,186}$")


class TestCommandPolicy(SimpleTestCase):
    def test_private_questions_are_plain_text_for_the_keeper_only(self):
        for text in ("掌柜 今晚有空房吗？", "掌柜 " + "海" * 120):
            self.assertTrue(allowed_glasses_command(text))
        for text in ("掌柜", "掌柜  ", "掌柜 ？！", "掌柜 验 证 码是示例", "掌柜 我的密码", "掌柜 API key",
                     "掌柜 " + "海" * 121, "掌柜 /clear", "掌柜 ，： 清空记忆",
                     "掌柜 清空对话", "掌柜 忘记对话", "掌柜 你好\n说 大家好", "掌柜 你好；看",
                     "掌柜 $You()", "掌柜 |x发言", "掌柜 \u200b令牌", "幽灵 你好", "对话 掌柜 你好"):
            self.assertFalse(allowed_glasses_command(text), text)

    def test_only_gameplay_and_plain_room_speech(self):
        for command in ("说 海崖上见！", "说 " + "松" * 120, "背包", "在线", "状态", "帮助",
                        "看", "读 木牌", "移动 红根 左", "按按钮", "取武器", "英雄墓", "衣色 海蓝"):
            self.assertTrue(allowed_glasses_command(command), command)
        for command in (None, [], "", " ", "说", "说  ", "说 " + "松" * 121, "说 你好\n看",
                        "说 |r你好", "说 $You()", "说 天\u202e气", "修改密码 a = b", "私信 玩家",
                        "别名 看 = 退出", "删除角色", "攻击 其他人", "退出游戏", "看 #1", "在线\n",
                        "衣色 黑色", "衣色 海蓝\n看", "换一个"):
            self.assertFalse(allowed_glasses_command(command), command)


class TestGlassesRooms(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        # The test database reuses object IDs. A normal flush deliberately keeps
        # objects with nonpersistent attributes (e.g. a previous player's data).
        ObjectDB.flush_instance_cache(force=True)
        self.addCleanup(ObjectDB.flush_instance_cache, force=True)
        self.enterContext(patch.dict("evennia.commands.cmdhandler._CMDSET_MERGE_CACHE", clear=True))
        self.addCleanup(flush_cache)
        self.enterContext(patch.object(initial_setup, "collectstatic"))
        self.enterContext(patch.object(evennia.TICKER_HANDLER, "add"))
        self.enterContext(patch("evennia.EVENNIA_SERVER_SERVICE"))
        self.handler = evennia.SESSION_HANDLER
        self.output = self.enterContext(patch.object(self.handler, "data_out"))
        self.clock = self.enterContext(patch("server.conf.serversession.reactor", Clock()))
        self.next_id = 2000
        AccountDB.objects.create_superuser(username="test_owner", password=None, is_active=False)
        provision()
        self.eye = self.join("a")

    def join(self, key, protocol="rokid-glasses", traveler=None):
        session = ServerSession()
        session.init_session(protocol, "192.0.2.2", self.handler)
        if traveler is not None:
            session.server_data["traveler"] = traveler
        self.next_id += 1
        session.sessid, session.suid = self.next_id, key * 64 if len(key) == 1 else key
        self.handler[session.sessid] = session
        self.addCleanup(self.handler.pop, session.sessid, None)
        session.at_sync()
        self.clock.advance(0)
        self.assertTrue(session.logged_in)
        return session

    def packets(self, session):
        return [json.loads(call.kwargs["glasses_room"]) for call in self.output.call_args_list
                if call.args[0] is session and "glasses_room" in call.kwargs]

    def send(self, text):
        self.handler.data_in(self.eye, text=[[text], {}])

    def view(self):
        frame = glasses_room(self.eye.puppet)
        self.assertTrue(all(allowed_glasses_command(s) for s in frame["actions"]), frame)
        return frame

    @patch("world.deepseek.api_key", return_value="test-key")
    @patch("world.deepseek.reply", side_effect=lambda *_: succeed("客官，今晚还有空房。"))
    def test_keeper_replies_only_to_the_sender_at_a_distance_and_in_person(self, reply, key):
        other = self.join("b", "wechat-mini")
        for location, label in (("风暴海崖", "掌柜传音"), ("临河客栈", "掌柜说")):
            if location == "临河客栈":
                for session in (self.eye, other):
                    for text in ("爬树", "北边小路", "进店"):
                        self.handler.data_in(session, text=[[text], {}])
            self.assertEqual(self.view()["place"], location)
            self.assertEqual(other.puppet.location, self.eye.puppet.location)
            before = self.view()
            self.output.reset_mock()
            self.send("掌柜 今晚有空房吗？")
            self.assertEqual(self.view(), before)
            self.assertEqual(reply.call_args.args[0][-1]["content"], "今晚有空房吗？")
            responses = [call for call in self.output.call_args_list
                         if "今晚还有空房" in str(call.kwargs.get("text"))]
            self.assertEqual(len(responses), 1)
            self.assertIs(responses[0].args[0], self.eye)
            self.assertIn(label, str(responses[0].kwargs["text"]))
            self.assertEqual(responses[0].kwargs["options"]["npc_voice"], "keeper")
            self.assertFalse(any(call.args[0] is other and "今晚" in str(call.kwargs)
                                 for call in self.output.call_args_list))
        self.send("掌柜 ，清空记忆")
        self.send("掌柜 /clear")
        self.assertEqual(reply.call_count, 2)
        self.assertEqual(len(next(iter(self.eye.puppet.ndb.npc_history.values()))), 4)

    def test_peers_change_without_look_and_stop_on_takeover(self):
        first, = self.packets(self.eye)
        self.assertEqual(first["name"], self.eye.puppet.key)
        self.assertIn(first["avatar"], ("hood", "hat", "topknot", "bandana", "braids", "plume"))
        self.assertEqual(first["avatar"], self.eye.puppet.db.storm_avatar)
        self.assertEqual(first["place"], "风暴海崖")
        self.assertEqual(first["sceneMd5"], _SCENE_MD5["风暴海崖"])
        self.assertEqual(first["players"], [])
        self.assertEqual(first["profiles"], [])
        self.assertEqual((first["hp"], first["maxHp"]), (20, 20))
        self.assertNotIn("北边小路", first["actions"])
        self.assertIn("踏上吊桥", first["actions"])
        self.assertIn("爬树", first["actions"])
        self.clock.advance(2)
        self.assertEqual(len(self.packets(self.eye)), 1)
        phone = self.join("b", "wechat-mini")
        peer = phone.puppet
        peer.db.desc = "一段自写的介绍"
        self.clock.advance(2)
        self.assertEqual(self.packets(phone), [])
        self.assertEqual(self.packets(self.eye)[-1]["players"], [peer.key])
        self.assertEqual(self.packets(self.eye)[-1]["profiles"], [{
            "name": peer.key, "avatar": peer.db.storm_avatar,
            "identity": peer.db.storm_identity, "color": peer.db.storm_color,
        }])
        self.send("说 一起去客栈吗？")
        self.assertTrue(any(call.args[0] is phone and "一起去客栈吗？" in str(call.kwargs.get("text"))
                            for call in self.output.call_args_list))
        peer.locks.add("view:false()")
        self.clock.advance(2)
        self.assertEqual(self.packets(self.eye)[-1]["players"], [])
        self.assertEqual(self.packets(self.eye)[-1]["profiles"], [])
        peer.locks.add("view:all();search:false()")
        self.assertEqual(self.view()["players"], [])
        self.assertEqual(self.view()["profiles"], [])
        peer.locks.add("search:all()")
        self.assertEqual(self.view()["players"], [peer.key])
        self.handler.disconnect(phone)
        self.assertEqual(self.view()["players"], [])
        old_player = self.eye.puppet
        same = self.join("a", "wechat-mini")
        self.assertEqual(same.puppet, old_player)
        self.assertEqual(same.puppet.db.storm_avatar, first["avatar"])
        self.assertFalse(self.eye.logged_in)
        self.assertFalse(self.clock.getDelayedCalls())

    def test_crowded_room_keeps_roster_and_actions_within_portal_limit(self):
        from mini.rooms import ROOM_LIMIT

        frame = self.view()
        names = ["旅" * 22 + f"{n:02}" for n in range(80)]
        frame.update(players=names, profiles=[
            dict(name=name, avatar="bandana", identity="守灯人", partyColor="海蓝")
            for name in names
        ])
        with patch("server.conf.serversession.glasses_room", return_value=frame):
            self.clock.advance(2)
        packet = self.packets(self.eye)[-1]
        self.assertEqual(packet["players"], names)
        self.assertEqual(packet["actions"], frame["actions"])
        self.assertNotIn("profiles", packet)
        self.assertLessEqual(len(json.dumps(packet, ensure_ascii=False).encode()), ROOM_LIMIT)

    def test_verified_rokid_account_registers_and_resumes_without_a_phone(self):
        def login(suffix, traveler):
            # A fresh short-lived bearer, same stable issuer-side player ID.
            with patch("server.conf.mini_identity.http.client.HTTPSConnection") as https:
                response = https.return_value.getresponse.return_value
                response.status = 200
                response.read.return_value = json.dumps({
                    "gameId": "storm-coast", "sessionKind": "rokid",
                    "rokidVerified": True, "user": {"id": "rk_" + "d" * 64},
                }).encode()
                return self.join(verify_glasses("Bearer " + suffix * 64), traveler=traveler)

        taken = {self.eye.puppet.key}
        self.handler.disconnect(self.eye)
        phone = self.join("b", "wechat-mini")
        taken.add(phone.puppet.key)
        name = next(n for n in ("沈听潮", "林清和", "苏望舒") if n not in taken)
        choice = {"name": name, "avatar": "hat", "identity": "信使", "color": "湖青"}
        self.eye = login("1", choice)
        self.assertNotIn("traveler", self.eye.server_data)
        packet = self.packets(self.eye)[0]
        self.assertEqual({k: packet[k] for k in choice}, choice)
        self.assertNotEqual(self.eye.account, phone.account)
        self.assertEqual(self.view()["players"], [phone.puppet.key])
        first = self.eye.puppet
        self.send("爬树")
        self.send("北边小路")
        self.assertEqual(self.view()["place"], "临河客栈外")
        self.handler.disconnect(self.eye)
        self.eye = login("2", {**choice, "avatar": "braids", "color": "月白"})
        packet = self.packets(self.eye)[0]
        self.assertEqual({k: packet[k] for k in choice}, choice)
        self.assertEqual(self.eye.puppet, first)
        self.assertEqual(self.view()["place"], "临河客栈外")
        self.assertTrue(phone.logged_in)

    def test_voice_room_tracks_real_location_not_name_or_account(self):
        other = self.join("b")
        first = self.packets(self.eye)[0]["voiceRoom"]
        self.assertRegex(first, r"^sc_[0-9a-f]{32}$")
        self.assertEqual(first, self.packets(other)[0]["voiceRoom"])
        same_label = evennia.create_object("typeclasses.rooms.Room", key=self.view()["place"])
        other.puppet.move_to(same_label, quiet=True)
        self.clock.advance(2)
        moved = self.packets(other)[-1]
        self.assertEqual(moved["place"], self.view()["place"])
        self.assertRegex(moved["voiceRoom"], r"^sc_[0-9a-f]{32}$")
        self.assertNotEqual(first, moved["voiceRoom"])
        self.assertEqual(first, self.view()["voiceRoom"])
        same_label.key = "新名字"
        self.assertEqual(moved["voiceRoom"], glasses_room(other.puppet)["voiceRoom"])
        same_label.locks.add("view:false()")
        self.assertIsNone(glasses_room(other.puppet)["voiceRoom"])
        offline = evennia.create_object("typeclasses.characters.Character",
                                        key="离线旅人", location=self.eye.puppet.location)
        self.assertIsNone(glasses_room(offline)["voiceRoom"])
        self.assertNotIn("sceneMd5", glasses_room(offline))

    def test_commands_use_game_locks_and_actual_exits(self):
        self.send("北边小路")
        self.assertEqual(self.view()["place"], "风暴海崖")
        self.send("爬树")
        self.assertIn("北边小路", self.view()["actions"])
        self.send("北边小路")
        self.assertEqual(self.view()["place"], "临河客栈外")
        self.send("进店")
        self.assertEqual(self.view()["sceneMd5"], _SCENE_MD5["临河客栈"])
        self.assertNotEqual(self.view()["sceneMd5"], _SCENE_MD5["风暴海崖"])
        self.assertIn("取武器", self.view()["actions"])
        self.assertEqual(self.view()["players"], [])  # the innkeeper is an NPC
        self.send("取武器")
        self.assertTrue(self.view()["weapon"])
        self.assertNotIn("取武器", self.view()["actions"])
        self.send("出店")
        self.send("返回海崖")
        with patch("world.tutorial.rooms.random.random", return_value=0.5):
            self.send("踏上吊桥")
            self.assertEqual(self.view()["actions"], ["东", "西"])
            for _ in range(5):
                self.send("东")
        self.assertEqual(self.view()["place"], "残破门楼")
        self.assertEqual(self.view()["sceneMd5"], _SCENE_MD5["残破门楼"])
        self.send("城堡一角")
        self.assertIn("看 方尖碑", self.view()["actions"])
        self.assertIn("格挡", self.view()["actions"])
        self.assertIsNone(self.eye.puppet.db.puzzle_clue)
        self.send("看 方尖碑")
        self.assertIsNotNone(self.eye.puppet.db.puzzle_clue)
        self.send("荒芜庭院")
        self.send("神殿遗迹")
        self.send("走下石阶")
        self.assertIn("走上石阶", self.view()["actions"])
        self.assertEqual(sum(a.endswith("墓") for a in self.view()["actions"]), 5)
        self.send(("蓝鸟墓", "女骑手墓", "戴冠王后墓", "盾牌墓", "英雄墓")[self.eye.puppet.db.puzzle_clue])
        self.assertEqual(self.view()["place"], "古墓")
        self.assertEqual(self.view()["sceneMd5"], _SCENE_MD5["古墓"])
        self.assertNotIn("结束旅程", self.view()["actions"])
        self.send("取武器")
        self.assertIn("结束旅程", self.view()["actions"])
        self.send("结束旅程")
        self.assertIsNone(self.view()["hp"])
        self.assertIn("返回大厅", self.view()["actions"])
        self.send("返回大厅")
        self.assertIn("教学之旅", self.view()["actions"])
        self.assertNotIn("sceneMd5", self.view())
        self.send("教学之旅")
        self.assertIn("开始冒险", self.view()["actions"])
        self.send("开始冒险")
        self.assertEqual(self.view()["place"], "风暴海崖")
        self.send("退出游戏")
        self.assertTrue(self.eye.logged_in)

    def test_darkness_hides_others_and_refresh_does_not_search(self):
        other = self.join("b", "wechat-mini")
        dark, = evennia.search_object("tut#08")
        for session in (self.eye, other):
            session.puppet.move_to(dark, quiet=True)
        before = self.eye.puppet.ndb.dark_searches
        self.assertIsNone(self.view()["players"])
        self.assertIsNone(self.view()["profiles"])
        self.assertIsNone(self.view()["voiceRoom"])
        self.assertNotIn("sceneMd5", self.view())
        self.assertEqual(self.view()["actions"], ["摸索"])
        self.clock.advance(2)
        self.assertEqual(self.eye.puppet.ndb.dark_searches, before)
        with patch("world.tutorial.rooms.random.random", return_value=0.99):
            self.send("摸索")
        self.assertEqual(self.view()["actions"], ["点燃 木片"])
        self.send("点燃 木片")
        self.assertEqual(self.view()["players"], [other.puppet.key])
        self.assertRegex(self.view()["voiceRoom"], r"^sc_[0-9a-f]{32}$")
        self.assertEqual(self.view()["voiceRoom"], glasses_room(other.puppet)["voiceRoom"])
        for move in ("移动 红根 左", "移动 蓝根 右", "移动 黄根 上", "移动 绿根 下", "按按钮", "密道"):
            self.assertIn(move, self.view()["actions"])
            self.send(move)
        self.assertEqual(self.view()["place"], "地下通道")

    def test_bridge_is_visible_and_snapshot_never_rolls_for_a_fall(self):
        other = self.join("b", "wechat-mini")
        with patch("world.tutorial.rooms.random.random", return_value=0.5):
            for session in (self.eye, other):
                self.handler.data_in(session, text=[["踏上吊桥"], {}])
        with patch("world.tutorial.rooms.random.random", side_effect=AssertionError):
            self.clock.advance(2)
            self.assertEqual(self.packets(self.eye)[-1]["players"], [other.puppet.key])
            self.assertEqual(self.view()["place"], "深渊吊桥")
            self.assertRegex(self.view()["voiceRoom"], r"^sc_[0-9a-f]{32}$")
            self.assertEqual(self.view()["voiceRoom"], glasses_room(other.puppet)["voiceRoom"])
        with patch("world.tutorial.rooms.random.random", return_value=0.0):
            self.send("看")
        self.assertEqual(self.view()["place"], "崖壁石台")
        self.assertIn("钻洞", self.view()["actions"])
        self.send("钻洞")
        self.assertIn("攀链", self.view()["actions"])
        self.send("攀链")
        self.assertEqual(self.view()["place"], "风暴海崖")
