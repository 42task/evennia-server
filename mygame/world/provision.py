"""Build the public tutorial once and reuse its definitions for private regions.

Run `python -m world.provision` from mygame after migrations and creation of
the new installation's #1 superuser. The map follows Evennia 6.1's tutorial
build.ev (see world/tutorial/LICENSE.txt). No player or save data is imported.
"""

import os
import time

from world.localize import LABELS
from world.story_zh import STORY


MARKER = "tutorial_zh_provisioned"

# Include exits by their source room. Existing coast and castle copies stay valid.
_REGIONS = {
    "foyer": {2, 3, 4, 5, 6, 7, 8, 10, 64, 66},
    "passage": {21, 23, 24, 25, 26, 27, 28},
    "coast": {9, *range(11, 21), 22},
    "castle": {*range(29, 64), 65},
}


def build_region(region, instance_key):
    """Create one isolated region. The caller assigns and reuses the returned objects."""
    from django.db import transaction
    from evennia import search_object
    from evennia.objects.models import ObjectDB
    from world.tutorial.rooms import BridgeRoom, OutroRoom, WeatherRoom

    if region not in _REGIONS or not isinstance(instance_key, str) or not instance_key.strip():
        raise ValueError("无效的分线或副本标识。")
    with transaction.atomic():
        if ObjectDB.objects.get_by_tag(instance_key, category="storm_region").exists():
            raise ValueError("分线或副本已经存在。")
        (bridge,) = search_object("tut#05", typeclass=BridgeRoom)
        if region in ("foyer", "passage"):
            (cliff,) = search_object("tut#02", typeclass=WeatherRoom)
            return _build(bridge.home, region, instance_key, {9: cliff})
        anchors = {21: bridge}
        if region == "castle":
            (anchors[64],) = search_object("tut#16", typeclass=OutroRoom)
        return _build(bridge.home, region, instance_key, anchors)


def _build(limbo, region=None, instance_key=None, anchors=None):
    """Numbers refer to LABELS and STORY. Links use actual objects, not database IDs."""
    from evennia import create_object
    from typeclasses.ai_npc import create_innkeeper, ensure_innkeeper
    from typeclasses.exits import Exit
    from typeclasses.objects import Object
    from world.tutorial import objects, rooms
    from world.tutorial.mob import Mob

    items = {}
    anchors = anchors or {}
    if not region:
        items[2] = limbo
        original, key, *aliases = LABELS[2]
        limbo.key = key
        limbo.aliases.add([original, *aliases])
        limbo.db.desc = STORY[2]["desc"]

    def metadata(number, attributes=None):
        attributes = attributes or {}
        if region:
            attributes.update(storm_key=instance_key, storm_number=number)
        return dict(
            attributes=list(attributes.items()),
            tags=[(instance_key, "storm_region")] if region else [],
        )

    def add(number, cls, aliases="", *, at=None, to=None, locks=None, **attributes):
        if region and number not in _REGIONS[region]:
            return
        original, key, *names = LABELS[number]
        if number in items:
            raise ValueError(f"重复的教学条目 {number}")
        # Only public rooms may own routing aliases such as tut#02 and gatehouse.
        names = [] if region and at is None else [original, *names, *filter(None, aliases.split(";"))]
        destination = (anchors[to] if to in anchors else items[to]) if to else None
        items[number] = create_object(
            cls, key=key, aliases=names,
            location=items[at] if at else None, home=items[at] if at else limbo,
            destination=destination, locks=locks,
            **metadata(number, {**STORY[number], **attributes}),
        )

    def link(number, source, target, aliases, locks=None):
        add(number, Exit, aliases, at=source, to=target, locks=locks)

    def gated(tag):
        check = f"tag({tag}, tutorial_world)"
        return f"view:{check};traverse:{check}"

    fixed = "get:false()"
    if region == "foyer":
        from typeclasses.rooms import Room
        add(2, Room)
    add(3, rooms.IntroRoom, "tut#01")
    add(4, rooms.TutorialStartExit, "tut", at=2, to=3)
    add(5, rooms.OutroRoom)
    link(6, 3, 5, "exit;back")
    link(7, 5, 3, "start")
    link(8, 5, 2, "")

    add(9, rooms.WeatherRoom, "cliff;tut#02")
    link(10, 3, 9, "begin;start")
    add(11, Object, "well", at=9, locks=fixed)
    add(12, objects.TutorialReadable, "sign", at=9, locks=fixed)
    add(13, objects.TutorialClimbable, "tree;trees;gnarled", at=9, locks=fixed)
    add(14, rooms.WeatherRoom, "outside inn;tut#03")
    link(15, 9, 14, "north;n;path", gated("tutorial_climbed_tree"))
    link(16, 14, 9, "back;cliff;south;s")
    add(17, rooms.TutorialRoom, "evennia inn;inn;tut#04")
    link(18, 14, 17, "in")
    link(19, 17, 14, "out")
    add(20, objects.TutorialWeaponRack, at=17, locks=fixed, rack_id="rack_barrel")

    add(21, rooms.BridgeRoom, "bridge;east;e;tut#05",
        west_exit="tut#02", east_exit="tut#09", fall_exit="tut#06")
    link(22, 9, 21, "east;e;bridge;hangbridge")
    add(23, rooms.WeatherRoom, "cliffledge;ledge;tut#06")
    add(24, rooms.TutorialRoom, "passages;underground;tut#07")
    link(25, 23, 24, "hole;passage;cliff")
    link(26, 24, 9, "climb;chain")
    add(27, rooms.DarkRoom, "dark;cell;tut#08")
    add(28, objects.CrumblingWall, "wall;roots;wines;root", at=27, locks=fixed,
        destination="tut#07")

    # Keep the patrol inside the castle. The bridge and stairs require a player.
    add(29, rooms.TutorialRoom, "gatehouse;tut#09")
    link(30, 29, 21, "bridge;abyss;west;w", "traverse:has_account()")
    add(31, rooms.WeatherRoom, "inner wall;along;tut#10")
    link(32, 29, 31, "archway;south;s")
    link(33, 31, 29, "gatehouse;north;n")
    add(34, rooms.TutorialRoom, "corner;tut#11")
    link(35, 29, 34, "corner;east;e")
    link(36, 34, 29, "west;w")
    add(37, objects.Obelisk, at=34, locks=fixed)
    add(38, Mob, "ghost;apparition;fog", at=34, locks=fixed)
    add(39, objects.TutorialWeapon, "tentacles", at=38, hit=0.7, parry=0.1, damage=5)
    add(40, rooms.WeatherRoom, "courtyard;tut#12")
    link(41, 34, 40, "south;s")
    link(42, 40, 34, "north;n")
    link(43, 40, 31, "wall;along;west;w")
    link(44, 31, 40, "courtyard;east;e")
    add(45, rooms.TutorialRoom, "temple;in;tut#13")
    link(46, 40, 45, "temple;east;e")
    link(47, 45, 40, "courtyard;outside;out;west;w")
    add(48, rooms.TutorialRoom, "antechamber;tut#14")
    link(49, 45, 48, "stairs;down;d", "traverse:has_account()")
    link(50, 48, 45, "stairs;temple;up;u")

    tombs = ("bird;blue;stone", "horse;riding", "crown;queen", "shield", "knight;hero;monster;beast")
    for clue, aliases in enumerate(tombs):
        number = 51 + clue * 2
        add(number, rooms.TeleportRoom, puzzle_value=clue)
        link(number + 1, 48, number, aliases)
    add(61, rooms.TutorialRoom, "tut#15")
    link(62, 61, 48, "antechamber;back")
    add(63, objects.TutorialWeaponRack, "sarcophagus;stone", at=61, locks=fixed,
        rack_id="rack_sarcophagus", available_weapons=[
            "ornate longsword", "warhammer", "rune axe", "thruning", "slayer waraxe",
            "ghostblade", "hawkblade",
        ])
    add(64, rooms.OutroRoom, "end;tut#16", wracklist=["rack_barrel", "rack_sarcophagus"])
    link(65, 61, 64, "exit;end", gated("rack_sarcophagus"))
    link(66, 64, 2, "limbo;exit;back")
    if region in ("foyer", "passage"):
        return items
    if region == "coast":
        items[67] = create_innkeeper(items[17], **metadata(67))
        return items
    if region == "castle":
        for number in range(51, 60, 2):
            items[number].db.success_teleport_to = items[61].dbref
        items[38].set_alive()
        return items
    if items.keys() != LABELS.keys() or items.keys() != STORY.keys():
        raise ValueError("教学地图、名称与剧情条目不一致。")
    items[38].set_alive()
    npc = ensure_innkeeper()
    if not npc or npc.location != items[17]:
        raise RuntimeError("临河客栈未能创建掌柜。")


