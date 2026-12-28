"""Real map movement with a controlled set of connected characters."""

from unittest.mock import Mock, PropertyMock, patch

from django.test import TransactionTestCase, override_settings
from evennia import TICKER_HANDLER, create_object, search_object
from evennia.accounts.models import AccountDB
from evennia.objects.models import ObjectDB
from evennia.server import initial_setup
from evennia.utils.idmapper.models import flush_cache

from world import lines, parties
from world.provision import provision


@override_settings(STORM_LINE_CAPACITY=2)
class TestLines(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.addCleanup(flush_cache)
        self.enterContext(patch.object(initial_setup, "collectstatic"))
        self.enterContext(patch.object(TICKER_HANDLER, "add"))
        self.enterContext(patch.object(TICKER_HANDLER, "remove"))
        AccountDB.objects.create_superuser(username="test_owner", password=None, is_active=False)
        provision()
        self.cliff = search_object("tut#02")[0]
        self.gate = search_object("tut#09")[0]
        self.a, self.b, self.c = [
            create_object("typeclasses.characters.Character", key=name, location=self.cliff.home)
            for name in ("Alpha", "Beta", "Gamma")
        ]
        self.connected = {self.a, self.b, self.c}
        self.enterContext(patch("world.lines.online", return_value=self.connected))

    def test_shared_capacity_and_manual_switch_preserve_progress(self):
        a, b, c = self.a, self.b, self.c
        a.move_to(self.cliff)
        b.move_to(search_object("tut#04")[0])
        c.move_to(self.cliff)
        self.assertEqual(lines.counts("coast"), {1: 2, 2: 1})
        self.assertIn("已满", lines.switch(c, "Alpha"))
        self.assertIn("找不到这条线", lines.switch(c, "999"))
        self.assertEqual(lines.available("coast"), [1, 2])
        item = create_object("typeclasses.objects.Object", key="随身物", location=c)
        c.tags.add("rack_barrel", category="tutorial_world")
        c.db.health = 7
        self.connected.remove(a)
        self.assertIn("已切换", lines.switch(c, "Beta"))
        self.assertEqual(c.location, self.cliff)
        self.assertEqual(c.db.health, 7)
        self.assertTrue(c.tags.has("rack_barrel", category="tutorial_world"))
        self.assertEqual(item.location, c)
        self.assertIn("已切换", lines.switch(c, "2"))
        self.assertEqual(lines.place(c.location), ("coast", 2, 9))
        self.assertEqual(lines.available("coast"), [1, 2])

    def test_new_mini_and_returning_characters_do_not_overfill(self):
        for player in (self.a, self.b):
            player.move_to(self.cliff)
        # A new mini character already has a room before the first puppet.
        c = self.c
        c.location = self.cliff
        c.at_pre_puppet(Mock())
        self.assertEqual(lines.place(c.location), ("coast", 2, 9))
        c.location = None
        c.db.prelogout_location = search_object("tut#04")[0]
        c.at_pre_puppet(Mock())
        self.assertEqual(lines.place(c.location), ("coast", 2, 17))
        self.assertEqual(lines.counts("coast"), {1: 2, 2: 1})

    def test_castle_capacity_independent_of_coast(self):
        for player in self.connected:
            player.move_to(self.gate)
        self.assertEqual(lines.counts("castle"), {1: 2, 2: 1})
        self.assertEqual(lines.available("coast"), [1])
        other = next(p for p in self.connected if p.location != self.gate)
        other.move_to(lines._objects("castle:2")[34])
        self.assertIn("回到残破门楼", lines.switch(other, "1"))

    def test_offline_party_does_not_enter_next_occupants_castle(self):
        a, b, c = self.a, self.b, self.c
        parties.invite(a, b)
        parties.reply(b, True)
        parties.create(c)
        a.move_to(self.gate)
        b.move_to(self.gate)
        self.assertEqual(a.location, b.location)
        first = a.location
        items = lines._objects(first.db.storm_key)
        a.move_to(items[34])
        drop = create_object("typeclasses.objects.Object", key="行囊", location=a.location)
        drop.db.storm_dropped_by = a
        drop.tags.add(first.db.storm_key, category="storm_drop")
        for player in (a, b):
            self.connected.remove(player)
            player.at_post_unpuppet()
        self.assertEqual(drop.location, a)
        self.assertIsNone(first.db.storm_owner)
        c.move_to(self.gate)
        self.assertEqual(c.location, first)
        self.assertEqual(c.location.db.storm_owner, parties.party_id(c))
        a.at_pre_puppet(Mock())
        self.connected.add(a)
        self.assertEqual(lines.place(a.location).number, 34)
        self.assertNotEqual(a.location.db.storm_key, c.location.db.storm_key)
        parties.leave(a, disband=True)
        self.assertEqual(a.location, self.gate)
        self.assertEqual(b.db.prelogout_location, self.gate)
        self.assertEqual(c.location.db.storm_owner, parties.party_id(c))

    def test_stale_private_save_without_membership_goes_to_public_gate(self):
        parties.create(self.a)
        self.a.move_to(self.gate)
        self.b.location = None
        self.b.db.prelogout_location = self.a.location
        self.b.at_pre_puppet(Mock())
        self.assertEqual(self.b.location, self.gate)

    def test_recycled_castle_does_not_expose_crash_leftovers(self):
        a, b = self.a, self.b
        parties.create(a)
        parties.create(b)
        a.move_to(self.gate)
        gate = a.location
        # Lost process before Evennia's normal unpuppet hook.
        self.connected.remove(a)
        b.move_to(self.gate)
        self.assertEqual(b.location, gate)
        self.assertIsNone(a.location)
        self.assertEqual(a.db.prelogout_location, gate)
        self.assertNotIn(a, gate.contents)

    def test_dropped_tutorial_gear_still_cleared_on_exit(self):
        from commands.chinese import CmdDrop, CmdPickUp

        a, b = self.a, self.b
        parties.invite(a, b)
        parties.reply(b, True)
        a.move_to(self.gate)
        b.move_to(self.gate)
        weapon = create_object("world.tutorial.objects.TutorialWeapon", key="旧剑", location=a)
        weapon_id = weapon.id
        self.assertFalse(weapon.at_pre_give(a, a.location))
        for cls in (CmdDrop, CmdPickUp, CmdDrop):
            command = cls()
            command.caller = a
            command.args = "旧剑"
            command.number = 1
            command.func()
            self.assertEqual(weapon.location, a.location if cls == CmdDrop else a)
            self.assertEqual(bool(weapon.attributes.has("storm_dropped_by")), cls == CmdDrop)
        outro = search_object("tut#16")[0]
        with patch.object(type(a), "has_account", new_callable=PropertyMock, return_value=True):
            a.move_to(outro)
        self.assertFalse(ObjectDB.objects.filter(pk=weapon_id).exists())
        self.assertEqual(lines.place(b.location).region, "party")
