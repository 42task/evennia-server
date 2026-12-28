"""Exercise region creation on a fresh tutorial without touching a live game."""

from unittest.mock import Mock, patch

from django.test import TransactionTestCase
from evennia import TICKER_HANDLER, search_object
from evennia.accounts.models import AccountDB
from evennia.objects.models import ObjectDB
from evennia.server import initial_setup
from evennia.utils.idmapper.models import flush_cache

from typeclasses.ai_npc import ensure_innkeeper
from world.provision import build_region, provision


class TestRegions(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.addCleanup(flush_cache)
        self.enterContext(patch.object(initial_setup, "collectstatic"))
        self.enterContext(patch.object(TICKER_HANDLER, "add"))
        AccountDB.objects.create_superuser(username="test_owner", password=None, is_active=False)
        provision()

    def test_coast_clones_its_own_inn_and_joins_the_public_bridge(self):
        keeper = ensure_innkeeper()
        line = build_region("coast", "coast-2")
        self.assertEqual(set(line), {9, *range(11, 21), 22, 67})
        self.assertEqual(line[15].location, line[9])
        self.assertEqual(line[15].destination, line[14])
        self.assertEqual(line[18].destination, line[17])
        self.assertEqual(line[20].db.rack_id, "rack_barrel")
        self.assertEqual(line[22].destination, search_object("tut#05")[0])
        self.assertEqual(line[67].location, line[17])
        self.assertNotEqual(line[67], keeper)
        self.assertEqual(ensure_innkeeper(line[9]), line[67])
        self.assertEqual(ensure_innkeeper(), keeper)
        self.assertEqual(ObjectDB.objects.get_by_tag("coast-2", "storm_region").count(), len(line))
        for number, obj in line.items():
            self.assertEqual(obj.db.storm_key, "coast-2")
            self.assertEqual(obj.db.storm_number, number)
        with self.assertRaises(ValueError):
            build_region("coast", "coast-2")

    def test_castle_routes_success_locally_and_failure_to_the_public_dungeon(self):
        castle = build_region("castle", "party-a")
        self.assertEqual(set(castle), {*range(29, 64), 65})
        for index in range(1, 17):
            self.assertEqual(len(search_object(f"tut#{index:02}")), 1)
        self.assertEqual(castle[38].home, castle[34])
        self.assertFalse(castle[38].db.is_dead)
        self.assertEqual(castle[39].location, castle[38])
        self.assertFalse(castle[30].access(castle[38], "traverse"))
        self.assertEqual(castle[65].destination, search_object("tut#16")[0])
        for number in range(51, 60, 2):
            door = castle[number]
            self.assertEqual(search_object(door.db.success_teleport_to)[0], castle[61])
            self.assertEqual(search_object(door.db.failure_teleport_to)[0], search_object("tut#08")[0])
        bridge = search_object("tut#05")[0]
        self.assertEqual(castle[30].destination, bridge)
        visitor = Mock(has_account=True)
        visitor.ndb.batch_batchmode = False
        bridge.at_object_receive(visitor, castle[29])
        self.assertEqual(visitor.db.tutorial_bridge_position, 4)
