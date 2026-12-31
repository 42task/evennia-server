"""Permanent discoveries belong to a character, independent of its current run."""

from collections.abc import Sequence

from world.localize import LABELS
from world.room_limits import REGION_OF

ROOMS = tuple(sorted(REGION_OF))


def room_number(room):
    from world.lines import place

    where = place(room)
    return where.number if where and where.number in REGION_OF else None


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
