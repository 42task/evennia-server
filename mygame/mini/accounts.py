"""Bind a verified mini-program subject on the Evennia Server thread."""

import re
import secrets

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from evennia import create_account, search_object
from evennia.accounts.models import AccountDB
from evennia.comms.models import ChannelDB

from mini.models import MiniPlayer
from typeclasses.accounts import Account
from world.tutorial.rooms import IntroRoom, WeatherRoom


def _new_account():
    # No input from the client becomes part of the name, password or permissions.
    # Using Evennia's passwordless factory avoids blocking the reactor on hashing
    # a throwaway password. Explicitly set Django's unusable flag before commit.
    account = create_account(
        key="Tide" + secrets.token_hex(6), email=None, password=None, permissions=["Player"]
    )
    account.set_unusable_password()
    account.save(update_fields=["password"])
    account.db.FIRST_LOGIN = True
    for info in settings.DEFAULT_CHANNELS:
        channel = ChannelDB.objects.get_channel(info["key"])
        if channel and channel.access(account, "listen"):
            channel.connect(account)
    return account


def _start_adventure(account):
    # Resolve the map by its stable aliases. Never depend on the world's dbrefs.
    (intro,) = search_object("tut#01", typeclass=IntroRoom)
    (cliff,) = search_object("tut#02", typeclass=WeatherRoom)
    character, errors = account.create_character(location=cliff, permissions=["Player"])
    if not character or errors:
        raise RuntimeError("Could not create a mini-program character.")
    # Spawn after the prologue with the same initial state as IntroRoom.
    # Character names are normally normalized to Latin by Evennia's factory.
    name = "旅人" + secrets.token_hex(3).upper()
    if not character.validate_name(name, account=account):
        character.key = name
    character.db.health = character.db.health_max = intro.db.char_health or 20
    account.attributes.add("_quell", True)
    return character


@transaction.atomic
def _resolve(subject, address):
    # Serialize first use by subject *before* creating any Evennia objects.
    # An error anywhere in provisioning rolls the reservation back as well.
    link, created = MiniPlayer.objects.select_for_update().get_or_create(subject=subject)
    if created:
        if not settings.NEW_ACCOUNT_REGISTRATION_ENABLED:
            raise PermissionDenied
        account = _new_account()
        link.account = account
        link.save(update_fields=["account"])
    else:
        account = AccountDB.objects.select_for_update().filter(
            pk=link.account_id, is_active=True, is_staff=False, is_superuser=False, db_is_bot=False
        ).first()
    if (
        not account or account.pk == 1 or account.has_usable_password()
        or account.is_staff or account.is_superuser or not account.is_active
        or account.check_permstring("Helper")
        or Account.is_banned(username=account.key, ip=address)
    ):
        raise PermissionDenied

    characters = account.characters.all()
    if not characters:
        # Also handles a player who deliberately deleted their only character.
        character = _start_adventure(account)
    else:
        character = account.db._last_puppet
        if (
            not character or character.pk == 1 or character not in characters
            or character.db.creator_id != account.pk or character.check_permstring("Helper")
        ):
            raise PermissionDenied
    return account, character


def login_mini(session, subject):
    """Log a new Portal-verified session in. Caller disconnects on any failure."""
    if (
        session.logged_in or session.account or not isinstance(subject, str)
        or not re.fullmatch("[0-9a-f]{64}", subject)
        or Account.is_banned(ip=session.address)
    ):
        raise PermissionDenied
    account, character = _resolve(subject, session.address)
    # Wait for a durable binding before publishing a login or taking over an
    # earlier session. Evennia restores the puppet and its prelogout location.
    session.sessionhandler.login(session, account)
    if session.puppet != character:
        raise RuntimeError("Mini-program character could not enter the game.")
