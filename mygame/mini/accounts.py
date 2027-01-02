"""Bind verified mini accounts and provision public traveler profiles on the Server."""

import re
import secrets

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from evennia import create_account, search_object
from evennia.accounts.models import AccountDB
from evennia.comms.models import ChannelDB

from mini.models import GlassesIdentity, MiniPlayer
from mini.travelers import AVATARS, COLORS, IDENTITIES, random_name, selected_appearance, valid_traveler
from typeclasses.accounts import Account
from typeclasses.characters import Character
from world.tutorial.rooms import IntroRoom, WeatherRoom


# The old generator used secrets.token_hex(3).upper().
_LEGACY_NAME = re.compile(r"旅人[0-9A-F]{6}")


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


def _owns_player(account, character):
    return (
        account and account.pk != 1 and account.is_active and not account.is_staff
        and not account.is_superuser and not account.db_is_bot and not account.check_permstring("Helper")
        and isinstance(character, Character) and character.pk != 1
        and character.db.creator_id == account.pk and not character.check_permstring("Helper")
        and character in account.characters
    )


@transaction.atomic
def change_outfit(account, character, raw):
    """Keep all progression and the original distinctive detail of a generated portrait."""
    from mini.travelers import display_outfit, outfit_choice

    outfit = outfit_choice(raw)
    if not outfit or character.account != account or not _owns_player(account, character):
        return
    db = character.db
    avatar, color = outfit["avatar"], outfit["color"]
    if (db.storm_avatar, db.storm_color) == (avatar, color):
        return
    field = "storm_appearance" if db.storm_appearance else "desc"
    before = getattr(db, field)
    after = display_outfit(before, db.storm_avatar, color, new_avatar=avatar)
    if after != before:
        setattr(db, field, after)
    db.storm_avatar = avatar
    db.storm_color = color


@transaction.atomic
def apply_lobby_profile(account, character, profile):
    """Only claim the untouched default character, before its first arrival."""
    if (not valid_traveler(profile) or not account.db.FIRST_LOGIN or not account.has_usable_password()
            or not _owns_player(account, character) or len(account.characters) != 1
            or character.key.casefold() != character.normalize_name(account.key).casefold()
            or character.db.desc not in (None, "", character.default_description)
            or character.db.prelogout_location or character.db.health is not None
            or character.db.health_max is not None or character.db.storm_profile_pending
            or character.db.storm_appearance or character.db.storm_avatar
            or character.db.storm_identity or character.db.storm_color):
        return False
    return _assign_profile(account, character, profile)


def _traits(character):
    """Preserve existing choices when upgrading an incomplete or legacy profile."""
    db = character.db
    return {
        "avatar": db.storm_avatar if db.storm_avatar in AVATARS else secrets.choice(AVATARS),
        "identity": db.storm_identity if db.storm_identity in IDENTITIES else secrets.choice(IDENTITIES),
        "color": db.storm_color if db.storm_color in COLORS else secrets.choice(COLORS),
    }


def ensure_profile(account, character):
    """Backfill only absent public fields. Keep old names, bios and progress."""
    db = character.db
    if db.storm_avatar in AVATARS and db.storm_identity in IDENTITIES and db.storm_color in COLORS:
        return
    if not _owns_player(account, character):
        return
    with transaction.atomic():
        for field, value in _traits(character).items():
            if getattr(db, "storm_" + field) != value:
                setattr(db, "storm_" + field, value)


def _assign_profile(account, character, traveler=None):
    """Apply the Chinese name after the factory's Latin normalization."""
    for attempt in range(32):
        # A collision only replaces the name. Keep the rest of the preview.
        name = traveler["name"] if traveler and not attempt else random_name()
        if name == character.key or not character.validate_name(name, account=account):
            break
    else:
        # Never block an existing player's login. Retry on the next visit.
        return False

    traveler = traveler or _traits(character)
    description = selected_appearance(traveler)
    character.key = name
    character.db.storm_avatar = traveler["avatar"]
    character.db.storm_identity = traveler["identity"]
    character.db.storm_color = traveler["color"]
    if character.db.desc and character.db.desc != character.default_description:
        # Keep any player-written introduction intact.
        character.db.storm_appearance = description
    else:
        character.db.desc = description
    character.db.storm_profile_pending = True
    return True


