"""Read-only tabletop data for the logged-in WebSocket player.

Never call look, return_appearance or movement hooks here. Looking can roll a
bridge fall or replace an obelisk clue. Only fixed tutorial labels and actions
are public, never object IDs, descriptions, inventories or dialogue.
"""

from evennia import DefaultExit, DefaultRoom, search_object

from mini.rooms import _EXITS, _MOVES
from typeclasses.ai_npc import Innkeeper
from typeclasses.objects import Object
from world import lines, parties
from world.localize import LABELS
from world.tutorial import objects, rooms
from world.tutorial.mob import Mob


_LABELS = frozenset(row[1] for row in LABELS.values())
_FIXTURES = {
    "古井": (Object, ("看 古井",)),
    "木牌": (objects.TutorialReadable, ("读 木牌",)),
    "扭曲的老树": (objects.TutorialClimbable, ("爬树",)),
    "掌柜": (Innkeeper, ("看 掌柜", "对话")),
    "武器桶": (objects.TutorialWeaponRack, ("看 武器桶", "取武器")),
    "石棺": (objects.TutorialWeaponRack, ("看 石棺", "取武器")),
    "方尖碑": (objects.Obelisk, ("看 方尖碑",)),
    "幽灵": (Mob, ("格挡", "劈砍 幽灵", "刺击 幽灵")),
    "树根石墙": (objects.CrumblingWall, ("看 墙", *_MOVES, "按按钮")),
}


def _exit(board, command, destination):
    # A tomb door ends at the named door. Never follow its conditional teleport.
    if isinstance(destination, DefaultRoom) and destination.key in _LABELS:
        board["exits"].append({"title": command, "command": command, "to": destination.key})


def _bridge(board, viewer, room):
    # These commands move one step at a time, not through DefaultExit objects.
    position = viewer.db.tutorial_bridge_position
    board["bridgePosition"] = position if type(position) is int and 0 <= position <= 4 else 0
    for command, alias in (("东", room.db.east_exit), ("西", room.db.west_exit)):
        targets = search_object(alias) if alias else ()
        if targets:
            _exit(board, command, targets[0])


def _wall(board, wall):
    positions = wall.db.root_pos or {}
    colors = ("red", "blue", "yellow", "green")
    if not all(type(positions.get(k)) is int and positions[k] in (-1, 0, 1) for k in colors):
        return
    # Red/blue: left to right. Yellow/green: top to bottom.
    board["roots"] = {k: positions[k] for k in colors}
    board["roots"].update(buttonExposed=bool(wall.db.button_exposed),
                          exitOpen=bool(wall.db.exit_open))


def add_line_info(room, board):
    where = lines.place(room)
    if where:
        # Do not expose the private instance key or any hidden occupants.
        if where.region == "party":
            board["party"] = True
            board["capacity"] = parties.capacity()
        else:
            board["line"] = where.line
            board["capacity"] = lines.room_capacity(where.number)


def coast_board(viewer, snapshot):
    """Augment the same viewer's glasses_room result without altering it."""
    board = {"v": 1, "visible": False, "exits": [], "objects": [], "ghostAlive": False}
    room = viewer.location
    # A null player list is the visibility sentinel, distinct from an empty room.
    if not room or snapshot.get("players") is None:
        return board
    add_line_info(room, board)
    if isinstance(room, rooms.BridgeRoom):
        board["visible"] = True
        _bridge(board, viewer, room)
        return board
    if not room.access(viewer, "view") or (isinstance(room, rooms.DarkRoom) and not room.db.is_lit):
        return board
    board["visible"] = True
    actions = set(snapshot["actions"])
    for obj in room.filter_visible(room.contents_get(exclude=viewer), viewer):
        name = obj.key
        if isinstance(obj, objects.CrumblingWall):
            if name != "树根石墙" or not room.db.is_lit:
                continue
            _wall(board, obj)
            if obj.db.exit_open and "密道" in actions and obj.access(viewer, "traverse"):
                _exit(board, "密道", obj.destination)
        elif isinstance(obj, DefaultExit):
            if name in _EXITS and name in actions and obj.access(viewer, "traverse"):
                _exit(board, name, obj.destination)
            continue
        fixture = _FIXTURES.get(name)
        if not fixture or not isinstance(obj, fixture[0]):
            continue
        if isinstance(obj, Mob):
            if obj.db.is_dead:
                continue
            board["ghostAlive"] = True
        board["objects"].append({"title": name, "commands": [c for c in fixture[1] if c in actions]})
    return board
