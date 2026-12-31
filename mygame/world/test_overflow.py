"""Check shared map boundaries and doors that teleport on arrival."""

from unittest.mock import PropertyMock, patch

from django.test import SimpleTestCase, TransactionTestCase, override_settings
from evennia import TICKER_HANDLER, create_object, search_object
from evennia.accounts.models import AccountDB
from evennia.server import initial_setup
from evennia.utils.idmapper.models import flush_cache

from world import lines
from world.provision import provision
from world.room_limits import REGION_OF, parse_capacities


class TestLimits(SimpleTestCase):
    def test_config(self):
        self.assertEqual(parse_capacities(""), {})
        self.assertEqual(parse_capacities("9=5, 17=3"), {9: 5, 17: 3})
        for invalid in ("41=9", "17=0", "17=4,17=3", "17?", "17=two"):
            with self.assertRaises(ValueError):
                parse_capacities(invalid)


@override_settings(STORM_ROOM_CAPACITY=1, STORM_ROOM_CAPACITIES={}, STORM_LINE_CAPACITY=30)
class TestPublicCopies(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.addCleanup(flush_cache)
        self.enterContext(patch.object(initial_setup, "collectstatic"))
        self.enterContext(patch.object(TICKER_HANDLER, "add"))
        self.enterContext(patch.object(TICKER_HANDLER, "remove"))
        AccountDB.objects.create_superuser(username="test_owner", password=None, is_active=False)
        provision()
        self.first, self.second = [
            create_object("typeclasses.characters.Character", key=key, location=None)
            for key in ("First", "Second")
        ]
        self.enterContext(patch("world.lines.online", return_value={self.first, self.second}))

    def test_all_persistent_rooms_have_a_reusable_equivalent(self):
        for number, region in REGION_OF.items():
            with self.subTest(number=number):
                original = lines._original(number)
                self.assertEqual(lines.place(original), (region, 1, number))
                self.first.location = original
                other = lines.destination(self.second, original, "login")
                self.assertEqual(lines.place(other), (region, 2, number))
                self.assertEqual(other.key, original.key)
                self.assertEqual(other.typeclass_path, original.typeclass_path)
                self.assertEqual(lines.destination(self.second, original, "move"), other)
                self.first.location = other
                self.assertEqual(lines.destination(self.second, other, "move"), original)
        self.assertEqual(lines._objects("passage:2")[26].destination, lines._original(9))
        self.assertEqual(lines._objects("foyer:2")[10].destination, lines._original(9))
        for index in range(1, 17):
            self.assertEqual(len(search_object(f"tut#{index:02}")), 1)

    def test_dark_room_teleport_runs_arrival_hook_only_in_allocated_copy(self):
        self.first.location = lines._original(27)
        self.second.location = lines._original(48)
        self.second.db.puzzle_clue = 99
        door = next(e for e in self.second.location.exits if e.destination.db.puzzle_value == 0)
        with patch.object(type(self.second), "has_account", new_callable=PropertyMock, return_value=True):
            with patch.object(self.first.location, "at_object_receive") as original_hook:
                self.second.db.health = 3
                self.second.db.health_max = 23
                self.assertTrue(self.second.move_to(door))
                original_hook.assert_not_called()
        self.assertEqual(lines.place(self.second.location), ("passage", 2, 27))
        self.assertEqual(self.second.db.health, 23)
        self.assertFalse(self.second.location.db.is_lit)

    def test_automatic_line_only_rooms_cannot_reset_bridge_or_quest_by_switch(self):
        for number in (2, 3, 5, 21, 23, 24, 27, 64):
            original = lines._original(number)
            self.first.location = original
            self.second.location = lines.destination(self.second, original, "login")
            self.assertIn("请在海岸", lines.switch(self.second, "1"))
            self.assertNotEqual(self.second.location, original)