def _start_adventure(account, traveler=None):
    # Resolve the map by its stable aliases. Never depend on the world's dbrefs.
    (intro,) = search_object("tut#01", typeclass=IntroRoom)
    (cliff,) = search_object("tut#02", typeclass=WeatherRoom)
    character, errors = account.create_character(location=cliff, permissions=["Player"])
    if not character or errors:
        raise RuntimeError("Could not create a mini-program character.")
    if not _assign_profile(account, character, traveler):
        raise RuntimeError("Could not find an available character name.")
    # Spawn after the prologue with the same initial state as IntroRoom.
    character.db.health = character.db.health_max = intro.db.char_health or 20
    account.attributes.add("_quell", True)
    return character


def _is_player(account):
    return (
        account and account.pk != 1 and not account.has_usable_password()
        and not account.is_staff and not account.is_superuser and account.is_active
        and not account.db_is_bot and not account.check_permstring("Helper")
    )


def backfill_legacy_travelers():
    """Upgrade offline characters under the deployment lock, before Server starts."""
    updated = 0
    candidates = Character.objects.filter(db_key__startswith="旅人").exclude(pk=1)
    for character in candidates.iterator():
        if not _LEGACY_NAME.fullmatch(character.key):
            continue
        # Offline puppets have no active account. Verify both the creator and
        # the account's saved roster, never ownership by name alone.
        creator = character.db.creator_id
        if type(creator) is not int or creator <= 1:
            continue
        link = MiniPlayer.objects.select_related("account").filter(account_id=creator).first()
        if not link or not _is_player(link.account):
            continue
        if (
            character not in (link.account.db._playable_characters or [])
            or character.check_permstring("Helper")
        ):
            continue
        with transaction.atomic():
            if _assign_profile(link.account, character):
                updated += 1
    return updated


def _record_glasses_identity(link, identity):
    """Only accept Portal metadata matching the already resolved player."""
    if (not isinstance(identity, dict) or identity.keys() != {"kind", "device", "account"}
            or identity["kind"] not in ("guest", "rokid", "device")
            or not isinstance(identity["device"], str)
            or not re.fullmatch("[0-9a-f]{64}", identity["device"])
            or identity["account"] != ("" if identity["kind"] == "guest" else link.pk)):
        raise PermissionDenied
    GlassesIdentity.objects.update_or_create(
        player=link, defaults={
            "kind": identity["kind"],
            "navigator_hash": identity["device"],
            "rokid_hash": link.pk if identity["kind"] == "rokid" else "",
        },
    )


@transaction.atomic
def _resolve(subject, address, traveler=None, identity=None):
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
    if not _is_player(account) or Account.is_banned(username=account.key, ip=address):
        raise PermissionDenied
    if identity is not None:
        _record_glasses_identity(link, identity)

    characters = account.characters.all()
    if not characters:
        # Also handles a player who deliberately deleted their only character.
        character = _start_adventure(account, traveler)
    else:
        character = account.db._last_puppet
        if (
            not character or character.pk == 1 or character not in characters
            or character.db.creator_id != account.pk or character.check_permstring("Helper")
        ):
            raise PermissionDenied
        if _LEGACY_NAME.fullmatch(character.key):
            _assign_profile(account, character)
    return account, character


def login_mini(session, subject, traveler=None):
    """Log a new Portal-verified session in. Caller disconnects on any failure."""
    if (
        session.logged_in or session.account or not isinstance(subject, str)
        or not re.fullmatch("[0-9a-f]{64}", subject)
        or (traveler is not None and
            (session.protocol_key != "rokid-glasses" or not valid_traveler(traveler)))
        or Account.is_banned(ip=session.address)
    ):
        raise PermissionDenied
    identity = session.server_data.pop("identity", None)
    if identity is not None and session.protocol_key != "rokid-glasses":
        raise PermissionDenied
    account, character = _resolve(subject, session.address, traveler, identity)
    # Wait for a durable binding before publishing a login or taking over an
    # earlier session. Evennia restores the puppet and its prelogout location.
    session.sessionhandler.login(session, account)
    if session.puppet != character:
        raise RuntimeError("Mini-program character could not enter the game.")
