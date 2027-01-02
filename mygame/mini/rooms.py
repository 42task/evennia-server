"""Server-side views of the shared adventure. The Portal imports the input
policy too, so importing this module must not load Evennia or the ORM.
"""

import re
from math import isfinite

from mini.travelers import AVATARS, COLORS, IDENTITIES
from world.tide_words import ACTIONS as TIDE_ACTIONS

ROOM_LIMIT = 16 * 1024


# MD5 identifies the exact bytes of a public, immutable 186 x 40 bitmap.
# Use exact room names shared by instances. Unmapped rooms have no artwork.
_SCENE_ROOMS = {
    "c703c45e5bb7ec06bf53b3fcfb056b77": ("风暴海崖", "临河客栈外", "深渊吊桥", "崖壁石台",),
    "df83311629d47fea0e606b62bdda5c51": ("临河客栈",),
    "ca6b15839d9d8cafcf556dbe45877fa2": ("残破门楼", "内城墙下", "城堡一角", "荒芜庭院", "神殿遗迹", "旅途终章",),
    "47bd8a1fb3a6e773e73a6babcba453f7": ("墓前厅", "古墓", "蓝鸟墓", "女骑手墓", "戴冠王后墓", "盾牌墓", "英雄墓", "漆黑地牢",),
}
_SCENE_MD5 = {name: digest for digest, names in _SCENE_ROOMS.items() for name in names}

_EXITS = frozenset((
    "教学之旅", "离开教学", "重新开始", "返回大厅", "开始冒险",
    "北边小路", "返回海崖", "进店", "出店", "踏上吊桥", "钻洞", "攀链",
    "深渊吊桥", "穿过拱门", "残破门楼", "城堡一角", "荒芜庭院",
    "内城墙下", "神殿遗迹", "走下石阶", "走上石阶",
    "蓝鸟墓", "女骑手墓", "戴冠王后墓", "盾牌墓", "英雄墓", "返回前厅", "结束旅程",
))
_MOVES = tuple(
    f"移动 {color}根 {direction}"
    for color in "红蓝黄绿"
    for direction in ("左右" if color in "红蓝" else "上下")
)
_COMMANDS = _EXITS.union(TIDE_ACTIONS, _MOVES, ("衣色 " + color for color in COLORS), (
    "看", "状态", "背包", "在线", "帮助", "提示", "对话",
    "东", "西", "南", "北", "上", "下", "读 木牌", "看 古井", "爬树",
    "看 掌柜", "看 武器桶", "取武器", "看 石棺", "看 方尖碑",
    "摸索", "点燃 木片", "看 墙", "按按钮", "密道",
    "格挡", "劈砍 幽灵", "刺击 幽灵", "接替守夜", "分线", "放弃",
))


def allowed_glasses_command(text):
    """Gameplay, confirmed public speech or a private question for one NPC."""
    if not isinstance(text, str) or not 1 <= len(text) <= 123:
        return False
    if text in _COMMANDS or re.fullmatch(r"换线 [1-9][0-9]{0,3}", text):
        return True
    if text.startswith("掌柜 "):
        words = text[3:]
        # cmdparser strips initial separators before the NPC sees the question.
        # A transcription must never invoke the destructive memory shortcut.
        question = words.lstrip("，,：: ").strip()
        if not question or any(token in words for token in ("清空记忆", "清空对话", "忘记对话", "/", "；")):
            return False
        # Keep the same boundary for old clients that predate on-device filtering.
        compact = re.sub(r"[\s，。？！、,.!?]", "", question)
        if not compact or re.search(r"密码|验证码|密钥|令牌|api.?key|token", compact, re.I):
            return False
    elif text.startswith("说 ") and len(text) <= 122:
        words = text[2:]
    else:
        return False
    return bool(words and words == words.strip() and words.isprintable()
                and not any(ch in words for ch in "|$<>;{}\\"))


def _label(obj, viewer):
    from evennia.utils.ansi import parse_ansi

    text = parse_ansi(str(obj.get_display_name(viewer)), strip_ansi=True, mxp=False)
    return "".join(ch for ch in text if ch.isprintable())[:24].strip() or "旅人"


def _health(value):
    return value if type(value) in (int, float) and isfinite(value) else None


