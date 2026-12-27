"""Check first start against the test runner's empty, migrated database."""

from unittest.mock import patch

from django.test import TransactionTestCase
from evennia import TICKER_HANDLER, create_object, search_object
from evennia.accounts.models import AccountDB
from evennia.objects.models import ObjectDB
from evennia.server import initial_setup
from evennia.server.models import ServerConfig
from evennia.utils.idmapper.models import flush_cache

from world.provision import MARKER, provision


class TestProvision(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.addCleanup(flush_cache)
        self.enterContext(patch.object(initial_setup, "collectstatic"))
        self.enterContext(patch.object(TICKER_HANDLER, "add"))
        AccountDB.objects.create_superuser(username="test_owner", password=None, is_active=False)

    def test_install_once_and_preserve_player_changes(self):
        self.assertTrue(provision())
        self.assertEqual(AccountDB.objects.count(), 1)
        owner = AccountDB.objects.get(pk=1)
        self.assertFalse(owner.is_active)
        self.assertFalse(owner.has_usable_password())
        self.assertEqual(ObjectDB.objects.count(), 67)
        for i in range(1, 17):
            self.assertEqual(len(search_object(f"tut#{i:02}")), 1)
        self.assertEqual(search_object("掌柜")[0].location.key, "临河客栈")
        cliff = search_object("tut#02")[0]
        self.assertEqual(cliff.key, "风暴海崖")
        player = create_object("typeclasses.characters.Character", key="游人", location=cliff)
        path = search_object("北边小路")[0]
        self.assertFalse(path.access(player, "traverse"))
        player.tags.add("tutorial_climbed_tree", category="tutorial_world")
        cliff.db.desc = "玩家改变了场景"
        self.assertFalse(provision())
        self.assertTrue(path.access(player, "traverse"))
        self.assertEqual(cliff.db.desc, "玩家改变了场景")
        self.assertEqual(ObjectDB.objects.count(), 68)

    def test_failed_map_rolls_back_and_retries_from_limbo(self):
        with patch("typeclasses.ai_npc.ensure_innkeeper", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "掌柜"):
                provision()
        self.assertIsNone(ServerConfig.objects.conf(MARKER))
        self.assertEqual(ObjectDB.objects.count(), 2)
        self.assertEqual(ObjectDB.objects.values_list("db_key", flat=True).get(pk=2), "Limbo")
        flush_cache()  # A retry normally runs in a new process.
        self.assertTrue(provision())
        self.assertEqual(ObjectDB.objects.count(), 67)

    def test_reject_unmarked_existing_world(self):
        initial_setup.create_objects()
        ServerConfig.objects.conf("last_initial_setup_step", "done")
        create_object("typeclasses.rooms.Room", key="另一个世界")
        with self.assertRaisesRegex(RuntimeError, "拒绝覆盖"):
            provision()
        self.assertEqual(ObjectDB.objects.count(), 3)
        self.assertIsNone(ServerConfig.objects.conf(MARKER))
