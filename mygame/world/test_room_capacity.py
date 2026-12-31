"""Public room overflow on a real tutorial map in the empty Evennia test DB."""

from unittest.mock import Mock, patch

from django.test import TransactionTestCase, override_settings
from evennia import SESSION_HANDLER, TICKER_HANDLER, create_object, search_object
from evennia.accounts.models import AccountDB
from evennia.server import initial_setup
from evennia.utils.idmapper.models import flush_cache

from world import lines, parties
from world.provision import provision


@override_settings(STORM_LINE_CAPACITY=30, STORM_ROOM_CAPACITY=5, STORM_ROOM_CAPACITIES={})
class TestRoomCapacity(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.addCleanup(flush_cache)
        self.enterContext(patch.object(initial_setup, "collectstatic"))
        self.enterContext(patch.object(TICKER_HANDLER, "add"))
        self.enterContext(patch.object(TICKER_HANDLER, "remove"))
        AccountDB.objects.create_superuser(username="test_owner", password=None, is_active=False)
        provision()
        self.outside = search_object("tut#03")[0]
        self.inn = search_object("tut#04")[0]
        self.door = next(obj for obj in self.outside.exits if obj.destination == self.inn)
        self.players = [
            create_object("typeclasses.characters.Character", key=name, location=self.inn.home)
            for name in ("Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta")
        ]
        self.sessions = [Mock(get_puppet=Mock(return_value=p)) for p in self.players]
        self.enterContext(patch.object(SESSION_HANDLER, "get_sessions", return_value=self.sessions))

    def test_sixth_arrival_through_door_overflows_only_the_full_room(self):
        # One character with two sessions still takes one place. The innkeeper takes none.
        self.sessions.append(Mock(get_puppet=Mock(return_value=self.players[0])))
        for player in self.players:
            self.assertTrue(player.move_to(self.outside))
            self.assertEqual(player.location, self.outside)
            self.assertTrue(player.move_to(self.door))
        self.assertTrue(all(p.location == self.inn for p in self.players[:5]))
        last = self.players[-1]
        self.assertEqual(lines.place(last.location), ("coast", 2, 17))
        self.assertEqual(lines.counts("coast"), {1: 5, 2: 1})
        # The overflow copy's own exit must still lead to its own street.
        self.assertTrue(last.move_to(lines._objects("coast:2")[19]))
        self.assertEqual(lines.place(last.location), ("coast", 2, 14))
        self.assertEqual(lines.available("coast"), [1, 2])

    @override_settings(STORM_ROOM_CAPACITIES={17: 2})
    def test_room_override_applies_to_copies_and_reuses_open_spaces(self):
        a, b, c, d, e, f = self.players
        for player in (a, b, c, d, e):
            player.move_to(self.outside)
            self.assertEqual(player.location, self.outside)
        for player in (a, b, c, d, e):
            player.move_to(self.door)
        self.assertEqual(lines.counts("coast"), {1: 2, 2: 2, 3: 1})
        self.assertEqual(lines.place(e.location), ("coast", 3, 17))
        # An offline character left on the map must not occupy a place.
        self.sessions.pop(0)
        f.move_to(self.inn)
        self.assertEqual(f.location, self.inn)
        self.assertEqual(lines.available("coast"), [1, 2, 3])

    @override_settings(STORM_ROOM_CAPACITIES={17: 2})
    def test_login_and_explicit_switch_check_the_destination_room(self):
        a, b, returning, new = self.players[:4]
        a.move_to(self.inn)
        b.move_to(self.inn)
        returning.location = None
        returning.db.prelogout_location = self.inn
        returning.db.health = 7
        returning.at_pre_puppet(Mock())
        new.location = self.inn
        new.at_pre_puppet(Mock())
        self.assertEqual(lines.place(returning.location), ("coast", 2, 17))
        self.assertEqual(new.location, returning.location)
        for selection in ("1", a.key):
            self.assertIn("满", lines.switch(returning, selection))
            self.assertEqual(returning.location, new.location)
        self.assertEqual(lines.available("coast"), [1, 2])
        a.move_to(self.outside)
        self.assertIn("已切换", lines.switch(returning, b.key))
        self.assertEqual(returning.location, self.inn)
        self.assertEqual(returning.db.health, 7)

    def test_full_public_gate_does_not_split_a_private_party(self):
        gate = search_object("tut#09")[0]
        for player in self.players:
            player.move_to(gate)
        self.assertEqual(lines.counts("castle"), {1: 5, 2: 1})
        leader, *members = self.players[:5]
        for member in members:
            parties.invite(leader, member)
            parties.reply(member, True)
        for player in self.players[:5]:
            player.move_to(gate, move_type="party_enter")
        self.assertEqual(lines.place(leader.location).region, "party")
        self.assertTrue(all(p.location == leader.location for p in members))
        self.assertEqual(lines.counts("castle"), {2: 1})
        self.assertEqual(lines.place(self.players[-1].location), ("castle", 2, 29))