def _check_base():
    """Only stock Evennia's owner character and default room may precede the map."""
    from django.conf import settings
    from evennia.objects.models import ObjectDB

    if not (
        ObjectDB.objects.count() == 2
        and ObjectDB.objects.filter(pk=1, db_typeclass_path=settings.BASE_CHARACTER_TYPECLASS).exists()
        and ObjectDB.objects.filter(
            pk=2, db_typeclass_path=settings.BASE_ROOM_TYPECLASS, db_key="Limbo"
        ).exists()
    ):
        raise RuntimeError("需要全新的 #1 角色和 #2 Limbo，拒绝覆盖现有地图或重置编号。")


def _needs_install():
    """Serialize first starts on the existing owner row before reading the marker."""
    from evennia.accounts.models import AccountDB
    from evennia.server.models import ServerConfig

    owner = AccountDB.objects.select_for_update().filter(pk=1, is_superuser=True)
    if not owner.exists():
        raise RuntimeError("缺少 #1 管理员。")
    if ServerConfig.objects.conf(MARKER):
        return False
    if AccountDB.objects.count() != 1:
        raise RuntimeError("首次初始化要求数据库仅有新建的 #1 管理员。")
    return True


def provision():
    """Return True on first install. Never repair or relocalize a live world."""
    from django.db import transaction
    from evennia.objects.models import ObjectDB
    from evennia.server import initial_setup
    from evennia.server.models import ServerConfig

    config = ServerConfig.objects.conf
    # MySQL does not reuse rolled-back AUTO_INCREMENT IDs. Finish the two
    # required Evennia dbrefs first so a later map failure can safely retry.
    with transaction.atomic():
        if not _needs_install():
            return False
        stage = config("last_initial_setup_step")
        if stage is None and not ObjectDB.objects.exists():
            # Mirror Evennia's first start without resetting a nonexistent Portal.
            initial_setup.collectstatic()
            initial_setup.create_objects()
            initial_setup.at_initial_setup()
            _check_base()
            config("server_epoch", time.time())
            config("last_initial_setup_step", "done")
        elif stage not in ("done", -1):
            raise RuntimeError("数据库已有对象或初始化中断，停止创建教学世界。")
    with transaction.atomic():
        if not _needs_install():
            return False
        _check_base()
        _build(ObjectDB.objects.get(pk=2))
        config(MARKER, True)
        return True


if __name__ == "__main__":
    import django
    import evennia

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "server.conf.settings")
    django.setup()
    evennia._init()
    print("中文教学世界与掌柜已创建。" if provision() else "教学世界已初始化，保留现有进度。")
