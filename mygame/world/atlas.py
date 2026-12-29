"""Permanent discoveries belong to a character, independent of its current run."""

from collections.abc import Sequence

from world.localize import LABELS

# World definition numbers survive renames, sharding and party instance reuse.
# Only permanent destinations are charted. Five tomb doors are transit triggers.
ROOMS = (2, 3, 5, 9, 14, 17, 21, 23, 24, 27, 29, 31, 34, 40, 45, 48, 61, 64)
_SHARED = {"limbo": 2, "tut#01": 3, "leaving tutorial": 5, "tut#05": 21,
           "tut#06": 23, "tut#07": 24, "tut#08": 27, "tut#16": 64}


def room_number(room):
    """Resolve a real room without trusting its display name or database ID."""
    from world.lines import place

    if not room or "room" not in room._content_types:
        return None
    if where := place(room):
        return where.number if where.number in ROOMS else None
    return next((_SHARED[a.lower()] for a in room.aliases.all() if a.lower() in _SHARED), None)


def _visited(character):
    values = character.db.storm_explored_rooms
    # Evennia wraps persistent list attributes in a mutable sequence.
    if not isinstance(values, Sequence):
        return set()
    return {n for n in values if type(n) is int and n in ROOMS}


def record_arrival(character):
    """Called by the authoritative movement and puppet hooks, never by readers."""
    if not character.has_account:
        return
    number = room_number(character.location)
    if number is None:
        return
    known = _visited(character)
    if number not in known:
        character.db.storm_explored_rooms = sorted(known | {number})


def explored_rooms(character):
    """Expose only visited names, in map order, to the character's owner."""
    known = _visited(character)
    return [LABELS[n][1] for n in ROOMS if n in known]
