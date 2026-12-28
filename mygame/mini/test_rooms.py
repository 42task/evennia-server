"""Real tutorial rooms, in-memory sessions and a deterministic reactor clock."""

import json
from unittest.mock import patch

import evennia
from django.test import SimpleTestCase, TransactionTestCase
from evennia.accounts.models import AccountDB
from evennia.objects.models import ObjectDB
from evennia.server import initial_setup
from evennia.utils.idmapper.models import flush_cache
from twisted.internet.task import Clock

from mini.rooms import allowed_glasses_command, glasses_room
from server.conf.serversession import ServerSession
from world.provision import provision


class TestCommandPolicy(SimpleTestCase):
    def test_only_gameplay_and_plain_room_speech(self):
        for command in ("说 海崖上见！", "说 " + "松" * 120, "背包", "在线", "状态", "帮助",
                        "看", "读 木牌", "移动 红根 左", "按按钮", "取武器", "英雄墓"):
            self.assertTrue(allowed_glasses_command(command), command)
        for command in (None, [], "", " ", "说", "说  ", "说 " + "松" * 121, "说 你好\n看",
                        "说 |r你好", "说 $You()", "说 天\u202e气", "修改密码 a = b", "私信 玩家",
                        "别名 看 = 退出", "删除角色", "攻击 其他人", "退出游戏", "看 #1", "在线\n"):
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

    def join(self, key, protocol="rokid-glasses"):
        session = ServerSession()
        session.init_session(protocol, "192.0.2.2", self.handler)
        self.next_id += 1
        session.sessid, session.suid = self.next_id, key * 64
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

    def test_peers_change_without_look_and_stop_on_takeover(self):
        first, = self.packets(self.eye)
        self.assertEqual(first["name"], self.eye.puppet.key)
        self.assertIn(first["avatar"], ("hood", "hat", "topknot", "bandana", "braids", "plume"))
        self.assertEqual(first["avatar"], self.eye.puppet.db.storm_avatar)
        self.assertEqual(first["place"], "风暴海崖")
        self.assertEqual(first["players"], [])
        self.assertEqual((first["hp"], first["maxHp"]), (20, 20))
        self.assertNotIn("北边小路", first["actions"])
        self.assertIn("踏上吊桥", first["actions"])
        self.assertIn("爬树", first["actions"])
        self.clock.advance(2)
        self.assertEqual(len(self.packets(self.eye)), 1)
        phone = self.join("b", "wechat-mini")
        peer = phone.puppet
        self.clock.advance(2)
        self.assertEqual(self.packets(phone), [])
        self.assertEqual(self.packets(self.eye)[-1]["players"], [peer.key])
        self.send("说 一起去客栈吗？")
        self.assertTrue(any(call.args[0] is phone and "一起去客栈吗？" in str(call.kwargs.get("text"))
                            for call in self.output.call_args_list))
        peer.locks.add("view:false()")
        self.clock.advance(2)
        self.assertEqual(self.packets(self.eye)[-1]["players"], [])
        peer.locks.add("view:all();search:false()")
        self.assertEqual(self.view()["players"], [])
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

    def test_commands_use_game_locks_and_actual_exits(self):
        self.send("北边小路")
        self.assertEqual(self.view()["place"], "风暴海崖")
        self.send("爬树")
        self.assertIn("北边小路", self.view()["actions"])
        self.send("北边小路")
        self.assertEqual(self.view()["place"], "临河客栈外")
        self.send("进店")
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
        self.assertNotIn("结束旅程", self.view()["actions"])
        self.send("取武器")
        self.assertIn("结束旅程", self.view()["actions"])
        self.send("结束旅程")
        self.assertIsNone(self.view()["hp"])
        self.assertIn("返回大厅", self.view()["actions"])
        self.send("返回大厅")
        self.assertIn("教学之旅", self.view()["actions"])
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
        self.assertIsNone(self.view()["voiceRoom"])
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
