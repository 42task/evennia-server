"""Exercise actual session logins against a disposable, provisioned game."""

from unittest.mock import patch

import evennia
from django.core.exceptions import PermissionDenied
from django.test import TransactionTestCase
from evennia.accounts.models import AccountDB
from evennia.objects.models import ObjectDB
from evennia.server import initial_setup
from evennia.server.models import ServerConfig
from evennia.utils.idmapper.models import flush_cache

from mini.accounts import login_mini
from mini.models import MiniPlayer
from server.conf.serversession import ServerSession
from world.provision import provision


class TestMiniAccounts(TransactionTestCase):
    reset_sequences = True
    subject = "a" * 64

    def setUp(self):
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

    def session(self):
        session = ServerSession()
        session.init_session("wechat-mini", "192.0.2.1", self.handler)
        self.next_id += 1
        session.sessid = self.next_id
        self.handler[session.sessid] = session
        self.addCleanup(self.handler.pop, session.sessid, None)
        return session

    def test_new_player_and_resume(self):
        first = self.session()
        login_mini(first, self.subject)
        self.assertTrue(first.logged_in)
        player = first.puppet
        self.assertEqual(player.location.key, "风暴海崖")
        self.assertEqual((player.db.health, player.db.health_max), (20, 20))
        self.assertFalse(first.account.has_usable_password())
        self.assertFalse(first.account.check_permstring("Helper"))
        self.assertNotIn(self.subject, str(self.output.call_args_list))
        self.assertNotIn("虚空大厅", str(self.output.call_args_list))
        self.assertIn("风暴海崖", str(self.output.call_args_list))
        self.handler.data_in(first, text=[["爬树"], {}])
        self.handler.data_in(first, text=[["北"], {}])
        self.assertEqual(player.location.key, "临河客栈外")
        player.db.health = 13
        self.handler.disconnect(first)
        flush_cache()
        second = self.session()
        login_mini(second, self.subject)
        self.assertEqual(second.account.pk, first.account.pk)
        self.assertEqual(second.puppet.pk, player.pk)
        self.assertEqual(second.puppet.location.key, "临河客栈外")
        self.assertEqual(second.puppet.db.health, 13)
        self.assertTrue(second.puppet.tags.has("tutorial_climbed_tree", category="tutorial_world"))
        self.assertEqual(MiniPlayer.objects.count(), 1)
        self.assertEqual(AccountDB.objects.count(), 2)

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
