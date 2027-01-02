"""Exercise actual session logins against a disposable, provisioned game."""

import json
from unittest.mock import patch

import evennia
from django.core.exceptions import PermissionDenied
from django.test import TransactionTestCase
from evennia.accounts.models import AccountDB
from evennia.objects.models import ObjectDB
from evennia.server import initial_setup
from evennia.server.models import ServerConfig
from evennia.utils.idmapper.models import flush_cache

from mini.accounts import backfill_legacy_travelers, login_mini
from mini.models import GlassesIdentity, MiniPlayer
from mini.rooms import glasses_room
from mini.travelers import AVATARS, COLORS, IDENTITIES, valid_traveler
from server.conf.serversession import ServerSession
from typeclasses.accounts import Account
from world.provision import provision


class TestMiniAccounts(TransactionTestCase):
    reset_sequences = True
    subject = "a" * 64
    lobby = {"name": "沈听潮", "avatar": "hood", "identity": "引航员", "color": "朱红"}

    def setUp(self):
        # Each test reuses the same room and character IDs. Discard even
        # cached objects with nonpersistent attributes from previous logins.
        ObjectDB.flush_instance_cache(force=True)
        self.addCleanup(ObjectDB.flush_instance_cache, force=True)
        self.enterContext(patch.dict("evennia.commands.cmdhandler._CMDSET_MERGE_CACHE", clear=True))
        self.addCleanup(flush_cache)
        self.enterContext(patch.object(initial_setup, "collectstatic"))
        self.enterContext(patch.object(evennia.TICKER_HANDLER, "add"))
        self.enterContext(patch("evennia.EVENNIA_SERVER_SERVICE"))
        self.handler = evennia.SESSION_HANDLER
        self.output = self.enterContext(patch.object(self.handler, "data_out"))
        self.owner = AccountDB.objects.create_superuser(
            username="test_owner", password=None, is_active=False
        )
        provision()
        self.next_id = 1000

    def session(self, protocol="wechat-mini"):
        session = ServerSession()
        session.init_session(protocol, "192.0.2.1", self.handler)
        self.next_id += 1
        session.sessid = self.next_id
        self.handler[session.sessid] = session
        self.addCleanup(self.handler.pop, session.sessid, None)
        return session

    def web_account(self):
        account, errors = Account.create(username="LobbyTraveler", password="Tide!Glass271",
                                         permissions=["Player"])
        self.assertFalse(errors)
        return account

    def web_snapshot(self, session):
        self.handler.data_in(session, coast_room=[[], {"links": True, "story_v": 1}])
        return json.loads(self.output.call_args.kwargs["coast_room"])

    def test_unity_lobby_first_login_and_resume(self):
        from evennia.server.portal.wire_formats.evennia_v1 import EvenniaV1Format
        from twisted.internet.task import Clock

        session = self.session("websocket")
        session.at_sync()
        choice = json.dumps(self.lobby, ensure_ascii=False)
        other = json.dumps(dict(self.lobby, name="顾晚舟", avatar="hat", color="海蓝"))
        packet = json.dumps(["coast_lobby", [choice], {}], ensure_ascii=False).encode()
        self.handler.data_in(session, **EvenniaV1Format().decode_incoming(packet, is_binary=False))
        self.handler.data_in(session, coast_lobby=[[other], {}])
        self.assertEqual(session.lobby_profile, self.lobby)
        # Registration resumes on the next reactor tick after confirmation.
        with patch("evennia.commands.cmdhandler.reactor", Clock()) as clock:
            for command in ('注册 "LobbyTraveler" "Tide!Glass271"', "是", '登录 "LobbyTraveler" "Tide!Glass271"'):
                self.handler.data_in(session, text=[[command], {}])
                clock.advance(0)
        self.assertTrue(session.logged_in)
        account = session.account
        self.assertIsNone(session.lobby_profile)
        self.assertEqual(account.key, "LobbyTraveler")
        self.assertIn("你以|c沈听潮", str(self.output.call_args_list))
        self.handler.data_in(session, coast_lobby=[[other], {}])
        self.assertIsNone(session.lobby_profile)
        first = self.web_snapshot(session)
        self.assertEqual({k: first[k] for k in self.lobby}, self.lobby)
        self.assertIn("board", first)
        self.assertNotIn("voiceRoom", first)
        self.assertFalse(MiniPlayer.objects.exists())
        for command in ("教学之旅", "开始冒险", "爬树", "北", "衣色 藤紫"):
            self.handler.data_in(session, text=[[command], {}])
        player = session.puppet
        self.assertIn("藤紫色", player.get_display_desc(player))
        player.db.health = 12
        self.handler.disconnect(session)
        flush_cache()
        again = self.session("websocket")
        self.handler.data_in(again, coast_lobby=[[other], {}])
        self.handler.login(again, account)
        self.assertIsNone(again.lobby_profile)
        state = self.web_snapshot(again)
        self.assertEqual({k: state[k] for k in self.lobby}, dict(self.lobby, color="藤紫"))
        self.assertEqual((again.puppet.pk, state["place"], state["hp"]), (player.pk, "临河客栈外", 12))

    def test_unity_outfit(self):
        from server.conf.inputfuncs import coast_outfit

        session = self.session("websocket")
        self.handler.data_in(session, coast_lobby=[[json.dumps(self.lobby)], {}])
        account = self.web_account()
        self.handler.login(session, account)
        player = session.puppet
        original = player.db.desc
        player.db.health = 12
        location = player.location
        self.assertIs(self.web_snapshot(session)["canChangeOutfit"], True)
        self.assertNotIn("canChangeOutfit", glasses_room(player))
        outfit = {"avatar": "hat", "color": "海蓝"}
        change = json.dumps(outfit, ensure_ascii=False)
        for value in ("{}", "bad", '{"avatar":"hood","avatar":"hat","color":"海蓝"}',
                      json.dumps(dict(outfit, identity="信使")), json.dumps(dict(outfit, name="林望舒")),
                      json.dumps(dict(outfit, avatar="Hero")), json.dumps(dict(outfit, color=[]))):
            coast_outfit(session, value)
        coast_outfit(session, change, extra=True)
        coast_outfit(session, change, change)
        with patch.object(session, "logged_in", False):
            coast_outfit(session, change)
        with patch.object(session, "protocol_key", "wechat-mini"):
            coast_outfit(session, change)
        self.assertEqual((player.db.storm_avatar, player.db.storm_color), ("hood", "朱红"))
        self.handler.data_in(session, coast_outfit=[[change], {}])
        self.assertEqual(player.db.desc, original.replace("戴着深灰兜帽", "戴着宽檐竹斗笠").replace("朱红", "海蓝"))
        self.handler.disconnect(session)
        flush_cache()
        again = self.session("websocket")
        self.handler.login(again, account)
        state = self.web_snapshot(again)
        self.assertEqual({k: state[k] for k in self.lobby}, dict(self.lobby, **outfit))
        self.assertEqual((again.puppet.pk, again.puppet.location, state["hp"]), (player.pk, location, 12))
        again.puppet.db.desc = "自己的介绍"
        with patch("world.parties.party_id", return_value="1"):
            coast_outfit(again, '{"avatar":"braids","color":"朱红"}')
            state = self.web_snapshot(again)
            self.assertEqual((state["avatar"], state["color"], state["partyColor"]), ("braids", "朱红", "橙金"))
        self.assertEqual(again.puppet.db.desc, "自己的介绍")

    def test_lobby_collision_replaces_only_name(self):
        first = self.session("rokid-glasses")
        login_mini(first, self.subject, traveler=self.lobby)
        session = self.session("websocket")
        self.handler.data_in(session, coast_lobby=[[json.dumps(self.lobby)], {}])
        with patch("mini.accounts.random_name", return_value="顾晚舟"):
            self.handler.login(session, self.web_account())
        frame = self.web_snapshot(session)
        self.assertEqual({k: frame[k] for k in self.lobby}, dict(self.lobby, name="顾晚舟"))
        self.assertEqual(first.puppet.key, self.lobby["name"])

    def test_lobby_rejects_malformed_or_non_websocket_choices(self):
        session = self.session()
        valid = json.dumps(self.lobby)
        self.handler.data_in(session, coast_lobby=[[valid], {}])
        self.assertIsNone(session.lobby_profile)
        session.protocol_key = "websocket"
        for args in ([], [valid, valid], [self.lobby], [None], ["{"], ["[]"], [" " * 256 + valid],
                     ['{"name":"duplicate",' + valid[1:]], [json.dumps(dict(self.lobby, color="黑色"))],
                     [json.dumps(dict(self.lobby, desc="改写介绍"))]):
            self.handler.data_in(session, coast_lobby=[args, {}])
            self.assertIsNone(session.lobby_profile)
        self.handler.data_in(session, coast_lobby=[[valid], {"extra": True}])
        self.assertIsNone(session.lobby_profile)
        self.assertEqual(AccountDB.objects.count(), 1)
        account = self.web_account()
        self.handler.login(session, account)
        frame = self.web_snapshot(session)
        self.assertEqual(frame["name"], account.key)
        self.assertIn(frame["avatar"], AVATARS)
        self.assertIn(frame["identity"], IDENTITIES)
        self.assertIn(frame["color"], COLORS)

    def test_lobby_preserves_existing_character_and_ownership(self):
        from mini.accounts import apply_lobby_profile

        account = self.web_account()
        player = account.db._last_puppet
        for obj, key, value in (
            (account, "is_staff", True), (account.db, "FIRST_LOGIN", False),
            (player.db, "creator_id", self.owner.pk), (player, "key", "守望者"),
            (player.db, "desc", "海的那边。"), (player.db, "health", 0),
            (player.db, "storm_avatar", "hat"), (player.db, "storm_color", "海蓝"),
            (player.db, "storm_identity", "信使"), (player.db, "prelogout_location", player.home),
        ):
            with self.subTest(key=key):
                previous = getattr(obj, key)
                setattr(obj, key, value)
                self.assertFalse(apply_lobby_profile(account, player, self.lobby))
                setattr(obj, key, previous)
        player.key, player.db.desc, player.db.storm_avatar = "守望者", "海的那边。", "hat"
        session = self.session("websocket")
        self.handler.data_in(session, coast_lobby=[[json.dumps(self.lobby)], {}])
        self.handler.login(session, account)
        frame = self.web_snapshot(session)
        self.assertEqual((frame["name"], frame["avatar"], player.db.desc), ("守望者", "hat", "海的那边。"))
        self.assertIn(frame["identity"], IDENTITIES)
        self.assertIn(frame["color"], COLORS)

    def test_shared_headset_cannot_link_guests_to_a_verified_rokid_save(self):
        def enter(kind, subject, device):
            session = self.session("rokid-glasses")
            session.server_data["identity"] = {
                "kind": kind, "device": device, "account": "" if kind == "guest" else subject,
            }
            login_mini(session, subject)
            self.assertNotIn("identity", session.server_data)
            character = session.puppet.pk
            self.handler.disconnect(session)
            return character

        guest = enter("guest", "1" * 64, "d" * 64)
        verified = enter("rokid", "2" * 64, "d" * 64)
        self.assertNotEqual(guest, verified)
        self.assertEqual(GlassesIdentity.objects.filter(navigator_hash="d" * 64).count(), 2)
        self.assertEqual(GlassesIdentity.objects.get(kind="guest").rokid_hash, "")
        self.assertEqual(GlassesIdentity.objects.get(kind="rokid").rokid_hash, "2" * 64)
        self.assertEqual(enter("rokid", "2" * 64, "e" * 64), verified)
        self.assertEqual(enter("guest", "1" * 64, "d" * 64), guest)
        self.assertEqual(GlassesIdentity.objects.get(kind="rokid").navigator_hash, "e" * 64)

    def test_cannot_persist_an_unverified_rokid_alias(self):
        session = self.session("rokid-glasses")
        session.server_data["identity"] = {"kind": "guest", "device": "d" * 64, "account": self.subject}
        with self.assertRaises(PermissionDenied):
            login_mini(session, self.subject)
        self.assertFalse(MiniPlayer.objects.exists())
        self.assertFalse(GlassesIdentity.objects.exists())

    def test_glasses_traveler_is_applied_once_and_restored_with_progress(self):
        selected = {"name": "沈听潮", "avatar": "plume", "identity": "引航员", "color": "月白"}
        first = self.session("rokid-glasses")
        login_mini(first, self.subject, traveler=selected)
        player = first.puppet
        snapshot = glasses_room(player)
        self.assertEqual({key: snapshot[key] for key in selected}, selected)
        self.assertIn("白羽，身穿月白色的衣服", player.db.desc)
        self.handler.data_in(first, text=[["爬树"], {}])
        player.db.health = 12
        saved = (player.pk, player.db.desc)
        self.handler.disconnect(first)
        flush_cache()

        other = {"name": "苏晚舟", "avatar": "hat", "identity": "绘图师", "color": "朱红"}
        retry = self.session("rokid-glasses")
        login_mini(retry, self.subject, traveler=other)
        resumed = glasses_room(retry.puppet)
        self.assertEqual({key: resumed[key] for key in selected}, selected)
        self.assertEqual((retry.puppet.pk, retry.puppet.db.desc), saved)
        self.assertEqual(resumed["hp"], 12)
        self.assertIn("北边小路", resumed["actions"])
        self.assertEqual(MiniPlayer.objects.count(), 1)

    def test_traveler_collision_changes_only_the_new_name(self):
        choice = {"name": "沈听潮", "avatar": "hood", "identity": "采药人", "color": "松绿"}
        first, second = self.session("rokid-glasses"), self.session("rokid-glasses")
        login_mini(first, self.subject, traveler=choice)
        with patch("mini.accounts.random_name", return_value="林闻溪"):
            login_mini(second, "b" * 64, traveler=choice)
        self.assertEqual(first.puppet.key, "沈听潮")
        snapshot = glasses_room(second.puppet)
        self.assertEqual({key: snapshot[key] for key in choice}, {**choice, "name": "林闻溪"})
        self.assertNotEqual(second.account.pk, first.account.pk)

    def test_invalid_or_non_glasses_profile_never_provisions_an_account(self):
        choice = {"name": "林知秋", "avatar": "hat", "identity": "守灯人", "color": "海蓝"}
        self.assertTrue(valid_traveler(choice))
        for invalid in ([], {}, {"name": choice["name"]}, {**choice, "level": 99},
                        {**choice, "name": "林测试"}, {**choice, "name": "林知秋\n"},
                        {**choice, "identity": "管理员"}, {**choice, "avatar": ["hat"]},
                        {**choice, "color": "黑"}):
            self.assertFalse(valid_traveler(invalid))
            with self.assertRaises(PermissionDenied):
                login_mini(self.session("rokid-glasses"), self.subject, traveler=invalid)
        with self.assertRaises(PermissionDenied):
            login_mini(self.session(), self.subject, traveler=choice)
        self.assertFalse(MiniPlayer.objects.exists())

    def test_new_player_and_resume(self):
        first = self.session()
        login_mini(first, self.subject)
        self.assertTrue(first.logged_in)
        player = first.puppet
        name, avatar, description = player.key, player.db.storm_avatar, player.db.desc
        self.assertRegex(name, r"^[\u4e00-\u9fff]{3}$")
        self.assertTrue(avatar)
        self.assertTrue(description)
        self.assertIn(name, str(self.output.call_args_list))
        self.assertIn(description, str(self.output.call_args_list))
        self.assertEqual(player.location.key, "风暴海崖")
        self.assertEqual((player.db.health, player.db.health_max), (20, 20))
        self.assertFalse(first.account.has_usable_password())
        self.assertFalse(first.account.check_permstring("Helper"))
        self.assertNotIn(self.subject, str(self.output.call_args_list))
        self.assertNotIn("虚空大厅", str(self.output.call_args_list))
        self.assertIn("风暴海崖", str(self.output.call_args_list))
        for command in ("状态", "看自己"):
            self.output.reset_mock()
            self.handler.data_in(first, text=[[command], {}])
            self.assertIn(description, str(self.output.call_args_list))
        self.handler.data_in(first, text=[["爬树"], {}])
        self.handler.data_in(first, text=[["北"], {}])
        self.assertEqual(player.location.key, "临河客栈外")
        player.db.health = 13
        self.handler.disconnect(first)
        flush_cache()
        second = self.session()
        self.output.reset_mock()
        login_mini(second, self.subject)
        self.assertEqual(second.account.pk, first.account.pk)
        self.assertEqual(second.puppet.pk, player.pk)
        self.assertEqual(second.puppet.key, name)
        self.assertEqual(second.puppet.db.storm_avatar, avatar)
        self.assertEqual(second.puppet.db.desc, description)
        self.assertNotIn("你的形象", str(self.output.call_args_list))
        self.assertEqual(second.puppet.location.key, "临河客栈外")
        self.assertEqual(second.puppet.db.health, 13)
        self.assertTrue(second.puppet.tags.has("tutorial_climbed_tree", category="tutorial_world"))
        self.assertEqual(MiniPlayer.objects.count(), 1)
        self.assertEqual(AccountDB.objects.count(), 2)

    def test_name_collision_retries_without_changing_the_other_character(self):
        first, other = self.session(), self.session()
        with patch("mini.accounts.random_name", side_effect=["沈听潮", "沈听潮", "顾晚舟"]):
            login_mini(first, self.subject)
            login_mini(other, "b" * 64)
        self.assertEqual(first.puppet.key, "沈听潮")
        self.assertEqual(other.puppet.key, "顾晚舟")
        self.output.reset_mock()
        self.handler.data_in(first, text=[["看 顾晚舟"], {}])
        self.assertIn(other.puppet.db.desc, str(self.output.call_args_list))

    def test_login_upgrades_legacy_name_once_and_keeps_custom_description(self):
        first = self.session()
        login_mini(first, self.subject)
        first.puppet.key = "旅人ABC123"
        first.puppet.attributes.remove("storm_avatar")
        first.puppet.db.desc = "衣襟上绣着一艘小船。"
        self.handler.disconnect(first)
        flush_cache()
        second = self.session()
        self.output.reset_mock()
        login_mini(second, self.subject)
        character = second.puppet
        name, avatar = character.key, character.db.storm_avatar
        self.assertRegex(name, r"^[\u4e00-\u9fff]{3}$")
        self.assertTrue(avatar)
        self.assertEqual(character.db.desc, "衣襟上绣着一艘小船。")
        appearance = character.db.storm_appearance
        self.assertTrue(appearance)
        self.assertIn(appearance, str(self.output.call_args_list))
        self.assertNotIn("旅人ABC123", str(self.output.call_args_list))
        self.assertEqual(character.get_display_desc(character), f"{appearance}\n{character.db.desc}")
        self.handler.disconnect(second)
        flush_cache()
        third = self.session()
        self.output.reset_mock()
        with patch("mini.accounts.random_name", side_effect=AssertionError):
            login_mini(third, self.subject)
        self.assertEqual(third.puppet.key, name)
        self.assertEqual(third.puppet.db.storm_avatar, avatar)
        self.assertEqual(third.puppet.db.storm_appearance, appearance)
        self.assertNotIn("你的形象", str(self.output.call_args_list))

    def test_backfill_offline_characters_preserves_progress_and_retries_collisions(self):
        players = []
        for subject, name in [(self.subject, "旅人000123"), ("b" * 64, "旅人FAB456")]:
            session = self.session()
            login_mini(session, subject)
            player = session.puppet
            player.key = name
            del player.db.storm_avatar
            del player.db.desc
            self.handler.data_in(session, text=[["爬树"], {}])
            self.handler.data_in(session, text=[["北"], {}])
            player.db.health = 9
            item = evennia.create_object("typeclasses.objects.Object", key="旧地图", location=player)
            players.append((session.account.pk, player.pk, item.pk))
            self.handler.disconnect(session)
        flush_cache()
        with patch("mini.accounts.random_name", side_effect=["沈听潮", "沈听潮", "顾晚舟"]):
            self.assertEqual(backfill_legacy_travelers(), 2)
            self.assertEqual(backfill_legacy_travelers(), 0)
        flush_cache()
        names = set()
        for account_id, player_id, item_id in players:
            player = ObjectDB.objects.get(pk=player_id)
            names.add(player.key)
            self.assertEqual(player.db.creator_id, account_id)
            self.assertIsNone(player.location)
            self.assertEqual(player.db.prelogout_location.key, "临河客栈外")
            self.assertEqual(player.db.health, 9)
            self.assertTrue(player.tags.has("tutorial_climbed_tree", category="tutorial_world"))
            self.assertIn(item_id, [item.pk for item in player.contents])
            self.assertTrue(player.db.storm_avatar)
            self.assertTrue(player.db.desc)
        self.assertEqual(names, {"沈听潮", "顾晚舟"})
        resumed = self.session()
        self.output.reset_mock()
        login_mini(resumed, self.subject)
        self.assertEqual(resumed.puppet.pk, players[0][1])
        self.assertIn(resumed.puppet.db.desc, str(self.output.call_args_list))
        self.assertFalse(resumed.puppet.db.storm_profile_pending)

    def test_backfill_ignores_similar_names_and_unowned_characters(self):
        session = self.session()
        login_mini(session, self.subject)
        player = session.puppet
        player.key = "旅人ABC12G"
        previous = (player.key, player.db.storm_avatar, player.db.desc)
        unowned = evennia.create_object("typeclasses.characters.Character", key="旅人ABCDE1")
        unowned.db.creator_id = session.account.pk
        self.handler.disconnect(session)
        self.assertEqual(backfill_legacy_travelers(), 0)
        self.assertEqual(unowned.key, "旅人ABCDE1")
        self.assertIsNone(unowned.db.storm_avatar)
        other = self.session()
        login_mini(other, self.subject)
        self.assertEqual((other.puppet.key, other.puppet.db.storm_avatar, other.puppet.db.desc), previous)
        other.puppet.key = "旅人888888"
        self.handler.disconnect(other)
        MiniPlayer.objects.filter(pk=self.subject).update(account=None)
        self.assertEqual(backfill_legacy_travelers(), 0)
        self.assertEqual(player.key, "旅人888888")

    def test_only_one_session_and_separate_players(self):
        first, retry, other = self.session(), self.session(), self.session()
        login_mini(first, self.subject)
        login_mini(retry, self.subject)
        self.assertFalse(first.logged_in)
        self.assertEqual(first.account.pk, retry.account.pk)
        login_mini(other, "b" * 64)
        self.assertNotEqual(retry.account.pk, other.account.pk)
        self.assertNotEqual(retry.puppet.pk, other.puppet.pk)
        with self.assertRaises(PermissionDenied):
            login_mini(retry, "b" * 64)
        self.assertEqual(MiniPlayer.objects.count(), 2)
        # A damaged last-character pointer must never lead to a takeover.
        self.handler.disconnect(retry)
        retry.account.db._last_puppet = other.puppet
        with self.assertRaises(PermissionDenied):
            login_mini(self.session(), self.subject)
        self.assertTrue(other.logged_in)
        self.assertEqual(other.puppet.db.creator_id, other.account.pk)

    def test_reject_invalid_disabled_banned_or_privileged_accounts(self):
        for subject in [None, "7", self.subject + "\n", "z" * 64]:
            with self.assertRaises(PermissionDenied):
                login_mini(self.session(), subject)
        with self.settings(NEW_ACCOUNT_REGISTRATION_ENABLED=False):
            with self.assertRaises(PermissionDenied):
                login_mini(self.session(), self.subject)
        self.assertFalse(MiniPlayer.objects.exists())
        first = self.session()
        login_mini(first, self.subject)
        account = first.account
        self.handler.disconnect(first)
        ServerConfig.objects.conf("server_bans", [(account.key.lower(), None, None)])
        with self.assertRaises(PermissionDenied):
            login_mini(self.session(), self.subject)
        ServerConfig.objects.conf("server_bans", [])
        for changes in ({"is_active": False}, {"is_staff": True}, {"is_superuser": True}):
            values = dict(is_active=True, is_staff=False, is_superuser=False)
            values.update(changes)
            AccountDB.objects.filter(pk=account.pk).update(**values)
            with self.assertRaises(PermissionDenied):
                login_mini(self.session(), self.subject)
        for invalid in (None, self.owner):
            MiniPlayer.objects.filter(pk=self.subject).update(account=invalid)
            with self.assertRaises(PermissionDenied):
                login_mini(self.session(), self.subject)
        self.assertEqual(AccountDB.objects.count(), 2)

    def test_creation_error_rolls_back_subject_account_and_character(self):
        before = ObjectDB.objects.count()
        with patch("typeclasses.accounts.Account.create_character", return_value=(None, ["failed"])):
            with self.assertRaises(RuntimeError):
                login_mini(self.session(), self.subject)
        self.assertEqual(AccountDB.objects.count(), 1)
        self.assertEqual(ObjectDB.objects.count(), before)
        self.assertFalse(MiniPlayer.objects.exists())
        login_mini(self.session(), self.subject)
        self.assertEqual(MiniPlayer.objects.count(), 1)

    def test_existing_name_is_never_used_as_an_identity(self):
        existing = evennia.create_account("Tide" + "c" * 12, email=None, password=None)
        with patch("mini.accounts.secrets.token_hex", return_value="c" * 12):
            with self.assertRaises(ValueError):
                login_mini(self.session(), self.subject)
        self.assertFalse(MiniPlayer.objects.exists())
        new = self.session()
        login_mini(new, self.subject)
        self.assertNotEqual(new.account.pk, existing.pk)
