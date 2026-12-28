"""Route travellers before Evennia announces a move or restores a saved room.

The Server runs these operations synchronously. Public copies are kept at the
high-water mark. A private castle is leased to one party at a time. The room
number is the map definition's number, never a database primary key.
"""
from collections import Counter
from typing import NamedTuple

from django.conf import settings
from django.db import transaction
from evennia import SESSION_HANDLER, search_object
from evennia.objects.models import ObjectDB

from world import parties
from world.provision import build_region
from world.story_zh import STORY


REGIONS = {"coast": "海岸", "castle": "古堡"}
# The original rooms have these aliases on both existing and new installations.
ALIASES = {
    9: "tut#02", 14: "tut#03", 17: "tut#04", 29: "tut#09", 31: "tut#10",
    34: "tut#11", 40: "tut#12", 45: "tut#13", 48: "tut#14", 61: "tut#15",
}
NUMBERS = {alias: number for number, alias in ALIASES.items()}


class Place(NamedTuple):
    region: str
    line: int
    number: int

    @property
    def key(self):
        return f"{self.region}:{self.line}"

    @property
    def label(self):
        if self.region == "party":
            return "古堡 · 队伍副本"
        return f"{REGIONS[self.region]} · 当前 {self.line} 线"


def place(room):
    if not room or "room" not in room._content_types:
        return None
    if room.db.storm_key:
        region, _, line = room.db.storm_key.partition(":")
        if region not in (*REGIONS, "party") or not line.isdecimal():
            return None
        return Place(region, int(line), room.db.storm_number)
    for alias in room.aliases.all():
        if number := NUMBERS.get(alias):
            return Place("coast" if number < 29 else "castle", 1, number)
    return None


def online():
    return {p for s in SESSION_HANDLER.get_sessions() if (p := s.get_puppet()) and p.location}


def counts(region, exclude=None):
    return Counter(
        where.line for player in online() if player != exclude
        and (where := place(player.location)) and where.region == region
    )


def _original(number):
    (room,) = [obj for obj in search_object(ALIASES[number]) if "room" in obj._content_types]
    return room


def _roots(region):
    # Only one tagged entry per copy. Public line 1 is the original map.
    return {place(room).line: room for room in ObjectDB.objects.get_by_tag(region, category="storm_root")}


def _objects(key):
    return {o.db.storm_number: o for o in ObjectDB.objects.get_by_tag(key, category="storm_region")}


@transaction.atomic
def _build(region, line):
    items = build_region("coast" if region == "coast" else "castle", f"{region}:{line}")
    items[9 if region == "coast" else 29].tags.add(region, category="storm_root")
    return items


def available(region):
    return sorted({1, *_roots(region)})


def _public(region, number, character, preferred=1):
    load = counts(region, exclude=character)
    lines = available(region)
    for line in sorted(lines, key=lambda n: n != preferred):
        if load[line] < settings.STORM_LINE_CAPACITY:
            if line == 1:
                return _original(number)
            return _objects(f"{region}:{line}")[number]
    return _build(region, lines[-1] + 1)[number]


def _instance(key, number):
    roots = _roots("party")
    for line, gate in roots.items():
        if gate.db.storm_owner == key:
            return _objects(f"party:{line}")[number]
    # Recovery after a cold stop may leave an unoccupied lease. The Server
    # has one movement loop, so no other entrant can reserve it mid-operation.
    occupied = counts("party")
    line = next((n for n in sorted(roots) if not occupied[n]), None)
    if line is None:
        items = _build("party", max(roots, default=0) + 1)
    else:
        items = _objects(f"party:{line}")
        if items[29].db.storm_owner:
            _reset(items)
        mob = items[38]
        mob.location = mob.home
        mob.set_alive()
    items[29].db.storm_owner = key
    return items[number]


def return_drops(key, character=None):
    """Recover drops before the normal tutorial exit strips temporary gear."""
    for obj in ObjectDB.objects.get_by_tag(key, category="storm_drop"):
        owner = obj.db.storm_dropped_by
        if character and owner != character:
            continue
        clear_drop(obj)
        room = place(obj.location)
        if room and room.key == key:
            obj.location = owner or obj.home
            if owner:
                owner.msg(f"离开副本，放下的{obj.key}已退回你的背包。")


def clear_drop(obj):
    if obj.attributes.has("storm_dropped_by"):
        obj.tags.clear(category="storm_drop")
        del obj.db.storm_dropped_by


def _reset(items):
    """An interrupted shutdown can leave offline characters on the map."""
    items[38].start_idle()
    items[37].db.desc = STORY[37]["desc"]
    return_drops(items[29].db.storm_key)
    for room in items.values():
        if "room" in room._content_types:
            for player in room.contents_get(content_type="character"):
                if not player.has_account and not player.db.storm_key:
                    player.db.prelogout_location = room
                    player.location = None
    del items[29].db.storm_owner


def release_party(key):
    """Return an empty castle to the pool. A remaining member keeps the lease."""
    if not key:
        return
    for line, gate in _roots("party").items():
        if gate.db.storm_owner == key and not counts("party")[line]:
            _reset(_objects(f"party:{line}"))
            return


def leave_instance(character):
    saved = character.location or character.db.prelogout_location
    where = place(saved)
    if not where or where.region != "party":
        return True
    if not character.location:
        character.db.prelogout_location = _original(29)
        return True
    return character.move_to(_original(29), move_type="party_exit")


def destination(character, room, move_type):
    """Resolve entry, switches and reconnects before any room sees a traveller."""
    target = place(room)
    if not target:
        return room
    current = place(character.location) if move_type != "login" else None
    if current and current.key == target.key and move_type != "party_enter":
        # Exits inside a copy are already wired to the correct physical room.
        return room
    if target.region == "party":
        key = parties.party_id(character)
        if not key:
            return _public("castle", 29, character)
        return _instance(key, target.number)
    if target.region == "castle" and target.number == 29 and move_type not in (
        "login", "party_exit", "line"
    ):
        if key := parties.party_id(character):
            return _instance(key, 29)
    if move_type == "line":
        # The command checks exact line capacity. Never reroute a manual choice.
        return room
    return _public(target.region, target.number, character, preferred=target.line)


def switch(character, selection):
    here = place(character.location)
    if not here or here.region == "party":
        return "请在海岸或公共古堡的残破门楼换线。"
    if here.region == "castle" and here.number != 29:
        return "请先回到残破门楼再换线。"
    if selection.isdecimal() and len(selection) <= 6:
        line = int(selection)
    else:
        matches = [
            p for p in online() if p.access(character, "view")
            and p.get_display_name(character).casefold() == selection.casefold()
        ]
        if len(matches) != 1:
            return "未找到唯一的在线旅人。请用「换线 线号」或「换线 角色名」。"
        friend = place(matches[0].location)
        if not friend or friend.region != here.region:
            return "对方不在同一公共区域，不能跨区域换线。"
        line = friend.line
    if line == here.line:
        return "你已经在这条线上了。"
    if line not in available(here.region):
        return "找不到这条线。输入「分线」查看可用线路。"
    if counts(here.region)[line] >= settings.STORM_LINE_CAPACITY:
        return "这条线已满，请选择其他线路。"
    room = (_original(here.number) if line == 1
            else _objects(f"{here.region}:{line}")[here.number])
    if character.move_to(room, move_type="line"):
        return f"已切换到{REGIONS[here.region]} {line} 线。"
    return "暂时无法换线。"