def _actions(viewer, visible, armed):
    """Consult visible objects and exit locks, never look at or use the objects."""
    from world.tutorial import objects
    from world.tutorial.mob import Mob

    actions, exits = [], []
    for obj in visible:
        if isinstance(obj, objects.CrumblingWall):
            if obj.db.exit_open and obj.access(viewer, "traverse"):
                actions.append("密道")
            elif obj.db.button_exposed:
                actions.append("按按钮")
            else:
                actions.extend(("看 墙", *_MOVES))
        elif obj.key in _EXITS and obj.destination and obj.access(viewer, "traverse"):
            exits.append(obj.key)
        elif isinstance(obj, objects.TutorialReadable) and obj.key == "木牌":
            actions.append("读 木牌")
        elif isinstance(obj, objects.TutorialClimbable):
            actions.append("爬树")
        elif isinstance(obj, objects.Obelisk):
            actions.append("看 方尖碑")
        elif isinstance(obj, objects.TutorialWeaponRack):
            if not viewer.tags.has(obj.db.rack_id, category="tutorial_world"):
                actions.append("取武器")
            actions.append("看 石棺" if obj.key == "石棺" else "看 武器桶")
        elif isinstance(obj, Mob) and armed and not obj.db.is_dead:
            actions[:0] = ["格挡", "劈砍 幽灵", "刺击 幽灵"]
        elif obj.key == "古井":
            actions.append("看 古井")
        elif obj.key == "掌柜":
            actions.extend(("看 掌柜", "对话"))
    return list(dict.fromkeys(actions + exits))


def _profile(character, viewer, viewer_party):
    """Expose only public outfit fields, never biographies or party IDs."""
    from world import parties

    profile = {"name": _label(character, viewer)}
    key = viewer_party if character == viewer else parties.party_id(character)
    if key:
        profile["partyColor"] = parties.color(key)
        if character != viewer and key == viewer_party:
            profile["teammate"] = True
    if not key or character == viewer:
        if (color := character.db.storm_color) in COLORS:
            profile["color"] = color
    if (avatar := character.db.storm_avatar) in AVATARS:
        profile["avatar"] = avatar
    if (identity := character.db.storm_identity) in IDENTITIES:
        profile["identity"] = identity
    return profile


def glasses_room(viewer):
    """A read-only snapshot. Null players means the room is not visible."""
    from django.utils.crypto import salted_hmac
    from world import parties
    from world.tutorial.objects import LightSource, TutorialWeapon
    from world.tutorial.rooms import BridgeRoom, DarkRoom

    room = viewer.location
    viewer_party = parties.party_id(viewer)
    result = {
        **_profile(viewer, viewer, viewer_party),
        "place": _label(room, viewer) if room else "未知地点",
        "hp": _health(viewer.db.health), "maxHp": _health(viewer.db.health_max),
        "players": None, "profiles": None, "voiceRoom": None, "actions": [],
    }
    inventory = viewer.contents
    weapon = max((obj for obj in inventory if isinstance(obj, TutorialWeapon)),
                 key=lambda obj: bool(obj.db.magic), default=None)
    if weapon:
        result["weapon"] = _label(weapon, viewer)
    if not room or not viewer.has_account or not viewer.is_connected:
        return result

    # BridgeRoom disables the generic look command but its own CmdLookBridge
    # explicitly shows fellow travellers. Calling it can cause a fall.
    bridge = isinstance(room, BridgeRoom)
    if not bridge and not room.access(viewer, "view"):
        if isinstance(room, DarkRoom):
            light = any(isinstance(item, LightSource) for item in inventory)
            result["actions"] = ["点燃 木片" if light else "摸索"]
        return result

    if scene := _SCENE_MD5.get(room.key):
        result["sceneMd5"] = scene
    visible = room.filter_visible(room.contents_get(exclude=viewer), viewer)
    # Keep the payload bounded even on a crowded map. A character with multiple
    # sessions occupies one slot. No account name, ID or private profile is sent.
    peers = (
        _profile(obj, viewer, viewer_party) for obj in visible
        if "character" in obj._content_types and obj.has_account and obj.is_connected
        and obj.account != viewer.account and not obj.account.db_is_bot
    )
    result["profiles"] = sorted(peers, key=lambda p: p["name"])[:80]
    result["players"] = [p["name"] for p in result["profiles"]]
    # Derive a channel name from the actual room, never its non-unique label.
    # Membership is still authorized separately by the Portal.
    if room.pk is not None:
        digest = salted_hmac("g.4mr.cn:storm-coast:voice-room:v1", str(room.pk), algorithm="sha256")
        result["voiceRoom"] = "sc_" + digest.hexdigest()[:32]
    result["actions"] = ["东", "西"] if bridge else _actions(viewer, visible, weapon is not None)
    return result
